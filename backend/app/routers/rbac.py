"""RBAC admin routes: module catalog, departments (read), and role management
(list/create + permission matrix). Thin HTTP shell over RoleService; every route is
guarded by require_permission on the relevant module."""
from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse

from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import (
    get_activity_service,
    get_audit_repository,
    get_authorization_service,
    get_department_service,
    get_employee_service,
    get_payroll_service,
    get_role_service,
    get_unit_level_service,
    get_user_admin_service,
    require_permission,
)
from ..schemas.rbac import (
    ActiveUpdate,
    AuditFacets,
    AuditPage,
    AuditRow,
    DepartmentCreate,
    DepartmentMemberOut,
    DepartmentSubtreeRow,
    DepartmentSummaryOut,
    DepartmentTransferIn,
    DepartmentUpdate,
    ModuleOut,
    PermissionMatrixIn,
    PermissionRow,
    RoleAssign,
    RoleAssignResult,
    RoleBulkAssignIn,
    RoleCreate,
    ResetPasswordOut,
    RoleDuplicate,
    RoleOut,
    RoleRename,
    SessionOut,
    TransferResult,
    UnitLevelCreate,
    UnitLevelOut,
    UnitLevelUpdate,
    UserBrief,
    UserRow,
    UserUpdate,
)
from ..services.department_service import (
    DepartmentBranchHasUsers,
    DepartmentCycle,
    GiaoHangConChuyenChay,
    GiaoHangKemKhoanSanLuong,
    KhoanKmInvalid,
    DepartmentNameTaken,
    InvalidHead,
    InvalidLevelOrder,
    ReparentForbidden,
    SetHeadForbidden,
)
from ..services.department_service import DepartmentNotFound as DeptNotFound
from ..services.department_service import DepartmentService
from ..services.duyet.vai_duyet import vai_dang_duyet
from ..services.employee_service import (
    EmployeeNotFound,
    EmployeeService,
    EmployeeValidationError,
)
from ..services.unit_level_service import (
    UnitLevelInUse,
    UnitLevelNameTaken,
    UnitLevelNotFound,
    UnitLevelRankTaken,
    UnitLevelService,
)
from ..services.role_service import (
    DepartmentNotFound,
    RoleInUse,
    RoleNameTaken,
    RoleNotFound,
    RoleService,
)
from ..services.user_admin_service import (
    CannotLockSelf,
    CannotRevokeSelf,
    InvalidRoleForDepartment,
    TransferForbidden,
    UserAdminService,
    UserNotFound,
    UserOutOfScope,
)
from ..services.user_admin_service import DepartmentNotFound as UADeptNotFound
from .. import audit_registry
from ..db import SessionLocal
from ..repositories.audit_repo import AuditLogRepository
from ..repositories.rbac_repo import RoleRepository
from ..repositories.user_repo import UserRepository
from ..models.user import User
from ..repositories.loc_danh_sach import VN_TZ
from ..services.activity_service import ActivityService, doc_moc_ky
from ..services.rbac_service import AuthorizationService
from ..services.payroll_service import PayrollError, PayrollService

router = APIRouter(prefix="/api", tags=["rbac"])

Service = Annotated[RoleService, Depends(get_role_service)]
Depts = Annotated[DepartmentService, Depends(get_department_service)]
Levels = Annotated[UnitLevelService, Depends(get_unit_level_service)]
Users = Annotated[UserAdminService, Depends(get_user_admin_service)]
# Điều chuyển nhân sự đi qua HỒ SƠ (ghi Quá trình công tác) → màn Phòng ban cần EmployeeService.
EmployeeSvc = Annotated[EmployeeService, Depends(get_employee_service)]
PayrollSvc = Annotated[PayrollService, Depends(get_payroll_service)]
Authz = Annotated[AuthorizationService, Depends(get_authorization_service)]
Activity = Annotated[ActivityService, Depends(get_activity_service)]
AuditRepo = Annotated[AuditLogRepository, Depends(get_audit_repository)]

