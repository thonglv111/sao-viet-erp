"""API Hóa đơn mua (04/12/2026) — ghi nhận hoá đơn của nhà cung cấp, phục vụ công nợ phải trả.

Quyền: module `hoa_don_mua` (read / create / update / cancel). Ô Xóa là ô chết — hoá đơn ghi sai thì
HUỶ, không xoá. Mọi lỗi nghiệp vụ là `PurchaseError` (404 / 422 / 409 / 403).
"""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from ..deps import get_hoa_don_mua_service, require_permission
from ..doi_tuong_nhan import MAN_MUA_KE_TOAN, hop
from ..models.user import User
from ..realtime import hub
from ..repositories.hoa_don_mua_repo import MOC_GHI, MOC_HOA_DON, BoLoc
from ..schemas.hoa_don_mua import (
    DongChuaGhiOut,
    HangChoHoaDonMuaOut,
    HoaDonMuaIn,
    HoaDonMuaListOut,
    HoaDonMuaOut,
    HoaDonMuaPatch,
    HuyHoaDonIn,
)
from ..services.hoa_don_mua.ghi import HoaDonMuaService
from ..services.hoa_don_mua.hang_cho import bao_hoa_don_mua_doi
from ..services.hoa_don_mua.hang_cho import hang_cho as hang_cho_hdm
from ..services.purchase_service import (
    MAX_PURCHASE_ATTACHMENT_BYTES,
    PurchaseConflict,
    PurchaseError,
    PurchaseForbidden,
    PurchaseNotFound,
    PurchaseValidationError,
)
from ..tai_len import doc_gioi_han

router = APIRouter(prefix="/api/hoa-don-mua", tags=["hoa-don-mua"])
MODULE = "hoa_don_mua"

Svc = Annotated[HoaDonMuaService, Depends(get_hoa_don_mua_service)]


def _map_error(exc: Exception) -> HTTPException:
    if isinstance(exc, PurchaseNotFound):
        return HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    if isinstance(exc, PurchaseValidationError):
        return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    if isinstance(exc, PurchaseConflict):
        return HTTPException(status.HTTP_409_CONFLICT, str(exc))
    if isinstance(exc, PurchaseForbidden):
        return HTTPException(status.HTTP_403_FORBIDDEN, str(exc))
    return HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))


def _bao_doi(row: dict, user: User, db) -> None:
    """Báo các màn Mua hàng / Kế toán tải lại: hoá đơn đổi hạn trả và công nợ."""
    from ..services.can_doi_cache import xoa_cache_can_doi

    xoa_cache_can_doi()
    hub.gui(
        {
            "type": "purchase_invoice_changed",
            "id": row.get("id"),
            "actor_user_id": user.id,
        },
        quyen=hop(MAN_MUA_KE_TOAN),
    )
    # Hàng chờ "Đã nhận chưa có hóa đơn" đổi theo hóa đơn: chấm không số ở mục Hóa đơn mua.
    bao_hoa_don_mua_doi(db, actor_id=user.id, ma=row.get("ma"))


# Route tĩnh khai TRƯỚC `/{id}` để không bị nuốt.
@router.get("/dong-chua-ghi", response_model=list[DongChuaGhiOut])
def dong_chua_ghi(
    svc: Svc,
    _: Annotated[User, Depends(require_permission(MODULE, "read"))],
    supplier_id: int = Query(gt=0),
    delivery_id: int | None = Query(default=None, gt=0),
    request_id: int | None = Query(default=None, gt=0),
    bo_qua_hoa_don_id: int | None = Query(default=None, gt=0),
):
    try:
        return svc.dong_chua_ghi(
            supplier_id, delivery_id=delivery_id, request_id=request_id,
            bo_qua_hoa_don_id=bo_qua_hoa_don_id,
        )
    except PurchaseError as exc:
        raise _map_error(exc) from None


@router.get("/hang-cho", response_model=list[HangChoHoaDonMuaOut])
def hang_cho(
    svc: Svc,
    _: Annotated[User, Depends(require_permission(MODULE, "read"))],
):
    """Hàng chờ "Đã nhận chưa có hóa đơn": mỗi nhà cung cấp một dòng. Giá trị ở đây là hàng đã nhận chưa
    ghi hóa đơn, thuộc chính module Hóa đơn mua nên cùng ô Xem của module."""
    return hang_cho_hdm(svc)


