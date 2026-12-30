"""`/api/phan-viec`: Việc của tôi, Việc phòng, thao tác trên việc, và khai người nhận.

Ai thấy và làm được gì trên một việc theo chỗ đứng của người đó (`services/phan_viec/xem.py`), không theo ô
quyền; việc của người khác trả 404. Khai khâu và người nhận cần `quy_trinh_duyet`.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..doi_tuong_nhan import NGHE_LENH
from ..deps import CurrentUser, get_authorization_service, get_purchase_service, require_permission
from ..models.role import SCOPE_OWN
from ..models.user import User
from ..realtime import hub
from ..repositories.order_repo import OrderRepository
from ..repositories.phan_viec_repo import PhanViecRepository
from ..repositories.stock_request_repo import StockRequestRepository
from ..services.rbac_service import AuthorizationService
from ..services import duong_viec
from ..services.duyet import dang_ky, luot_chay
from ..services.duyet.chung import xem_duoc
from ..services.purchase_service import PurchaseForbidden, PurchaseNotFound, PurchaseService
from ..services.quyen_loai_chung_tu import module_cua_don_id
from ..services.phan_viec import cau_hinh, may, xem, xem_bang
from .kho_request import _require_visible

MODULE = "quy_trinh_duyet"

#: Mã lỗi của service → (mã HTTP, mã cho giao diện).
_LOI = {
    "khong_thay": (404, "ITEM_NOT_FOUND"), "da_co_nguoi_nhan": (409, "ITEM_TAKEN"),
    "da_dong": (409, "ITEM_NOT_OPEN"), "khong_duoc": (403, "NOT_ALLOWED"),
    "thieu_ly_do": (422, "REASON_REQUIRED"), "nguoi_khong_hop_le": (422, "TARGET_INVALID"),
    "dong_khong_hop_le": (422, "LINES_INVALID"), "da_doi": (409, "STEP_CONFLICT"),
    "khong_hop_le": (422, "STEP_INVALID"),
}


class _LoiRaCau(APIRoute):
    def get_route_handler(self) -> Callable:
        goc = super().get_route_handler()

        async def xu_ly(request):
            try:
                return await goc(request)
            except (may.LoiPhanViec, cau_hinh.LoiCauHinh) as e:
                http, code = _LOI[e.ma]
                raise HTTPException(status_code=http, detail={"code": code, "message": str(e)}) from e
            except IntegrityError as e:  # hai người cùng khai lần đầu
                raise HTTPException(status_code=409, detail={
                    "code": "STEP_CONFLICT", "message": "Người khác vừa lưu. Tải lại rồi sửa tiếp."}) from e

        return xu_ly


router = APIRouter(prefix="/api/phan-viec", tags=["phan-viec"], route_class=_LoiRaCau)

Db = Annotated[Session, Depends(get_db)]
Quyen = Annotated[AuthorizationService, Depends(get_authorization_service)]
Doc = Annotated[User, Depends(require_permission(MODULE, "read"))]
Sua = Annotated[User, Depends(require_permission(MODULE, "update"))]


class NhieuViec(BaseModel):
    itemIds: list[int] = Field(min_length=1, max_length=100)
    userId: int | None = None


class TraLai(BaseModel):
    reason: str = Field(default="", max_length=500)


class TachMon(BaseModel):
    lineIds: list[int] = Field(min_length=1)


class GiaoMon(BaseModel):
    lineId: int
    userId: int


class LuuKhau(BaseModel):
    enabled: bool = True
    dispatchDueHours: int | None = Field(default=None, ge=1, le=8760)
    workDueHours: int | None = Field(default=None, ge=1, le=8760)
    expectedVersion: int


class DoiNhan(BaseModel):
    type: str
    roleId: int | None = None
    mode: Literal["dispatch", "pool", "direct"] = "dispatch"
    assigneeId: int | None = None
    version: int


class LuuNhan(BaseModel):
    changes: list[DoiNhan] = Field(min_length=1, max_length=20)


# --- đọc -----------------------------------------------------------------------------------------


@router.get("/count")
def dem(db: Db, user: CurrentUser):
    return xem.dem(db, user)


@router.get("/badge")
def so_tren_thanh_ben(db: Db, user: CurrentUser):
    """Số ở mục "Công việc": việc đang giao cho tôi, việc chờ tôi chia hay nhận, và phiếu chờ tôi duyệt."""
    viec = xem.dem(db, user)
    duyet = luot_chay.dem(db, user)["pending"]
    return {"mine": viec["assigned"], "unclaimed": viec["queue"], "approvals": duyet,
            "total": viec["assigned"] + viec["queue"] + duyet}


@router.get("/items")
def danh_sach(db: Db, user: CurrentUser, authz: Quyen, view: str = "mine", unitId: int | None = None,
              step: str | None = None, q: str = "", overdue: bool = False, sort: str = "new", limit: int = 20,
              cursor: str | None = None):
    return xem.danh_sach(db, user, authz, cach_xem=view, vai=unitId, khau=step, tim=q, qua_han=overdue, sap=sort,
                         limit=limit, cursor=cursor)


@router.get("/tabs")
def cac_tab(db: Db, user: CurrentUser):
    return xem_bang.tabs(db, user)


@router.get("/table")
def bang(db: Db, user: CurrentUser, authz: Quyen, view: str = "mine", unitId: int | None = None, q: str = "",
         steps: str = "", overdue: bool = False, person: int | None = None, sort: str | None = None,
         dir: Literal["asc", "desc"] = "asc", page: int = 1, pageSize: int = 25):
    return xem_bang.trang(db, user, authz, cach_xem=view, vai=unitId, tim=q, khaus=[s for s in steps.split(",") if s],
                          qua_han=overdue, nguoi=person, sap=sort, giam=dir == "desc", page=page, page_size=pageSize)


@router.get("/items/{item_id}/lines")
def cac_mon_cua_viec(item_id: int, db: Db, user: CurrentUser):
    return {"lines": xem_bang.cac_dong(db, user, item_id)}


@router.get("/items/{item_id}")
def mot_viec(item_id: int, db: Db, user: CurrentUser, authz: Quyen):
    return xem.mot_viec(db, user, authz, item_id)


@router.get("/items/{item_id}/road")
def duong_cua_viec(item_id: int, db: Db, user: CurrentUser):
    return duong_viec.duong(db, user, item_id)


def _phai_xem_duoc(db: Session, user: User, authz: AuthorizationService, mua: PurchaseService, loai: str,
                   ban_ghi_id: int) -> None:
    """Theo đúng cửa đọc của từng loại chứng từ; không xem được thì 404 như không có."""
    duoc = False
    if loai in ("bao_gia", "don_mua_hang"):
        duoc = ban_ghi_id in xem_duoc(db, user, dang_ky.lay(loai), [ban_ghi_id])
    elif loai == "dot_nhan_hang":
        po = PhanViecRepository(db).don_cua_dot(ban_ghi_id)
        duoc = po is not None and po in xem_duoc(db, user, dang_ky.lay("don_mua_hang"), [po])
    elif loai == "don_hang_ban":
        repo = OrderRepository(db)
        don = repo.get_with_lines(ban_ghi_id)
        if don is not None:
            module = module_cua_don_id(db, ban_ghi_id)
            duoc = authz.can(user, module, "read") and repo.can_access(
                order=don, scope=authz.scope_for(user, module) or SCOPE_OWN, actor=user)
    elif loai == "yeu_cau_mua_hang":
        try:
            mua.get_department_request(ban_ghi_id, actor=user)
            duoc = True
        except (PurchaseNotFound, PurchaseForbidden):
            pass
    elif loai == "yeu_cau_kho":
        yc = StockRequestRepository(db).get_with_lines(ban_ghi_id)
        if yc is not None and authz.can(user, "kho", "read"):
            _require_visible(db, yc, user, authz)
            duoc = True
    if not duoc:
        raise may.LoiPhanViec("khong_thay", "Không thấy chứng từ này.")


@router.get("/documents/{type}/{id}")
def viec_cua_chung_tu(type: str, id: int, db: Db, user: CurrentUser, authz: Quyen,
                      mua: Annotated[PurchaseService, Depends(get_purchase_service)]):
    _phai_xem_duoc(db, user, authz, mua, type, id)
    return xem.cua_chung_tu(db, user, authz, type, id)


@router.get("/units/{unit_id}/candidates")
def nguoi_de_chia(unit_id: int, db: Db, user: CurrentUser):
    return xem.nguoi_de_chia(db, user, unit_id)


# --- thao tác ------------------------------------------------------------------------------------


def _phai_thay(db: Session, user: User, item_ids: list[int]) -> None:
    """Việc ngoài tầm mắt thì 404 trước khi nói gì về quyền hay trạng thái."""
    repo = PhanViecRepository(db)
    cho = xem.cho_dung(repo, user)
    for i in item_ids:
        xem.viec_thay_duoc(repo, cho, i)


def _lam(db: Session, user: User, item_ids: list[int], ham: Callable[[int], object]) -> list:
    _phai_thay(db, user, item_ids)
    ra = [ham(i) for i in item_ids]  # hỏng một việc thì không commit việc nào
    db.commit()
    if PhanViecRepository(db).co_viec_khau(item_ids, "lap_lenh_sx"):  # người phụ trách lệnh vừa đổi theo
        hub.gui({"type": "lsx_changed"}, quyen=NGHE_LENH)
    return ra


@router.post("/items/dispatch")
def chia(than: NhieuViec, db: Db, user: CurrentUser):
    if than.userId is None:
        raise may.LoiPhanViec("nguoi_khong_hop_le", "Chọn người nhận việc.")
    _lam(db, user, than.itemIds, lambda i: may.chia(db, i, user.id, than.userId))
    return {"ok": True}


@router.post("/items/selfAssign")
def tu_lam(than: NhieuViec, db: Db, user: CurrentUser):
    _lam(db, user, than.itemIds, lambda i: may.tu_lam(db, i, user.id))
    return {"ok": True}


@router.post("/items/{item_id}/claim")
def nhan(item_id: int, db: Db, user: CurrentUser):
    _lam(db, user, [item_id], lambda i: may.nhan(db, i, user.id))
    return {"ok": True}


@router.post("/items/{item_id}/return")
def tra_lai(item_id: int, than: TraLai, db: Db, user: CurrentUser):
    _lam(db, user, [item_id], lambda i: may.tra_lai(db, i, user.id, than.reason))
    return {"ok": True}


@router.post("/items/{item_id}/takeBack")
def thu_lai(item_id: int, db: Db, user: CurrentUser):
    _lam(db, user, [item_id], lambda i: may.thu_lai(db, i, user.id))
    return {"ok": True}


@router.post("/items/{item_id}/giveLine")
def giao_mot_mon(item_id: int, than: GiaoMon, db: Db, user: CurrentUser):
    _lam(db, user, [item_id], lambda i: may.giao_mon(db, i, user.id, than.lineId, than.userId))
    return {"ok": True}


@router.post("/items/{item_id}/split")
def chia_theo_mon(item_id: int, than: TachMon, db: Db, user: CurrentUser):
    moi = _lam(db, user, [item_id], lambda i: may.chia_theo_mon(db, i, user.id, than.lineIds))
    return {"id": moi[0]}


# --- cấu hình ------------------------------------------------------------------------------------


@router.get("/steps")
def cac_khau(db: Db, _u: Doc):
    return cau_hinh.cac_khau(db)


@router.put("/steps/{step_id}")
def luu_khau(step_id: str, than: LuuKhau, db: Db, user: Sua):
    ra = cau_hinh.luu_khau(db, user, step_id, bat=than.enabled, han_chia=than.dispatchDueHours,
                           han_lam=than.workDueHours, ban=than.expectedVersion)
    db.commit()
    return ra


@router.get("/receivers")
def nguoi_nhan(db: Db, _u: Doc):
    return cau_hinh.nguoi_nhan(db)


@router.put("/receivers")
def luu_nguoi_nhan(than: LuuNhan, db: Db, user: Sua):
    ra = cau_hinh.luu_nguoi_nhan(db, user, [
        {"type": c.type, "role_id": c.roleId, "mode": c.mode, "assignee_id": c.assigneeId, "version": c.version}
        for c in than.changes])
    db.commit()
    return ra
