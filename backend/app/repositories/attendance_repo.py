"""Attendance / chấm công data access (module `nhan_su`). The ONLY layer touching the DB
for work_locations + attendance_logs. No business rules (those live in AttendanceService)."""
from __future__ import annotations

import calendar
import json
from datetime import date

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.orm import Session, aliased

from ..models.department import Department
from ..models.employee import Employee
from ..models.attendance import (
    AttendanceAdjustRequest,
    AttendanceAppConfig,
    AttendanceDevice,
    AttendanceLog,
    AttendancePeriod,
    AttendancePeriodLine,
    DEV_CHO_DUYET,
    DEV_DANG_DUNG,
    EmployeeKhuonMat,
    MAT_CHO,
    MAT_CO_NHAN,
    REQ_APPROVED,
    REQ_PENDING,
    WorkLocation,
    WorkShift,
)
from ..models.user import User
from .nap_truoc import cat, co_san, nho
from .loc_don_nhan_su import (
    LocDon,
    dem_theo_trang_thai,
    dk_ky,
    dk_nguoi,
    lua_chon_nhan_vien,
    lua_chon_phong,
)

# Giá trị lọc "đã thu hồi" của Nhật ký, đứng cạnh các nhãn khuôn mặt (`MAT_CO_NHAN`).
NHAN_DA_BO = "da_bo"

# Mốc kỳ của hai danh sách HCNS (06/10/2026): (cột, là cột Date).
COT_MOC_LOG = {"cham": (AttendanceLog.checked_at, False), "tao": (AttendanceLog.created_at, False)}
# Nhật ký theo ngày: kỳ mốc "chấm" so với NGÀY CÔNG chứ không với giờ bấm.
COT_MOC_NGAY = {**COT_MOC_LOG, "cham": (AttendanceLog.ngay_cong, True)}
COT_MOC_YC = {"tao": (AttendanceAdjustRequest.created_at, False),
              "ngay_cong": (AttendanceAdjustRequest.work_date, True)}


def _load_ot_days(raw):
    """Đọc `ot_days_json`. Ép khoá ngày về SỐ để khớp nhánh live — xem `_chuan_ot_days`."""
    import json as _json
    try:
        v = _json.loads(raw) if raw else {}
    except (TypeError, ValueError):
        v = {}
    return {k: {int(d): int(m) for d, m in (v.get(k) or {}).items()} for k in ("lam", "nghi")}


def _load_ca_lam(raw) -> dict[int, list[float]]:
    """{ca → [công/ngày]} từ `ca_lam_json`. Hai đời JSON: cũ = {ca: [...]}; từ 08/09/2026 =
    {"ca": {...}, "muc": {...}} (kèm mức cơm/phụ cấp ca đóng băng — B6)."""
    if not raw:
        return {}
    try:
        data = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except (TypeError, ValueError):
        return {}
    if isinstance(data, dict) and "ca" in data and isinstance(data.get("ca"), dict):
        data = data["ca"]
    out: dict[int, list[float]] = {}
    for k, v in (data or {}).items():
        try:
            out[int(k)] = [float(x) for x in (v or [])]
        except (TypeError, ValueError):
            continue
    return out


def _load_ca_muc(raw) -> dict[int, dict]:
    """{ca → {"meal", "shift"}} đóng băng lúc chốt công (B6); JSON đời cũ không có ⇒ {} (Lương đọc mức sống)."""
    if not raw:
        return {}
    try:
        data = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except (TypeError, ValueError):
        return {}
    muc = data.get("muc") if isinstance(data, dict) else None
    out: dict[int, dict] = {}
    for k, v in (muc or {}).items():
        try:
            out[int(k)] = {"meal": float((v or {}).get("meal") or 0), "shift": float((v or {}).get("shift") or 0)}
        except (TypeError, ValueError):
            continue
    return out


def _load_off_days(raw: str | None) -> list[int]:
    """Đọc cột JSON `late_off_days_json` (danh sách số phút vi phạm mỗi ngày) an toàn → list[int]."""
    if not raw:
        return []
    try:
        v = json.loads(raw)
        return [int(x) for x in v] if isinstance(v, list) else []
    except (ValueError, TypeError):
        return []


class AttendanceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # --- work_shifts --------------------------------------------------------

    def list_shifts(self, *, active_only: bool = False) -> list[WorkShift]:
        stmt = select(WorkShift)
        if active_only:
            stmt = stmt.where(WorkShift.is_active.is_(True))
        return list(self.db.execute(stmt.order_by(WorkShift.start_minute, WorkShift.id)).scalars())

    def get_shift(self, shift_id: int) -> WorkShift | None:
        return self.db.get(WorkShift, shift_id)

    def ca_lich_xuong(self) -> list[WorkShift]:
        """Tập ca CHẠY DƯỚI XƯỞNG — NGUỒN DÙNG CHUNG cho cả Xếp lịch
        (`XepLichService._ca_lich_may`, nay chỉ gọi lại hàm này) và bàn tổ (`_ca_cua` ở
        `services/san_xuat/board.py`) — Ruling C117, task-16-brief.md. Tab Theo ca của Theo dõi
        SX (đã xoá 05/10/2026) từng là nơi dùng thứ hai.

        Ca ĐANG DÙNG (`is_active`) VÀ có tick "chạy dưới xưởng" (`ca_san_xuat`), sort theo giờ
        vào rồi id. Ca văn phòng ("Hành chính" 08:00–17:00) KHÔNG được vào đây — xem
        `WorkShift.ca_san_xuat` (`models/attendance.py:103-113`) cho lý do.

        ⚠ KHÔNG ca nào tick `ca_san_xuat` ⇒ trả TẤT CẢ ca đang dùng, KHÔNG trả rỗng. Đường lùi
        này BẮT BUỘC — chính nó là thứ giết cờ đời trước (`dung_cho_lich_may`, mg 0095 → gỡ ở mg
        0226): mặc định TẮT và không có ô khai nên 4/4 ca đều FALSE, hàm trả rỗng rồi lịch xưởng
        rơi về fallback 08:00–16:00 im lặng, không ai thấy.

        Trước Task 16, `XepLichService._ca_lich_may()` tự truy vấn thẳng `work_shifts` (một bản
        sao gần giống hệt hàm này). Rút về MỘT chỗ vì tab "Theo ca" của Theo dõi sản xuất (đã xoá
        05/10/2026) xếp việc vào cột ca, mà việc đó do Xếp lịch đặt bằng đúng tập ca kia — hai bên
        tự đi lấy tập ca theo hai đường khác nhau là có việc rơi ra ngoài mọi cột ở một bên mà không
        ai biết. Bài canh lọc ca + đường lùi: `tests/test_xep_lich_service.py::
        test_ca_lich_may_bo_ca_van_phong` và `test_ca_lich_may_khong_ai_tick_thi_lay_HET_ca`.
        """
        cas = self.list_shifts(active_only=True)  # đã ORDER BY start_minute, id
        return [s for s in cas if bool(getattr(s, "ca_san_xuat", True))] or cas

    def create_shift(self, **fields) -> WorkShift:
        s = WorkShift(**fields)
        self.db.add(s)
        self.db.commit()
        self.db.refresh(s)
        return s

    def update_shift(self, shift: WorkShift, **fields) -> WorkShift:
        for key, value in fields.items():
            setattr(shift, key, value)
        self.db.commit()
        self.db.refresh(shift)
        return shift

    def delete_shift(self, shift: WorkShift) -> None:
        self.db.delete(shift)
        self.db.commit()

    # --- work_locations -----------------------------------------------------

    def list_locations(self, *, active_only: bool = False) -> list[WorkLocation]:
        stmt = select(WorkLocation)
        if active_only:
            stmt = stmt.where(WorkLocation.is_active.is_(True))
        return list(self.db.execute(stmt.order_by(WorkLocation.id)).scalars())

    def get_location(self, location_id: int) -> WorkLocation | None:
        return self.db.get(WorkLocation, location_id)

    def create_location(self, **fields) -> WorkLocation:
        loc = WorkLocation(**fields)
        self.db.add(loc)
        self.db.commit()
        self.db.refresh(loc)
        return loc

    def update_location(self, loc: WorkLocation, **fields) -> WorkLocation:
        for key, value in fields.items():
            setattr(loc, key, value)
        self.db.commit()
        self.db.refresh(loc)
        return loc

    def delete_location(self, loc: WorkLocation) -> None:
        self.db.delete(loc)
        self.db.commit()

    # --- attendance_logs ----------------------------------------------------

    def create_log(self, *, truoc_commit=None, commit: bool = True, **fields) -> AttendanceLog:
        """`truoc_commit(log)` chạy khi lượt đã có id mà CHƯA commit — để việc đi kèm (gửi so mặt)
        nằm chung một commit với lượt."""
        log = AttendanceLog(**fields)
        self.db.add(log)
        if truoc_commit is not None:
            self.db.flush()
            truoc_commit(log)
        if not commit:
            self.db.flush()
            return log
        self.db.commit()
        self.db.refresh(log)
        return log

    def last_log(self, employee_id: int) -> AttendanceLog | None:
        """Lượt CÒN HIỆU LỰC gần nhất (quyết lượt kế là VÀO hay RA). Lượt đã thu hồi coi như chưa
        chấm, nên chấm lại sau thu hồi bắt đầu bằng VÀO."""
        return self.db.execute(
            select(AttendanceLog)
            .where(AttendanceLog.employee_id == employee_id, AttendanceLog.bo_luc.is_(None))
            .order_by(AttendanceLog.checked_at.desc(), AttendanceLog.id.desc())
        ).scalars().first()

    def list_by_employee(self, employee_id: int, *, limit: int = 30) -> list[AttendanceLog]:
        return list(
            self.db.execute(
                select(AttendanceLog)
                .where(AttendanceLog.employee_id == employee_id)
                .order_by(AttendanceLog.checked_at.desc(), AttendanceLog.id.desc())
                .limit(limit)
            ).scalars()
        )

    def update_log(self, log: AttendanceLog, *, commit: bool = True, **fields) -> AttendanceLog:
        for k, v in fields.items():
            setattr(log, k, v)
        if not commit:
            self.db.flush()
            return log
        self.db.commit()
        self.db.refresh(log)
        return log

    def get_log(self, log_id: int) -> AttendanceLog | None:
        return self.db.get(AttendanceLog, log_id)

    def logs_theo_ids(self, ids: list[int]) -> dict[int, AttendanceLog]:
        if not ids:
            return {}
        return {lg.id: lg for lg in self.db.scalars(select(AttendanceLog).where(AttendanceLog.id.in_(ids)))}

    def delete_log(self, log: AttendanceLog) -> None:
        self.db.delete(log)
        self.db.commit()

    def thu_hoi_logs(self, ids: list[int], *, luc, user_id: int, ly_do: str) -> int:
        """Đánh dấu THU HỒI (không xoá) bằng MỘT câu ghi. Điều kiện `bo_luc IS NULL` nằm ngay trong
        câu đó nên hai người bấm cùng lúc chỉ một người được; trả số lượt vừa đổi."""
        kq = self.db.execute(
            update(AttendanceLog)
            .where(AttendanceLog.id.in_(ids), AttendanceLog.bo_luc.is_(None))
            .values(bo_luc=luc, bo_boi_user_id=user_id, bo_ly_do=ly_do)
        )
        self.db.commit()
        return kq.rowcount

    def khoi_phuc_logs(self, ids: list[int]) -> int:
        kq = self.db.execute(
            update(AttendanceLog)
            .where(AttendanceLog.id.in_(ids), AttendanceLog.bo_luc.is_not(None))
            .values(bo_luc=None, bo_boi_user_id=None, bo_ly_do=None)
        )
        self.db.commit()
        return kq.rowcount

    def ghi_ngay_cong(self, lech: list[tuple[AttendanceLog, date]], *, commit: bool = True) -> None:
        for log, ngay in lech:
            log.ngay_cong = ngay
        if commit:
            self.db.commit()
        else:
            self.db.flush()

    # --- nhật ký theo ngày: một dòng = (nhân viên, ngày công) ----------------

    def loc_ngay_cong(self, *, employee_ids: set[int] | None, loc: LocDon, q: str | None,
                      limit: int, offset: int, nhan: list[str] | None = None
                      ) -> tuple[list[tuple[int, date]], int]:
        """(trang các cặp (nhân viên, ngày công), tổng số dòng). Một dòng khi có ít nhất một lượt
        khớp. Sắp ngày giảm, rồi lượt mới nhất của cả ngày giảm, rồi nhân viên."""
        M = AttendanceLog
        dk = self._dk_log(employee_ids=employee_ids, loc=loc, q=q, nhan=nhan, cot_moc=COT_MOC_NGAY)
        khop = (select(M.employee_id, M.ngay_cong)
                .join(Employee, M.employee_id == Employee.id)
                .where(*dk)
                .group_by(M.employee_id, M.ngay_cong)
                .subquery())
        total = int(self.db.execute(select(func.count()).select_from(khop)).scalar_one())
        ca_ngay = aliased(M)
        rows = self.db.execute(
            select(khop.c.employee_id, khop.c.ngay_cong)
            .join(ca_ngay, and_(ca_ngay.employee_id == khop.c.employee_id,
                                ca_ngay.ngay_cong == khop.c.ngay_cong))
            .group_by(khop.c.employee_id, khop.c.ngay_cong)
            .order_by(khop.c.ngay_cong.desc(), func.max(ca_ngay.checked_at).desc(),
                      khop.c.employee_id)
            .limit(limit).offset(offset)
        ).all()
        return [(e, n) for e, n in rows], total

    def dem_nhan_ngay_cong(self, *, employee_ids: set[int] | None, loc: LocDon,
                           q: str | None) -> dict[str, int]:
        """Số DÒNG của từng nhãn trong cùng kỳ và bộ lọc (không tính nhãn đang chọn), một truy vấn."""
        M = AttendanceLog
        khoa = (*MAT_CO_NHAN, NHAN_DA_BO)
        dieu_kien = [M.mat_ket_qua == n for n in MAT_CO_NHAN] + [M.bo_luc.is_not(None)]
        dong = (select(M.employee_id,
                       *[func.max(case((c, 1), else_=0)).label(k) for k, c in zip(khoa, dieu_kien)])
                .join(Employee, M.employee_id == Employee.id)
                .where(*self._dk_log(employee_ids=employee_ids, loc=loc, q=q, cot_moc=COT_MOC_NGAY))
                .group_by(M.employee_id, M.ngay_cong)
                .subquery())
        hang = self.db.execute(
            select(func.count(), *[func.coalesce(func.sum(dong.c[k]), 0) for k in khoa])
            .select_from(dong)
        ).one()
        return {k: int(v) for k, v in zip(("tat_ca", *khoa), hang)}

    def logs_cua_ngay_cong(self, cap: list[tuple[int, date]]) -> list[AttendanceLog]:
        """MỌI lượt của các cặp (nhân viên, ngày công), cũ → mới, một truy vấn."""
        if not cap:
            return []
        M = AttendanceLog
        can = set(cap)
        rows = self.db.execute(
            select(M)
            .where(M.employee_id.in_({e for e, _ in can}), M.ngay_cong.in_({n for _, n in can}))
            .order_by(M.checked_at.asc(), M.id.asc())
        ).scalars()
        return [x for x in rows if (x.employee_id, x.ngay_cong) in can]

    def ten_cac_tai_khoan(self, user_ids: set[int]) -> dict[int, str]:
        if not user_ids:
            return {}
        rows = self.db.execute(select(User).where(User.id.in_(user_ids))).scalars()
        return {u.id: u.name or u.username for u in rows}

    # --- ảnh mẫu khuôn mặt (employee_khuon_mat) -----------------------------

    def khuon_mat_cua(self, employee_id: int) -> EmployeeKhuonMat | None:
        return self.db.execute(
            select(EmployeeKhuonMat).where(EmployeeKhuonMat.employee_id == employee_id)
        ).scalars().first()

    def dat_anh_mau(self, employee_id: int, **cot) -> EmployeeKhuonMat:
        """Tạo hoặc sửa dòng ảnh mẫu của một người. KHÔNG commit."""
        dong = self.khuon_mat_cua(employee_id)
        if dong is None:
            dong = EmployeeKhuonMat(employee_id=employee_id)
            self.db.add(dong)
        for k, v in cot.items():
            setattr(dong, k, v)
        return dong

    def xoa_anh_mau(self, mau: EmployeeKhuonMat) -> None:
        """KHÔNG commit."""
        self.db.delete(mau)

    def ten_tai_khoan(self, user_id: int | None) -> str | None:
        user = self.db.get(User, user_id) if user_id is not None else None
        return (user.name or user.username) if user is not None else None

    def tra_ket_noi(self) -> None:
        """Trả kết nối của phiên về bể trước khi chờ một dịch vụ khác. Phiên dùng tiếp được, nhưng
        đối tượng đã đọc thì rời phiên."""
        self.db.close()

    def dua_ve_cho_so(self, employee_id: int) -> list[int]:
        """Mọi lượt CÒN ẢNH của một người về `cho` (xoá kết quả cũ), trả id để gửi so lại. KHÔNG commit."""
        logs = list(self.db.execute(
            select(AttendanceLog)
            .where(AttendanceLog.employee_id == employee_id, AttendanceLog.anh_url.is_not(None))
            .order_by(AttendanceLog.checked_at.desc(), AttendanceLog.id.desc())
        ).scalars())
        for lg in logs:
            lg.mat_ket_qua, lg.mat_diem, lg.mat_giong_employee_id = MAT_CHO, None, None
        self.db.flush()
        return [lg.id for lg in logs]

    def list_by_employee_in_range(self, employee_id: int, start, end) -> list[AttendanceLog]:
        """Punch của 1 NV trong [start,end) UTC, cũ→mới — cho 'ô biết nói' (chi tiết 1 ngày)."""
        if co_san(self.db, ("khong_cham", employee_id)):
            return []
        return list(
            self.db.execute(
                select(AttendanceLog)
                .where(AttendanceLog.employee_id == employee_id,
                       AttendanceLog.checked_at >= start, AttendanceLog.checked_at < end)
                .order_by(AttendanceLog.checked_at.asc(), AttendanceLog.id.asc())
            ).scalars()
        )

    def nap_nguoi_khong_cham(self, ids: list[int], start, end) -> None:
        """Ai trong lô KHÔNG có lượt chấm nào ở [start, end): khỏi hỏi từng người. Người có thì vẫn hỏi đúng
        khoảng của mình, không lọc giờ ở Python (SQLite và Postgres trả múi giờ khác nhau)."""
        co = set(self.db.scalars(select(AttendanceLog.employee_id).where(
            AttendanceLog.employee_id.in_(ids), AttendanceLog.checked_at >= start,
            AttendanceLog.checked_at < end).distinct()))
        for i in ids:
            if i not in co:
                cat(self.db, ("khong_cham", i), True)

    def logs_in_range(self, start, end) -> list[AttendanceLog]:
        """All logs with checked_at in [start, end) (UTC), oldest first — for the monthly
        timesheet aggregation."""
        return list(
            self.db.execute(
                select(AttendanceLog)
                .where(AttendanceLog.checked_at >= start, AttendanceLog.checked_at < end)
                .order_by(AttendanceLog.checked_at.asc(), AttendanceLog.id.asc())
            ).scalars()
        )

    def list_logs_created_after(self, start, end, moc) -> list[AttendanceLog]:
        """Các lượt bấm có `checked_at` trong [start, end) được GHI VÀO sau `moc` — service gán NGÀY CÔNG
        cho từng lượt rồi mới đếm (08/09/2026), thay vì đếm thô theo cửa sổ giờ. Lượt đã bỏ không tính."""
        return list(self.db.execute(
            select(AttendanceLog)
            .where(AttendanceLog.checked_at >= start, AttendanceLog.checked_at < end,
                   AttendanceLog.created_at > moc, AttendanceLog.bo_luc.is_(None))
            .order_by(AttendanceLog.checked_at.asc())
        ).scalars())

    def count_logs_created_after(self, start, end, moc) -> int:
        """Số lượt bấm của khoảng [start, end) mà được GHI VÀO sau mốc `moc` (UTC).

        Dùng để biết kỳ công đã chốt còn "phát sinh" gì không. Lọc theo HAI trục khác nhau, cố ý:
        `checked_at` nói lượt bấm thuộc THÁNG nào, `created_at` nói nó được ghi LÚC nào. Chỉ nhìn
        một trục là hỏng — người chấm công hôm nay cho tháng này (created mới, checked mới) khác
        hẳn HCNS ghi bù hôm nay cho tháng trước.
        """
        return int(self.db.execute(
            select(func.count()).select_from(AttendanceLog)
            .where(AttendanceLog.checked_at >= start, AttendanceLog.checked_at < end,
                   AttendanceLog.created_at > moc)
        ).scalar() or 0)

    # --- attendance_adjust_requests (yêu cầu chỉnh công) --------------------

    def create_request(self, *, commit: bool = True, **fields) -> AttendanceAdjustRequest:
        r = AttendanceAdjustRequest(**fields)
        self.db.add(r)
        if not commit:
            self.db.flush()
            return r
        self.db.commit()
        self.db.refresh(r)
        return r

    def get_request(self, request_id: int) -> AttendanceAdjustRequest | None:
        return self.db.get(AttendanceAdjustRequest, request_id)

    def update_request(self, req: AttendanceAdjustRequest, *, commit: bool = True,
                       **fields) -> AttendanceAdjustRequest:
        for k, v in fields.items():
            setattr(req, k, v)
        if not commit:
            self.db.flush()
            return req
        self.db.commit()
        self.db.refresh(req)
        return req

    def requests_by_employee(self, employee_id: int, *, limit: int = 100) -> list[AttendanceAdjustRequest]:
        return list(self.db.execute(
            select(AttendanceAdjustRequest)
            .where(AttendanceAdjustRequest.employee_id == employee_id)
            .order_by(AttendanceAdjustRequest.created_at.desc(), AttendanceAdjustRequest.id.desc())
            .limit(limit)
        ).scalars())

    # --- danh sách HCNS có kỳ + bộ lọc + phân trang (06/10/2026) -----------------

    @staticmethod
    def _dk_pham_vi(model, employee_ids: set[int] | None) -> list:
        return [] if employee_ids is None else [model.employee_id.in_(employee_ids)]

    def _dk_yc(self, *, employee_ids, loc: LocDon) -> list:
        """Mọi điều kiện của danh sách yêu cầu chỉnh công TRỪ trạng thái (đếm tab dùng chung)."""
        M = AttendanceAdjustRequest
        return [*self._dk_pham_vi(M, employee_ids), *dk_ky(COT_MOC_YC, loc), *dk_nguoi(M, loc)]

    def loc_requests(self, *, status: str | None, employee_ids: set[int] | None, loc: LocDon,
                     limit: int, offset: int) -> tuple[list[AttendanceAdjustRequest], int, dict]:
        """(trang, tổng, đếm theo trạng thái). Mới tạo nhất lên đầu."""
        M = AttendanceAdjustRequest
        dk = self._dk_yc(employee_ids=employee_ids, loc=loc)
        dem = dem_theo_trang_thai(self.db, M, dk)
        if status is not None:
            dk = [*dk, M.status == status]
        base = select(M).join(Employee, M.employee_id == Employee.id).where(*dk)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = list(self.db.execute(
            base.order_by(M.created_at.desc(), M.id.desc()).limit(limit).offset(offset)
        ).scalars())
        return rows, total, dem

    def lua_chon_requests(self, truong: str, *, employee_ids: set[int] | None) -> list[dict]:
        dk = self._dk_pham_vi(AttendanceAdjustRequest, employee_ids)
        if truong == "phong":
            return lua_chon_phong(self.db, AttendanceAdjustRequest, dk)
        return lua_chon_nhan_vien(self.db, AttendanceAdjustRequest, dk)

    def _dk_log(self, *, employee_ids, loc: LocDon, q: str | None,
                nhan: list[str] | None = None, cot_moc: dict = COT_MOC_LOG) -> list:
        M = AttendanceLog
        dk = [*self._dk_pham_vi(M, employee_ids), *dk_ky(cot_moc, loc), *dk_nguoi(M, loc)]
        if loc.diem is not None:
            dk.append(M.work_location_id == loc.diem)
        kw = (q or "").strip()
        if kw:
            like = f"%{kw.lower()}%"
            dk.append(or_(func.lower(Employee.full_name).like(like), func.lower(Employee.code).like(like)))
        # Lọc nhãn khuôn mặt: chọn nhiều là HOẶC. Giá trị lạ bị bỏ qua.
        chon = [M.mat_ket_qua.in_([n for n in nhan or [] if n in MAT_CO_NHAN])] if any(
            n in MAT_CO_NHAN for n in nhan or []) else []
        if NHAN_DA_BO in (nhan or []):
            chon.append(M.bo_luc.is_not(None))
        if chon:
            dk.append(or_(*chon))
        return dk

    def loc_logs(self, *, employee_ids: set[int] | None, loc: LocDon, q: str | None,
                 limit: int, offset: int, nhan: list[str] | None = None
                 ) -> tuple[list[AttendanceLog], int]:
        """Nhật ký chấm công phân trang ở máy chủ — thay trần 100 dòng cũ (06/10/2026)."""
        M = AttendanceLog
        dk = self._dk_log(employee_ids=employee_ids, loc=loc, q=q, nhan=nhan)
        base = select(M).join(Employee, M.employee_id == Employee.id).where(*dk)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = list(self.db.execute(
            base.order_by(M.checked_at.desc(), M.id.desc()).limit(limit).offset(offset)
        ).scalars())
        return rows, total

    def dem_nhan_logs(self, *, employee_ids: set[int] | None, loc: LocDon,
                      q: str | None) -> dict[str, int]:
        """Số lượt của từng nhãn khuôn mặt trong cùng kỳ và bộ lọc (KHÔNG tính nhãn đang chọn),
        một truy vấn. Lượt đã bỏ vẫn đếm ở nhãn khuôn mặt của nó, đúng như khi lọc."""
        M = AttendanceLog
        dieu_kien = [M.mat_ket_qua == n for n in MAT_CO_NHAN] + [M.bo_luc.is_not(None)]
        hang = self.db.execute(
            select(func.count(M.id), *[func.coalesce(func.sum(case((c, 1), else_=0)), 0)
                                       for c in dieu_kien])
            .select_from(M)
            .join(Employee, M.employee_id == Employee.id)
            .where(*self._dk_log(employee_ids=employee_ids, loc=loc, q=q))
        ).one()
        return {k: int(v) for k, v in zip(("tat_ca", *MAT_CO_NHAN, NHAN_DA_BO), hang)}

    def lua_chon_logs(self, truong: str, *, employee_ids: set[int] | None) -> list[dict]:
        M = AttendanceLog
        dk = self._dk_pham_vi(M, employee_ids)
        if truong == "phong":
            return lua_chon_phong(self.db, M, dk)
        if truong == "diem":
            rows = self.db.execute(
                select(WorkLocation.id, WorkLocation.name, func.count(M.id))
                .select_from(M)
                .join(Employee, M.employee_id == Employee.id)
                .join(WorkLocation, M.work_location_id == WorkLocation.id)
                .where(*dk)
                .group_by(WorkLocation.id, WorkLocation.name)
                .order_by(WorkLocation.name)
            ).all()
            return [{"id": i, "ten": t, "so": int(n)} for i, t, n in rows]
        return lua_chon_nhan_vien(self.db, M, dk)

    def live_adjust_days(self, employee_id: int, year: int, month: int) -> set:
        """Tập NGÀY CÔNG (`work_date`) mà NV đang có yêu cầu chỉnh công CÒN HIỆU LỰC trong tháng —
        nền cho hạn mức "tối đa N lần/tháng".

        Trả SET NGÀY chứ không trả số đếm: service cần vừa biết đã dùng bao nhiêu, vừa biết ngày
        sắp gửi có nằm sẵn trong đó không (quên cả giờ vào lẫn giờ ra của cùng một ngày phải gửi
        2 đơn, nhưng chỉ tính 1 lượt) — cả hai bằng MỘT truy vấn.

        `pending` cũng giữ chỗ như `approved` (chống gửi ồ ạt rồi duyệt sau); `rejected`/`cancelled`
        trả lại lượt."""
        last = calendar.monthrange(year, month)[1]
        rows = self.db.execute(
            select(AttendanceAdjustRequest.work_date).where(
                AttendanceAdjustRequest.employee_id == employee_id,
                AttendanceAdjustRequest.status.in_((REQ_PENDING, REQ_APPROVED)),
                AttendanceAdjustRequest.work_date >= date(year, month, 1),
                AttendanceAdjustRequest.work_date <= date(year, month, last),
            ).distinct()
        ).scalars()
        return set(rows)

    def count_pending_requests(self, *, employee_ids: set[int] | None = None,
                               start: date | None = None, end: date | None = None) -> int:
        """`start`/`end` lọc theo NGÀY CÔNG. Guard chốt công phải truyền khoảng của đúng tháng
        đang chốt — không lọc thì một đơn treo từ tháng 5 chặn chốt tháng 7, mà HCNS mở tháng 7
        ra chẳng thấy nó đâu để mà duyệt."""
        from sqlalchemy import func
        stmt = select(func.count()).select_from(AttendanceAdjustRequest).where(
            AttendanceAdjustRequest.status == REQ_PENDING)
        if employee_ids is not None:
            stmt = stmt.where(AttendanceAdjustRequest.employee_id.in_(employee_ids))
        if start is not None:
            stmt = stmt.where(AttendanceAdjustRequest.work_date >= start)
        if end is not None:
            stmt = stmt.where(AttendanceAdjustRequest.work_date <= end)
        return self.db.execute(stmt).scalar_one()

    # --- attendance_periods (Chốt công) ------------------------------------

    def get_period_by_ym(self, year: int, month: int) -> AttendancePeriod | None:
        return nho(self.db, ("ky_cong", year, month), lambda: self.db.execute(
            select(AttendancePeriod).where(AttendancePeriod.year == year, AttendancePeriod.month == month)
        ).scalars().first())

    def create_period(self, **fields) -> AttendancePeriod:
        p = AttendancePeriod(**fields)
        self.db.add(p)
        self.db.commit()
        self.db.refresh(p)
        return p

    def update_period(self, p: AttendancePeriod, **fields) -> AttendancePeriod:
        for k, v in fields.items():
            setattr(p, k, v)
        self.db.commit()
        self.db.refresh(p)
        return p

    def list_periods(self, *, limit: int = 36) -> list[AttendancePeriod]:
        return list(self.db.execute(
            select(AttendancePeriod).order_by(AttendancePeriod.year.desc(), AttendancePeriod.month.desc()).limit(limit)
        ).scalars())

    def list_period_lines(self, period_id: int) -> list[AttendancePeriodLine]:
        return list(self.db.execute(
            select(AttendancePeriodLine).where(AttendancePeriodLine.period_id == period_id)
            .order_by(AttendancePeriodLine.id)
        ).scalars())

    def period_employee_ids(self, period_id: int) -> set[int]:
        """Tập NV có dòng trong ảnh chụp kỳ công — khoá của `period_metrics_map`, không giải JSON."""
        return set(self.db.execute(
            select(AttendancePeriodLine.employee_id).where(AttendancePeriodLine.period_id == period_id)
        ).scalars())

    def count_period_lines(self, period_id: int) -> int:
        return int(self.db.execute(
            select(func.count()).select_from(AttendancePeriodLine)
            .where(AttendancePeriodLine.period_id == period_id)
        ).scalar() or 0)

    def period_cong_map(self, period_id: int) -> dict[int, float]:
        return {ln.employee_id: float(ln.total_cong) for ln in self.list_period_lines(period_id)}

    def period_metrics_map(self, period_id: int) -> dict[int, dict]:
        """{emp_id → {cong, ot_minutes, night_days}} từ snapshot kỳ công đã chốt — cho Lương
        cắm tăng ca + ca đêm (Pha 4a)."""
        return {
            ln.employee_id: {
                "cong": float(ln.total_cong),
                "ot_minutes": int(ln.ot_minutes or 0),
                "night_days": int(ln.night_days or 0),
                "holiday_cong": float(getattr(ln, "holiday_cong", 0) or 0),
                "restday_cong": float(getattr(ln, "restday_cong", 0) or 0),
                "plain_cong": float(getattr(ln, "plain_cong", 0) or 0),
                "le_nghi_cong": float(getattr(ln, "holiday_days", 0) or 0),
                # PHẢI khớp 1-1 với nhánh LIVE của `AttendanceService.metrics_map`. Thiếu ở đây
                # thì lương ĐỔI SỐ đúng lúc HCNS bấm Chốt công (draft một số, chốt xong một số).
                "excused_cong": float(getattr(ln, "excused_cong", 0) or 0),
                "paid_leave_days": float(getattr(ln, "paid_leave_days", 0) or 0),
                "ot_holiday_minutes": int(getattr(ln, "ot_holiday_minutes", 0) or 0),
                "ot_restday_minutes": int(getattr(ln, "ot_restday_minutes", 0) or 0),
                "late_off_days": _load_off_days(getattr(ln, "late_off_days_json", None)),
                "ca_lam": _load_ca_lam(getattr(ln, "ca_lam_json", None)),
                "ca_muc": _load_ca_muc(getattr(ln, "ca_lam_json", None)),
                "ot_days": _load_ot_days(getattr(ln, "ot_days_json", None)),
                "night_premium_minutes": float(getattr(ln, "night_premium_minutes", 0) or 0),
                "ot_night_normal_minutes": int(getattr(ln, "ot_night_normal_minutes", 0) or 0),
                "ot_night_restday_minutes": int(getattr(ln, "ot_night_restday_minutes", 0) or 0),
                "ot_night_holiday_minutes": int(getattr(ln, "ot_night_holiday_minutes", 0) or 0),
            }
            for ln in self.list_period_lines(period_id)
        }

    def delete_period_lines(self, period_id: int) -> None:
        for ln in self.list_period_lines(period_id):
            self.db.delete(ln)
        self.db.commit()

    def create_period_line(self, **fields) -> AttendancePeriodLine:
        ln = AttendancePeriodLine(**fields)
        self.db.add(ln)
        self.db.commit()
        self.db.refresh(ln)
        return ln

    # --- attendance_devices (Máy chấm công, 04/12/2026) ---------------------

    def get_device(self, device_id: int) -> AttendanceDevice | None:
        return self.db.get(AttendanceDevice, device_id)

    def get_device_by_hash(self, token_hash: str) -> AttendanceDevice | None:
        return self.db.execute(
            select(AttendanceDevice).where(AttendanceDevice.token_hash == token_hash)
        ).scalars().first()

    def devices_of_employee(self, employee_id: int, trang_thai: str) -> list[AttendanceDevice]:
        return list(self.db.execute(
            select(AttendanceDevice).where(AttendanceDevice.employee_id == employee_id,
                                           AttendanceDevice.trang_thai == trang_thai)
            .order_by(AttendanceDevice.id)
        ).scalars())

    def may_trung_van_tay(self, van_tay: str, *, tru_employee_id: int) -> list[tuple]:
        """Dòng `(máy, nhân viên)` của NGƯỜI KHÁC đang `dang_dung`/`cho_duyet` cùng vân tay."""
        M = AttendanceDevice
        return [tuple(r) for r in self.db.execute(
            select(M, Employee).join(Employee, M.employee_id == Employee.id)
            .where(M.van_tay == van_tay, M.employee_id != tru_employee_id,
                   M.trang_thai.in_((DEV_DANG_DUNG, DEV_CHO_DUYET)))
            .order_by(M.id)
        ).all()]

    def ten_phong(self, department_id: int | None) -> str | None:
        if department_id is None:
            return None
        return self.db.execute(
            select(Department.name).where(Department.id == department_id)).scalar_one_or_none()

    def create_device(self, *, commit: bool = True, **fields) -> AttendanceDevice:
        dev = AttendanceDevice(**fields)
        self.db.add(dev)
        if not commit:
            self.db.flush()
            return dev
        self.db.commit()
        self.db.refresh(dev)
        return dev

    def update_device(self, dev: AttendanceDevice, *, commit: bool = True, **fields) -> AttendanceDevice:
        for k, v in fields.items():
            setattr(dev, k, v)
        if not commit:
            self.db.flush()
            return dev
        self.db.commit()
        self.db.refresh(dev)
        return dev

    def _dk_may(self, *, employee_ids: set[int] | None, q: str | None) -> list:
        M = AttendanceDevice
        dk: list = []
        if employee_ids is not None:
            dk.append(M.employee_id.in_(employee_ids))
        kw = (q or "").strip()
        if kw:
            like = f"%{kw.lower()}%"
            dk.append(or_(func.lower(Employee.full_name).like(like), func.lower(Employee.code).like(like)))
        return dk

    def loc_devices(self, *, trang_thai: str | None, employee_ids: set[int] | None, q: str | None,
                    limit: int, offset: int) -> tuple[list[tuple], int, dict]:
        """(dòng `(máy, nhân viên, tên phòng)`, tổng, đếm theo tab). Chờ duyệt lên đầu, rồi mới nhất."""
        M = AttendanceDevice
        dk = self._dk_may(employee_ids=employee_ids, q=q)
        base_dem = select(M.trang_thai, func.count()).select_from(M).join(
            Employee, M.employee_id == Employee.id).where(*dk).group_by(M.trang_thai)
        theo = {t: int(n) for t, n in self.db.execute(base_dem).all()}
        dem = {"cho_duyet": theo.get(DEV_CHO_DUYET, 0), "dang_dung": theo.get(DEV_DANG_DUNG, 0),
               "all": sum(theo.values())}
        if trang_thai is not None:
            dk = [*dk, M.trang_thai == trang_thai]
        base = (select(M, Employee, Department.name).join(Employee, M.employee_id == Employee.id)
                .outerjoin(Department, Employee.department_id == Department.id).where(*dk))
        total = int(self.db.execute(
            select(func.count()).select_from(
                select(M.id).join(Employee, M.employee_id == Employee.id).where(*dk).subquery())
        ).scalar_one())
        cho_len_dau = (M.trang_thai != DEV_CHO_DUYET)
        rows = [tuple(r) for r in self.db.execute(
            base.order_by(cho_len_dau, M.requested_at.desc(), M.id.desc()).limit(limit).offset(offset)
        ).all()]
        return rows, total, dem

    def count_devices_cho_duyet(self, *, employee_ids: set[int] | None) -> int:
        M = AttendanceDevice
        stmt = select(func.count()).select_from(M).where(M.trang_thai == DEV_CHO_DUYET)
        if employee_ids is not None:
            stmt = stmt.where(M.employee_id.in_(employee_ids))
        return int(self.db.execute(stmt).scalar_one())

    def may_theo_ma_thiet_bi(self, ma_bam: str) -> list[AttendanceDevice]:
        """Máy `dang_dung`/`cho_duyet` (của bất kỳ ai) mang mã điện thoại này — luật H, I."""
        M = AttendanceDevice
        return list(self.db.execute(
            select(M).where(M.ma_thiet_bi == ma_bam, M.trang_thai.in_((DEV_DANG_DUNG, DEV_CHO_DUYET)))
            .order_by(M.id)
        ).scalars())

    # --- attendance_app_config (cài đặt app chấm công, 05/12/2026) -----------

    def lay_cau_hinh_app(self) -> AttendanceAppConfig | None:
        return self.db.execute(
            select(AttendanceAppConfig).order_by(AttendanceAppConfig.id).limit(1)
        ).scalars().first()

    def luu_cau_hinh_app(self, **fields) -> AttendanceAppConfig:
        """Sửa dòng duy nhất; chưa có thì tạo."""
        row = self.lay_cau_hinh_app()
        if row is None:
            row = AttendanceAppConfig()
            self.db.add(row)
        for k, v in fields.items():
            setattr(row, k, v)
        self.db.commit()
        self.db.refresh(row)
        return row

