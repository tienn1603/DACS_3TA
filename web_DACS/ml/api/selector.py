"""
Module 2 của Chatbot 3 module: SELECTOR (100% Python Code + Mô hình Phân lớp đã train).

Nguyên tắc thiết kế (theo đặc tả mục 10):
- LLM KHÔNG BAO GIỜ tự chọn món, không tự nhân số lượng, không tự cộng tiền.
- Selector nhận JSON có cấu trúc từ Parser (đã qua Pydantic validate):
  1. Lọc cứng các điều kiện bắt buộc: dị ứng/nguyên liệu kiêng, vị không thích,
     giá tối đa mỗi món (nếu có), và nhóm món cần lấy (chỉ tráng miệng, chỉ đồ uống,
     hoặc mâm bàn đầy đủ món chính + đồ uống + tráng miệng).
  2. Lấy điểm xác suất đặt món P(dat_mon = 1) từ mô hình phân lớp `DishClassifierRecommender`,
     cộng thưởng nhẹ cho món khớp đúng vị/nguyên liệu/nhóm món khách yêu cầu hoặc
     phối vị hài hòa với các món đã gợi ý ở lượt trước (`ngu_canh_mon_truoc`).
  3. Quy đổi khẩu phần (`khau_phan`) theo `so_nguoi`:
     - Đồ uống (`khau_phan = 1`): đủ số phần cho `so_nguoi` (có thể chia đều 1-2 loại đồ uống).
     - Tráng miệng: tính số phần vừa đủ `so_nguoi` dựa trên `khau_phan` từng món (VD đĩa trái cây 3 người, bánh flan/panna cotta 1 người).
     - Món ăn chính/khai vị/món phụ: đa dạng nhiều nhóm món (`khai_vi_goi`, `hai_san_nuong`,
       `hai_san_hap`, `hai_san_xao_rang`, `lau_hai_san`, `mon_phu`), tự động tăng số đĩa
       hoặc số đầu món theo quy mô bàn (`so_nguoi`) và cân đối sát trong `ngan_sach_tong`!
  4. Tính toán chính xác `don_gia`, `so_luong`, `thanh_tien`, và `tong_tien` bằng Python 100%.
"""

from __future__ import annotations

import math
from typing import Any, Literal
from pydantic import BaseModel, Field

from recommender import DishClassifierRecommender


VALID_TASTES = {
    "beo",
    "cay",
    "chua_cay",
    "thanh",
    "ngot",
    "chua_ngot",
    "dam_da",
    "dang_nhe",
}

VALID_GROUPS = {
    "hai_san_nuong",
    "hai_san_hap",
    "hai_san_xao_rang",
    "lau_hai_san",
    "hai_san_song",
    "khai_vi_goi",
    "mon_phu",
    "trang_mieng",
    "nuoc_ep_tra",
    "do_uong_co_ga",
    "bia",
    "do_uong_tinh_khiet",
}

DRINK_GROUPS = {"nuoc_ep_tra", "do_uong_co_ga", "bia", "do_uong_tinh_khiet"}
DESSERT_GROUPS = {"trang_mieng"}
MAIN_FOOD_GROUPS = VALID_GROUPS - DRINK_GROUPS - DESSERT_GROUPS

# Từ điển ánh xạ từ khóa nguyên liệu chuẩn hóa -> tập giá trị khớp trên nguyen_lieu_chinh / nhom_nguyen_lieu
INGREDIENT_KEYWORDS: dict[str, set[str]] = {
    "tom": {"tom", "tom_hum", "com_hai_san", "hai_san_thap_cam"},
    "tom_hum": {"tom_hum"},
    "cua": {"cua", "mien_cua", "cua_ghe"},
    "ghe": {"ghe", "cua_ghe"},
    "muc": {"muc", "muc_bach_tuoc", "hai_san_thap_cam"},
    "bach_tuoc": {"bach_tuoc", "muc_bach_tuoc"},
    "hau": {"hau"},
    "oc": {"oc_huong"},
    "so_diep": {"so_diep"},
    "ngheu": {"ngheu"},
    "bao_ngu": {"bao_ngu"},
    "ca": {"ca", "ca_hoi", "ca_mu", "xoai_ca_sac", "rau_ca_ngu"},
    "bia": {"bia", "do_uong_co_con"},
    "nuoc_ngot": {"nuoc_ngot"},
    "tra": {"tra_dao", "tra_vai"},
    "trai_cay": {"trai_cay", "cam", "dua_hau"},
    "pho_mai": {"tom_hum", "hau"},  # Tôm hùm nướng phô mai, Hàu nướng phô mai
}


