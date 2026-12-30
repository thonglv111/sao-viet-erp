"""API Hóa đơn bán (chứng từ bán, 04/12/2026) — gộp nhiều đơn của một khách, có thể để trống số hóa đơn.

Quyền: module `hoa_don_ban` (read / create / update / cancel). Tiền là nội dung chính nên quyền đọc
module là thấy tiền; không có quyền đọc thì 403 cả bản ghi. Ô Xóa là ô chết — ghi sai thì HUỶ.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..deps import get_hoa_don_ban_service, require_permission
from ..doi_tuong_nhan import MAN_BAN_HANG, MAN_MUA_KE_TOAN, hop
from ..models.user import User
from ..realtime import hub
from ..repositories.hoa_don_ban_repo import MOC_CHUNG_TU, MOC_GHI, MOC_HOA_DON, BoLoc
from ..schemas.hoa_don_ban import (
    DieuChinhIn,
    HangChoKhachOut,
    HoaDonBanIn,
    HoaDonBanListOut,
    HoaDonBanOut,
    HoaDonBanPatch,
    HuyIn,
    LuotChuaGhiOut,
    ThayTheIn,
)
from ..services.hoa_don_ban.ghi import (
    HoaDonBanConflict,
    HoaDonBanError,
    HoaDonBanNotFound,
    HoaDonBanService,
    HoaDonBanValidationError,
)

router = APIRouter(prefix="/api/hoa-don-ban", tags=["hoa-don-ban"])
MODULE = "hoa_don_ban"

Svc = Annotated[HoaDonBanService, Depends(get_hoa_don_ban_service)]


def _map_error(exc: Exception) -> HTTPException:
    if isinstance(exc, HoaDonBanNotFound):
        return HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    if isinstance(exc, HoaDonBanValidationError):
        return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    if isinstance(exc, HoaDonBanConflict):
        return HTTPException(status.HTTP_409_CONFLICT, str(exc))
    return HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))


def _bao_doi(loai: str, row: dict, user: User) -> None:
    """Tín hiệu nạp lại cho nhóm bán hàng + kế toán (công nợ, phiếu thu, ngăn đơn, hàng chờ). Chỉ gửi
    TÍN HIỆU, không mã đơn / số tiền."""
    hub.gui({"type": loai, "id": row.get("id"), "actor_user_id": user.id},
            quyen=hop(MAN_MUA_KE_TOAN, MAN_BAN_HANG))


def _dong(d) -> dict:
    return d.model_dump()


# Route tĩnh khai TRƯỚC `/{id}` để không bị nuốt.
@router.get("/luot-chua-ghi", response_model=list[LuotChuaGhiOut])
def luot_chua_ghi(
    svc: Svc, _: Annotated[User, Depends(require_permission(MODULE, "read"))],
    customer_id: int = Query(gt=0),
    phieu_giao_hang_id: int | None = Query(None, gt=0),
):
    try:
        return svc.luot_chua_ghi(customer_id, phieu_giao_hang_id)
    except HoaDonBanError as exc:
        raise _map_error(exc) from None


@router.get("/hang-cho", response_model=list[HangChoKhachOut])
def hang_cho(svc: Svc, _: Annotated[User, Depends(require_permission(MODULE, "read"))]):
    return svc.hang_cho()


@router.get("", response_model=HoaDonBanListOut)
@router.get("/", response_model=HoaDonBanListOut, include_in_schema=False)
def danh_sach(
    svc: Svc, _: Annotated[User, Depends(require_permission(MODULE, "read"))],
    tu_ngay: date | None = None,
    den_ngay: date | None = None,
    moc: str = Query(default=MOC_CHUNG_TU, pattern=f"^({MOC_CHUNG_TU}|{MOC_HOA_DON}|{MOC_GHI})$"),
    q: str | None = Query(default=None, max_length=100),
    loai: str | None = Query(default=None, pattern="^(goc|thay_the|dieu_chinh)$"),
    trang_thai: str | None = Query(default=None, pattern="^(issued|replaced|cancelled)$"),
    co_so: bool | None = None,
    customer_id: int | None = Query(default=None, gt=0),
    order_id: int | None = Query(default=None, gt=0),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
):
    if tu_ngay and den_ngay and tu_ngay > den_ngay:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ngày bắt đầu không được sau ngày kết thúc.")
    loc = BoLoc(tu_ngay=tu_ngay, den_ngay=den_ngay, moc=moc, q=(q or "").strip() or None, loai=loai,
                trang_thai=trang_thai, co_so=co_so, customer_id=customer_id, order_id=order_id)
    return svc.danh_sach(loc, page=page, size=size)


@router.get("/{hoa_don_id}", response_model=HoaDonBanOut)
def chi_tiet(hoa_don_id: int, svc: Svc, _: Annotated[User, Depends(require_permission(MODULE, "read"))]):
    try:
        return svc.chi_tiet(hoa_don_id)
    except HoaDonBanError as exc:
        raise _map_error(exc) from None


@router.post("", response_model=HoaDonBanOut, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=HoaDonBanOut, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def tao(body: HoaDonBanIn, svc: Svc, user: Annotated[User, Depends(require_permission(MODULE, "create"))]):
    try:
        row = svc.tao(actor=user, **body.model_dump(exclude={"lines"}),
                      lines=[_dong(d) for d in body.lines])
    except HoaDonBanError as exc:
        raise _map_error(exc) from None
    _bao_doi("sales_invoice_created", row, user)
    svc.bao_sau_doi(row, actor_id=user.id, moi=True)
    return row


@router.post("/thay-the", response_model=HoaDonBanOut, status_code=status.HTTP_201_CREATED)
def thay_the(body: ThayTheIn, svc: Svc, user: Annotated[User, Depends(require_permission(MODULE, "create"))]):
    """Chứng từ mới thay một hay nhiều chứng từ gốc cùng khách; gốc thành `replaced`."""
    try:
        row = svc.thay_the(actor=user, **body.model_dump(exclude={"lines"}),
                           lines=[_dong(d) for d in body.lines])
    except HoaDonBanError as exc:
        raise _map_error(exc) from None
    _bao_doi("sales_invoice_updated", row, user)
    svc.bao_sau_doi(row, actor_id=user.id)
    return row


@router.post("/dieu-chinh", response_model=HoaDonBanOut, status_code=status.HTTP_201_CREATED)
def dieu_chinh(body: DieuChinhIn, svc: Svc,
               user: Annotated[User, Depends(require_permission(MODULE, "create"))]):
    """Chứng từ điều chỉnh dòng dương / âm, mỗi dòng trỏ một dòng gốc."""
    try:
        row = svc.dieu_chinh(actor=user, **body.model_dump(exclude={"lines"}),
                             lines=[_dong(d) for d in body.lines])
    except HoaDonBanError as exc:
        raise _map_error(exc) from None
    _bao_doi("sales_invoice_updated", row, user)
    svc.bao_sau_doi(row, actor_id=user.id)
    return row


@router.patch("/{hoa_don_id}", response_model=HoaDonBanOut)
def sua(hoa_don_id: int, body: HoaDonBanPatch, svc: Svc,
        user: Annotated[User, Depends(require_permission(MODULE, "update"))]):
    truong = body.model_dump(exclude_unset=True, exclude={"lines"})
    lines = [_dong(d) for d in body.lines] if body.lines is not None else None
    try:
        row = svc.sua(hoa_don_id, actor=user, lines=lines, **truong)
    except HoaDonBanError as exc:
        raise _map_error(exc) from None
    _bao_doi("sales_invoice_updated", row, user)
    if lines is not None:
        svc.bao_sau_doi(row, actor_id=user.id)
    return row


@router.post("/{hoa_don_id}/huy", response_model=HoaDonBanOut)
def huy(hoa_don_id: int, body: HuyIn, svc: Svc,
        user: Annotated[User, Depends(require_permission(MODULE, "cancel"))]):
    try:
        row = svc.huy(hoa_don_id, actor=user, reason=body.reason)
    except HoaDonBanError as exc:
        raise _map_error(exc) from None
    _bao_doi("sales_invoice_cancelled", row, user)
    svc.bao_sau_doi(row, actor_id=user.id)
    return row
