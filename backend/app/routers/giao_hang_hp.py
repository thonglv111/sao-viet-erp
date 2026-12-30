"""Giao hàng kiểu In Hà Phương — chỉ bản cài bật `giao_hang_hp` (docs/design-giao-hang-ha-phuong.md).

* Ô chọn của hộp "Cách giao" trên Phiếu giao hàng: người giao (bộ phận giao hàng), đơn vị vận chuyển
  (bảng riêng, thêm và bỏ ngay ở ô chọn). Cách giao và cước ghi theo PHIẾU (`routers/phieu_giao_hang`).
* Cách giao từng lần của một đơn (ngăn chi tiết) và lần gần nhất của nhiều đơn (cột danh sách).
* Cước chờ chi ở màn Phiếu chi + lập phiếu chi gom nhiều lần giao cùng đơn vị vận chuyển.

Tiền cước chỉ trả ra cho người có ô Xem của Phiếu chi — gác ở đây, giao diện chỉ ẩn cột.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import (
    get_accounting_service, get_authorization_service, get_order_service, require_any_permission,
    require_permission,
)
from ..models.order import Order
from ..models.role import SCOPE_OWN
from ..models.user import User
from ..phan_he import GIAO_HANG_HP, chan_khi_tat
from ..repositories.giao_hang_hp_repo import GiaoHangHpRepository
from ..schemas.accounting import PaymentVoucherOut
from ..schemas.giao_hang_hp import (
    CuocChoChiOut, CuocChoChiRow, DonViVcIn, DonViVcListOut, DonViVcOut, NguoiGiaoListOut, NguoiGiaoOut,
    PhieuChiCuocIn, PhuongThucGiaoListOut, PhuongThucGiaoOut, PhuongThucMoiNhatOut,
)
from ..services.giao_hang_hp import cuoc as cuoc_svc
from ..services.giao_hang_hp import don_vi_vc as dvvc_svc
from ..services.giao_hang_hp import phuong_thuc as pt_svc
from ..services.accounting_service import AccountingService
from ..services.order_service import OrderService
from ..services.rbac_service import AuthorizationService

router = APIRouter(prefix="/api/giao-hang-hp", tags=["giao-hang-hp"],
                   dependencies=[Depends(chan_khi_tat(GIAO_HANG_HP))])

Db = Annotated[Session, Depends(get_db)]
Authz = Annotated[AuthorizationService, Depends(get_authorization_service)]
OrderSvc = Annotated[OrderService, Depends(get_order_service)]
_DOC_CHON = require_any_permission(("don_hang_ban", "read"), ("xe_giao_hang", "read"), ("phieu_giao_hang", "read"))


def _xem_tien(authz: AuthorizationService, user: User) -> bool:
    """Tiền cước là tiền công ty chi ra — người có ô Xem của Phiếu chi mới thấy."""
    return authz.can(user, "phieu_chi", "read")


def _don(svc: OrderService, authz: AuthorizationService, user: User, order_id: int) -> Order:
    order = svc.repo.db.get(Order, int(order_id))
    if order is None or not svc.repo.can_access(
            order=order, scope=authz.scope_for(user, "don_hang_ban") or SCOPE_OWN, actor=user):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đơn hàng")
    return order


# ── Ô chọn ──────────────────────────────────────────────────────────────────────
@router.get("/nguoi-giao", response_model=NguoiGiaoListOut)
def nguoi_giao(db: Db, _: Annotated[User, Depends(_DOC_CHON)], size: int = Query(200, ge=1, le=500)):
    """Nhân viên bộ phận giao hàng (phòng/tổ bật cờ giao hàng), kèm xe họ phụ trách."""
    repo = GiaoHangHpRepository(db)
    ds = repo.nguoi_giao()[:size]
    xe = repo.xe_theo_nguoi(u.id for u, _ in ds)
    return NguoiGiaoListOut(items=[
        NguoiGiaoOut(id=u.id, ma=u.username, ten=u.name or u.username, bo_phan=bp, xe_id=xe.get(u.id))
        for u, bp in ds
    ])


@router.get("/don-vi-van-chuyen", response_model=DonViVcListOut)
def don_vi_van_chuyen(db: Db, _: Annotated[User, Depends(_DOC_CHON)], ca_da_bo: bool = Query(False)):
    """Danh sách đơn vị vận chuyển (bảng riêng, không dính nhà cung cấp) + hãng phổ biến gợi ý.
    `ca_da_bo` kèm cả đơn vị đã bỏ — bộ lọc Đơn hàng bán vẫn lọc được đơn cũ của họ."""
    ds = GiaoHangHpRepository(db).don_vi_van_chuyen(ca_da_bo=ca_da_bo)
    return DonViVcListOut(items=[DonViVcOut(id=d.id, ten=d.ten, active=d.active) for d in ds],
                          goi_y=dvvc_svc.goi_y_con_lai(db))


# Ai được xuất hàng (ô Xuất hàng của Đơn hàng bán, hoặc người bán đơn thương mại) thì được thêm, bỏ đơn vị
# vận chuyển ngay ở hộp Xuất hàng.
_XUAT = require_any_permission(("don_hang_ban", "request"), ("don_ban_thuong_mai", "create"),
                               ("don_ban_thuong_mai", "update"), ("phieu_giao_hang", "create"),
                               ("phieu_giao_hang", "update"))


@router.post("/don-vi-van-chuyen", response_model=DonViVcOut, status_code=status.HTTP_201_CREATED)
def them_don_vi_van_chuyen(body: DonViVcIn, db: Db,
                           user: Annotated[User, Depends(_XUAT)]):
    try:
        d = dvvc_svc.them(db, ten=body.ten, actor=user)
    except dvvc_svc.DonViVcLoi as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None
    return DonViVcOut(id=d.id, ten=d.ten, active=d.active)


@router.delete("/don-vi-van-chuyen/{dvvc_id}", status_code=status.HTTP_204_NO_CONTENT)
def bo_don_vi_van_chuyen(dvvc_id: int, db: Db,
                         user: Annotated[User, Depends(_XUAT)]):
    try:
        dvvc_svc.bo(db, dvvc_id=dvvc_id, actor=user)
    except dvvc_svc.DonViVcLoi as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None


# ── Đọc ở Đơn hàng bán ──────────────────────────────────────────────────────────
@router.get("/don/{order_id}", response_model=PhuongThucGiaoListOut)
def cua_don(
    order_id: int, db: Db, svc: OrderSvc, authz: Authz,
    user: Annotated[User, Depends(require_permission("don_hang_ban", "read"))],
) -> PhuongThucGiaoListOut:
    _don(svc, authz, user, order_id)
    rows = GiaoHangHpRepository(db).cua_don(order_id)
    return PhuongThucGiaoListOut(items=[
        PhuongThucGiaoOut(**d) for d in pt_svc.ra_dict(db, rows, xem_tien=_xem_tien(authz, user))])


@router.get("/moi-nhat", response_model=PhuongThucMoiNhatOut)
def moi_nhat(
    db: Db, svc: OrderSvc, authz: Authz,
    user: Annotated[User, Depends(require_permission("don_hang_ban", "read"))],
    order_ids: str = Query("", max_length=4000),
) -> PhuongThucMoiNhatOut:
    """Cột "Giao hàng" của danh sách: lần xuất gần nhất của từng đơn trong trang đang xem."""
    ids = [int(x) for x in order_ids.split(",") if x.strip().isdigit()][:200]
    scope = authz.scope_for(user, "don_hang_ban") or SCOPE_OWN
    duoc = [o.id for o in (db.get(Order, i) for i in ids)
            if o is not None and svc.repo.can_access(order=o, scope=scope, actor=user)]
    theo_don = GiaoHangHpRepository(db).moi_nhat_theo_don(duoc)
    rows = list(theo_don.values())
    ds = pt_svc.ra_dict(db, rows, xem_tien=_xem_tien(authz, user))
    return PhuongThucMoiNhatOut(items={str(d["order_id"]): PhuongThucGiaoOut(**d) for d in ds})


# ── Cước chờ chi ở Phiếu chi ────────────────────────────────────────────────────
@router.get("/cuoc-cho-chi", response_model=CuocChoChiOut)
def cuoc_cho_chi(db: Db, _: Annotated[User, Depends(require_permission("phieu_chi", "read"))]):
    return CuocChoChiOut(items=[CuocChoChiRow(**r) for r in cuoc_svc.hang_cho_chi(db)])


@router.post("/cuoc-cho-chi/phieu-chi", response_model=PaymentVoucherOut,
             status_code=status.HTTP_201_CREATED)
def lap_phieu_chi_cuoc(
    body: PhieuChiCuocIn, db: Db,
    svc: Annotated[AccountingService, Depends(get_accounting_service)],
    user: Annotated[User, Depends(require_permission("phieu_chi", "create"))],
) -> PaymentVoucherOut:
    from ..services.accounting_service import (
        AccountingConflict, AccountingNotFound, AccountingValidationError,
    )
    from .accounting import _map_error, _notify_accounting_changed

    data = body.model_dump()
    dong = data.pop("dong")
    try:
        row = cuoc_svc.tao_phieu_chi(svc, actor=user, dong=dong, shared=data)
    except (AccountingValidationError, AccountingConflict, AccountingNotFound) as exc:
        db.rollback()
        raise _map_error(exc) from None
    _notify_accounting_changed(row.get("code"), voucher_code=row.get("code"), actor_user_id=user.id)
    return PaymentVoucherOut(**row)
