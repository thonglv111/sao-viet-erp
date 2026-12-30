"""API quy trình duyệt tự cấu hình (`/api/duyet`).

Đọc cấu hình cần `quy_trinh_duyet:read`, sửa và `/admin/*` cần `quy_trinh_duyet:update`; phần còn lại chỉ cần
đăng nhập và việc của người khác trả 404. Router commit; lỗi nghiệp vụ trả `{detail: {code, message}}`.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.routing import APIRoute
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import CurrentUser, require_permission
from ..models.user import User
from ..services.duyet import cau_hinh, chua_mo, duong_di, luot_chay, may, nhac_thieu
from ..services.duyet.dang_ky import LoiDuyet

MODULE = "quy_trinh_duyet"


class _LoiRaCau(APIRoute):
    """`LoiDuyet` ở bất kỳ đường nào thành câu trả lời có mã và câu tiếng Việt."""

    def get_route_handler(self) -> Callable:
        goc = super().get_route_handler()

        async def xu_ly(request):
            try:
                return await goc(request)
            except LoiDuyet as e:
                chi_tiet = {"code": e.code, "message": e.message}
                if e.issues is not None:
                    chi_tiet["issues"] = e.issues
                raise HTTPException(status_code=e.http, detail=chi_tiet) from e

        return xu_ly


router = APIRouter(prefix="/api/duyet", tags=["duyet"], route_class=_LoiRaCau)

Db = Annotated[Session, Depends(get_db)]
Doc = Annotated[User, Depends(require_permission(MODULE, "read"))]
Sua = Annotated[User, Depends(require_permission(MODULE, "update"))]


class LuuLuong(BaseModel):
    definition: dict | None = None
    active: bool | None = None
    expectedVersion: int


class Thu(BaseModel):
    definition: dict | None = None
    values: dict[str, Any] | None = None
    documentId: str | None = None
    rejectAt: str | None = None


class XemTruoc(BaseModel):
    type: str
    id: str | None = None
    values: dict[str, Any] | None = None
    #: Khai hộ: mã nhân viên được khai (chỉ loại đơn nhân sự).
    employeeId: int | None = None


class LamViec(BaseModel):
    comment: str | None = None
    reason: str | None = None
    returnTo: int | None = None
    userIds: list[str] = []
    agree: bool | None = None
    inputs: dict | None = None
    lineIds: list[str] | None = None


class LamNhieu(BaseModel):
    taskIds: list[str]
    decision: str
    comment: str | None = None


class UyQuyen(BaseModel):
    fromUserId: str | None = None
    toUserId: str
    startsAt: datetime
    endsAt: datetime
    types: list[str] | None = None
    moveExisting: bool = False


class ThayNguoi(BaseModel):
    fromUserId: str
    toUserId: str
    moveOpen: bool = False


# --- Cấu hình ----------------------------------------------------------------------------------------

@router.get("/types")
def cac_loai(db: Db, _u: Doc):
    return cau_hinh.danh_sach_loai(db)


@router.get("/types/{type}/flow")
def luong(type: str, db: Db, _u: Doc):
    return cau_hinh.luong(db, type)


@router.put("/types/{type}/flow")
def luu_luong(type: str, than: LuuLuong, db: Db, user: Sua):
    ra = cau_hinh.luu_luong(db, type, actor=user, dinh_nghia=than.definition, bat=than.active,
                            phien_ban=than.expectedVersion)
    db.commit()
    may.mo_luot_ton_dong(db, chi_loai=type, tu_di_tiep=False, bao_tin=True)
    return ra


@router.get("/types/{type}/fields")
def truong(type: str, _u: Doc):
    return cau_hinh.truong(type)


@router.get("/types/{type}/options/{field}")
def lua_chon(type: str, field: str, db: Db, _u: Doc, search: str = "", ids: str | None = None):
    return cau_hinh.lua_chon(db, type, field, search, ids)


@router.get("/types/{type}/roleHolders")
def nguoi_giu_vai(type: str, db: Db, _u: Doc):
    return cau_hinh.nguoi_giu_vai(db, type)


@router.get("/types/{type}/flowVersions")
def cac_phien_ban(type: str, db: Db, _u: Doc):
    return cau_hinh.phien_ban(db, type)


@router.get("/types/{type}/flowVersions/{version}")
def mot_phien_ban(type: str, version: int, db: Db, _u: Doc):
    return cau_hinh.mot_phien_ban(db, type, version)


@router.get("/types/{type}/sampleDocuments")
def phieu_mau(type: str, db: Db, user: Doc, limit: int = 5):
    return cau_hinh.phieu_mau(db, type, user, limit)


@router.get("/types/{type}/states")
def trang_thai(type: str, _u: Doc):
    return cau_hinh.trang_thai(type)


@router.get("/types/{type}/log")
def nhat_ky(type: str, db: Db, _u: Doc, cursor: str | None = None, limit: int = 30,
            actorId: str | None = None, kinds: str | None = None, tu: date | None = Query(None, alias="from"),
            den: date | None = Query(None, alias="to")):
    return cau_hinh.nhat_ky(db, type, cursor, limit, nguoi_id=actorId, tu=tu, den=den, cac_loai=kinds)


@router.post("/types/{type}/resolve")
def thu(type: str, than: Thu, db: Db, user: Doc):
    return cau_hinh.thu(db, type, user, dinh_nghia=than.definition, gia_tri=than.values or {},
                        ban_ghi_id=than.documentId, tu_choi_o=than.rejectAt)


@router.post("/types/{type}/vacancies")
def thieu_nguoi_duyet(type: str, than: Thu, db: Db, _u: Doc):
    """Bước đang không ra người duyệt, tính trên sơ đồ đang sửa (chưa cần lưu)."""
    return nhac_thieu.thieu_nguoi(db, type, than.definition)


@router.get("/suggestions")
def goi_y(type: str, db: Db, _u: Doc):
    return cau_hinh.goi_y(db, type)


@router.get("/userOptions")
def tim_nguoi(db: Db, _u: CurrentUser, search: str = ""):
    return cau_hinh.tim_nguoi(db, search)


@router.get("/unitOptions")
def cac_phong(db: Db, _u: Doc):
    return cau_hinh.cac_phong(db)


# --- Hộp thư ------------------------------------------------------------------------------------------

@router.get("/tasks/count")
def dem_viec(db: Db, user: CurrentUser):
    return luot_chay.dem(db, user)


@router.get("/tasks")
def hop_thu(db: Db, user: CurrentUser, view: str = "pending", type: str | None = None, overdue: bool = False,
            q: str = "", limit: int = 20, cursor: str | None = None):
    return luot_chay.hop_thu(db, user, view=view, loai=type, tre=overdue, tim=q, limit=limit, con_tro=cursor)


@router.get("/tasks/holding")
def dang_giu(db: Db, user: CurrentUser, type: str, ids: Annotated[str, Query(max_length=6000)] = ""):
    """Trong các chứng từ đang hiện trên màn, cái nào đang chờ chính người xem quyết. Một câu cho cả trang."""
    ds = [int(x) for x in ids.split(",") if x.isdigit()]
    return {"recordIds": sorted(may.viec_cua(db, type, ds, user.id))}


@router.post("/tasks/bulk")
def lam_nhieu(than: LamNhieu, db: Db, user: CurrentUser):
    if than.decision not in ("approve", "reject"):
        raise LoiDuyet("NOT_ALLOWED", "Chỉ duyệt hoặc từ chối được một lượt.")
    ra = luot_chay.lam_nhieu(db, user, than.taskIds, duyet=than.decision == "approve", y_kien=than.comment)
    db.commit()
    return ra


@router.get("/tasks/{task_id}")
def mot_viec(task_id: str, db: Db, user: CurrentUser):
    return luot_chay.mot_viec(db, user, task_id)


@router.post("/tasks/{task_id}/{action}")
def lam_viec(task_id: str, action: str, than: LamViec, db: Db, user: CurrentUser):
    ra = luot_chay.lam_viec(db, user, task_id, action, y_kien=than.comment, ly_do=than.reason,
                            tra_ve=than.returnTo, nguoi=than.userIds, dong_y=than.agree, nhap=than.inputs,
                            dong=than.lineIds)
    db.commit()
    return ra


# --- Chứng từ ----------------------------------------------------------------------------------------

@router.get("/documents/{type}/{id}/progress")
def tien_trinh(type: str, id: str, db: Db, user: CurrentUser):
    return luot_chay.tien_trinh(db, user, type, id)


@router.get("/documents/{type}/{id}/road")
def duong_chung_tu(type: str, id: str, db: Db, user: CurrentUser):
    return duong_di.duong_chung_tu(db, user, type, id)


@router.post("/route/preview")
def xem_truoc(than: XemTruoc, db: Db, user: CurrentUser):
    return duong_di.xem_truoc(db, user, than.type, than.id, than.values or {}, than.employeeId)


@router.get("/documents/{type}/{id}/summary")
def tom_tat(type: str, id: str, db: Db, user: CurrentUser):
    return luot_chay.tom_tat_chung_tu(db, user, type, id)


@router.post("/documents/{type}/{id}/withdraw")
def rut_lai(type: str, id: str, db: Db, user: CurrentUser):
    luot_chay.rut_lai(db, user, type, id)
    db.commit()
    return {}


# --- Lượt chạy ---------------------------------------------------------------------------------------

@router.get("/runs")
def cac_luot(db: Db, user: Doc, view: str = "waiting", type: str | None = None, q: str = "",
             cursor: str | None = None, limit: int = 50, tu: date | None = Query(None, alias="from"),
             den: date | None = Query(None, alias="to")):
    return luot_chay.luot_chay(db, user, view=view, loai=type, tim=q, con_tro=cursor, limit=limit, tu=tu, den=den)


@router.get("/runs/counts")
def dem_luot(db: Db, user: Doc):
    return luot_chay.dem_luot_chay(db, user)


@router.get("/runs/{run_id}")
def mot_luot(run_id: str, db: Db, user: Doc):
    return luot_chay.chi_tiet_luot(db, user, run_id)


# --- Đang chờ mà chưa mở được lượt ------------------------------------------------------------------

class MoLai(BaseModel):
    #: Bỏ trống cả hai: mở lại tất cả.
    type: str | None = None
    id: int | None = None


@router.get("/unopened")
def chua_mo_luot(db: Db, _u: Doc):
    return chua_mo.danh_sach(db)


@router.post("/unopened/open")
def mo_lai_luot(than: MoLai, db: Db, user: Sua):
    return chua_mo.mo_lai(db, loai=than.type, ma=than.id, actor=user)


# --- Ủy quyền và thay người ---------------------------------------------------------------------------

def _tao_uy_quyen(db: Session, user: User, than: UyQuyen, tu: str) -> dict:
    luot_chay.tao_uy_quyen(db, actor=user, tu=tu, den=than.toUserId, bat_dau=than.startsAt, ket_thuc=than.endsAt,
                           loai=than.types, chuyen_viec_cu=than.moveExisting)
    return {}


@router.get("/delegations")
def uy_quyen_cua_toi(db: Db, user: CurrentUser, all: bool = False):
    return luot_chay.uy_quyen(db, user_id=user.id, ca_da_het=all)


@router.post("/delegations")
def tu_uy_quyen(than: UyQuyen, db: Db, user: CurrentUser):
    return _tao_uy_quyen(db, user, than, str(user.id))


@router.post("/delegations/{id}/cancel")
def huy_uy_quyen_cua_toi(id: str, db: Db, user: CurrentUser):
    luot_chay.huy_uy_quyen(db, actor=user, chu=id, moi_nguoi=False)
    db.commit()
    return {}


@router.get("/admin/delegations")
def moi_uy_quyen(db: Db, _u: Sua, all: bool = False):
    return luot_chay.uy_quyen(db, user_id=None, ca_da_het=all)


@router.post("/admin/delegations")
def uy_quyen_ho(than: UyQuyen, db: Db, user: Sua):
    return _tao_uy_quyen(db, user, than, than.fromUserId or "")


@router.post("/admin/delegations/{id}/cancel")
def huy_uy_quyen(id: str, db: Db, user: Sua):
    luot_chay.huy_uy_quyen(db, actor=user, chu=id, moi_nguoi=True)
    db.commit()
    return {}


@router.get("/admin/replaceApprover/preview")
def xem_truoc_thay(fromUserId: str, db: Db, _u: Sua):
    return luot_chay.xem_truoc_thay(db, fromUserId)


@router.post("/admin/replaceApprover")
def thay_nguoi(than: ThayNguoi, db: Db, user: Sua):
    return luot_chay.thay_nguoi(db, actor=user, tu=than.fromUserId, den=than.toUserId,
                                ca_viec_dang_cho=than.moveOpen)


@router.get("/admin/lockedApprovers")
def nguoi_bi_khoa(db: Db, _u: Sua):
    return luot_chay.nguoi_duyet_bi_khoa(db)
