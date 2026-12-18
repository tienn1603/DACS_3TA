"""
Huấn luyện & đánh giá bài toán Phân lớp nhị phân có giám sát (Supervised Binary Classification)
dự đoán xác suất khách đặt món P(dat_mon = 1 | user_history, session_context, dish_features).

Nguyên tắc học thuật & chống rò rỉ dữ liệu (Anti-Leakage):
1. TUYỆT ĐỐI KHÔNG dùng cột `kieu_khach_goc` trong `nguoi_dung_mo_phong.csv` làm đặc trưng huấn luyện.
2. Thống kê độ phổ biến/tỷ lệ chuyển đổi/điểm đánh giá của món ăn chỉ tính trên tập `train.csv`.
3. Đặc trưng lịch sử cá nhân của khách tại phiên s (thời điểm t_s) chỉ được tổng hợp từ các món
   khách đã `dat_mon` ở các phiên xảy ra TRƯỚC t_s (t < t_s), không bao giờ gộp phiên hiện tại.
4. So sánh 3 thuật toán:
   - Logistic Regression (Baseline tuyến tính, dễ diễn giải trọng số)
   - Random Forest (Tập hợp cây quyết định Bagging)
   - HistGradientBoosting (Gradient Boosted Decision Trees dạng Histogram - tương đương LightGBM)
5. Tinh chỉnh siêu tham số trên `val.csv`, chỉ chấm điểm trên `test.csv` đúng 1 lần cuối cùng.
6. Đo đầy đủ:
   - Classification metrics: ROC-AUC, PR-AUC (Average Precision), F1-score
   - Ranking metrics (K = 3, 5): Precision@K, Recall@K, NDCG@K (cả Re-ranking & Full-Menu 33 món,
     so sánh với Popularity Baseline và tách riêng nhóm Returning Users vs Cold-Start Users).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    precision_recall_curve,
    roc_auc_score,
)
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SEED = 42
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MODELS_DIR = BASE_DIR / "models"


NUMERIC_FEATURES = [
    "gia_tram_nghin",
    "khau_phan",
    "phu_hop_do_uong",
    "so_nguoi",
    "gio_an",
    "cuoi_tuan",
    "ty_le_khau_phan_ban",
    "dish_train_order_rate",
    "dish_train_popularity",
    "dish_train_avg_rating",
    "user_is_cold_start",
    "user_past_orders_log",
    "user_vi_affinity",
    "user_nhom_mon_affinity",
    "user_muc_gia_affinity",
    "user_nhom_nl_affinity",
    "user_exact_dish_affinity",
    "user_price_diff_norm",
]

CATEGORICAL_FEATURES = [
    "loai",
    "nhom_mon",
    "nhom_nguyen_lieu",
    "vi",
    "muc_gia",
    "khung_gio",
]


def get_khung_gio(hour: int) -> str:
    if hour < 14:
        return "trua"
    if hour < 17:
        return "chieu"
    return "toi"


def compute_dish_priors_from_train(
    train_df: pd.DataFrame, menu_df: pd.DataFrame
) -> dict[int, dict[str, float]]:
    """Chỉ dùng tập train.csv để tính thống kê gốc của từng món ăn (chống leakage)."""
    pair_orders = (
        train_df.assign(is_order=(train_df["hanh_dong"] == "dat_mon").astype(int))
        .groupby(["session_id", "mon_an_id"], as_index=False)["is_order"]
        .max()
    )
    global_rate = float(pair_orders["is_order"].mean())

    stats_by_item = pair_orders.groupby("mon_an_id")["is_order"].agg(["count", "sum"])
    max_orders = float(stats_by_item["sum"].max()) if len(stats_by_item) else 1.0

    ratings_only = train_df[train_df["hanh_dong"] == "danh_gia"].dropna(subset=["diem_danh_gia"])
    global_rating = float(ratings_only["diem_danh_gia"].mean()) if len(ratings_only) else 4.0
    rating_stats = ratings_only.groupby("mon_an_id")["diem_danh_gia"].agg(["count", "mean"])

    priors: dict[int, dict[str, float]] = {}
    for mid in menu_df["mon_an_id"].astype(int).tolist():
        cnt = float(stats_by_item.loc[mid, "count"]) if mid in stats_by_item.index else 0.0
        orders = float(stats_by_item.loc[mid, "sum"]) if mid in stats_by_item.index else 0.0
        # Làm trơn Laplace/Bayesian với m = 5
        smoothed_rate = (orders + 5.0 * global_rate) / (cnt + 5.0)
        pop = orders / max(max_orders, 1.0)

        r_cnt = float(rating_stats.loc[mid, "count"]) if mid in rating_stats.index else 0.0
        r_mean = float(rating_stats.loc[mid, "mean"]) if mid in rating_stats.index else global_rating
        smoothed_rating = (r_cnt * r_mean + 3.0 * global_rating) / (r_cnt + 3.0)

        priors[mid] = {
            "dish_train_order_rate": round(smoothed_rate, 6),
            "dish_train_popularity": round(pop, 6),
            "dish_train_avg_rating": round(smoothed_rating, 6),
        }
    return priors


def extract_session_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """Lấy thông tin ngữ cảnh đầu phiên cho mỗi session_id."""
    tmp = df.copy()
    tmp["dt"] = pd.to_datetime(tmp["thoi_gian"])
    meta = (
        tmp.groupby("session_id", as_index=False)
        .agg(
            user_id=("user_id", "first"),
            session_start=("dt", "min"),
            so_nguoi=("so_nguoi", "first"),
        )
        .sort_values("session_start")
        .reset_index(drop=True)
    )
    meta["gio_an"] = meta["session_start"].dt.hour.astype(int)
    meta["cuoi_tuan"] = (meta["session_start"].dt.day_of_week >= 5).astype(int)
    meta["khung_gio"] = meta["gio_an"].apply(get_khung_gio)
    return meta


def build_chronological_user_histories(
    all_interactions: pd.DataFrame,
) -> tuple[dict[int, list[int]], dict[int, list[int]]]:
    """
    Với mỗi session_id s của user u tại thời điểm t_s, trả về danh sách mon_an_id
    mà user u đã `dat_mon` ở các phiên TRƯỚC ĐÓ (t < t_s).
    Đồng thời trả về lịch sử đặt món đầy đủ từ tập train cho từng user để phục vụ suy luận online.
    """
    meta = extract_session_metadata(all_interactions)
    ordered_rows = all_interactions[all_interactions["hanh_dong"] == "dat_mon"]
    orders_by_session: dict[int, list[int]] = (
        ordered_rows.groupby("session_id")["mon_an_id"]
        .apply(lambda s: [int(x) for x in s.tolist()])
        .to_dict()
    )

    history_before_session: dict[int, list[int]] = {}
    running_user_orders: dict[int, list[int]] = {}

    # Duyệt theo đúng thứ tự thời gian tăng dần
    for row in meta.itertuples(index=False):
        sid = int(row.session_id)
        uid = int(row.user_id)
        past_list = list(running_user_orders.get(uid, []))
        history_before_session[sid] = past_list

        # Sau khi ghi nhận lịch sử TRƯỚC phiên sid, mới cập nhật đơn đặt của phiên sid cho các phiên tương lai
        curr_orders = orders_by_session.get(sid, [])
        if curr_orders:
            running_user_orders.setdefault(uid, []).extend(curr_orders)

    return history_before_session, running_user_orders


def compute_user_profile_stats(
    past_dish_ids: list[int], menu_lookup: dict[int, dict[str, Any]]
) -> dict[str, Any]:
    """Tổng hợp hồ sơ sở thích từ danh sách ID món khách từng đặt trong quá khứ."""
    valid = [mid for mid in past_dish_ids if mid in menu_lookup]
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
        m = menu_lookup[mid]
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


def make_feature_row(
    dish: dict[str, Any],
    prior: dict[str, float],
    user_prof: dict[str, Any],
    so_nguoi: int,
    gio_an: int,
    cuoi_tuan: int,
    khung_gio: str,
) -> dict[str, Any]:
    """Tạo đúng 1 vector đặc trưng cho cặp (ngữ cảnh khách/phiên, món ăn)."""
    mid = int(dish["mon_an_id"])
    gia = float(dish["gia"])
    khau_phan = float(dish["khau_phan"])
    n_past = user_prof["n"]

    if n_past > 0:
        vi_aff = user_prof["vi_counts"].get(dish["vi"], 0) / n_past
        nhom_aff = user_prof["nhom_mon_counts"].get(dish["nhom_mon"], 0) / n_past
        gia_aff = user_prof["muc_gia_counts"].get(dish["muc_gia"], 0) / n_past
        nl_aff = user_prof["nhom_nl_counts"].get(dish["nhom_nguyen_lieu"], 0) / n_past
        exact_aff = user_prof["dish_counts"].get(mid, 0) / n_past
        price_diff = (gia - user_prof["mean_gia"]) / 200000.0
    else:
        vi_aff = 0.0
        nhom_aff = 0.0
        gia_aff = 0.0
        nl_aff = 0.0
        exact_aff = 0.0
        price_diff = 0.0

    safe_party = max(int(so_nguoi), 1)
    return {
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
        "user_is_cold_start": user_prof["is_cold_start"],
        "user_past_orders_log": user_prof["past_orders_log"],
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


def build_classification_dataframe(
    split_df: pd.DataFrame,
    menu_lookup: dict[int, dict[str, Any]],
    dish_priors: dict[int, dict[str, float]],
    history_before_session: dict[int, list[int]],
) -> pd.DataFrame:
    """Biến đổi tập tương tác (train/val/test) thành bảng mẫu (session_id, mon_an_id) có nhãn y in {0, 1}."""
    session_meta = extract_session_metadata(split_df).set_index("session_id")
    pairs = (
        split_df.assign(label=(split_df["hanh_dong"] == "dat_mon").astype(int))
        .groupby(["session_id", "mon_an_id"], as_index=False)["label"]
        .max()
    )

    records: list[dict[str, Any]] = []
    # Cache user profile per session_id
    prof_cache: dict[int, dict[str, Any]] = {}

    for row in pairs.itertuples(index=False):
        sid = int(row.session_id)
        mid = int(row.mon_an_id)
        if sid not in prof_cache:
            prof_cache[sid] = compute_user_profile_stats(
                history_before_session.get(sid, []), menu_lookup
            )
        s_meta = session_meta.loc[sid]
        feat = make_feature_row(
            dish=menu_lookup[mid],
            prior=dish_priors[mid],
            user_prof=prof_cache[sid],
            so_nguoi=int(s_meta["so_nguoi"]),
            gio_an=int(s_meta["gio_an"]),
            cuoi_tuan=int(s_meta["cuoi_tuan"]),
            khung_gio=str(s_meta["khung_gio"]),
        )
        feat["session_id"] = sid
        feat["user_id"] = int(s_meta["user_id"])
        feat["mon_an_id"] = mid
        feat["label"] = int(row.label)
        records.append(feat)

    return pd.DataFrame(records)


def precision_recall_ndcg_at_k(
    ranked_ids: list[int], truth_ids: set[int], k: int
) -> tuple[float, float, float]:
    if not truth_ids or k <= 0:
        return 0.0, 0.0, 0.0
    top_k = ranked_ids[:k]
    hits = [1 if mid in truth_ids else 0 for mid in top_k]
    n_hits = sum(hits)
    prec = n_hits / k
    rec = n_hits / len(truth_ids)
    dcg = sum(h / np.log2(idx + 2) for idx, h in enumerate(hits))
    ideal = [1] * min(len(truth_ids), k)
    idcg = sum(h / np.log2(idx + 2) for idx, h in enumerate(ideal))
    ndcg = (dcg / idcg) if idcg > 0 else 0.0
    return float(prec), float(rec), float(ndcg)


def best_f1_threshold(y_true: np.ndarray, probs: np.ndarray) -> float:
    precisions, recalls, thresholds = precision_recall_curve(y_true, probs)
    if len(thresholds) == 0:
        return 0.5
    f1s = (2 * precisions[:-1] * recalls[:-1]) / np.maximum(
        precisions[:-1] + recalls[:-1], 1e-9
    )
    best_idx = int(np.argmax(f1s))
    return float(thresholds[best_idx])


def evaluate_classification_and_ranking(
    model: Pipeline,
    cls_df: pd.DataFrame,
    raw_split_df: pd.DataFrame,
    menu_lookup: dict[int, dict[str, Any]],
    dish_priors: dict[int, dict[str, float]],
    history_before_session: dict[int, list[int]],
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Đánh giá toàn diện cả Classification (ROC-AUC, PR-AUC, F1) và Ranking (Top-3, Top-5)."""
    X = cls_df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y = cls_df["label"].to_numpy(dtype=int)
    probs = model.predict_proba(X)[:, 1]
    preds = (probs >= threshold).astype(int)

    roc_auc = float(roc_auc_score(y, probs))
    pr_auc = float(average_precision_score(y, probs))
    f1_opt = float(f1_score(y, preds))
    f1_05 = float(f1_score(y, (probs >= 0.5).astype(int)))

    # 1. Session Candidate Re-ranking (xếp hạng các món khách đã xem trong phiên)
    eval_view = cls_df[["session_id", "mon_an_id", "label"]].copy()
    eval_view["prob"] = probs
    rerank_metrics = {3: [], 5: []}
    for _, grp in eval_view.groupby("session_id"):
        truth = set(grp.loc[grp["label"] == 1, "mon_an_id"].astype(int).tolist())
        if not truth:
            continue
        ranked = grp.sort_values("prob", ascending=False)["mon_an_id"].astype(int).tolist()
        for k in (3, 5):
            rerank_metrics[k].append(precision_recall_ndcg_at_k(ranked, truth, k))

    # 2. Full-Menu Top-K Recommendation (chấm xác suất toàn bộ 33 món cho mỗi phiên test)
    session_meta = extract_session_metadata(raw_split_df)
    ordered_in_split = (
        raw_split_df[raw_split_df["hanh_dong"] == "dat_mon"]
        .groupby("session_id")["mon_an_id"]
        .apply(lambda s: set(int(x) for x in s.tolist()))
        .to_dict()
    )

    all_item_ids = sorted(menu_lookup.keys())
    full_rows: list[dict[str, Any]] = []
    session_order: list[tuple[int, bool]] = []

    for row in session_meta.itertuples(index=False):
        sid = int(row.session_id)
        truth = ordered_in_split.get(sid, set())
        if not truth:
            continue
        u_prof = compute_user_profile_stats(history_before_session.get(sid, []), menu_lookup)
        is_cold = u_prof["n"] == 0
        session_order.append((sid, is_cold))
        for mid in all_item_ids:
            feat = make_feature_row(
                dish=menu_lookup[mid],
                prior=dish_priors[mid],
                user_prof=u_prof,
                so_nguoi=int(row.so_nguoi),
                gio_an=int(row.gio_an),
                cuoi_tuan=int(row.cuoi_tuan),
                khung_gio=str(row.khung_gio),
            )
            feat["session_id"] = sid
            feat["mon_an_id"] = mid
            full_rows.append(feat)

    full_df = pd.DataFrame(full_rows)
    full_probs = model.predict_proba(full_df[NUMERIC_FEATURES + CATEGORICAL_FEATURES])[:, 1]
    full_df["prob"] = full_probs

    full_metrics = {3: [], 5: []}
    cold_ndcg5: list[float] = []
    warm_ndcg5: list[float] = []

    probs_by_sid = {sid: grp for sid, grp in full_df.groupby("session_id")}
    for sid, is_cold in session_order:
        grp = probs_by_sid[sid]
        truth = ordered_in_split[sid]
        ranked = grp.sort_values("prob", ascending=False)["mon_an_id"].astype(int).tolist()
        for k in (3, 5):
            m_k = precision_recall_ndcg_at_k(ranked, truth, k)
            full_metrics[k].append(m_k)
            if k == 5:
                if is_cold:
                    cold_ndcg5.append(m_k[2])
                else:
                    warm_ndcg5.append(m_k[2])

    def avg_triples(triples: list[tuple[float, float, float]]) -> dict[str, float]:
        arr = np.array(triples, dtype=float)
        return {
            "precision": round(float(arr[:, 0].mean()), 4),
            "recall": round(float(arr[:, 1].mean()), 4),
            "ndcg": round(float(arr[:, 2].mean()), 4),
        }

    return {
        "roc_auc": round(roc_auc, 4),
        "pr_auc": round(pr_auc, 4),
        "f1_at_05": round(f1_05, 4),
        "f1_tuned": round(f1_opt, 4),
        "threshold": round(threshold, 4),
        "rerank_top3": avg_triples(rerank_metrics[3]),
        "rerank_top5": avg_triples(rerank_metrics[5]),
        "full_menu_top3": avg_triples(full_metrics[3]),
        "full_menu_top5": avg_triples(full_metrics[5]),
        "warm_users_ndcg5": round(float(np.mean(warm_ndcg5)) if warm_ndcg5 else 0.0, 4),
        "cold_start_ndcg5": round(float(np.mean(cold_ndcg5)) if cold_ndcg5 else 0.0, 4),
    }


