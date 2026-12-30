"""Xin hủy phiếu tăng ca đã duyệt."""
from __future__ import annotations

from ....models.overtime import OvertimeRequest
from ....models.yeu_cau_huy import LOAI_TANG_CA, YeuCauHuy
from ....repositories import don_nhan_su_repo as repo_lo
from ....repositories.attendance_repo import AttendanceRepository
from ....repositories.nap_truoc import cat
from ....repositories.overtime_repo import OvertimeRepository
from ...ky_cong_guard import ly_do_ky_cong_da_chot
from .. import dang_ky
from ..dang_ky import LoiDuyet, TruongDuyet
from ._don_nhan_su import LoaiXinHuy, gio_phut, moc_gio, sach
from .tang_ca import LOAI_NGAY, loai_ngay


class HuyTangCa(LoaiXinHuy):
    khoa = "huy_tang_ca"
    ten = "Xin hủy tăng ca"
    model = YeuCauHuy
    model_goc = OvertimeRequest
    loai_yc = LOAI_TANG_CA
    module = "tang_ca"
    tien_to = "XHTC"
    man = "tang-ca"
    su_kien = "ot_pending_changed"
    nhat_ky = "overtime"
    dich = "overtime_request"
    truong = (
        TruongDuyet("so_gio", "Số giờ", "decimal"),
        TruongDuyet("loai_ngay", "Loại ngày", "string", lua_chon=LOAI_NGAY),
    )

    def gia_tri_cua(self, db, objs, nguoi):
        goc, le, ra = self.don_goc(db, objs), {}, {}
        for o in objs:
            r = goc.get(o.request_id)
            ra[o.id] = {"so_gio": round((r.to_minute - r.from_minute) / 60, 2) if r else 0,
                        "loai_ngay": loai_ngay(db, r.work_date, le) if r else None}
        return ra

    def cac_dong_tom_tat(self, db, obj):
        r = OvertimeRepository(db).get_request(obj.request_id)
        return [("Ngày công", f"{r.work_date:%d/%m/%Y}" if r else ""),
                ("Giờ", f"{moc_gio(r.from_minute)} đến {moc_gio(r.to_minute)}" if r else ""),
                ("Số giờ", gio_phut(r.to_minute - r.from_minute) if r else ""),
                ("Lý do xin hủy", obj.ly_do)]

    def nap_truoc(self, db, objs):
        super().nap_truoc(db, objs)
        don = repo_lo.doc(db, OvertimeRequest, [o.request_id for o in objs])
        cat(db, ("giu_don",), don)  # identity map giữ yếu: không giữ tham chiếu là `db.get` hỏi lại

    def kiem(self, db, obj, *, luc_duyet, nhap):
        if not luc_duyet:
            return
        r = OvertimeRepository(db).get_request(obj.request_id)
        if r is None or r.status != "approved":
            raise LoiDuyet("KHONG_DUYET_DUOC", "Phiếu không còn ở trạng thái đã duyệt — không cần hủy nữa.")
        loi = ly_do_ky_cong_da_chot(AttendanceRepository(db), r.work_date, viec="đồng ý hủy phiếu tăng ca")
        if loi:
            raise LoiDuyet("KHONG_DUYET_DUOC", loi)

    def khi_duyet(self, db, obj, *, nguoi, y_kien, nhap):
        r = OvertimeRepository(db).khoa_don(obj.request_id)
        r.status = "cancelled"
        self._quyet(db, obj, "dong_y", nguoi, y_kien)
        self.ghi_nhat_ky(db, nguoi, "overtime_cancel_request_approved", f"overtime_request:{r.id}",
                         "hủy phiếu" + (f" — {sach(y_kien)}" if sach(y_kien) else ""))


LOAI = dang_ky.dang_ky(HuyTangCa())
