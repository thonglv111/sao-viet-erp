"""Phiếu tăng ca."""
from __future__ import annotations

from datetime import date

from ....models.overtime import OvertimeRequest
from ....repositories.attendance_repo import AttendanceRepository
from ....repositories.audit_repo import AuditLogRepository
from ....repositories.calendar_repo import CalendarRepository
from ....repositories.employee_repo import EmployeeRepository
from ....repositories.leave_repo import LeaveRepository
from ....repositories.overtime_repo import OvertimeRepository
from ...calendar_service import CalendarService
from .. import dang_ky
from ..dang_ky import LoiDuyet, TruongDuyet
from ._don_nhan_su import LoaiDonGoc, gio_phut, moc_gio

LOAI_NGAY = (("thuong", "Ngày thường"), ("chu_nhat", "Chủ nhật"), ("le", "Ngày lễ"))


def loai_ngay(db, ngay: date, le: dict | None = None) -> str:
    """`le`: nhớ tạm ngày lễ theo tháng khi đọc cả lô."""
    le = {} if le is None else le
    khoa = (ngay.year, ngay.month)
    if khoa not in le:
        lich = CalendarService(CalendarRepository(db), AuditLogRepository(db),
                               attendance=AttendanceRepository(db))
        le[khoa] = {s.day for s in lich.paid_holidays_in_month(*khoa)}
    if ngay in le[khoa]:
        return "le"
    return "chu_nhat" if ngay.weekday() == 6 else "thuong"


class TangCa(LoaiDonGoc):
    khoa = "tang_ca"
    ten = "Tăng ca"
    model = OvertimeRequest
    module = "tang_ca"
    tien_to = "TC"
    man = "tang-ca"
    su_kien = "ot_pending_changed"
    nhat_ky = "overtime"
    dich = "overtime_request"
    quyen_ho = "approve"
    truong = (
        TruongDuyet("so_gio", "Số giờ", "decimal"),
        TruongDuyet("loai_ngay", "Loại ngày", "string", lua_chon=LOAI_NGAY),
    )

    def gia_tri_cua(self, db, objs, nguoi):
        le: dict = {}
        return {o.id: {"so_gio": round((o.to_minute - o.from_minute) / 60, 2),
                       "loai_ngay": loai_ngay(db, o.work_date, le)} for o in objs}

    def suy_ra(self, db, gia_tri):
        try:
            ngay = date.fromisoformat(str(gia_tri.get("ngay_cong") or ""))
        except ValueError:
            return {}
        return {"loai_ngay": loai_ngay(db, ngay)}

    def cac_dong_tom_tat(self, db, obj):
        return [("Ngày công", f"{obj.work_date:%d/%m/%Y}"),
                ("Giờ", f"{moc_gio(obj.from_minute)} đến {moc_gio(obj.to_minute)}"),
                ("Số giờ", gio_phut(obj.to_minute - obj.from_minute)),
                ("Loại ngày", dict(LOAI_NGAY)[loai_ngay(db, obj.work_date)]),
                ("Lý do", obj.reason or "")]

    def nap_truoc(self, db, objs):
        super().nap_truoc(db, objs)
        if objs:
            LeaveRepository(db).nap_don_da_duyet(sorted({o.employee_id for o in objs}),
                                                 tu=min(o.work_date for o in objs))

    def kiem(self, db, obj, *, luc_duyet, nhap):
        if not luc_duyet:
            return
        from ...overtime_service import OvertimeError, OvertimeService

        employees = EmployeeRepository(db)
        svc = OvertimeService(OvertimeRepository(db), employees, AuditLogRepository(db),
                              attendance=AttendanceRepository(db), leaves=LeaveRepository(db))
        try:
            nv = employees.get_by_id(obj.employee_id)
            if nv is not None:
                svc._chan_ngoai_bien_che(nv, obj.work_date)
                svc._chan_ngay_nghi(nv, obj.work_date)
            svc._chan_neu_ky_cong_da_chot(obj.work_date, "duyệt phiếu tăng ca")
        except OvertimeError as e:
            raise LoiDuyet("KHONG_DUYET_DUOC", str(e)) from None


LOAI = dang_ky.dang_ky(TangCa())
