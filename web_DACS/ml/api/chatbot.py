"""
Điều phối Chatbot gợi ý món ăn 3 module của nhà hàng 3TA:
    [1. Parser (Gemini + Pydantic)] -> [2. Selector (Python + Trained Classifier)] -> [3. Responder (Gemini)]
"""

from __future__ import annotations

from typing import Any

from parser import ChatTurn, parse_user_message
from recommender import DishClassifierRecommender
from responder import compose_response
from selector import select_dishes


def recommend_by_chat(
    recommender: DishClassifierRecommender,
    message: str,
    user_id: str | None = None,
    history_mon_an_ids: list[int] | None = None,
    cart_mon_an_ids: list[int] | None = None,
    top_k: int = 4,
    chat_history: list[dict[str, Any]] | None = None,
    prefer_llm: bool = True,
) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    """
    Thực thi luồng 3 module:
    1. Parser: bóc tách câu tiếng Việt + lịch sử hội thoại -> `ParsedChatIntent`
    2. Selector: lọc điều kiện, chấm điểm bằng model phân lớp đã train, cân đối khẩu phần & cộng tổng tiền
    3. Responder: viết lời tư vấn tự nhiên bám sát danh sách món đã chọn
    """
    turns = [ChatTurn(**t) if isinstance(t, dict) else t for t in (chat_history or [])]

    intent, parser_source = parse_user_message(
        message=message,
        chat_history=turns,
        prefer_llm=prefer_llm,
    )

    selection = select_dishes(
        intent=intent,
        recommender=recommender,
        user_id=user_id,
        history_mon_an_ids=history_mon_an_ids,
        cart_mon_an_ids=cart_mon_an_ids,
        default_top_k=max(1, min(int(top_k or 4), 12)),
    )

    reply, responder_source = compose_response(
        message=message,
        intent=intent,
        selection=selection,
        prefer_llm=prefer_llm,
    )

    items_payload = [
        {
            "mon_an_id": item.mon_an_id,
            "ten_mon": item.ten_mon,
            "score": item.score,
            "ly_do": item.ly_do,
            "so_luong": item.so_luong,
            "don_gia": item.don_gia,
            "thanh_tien": item.thanh_tien,
        }
        for item in selection.items
    ]

    meta = {
        "tong_tien": selection.tong_tien,
        "so_nguoi": selection.so_nguoi_ap_dung,
        "ngan_sach_tong": selection.ngan_sach_tong,
        "trong_ngan_sach": selection.trong_ngan_sach,
        "parser_source": parser_source,
        "responder_source": responder_source,
        "parsed_intent": intent.model_dump(),
    }
    return reply, items_payload, meta
