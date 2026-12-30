"""Loại "Báo giá". Trạng thái duyệt của báo giá CHỈ đổi trong `khi_*` ở đây; không hàm nào commit.

`QuotationService` nhập muộn trong hàm vì chính nó nhập tệp này để đăng ký loại.
"""
from __future__ import annotations

from decimal import Decimal

from ....doi_tuong_nhan import MAN_BAN_HANG
from ....models.customer import Customer
from ....models.order import EXC_THIEU_GIAY
from ....models.quotation import (
    STATUS_DRAFT,
    STATUS_PENDING_APPROVAL,
    Quote,
    QuoteVersion,
)
from ....models.user import User
from ....realtime import hub
from ....repositories import duyet_luong_ban_dau_repo as repo_dung
from ....repositories import don_nhan_su_repo as repo_lo
from ....repositories import duyet_mua_ban_repo as repo
from ....repositories.audit_repo import AuditLogRepository
from ....repositories.customer_repo import CustomerRepository
from ....repositories.duyet_repo import DuyetRepository
from ....repositories.org_scope import chu_cua
from ....repositories.quotation_repo import QuotationRepository
from ....repositories.rbac_repo import RoleRepository
from ...quyen_loai_chung_tu import module_cua_bao_gia_id
from ...rbac_service import AuthorizationService
from ...thong_bao_man import bao, sau_commit
from ..dang_ky import BanGhiDuyet, CotDong, LoaiDuyet, LoiDuyet, TruongDuyet, dang_ky

THUONG_MAI = "thuong_mai"
SO_DONG_TOM_TAT = 5
_NGOAI_MUC = {"markup_out", "discount_out", "ke_out"}


def _dich_vu(db):
    from ...quotation_service import QuotationService

    return QuotationService(QuotationRepository(db), AuditLogRepository(db), customers=CustomerRepository(db))


def _module(loai: str | None) -> str:
    return "bao_gia_thuong_mai" if loai == THUONG_MAI else "bao_gia"


def _khach(db, tim: str, ids) -> list[tuple[str, str]]:
    return repo.danh_muc(db, Customer, tim, ids)


