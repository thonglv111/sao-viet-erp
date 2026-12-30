"""Phần chung của năm loại đơn nhân sự, và cửa các service đơn gọi vào bộ máy duyệt.

Trạng thái duyệt của đơn CHỈ đổi trong `khi_*` của năm loại này. Không hàm nào ở đây commit: người gọi
(service đơn hay router `/api/duyet`) chốt một lần cho cả đơn lẫn việc duyệt.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from .... import phan_he as cong_tac
from ....models.role import SCOPE_ALL
from ....doi_tuong_nhan import MAN_NHAN_SU
from ....realtime import hub
from ....repositories import don_nhan_su_repo as repo
from ....repositories.audit_repo import AuditLogRepository
from ....repositories.duyet_repo import DuyetRepository
from ....repositories.employee_repo import EmployeeRepository
from ....repositories.rbac_repo import RoleRepository
from ...rbac_service import AuthorizationService
from ...thong_bao_man import sau_commit
from .. import dang_ky, may
from ..chung import xem_duoc
from ..dang_ky import BanGhiDuyet, LoaiDuyet, LoiDuyet

TRANG_THAI_DON = {
    "cho_duyet": "pending",
    "states": [{"key": "pending", "label": "Chờ duyệt", "tone": "warning"},
               {"key": "approved", "label": "Đã duyệt", "tone": "success"},
               {"key": "rejected", "label": "Từ chối", "tone": "danger"},
               {"key": "cancelled", "label": "Đã hủy", "tone": "neutral"}],
    "moves": [{"from": "pending", "to": "approved", "label": "Duyệt"},
              {"from": "pending", "to": "rejected", "label": "Từ chối"},
              {"from": "pending", "to": "cancelled", "label": "Hủy đơn"}],
}
TRANG_THAI_HUY = {
    "cho_duyet": "cho",
    "states": [{"key": "cho", "label": "Chờ duyệt", "tone": "warning"},
               {"key": "dong_y", "label": "Đã đồng ý hủy", "tone": "success"},
               {"key": "giu_nguyen", "label": "Giữ nguyên đơn", "tone": "danger"},
               {"key": "rut_lai", "label": "Đã rút lại", "tone": "neutral"}],
    "moves": [{"from": "cho", "to": "dong_y", "label": "Đồng ý hủy"},
              {"from": "cho", "to": "giu_nguyen", "label": "Giữ nguyên đơn"},
              {"from": "cho", "to": "rut_lai", "label": "Rút lại"}],
}


def sach(v: str | None) -> str | None:
    return (v or "").strip() or None


def gio_phut(phut: int) -> str:
    g, p = divmod(int(phut), 60)
    return f"{g}h{p:02d}" if p else f"{g}h"


def moc_gio(phut: int) -> str:
    ngay, con = divmod(int(phut), 1440)
    return f"{con // 60:02d}:{con % 60:02d}" + (" (hôm sau)" if ngay else "")


class LoaiDonNhanSu(LoaiDuyet):
    phan_he = "nhan_su"
    bao_dung_ten = True
    ket_tu_choi = ("Đơn bị từ chối", "đơn bị từ chối")
    sua_gui_lai = False
    model = None
    #: Chỉ loại xin hủy: giá trị cột `yeu_cau_huy.loai`.
    loai_yc: str | None = None
    #: Ô quyền cho phép xem đơn của người khác (trong phạm vi của vai).
    module = ""
    quyen_xem: tuple[str, ...] = ("read",)
    tien_to = ""
    man = ""
    #: Tham số điều hướng ngoài `openDonId` (màn có nhiều tab thì chỉ tab chứa đơn).
    tham_so_mo: dict = {}
    su_kien = ""

    def dang_bat(self):
        return not cong_tac.module_bi_tat(self.module)

    # --- đọc, khóa ------------------------------------------------------------------------------

    def khoa_dong(self, db, ban_ghi_id):
        return repo.doc(db, self.model, [ban_ghi_id], khoa=True, loai=self.loai_yc).get(ban_ghi_id)

    def khoa_nhieu(self, db, ids):
        return repo.doc(db, self.model, ids, khoa=True, loai=self.loai_yc)

    def doc_dong(self, db, ban_ghi_id):
        return repo.doc(db, self.model, [ban_ghi_id], loai=self.loai_yc).get(ban_ghi_id)

    def doc_dong_nhieu(self, db, ids):
        return repo.doc(db, self.model, ids, loai=self.loai_yc)

    def nap_truoc(self, db, objs):
        EmployeeRepository(db).nap_san(sorted({o.employee_id for o in objs}))

    def gia_tri_cua(self, db, objs: list, nguoi: dict) -> dict[int, dict]:
        """`{id đơn: {trường điều kiện: giá trị}}` cho cả lô."""
        raise NotImplementedError

    def nguoi_lap_cua(self, o) -> int | None:
        return o.created_by

    def _doc(self, db, objs: list) -> dict[int, BanGhiDuyet]:
        nguoi = EmployeeRepository(db).map_by_ids({o.employee_id for o in objs})
        gia_tri = self.gia_tri_cua(db, objs, nguoi)
        ra = {}
        for o in objs:
            nv = nguoi.get(o.employee_id)
            ra[o.id] = BanGhiDuyet(
                gia_tri=gia_tri[o.id], so=f"{self.tien_to}{o.id}",
                nguoi_lap_id=self.nguoi_lap_cua(o) or (nv.user_id if nv else None) or 0,
                # Người đứng tên không có tài khoản: mã ÂM để bộ máy không lấy người GỬI làm người
                # đứng tên (tổ trưởng lập hộ sẽ bị coi là tự duyệt đơn của mình).
                dung_ten_id=(nv.user_id if nv and nv.user_id else -o.employee_id),
                phong_id=nv.department_id if nv else None,
                doi_tac=nv.full_name if nv else None, so_tien=None)
        return ra

    def doc(self, db, obj):
        return self._doc(db, [obj])[obj.id]

    def doc_nhieu(self, db, ids):
        return self._doc(db, list(repo.doc(db, self.model, ids, loai=self.loai_yc).values()))

    def cho_san(self, db):
        return repo.cho_duyet_chua_co_luot(db, self.model, self.khoa, loai=self.loai_yc)

    # --- quyền xem ------------------------------------------------------------------------------

    def xem_duoc_nhieu(self, db, user, ids):
        objs = repo.doc(db, self.model, ids, loai=self.loai_yc)
        employees = EmployeeRepository(db)
        minh = employees.get_by_user_id(user.id)
        ra = {i for i, o in objs.items()
              if self.nguoi_lap_cua(o) == user.id or (minh is not None and o.employee_id == minh.id)}
        authz = AuthorizationService(RoleRepository(db))
        if any(authz.can(user, self.module, q) for q in self.quyen_xem):
            scope = authz.scope_for(user, self.module) or "own"
            thay = employees.ids_accessible({o.employee_id for o in objs.values()}, scope=scope, actor=user)
            ra |= {i for i, o in objs.items() if o.employee_id in thay}
        return ra

    def xem_duoc(self, db, user, obj):
        return obj.id in self.xem_duoc_nhieu(db, user, [obj.id])

    def lap_duoc(self, db, user):
        return EmployeeRepository(db).get_by_user_id(user.id) is not None

    #: Quyền khai hộ người khác. Trống: loại này không khai hộ.
    quyen_ho = ""

    def suy_ra(self, db, gia_tri) -> dict:
        """Ô điều kiện máy chủ tự tính từ thứ người dùng đang gõ (ngày công...), đúng như lúc gửi."""
        return {}

    def ban_ghi_ho(self, db, user, employee_id: int, gia_tri) -> BanGhiDuyet | None:
        """Phiếu khai hộ chưa lưu: người đứng tên, phòng là của người được khai. Không có quyền thì None."""
        authz = AuthorizationService(RoleRepository(db))
        employees = EmployeeRepository(db)
        nv = employees.get_by_id(employee_id)
        if (nv is None or not self.quyen_ho or not authz.can(user, self.module, self.quyen_ho)
                or not employees.can_access(employee=nv, scope=authz.scope_for(user, self.module) or "own",
                                            actor=user)):
            return None
        return BanGhiDuyet(gia_tri=dict(gia_tri), so=None, nguoi_lap_id=user.id,
                           dung_ten_id=nv.user_id or -nv.id, phong_id=nv.department_id,
                           doi_tac=nv.full_name, so_tien=None)

    # --- tóm tắt, mẫu ----------------------------------------------------------------------------

    def cac_dong_tom_tat(self, db, obj) -> list[tuple[str, str]]:
        raise NotImplementedError

    def ma_don(self, obj) -> int:
        """Đơn mở ra khi bấm "Mở chứng từ"."""
        return obj.id

    def tom_tat(self, db, obj, user):
        bg = self.doc(db, obj)
        return {"title": self.ten_cua(bg.so), "number": bg.so, "party": bg.doi_tac, "amount": None,
                "columns": [], "rows": [], "moreRows": 0,
                "facts": [{"label": a, "value": b} for a, b in self.cac_dong_tom_tat(db, obj) if b],
                "open": {"nav": self.man, "params": {**self.tham_so_mo, "openDonId": self.ma_don(obj)}}}

    def mau_thu(self, db, limit):
        objs = repo.moi_nhat(db, self.model, limit, loai=self.loai_yc)
        ban_ghi = self._doc(db, objs)
        return [{"id": str(o.id), "number": ban_ghi[o.id].so, "createdAt": o.created_at.isoformat(),
                 "createdByName": ban_ghi[o.id].doi_tac or "", "values": ban_ghi[o.id].gia_tri} for o in objs]

    # --- ghi ------------------------------------------------------------------------------------

    def ghi_nhat_ky(self, db, nguoi, action: str, target: str, detail: str) -> None:
        AuditLogRepository(db).create(actor_user_id=nguoi.id if nguoi else None, action=action,
                                      target=target, detail=detail, commit=False)
        sau_commit(db, AuditLogRepository.bao_co_dong_moi)

    def bao_doi(self, db) -> None:
        """Số chờ duyệt trên màn nhân sự nhảy ngay, kể cả khi quyết ở Hộp thư."""
        su_kien = self.su_kien
        sau_commit(db, lambda: hub.gui({"type": su_kien}, quyen=MAN_NHAN_SU))

    def khi_tra_ve(self, db, obj, *, nguoi, y_kien, nhap):
        # Đơn nhân sự không có bản nháp để trả về: trả về người lập nghĩa là từ chối.
        self.khi_tu_choi(db, obj, nguoi=nguoi, y_kien=y_kien, nhap=nhap)


class LoaiDonGoc(LoaiDonNhanSu):
    """Nghỉ phép, tăng ca, đi muộn: đơn mang `status` + `decided_*`."""

    #: Tên trong nhật ký (`leave_approved`...) và đích (`leave_request:1`).
    nhat_ky = ""
    dich = ""

    def _quyet(self, db, obj, status: str, nguoi, y_kien) -> None:
        obj.status = status
        obj.decided_by = nguoi.id if nguoi else None
        obj.decided_at = datetime.now(timezone.utc)
        obj.decision_note = sach(y_kien)
        db.flush()
        self.ghi_nhat_ky(db, nguoi, f"{self.nhat_ky}_{status}", f"{self.dich}:{obj.id}", f"→ {status}")
        self.bao_doi(db)

    def khi_duyet(self, db, obj, *, nguoi, y_kien, nhap):
        self._quyet(db, obj, "approved", nguoi, y_kien)

    def khi_tu_choi(self, db, obj, *, nguoi, y_kien, nhap):
        self._quyet(db, obj, "rejected", nguoi, y_kien)

    def khi_rut(self, db, obj, *, nguoi):
        obj.status = "cancelled"
        db.flush()
        self.ghi_nhat_ky(db, nguoi, f"{self.nhat_ky}_cancelled", f"{self.dich}:{obj.id}", "rút lại đơn")
        self.bao_doi(db)

    def trang_thai(self):
        return TRANG_THAI_DON


class LoaiXinHuy(LoaiDonNhanSu):
    """Xin hủy đơn đã duyệt: dòng `yeu_cau_huy`. Đơn gốc giữ nguyên hiệu lực tới khi được đồng ý."""

    nhat_ky = ""
    dich = ""
    ket_tu_choi = ("Giữ nguyên đơn", "đơn gốc được giữ nguyên")
    #: Model của đơn gốc.
    model_goc = None

    def don_goc(self, db, objs) -> dict:
        """`{id đơn gốc: đơn}` của cả lô, một câu."""
        return repo.doc(db, self.model_goc, [o.request_id for o in objs])

    def ma_don(self, obj):
        return obj.request_id

    def _quyet(self, db, yc, trang_thai: str, nguoi, y_kien) -> None:
        yc.trang_thai = trang_thai
        yc.decided_by = nguoi.id if nguoi else None
        yc.decided_at = datetime.now(timezone.utc)
        yc.ly_do_quyet = sach(y_kien)
        db.flush()
        self.bao_doi(db)

    def khi_tu_choi(self, db, obj, *, nguoi, y_kien, nhap):
        self._quyet(db, obj, "giu_nguyen", nguoi, y_kien)
        self.ghi_nhat_ky(db, nguoi, f"{self.nhat_ky}_cancel_request_rejected",
                         f"{self.dich}:{obj.request_id}", f"giữ nguyên — {sach(y_kien) or ''}")

    def khi_rut(self, db, obj, *, nguoi):
        obj.trang_thai, obj.decided_at = "rut_lai", datetime.now(timezone.utc)
        db.flush()
        self.ghi_nhat_ky(db, nguoi, f"{self.nhat_ky}_cancel_request_withdrawn",
                         f"{self.dich}:{obj.request_id}", "rút lại yêu cầu hủy")
        self.bao_doi(db)

    def trang_thai(self):
        return TRANG_THAI_HUY


# --- Đọc một đơn cho ngăn chi tiết -----------------------------------------------------------------

def duoc_xem(db: Session, user, khoa: str, ban_ghi_id: int) -> bool:
    """Người đứng tên, người lập, người từng giữ việc duyệt, hoặc vai xem được đơn trong phạm vi."""
    loai = dang_ky.lay(khoa)
    if loai.doc_dong(db, ban_ghi_id) is None:
        return False
    if ban_ghi_id in xem_duoc(db, user, loai, [ban_ghi_id]):
        return True
    # Người giữ việc duyệt yêu cầu hủy của đơn cũng phải mở được đơn gốc.
    huy = dang_ky.tim(f"huy_{khoa}")
    if huy is None:  # loại không có luồng hủy riêng: router trả 404
        return False
    ma = repo.ma_yeu_cau_huy(db, huy.loai_yc, ban_ghi_id)
    return bool(ma and DuyetRepository(db).lien_quan_trong(user.id, huy.khoa, ma))


def la_cua_toi(db: Session, user, don) -> bool:
    """Mình đứng tên hay mình lập đơn này: giao diện theo cờ này mà hiện nút của chủ đơn."""
    if don.created_by == user.id:
        return True
    minh = EmployeeRepository(db).get_by_user_id(user.id)
    return minh is not None and minh.id == don.employee_id


# --- Cửa của ba service đơn -------------------------------------------------------------------------

def gui(db: Session, khoa: str, ban_ghi_id: int, *, actor, lap_ho: bool = False) -> None:
    """Gửi duyệt. `lap_ho`: người lập có tên ở bước đầu thì bước đó coi như đã duyệt."""
    may.gui_duyet(db, khoa, ban_ghi_id, actor=actor, tu_qua_buoc_dau=lap_ho)


def dong(db: Session, khoa: str, ban_ghi_id: int, ly_do: str) -> None:
    may.dong_luot(db, khoa, ban_ghi_id, ly_do=ly_do)


def quyet(db: Session, khoa: str, ban_ghi_id: int, *, actor, duyet: bool, y_kien: str | None,
          con_cho: bool, employee_id: int, scope: str | None,
          het_cho: str = "Chỉ duyệt/từ chối được đơn đang chờ.", nhap: dict | None = None) -> None:
    """Nút Duyệt / Từ chối trên màn đơn. Người bấm phải đang giữ việc duyệt của đơn này."""
    viec = may.viec_cua(db, khoa, [ban_ghi_id], actor.id).get(ban_ghi_id)
    if viec is None:
        employees = EmployeeRepository(db)
        nv = employees.get_by_id(employee_id)
        trong_tam = nv is not None and employees.can_access(employee=nv, scope=scope or SCOPE_ALL, actor=actor)
        if not con_cho and trong_tam:
            raise LoiDuyet("TASK_NOT_PENDING", het_cho, 409)
        minh = employees.get_by_user_id(actor.id)
        if minh is not None and minh.id == employee_id:
            raise LoiDuyet("SELF_APPROVAL", "Không tự duyệt đơn của chính mình — nhờ cấp trên duyệt.", 403)
        raise LoiDuyet("NOT_ALLOWED", "Đơn này không chờ bạn duyệt.", 403)
    may.quyet(db, viec, actor=actor, duyet=duyet, y_kien=y_kien, nhap=nhap)