#: Kỳ của Nhật ký (06/10/2026, thanh lọc chung): `tu_ngay` / `den_ngay` là NGÀY giờ VN như mọi danh
#: sách (chuỗi có giờ của link cũ vẫn nhận), `moc` chỉ có `tao`, `tat_ca=true` = kỳ "Tất cả" (bỏ
#: cửa sổ 30 ngày mặc định).
KyNk = Annotated[str | None, Query(description="YYYY-MM-DD theo giờ VN")]
MocNk = Annotated[str, Query(pattern="^tao$")]


def _ky_nhat_ky(tu_ngay: str | None, den_ngay: str | None) -> tuple[datetime | None, datetime | None]:
    try:
        return doc_moc_ky(tu_ngay, cuoi=False), doc_moc_ky(den_ngay, cuoi=True)
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ngày lọc không hợp lệ.") from None


@router.get("/audit", response_model=AuditPage)
def list_audit(
    activity: Activity,
    user: Annotated[object, Depends(require_permission("activity_log", "read"))],
    q: Annotated[str | None, Query(description="tìm trong nội dung / đối tượng")] = None,
    tu_ngay: KyNk = None,
    den_ngay: KyNk = None,
    moc: MocNk = "tao",
    tat_ca: bool = False,
    action: Annotated[list[str] | None, Query()] = None,
    actor_id: Annotated[list[int] | None, Query()] = None,
    loai: Annotated[list[str] | None, Query(description="tiền tố của target")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    trang: Annotated[int, Query(ge=1, description="số trang, 1 là mới nhất")] = 1,
    neo: Annotated[str | None, Query(description="mốc ảnh chụp do trang 1 trả về")] = None,
) -> dict:
    """Nhật ký hoạt động — lọc + phân trang Ở MÁY CHỦ.

    Trước 25/09/2026 endpoint này không nhận tham số nào và trả cứng 100 dòng mới nhất; màn hình
    lọc/cắt trang/xuất CSV trên đúng 100 dòng ấy, nên dòng thứ 101 trở đi không có đường nào lấy
    ra. Không truyền khoảng ngày thì mặc định 30 ngày gần nhất (màn đổ sẵn ra ô chọn)."""
    tu, den = _ky_nhat_ky(tu_ngay, den_ngay)
    return activity.liet_ke(
        user=user, q=q, tu=tu, den=den, actions=action,
        actor_ids=actor_id, loais=loai, limit=limit, trang=trang, neo=neo, tat_ca=tat_ca,
    )


@router.get("/audit/facets", response_model=AuditFacets)
def audit_facets(
    activity: Activity,
    user: Annotated[object, Depends(require_permission("activity_log", "read"))],
    q: Annotated[str | None, Query()] = None,
    tu_ngay: KyNk = None,
    den_ngay: KyNk = None,
    moc: MocNk = "tao",
    tat_ca: bool = False,
) -> dict:
    """Danh mục hành động / người thao tác / nhóm, ĐẾM theo khoảng ngày đang xem — để hai dropdown
    liệt kê đủ chứ không chỉ những mã tình cờ có mặt trong trang hiện tại."""
    tu, den = _ky_nhat_ky(tu_ngay, den_ngay)
    return activity.danh_muc_hanh_dong(user=user, q=q, tu=tu, den=den, tat_ca=tat_ca)


@router.get("/audit/export")
def audit_export(
    activity: Activity,
    audit_repo: AuditRepo,
    user: Annotated[object, Depends(require_permission("activity_log", "export"))],
    q: Annotated[str | None, Query()] = None,
    tu_ngay: KyNk = None,
    den_ngay: KyNk = None,
    moc: MocNk = "tao",
    tat_ca: bool = False,
    action: Annotated[list[str] | None, Query()] = None,
    actor_id: Annotated[list[int] | None, Query()] = None,
    loai: Annotated[list[str] | None, Query()] = None,
) -> StreamingResponse:
    """Xuất CSV theo ĐÚNG bộ lọc đang xem (không phải theo trang đang tải), stream từng dòng.

    Hai điểm khác bản cũ ở frontend: (a) xuất được TOÀN BỘ dữ liệu khớp chứ không tối đa 100 dòng;
    (b) chính việc xuất được ghi lại một dòng nhật ký (`audit_export`) — cùng lối màn Báo cáo kho
    đã làm với `kho_export`. Lấy cả nhật ký ra ngoài là việc cần để lại vết."""
    tu, den = _ky_nhat_ky(tu_ngay, den_ngay)
    uid = getattr(user, "id", None)
    audit_repo.create(
        actor_user_id=uid, action="audit_export",
        target="audit", detail=_mo_ta_bo_loc(q, tu, den, action, actor_id, loai),
    )

    def dong():
        # Phiên DB của request ĐÃ ĐÓNG trước khi generator chạy (StreamingResponse tiêu thụ sau
        # khi handler trả về) ⇒ phải mở phiên riêng, cùng lối kênh SSE của báo giá. Dùng `activity`
        # của request ở đây là `DetachedInstanceError` ngay dòng đầu.
        db = SessionLocal()
        try:
            svc = ActivityService(
                AuditLogRepository(db), UserRepository(db), AuthorizationService(RoleRepository(db))
            )
            nguoi = UserRepository(db).get_by_id(uid) if uid else None
            yield "﻿ID,Thời gian,Người thực hiện,Hành động,Đối tượng,Chi tiết\n"
            for d in svc.xuat(user=nguoi, q=q, tu=tu, den=den, actions=action,
                              actor_ids=actor_id, loais=loai, tat_ca=tat_ca):
                yield ",".join([
                    str(d["id"]),
                    _o(d["created_at"].isoformat()),
                    _o(d["actor_name"] or "Hệ thống"),
                    _o(d["nhan"]),
                    _o(d["target"]),
                    _o(d["detail"]),
                ]) + "\n"
        finally:
            db.close()

    ten = f"nhat-ky-hoat-dong-{date.today().isoformat()}.csv"
    return StreamingResponse(
        dong(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{ten}"'},
    )


def _o(v: str) -> str:
    return '"' + str(v).replace('"', '""') + '"'


def _mo_ta_bo_loc(q, tu, den, action, actor_id, loai) -> str:
    phan = []
    if tu or den:
        def _ngay(m):
            return (m.astimezone(VN_TZ) if m.tzinfo else m).date() if m else "…"
        phan.append(f"{_ngay(tu)} → {_ngay(den)}")
    if q:
        phan.append(f'tìm "{q}"')
    if action:
        phan.append(f"{len(action)} hành động")
    if actor_id:
        phan.append(f"{len(actor_id)} người")
    if loai:
        phan.append(f"loại {', '.join(loai)}")
    return "Xuất CSV nhật ký — " + (" · ".join(phan) if phan else "toàn bộ")


@router.get("/rbac/modules", response_model=list[ModuleOut])
def list_modules(
    svc: Service,
    # KHOÁ `vai_tro` ĐÃ GỠ 24/09/2026 (mg `0330`) — chủ chốt: *"làm gì có module vai trò đâu;
    # bản chất của sửa ma trận quyền nó phải là một cái chi tiết trong phòng ban chứ"*. Vai trò
    # KHÔNG có màn riêng: nó là tab "Vai trò & Quyền" NẰM TRONG màn Phòng ban, nên nó đi theo ô
    # `phong_ban` — xem/sửa vai trò theo Xem/Thao tác của màn đó, còn việc nhạy cảm là CẤP QUYỀN
    # tách ra ô chi tiết `phong_ban:manage_permissions`.
    _: Annotated[object, Depends(require_permission("phong_ban", "read"))],
) -> list[ModuleOut]:
    return svc.list_modules()


@router.get("/departments", response_model=list[DepartmentSummaryOut])
def list_departments(
    depts: Depts,
    _: Annotated[object, Depends(require_permission("phong_ban", "read"))],
    # Thanh lọc màn Phòng ban (06/10/2026). Không gửi gì = trọn cây như mọi nơi khác vẫn dùng.
    q: str | None = Query(default=None),
    khoi: list[str] = Query(default=[]),
    tinh_trang: list[str] = Query(default=[]),
    tu_ngay: date | None = Query(default=None),
    den_ngay: date | None = Query(default=None),
    moc: str = Query(default="tao", pattern="^tao$"),
) -> list[DepartmentSummaryOut]:
    return depts.loc_summaries(q=q, khoi=khoi, tinh_trang=tinh_trang,
                               tu_ngay=tu_ngay, den_ngay=den_ngay)


@router.get("/departments/{dept_id}/users", response_model=list[DepartmentMemberOut])
def department_users(
    dept_id: int,
    depts: Depts,
    _: Annotated[object, Depends(require_permission("phong_ban", "read"))],
) -> list[dict]:
    # PBI-4001: staff of a department with role + status + head flag for the detail panel.
    return depts.members_of_department(dept_id)


@router.post("/departments", response_model=DepartmentSummaryOut, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    depts: Depts,
    user: Annotated[object, Depends(require_permission("phong_ban", "create"))],
) -> dict:
    try:
        dept = depts.create(
            name=payload.name,
            description=payload.description,
            parent_id=payload.parent_id,
            level_id=payload.level_id,
            has_piece_work=payload.has_piece_work,
            la_san_xuat=payload.la_san_xuat,
            la_kinh_doanh=payload.la_kinh_doanh,
            la_giao_hang=payload.la_giao_hang,
            la_to_in=payload.la_to_in,
            don_gia_km=payload.don_gia_km,
            pct_tai_xe=payload.pct_tai_xe,
            pct_phu_xe=payload.pct_phu_xe,
            actor_id=user.id,
        )
    except DepartmentNameTaken as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
    except (DepartmentCycle, InvalidLevelOrder, KhoanKmInvalid,
            GiaoHangKemKhoanSanLuong) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None
    except DeptNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    _bao_cay_to_doi(depts)
    return depts.summary_of(dept)


def _bao_cay_to_doi(depts: DepartmentService) -> None:
    """Sau commit: cây tổ đổi (thêm / sửa tên, cấp trên / xoá) ⇒ thanh bên của ai xem bàn tổ tự nạp
    lại (L-VAI-49). Đổi cấp trên không đổi bộ quyền nên `quyen_doi` không cứu được."""
    from ..realtime import hub

    hub.gui({"type": "cay_to_doi"}, to=[d.id for d in depts.departments.to_san_xuat()])


@router.put("/departments/{dept_id}", response_model=DepartmentSummaryOut)
def update_department(
    dept_id: int,
    payload: DepartmentUpdate,
    depts: Depts,
    authz: Authz,
    user: Annotated[object, Depends(require_permission("phong_ban", "update"))],
) -> dict:
    try:
        # Only re-parent when the client explicitly sends parent_id (absent → keep current).
        parent_kw = (
            {"parent_id": payload.parent_id}
            if "parent_id" in payload.model_fields_set
            else {}
        )
        # Bộ nguyên tắc lương: chỉ đụng field client THỰC SỰ gửi — tránh sửa tên phòng
        # lại vô tình reset cơ chế lương về mặc định.
        salary_kw = {
            k: getattr(payload, k)
            for k in ("has_piece_work",)   # cơ chế lương / % thử việc theo phòng đã gỡ 07/09/2026
            if k in payload.model_fields_set
        }
        # Cờ khối Kinh doanh: KHÔNG gửi = giữ nguyên — màn Phòng ban có nhiều luồng sửa chỉ đụng
        # tên/trưởng phòng, ghi đè mặc định ở đó là âm thầm gỡ khối Kinh doanh của phòng.
        kd_kw = (
            {"la_kinh_doanh": payload.la_kinh_doanh}
            if "la_kinh_doanh" in payload.model_fields_set
            else {}
        )
        # Cờ bộ phận Giao hàng: cùng luật "không gửi = giữ nguyên" như cờ Kinh doanh ngay trên.
        gh_kw = (
            {"la_giao_hang": payload.la_giao_hang}
            if "la_giao_hang" in payload.model_fields_set
            else {}
        )
        # Cờ Tổ in: cùng luật "không gửi = giữ nguyên".
        if "la_to_in" in payload.model_fields_set:
            gh_kw["la_to_in"] = payload.la_to_in
        # Ba ô khoán km: cùng luật "không gửi = giữ nguyên". Ghi đè mặc định 0/60/40 ở luồng chỉ
        # sửa tên phòng là âm thầm xoá đơn giá — tháng sau tài xế nhận 0 đồng km mà không ai biết.
        for _o in ("don_gia_km", "pct_tai_xe", "pct_phu_xe"):
            if _o in payload.model_fields_set:
                gh_kw[_o] = getattr(payload, _o)
        dept = depts.update(
            dept_id=dept_id,
            name=payload.name,
            description=payload.description,
            head_user_id=payload.head_user_id,
            level_id=payload.level_id,
            la_san_xuat=payload.la_san_xuat,
            actor_id=user.id,
            allow_set_head=authz.can(user, "phong_ban", "set_head"),
            allow_reparent=authz.can(user, "phong_ban", "reparent"),
            **parent_kw,
            **salary_kw,
            **kd_kw,
            **gh_kw,
        )
    except (SetHeadForbidden, ReparentForbidden) as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e)) from None
    except DepartmentNameTaken as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
    except (InvalidHead, DepartmentCycle, InvalidLevelOrder, KhoanKmInvalid,
            GiaoHangConChuyenChay, GiaoHangKemKhoanSanLuong) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None
    except DeptNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    _bao_cay_to_doi(depts)
    return depts.summary_of(dept)