class ParsedChatIntent(BaseModel):
    """Schema JSON chuẩn giữa Module 1 (Parser) và Module 2 (Selector)."""

    la_hoi_mon: bool = Field(
        default=True,
        description="True nếu khách đang hỏi gợi ý món/thực đơn/giá; False nếu chỉ chào hỏi hoặc hỏi ngoài lề.",
    )
    so_nguoi: int | None = Field(
        default=None, ge=1, le=100, description="Số người ăn tại bàn nếu khách đề cập hoặc kế thừa từ lượt trước."
    )
    ngan_sach_tong: int | None = Field(
        default=None, ge=10000, description="Tổng ngân sách VNĐ cho cả bàn/bữa ăn (VD: '3000k' -> 3000000)."
    )
    gia_toi_da_moi_mon: int | None = Field(
        default=None, ge=10000, description="Giá trần VNĐ cho từng món lẻ (VD: 'món dưới 200k' -> 200000)."
    )
    vi_yeu_thich: list[str] = Field(
        default_factory=list,
        description="Danh sách vị khách thích trong: beo, cay, chua_cay, thanh, ngot, chua_ngot, dam_da, dang_nhe.",
    )
    vi_khong_thich: list[str] = Field(
        default_factory=list,
        description="Danh sách vị khách không ăn được / muốn tránh.",
    )
    nhom_mon_yeu_thich: list[str] = Field(
        default_factory=list,
        description="Các nhóm món khách nhắc cụ thể (hai_san_nuong, hai_san_hap, hai_san_xao_rang, lau_hai_san, hai_san_song, khai_vi_goi, mon_phu, trang_mieng, nuoc_ep_tra, do_uong_co_ga, bia, do_uong_tinh_khiet).",
    )
    nguyen_lieu_yeu_thich: list[str] = Field(
        default_factory=list,
        description="Nguyên liệu khách thích (tom, tom_hum, cua, ghe, muc, bach_tuoc, hau, oc, so_diep, ngheu, bao_ngu, ca, bia, tra, trai_cay, pho_mai...).",
    )
    nguyen_lieu_kieng: list[str] = Field(
        default_factory=list,
        description="Nguyên liệu khách dị ứng hoặc kiêng ăn.",
    )
    can_mon_chinh: bool = Field(
        default=True,
        description="True nếu khách cần gợi ý món ăn chính/khai vị/hải sản. False nếu khách CHỈ hỏi đồ uống hoặc CHỈ hỏi tráng miệng.",
    )
    can_do_uong: bool = Field(
        default=False,
        description="True nếu khách yêu cầu có đồ uống / nước / bia.",
    )
    can_trang_mieng: bool = Field(
        default=False,
        description="True nếu khách yêu cầu có món tráng miệng.",
    )
    kieu_goi_y: Literal["ban_day_du", "theo_nhom_cu_the", "goi_y_chung"] = Field(
        default="goi_y_chung",
        description="'ban_day_du' khi khách nhờ lên thực đơn/set cho bàn nhiều người; 'theo_nhom_cu_the' khi khách chỉ hỏi riêng 1 nhóm như tráng miệng hoặc đồ uống; 'goi_y_chung' cho các câu hỏi lẻ.",
    )
    ngu_canh_mon_truoc: list[int] = Field(
        default_factory=list,
        description="Danh sách mon_an_id từ lượt hội thoại liền trước để phối món ăn ý (VD chọn tráng miệng/đồ uống hợp món trước).",
    )


class SelectedDishItem(BaseModel):
    mon_an_id: int
    ten_mon: str
    loai: str
    nhom_mon: str
    vi: str
    don_gia: int
    khau_phan: int
    so_luong: int = 1
    thanh_tien: int
    score: float
    ly_do: str


