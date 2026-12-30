"""Chấm công GPS routes (module `nhan_su`, lát Chấm công).

- Cấu hình điểm chấm công + xem toàn bộ log: gated on `nhan_su` (HR).
- Tự chấm công (me/status, check, me/logs): chỉ cần đăng nhập + có hồ sơ NV nối tài khoản
  (self-service, không cần quyền module) — công nhân dùng tài khoản của mình.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated

from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from .. import phan_he
from ..config import settings
from ..phan_he import APP_DIEN_THOAI, CHAM_CONG, chan_khi_tat
from ..deps import (
    get_current_user,
    CurrentUser,
    get_attendance_service,
    get_authorization_service,
    get_department_repository,
    get_employee_repository,
    require_permission,
)
from ..khuon_mat import so_khop
from ..models.attendance import MAT_NGHI_GIA
from ..models.role import SCOPE_ALL
from ..models.user import User
from ..doi_tuong_nhan import MAN_NHAN_SU
from ..realtime import hub
from ..repositories.employee_repo import EmployeeRepository
from ..repositories.loc_don_nhan_su import LocDon
from ..repositories.rbac_repo import DepartmentRepository
from ..schemas.loc_danh_sach import LuaChonLoc
from ._tra_json import tra_json
from ..schemas.attendance import (
    AppConfigOut,
    AppInfoOut,
    AdjustIn,
    AnhMauOut,
    NgayChamCongOut,
    NgayCongIn,
    NhatKyNgayOut,
    ThuHoiNgayIn,
    LamAnhMauOut,
    AdjustQuotaOut,
    AdjustRequestOut,
    AdjustRequestsOut,
    ApproveRequestIn,
    AttendanceLogOut,
    AttendanceLogsOut,
    AttendanceNotifyOut,
    CheckIn,
    CheckResultOut,
    DayDetailOut,
    DeviceOut,
    DevicesOut,
    RejectDeviceIn,
    RevokeDeviceIn,
    SoMatIn,
    SoMatOut,
    OtConfirmCandidatesOut,
    OtConfirmIn,
    OtConfirmResultOut,
    MyShiftOut,
    MayChamOut,
    MyStatusOut,
    NearestLocationOut,
    PreviewOut,
    RejectRequestIn,
    RequestAdjustIn,
    TodayKpiOut,
    HeSoNgay,
    HolidayMark,
    PeriodActionIn,
    AttendancePeriodOut,
    ShiftChangeOut,
    ShiftChangesOut,
    ShiftPlanCellOut,
    ShiftPlanOut,
    ShiftPlanSaveIn,
    ShiftPlanSaveOut,
    TimesheetDay,
    TimesheetOut,
    TimesheetRow,
    TodaySummaryOut,
    WorkLocationIn,
    WorkLocationOut,
    WorkLocationsOut,
    WorkShiftIn,
    WorkShiftOut,
    WorkShiftsOut,
)
from ..services.duyet import may as duyet_may
from ..services.duyet.loai._don_nhan_su import duoc_xem
from ..services.bang_cong_excel import MEDIA_XLSX, loc_nhan_vien, xuat_bang_cong
from ..services.rbac_service import AuthorizationService
from ..services import tin_dich_danh
from ..services.app_cham_cong import MIME_APK, doc_thong_tin_app, doc_van_tay_header
from ..services.may_cham_cong import COOKIE_MAX_AGE, COOKIE_MAY, COOKIE_PATH
from ..storage import LuongTep
from ..services.attendance_service import (
    AttendanceConflict,
    AttendanceError,
    AttendanceForbidden,
    AttendanceNotFound,
    AttendanceService,
    AttendanceValidationError,
    NoLinkedEmployee,
    min_to_hhmm,
)

router = APIRouter(prefix="/api/attendance", tags=["attendance"],
                   dependencies=[Depends(chan_khi_tat(CHAM_CONG))])

# Màn CHẤM CÔNG có khoá RIÊNG từ 10/08/2026 — trước đây dùng chung `nhan_su` với màn Hồ sơ
# nhân sự, nên cấp quyền xem hồ sơ là mở luôn bảng công cả công ty.
#
# Các ô của màn này:
#   read    — Bảng công tháng + Nhật ký chấm công
#   adjust  — Chấm bù / sửa lượt bấm ⚠️
#   lock    — Chốt kỳ / Mở lại kỳ ⚠️ (TÁCH khỏi `adjust` 10/08/2026: một cú bấm đóng băng đầu
#             vào lương toàn nhà máy, không được đi kèm quyền sửa công thường ngày)
#   approve — Duyệt yêu cầu chỉnh công
#   approve_devices — Duyệt máy chấm công (tab Máy chấm công; ô chi tiết riêng, tách khỏi `approve`)
#   update  — Cấu hình chấm công: Điểm chấm công · Khai ca · Lịch & Ngày lễ (gác cả ĐỌC lẫn
#             GHI — trước đây đường đọc chỉ đòi `read` nên vai chỉ-xem đọc được toạ độ + bán
#             kính mọi điểm chấm công và lưới phân ca cả tháng)
MODULE = "cham_cong"
# Tab "Yêu cầu chỉnh công" có khoá RIÊNG (11/08/2026) — trước đây xem thì dùng chung
# `cham_cong:read`, duyệt thì dùng chung `cham_cong:adjust`. Duyệt yêu cầu chỉnh công là
# việc của người QUẢN tổ/phòng, còn `cham_cong:read` thì ai xem bảng công cũng có.
# Phạm vi chỉ `department` / `all` — duyệt yêu cầu của chính mình là vô nghĩa.
MODULE_YC_CHINH_CONG = "yeu_cau_chinh_cong"

# TỰ PHỤC VỤ (tách 10/08/2026) — một ô quyền cho MỌI việc người lao động làm với hồ sơ của CHÍNH
# MÌNH: tự chấm công, xem công/phiếu lương của mình, tự gửi đơn nghỉ / phiếu tăng ca / xin tạm ứng.
# Trước đây nhóm này không gác gì (chỉ cần đăng nhập) nên không có cách nào tắt cho một vai.
# Ba hàng rào cũ GIỮ NGUYÊN (phải có hồ sơ NV nối tài khoản · trong bán kính điểm chấm công · đúng
# khung giờ ca) — chúng chống lạm dụng, còn ô này chống truy cập.
# Ô `self_service` ĐÃ BỎ 15/08/2026 (chủ chốt). Dữ liệu của CHÍNH MÌNH là quyền đương nhiên của
# mọi tài khoản đăng nhập — xem công / phiếu / đơn của mình, và gửi · sửa · huỷ đơn của mình.
# Chặn nó là chặn người ta đi làm, chứ không bảo vệ được gì: mọi đường `/me` đã tự lọc theo hồ sơ
# gắn với tài khoản, không đọc sang ai được.
# Ba hàng rào thật GIỮ NGUYÊN: phải có hồ sơ NV nối tài khoản · trong bán kính điểm chấm công ·
# đúng khung giờ ca. Cái quyết định THẤY MÀN NÀO vẫn là ô của chính màn đó.
MODULE_TU_PHUC_VU = "self_service"
SelfUser = Annotated[User, Depends(get_current_user)]

# Ô THAO TÁC của Tự phục vụ (tách 11/08/2026). `SelfUser` (= `read`) chỉ cho XEM công / phiếu /
# đơn của chính mình; mọi đường GHI — chấm công, gửi · sửa · huỷ đơn nghỉ, phiếu tăng ca, xin đi
# muộn, xin tạm ứng, sửa hồ sơ của mình — đòi ô này.
# GHI LÀ GHI — phải có ô THAO TÁC của chính màn này (chủ chốt 15/08/2026: *"tôi chưa bật thao tác
# vẫn bấm gửi đơn được nè"*). Bấm giờ · gửi yêu cầu chỉnh công · xin đi muộn đều là ĐƯỜNG GHI,
# không phải "xem dữ liệu của mình".
#
# Khác với `SelfUser` (đọc phần của mình — quyền đương nhiên, xem chú thích ở trên).
SelfWriter = Annotated[User, Depends(require_permission(MODULE, "create"))]

Service = Annotated[AttendanceService, Depends(get_attendance_service)]
Employees = Annotated[EmployeeRepository, Depends(get_employee_repository)]
Depts = Annotated[DepartmentRepository, Depends(get_department_repository)]
Authz = Annotated[AuthorizationService, Depends(get_authorization_service)]


def _scope_for(authz: AuthorizationService, user: User) -> str:
    """Phạm vi dữ liệu của người gọi trên nhan_su (own/department/all). Mặc định own (an toàn)."""
    return authz.scope_for(user, MODULE) or "own"


def _chan_neu_khong_toan_cong_ty(authz: AuthorizationService, user: User, viec: str) -> None:
    """CHỐT / MỞ LẠI kỳ công là việc TOÀN CÔNG TY ⇒ đòi phạm vi `all`, không nhận `own`/`department`.

    Vì sao chặn chứ không thu hẹp theo phạm vi: kỳ công là MỘT bản ghi cho cả công ty
    (`attendance_periods` khoá theo năm+tháng), và chốt kỳ là chụp ảnh bảng công của TẤT CẢ nhân sự
    rồi ghi thành số liệu chốt — bảng lương khi kỳ đã khoá đọc đúng ảnh chụp đó. Cho người quản một
    tổ chốt "phần của tổ mình" thì kỳ thành nửa vời: nửa công ty có số liệu chốt, nửa kia không, mà
    bảng lương không có cách nào biết nửa nào là nửa nào.

    ⚠️ LỖ HỔNG ĐÃ ĐO ĐƯỢC 10/08/2026: trước bản vá này, endpoint chỉ hỏi "có quyền chấm bù không",
    KHÔNG hỏi người bấm quản ai. Test dựng vai phạm vi `own` bấm chốt kỳ ⇒ CHỐT ĐƯỢC, và ảnh chụp
    ra 2 dòng thuộc 2 phòng ban — tức đóng băng đầu vào lương của cả nhà máy. `Mở lại kỳ` còn nặng
    hơn: nó XOÁ SẠCH ảnh chụp đó.

    Hôm nay chưa ai nổ vì chỉ Giám đốc và TP HCNS có quyền chấm bù, cả hai đều phạm vi cả công ty.
    Đây là quả mìn chờ đúng ngày phân quyền hẹp lại."""
    if _scope_for(authz, user) != SCOPE_ALL:
        raise HTTPException(
            status_code=403,
            detail=(
                f"{viec} là việc của cả công ty — tài khoản của bạn chỉ có phạm vi trong "
                "tổ/phòng. Nhờ người có phạm vi toàn công ty thực hiện."
            ),
        )


def _ghi_cau_hinh_chung(action: str, viec: str, o_tab: str):
    """Dependency cho các đường GHI vào dữ liệu DÙNG CHUNG cả nhà máy: điểm chấm công · khai ca ·
    lịch & ngày lễ (chủ chốt 15/08/2026).

    Ba thứ đó không thuộc một tổ nào: đổi lịch lễ hay sửa khai ca là đổi CÔNG của toàn bộ nhân
    viên. Người phạm vi "Của tôi" / "Cả phòng" mà sửa được thì họ đụng vào bảng công của cả công
    ty — cùng loại rủi ro với Chốt kỳ công, nên dùng chung một hàng rào.

    Đòi thêm ô chi tiết của tab (`o_tab`, 15/10/2026): Thao tác Chấm công nay LUÔN BẬT cho mọi vai
    (mg 0412 — tự chấm, xin chỉnh công), nên riêng nó không còn phân biệt được ai sửa dữ liệu chung.

    Trả về `User` để endpoint dùng như `require_permission` bình thường."""

    doi_o = require_permission(MODULE, action)
    doi_tab = require_permission(MODULE, o_tab)

    # ⚠️ KHÔNG dùng `Annotated[...]` ở đây: file bật `from __future__ import annotations` nên chú
    # thích kiểu thành CHUỖI, mà chuỗi đó lại tham chiếu `action` — biến của closure, không nằm
    # trong globals. FastAPI giải không ra ⇒ coi `user` là tham số QUERY và trả 422 "Field
    # required". Tham số mặc định thì `Depends(...)` được tính NGAY, không qua chú thích.
    def _dep(authz: AuthorizationService = Depends(get_authorization_service),
             user: User = Depends(doi_o), _tab: User = Depends(doi_tab)) -> User:
        _chan_neu_khong_toan_cong_ty(authz, user, viec)
        return user

    return _dep


def _set_may_cookie(response: Response, raw: str) -> None:
    """Cookie nhận diện máy chấm công (khuôn `_set_refresh_cookie` của auth). Đăng xuất / đổi mật
    khẩu KHÔNG xoá cookie này — nó thuộc về máy, không thuộc phiên đăng nhập."""
    response.set_cookie(
        key=COOKIE_MAY, value=raw, max_age=COOKIE_MAX_AGE, httponly=True,
        secure=settings.is_production, samesite="lax", path=COOKIE_PATH,
    )


def _raise(exc: Exception) -> None:
    if isinstance(exc, AttendanceConflict):
        raise HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, AttendanceNotFound):
        raise HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, AttendanceForbidden):
        raise HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, (AttendanceValidationError, NoLinkedEmployee)):
        raise HTTPException(status_code=400, detail=str(exc))
    raise exc


def _an_mat(log, *, anh: bool = True, ket_qua: bool = False) -> AttendanceLogOut:
    """Bản trả ra của một lượt. Mặc định là bản CỦA CHÍNH NGƯỜI CHẤM: thấy ảnh mình, KHÔNG thấy kết
    quả so mặt. Cờ `khuon_mat` tắt thì không trả gì về ảnh. Gác ở đây vì ẩn trên màn mà số còn trong
    JSON là lộ."""
    out = AttendanceLogOut.model_validate(log)
    bat = not phan_he.tat(phan_he.KHUON_MAT)
    if not (bat and anh):
        out.anh_url = None
    if not (bat and ket_qua):
        out.mat_ket_qua = None
        out.mat_giong_ten = None
    elif out.mat_ket_qua == MAT_NGHI_GIA:
        out.mat_khong_giong = so_khop.khong_giong_mau(log.mat_diem, log.mat_giong_employee_id)
    return out


def _log_out(log, emp_names: dict[int, str], loc_names: dict[int, str], *,
             anh: bool = True, ket_qua: bool = False) -> AttendanceLogOut:
    out = _an_mat(log, anh=anh, ket_qua=ket_qua)
    if ket_qua and not phan_he.tat(phan_he.KHUON_MAT) and log.mat_giong_employee_id is not None:
        out.mat_giong_ten = emp_names.get(log.mat_giong_employee_id)
    out.employee_name = emp_names.get(log.employee_id)
    if log.work_location_id is not None:
        out.location_name = loc_names.get(log.work_location_id)
    return out


def _shift_out(s) -> WorkShiftOut:
    return WorkShiftOut(
        id=s.id, name=s.name, start_time=min_to_hhmm(s.start_minute),
        end_time=min_to_hhmm(s.end_minute), is_overnight=s.is_overnight,
        night_multiplier=float(getattr(s, "night_multiplier", 1.3) or 1.3),
        grace_minutes=s.grace_minutes,
        break_start_time=(min_to_hhmm(s.break_start_minute)
                          if getattr(s, "break_start_minute", None) is not None else None),
        break_end_time=(min_to_hhmm(s.break_end_minute)
                        if getattr(s, "break_end_minute", None) is not None else None),
        meal_allowance=s.meal_allowance, shift_allowance=s.shift_allowance,
        is_active=s.is_active, ca_san_xuat=bool(getattr(s, "ca_san_xuat", True)), note=s.note,
    )


# --- work shifts / ca kíp (HR) ----------------------------------------------


@router.get("/shifts", response_model=WorkShiftsOut)
def list_shifts(
    svc: Service,
    user: Annotated[User, Depends(require_permission(MODULE, "manage_shifts"))],
) -> WorkShiftsOut:
    return WorkShiftsOut(items=[_shift_out(s) for s in svc.list_shifts()], **svc.gio_cong_chuan_info())


# Endpoint `/ca-lam` ĐÃ BỎ (2026-08-10) cùng hai ô "Ca làm riêng" ở màn Máy / Phòng ban: máy chạy
# liên tục, ca khai một chỗ duy nhất tại danh mục Ca kíp bên dưới.


@router.post("/shifts", response_model=WorkShiftOut, status_code=status.HTTP_201_CREATED)
def create_shift(
    body: WorkShiftIn,
    svc: Service,
    user: Annotated[User, Depends(_ghi_cau_hinh_chung("create", "Khai ca", "manage_shifts"))],
) -> WorkShiftOut:
    try:
        s = svc.create_shift(
            actor=user, name=body.name, start_time=body.start_time, end_time=body.end_time,
            is_overnight=body.is_overnight, grace_minutes=body.grace_minutes,
            meal_allowance=body.meal_allowance, shift_allowance=body.shift_allowance,
            night_multiplier=body.night_multiplier, note=body.note,
            ca_san_xuat=body.ca_san_xuat,
            break_start_time=body.break_start_time, break_end_time=body.break_end_time,
        )
    except AttendanceError as exc:
        _raise(exc)
    return _shift_out(s)


@router.put("/shifts/{shift_id}", response_model=WorkShiftOut)
def update_shift(
    shift_id: int,
    body: WorkShiftIn,
    svc: Service,
    user: Annotated[User, Depends(_ghi_cau_hinh_chung("update", "Khai ca", "manage_shifts"))],
) -> WorkShiftOut:
    try:
        s = svc.update_shift(
            actor=user, shift_id=shift_id, name=body.name, start_time=body.start_time,
            end_time=body.end_time, is_overnight=body.is_overnight,
            grace_minutes=body.grace_minutes, meal_allowance=body.meal_allowance,
            shift_allowance=body.shift_allowance, night_multiplier=body.night_multiplier,
            note=body.note, is_active=body.is_active, ca_san_xuat=body.ca_san_xuat,
            break_start_time=body.break_start_time, break_end_time=body.break_end_time,
        )
    except AttendanceError as exc:
        _raise(exc)
    return _shift_out(s)


@router.delete("/shifts/{shift_id}", status_code=204)
def delete_shift(
    shift_id: int,
    svc: Service,
    user: Annotated[User, Depends(_ghi_cau_hinh_chung("delete", "Khai ca", "manage_shifts"))],
):
    try:
        svc.delete_shift(actor=user, shift_id=shift_id)
    except AttendanceError as exc:
        _raise(exc)


# --- lưới phân ca tháng (khai ca NV × ngày) ---------------------------------


@router.get("/shift-plan", response_model=ShiftPlanOut)
def get_shift_plan(
    svc: Service,
    authz: Authz,
    # ⚠️ ĐỌC cũng đòi ô CẤU HÌNH, không phải ô Xem. Trước 10/08/2026 đường đọc chỉ đòi `read`:
    # vai chỉ-xem không thấy tab nhưng vẫn gọi thẳng API đọc được toạ độ + bán kính mọi điểm
    # chấm công và lưới phân ca cả tháng. Giao diện ẩn tab, máy chủ thì không — đúng Luật 2.
    user: Annotated[User, Depends(require_permission(MODULE, "manage_shifts"))],
    year: int,
    month: int,
    department_id: int | None = None,
) -> Response:
    """Lưới khai ca của một tháng. Lọc theo scope người gọi — tổ trưởng (scope
    `department`) chỉ thấy và sửa được tổ mình."""
    try:
        data = svc.shift_plan(
            year=year, month=month, department_id=department_id,
            scope=_scope_for(authz, user), actor=user,
        )
    except AttendanceError as exc:
        _raise(exc)
    # Lưới cả xưởng là ~200 nghìn ô mà chỉ vài chục dạng khác nhau: ô GIỐNG HỆT nhau dùng chung một
    # `ShiftPlanCellOut` đã kiểm (khoá = bộ trường-giá trị, mọi trường là None/bool/int/str), rồi ghi
    # JSON thẳng một lượt (`_tra_json`).
    o_da_kiem: dict[tuple, ShiftPlanCellOut] = {}

    def _o(v: dict) -> ShiftPlanCellOut:
        k = tuple(v.items())
        m = o_da_kiem.get(k)
        if m is None:
            m = o_da_kiem[k] = ShiftPlanCellOut.model_validate(v)
        return m

    rows = [{**r, "days": {k: _o(v) for k, v in r["days"].items()}} for r in data["rows"]]
    return tra_json(ShiftPlanOut, dict(
        year=data["year"], month=data["month"], days_in_month=data["days_in_month"],
        locked=data["locked"], calendar=data["calendar"],
        shifts=[_shift_out(s) for s in data["shifts"]], rows=rows,
    ))


@router.put("/shift-plan", response_model=ShiftPlanSaveOut)
def save_shift_plan(
    body: ShiftPlanSaveIn,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(_ghi_cau_hinh_chung("update", "Khai ca (lưới phân ca)", "manage_shifts"))],
) -> ShiftPlanSaveOut:
    """Ghi hàng loạt ô lưới trong MỘT request (không lặp N request). Ô không hợp lệ
    trả về trong `rejected` kèm lý do thay vì bị bỏ qua im lặng."""
    try:
        res = svc.set_shift_plan(
            year=body.year, month=body.month,
            cells=[c.model_dump() for c in body.cells],
            scope=_scope_for(authz, user), actor=user,
        )
    except AttendanceError as exc:
        _raise(exc)
    return ShiftPlanSaveOut(**res)


# --- lịch sử thay đổi ca + hộp thư của NV (chủ 28/07/2026) ------------------


@router.get("/shift-changes", response_model=ShiftChangesOut)
def list_shift_changes(
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    year: int | None = None,
    month: int | None = None,
    employee_id: int | None = None,
    kind: str | None = None,
) -> ShiftChangesOut:
    """Lịch sử đổi ca cho HCNS/quản lý — CẢ HAI lớp (ô lưới + ca nền).

    Lọc theo scope như `shift-plan`: tổ trưởng chỉ thấy tổ mình. `kind` để tách riêng
    *Sửa tay* (`day`) / *Ca nền* (`base`)."""
    rows = svc.shift_changes(
        scope=_scope_for(authz, user), actor=user,
        year=year, month=month, employee_id=employee_id, kind=kind,
    )
    return ShiftChangesOut(items=[ShiftChangeOut(**r) for r in rows])


@router.get("/my-shift-changes", response_model=ShiftChangesOut)
def my_shift_changes(svc: Service, user: SelfUser, unseen: bool = False) -> ShiftChangesOut:
    """Hộp thư "ca của tôi vừa bị đổi" — mọi NV có tài khoản đều xem được của CHÍNH mình,
    không cần quyền quản lý. `unseen=true` chỉ lấy tin CHƯA ĐỌC (khối báo ở màn Công của tôi)."""
    rows = svc.my_shift_changes(user=user, unseen_only=unseen)
    return ShiftChangesOut(items=[ShiftChangeOut(**r) for r in rows])


@router.post("/my-shift-changes/seen", response_model=AttendanceNotifyOut)
def mark_my_shift_changes_seen(svc: Service, user: SelfUser) -> AttendanceNotifyOut:
    svc.mark_shift_changes_seen(user=user)
    return AttendanceNotifyOut(unseen_shift_changes=0)


@router.get("/notify-summary", response_model=AttendanceNotifyOut)
def notify_summary(svc: Service, authz: Authz, user: SelfUser) -> AttendanceNotifyOut:
    """Số nuôi badge + toast real-time (SSE đẩy `shift_changed` → FE gọi lại hàm này)."""
    cho = (svc.may_cham_cho_duyet(scope=_scope_for(authz, user), actor=user)
           if authz.can(user, MODULE, "approve_devices") else 0)
    return AttendanceNotifyOut(unseen_shift_changes=svc.unseen_shift_changes(user=user),
                               may_cham_cho_duyet=cho,
                               chinh_cong_cho_toi=duyet_may.so_viec_cho_toi(svc.employees.db, "chinh_cong", user.id))


# --- work locations (HR) ----------------------------------------------------


@router.get("/locations", response_model=WorkLocationsOut)
def list_locations(
    svc: Service,
    # ⚠️ ĐỌC cũng đòi ô CẤU HÌNH, không phải ô Xem. Trước 10/08/2026 đường đọc chỉ đòi `read`:
    # vai chỉ-xem không thấy tab nhưng vẫn gọi thẳng API đọc được toạ độ + bán kính mọi điểm
    # chấm công và lưới phân ca cả tháng. Giao diện ẩn tab, máy chủ thì không — đúng Luật 2.
    user: Annotated[User, Depends(require_permission(MODULE, "manage_locations"))],
) -> WorkLocationsOut:
    return WorkLocationsOut(items=[WorkLocationOut.model_validate(l) for l in svc.list_locations()])


@router.post("/locations", response_model=WorkLocationOut, status_code=status.HTTP_201_CREATED)
def create_location(
    body: WorkLocationIn,
    svc: Service,
    user: Annotated[User, Depends(_ghi_cau_hinh_chung("create", "Điểm chấm công", "manage_locations"))],
) -> WorkLocationOut:
    try:
        loc = svc.create_location(
            actor=user, name=body.name, latitude=body.latitude, longitude=body.longitude,
            radius_m=body.radius_m, note=body.note,
        )
    except AttendanceError as exc:
        _raise(exc)
    return WorkLocationOut.model_validate(loc)


@router.put("/locations/{location_id}", response_model=WorkLocationOut)
def update_location(
    location_id: int,
    body: WorkLocationIn,
    svc: Service,
    user: Annotated[User, Depends(_ghi_cau_hinh_chung("update", "Điểm chấm công", "manage_locations"))],
) -> WorkLocationOut:
    try:
        loc = svc.update_location(
            actor=user, location_id=location_id, name=body.name, latitude=body.latitude,
            longitude=body.longitude, radius_m=body.radius_m, note=body.note, is_active=body.is_active,
        )
    except AttendanceError as exc:
        _raise(exc)
    return WorkLocationOut.model_validate(loc)


@router.delete("/locations/{location_id}", status_code=204)
def delete_location(
    location_id: int,
    svc: Service,
    user: Annotated[User, Depends(_ghi_cau_hinh_chung("delete", "Điểm chấm công", "manage_locations"))],
):
    try:
        svc.delete_location(actor=user, location_id=location_id)
    except AttendanceError as exc:
        _raise(exc)


# --- self check-in (authenticated + linked employee) ------------------------


@router.get("/me/status", response_model=MyStatusOut)
def my_status(request: Request, svc: Service, user: SelfUser) -> MyStatusOut:
    st = svc.my_status(user=user, may_token=request.cookies.get(COOKIE_MAY),
                       app=doc_thong_tin_app(request.headers),
                       van_tay=doc_van_tay_header(request.headers))
    last = st.get("last_check")
    shift = st.get("shift")
    today = st.get("today")
    return MyStatusOut(
        has_employee=st["has_employee"],
        employee_name=st.get("employee_name"),
        next_action=st.get("next_action"),
        ot_mode=st.get("ot_mode", False),
        can_check=st.get("can_check", False),
        check_block_reason=st.get("check_block_reason"),
        may_cham=MayChamOut(**st["may_cham"]) if st.get("may_cham") is not None else None,
        last_check=_an_mat(last) if last is not None else None,
        locations_configured=st["locations_configured"],
        shift=(MyShiftOut(id=shift.id, name=shift.name,
                          start_time=min_to_hhmm(shift.start_minute),
                          end_time=min_to_hhmm(shift.end_minute),
                          is_overnight=shift.is_overnight)
               if shift is not None else None),
        today=TodaySummaryOut(**today) if today is not None else None,
    )


@router.post("/me/preview", response_model=PreviewOut)
def preview(body: CheckIn, request: Request, svc: Service, user: SelfUser) -> PreviewOut:
    """Dry-run geofence (không ghi log) cho card chấm 'sống' — self-service."""
    try:
        res = svc.preview(user=user, latitude=body.latitude, longitude=body.longitude,
                          accuracy=body.accuracy, may_token=request.cookies.get(COOKIE_MAY))
    except AttendanceError as exc:
        _raise(exc)
    return PreviewOut(**res)


@router.post("/check", response_model=CheckResultOut)
def check(body: CheckIn, request: Request, response: Response, svc: Service,
          user: SelfWriter) -> CheckResultOut:
    token = request.cookies.get(COOKIE_MAY)
    try:
        res = svc.check(user=user, luot=body.luot, latitude=body.latitude, longitude=body.longitude,
                        accuracy=body.accuracy, may_token=token, van_tay=body.van_tay,
                        user_agent=request.headers.get("user-agent"),
                        app=doc_thong_tin_app(request.headers), gps_gia=body.gps_gia, anh=body.anh)
    except AttendanceError as exc:
        _raise(exc)
    # Mã mới (tự nhận / yêu cầu đổi máy) hoặc chấm thành công bằng máy cũ (gia hạn thêm 400 ngày).
    # Lượt bị giữ vẫn trả 200 để Set-Cookie không bị mất.
    ma = res.get("cookie_token") or (token if res.get("device_id") is not None else None)
    if ma:
        _set_may_cookie(response, ma)
    if res.get("bao_nguoi_duyet"):
        _notify_device_pending()
    nearest = res["nearest_location"]
    return CheckResultOut(
        success=res["success"],
        within_range=res["within_range"],
        check_type=res["check_type"],
        ot_mode=res.get("ot_mode", False),
        distance_m=res["distance_m"],
        nearest_location=(NearestLocationOut(id=nearest.id, name=nearest.name, radius_m=nearest.radius_m)
                          if nearest is not None else None),
        vi_tri_gan_dung=res.get("vi_tri_gan_dung", False),
        message=res["message"],
        log=_an_mat(res["log"]) if res["log"] is not None else None,
        may_cho_duyet=bool(res.get("may_cho_duyet", False)),
    )


@router.get("/me/logs", response_model=AttendanceLogsOut)
def my_logs(svc: Service, user: SelfUser) -> AttendanceLogsOut:
    try:
        logs = svc.my_logs(user=user)
    except AttendanceError as exc:
        _raise(exc)
    loc_names = {l.id: l.name for l in svc.list_locations()}
    # Chỉ cần TÊN — trước gọi cả `my_status` (ca, lượt kế, tóm tắt hôm nay…) chỉ để lấy tên.
    name = svc.my_employee_name(user=user)
    emp_names = {logs[0].employee_id: name} if logs else {}
    return AttendanceLogsOut(items=[_log_out(l, emp_names, loc_names) for l in logs])


@router.get("/me/timesheet", response_model=TimesheetOut)
def my_timesheet(
    svc: Service,
    depts: Depts,
    user: SelfUser,
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
) -> TimesheetOut:
    """Bảng công tháng CỦA CHÍNH NV (self-service — chỉ cần login + hồ sơ NV, không cần quyền)."""
    try:
        data = svc.my_timesheet(user=user, year=year, month=month)
    except AttendanceError as exc:
        _raise(exc)
    return TimesheetOut(
        year=data["year"], month=data["month"], days_in_month=data["days_in_month"],
        standard_cong=data.get("standard_cong"),
        holidays=[HolidayMark(**h) for h in data.get("holidays", [])],
        he_so_ngay=HeSoNgay(**data.get("he_so_ngay", {})),
        rows=_timesheet_rows(svc, depts, data),
    )


# --- all logs (HR) ----------------------------------------------------------


@router.get("/logs", response_model=AttendanceLogsOut)
def list_logs(
    svc: Service,
    employees: Employees,
    authz: Authz,
    # Ô RIÊNG `view_log` (11/08/2026) — KHÔNG dùng chung `read` với Bảng công tháng.
    # Bảng công là số công đã tổng hợp; nhật ký là TỪNG LƯỢT BẤM kèm giờ + toạ độ của từng người,
    # cả xưởng. Ai cần xem công để tính lương thì không đương nhiên cần đọc dấu chân từng người.
    user: Annotated[User, Depends(require_permission(MODULE, "view_log"))],
    employee_id: int | None = Query(default=None),
    # Tìm theo TÊN hoặc MÃ nhân viên — lọc ở SQL bên trong phạm vi xem.
    q: str | None = Query(default=None, max_length=100),
    # Kỳ theo NGÀY VN (trọn hai đầu). Mốc `cham` = giờ bấm (mặc định), `tao` = lúc ghi bản ghi.
    tu_ngay: date | None = Query(default=None),
    den_ngay: date | None = Query(default=None),
    moc: str = Query(default="cham", pattern="^(cham|tao)$"),
    phong: int | None = Query(default=None),
    diem: int | None = Query(default=None),
    # Phân trang ở máy chủ (06/10/2026) — thay trần 100 lượt gần nhất.
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    # Lọc nhãn khuôn mặt, chọn nhiều: khong_dung | khong_ro | khong_anh | da_bo. Chỉ người xem được
    # ảnh mới lọc được (lọc mà không thấy nhãn thì kết quả tự nói ra nhãn).
    nhan: list[str] | None = Query(default=None),
) -> AttendanceLogsOut:
    loc = LocDon(tu_ngay=tu_ngay, den_ngay=den_ngay, moc=moc, employee_id=employee_id,
                 phong=phong, diem=diem)
    xem_mat = authz.can(user, MODULE, "view_face")
    co_nhan = xem_mat and not phan_he.tat(phan_he.KHUON_MAT)
    pham_vi = _scope_for(authz, user)
    logs, total = svc.list_logs(scope=pham_vi, actor=user, loc=loc, q=q,
                                page=page, size=size, nhan=nhan if co_nhan else None)
    facets = svc.dem_nhan_logs(scope=pham_vi, actor=user, loc=loc, q=q) if co_nhan else None
    loc_names = {l.id: l.name for l in svc.list_locations()}
    # Tên nhân viên cả trang MỘT truy vấn (trước 26/10/2026 mỗi người một câu).
    can_ten = {l.employee_id for l in logs}
    if xem_mat:
        can_ten |= {l.mat_giong_employee_id for l in logs if l.mat_giong_employee_id is not None}
    emp_names = {eid: e.full_name for eid, e in employees.map_by_ids(can_ten).items()}
    return AttendanceLogsOut(items=[_log_out(l, emp_names, loc_names, anh=xem_mat, ket_qua=xem_mat)
                                    for l in logs],
                             total=total, page=page, size=size, facets=facets)


@router.get("/logs/loc/{truong}", response_model=list[LuaChonLoc])
def loc_logs(
    truong: Annotated[str, Path(pattern="^(nhan_vien|phong|diem)$")],
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "view_log"))],
) -> list[LuaChonLoc]:
    """Giá trị của điều kiện lọc Nhân viên / Phòng ban / Điểm chấm công — chỉ cái có lượt bấm
    trong phạm vi xem, kèm số lượt."""
    return [LuaChonLoc(**x) for x in svc.lua_chon_logs(truong, scope=_scope_for(authz, user), actor=user)]


# --- thu hồi ngày công + ảnh mẫu khuôn mặt (08/12/2026) ----------------------
# Một ô quyền cho mọi đường (`cham_cong:view_face`, phạm vi theo dòng Chấm công). Cờ `khuon_mat`
# tắt thì đều trả 404.

_CO_KHUON_MAT = [Depends(chan_khi_tat(phan_he.KHUON_MAT))]
XemMat = Annotated[User, Depends(require_permission(MODULE, "view_face"))]


@router.post("/me/so-mat", response_model=SoMatOut, dependencies=_CO_KHUON_MAT)
def so_mat(body: SoMatIn, svc: Service, user: SelfWriter) -> SoMatOut:
    """So ngay lúc chụp, cùng quyền với `/check`. Luôn 200; `ket_qua` rỗng = không nói gì."""
    return SoMatOut(ket_qua=svc.so_mat(user=user, anh=body.anh))


def _dong_ra(dong: list[dict], svc: AttendanceService, employees: EmployeeRepository,
             *, xem_mat: bool) -> list[NgayChamCongOut]:
    """Dòng Nhật ký ra JSON; ảnh và kết quả so mặt gác y `_log_out`. Tên cả trang một truy vấn."""
    can = {d["employee_id"] for d in dong}
    if xem_mat:
        can |= {x.mat_giong_employee_id for d in dong for x in d["luot"]
                if x.mat_giong_employee_id is not None}
    nguoi = employees.map_by_ids(can)
    ten = {eid: e.full_name for eid, e in nguoi.items()}
    diem = {l.id: l.name for l in svc.list_locations()}
    ra = []
    for d in dong:
        e = nguoi.get(d["employee_id"])
        ra.append(NgayChamCongOut(
            employee_id=d["employee_id"], employee_code=e.code if e else None,
            employee_name=e.full_name if e else None, ngay=d["ngay"], thu_hoi=d["thu_hoi"],
            luot=[_log_out(x, ten, diem, anh=xem_mat, ket_qua=xem_mat) for x in d["luot"]]))
    return ra


@router.get("/nhat-ky-ngay", response_model=NhatKyNgayOut)
def nhat_ky_ngay(
    svc: Service,
    employees: Employees,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "view_log"))],
    employee_id: int | None = Query(default=None),
    q: str | None = Query(default=None, max_length=100),
    tu_ngay: date | None = Query(default=None),
    den_ngay: date | None = Query(default=None),
    # `cham` = so kỳ với NGÀY CÔNG; `tao` = lúc ghi bản ghi.
    moc: str = Query(default="cham", pattern="^(cham|tao)$"),
    phong: int | None = Query(default=None),
    diem: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    nhan: list[str] | None = Query(default=None),
) -> NhatKyNgayOut:
    """Nhật ký chấm công: một người một ngày công là một dòng. Quyền và tham số như `/logs`."""
    loc = LocDon(tu_ngay=tu_ngay, den_ngay=den_ngay, moc=moc, employee_id=employee_id,
                 phong=phong, diem=diem)
    xem_mat = authz.can(user, MODULE, "view_face")
    co_nhan = xem_mat and not phan_he.tat(phan_he.KHUON_MAT)
    pham_vi = _scope_for(authz, user)
    dong, total = svc.nhat_ky_ngay(scope=pham_vi, actor=user, loc=loc, q=q, page=page, size=size,
                                   nhan=nhan if co_nhan else None)
    facets = svc.dem_nhan_ngay_cong(scope=pham_vi, actor=user, loc=loc, q=q) if co_nhan else None
    return NhatKyNgayOut(items=_dong_ra(dong, svc, employees, xem_mat=xem_mat),
                         total=total, page=page, size=size, facets=facets)


def _bao_ngay_cong(db, emp, loai: str, ngay: date, *, actor_id: int, **them) -> None:
    """Người có ngày công bị đổi biết ngay (còn gửi yêu cầu chỉnh công nếu không đúng)."""
    if emp.user_id is not None:
        hub.publish(emp.user_id, {"type": loai, "code": f"{ngay:%d/%m/%Y}", **them})
        tin_dich_danh.ngay_cong(db, emp.user_id, loai, ngay, actor_id=actor_id, ly_do=them.get("note"))


@router.post("/ngay-cong/thu-hoi", response_model=NgayChamCongOut, dependencies=_CO_KHUON_MAT)
def thu_hoi_ngay_cong(body: ThuHoiNgayIn, svc: Service, authz: Authz, employees: Employees,
                      user: XemMat) -> NgayChamCongOut:
    try:
        emp = svc.thu_hoi_ngay(actor=user, scope=_scope_for(authz, user),
                               employee_id=body.employee_id, ngay=body.ngay, ly_do=body.ly_do)
    except AttendanceError as exc:
        _raise(exc)
    _bao_ngay_cong(employees.db, emp, "attendance_day_revoked", body.ngay, actor_id=user.id, note=body.ly_do)
    return _dong_ra(svc.dong_ngay_cong([(emp.id, body.ngay)]), svc, employees, xem_mat=True)[0]


@router.post("/ngay-cong/khoi-phuc", response_model=NgayChamCongOut, dependencies=_CO_KHUON_MAT)
def khoi_phuc_ngay_cong(body: NgayCongIn, svc: Service, authz: Authz, employees: Employees,
                        user: XemMat) -> NgayChamCongOut:
    try:
        emp = svc.khoi_phuc_ngay(actor=user, scope=_scope_for(authz, user),
                                 employee_id=body.employee_id, ngay=body.ngay)
    except AttendanceError as exc:
        _raise(exc)
    _bao_ngay_cong(employees.db, emp, "attendance_day_restored", body.ngay, actor_id=user.id)
    return _dong_ra(svc.dong_ngay_cong([(emp.id, body.ngay)]), svc, employees, xem_mat=True)[0]


@router.post("/logs/{log_id}/lam-mau", response_model=LamAnhMauOut, dependencies=_CO_KHUON_MAT)
def lam_anh_mau(log_id: int, svc: Service, authz: Authz, user: XemMat) -> LamAnhMauOut:
    try:
        data = svc.lam_anh_mau(actor=user, scope=_scope_for(authz, user), log_id=log_id)
    except AttendanceError as exc:
        _raise(exc)
    return LamAnhMauOut(**data)


@router.get("/khuon-mat/{employee_id}", response_model=AnhMauOut, dependencies=_CO_KHUON_MAT)
def anh_mau(employee_id: int, svc: Service, authz: Authz, user: XemMat) -> AnhMauOut:
    try:
        data = svc.anh_mau(actor=user, scope=_scope_for(authz, user), employee_id=employee_id)
    except AttendanceError as exc:
        _raise(exc)
    return AnhMauOut(**data)


@router.delete("/khuon-mat/{employee_id}", status_code=204, dependencies=_CO_KHUON_MAT)
def go_anh_mau(employee_id: int, svc: Service, authz: Authz, user: XemMat):
    try:
        svc.go_anh_mau(actor=user, scope=_scope_for(authz, user), employee_id=employee_id)
    except AttendanceError as exc:
        _raise(exc)


# --- bảng công tháng (HR) ---------------------------------------------------


def _timesheet_rows_dict(depts: DepartmentRepository, data: dict) -> list[dict]:
    """Hàng Bảng công dạng dict đúng khuôn `TimesheetRow` — để kiểm schema MỘT lượt cho cả bảng."""
    # Tên tổ: MỘT truy vấn cho mọi tổ có mặt trên bảng (trước đây mỗi tổ một câu).
    dept_names = depts.names_by_ids({r["department_id"] for r in data["rows"]
                                     if r["department_id"] is not None})
    # Ô ngày GIỐNG HỆT nhau (vd mọi ngày "không chấm" cùng một ca) dùng chung MỘT `TimesheetDay` đã
    # kiểm — bảng cả xưởng ~130 nghìn ô mà chỉ vài trăm dạng khác nhau, kiểm từng ô tốn vài giây.
    # Khoá là bộ (trường, giá trị): mọi trường của ô là bool/int/float/str/None nên hai ô bằng nhau
    # theo `==` cho ra cùng một model sau kiểm.
    o_da_kiem: dict[tuple, TimesheetDay] = {}

    def _o(v: dict) -> TimesheetDay:
        k = tuple(v.items())
        m = o_da_kiem.get(k)
        if m is None:
            m = o_da_kiem[k] = TimesheetDay.model_validate(v)
        return m

    rows: list[dict] = []
    for r in data["rows"]:
        did = r["department_id"]
        dn = (dept_names.get(did) or None) if did is not None else None
        rows.append(dict(
            employee_id=r["employee_id"], employee_code=r["employee_code"],
            employee_name=r["employee_name"], department_id=did, department_name=dn,
            shift_id=r.get("shift_id"), shift_name=r.get("shift_name"),
            days={k: _o(v) for k, v in r["days"].items()},
            total_days=r["total_days"], total_leave=r.get("total_leave", 0),
            paid_leave_days=r.get("paid_leave_days", 0),
            total_hours=r["total_hours"], total_cong=r.get("total_cong"),
            excused_cong=r.get("excused_cong", 0),
            # Công đặc biệt — service đã tách sẵn từ 17/08/2026, tới 18/08 mới có đường ra API.
            holiday_cong=r.get("holiday_cong", 0), restday_cong=r.get("restday_cong", 0),
            plain_cong=r.get("plain_cong", 0),
        ))
    return rows


def _timesheet_rows(svc: AttendanceService, depts: DepartmentRepository, data: dict) -> list[TimesheetRow]:
    return [TimesheetRow.model_validate(r) for r in _timesheet_rows_dict(depts, data)]


@router.get("/timesheet", response_model=TimesheetOut)
def timesheet(
    svc: Service,
    depts: Depts,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "view_timesheet"))],
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    department_id: int | None = Query(default=None),
) -> Response:
    try:
        data = svc.monthly_timesheet(year=year, month=month, department_id=department_id,
                                     scope=_scope_for(authz, user), actor=user)
    except AttendanceError as exc:
        _raise(exc)
    # Cả xưởng là hàng trăm nghìn ô ngày — kiểm schema một lượt rồi ghi JSON thẳng (`_tra_json`).
    return tra_json(TimesheetOut, dict(
        year=data["year"], month=data["month"], days_in_month=data["days_in_month"],
        standard_cong=data.get("standard_cong"),
        holidays=data.get("holidays", []),
        he_so_ngay=data.get("he_so_ngay", {}),
        rows=_timesheet_rows_dict(depts, data),
    ))


@router.get("/timesheet.xlsx")
def timesheet_xlsx(
    svc: Service,
    depts: Depts,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "view_timesheet"))],
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    department_id: int | None = Query(default=None),
    # Ô tìm tên/mã NV trên màn — file phải ra ĐÚNG thứ đang thấy, không phải cả xưởng.
    q: str | None = Query(default=None, max_length=100),
) -> Response:
    """Bảng công tháng ra .xlsx (thay bản .csv — chủ chốt 09/09/2026).

    Bản .csv cũ in chữ "có" cho mọi ô ngày không ra được công/giờ (ngày mới xếp ca, nghỉ luân
    phiên, ngày treo…) và GIẤU MẤT tăng ca. Ký hiệu từng loại ngày + cột tăng ca nằm ở
    `services/bang_cong_excel.py`."""
    try:
        data = svc.monthly_timesheet(year=year, month=month, department_id=department_id,
                                     scope=_scope_for(authz, user), actor=user)
    except AttendanceError as exc:
        _raise(exc)
    rows = _timesheet_rows(svc, depts, data)
    ten_bo_phan = None
    if department_id is not None:
        d = depts.get_by_id(department_id)
        ten_bo_phan = d.name if d is not None else None
    noi_dung = xuat_bang_cong(
        loc_nhan_vien([r.model_dump() for r in rows], q),
        nam=year, thang=month, so_ngay=data["days_in_month"],
        ten_bo_phan=ten_bo_phan, cong_chuan=data.get("standard_cong"),
        ngay_le={h["day"]: h["name"] for h in data.get("holidays", [])},
        tim=q,
    )
    return Response(
        content=noi_dung,
        media_type=MEDIA_XLSX,
        headers={"Content-Disposition": f'attachment; filename="bang-cong-{year}-{month:02d}.xlsx"'},
    )


# --- Chốt công tháng (kỳ công) ----------------------------------------------


@router.get("/period", response_model=AttendancePeriodOut)
def get_period(svc: Service, authz: Authz,
               user: Annotated[User, Depends(require_permission(MODULE, "read"))],
               year: int = Query(ge=2000, le=2100),
               month: int = Query(ge=1, le=12)) -> AttendancePeriodOut:
    try:
        data = svc.period_status(year=year, month=month)
    except AttendanceError as exc:
        _raise(exc)
    if not authz.can(user, MODULE, "view_timesheet"):
        # Vai `read` phạm vi "của tôi" (mọi công nhân) chỉ cần biết kỳ đã chốt chưa; số người cả
        # xưởng, ngày treo và danh sách TÊN + giờ tăng ca thiếu cặp là dữ liệu của Bảng công (ô
        # `view_timesheet`) — bản rà liên thông E4, 08/09/2026.
        data = {**data, "employee_count": 0, "hanging_days": 0, "ot_thieu_cap_list": []}
    return AttendancePeriodOut(**data)


@router.post("/period/lock", response_model=AttendancePeriodOut)
def lock_period(body: PeriodActionIn, svc: Service, authz: Authz,
                user: Annotated[User, Depends(require_permission(MODULE, "lock"))]) -> AttendancePeriodOut:
    _chan_neu_khong_toan_cong_ty(authz, user, "Chốt kỳ công")
    try:
        data = svc.lock_period(year=body.year, month=body.month, actor=user)
    except AttendanceError as exc:
        _raise(exc)
    return AttendancePeriodOut(**data)


@router.post("/period/reopen", response_model=AttendancePeriodOut)
def reopen_period(body: PeriodActionIn, svc: Service, authz: Authz,
                  user: Annotated[User, Depends(require_permission(MODULE, "lock"))]) -> AttendancePeriodOut:
    _chan_neu_khong_toan_cong_ty(authz, user, "Mở lại kỳ công")
    try:
        data = svc.reopen_period(year=body.year, month=body.month, actor=user)
    except AttendanceError as exc:
        _raise(exc)
    return AttendancePeriodOut(**data)


# --- "ô biết nói": chi tiết 1 ngày + điều chỉnh punch (HR) -------------------


@router.get("/day", response_model=DayDetailOut)
def day_detail(
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    employee_id: int = Query(),
    date: str = Query(description="YYYY-MM-DD"),
) -> DayDetailOut:
    try:
        data = svc.day_detail(scope=_scope_for(authz, user), actor=user, employee_id=employee_id, date_str=date)
    except AttendanceError as exc:
        _raise(exc)
    return DayDetailOut(**data)


@router.post("/adjust", response_model=DayDetailOut)
def adjust(
    body: AdjustIn,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "adjust"))],
) -> DayDetailOut:
    try:
        data = svc.adjust(
            actor=user, scope=_scope_for(authz, user), employee_id=body.employee_id,
            date_str=body.date, check_type=body.check_type, time_hhmm=body.time,
            reason=body.reason, fault_party=body.fault_party, next_day=body.next_day,
        )
    except AttendanceError as exc:
        _raise(exc)
    return DayDetailOut(**data)


@router.delete("/logs/{log_id}", response_model=DayDetailOut)
def delete_manual_log(
    log_id: int,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "adjust"))],
    employee_id: int = Query(),
    date: str = Query(description="YYYY-MM-DD"),
) -> DayDetailOut:
    try:
        data = svc.delete_manual(
            actor=user, scope=_scope_for(authz, user), log_id=log_id,
            employee_id=employee_id, date_str=date,
        )
    except AttendanceError as exc:
        _raise(exc)
    return DayDetailOut(**data)


# --- Xác nhận tăng ca theo phiếu (tổ trưởng/HCNS, hàng loạt) — 07/09/2026 -------
# Chủ giữ luật 4 lượt bấm; đây là đường bù cho thợ quên bấm cặp tăng ca: cùng ô quyền Chấm bù
# (`adjust`), cùng phạm vi — tổ trưởng được cấp ô này với phạm vi tổ thì chỉ xác nhận được tổ mình.


@router.get("/ot-confirm", response_model=OtConfirmCandidatesOut)
def ot_confirm_candidates(
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "adjust"))],
    date: str = Query(description="YYYY-MM-DD"),
    department_id: int | None = Query(default=None),
) -> OtConfirmCandidatesOut:
    """Phiếu TC đã duyệt của ngày + tình trạng cặp bấm từng NV, trong phạm vi người gọi."""
    try:
        the_day = AttendanceService._parse_ymd(date)
        items = svc.phieu_tc_ngay(scope=_scope_for(authz, user), actor=user, the_day=the_day,
                                  department_id=department_id)
    except AttendanceError as exc:
        _raise(exc)
    return OtConfirmCandidatesOut(date=date, items=items)


@router.post("/ot-confirm", response_model=OtConfirmResultOut)
def ot_confirm(
    body: OtConfirmIn,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "adjust"))],
) -> OtConfirmResultOut:
    """Sinh cặp bấm tay theo phiếu cho các NV thiếu cặp; ai không thiếu thì bỏ qua có lý do."""
    try:
        the_day = AttendanceService._parse_ymd(body.date)
        data = svc.xac_nhan_tc_theo_phieu(
            actor=user, scope=_scope_for(authz, user), the_day=the_day,
            employee_ids=body.employee_ids, reason=body.reason,
            to_time=body.to_time, to_next_day=body.to_next_day,
            cho_phep_ngay_trang=body.cho_phep_ngay_trang,
        )
    except AttendanceError as exc:
        _raise(exc)
    return OtConfirmResultOut(**data)


# --- KPI giám sát hôm nay (HR) ----------------------------------------------


@router.get("/kpi", response_model=TodayKpiOut)
def today_kpi(
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> TodayKpiOut:
    return TodayKpiOut(**svc.today_kpi(scope=_scope_for(authz, user), actor=user))


# --- yêu cầu chỉnh công: NV tự gửi (self-service) ---------------------------


# --- real-time yêu cầu chỉnh công (bản rà liên thông E7, 08/09/2026) ------------------------
# Trước đó gửi/duyệt/từ chối/huỷ không đẩy gì: người duyệt phải F5 mới thấy, NV không biết bị từ
# chối ⇒ ngày treo tới lúc chốt. Cùng khuôn với tăng ca / đi muộn: tín hiệu nhẹ, FE tự refetch.


def _notify_adjust_pending() -> None:
    # Nhóm `nhan_su`: badge + tab yêu cầu chỉnh công ở Chấm công, cùng các màn nhân sự nghe nhóm.
    hub.gui({"type": "adjust_pending_changed"}, quyen=MAN_NHAN_SU)


@router.post("/me/adjust-request", response_model=AdjustRequestOut)
def create_adjust_request(body: RequestAdjustIn, svc: Service, user: SelfWriter) -> AdjustRequestOut:
    try:
        data = svc.request_adjust(user=user, date_str=body.date, check_type=body.check_type,
                                  suggested_time=body.suggested_time, reason=body.reason,
                                  suggested_next_day=body.suggested_next_day)
    except AttendanceError as exc:
        _raise(exc)
    _notify_adjust_pending()
    return AdjustRequestOut(**data)


@router.get("/me/adjust-requests", response_model=AdjustRequestsOut)
def my_adjust_requests(svc: Service, user: SelfUser) -> AdjustRequestsOut:
    try:
        res = svc.my_requests(user=user)
    except AttendanceError as exc:
        _raise(exc)
    q = res["quota"]
    return AdjustRequestsOut(
        items=[AdjustRequestOut(**r) for r in res["items"]],
        quota=AdjustQuotaOut(year=q["year"], month=q["month"], limit=q["limit"],
                             used=q["used"], remaining=q["remaining"],
                             days=sorted(q["days"])),
    )


@router.post("/me/adjust-requests/{request_id}/cancel", response_model=AdjustRequestOut)
def cancel_adjust_request(request_id: int, svc: Service, user: SelfWriter) -> AdjustRequestOut:
    try:
        data = svc.cancel_request(user=user, request_id=request_id)
    except AttendanceError as exc:
        _raise(exc)
    _notify_adjust_pending()
    return AdjustRequestOut(**data)


# --- yêu cầu chỉnh công: HCNS duyệt -----------------------------------------


@router.get("/adjust-requests", response_model=AdjustRequestsOut)
def list_adjust_requests(
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "approve"))],
    status: str | None = Query(default="pending"),
    # Kỳ: `tao` = ngày tạo yêu cầu (mặc định), `ngay_cong` = ngày công cần chỉnh.
    tu_ngay: date | None = Query(default=None),
    den_ngay: date | None = Query(default=None),
    moc: str = Query(default="tao", pattern="^(tao|ngay_cong)$"),
    employee_id: int | None = Query(default=None),
    phong: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
) -> AdjustRequestsOut:
    loc = LocDon(tu_ngay=tu_ngay, den_ngay=den_ngay, moc=moc, employee_id=employee_id, phong=phong)
    items, total, dem = svc.list_requests(scope=_scope_for(authz, user), actor=user,
                                          status=None if status in (None, "all") else status,
                                          loc=loc, page=page, size=size)
    return AdjustRequestsOut(items=[AdjustRequestOut(**r) for r in items], total=total,
                             page=page, size=size, dem_theo_tab=dem)


@router.get("/adjust-requests/loc/{truong}", response_model=list[LuaChonLoc])
def loc_adjust_requests(
    truong: Annotated[str, Path(pattern="^(nhan_vien|phong)$")],
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "approve"))],
) -> list[LuaChonLoc]:
    return [LuaChonLoc(**x) for x in
            svc.lua_chon_requests(truong, scope=_scope_for(authz, user), actor=user)]


@router.get("/adjust-requests/{request_id:int}", response_model=AdjustRequestOut)
def get_adjust_request(request_id: int, svc: Service, user: SelfUser) -> AdjustRequestOut:
    """Một yêu cầu cho ngăn chi tiết (mở từ Hộp thư, Công việc, hay bấm dòng): người giữ việc cũng xem được."""
    r = svc.mot_request(request_id) if duoc_xem(svc.employees.db, user, "chinh_cong", request_id) else None
    if r is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy yêu cầu.")
    return AdjustRequestOut(**r)


@router.post("/adjust-requests/{request_id}/approve", response_model=AdjustRequestOut)
def approve_adjust_request(
    request_id: int,
    body: ApproveRequestIn,
    svc: Service,
    authz: Authz,
    user: CurrentUser,
) -> AdjustRequestOut:
    try:
        data = svc.approve_request(actor=user, scope=_scope_for(authz, user), request_id=request_id,
                                   time_hhmm=body.time, fault_party=body.fault_party, note=body.note,
                                   next_day=body.next_day)
    except AttendanceError as exc:
        _raise(exc)
    return AdjustRequestOut(**data)


@router.post("/adjust-requests/{request_id}/reject", response_model=AdjustRequestOut)
def reject_adjust_request(
    request_id: int,
    body: RejectRequestIn,
    svc: Service,
    authz: Authz,
    user: CurrentUser,
) -> AdjustRequestOut:
    try:
        data = svc.reject_request(actor=user, scope=_scope_for(authz, user), request_id=request_id, note=body.note)
    except AttendanceError as exc:
        _raise(exc)
    return AdjustRequestOut(**data)


# --- Máy chấm công (04/12/2026): chỉ nhận lượt chấm từ trình duyệt đã được duyệt -----------------
# Spec docs/superpowers/specs/2026-12-04-may-cham-cong-design.md (mục Đợt 2 là luật đang chạy). Ô duyệt
# máy là ô chi tiết riêng `cham_cong:approve_devices` (một ô = một tab, tách khỏi `approve` của yêu cầu
# chỉnh công; phạm vi vẫn lấy từ dòng Chấm công). Không còn công tắc và nút đăng ký: máy tự nhận ở
# lần chấm đầu, đổi máy thì lượt chấm từ máy mới tự gửi yêu cầu (xem `POST /check`).


def _notify_device_pending() -> None:
    hub.gui({"type": "device_pending_changed"}, quyen=MAN_NHAN_SU)


def _notify_device_decision(emp, decision: str, note: str | None = None) -> None:
    if emp is not None and emp.user_id is not None:
        hub.publish(emp.user_id, {"type": "device_decision", "decision": decision, "note": note})
    _notify_device_pending()


@router.post("/me/device/cancel", response_model=DeviceOut)
def cancel_device(request: Request, svc: Service, user: SelfWriter) -> DeviceOut:
    try:
        dev, emp = svc.may.huy_yeu_cau(user=user, app=doc_thong_tin_app(request.headers))
    except AttendanceError as exc:
        _raise(exc)
    _notify_device_pending()
    return DeviceOut(**svc.may.out(dev, emp))


@router.get("/devices", response_model=DevicesOut)
def list_devices(
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "approve_devices"))],
    trang_thai: str = Query(default="cho_duyet", pattern="^(cho_duyet|dang_dung|all)$"),
    q: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
) -> DevicesOut:
    items, total, dem = svc.may.danh_sach(scope=_scope_for(authz, user), actor=user,
                                          trang_thai=trang_thai, q=q, page=page, size=size)
    return DevicesOut(items=[DeviceOut(**r) for r in items], total=total, page=page, size=size,
                      dem_theo_tab=dem)


@router.get("/devices/{device_id:int}", response_model=DeviceOut)
def get_device(device_id: int, svc: Service, user: SelfUser) -> DeviceOut:
    r = svc.may.mot(device_id, user) if duoc_xem(svc.employees.db, user, "may_cham_cong", device_id) else None
    if r is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy máy chấm công.")
    return DeviceOut(**r)


@router.post("/devices/{device_id}/approve", response_model=DeviceOut)
def approve_device(
    device_id: int, svc: Service, authz: Authz,
    user: CurrentUser,
) -> DeviceOut:
    try:
        dev, emp = svc.may.duyet(actor=user, scope=_scope_for(authz, user), device_id=device_id)
    except AttendanceError as exc:
        _raise(exc)
    return DeviceOut(**svc.may.ket_qua(dev, emp))


@router.post("/devices/{device_id}/reject", response_model=DeviceOut)
def reject_device(
    device_id: int, body: RejectDeviceIn, svc: Service, authz: Authz,
    user: CurrentUser,
) -> DeviceOut:
    try:
        dev, emp = svc.may.tu_choi(actor=user, scope=_scope_for(authz, user), device_id=device_id,
                                   note=body.note)
    except AttendanceError as exc:
        _raise(exc)
    return DeviceOut(**svc.may.ket_qua(dev, emp))


@router.post("/devices/{device_id}/revoke", response_model=DeviceOut)
def revoke_device(
    device_id: int, svc: Service, authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "approve_devices"))],
    body: RevokeDeviceIn | None = None,
) -> DeviceOut:
    try:
        dev, emp = svc.may.thu_hoi(actor=user, scope=_scope_for(authz, user), device_id=device_id,
                                   note=body.note if body is not None else None)
    except AttendanceError as exc:
        _raise(exc)
    _notify_device_decision(emp, "revoked", dev.decision_note)
    if emp is not None:
        tin_dich_danh.may_bi_thu_hoi(svc.attendance.db, emp.user_id, actor_id=user.id, ly_do=dev.decision_note)
    return DeviceOut(**svc.may.ket_qua(dev, emp))


# --- App chấm công Android + iPhone (spec 2026-12-05-app-cham-cong-design) -----------------------
# `/app-info` và `/app/android.apk` CÔNG KHAI (trang `#tai-app` mở được khi chưa đăng nhập, điện thoại
# chưa có app thì cũng chưa có phiên). Cài đặt và tải APK lên đòi ô `cham_cong:approve_devices`.


def _phat_apk(stream: LuongTep) -> Iterator[bytes]:
    try:
        yield from stream
    finally:
        stream.close()


@router.get("/app-info", response_model=AppInfoOut, dependencies=[Depends(chan_khi_tat(APP_DIEN_THOAI))])
def app_info(svc: Service) -> AppInfoOut:
    return AppInfoOut(**svc.app_cfg.thong_tin_cong_khai())


@router.get("/app/android.apk", dependencies=[Depends(chan_khi_tat(APP_DIEN_THOAI))])
def tai_apk_android(svc: Service) -> StreamingResponse:
    try:
        stream, size, ten = svc.app_cfg.mo_apk()
    except AttendanceError as exc:
        _raise(exc)
    headers = {"Content-Disposition": f'attachment; filename="{ten}"'}
    if size is not None:
        headers["Content-Length"] = str(size)
    return StreamingResponse(_phat_apk(stream), media_type=MIME_APK, headers=headers,
                             background=BackgroundTask(stream.close))


@router.get("/app-config", response_model=AppConfigOut, dependencies=[Depends(chan_khi_tat(APP_DIEN_THOAI))])
def get_app_config(
    svc: Service,
    user: Annotated[User, Depends(require_permission(MODULE, "approve_devices"))],
) -> AppConfigOut:
    return AppConfigOut(**svc.app_cfg.doc())
