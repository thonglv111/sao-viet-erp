"""Yêu cầu chỉnh công. Người duyệt nhập thêm giờ chấm bù, sang hôm sau, lỗi do ai; duyệt xong sinh lượt
chấm bù ngay trong giao dịch duyệt."""
from __future__ import annotations

from datetime import datetime, timezone

from .... import phan_he
from ....models.attendance import (
    CHECK_IN, FAULT_DUYET, FAULT_KHAC, FAULT_MAY_HONG, FAULT_NV_QUEN, FAULT_PARTIES, REQ_APPROVED,
    REQ_CANCELLED, REQ_PENDING, REQ_REJECTED, AttendanceAdjustRequest,
)
from ....realtime import hub
from ....repositories import don_nhan_su_repo as repo
from ....repositories.attendance_repo import AttendanceRepository
from ....repositories.employee_repo import EmployeeRepository
from ...bien_che import ly_do_ngoai_bien_che
from ...ky_cong_guard import ly_do_ky_cong_da_chot
from ...thong_bao_man import sau_commit
from .. import dang_ky
from ..dang_ky import LoiDuyet, TruongDuyet
from ._don_nhan_su import TRANG_THAI_DON, LoaiDonNhanSu, sach

LOAI_CHAM = (("in", "Vào"), ("out", "Ra"))
#: Cùng chữ với ô "Nguyên nhân" ở màn Chấm công (`FAULT_OPTIONS`).
NGUYEN_NHAN = ((FAULT_NV_QUEN, "NV quên chấm"), (FAULT_MAY_HONG, "Máy hỏng / mất điện"),
               (FAULT_DUYET, "Được duyệt (công tác/họp)"), (FAULT_KHAC, "Khác"))


def _gio_hop_le(chu) -> bool:
    try:
        h, p = str(chu).split(":")
        return 0 <= int(h) <= 23 and 0 <= int(p) <= 59
    except ValueError:
        return False


