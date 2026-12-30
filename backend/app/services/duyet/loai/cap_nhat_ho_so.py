"""Đề nghị cập nhật hồ sơ. Duyệt xong áp thay đổi, đồng bộ tài khoản, nhật ký và trạng thái trong một giao
dịch. Đề nghị có ô lương hay tài khoản ngân hàng mà người duyệt thiếu ô Sửa lương thì chặn, không lặng lẽ
bỏ phần đó (phân hệ lương tắt thì không đòi ô này). Người thiếu ô Xem lương chỉ thấy số che."""
from __future__ import annotations

from datetime import date, datetime, timezone

from ....phan_he import LUONG, tat
from ....models.profile_request import REQ_CANCELLED, ProfileUpdateRequest
from ....realtime import hub
from ....repositories import don_nhan_su_repo as repo
from ....repositories.audit_repo import AuditLogRepository
from ....repositories.duyet_repo import DuyetRepository
from ....repositories.employee_repo import EmployeeRepository
from ....repositories.nap_truoc import nho
from ....repositories.rbac_repo import DepartmentRepository, RoleRepository
from ....repositories.user_repo import UserRepository
from ...rbac_service import AuthorizationService
from ...thong_bao_man import sau_commit
from ..may import THANH_VIEN
from .. import dang_ky
from ..dang_ky import LoiDuyet, TruongDuyet
from ._don_nhan_su import TRANG_THAI_DON, LoaiDonNhanSu, sach

#: Cùng tên ô với màn Hồ sơ nhân sự.
NHAN = {"full_name": "Họ tên", "date_of_birth": "Ngày sinh", "national_id": "Số CCCD",
        "national_id_date": "Ngày cấp CCCD", "national_id_place": "Nơi cấp CCCD",
        "permanent_address": "Địa chỉ thường trú", "bank_account": "Số tài khoản", "bank_name": "Ngân hàng",
        "dependents_count": "Số người phụ thuộc"}
CHE = "••••"
O_NGAY = ("date_of_birth", "national_id_date")


def _ngay(v) -> str:
    """Đề nghị lưu ngày dạng chuỗi ISO, hồ sơ giữ kiểu ngày: cả hai vế ghi ngày/tháng/năm."""
    try:
        return f"{v if isinstance(v, date) else date.fromisoformat(str(v)[:10]):%d/%m/%Y}"
    except ValueError:
        return str(v)


CAU_THIEU_O = ("Đề nghị này đổi tài khoản nhận lương. Bạn chưa có ô Sửa lương ở Hồ sơ nhân sự, "
               "nhờ người có ô đó duyệt.")


