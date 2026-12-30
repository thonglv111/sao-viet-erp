"""Máy chấm công mới chờ duyệt. Duyệt thì máy đang dùng của người đó bị thu hồi."""
from __future__ import annotations

from datetime import datetime, timezone

from .... import phan_he
from ....models.attendance import (
    DEV_CHO_DUYET, DEV_DANG_DUNG, DEV_HUY, DEV_THU_HOI, DEV_TU_CHOI, LOAI_WEB, AttendanceDevice,
)
from ....realtime import hub
from ....repositories import don_nhan_su_repo as repo
from ....repositories.attendance_repo import AttendanceRepository
from ....repositories.employee_repo import EmployeeRepository
from ...thong_bao_man import sau_commit
from .. import dang_ky
from ..dang_ky import LoiDuyet
from ._don_nhan_su import LoaiDonNhanSu, sach

TRANG_THAI_MAY = {
    "cho_duyet": DEV_CHO_DUYET,
    "states": [{"key": DEV_CHO_DUYET, "label": "Chờ duyệt", "tone": "warning"},
               {"key": DEV_DANG_DUNG, "label": "Đang dùng", "tone": "success"},
               {"key": DEV_TU_CHOI, "label": "Từ chối", "tone": "danger"},
               {"key": DEV_THU_HOI, "label": "Đã thu hồi", "tone": "neutral"},
               {"key": DEV_HUY, "label": "Đã hủy", "tone": "neutral"}],
    "moves": [{"from": DEV_CHO_DUYET, "to": DEV_DANG_DUNG, "label": "Duyệt"},
              {"from": DEV_CHO_DUYET, "to": DEV_TU_CHOI, "label": "Từ chối"},
              {"from": DEV_CHO_DUYET, "to": DEV_HUY, "label": "Hủy yêu cầu"}],
}


class MayMoi(LoaiDonNhanSu):
    khoa = "may_cham_cong"
    ten = "Máy chấm công"
    model = AttendanceDevice
    module = "cham_cong"
    quyen_xem = ("approve_devices",)
    tien_to = "MCC"
    man = "cham-cong"
    tham_so_mo = {"chamCongTab": "may"}
    su_kien = "device_pending_changed"
    ket_tu_choi = ("Máy bị từ chối", "máy mới bị từ chối, máy cũ vẫn dùng")

    def dang_bat(self):
        return not phan_he.tat(phan_he.CHAM_CONG)

    def nguoi_lap_cua(self, o):
        return None  # bảng máy không ghi người gửi: người lập là tài khoản của chính nhân viên

    def cho_san(self, db):
        return repo.cho_duyet_chua_co_luot(
            db, self.model, self.khoa, dang_cho=self.model.trang_thai == DEV_CHO_DUYET, cot_nguoi_lap=None)

    def gia_tri_cua(self, db, objs, nguoi):
        return {o.id: {} for o in objs}

    def cac_dong_tom_tat(self, db, obj):
        from zoneinfo import ZoneInfo
        luc = obj.requested_at
        if luc.tzinfo is None:
            luc = luc.replace(tzinfo=timezone.utc)
        dang = AttendanceRepository(db).devices_of_employee(obj.employee_id, DEV_DANG_DUNG)
        return [("Máy mới", obj.ten_may),
                ("Cách chấm", "Trình duyệt" if obj.loai == LOAI_WEB else "App"),
                ("Gửi lúc", f"{luc.astimezone(ZoneInfo('Asia/Ho_Chi_Minh')):%H:%M %d/%m/%Y}"),
                ("Máy đang dùng", dang[-1].ten_may if dang else "Chưa có")]

    def tom_tat(self, db, obj, user):
        from ...attendance_service import dich_vu_tren_phien
        ra = super().tom_tat(db, obj, user)
        if trung := dich_vu_tren_phien(db).may.trung_voi_cho(user, obj):
            ra["facts"].insert(0, {"label": "Lưu ý",
                                   "value": f"Có thể cùng một điện thoại với máy chấm công của {trung}."})
        return ra

    def kiem(self, db, obj, *, luc_duyet, nhap):
        if luc_duyet and obj.trang_thai != DEV_CHO_DUYET:
            raise LoiDuyet("KHONG_DUYET_DUOC", "Yêu cầu đã được xử lý.")

    # --- kết quả duyệt ---------------------------------------------------------------------------

    def _bao(self, db, obj, decision: str, note: str | None = None) -> None:
        nv = EmployeeRepository(db).get_by_id(obj.employee_id)
        uid = nv.user_id if nv else None
        if uid is not None:
            sau_commit(db, lambda: hub.publish(uid, {"type": "device_decision", "decision": decision,
                                                     "note": note}))
        self.bao_doi(db)

    def _ma_nv(self, db, obj) -> str:
        nv = EmployeeRepository(db).get_by_id(obj.employee_id)
        return nv.code if nv else ""

    def khi_duyet(self, db, obj, *, nguoi, y_kien, nhap):
        luc = datetime.now(timezone.utc)
        cu = []
        for c in AttendanceRepository(db).devices_of_employee(obj.employee_id, DEV_DANG_DUNG):
            c.trang_thai, c.revoked_by, c.revoked_at = DEV_THU_HOI, nguoi.id if nguoi else None, luc
            c.decision_note = "Đổi sang máy mới"
            cu.append(c.ten_may)
        obj.trang_thai, obj.decided_by, obj.decided_at = DEV_DANG_DUNG, nguoi.id if nguoi else None, luc
        obj.decision_note = None
        db.flush()
        self.ghi_nhat_ky(db, nguoi, "approve_attendance_device", f"attendance_device:{obj.id}",
                         f"{self._ma_nv(db, obj)} {obj.ten_may}" + (f" (thu hồi {cu[0]})" if cu else ""))
        self._bao(db, obj, "approved")

    def khi_tu_choi(self, db, obj, *, nguoi, y_kien, nhap):
        ghi_chu = (sach(y_kien) or "")[:500]
        obj.trang_thai, obj.decided_by = DEV_TU_CHOI, nguoi.id if nguoi else None
        obj.decided_at, obj.decision_note = datetime.now(timezone.utc), ghi_chu or None
        db.flush()
        self.ghi_nhat_ky(db, nguoi, "reject_attendance_device", f"attendance_device:{obj.id}",
                         f"{self._ma_nv(db, obj)} {obj.ten_may} · {ghi_chu}")
        self._bao(db, obj, "rejected", ghi_chu or None)

    def khi_rut(self, db, obj, *, nguoi):
        obj.trang_thai = DEV_HUY
        db.flush()
        self.ghi_nhat_ky(db, nguoi, "cancel_attendance_device", f"attendance_device:{obj.id}",
                         f"{self._ma_nv(db, obj)} {obj.ten_may}")
        self.bao_doi(db)

    def trang_thai(self):
        return TRANG_THAI_MAY


LOAI = dang_ky.dang_ky(MayMoi())
