"""
Module 3 của Chatbot 3 module: RESPONDER (Gemini Grounded Response + Fallback mẫu câu tự nhiên).

Nguyên tắc chống ảo giác (Anti-Hallucination):
- Responder CHỈ nhận danh sách món ăn, số lượng, đơn giá và tổng tiền đã được `Selector`
  chọn lọc và tính toán chính xác bằng code Python.
- Tuyệt đối không được bịa thêm món ngoài danh sách, không được tự ý sửa giá hay cộng lại tổng tiền.
"""

from __future__ import annotations

import logging
import os

from parser import get_gemini_client
from selector import ParsedChatIntent, SelectionResult

logger = logging.getLogger(__name__)

RESPONDER_SYSTEM_INSTRUCTION = """Bạn là Trợ lý Thực đơn thân thiện của Nhà hàng Hải sản 3TA (TP. Thủ Đức, TP.HCM; mở cửa T2-T6: 10:00-22:00, T7-CN: 09:00-23:00).
Nhiệm vụ: viết lời tư vấn ngắn gọn, tự nhiên, ấm áp bằng tiếng Việt (khoảng 2 đến 4 câu, tối đa 95 từ) gửi thực khách.

QUY TẮC BẮT BUỘC (CHỐNG ẢO GIÁC):
1. CHỈ ĐƯỢC nhắc tới các món nằm trong "DANH SÁCH MÓN ĐÃ CHỌN" được cung cấp. Tuyệt đối không bịa thêm bất kỳ món nào khác.
2. KHÔNG tự làm phép cộng hay sửa giá: nếu nêu tổng chi phí thì BẮT BUỘC ghi đúng con số "TỔNG TIỀN ĐÃ TÍNH SẴN".
3. Giao diện bên dưới tin nhắn của bạn ĐÃ HIỂN THỊ SẴN danh sách thẻ món ăn kèm ảnh, số lượng và giá từng món, nên bạn KHÔNG cần liệt kê lại bảng giá dài dòng từng món một; hãy tóm tắt điểm nhấn sự hài hòa của thực đơn (ví dụ: đủ khai vị, hải sản nướng/hấp, lẩu, đồ uống và tráng miệng cho mấy người, tổng chi phí bao nhiêu).
4. Không dùng cú pháp Markdown phức tạp như bảng hay tiêu đề `#`; viết đoạn văn ngắn gọn dễ đọc trên khung chat nhỏ.
"""


def _format_vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", ".") + "đ"


def fallback_compose_reply(
    message: str, intent: ParsedChatIntent, selection: SelectionResult
) -> str:
    """Sinh câu trả lời tiếng Việt tự nhiên, chính xác 100% khi không gọi LLM."""
    if not intent.la_hoi_mon:
        return (
            "Xin chào bạn đến với Nhà hàng Hải sản 3TA (HUTECH Khu E, TP. Thủ Đức — mở cửa 10:00–22:00 ngày thường, "
            "09:00–23:00 cuối tuần)! Bạn muốn tìm món theo khẩu vị, số người hay ngân sách bao nhiêu để mình lên thực đơn nhé?"
        )

    if not selection.items:
        return (
            "Hiện tại mình chưa tìm được món khớp hết các điều kiện lọc này. "
            "Bạn thử nới rộng ngân sách hoặc khẩu vị một chút để mình chọn lại món ngon cho bạn nhé!"
        )

    total_str = _format_vnd(selection.tong_tien)

    if not intent.can_mon_chinh and (intent.can_trang_mieng or intent.can_do_uong):
        if intent.can_trang_mieng and not intent.can_do_uong:
            names = ", ".join(x.ten_mon for x in selection.items)
            return (
                f"Để cân bằng vị giác thật tròn vị sau bữa hải sản, mình gợi ý bạn các món tráng miệng: {names}. "
                f"Bạn có thể bấm thêm món ưng ý vào giỏ ngay bên dưới nhé!"
            )
        if intent.can_do_uong and not intent.can_trang_mieng:
            names = ", ".join(x.ten_mon for x in selection.items)
            return (
                f"Mình chọn sẵn các đồ uống giải khát cực hợp với thực đơn của bạn gồm: {names}. "
                f"Bạn chọn món yêu thích bên dưới nhé!"
            )

    if intent.kieu_goi_y == "ban_day_du" or (intent.so_nguoi and intent.so_nguoi >= 4):
        n_main = sum(1 for x in selection.items if x.loai == "Food" and x.nhom_mon != "trang_mieng")
        n_des = sum(1 for x in selection.items if x.nhom_mon == "trang_mieng")
        n_drk = sum(1 for x in selection.items if x.loai == "Drink")

        parts = [f"{n_main} món hải sản & khai vị"]
        if n_des:
            parts.append(f"{n_des} món tráng miệng")
        if n_drk:
            parts.append(f"{n_drk} loại đồ uống")

        budget_note = ""
        if selection.ngan_sach_tong:
            if selection.trong_ngan_sach:
                budget_note = f" (nằm gọn trong ngân sách {_format_vnd(selection.ngan_sach_tong)})"
            else:
                budget_note = f" (phương án tiết kiệm nhất cho {selection.so_nguoi_ap_dung} người)"

        return (
            f"Mình đã lên thực đơn đầy đủ cho bàn {selection.so_nguoi_ap_dung} người gồm {', '.join(parts)} "
            f"với khẩu phần cân đối. Tổng chi phí toàn bàn là {total_str}{budget_note} — bạn có thể thêm từng món hoặc thêm trọn bộ bên dưới nhé!"
        )

    top_names = ", ".join(x.ten_mon for x in selection.items[:3])
    return (
        f"Dựa trên khẩu vị bạn yêu cầu và mô hình gợi ý của quán, mình đề xuất các món rất hợp gồm {top_names}"
        f"{'...' if len(selection.items) > 3 else ''}. Mời bạn xem chi tiết và thêm vào giỏ bên dưới nhé!"
    )


