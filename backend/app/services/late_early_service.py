"""Phiếu đi muộn / về sớm / nghỉ nửa buổi (module `di_muon`) — nghiệp vụ.

NV tự gửi phiếu → TỔ TRƯỞNG duyệt; HOẶC tổ trưởng khai hộ (duyệt luôn). Chép khuôn
`overtime_service`, khác 3 chỗ:

1. Bỏ trần 12h của tăng ca → trần là **1 ngày (1440′)**.
2. **Hai nhánh tiền** do người tạo tự chọn:
   - `leave_type_id = None` → không đụng quỹ phép; phần vắng KHÔNG được trả công.
   - `leave_type_id` khác None → tiêu `leave_cong` ngày phép (**làm tròn 0,5**) và phần vắng VẪN
     được trả như ngày phép (đủ mức nền từ 17/08/2026). ⚠️ Nhánh này ĐANG TẮT trên màn
     (`LateEarlyTab.tsx` comment khối "Trừ vào phép năm") — SVN không có nghỉ nửa ngày phép (chủ
     chốt 07/09/2026); giữ code, không dựng lại UI.
3. Tích trừ phép mà **hết phép** ⇒ chặn ngay, báo rõ còn bao nhiêu ngày.

Cả hai nhánh đều được MIỄN PHẠT đi muộn/về sớm đúng số phút đã xin (xử lý ở engine chấm công).
"""
from __future__ import annotations

import math
from datetime import date, datetime, timezone

from ..models.late_early import (
    STATUS_APPROVED,
    STATUS_CANCELLED,
    STATUS_PENDING,
    STATUS_REJECTED,
    LateEarlyRequest,
)
from ..models.role import SCOPE_ALL
from .bien_che import ly_do_ngoai_bien_che
from .duyet.dang_ky import LoiDuyet
from .duyet.loai import _don_nhan_su as don_duyet
from .duyet.loai import di_muon  # noqa: F401 — nạp là đăng ký loại với bộ máy duyệt
from ..repositories.audit_repo import AuditLogRepository
from ..repositories.employee_repo import EmployeeRepository
from ..repositories.late_early_repo import LateEarlyRepository
from .attendance_service import _khung_nghi
from .ky_cong_guard import ly_do_ky_cong_da_chot

# Trần độ dài MỘT phiếu: 1 ngày. (Vắng cả ngày thì dùng đơn NGHỈ PHÉP, không dùng phiếu này.)
MAX_ABSENT_MINUTES = 1440
# Mốc phút lớn nhất cho `to_minute` (2 ngày kể từ 00:00 ngày công) — chặn nhập bậy.
MAX_MINUTE = 2 * 1440
# Khung ca dự phòng khi NV chưa gán ca (không để chia cho 0).
_FALLBACK_WINDOW = 8 * 60


class LateEarlyError(Exception):
    """Base cho lỗi miền phiếu đi muộn / về sớm."""


class LateEarlyValidationError(LateEarlyError):
    """Sai dữ liệu, hoặc chuyển trạng thái không hợp lệ."""


class LateEarlyNotFound(LateEarlyError):
    """Không tìm thấy phiếu."""


class LateEarlyForbidden(LateEarlyError):
    """Không được phép thao tác trên phiếu này."""


class NoLinkedEmployee(LateEarlyError):
    """Tài khoản chưa gắn hồ sơ NV — không tự gửi phiếu được."""


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    return v or None


def hhmm(minute: int) -> str:
    """Phút-trên-trục-ngày-công → 'HH:MM' (kèm '+1' nếu sang hôm sau) để hiển thị/audit."""
    m = int(minute)
    day, rem = divmod(m, 1440)
    return f"{rem // 60:02d}:{rem % 60:02d}" + (f" (+{day})" if day else "")


# Kiểu vắng suy theo khung ca (06/10/2026 dời từ màn Đi muộn/về sớm lên máy chủ để lọc được ở
# máy chủ). PHẢI giữ đúng luật của `elKindOf` ở frontend: dung sai mép ca 10 phút; ca qua đêm thì
# giờ đồng hồ trước giờ vào ca được đẩy sang trục "hôm sau".
DUNG_SAI_MEP_CA = 10
KIEU_VANG = ("late", "early", "half", "mid")


