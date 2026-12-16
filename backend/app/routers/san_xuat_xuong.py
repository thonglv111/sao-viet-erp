"""Sản xuất tại xưởng (In Hà Phương) — router ĐỌC theo lệnh. Prefix `/api/san-xuat-xuong`.

Chỉ đọc. Mọi thao tác ghi đi các endpoint `/api/san-xuat/...` sẵn có, gác bằng 4 ô của module
`san_xuat_xuong` (`services/san_xuat/quyen_xuong.py`). Cờ `san_xuat_tai_xuong` tắt ⇒ 404 cả router.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_permission
from ..models.user import User
from ..phan_he import SAN_XUAT_TAI_XUONG, chan_khi_tat
from ..schemas.san_xuat_xuong import LanCanOut, LenhXuongChiTietOut, LenhXuongListOut
from ..services.san_xuat import xuong

router = APIRouter(
    prefix="/api/san-xuat-xuong", tags=["san-xuat-xuong"],
    dependencies=[Depends(chan_khi_tat(SAN_XUAT_TAI_XUONG))],
)
Doc = Annotated[User, Depends(require_permission("san_xuat_xuong", "read"))]


def _loc(
    q: Annotated[str | None, Query(max_length=200)] = None,
    trang_thai: Annotated[list[str] | None, Query()] = None,
    co_viec_can_ghi: bool = False,
    cho_vat_tu: bool = False,
    loi_kcs_cho_xem: bool = False,
    khach_hang_id: int | None = None,
    buoc: Annotated[str | None, Query(max_length=200)] = None,
    tu_ngay: date | None = None,
    den_ngay: date | None = None,
    moc: Annotated[str, Query(pattern="^(tao|han_sx|han_giao)$")] = "tao",
    sap_xep: Annotated[str, Query(pattern="^(gap|han_giao|ma)$")] = "gap",
) -> xuong.Loc:
    return xuong.Loc(
        q=q, trang_thai=[t for t in (trang_thai or []) if t in xuong.TRANG_THAI],
        co_viec_can_ghi=co_viec_can_ghi, cho_vat_tu=cho_vat_tu, loi_kcs_cho_xem=loi_kcs_cho_xem,
        khach_hang_id=khach_hang_id, buoc=(buoc or "").strip() or None,
        tu_ngay=tu_ngay, den_ngay=den_ngay, moc=moc, sap_xep=sap_xep,
    )


Loc = Annotated[xuong.Loc, Depends(_loc)]


def _chay(fn):
    try:
        return fn()
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/lenh", response_model=LenhXuongListOut)
def danh_sach(
    db: Annotated[Session, Depends(get_db)], user: Doc, loc: Loc,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=xuong.PAGE_SIZE_TOI_DA)] = xuong.PAGE_SIZE_MAC_DINH,
):
    return _chay(lambda: xuong.danh_sach(db, user, loc, page=page, page_size=size))


# Đường `/lenh/{id}/lan-can` khai TRƯỚC `/lenh/{id}` cho gọn đọc; hai đường không đè nhau.
@router.get("/lenh/{lsx_id}/lan-can", response_model=LanCanOut)
def lan_can(db: Annotated[Session, Depends(get_db)], user: Doc, loc: Loc, lsx_id: int):
    return _chay(lambda: xuong.lan_can(db, user, loc, lsx_id))


@router.get("/lenh/{lsx_id}", response_model=LenhXuongChiTietOut)
def chi_tiet(db: Annotated[Session, Depends(get_db)], user: Doc, lsx_id: int):
    return _chay(lambda: xuong.chi_tiet(db, user, lsx_id))