class SelectionResult(BaseModel):
    items: list[SelectedDishItem]
    tong_tien: int
    so_nguoi_ap_dung: int
    ngan_sach_tong: int | None = None
    trong_ngan_sach: bool = True
    ghi_chu_chon_mon: str = ""


def _dish_matches_ingredient(dish: dict[str, Any], token: str) -> bool:
    t = token.strip().lower()
    raw_nl = str(dish.get("nguyen_lieu_chinh", "")).lower()
    grp_nl = str(dish.get("nhom_nguyen_lieu", "")).lower()
    ten_lower = str(dish.get("ten_mon", "")).lower()

    if t in INGREDIENT_KEYWORDS:
        targets = INGREDIENT_KEYWORDS[t]
        if raw_nl in targets or grp_nl in targets:
            return True
    if t and (t == raw_nl or t == grp_nl or t in raw_nl.split("_")):
        return True
    if t == "pho_mai" and "phô mai" in ten_lower:
        return True
    return False


def _pairing_bonus_with_context(
    dish: dict[str, Any], context_dishes: list[dict[str, Any]]
) -> tuple[float, str | None]:
    """
    Tính điểm thưởng ẩm thực khi khách hỏi món nối tiếp (VD: tráng miệng hoặc đồ uống
    phù hợp với các món hải sản vừa được gợi ý ở lượt trước).
    """
    if not context_dishes:
        return 0.0, None

    ctx_tastes = {str(d["vi"]) for d in context_dishes}
    ctx_groups = {str(d["nhom_mon"]) for d in context_dishes}
    has_rich_or_spicy = bool(ctx_tastes & {"beo", "cay", "chua_cay"})
    has_grill_or_hotpot = bool(ctx_groups & {"hai_san_nuong", "lau_hai_san", "hai_san_xao_rang"})

    nhom = str(dish["nhom_mon"])
    vi = str(dish["vi"])

    if nhom == "trang_mieng":
        if has_rich_or_spicy and vi in ("chua_ngot", "thanh"):
            return 0.22, "Vị thanh mát/chua ngọt cân bằng hoàn hảo sau các món hải sản đậm vị & béo cay"
        if "thanh" in ctx_tastes and vi == "ngot":
            return 0.16, "Tráng miệng ngọt dịu khép lại bữa hải sản hấp thanh đạm rất tròn vị"
        return 0.10, "Tráng miệng nhẹ nhàng phù hợp dùng sau bữa hải sản"

    if dish["loai"] == "Drink":
        if has_grill_or_hotpot and nhom in ("nuoc_ep_tra", "bia"):
            if nhom == "nuoc_ep_tra":
                return 0.18, "Trà/nước trái cây tươi giúp giải ngấy cực tốt khi ăn đồ nướng và lẩu"
            return 0.14, "Bia mát lạnh rất hợp nhâm nhi cùng hải sản nướng & rang cay"
        if has_rich_or_spicy and vi in ("chua_ngot", "thanh"):
            return 0.15, "Đồ uống thanh mát cân bằng vị cay béo của món chính"

    return 0.0, None


