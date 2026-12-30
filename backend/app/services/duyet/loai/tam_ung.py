"""Tạm ứng và lương đợt 1. Lập cả xưởng và duyệt cả lô là một giao dịch: nhật ký và tin của cả lô gom
lại ghi một lượt ở `sau_quyet`, số câu SQL không tăng theo số phiếu. Duyệt xong phiếu mới sang chờ chi."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import event
from sqlalchemy.orm import Session

from .... import phan_he
from ....doi_tuong_nhan import MAN_NHAN_SU
from ....models.payroll import (
    ADV_APPROVED, ADV_CANCELLED, ADV_KIND_LUONG_DOT_1, ADV_KIND_TAM_UNG, ADV_REJECTED, ADV_TIEN_TO,
    SalaryAdvance,
)
from ....realtime import hub
from ....repositories.audit_repo import AuditLogRepository
from ....repositories.duyet_repo import DuyetRepository
from ....repositories.employee_repo import EmployeeRepository
from ....repositories.payroll_repo import PayrollRepository
from ...thong_bao_man import DUOI_CHI_CHAM, bao_nhieu, sau_commit
from ...tin_don_nhan_su import da_co_tin_duyet
from .. import dang_ky
from ..dang_ky import BanGhiDuyet, LoiDuyet, TruongDuyet
from ._don_nhan_su import TRANG_THAI_DON, LoaiDonNhanSu, sach

LOAI_UNG = ((ADV_KIND_TAM_UNG, "Tạm ứng"), (ADV_KIND_LUONG_DOT_1, "Lương đợt 1"))
#: Khóa trong `db.info`: các phiếu vừa đổi trạng thái, chờ `sau_quyet` ghi nhật ký và báo.
_CHO = "duyet_tam_ung"
#: Khóa trong `db.info`: kỳ lương đã hỏi trong giao dịch này → câu chặn (None là còn mở).
_KY = "duyet_tam_ung_ky"


@event.listens_for(Session, "after_soft_rollback")
def _bo_khi_hoan_lai(session, _giao_dich) -> None:
    """Hoàn một điểm lưu hay cả giao dịch: phiếu vừa đổi trạng thái không còn, đừng ghi nhật ký cho nó."""
    session.info.pop(_CHO, None)
    session.info.pop(_KY, None)


@event.listens_for(Session, "after_commit")
def _quen_ky(session) -> None:
    session.info.pop(_KY, None)


def _so(v) -> str:
    return f"{round(float(v or 0)):,}".replace(",", ".")


def _loi_khoa(db, nam: int, thang: int) -> str | None:
    """Hỏi DB một lần mỗi kỳ trong một giao dịch: quyết cả lô không hỏi lại từng phiếu."""
    from ...payroll_service import PayrollLocked, PayrollService

    da_hoi = db.info.setdefault(_KY, {})
    if (nam, thang) not in da_hoi:
        try:
            PayrollService(PayrollRepository(db), None, None)._chan_neu_ky_luong_da_khoa(
                nam, thang, "duyệt / từ chối phiếu tạm ứng của kỳ đó")
            da_hoi[nam, thang] = None
        except PayrollLocked as e:
            da_hoi[nam, thang] = str(e)
    return da_hoi[nam, thang]


class TamUng(LoaiDonNhanSu):
    khoa = "tam_ung"
    ten = "Tạm ứng, lương đợt 1"
    ten_don = "Tạm ứng"
    ten_theo_tien_to = ((f"{ADV_TIEN_TO[ADV_KIND_LUONG_DOT_1]}-", "Lương đợt 1"),)
    model = SalaryAdvance
    module = "luong"
    quyen_xem = ("read", "approve")
    quyen_ho = "create"
    man = "luong"
    tham_so_mo = {"luongTab": "tam-ung"}
    su_kien = "advance_pending_changed"
    truong_tien = "so_tien"
    tat_ca_hoac_khong = True
    truong = (
        TruongDuyet("so_tien", "Số tiền", "decimal", tien=True),
        TruongDuyet("loai", "Loại", "string", lua_chon=LOAI_UNG),
    )

    def dang_bat(self):
        return not phan_he.tat(phan_he.LUONG)

    # --- đọc ------------------------------------------------------------------------------------

    def khoa_nhieu(self, db, ids):
        ids = sorted({int(i) for i in ids})
        ra: dict = {}
        for i in range(0, len(ids), 500):  # SQLite cũ giới hạn 999 tham số một câu
            ra.update(super().khoa_nhieu(db, ids[i:i + 500]))
        return ra

    def _doc(self, db, objs):
        nguoi = EmployeeRepository(db).map_by_ids({o.employee_id for o in objs})
        ra = {}
        for o in objs:
            nv = nguoi.get(o.employee_id)
            tien = float(o.amount or 0)
            ra[o.id] = BanGhiDuyet(
                gia_tri={"so_tien": tien, "loai": o.kind or ADV_KIND_TAM_UNG}, so=o.code or f"{ADV_TIEN_TO.get(o.kind, 'TU')}-{o.id}",
                nguoi_lap_id=o.created_by or (nv.user_id if nv else None) or 0,
                dung_ten_id=(nv.user_id if nv and nv.user_id else -o.employee_id),
                phong_id=nv.department_id if nv else None,
                doi_tac=nv.full_name if nv else None, so_tien=tien)
        return ra

    def cac_dong_tom_tat(self, db, obj):
        return [("Loại", dict(LOAI_UNG).get(obj.kind or ADV_KIND_TAM_UNG, obj.kind)),
                ("Số tiền", f"{_so(obj.amount)}đ"),
                ("Kỳ lương", f"{obj.period_month:02d}/{obj.period_year}"),
                ("Ngày lập", f"{obj.advance_date:%d/%m/%Y}"),
                ("Lý do", obj.reason or "")]

    # --- kiểm -----------------------------------------------------------------------------------

    def kiem(self, db, obj, *, luc_duyet, nhap):
        if luc_duyet and (loi := _loi_khoa(db, obj.period_year, obj.period_month)):
            raise LoiDuyet("KY_DA_KHOA", loi, 409)

    def kiem_lo(self, db, objs, *, duyet):
        return {i: loi for i, o in objs.items() if (loi := _loi_khoa(db, o.period_year, o.period_month))}

    # --- kết quả --------------------------------------------------------------------------------

    def _ghi(self, db, obj, trang_thai, nguoi, y_kien) -> None:
        obj.status = trang_thai
        obj.decided_at = datetime.now(timezone.utc)
        if trang_thai != ADV_CANCELLED:  # hủy không đè người đã duyệt
            obj.decided_by = nguoi.id if nguoi else None
            obj.decision_note = sach(y_kien)
        db.info.setdefault(_CHO, []).append((obj.id, obj.employee_id, obj.code, float(obj.amount or 0),
                                             trang_thai, nguoi.id if nguoi else None, sach(y_kien)))

    def khi_duyet(self, db, obj, *, nguoi, y_kien, nhap):
        self._ghi(db, obj, ADV_APPROVED, nguoi, y_kien)

    def khi_tu_choi(self, db, obj, *, nguoi, y_kien, nhap):
        # Từ chối cũng bị chặn khi kỳ đã khóa (chốt 15/08/2026).
        if loi := _loi_khoa(db, obj.period_year, obj.period_month):
            raise LoiDuyet("KY_DA_KHOA", loi, 409)
        self._ghi(db, obj, ADV_REJECTED, nguoi, y_kien)

    def khi_rut(self, db, obj, *, nguoi):
        if loi := _loi_khoa(db, obj.period_year, obj.period_month):
            raise LoiDuyet("KY_DA_KHOA", loi, 409)
        self._ghi(db, obj, ADV_CANCELLED, nguoi, None)
        self.sau_quyet(db)

    def sau_quyet(self, db) -> None:
        cho = db.info.pop(_CHO, None)
        if not cho:
            return
        db.flush()
        nhieu = " (duyệt nhiều phiếu)" if len(cho) > 1 else ""
        nhat_ky = []
        for ma_phieu, _nv, ma, tien, trang_thai, nguoi_id, y_kien in cho:
            if trang_thai == ADV_CANCELLED:
                viec, chi_tiet = "payroll_cancel_advance", f"{ma or ma_phieu} · {_so(tien)}đ"
            else:
                viec = "payroll_decide_advance"
                chi_tiet = (f"{'DUYỆT' if trang_thai == ADV_APPROVED else 'TỪ CHỐI'} {ma or ma_phieu} · "
                            f"{_so(tien)}đ" + (f" · {y_kien}" if y_kien else "") + nhieu)
            nhat_ky.append({"actor_user_id": nguoi_id, "action": viec, "target": f"salary_advance:{ma_phieu}",
                            "detail": chi_tiet})
        AuditLogRepository(db).create_many(nhat_ky)
        sau_commit(db, AuditLogRepository.bao_co_dong_moi)

        quyet = [c for c in cho if c[4] != ADV_CANCELLED]
        if quyet:
            nv = EmployeeRepository(db).map_by_ids({c[1] for c in quyet})
            tin = [(e.user_id, "approved" if c[4] == ADV_APPROVED else "rejected", e.full_name, c[0])
                   for c in quyet if (e := nv.get(c[1])) is not None and e.user_id is not None]
            if tin:
                # Bộ máy đã báo người gửi và người đứng tên; dòng này chỉ còn để bật chấm đỏ menu. Phiếu
                # không có lượt duyệt thì nó là tin duy nhất. Đọc lượt một lần cho cả lô.
                luot = DuyetRepository(db).luot_moi_nhat(self.khoa, [t[3] for t in tin])
                dong = {}  # mỗi người một dòng cho một lần quyết
                for uid, _kq, _ten, ma in tin:
                    x = luot.get(ma)
                    duoi = DUOI_CHI_CHAM if x and da_co_tin_duyet(x, uid) else ""
                    ma_dong = f"{ma}{duoi}" if len(quyet) == 1 else duoi or None
                    dong[uid, duoi] = {"loai": "tam_ung_quyet_dinh", "nguoi_nhan": uid,
                                       "actor_id": quyet[0][5], "ma": ma_dong}
                bao_nhieu(db, kenh="luong", dong=list(dong.values()))

            def day() -> None:
                for uid, ket_qua, ten, _ma in tin:
                    hub.publish(uid, {"type": "advance_decision", "decision": ket_qua, "code": ten})

            sau_commit(db, day)
        # Không kèm tên hay mã người đề nghị: tin này tới gần cả khối nhân sự.
        sau_commit(db, lambda: hub.gui({"type": "advance_pending_changed"}, quyen=MAN_NHAN_SU))

    def trang_thai(self):
        return TRANG_THAI_DON


LOAI = dang_ky.dang_ky(TamUng())
