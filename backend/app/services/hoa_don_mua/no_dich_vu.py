"""NỢ DỊCH VỤ của Hóa đơn mua (04/12/2026, Task 6) — phần ĐỌC, chỉ phụ thuộc models.

Dòng dịch vụ (xăng dầu, cước, sửa chữa… không qua phiếu mua) sinh nợ từ CHÍNH hóa đơn:

  · Nợ của một hóa đơn = Σ `thanh_tien` các dòng `dich_vu` của hóa đơn CÒN HIỆU LỰC.
  · Hạn trả = `purchase_invoices.due_date` (ngày hóa đơn + điều khoản NCC, đã chốt lúc ghi).
  · Đã chi = Σ dòng phiếu chi (`payment_voucher_lines.purchase_invoice_id`) của phiếu `paid`.
  · Còn nợ = nợ − đã chi. Trần phiếu chi dịch vụ = còn nợ của hóa đơn.

Dòng HÀNG của hóa đơn không sinh nợ ở đây (nợ hàng sinh từ đợt giao). Phiếu chi gắn NCC mà không trỏ
gì vẫn là trả trước, sổ 331 đã cộng nó — nên số dư 331 không bị tính hai lần: cột "còn nợ" của từng
hóa đơn chỉ trừ phiếu chi có liên kết.

Mọi hàm chạy MỘT lượt truy vấn cho cả lô (không N+1).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ...models.accounting import PAYMENT_VOUCHER_PAID, PaymentVoucher, PaymentVoucherLine
from ...models.purchase import (
    PI_CANCELLED,
    PI_ISSUED,
    PIL_DICH_VU,
    PurchaseInvoice,
    PurchaseInvoiceLine,
)


@dataclass(frozen=True)
class KhoanDichVu:
    """Một hóa đơn mua có dòng dịch vụ, nhìn như MỘT khoản nợ."""

    id: int
    supplier_id: int
    #: Ký hiệu + số ("AA/26E 0001") — nhãn hiển thị.
    so: str
    #: Ký hiệu và số hóa đơn tách riêng cho sổ 331 (cột Số hóa đơn / Ký hiệu).
    ky_hieu: str
    so_hd: str
    invoice_date: date
    han: date | None
    tien: int
    da_chi: int
    dien_giai: str | None
    ma: str | None = None

    @property
    def con_no(self) -> int:
        return max(0, self.tien - self.da_chi)


def nhan_hoa_don(ky_hieu: str | None, so: str | None) -> str:
    return " ".join(x for x in ((ky_hieu or "").strip(), (so or "").strip()) if x)


def ngay_chi_phieu(paid_at: datetime | None, voucher_date: date) -> date:
    """Ngày tiền THỰC SỰ rời két — cùng luật `AccountingService._ngay_chi`."""
    return paid_at.date() if paid_at is not None else voucher_date


def da_chi_theo_hoa_don(
    db: Session, hoa_don_ids, *, den_ngay: date | None = None
) -> dict[int, int]:
    """`{id hóa đơn: Σ tiền phiếu chi ĐÃ CHI trỏ vào}`; `den_ngay` = chỉ tính phiếu chi tới hết ngày đó."""
    ids = [int(i) for i in hoa_don_ids]
    if not ids:
        return {}
    ra: dict[int, int] = {}
    for hid, tien, paid_at, ngay_ct in db.execute(
        select(
            PaymentVoucherLine.purchase_invoice_id, PaymentVoucherLine.amount_vnd,
            PaymentVoucher.paid_at, PaymentVoucher.voucher_date,
        )
        .join(PaymentVoucher, PaymentVoucher.id == PaymentVoucherLine.payment_voucher_id)
        .where(
            PaymentVoucherLine.purchase_invoice_id.in_(ids),
            PaymentVoucher.status == PAYMENT_VOUCHER_PAID,
        )
    ).all():
        if den_ngay is not None and ngay_chi_phieu(paid_at, ngay_ct) > den_ngay:
            continue
        ra[int(hid)] = ra.get(int(hid), 0) + int(tien)
    return ra


def khoan_dich_vu(
    db: Session, *, supplier_id: int | None = None, den_ngay: date | None = None,
    hoa_don_id: int | None = None,
) -> list[KhoanDichVu]:
    """Các hóa đơn mua có dòng dịch vụ (tiền > 0), mới nhất sau cùng theo (ngày hóa đơn, id).

    Không `den_ngay`: chỉ hóa đơn `issued` (ảnh chụp hôm nay), đã chi = mọi phiếu chi đã chi.
    Có `den_ngay` (sổ 331 theo kỳ): hóa đơn có ngày <= `den_ngay` và còn hiệu lực TẠI ngày đó (huỷ
    sau ngày đó vẫn tính), đã chi = phiếu chi tới hết ngày đó."""
    cau = (
        select(
            PurchaseInvoice.id, PurchaseInvoice.supplier_id, PurchaseInvoice.invoice_symbol,
            PurchaseInvoice.invoice_number, PurchaseInvoice.invoice_date, PurchaseInvoice.due_date,
            PurchaseInvoice.status, PurchaseInvoice.cancelled_at,
            func.sum(PurchaseInvoiceLine.thanh_tien), func.min(PurchaseInvoiceLine.dien_giai), PurchaseInvoice.ma,
        )
        .join(PurchaseInvoiceLine, PurchaseInvoiceLine.purchase_invoice_id == PurchaseInvoice.id)
        .where(PurchaseInvoiceLine.kind == PIL_DICH_VU)
        .group_by(
            PurchaseInvoice.id, PurchaseInvoice.supplier_id, PurchaseInvoice.invoice_symbol,
            PurchaseInvoice.invoice_number, PurchaseInvoice.invoice_date, PurchaseInvoice.due_date,
            PurchaseInvoice.status, PurchaseInvoice.cancelled_at, PurchaseInvoice.ma,
        )
        .order_by(PurchaseInvoice.invoice_date, PurchaseInvoice.id)
    )
    if supplier_id is not None:
        cau = cau.where(PurchaseInvoice.supplier_id == supplier_id)
    if hoa_don_id is not None:
        cau = cau.where(PurchaseInvoice.id == hoa_don_id)
    if den_ngay is None:
        cau = cau.where(PurchaseInvoice.status == PI_ISSUED)
    else:
        cau = cau.where(PurchaseInvoice.invoice_date <= den_ngay)
    rows = []
    ma_theo_id: dict[int, str | None] = {}
    for hid, ncc, ky_hieu, so, ngay, han, tt, huy_luc, tien, dien_giai, ma in db.execute(cau).all():
        if den_ngay is not None and tt == PI_CANCELLED and not (
            huy_luc is not None and huy_luc.date() > den_ngay
        ):
            continue
        if not int(tien or 0):
            continue
        ma_theo_id[int(hid)] = ma
        rows.append((
            int(hid), int(ncc), nhan_hoa_don(ky_hieu, so), (ky_hieu or ""), so, ngay, han, int(tien), dien_giai,
        ))
    da_chi = da_chi_theo_hoa_don(db, [r[0] for r in rows], den_ngay=den_ngay)
    return [
        KhoanDichVu(hid, ncc, nhan, ky, so, ngay, han, tien, da_chi.get(hid, 0), dien_giai, ma_theo_id.get(hid))
        for hid, ncc, nhan, ky, so, ngay, han, tien, dien_giai in rows
    ]


def khoan_dich_vu_cua(db: Session, hoa_don_id: int) -> KhoanDichVu | None:
    """Khoản dịch vụ của MỘT hóa đơn còn hiệu lực (None = không có dòng dịch vụ hoặc đã huỷ)."""
    return next(iter(khoan_dich_vu(db, hoa_don_id=hoa_don_id)), None)


def no_dich_vu_ncc(db: Session, supplier_id: int) -> int:
    """Tổng còn nợ dịch vụ của một NCC (hạn mức NCC, màn Công nợ phải trả)."""
    return sum(k.con_no for k in khoan_dich_vu(db, supplier_id=supplier_id))


def dong_chi_dich_vu(db: Session, hoa_don_ids) -> list[PaymentVoucherLine]:
    """Các dòng phiếu chi ĐÃ CHI trỏ vào các hóa đơn đã cho, kèm phiếu và dòng của phiếu (một lượt)."""
    ids = [int(i) for i in hoa_don_ids]
    if not ids:
        return []
    return list(db.execute(
        select(PaymentVoucherLine)
        .join(PaymentVoucher, PaymentVoucher.id == PaymentVoucherLine.payment_voucher_id)
        .where(
            PaymentVoucherLine.purchase_invoice_id.in_(ids),
            PaymentVoucher.status == PAYMENT_VOUCHER_PAID,
        )
        .options(selectinload(PaymentVoucherLine.voucher).selectinload(PaymentVoucher.lines))
        .order_by(PaymentVoucherLine.id)
    ).scalars())


def dien_giai_theo_id(db: Session, hoa_don_ids) -> dict[int, str]:
    """`{id hóa đơn: diễn giải dòng dịch vụ đầu tiên}` — chữ hiện ở dòng dịch vụ của phiếu chi (một lượt)."""
    ids = sorted({int(i) for i in hoa_don_ids if i is not None})
    if not ids:
        return {}
    return {
        int(i): d
        for i, d in db.execute(
            select(PurchaseInvoiceLine.purchase_invoice_id, func.min(PurchaseInvoiceLine.dien_giai))
            .where(PurchaseInvoiceLine.purchase_invoice_id.in_(ids), PurchaseInvoiceLine.kind == PIL_DICH_VU)
            .group_by(PurchaseInvoiceLine.purchase_invoice_id)
        ).all()
        if d
    }


def nhan_hoa_don_theo_id(db: Session, hoa_don_ids) -> dict[int, str]:
    """`{id hóa đơn: "ký hiệu số"}` — nhãn cho dòng phiếu chi trỏ hóa đơn (một lượt)."""
    ids = sorted({int(i) for i in hoa_don_ids if i is not None})
    if not ids:
        return {}
    return {
        int(i): nhan_hoa_don(ky_hieu, so)
        for i, ky_hieu, so in db.execute(
            select(PurchaseInvoice.id, PurchaseInvoice.invoice_symbol, PurchaseInvoice.invoice_number)
            .where(PurchaseInvoice.id.in_(ids))
        ).all()
    }


def ma_hoa_don_theo_id(db: Session, hoa_don_ids) -> dict[int, str]:
    """`{id hóa đơn: mã nội bộ}` — cho dòng phiếu chi trỏ hóa đơn (một lượt)."""
    ids = sorted({int(i) for i in hoa_don_ids if i is not None})
    if not ids:
        return {}
    return {
        int(i): ma
        for i, ma in db.execute(
            select(PurchaseInvoice.id, PurchaseInvoice.ma).where(PurchaseInvoice.id.in_(ids))
        ).all()
        if ma
    }
