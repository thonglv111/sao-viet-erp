"""Authorization business logic.

Resolves whether a user's single role grants a given (module, action). Pure
business logic: it reads permissions through a repository and returns a decision —
the HTTP mapping (401/403) lives in the route/dependency layer.
"""
from __future__ import annotations

from sqlalchemy import event
from sqlalchemy.orm import Session

from ..models.role import SCOPE_ALL, SCOPE_DEPARTMENT, SCOPE_OWN
from ..phan_he import LUONG, module_bi_tat, tat
from ..models.user import User
from ..repositories.rbac_repo import RoleRepository

# Permission actions, mapped to the RolePermission boolean columns.
ACTION_READ = "read"
ACTION_CREATE = "create"
ACTION_UPDATE = "update"
ACTION_DELETE = "delete"
# Quyền chi tiết (Cách B) — hành động đặc thù ngoài CRUD.
ACTION_REASSIGN = "reassign"
ACTION_EXPORT = "export"
ACTION_VIEW_DEBT = "view_debt"
ACTION_VIEW_DISCOUNT = "view_discount"  # khach_hang: xem/sửa chiết khấu riêng theo khách
ACTION_APPROVE = "approve"  # bao_gia: duyệt báo giá (đổi trạng thái → Khách duyệt)
ACTION_MANAGE_STATUS = "manage_status"  # don_hang_ban: chốt / hủy đơn
ACTION_RESET_PASSWORD = "reset_password"  # nhan_su: đặt lại mật khẩu
# Nhóm 1 — thao tác đặc thù khác:
ACTION_LOCK = "lock"  # nhan_su: khóa / mở tài khoản
ACTION_REVOKE_SESSIONS = "revoke_sessions"  # nhan_su: thu hồi mọi phiên
ACTION_ASSIGN_ROLE = "assign_role"  # nhan_su: gán vai trò (đơn + hàng loạt)
ACTION_TRANSFER = "transfer"  # nhan_su: điều chuyển phòng ban / chức danh
ACTION_SET_HEAD = "set_head"  # phong_ban: đặt trưởng phòng
ACTION_REQUOTE = "requote"  # bao_gia: tạo bản mới (re-quote)
ACTION_MANAGE_PRICE = "manage_price"  # dm_*: cập nhật bảng giá theo mốc
ACTION_CANCEL = "cancel"  # bao_gia: hủy báo giá (→ Đã hủy) | don_hang_ban: hủy đơn
ACTION_MANAGE_PERMISSIONS = "manage_permissions"  # vai_tro: sửa ma trận phân quyền
ACTION_CLONE = "clone"  # dm_giay_vat_tu: nhân bản giấy
ACTION_TOGGLE_ACTIVE = "toggle_active"  # dm_giay_vat_tu: bật/tắt hoạt động
ACTION_REPARENT = "reparent"  # phong_ban: đổi cấp trên (cây tổ chức)
ACTION_VIEW_SALARY = "view_salary"  # nhan_su: xem lương/BHXH; luong: xem cấu hình lương
ACTION_EDIT_SALARY = "edit_salary"  # nhan_su: SỬA dữ liệu nhạy cảm hồ sơ (tách khỏi view_salary)
ACTION_ADJUST = "adjust"  # nhan_su (Chấm công): điều chỉnh công qua punch nguồn (chấm bù/sửa)
# cham_cong: XEM tab "Nhật ký chấm công" — tách khỏi `read` (chỉ mở Bảng công tháng) 11/08/2026.
# Bảng công là số đã tổng hợp; nhật ký là TỪNG LƯỢT BẤM kèm giờ + toạ độ của cả xưởng.
ACTION_VIEW_LOG = "view_log"
ACTION_APPROVE_EXCEPTION = "approve_exception"  # bao_gia: duyệt báo giá | don_hang_ban: sửa, hủy đơn đã chốt
ACTION_SET_CREDIT_TERMS = "set_credit_terms"  # khach_hang: sửa chính sách tài chính (hạn mức + điều khoản + chiết khấu/biên min-max)
ACTION_ASSIGN_WORK = "assign_work"  # san_xuat: tổ trưởng gán thợ vào công đoạn của lệnh đã phát
ACTION_RECORD_OUTPUT = "record_output"  # san_xuat: tổ trưởng ghi sản lượng đạt/hỏng cho bước (Lát 2)
ACTION_HANDOVER = "handover"  # san_xuat: tổ trưởng bàn giao số sang tổ kế + xác nhận nhận (Lát 2)
# kho (spec-kho-de-nghi §9.1) — 4 quyền chi tiết của module Kho:
ACTION_REQUEST = "request"  # kho: TẠO ĐỀ NGHỊ nhập/xuất (tách khỏi create = lập PHIẾU) | don_hang_ban: Xuất hàng
ACTION_VIEW_STOCK = "view_stock"  # kho: xem SỐ tồn (thiếu → chỉ thấy đèn tín hiệu 5 màu)
ACTION_VIEW_COST = "view_cost"  # kho: xem giá vốn & giá trị tồn (BRD §1.5 — chỉ KT + BGĐ)
ACTION_SET_THRESHOLD = "set_threshold"  # kho: khai ngưỡng tồn / cận tồn / tối đa
ACTION_POST = "post"  # kho: GHI SỔ phiếu (chốt tồn) — tách khỏi create (lập nháp) để giữ SoD
ACTION_CLOSE_BOOK = "close_book"  # kho: KHÓA KỲ (chốt sổ) + xem Báo cáo kho kế toán + export MISA
# cham_cong (mg 0194) — MỘT Ô = MỘT TAB. Tên động từ gọi đúng tên tab để màn hỏi cho khỏi lẫn.
ACTION_VIEW_TIMESHEET = "view_timesheet"          # tab Bảng công tháng
ACTION_APPROVE_LATE_EARLY = "approve_late_early"  # tab con Duyệt phiếu đi muộn / về sớm
ACTION_APPROVE_DEVICES = "approve_devices"        # tab Máy chấm công: duyệt / từ chối / thu hồi máy
ACTION_VIEW_FACE = "view_face"                    # xem ảnh chấm công, bỏ lượt chấm (mg 0506)
ACTION_MANAGE_LOCATIONS = "manage_locations"      # tab Điểm chấm công
ACTION_MANAGE_SHIFTS = "manage_shifts"            # tab Khai ca
ACTION_MANAGE_CALENDAR = "manage_calendar"        # tab Lịch & Ngày lễ
ACTION_VIEW_PAYROLL_TABLE = "view_payroll_table"  # luong: tab Bảng lương tháng
ACTION_MANAGE_SALARY_PROFILES = "manage_salary_profiles"  # luong: tab Lương nhân viên
ACTION_MANAGE_PIECE_RATES = "manage_piece_rates"          # luong: tab Lương khoán
ACTION_MANAGE_LEAVE_TYPES = "manage_leave_types"          # nghi_phep: danh mục loại nghỉ
ACTION_PLAN = "plan"                  # giao_hang: tab Yêu cầu chờ lên kế hoạch + phân công
ACTION_VIEW_DRIVERS = "view_drivers"  # giao_hang: tab Nhân viên giao hàng (lịch + KPI người khác)
# Dòng quyền theo tổ `to_sx_<id>` (mg 0302). KHÔNG hỏi qua `can()` trần: phạm vi của dòng quyết
# định tổ nào — đi qua `services/quyen_to.py`.
ACTION_RUN_ORDER = "run_order"            # Thực hiện lệnh
ACTION_CONFIRM_OUTPUT = "confirm_output"  # Xác nhận sản lượng
ACTION_WAREHOUSE = "warehouse"            # Kho
ACTION_CLOSE_SHORT = "close_short"        # kcs: Đóng lệnh thiếu (+ mở lại nhóm đã đóng)
ACTION_VIEW_COST_TOTAL = "view_cost_total"  # tinh_gia_thanh: Xem tổng giá vốn
# Ghi chú (24/12/2026): don_hang_ban — `update` chỉ thao tác đơn NHÁP (sửa, chốt, hủy); đơn đã chốt đi
# ACTION_APPROVE_EXCEPTION (lưu ý sản xuất, hủy đơn) và ACTION_REQUEST (Xuất hàng).