def select_dishes(
    intent: ParsedChatIntent,
    recommender: DishClassifierRecommender,
    user_id: str | None = None,
    history_mon_an_ids: list[int] | None = None,
    cart_mon_an_ids: list[int] | None = None,
    default_top_k: int = 4,
) -> SelectionResult:
    """
    Hàm trung tâm của Module Selector:
    - Kết hợp xác suất từ model phân lớp đã train + bộ lọc cứng + cân đối khẩu phần & ngân sách.
    """
    if not intent.la_hoi_mon:
        return SelectionResult(
            items=[],
            tong_tien=0,
            so_nguoi_ap_dung=intent.so_nguoi or 2,
            ngan_sach_tong=intent.ngan_sach_tong,
            trong_ngan_sach=True,
            ghi_chu_chon_mon="Khách trò chuyện xã giao / hỏi thông tin chung, không yêu cầu chọn món.",
        )

    party_size = max(int(intent.so_nguoi or 2), 1)
    cart_set = set(cart_mon_an_ids or [])
    context_ids = [
        mid
        for mid in (intent.ngu_canh_mon_truoc or list(cart_set))
        if mid in recommender.menu_meta
    ]
    context_dishes = [recommender.menu_meta[mid] for mid in context_ids]

    # Chuẩn hóa cờ nhóm món: nếu khách chỉ đích danh nhóm tráng miệng hoặc đồ uống mà không nhắc món chính
    req_groups = {g for g in intent.nhom_mon_yeu_thich if g in VALID_GROUPS}
    can_main = intent.can_mon_chinh
    can_drink = intent.can_do_uong or bool(req_groups & DRINK_GROUPS)
    can_dessert = intent.can_trang_mieng or bool(req_groups & DESSERT_GROUPS)

    if req_groups and req_groups.issubset(DRINK_GROUPS | DESSERT_GROUPS) and intent.kieu_goi_y != "ban_day_du":
        if not (req_groups & MAIN_FOOD_GROUPS):
            can_main = False

    if not can_main and not can_drink and not can_dessert:
        can_main = True

    # 1. Chấm xác suất đặt món bằng model phân lớp đã train
    _, base_probs = recommender.predict_dish_probabilities(
        user_id=user_id,
        history_mon_an_ids=history_mon_an_ids,
        so_nguoi=party_size,
    )

    # 2. Lọc cứng dị ứng/nguyên liệu kiêng, vị tránh, món đã nằm trong giỏ, giá trần mỗi món
    avoid_nl = [x.strip().lower() for x in intent.nguyen_lieu_kieng if x.strip()]
    avoid_vi = {x.strip().lower() for x in intent.vi_khong_thich if x.strip()}
    like_nl = [x.strip().lower() for x in intent.nguyen_lieu_yeu_thich if x.strip()]
    like_vi = {x.strip().lower() for x in intent.vi_yeu_thich if x.strip()}

    candidates: dict[int, dict[str, Any]] = {}
    reasons: dict[int, str] = {}
    scores: dict[int, float] = {}

    for mid in recommender.item_ids:
        if mid in cart_set:
            continue
        dish = recommender.menu_meta[mid]
        if avoid_nl and any(_dish_matches_ingredient(dish, tok) for tok in avoid_nl):
            continue
        if avoid_vi and str(dish["vi"]).lower() in avoid_vi:
            continue
        if intent.gia_toi_da_moi_mon and int(dish["gia"]) > intent.gia_toi_da_moi_mon:
            continue

        score = base_probs[mid]
        matched_tags: list[str] = []

        if like_vi and str(dish["vi"]) in like_vi:
            score += 0.20
            matched_tags.append(f"chuẩn vị {str(dish['vi']).replace('_', ' ')}")
        elif "cay" in like_vi and str(dish["vi"]) == "chua_cay":
            score += 0.14
            matched_tags.append("vị chua cay đậm đà")

        if req_groups and str(dish["nhom_mon"]) in req_groups:
            score += 0.22
            matched_tags.append("đúng nhóm món bạn tìm")

        if like_nl and any(_dish_matches_ingredient(dish, tok) for tok in like_nl):
            score += 0.24
            matched_tags.append("đúng nguyên liệu yêu thích")

        pair_bonus, pair_reason = _pairing_bonus_with_context(dish, context_dishes)
        score += pair_bonus

        candidates[mid] = dish
        scores[mid] = score
        if pair_reason and (not can_main):
            reasons[mid] = pair_reason
        elif matched_tags:
            reasons[mid] = f"Phù hợp yêu cầu ({', '.join(matched_tags)}) · AI {base_probs[mid]:.0%}"
        elif pair_reason:
            reasons[mid] = pair_reason
        else:
            reasons[mid] = f"Model phân lớp dự đoán hợp khẩu vị ({base_probs[mid]:.0%})"

    # Nếu giá trần mỗi món quá thấp khiến rỗng ứng viên -> nới lỏng giá trần để lấy các món rẻ nhất
    relaxed_price_cap = False
    if not candidates and intent.gia_toi_da_moi_mon:
        relaxed_price_cap = True
        for mid in recommender.item_ids:
            if mid in cart_set:
                continue
            dish = recommender.menu_meta[mid]
            if avoid_nl and any(_dish_matches_ingredient(dish, tok) for tok in avoid_nl):
                continue
            candidates[mid] = dish
            scores[mid] = base_probs[mid] - (float(dish["gia"]) / 1_000_000.0)
            reasons[mid] = "Món có mức giá tiết kiệm nhất gần mức bạn tìm"

    def make_selected_item(mid: int, qty: int, custom_reason: str | None = None) -> SelectedDishItem:
        d = recommender.menu_meta[mid]
        unit_price = int(d["gia"])
        q = max(int(qty), 1)
        return SelectedDishItem(
            mon_an_id=mid,
            ten_mon=str(d["ten_mon"]),
            loai=str(d["loai"]),
            nhom_mon=str(d["nhom_mon"]),
            vi=str(d["vi"]),
            don_gia=unit_price,
            khau_phan=int(d.get("khau_phan", 2)),
            so_luong=q,
            thanh_tien=unit_price * q,
            score=round(scores.get(mid, base_probs.get(mid, 0.5)), 4),
            ly_do=custom_reason or reasons.get(mid, "Gợi ý từ hệ thống AI 3TA"),
        )

    main_pool = sorted(
        [m for m, d in candidates.items() if str(d["nhom_mon"]) in MAIN_FOOD_GROUPS],
        key=lambda m: scores[m],
        reverse=True,
    )
    dessert_pool = sorted(
        [m for m, d in candidates.items() if str(d["nhom_mon"]) in DESSERT_GROUPS],
        key=lambda m: scores[m],
        reverse=True,
    )
    drink_pool = sorted(
        [m for m, d in candidates.items() if str(d["nhom_mon"]) in DRINK_GROUPS],
        key=lambda m: scores[m],
        reverse=True,
    )
    # Nếu khách không nhắc đích danh "bia", ưu tiên nước trái cây / trà / nước ngọt cho bàn gia đình chung
    wants_beer = ("bia" in req_groups) or ("bia" in like_nl) or ("dang_nhe" in like_vi)
    if not wants_beer and len(drink_pool) > 2:
        non_beer = [m for m in drink_pool if str(candidates[m]["nhom_mon"]) != "bia"]
        beer_only = [m for m in drink_pool if str(candidates[m]["nhom_mon"]) == "bia"]
        if non_beer:
            drink_pool = non_beer + beer_only

    selected: list[SelectedDishItem] = []
    is_full_table = (
        intent.kieu_goi_y == "ban_day_du"
        or (can_main and (can_drink or can_dessert) and (intent.so_nguoi is not None or intent.ngan_sach_tong is not None))
        or (intent.so_nguoi is not None and intent.so_nguoi >= 4 and can_main)
    )

    # =========================================================================
    # TRƯỜNG HỢP 1: Khách CHỈ hỏi Tráng miệng và/hoặc Đồ uống (VD câu hỏi nối tiếp)
    # =========================================================================
    if not can_main:
        def _allocate_group_quantities(pool_ids: list[int], limit_n: int) -> list[tuple[int, int]]:
            chosen = pool_ids[: min(len(pool_ids), limit_n)]
            if not chosen:
                return []
            if not intent.so_nguoi:
                return [(m, 1) for m in chosen]
            # Chia tổng khẩu phần vừa khít cho party_size người để tổng tiền phản ánh đúng 1 lượt dùng
            rem_people = party_size
            alloc: list[tuple[int, int]] = []
            for idx_m, m in enumerate(chosen):
                kp = max(int(candidates[m].get("khau_phan", 1)), 1)
                slots_left = len(chosen) - idx_m
                target_people = max(1, round(rem_people / slots_left)) if slots_left > 1 else max(1, rem_people)
                q = max(1, math.ceil(target_people / kp))
                alloc.append((m, q))
                rem_people = max(0, rem_people - q * kp)
            return alloc

        if can_dessert and dessert_pool:
            limit_d = 3 if not can_drink else 2
            for mid, qty in _allocate_group_quantities(dessert_pool, limit_d):
                selected.append(make_selected_item(mid, qty))

        if can_drink and drink_pool:
            limit_dr = 3 if not can_dessert else 2
            for mid, qty in _allocate_group_quantities(drink_pool, limit_dr):
                selected.append(make_selected_item(mid, qty))

        total = sum(x.thanh_tien for x in selected)
        in_budget = True if not intent.ngan_sach_tong else (total <= intent.ngan_sach_tong)
        return SelectionResult(
            items=selected,
            tong_tien=total,
            so_nguoi_ap_dung=party_size,
            ngan_sach_tong=intent.ngan_sach_tong,
            trong_ngan_sach=in_budget,
            ghi_chu_chon_mon="Đã lọc đúng chuyên mục đồ uống/tráng miệng khách yêu cầu.",
        )

    # =========================================================================
    # TRƯỜNG HỢP 2: Lên thực đơn Bàn ăn đầy đủ / theo số người & ngân sách
    # =========================================================================
    if is_full_table:
        budget = intent.ngan_sach_tong
        chosen_drinks: list[SelectedDishItem] = []
        chosen_desserts: list[SelectedDishItem] = []

        # 2a. Chọn Đồ uống đủ cho party_size người
        if can_drink and drink_pool:
            if party_size >= 4 and len(drink_pool) >= 2:
                q1 = party_size // 2
                q2 = party_size - q1
                chosen_drinks = [
                    make_selected_item(
                        drink_pool[0],
                        q1,
                        f"Đồ uống giải khát ({q1} phần cho bàn {party_size} người)",
                    ),
                    make_selected_item(
                        drink_pool[1],
                        q2,
                        f"Đồ uống dùng kèm đa dạng lựa chọn ({q2} phần)",
                    ),
                ]
            else:
                chosen_drinks = [
                    make_selected_item(
                        drink_pool[0],
                        party_size,
                        f"Đồ uống đủ {party_size} phần cho cả bàn",
                    )
                ]

        # 2b. Chọn Tráng miệng đủ cho party_size người
        if can_dessert and dessert_pool:
            if party_size >= 4 and len(dessert_pool) >= 2:
                # Phối 1 đĩa trái cây (nếu có) + bánh tráng miệng, hoặc chia đôi 2 món tráng miệng top đầu
                d1, d2 = dessert_pool[0], dessert_pool[1]
                kp1 = max(int(candidates[d1].get("khau_phan", 1)), 1)
                kp2 = max(int(candidates[d2].get("khau_phan", 1)), 1)
                half = math.ceil(party_size / 2)
                q1 = max(1, math.ceil(half / kp1))
                rem = max(1, party_size - q1 * kp1)
                q2 = max(1, math.ceil(rem / kp2))
                chosen_desserts = [
                    make_selected_item(d1, q1, reasons.get(d1)),
                    make_selected_item(d2, q2, reasons.get(d2)),
                ]
            else:
                d1 = dessert_pool[0]
                kp1 = max(int(candidates[d1].get("khau_phan", 1)), 1)
                q1 = max(1, math.ceil(party_size / kp1))
                chosen_desserts = [make_selected_item(d1, q1, reasons.get(d1))]

        side_cost = sum(x.thanh_tien for x in chosen_drinks) + sum(x.thanh_tien for x in chosen_desserts)

        # Nếu ngân sách quá hẹp, rút gọn đồ uống/tráng miệng về phương án tiết kiệm nhất
        if budget and side_cost > int(budget * 0.35):
            if can_drink and drink_pool:
                cheapest_dr = min(drink_pool, key=lambda m: int(candidates[m]["gia"]))
                chosen_drinks = [make_selected_item(cheapest_dr, party_size)]
            if can_dessert and dessert_pool:
                cheapest_ds = min(
                    dessert_pool,
                    key=lambda m: int(candidates[m]["gia"]) * math.ceil(party_size / max(int(candidates[m].get("khau_phan", 1)), 1)),
                )
                kp_c = max(int(candidates[cheapest_ds].get("khau_phan", 1)), 1)
                chosen_desserts = [make_selected_item(cheapest_ds, max(1, math.ceil(party_size / kp_c)))]
            side_cost = sum(x.thanh_tien for x in chosen_drinks) + sum(x.thanh_tien for x in chosen_desserts)

        rem_budget = (budget - side_cost) if budget else None

        # 2c. Chọn hệ thống món chính đa dạng theo cấu trúc bàn tiệc Việt Nam:
        # Khai vị/Gỏi -> Hải sản nướng -> Hải sản hấp/sống -> Hải sản xào/rang -> Lẩu hải sản -> Món phụ chắc bụng
        course_order = [
            "khai_vi_goi",
            "hai_san_nuong",
            "hai_san_hap",
            "hai_san_xao_rang",
            "lau_hai_san",
            "mon_phu",
            "hai_san_song",
        ]
        # Nếu khách có chỉ định nhóm món chính yêu thích thì đưa lên đầu ưu tiên
        preferred_main_groups = [g for g in course_order if g in req_groups]
        other_main_groups = [g for g in course_order if g not in req_groups]
        ordered_courses = preferred_main_groups + other_main_groups

        target_num_dishes = min(max(3, party_size - 1), 6)  # VD: 2 người -> 3 món, 4 người -> 4 món, 6 người -> 5-6 món
        if budget and budget >= party_size * 420_000:
            target_num_dishes = min(max(target_num_dishes, 5), 6)

        chosen_main_qty: dict[int, int] = {}

        def current_main_cost() -> int:
            return sum(int(candidates[m]["gia"]) * q for m, q in chosen_main_qty.items())

        # Vòng 1: Chọn mỗi nhóm 1 món điểm cao nhất sao cho không vượt rem_budget
        for grp in ordered_courses:
            if len(chosen_main_qty) >= target_num_dishes:
                break
            grp_items = [m for m in main_pool if str(candidates[m]["nhom_mon"]) == grp and m not in chosen_main_qty]
            if not grp_items:
                continue
            for cand_mid in grp_items:
                kp = max(int(candidates[cand_mid].get("khau_phan", 2)), 1)
                # Với bàn đông (>= 6 người), món khẩu phần nhỏ (2 người) mặc định 2 đĩa nếu ngân sách thoải mái
                base_qty = 2 if (party_size >= 6 and kp <= 2 and (rem_budget is None or rem_budget >= 1_800_000)) else 1
                price_c = int(candidates[cand_mid]["gia"])

                if rem_budget is None:
                    chosen_main_qty[cand_mid] = base_qty
                    break
                if current_main_cost() + price_c * base_qty <= rem_budget:
                    chosen_main_qty[cand_mid] = base_qty
                    break
                if base_qty > 1 and current_main_cost() + price_c <= rem_budget:
                    chosen_main_qty[cand_mid] = 1
                    break

        # Vòng 2: Nếu vẫn còn thiếu số đầu món hoặc tổng tiền còn thấp hơn nhiều so với ngân sách khách mong muốn
        # (VD khách đặt ngân sách 3.000.000đ cho 6 người, muốn mâm cỗ đầy đặn xứng tầm ~85%-98% ngân sách):
        for cand_mid in main_pool:
            if cand_mid in chosen_main_qty:
                continue
            if len(chosen_main_qty) >= target_num_dishes:
                break
            price_c = int(candidates[cand_mid]["gia"])
            if rem_budget is None or current_main_cost() + price_c <= rem_budget:
                chosen_main_qty[cand_mid] = 1

        if rem_budget is not None and chosen_main_qty:
            # Nếu tổng cả bàn mới đạt < 82% ngân sách mục tiêu -> nâng khẩu phần (2 đĩa) cho các món chia bàn 6 người
            # hoặc bổ sung thêm 1 món đặc sản cao cấp để mâm tiệc đầy đặn đúng mức chi phí khách kỳ vọng ("khoảng tầm 3000k")
            target_min_spend = int(budget * 0.85)  # type: ignore[arg-type]
            # Bước A: Tăng số đĩa lên đủ khẩu phần `ceil(party_size / khau_phan)` cho các món ngon nhất
            for mid_exist in sorted(chosen_main_qty.keys(), key=lambda m: scores[m], reverse=True):
                if side_cost + current_main_cost() >= target_min_spend:
                    break
                kp = max(int(candidates[mid_exist].get("khau_phan", 2)), 1)
                ideal_qty = max(1, math.ceil(party_size / kp))
                while chosen_main_qty[mid_exist] < ideal_qty:
                    add_cost = int(candidates[mid_exist]["gia"])
                    if current_main_cost() + add_cost <= rem_budget:
                        chosen_main_qty[mid_exist] += 1
                    else:
                        break
                    if side_cost + current_main_cost() >= target_min_spend:
                        break

            # Bước B: Nếu vẫn dưới 85% ngân sách và số món chính < 6, thêm món đặc sản điểm cao tiếp theo
            for cand_mid in main_pool:
                if side_cost + current_main_cost() >= target_min_spend or len(chosen_main_qty) >= 6:
                    break
                if cand_mid in chosen_main_qty:
                    continue
                price_c = int(candidates[cand_mid]["gia"])
                if current_main_cost() + price_c <= rem_budget:
                    chosen_main_qty[cand_mid] = 1

        # Nếu ngân sách cực thấp đến mức chưa chọn nổi món chính nào -> lấy món chính rẻ nhất
        if not chosen_main_qty and main_pool:
            cheapest_main = min(main_pool, key=lambda m: int(candidates[m]["gia"]))
            chosen_main_qty[cheapest_main] = 1

        chosen_mains = [
            make_selected_item(
                m,
                q,
                f"{reasons[m]} ({q} phần cho bàn {party_size} người)" if q > 1 else reasons[m],
            )
            for m, q in chosen_main_qty.items()
        ]

        selected = chosen_mains + chosen_desserts + chosen_drinks
        total = sum(x.thanh_tien for x in selected)
        in_budget = True if not budget else (total <= budget)
        note = (
            f"Thực đơn đầy đủ cho {party_size} người: "
            f"{len(chosen_mains)} món ăn chính/khai vị"
            + (f", {len(chosen_desserts)} món tráng miệng" if chosen_desserts else "")
            + (f", {len(chosen_drinks)} loại đồ uống" if chosen_drinks else "")
            + f". Tổng cộng = {total:,}đ."
        )
        if relaxed_price_cap:
            note += " (Đã linh hoạt nới mức giá trần vì không có món nào thấp hơn mức giá yêu cầu)."
        if not in_budget:
            note += " (Ngân sách yêu cầu thấp hơn mức tối thiểu cho số lượng khách nên đã chọn phương án tiết kiệm nhất)."

        return SelectionResult(
            items=selected,
            tong_tien=total,
            so_nguoi_ap_dung=party_size,
            ngan_sach_tong=budget,
            trong_ngan_sach=in_budget,
            ghi_chu_chon_mon=note,
        )

    # =========================================================================
    # TRƯỜNG HỢP 3: Gợi ý món lẻ thông thường (VD: "món nướng cay", "món dưới 200k")
    # =========================================================================
    pool: list[int] = []
    if req_groups:
        exact_grp_pool = [m for m in candidates if str(candidates[m]["nhom_mon"]) in req_groups]
        pool.extend(sorted(exact_grp_pool, key=lambda m: scores[m], reverse=True))

    if len(pool) < default_top_k:
        extra_main = [m for m in main_pool if m not in pool]
        pool.extend(extra_main)

    picked_ids = pool[: max(1, default_top_k - (1 if can_drink else 0) - (1 if can_dessert else 0))]
    for mid in picked_ids:
        selected.append(make_selected_item(mid, 1))

    if can_dessert and dessert_pool:
        for mid in dessert_pool:
            if mid not in picked_ids:
                selected.append(make_selected_item(mid, 1))
                break

    if can_drink and drink_pool:
        for mid in drink_pool:
            if mid not in picked_ids:
                selected.append(make_selected_item(mid, 1))
                break

    # Kiểm soát tổng ngân sách nếu khách có đặt ngan_sach_tong cho câu hỏi lẻ
    if intent.ngan_sach_tong and selected:
        trimmed: list[SelectedDishItem] = []
        running = 0
        for item in selected:
            if running + item.thanh_tien <= intent.ngan_sach_tong:
                trimmed.append(item)
                running += item.thanh_tien
        if trimmed:
            selected = trimmed

    total = sum(x.thanh_tien for x in selected)
    in_budget = True if not intent.ngan_sach_tong else (total <= intent.ngan_sach_tong)
    note = "Đã chọn danh sách món khớp khẩu vị & xếp hạng theo xác suất đặt món của Model AI."
    if relaxed_price_cap:
        note += " (Không có món dưới mức giá trần nên đã chọn các món tiết kiệm gần nhất)."

    return SelectionResult(
        items=selected,
        tong_tien=total,
        so_nguoi_ap_dung=party_size,
        ngan_sach_tong=intent.ngan_sach_tong,
        trong_ngan_sach=in_budget,
        ghi_chu_chon_mon=note,
    )
