"""Thay thế chứng từ bán (Hóa đơn bán, 04/12/2026, §4.4 và §11.2).

Một chứng từ MỚI loại `thay_the` thay một hay nhiều chứng từ gốc CÙNG KHÁCH (NĐ 70/2025: một hóa đơn
thay nhiều hóa đơn sai cùng người mua). Gốc chuyển `replaced`, trỏ `thay_boi_id`, `het_hieu_luc_tu` = ngày
chứng từ thay thế: gốc không bị sửa số nào nên KHÔNG qua khoá kỳ, còn chứng từ mới qua khoá kỳ theo ngày của
nó. Báo cáo công nợ theo mốc ngày D coi gốc còn sinh nợ khi `het_hieu_luc_tu > D`, nên báo cáo kỳ cũ in
lại vẫn ra số cũ.

Hạn trả, tuổi nợ, ngày hoa hồng giữ theo gốc SỚM nhất (`ngay_tinh_han` và số ngày nợ chụp ở gốc đó).
Tiền khách đã trả trên gốc không bị viết lại: nó tự về quỹ tiền của đơn rồi cấn FIFO vào phần của chứng từ
thay thế (`receivable_rows`).
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.exc import IntegrityError

from ...models.accounting import (
    LOAI_CT_DIEU_CHINH,
    LOAI_CT_THAY_THE,
    SALES_INVOICE_REPLACED,
    TRANG_THAI_SINH_NO,
    SalesInvoice,
    SalesInvoiceLine,
)
from ..cong_no_khoa_ky import loi_ky_khoa
from .ghi import (
    HoaDonBanConflict,
    HoaDonBanNotFound,
    HoaDonBanService,
    HoaDonBanValidationError,
    _chuan,
)
from ..dinh_dang import ten_hoa_don
from .phan import dung_lai_phan


def _ten(hd: SalesInvoice) -> str:
    return ten_hoa_don(hd.ma, hd.invoice_number)


def thay_the(
    svc: HoaDonBanService, *, actor, goc_ids: list[int], lines: list[dict],
    ngay_chung_tu: date | None = None, invoice_symbol: str | None = None,
    invoice_number: str | None = None, invoice_date: date | None = None, ghi_chu: str | None = None,
) -> dict:
    from ..accounting_service import _business_today

    repo = svc.repo
    ids = sorted({int(i) for i in goc_ids})
    if not ids:
        raise HoaDonBanValidationError("Chọn ít nhất một chứng từ gốc để thay thế.")
    goc = repo.get_khoa_nhieu(ids)
    if len(goc) != len(ids):
        raise HoaDonBanNotFound("Không tìm thấy chứng từ gốc.")
    gocs = [goc[i] for i in ids]
    if len({g.customer_id for g in gocs}) != 1:
        raise HoaDonBanValidationError("Mọi chứng từ gốc phải cùng một khách.")
    for g in gocs:
        if g.loai == LOAI_CT_DIEU_CHINH:
            raise HoaDonBanValidationError(
                f"Chứng từ {_ten(g)} là hóa đơn điều chỉnh — thay thế chứng từ gốc, không thay điều chỉnh.")
        if g.status != TRANG_THAI_SINH_NO:
            raise HoaDonBanConflict(f"Chứng từ {_ten(g)} đã bị thay thế hoặc hủy — không thay thế được.")
    if repo.dieu_chinh_hieu_luc_cua(ids):
        raise HoaDonBanConflict(
            "Chứng từ gốc đã có hóa đơn điều chỉnh — hủy điều chỉnh trước, hoặc điều chỉnh tiếp thay vì thay thế.")

    khach = repo.khach(gocs[0].customer_id)
    if khach is None:
        raise HoaDonBanNotFound("Không tìm thấy khách hàng.")
    ngay = ngay_chung_tu or _business_today()
    muon_nhat = max(g.ngay_chung_tu for g in gocs)
    if ngay < muon_nhat:
        raise HoaDonBanValidationError("Ngày chứng từ thay thế không được trước ngày chứng từ gốc.")
    symbol, number, hd_date = svc._kiem_so(_chuan(invoice_symbol), _chuan(invoice_number), invoice_date, ngay)
    if number and repo.tim_trung(symbol, number):
        raise HoaDonBanConflict("Số và ký hiệu hóa đơn đã tồn tại.")
    # Dòng mới dùng lại được chính lượt đã ghi trên các gốc: gốc không còn chiếm số lượng.
    rows, don_theo_id, canh_bao = svc._dung_dong(
        khach.id, lines, bo_qua_hoa_don_id=ids, ngay_chung_tu=ngay, invoice_date=hd_date)

    goc_som = min(gocs, key=lambda g: (g.ngay_tinh_han, g.id))
    han = goc_som.ngay_tinh_han
    term = (goc_som.payment_term_days_snapshot if goc_som.payment_term_days_snapshot is not None
            else khach.payment_term_days)
    co_ke = any(r["ke_gia"] for r in rows)
    ke_pct = float(khach.ke_thue_tndn_pct if khach.ke_thue_tndn_pct is not None else 20)
    hd = SalesInvoice(
        customer_id=khach.id, invoice_symbol=symbol, invoice_number=number, invoice_date=hd_date,
        ngay_chung_tu=ngay, loai=LOAI_CT_THAY_THE, ngay_tinh_han=han, ghi_chu=_chuan(ghi_chu),
        amount_vnd=0, tien_truoc_thue=0, tien_thue=0, payment_term_days_snapshot=term,
        due_date=(han + timedelta(days=int(term))) if term is not None else None,
        customer_name_snapshot=khach.name, ke_thue_tndn_pct=ke_pct if co_ke else None,
        status=TRANG_THAI_SINH_NO, created_by_user_id=actor.id,
    )
    loi = loi_ky_khoa(repo.db, hd)      # chứng từ MỚI qua khoá kỳ theo ngày của nó; gốc thì không
    if loi:
        raise HoaDonBanValidationError(loi)
    try:
        hd.ma = svc.cap_ma()
        repo.them(hd)
        for r in rows:
            hd.lines.append(SalesInvoiceLine(**r))
        dung_lai_phan(repo.db, hd)
        for g in gocs:
            g.status = SALES_INVOICE_REPLACED
            g.thay_boi_id = hd.id
            g.het_hieu_luc_tu = ngay
        so_goc = ", ".join(_ten(g) for g in gocs)
        svc.audit.create(
            actor_user_id=actor.id, action="create_chung_tu_thay_the", target=f"sales_invoice:{hd.id}",
            detail=f"Thay {so_goc} — " + svc._mo_ta(hd, don_theo_id), commit=False)
        for g in gocs:
            svc.audit.create(
                actor_user_id=actor.id, action="replace_chung_tu_ban", target=f"sales_invoice:{g.id}",
                detail=f"Bị thay bởi {_ten(hd)} (ngày {ngay.strftime('%d/%m/%Y')})", commit=False)
        repo.luu(hd)
    except IntegrityError as exc:
        repo.rollback()
        raise HoaDonBanConflict("Số và ký hiệu hóa đơn đã tồn tại.") from exc
    return svc._ra(svc._lay(hd.id), day_du=True, canh_bao=canh_bao)
