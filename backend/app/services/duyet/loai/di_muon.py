"""Phiếu đi muộn / về sớm."""
from __future__ import annotations

from ....models.late_early import LateEarlyRequest
from ....repositories.attendance_repo import AttendanceRepository
from ....repositories.employee_repo import EmployeeRepository
from ...bien_che import ly_do_ngoai_bien_che
from ...ky_cong_guard import ly_do_ky_cong_da_chot
from .. import dang_ky
from ..dang_ky import LoiDuyet, TruongDuyet
from ._don_nhan_su import LoaiDonGoc, moc_gio


class DiMuon(LoaiDonGoc):
    khoa = "di_muon"
    ten = "Đi muộn, về sớm"
    model = LateEarlyRequest
    module = "cham_cong"
    quyen_xem = ("read", "approve_late_early")
    quyen_ho = "approve_late_early"
    tien_to = "DM"
    man = "cham-cong"
    tham_so_mo = {"chamCongTab": "di-muon"}
    su_kien = "el_pending_changed"
    nhat_ky = "late_early"
    dich = "late_early_request"
    truong = (
        TruongDuyet("so_phut", "Số phút", "integer"),
        TruongDuyet("tru_phep", "Trừ vào phép năm", "boolean"),
    )

    def gia_tri_cua(self, db, objs, nguoi):
        return {o.id: {"so_phut": o.to_minute - o.from_minute, "tru_phep": o.leave_type_id is not None}
                for o in objs}

    def cac_dong_tom_tat(self, db, obj):
        return [("Ngày công", f"{obj.work_date:%d/%m/%Y}"),
                ("Giờ vắng", f"{moc_gio(obj.from_minute)} đến {moc_gio(obj.to_minute)}"),
                ("Số phút", str(obj.to_minute - obj.from_minute)),
                ("Trừ phép", f"{float(obj.leave_cong or 0):g} ngày" if obj.leave_type_id else "Không"),
                ("Lý do", obj.reason or "")]

    def kiem(self, db, obj, *, luc_duyet, nhap):
        if not luc_duyet:
            return
        employees = EmployeeRepository(db)
        nv = employees.get_by_id(obj.employee_id)
        loi = ly_do_ngoai_bien_che(nv, employees.list_events(nv.id), obj.work_date) if nv else None
        loi = loi or ly_do_ky_cong_da_chot(AttendanceRepository(db), obj.work_date,
                                           viec="duyệt phiếu đi muộn / về sớm")
        if loi:
            raise LoiDuyet("KHONG_DUYET_DUOC", loi)


LOAI = dang_ky.dang_ky(DiMuon())