@router.get("", response_model=HoaDonMuaListOut)
def danh_sach(
    svc: Svc,
    _: Annotated[User, Depends(require_permission(MODULE, "read"))],
    tu_ngay: date | None = None,
    den_ngay: date | None = None,
    moc: str = Query(default=MOC_HOA_DON, pattern=f"^({MOC_HOA_DON}|{MOC_GHI})$"),
    q: str | None = Query(default=None, max_length=100),
    supplier_id: int | None = Query(default=None, gt=0),
    lech: bool | None = None,
    trang_thai: str | None = Query(default=None, pattern="^(issued|cancelled)$"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
):
    loc = BoLoc(
        tu_ngay=tu_ngay, den_ngay=den_ngay, moc=moc, q=(q or "").strip() or None,
        supplier_id=supplier_id, lech=lech, trang_thai=trang_thai,
    )
    return svc.danh_sach(loc, page=page, size=size)


@router.get("/{hoa_don_id}", response_model=HoaDonMuaOut)
def chi_tiet(
    hoa_don_id: int, svc: Svc,
    _: Annotated[User, Depends(require_permission(MODULE, "read"))],
):
    try:
        return svc.chi_tiet(hoa_don_id)
    except PurchaseError as exc:
        raise _map_error(exc) from None


@router.post("", response_model=HoaDonMuaOut, status_code=status.HTTP_201_CREATED)
def tao(
    body: HoaDonMuaIn, svc: Svc,
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
):
    try:
        row = svc.tao(
            **body.model_dump(exclude={"lines"}),
            lines=[d.model_dump() for d in body.lines],
            actor=user,
        )
    except PurchaseError as exc:
        raise _map_error(exc) from None
    _bao_doi(row, user, svc.db)
    return row


@router.patch("/{hoa_don_id}", response_model=HoaDonMuaOut)
def sua(
    hoa_don_id: int, body: HoaDonMuaPatch, svc: Svc,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
):
    truong = body.model_dump(exclude_unset=True, exclude={"lines"})
    lines = [d.model_dump() for d in body.lines] if body.lines is not None else None
    try:
        row = svc.sua(hoa_don_id, actor=user, lines=lines, **truong)
    except PurchaseError as exc:
        raise _map_error(exc) from None
    _bao_doi(row, user, svc.db)
    return row


@router.post("/{hoa_don_id}/huy", response_model=HoaDonMuaOut)
def huy(
    hoa_don_id: int, body: HuyHoaDonIn, svc: Svc,
    user: Annotated[User, Depends(require_permission(MODULE, "cancel"))],
):
    try:
        row = svc.huy(hoa_don_id, reason=body.reason, actor=user)
    except PurchaseError as exc:
        raise _map_error(exc) from None
    _bao_doi(row, user, svc.db)
    return row


@router.post("/{hoa_don_id}/dinh-kem", response_model=HoaDonMuaOut, status_code=status.HTTP_201_CREATED)
def them_dinh_kem(
    hoa_don_id: int, svc: Svc,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
    file: UploadFile = File(...),
):
    data = doc_gioi_han(file, MAX_PURCHASE_ATTACHMENT_BYTES, cho_rong=True)
    try:
        row = svc.them_dinh_kem(
            hoa_don_id, file_name=file.filename, content_type=file.content_type, data=data, actor=user
        )
    except PurchaseError as exc:
        raise _map_error(exc) from None
    _bao_doi(row, user, svc.db)
    return row


@router.delete("/{hoa_don_id}/dinh-kem/{attachment_id}", response_model=HoaDonMuaOut)
def xoa_dinh_kem(
    hoa_don_id: int, attachment_id: int, svc: Svc,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
):
    try:
        row = svc.xoa_dinh_kem(hoa_don_id, attachment_id, actor=user)
    except PurchaseError as exc:
        raise _map_error(exc) from None
    _bao_doi(row, user, svc.db)
    return row