class BaoGia(LoaiDuyet):
    khoa = "bao_gia"
    ten = "Báo giá"
    phan_he = "ban_hang"
    ket_tu_choi = ("Khóa báo giá", "báo giá bị khóa, người lập tạo phiên bản mới để sửa")
    truong_tien = "tong"
    truong = (
        TruongDuyet("tong", "Tổng tiền", "decimal", tien=True),
        TruongDuyet("truoc_vat", "Giá trị trước VAT", "decimal", tien=True),
        TruongDuyet("lai_tren_von", "Lãi trên giá vốn (%)", "decimal"),
        TruongDuyet("chiet_khau", "Chiết khấu (%)", "decimal"),
        TruongDuyet("duoi_von", "Bán dưới giá vốn", "boolean"),
        TruongDuyet("ngoai_muc", "Ngoài mức cho phép của khách", "boolean"),
        TruongDuyet("thieu_giay", "Giá vốn thiếu tiền giấy", "boolean"),
        TruongDuyet("dac_thu", "Báo giá đặc thù", "boolean"),
        TruongDuyet("khach", "Khách hàng", "string", danh_muc=_khach),
        TruongDuyet("loai_don", "Loại báo giá", "string",
                    lua_chon=(("in_an", "In ấn"), (THUONG_MAI, "Thương mại"))),
    )
    cot_dong = (
        CotDong("ten", "Sản phẩm", "text"),
        CotDong("so_luong", "Số lượng", "number"),
        CotDong("don_vi", "Đơn vị", "text"),
        CotDong("thanh_tien", "Thành tiền", "money", tien=True),
    )

    khong_tu_ghi = ("returned",)

    def gui_lai_duoc(self, obj) -> bool:
        # Báo giá thương mại bị từ chối thì khoá hẳn: không sửa, không tạo phiên bản mới.
        return obj.loai != THUONG_MAI

    # --- đọc ------------------------------------------------------------------------------------

    def khoa_dong(self, db, ban_ghi_id):
        return repo.doc(db, Quote, [ban_ghi_id], khoa=True).get(ban_ghi_id)

    def khoa_nhieu(self, db, ids):
        return repo.doc(db, Quote, ids, khoa=True)

    def tu_di_tiep(self, db, obj) -> bool:
        """Về nháp để gửi khách thẳng: không sinh quyết định duyệt giả, không giá vốn, công nợ hay tin."""
        dich_vu = _dich_vu(db)
        dich_vu.ghi_tra_ve_nhap(obj)
        dich_vu.audit.create(actor_user_id=None, action="transition_draft", target=f"quote:{obj.id}",
                             detail=f"{obj.quote_number}: luồng duyệt mới không bắt duyệt, trả về nháp để gửi khách")
        return True

    def mau_thu(self, db, limit):
        return [{"id": str(i), "number": so, "createdAt": luc.isoformat() if luc else None, "createdByName": ten or ""}
                for i, so, luc, ten in repo.moi_nhat(db, Quote, Quote.quote_number, Quote.created_by, limit)]

    def cho_san(self, db):
        return repo_dung.chua_co_luot_chay(db, Quote, self.khoa, STATUS_PENDING_APPROVAL)

    def doc_dong(self, db, ban_ghi_id):
        return db.get(Quote, ban_ghi_id)

    def doc_dong_nhieu(self, db, ids):
        return repo_lo.doc(db, Quote, ids)

    def doc(self, db, obj) -> BanGhiDuyet:
        exc = _dich_vu(db).exception_eval(obj)
        ban = db.get(QuoteVersion, obj.current_version_id) if obj.current_version_id else None
        tong = Decimal(ban.final_amount if ban else 0)
        truoc_vat = Decimal((ban.subtotal_amount - ban.discount_amount) if ban else 0)
        khoa = {t["key"] for t in exc["triggers"]}
        chu = chu_cua(db, obj.customer_id, obj.salesperson_id)
        nguoi = db.get(User, chu) if chu else None
        gia_tri = {
            "tong": tong, "truoc_vat": (exc["subtotal"] + Decimal(str(exc.get("ke_amount") or 0))) or truoc_vat, "lai_tren_von": exc["markup_pct"],
            "chiet_khau": exc.get("disc_pct"), "duoi_von": "below_cost" in khoa,
            "ngoai_muc": bool(khoa & _NGOAI_MUC), "dac_thu": bool(khoa), "thieu_giay": EXC_THIEU_GIAY in khoa,
            "khach": str(obj.customer_id) if obj.customer_id else None, "loai_don": obj.loai,
        }
        return BanGhiDuyet(
            gia_tri=gia_tri, so=obj.quote_number, nguoi_lap_id=obj.created_by or chu or 0, dung_ten_id=chu,
            phong_id=nguoi.department_id if nguoi else None, doi_tac=obj.customer_name_snapshot, so_tien=tong)

    def doc_nhieu(self, db, ids):
        ds = repo.bao_gia_va_tong(db, ids)
        sale = repo.sale_cua_khach(db, {q.customer_id for q, _t in ds if q.customer_id})
        chu = {q.id: sale.get(q.customer_id) or q.salesperson_id for q, _t in ds}
        phong = repo.phong_cua_nguoi(db, {c for c in chu.values() if c})
        return {q.id: BanGhiDuyet(
            gia_tri={"tong": Decimal(tong or 0)}, so=q.quote_number, nguoi_lap_id=q.created_by or chu[q.id] or 0,
            dung_ten_id=chu[q.id], phong_id=phong.get(chu[q.id]), doi_tac=q.customer_name_snapshot,
            so_tien=Decimal(tong or 0)) for q, tong in ds}

    def doc_xet(self, db, objs):
        return {i: self.doc(db, q) for i, q in objs.items()}

    def truong_an_cua(self, db, user, obj):
        """Báo giá thương mại: không có quyền xem giá vốn thì không thấy lãi. In ấn: như màn báo giá."""
        if obj is None:
            return set()
        # In ấn: như màn báo giá, có ô Xem là thấy lãi; người chỉ giữ việc duyệt thì không.
        viec = "view_cost" if obj.loai == THUONG_MAI else "read"
        co = AuthorizationService(RoleRepository(db)).can(user, module_cua_bao_gia_id(db, obj.id), viec)
        return set() if co else {"lai_tren_von", "duoi_von"}

    def dong(self, db, obj):
        ban = db.get(QuoteVersion, obj.current_version_id) if obj.current_version_id else None
        return [{"id": str(d.id), "ten": d.product_name, "so_luong": d.quantity, "don_vi": d.unit,
                 "thanh_tien": int(round(float(d.selling_price or 0) + float(d.ke_gia or 0)))}
                for d in sorted(ban.items, key=lambda x: x.line_no)] if ban else []

    def tom_tat(self, db, obj, user):
        bg, dong = self.doc(db, obj), self.dong(db, obj)
        su_that, giau = [], "lai_tren_von" in self.truong_an_cua(db, user, obj)
        if bg.gia_tri["lai_tren_von"] is not None and not giau:
            su_that.append({"label": "Lãi trên giá vốn", "value": f"{bg.gia_tri['lai_tren_von']}%"})
        su_that += [{"label": "Đặc thù", "value": t["label"], "tone": "warning"}
                    for t in _dich_vu(db).exception_eval(obj)["triggers"]
                    if not (giau and t["key"] in ("below_cost", "markup_out"))]
        nav = "bao-gia-thuong-mai" if obj.loai == THUONG_MAI else "bao-gia"
        return {
            "title": self.ten, "number": bg.so, "party": bg.doi_tac, "amount": int(bg.so_tien or 0),
            "columns": [{"key": c.ten, "label": c.nhan, "kind": c.kieu} for c in self.cot_dong],
            "rows": dong[:SO_DONG_TOM_TAT], "moreRows": max(0, len(dong) - SO_DONG_TOM_TAT),
            "facts": su_that, "open": {"nav": nav, "params": {"openQuoteId": obj.id}},
        }

    def trang_thai(self):
        return {
            "cho_duyet": "pending_approval",
            "states": [{"key": "draft", "label": "Nháp", "tone": "neutral"},
                       {"key": "pending_approval", "label": "Chờ duyệt", "tone": "warning"},
                       {"key": "approved", "label": "Đã duyệt", "tone": "success"},
                       {"key": "rejected", "label": "Bị từ chối", "tone": "danger"}],
            "moves": [{"from": "draft", "to": "pending_approval", "label": "Gửi duyệt"},
                      {"from": "pending_approval", "to": "approved", "label": "Duyệt"},
                      {"from": "pending_approval", "to": "rejected", "label": "Từ chối"},
                      {"from": "pending_approval", "to": "draft", "label": "Trả về hoặc rút lại"}],
        }

    # --- quyền ----------------------------------------------------------------------------------

    def xem_duoc_nhieu(self, db, user, ids):
        quyen, bg, kq = AuthorizationService(RoleRepository(db)), QuotationRepository(db), set()
        for loai in ("in_an", THUONG_MAI):
            module = _module(loai)
            if quyen.can(user, module, "read"):
                pham_vi = bg._scope_condition(scope=quyen.scope_for(user, module), actor=user)
                kq |= repo.bao_gia_trong_pham_vi(db, ids, loai, pham_vi)
        return kq

    def xem_duoc(self, db, user, obj):
        return obj.id in self.xem_duoc_nhieu(db, user, [obj.id])

    def lap_duoc(self, db, user):
        return AuthorizationService(RoleRepository(db)).can(user, "bao_gia", "create")

    # --- việc -----------------------------------------------------------------------------------

    def kiem(self, db, obj, *, luc_duyet, nhap):
        can = STATUS_PENDING_APPROVAL if luc_duyet else STATUS_DRAFT
        if obj.status != can:
            raise LoiDuyet("NOT_ALLOWED", "Báo giá không còn chờ duyệt." if luc_duyet
                           else "Chỉ báo giá nháp mới gửi duyệt được.", 409)

    def khi_gui(self, db, obj, *, nguoi):
        _dich_vu(db).ghi_trinh_duyet(obj)

    def khi_duyet(self, db, obj, *, nguoi, y_kien, nhap):
        _dich_vu(db).ghi_quyet_duyet(obj, dong_y=True, note=y_kien, actor_id=nguoi.id if nguoi else None)
        self._bao_ket_qua(db, obj, nguoi, "approved")

    def khi_tu_choi(self, db, obj, *, nguoi, y_kien, nhap):
        _dich_vu(db).ghi_quyet_duyet(obj, dong_y=False, note=y_kien, actor_id=nguoi.id if nguoi else None)
        self._bao_ket_qua(db, obj, nguoi, "rejected")

    def khi_tra_ve(self, db, obj, *, nguoi, y_kien, nhap):
        _dich_vu(db).ghi_tra_ve_nhap(obj)
        self._man_doi(db, obj)

    def khi_rut(self, db, obj, *, nguoi):
        self.khi_tra_ve(db, obj, nguoi=nguoi, y_kien=None, nhap={})

    def _man_doi(self, db, obj):
        so = obj.quote_number
        sau_commit(db, lambda: hub.gui({"type": "quote_pending_changed", "code": so}, quyen=MAN_BAN_HANG))

    def _bao_ket_qua(self, db, obj, nguoi, quyet: str):
        """Người soạn biết kết quả ngay (toast + chấm đỏ). Gửi là duyệt thì không có gì để báo."""
        self._man_doi(db, obj)
        nhan, ma, bg_id = obj.salesperson_id, obj.quote_number, obj.id
        if nguoi is None or not nhan:
            return
        co_luot = bool(DuyetRepository(db).luot_moi_nhat(self.khoa, [bg_id]))
        sau_commit(db, lambda: hub.publish(
            nhan, {"type": "quote_decision", "quote_id": bg_id, "code": ma, "decision": quyet}))
        if not co_luot:  # có lượt thì bộ máy đã ghi tin kết quả
            bao(db, kenh="bao_gia", loai="bao_gia_quyet_dinh", actor_id=nguoi.id, nguoi_nhan=nhan, ma=ma,
                commit=False)


dang_ky(BaoGia())
