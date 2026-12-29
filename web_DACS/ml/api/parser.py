"""
Module 1 của Chatbot 3 module: PARSER (Gemini Structured Output + Pydantic Validation + Fallback).

Nhiệm vụ:
- Nhận câu chat tiếng Việt tự nhiên của khách + lịch sử hội thoại gần nhất (chat_history).
- Dùng Gemini (Structured Output JSON Schema của Pydantic `ParsedChatIntent`) bóc tách chính xác:
  số người, tổng ngân sách cả bàn vs giá trần mỗi món, vị thích/tránh, nhóm món, nguyên liệu thích/kiêng,
  cờ `can_mon_chinh` / `can_do_uong` / `can_trang_mieng`, và kế thừa ngữ cảnh lượt trước (`ngu_canh_mon_truoc`, `so_nguoi`).
- Nếu mạng/API lỗi hoặc hết quota, tự động chuyển sang bộ phân tích quy tắc tiếng Việt an toàn (`fallback_parse_intent`)
  để hệ thống không bao giờ bị gián đoạn khi demo.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
import re
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from selector import (
    DESSERT_GROUPS,
    DRINK_GROUPS,
    MAIN_FOOD_GROUPS,
    VALID_GROUPS,
    VALID_TASTES,
    ParsedChatIntent,
)

logger = logging.getLogger(__name__)

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)


class ChatTurn(BaseModel):
    role: str = Field(default="user", description="'user' hoặc 'assistant'")
    content: str = Field(default="")
    mon_an_ids: list[int] = Field(default_factory=list)


PARSER_SYSTEM_INSTRUCTION = """Bạn là bộ phân tích ý định thực khách (Intent Parser) cho nhà hàng Hải sản 3TA.
Nhiệm vụ duy nhất: đọc tin nhắn hiện tại của khách (kèm lịch sử hội thoại nếu có) và trích xuất tham số theo đúng JSON schema.

Quy tắc chuẩn hóa giá trị:
1. la_hoi_mon:
   - True nếu khách hỏi món ăn, đồ uống, tráng miệng, thực đơn, giá cả, đặt mâm/bàn mấy người, ăn gì ngon.
   - False CHỈ KHI khách chỉ chào hỏi xã giao ("xin chào", "hello", "cảm ơn"), hỏi địa chỉ, giờ mở cửa, số điện thoại mà không hỏi món.
2. Tiền tệ (VNĐ):
   - Đổi đơn vị: "k" / "nghìn" / "ngàn" = nhân 1000; "tr" / "triệu" / "củ" = nhân 1000000 (VD: "3000k" hoặc "3 triệu" -> 3000000; "200k" -> 200000).
   - ngan_sach_tong: dùng khi khách nói tổng chi phí cho cả bàn/bữa ăn/combo (VD: "bàn 6 người chi phí tầm 3000k", "ăn nhóm 4 người khoảng 1tr5").
   - gia_toi_da_moi_mon: dùng khi khách tìm món lẻ dưới một mức giá (VD: "món nào dưới 200k", "đồ ăn giá rẻ tầm 150k trở xuống").
   - TUYỆT ĐỐI không nhầm số người ("6 người") thành số tiền.
3. Cờ nhóm món (can_mon_chinh, can_do_uong, can_trang_mieng) & kieu_goi_y:
   - Nếu khách nhờ lên bàn/mâm đầy đủ ("đầy đủ món ăn, đồ uống, tráng miệng", "lên thực đơn cho 6 người"):
     kieu_goi_y = "ban_day_du", bật True cho các phần khách nhắc (nếu nói "đầy đủ các món, nước, tráng miệng" -> cả 3 đều True).
   - QUAN TRỌNG: Nếu khách CHỈ hỏi tráng miệng (VD: "gợi ý món tráng miệng", "tráng miệng nào hợp với các món vừa gợi ý"):
     can_mon_chinh = False, can_do_uong = False, can_trang_mieng = True, kieu_goi_y = "theo_nhom_cu_the", nhom_mon_yeu_thich = ["trang_mieng"].
   - Nếu khách CHỈ hỏi đồ uống/nước/bia (VD: "uống gì hợp", "gợi ý nước uống cho bàn này"):
     can_mon_chinh = False, can_do_uong = True, can_trang_mieng = False, kieu_goi_y = "theo_nhom_cu_the".
