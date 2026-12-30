"""Ghi, sửa, huỷ HÓA ĐƠN MUA (04/12/2026) — spec `2026-12-04-hoa-don-ban-mua-design.md` §5, §11.6.

Hóa đơn mua chỉ GHI NHẬN hoá đơn của nhà cung cấp, phục vụ công nợ phải trả:

  · Nợ HÀNG vẫn sinh từ đợt giao (kể cả khi hoá đơn về sau). Hoá đơn KHÔNG sinh thêm nợ cho dòng
    hàng và KHÔNG đổi tiền đợt — nên một dòng đợt chia cho hai hoá đơn không bị tính nợ hai lần.
  · Hoá đơn quyết định HẠN TRẢ của đợt: ngày hoá đơn sớm nhất còn hiệu lực trỏ vào đợt. Mọi lần ghi,
    sửa, huỷ chạy lại hạn cho các đợt bị chạm.
  · Dòng DỊCH VỤ (xăng dầu, cước, sửa chữa… không qua phiếu mua) sinh nợ từ chính hoá đơn — phần công
    nợ dịch vụ do `accounting_service` / báo cáo 331 đọc (Task 6), module này chỉ giữ dữ liệu.
  · Ba số gõ theo hoá đơn chỉ để ĐỐI CHIẾU với tổng dòng: lệch thì cảnh báo, không chặn.

Tiền dòng hàng do MÁY chia từ thành tiền của dòng đợt (`phan_bo_du_dot`), người ghi không gõ.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from ...audit_registry import tra as tra_hanh_dong
from ...models.document_sequence import SEQ_DOC_TYPE_PURCHASE_INVOICE
from ...models.purchase import (
    PI_CANCELLED,
    PI_ISSUED,
    PIL_DICH_VU,
    PIL_HANG,
    PURCHASE_ATTACHMENT_HOA_DON,
    PurchaseAttachment,
    PurchaseInvoice,
    PurchaseInvoiceLine,
)
from ...repositories.audit_repo import AuditLogRepository
from ...repositories.document_sequence_repo import DocumentSequenceRepository
from ...repositories.hoa_don_mua_repo import DUNG_SAI_LECH, BoLoc, HoaDonMuaRepository
from ...storage import get_storage, key_from_url, make_key, url_from_key
from ..dinh_dang import so_vn, ten_hoa_don
from ..purchase_service import (
    MAX_PURCHASE_ATTACHMENT_BYTES,
    PurchaseConflict,
    PurchaseNotFound,
    PurchaseValidationError,
    _business_today,
    _ky_hieu_hoa_don,
    _money_round,
    _purchase_line_amounts,
    don_gia_theo_dvt,
    phan_bo_du_dot,
    tinh_han_dot,
    tinh_han_tu_ngay,
)
from ..cong_no_khoa_ky import loi_khoa_hoa_don_mua
from ..sequence_service import SequenceService
from .doc import da_ghi_chi_tiet, ngay_hoa_don_som_cua_dot
from .no_dich_vu import da_chi_theo_hoa_don

#: Thư mục file scan hoá đơn mua trong kho file. ⚠️ Tiền tố này PHẢI có trong `_PREFIX_PERMISSION`
#: (`routers/files.py`) — bảng đó fail-MỞ, thiếu là ai đăng nhập cũng đọc được scan hoá đơn.
HOA_DON_MUA_SUBDIR = "hoa-don-mua"
MAX_FILE_MOI_HOA_DON = 30
_EPS = 1e-9
#: Ba số gõ từ tờ hóa đơn: cột ↔ tên ô trên màn.
SO_TREN_HOA_DON = {
    "tien_truoc_thue_go": "Tiền trước thuế", "tien_thue_go": "Tiền thuế GTGT", "tong_go": "Tổng thanh toán",
}


# --- phép tính thuần (không DB) --------------------------------------------------------------------


def chan_thieu_so(so_go: dict) -> None:
    """Ô nào gửi `None` thì từ chối và nêu tên. Số 0 người gõ là số thật, vẫn nhận."""
    thieu = [ten for cot, ten in SO_TREN_HOA_DON.items() if cot in so_go and so_go[cot] is None]
    if thieu:
        raise PurchaseValidationError(f"Thiếu số trên hóa đơn: {', '.join(thieu)}. Không có thì ghi 0.")


def _so_luong(gia_tri) -> float:
    """Số lượng lưu `Numeric(14,2)`: làm tròn hai số lẻ, không để float lẻ đuôi nhảy ra ngoài."""
    return float(Decimal(str(gia_tri)).quantize(Decimal("0.01")))


def tach_thue(thanh_tien: int, vat_pct: float) -> tuple[int, int]:
    """Tách thành tiền GỒM VAT thành (trước thuế, thuế) theo đúng tỉ lệ `_purchase_line_amounts`:
    tổng = trước thuế × (100 + VAT) / 100 ⇒ thuế = tổng × VAT / (100 + VAT)."""
    vat = Decimal(str(vat_pct or 0))
    thue = _money_round(Decimal(int(thanh_tien)) * vat / (Decimal(100) + vat))
    return int(thanh_tien) - thue, thue


def tien_dong_hang(
    thanh_tien_dot: int, so_nhan: float, qty: float, *, da_ghi_qty: float, da_ghi_tien: int
) -> int:
    """Thành tiền (gồm VAT) của một dòng hoá đơn hàng = thành tiền của dòng đợt × qty / số nhận,
    DỒN LẺ VỀ DÒNG CUỐI: dòng nào ghi nốt phần số lượng còn lại thì nhận phần tiền còn lại của dòng
    đợt, nên tổng các hoá đơn của một dòng đợt luôn khớp đúng thành tiền của nó (không lệch đồng lẻ).

    `da_ghi_qty` / `da_ghi_tien` = tổng số lượng / tiền đã ghi trên các dòng hoá đơn khác còn hiệu lực
    (và trên các dòng trước của chính hoá đơn này)."""
    if so_nhan <= 0:
        return 0
    if qty + da_ghi_qty >= so_nhan - _EPS:
        return max(0, int(thanh_tien_dot) - int(da_ghi_tien))
    return _money_round(Decimal(int(thanh_tien_dot)) * Decimal(str(qty)) / Decimal(str(so_nhan)))


def doi_chieu_tu_so(hoa_don: PurchaseInvoice, truoc: int, thue: int, tong: int) -> dict:
    """Tổng các dòng (đã cộng sẵn) so với ba số gõ theo hoá đơn. `lech` True khi MỘT trong ba số chênh
    quá dung sai (1đ — làm tròn từng dòng). Lệch chỉ là cảnh báo."""
    l_truoc = truoc - int(hoa_don.tien_truoc_thue_go)
    l_thue = thue - int(hoa_don.tien_thue_go)
    l_tong = tong - int(hoa_don.tong_go)
    return {
        "tien_truoc_thue_dong": truoc,
        "tien_thue_dong": thue,
        "tong_dong": tong,
        "tien_truoc_thue_go": int(hoa_don.tien_truoc_thue_go),
        "tien_thue_go": int(hoa_don.tien_thue_go),
        "tong_go": int(hoa_don.tong_go),
        "lech_truoc_thue": l_truoc,
        "lech_thue": l_thue,
        "lech_tong": l_tong,
        "lech": any(abs(x) > DUNG_SAI_LECH for x in (l_truoc, l_thue, l_tong)),
    }


def doi_chieu(hoa_don: PurchaseInvoice) -> dict:
    dong = hoa_don.lines
    return doi_chieu_tu_so(
        hoa_don,
        sum(int(d.tien_truoc_thue) for d in dong),
        sum(int(d.tien_thue) for d in dong),
        sum(int(d.thanh_tien) for d in dong),
    )


def canh_bao_lech(dc: dict) -> list[str]:
    """Câu cảnh báo cho người ghi (rỗng khi khớp). Không chặn gì cả."""
    if not dc["lech"]:
        return []
    return [
        f"Tổng các dòng ({so_vn(dc['tong_dong'])}đ) lệch {so_vn(abs(dc['lech_tong']))}đ so với tổng thanh "
        f"toán gõ theo hóa đơn ({so_vn(dc['tong_go'])}đ). Kiểm lại số gõ hoặc các dòng; vẫn lưu được."
        if abs(dc["lech_tong"]) > DUNG_SAI_LECH else
        "Tiền hàng hoặc tiền thuế của các dòng lệch so với số gõ theo hóa đơn. Kiểm lại; vẫn lưu được."
    ]


class HoaDonMuaService:
    def __init__(self, repo: HoaDonMuaRepository, audit: AuditLogRepository) -> None:
        self.repo = repo
        self.db = repo.db
        self.audit = audit

    # ===================================================================================================
    # ĐỌC
    # ===================================================================================================

    def danh_sach(self, loc: BoLoc, *, page: int, size: int) -> dict:
        trang = self.repo.danh_sach(loc, page=page, size=size)
        phieu = self.repo.phieu_cua_hoa_don([hd.id for hd, _ in trang.rows])
        ten = self.repo.ten_nguoi([hd.created_by_id for hd, _ in trang.rows])
        ncc = self.repo.ten_ncc([hd.supplier_id for hd, _ in trang.rows])
        items = []
        for hd, tong in trang.rows:
            dc = self._doi_chieu_tu_tong(hd, tong)
            items.append({
                **self._dau(hd, ten, ncc),
                "so_dong_hang": tong["so_hang"],
                "so_dong_dich_vu": tong["so_dich_vu"],
                "phieu_mua": [{"id": i, "code": c} for i, c in phieu.get(hd.id, [])],
                "doi_chieu": dc,
                "lech": dc["lech"],
            })
        return {
            "items": items, "total": trang.total, "page": page, "size": size,
            "facets": self.repo.facets(loc),
            "tong_tien": self.repo.tong_tien_hieu_luc(loc),
        }

    def chi_tiet(self, hoa_don_id: int) -> dict:
        hd = self._lay(hoa_don_id)
        return self._ra(hd, day_du=True)

    def dong_chua_ghi(
        self, supplier_id: int, *, delivery_id: int | None = None, request_id: int | None = None,
        bo_qua_hoa_don_id: int | None = None,
    ) -> list[dict]:
        """Dòng đợt giao còn số lượng chưa ghi hoá đơn, của MỌI phiếu mua của nhà cung cấp. Kèm tiền gợi
        ý cho phần còn lại (cùng công thức dồn lẻ như lúc ghi). `bo_qua_hoa_don_id` = đang sửa hoá đơn
        đó: số của chính nó không tính là đã ghi."""
        if self.repo.get_supplier(supplier_id) is None:
            raise PurchaseNotFound("Không tìm thấy nhà cung cấp.")
        return self.dong_chua_ghi_cua_phieu(
            self.repo.phieu_cua_ncc_co_dot(supplier_id, request_id=request_id),
            delivery_id=delivery_id, bo_qua_hoa_don_id=bo_qua_hoa_don_id,
        )

    def dong_chua_ghi_cua_phieu(
        self, phieu: list, *, delivery_id: int | None = None, bo_qua_hoa_don_id: int | None = None,
    ) -> list[dict]:
        """Phần tính của `dong_chua_ghi` trên một lô phiếu mua đã nạp (đợt + dòng). Số đã ghi lấy MỘT
        lượt cho cả lô; hàng chờ Hóa đơn mua dùng lại đúng hàm này để số khớp màn ghi."""
        ra: list[dict] = []
        da_ghi_ca_lo = da_ghi_chi_tiet(
            self.db, [dl.id for po in phieu for d in po.deliveries for dl in d.lines],
            bo_qua_hoa_don_id=bo_qua_hoa_don_id,
        )
        for po in phieu:
            dong_theo_id = {ln.id: ln for ln in po.lines}
            chia = phan_bo_du_dot(po)
            dots = sorted(po.deliveries, key=lambda d: (d.delivery_date, d.seq_no))
            da_ghi = da_ghi_ca_lo
            for d in dots:
                if delivery_id is not None and d.id != delivery_id:
                    continue
                for dl in d.lines:
                    nhan = float(dl.quantity)
                    q_ghi, t_ghi = da_ghi.get(dl.id, (0.0, 0))
                    con = _so_luong(nhan - q_ghi)
                    if con <= _EPS:
                        continue
                    dat = dong_theo_id.get(dl.purchase_request_line_id)
                    tien_dot = chia.get(d.id, {}).get("lines", {}).get(dl.id, {}).get("thanh_tien", 0)
                    vat = float(dat.vat_percent or 0) if dat is not None else 0.0
                    tien = tien_dong_hang(tien_dot, nhan, con, da_ghi_qty=q_ghi, da_ghi_tien=t_ghi)
                    truoc, thue = tach_thue(tien, vat)
                    ra.append({
                        "purchase_delivery_line_id": dl.id,
                        "purchase_request_id": po.id,
                        "phieu_ma": po.code,
                        "delivery_id": d.id,
                        "dot_seq": d.seq_no,
                        "delivery_date": d.delivery_date,
                        "item_name": dat.item_name if dat is not None else "(dòng đã bị xoá)",
                        "unit": dat.unit if dat is not None else "",
                        "so_nhan": nhan,
                        "da_ghi": q_ghi,
                        "con_lai": con,
                        "don_gia": int(round(don_gia_theo_dvt(dat))) if dat is not None else 0,
                        "gia_theo": dat.gia_theo if dat is not None else None,
                        "don_gia_m2": (int(dat.expected_unit_price or 0)
                                       if dat is not None and dat.gia_theo else None),
                        "vat_pct": vat,
                        "tien_truoc_thue_goi_y": truoc,
                        "tien_thue_goi_y": thue,
                        "thanh_tien_goi_y": tien,
                    })
        return ra

    # ===================================================================================================
    # GHI
    # ===================================================================================================

    def tao(
        self, *, supplier_id: int, invoice_symbol: str | None, invoice_number: str, invoice_date: date,
        tien_truoc_thue_go: int | None, tien_thue_go: int | None, tong_go: int | None, note: str | None,
        lines: list[dict], actor,
    ) -> dict:
        chan_thieu_so(dict(zip(SO_TREN_HOA_DON, (tien_truoc_thue_go, tien_thue_go, tong_go))))
        supplier = self.repo.get_supplier(supplier_id)
        if supplier is None:
            raise PurchaseNotFound("Không tìm thấy nhà cung cấp.")
        ky_hieu, so, ngay = self._chuan_dau(invoice_symbol, invoice_number, invoice_date)
        self._chan_ky_khoa([ngay], co_dich_vu=any(r.get("kind") == PIL_DICH_VU for r in lines))
        self._chan_trung(supplier_id, ky_hieu, so)
        hd = PurchaseInvoice(
            supplier_id=supplier_id, invoice_symbol=ky_hieu, invoice_number=so, invoice_date=ngay,
            tien_truoc_thue_go=int(tien_truoc_thue_go), tien_thue_go=int(tien_thue_go),
            tong_go=int(tong_go), note=(note or "").strip() or None, status=PI_ISSUED,
            created_by_id=actor.id, due_date=tinh_han_tu_ngay(ngay, supplier),
        )
        hd.lines = self._dung_dong(supplier_id, lines, bo_qua_hoa_don_id=None)
        hd.ma = SequenceService(DocumentSequenceRepository(self.db)).generate_flat_code(SEQ_DOC_TYPE_PURCHASE_INVOICE)
        self._luu_moi(hd)
        self._chot_han_cac_dot(self._dot_cua(hd.lines))
        dc = doi_chieu(hd)
        self.audit.create(
            actor_user_id=actor.id, action="create_purchase_invoice", target=f"purchase_invoice:{hd.id}",
            detail=self._tom_tat(hd, supplier.name, dc),
        )
        return self._ra(self._lay(hd.id), day_du=True)

    def sua(self, hoa_don_id: int, *, actor, lines: list[dict] | None = None, **truong) -> dict:
        """Sửa đầu hoá đơn và/hoặc THAY CẢ BỘ DÒNG (`lines` có giá trị = thay hết). Trường không gửi thì
        giữ nguyên. Không đổi nhà cung cấp (đã có dòng trỏ phiếu mua của nhà cung cấp đó)."""
        hd = self._lay(hoa_don_id, khoa=True)
        if hd.status != PI_ISSUED:
            raise PurchaseConflict("Hóa đơn đã hủy — không sửa được.")
        chan_thieu_so(truong)
        supplier = hd.supplier
        dot_truoc = self._dot_cua(hd.lines)
        ky_hieu, so, ngay = self._chuan_dau(
            truong.get("invoice_symbol", hd.invoice_symbol),
            truong.get("invoice_number", hd.invoice_number),
            truong.get("invoice_date", hd.invoice_date),
        )
        # Đọc ngày cũ và dịch vụ cũ TRƯỚC khi gán gì lên `hd` (autoflush sẽ xoá history của thuộc tính).
        self._chan_ky_khoa(
            [hd.invoice_date, ngay],
            co_dich_vu=any(ln.kind == PIL_DICH_VU for ln in hd.lines)
            or any(r.get("kind") == PIL_DICH_VU for r in (lines or [])),
        )
        self._chan_trung(hd.supplier_id, ky_hieu, so, bo_qua_id=hd.id)
        hd.invoice_symbol, hd.invoice_number, hd.invoice_date = ky_hieu, so, ngay
        hd.due_date = tinh_han_tu_ngay(ngay, supplier)
        for cot in SO_TREN_HOA_DON:
            if cot in truong:
                setattr(hd, cot, int(truong[cot]))
        if "note" in truong:
            hd.note = (truong["note"] or "").strip() or None
        if lines is not None:
            hd.lines = self._dung_dong(hd.supplier_id, lines, bo_qua_hoa_don_id=hd.id)
        # Nợ dịch vụ không được tụt dưới số đã chi trả đích danh hóa đơn này (phiếu chi đã trỏ vào).
        da_chi = da_chi_theo_hoa_don(self.db, [hd.id]).get(hd.id, 0)
        tien_dv = sum(int(ln.thanh_tien) for ln in hd.lines if ln.kind == PIL_DICH_VU)
        if da_chi and tien_dv < da_chi:
            raise PurchaseConflict(
                f"Hóa đơn này đã có phiếu chi trả {so_vn(da_chi)}đ, tiền dịch vụ không được thấp hơn "
                f"({so_vn(tien_dv)}đ). Hủy phiếu chi liên quan trước nếu cần giảm."
            )
        self._luu_moi(hd)
        self._chot_han_cac_dot(dot_truoc | self._dot_cua(hd.lines))
        dc = doi_chieu(hd)
        self.audit.create(
            actor_user_id=actor.id, action="update_purchase_invoice", target=f"purchase_invoice:{hd.id}",
            detail=self._tom_tat(hd, supplier.name, dc),
        )
        return self._ra(self._lay(hd.id), day_du=True)

    def huy(self, hoa_don_id: int, *, reason: str | None, actor) -> dict:
        """Huỷ hoá đơn NHẬP NHẦM trong phần mềm (bắt lý do). Dòng của nó thôi chiếm số lượng của dòng
        đợt, hạn các đợt chạm tới được tính lại, dòng dịch vụ thôi sinh nợ."""
        ly_do = (reason or "").strip()
        if not ly_do:
            raise PurchaseValidationError("Phải ghi lý do hủy hóa đơn.")
        hd = self._lay(hoa_don_id, khoa=True)
        if hd.status == PI_CANCELLED:
            raise PurchaseConflict("Hóa đơn này đã hủy rồi.")
        self._chan_ky_khoa([hd.invoice_date], co_dich_vu=any(ln.kind == PIL_DICH_VU for ln in hd.lines))
        da_chi = da_chi_theo_hoa_don(self.db, [hd.id]).get(hd.id, 0)
        if da_chi:
            raise PurchaseConflict(
                f"Hóa đơn này đã có phiếu chi trả {so_vn(da_chi)}đ trỏ vào. Hủy phiếu chi đó trước, "
                "rồi mới hủy hóa đơn."
            )
        dc = doi_chieu(hd)
        hd.status = PI_CANCELLED
        hd.cancel_reason = ly_do
        hd.cancelled_at = datetime.now(timezone.utc)
        self.db.flush()
        self._chot_han_cac_dot(self._dot_cua(hd.lines))
        self.audit.create(
            actor_user_id=actor.id, action="cancel_purchase_invoice", target=f"purchase_invoice:{hd.id}",
            detail=f"{self._tom_tat(hd, hd.supplier.name, dc)} — lý do: {ly_do}",
        )
        return self._ra(self._lay(hd.id), day_du=True)

    # --- file scan -----------------------------------------------------------------------------------

    def them_dinh_kem(
        self, hoa_don_id: int, *, file_name: str | None, content_type: str | None, data: bytes, actor
    ) -> dict:
        hd = self._lay(hoa_don_id)
        ct = (content_type or "").lower()
        if not (ct.startswith("image/") or ct == "application/pdf"):
            raise PurchaseValidationError("Chỉ nhận ảnh (image/*) hoặc PDF.")
        if not data:
            raise PurchaseValidationError("Tệp rỗng.")
        if len(data) > MAX_PURCHASE_ATTACHMENT_BYTES:
            raise PurchaseValidationError("Tệp vượt quá 10 MB.")
        if len(hd.attachments) >= MAX_FILE_MOI_HOA_DON:
            raise PurchaseValidationError(f"Mỗi hóa đơn tối đa {MAX_FILE_MOI_HOA_DON} tệp.")
        key, ten_an_toan = make_key(HOA_DON_MUA_SUBDIR, hd.id, file_name)
        get_storage().save(key, data, content_type)
        hd.attachments.append(PurchaseAttachment(
            purchase_request_id=None, purchase_invoice_id=hd.id, kind=PURCHASE_ATTACHMENT_HOA_DON,
            file_name=ten_an_toan, file_url=url_from_key(key), file_type=content_type, uploaded_by=actor.id,
        ))
        self.db.flush()
        self.audit.create(
            actor_user_id=actor.id, action="add_purchase_invoice_attachment",
            target=f"purchase_invoice:{hd.id}", detail=f"HĐ {self._so(hd)} — {ten_an_toan}",
        )
        return self._ra(self._lay(hd.id), day_du=True)

    def xoa_dinh_kem(self, hoa_don_id: int, attachment_id: int, *, actor) -> dict:
        hd = self._lay(hoa_don_id)
        file = next((a for a in hd.attachments if a.id == attachment_id), None)
        if file is None:
            raise PurchaseNotFound("Không tìm thấy tệp đính kèm.")
        ten, key = file.file_name, key_from_url(file.file_url)
        hd.attachments.remove(file)
        self.db.flush()
        self.audit.create(
            actor_user_id=actor.id, action="delete_purchase_invoice_attachment",
            target=f"purchase_invoice:{hd.id}", detail=f"HĐ {self._so(hd)} — {ten}",
        )
        # Dọn bytes SAU khi hàng DB đã đi (xoá file trước mà commit hỏng thì hàng DB trỏ vào chỗ trống).
        if key:
            get_storage().delete(key)
        return self._ra(self._lay(hd.id), day_du=True)

    # ===================================================================================================
    # NỘI BỘ
    # ===================================================================================================

    def _chan_ky_khoa(self, ngay, *, co_dich_vu: bool) -> None:
        """Hóa đơn có dòng dịch vụ có ngày trong kỳ phải trả đã khoá thì không ghi / sửa / huỷ."""
        loi = loi_khoa_hoa_don_mua(self.db, ngay, co_dich_vu=co_dich_vu)
        if loi:
            raise PurchaseValidationError(loi)

    def _lay(self, hoa_don_id: int, *, khoa: bool = False) -> PurchaseInvoice:
        hd = self.repo.get_khoa(hoa_don_id) if khoa else self.repo.get(hoa_don_id)
        if hd is None:
            raise PurchaseNotFound("Không tìm thấy hóa đơn mua.")
        return hd

    @staticmethod
    def _so(hd: PurchaseInvoice) -> str:
        return ten_hoa_don(hd.ma, hd.invoice_number, hd.invoice_symbol)

    def _tom_tat(self, hd: PurchaseInvoice, ten_ncc: str, dc: dict) -> str:
        lech = " (lệch so với số gõ)" if dc["lech"] else ""
        return (
            f"HĐ {self._so(hd)} của {ten_ncc}, ngày {hd.invoice_date:%d/%m/%Y}, "
            f"{len(hd.lines)} dòng, tổng dòng {so_vn(dc['tong_dong'])}đ / gõ {so_vn(dc['tong_go'])}đ{lech}"
        )

    def _dot_cua(self, dong) -> set[int]:
        """Id các đợt giao mà dòng hàng của hoá đơn đang trỏ tới."""
        ids = [ln.purchase_delivery_line_id for ln in dong if ln.purchase_delivery_line_id is not None]
        return {dl.delivery_id for dl in self.repo.dong_dot(ids).values()}

    def _chuan_dau(self, ky_hieu, so, ngay) -> tuple[str, str, date]:
        so = (so or "").strip()
        if not so:
            raise PurchaseValidationError("Hóa đơn mua phải có số hóa đơn.")
        if len(so) > 64:
            raise PurchaseValidationError("Số hóa đơn tối đa 64 ký tự.")
        ky_hieu = _ky_hieu_hoa_don(ky_hieu) or ""
        if len(ky_hieu) > 64:
            raise PurchaseValidationError("Ký hiệu hóa đơn tối đa 64 ký tự.")
        if ngay is None:
            raise PurchaseValidationError("Hóa đơn mua phải có ngày hóa đơn.")
        if ngay > _business_today():
            raise PurchaseValidationError("Ngày hóa đơn không được ở tương lai.")
        return ky_hieu, so, ngay

    def _chan_trung(self, supplier_id: int, ky_hieu: str, so: str, *, bo_qua_id: int | None = None) -> None:
        trung = self.repo.tim_trung(supplier_id, ky_hieu, so, bo_qua_id=bo_qua_id)
        if trung is not None:
            raise PurchaseConflict(
                f"Nhà cung cấp này đã có hóa đơn {ten_hoa_don(trung.ma, so, ky_hieu)} (ghi ngày "
                f"{trung.created_at:%d/%m/%Y}). Mở hóa đơn đó để sửa, hoặc hủy nó nếu ghi nhầm."
            )

    def _luu_moi(self, hd: PurchaseInvoice) -> None:
        """Ghi hoá đơn (thêm hoặc cập nhật) và dòng; trùng khoá duy nhất do hai người ghi cùng lúc thì
        trả 409 thay vì 500."""
        try:
            if hd.id is None:
                self.repo.them(hd)
            else:
                self.db.flush()
        except IntegrityError:
            self.db.rollback()
            raise PurchaseConflict(
                "Hóa đơn này vừa được người khác ghi (trùng nhà cung cấp, ký hiệu, số). Tải lại danh sách."
            ) from None

    def _chot_han_cac_dot(self, delivery_ids: set[int]) -> None:
        """Chạy lại hạn trả của các đợt bị chạm (ghi / sửa / huỷ hoá đơn): ngày hoá đơn sớm nhất còn
        hiệu lực, chưa có thì ngày nhận — theo điều khoản NCC lúc này."""
        ids = sorted(delivery_ids)
        if not ids:
            return
        self.db.flush()
        som = ngay_hoa_don_som_cua_dot(self.db, ids)
        for dot in self.repo.cac_dot(ids):
            dot.due_date = tinh_han_dot(dot, dot.request.supplier, som.get(dot.id))

    # --- dựng dòng ---------------------------------------------------------------------------------

    def _dung_dong(
        self, supplier_id: int, raw_lines: list[dict], *, bo_qua_hoa_don_id: int | None
    ) -> list[PurchaseInvoiceLine]:
        if not raw_lines:
            raise PurchaseValidationError("Hóa đơn phải có ít nhất một dòng.")
        hang_ids = [
            int(r["purchase_delivery_line_id"]) for r in raw_lines
            if r.get("kind") == PIL_HANG and r.get("purchase_delivery_line_id") is not None
        ]
        dong_dot = self.repo.dong_dot(hang_ids)
        pos = self.repo.phieu_mua({dl.delivery.purchase_request_id for dl in dong_dot.values()})
        # Số đã ghi trên các hoá đơn KHÁC (còn hiệu lực) — cộng dồn thêm khi đi qua từng dòng mới.
        luy_ke = {
            i: [q, t]
            for i, (q, t) in da_ghi_chi_tiet(
                self.db, hang_ids, bo_qua_hoa_don_id=bo_qua_hoa_don_id
            ).items()
        }
        chia: dict[int, dict] = {}
        ra: list[PurchaseInvoiceLine] = []
        for stt, raw in enumerate(raw_lines, 1):
            kind = raw.get("kind")
            if kind == PIL_HANG:
                ra.append(self._dong_hang(stt, supplier_id, raw, dong_dot, pos, luy_ke, chia))
            elif kind == PIL_DICH_VU:
                ra.append(self._dong_dich_vu(stt, raw))
            else:
                raise PurchaseValidationError(f"Dòng {stt}: loại dòng không hợp lệ.")
        return ra

    def _dong_hang(self, stt, supplier_id, raw, dong_dot, pos, luy_ke, chia) -> PurchaseInvoiceLine:
        dl_id = raw.get("purchase_delivery_line_id")
        dl = dong_dot.get(int(dl_id)) if dl_id is not None else None
        if dl is None:
            raise PurchaseValidationError(f"Dòng {stt}: chưa chọn dòng đợt giao hợp lệ.")
        po = pos[dl.delivery.purchase_request_id]
        if po.supplier_id is None:
            raise PurchaseValidationError(
                f"Dòng {stt}: phiếu mua {po.code} chưa có nhà cung cấp nên không gắn được hóa đơn."
            )
        if po.supplier_id != supplier_id:
            raise PurchaseValidationError(
                f"Dòng {stt}: phiếu mua {po.code} là của nhà cung cấp khác, không cùng hóa đơn này."
            )
        qty = _so_luong(raw.get("qty") or 0)
        dat = next((ln for ln in po.lines if ln.id == dl.purchase_request_line_id), None)
        ten_hang = dat.item_name if dat is not None else f"dòng đợt {dl.id}"
        if qty <= 0:
            raise PurchaseValidationError(f"Dòng {stt} ({ten_hang}): số lượng phải lớn hơn 0.")
        nhan = float(dl.quantity)
        q_ghi, t_ghi = luy_ke.get(dl.id, [0.0, 0])
        if q_ghi + qty > nhan + 1e-6:
            raise PurchaseValidationError(
                f"Dòng {stt} ({ten_hang}, phiếu {po.code} đợt {dl.delivery.seq_no}): đã nhận {nhan:g}, "
                f"đã ghi hóa đơn {q_ghi:g}, chỉ còn ghi được {max(0.0, nhan - q_ghi):g}."
            )
        if po.id not in chia:
            chia[po.id] = phan_bo_du_dot(po)
        tien_dot = chia[po.id].get(dl.delivery_id, {}).get("lines", {}).get(dl.id, {}).get("thanh_tien", 0)
        tien = tien_dong_hang(tien_dot, nhan, qty, da_ghi_qty=q_ghi, da_ghi_tien=t_ghi)
        luy_ke[dl.id] = [q_ghi + qty, t_ghi + tien]
        vat = float(dat.vat_percent or 0) if dat is not None else 0.0
        truoc, thue = tach_thue(tien, vat)
        return PurchaseInvoiceLine(
            kind=PIL_HANG, purchase_delivery_line_id=dl.id, purchase_request_id=po.id,
            qty=qty, don_gia=int(round(don_gia_theo_dvt(dat))) if dat is not None else 0,
            vat_pct=vat, tien_truoc_thue=truoc, tien_thue=thue, thanh_tien=tien,
        )

    def _dong_dich_vu(self, stt: int, raw: dict) -> PurchaseInvoiceLine:
        dien_giai = (raw.get("dien_giai") or "").strip()
        if not dien_giai:
            raise PurchaseValidationError(f"Dòng {stt}: dòng dịch vụ phải có diễn giải.")
        if len(dien_giai) > 500:
            raise PurchaseValidationError(f"Dòng {stt}: diễn giải tối đa 500 ký tự.")
        qty = _so_luong(raw.get("qty") or 0)
        if qty <= 0:
            raise PurchaseValidationError(f"Dòng {stt} ({dien_giai}): số lượng phải lớn hơn 0.")
        don_gia = int(raw.get("don_gia") or 0)
        if don_gia < 0:
            raise PurchaseValidationError(f"Dòng {stt} ({dien_giai}): đơn giá không được âm.")
        vat = float(raw.get("vat_pct") or 0)
        if not 0 <= vat <= 100:
            raise PurchaseValidationError(f"Dòng {stt} ({dien_giai}): VAT phải từ 0 đến 100%.")
        muc_id = raw.get("muc_thu_chi_id")
        if muc_id is not None and not self.repo.muc_thu_chi_ton_tai(int(muc_id)):
            raise PurchaseValidationError(f"Dòng {stt} ({dien_giai}): không tìm thấy mục chi đã chọn.")
        _, _, tien_thue, thanh_tien = _purchase_line_amounts(
            quantity=qty, unit_price=don_gia, discount_percent=0, vat_percent=vat
        )
        return PurchaseInvoiceLine(
            kind=PIL_DICH_VU, dien_giai=dien_giai, qty=qty, don_gia=don_gia, vat_pct=vat,
            tien_truoc_thue=thanh_tien - tien_thue, tien_thue=tien_thue, thanh_tien=thanh_tien,
            muc_thu_chi_id=int(muc_id) if muc_id is not None else None,
        )

    # --- dựng kết quả ------------------------------------------------------------------------------

    def _dau(self, hd: PurchaseInvoice, ten_nguoi: dict, ncc: dict) -> dict:
        ma_ncc, ten_ncc = ncc.get(hd.supplier_id, (None, None))
        return {
            "id": hd.id,
            "ma": hd.ma,
            "supplier_id": hd.supplier_id,
            "supplier_name": ten_ncc,
            "supplier_code": ma_ncc,
            "invoice_symbol": hd.invoice_symbol or None,
            "invoice_number": hd.invoice_number,
            "invoice_date": hd.invoice_date,
            "tien_truoc_thue_go": int(hd.tien_truoc_thue_go),
            "tien_thue_go": int(hd.tien_thue_go),
            "tong_go": int(hd.tong_go),
            "status": hd.status,
            "due_date": hd.due_date,
            "note": hd.note,
            "cancel_reason": hd.cancel_reason,
            "cancelled_at": hd.cancelled_at,
            "created_by_id": hd.created_by_id,
            # Người ghi do MÁY CHỦ gán từ tài khoản, không phải ô gõ tay.
            "created_by_name": ten_nguoi.get(hd.created_by_id) if hd.created_by_id else None,
            "created_at": hd.created_at,
            "updated_at": hd.updated_at,
        }

    @staticmethod
    def _doi_chieu_tu_tong(hd: PurchaseInvoice, tong: dict) -> dict:
        return doi_chieu_tu_so(hd, tong["truoc_thue"], tong["thue"], tong["tong"])

    def _ra(self, hd: PurchaseInvoice, *, day_du: bool) -> dict:
        ten = self.repo.ten_nguoi([hd.created_by_id])
        ncc = self.repo.ten_ncc([hd.supplier_id])
        dc = doi_chieu(hd)
        ra = {
            **self._dau(hd, ten, ncc),
            "so_dong_hang": sum(1 for ln in hd.lines if ln.kind == PIL_HANG),
            "so_dong_dich_vu": sum(1 for ln in hd.lines if ln.kind != PIL_HANG),
            "doi_chieu": dc,
            "lech": dc["lech"],
            "canh_bao": canh_bao_lech(dc),
        }
        if not day_du:
            return ra
        dl_ids = [ln.purchase_delivery_line_id for ln in hd.lines if ln.purchase_delivery_line_id]
        dong_dot = self.repo.dong_dot(dl_ids)
        pos = self.repo.phieu_mua({dl.delivery.purchase_request_id for dl in dong_dot.values()})
        dong, phieu = [], {}
        for ln in hd.lines:
            muc = {
                "id": ln.id, "kind": ln.kind, "purchase_delivery_line_id": ln.purchase_delivery_line_id,
                "purchase_request_id": ln.purchase_request_id, "phieu_ma": None, "delivery_id": None,
                "dot_seq": None, "delivery_date": None, "item_name": None, "unit": None,
                "so_nhan": None, "dien_giai": ln.dien_giai, "qty": float(ln.qty), "don_gia": int(ln.don_gia),
                "vat_pct": float(ln.vat_pct), "tien_truoc_thue": int(ln.tien_truoc_thue),
                "tien_thue": int(ln.tien_thue), "thanh_tien": int(ln.thanh_tien),
                "muc_thu_chi_id": ln.muc_thu_chi_id,
            }
            dl = dong_dot.get(ln.purchase_delivery_line_id) if ln.purchase_delivery_line_id else None
            if dl is not None:
                po = pos[dl.delivery.purchase_request_id]
                dat = next((x for x in po.lines if x.id == dl.purchase_request_line_id), None)
                muc.update({
                    "phieu_ma": po.code, "delivery_id": dl.delivery_id, "dot_seq": dl.delivery.seq_no,
                    "delivery_date": dl.delivery.delivery_date,
                    "item_name": dat.item_name if dat is not None else None,
                    "unit": dat.unit if dat is not None else None, "so_nhan": float(dl.quantity),
                })
                phieu[po.id] = po.code
            dong.append(muc)
        lich_su_goc = self.audit.list_by_target(f"purchase_invoice:{hd.id}")
        ten_log = self.repo.ten_nguoi([a.actor_user_id for a in lich_su_goc] + [f.uploaded_by for f in hd.attachments])
        return {
            **ra,
            "lines": dong,
            "phieu_mua": [{"id": i, "code": c} for i, c in sorted(phieu.items(), key=lambda x: x[1])],
            "files": [
                {
                    "id": f.id, "file_name": f.file_name, "file_url": f.file_url, "file_type": f.file_type,
                    "uploaded_by_name": ten_log.get(f.uploaded_by) if f.uploaded_by else None,
                    "uploaded_at": f.uploaded_at,
                }
                for f in hd.attachments
            ],
            "lich_su": [
                {
                    "action": a.action, "nhan": tra_hanh_dong(a.action, a.target).nhan, "detail": a.detail,
                    "actor_name": a.actor_name_luc_do or ten_log.get(a.actor_user_id), "created_at": a.created_at,
                }
                for a in lich_su_goc
            ],
        }
