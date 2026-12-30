"""Điều chỉnh chứng từ bán (Hóa đơn bán, 04/12/2026, §4.4, §9b và §11.3).

Chứng từ loại `dieu_chinh` có dòng dương hoặc âm; mỗi dòng trỏ MỘT dòng của chứng từ gốc / thay thế còn
sinh nợ (nên một chứng từ điều chỉnh được nhiều hóa đơn gốc của cùng khách một lần). Gốc không đổi trạng
thái, không bị sửa: nợ của phần = gốc + điều chỉnh (reader công nợ cộng dòng điều chỉnh vào phần gốc).
Điều chỉnh âm làm phần thu vượt nợ thì phần thừa vào quỹ tiền của đơn → tiền chờ trả lại khách.

Hai cách điều chỉnh một dòng, đúng một trong hai:
· `qty` (±): hàng trả lại / đo lại. Tiền, chiết khấu, kê của dòng đi theo tỷ lệ số lượng (cộng dồn bằng
  `phan_theo_sl`, nên trả hết thì về 0). Ghi chiết khấu / kê chưa chi thì số phải chi tự hạ; đã chi rồi thì
  phần thừa thành một dòng "Thu hồi …" cộng vào chứng từ điều chỉnh (§9b) — nợ của phần tăng đúng bấy nhiêu,
  tiền chờ trả lại của đơn bị trừ trước, phiếu chi cũ không bị sửa.
· `tien_truoc_thue` (±): giảm giá, sai đơn giá. VAT theo dòng gốc; không đụng chiết khấu / kê.
"""
from __future__ import annotations

from datetime import date, timedelta
from fractions import Fraction

from sqlalchemy.exc import IntegrityError

from ...models.accounting import (
    DONG_CT_HANG,
    DONG_CT_KHAC,
    LOAI_CT_DIEU_CHINH,
    LOAI_CT_GOC,
    LOAI_CT_THAY_THE,
    TRANG_THAI_SINH_NO,
    SalesInvoice,
    SalesInvoiceLine,
)
from ...repositories.phieu_giao_hang_repo import PhieuGiaoHangRepository
from ..chi_ck_ke import DIEN_GIAI_THU_HOI, TEN_LOAI, ck_ke_chi_thua, ck_ke_theo_ty_le
from ..cong_no_khoa_ky import loi_ky_khoa
from ..dinh_dang import so_vn, ten_hoa_don
from .ghi import (
    HoaDonBanConflict,
    HoaDonBanNotFound,
    HoaDonBanService,
    HoaDonBanValidationError,
    _chuan,
    cau_cho_nhap,
)
from .gia_tri_luot import KIND_TM, KIND_TRIP, gia_tri_theo_dong_luot
from .phan import dung_lai_phan

KHONG = {"qty": 0, "truoc": 0, "thanh": 0, "ck": 0, "ke": 0}


def _ten(hd: SalesInvoice) -> str:
    return ten_hoa_don(hd.ma, hd.invoice_number)


def _theo_sl(x: int, q: int, g: int) -> int:
    """Phần `x` của dòng gốc `g` ứng với số lượng hiệu lực `q` — làm tròn xuống, KHÔNG chặn trên `g`."""
    return int(Fraction(int(x) * int(q), int(g)))