4. Ngữ cảnh hội thoại (chat_history):
   - Nếu câu hiện tại là câu hỏi nối tiếp ("hợp với các món đã gợi ý", "thêm nước uống cho bàn trên", "đổi sang món không cay"):
     * Kế thừa `so_nguoi` từ lượt trước nếu câu hiện tại không nêu số người mới.
     * Đưa danh sách ID món đã gợi ý ở lượt assistant gần nhất vào `ngu_canh_mon_truoc`.
5. Danh mục chuẩn hóa:
   - vi_yeu_thich / vi_khong_thich chỉ chọn trong: beo, cay, chua_cay, thanh, ngot, chua_ngot, dam_da, dang_nhe.
   - nhom_mon_yeu_thich chỉ chọn trong: hai_san_nuong, hai_san_hap, hai_san_xao_rang, lau_hai_san, hai_san_song, khai_vi_goi, mon_phu, trang_mieng, nuoc_ep_tra, do_uong_co_ga, bia, do_uong_tinh_khiet.
   - nguyen_lieu_yeu_thich / nguyen_lieu_kieng chỉ dùng mã không dấu: tom, tom_hum, cua, ghe, muc, bach_tuoc, hau, oc, so_diep, ngheu, bao_ngu, ca, bia, nuoc_ngot, tra, trai_cay, pho_mai.