@router.delete("/departments/{dept_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_department(
    dept_id: int,
    depts: Depts,
    user: Annotated[object, Depends(require_permission("phong_ban", "delete"))],
) -> Response:
    try:
        depts.delete(dept_id=dept_id, actor_id=user.id)
    except DepartmentBranchHasUsers as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
    except DeptNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    _bao_cay_to_doi(depts)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/departments/{dept_id}/subtree", response_model=list[DepartmentSubtreeRow])
def department_subtree(
    dept_id: int,
    depts: Depts,
    _: Annotated[object, Depends(require_permission("phong_ban", "read"))],
) -> list[dict]:
    # The units a delete of this department would remove (PBI-4005 confirm preview).
    return [{"id": d.id, "name": d.name, "code": d.code} for d in depts.branch(dept_id)]


@router.get("/departments/{dept_id}/head-candidates", response_model=list[UserBrief])
def department_head_candidates(
    dept_id: int,
    depts: Depts,
    _: Annotated[object, Depends(require_permission("phong_ban", "read"))],
) -> list[UserBrief]:
    # PBI-4004: valid heads are people in this unit OR any of its sub-units (subtree).
    return depts.head_candidates(dept_id)


@router.post("/departments/transfer", response_model=TransferResult)
def transfer_department_staff(
    payload: DepartmentTransferIn,
    employees: EmployeeSvc,
    payroll: PayrollSvc,
    user: Annotated[object, Depends(require_permission("nhan_su", "transfer"))],
) -> TransferResult:
    """PBI-4008 — bulk điều chuyển NHÂN SỰ sang phòng khác (vai trò cũ bị gỡ, ghi Quá trình
    công tác + nhật ký cho từng người). Chuyển theo HỒ SƠ nên người chưa có tài khoản cũng đi
    được. Đây là thao tác quản trị phòng ban nên đọc hồ sơ ở phạm vi `all` — cổng quyền là
    `nhan_su:transfer` (khoá `nguoi_dung` gỡ 24/09/2026, mg `0331`)."""
    try:
        n = employees.transfer_many(
            employee_ids=payload.employee_ids,
            target_department_id=payload.target_department_id,
            scope="all",
            actor=user,
        )
    except EmployeeNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    except EmployeeValidationError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None
    except PayrollError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None
    return TransferResult(transferred=n)