def _dong_theo_so_luong(svc: HoaDonBanService, goc: SalesInvoiceLine, qty: int, da: dict,
                        dien_giai: str | None, nhan: str) -> dict:
    if goc.kind != DONG_CT_HANG or not goc.qty or goc.qty <= 0:
        raise HoaDonBanValidationError(f"{nhan} không có số lượng — điều chỉnh theo tiền.")
    g = int(goc.qty)
    q_cu = g + da["qty"]
    q_moi = q_cu + qty
    if q_moi < 0:
        raise HoaDonBanValidationError(
            f"{nhan}: giảm {-qty} vượt số lượng còn hiệu lực của dòng ({q_cu}).")
    if q_moi > g:
        # Tăng lại quá số đã ghi ở gốc: chỉ được tới số khách đã nhận mà chứng từ khác chưa chiếm.
        luot = int(goc.delivery_trip_id or goc.luot_xuat_tm_id)
        kind = KIND_TRIP if goc.delivery_trip_id else KIND_TM
        khoa = (int(goc.order_line_id), kind, luot)
        gt = gia_tri_theo_dong_luot(svc.repo.db, goc.order_id).get(khoa)
        da_ghi = svc.repo.da_ghi_theo_cap(goc.order_id).get(khoa) or {"qty": g}
        gioi_han = (int(gt.qty_giao) if gt is not None else g) - (int(da_ghi["qty"]) - g)
        from ..phieu_giao_hang.kho import tra_cho_kho

        cho, phieu_cho = tra_cho_kho(svc.repo.db, goc.order_id).get(khoa, (0, []))
        if cho and q_moi > gioi_han - cho:
            raise HoaDonBanValidationError(cau_cho_nhap(nhan, phieu_cho, cho, max(0, gioi_han - cho)))
        if q_moi > gioi_han:
            raise HoaDonBanValidationError(f"{nhan}: tăng vượt số khách đã nhận chưa ghi (tối đa {gioi_han}).")
    thanh = _theo_sl(goc.thanh_tien, q_moi, g) - _theo_sl(goc.thanh_tien, q_cu, g)
    truoc = _theo_sl(goc.tien_truoc_thue, q_moi, g) - _theo_sl(goc.tien_truoc_thue, q_cu, g)
    ck_moi, ke_moi = ck_ke_theo_ty_le(goc.chiet_khau, goc.ke_gia, g, q_moi)
    ck_cu, ke_cu = ck_ke_theo_ty_le(goc.chiet_khau, goc.ke_gia, g, q_cu)
    return {
        "kind": goc.kind, "order_id": goc.order_id, "order_line_id": goc.order_line_id,
        "delivery_trip_id": goc.delivery_trip_id, "luot_xuat_tm_id": goc.luot_xuat_tm_id,
        "goc_line_id": goc.id, "dien_giai": dien_giai, "qty": qty, "don_gia": goc.don_gia,
        "vat_pct": int(goc.vat_pct or 0), "tien_truoc_thue": truoc, "tien_thue": thanh - truoc,
        "thanh_tien": thanh, "chiet_khau": ck_moi - ck_cu, "ke_gia": ke_moi - ke_cu,
    }