def kieu_vang(tu: int, den: int, ca_bd: int | None, ca_kt: int | None,
              qua_dem: bool | None) -> str | None:
    """`late` đi muộn / `early` về sớm / `half` nghỉ nửa buổi / `mid` vắng giữa ca; không biết ca
    ⇒ None (không khớp kiểu nào)."""
    if ca_bd is None or ca_kt is None:
        return None
    kt = ca_kt + (1440 if (qua_dem or ca_kt <= ca_bd) else 0)
    if kt <= ca_bd:
        return None
    dem = kt > 1440

    def truc(m: int) -> int:
        return m + 1440 if dem and m < ca_bd else m

    a, b = truc(tu), truc(den)
    nua = (kt - ca_bd) / 2
    phut = b - a
    if phut <= 0:
        return None
    if a <= ca_bd + DUNG_SAI_MEP_CA and phut < nua:
        return "late"
    if b >= kt - DUNG_SAI_MEP_CA and phut < nua:
        return "early"
    if phut >= nua:
        return "half"
    return "mid"


class LateEarlyService:
    def __init__(self, late_early: LateEarlyRepository, employees: EmployeeRepository,
                 audit: AuditLogRepository, attendance=None, leaves=None) -> None:
        self.late_early = late_early
        self.employees = employees
        self.audit = audit
        # AttendanceRepository | None — để lấy KHUNG CA mà quy số phút vắng ra ngày phép.
        self.attendance = attendance
        # LeaveService | None — để hỏi số ngày phép còn lại. Một chiều, không vòng service↔service
        # (LeaveService chỉ đọc LateEarlyRepository, không đọc service này).
        self.leaves = leaves

    # --- helpers ------------------------------------------------------------

    def _may(self, ham, *a, **kw) -> None:
        """Gọi bộ máy duyệt; lỗi của nó đổi sang lỗi của màn đi muộn. Không commit."""
        try:
            ham(self.late_early.db, *a, **kw)
        except LoiDuyet as e:
            self.late_early.db.rollback()
            raise (LateEarlyForbidden if e.http == 403 else LateEarlyValidationError)(e.message) from None

    def _employee_for_user(self, user):
        emp = self.employees.get_by_user_id(user.id)
        if emp is None:
            raise NoLinkedEmployee("Tài khoản của bạn chưa gắn hồ sơ nhân viên.")
        return emp

    def has_employee(self, *, user) -> bool:
        return self.employees.get_by_user_id(user.id) is not None

    def _shift_window(self, employee, work_date: date) -> int:
        """Số phút CHUẨN của ca hôm đó — mẫu số quy phút vắng ra ngày phép. Dùng ĐÚNG khung ca
        mà `compute_day_cong` dùng để tính công, nếu không sẽ có hai mẫu số trong cùng một ngày."""
        if self.attendance is None:
            return _FALLBACK_WINDOW
        shift_id = self.employees.shift_id_on(employee, work_date)
        shift = self.attendance.get_shift(shift_id) if shift_id is not None else None
        if shift is None:
            return _FALLBACK_WINDOW
        end = shift.end_minute + (1440 if shift.is_overnight else 0)
        # Cùng mẫu số với `compute_day_cong`: trừ NGHỈ GIỮA CA (07/09/2026) — nửa buổi của ca 7:30–16:30
        # nghỉ trưa 1h là 240/480 = 0,5, không phải 240/540.
        nghi = _khung_nghi(shift.start_minute, shift.is_overnight,
                           getattr(shift, "break_start_minute", None),
                           getattr(shift, "break_end_minute", None))
        tru = (min(end, nghi[1]) - max(shift.start_minute, nghi[0])) if nghi else 0
        return max(1, end - shift.start_minute - max(0, tru))

    @staticmethod
    def _round_half(frac: float) -> float:
        """Làm tròn LÊN theo nửa ngày (chủ chốt): vắng ≤ nửa ca → 0,5 ngày; vượt → 1,0.
        Quỹ phép chỉ có số tròn đẹp (12 → 11,5 → 11), đúng cách xưởng hay ghi sổ."""
        return min(1.0, math.ceil(max(0.0, frac) * 2) / 2)

    def _leave_cong_for(self, employee, work_date: date, minutes: int) -> float:
        return self._round_half(minutes / self._shift_window(employee, work_date))

    # --- tạo phiếu ----------------------------------------------------------

    def _validate_window(self, employee_id: int, work_date: date, from_minute, to_minute,
                         *, exclude_id: int | None = None) -> tuple[int, int]:
        """Dùng chung cho TẠO + SỬA: biên phút · to>from · ≤1 ngày · **tối đa 1 phiếu còn hiệu
        lực/ngày**. `exclude_id` để lúc SỬA không tự đếm chính phiếu đang sửa."""
        if work_date is None:
            raise LateEarlyValidationError("Cần chọn ngày công.")
        try:
            from_minute, to_minute = int(from_minute), int(to_minute)
        except (TypeError, ValueError):
            raise LateEarlyValidationError("Giờ xin vắng không hợp lệ.")
        if from_minute < 0 or to_minute > MAX_MINUTE:
            raise LateEarlyValidationError("Giờ xin vắng ngoài phạm vi cho phép.")
        if to_minute <= from_minute:
            raise LateEarlyValidationError("Giờ kết thúc phải sau giờ bắt đầu.")
        if to_minute - from_minute > MAX_ABSENT_MINUTES:
            raise LateEarlyValidationError(
                "Vắng quá 1 ngày thì dùng đơn nghỉ phép, không dùng phiếu này."
            )
        if self.late_early.live_for_day(employee_id, work_date, exclude_id=exclude_id):
            raise LateEarlyValidationError(
                "Ngày này đã có phiếu xin vắng — sửa hoặc hủy phiếu cũ trước."
            )
        return from_minute, to_minute

    def _resolve_leave(self, employee, work_date: date, minutes: int,
                       leave_type_id, *, exclude_id: int | None = None) -> tuple[int | None, float]:
        """Quy phần vắng ra ngày phép + CHẶN khi hết phép. Trả (leave_type_id, leave_cong).

        Tick "trừ phép" = nghỉ CÓ LƯƠNG, nên người ăn khoán / khoán km bị chặn y như đơn nghỉ nguyên
        ngày (khách chốt 15/09/2026, PRD bù lỗ §00 F)."""
        if leave_type_id is None:
            return None, 0.0
        chan = getattr(self.leaves, "chan_phep_khoan", None)
        if chan is not None:
            try:
                chan(employee, leave_type_id)
            except Exception as e:                    # LeaveValidationError → lỗi của MÀN phiếu giờ
                if e.__class__.__name__ == "LeaveValidationError":
                    raise LateEarlyValidationError(str(e)) from None
                raise
        leave_cong = self._leave_cong_for(employee, work_date, minutes)
        if self.leaves is None:
            return int(leave_type_id), leave_cong
        remaining = self.leaves.remaining_for(
            employee=employee, leave_type_id=int(leave_type_id), year=work_date.year,
            exclude_late_early_id=exclude_id,
        )
        if remaining is None:                      # loại nghỉ không giới hạn hạn mức
            return int(leave_type_id), leave_cong
        if leave_cong > remaining + 1e-9:
            raise LateEarlyValidationError(
                f"Không đủ phép năm: phiếu này cần {leave_cong:g} ngày, "
                f"còn lại {remaining:g} ngày. Bỏ tick 'Trừ vào phép năm' để xin không lương."
            )
        return int(leave_type_id), leave_cong

    def _chan_tu_duyet(self, employee_id: int, *, scope: str | None, actor) -> None:
        """Không TỰ ký phiếu của mình khi phạm vi chỉ là tổ (07/09/2026) — dùng chung cho nút
        Duyệt lẫn đường "khai hộ" (khai hộ = duyệt luôn; bản rà liên thông E1, 08/09/2026).
        Phạm vi toàn công ty (HCNS/GĐ) là cấp cuối nên vẫn được."""
        if scope is None or scope == SCOPE_ALL:
            return
        me = self.employees.get_by_user_id(actor.id)
        if me is not None and me.id == employee_id:
            raise LateEarlyForbidden("Không tự duyệt phiếu xin vắng của chính mình — nhờ cấp trên duyệt.")

    def _guard_scope(self, emp, *, scope: str | None, actor) -> None:
        """Chặn GHI ra ngoài tầm dữ liệu của người gọi.

        Quyền `approve` chỉ trả lời "được duyệt hay không", KHÔNG trả lời "được duyệt CHO AI".
        Thiếu chốt này thì tổ trưởng tổ A duyệt được phiếu của người tổ B — mà chính họ không
        thấy phiếu đó trên màn của mình (đường ĐỌC đã lọc scope). Phiếu duyệt là dữ liệu RA
        TIỀN: miễn phạt, hoàn công, trừ quỹ phép năm."""
        if scope is None:
            return    # gọi nội bộ / unit test dựng tay ⇒ giữ hành vi cũ
        if not self.employees.can_access(employee=emp, scope=scope, actor=actor):
            raise LateEarlyForbidden("Nhân viên này ngoài phạm vi quản lý của bạn.")

    def create_request(self, *, actor, work_date: date, from_minute: int, to_minute: int,
                       reason=None, employee_id=None, leave_type_id=None,
                       auto_approve: bool = False, scope: str | None = None) -> LateEarlyRequest:
        """Tạo phiếu. `employee_id` != None = tổ trưởng khai HỘ; `auto_approve` = duyệt luôn."""
        if employee_id is not None:
            emp = self.employees.get_by_id(employee_id)
            if emp is None:
                raise LateEarlyValidationError("Không tìm thấy nhân viên.")
            self._guard_scope(emp, scope=scope, actor=actor)
        else:
            emp = self._employee_for_user(actor)

        ly_do_bc = ly_do_ngoai_bien_che(emp, self.employees.list_events(emp.id), work_date)
        if ly_do_bc:
            raise LateEarlyValidationError(ly_do_bc)             # ngày ngoài biên chế (D10)
        from_minute, to_minute = self._validate_window(emp.id, work_date, from_minute, to_minute)
        lt_id, leave_cong = self._resolve_leave(
            emp, work_date, to_minute - from_minute, leave_type_id
        )

        approved = bool(auto_approve)
        if approved:
            # Khai hộ có thể xong ngay ⇒ tháng đã chốt phải chặn ở đây (miễn phạt, trừ phép). Ai được
            # duyệt, có được tự duyệt hay không là việc của luồng duyệt, không lọc thêm ở service.
            self._chan_neu_ky_cong_da_chot(work_date, "khai phiếu đi muộn / về sớm đã duyệt")
        r = self.late_early.create_request(
            commit=False, employee_id=emp.id, work_date=work_date, from_minute=from_minute,
            to_minute=to_minute, reason=_clean(reason),
            leave_type_id=lt_id, leave_cong=leave_cong,
            status=STATUS_PENDING, created_by=actor.id,
        )
        self._may(don_duyet.gui, "di_muon", r.id, actor=actor, lap_ho=approved)
        self.audit.create(
            actor_user_id=actor.id,
            action="create_late_early_request" + ("_approved" if r.status == STATUS_APPROVED else ""),
            target=f"late_early_request:{r.id}",
            detail=(f"{emp.code} {work_date} {hhmm(from_minute)}–{hhmm(to_minute)}"
                    + (f" · trừ {leave_cong:g} ngày phép" if lt_id else " · không trừ phép")),
        )
        return r

    # --- đọc ----------------------------------------------------------------

    def my_requests(self, *, user, limit: int = 100) -> list[LateEarlyRequest]:
        emp = self._employee_for_user(user)
        return self.late_early.list_by_employee(emp.id, limit=limit)

    def list_requests(self, *, scope: str, actor, status: str | None = None, loc,
                      page: int = 1, size: int = 50) -> tuple[list[LateEarlyRequest], int, dict]:
        """Danh sách theo DATA-SCOPE người gọi ⇒ tổ trưởng chỉ thấy & duyệt được người trong tổ.
        Trả `(trang, tổng, đếm theo trạng thái)` — lọc, đếm, cắt trang đều ở máy chủ (06/10/2026).

        Lọc KIỂU vắng (`loc.kieu`) suy từ ca mặc định của từng người nên chạy ở đây bằng Python
        trên tập đã cắt phạm vi + kỳ, rồi mới đếm và cắt trang — số tab luôn khớp với bảng."""
        offset = max(0, (page - 1) * size)
        if not loc.kieu:
            rows, total = self.late_early.loc_scoped(scope=scope, actor=actor, loc=loc,
                                                     status=status, limit=size, offset=offset)
            return rows, total, self.late_early.dem_theo_tab(scope=scope, actor=actor, loc=loc)
        muon = set(loc.kieu)
        khop = [(rid, st) for rid, st, tu, den, ca_bd, ca_kt, qua_dem
                in self.late_early.hang_kem_ca(scope=scope, actor=actor, loc=loc)
                if kieu_vang(tu, den, ca_bd, ca_kt, qua_dem) in muon]
        dem: dict[str, int] = {}
        for _, st in khop:
            dem[st] = dem.get(st, 0) + 1
        dem["tat_ca"] = len(khop)
        ids = [rid for rid, st in khop if status is None or st == status]
        return self.late_early.lay_theo_ids(ids[offset:offset + size]), len(ids), dem

    def lua_chon(self, truong: str, *, scope: str, actor) -> list[dict]:
        return self.late_early.lua_chon(truong, scope=scope, actor=actor)

    def count_pending(self, *, scope: str, actor) -> int:
        return self.late_early.count_pending_scoped(scope=scope, actor=actor)

    def my_unseen_count(self, *, user) -> int:
        emp = self.employees.get_by_user_id(user.id)
        return self.late_early.count_my_unseen(emp.id) if emp is not None else 0

    def mark_seen(self, *, user) -> None:
        emp = self.employees.get_by_user_id(user.id)
        if emp is not None:
            self.late_early.mark_my_seen(emp.id)

    # --- duyệt / từ chối / hủy ----------------------------------------------

    def _chan_neu_ky_cong_da_chot(self, ngay: date, viec: str) -> None:
        """Phiếu đi muộn/về sớm duyệt xong là MIỄN PHẠT + có thể TRỪ PHÉP — cả hai đều ra tiền,
        nên tháng đã chốt thì không đụng nữa."""
        if self.attendance is None:
            return
        loi = ly_do_ky_cong_da_chot(self.attendance, ngay, viec=viec)
        if loi:
            raise LateEarlyValidationError(loi)

    def _decide(self, *, actor, request_id: int, duyet: bool, note,
                scope: str | None) -> LateEarlyRequest:
        r = self.late_early.get_request(request_id)
        if r is None:
            raise LateEarlyNotFound("Không tìm thấy phiếu xin vắng.")
        self._may(don_duyet.quyet, "di_muon", r.id, actor=actor, duyet=duyet, y_kien=_clean(note),
                  con_cho=r.status == STATUS_PENDING, employee_id=r.employee_id, scope=scope)
        self.late_early.db.commit()
        return r

    def approve(self, *, actor, request_id: int, note=None,
                scope: str | None = None) -> LateEarlyRequest:
        return self._decide(actor=actor, request_id=request_id, duyet=True, note=note, scope=scope)

    def reject(self, *, actor, request_id: int, note,
               scope: str | None = None) -> LateEarlyRequest:
        if not _clean(note):
            raise LateEarlyValidationError("Từ chối phải ghi lý do.")
        return self._decide(actor=actor, request_id=request_id, duyet=False, note=note, scope=scope)

    def bulk_approve(self, *, actor, request_ids, note=None,
                     scope: str | None = None) -> list[LateEarlyRequest]:
        """Duyệt cả mẻ. Phiếu không-còn-chờ hoặc NGOÀI SCOPE thì BỎ QUA, không vỡ mẻ."""
        out: list[LateEarlyRequest] = []
        for rid in request_ids or []:
            r = self.late_early.get_request(rid)
            if r is None or r.status != STATUS_PENDING:
                continue
            try:
                out.append(self.approve(actor=actor, request_id=rid, note=note, scope=scope))
            except LateEarlyForbidden:
                continue   # ngoài tổ ⇒ bỏ qua, rơi vào `skipped` như phiếu đã xử lý
        return out

    def bulk_reject(self, *, actor, request_ids, note,
                    scope: str | None = None) -> list[LateEarlyRequest]:
        if not _clean(note):
            raise LateEarlyValidationError("Từ chối phải ghi lý do.")
        out: list[LateEarlyRequest] = []
        for rid in request_ids or []:
            r = self.late_early.get_request(rid)
            if r is None or r.status != STATUS_PENDING:
                continue
            try:
                out.append(self.reject(actor=actor, request_id=rid, note=note, scope=scope))
            except LateEarlyForbidden:
                continue
        return out

    def update_request(self, *, actor, request_id: int, work_date: date, from_minute: int,
                       to_minute: int, reason=None, leave_type_id=None) -> LateEarlyRequest:
        """Sửa phiếu ĐANG CHỜ DUYỆT. Chỉ người TẠO sửa được, và chỉ khi còn `pending`."""
        r = self.late_early.khoa_don(request_id)
        if r is None:
            raise LateEarlyNotFound("Không tìm thấy phiếu xin vắng.")
        if r.created_by != actor.id:
            raise LateEarlyForbidden("Bạn chỉ sửa được phiếu do mình tạo.")
        if r.status != STATUS_PENDING:
            raise LateEarlyValidationError("Chỉ sửa được phiếu đang chờ duyệt.")
        from_minute, to_minute = self._validate_window(
            r.employee_id, work_date, from_minute, to_minute, exclude_id=r.id
        )
        emp = self.employees.get_by_id(r.employee_id)
        lt_id, leave_cong = self._resolve_leave(
            emp, work_date, to_minute - from_minute, leave_type_id, exclude_id=r.id
        )
        # Sửa = đóng lượt cũ rồi gửi lại trong cùng một giao dịch, để điều kiện được xét lại.
        self._may(don_duyet.dong, "di_muon", r.id, "Người lập sửa phiếu.")
        self.late_early.update_request(
            r, commit=False, work_date=work_date, from_minute=from_minute, to_minute=to_minute,
            reason=_clean(reason), leave_type_id=lt_id, leave_cong=leave_cong,
        )
        self._may(don_duyet.gui, "di_muon", r.id, actor=actor)
        self.audit.create(actor_user_id=actor.id, action="late_early_updated",
                          target=f"late_early_request:{r.id}",
                          detail=f"{work_date} {hhmm(from_minute)}–{hhmm(to_minute)}")
        return r

    def cancel(self, *, actor, request_id: int, is_manager: bool = False,
               scope: str | None = None) -> LateEarlyRequest:
        """Hủy phiếu: người TẠO tự hủy, hoặc người có quyền duyệt hủy hộ (trong tổ mình)."""
        r = self.late_early.khoa_don(request_id)
        if r is None:
            raise LateEarlyNotFound("Không tìm thấy phiếu xin vắng.")
        if is_manager and r.created_by != actor.id:
            emp = self.employees.get_by_id(r.employee_id)
            if emp is not None:
                self._guard_scope(emp, scope=scope, actor=actor)
        if not is_manager and r.created_by != actor.id:
            raise LateEarlyForbidden("Bạn chỉ hủy được phiếu do mình tạo.")
        if r.status not in (STATUS_PENDING, STATUS_APPROVED):
            raise LateEarlyValidationError("Phiếu này không còn để hủy.")
        if r.status == STATUS_APPROVED:
            self._chan_neu_ky_cong_da_chot(r.work_date, "hủy phiếu đi muộn / về sớm đã duyệt")
        cho_duyet = r.status == STATUS_PENDING
        self.late_early.update_request(r, commit=False, status=STATUS_CANCELLED)
        if cho_duyet:
            self._may(don_duyet.dong, "di_muon", r.id, "Phiếu đã hủy.")
        self.audit.create(actor_user_id=actor.id, action="late_early_cancelled",
                          target=f"late_early_request:{r.id}", detail="→ cancelled")
        return r