@router.post("/departments/assign-role", response_model=RoleAssignResult)
def bulk_assign_role(
    payload: RoleBulkAssignIn,
    admin: Users,
    user: Annotated[object, Depends(require_permission("nhan_su", "assign_role"))],
) -> RoleAssignResult:
    # Gán một vai trò cho nhiều người cùng lúc từ màn Phòng ban (audit từng người).
    try:
        n = admin.bulk_assign_role(
            user_ids=payload.user_ids,
            role_id=payload.role_id,
            actor_id=user.id,
        )
    except InvalidRoleForDepartment as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None
    except UserNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    return RoleAssignResult(assigned=n)


@router.get("/unit-levels", response_model=list[UnitLevelOut])
def list_unit_levels(
    levels: Levels,
    _: Annotated[object, Depends(require_permission("phong_ban", "read"))],
) -> list[UnitLevelOut]:
    return levels.list_levels()


@router.post("/unit-levels", response_model=UnitLevelOut, status_code=status.HTTP_201_CREATED)
def create_unit_level(
    payload: UnitLevelCreate,
    levels: Levels,
    user: Annotated[object, Depends(require_permission("phong_ban", "create"))],
) -> UnitLevelOut:
    try:
        return levels.create(
            name=payload.name,
            rank=payload.rank,
            head_title=payload.head_title,
            actor_id=user.id,
        )
    except (UnitLevelNameTaken, UnitLevelRankTaken) as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None


