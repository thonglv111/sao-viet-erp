"""Ghi, sửa, huỷ chứng từ bán gốc (Hóa đơn bán, 04/12/2026).

Chứng từ bán gộp được nhiều đơn của MỘT khách; dòng `hang` trỏ (dòng đơn, lượt khách đã nhận) và tiền
do máy tính; dòng `khac` (cước, làm tròn…) gắn một đơn, chỉ cảnh báo khi vượt tổng đơn. Phần theo
đơn do `dung_lai_phan` dựng. Người ghi / người huỷ lấy từ tài khoản, không ai gõ.

Đầu chứng từ không còn cột đơn / lượt (mg 0496): mọi reader công nợ đọc PHẦN (chứng từ, đơn) và
DÒNG; tiền đã thu của phần lấy từ cùng nguồn với màn Công nợ phải thu (`receivable_rows`), kể cả cọc cấn.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy.exc import IntegrityError

from ...audit_registry import tra as tra_hanh_dong
from ...models.accounting import (
    DONG_CT_HANG,
    DONG_CT_KHAC,
    LOAI_CT_DIEU_CHINH,
    LOAI_CT_GOC,
    LOAI_CT_THAY_THE,
    SALES_INVOICE_CANCELLED,
    SALES_INVOICE_REPLACED,
    TRANG_THAI_SINH_NO,
    SalesInvoice,
    SalesInvoiceLine,
)
from ...models.document_sequence import SEQ_DOC_TYPE_SALES_INVOICE
from ...models.order import STATUS_ORDERED
from ...repositories.audit_repo import AuditLogRepository
from ...repositories.document_sequence_repo import DocumentSequenceRepository
from ...repositories.hoa_don_ban_repo import BoLoc, HoaDonBanRepository
from ...repositories.phieu_giao_hang_repo import PhieuGiaoHangRepository
from ..cong_no_khoa_ky import loi_ky_khoa
from ..dinh_dang import so_vn, ten_hoa_don
from ..hoa_don_theo_giao import _ngay_vn
from ..sequence_service import SequenceService
from .gia_tri_luot import KIND_TM, KIND_TRIP, gia_tri_theo_dong_luot, la_don_thuong_mai
from .phan import dung_lai_phan
from .tien_dong import tien_dong_hang, qty_con

#: Dung sai 1 đ khi so với tổng đơn (cộng VAT từng dòng lệch 1–2 đ so với tổng đơn lấy phần sàn).
DUNG_SAI = 1


class HoaDonBanError(Exception):
    pass


class HoaDonBanNotFound(HoaDonBanError):
    pass


class HoaDonBanValidationError(HoaDonBanError):
    pass


class HoaDonBanConflict(HoaDonBanError):
    pass


def cau_cho_nhap(dau: str, phieu: list[str], cho: int, con: int) -> str:
    """Câu chặn khi phần đang ghi đè lên hàng khách trả chưa về kho."""
    return (f"{dau}: phiếu giao hàng {', '.join(phieu)} đang chờ kho nhập lại {so_vn(cho)} khách trả, "
            f"lần giao này chỉ còn lập được hóa đơn {so_vn(con)}. Kho nhập xong hoặc từ chối nhận rồi ghi lại.")


def _chuan(v) -> str | None:
    v = (v or "").strip()
    return v or None


class HoaDonBanService:
    def __init__(self, repo: HoaDonBanRepository, audit: AuditLogRepository) -> None:
        self.repo = repo
        self.audit = audit

    def cap_ma(self) -> str:
        """Mã HDB kế tiếp. Bộ đếm đi chung giao dịch với chứng từ nên ghi hỏng thì số được trả lại."""
        return SequenceService(DocumentSequenceRepository(self.repo.db)).generate_flat_code(SEQ_DOC_TYPE_SALES_INVOICE)

    # --- đọc ------------------------------------------------------------------------------------

    def _lay(self, hoa_don_id: int, *, khoa: bool = False) -> SalesInvoice:
        hd = self.repo.get_khoa(hoa_don_id) if khoa else self.repo.get(hoa_don_id)
        if hd is None:
            raise HoaDonBanNotFound("Không tìm thấy hóa đơn bán.")
        return hd

    def danh_sach(self, loc: BoLoc, *, page: int, size: int) -> dict:
        trang = self.repo.danh_sach(loc, page=page, size=size)
        ten = self.repo.ten_nguoi([hd.created_by_user_id for hd in trang.rows])
        don = self.repo.don_cua_chung_tu([hd.id for hd in trang.rows])
        so_dong = self.repo.so_dong([hd.id for hd in trang.rows])
        cong_no = self._cong_no_nhieu([hd for hd in trang.rows if hd.status == TRANG_THAI_SINH_NO])
        items = []
        for hd in trang.rows:
            ra = self._dau(hd, ten)
            ra["don_hang"] = don.get(hd.id, [])
            ra["so_don"] = len(hd.parts)
            ra["so_dong"] = so_dong.get(hd.id, 0)
            dong = list(cong_no.get(hd.id, {}).values())
            ra["received_amount"] = sum(int(r["received_amount"]) for r in dong)
            ra["remaining_amount"] = sum(int(r["remaining_amount"]) for r in dong)
            ra["direct_received_amount"] = sum(int(r["direct_received_amount"]) for r in dong)
            ra["deposit_offset_amount"] = sum(int(r["deposit_offset_amount"]) for r in dong)
            items.append(ra)
        return {"items": items, "total": trang.total, "page": page, "size": size,
                "facets": self.repo.facets(loc), "tong_tien": self.repo.tong_tien_hieu_luc(loc)}

    def chi_tiet(self, hoa_don_id: int) -> dict:
        return self._ra(self._lay(hoa_don_id), day_du=True)

    def _dau(self, hd: SalesInvoice, ten: dict[int, str]) -> dict:
        return {
            "id": hd.id, "ma": hd.ma, "customer_id": hd.customer_id, "customer_name": hd.customer_name_snapshot,
            "ngay_chung_tu": hd.ngay_chung_tu, "loai": hd.loai, "status": hd.status,
            "invoice_symbol": hd.invoice_symbol, "invoice_number": hd.invoice_number,
            "invoice_date": hd.invoice_date, "co_so": bool(hd.invoice_number),
            "ngay_tinh_han": hd.ngay_tinh_han, "due_date": hd.due_date,
            "payment_term_days_snapshot": hd.payment_term_days_snapshot,
            "thay_boi_id": hd.thay_boi_id, "het_hieu_luc_tu": hd.het_hieu_luc_tu, "ghi_chu": hd.ghi_chu,
            "amount_vnd": int(hd.amount_vnd or 0), "tien_truoc_thue": int(hd.tien_truoc_thue or 0),
            "tien_thue": int(hd.tien_thue or 0),
            "chiet_khau": sum(int(p.chiet_khau or 0) for p in hd.parts),
            "ke_gia": sum(int(p.ke_gia or 0) for p in hd.parts),
            "created_by_user_id": hd.created_by_user_id, "created_by_name": ten.get(hd.created_by_user_id or 0),
            "created_at": hd.created_at,
            "cancelled_by_user_id": hd.cancelled_by_user_id,
            "cancelled_by_name": ten.get(hd.cancelled_by_user_id or 0),
            "cancelled_at": hd.cancelled_at, "cancel_reason": hd.cancel_reason,
        }

    def _cong_no_nhieu(self, hoa_don: list[SalesInvoice]) -> dict[int, dict[int, dict]]:
        """`{chứng từ: {đơn: dòng công nợ của phần}}` cho các chứng từ còn sinh nợ — MỘT lần nạp cho cả
        trang. Cọc cấn theo ĐƠN nên nạp mọi phần còn sinh nợ của các đơn trong trang, rồi chỉ giữ phần
        của các chứng từ cần hỏi. Chứng từ điều chỉnh không có phần riêng (đã cộng vào phần gốc)."""
        from ...repositories.accounting_repo import AccountingRepository
        from ..accounting_service import receivable_rows

        ids = {hd.id for hd in hoa_don}
        don_ids = sorted({int(p.order_id) for hd in hoa_don for p in hd.parts})
        if not don_ids:
            return {}
        acc = AccountingRepository(self.repo.db)
        ra: dict[int, dict[int, dict]] = {}
        for r in receivable_rows(acc, invoices=acc.hoa_don_phat_hanh_nhe(order_ids=don_ids), hoan=False):
            if r["invoice_id"] in ids:
                ra.setdefault(r["invoice_id"], {})[r["order_id"]] = r
        return ra

    def _tien_thu(self, hd: SalesInvoice) -> dict[int, int]:
        """`{order_id: đã thu}` theo từng PHẦN — cùng nguồn với Công nợ phải thu (`receivable_rows`): thu
        đích danh phần cộng cọc cấn FIFO của chính đơn. Cọc cấn tính theo ĐƠN nên phải nạp mọi phần còn
        sinh nợ của các đơn này, không riêng chứng từ này. Dòng công nợ từng phần để ở `_dong_cong_no`."""
        from ...repositories.accounting_repo import AccountingRepository
        from ..accounting_service import receivable_rows

        self._dong_cong_no = {}
        don_ids = sorted({int(p.order_id) for p in hd.parts})
        if not don_ids:
            return {}
        acc = AccountingRepository(self.repo.db)
        rows = {r["order_id"]: r for r in receivable_rows(
            acc, invoices=acc.hoa_don_phat_hanh_nhe(order_ids=don_ids), hoan=False)
            if r["invoice_id"] == hd.id}
        self._dong_cong_no = rows
        return {o: int(rows[o]["received_amount"]) if o in rows else 0 for o in don_ids}

    def _ma_luot(self, hd: SalesInvoice) -> dict[tuple[int, str, int], str]:
        """`{(đơn, kind_luot, luot_id): mã}` của các lượt mà dòng hàng của chứng từ trỏ tới."""
        from .hang_cho import ma_luot_cua_don

        don_ids = {l.order_id for l in hd.lines if l.delivery_trip_id or l.luot_xuat_tm_id}
        ra: dict[tuple[int, str, int], str] = {}
        for oid, don in self.repo.don_theo_id(don_ids).items():
            for (kind, luot_id), ma in ma_luot_cua_don(self.repo, don).items():
                ra[(oid, kind, luot_id)] = ma
        # Lượt thuộc phiếu giao hàng thì ghi số phiếu thay mã lượt, như ở form ghi.
        from ...repositories.phieu_giao_hang_doc_repo import PhieuGiaoHangDocRepository

        phieu = PhieuGiaoHangDocRepository(self.repo.db).phieu_theo_luot([(k, i) for _o, k, i in ra])
        return {(o, k, i): phieu[(k, i)][1] if (k, i) in phieu else ma for (o, k, i), ma in ra.items()}

    def _ra(self, hd: SalesInvoice, *, day_du: bool = False, canh_bao: list[str] | None = None) -> dict:
        ten = self.repo.ten_nguoi([hd.created_by_user_id, hd.cancelled_by_user_id])
        ra = self._dau(hd, ten)
        ra["canh_bao"] = canh_bao or []
        if hd.status != TRANG_THAI_SINH_NO:
            ra["received_amount"] = 0
            ra["remaining_amount"] = 0
        ma_don = self.repo.ma_don({p.order_id for p in hd.parts} | {l.order_id for l in hd.lines})
        ra["don_hang"] = [ma_don[o] for o in sorted({p.order_id for p in hd.parts}, key=lambda i: ma_don.get(i, ""))]
        ra["so_don"] = len(hd.parts)
        ra["so_dong"] = len(hd.lines)
        self._dong_cong_no = {}
        sinh_no = hd.status == TRANG_THAI_SINH_NO
        da_thu = self._tien_thu(hd) if sinh_no else {}
        cong_no = getattr(self, "_dong_cong_no", None) or {}
        tong_thu = sum(da_thu.values())
        ra["direct_received_amount"] = sum(int(r["direct_received_amount"]) for r in cong_no.values())
        ra["deposit_offset_amount"] = sum(int(r["deposit_offset_amount"]) for r in cong_no.values())
        ra["ke_thue_tndn_pct"] = hd.ke_thue_tndn_pct
        ra["ke_thue_tndn"] = sum(int(p.ke_thue_tndn or 0) for p in hd.parts)
        if sinh_no:
            ra["received_amount"] = tong_thu
            ra["remaining_amount"] = sum(int(r["remaining_amount"]) for r in cong_no.values())
        if not day_du:
            return ra
        mo_ta = self.repo.mo_ta_dong_don([l.order_line_id for l in hd.lines])
        ma_luot = self._ma_luot(hd)
        ra["lines"] = [{
            "id": l.id, "kind": l.kind, "order_id": l.order_id, "order_code": ma_don.get(l.order_id),
            "order_line_id": l.order_line_id, "mo_ta_hang": mo_ta.get(l.order_line_id or 0),
            "delivery_trip_id": l.delivery_trip_id, "luot_xuat_tm_id": l.luot_xuat_tm_id,
            "luot_ma": (ma_luot.get((l.order_id, KIND_TRIP, int(l.delivery_trip_id))) if l.delivery_trip_id
                        else ma_luot.get((l.order_id, KIND_TM, int(l.luot_xuat_tm_id)))
                        if l.luot_xuat_tm_id else None),
            "goc_line_id": l.goc_line_id, "dien_giai": l.dien_giai, "qty": l.qty, "don_gia": l.don_gia,
            "vat_pct": int(l.vat_pct or 0), "tien_truoc_thue": int(l.tien_truoc_thue or 0),
            "tien_thue": int(l.tien_thue or 0), "thanh_tien": int(l.thanh_tien or 0),
            "chiet_khau": int(l.chiet_khau or 0), "ke_gia": int(l.ke_gia or 0),
        } for l in hd.lines]
        ra["parts"] = [{
            "id": p.id, "order_id": p.order_id, "order_code": ma_don.get(p.order_id),
            "contact_id": p.contact_id, "amount_vnd": int(p.amount_vnd or 0),
            "tien_truoc_thue": int(p.tien_truoc_thue or 0), "tien_thue": int(p.tien_thue or 0),
            "chiet_khau": int(p.chiet_khau or 0), "ke_gia": int(p.ke_gia or 0),
            "ke_thue_tndn": int(p.ke_thue_tndn or 0),
            "da_thu": (da_thu.get(p.order_id, 0) if sinh_no else None),
            "con_no": (int(cong_no[p.order_id]["remaining_amount"]) if sinh_no and p.order_id in cong_no
                       else None),
        } for p in hd.parts]
        log = self.repo.lich_su(hd.id)
        tn = self.repo.ten_nguoi([a.actor_user_id for a in log])
        ra["lich_su"] = [{
            "at": a.created_at, "action": a.action, "nhan": tra_hanh_dong(a.action, a.target or "").nhan,
            "nguoi": a.actor_name_luc_do or tn.get(a.actor_user_id or 0), "detail": a.detail,
        } for a in log]
        ra.update(self._lien_ket(hd))
        return ra

    @staticmethod
    def _so_lien_ket(h: SalesInvoice) -> str:
        return f"{h.invoice_symbol or ''} {h.invoice_number}".strip() if h.invoice_number else "Không số"

    def _lien_ket(self, hd: SalesInvoice) -> dict:
        """Liên kết thay thế / điều chỉnh, mỗi loại một truy vấn: ngăn chi tiết không phải tự dò."""
        def gon(h: SalesInvoice) -> dict:
            return {"id": h.id, "ma": h.ma, "so": self._so_lien_ket(h), "ngay_chung_tu": h.ngay_chung_tu}

        boi = self.repo.dau_theo_id(hd.thay_boi_id) if hd.thay_boi_id else None
        return {
            "thay_boi": gon(boi) if boi else None,
            "thay_cho": [gon(h) for h in self.repo.thay_cho(hd.id)],
            "dieu_chinh": ([] if hd.loai == LOAI_CT_DIEU_CHINH else [
                {**gon(h), "status": h.status, "tong": int(h.amount_vnd or 0)}
                for h in self.repo.dieu_chinh_cua(hd.id)]),
            "dieu_chinh_cho": ([gon(h) for h in self.repo.goc_cua_dieu_chinh(hd.id)]
                               if hd.loai == LOAI_CT_DIEU_CHINH else []),
        }

    def luot_chua_ghi(self, customer_id: int, phieu_giao_hang_id: int | None = None) -> list[dict]:
        from .hang_cho import luot_chua_ghi

        if self.repo.khach(customer_id) is None:
            raise HoaDonBanNotFound("Không tìm thấy khách hàng.")
        from ...repositories.phieu_giao_hang_doc_repo import PhieuGiaoHangDocRepository

        ra = luot_chua_ghi(self.repo, customer_id)
        # Lượt nào thuộc phiếu giao hàng thì hiện số phiếu; lượt của phiếu đang mở thì màn tick sẵn.
        phieu = PhieuGiaoHangDocRepository(self.repo.db).phieu_theo_luot(
            [(r["kind_luot"], r["luot_id"]) for r in ra])
        for r in ra:
            pid, ma = phieu.get((r["kind_luot"], r["luot_id"]), (None, None))
            r.update(phieu_giao_hang_id=pid, phieu_giao_hang_ma=ma,
                     cua_phieu=pid is not None and pid == phieu_giao_hang_id)
        return ra

    def hang_cho(self) -> list[dict]:
        from .hang_cho import hang_cho

        return hang_cho(self.repo)

    # --- kiểm và dựng dòng ------------------------------------------------------------------------

    def _kiem_ngay(self, don_theo_id: dict, *, ngay_chung_tu: date, invoice_date: date | None) -> None:
        from ..accounting_service import _business_today

        hom_nay = _business_today()
        if ngay_chung_tu > hom_nay:
            raise HoaDonBanValidationError("Ngày chứng từ không được ở tương lai.")
        if invoice_date is not None and invoice_date > hom_nay:
            raise HoaDonBanValidationError("Ngày hóa đơn không được ở tương lai.")
        for don in don_theo_id.values():
            # `ordered_at` lưu UTC: đổi sang ngày giờ xưởng trước khi so (đơn chốt 06:36 sáng giờ VN là
            # ngày hôm trước theo UTC).
            chot = _ngay_vn(don.ordered_at) if don.ordered_at is not None else None
            if chot is None:
                continue
            if invoice_date is not None and invoice_date < chot:
                raise HoaDonBanValidationError(f"Ngày hóa đơn không được trước ngày chốt đơn {don.order_no}.")
            if ngay_chung_tu < chot:
                raise HoaDonBanValidationError(f"Ngày chứng từ không được trước ngày chốt đơn {don.order_no}.")

    def _dung_dong(
        self, customer_id: int, lines: list[dict], *, bo_qua_hoa_don_id: int | None = None,
        ngay_chung_tu: date, invoice_date: date | None,
    ) -> tuple[list[dict], dict, list[str]]:
        """Kiểm luật ghi và dựng dòng (dạng dict cột). Trả (dòng, đơn theo id, cảnh báo)."""
        from ..accounting_service import _la_don_thuong_mai, _order_total_with_vat  # noqa: F401

        if not lines:
            raise HoaDonBanValidationError("Chứng từ phải có ít nhất một dòng.")
        don_theo_id = self.repo.don_theo_id({int(l["order_id"]) for l in lines})
        for oid in {int(l["order_id"]) for l in lines}:
            don = don_theo_id.get(oid)
            if don is None:
                raise HoaDonBanNotFound("Không tìm thấy đơn hàng bán.")
            if don.customer_id != customer_id:
                raise HoaDonBanValidationError(f"Đơn {don.order_no} không thuộc khách của chứng từ. Mọi dòng phải cùng một khách.")
            if don.status != STATUS_ORDERED:
                raise HoaDonBanConflict(f"Đơn {don.order_no} chưa chốt — chỉ đơn đã chốt mới được ghi hóa đơn.")
        self._kiem_ngay(don_theo_id, ngay_chung_tu=ngay_chung_tu, invoice_date=invoice_date)
        # Cùng khóa dòng khách với đường khách trả hàng và đường kho ghi sổ: bấm cùng lúc thì xếp hàng,
        # người sau đọc số người trước đã chốt.
        PhieuGiaoHangRepository(self.repo.db).khoa_khach(customer_id)

        from ..phieu_giao_hang.kho import tra_cho_kho

        ket_qua: dict[int, dict] = {}
        da_ghi: dict[int, dict] = {}
        cho_tra: dict[int, dict] = {}
        trong_phieu: dict[tuple, int] = {}
        rows: list[dict] = []
        moi_hang: dict[int, int] = {}
        moi_khac: dict[int, int] = {}
        for l in lines:
            oid = int(l["order_id"])
            don = don_theo_id[oid]
            if l["kind"] == DONG_CT_KHAC:
                dien_giai = _chuan(l.get("dien_giai"))
                truoc = int(l.get("tien_truoc_thue") or 0)
                if not dien_giai:
                    raise HoaDonBanValidationError("Dòng khác phải có diễn giải.")
                if truoc <= 0:
                    raise HoaDonBanValidationError("Dòng khác phải có số tiền lớn hơn 0.")
                vat = int(l.get("vat_pct") or 0)
                thue = truoc * vat // 100
                rows.append({
                    "kind": DONG_CT_KHAC, "order_id": oid, "order_line_id": None,
                    "delivery_trip_id": None, "luot_xuat_tm_id": None, "dien_giai": dien_giai,
                    "qty": None, "don_gia": None, "vat_pct": vat, "tien_truoc_thue": truoc,
                    "tien_thue": thue, "thanh_tien": truoc + thue, "chiet_khau": 0, "ke_gia": 0,
                })
                moi_khac[oid] = moi_khac.get(oid, 0) + truoc + thue
                continue
            lid = l.get("order_line_id")
            trip, tm = l.get("delivery_trip_id"), l.get("luot_xuat_tm_id")
            if not lid:
                raise HoaDonBanValidationError("Dòng hàng phải chọn dòng đơn.")
            if bool(trip) == bool(tm):
                raise HoaDonBanValidationError("Dòng hàng phải trỏ đúng một lượt khách đã nhận (lượt giao hoặc lượt xuất).")
            la_tm = la_don_thuong_mai(self.repo.db, oid)
            if la_tm != bool(tm):
                raise HoaDonBanValidationError(
                    "Đơn thương mại ghi theo lượt xuất, đơn thường ghi theo lượt giao." )
            kind, luot_id = (KIND_TM, int(tm)) if tm else (KIND_TRIP, int(trip))
            if oid not in ket_qua:
                ket_qua[oid] = gia_tri_theo_dong_luot(self.repo.db, oid)
                da_ghi[oid] = self.repo.da_ghi_theo_cap(oid, bo_qua_hoa_don_id=bo_qua_hoa_don_id)
                cho_tra[oid] = tra_cho_kho(self.repo.db, oid)
            khoa = (int(lid), kind, luot_id)
            gt = ket_qua[oid].get(khoa)
            if gt is None:
                raise HoaDonBanValidationError(
                    "Lượt xuất này không thuộc đơn hoặc kho chưa xuất hàng — xuất xong mới ghi hóa đơn."
                    if la_tm else
                    "Lượt giao này không thuộc đơn hoặc khách chưa nhận hàng — giao xong mới ghi hóa đơn.")
            da = da_ghi[oid].get(khoa)
            dang = trong_phieu.get((oid,) + khoa, 0)
            cho, phieu_cho = cho_tra[oid].get(khoa, (0, []))
            con = max(0, qty_con(gt, da) - cho) - dang
            qty = int(l.get("qty") or 0) or con
            if cho and (qty <= 0 or qty > con):
                raise HoaDonBanValidationError(cau_cho_nhap(f"Đơn {don.order_no}", phieu_cho, cho, max(0, con)))
            if qty <= 0:
                raise HoaDonBanValidationError(f"Dòng đơn của {don.order_no} đã ghi đủ số đã giao của lượt này.")
            if qty > con:
                raise HoaDonBanValidationError(
                    f"Số lượng ghi vượt số đã giao chưa ghi của lượt (còn {con}) ở đơn {don.order_no}.")
            # Dòng thứ hai trỏ cùng cặp trong cùng chứng từ: coi phần đã ghi gồm cả dòng trước.
            da_tinh = dict(da or {"qty": 0, "truoc": 0, "thanh": 0, "ck": 0, "ke": 0})
            for r in rows:
                if (r["kind"] == DONG_CT_HANG and r["order_id"] == oid and r["order_line_id"] == int(lid)
                        and (r["delivery_trip_id"] or r["luot_xuat_tm_id"]) == luot_id
                        and bool(r["luot_xuat_tm_id"]) == (kind == KIND_TM)):
                    da_tinh["qty"] += r["qty"]
                    da_tinh["truoc"] += r["tien_truoc_thue"]
                    da_tinh["thanh"] += r["thanh_tien"]
                    da_tinh["ck"] += r["chiet_khau"]
                    da_tinh["ke"] += r["ke_gia"]
            t = tien_dong_hang(gt, da_tinh, qty, l.get("don_gia"))
            trong_phieu[(oid,) + khoa] = dang + qty
            rows.append({
                "kind": DONG_CT_HANG, "order_id": oid, "order_line_id": int(lid),
                "delivery_trip_id": luot_id if kind == KIND_TRIP else None,
                "luot_xuat_tm_id": luot_id if kind == KIND_TM else None,
                "dien_giai": None, "qty": qty, "don_gia": t.don_gia, "vat_pct": t.vat_pct,
                "tien_truoc_thue": t.tien_truoc_thue, "tien_thue": t.tien_thue,
                "thanh_tien": t.thanh_tien, "chiet_khau": t.chiet_khau, "ke_gia": t.ke_gia,
            })
            moi_hang[oid] = moi_hang.get(oid, 0) + t.thanh_tien

        canh_bao: list[str] = []
        for oid in sorted({r["order_id"] for r in rows}):
            don = don_theo_id[oid]
            tong = self.repo.tong_ghi_cua_don(oid, bo_qua_hoa_don_id=bo_qua_hoa_don_id)
            # Điều chỉnh hạ (hay nâng) CẢ trần lẫn phần đã ghi (spec §4.2) — chỉ cộng một vế là trừ hai lần.
            hieu_luc = _order_total_with_vat(don) + tong["dieu_chinh"]
            hang = tong["hang"] + tong["dieu_chinh"] + moi_hang.get(oid, 0)
            if hang > hieu_luc + DUNG_SAI:
                raise HoaDonBanValidationError(
                    f"Tiền hàng đã ghi của đơn {don.order_no} vượt tổng đơn ({so_vn(hieu_luc)} đ).")
            if hang + tong["khac"] + moi_khac.get(oid, 0) > hieu_luc + DUNG_SAI:
                canh_bao.append(f"Tổng hóa đơn của đơn {don.order_no} vượt tổng đơn ({so_vn(hieu_luc)} đ). Đã ghi, kiểm lại dòng khác.")
        return rows, don_theo_id, canh_bao

    def _kiem_so(self, symbol: str | None, number: str | None, invoice_date: date | None,
                 ngay_chung_tu: date) -> tuple[str | None, str | None, date | None]:
        if bool(symbol) != bool(number):
            raise HoaDonBanValidationError("Ký hiệu và số hóa đơn phải điền cùng nhau, hoặc để trống cả hai.")
        if not number:
            return None, None, None
        return symbol, number, invoice_date or ngay_chung_tu

    # --- ghi / sửa / huỷ ------------------------------------------------------------------------

    def tao(self, *, actor, customer_id: int, lines: list[dict], ngay_chung_tu: date | None = None,
            invoice_symbol: str | None = None, invoice_number: str | None = None,
            invoice_date: date | None = None, ghi_chu: str | None = None) -> dict:
        from ..accounting_service import _business_today
        from ..chi_ck_ke import thue_tndn  # noqa: F401

        khach = self.repo.khach(customer_id)
        if khach is None:
            raise HoaDonBanNotFound("Không tìm thấy khách hàng.")
        ngay = ngay_chung_tu or _business_today()
        symbol, number, hd_date = self._kiem_so(
            _chuan(invoice_symbol), _chuan(invoice_number), invoice_date, ngay)
        rows, don_theo_id, canh_bao = self._dung_dong(
            customer_id, lines, ngay_chung_tu=ngay, invoice_date=hd_date)
        if number and self.repo.tim_trung(symbol, number):
            raise HoaDonBanConflict("Số và ký hiệu hóa đơn đã tồn tại.")
        ngay_tinh_han = hd_date or ngay
        term = khach.payment_term_days
        co_ke = any(r["ke_gia"] for r in rows)
        ke_pct = float(khach.ke_thue_tndn_pct if khach.ke_thue_tndn_pct is not None else 20)
        hd = SalesInvoice(
            customer_id=khach.id, invoice_symbol=symbol, invoice_number=number, invoice_date=hd_date,
            ngay_chung_tu=ngay, loai=LOAI_CT_GOC, ngay_tinh_han=ngay_tinh_han,
            ghi_chu=_chuan(ghi_chu), amount_vnd=0, tien_truoc_thue=0, tien_thue=0,
            payment_term_days_snapshot=term,
            due_date=(ngay_tinh_han + timedelta(days=int(term))) if term is not None else None,
            customer_name_snapshot=khach.name, ke_thue_tndn_pct=ke_pct if co_ke else None,
            status=TRANG_THAI_SINH_NO, created_by_user_id=actor.id,
        )
        loi = loi_ky_khoa(self.repo.db, hd)
        if loi:
            raise HoaDonBanValidationError(loi)
        try:
            hd.ma = self.cap_ma()
            self.repo.them(hd)
            for r in rows:
                hd.lines.append(SalesInvoiceLine(**r))
            dung_lai_phan(self.repo.db, hd)
            self.audit.create(
                actor_user_id=actor.id, action="create_chung_tu_ban", target=f"sales_invoice:{hd.id}",
                detail=self._mo_ta(hd, don_theo_id), commit=False)
            self.repo.luu(hd)
        except IntegrityError as exc:
            self.repo.rollback()
            raise HoaDonBanConflict("Số và ký hiệu hóa đơn đã tồn tại.") from exc
        return self._ra(self._lay(hd.id), day_du=True, canh_bao=canh_bao)

    @staticmethod
    def _mo_ta(hd: SalesInvoice, don_theo_id: dict) -> str:
        ma = ", ".join(sorted(d.order_no for d in don_theo_id.values()))
        so = f"{hd.invoice_symbol} {hd.invoice_number}" if hd.invoice_number else "không số"
        return f"{hd.ma}: {hd.customer_name_snapshot} <- {ma} ({so}): {so_vn(int(hd.amount_vnd or 0))}đ"

    def sua(self, hoa_don_id: int, *, actor, lines: list[dict] | None = None, **truong) -> dict:
        hd = self._lay(hoa_don_id, khoa=True)
        if hd.status != TRANG_THAI_SINH_NO:
            raise HoaDonBanConflict("Chỉ sửa được chứng từ còn hiệu lực.")
        loi = loi_ky_khoa(self.repo.db, hd)
        if loi:
            raise HoaDonBanValidationError(loi)
        symbol = _chuan(truong["invoice_symbol"]) if "invoice_symbol" in truong else hd.invoice_symbol
        number = _chuan(truong["invoice_number"]) if "invoice_number" in truong else hd.invoice_number
        hd_date = truong["invoice_date"] if "invoice_date" in truong else hd.invoice_date
        symbol, number, hd_date = self._kiem_so(symbol, number, hd_date, hd.ngay_chung_tu)
        if number and self.repo.tim_trung(symbol, number, bo_qua_id=hd.id):
            raise HoaDonBanConflict("Số và ký hiệu hóa đơn đã tồn tại.")
        don_theo_id = self.repo.don_theo_id({p.order_id for p in hd.parts})
        self._kiem_ngay(don_theo_id, ngay_chung_tu=hd.ngay_chung_tu, invoice_date=hd_date)
        canh_bao: list[str] = []
        # Điền / sửa số, ngày hóa đơn KHÔNG đổi `ngay_tinh_han` và `due_date` (§11.2).
        hd.invoice_symbol, hd.invoice_number, hd.invoice_date = symbol, number, hd_date
        if "ghi_chu" in truong:
            hd.ghi_chu = _chuan(truong["ghi_chu"])
        if lines is not None:
            if hd.loai == LOAI_CT_DIEU_CHINH:
                raise HoaDonBanConflict("Chứng từ điều chỉnh không sửa dòng — hủy rồi lập lại.")
            if self.repo.co_phieu_thu(hd.id):
                raise HoaDonBanConflict("Chứng từ đã có phiếu thu — không sửa dòng. Dùng hóa đơn điều chỉnh hoặc thay thế.")
            if self.repo.dieu_chinh_hieu_luc_cua([hd.id], ca_da_huy=True):
                raise HoaDonBanConflict("Chứng từ đã có hóa đơn điều chỉnh trỏ vào dòng — không sửa dòng.")
            from ...repositories.accounting_repo import AccountingRepository

            if any(AccountingRepository(self.repo.db).da_chi_ck_ke([hd.id]).values()):
                raise HoaDonBanConflict("Chứng từ đã có phiếu chi chiết khấu/kê — hủy phiếu chi trước khi sửa dòng.")
            rows, don_theo_id, canh_bao = self._dung_dong(
                hd.customer_id, lines, bo_qua_hoa_don_id=hd.id,
                ngay_chung_tu=hd.ngay_chung_tu, invoice_date=hd_date)
            hd.lines.clear()
            self.repo.db.flush()
            for r in rows:
                hd.lines.append(SalesInvoiceLine(**r))
            hd.ke_thue_tndn_pct = (
                float(self.repo.khach(hd.customer_id).ke_thue_tndn_pct
                      if self.repo.khach(hd.customer_id).ke_thue_tndn_pct is not None else 20)
                if any(r["ke_gia"] for r in rows) else None)
            dung_lai_phan(self.repo.db, hd)
        try:
            self.audit.create(
                actor_user_id=actor.id, action="update_chung_tu_ban", target=f"sales_invoice:{hd.id}",
                detail=("Sửa dòng — " if lines is not None else "Sửa thông tin — ") + self._mo_ta(hd, don_theo_id),
                commit=False)
            self.repo.luu(hd)
        except IntegrityError as exc:
            self.repo.rollback()
            raise HoaDonBanConflict("Số và ký hiệu hóa đơn đã tồn tại.") from exc
        return self._ra(self._lay(hd.id), day_du=True, canh_bao=canh_bao)

    def huy(self, hoa_don_id: int, *, actor, reason: str) -> dict:
        from ..accounting_service import _now
        from ...repositories.accounting_repo import AccountingRepository

        hd = self._lay(hoa_don_id, khoa=True)
        if hd.status == SALES_INVOICE_CANCELLED:
            raise HoaDonBanConflict("Hóa đơn đã hủy rồi.")
        if hd.status == SALES_INVOICE_REPLACED:
            raise HoaDonBanConflict("Chứng từ đã bị thay thế — không hủy được.")
        if hd.loai == LOAI_CT_THAY_THE:
            # Huỷ chứng từ thay thế sẽ để các gốc "bị thay thế" mà không còn chứng từ nào sinh nợ.
            raise HoaDonBanConflict(
                "Chứng từ thay thế không hủy được — sai thì điều chỉnh, hoặc thay thế lại bằng chứng từ khác.")
        if hd.loai != LOAI_CT_DIEU_CHINH and self.repo.dieu_chinh_hieu_luc_cua([hd.id]):
            raise HoaDonBanConflict("Chứng từ đã có hóa đơn điều chỉnh — hủy điều chỉnh trước.")
        ly_do = _chuan(reason)
        if not ly_do:
            raise HoaDonBanValidationError("Lý do hủy không được để trống.")
        # Khách đã trả vẫn huỷ được: phiếu thu giữ nguyên, tiền về quỹ của đơn. Đã chi CK/kê thì chặn.
        if any(AccountingRepository(self.repo.db).da_chi_ck_ke([hd.id]).values()):
            raise HoaDonBanConflict("Hóa đơn đã có phiếu chi chiết khấu/kê — hủy phiếu chi trước.")
        loi = loi_ky_khoa(self.repo.db, hd)
        if loi:
            raise HoaDonBanValidationError(loi)
        hd.status = SALES_INVOICE_CANCELLED
        hd.cancel_reason = ly_do
        hd.cancelled_by_user_id = actor.id
        hd.cancelled_at = _now()
        self.audit.create(
            actor_user_id=actor.id, action="cancel_chung_tu_ban", target=f"sales_invoice:{hd.id}",
            detail=f"{ten_hoa_don(hd.ma, hd.invoice_number)}: {ly_do}", commit=False)
        self.repo.luu(hd)
        return self._ra(self._lay(hd.id), day_du=True)

    def thay_the(self, **tham_so) -> dict:
        from .thay_the import thay_the

        return thay_the(self, **tham_so)

    def dieu_chinh(self, **tham_so) -> dict:
        from .dieu_chinh import dieu_chinh

        return dieu_chinh(self, **tham_so)

    def bao_sau_doi(self, hoa_don: dict, *, actor_id: int, moi: bool = False) -> None:
        """Báo các màn công nợ: hàng chờ thu / chi CK-kê của các đơn của chứng từ đổi. Gọi SAU commit; lỗi
        ở phần báo không được làm hỏng việc đã ghi."""
        from ...repositories.accounting_repo import AccountingRepository
        from ..ban_hang_cho_thu_chi import bao_hang_cho
        from ..chi_ck_ke import bao_ck_ke

        try:
            db = self.repo.db
            repo = AccountingRepository(db)
            don = [p["order_id"] for p in hoa_don.get("parts", [])]
            ma_moi = hoa_don.get("ma") if moi else None
            for p in hoa_don.get("parts", []):
                bao_hang_cho(db, repo, actor_id=actor_id, order_id=p["order_id"],
                             order_code=p.get("order_code"), hoa_don_moi=ma_moi)
            bao_ck_ke(db, repo, actor_id=actor_id, order_ids=don)
        except Exception:
            self.repo.rollback()
