"""
Bộ kiểm thử 25 câu hỏi tiếng Việt thực tế (theo mục 10 & 12 của tài liệu đặc tả)
để đo độ chính xác bóc tách JSON của Module 1 (Gemini Parser) và kiểm chứng đầu ra của Module 2 (Selector).
Kết quả được lưu vào `models/chatbot_benchmark_25.json` để đưa trực tiếp vào báo cáo đồ án.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "api"))

from parser import ChatTurn, parse_user_message
from recommender import DishClassifierRecommender
from selector import DESSERT_GROUPS, DRINK_GROUPS, MAIN_FOOD_GROUPS, select_dishes


TEST_CASES: list[dict[str, Any]] = [
    {
        "id": 1,
        "prompt": "đề xuất cho tôi một bàn ăn khoảng 6 người với đầy đủ các món ăn, đồ uống, tráng miệng với chi phí khoảng tầm 3000k",
        "expect": {"la_hoi_mon": True, "so_nguoi": 6, "ngan_sach_tong": 3000000, "can_mon_chinh": True, "can_do_uong": True, "can_trang_mieng": True},
    },
    {
        "id": 2,
        "prompt": "gợi ý cho tôi các món tráng miệng phù hợp với các món ăn bạn đã gợi ý",
        "history": [
            {"role": "user", "content": "đề xuất bàn 6 người tầm 3000k", "mon_an_ids": []},
            {"role": "assistant", "content": "Đã gợi ý bàn 6 người", "mon_an_ids": [23, 1, 14, 2, 20]},
        ],
        "expect": {"la_hoi_mon": True, "can_mon_chinh": False, "can_trang_mieng": True},
    },
    {
        "id": 3,
        "prompt": "thêm đồ uống giải khát hợp với bàn 6 người vừa rồi nhé",
        "history": [
            {"role": "user", "content": "đề xuất bàn 6 người tầm 3000k", "mon_an_ids": []},
            {"role": "assistant", "content": "Đã gợi ý bàn 6 người", "mon_an_ids": [1, 2, 20]},
        ],
        "expect": {"la_hoi_mon": True, "can_mon_chinh": False, "can_do_uong": True},
    },
    {
        "id": 4,
        "prompt": "mình muốn tìm món hải sản nướng cay cay để nhậu với bia",
        "expect": {"la_hoi_mon": True, "can_mon_chinh": True, "can_do_uong": True, "has_vi": "cay"},
    },
    {
        "id": 5,
        "prompt": "có món nào ngon mà giá dưới 200k một món không shop",
        "expect": {"la_hoi_mon": True, "gia_toi_da_moi_mon": 200000, "can_mon_chinh": True},
    },
    {
        "id": 6,
        "prompt": "lên thực đơn gia đình 4 người không ăn cay, ngân sách 1 triệu 5",
        "expect": {"la_hoi_mon": True, "so_nguoi": 4, "ngan_sach_tong": 1500000, "has_avoid_vi": "cay"},
    },
    {
        "id": 7,
        "prompt": "mình bị dị ứng tôm, gợi ý các món hấp thanh đạm giúp mình",
        "expect": {"la_hoi_mon": True, "has_avoid_nl": "tom", "has_vi": "thanh"},
    },
    {
        "id": 8,
        "prompt": "xin chào, quán mình mở cửa tới mấy giờ và địa chỉ ở đâu vậy?",
        "expect": {"la_hoi_mon": False},
    },
    {
        "id": 9,
        "prompt": "tối nay đi 2 người muốn ăn tôm hùm hoặc bào ngư béo ngậy kèm nước ép",
        "expect": {"la_hoi_mon": True, "so_nguoi": 2, "can_mon_chinh": True, "can_do_uong": True},
    },
    {
        "id": 10,
        "prompt": "nhóm 8 người muốn ăn lẩu hải sản chua cay, thêm bia và trái cây tráng miệng tầm 4 triệu",
        "expect": {"la_hoi_mon": True, "so_nguoi": 8, "ngan_sach_tong": 4000000, "can_mon_chinh": True, "can_do_uong": True, "can_trang_mieng": True},
    },
    {
        "id": 11,
        "prompt": "quán có những loại nước uống nào ngon giới thiệu mình với",
        "expect": {"la_hoi_mon": True, "can_mon_chinh": False, "can_do_uong": True},
    },
    {
        "id": 12,
        "prompt": "gợi ý mấy món tráng miệng ngọt dịu sau bữa ăn",
        "expect": {"la_hoi_mon": True, "can_mon_chinh": False, "can_trang_mieng": True},
    },
    {
        "id": 13,
        "prompt": "mình kiêng cua và ghẹ, muốn tìm món mực hoặc bạch tuộc nướng",
        "expect": {"la_hoi_mon": True, "has_avoid_nl": "cua", "can_mon_chinh": True},
    },
    {
        "id": 14,
        "prompt": "tìm giúp mình món khai vị gỏi hoặc salad nhẹ bụng dưới 150k",
        "expect": {"la_hoi_mon": True, "gia_toi_da_moi_mon": 150000, "has_group": "khai_vi_goi"},
    },
    {
        "id": 15,
        "prompt": "bàn 5 người ngân sách tiết kiệm khoảng 1200k gồm cả món ăn và nước ngọt",
        "expect": {"la_hoi_mon": True, "so_nguoi": 5, "ngan_sach_tong": 1200000, "can_mon_chinh": True, "can_do_uong": True},
    },
    {
        "id": 16,
        "prompt": "có món sashimi hay cá hấp nào tươi thanh không quán?",
        "expect": {"la_hoi_mon": True, "can_mon_chinh": True, "has_vi": "thanh"},
    },
    {
        "id": 17,
        "prompt": "gợi ý món cơm chiên hoặc miến xào ăn cho chắc bụng",
        "expect": {"la_hoi_mon": True, "has_group": "mon_phu"},
    },
    {
        "id": 18,
        "prompt": "mình không thích đồ béo phô mai, gợi ý món ốc hoặc nghêu nhé",
        "expect": {"la_hoi_mon": True, "has_avoid_vi": "beo"},
    },
    {
        "id": 19,
        "prompt": "bàn tiệc 10 người đầy đủ khai vị, hải sản, lẩu, bia và tráng miệng khoảng 5 triệu",
        "expect": {"la_hoi_mon": True, "so_nguoi": 10, "ngan_sach_tong": 5000000, "can_mon_chinh": True, "can_do_uong": True, "can_trang_mieng": True},
    },
    {
        "id": 20,
        "prompt": "cảm ơn bạn nhiều nha!",
        "expect": {"la_hoi_mon": False},
    },
    {
        "id": 21,
        "prompt": "món hàu nướng hoặc sò điệp nướng mỡ hành giá dưới 200 nghìn",
        "expect": {"la_hoi_mon": True, "gia_toi_da_moi_mon": 200000, "has_group": "hai_san_nuong"},
    },
    {
        "id": 22,
        "prompt": "tư vấn set ăn tối 3 người đủ món chính và trà đào tầm 900k",
        "expect": {"la_hoi_mon": True, "so_nguoi": 3, "ngan_sach_tong": 900000, "can_mon_chinh": True, "can_do_uong": True},
    },
    {
        "id": 23,
        "prompt": "mình bị dị ứng cá, đừng gợi ý món nào có cá nha, thích ăn cay",
        "expect": {"la_hoi_mon": True, "has_avoid_nl": "ca", "has_vi": "cay"},
    },
    {
        "id": 24,
        "prompt": "chỉ gợi ý bia cho bàn nhậu thôi nhé",
        "expect": {"la_hoi_mon": True, "can_mon_chinh": False, "can_do_uong": True},
    },
    {
        "id": 25,
        "prompt": "đặt bàn 6 người ăn hải sản hấp và lẩu, không uống bia chỉ uống trà hoặc nước trái cây, ngân sách 2tr5",
        "expect": {"la_hoi_mon": True, "so_nguoi": 6, "ngan_sach_tong": 2500000, "can_mon_chinh": True, "can_do_uong": True},
    },
]


def check_case(intent, selection, exp: dict[str, Any]) -> tuple[bool, list[str]]:
    errors: list[str] = []
    for field in ("la_hoi_mon", "so_nguoi", "ngan_sach_tong", "gia_toi_da_moi_mon", "can_mon_chinh", "can_do_uong", "can_trang_mieng"):
        if field in exp:
            actual = getattr(intent, field)
            if actual != exp[field]:
                errors.append(f"{field}: expected={exp[field]} actual={actual}")

    if "has_vi" in exp and exp["has_vi"] not in intent.vi_yeu_thich:
        if not (exp["has_vi"] == "cay" and "chua_cay" in intent.vi_yeu_thich):
            errors.append(f"vi_yeu_thich missing {exp['has_vi']} (got {intent.vi_yeu_thich})")

    if "has_avoid_vi" in exp and exp["has_avoid_vi"] not in intent.vi_khong_thich:
        errors.append(f"vi_khong_thich missing {exp['has_avoid_vi']} (got {intent.vi_khong_thich})")

    if "has_avoid_nl" in exp and exp["has_avoid_nl"] not in intent.nguyen_lieu_kieng:
        errors.append(f"nguyen_lieu_kieng missing {exp['has_avoid_nl']} (got {intent.nguyen_lieu_kieng})")

    if "has_group" in exp and exp["has_group"] not in intent.nhom_mon_yeu_thich:
        errors.append(f"nhom_mon_yeu_thich missing {exp['has_group']} (got {intent.nhom_mon_yeu_thich})")

    # Kiểm chứng bất biến của Selector (không bao giờ lọt món sai nhóm hoặc vượt ngân sách khả thi)
    if intent.la_hoi_mon:
        if not selection.items:
            errors.append("Selector returned 0 items for food query")
        if not intent.can_mon_chinh:
            leaked_mains = [x.ten_mon for x in selection.items if x.nhom_mon in MAIN_FOOD_GROUPS]
            if leaked_mains:
                errors.append(f"Selector leaked main dishes when can_mon_chinh=False: {leaked_mains}")
        if intent.can_trang_mieng and not any(x.nhom_mon in DESSERT_GROUPS for x in selection.items):
            errors.append("Selector missing dessert item")
        if intent.can_do_uong and not any(x.nhom_mon in DRINK_GROUPS for x in selection.items):
            errors.append("Selector missing drink item")
        if intent.ngan_sach_tong and selection.tong_tien > intent.ngan_sach_tong:
            errors.append(f"Selector exceeded total budget: {selection.tong_tien} > {intent.ngan_sach_tong}")

    return len(errors) == 0, errors


def main() -> None:
    rec = DishClassifierRecommender(BASE_DIR / "models" / "dish_classifier_bundle.joblib")
    passed = 0
    details: list[dict[str, Any]] = []

    for tc in TEST_CASES:
        turns = [ChatTurn(**h) for h in tc.get("history", [])]
        intent, source = parse_user_message(tc["prompt"], chat_history=turns, prefer_llm=True)
        sel = select_dishes(intent, rec)
        ok, errs = check_case(intent, sel, tc["expect"])
        if ok:
            passed += 1
        status = "PASS" if ok else "FAIL"
        print(
            f"[{status}] #{tc['id']:02d} ({source:24s}) | Items={len(sel.items):2d} | Total={sel.tong_tien:9,d}đ | {tc['prompt'][:58]}"
        )
        if errs:
            print("       -> Lỗi:", "; ".join(errs))

        details.append(
            {
                "id": tc["id"],
                "prompt": tc["prompt"],
                "parser_source": source,
                "passed": ok,
                "errors": errs,
                "parsed_intent": intent.model_dump(),
                "selected_count": len(sel.items),
                "selected_dishes": [f"{x.ten_mon} x{x.so_luong}" for x in sel.items],
                "tong_tien": sel.tong_tien,
            }
        )

    accuracy = passed / len(TEST_CASES)
    print(f"\n==> KẾT QUẢ BENCHMARK 25 CÂU HỎI: {passed}/{len(TEST_CASES)} PASS ({accuracy:.1%})")

    out_path = BASE_DIR / "models" / "chatbot_benchmark_25.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "total_cases": len(TEST_CASES),
                "passed_cases": passed,
                "accuracy": round(accuracy, 4),
                "cases": details,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"Đã lưu báo cáo benchmark tại: {out_path}")


if __name__ == "__main__":
    main()