@router.put("/unit-levels/{level_id}", response_model=UnitLevelOut)
def update_unit_level(
    level_id: int,
    payload: UnitLevelUpdate,
    levels: Levels,
    user: Annotated[object, Depends(require_permission("phong_ban", "update"))],
) -> UnitLevelOut:
    try:
        return levels.update(
            level_id=level_id,
            name=payload.name,
            rank=payload.rank,
            head_title=payload.head_title,
            actor_id=user.id,
        )
    except (UnitLevelNameTaken, UnitLevelRankTaken) as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
    except UnitLevelNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None


@router.delete(
    "/unit-levels/{level_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_unit_level(
    level_id: int,
    levels: Levels,
    user: Annotated[object, Depends(require_permission("phong_ban", "delete"))],
) -> Response:
    try:
        levels.delete(level_id=level_id, actor_id=user.id)
    except UnitLevelInUse as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
    except UnitLevelNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _pham_vi_nhan_su(authz: AuthorizationService, user: User) -> str:
    """Phạm vi của ô Hồ sơ nhân sự (own/department/all), cùng cách đọc với `routers/employees.py`.
    Chỉ thu hẹp phần XEM tài khoản; đặt lại mật khẩu, gán vai, khoá, thu hồi phiên là ô riêng."""
    return authz.scope_for(user, "nhan_su") or "own"