def evaluate_popularity_baseline(
    raw_split_df: pd.DataFrame, dish_priors: dict[int, dict[str, float]]
) -> dict[str, Any]:
    """Baseline xếp hạng cố định theo độ phổ biến món ăn trên tập train."""
    ranked_pop = [
        mid
        for mid, _ in sorted(
            dish_priors.items(),
            key=lambda kv: (kv[1]["dish_train_popularity"], kv[1]["dish_train_order_rate"]),
            reverse=True,
        )
    ]
    ordered_in_split = (
        raw_split_df[raw_split_df["hanh_dong"] == "dat_mon"]
        .groupby("session_id")["mon_an_id"]
        .apply(lambda s: set(int(x) for x in s.tolist()))
        .to_dict()
    )
    m3, m5 = [], []
    for truth in ordered_in_split.values():
        if not truth:
            continue
        m3.append(precision_recall_ndcg_at_k(ranked_pop, truth, 3))
        m5.append(precision_recall_ndcg_at_k(ranked_pop, truth, 5))

    arr3 = np.array(m3, dtype=float)
    arr5 = np.array(m5, dtype=float)
    return {
        "full_menu_top3": {
            "precision": round(float(arr3[:, 0].mean()), 4),
            "recall": round(float(arr3[:, 1].mean()), 4),
            "ndcg": round(float(arr3[:, 2].mean()), 4),
        },
        "full_menu_top5": {
            "precision": round(float(arr5[:, 0].mean()), 4),
            "recall": round(float(arr5[:, 1].mean()), 4),
            "ndcg": round(float(arr5[:, 2].mean()), 4),
        },
    }


