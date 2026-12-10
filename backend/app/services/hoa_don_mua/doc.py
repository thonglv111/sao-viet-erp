"""Phần ĐỌC của Hóa đơn mua — chỉ phụ thuộc models, để `purchase_service`, `accounting_service` và
`bao_cao_cong_no` import mà không kéo vòng (phần ghi `ghi.py` cần `purchase_service`).

Mọi hàm nhận `db` và chạy MỘT lượt truy vấn cho cả lô id. Chỉ hoá đơn CÒN HIỆU LỰC (`issued`) được
tính; hoá đơn huỷ coi như không có.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..dinh_dang import ten_hoa_don
from ...models.purchase import (
    PI_ISSUED,
    PIL_HANG,
    PurchaseDeliveryLine,
    PurchaseInvoice,
    PurchaseInvoiceLine,
)

#: Sai số khi so số lượng thập phân (cột `Numeric(14,2)`).
_EPS = 1e-9


@dataclass(frozen=True)
class HoaDonNhe:
    """Một hoá đơn nhìn từ ĐỢT GIAO: đủ để hiện ký hiệu / số / ngày, không kéo cả dòng."""

    id: int
    supplier_id: int
    invoice_symbol: str
    invoice_number: str
    invoice_date: date
    ma: str | None = None


def hoa_don_cua_dot(db: Session, delivery_ids) -> dict[int, list[HoaDonNhe]]:
    """`{id đợt: [hoá đơn còn hiệu lực có dòng hàng trỏ vào đợt]}`, sắp theo (ngày hoá đơn, id).
    Đợt chưa có hoá đơn không có khoá."""
    ids = [int(i) for i in delivery_ids]
    if not ids:
        return {}
    rows = db.execute(
        select(
            PurchaseDeliveryLine.delivery_id,
            PurchaseInvoice.id,
            PurchaseInvoice.supplier_id,
            PurchaseInvoice.invoice_symbol,
            PurchaseInvoice.invoice_number,
            PurchaseInvoice.invoice_date,
            PurchaseInvoice.ma,
        )
        .join(PurchaseInvoiceLine, PurchaseInvoiceLine.purchase_delivery_line_id == PurchaseDeliveryLine.id)
        .join(PurchaseInvoice, PurchaseInvoice.id == PurchaseInvoiceLine.purchase_invoice_id)
        .where(
            PurchaseDeliveryLine.delivery_id.in_(ids),
            PurchaseInvoice.status == PI_ISSUED,
        )
        .distinct()
        .order_by(PurchaseInvoice.invoice_date, PurchaseInvoice.id)
    ).all()
    ra: dict[int, list[HoaDonNhe]] = {}
    for did, hid, ncc, ky_hieu, so, ngay, ma in rows:
        ra.setdefault(int(did), []).append(HoaDonNhe(int(hid), int(ncc), ky_hieu or "", so, ngay, ma))
    return ra


def ngay_hoa_don_som_cua_dot(db: Session, delivery_ids) -> dict[int, date]:
    """`{id đợt: ngày hoá đơn SỚM NHẤT còn hiệu lực}` — gốc tính hạn trả của đợt (`tinh_han_dot`)."""
    return {
        did: min(h.invoice_date for h in ds)
        for did, ds in hoa_don_cua_dot(db, delivery_ids).items()
    }


def da_ghi_chi_tiet(
    db: Session, delivery_line_ids, *, bo_qua_hoa_don_id: int | None = None
) -> dict[int, tuple[float, int]]:
    """`{id dòng đợt: (Σ số lượng, Σ thành tiền)}` đã ghi trên các dòng hoá đơn còn hiệu lực.
    `bo_qua_hoa_don_id` = bỏ chính hoá đơn đang sửa ra khỏi tổng (sửa dòng của nó không tự đụng vào
    số của mình)."""
    ids = [int(i) for i in delivery_line_ids]
    if not ids:
        return {}
    cau = (
        select(
            PurchaseInvoiceLine.purchase_delivery_line_id,
            func.sum(PurchaseInvoiceLine.qty),
            func.sum(PurchaseInvoiceLine.thanh_tien),
        )
        .join(PurchaseInvoice, PurchaseInvoice.id == PurchaseInvoiceLine.purchase_invoice_id)
        .where(
            PurchaseInvoiceLine.purchase_delivery_line_id.in_(ids),
            PurchaseInvoiceLine.kind == PIL_HANG,
            PurchaseInvoice.status == PI_ISSUED,
        )
        .group_by(PurchaseInvoiceLine.purchase_delivery_line_id)
    )
    if bo_qua_hoa_don_id is not None:
        cau = cau.where(PurchaseInvoice.id != bo_qua_hoa_don_id)
    return {int(i): (float(q or 0), int(t or 0)) for i, q, t in db.execute(cau).all()}


def da_ghi_theo_dong_dot(
    db: Session, delivery_line_ids, *, bo_qua_hoa_don_id: int | None = None
) -> dict[int, float]:
    """`{id dòng đợt: Σ số lượng đã ghi trên hoá đơn còn hiệu lực}` — xem `da_ghi_chi_tiet`."""
    return {
        i: q
        for i, (q, _t) in da_ghi_chi_tiet(
            db, delivery_line_ids, bo_qua_hoa_don_id=bo_qua_hoa_don_id
        ).items()
    }


def dot_thieu_hoa_don(db: Session, delivery_ids) -> set[int]:
    """Các đợt còn SỐ LƯỢNG chưa có dòng hoá đơn còn hiệu lực trỏ tới: có ít nhất một dòng đợt mà
    tổng số đã ghi < số nhận. Nghĩa của bộ lọc "đợt giao còn nợ chưa ghi hoá đơn" từ 04/12/2026
    (trước đó là "đợt chưa có số hoá đơn")."""
    ids = [int(i) for i in delivery_ids]
    if not ids:
        return set()
    dong = db.execute(
        select(PurchaseDeliveryLine.id, PurchaseDeliveryLine.delivery_id, PurchaseDeliveryLine.quantity)
        .where(PurchaseDeliveryLine.delivery_id.in_(ids))
    ).all()
    da_ghi = da_ghi_theo_dong_dot(db, [d[0] for d in dong])
    return {
        int(did) for lid, did, qty in dong
        if float(qty) - da_ghi.get(int(lid), 0.0) > _EPS
    }


def phieu_co_dong_hoa_don(db: Session, purchase_request_id: int) -> list[str]:
    """Số hoá đơn (ký hiệu + số) còn hiệu lực có dòng hàng trỏ vào ĐỢT GIAO của phiếu mua này — rỗng
    là không có. Dùng để chặn xoá đợt / huỷ phiếu / lùi trạng thái khi đã có hoá đơn."""
    rows = db.execute(
        select(PurchaseInvoice.invoice_symbol, PurchaseInvoice.invoice_number, PurchaseInvoice.ma)
        .join(PurchaseInvoiceLine, PurchaseInvoiceLine.purchase_invoice_id == PurchaseInvoice.id)
        .where(
            PurchaseInvoiceLine.purchase_request_id == purchase_request_id,
            PurchaseInvoiceLine.kind == PIL_HANG,
            PurchaseInvoice.status == PI_ISSUED,
        )
        .distinct()
        .order_by(PurchaseInvoice.invoice_number)
    ).all()
    return [ten_hoa_don(ma, so, ky_hieu) for ky_hieu, so, ma in rows]


def dong_dot_co_hoa_don(db: Session, delivery_line_ids) -> dict[int, list[str]]:
    """`{id dòng đợt: [số hoá đơn còn hiệu lực trỏ vào]}` — chặn bỏ dòng khỏi đợt."""
    ids = [int(i) for i in delivery_line_ids]
    if not ids:
        return {}
    rows = db.execute(
        select(
            PurchaseInvoiceLine.purchase_delivery_line_id,
            PurchaseInvoice.invoice_symbol,
            PurchaseInvoice.invoice_number,
            PurchaseInvoice.ma,
        )
        .join(PurchaseInvoice, PurchaseInvoice.id == PurchaseInvoiceLine.purchase_invoice_id)
        .where(
            PurchaseInvoiceLine.purchase_delivery_line_id.in_(ids),
            PurchaseInvoice.status == PI_ISSUED,
        )
        .distinct()
    ).all()
    ra: dict[int, list[str]] = {}
    for lid, ky_hieu, so, ma in rows:
        ra.setdefault(int(lid), []).append(ten_hoa_don(ma, so, ky_hieu))
    return ra


def so_hoa_don_ghep(hoa_don: list[HoaDonNhe]) -> str | None:
    """Các số hoá đơn KHÁC NHAU của một đợt ghép bằng dấu chấm phẩy (sổ 331: một dòng mỗi đợt)."""
    so: list[str] = []
    for h in hoa_don:
        if h.invoice_number not in so:
            so.append(h.invoice_number)
    return "; ".join(so) or None


def ma_hoa_don_ghep(hoa_don: list[HoaDonNhe]) -> str | None:
    """Mã nội bộ các hóa đơn của một đợt, ghép bằng dấu chấm phẩy."""
    return "; ".join(h.ma for h in hoa_don if h.ma) or None