def compose_response(
    message: str,
    intent: ParsedChatIntent,
    selection: SelectionResult,
    prefer_llm: bool = True,
) -> tuple[str, str]:
    """
    Trả về (câu trả lời tự nhiên cho khách, nguồn sinh câu: 'gemini' hoặc 'fallback_template').
    """
    client = get_gemini_client() if prefer_llm else None
    if client is not None:
        from google.genai import types

        primary_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"

        if not intent.la_hoi_mon:
            context_block = (
                f"Tin nhắn của khách: {message}\n"
                "Trạng thái: Khách đang chào hỏi hoặc hỏi thông tin chung về nhà hàng 3TA (không yêu cầu chọn món). "
                "Hãy chào đón thân thiện, giải đáp ngắn gọn (nếu hỏi giờ mở cửa/địa chỉ) và mời khách nêu khẩu vị hoặc số người để tư vấn thực đơn."
            )
        else:
            lines = []
            for idx, it in enumerate(selection.items, start=1):
                lines.append(
                    f"{idx}. {it.ten_mon} ({it.nhom_mon}) — Số lượng: {it.so_luong} × {_format_vnd(it.don_gia)} = {_format_vnd(it.thanh_tien)} | Lý do: {it.ly_do}"
                )
            budget_str = _format_vnd(selection.ngan_sach_tong) if selection.ngan_sach_tong else "Không giới hạn"
            context_block = (
                f"Yêu cầu của khách: {message}\n"
                f"Số người áp dụng: {selection.so_nguoi_ap_dung} người\n"
                f"Ngân sách khách nêu: {budget_str} (Trong ngân sách: {'Có' if selection.trong_ngan_sach else 'Vượt nhẹ do mức tối thiểu'})\n"
                f"TỔNG TIỀN ĐÃ TÍNH SẴN: {_format_vnd(selection.tong_tien)}\n"
                f"DANH SÁCH MÓN ĐÃ CHỌN ({len(selection.items)} mục):\n"
                + ("\n".join(lines) if lines else "(Không có món nào khớp)")
            )

        try:
            resp = client.models.generate_content(
                model=primary_model,
                contents=context_block,
                config=types.GenerateContentConfig(
                    system_instruction=RESPONDER_SYSTEM_INSTRUCTION,
                    temperature=0.35,
                    max_output_tokens=240,
                ),
            )
            text = (resp.text or "").strip()
            if text:
                return text, f"gemini:{primary_model}"
        except Exception as exc:
            logger.warning("Gemini Responder (%s) gặp lỗi, chuyển sang fallback: %s", primary_model, exc)

    return fallback_compose_reply(message, intent, selection), "fallback_template"
