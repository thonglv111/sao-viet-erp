"""API Phiếu giao hàng. Lập + xác nhận = ô Lập phiếu (create); sửa + hủy = update; khách trả = handover; tiền = view_cost."""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import CurrentUser, get_authorization_service, require_permission
from ..models.role import SCOPE_OWN
from ..models.user import User
from ..phan_he import module_bi_tat
from ..repositories.loc_danh_sach import hom_nay_vn
from ..repositories.phieu_giao_hang_doc_repo import LocPhieu
from ..schemas.giao_hang_hp import PhuongThucGiaoIn
from ..services.duyet import may
from ..services.giao_hang_hp.phuong_thuc import bao_nguoi_giao_phieu
from ..services.phieu_giao_hang import (
    LOAI_DUYET, PhieuGiaoHangConflict, PhieuGiaoHangError, PhieuGiaoHangNotFound, PhieuGiaoHangService,
)
from ..services.phieu_giao_hang.doc import PhieuGiaoHangDocService
from ..services.phieu_giao_hang.dung import dung_dich_vu
from ..services.phieu_giao_hang.kho import bao_doi
from ..services.phieu_xuat_ban_hang import PhieuXuatChuaCo
from ..services.rbac_service import AuthorizationService
from ..repositories.duyet_repo import DuyetRepository

MODULE = "phieu_giao_hang"

router = APIRouter(prefix="/api/phieu-giao-hang", tags=["phieu-giao-hang"])


def get_service(db: Annotated[Session, Depends(get_db)]) -> PhieuGiaoHangService:
    return dung_dich_vu(db)


Service = Annotated[PhieuGiaoHangService, Depends(get_service)]
Db = Annotated[Session, Depends(get_db)]
Authz = Annotated[AuthorizationService, Depends(get_authorization_service)]
Reader = Annotated[User, Depends(require_permission(MODULE, "read"))]
Writer = Annotated[User, Depends(require_permission(MODULE, "create"))]
Editor = Annotated[User, Depends(require_permission(MODULE, "update"))]
Returner = Annotated[User, Depends(require_permission(MODULE, "handover"))]