_ACTION_ATTR = {
    ACTION_READ: "can_read",
    ACTION_CREATE: "can_create",
    ACTION_UPDATE: "can_update",
    ACTION_DELETE: "can_delete",
    ACTION_REASSIGN: "can_reassign",
    ACTION_EXPORT: "can_export",
    ACTION_VIEW_DEBT: "can_view_debt",
    ACTION_VIEW_DISCOUNT: "can_view_discount",
    ACTION_APPROVE: "can_approve",
    ACTION_MANAGE_STATUS: "can_manage_status",
    ACTION_RESET_PASSWORD: "can_reset_password",
    ACTION_LOCK: "can_lock",
    ACTION_REVOKE_SESSIONS: "can_revoke_sessions",
    ACTION_ASSIGN_ROLE: "can_assign_role",
    ACTION_TRANSFER: "can_transfer",
    ACTION_SET_HEAD: "can_set_head",
    ACTION_REQUOTE: "can_requote",
    ACTION_MANAGE_PRICE: "can_manage_price",
    ACTION_CANCEL: "can_cancel",
    ACTION_MANAGE_PERMISSIONS: "can_manage_permissions",
    ACTION_CLONE: "can_clone",
    ACTION_TOGGLE_ACTIVE: "can_toggle_active",
    ACTION_REPARENT: "can_reparent",
    ACTION_VIEW_SALARY: "can_view_salary",
    ACTION_EDIT_SALARY: "can_edit_salary",
    ACTION_ADJUST: "can_adjust",
    ACTION_APPROVE_EXCEPTION: "can_approve_exception",
    ACTION_SET_CREDIT_TERMS: "can_set_credit_terms",
    ACTION_ASSIGN_WORK: "can_assign_work",
    ACTION_RECORD_OUTPUT: "can_record_output",
    ACTION_HANDOVER: "can_handover",
    ACTION_REQUEST: "can_request",
    ACTION_VIEW_STOCK: "can_view_stock",
    ACTION_VIEW_COST: "can_view_cost",
    ACTION_VIEW_LOG: "can_view_log",
    ACTION_SET_THRESHOLD: "can_set_threshold",
    ACTION_POST: "can_post",
    ACTION_CLOSE_BOOK: "can_close_book",
    ACTION_VIEW_TIMESHEET: "can_view_timesheet",
    ACTION_APPROVE_LATE_EARLY: "can_approve_late_early",
    ACTION_APPROVE_DEVICES: "can_approve_devices",
    ACTION_VIEW_FACE: "can_view_face",
    ACTION_MANAGE_LOCATIONS: "can_manage_locations",
    ACTION_MANAGE_SHIFTS: "can_manage_shifts",
    ACTION_MANAGE_CALENDAR: "can_manage_calendar",
    ACTION_VIEW_PAYROLL_TABLE: "can_view_payroll_table",
    ACTION_MANAGE_SALARY_PROFILES: "can_manage_salary_profiles",
    ACTION_MANAGE_PIECE_RATES: "can_manage_piece_rates",
    ACTION_MANAGE_LEAVE_TYPES: "can_manage_leave_types",
    ACTION_PLAN: "can_plan",
    ACTION_VIEW_DRIVERS: "can_view_drivers",
    ACTION_RUN_ORDER: "can_run_order",
    ACTION_CONFIRM_OUTPUT: "can_confirm_output",
    ACTION_WAREHOUSE: "can_warehouse",
    ACTION_CLOSE_SHORT: "can_close_short",
    ACTION_VIEW_COST_TOTAL: "can_view_cost_total",
}