class CapNhatHoSo(LoaiDonNhanSu):
    khoa = "cap_nhat_ho_so"
    ten = "Cập nhật hồ sơ"
    model = ProfileUpdateRequest
    module = "nhan_su"
    quyen_xem = ("read",)
    tien_to = "HS"
    man = "nhan-su"
    su_kien = "profile_request_changed"
    truong = (
        TruongDuyet("doi_so_tai_khoan", "Đổi số tài khoản", "boolean"),
        TruongDuyet("doi_nguoi_phu_thuoc", "Đổi số người phụ thuộc", "boolean"),
    )

    def nguoi_lap_cua(self, o):
        return None  # bảng không có cột người lập: chính người đứng tên gửi

    def cho_san(self, db):
        return repo.cho_duyet_chua_co_luot(db, self.model, self.khoa, cot_nguoi_lap=None)

    def gia_tri_cua(self, db, objs, nguoi):
        return {o.id: {"doi_so_tai_khoan": "bank_account" in (o.changes or {}),
                       "doi_nguoi_phu_thuoc": "dependents_count" in (o.changes or {})} for o in objs}

    def thay_so_moi(self, db, obj, user) -> bool:
        """Phân hệ lương tắt thì không ai có ô Xem lương: người ĐANG giữ việc duyệt của đúng đề nghị này được
        thấy số tài khoản MỚI để đối chiếu. Số đang có vẫn che."""
        if user is None or obj.status != "pending" or not tat(LUONG):
            return False
        return DuyetRepository(db).dang_giu_viec_cua(self.khoa, obj.id, user.id, THANH_VIEN)

    def _cac_dong(self, db, obj, *, che: bool, so_moi: bool = False) -> list[tuple[str, str]]:
        from ...employee_service import O_TAI_KHOAN, SENSITIVE_FIELDS

        nv = EmployeeRepository(db).get_by_id(obj.employee_id)

        def chu(o: str, v, *, moi: bool = False) -> str:
            if v in (None, ""):
                return "Trống"
            if che and o in SENSITIVE_FIELDS and not (moi and so_moi and o in O_TAI_KHOAN):
                return CHE
            return _ngay(v) if o in O_NGAY else str(v)

        # Đã quyết thì chỉ ghi giá trị đề nghị: duyệt xong hồ sơ đã mang giá trị mới, đọc "cũ" ra hai vế trùng nhau.
        cho = obj.status == "pending"
        ra = [(NHAN.get(o, o), f"{chu(o, getattr(nv, o, None))} thành {chu(o, v, moi=True)}" if cho else chu(o, v))
              for o, v in (obj.changes or {}).items()]
        return [*ra, ("Lý do", obj.reason or "")]

    def cac_dong_tom_tat(self, db, obj):
        return self._cac_dong(db, obj, che=True)

    def tom_tat(self, db, obj, user):
        xem = user is not None and AuthorizationService(RoleRepository(db)).can(user, "nhan_su", "view_salary")
        bg = self.doc(db, obj)
        so_moi = not xem and self.thay_so_moi(db, obj, user)
        dong = self._cac_dong(db, obj, che=not xem, so_moi=so_moi)
        facts = [{"label": a, "value": b} for a, b in dong if b]
        # Dòng cuối là lý do người gửi gõ, không tính. Ô cũ trống mà thấy số mới thì không có gì bị che.
        if any(CHE in b for _, b in dong[:-1]):
            # Bản tắt lương không có ô Xem lương để mà xin.
            ly_do = ("Số tài khoản đang có được che." if tat(LUONG)
                     else "Bạn chưa có ô Xem lương ở Hồ sơ nhân sự.")
            facts.append({"label": "Số đang che", "value": ly_do})
        nv = EmployeeRepository(db).get_by_id(obj.employee_id)
        cua_minh = user is not None and nv is not None and nv.user_id == user.id
        return {"title": self.ten, "number": bg.so, "party": bg.doi_tac, "amount": None,
                "columns": [], "rows": [], "moreRows": 0,
                "facts": facts,
                # Người đứng tên không có màn Nhân sự: đưa về Hồ sơ của tôi.
                "open": {"nav": "ho-so-cua-toi" if cua_minh else self.man, "params": {"openDonId": obj.id}}}

    @staticmethod
    def _thieu_o_sua_luong(db, obj, nguoi) -> bool:
        from ...employee_service import SENSITIVE_FIELDS

        # Phân hệ lương tắt thì không cấp được ô này: ai duyệt do Quy trình duyệt quyết.
        if tat(LUONG):
            return False
        return (bool(set(obj.changes or {}) & set(SENSITIVE_FIELDS))
                and not nho(db, ("sua_luong", nguoi.id),
                            lambda: AuthorizationService(RoleRepository(db)).can(nguoi, "nhan_su", "edit_salary")))

    def canh_bao_duyet(self, db, obj, user):
        return CAU_THIEU_O if self._thieu_o_sua_luong(db, obj, user) else None

    # --- kết quả --------------------------------------------------------------------------------

    def _ghi(self, db, obj, trang_thai, nguoi, y_kien) -> None:
        obj.status = trang_thai
        obj.decided_by = nguoi.id if nguoi else None
        obj.decided_at = datetime.now(timezone.utc)
        obj.decision_note = sach(y_kien)
        db.flush()
        nv = EmployeeRepository(db).get_by_id(obj.employee_id)
        uid = nv.user_id if nv else None
        if uid is not None and trang_thai != REQ_CANCELLED:
            sau_commit(db, lambda: hub.publish(uid, {"type": "profile_request_decision",
                                                     "decision": trang_thai}))
        self.bao_doi(db)

    def khi_duyet(self, db, obj, *, nguoi, y_kien, nhap):
        from ...employee_service import EmployeeError, EmployeeService

        if nguoi is not None and self._thieu_o_sua_luong(db, obj, nguoi):
            raise LoiDuyet("THIEU_O_QUYEN", CAU_THIEU_O, 403)
        svc = EmployeeService(EmployeeRepository(db), AuditLogRepository(db), UserRepository(db),
                              DepartmentRepository(db))
        try:
            svc.ap_de_nghi(obj, actor=nguoi)
        except EmployeeError as e:
            raise LoiDuyet("KHONG_DUYET_DUOC", str(e)) from None
        self._ghi(db, obj, "approved", nguoi, y_kien)

    def khi_tu_choi(self, db, obj, *, nguoi, y_kien, nhap):
        nv = EmployeeRepository(db).get_by_id(obj.employee_id)
        self.ghi_nhat_ky(db, nguoi, "reject_profile_request", f"employee:{obj.employee_id}",
                         f"{nv.code if nv else ''} từ chối yêu cầu #{obj.id}")
        self._ghi(db, obj, "rejected", nguoi, y_kien)

    def khi_rut(self, db, obj, *, nguoi):
        nv = EmployeeRepository(db).get_by_id(obj.employee_id)
        self.ghi_nhat_ky(db, nguoi, "cancel_profile_request", f"employee:{obj.employee_id}",
                         f"{nv.code if nv else ''} rút đề nghị #{obj.id}")
        self._ghi(db, obj, REQ_CANCELLED, nguoi, None)

    def trang_thai(self):
        return TRANG_THAI_DON


LOAI = dang_ky.dang_ky(CapNhatHoSo())