def _loi_xem_tai_khoan(e: Exception) -> HTTPException:
    ma = status.HTTP_404_NOT_FOUND if isinstance(e, UserNotFound) else status.HTTP_403_FORBIDDEN
    return HTTPException(status_code=ma, detail=str(e))


@router.get("/users", response_model=list[UserRow])
def list_users(
    admin: Users,
    user: Annotated[User, Depends(require_permission("nhan_su", "read"))],
    authz: Authz,
) -> list[UserRow]:
    return admin.list_users(scope=_pham_vi_nhan_su(authz, user), actor=user)


@router.get("/users/{user_id}", response_model=UserRow)
def get_user(
    user_id: int,
    admin: Users,
    user: Annotated[User, Depends(require_permission("nhan_su", "read"))],
    authz: Authz,
) -> dict:
    try:
        return admin.get_user_row(user_id, scope=_pham_vi_nhan_su(authz, user), actor=user)
    except (UserNotFound, UserOutOfScope) as e:
        raise _loi_xem_tai_khoan(e) from None


# GỠ `POST /users`: mọi tài khoản đăng nhập PHẢI thuộc một hồ sơ nhân viên, nên đường tạo
# tài khoản duy nhất là qua Hồ sơ nhân sự (`POST /api/employees` kèm `account`, hoặc
# `POST /api/employees/{id}/account`). Không còn cửa nào đẻ ra tài khoản mồ côi.
# Ngoại lệ duy nhất là tài khoản hệ thống `admin` do seed tạo.


@router.put("/users/{user_id}/role", response_model=UserRow)
def assign_user_role(
    user_id: int,
    payload: RoleAssign,
    admin: Users,
    user: Annotated[object, Depends(require_permission("nhan_su", "assign_role"))],
) -> dict:
    try:
        updated = admin.assign_role(user_id=user_id, role_id=payload.role_id, actor_id=user.id)
    except InvalidRoleForDepartment as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None
    except UserNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    return {
        "id": updated.id,
        "code": updated.code,
        "name": updated.name,
        "username": updated.username,
        "department_id": updated.department_id,
        "role_id": updated.role_id,
        "is_active": updated.is_active,
    }