"""


_CACHED_CLIENT: Any = None
_CACHED_KEY: str = ""


def get_gemini_client():
    """Khởi tạo và tái sử dụng (singleton) Gemini SDK client từ GEMINI_API_KEY trong .env."""
    global _CACHED_CLIENT, _CACHED_KEY
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        return None
    if _CACHED_CLIENT is not None and _CACHED_KEY == api_key:
        return _CACHED_CLIENT
    try:
        from google import genai
        from google.genai import types

        _CACHED_CLIENT = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=12000)
        )
        _CACHED_KEY = api_key
        return _CACHED_CLIENT
    except Exception as exc:  # pragma: no cover
        logger.warning("Không khởi tạo được Gemini client: %s", exc)
        return None


def _sanitize_intent(
    intent: ParsedChatIntent, chat_history: list[ChatTurn] | None = None
) -> ParsedChatIntent:
    """Làm sạch các mã enum và tự động bổ sung ngữ cảnh lượt trước nếu thiếu."""
    intent.vi_yeu_thich = [v for v in intent.vi_yeu_thich if v in VALID_TASTES]
    intent.vi_khong_thich = [v for v in intent.vi_khong_thich if v in VALID_TASTES]
    intent.nhom_mon_yeu_thich = [g for g in intent.nhom_mon_yeu_thich if g in VALID_GROUPS]

    # Nếu có lịch sử hội thoại mà LLM quên điền ngu_canh_mon_truoc, tự lấy từ lượt bot gần nhất
    if chat_history and not intent.ngu_canh_mon_truoc:
        for turn in reversed(chat_history):
            if turn.mon_an_ids:
                intent.ngu_canh_mon_truoc = list(turn.mon_an_ids)
                break

    # Nếu khách chỉ yêu cầu nhóm tráng miệng hoặc đồ uống ở chế độ theo_nhom_cu_the (không kèm nguyên liệu món ăn) -> tắt can_mon_chinh
    food_ingredients = set(intent.nguyen_lieu_yeu_thich) - {"bia", "nuoc_ngot", "tra", "trai_cay"}
    req_g = set(intent.nhom_mon_yeu_thich)
    if req_g and req_g.issubset(DESSERT_GROUPS) and not intent.can_do_uong and not food_ingredients and intent.kieu_goi_y != "ban_day_du":
        intent.can_mon_chinh = False
        intent.can_trang_mieng = True
        intent.kieu_goi_y = "theo_nhom_cu_the"
    elif req_g and req_g.issubset(DRINK_GROUPS) and not intent.can_trang_mieng and not food_ingredients and intent.kieu_goi_y != "ban_day_du":
        if not (req_g & MAIN_FOOD_GROUPS):
            intent.can_mon_chinh = False
            intent.can_do_uong = True
            intent.kieu_goi_y = "theo_nhom_cu_the"

    return intent


def _extract_prev_party_size(chat_history: list[ChatTurn] | None) -> int | None:
    if not chat_history:
        return None
    for turn in reversed(chat_history):
        if turn.role == "user" and turn.content:
            m = re.search(r"\b(\d{1,2})\s*(?:người|nguoi|khách|khach|suất|ban|bạn)\b", turn.content.lower())
            if m:
                val = int(m.group(1))
                if 1 <= val <= 50:
                    return val
    return None


def fallback_parse_intent(
    message: str, chat_history: list[ChatTurn] | None = None
) -> ParsedChatIntent:
    """
    Bộ phân tích dự phòng bằng biểu thức chính quy có ranh giới từ (\\b) chuẩn xác,
    đảm bảo hoạt động 100% ngay cả khi mất kết nối Internet / Gemini timeout.
    """
    text = message.strip().lower()

    # 1. Kiểm tra câu chào hỏi / hỏi thông tin quán thuần túy
    food_cue = re.search(
        r"\b(món|mon|ăn|an|uống|uong|thực đơn|menu|gợi ý|đề xuất|tư vấn|bàn|lẩu|nướng|hấp|tráng miệng|bia|nước|tôm|cua|mực|cá|hàu|ốc|ghẹ|sò|bào ngư|sashimi|gỏi|salad|cơm|miến|ngân sách|chi phí|\d+\s*k|\d+\s*triệu)\b",
        text,
    )
    greeting_only = re.search(
        r"\b(xin chào|chào shop|chào quán|hello|hi\b|giờ mở cửa|mấy giờ đóng cửa|địa chỉ|số điện thoại|ở đâu|cảm ơn|thanks)\b",
        text,
    )
    if greeting_only and not food_cue:
        return ParsedChatIntent(la_hoi_mon=False)

    # 2. Bóc tách số người (ràng buộc đi kèm từ chỉ người để không dính vào tiền)
    so_nguoi: int | None = None
    m_party = re.search(r"\b(\d{1,2})\s*(?:người|nguoi|khách|khach)\b", text)
    if m_party:
        val = int(m_party.group(1))
        if 1 <= val <= 60:
            so_nguoi = val
    elif "cặp đôi" in text or "2 vợ chồng" in text or "hai người" in text:
        so_nguoi = 2
    elif "gia đình" in text and so_nguoi is None:
        so_nguoi = 4

    # 3. Bóc tách tiền tệ (bắt buộc có đơn vị k / nghìn / ngàn / tr / triệu / đ / vnd)
    money_val: int | None = None
    m_tr = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:triệu|trieu|tr|củ)\s*(\d{1,3})?\b", text)
    if m_tr:
        base = float(m_tr.group(1).replace(",", "."))
        extra = int(m_tr.group(2)) * 100_000 if (m_tr.group(2) and len(m_tr.group(2)) == 1) else (int(m_tr.group(2)) * 1_000 if m_tr.group(2) else 0)
        money_val = int(base * 1_000_000) + extra
    else:
        m_k = re.search(r"\b(\d{2,5})\s*(?:k|nghìn|ngàn|nghin|ngan)\b", text)
        if m_k:
            money_val = int(m_k.group(1)) * 1_000
        else:
            m_vnd = re.search(r"\b(\d{5,8})\s*(?:đ|d|vnđ|vnd|đồng)\b", text)
            if m_vnd:
                money_val = int(m_vnd.group(1))

    ngan_sach_tong: int | None = None
    gia_toi_da_moi_mon: int | None = None
    if money_val:
        is_table_budget = bool(
            so_nguoi
            or re.search(r"\b(bàn|mâm|tổng|chi phí|ngân sách|cả bữa|combo|set)\b", text)
            or money_val >= 600_000
        )
        if is_table_budget:
            ngan_sach_tong = money_val
        else:
            gia_toi_da_moi_mon = money_val

    # 4. Nhận diện nhóm món & cờ món chính / đồ uống / tráng miệng
    mentions_dessert = bool(re.search(r"\b(tráng miệng|trang mieng|flan|panna cotta|trái cây|chè|bánh ngọt)\b", text))
    mentions_drink = bool(
        re.search(r"\b(đồ uống|do uong|nước uống|nuoc uong|thức uống|giải khát|bia|nước ép|trà đào|trà vải|pepsi|coca|nước ngọt|nước suối)\b", text)
    )
    mentions_main = bool(
        re.search(
            r"\b(món ăn|mon an|món chính|hải sản|lẩu|nướng|hấp|xào|rang|gỏi|salad|sashimi|khai vị|cơm|miến|mâm|đầy đủ|nhậu|tôm|cua|ghẹ|mực|bạch tuộc|hàu|ốc|sò điệp|nghêu|bào ngư|cá)\b",
            text,
        )
    )
    # Lưu ý: nếu khách nói "phù hợp với các món ăn bạn đã gợi ý" -> chữ "món ăn" ở đây là tham chiếu lượt trước!
    ref_prev_dishes = bool(
        re.search(r"(?:với|cho|sau|cùng)\s+(?:các\s+|mấy\s+|những\s+)?món(?:\s+ăn)?\s+(?:bạn\s+)?(?:đã|vừa|trên|đó)", text)
    )
    if ref_prev_dishes and (mentions_dessert or mentions_drink):
        # Kiểm tra xem trước cụm tham chiếu có yêu cầu món chính mới không
        prefix = re.split(r"(?:với|cho|sau|cùng)\s+(?:các\s+|mấy\s+|những\s+)?món", text)[0]
        if not re.search(r"\b(lẩu|nướng|hấp|xào|rang|gỏi|salad|sashimi|khai vị|cơm|miến|món chính)\b", prefix):
            mentions_main = False

    nhom_yeu_thich: list[str] = []
    group_patterns = [
        ("lau_hai_san", r"\b(lẩu|tomyum)\b"),
        ("hai_san_nuong", r"\b(nướng|mỡ hành|phô mai|sa tế)\b"),
        ("hai_san_hap", r"\b(hấp|xì dầu)\b"),
        ("hai_san_xao_rang", r"\b(xào|rang me|rang muối)\b"),
        ("hai_san_song", r"\b(sashimi|tươi sống|đồ sống)\b"),
        ("khai_vi_goi", r"\b(khai vị|gỏi|salad)\b"),
        ("mon_phu", r"\b(cơm chiên|miến xào|khoai tây|bánh mì|món phụ|chắc bụng)\b"),
        ("trang_mieng", r"\b(tráng miệng|flan|panna cotta|trái cây)\b"),
        ("bia", r"\b(bia|heineken|tiger|nhậu)\b"),
        ("nuoc_ep_tra", r"\b(nước ép|trà đào|trà vải|nước cam|dưa hấu|trà)\b"),
        ("do_uong_co_ga", r"\b(nước ngọt|có ga|coca|pepsi)\b"),
        ("do_uong_tinh_khiet", r"\b(nước suối|nước lọc|aquafina)\b"),
    ]
    for grp_code, pat in group_patterns:
        if re.search(pat, text):
            nhom_yeu_thich.append(grp_code)

    # 5. Nhận diện khẩu vị thích / tránh
    vi_thich: list[str] = []
    vi_tranh: list[str] = []
    if re.search(r"\b(không ăn cay|không cay|kiêng cay|ít cay|sợ cay)\b", text):
        vi_tranh.extend(["cay", "chua_cay"])
    else:
        if re.search(r"\b(chua cay)\b", text):
            vi_thich.append("chua_cay")
        elif re.search(r"\b(cay)\b", text):
            vi_thich.append("cay")

    if re.search(r"\b(không béo|không thích(?:\s+đồ|\s+ăn|\s+món)?\s+béo|sợ béo|ngấy|ít dầu mỡ)\b", text):
        vi_tranh.append("beo")
    elif re.search(r"\b(béo|phô mai|bơ tỏi|mỡ hành)\b", text):
        vi_thich.append("beo")

    if re.search(r"\b(thanh|nhẹ bụng|thanh đạm|thanh mát|healthy)\b", text):
        vi_thich.append("thanh")
    if re.search(r"\b(chua ngọt)\b", text):
        vi_thich.append("chua_ngot")
    elif re.search(r"\b(ngọt|hảo ngọt)\b", text) and "nước ngọt" not in text:
        vi_thich.append("ngot")
    if re.search(r"\b(đậm đà)\b", text):
        vi_thich.append("dam_da")

    # 6. Nhận diện nguyên liệu thích / dị ứng (dùng word boundary \b để "các" KHÔNG dính "cá"!)
    nl_patterns = [
        ("tom_hum", r"\btôm hùm\b"),
        ("tom", r"\btôm\b"),
        ("cua", r"\bcua\b"),
        ("ghe", r"\bghẹ\b"),
        ("muc", r"\bmực\b"),
        ("bach_tuoc", r"\bbạch tuộc\b"),
        ("hau", r"\bhàu\b"),
        ("oc", r"\bốc\b"),
        ("so_diep", r"\bsò điệp\b"),
        ("ngheu", r"\bnghêu\b"),
        ("bao_ngu", r"\bbào ngư\b"),
        ("ca", r"\bcá\b"),  # \bcá\b chỉ khớp đúng từ "cá", tuyệt đối không khớp "các"!
    ]
    nl_thich: list[str] = []
    nl_kieng: list[str] = []
    for code, pat in nl_patterns:
        for m in re.finditer(pat, text):
            start_pos = max(0, m.start() - 28)
            window = text[start_pos : m.start()]
            if re.search(r"\b(dị ứng|kiêng|không ăn|tránh|bỏ|trừ)\b", window):
                if code not in nl_kieng:
                    nl_kieng.append(code)
            else:
                if code not in nl_thich:
                    nl_thich.append(code)

    # 7. Tổng hợp chế độ gợi ý & kế thừa ngữ cảnh
    prev_ids: list[int] = []
    if chat_history:
        for turn in reversed(chat_history):
            if turn.mon_an_ids:
                prev_ids = list(turn.mon_an_ids)
                break
    if so_nguoi is None and (ref_prev_dishes or (not mentions_main and (mentions_dessert or mentions_drink))):
        so_nguoi = _extract_prev_party_size(chat_history)

    if not mentions_main and (mentions_dessert or mentions_drink):
        can_main = False
        can_drink = mentions_drink
        can_dessert = mentions_dessert
        kieu = "theo_nhom_cu_the"
    elif (so_nguoi and so_nguoi >= 4) or (mentions_main and (mentions_drink or mentions_dessert) and (so_nguoi or ngan_sach_tong)):
        can_main = True
        can_drink = mentions_drink or ("đầy đủ" in text)
        can_dessert = mentions_dessert or ("đầy đủ" in text)
        kieu = "ban_day_du"
    else:
        can_main = True
        can_drink = mentions_drink
        can_dessert = mentions_dessert
        kieu = "goi_y_chung"

    intent = ParsedChatIntent(
        la_hoi_mon=True,
        so_nguoi=so_nguoi,
        ngan_sach_tong=ngan_sach_tong,
        gia_toi_da_moi_mon=gia_toi_da_moi_mon,
        vi_yeu_thich=vi_thich,
        vi_khong_thich=vi_tranh,
        nhom_mon_yeu_thich=nhom_yeu_thich,
        nguyen_lieu_yeu_thich=nl_thich,
        nguyen_lieu_kieng=nl_kieng,
        can_mon_chinh=can_main,
        can_do_uong=can_drink,
        can_trang_mieng=can_dessert,
        kieu_goi_y=kieu,  # type: ignore[arg-type]
        ngu_canh_mon_truoc=prev_ids,
    )
    return _sanitize_intent(intent, chat_history)


def parse_user_message(
    message: str,
    chat_history: list[ChatTurn] | None = None,
    prefer_llm: bool = True,
) -> tuple[ParsedChatIntent, str]:
    """
    Trả về (ParsedChatIntent đã xác thực Pydantic, nguồn parser: 'gemini' hoặc 'fallback_rule').
    """
    client = get_gemini_client() if prefer_llm else None
    if client is not None:
        from google.genai import types

        primary_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
        models_to_try = [primary_model]
        for backup_m in ("gemini-3.5-flash-lite", "gemini-3.8-flash"):
            if backup_m not in models_to_try:
                models_to_try.append(backup_m)

        history_lines: list[str] = []
        for turn in (chat_history or [])[-4:]:
            role_lbl = "Khách" if turn.role == "user" else "Trợ lý 3TA"
            ids_note = f" (ID các món đã gợi ý: {turn.mon_an_ids})" if turn.mon_an_ids else ""
            history_lines.append(f"- {role_lbl}: {turn.content}{ids_note}")

        prompt_parts = []
        if history_lines:
            prompt_parts.append("Lịch sử hội thoại gần nhất:\n" + "\n".join(history_lines))
        prompt_parts.append(f"Tin nhắn hiện tại của khách: {message.strip()}")
        full_input = "\n\n".join(prompt_parts)

        for model_name in models_to_try:
            try:
                cfg_kwargs: dict[str, Any] = {
                    "system_instruction": PARSER_SYSTEM_INSTRUCTION,
                    "response_mime_type": "application/json",
                    "response_json_schema": ParsedChatIntent.model_json_schema(),
                    "temperature": 0.1,
                }
                if "3.8" in model_name:
                    cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
                resp = client.models.generate_content(
                    model=model_name,
                    contents=full_input,
                    config=types.GenerateContentConfig(**cfg_kwargs),
                )
                raw_json = (resp.text or "").strip()
                if raw_json:
                    parsed = ParsedChatIntent.model_validate_json(raw_json)
                    return _sanitize_intent(parsed, chat_history), f"gemini:{model_name}"
            except Exception as exc:
                logger.warning("Gemini Parser (%s) gặp lỗi, chuyển sang fallback: %s", model_name, exc)

    return fallback_parse_intent(message, chat_history), "fallback_rule"
