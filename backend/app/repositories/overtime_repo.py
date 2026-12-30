"""Phiếu tăng ca data access — tầng DUY NHẤT chạm DB cho `overtime_requests`.
Không chứa luật nghiệp vụ (những thứ đó ở `OvertimeService`)."""
from __future__ import annotations

import calendar as _cal
from datetime import date, datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..models.employee import Employee
from ..models.overtime import (
    STATUS_APPROVED,
    STATUS_PENDING,
    STATUS_REJECTED,
    OvertimeRequest,
    STATUS_CANCELLED,
)
from ..models.role import SCOPE_ALL, SCOPE_DEPARTMENT, SCOPE_OWN
from ..models.yeu_cau_huy import LOAI_TANG_CA
from .loc_don_nhan_su import LocDon, loc_trang_thai, dk_ky, dk_nguoi, lua_chon_nhan_vien, lua_chon_phong
from .org_scope import dept_subtree_ids

COT_MOC = {"tao": (OvertimeRequest.created_at, False), "ngay_cong": (OvertimeRequest.work_date, True)}

# `cancelled` cũng là quyết định NV cần biết (huỷ hộ phiếu đã duyệt — D8, 08/09/2026).
_DECIDED = (STATUS_APPROVED, STATUS_REJECTED, STATUS_CANCELLED)
_LIVE = (STATUS_PENDING, STATUS_APPROVED)


class OvertimeRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # --- CRUD ---------------------------------------------------------------

    def create_request(self, *, commit: bool = True, **fields) -> OvertimeRequest:
        r = OvertimeRequest(**fields)
        self.db.add(r)
        if commit:
            self.db.commit()
            self.db.refresh(r)
        else:
            self.db.flush()
        return r

    def khoa_don(self, request_id: int) -> OvertimeRequest | None:
        """`SELECT ... FOR UPDATE`: đơn gốc sắp bị sửa khi đồng ý hủy."""
        return self.db.get(OvertimeRequest, request_id, with_for_update=True, populate_existing=True)

    def get_request(self, request_id: int) -> OvertimeRequest | None:
        return self.db.get(OvertimeRequest, request_id)

    def update_request(self, r: OvertimeRequest, *, commit: bool = True, **fields) -> OvertimeRequest:
        for key, value in fields.items():
            setattr(r, key, value)
        if commit:
            self.db.commit()
            self.db.refresh(r)
        else:
            self.db.flush()
        return r

    # --- scope-aware reads (own = phiếu của mình theo Employee.user_id; department =
    #     phiếu của phòng/tổ mình + cây con; all = tất cả). `overtime_requests` KHÔNG có cột
    #     user/phòng nên phải JOIN employees — giống hệt leave_repo. ---------------------

    def _scope_condition(self, *, scope: str, actor):
        if scope == SCOPE_ALL:
            return None
        if scope == SCOPE_OWN:
            return Employee.user_id == actor.id
        if scope == SCOPE_DEPARTMENT:
            dept_ids = dept_subtree_ids(self.db, actor.department_id)
            if not dept_ids:
                return Employee.user_id == actor.id
            return Employee.department_id.in_(dept_ids)
        raise ValueError(f"Unknown scope: {scope!r}")

    # --- danh sách có kỳ + bộ lọc + phân trang (06/10/2026) --------------------
    # SẮP XẾP: mới TẠO nhất lên đầu (chủ 23/09/2026). Lọc, đếm tab, cắt trang ĐỀU ở máy chủ và
    # dùng CHUNG một bộ điều kiện — số tab, tổng ở chân bảng và bảng không bao giờ lệch nhau.

    def _dk_loc(self, cond, loc: LocDon) -> list:
        """Phạm vi (`cond`) + kỳ + người — mọi điều kiện TRỪ trạng thái."""
        M = OvertimeRequest
        dk: list = [] if cond is None else [cond]
        dk += dk_ky(COT_MOC, loc)
        dk += dk_nguoi(M, loc)
        return dk

    def _loc(self, cond, loc: LocDon, status: str | None, limit: int,
             offset: int) -> tuple[list[OvertimeRequest], int, dict]:
        M = OvertimeRequest
        dk = self._dk_loc(cond, loc)
        dk, dem = loc_trang_thai(self.db, M, dk, status, LOAI_TANG_CA)
        base = select(M).join(Employee, M.employee_id == Employee.id).where(*dk)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = list(self.db.execute(
            base.order_by(M.created_at.desc(), M.id.desc()).limit(limit).offset(offset)).scalars())
        return rows, total, dem

    def loc_cua_nv(self, employee_id: int, *, loc: LocDon, status: str | None, limit: int,
                   offset: int) -> tuple[list[OvertimeRequest], int, dict]:
        """Tab "của tôi": `(trang, tổng, đếm theo trạng thái)`."""
        return self._loc(OvertimeRequest.employee_id == employee_id, loc, status, limit, offset)

    def loc_scoped(self, *, scope: str, actor, loc: LocDon, status: str | None, limit: int,
                   offset: int) -> tuple[list[OvertimeRequest], int, dict]:
        """Tab duyệt theo DATA-SCOPE. `loc.employee_id` chỉ THU HẸP bên trong phạm vi — gõ id
        người ngoài phạm vi thì `_scope_condition` vẫn cắt, kết quả rỗng chứ không lộ."""
        return self._loc(self._scope_condition(scope=scope, actor=actor), loc, status, limit, offset)

    def lua_chon(self, truong: str, *, scope: str, actor) -> list[dict]:
        cond = self._scope_condition(scope=scope, actor=actor)
        dk = [] if cond is None else [cond]
        if truong == "phong":
            return lua_chon_phong(self.db, OvertimeRequest, dk)
        return lua_chon_nhan_vien(self.db, OvertimeRequest, dk)

    def count_pending_scoped(self, *, scope: str, actor) -> int:
        """Số phiếu ĐANG CHỜ DUYỆT trong scope người gọi — nuôi badge sidebar (COUNT ở DB)."""
        stmt = (
            select(func.count(OvertimeRequest.id))
            .select_from(OvertimeRequest)
            .join(Employee, OvertimeRequest.employee_id == Employee.id)
            .where(OvertimeRequest.status == STATUS_PENDING)
        )
        cond = self._scope_condition(scope=scope, actor=actor)
        if cond is not None:
            stmt = stmt.where(cond)
        return int(self.db.execute(stmt).scalar_one())

    def count_pending_in_range(self, start: date, end: date) -> int:
        """Số phiếu tăng ca CÒN CHỜ DUYỆT có `work_date` trong [start, end] — guard chốt công.

        KHÁC `count_pending_scoped` (nuôi badge, lọc theo phạm vi người xem): ở đây đếm TOÀN BỘ,
        vì chốt công là việc của cả tháng chứ không của riêng phạm vi ai.

        Vì sao phải chặn (chủ chốt 15/08/2026): ảnh chụp đóng băng theo trạng thái LÚC CHỐT, mà
        từ 12/08 duyệt phiếu vào tháng đã chốt cũng bị chặn ⇒ phiếu treo lúc chốt thành NGÕ CỤT:
        không duyệt được, mà không duyệt thì không có tiền tăng ca. Gỡ ra bắt buộc phải mở lại kỳ
        công. Ba loại phiếu kia đã chặn đúng vì lý do này; tăng ca lọt cho tới hôm nay."""
        return int(self.db.execute(
            select(func.count()).select_from(OvertimeRequest).where(
                OvertimeRequest.status == STATUS_PENDING,
                OvertimeRequest.work_date >= start,
                OvertimeRequest.work_date <= end,
            )
        ).scalar_one())

    def count_my_unseen(self, employee_id: int) -> int:
        """Số phiếu của NV đã ĐƯỢC QUYẾT mà NV chưa xem — nuôi chuông Topbar."""
        stmt = select(func.count(OvertimeRequest.id)).where(
            OvertimeRequest.employee_id == employee_id,
            OvertimeRequest.status.in_(_DECIDED),
            OvertimeRequest.seen_by_employee_at.is_(None),
        )
        return int(self.db.execute(stmt).scalar_one())

    def mark_my_seen(self, employee_id: int) -> None:
        self.db.execute(
            update(OvertimeRequest)
            .where(
                OvertimeRequest.employee_id == employee_id,
                OvertimeRequest.status.in_(_DECIDED),
                OvertimeRequest.seen_by_employee_at.is_(None),
            )
            .values(seen_by_employee_at=datetime.now(timezone.utc))
        )
        self.db.commit()

    # --- nguồn cho Bảng công tháng -----------------------------------------

    def approved_in_range(self, start: date, end: date, *,
                          employee_id: int | None = None) -> list[OvertimeRequest]:
        """Phiếu ĐÃ DUYỆT có `work_date` trong [start, end] — Bảng công dùng để chặn TRẦN tiền
        tăng ca theo phiếu (phần giờ vượt ca nằm ngoài phiếu không ra tiền). `employee_id` lọc
        một người ngay trong SQL — đường chấm công chỉ cần phiếu của chính người bấm."""
        stmt = select(OvertimeRequest).where(
            OvertimeRequest.status == STATUS_APPROVED,
            OvertimeRequest.work_date >= start,
            OvertimeRequest.work_date <= end,
        )
        if employee_id is not None:
            stmt = stmt.where(OvertimeRequest.employee_id == employee_id)
        return list(self.db.execute(stmt).scalars())

    def sum_live_minutes_in_month(self, employee_id: int, year: int, month: int, *,
                                  exclude_id: int | None = None) -> int:
        """Tổng SỐ PHÚT của các phiếu CÒN HIỆU LỰC (chờ duyệt + đã duyệt) của 1 NV trong 1 tháng
        — nền cho trần giờ làm thêm Đ107. `exclude_id` để đường SỬA không tự đếm chính nó.

        Vì sao tính cả `pending`: chủ chốt 17/08/2026. Không giữ chỗ thì thợ gửi 10 phiếu vào 10
        ngày khác nhau (luật 1-phiếu/ngày không chặn giúp), mỗi phiếu lúc TẠO đều còn trong trần,
        rồi duyệt lần lượt ⇒ trần bị đi qua sạch. Từ chối / hủy phiếu là TRẢ CHỖ ngay, không job.

        Đây là số theo PHIẾU (đã cấp phép), KHÔNG phải giờ đã bấm máy — giờ thực luôn ≤ giờ phiếu
        vì `compute_day_cong` lấy GIAO của phiên chấm với cửa sổ phiếu."""
        last = _cal.monthrange(year, month)[1]
        stmt = select(
            func.coalesce(func.sum(OvertimeRequest.to_minute - OvertimeRequest.from_minute), 0)
        ).where(
            OvertimeRequest.employee_id == employee_id,
            OvertimeRequest.work_date >= date(year, month, 1),
            OvertimeRequest.work_date <= date(year, month, last),
            OvertimeRequest.status.in_(_LIVE),
        )
        if exclude_id is not None:
            stmt = stmt.where(OvertimeRequest.id != exclude_id)
        return int(self.db.execute(stmt).scalar_one() or 0)

    def live_for_day(self, employee_id: int, work_date: date, *,
                     exclude_id: int | None = None) -> list[OvertimeRequest]:
        """Phiếu còn hiệu lực (chờ duyệt hoặc đã duyệt) của 1 NV trong 1 ngày công — nền cho luật
        'tối đa 1 phiếu/ngày'. `exclude_id` để đường SỬA không tự đếm chính phiếu đang sửa."""
        stmt = select(OvertimeRequest).where(
            OvertimeRequest.employee_id == employee_id,
            OvertimeRequest.work_date == work_date,
            OvertimeRequest.status.in_(_LIVE),
        )
        if exclude_id is not None:
            stmt = stmt.where(OvertimeRequest.id != exclude_id)
        return list(self.db.execute(stmt).scalars())
