"""Đơn nghỉ phép."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ....models.leave import LeaveRequest
from ....repositories.attendance_repo import AttendanceRepository
from ....repositories.audit_repo import AuditLogRepository
from ....repositories.employee_repo import EmployeeRepository
from ....repositories.leave_repo import LeaveRepository
from .. import dang_ky
from ..dang_ky import LoiDuyet, TruongDuyet
from ._don_nhan_su import LoaiDonGoc


def _loai_phep(db, tim=None, ids=None):
    chon = {int(i) for i in ids} if ids else None
    return [(str(t.id), t.name) for t in LeaveRepository(db).list_types()
            if (chon is None or t.id in chon) and (not tim or tim.lower() in t.name.lower())]


class NghiPhep(LoaiDonGoc):
    khoa = "nghi_phep"
    ten = "Nghỉ phép"
    model = LeaveRequest
    module = "nghi_phep"
    tien_to = "NP"
    man = "nghi-phep"
    su_kien = "leave_pending_changed"
    nhat_ky = "leave"
    dich = "leave_request"
    truong = (
        TruongDuyet("so_ngay", "Số ngày", "integer"),
        TruongDuyet("loai_phep", "Loại nghỉ", "string", danh_muc=_loai_phep),
        TruongDuyet("co_luong", "Nghỉ có lương", "boolean"),
    )

    def gia_tri_cua(self, db, objs, nguoi):
        loai = {t.id: t for t in LeaveRepository(db).list_types()}
        return {o.id: {"so_ngay": o.days, "loai_phep": str(o.leave_type_id),
                       "co_luong": bool(loai[o.leave_type_id].is_paid) if o.leave_type_id in loai else False}
                for o in objs}

    def cac_dong_tom_tat(self, db, obj):
        loai = LeaveRepository(db).get_type(obj.leave_type_id)
        return [("Loại nghỉ", loai.name if loai else ""),
                ("Từ ngày", f"{obj.start_date:%d/%m/%Y}"),
                ("Đến ngày", f"{obj.end_date:%d/%m/%Y}"),
                ("Số ngày", str(obj.days)),
                ("Lý do", obj.reason or "")]

    def nap_truoc(self, db, objs):
        super().nap_truoc(db, objs)
        if not objs:
            return
        ma = sorted({o.employee_id for o in objs})
        dau, cuoi = min(o.start_date for o in objs), max(o.end_date for o in objs)
        # Rộng hơn một ngày mỗi đầu: khoảng hỏi thật tính theo giờ Việt Nam.
        AttendanceRepository(db).nap_nguoi_khong_cham(
            ma, datetime(dau.year, dau.month, dau.day, tzinfo=timezone.utc) - timedelta(days=1),
            datetime(cuoi.year, cuoi.month, cuoi.day, tzinfo=timezone.utc) + timedelta(days=2))

    def kiem(self, db, obj, *, luc_duyet, nhap):
        """Lúc gửi thì service đơn đã soát; ở đây là chốt lúc DUYỆT (số liệu có thể đã đổi)."""
        if not luc_duyet:
            return
        from ...leave_service import LeaveError, LeaveService

        employees = EmployeeRepository(db)
        svc = LeaveService(LeaveRepository(db), employees, AuditLogRepository(db),
                           attendance=AttendanceRepository(db))
        try:
            nv = employees.get_by_id(obj.employee_id)
            if nv is not None:
                svc._chan_ngoai_bien_che(nv, obj.start_date, obj.end_date)
                svc._chan_da_cham_cong(nv, obj)
            svc._chan_neu_ky_cong_da_chot(obj, "duyệt đơn nghỉ")
        except LeaveError as e:
            raise LoiDuyet("KHONG_DUYET_DUOC", str(e)) from None


LOAI = dang_ky.dang_ky(NghiPhep())
