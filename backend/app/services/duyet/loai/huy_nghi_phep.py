"""Xin hủy đơn nghỉ đã duyệt. Đơn đang nghỉ dở thì đồng ý là RÚT NGẮN đơn."""
from __future__ import annotations

from datetime import timedelta

from ....models.leave import LeaveRequest
from ....models.yeu_cau_huy import LOAI_NGHI_PHEP, YeuCauHuy
from ....repositories import don_nhan_su_repo as repo_lo
from ....repositories.attendance_repo import AttendanceRepository
from ....repositories.nap_truoc import cat
from ....repositories.audit_repo import AuditLogRepository
from ....repositories.calendar_repo import CalendarRepository
from ....repositories.employee_repo import EmployeeRepository
from ....repositories.leave_repo import LeaveRepository
from ...calendar_service import CalendarService
from ...ky_cong_guard import ly_do_ky_cong_da_chot
from .. import dang_ky
from ..dang_ky import LoiDuyet, TruongDuyet
from ._don_nhan_su import LoaiXinHuy, sach
from .nghi_phep import _loai_phep


class HuyNghiPhep(LoaiXinHuy):
    khoa = "huy_nghi_phep"
    ten = "Xin hủy nghỉ phép"
    model = YeuCauHuy
    model_goc = LeaveRequest
    loai_yc = LOAI_NGHI_PHEP
    module = "nghi_phep"
    tien_to = "XHNP"
    man = "nghi-phep"
    su_kien = "leave_pending_changed"
    nhat_ky = "leave"
    dich = "leave_request"
    truong = (
        TruongDuyet("dang_do", "Đang nghỉ dở", "boolean"),
        TruongDuyet("so_ngay", "Số ngày của đơn", "integer"),
        TruongDuyet("loai_phep", "Loại nghỉ", "string", danh_muc=_loai_phep),
    )

    def gia_tri_cua(self, db, objs, nguoi):
        goc = self.don_goc(db, objs)
        ra = {}
        for o in objs:
            don = goc.get(o.request_id)
            ra[o.id] = {"dang_do": o.huy_tu_ngay is not None,
                        "so_ngay": don.days if don else 0,
                        "loai_phep": str(don.leave_type_id) if don else None}
        return ra

    def cac_dong_tom_tat(self, db, obj):
        don = LeaveRepository(db).get_request(obj.request_id)
        return [("Đơn nghỉ", f"{don.start_date:%d/%m/%Y} đến {don.end_date:%d/%m/%Y}" if don else ""),
                ("Hủy từ ngày", f"{obj.huy_tu_ngay:%d/%m/%Y}" if obj.huy_tu_ngay else "Cả đơn"),
                ("Lý do xin hủy", obj.ly_do)]

    def _rut_ngan(self, db, yc, don):
        """Ngày cuối còn giữ lại của đơn; None = hủy cả đơn."""
        if yc.huy_tu_ngay is None or yc.huy_tu_ngay <= don.start_date:
            return None
        giu_den = yc.huy_tu_ngay - timedelta(days=1)
        lich = CalendarService(CalendarRepository(db), AuditLogRepository(db),
                               attendance=AttendanceRepository(db))
        # Phần giữ lại rơi hết vào ngày nghỉ thì chẳng còn ngày phép nào để giữ.
        return giu_den if lich.working_days_between(don.start_date, giu_den) else None

    def nap_truoc(self, db, objs):
        super().nap_truoc(db, objs)
        don = repo_lo.doc(db, LeaveRequest, [o.request_id for o in objs])
        cat(db, ("giu_don",), don)  # identity map giữ yếu: không giữ tham chiếu là `db.get` hỏi lại

    def kiem(self, db, obj, *, luc_duyet, nhap):
        if not luc_duyet:
            return
        don = LeaveRepository(db).get_request(obj.request_id)
        if don is None or don.status != "approved":
            raise LoiDuyet("KHONG_DUYET_DUOC", "Đơn không còn ở trạng thái đã duyệt — không cần hủy nữa.")
        tu = obj.huy_tu_ngay if self._rut_ngan(db, obj, don) else don.start_date
        loi = ly_do_ky_cong_da_chot(AttendanceRepository(db), tu, don.end_date, viec="đồng ý hủy đơn nghỉ")
        if loi:
            raise LoiDuyet("KHONG_DUYET_DUOC", loi)

    def khi_duyet(self, db, obj, *, nguoi, y_kien, nhap):
        don = LeaveRepository(db).khoa_don(obj.request_id)
        giu_den = self._rut_ngan(db, obj, don)
        if giu_den is not None:
            obj.den_ngay_cu = don.end_date
            viec = (f"rút ngắn đơn còn {don.start_date:%d/%m}–{giu_den:%d/%m/%Y} "
                    f"(gốc tới {don.end_date:%d/%m/%Y})")
            don.end_date, don.days = giu_den, (giu_den - don.start_date).days + 1
        else:
            don.status = "cancelled"
            viec = "hủy cả đơn"
        self._quyet(db, obj, "dong_y", nguoi, y_kien)
        self.ghi_nhat_ky(db, nguoi, "leave_cancel_request_approved", f"leave_request:{don.id}",
                         viec + (f" — {sach(y_kien)}" if sach(y_kien) else ""))


LOAI = dang_ky.dang_ky(HuyNghiPhep())