def build_item_similarity_matrices(
    train_df: pd.DataFrame, menu_df: pd.DataFrame
) -> tuple[np.ndarray, np.ndarray]:
    """
    Tính ma trận tương đồng món-món từ tập train.csv để phục vụ tình huống A
    (/recommend/items - gợi ý món gọi kèm với các món đang có trong giỏ hàng):
    1. Content similarity trên thuộc tính món ăn.
    2. Co-order similarity (Item-Item Cosine trên ma trận Session-Item của train.csv).
    """
    item_ids = menu_df["mon_an_id"].astype(int).tolist()
    ohe = OneHotEncoder(sparse_output=False, handle_unknown="ignore")
    cat_mat = ohe.fit_transform(
        menu_df[["loai", "nhom_mon", "nhom_nguyen_lieu", "vi", "muc_gia"]]
    )
    content_sim = cosine_similarity(cat_mat)
    np.fill_diagonal(content_sim, 0.0)

    train_orders = train_df[train_df["hanh_dong"] == "dat_mon"]
    piv = train_orders.pivot_table(
        index="session_id",
        columns="mon_an_id",
        values="so_luong",
        aggfunc="sum",
        fill_value=0.0,
    ).reindex(columns=item_ids, fill_value=0.0)
    mat = np.log1p(piv.to_numpy(dtype=float))
    item_cf_sim = cosine_similarity(mat.T)
    np.fill_diagonal(item_cf_sim, 0.0)
    return content_sim, item_cf_sim


