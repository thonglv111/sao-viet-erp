"""Loại "Đơn mua hàng". Trạng thái duyệt của đơn CHỈ đổi trong `khi_*` ở đây; không hàm nào commit.

`PurchaseService` nhập muộn trong hàm vì chính nó nhập tệp này để đăng ký loại.
"""
from __future__ import annotations

from decimal import Decimal

from ....db import nho_trong_luot_doc
from ....doi_tuong_nhan import MAN_KHVT, MAN_MUA_KE_TOAN, MAN_THEO_LENH, hop
from ....models.purchase import (
    PR_DRAFT,
    PR_PENDING,
    PR_REJECTED,
    PurchaseRequest,
    Supplier,
)
from ....models.user import User
from ....realtime import hub
from ....repositories import duyet_luong_ban_dau_repo as repo_dung
from ....repositories import don_nhan_su_repo as repo_lo
from ....repositories import duyet_mua_ban_repo as repo
from ....repositories.don_vi_do_repo import DonViDoRepository, nhan_don_vi
from ....repositories.duyet_repo import DuyetRepository
from ....repositories.module_notification_repo import CHANNEL_THU_MUA
from ....repositories.rbac_repo import RoleRepository
from ...can_doi_cache import xoa_cache_can_doi
from ...mua_cho import nap_mua_cho
from ...rbac_service import AuthorizationService
from ...thong_bao_man import bao, sau_commit
from ..dang_ky import BanGhiDuyet, CotDong, LoaiDuyet, LoiDuyet, TruongDuyet, dang_ky

SO_DONG_TOM_TAT = 5
_NHIEU = "hon_hop"
_LOAI_MUA = (("theo_yeu_cau", "Theo yêu cầu"), ("cho_lsx", "Cho lệnh sản xuất"), ("mua_ton", "Mua tồn"),
             (_NHIEU, "Nhiều loại"))
_NHOM = (("giay", "Giấy"), ("vat_tu", "Vật tư khác"), ("khuon", "Khuôn"), (_NHIEU, "Nhiều nhóm"))


def _dich_vu(db):
    from ....deps import get_purchase_service
    from ....repositories.audit_repo import AuditLogRepository
    from ....repositories.purchase_repo import (
        DepartmentPurchaseRequestRepository,
        PurchaseRequestRepository,
        PurchaseStatusHistoryRepository,
        SupplierRepository,
    )
    from ....repositories.rbac_repo import DepartmentRepository
    from ....repositories.user_repo import UserRepository

    return get_purchase_service(
        SupplierRepository(db), DepartmentPurchaseRequestRepository(db), PurchaseRequestRepository(db),
        UserRepository(db), DepartmentRepository(db), AuditLogRepository(db),
        AuthorizationService(RoleRepository(db)), PurchaseStatusHistoryRepository(db), db)


def _vuot_han_muc(db, ncc: Supplier | None) -> bool:
    """Công nợ hiện tại của NCC đã quá hạn mức: đúng số màn Công nợ phải trả."""
    if ncc is None or not ncc.credit_limit:
        return False
    from ....deps import get_accounting_service
    from ....repositories.accounting_repo import AccountingRepository
    from ....repositories.audit_repo import AuditLogRepository
    from ....repositories.employee_repo import EmployeeRepository
    from ....repositories.payroll_repo import PayrollRepository
    from ....repositories.purchase_repo import PurchaseRequestRepository, SupplierRepository
    from ....repositories.user_repo import UserRepository

    ke_toan = get_accounting_service(
        AccountingRepository(db), PurchaseRequestRepository(db), SupplierRepository(db), UserRepository(db),
        AuditLogRepository(db), None, PayrollRepository(db), EmployeeRepository(db))
    ds = ke_toan.payables_summary(supplier_id=ncc.id, size=1)["items"]
    return any(m["vuot_han_muc"] for m in ds)


def _ncc(db, tim: str, ids) -> list[tuple[str, str]]:
    return repo.danh_muc(db, Supplier, tim, ids)


