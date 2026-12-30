"""Ô quyền theo LOẠI chứng từ bán: thương mại tách khỏi sản xuất (docs/design-ha-phuong-30-11-2026.md
phần 4, chỉ In Hà Phương).

Bật phân hệ `thuong_mai` thì đơn thương mại đi ô `don_ban_thuong_mai`, báo giá thương mại đi ô
`bao_gia_thuong_mai`; mọi chứng từ còn lại vẫn đi `don_hang_ban` / `bao_gia`. Tắt phân hệ (Sao Việt
Nhật) thì mọi chứng từ đi ô cũ như trước, hai ô mới không ai có (`phan_he.MODULE_CUA_PHAN_HE`)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.order import SOURCE_THUONG_MAI, Order
from ..phan_he import THUONG_MAI, tat

DON_SAN_XUAT = "don_hang_ban"
DON_THUONG_MAI = "don_ban_thuong_mai"
BAO_GIA_SAN_XUAT = "bao_gia"
BAO_GIA_THUONG_MAI = "bao_gia_thuong_mai"


def tach_loai() -> bool:
    """Bản cài có tách thương mại khỏi sản xuất không (= phân hệ `thuong_mai` đang bật)."""
    return not tat(THUONG_MAI)


def module_cua_loai_don(loai: str | None) -> str:
    """`loai` là "thuong_mai" | "san_xuat" | None (None = bản cài không tách)."""
    return DON_THUONG_MAI if loai == "thuong_mai" and tach_loai() else DON_SAN_XUAT


def module_cua_don(order: Order) -> str:
    return module_cua_loai_don("thuong_mai" if order.source_type == SOURCE_THUONG_MAI else "san_xuat")


def module_cua_don_id(db: Session, order_id: int) -> str:
    """Không có đơn ⇒ ô sản xuất (route sau đó tự trả 404 như cũ)."""
    if not tach_loai():
        return DON_SAN_XUAT
    nguon = db.execute(select(Order.source_type).where(Order.id == order_id)).scalar_one_or_none()
    return DON_THUONG_MAI if nguon == SOURCE_THUONG_MAI else DON_SAN_XUAT


def o_huy_don_da_chot(db: Session, order_id: int) -> tuple[str, str]:
    """Ô (dòng, cột) cho thao tác trên đơn ĐÃ CHỐT. Đơn chốt rồi thì Kinh doanh thôi thao tác, cả đơn sản xuất
    lẫn đơn thương mại, cần ô riêng "Sửa, hủy đơn đã chốt" (chủ chốt 26/12/2026, mg `0549`)."""
    return module_cua_don_id(db, order_id), "approve_exception"


def module_cua_loai_bao_gia(loai: str | None) -> str:
    return BAO_GIA_THUONG_MAI if loai == "thuong_mai" and tach_loai() else BAO_GIA_SAN_XUAT


def module_cua_bao_gia(quote) -> str:
    return module_cua_loai_bao_gia(getattr(quote, "loai", None))


def module_cua_bao_gia_id(db: Session, quote_id: int) -> str:
    """Không có báo giá ⇒ ô in ấn (route sau đó tự trả 404 như cũ)."""
    if not tach_loai():
        return BAO_GIA_SAN_XUAT
    from ..models.quotation import Quote

    loai = db.execute(select(Quote.loai).where(Quote.id == quote_id)).scalar_one_or_none()
    return module_cua_loai_bao_gia(loai)


def loai_don_duoc_xem(authz, user) -> set[str] | None:
    """Loại đơn người này đọc được — lọc các bảng đơn nằm ở màn khác (ngăn khách hàng). None = bản
    cài không tách, đọc như cũ."""
    if not tach_loai():
        return None
    return {loai for loai, m in (("san_xuat", DON_SAN_XUAT), ("thuong_mai", DON_THUONG_MAI))
            if authz.can(user, m, "read")}


def loai_bao_gia_duoc_xem(authz, user) -> set[str] | None:
    if not tach_loai():
        return None
    return {loai for loai, m in (("in_an", BAO_GIA_SAN_XUAT), ("thuong_mai", BAO_GIA_THUONG_MAI))
            if authz.can(user, m, "read")}