class ChinhCong(LoaiDonNhanSu):
    khoa = "chinh_cong"
    ten = "Chỉnh công"
    model = AttendanceAdjustRequest
    module = "cham_cong"
    quyen_xem = ("read", "approve")
    tien_to = "CC"
    man = "cham-cong"
    tham_so_mo = {"chamCongTab": "yeu-cau"}
    su_kien = "adjust_pending_changed"
    truong = (TruongDuyet("loai_cham", "Vào hay ra", "string", lua_chon=LOAI_CHAM),)

    def dang_bat(self):
        return not phan_he.tat(phan_he.CHAM_CONG)

    def nguoi_lap_cua(self, o):
        return o.created_by_user_id

    def cho_san(self, db):
        return repo.cho_duyet_chua_co_luot(
            db, self.model, self.khoa, dang_cho=self.model.status == REQ_PENDING,
            cot_nguoi_lap=self.model.created_by_user_id)

    def _doc(self, db, objs):
        ra = super()._doc(db, objs)
        for o in objs:
            chieu = "vào" if o.check_type == CHECK_IN else "ra"
            ra[o.id].mo_ta = f"Chấm {chieu} ngày {o.work_date:%d/%m/%Y}"
        return ra

    def gia_tri_cua(self, db, objs, nguoi):
        return {o.id: {"loai_cham": o.check_type} for o in objs}

    def cac_dong_tom_tat(self, db, obj):
        gio = obj.suggested_time
        if gio and obj.suggested_next_day:
            gio += " (hôm sau)"
        from ...attendance_service import gio_da_ghi
        da_ghi, hom_sau = gio_da_ghi(AttendanceRepository(db), obj)
        return [("Ngày công", f"{obj.work_date:%d/%m/%Y}"),
                ("Vào hay ra", "Vào" if obj.check_type == CHECK_IN else "Ra"),
                ("Giờ đề nghị", gio or "Chưa ghi"),
                *([("Giờ đã ghi", da_ghi + (" (hôm sau)" if hom_sau else ""))] if da_ghi else []),
                ("Lý do", obj.reason or "")]

    # --- ô người duyệt nhập ---------------------------------------------------------------------

    def o_nhap(self, db, obj):
        return [
            {"key": "gio", "label": "Giờ chấm bù", "kind": "time", "required": True,
             "value": obj.suggested_time},
            {"key": "sang_hom_sau", "label": "Giờ này thuộc ngày hôm sau", "kind": "boolean", "required": False,
             "value": bool(obj.suggested_next_day)},
            {"key": "loi_do_ai", "label": "Lỗi do ai", "kind": "choice", "required": False,
             "options": [{"value": a, "label": b} for a, b in NGUYEN_NHAN],
             "value": obj.fault_party or FAULT_NV_QUEN},
        ]

    @staticmethod
    def _so_nhap(obj, nhap: dict) -> tuple[str | None, bool, str | None]:
        """(giờ, sang hôm sau, lỗi do ai): người duyệt nhập thì lấy của họ, không thì của đơn."""
        sau = nhap.get("sang_hom_sau")
        return (nhap.get("gio") or obj.suggested_time,
                bool(obj.suggested_next_day) if sau is None else sau is True,
                nhap.get("loi_do_ai") or obj.fault_party or FAULT_NV_QUEN)

    def canh_bao_duyet_nhanh(self, db, obj, nhap: dict) -> dict | None:
        """`note` ghi cạnh từng đơn; `message` là câu chung, hộp duyệt nhiều đơn đặt số đơn lên trước."""
        if self._so_nhap(obj, nhap)[2] != FAULT_NV_QUEN:
            return None
        return {"note": "Ghi lỗi: NV quên chấm",
                "message": 'đơn chỉnh công sẽ ghi lỗi "NV quên chấm". Muốn ghi lỗi khác thì bấm Thôi rồi mở từng đơn.'}

    def kiem(self, db, obj, *, luc_duyet, nhap):
        if not luc_duyet:
            return
        employees = EmployeeRepository(db)
        nv = employees.get_by_id(obj.employee_id)
        ten = nv.full_name if nv else f"CC{obj.id}"
        gio, _sau, loi_do_ai = self._so_nhap(obj, nhap)
        if not gio:
            raise LoiDuyet("THIEU_O_NHAP", f"{ten}: còn thiếu Giờ chấm bù. Mở đơn, điền giờ rồi duyệt.")
        if not _gio_hop_le(gio):
            raise LoiDuyet("O_NHAP_SAI", f"{ten}: Giờ chấm bù phải dạng HH:MM.")
        if loi_do_ai is not None and loi_do_ai not in FAULT_PARTIES:
            raise LoiDuyet("O_NHAP_SAI", f"{ten}: ô Lỗi do ai không hợp lệ.")
        loi = ly_do_ngoai_bien_che(nv, employees.list_events(nv.id), obj.work_date) if nv else None
        loi = loi or ly_do_ky_cong_da_chot(AttendanceRepository(db), obj.work_date,
                                           viec="duyệt yêu cầu chỉnh công")
        if loi:
            raise LoiDuyet("KHONG_DUYET_DUOC", loi)

    # --- kết quả duyệt ---------------------------------------------------------------------------

    def _quyet(self, db, obj, status, nguoi, y_kien):
        obj.status = status
        obj.decided_by = nguoi.id if nguoi else None
        obj.decided_at = datetime.now(timezone.utc)
        obj.decision_note = sach(y_kien)
        db.flush()

    def _bao_nguoi_xin(self, db, obj, decision: str) -> None:
        nv = EmployeeRepository(db).get_by_id(obj.employee_id)
        uid, ngay = (nv.user_id if nv else None), obj.work_date.isoformat()
        if uid is not None:
            sau_commit(db, lambda: hub.publish(uid, {"type": "adjust_decision", "decision": decision,
                                                     "code": ngay}))
        self.bao_doi(db)

    def khi_duyet(self, db, obj, *, nguoi, y_kien, nhap):
        # Gọi lại đúng đường chấm bù của màn Chấm công (đè lượt cũ, ghép ngày công, nhật ký).
        from ...attendance_service import AttendanceError, dich_vu_tren_phien
        gio, sau, loi_do_ai = self._so_nhap(obj, nhap)
        if not gio:  # luồng không có bước duyệt: gửi là duyệt, không ai điền giờ
            raise LoiDuyet("THIEU_O_NHAP", "Đơn chỉnh công cần có giờ đề nghị.")
        svc = dich_vu_tren_phien(db)
        try:
            log = svc.ghi_luot_bu(
                actor=nguoi, emp=svc.employees.get_by_id(obj.employee_id), the_day=obj.work_date,
                check_type=obj.check_type, time_hhmm=gio, reason=f"[Duyệt YC #{obj.id}] {obj.reason}",
                fault_party=loi_do_ai, next_day=sau)
        except AttendanceError as exc:
            raise LoiDuyet("KHONG_DUYET_DUOC", str(exc)) from None
        obj.resulting_log_id, obj.fault_party = log.id, loi_do_ai
        self._quyet(db, obj, REQ_APPROVED, nguoi, y_kien)
        self._bao_nguoi_xin(db, obj, "approved")

    def khi_tu_choi(self, db, obj, *, nguoi, y_kien, nhap):
        self._quyet(db, obj, REQ_REJECTED, nguoi, y_kien)
        nv = EmployeeRepository(db).get_by_id(obj.employee_id)
        self.ghi_nhat_ky(db, nguoi, "reject_attendance_adjust_request", f"attendance_adjust_request:{obj.id}",
                         f"{nv.code if nv else ''} {obj.work_date} {obj.check_type} · {sach(y_kien) or ''}")
        self._bao_nguoi_xin(db, obj, "rejected")

    def khi_rut(self, db, obj, *, nguoi):
        obj.status = REQ_CANCELLED
        db.flush()
        nv = EmployeeRepository(db).get_by_id(obj.employee_id)
        self.ghi_nhat_ky(db, nguoi, "cancel_attendance_adjust_request", f"attendance_adjust_request:{obj.id}",
                         f"{nv.code if nv else ''} {obj.work_date} {obj.check_type}")
        self.bao_doi(db)

    def trang_thai(self):
        return TRANG_THAI_DON


LOAI = dang_ky.dang_ky(ChinhCong())
