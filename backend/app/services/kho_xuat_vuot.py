"""Luật "xuất vượt số yêu cầu" (chủ dự án chốt 16/12/2026: "cho vượt, không cần ghi lý do").

Xin 1.130 tờ nhưng kho đưa nguyên 3 ram là 1.500 tờ: sổ phải ghi đúng số đã đưa. MỘT hàm quyết định,
cả lúc lập phiếu, lúc ghi sổ lẫn cờ API cho màn hình đều gọi nó — màn hình không tự đoán loại.

CHO VƯỢT: yêu cầu XUẤT vật tư / giấy cho sản xuất (đề nghị của tổ, `san_xuat_vat_tu_de_nghi`) và
yêu cầu xuất nội bộ thường (người dùng tự lập ở màn Yêu cầu kho).

CHẶN (số xuất phải khớp một chứng từ khác): phiếu NHẬP, điều chuyển kho, nhập tay ở màn Tồn kho,
xuất giao hàng cho khách (chuyến giao), xuất hàng thương mại, giao vật tư cho nơi thuê gia công,
khuôn của tổ, và mọi dòng thành phẩm hay khuôn dù nằm trong yêu cầu nào.

Luật về TỒN của lô không đổi: phần vượt vẫn không lấy quá số còn của lô, phần xuất quá tồn theo cờ
`xuat_kho_am` có sẵn (In Hà Phương tắt cờ ấy nên không bao giờ âm).
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models.stock_request import REQ_XUAT
from .kho_giay import co_don_vi_goc

# Cột nguồn trên yêu cầu: có một cột nào khác rỗng nghĩa là yêu cầu sinh ra để khớp một chứng từ
# khác ⇒ số xuất không được vượt. Thêm nguồn xuất mới thì thêm cột vào đây, mặc định là CHẶN.
CAC_COT_NGUON_CHAN = (
    "delivery_trip_id", "luot_xuat_tm_id", "tgc_phieu_giao_id", "tgc_phieu_nhan_id",
    "tgc_don_dong_id", "khuon_cong_viec_id", "san_xuat_cong_viec_id", "vat_tu_tra_cong_viec_id",
    "purchase_delivery_id", "xuat_voucher_id", "kho_nguon_id", "phieu_giao_hang_id",
)


def yeu_cau_duoc_xuat_vuot(req) -> bool:
    """Mức yêu cầu: chỉ XUẤT thường, không điều chuyển, không nhập tay, không mang nguồn chứng từ khác."""
    if req is None or getattr(req, "loai", None) != REQ_XUAT:
        return False
    if getattr(req, "dieu_chuyen", False) or getattr(req, "nhap_tay", False):
        return False
    return not any(getattr(req, cot, None) for cot in CAC_COT_NGUON_CHAN)


def duoc_xuat_vuot(db: Session, req, dong=None, *, thanh_pham: set | None = None) -> bool:
    """Dòng `dong` của yêu cầu `req` có được xuất vượt số còn phải cấp không.

    `dong=None` hỏi cả yêu cầu (có ít nhất một dòng vật tư cho vượt). `thanh_pham`: tập khoá
    `(hang_loai, hang_id)` là thành phẩm đã tra sẵn (gọi cho nhiều dòng thì truyền vào, khỏi tra lại)."""
    if not yeu_cau_duoc_xuat_vuot(req):
        return False
    dongs = [dong] if dong is not None else list(getattr(req, "lines", []) or [])
    ung_vien = [d for d in dongs if co_don_vi_goc(d.hang_loai)]
    if not ung_vien:
        return False
    if thanh_pham is None:
        from .kho_thanh_pham import hang_thanh_pham

        thanh_pham = hang_thanh_pham(db, [(d.hang_loai, d.hang_id) for d in ung_vien])
    return any((d.hang_loai, d.hang_id) not in thanh_pham for d in ung_vien)
