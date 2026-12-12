"""Khuôn của một việc ở bàn tổ.

`san_xuat_cong_viec.khuon_json` là ảnh chụp lúc phát hành. Từ bản bốn loại khuôn một bước có thể
mang nhiều khuôn nên ảnh chụp là LIST; việc phát hành trước đó vẫn mang một DICT (một khuôn).
Mọi chỗ đọc khuôn của việc đi qua đây, để dạng cũ không bao giờ làm vỡ tổ.
"""
from __future__ import annotations


def ds_khuon(cv) -> list[dict]:
    """Các khuôn của việc, theo thứ tự kế hoạch chọn. Việc không dùng khuôn trả list rỗng."""
    raw = getattr(cv, "khuon_json", None)
    if not raw:
        return []
    if isinstance(raw, dict):
        return [raw]
    return [k for k in raw if k]


def ma_khuon(cv) -> str:
    """Mã các khuôn nối bằng dấu cách, dùng cho câu chặn và dòng nhật ký. Rỗng nếu không có."""
    return " ".join(str(k.get("ma") or "").strip() for k in ds_khuon(cv) if k.get("ma"))