def _doc_phieu(phieu_id: int, user: CurrentUser, db: Db, authz: Authz) -> tuple[User, bool]:
    """Cổng đọc MỘT phiếu: có ô Xem, hoặc đã giữ việc duyệt chính phiếu đó (chỉ đọc)."""
    giu = DuyetRepository(db).da_giu_viec(user.id, MODULE, phieu_id)
    if not giu and not authz.can(user, MODULE, "read"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bạn không có quyền thực hiện thao tác này")
    return user, giu


NguoiDoc = Annotated[tuple[User, bool], Depends(_doc_phieu)]


class DongIn(BaseModel):
    order_id: int
    order_line_id: int
    so_luong: int


class PhieuIn(BaseModel):
    customer_id: int
    kho_id: int | None = None
    ngay_giao: date
    dia_chi: str = Field("", max_length=500)
    nguoi_nhan: str | None = Field(None, max_length=255)
    sdt_nguoi_nhan: str | None = Field(None, max_length=30)
    bien_so_xe: str | None = Field(None, max_length=30)
    ghi_chu: str | None = Field(None, max_length=1000)
    #: Chỉ bản cài Hà Phương đọc. Vắng thì giữ cách giao đã ghi; `loai` trống là bỏ chọn.
    phuong_thuc: PhuongThucGiaoIn | None = None
    dong: list[DongIn] = Field(min_length=1, max_length=500)


class PhieuSuaIn(PhieuIn):
    ban: int


class BanIn(BaseModel):
    ban: int


class TraDongIn(BaseModel):
    dong_id: int
    so_luong: int = Field(gt=0)


class TraHangIn(BanIn):
    dong: list[TraDongIn] = Field(min_length=1, max_length=500)


class HuyIn(BanIn):
    ly_do: str = Field(max_length=500)


def _loi(e: PhieuGiaoHangError) -> HTTPException:
    ma = (status.HTTP_404_NOT_FOUND if isinstance(e, PhieuGiaoHangNotFound)
          else status.HTTP_409_CONFLICT if isinstance(e, PhieuGiaoHangConflict)
          else status.HTTP_400_BAD_REQUEST)
    return HTTPException(status_code=ma, detail=str(e))


def _scope(authz: AuthorizationService, user: User) -> str:
    return authz.scope_for(user, MODULE) or SCOPE_OWN


def _ghi(db: Session, lam):
    try:
        ra = lam()
        db.commit()
    except PhieuGiaoHangError as e:
        db.rollback()
        raise _loi(e) from None
    return ra


def _chi_tiet(svc, authz, user, phieu_id: int, *, giu: bool = False) -> dict:
    # Người giữ việc duyệt đọc được phiếu ngoài phạm vi đơn của mình và thấy giá bán của chính phiếu.
    try:
        return svc.chi_tiet(phieu_id, actor=user, scope="all" if giu else _scope(authz, user),
                            xem_tien=authz.can(user, MODULE, "view_cost"), gia_ban=giu)
    except PhieuGiaoHangError as e:
        raise _loi(e) from None


def _doc(svc: Service) -> PhieuGiaoHangDocService:
    return PhieuGiaoHangDocService(svc)


Doc = Annotated[PhieuGiaoHangDocService, Depends(_doc)]


def _loc(tab: str | None = Query(None, pattern="^(tat_ca|hom_nay|cho_hoa_don|nhap)$"),
         q: str | None = Query(None, max_length=100), khach_id: int | None = None, kho_id: int | None = None,
         nguoi_lap_id: int | None = None, tu: date | None = None, den: date | None = None,
         trang_thai: str | None = Query(None, max_length=30), da_huy: bool = False,
         sap_xep: str | None = Query(None, pattern="^(ma|tam_tinh|trang_thai|ngay_giao)$"),
         chieu: str = Query("asc", pattern="^(asc|desc)$")) -> LocPhieu:
    return LocPhieu(hom_nay=hom_nay_vn(), tab=None if tab == "tat_ca" else tab, q=q, khach_id=khach_id,
                    kho_id=kho_id, nguoi_lap_id=nguoi_lap_id, tu=tu, den=den, trang_thai=trang_thai,
                    da_huy=da_huy, sap_xep=sap_xep, chieu=chieu)


Loc = Annotated[LocPhieu, Depends(_loc)]


def _doc_mot(lam):
    try:
        return lam()
    except PhieuGiaoHangError as e:
        raise _loi(e) from None


# Route tĩnh khai TRƯỚC `/{phieu_id}` để không bị nuốt.
@router.get("")
def danh_sach(doc: Doc, loc: Loc, authz: Authz, user: Reader, trang: int = Query(1, ge=1),
              moi_trang: int = Query(20, ge=1, le=100)) -> dict:
    return doc.danh_sach(loc, actor=user, scope=_scope(authz, user),
                         xem_tien=authz.can(user, MODULE, "view_cost"), trang=trang, moi_trang=moi_trang)


@router.get("/xuat-excel")
def xuat_excel(doc: Doc, loc: Loc, authz: Authz, user: Reader,
               ids: list[int] | None = Query(None, max_length=500)) -> Response:
    if ids:
        # Đã tick thì ra đúng các phiếu đó (vẫn trong phạm vi người xem), bộ lọc đang đặt không tính.
        loc = LocPhieu(hom_nay=loc.hom_nay, da_huy=True, ids=tuple(ids), sap_xep=loc.sap_xep, chieu=loc.chieu)
    noi_dung = doc.excel(loc, actor=user, scope=_scope(authz, user),
                         xem_tien=authz.can(user, MODULE, "view_cost"))
    return Response(
        content=noi_dung, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="phieu-giao-hang.xlsx"'})


@router.get("/bo-loc")
def bo_loc(doc: Doc, authz: Authz, user: Reader) -> dict:
    return doc.bo_loc(actor=user, scope=_scope(authz, user))


@router.get("/kho-xuat")
def kho_xuat(svc: Service, user: Reader) -> dict:
    return {**svc.kho_xuat(), "nhan_gui": may.nhan_gui(svc.db, LOAI_DUYET)}


@router.get("/don-lay-duoc")
def don_lay_duoc(svc: Service, authz: Authz, user: Reader, khach_id: int | None = None,
                 q: str | None = Query(None, max_length=100), trang: int = Query(1, ge=1),
                 order_id: int | None = None) -> dict:
    try:
        return svc.don_lay_duoc(actor=user, scope=_scope(authz, user), khach_id=khach_id, q=q, trang=trang,
                                order_id=order_id)
    except PhieuGiaoHangError as e:
        raise _loi(e) from None


@router.get("/hang-cua-don")
def hang_cua_don(svc: Service, authz: Authz, user: Reader,
                 order_ids: list[int] = Query(..., max_length=100), kho_id: int | None = None) -> list[dict]:
    try:
        return svc.hang_cua_don(order_ids=order_ids, actor=user, scope=_scope(authz, user), kho_id=kho_id,
                                xem_tien=authz.can(user, MODULE, "view_cost"))
    except PhieuGiaoHangError as e:
        raise _loi(e) from None


@router.post("", status_code=status.HTTP_201_CREATED)
def lap(body: PhieuIn, svc: Service, db: Db, authz: Authz, user: Writer) -> dict:
    p = _ghi(db, lambda: svc.luu(id=None, data=body.model_dump(), ban=None, actor=user,
                                 scope=_scope(authz, user)))
    return _chi_tiet(svc, authz, user, p.id)


@router.get("/{phieu_id}")
def chi_tiet(phieu_id: int, svc: Service, authz: Authz, doc: NguoiDoc) -> dict:
    user, giu = doc
    return _chi_tiet(svc, authz, user, phieu_id, giu=giu)


@router.get("/{phieu_id}/so-kho")
def so_kho(phieu_id: int, doc: Doc, authz: Authz, nguoi: NguoiDoc) -> list[dict]:
    user, giu = nguoi
    scope = "all" if giu else _scope(authz, user)
    return _doc_mot(lambda: doc.so_kho(phieu_id, actor=user, scope=scope))


@router.get("/{phieu_id}/nhat-ky")
def nhat_ky(phieu_id: int, doc: Doc, authz: Authz, nguoi: NguoiDoc) -> list[dict]:
    user, giu = nguoi
    scope = "all" if giu else _scope(authz, user)
    return _doc_mot(lambda: doc.nhat_ky(phieu_id, actor=user, scope=scope))


@router.get("/{phieu_id}/du-lieu-in")
def du_lieu_in(phieu_id: int, doc: Doc, authz: Authz, user: Reader) -> dict:
    try:
        return _doc_mot(lambda: doc.du_lieu_in(phieu_id, actor=user, scope=_scope(authz, user),
                                               xem_tien=authz.can(user, MODULE, "view_cost")))
    except PhieuXuatChuaCo as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None


class InIn(BaseModel):
    mau: str = Field(pattern="^(co_gia|khong_gia)$")


@router.post("/{phieu_id}/in", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def da_in(phieu_id: int, body: InIn, doc: Doc, db: Db, authz: Authz, user: Reader):
    if body.mau == "co_gia" and not authz.can(user, MODULE, "view_cost"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn không có quyền in mẫu có giá")
    _ghi(db, lambda: doc.ghi_in(phieu_id, mau=body.mau, actor=user, scope=_scope(authz, user)))


@router.put("/{phieu_id}")
def sua(phieu_id: int, body: PhieuSuaIn, svc: Service, db: Db, authz: Authz, user: Editor) -> dict:
    _ghi(db, lambda: svc.luu(id=phieu_id, data=body.model_dump(), ban=body.ban, actor=user,
                             scope=_scope(authz, user)))
    return _chi_tiet(svc, authz, user, phieu_id)


@router.post("/{phieu_id}/xac-nhan")
def xac_nhan(phieu_id: int, body: BanIn, svc: Service, db: Db, authz: Authz, user: Writer) -> dict:
    _p, req = _ghi(db, lambda: svc.xac_nhan(phieu_id, ban=body.ban, actor=user, scope=_scope(authz, user)))
    if req is not None:  # None: phiếu sang chờ duyệt, duyệt xong mới gửi kho
        svc.stock_requests.thong_bao_yeu_cau_moi(req)  # SAU commit, không thì kho chưa thấy đề nghị
        if not module_bi_tat("giao_hang_hp"):
            bao_nguoi_giao_phieu(db, phieu_id)
    bao_doi()
    return _chi_tiet(svc, authz, user, phieu_id)


@router.post("/{phieu_id}/tra-hang")
def tra_hang(phieu_id: int, body: TraHangIn, svc: Service, db: Db, authz: Authz, user: Returner) -> dict:
    _p, req = _ghi(db, lambda: svc.tra_hang(phieu_id, dong=[d.model_dump() for d in body.dong], ban=body.ban,
                                             actor=user, scope=_scope(authz, user)))
    svc.stock_requests.thong_bao_yeu_cau_moi(req)
    bao_doi()
    return _chi_tiet(svc, authz, user, phieu_id)


class LenXeIn(BaseModel):
    dong_id: int
    len_xe: bool


@router.post("/{phieu_id}/len-xe")
def len_xe(phieu_id: int, body: LenXeIn, svc: Service, db: Db, authz: Authz, user: Editor) -> dict:
    _ghi(db, lambda: svc.len_xe(phieu_id, dong_id=body.dong_id, len_xe=body.len_xe, actor=user,
                                scope=_scope(authz, user)))
    return _chi_tiet(svc, authz, user, phieu_id)


@router.post("/{phieu_id}/huy")
def huy(phieu_id: int, body: HuyIn, svc: Service, db: Db, authz: Authz, user: Editor) -> dict:
    _ghi(db, lambda: svc.huy(phieu_id, ly_do=body.ly_do, ban=body.ban, actor=user, scope=_scope(authz, user)))
    bao_doi()
    return _chi_tiet(svc, authz, user, phieu_id)