def _tien_dong(d) -> int:
    """Thành tiền một dòng đơn mua: cùng công thức với tổng đơn (`purchase_money`)."""
    from ...purchase_service import _purchase_line_amounts, don_gia_theo_dvt

    return int(_purchase_line_amounts(
        quantity=float(d.quantity), unit_price=don_gia_theo_dvt(d),
        discount_percent=float(d.discount_percent or 0), vat_percent=float(d.vat_percent or 0))[3])


def _mot(gia_tri: set) -> str | None:
    gia_tri.discard(None)
    return gia_tri.pop() if len(gia_tri) == 1 else (_NHIEU if gia_tri else None)


class DonMuaHang(LoaiDuyet):
    khoa = "don_mua_hang"
    ten = "Đơn mua hàng"
    phan_he = "mua_hang"
    ket_tu_choi = ("Trả lại để sửa", "đơn mua được trả lại người lập để sửa rồi gửi lại")
    truong_tien = "tong"
    truong = (
        TruongDuyet("tong", "Tổng tiền", "decimal", tien=True),
        TruongDuyet("coc", "Cọc dự kiến", "decimal", tien=True),
        TruongDuyet("ncc", "Nhà cung cấp", "string", danh_muc=_ncc),
        TruongDuyet("loai_mua", "Loại mua", "string", lua_chon=_LOAI_MUA),
        TruongDuyet("nhom_hang", "Nhóm vật tư", "string", lua_chon=_NHOM),
        TruongDuyet("vuot_han_muc_no", "Vượt hạn mức nợ nhà cung cấp", "boolean"),
    )
    cot_dong = (
        CotDong("ten", "Mặt hàng", "text"),
        CotDong("so_luong", "Số lượng", "number"),
        CotDong("don_vi", "Đơn vị", "text"),
        CotDong("don_gia", "Đơn giá", "money", tien=True),
        CotDong("thanh_tien", "Thành tiền", "money", tien=True),
    )

    # --- đọc ------------------------------------------------------------------------------------

    def khoa_dong(self, db, ban_ghi_id):
        return repo.doc(db, PurchaseRequest, [ban_ghi_id], khoa=True).get(ban_ghi_id)

    def khoa_nhieu(self, db, ids):
        return repo.doc(db, PurchaseRequest, ids, khoa=True)

    def mau_thu(self, db, limit):
        return [{"id": str(i), "number": so, "createdAt": luc.isoformat() if luc else None, "createdByName": ten or ""}
                for i, so, luc, ten in repo.moi_nhat(db, PurchaseRequest, PurchaseRequest.code, PurchaseRequest.created_by_user_id, limit)]

    def cho_san(self, db):
        return repo_dung.chua_co_luot_chay(db, PurchaseRequest, self.khoa, PR_PENDING)

    def doc_dong(self, db, ban_ghi_id):
        return db.get(PurchaseRequest, ban_ghi_id)

    def doc_dong_nhieu(self, db, ids):
        return repo_lo.doc(db, PurchaseRequest, ids)

    def doc(self, db, obj) -> BanGhiDuyet:
        from ...purchase_service import purchase_money

        tong = Decimal(int(purchase_money(obj)["total"]))
        nap = nap_mua_cho(db, [d.department_request_line_id for d in obj.lines])
        ncc = db.get(Supplier, obj.supplier_id) if obj.supplier_id else None
        nguoi = db.get(User, obj.created_by_user_id) if obj.created_by_user_id else None
        gia_tri = {
            "tong": tong, "coc": int(obj.deposit_expected or 0),
            "ncc": str(obj.supplier_id) if obj.supplier_id else None,
            "loai_mua": _mot({m.get("loai_mua") for m in nap.values()}),
            "nhom_hang": _mot({d.hang_loai for d in obj.lines}),
            "vuot_han_muc_no": _vuot_han_muc(db, ncc),
        }
        return BanGhiDuyet(
            gia_tri=gia_tri, so=obj.code, nguoi_lap_id=obj.created_by_user_id or 0,
            dung_ten_id=obj.created_by_user_id, phong_id=nguoi.department_id if nguoi else None,
            doi_tac=ncc.name if ncc else None, so_tien=tong)

    def doc_nhieu(self, db, ids):
        ds = repo.don_mua_kem_dong(db, ids)
        ncc = repo.ten_nha_cung_cap(db, {r.supplier_id for r in ds if r.supplier_id})
        phong = repo.phong_cua_nguoi(db, {r.created_by_user_id for r in ds if r.created_by_user_id})
        ra = {}
        for r in ds:
            tong = Decimal(sum(_tien_dong(d) for d in r.lines))
            ra[r.id] = BanGhiDuyet(
                gia_tri={"tong": tong}, so=r.code, nguoi_lap_id=r.created_by_user_id or 0,
                dung_ten_id=r.created_by_user_id, phong_id=phong.get(r.created_by_user_id),
                doi_tac=ncc.get(r.supplier_id), so_tien=tong)
        return ra

    def doc_xet(self, db, objs):
        return {i: self.doc(db, r) for i, r in objs.items()}

    def dong(self, db, obj):
        # Tóm tắt nhiều đơn trong một lượt đọc chỉ tra danh mục đơn vị một lần.
        ten_dv = nho_trong_luot_doc(db, ("ten_don_vi",), lambda: DonViDoRepository(db).ten_theo_ma())
        return [{"id": str(d.id), "ten": d.item_name, "so_luong": float(d.quantity),
                 "don_vi": nhan_don_vi(ten_dv, d.unit),
                 "don_gia": int(d.expected_unit_price or 0), "thanh_tien": _tien_dong(d)} for d in obj.lines]

    def tom_tat(self, db, obj, user):
        bg, dong = self.doc(db, obj), self.dong(db, obj)
        su_that = []
        if bg.gia_tri["coc"]:
            su_that.append({"label": "Cọc dự kiến", "value": f"{bg.gia_tri['coc']:,}đ".replace(",", ".")})
        if obj.needed_date:
            su_that.append({"label": "Ngày cần", "value": obj.needed_date.strftime("%d/%m/%Y")})
        if bg.gia_tri["vuot_han_muc_no"]:
            su_that.append({"label": "Công nợ", "value": "Đang vượt hạn mức", "tone": "danger"})
        return {
            "title": self.ten, "number": bg.so, "party": bg.doi_tac, "amount": int(bg.so_tien or 0),
            "columns": [{"key": c.ten, "label": c.nhan, "kind": c.kieu} for c in self.cot_dong],
            "rows": dong[:SO_DONG_TOM_TAT], "moreRows": max(0, len(dong) - SO_DONG_TOM_TAT),
            "facts": su_that, "open": {"nav": "mua-hang", "params": {"focusRequestCode": obj.code, "openDonMuaId": obj.id}},
        }

    def trang_thai(self):
        return {
            "cho_duyet": "pending_approval",
            "states": [{"key": "draft", "label": "Nháp", "tone": "neutral"},
                       {"key": "pending_approval", "label": "Chờ duyệt", "tone": "warning"},
                       {"key": "approved", "label": "Đã duyệt", "tone": "success"},
                       {"key": "rejected", "label": "Bị trả lại", "tone": "danger"}],
            "moves": [{"from": "draft", "to": "pending_approval", "label": "Gửi duyệt"},
                      {"from": "pending_approval", "to": "approved", "label": "Duyệt"},
                      {"from": "pending_approval", "to": "rejected", "label": "Từ chối"},
                      {"from": "rejected", "to": "pending_approval", "label": "Gửi lại"}],
        }

    # --- quyền ----------------------------------------------------------------------------------

    def xem_duoc_nhieu(self, db, user, ids):
        from ...purchase_service import PURCHASE_REQUEST_READER_MODULES

        quyen = AuthorizationService(RoleRepository(db))
        if not any(quyen.can(user, m, "read") for m in PURCHASE_REQUEST_READER_MODULES):
            return set()
        nguoi = _dich_vu(db)._creator_ids_theo_scope(user)
        return repo.don_mua_cua_nguoi_lap(db, ids, nguoi)

    def xem_duoc(self, db, user, obj):
        return obj.id in self.xem_duoc_nhieu(db, user, [obj.id])

    def lap_duoc(self, db, user):
        return AuthorizationService(RoleRepository(db)).can(user, "thu_mua", "create")

    # --- việc -----------------------------------------------------------------------------------

    def kiem(self, db, obj, *, luc_duyet, nhap):
        if luc_duyet:
            if obj.status != PR_PENDING:
                raise LoiDuyet("NOT_ALLOWED", "Đơn mua không còn chờ duyệt.", 409)
            return
        # Chờ duyệt mà không có lượt nào chạy (bộ máy đã chặn gửi đè) là đơn kẹt: gửi lại được.
        if obj.status not in (PR_DRAFT, PR_REJECTED, PR_PENDING):
            raise LoiDuyet("NOT_ALLOWED", "Chỉ phiếu nháp hoặc bị từ chối mới được gửi duyệt.", 409)

    def khi_gui(self, db, obj, *, nguoi):
        obj._nguoi_gui = nguoi
        from ..may import phai_qua_duyet

        if phai_qua_duyet(db, self.khoa, obj):  # không qua ai thì gửi là chốt, không có lúc "chờ duyệt"
            _dich_vu(db).ghi_gui_duyet(obj, actor=nguoi)

    def khi_duyet(self, db, obj, *, nguoi, y_kien, nhap):
        _dich_vu(db).ghi_duyet(obj, actor=nguoi, nguoi_gui=getattr(obj, "_nguoi_gui", None))
        self._bao_ket_qua(db, obj, nguoi, "approved")

    def khi_tu_choi(self, db, obj, *, nguoi, y_kien, nhap):
        _dich_vu(db).ghi_tra_lai(obj, actor=nguoi, ly_do=y_kien)
        self._bao_ket_qua(db, obj, nguoi, "rejected")

    #: Đơn mua không có trạng thái "bị từ chối hẳn": trả về cũng là để sửa rồi gửi lại.
    khi_tra_ve = khi_tu_choi

    def khi_rut(self, db, obj, *, nguoi):
        _dich_vu(db).ghi_rut_ve_nhap(obj, actor=nguoi)
        self._man_doi(db, {"type": "purchase_changed", "code": obj.code})

    def _man_doi(self, db, su_kien: dict, nguoi: list[int] | None = None):
        def day():
            xoa_cache_can_doi()
            hub.gui(su_kien, quyen=hop(MAN_MUA_KE_TOAN, MAN_KHVT, MAN_THEO_LENH), nguoi=nguoi)

        sau_commit(db, day)

    def _bao_ket_qua(self, db, obj, nguoi, quyet: str):
        """Người lập nhận đích danh kết quả. Gửi là chốt thì không có gì để báo."""
        if nguoi is None:
            self._man_doi(db, {"type": "purchase_changed", "code": obj.code})
            return
        co_luot = bool(DuyetRepository(db).luot_moi_nhat(self.khoa, [obj.id]))
        nhan = obj.created_by_user_id
        self._man_doi(db, {"type": "purchase_decision", "code": obj.code, "actor_user_id": nguoi.id,
                           "recipient_user_id": nhan, "decision": quyet}, [nhan] if nhan else None)
        if nhan and not co_luot:  # có lượt thì bộ máy đã ghi tin kết quả
            bao(db, kenh=CHANNEL_THU_MUA, loai="purchase_decision", actor_id=nguoi.id, nguoi_nhan=nhan,
                ma=obj.code, commit=False)


dang_ky(DonMuaHang())