def _dong_theo_tien(goc: SalesInvoiceLine, tien: int, dien_giai: str | None) -> dict:
    vat = int(goc.vat_pct or 0)
    thue = (1 if tien > 0 else -1) * (abs(tien) * vat // 100)
    return {
        "kind": goc.kind, "order_id": goc.order_id, "order_line_id": goc.order_line_id,
        "delivery_trip_id": goc.delivery_trip_id, "luot_xuat_tm_id": goc.luot_xuat_tm_id,
        "goc_line_id": goc.id, "dien_giai": dien_giai, "qty": None, "don_gia": None, "vat_pct": vat,
        "tien_truoc_thue": tien, "tien_thue": thue, "thanh_tien": tien + thue, "chiet_khau": 0, "ke_gia": 0,
    }


def dieu_chinh(
    svc: HoaDonBanService, *, actor, lines: list[dict], ngay_chung_tu: date | None = None,
    invoice_symbol: str | None = None, invoice_number: str | None = None,
    invoice_date: date | None = None, ghi_chu: str | None = None,
) -> dict:
    from ..accounting_service import _business_today

    repo = svc.repo
    if not lines:
        raise HoaDonBanValidationError("Chứng từ điều chỉnh phải có ít nhất một dòng.")
    goc_line_ids = [int(l["goc_line_id"]) for l in lines]
    if len(set(goc_line_ids)) != len(goc_line_ids):
        raise HoaDonBanValidationError("Mỗi dòng gốc chỉ điều chỉnh một lần trong một chứng từ — gộp số lại.")
    dong_goc = repo.dong_theo_id(goc_line_ids)
    if len(dong_goc) != len(goc_line_ids):
        raise HoaDonBanNotFound("Không tìm thấy dòng của chứng từ gốc.")
    goc = repo.get_khoa_nhieu({l.sales_invoice_id for l in dong_goc.values()})
    for khach_id in sorted({g.customer_id for g in goc.values()}):
        PhieuGiaoHangRepository(repo.db).khoa_khach(khach_id)
    if len({g.customer_id for g in goc.values()}) != 1:
        raise HoaDonBanValidationError("Mọi dòng điều chỉnh phải thuộc chứng từ gốc của cùng một khách.")
    for g in goc.values():
        if g.loai not in (LOAI_CT_GOC, LOAI_CT_THAY_THE):
            raise HoaDonBanValidationError(
                f"Chứng từ {_ten(g)} là hóa đơn điều chỉnh — điều chỉnh dòng của chứng từ gốc hoặc thay thế.")
        if g.status != TRANG_THAI_SINH_NO:
            raise HoaDonBanConflict(f"Chứng từ {_ten(g)} đã bị thay thế hoặc hủy — không điều chỉnh được.")
    khach = repo.khach(next(iter(goc.values())).customer_id)
    if khach is None:
        raise HoaDonBanNotFound("Không tìm thấy khách hàng.")

    ngay = ngay_chung_tu or _business_today()
    if ngay < max(g.ngay_chung_tu for g in goc.values()):
        raise HoaDonBanValidationError("Ngày điều chỉnh không được trước ngày chứng từ gốc.")
    symbol, number, hd_date = svc._kiem_so(_chuan(invoice_symbol), _chuan(invoice_number), invoice_date, ngay)
    if number and repo.tim_trung(symbol, number):
        raise HoaDonBanConflict("Số và ký hiệu hóa đơn đã tồn tại.")
    svc._kiem_ngay({}, ngay_chung_tu=ngay, invoice_date=hd_date)

    da_dc = repo.da_dieu_chinh_theo_dong(goc_line_ids, list(DIEN_GIAI_THU_HOI.values()))
    rows: list[dict] = []
    for l in lines:
        g = dong_goc[int(l["goc_line_id"])]
        qty, tien = int(l.get("qty") or 0), int(l.get("tien_truoc_thue") or 0)
        if bool(qty) == bool(tien):
            raise HoaDonBanValidationError("Mỗi dòng điều chỉnh chọn đúng một: số lượng hoặc tiền (khác 0).")
        nhan = f"Dòng của {_ten(goc[g.sales_invoice_id])}"
        da = da_dc.get(g.id, KHONG)
        dien_giai = _chuan(l.get("dien_giai"))
        r = _dong_theo_so_luong(svc, g, qty, da, dien_giai, nhan) if qty else _dong_theo_tien(g, tien, dien_giai)
        if int(g.thanh_tien) + da["thanh"] + r["thanh_tien"] < 0:
            raise HoaDonBanValidationError(f"{nhan}: điều chỉnh giảm vượt giá trị còn lại của dòng.")
        rows.append(r)

    theo_han = sorted(goc.values(), key=lambda x: (x.ngay_tinh_han, x.id))
    goc_som = theo_han[0]
    han = goc_som.ngay_tinh_han
    term = (goc_som.payment_term_days_snapshot if goc_som.payment_term_days_snapshot is not None
            else khach.payment_term_days)
    pct = next((g.ke_thue_tndn_pct for g in theo_han if g.ke_thue_tndn_pct is not None), None)
    hd = SalesInvoice(
        customer_id=khach.id, invoice_symbol=symbol, invoice_number=number, invoice_date=hd_date,
        ngay_chung_tu=ngay, loai=LOAI_CT_DIEU_CHINH, ngay_tinh_han=han, ghi_chu=_chuan(ghi_chu),
        amount_vnd=0, tien_truoc_thue=0, tien_thue=0, payment_term_days_snapshot=term,
        due_date=(han + timedelta(days=int(term))) if term is not None else None,
        customer_name_snapshot=khach.name, ke_thue_tndn_pct=pct, status=TRANG_THAI_SINH_NO,
        created_by_user_id=actor.id,
    )
    loi = loi_ky_khoa(repo.db, hd)
    if loi:
        raise HoaDonBanValidationError(loi)
    try:
        hd.ma = svc.cap_ma()
        repo.them(hd)
        for r in rows:
            hd.lines.append(SalesInvoiceLine(**r))
        dung_lai_phan(repo.db, hd)
        thu_hoi = _thu_hoi_ck_ke_da_chi(svc, hd, dong_goc, goc) if any(
            r["chiet_khau"] or r["ke_gia"] for r in rows) else {}
        svc.audit.create(
            actor_user_id=actor.id, action="create_chung_tu_dieu_chinh", target=f"sales_invoice:{hd.id}",
            detail=(f"{khach.name} <- điều chỉnh {', '.join(_ten(g) for g in theo_han)}: {len(rows)} dòng, "
                    f"{so_vn(int(hd.amount_vnd or 0))}đ"), commit=False)
        for goc_id, (tien_thua, mo_ta) in thu_hoi.items():
            svc.audit.create(
                actor_user_id=actor.id, action="bu_tru_ck_ke_dieu_chinh", target=f"sales_invoice:{goc_id}",
                detail=(f"Điều chỉnh {_ten(hd)}: chiết khấu/kê đã chi thừa {so_vn(tien_thua)}đ ({mo_ta}); "
                        f"trừ vào tiền chờ trả lại của đơn, còn thiếu cộng vào còn nợ. Phiếu chi cũ giữ nguyên."),
                commit=False)
        repo.luu(hd)
    except IntegrityError as exc:
        repo.rollback()
        raise HoaDonBanConflict("Số và ký hiệu hóa đơn đã tồn tại.") from exc
    return svc._ra(svc._lay(hd.id), day_du=True)


def _thu_hoi_ck_ke_da_chi(svc: HoaDonBanService, hd: SalesInvoice, dong_goc: dict, goc: dict) -> dict:
    """Thêm dòng "Thu hồi …" cho phần CK / kê đã chi vượt số phải chi mới (§9b). Trả
    `{id chứng từ gốc: (tổng thu hồi, mô tả)}` để ghi nhật ký."""
    from ...repositories.accounting_repo import AccountingRepository

    thua = ck_ke_chi_thua(AccountingRepository(svc.repo.db), sorted(goc))
    if not thua:
        return {}
    # Dòng thu hồi trỏ một dòng gốc của ĐÚNG phần (chứng từ, đơn): reader gộp điều chỉnh vào phần qua dòng này.
    dong_cua_phan: dict[tuple[int, int], int] = {}
    for l in hd.lines:
        g = dong_goc.get(int(l.goc_line_id)) if l.goc_line_id else None
        if g is not None:
            dong_cua_phan.setdefault((g.sales_invoice_id, g.order_id), g.id)
    ra: dict[int, tuple[int, str]] = {}
    for t in thua:
        goc_line_id = dong_cua_phan.get((t["sales_invoice_id"], t["order_id"]))
        if goc_line_id is None:
            continue          # phần này không nằm trong lần điều chỉnh này: không thu hồi ở đây
        hd.lines.append(SalesInvoiceLine(
            kind=DONG_CT_KHAC, order_id=t["order_id"], goc_line_id=goc_line_id,
            dien_giai=DIEN_GIAI_THU_HOI[t["loai"]], vat_pct=0, tien_truoc_thue=t["thua"], tien_thue=0,
            thanh_tien=t["thua"], chiet_khau=0, ke_gia=0))
        cu, mo_ta = ra.get(t["sales_invoice_id"], (0, ""))
        ra[t["sales_invoice_id"]] = (
            cu + t["thua"], (mo_ta + ", " if mo_ta else "") + f"{TEN_LOAI[t['loai']].lower()} {so_vn(t['thua'])}đ")
    if ra:
        dung_lai_phan(svc.repo.db, hd)
    return ra