def make_preprocessor(scale_numeric: bool = True) -> ColumnTransformer:
    num_trans = StandardScaler() if scale_numeric else "passthrough"
    return ColumnTransformer(
        transformers=[
            ("num", num_trans, NUMERIC_FEATURES),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                CATEGORICAL_FEATURES,
            ),
        ]
    )


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    menu_df = (
        pd.read_csv(DATA_DIR / "mon_an_features.csv")
        .sort_values("mon_an_id")
        .reset_index(drop=True)
    )
    train_raw = pd.read_csv(DATA_DIR / "train.csv")
    val_raw = pd.read_csv(DATA_DIR / "val.csv")
    test_raw = pd.read_csv(DATA_DIR / "test.csv")
    full_raw = pd.concat([train_raw, val_raw, test_raw], ignore_index=True)

    menu_lookup: dict[int, dict[str, Any]] = {
        int(row["mon_an_id"]): row.to_dict() for _, row in menu_df.iterrows()
    }

    # 1. Thống kê món ăn chỉ tính từ tập train
    dish_priors = compute_dish_priors_from_train(train_raw, menu_df)

    # 2. Lịch sử khách hàng theo thời gian thực (chỉ lấy các phiên t < t_current)
    history_before_session, _ = build_chronological_user_histories(full_raw)

    # Lịch sử khách tính riêng trên tập train để phục vụ API online cho user_id giả lập 1..300
    _, train_user_orders = build_chronological_user_histories(train_raw)

    # 3. Xây dựng bảng đặc trưng X, nhãn y cho Train / Val / Test
    train_cls = build_classification_dataframe(
        train_raw, menu_lookup, dish_priors, history_before_session
    )
    val_cls = build_classification_dataframe(
        val_raw, menu_lookup, dish_priors, history_before_session
    )
    test_cls = build_classification_dataframe(
        test_raw, menu_lookup, dish_priors, history_before_session
    )

    X_train = train_cls[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y_train = train_cls["label"].to_numpy(dtype=int)
    X_val = val_cls[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y_val = val_cls["label"].to_numpy(dtype=int)

    print(f"Kích thước tập mẫu phân lớp: Train={len(train_cls)}, Val={len(val_cls)}, Test={len(test_cls)}")

    # 4. Huấn luyện & chọn siêu tham số trên tập Validation cho 3 thuật toán
    candidates: dict[str, list[tuple[str, Pipeline]]] = {
        "LogisticRegression": [
            (
                f"C={c}",
                Pipeline(
                    [
                        ("prep", make_preprocessor(scale_numeric=True)),
                        (
                            "clf",
                            LogisticRegression(
                                C=c, max_iter=1000, class_weight="balanced", random_state=SEED
                            ),
                        ),
                    ]
                ),
            )
            for c in (0.1, 0.5, 1.0, 2.0)
        ],
        "RandomForest": [
            (
                f"depth={d}_leaf={leaf}",
                Pipeline(
                    [
                        ("prep", make_preprocessor(scale_numeric=False)),
                        (
                            "clf",
                            RandomForestClassifier(
                                n_estimators=250,
                                max_depth=d,
                                min_samples_leaf=leaf,
                                class_weight="balanced_subsample",
                                random_state=SEED,
                                n_jobs=-1,
                            ),
                        ),
                    ]
                ),
            )
            for d, leaf in [(6, 10), (8, 8), (10, 5)]
        ],
        "HistGradientBoosting": [
            (
                f"lr={lr}_leaf={nodes}_min={msl}",
                Pipeline(
                    [
                        ("prep", make_preprocessor(scale_numeric=False)),
                        (
                            "clf",
                            HistGradientBoostingClassifier(
                                learning_rate=lr,
                                max_iter=200,
                                max_leaf_nodes=nodes,
                                min_samples_leaf=msl,
                                l2_regularization=1.0,
                                random_state=SEED,
                            ),
                        ),
                    ]
                ),
            )
            for lr, nodes, msl in [(0.03, 15, 25), (0.05, 15, 20), (0.05, 31, 20), (0.08, 15, 30)]
        ],
    }

    best_models_per_family: dict[str, tuple[str, Pipeline, float, dict[str, Any]]] = {}
    for family, configs in candidates.items():
        best_auc = -1.0
        best_entry = None
        for cfg_name, pipe in configs:
            pipe.fit(X_train, y_train)
            val_probs = pipe.predict_proba(X_val)[:, 1]
            val_auc = float(roc_auc_score(y_val, val_probs))
            if val_auc > best_auc:
                best_auc = val_auc
                thr = best_f1_threshold(y_val, val_probs)
                val_report = evaluate_classification_and_ranking(
                    pipe, val_cls, val_raw, menu_lookup, dish_priors, history_before_session, thr
                )
                best_entry = (cfg_name, pipe, thr, val_report)
        assert best_entry is not None
        best_models_per_family[family] = best_entry
        print(
            f"[VAL] {family:22s} ({best_entry[0]:20s}) | "
            f"ROC-AUC={best_entry[3]['roc_auc']:.4f} | PR-AUC={best_entry[3]['pr_auc']:.4f} | "
            f"F1={best_entry[3]['f1_tuned']:.4f} | FullMenu NDCG@5={best_entry[3]['full_menu_top5']['ndcg']:.4f}"
        )

    # Chọn mô hình chiến thắng dựa trên ROC-AUC + PR-AUC trên tập Validation
    winner_family = max(
        best_models_per_family.keys(),
        key=lambda k: (
            best_models_per_family[k][3]["roc_auc"]
            + best_models_per_family[k][3]["pr_auc"]
        ),
    )
    winner_cfg, winner_model, winner_thr, _ = best_models_per_family[winner_family]
    print(f"\n==> Mô hình tốt nhất trên Validation: {winner_family} ({winner_cfg})")

    # 5. Đánh giá 1 lần cuối cùng trên tập TEST (164 sessions độc lập)
    pop_test_report = evaluate_popularity_baseline(test_raw, dish_priors)
    test_reports: dict[str, Any] = {"PopularityBaseline": pop_test_report}
    val_reports: dict[str, Any] = {}

    print("\n================ KẾT QUẢ TRÊN TẬP TEST (164 SESSIONS) ================")
    print(
        f"{'Model':24s} | {'ROC-AUC':7s} | {'PR-AUC':7s} | {'F1':7s} | "
        f"{'P@3':6s} | {'R@3':6s} | {'NDCG@3':6s} | {'P@5':6s} | {'R@5':6s} | {'NDCG@5':6s}"
    )
    print("-" * 102)
    print(
        f"{'Popularity Baseline':24s} | {'  N/A  ':7s} | {'  N/A  ':7s} | {'  N/A  ':7s} | "
        f"{pop_test_report['full_menu_top3']['precision']:6.4f} | "
        f"{pop_test_report['full_menu_top3']['recall']:6.4f} | "
        f"{pop_test_report['full_menu_top3']['ndcg']:6.4f} | "
        f"{pop_test_report['full_menu_top5']['precision']:6.4f} | "
        f"{pop_test_report['full_menu_top5']['recall']:6.4f} | "
        f"{pop_test_report['full_menu_top5']['ndcg']:6.4f}"
    )

    for family, (cfg_name, pipe, thr, val_rep) in best_models_per_family.items():
        val_reports[family] = {"best_params": cfg_name, **val_rep}
        t_rep = evaluate_classification_and_ranking(
            pipe, test_cls, test_raw, menu_lookup, dish_priors, history_before_session, thr
        )
        test_reports[family] = {"best_params": cfg_name, **t_rep}
        print(
            f"{family:24s} | {t_rep['roc_auc']:7.4f} | {t_rep['pr_auc']:7.4f} | {t_rep['f1_tuned']:7.4f} | "
            f"{t_rep['full_menu_top3']['precision']:6.4f} | "
            f"{t_rep['full_menu_top3']['recall']:6.4f} | "
            f"{t_rep['full_menu_top3']['ndcg']:6.4f} | "
            f"{t_rep['full_menu_top5']['precision']:6.4f} | "
            f"{t_rep['full_menu_top5']['recall']:6.4f} | "
            f"{t_rep['full_menu_top5']['ndcg']:6.4f}"
        )

    w_test = test_reports[winner_family]
    print(
        f"\nChi tiết {winner_family} trên Test:"
        f"\n  - Re-ranking trong phiên: NDCG@3={w_test['rerank_top3']['ndcg']:.4f}, NDCG@5={w_test['rerank_top5']['ndcg']:.4f}"
        f"\n  - Returning Users NDCG@5={w_test['warm_users_ndcg5']:.4f} | Cold-Start Users NDCG@5={w_test['cold_start_ndcg5']:.4f}"
    )

    # 6. Lưu artifact đầy đủ cho FastAPI & Chatbot Selector
    content_sim, item_cf_sim = build_item_similarity_matrices(train_raw, menu_df)
    item_ids = menu_df["mon_an_id"].astype(int).tolist()

    bundle = {
        "winner_name": winner_family,
        "winner_params": winner_cfg,
        "threshold": winner_thr,
        "model": winner_model,
        "logistic_baseline": best_models_per_family["LogisticRegression"][1],
        "numeric_features": NUMERIC_FEATURES,
        "categorical_features": CATEGORICAL_FEATURES,
        "item_ids": item_ids,
        "menu_lookup": menu_lookup,
        "dish_priors": dish_priors,
        "train_user_orders": {str(k): v for k, v in train_user_orders.items()},
        "content_sim": content_sim.tolist(),
        "item_cf_sim": item_cf_sim.tolist(),
        "validation_metrics": val_reports,
        "test_metrics": test_reports,
    }

    model_path = MODELS_DIR / "dish_classifier_bundle.joblib"
    joblib.dump(bundle, model_path)

    metrics_path = MODELS_DIR / "evaluation_metrics.json"
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "dataset_summary": {
                    "total_interactions": len(full_raw),
                    "total_sessions": int(full_raw["session_id"].nunique()),
                    "total_users": int(full_raw["user_id"].nunique()),
                    "train_sessions": int(train_raw["session_id"].nunique()),
                    "val_sessions": int(val_raw["session_id"].nunique()),
                    "test_sessions": int(test_raw["session_id"].nunique()),
                    "train_pairs": len(train_cls),
                    "val_pairs": len(val_cls),
                    "test_pairs": len(test_cls),
                },
                "winner_model": winner_family,
                "winner_params": winner_cfg,
                "validation": val_reports,
                "test": test_reports,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    print(f"\nĐã lưu model phân lớp tại: {model_path}")
    print(f"Đã lưu báo cáo đánh giá tại: {metrics_path}")


if __name__ == "__main__":
    main()
