"""
Engine suy luận (Inference) nạp mô hình phân lớp nhị phân đã huấn luyện
(models/dish_classifier_bundle.joblib) để chấm xác suất đặt món P(dat_mon = 1)
cho toàn bộ 33 món trong thực đơn nhà hàng 3TA.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd


def _get_khung_gio(hour: int) -> str:
    if hour < 14:
        return "trua"
    if hour < 17:
        return "chieu"
    return "toi"


class DishClassifierRecommender:
    """
    Bộ gợi ý món ăn dựa trên mô hình phân lớp có giám sát (HistGradientBoosting)
    kết hợp ma trận đồng xuất hiện món-món (Item-Item Co-occurrence) trên tập Train.
    """

    def __init__(self, bundle_path: Path) -> None:
        if not bundle_path.exists():
            raise FileNotFoundError(f"Không tìm thấy model bundle tại: {bundle_path}")

        bundle: dict[str, Any] = joblib.load(bundle_path)
        self.winner_name: str = bundle["winner_name"]
        self.winner_params: str = bundle["winner_params"]
        self.threshold: float = float(bundle["threshold"])
        self.model = bundle["model"]
        self.numeric_features: list[str] = bundle["numeric_features"]
        self.categorical_features: list[str] = bundle["categorical_features"]
        self.feature_cols: list[str] = self.numeric_features + self.categorical_features

        self.item_ids: list[int] = [int(x) for x in bundle["item_ids"]]
        self.id_to_idx: dict[int, int] = {mid: idx for idx, mid in enumerate(self.item_ids)}
        self.menu_meta: dict[int, dict[str, Any]] = {
            int(k): v for k, v in bundle["menu_lookup"].items()
        }
        self.dish_priors: dict[int, dict[str, float]] = {
            int(k): v for k, v in bundle["dish_priors"].items()
        }
        self.train_user_orders: dict[str, list[int]] = bundle.get("train_user_orders", {})
        self.content_sim: list[list[float]] = bundle["content_sim"]
        self.item_cf_sim: list[list[float]] = bundle["item_cf_sim"]
        self.test_metrics: dict[str, Any] = bundle.get("test_metrics", {})

    def resolve_user_history(
        self,
        user_id: str | None = None,
        history_mon_an_ids: list[int] | None = None,
    ) -> tuple[str, list[int]]:
        """
        Xác định nguồn lịch sử đặt món của khách:
        1. 'lich_su_that': từ SQL Server (ChiTietDatMons) truyền sang.
        2. 'user_da_train': nếu user_id trùng với khách hàng trong tập train.
        3. 'cold_start': khách mới chưa có lịch sử.
        """
        valid_real = [mid for mid in (history_mon_an_ids or []) if mid in self.menu_meta]
        if valid_real:
            return "lich_su_that", valid_real

        if user_id is not None and str(user_id) in self.train_user_orders:
            sim_hist = [
                mid for mid in self.train_user_orders[str(user_id)] if mid in self.menu_meta
            ]
            if sim_hist:
                return "user_da_train", sim_hist

        return "cold_start", []

    def _build_user_profile(self, past_dish_ids: list[int]) -> dict[str, Any]:
        valid = [mid for mid in past_dish_ids if mid in self.menu_meta]
        n = len(valid)
        if n == 0:
            return {
                "is_cold_start": 1.0,
                "past_orders_log": 0.0,
                "mean_gia": 0.0,
                "vi_counts": {},
                "nhom_mon_counts": {},
                "muc_gia_counts": {},
                "nhom_nl_counts": {},
                "dish_counts": {},
                "n": 0,
            }

        vi_counts: dict[str, int] = {}
        nhom_mon_counts: dict[str, int] = {}
        muc_gia_counts: dict[str, int] = {}
        nhom_nl_counts: dict[str, int] = {}
        dish_counts: dict[int, int] = {}
        total_price = 0.0

        for mid in valid:
            m = self.menu_meta[mid]
            total_price += float(m["gia"])
            vi_counts[m["vi"]] = vi_counts.get(m["vi"], 0) + 1
            nhom_mon_counts[m["nhom_mon"]] = nhom_mon_counts.get(m["nhom_mon"], 0) + 1
            muc_gia_counts[m["muc_gia"]] = muc_gia_counts.get(m["muc_gia"], 0) + 1
            nhom_nl_counts[m["nhom_nguyen_lieu"]] = nhom_nl_counts.get(m["nhom_nguyen_lieu"], 0) + 1
            dish_counts[mid] = dish_counts.get(mid, 0) + 1

        return {
            "is_cold_start": 0.0,
            "past_orders_log": float(np.log1p(n)),
            "mean_gia": total_price / n,
            "vi_counts": vi_counts,
            "nhom_mon_counts": nhom_mon_counts,
            "muc_gia_counts": muc_gia_counts,
            "nhom_nl_counts": nhom_nl_counts,
            "dish_counts": dish_counts,
            "n": n,
        }

    def predict_dish_probabilities(
        self,
        user_id: str | None = None,
        history_mon_an_ids: list[int] | None = None,
        so_nguoi: int = 2,
        now: datetime | None = None,
    ) -> tuple[str, dict[int, float]]:
        """
        Dùng model.predict_proba chấm xác suất đặt món P(y=1) cho toàn bộ 33 món ăn
        theo đúng vector đặc trưng lúc huấn luyện.
        """
        dt = now or datetime.now()
        gio_an = int(dt.hour)
        cuoi_tuan = int(dt.weekday() >= 5)
        khung_gio = _get_khung_gio(gio_an)
        safe_party = max(int(so_nguoi or 2), 1)

        nguon, past_ids = self.resolve_user_history(user_id, history_mon_an_ids)
        u_prof = self._build_user_profile(past_ids)
        n_past = u_prof["n"]

        rows: list[dict[str, Any]] = []
        for mid in self.item_ids:
            dish = self.menu_meta[mid]
            prior = self.dish_priors[mid]
            gia = float(dish["gia"])
            khau_phan = float(dish.get("khau_phan", 2))

            if n_past > 0:
                vi_aff = u_prof["vi_counts"].get(dish["vi"], 0) / n_past
                nhom_aff = u_prof["nhom_mon_counts"].get(dish["nhom_mon"], 0) / n_past
                gia_aff = u_prof["muc_gia_counts"].get(dish["muc_gia"], 0) / n_past
                nl_aff = u_prof["nhom_nl_counts"].get(dish["nhom_nguyen_lieu"], 0) / n_past
                exact_aff = u_prof["dish_counts"].get(mid, 0) / n_past
                price_diff = (gia - u_prof["mean_gia"]) / 200000.0
            else:
                vi_aff = nhom_aff = gia_aff = nl_aff = exact_aff = price_diff = 0.0

            rows.append(
                {
                    "gia_tram_nghin": gia / 100000.0,
                    "khau_phan": khau_phan,
                    "phu_hop_do_uong": float(dish["phu_hop_do_uong"]),
                    "so_nguoi": float(safe_party),
                    "gio_an": float(gio_an),
                    "cuoi_tuan": float(cuoi_tuan),
                    "ty_le_khau_phan_ban": khau_phan / safe_party,
                    "dish_train_order_rate": prior["dish_train_order_rate"],
                    "dish_train_popularity": prior["dish_train_popularity"],
                    "dish_train_avg_rating": prior["dish_train_avg_rating"],
                    "user_is_cold_start": u_prof["is_cold_start"],
                    "user_past_orders_log": u_prof["past_orders_log"],
                    "user_vi_affinity": vi_aff,
                    "user_nhom_mon_affinity": nhom_aff,
                    "user_muc_gia_affinity": gia_aff,
                    "user_nhom_nl_affinity": nl_aff,
                    "user_exact_dish_affinity": exact_aff,
                    "user_price_diff_norm": price_diff,
                    "loai": str(dish["loai"]),
                    "nhom_mon": str(dish["nhom_mon"]),
                    "nhom_nguyen_lieu": str(dish["nhom_nguyen_lieu"]),
                    "vi": str(dish["vi"]),
                    "muc_gia": str(dish["muc_gia"]),
                    "khung_gio": khung_gio,
                }
            )

        X = pd.DataFrame(rows)[self.feature_cols]
        probs = self.model.predict_proba(X)[:, 1]
        prob_map = {mid: float(probs[i]) for i, mid in enumerate(self.item_ids)}
        return nguon, prob_map

    def recommend_for_user(
        self,
        user_id: str | None = None,
        history_mon_an_ids: list[int] | None = None,
        top_k: int = 5,
        so_nguoi: int = 2,
    ) -> tuple[str, list[dict[str, Any]]]:
        """Tình huống B (/recommend/user): Xếp hạng Top-K món theo xác suất P(dat_mon=1)."""
        nguon, prob_map = self.predict_dish_probabilities(
            user_id=user_id,
            history_mon_an_ids=history_mon_an_ids,
            so_nguoi=so_nguoi,
        )
        _, past_ids = self.resolve_user_history(user_id, history_mon_an_ids)
        u_prof = self._build_user_profile(past_ids)

        # Đảm bảo tính đa dạng trên trang chủ/thực đơn: ưu tiên món ăn đặc sắc (Food), tối đa 1 đồ uống trong Top-K nhỏ
        sorted_all = sorted(self.item_ids, key=lambda m: prob_map[m], reverse=True)
        max_drinks = max(1, top_k // 4)
        ranked_ids: list[int] = []
        drink_count = 0
        for mid in sorted_all:
            is_drink = self.menu_meta[mid]["loai"] == "Drink"
            if is_drink and drink_count >= max_drinks:
                continue
            ranked_ids.append(mid)
            if is_drink:
                drink_count += 1
            if len(ranked_ids) >= top_k:
                break
        results: list[dict[str, Any]] = []
        for mid in ranked_ids:
            dish = self.menu_meta[mid]
            p = prob_map[mid]
            if nguon == "lich_su_that":
                top_vi = max(u_prof["vi_counts"], key=u_prof["vi_counts"].get) if u_prof["vi_counts"] else None
                if top_vi and dish["vi"] == top_vi:
                    reason = f"Hợp gu vị {dish['vi'].replace('_', ' ')} từ lịch sử đặt món ({p:.0%})"
                else:
                    reason = f"Xác suất phù hợp khẩu vị của bạn cao ({p:.0%})"
            elif nguon == "user_da_train":
                reason = f"Dự đoán hợp hồ sơ khẩu vị khách hàng ({p:.0%})"
            else:
                reason = f"Món được ưa chuộng phù hợp khung giờ này ({p:.0%})"

            results.append(
                {
                    "mon_an_id": mid,
                    "ten_mon": dish["ten_mon"],
                    "score": round(p, 4),
                    "ly_do": reason,
                    "so_luong": 1,
                }
            )
        return nguon, results

    def recommend_by_items(
        self,
        mon_an_ids: list[int],
        top_k: int = 5,
        user_id: str | None = None,
        history_mon_an_ids: list[int] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Tình huống A (/recommend/items): Kết hợp xác suất đặt món từ mô hình phân lớp
        với độ đồng xuất hiện (Co-order similarity) cùng các món đang có trong giỏ.
        """
        exclude_set = set(mon_an_ids or [])
        valid_seeds = [mid for mid in (mon_an_ids or []) if mid in self.id_to_idx]
        if not valid_seeds:
            _, recs = self.recommend_for_user(user_id, history_mon_an_ids, top_k=top_k)
            return recs

        _, prob_map = self.predict_dish_probabilities(user_id, history_mon_an_ids)
        has_drink = any(self.menu_meta[mid]["loai"] == "Drink" for mid in valid_seeds)
        has_dessert = any(self.menu_meta[mid]["nhom_mon"] == "trang_mieng" for mid in valid_seeds)

        combined_scores: dict[int, float] = {}
        best_seed_for: dict[int, int] = {}

        for mid in self.item_ids:
            if mid in exclude_set:
                continue
            t_idx = self.id_to_idx[mid]
            co_sum = 0.0
            best_s = valid_seeds[0]
            best_val = -1.0
            for s_mid in valid_seeds:
                s_idx = self.id_to_idx[s_mid]
                sim_val = 0.65 * self.item_cf_sim[s_idx][t_idx] + 0.35 * self.content_sim[s_idx][t_idx]
                co_sum += sim_val
                if sim_val > best_val:
                    best_val = sim_val
                    best_s = s_mid

            co_avg = co_sum / len(valid_seeds)
            score = 0.55 * prob_map[mid] + 0.45 * co_avg
            if not has_drink and self.menu_meta[mid]["loai"] == "Drink":
                score += 0.08
            if len(valid_seeds) >= 2 and not has_dessert and self.menu_meta[mid]["nhom_mon"] == "trang_mieng":
                score += 0.05

            combined_scores[mid] = score
            best_seed_for[mid] = best_s

        ranked = sorted(combined_scores.keys(), key=lambda m: combined_scores[m], reverse=True)[:top_k]
        results: list[dict[str, Any]] = []
        for mid in ranked:
            dish = self.menu_meta[mid]
            seed_name = self.menu_meta[best_seed_for[mid]]["ten_mon"]
            if not has_drink and dish["loai"] == "Drink":
                reason = f"Đồ uống hợp dùng kèm {seed_name}"
            elif dish["nhom_mon"] == "trang_mieng":
                reason = f"Tráng miệng cân bằng vị sau {seed_name}"
            else:
                reason = f"Thường được gọi kèm {seed_name}"
            results.append(
                {
                    "mon_an_id": mid,
                    "ten_mon": dish["ten_mon"],
                    "score": round(combined_scores[mid], 4),
                    "ly_do": reason,
                    "so_luong": 1,
                }
            )
        return results