@router.put("/users/{user_id}/active", response_model=UserRow)
def set_user_active(
    user_id: int,
    payload: ActiveUpdate,
    admin: Users,
    user: Annotated[object, Depends(require_permission("nhan_su", "lock"))],
) -> dict:
    try:
        updated = admin.set_active(user_id=user_id, is_active=payload.is_active, actor_id=user.id)
    except CannotLockSelf as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None
    except UserNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    return {
        "id": updated.id,
        "code": updated.code,
        "name": updated.name,
        "username": updated.username,
        "department_id": updated.department_id,
        "role_id": updated.role_id,
        "is_active": updated.is_active,
    }


@router.put("/users/{user_id}", response_model=UserRow)
def update_user(
    user_id: int,
    payload: UserUpdate,
    admin: Users,
    authz: Authz,
    user: Annotated[object, Depends(require_permission("nhan_su", "update"))],
) -> dict:
    # PBI-2003: edit name + department. Changing department drops the old role (service).
    # Đổi phòng ban là quyền chi tiết `transfer` (đổi tên trong cùng phòng chỉ cần `update`).
    try:
        updated, _dropped = admin.update_user(
            user_id=user_id,
            name=payload.name,
            department_id=payload.department_id,
            actor_id=user.id,
            allow_transfer=authz.can(user, "nhan_su", "transfer"),
        )
    except TransferForbidden as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e)) from None
    except UADeptNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    except UserNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    return {
        "id": updated.id,
        "code": updated.code,
        "name": updated.name,
        "username": updated.username,
        "department_id": updated.department_id,
        "role_id": updated.role_id,
        "is_active": updated.is_active,
    }


@router.post("/users/{user_id}/reset-password", response_model=ResetPasswordOut)
def reset_user_password(
    user_id: int,
    admin: Users,
    user: Annotated[object, Depends(require_permission("nhan_su", "reset_password"))],
) -> ResetPasswordOut:
    # PBI-2006: set a temp password (shown once), revoke every session, audit.
    try:
        temp = admin.reset_password(user_id=user_id, actor_id=user.id)
    except UserNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    return ResetPasswordOut(temporary_password=temp)