_O_LUONG = frozenset({"can_view_salary", "can_edit_salary"})


_THE_HE_KHOA = "rbac_the_he"


def _tang_the_he(session, *_a) -> None:
    session.info[_THE_HE_KHOA] = session.info.get(_THE_HE_KHOA, 0) + 1


for _su_kien in ("after_flush", "after_commit", "after_soft_rollback"):
    event.listen(Session, _su_kien, _tang_the_he)


class AuthorizationService:
    def __init__(self, roles: RoleRepository) -> None:
        self.roles = roles
        # Memo trong ĐỜI MỘT instance. Instance tạo mỗi request (`deps.get_authorization_service`,
        # FastAPI cache dependency trong request) nên memo tự hết hạn khi request xong — không có
        # cache chéo request, sửa ma trận quyền là request sau thấy ngay. Trước đây mỗi `can()` /
        # `scope_for()` là một câu SELECT role_permissions (2–7 câu/request chỉ cho phân quyền).
        self._memo_quyen: dict[tuple[int, str], object] = {}
        self._memo_ds: dict[int, list] = {}
        self._the_he = 0

    def xoa_memo(self) -> None:
        """Bỏ memo — gọi khi CHÍNH request này vừa thêm/xoá dòng role_permissions rồi còn hỏi lại."""
        self._memo_quyen.clear()
        self._memo_ds.clear()

    def _kiem_the_he(self) -> None:
        """Phiên DB vừa ghi (flush/commit/rollback) ⇒ bỏ memo: dòng quyền có thể vừa thêm/xoá
        ngay trong phiên (test dùng một phiên cho nhiều lượt; route sửa ma trận rồi hỏi lại)."""
        info = getattr(getattr(self.roles, "db", None), "info", None)
        the_he = info.get(_THE_HE_KHOA, 0) if isinstance(info, dict) else 0
        if the_he != self._the_he:
            self._the_he = the_he
            self.xoa_memo()

    def _permissions_for(self, role_id: int) -> list:
        self._kiem_the_he()
        ds = self._memo_ds.get(role_id)
        if ds is None:
            ds = self.roles.permissions_for(role_id)
            self._memo_ds[role_id] = ds
        # Phân hệ tắt theo bản cài (`app.phan_he`): module của nó coi như không có dòng quyền.
        return [p for p in ds if not module_bi_tat(p.module_key)]

    def nap_ca_ma_tran(self, user: User) -> None:
        """Nạp cả ma trận quyền của vai bằng MỘT câu — gọi trước khi hỏi `can`/`scope_for` trên nhiều
        module trong cùng request (chấm đỏ thanh bên hỏi 15 kênh ⇒ 15 câu SELECT nếu không nạp)."""
        if user.role_id is not None:
            self._permissions_for(user.role_id)

    def _permission(self, role_id: int, module_key: str):
        self._kiem_the_he()
        if module_bi_tat(module_key):
            return None
        khoa = (role_id, module_key)
        if khoa in self._memo_quyen:
            return self._memo_quyen[khoa]
        ds = self._memo_ds.get(role_id)
        if ds is not None:
            # Đã nạp cả ma trận của vai trong request này — tra trong đó, khỏi thêm câu SQL.
            perm = next((p for p in ds if p.module_key == module_key), None)
        else:
            perm = self.roles.get_permission(role_id, module_key)
        self._memo_quyen[khoa] = perm
        return perm

    def can(self, user: User, module_key: str, action: str) -> bool:
        """True if the user's role grants `action` on `module_key`.

        A user with no role, or no permission row for the module, has no access.
        """
        attr = _ACTION_ATTR.get(action)
        if attr is None:
            raise ValueError(f"Unknown action: {action!r}")
        if user.role_id is None:
            return False
        # Tắt lương ⇒ hai ô lương của Hồ sơ nhân sự cũng chết (chúng dùng chung cho `nhan_su`).
        if attr in _O_LUONG and tat(LUONG):
            return False
        perm = self._permission(user.role_id, module_key)
        if perm is None:
            return False
        return bool(getattr(perm, attr))

    def readable_modules(self, user: User) -> list[str]:
        """Module keys the user's role can Read — drives sidebar/route gating."""
        if user.role_id is None:
            return []
        return [p.module_key for p in self._permissions_for(user.role_id) if p.can_read]

    def capabilities(self, user: User) -> list[dict]:
        """Full CRUD matrix of the user's role, per module (spec-09 UI action gating).
        Empty if the user has no role."""
        if user.role_id is None:
            return []
        tat_luong = tat(LUONG)
        return [
            {
                "module_key": p.module_key,
                "can_read": p.can_read,
                "can_create": p.can_create,
                "can_update": p.can_update,
                "can_delete": p.can_delete,
                "scope": p.scope,
                "can_reassign": p.can_reassign,
                "can_export": p.can_export,
                "can_view_debt": p.can_view_debt,
                "can_view_discount": p.can_view_discount,
                "can_approve": p.can_approve,
                "can_manage_status": p.can_manage_status,
                "can_reset_password": p.can_reset_password,
                "can_lock": p.can_lock,
                "can_revoke_sessions": p.can_revoke_sessions,
                "can_assign_role": p.can_assign_role,
                "can_transfer": p.can_transfer,
                "can_set_head": p.can_set_head,
                "can_requote": p.can_requote,
                "can_manage_price": p.can_manage_price,
                "can_cancel": p.can_cancel,
                "can_manage_permissions": p.can_manage_permissions,
                "can_clone": p.can_clone,
                "can_toggle_active": p.can_toggle_active,
                "can_reparent": p.can_reparent,
                "can_view_salary": p.can_view_salary and not tat_luong,
                "can_edit_salary": p.can_edit_salary and not tat_luong,
                "can_adjust": p.can_adjust,
                # ⚠️ `can_view_log` THIẾU Ở ĐÂY từ 11/08/2026 tới 15/08/2026 — ô "Xem Nhật ký chấm
                # công" cấp xong mà tab KHÔNG BAO GIỜ HIỆN, vì trình duyệt không nhận được cờ.
                # Máy chủ gác đúng nên bộ test API vẫn xanh; chỉ người ngồi bấm mới thấy.
                "can_view_log": p.can_view_log,
                "can_approve_exception": p.can_approve_exception,
                "can_set_credit_terms": p.can_set_credit_terms,
                "can_assign_work": p.can_assign_work,
                "can_record_output": p.can_record_output,
                "can_handover": p.can_handover,
                "can_request": p.can_request,
                "can_view_stock": p.can_view_stock,
                "can_view_cost": p.can_view_cost,
                "can_set_threshold": p.can_set_threshold,
                "can_post": p.can_post,
                "can_close_book": p.can_close_book,
                # cham_cong (mg 0194) — MỘT Ô = MỘT TAB. Thiếu ở ĐÂY thì ô lưu được, ma trận hiện
                # đúng, nhưng trình duyệt không biết ô đó tồn tại ⇒ tab không bao giờ hiện. Đây là
                # tầng thứ SÁU của chuỗi nối một ô quyền; năm tầng kia không thay được nó.
                "can_view_timesheet": p.can_view_timesheet,
                "can_approve_late_early": p.can_approve_late_early,
                "can_approve_devices": p.can_approve_devices,
                "can_view_face": p.can_view_face,
                "can_manage_locations": p.can_manage_locations,
                "can_manage_shifts": p.can_manage_shifts,
                "can_manage_calendar": p.can_manage_calendar,
                "can_view_payroll_table": p.can_view_payroll_table,
                "can_manage_salary_profiles": p.can_manage_salary_profiles,
                "can_manage_piece_rates": p.can_manage_piece_rates,
                "can_manage_leave_types": p.can_manage_leave_types,
                "can_plan": p.can_plan,
                "can_view_drivers": p.can_view_drivers,
                # Dòng quyền theo tổ (mg 0302) — giao diện Bàn tổ đọc qua `/teams`, nhưng ma trận
                # "của tôi" vẫn phải trả đủ cột để không có ô nào tàng hình.
                "can_run_order": p.can_run_order,
                "can_confirm_output": p.can_confirm_output,
                "can_warehouse": p.can_warehouse,
                "can_close_short": p.can_close_short,
                "can_view_cost_total": p.can_view_cost_total,
            }
            for p in self._permissions_for(user.role_id)
        ]

    def scope_for(self, user: User, module_key: str) -> str | None:
        """The data scope (own|department|all) the user's role has on a module, or
        None if the user has no permission row for it. Callers feed this to
        `apply_scope` to narrow a list query."""
        if user.role_id is None:
            return None
        perm = self._permission(user.role_id, module_key)
        return perm.scope if perm is not None else None


# --- Data-scope filtering (pure; reusable by any module's list query) -------


def scope_filter(*, scope: str, actor, owner_col, dept_col):
    """Build the SQLAlchemy filter expression for a scope, or None for `all`.

    `owner_col` / `dept_col` are the record's owner-user and owner-department
    columns (ORM attribute or Core column); `actor` is the requesting user (reads
    `.id` and `.department_id`). Pure: no session/HTTP coupling.
    """
    if scope == SCOPE_ALL:
        return None
    if scope == SCOPE_DEPARTMENT:
        return dept_col == actor.department_id
    if scope == SCOPE_OWN:
        return owner_col == actor.id
    raise ValueError(f"Unknown scope: {scope!r}")


def apply_scope(stmt, *, scope: str, actor, owner_col, dept_col):
    """Return `stmt` narrowed to the rows the scope allows (unchanged for `all`)."""
    condition = scope_filter(scope=scope, actor=actor, owner_col=owner_col, dept_col=dept_col)
    return stmt if condition is None else stmt.where(condition)