@router.post(
    "/users/{user_id}/revoke-sessions",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def revoke_user_sessions(
    user_id: int,
    admin: Users,
    user: Annotated[object, Depends(require_permission("nhan_su", "revoke_sessions"))],
) -> Response:
    # PBI-2008: log the user out everywhere.
    try:
        admin.revoke_sessions(user_id=user_id, actor_id=user.id)
    except CannotRevokeSelf as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None
    except UserNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/users/{user_id}/sessions", response_model=list[SessionOut])
def list_user_sessions(
    user_id: int,
    admin: Users,
    user: Annotated[User, Depends(require_permission("nhan_su", "read"))],
    authz: Authz,
) -> list[SessionOut]:
    try:
        return admin.list_sessions(user_id, scope=_pham_vi_nhan_su(authz, user), actor=user)
    except (UserNotFound, UserOutOfScope) as e:
        raise _loi_xem_tai_khoan(e) from None


@router.get("/users/{user_id}/activity", response_model=list[AuditRow])
def list_user_activity(
    user_id: int,
    admin: Users,
    user: Annotated[User, Depends(require_permission("nhan_su", "read"))],
    authz: Authz,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[AuditRow]:
    try:
        dong = admin.list_activity(user_id, limit=limit, scope=_pham_vi_nhan_su(authz, user), actor=user)
    except (UserNotFound, UserOutOfScope) as e:
        raise _loi_xem_tai_khoan(e) from None
    return [
        AuditRow(
            id=a.id,
            actor_user_id=a.actor_user_id,
            actor_name=a.actor_name_luc_do or None,
            ip=a.ip or None,
            user_agent=a.user_agent or None,
            action=a.action,
            # Nhãn tiếng Việt lấy từ CÙNG một danh mục với màn Nhật ký — hai chỗ hiện cùng một
            # dòng audit thì không được gọi tên nó hai kiểu.
            nhan=audit_registry.tra(a.action, a.target or "").nhan,
            nhom=audit_registry.tra(a.action, a.target or "").nhom,
            target=a.target,
            target_loai=(a.target or "").split(":", 1)[0] or None,
            detail=a.detail,
            created_at=a.created_at,
        )
        for a in dong
    ]


@router.get("/roles", response_model=list[RoleOut])
def list_roles(
    department_id: int,
    svc: Service,
    # Tên vai trò trong một phòng là một phần của việc XEM phòng ban (màn chi tiết phòng
    # hiển thị chip vai trò; danh sách nhân sự vốn đã trả role_name với phong_ban:read).
    _: Annotated[object, Depends(require_permission("phong_ban", "read"))],
) -> list[RoleOut]:
    return svc.list_roles(department_id)


@router.post("/roles", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
def create_role(
    payload: RoleCreate,
    svc: Service,
    user: Annotated[object, Depends(require_permission("phong_ban", "create"))],
) -> RoleOut:
    try:
        return svc.create_role(
            name=payload.name, department_id=payload.department_id, actor_id=user.id
        )
    except RoleNameTaken as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
    except DepartmentNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None


@router.post(
    "/roles/{role_id}/duplicate",
    response_model=RoleOut,
    status_code=status.HTTP_201_CREATED,
)
def duplicate_role(
    role_id: int,
    payload: RoleDuplicate,
    svc: Service,
    user: Annotated[object, Depends(require_permission("phong_ban", "create"))],
    # Nhân bản CHÉP CẢ MA TRẬN QUYỀN, nên đòi ĐÚNG ô mà đường ghi quyền đòi — có `create`
    # không thôi thì chỉ đẻ được vai rỗng qua `POST /roles`, không bê được quyền của vai khác.
    _: Annotated[object, Depends(require_permission("phong_ban", "manage_permissions"))],
) -> RoleOut:
    try:
        return svc.duplicate_role(
            role_id=role_id,
            name=payload.name,
            department_id=payload.department_id,
            actor_id=user.id,
        )
    except RoleNameTaken as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
    except RoleNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    except DepartmentNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None


@router.put("/roles/{role_id}", response_model=RoleOut)
def rename_role(
    role_id: int,
    payload: RoleRename,
    svc: Service,
    user: Annotated[object, Depends(require_permission("phong_ban", "update"))],
) -> RoleOut:
    try:
        return svc.rename_role(role_id=role_id, name=payload.name, actor_id=user.id)
    except RoleNameTaken as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
    except RoleNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None


@router.delete(
    "/roles/{role_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_role(
    role_id: int,
    svc: Service,
    user: Annotated[object, Depends(require_permission("phong_ban", "delete"))],
    force: bool = Query(default=False),
) -> Response:
    """`force=true`: còn người giữ vai thì gỡ vai khỏi họ rồi xoá (15/10/2026)."""
    try:
        svc.delete_role(role_id=role_id, actor_id=user.id, force=force)
    except RoleInUse as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from None
    except RoleNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/roles/{role_id}/permissions", response_model=list[PermissionRow])
def get_role_permissions(
    role_id: int,
    svc: Service,
    _: Annotated[object, Depends(require_permission("phong_ban", "read"))],
) -> list[PermissionRow]:
    try:
        return svc.get_matrix(role_id)
    except RoleNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None


@router.get("/roles/{role_id}/duyet")
def get_role_duyet(
    role_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[object, Depends(require_permission("phong_ban", "read"))],
) -> dict:
    """Khối "Vai này đang duyệt" ở trang vai: chỉ đọc, sửa ai duyệt thì ở Quy trình duyệt."""
    return vai_dang_duyet(db, role_id)


@router.put("/roles/{role_id}/permissions", response_model=list[PermissionRow])
def save_role_permissions(
    role_id: int,
    payload: PermissionMatrixIn,
    svc: Service,
    user: Annotated[object, Depends(require_permission("phong_ban", "manage_permissions"))],
) -> list[PermissionRow]:
    try:
        return svc.save_matrix(
            role_id=role_id,
            rows=[r.model_dump() for r in payload.permissions],
            actor_id=user.id,
        )
    except RoleNotFound as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
