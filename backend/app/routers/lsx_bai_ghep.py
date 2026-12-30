"""Bài ghép ngay trong Lệnh sản xuất (spec 2026-12-23). RBAC MODULE = "san_xuat".

Mọi đường, kể cả đường đọc, đi qua CÙNG cửa `_guard_scope` của lệnh và phải thấy được MỌI lệnh
liên quan; thiếu một lệnh thì 404 như lệnh.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_permission
from ..doi_tuong_nhan import MAN_KHVT, MAN_THEO_LENH, NGHE_LENH, hop
from ..models.lsx import TT_SAN_SANG, Lsx
from ..models.user import User
from ..realtime import hub
from ..repositories.audit_repo import AuditLogRepository
from ..repositories.bai_ghep_2_repo import BaiGhep2Repository
from ..repositories.document_sequence_repo import DocumentSequenceRepository
from ..schemas.bai_ghep import (
    BaiGhepActivityItem, BaiGhepActivityOut, BaiTrongLenhOut, BuocChungLuuIn, GhepBaiIn, LuuBaiIn, RutLenhOut, SoDoOut,
    TinhThuOut, TrangThaiIn, VatTuHieuLucOut,
)
from ..tai_len import doc_gioi_han
from ..schemas.lsx import LsxDinhKemListOut, LsxDinhKemOut
from ..services.actor_display import actor_labels
from ..services.bai_ghep_service import (
    BaiGhepConflict, BaiGhepNotFound, BaiGhepValidationError,
)
from ..services.can_doi_cache import xoa_cache_can_doi
from ..services.ghep_bai.ghep import BaiThieu, CanChonNguoi, GhepBaiService
from ..services.ke_hoach_vat_tu_service import KeHoachVatTuService
from ..services.lsx_dinh_kem import MAX_BYTES, BaiGhepDinhKemService, TepBiChan, TepQuaLon
from ..services.lsx_nhat_ky import co_mui_gio
from ..services.sequence_service import SequenceService
from ..services.thong_bao_man import bao
from .ke_hoach_vat_tu import get_service as get_material_service
from .lsx import Authz, _bao_giao_lenh, _guard_scope, _map as _map_lsx

router = APIRouter(prefix="/api/lsx/bai-ghep", tags=["lsx-bai-ghep"])
MODULE = "san_xuat"


def _svc(db: Session) -> GhepBaiService:
    return GhepBaiService(
        db, BaiGhep2Repository(db), AuditLogRepository(db),
        SequenceService(DocumentSequenceRepository(db)),
    )


def _map(exc: Exception) -> HTTPException:
    if isinstance(exc, CanChonNguoi):
        return HTTPException(status_code=409,
                             detail={"message": str(exc), "can_chon_nguoi": exc.nguoi})
    if isinstance(exc, BaiThieu):
        return HTTPException(status_code=409, detail={"message": str(exc), "thieu": exc.thieu})
    if isinstance(exc, BaiGhepNotFound):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, BaiGhepConflict):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, BaiGhepValidationError):
        return HTTPException(status_code=400, detail=str(exc))
    # Lỗi nổi từ engine của lệnh (khâu chuẩn bị giấy, chuỗi ngược…).
    return _map_lsx(exc)


def _guard(db: Session, svc: GhepBaiService, user: User, authz,
           *, lsx_ids=(), bai_ghep_id: int | None = None) -> list[int]:
    """Gác quyền mọi lệnh liên quan; trả đúng tập đã gác để service soát lại sau khi khoá."""
    try:
        ids = svc.lien_quan(list(lsx_ids), bai_ghep_id)
    except Exception as exc:
        raise _map(exc)
    co = {x.id: x for x in svc.repo.lsx_by_ids(ids).values()}
    for i in ids:
        if (lsx := co.get(i)) is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy lệnh sản xuất")
        _guard_scope(db, lsx, user, authz)
    return ids


def _bao(user: User) -> None:
    xoa_cache_can_doi()
    nguoi = user.name or user.username
    hub.gui({"type": "lsx_changed", "nguoi": nguoi}, quyen=NGHE_LENH)
    hub.gui({"type": "bai_ghep_changed", "nguoi": nguoi}, quyen=hop(MAN_THEO_LENH, MAN_KHVT))


def _ra(svc: GhepBaiService, bg) -> BaiTrongLenhOut:
    return BaiTrongLenhOut.model_validate(svc.detail_dict(bg))


@router.post("/ghep", response_model=BaiTrongLenhOut)
def ghep(
    payload: GhepBaiIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> BaiTrongLenhOut:
    svc = _svc(db)
    gac = _guard(db, svc, user, authz, lsx_ids=payload.lsx_ids, bai_ghep_id=payload.bai_ghep_id)
    try:
        bg, doi = svc.ghep(
            lsx_ids=payload.lsx_ids, bai_ghep_id=payload.bai_ghep_id,
            nguoi_phu_trach_id=payload.nguoi_phu_trach_id, actor=user,
            duoc_giao=authz.can(user, MODULE, "reassign"), da_gac=gac,
        )
    except Exception as exc:
        raise _map(exc)
    _bao(user)
    if doi and bg.nguoi_phu_trach_id:
        _bao_giao_lenh(db, ma=[db.get(Lsx, i).ma for i in doi],
                       nguoi_nhan_id=bg.nguoi_phu_trach_id, actor=user)
    return _ra(svc, bg)


# --- Tệp của bài (file bình) --------------------------------------------------
def _bai_trong_pham_vi(db: Session, bai_ghep_id: int, user: User, authz):
    svc = _svc(db)
    _guard(db, svc, user, authz, bai_ghep_id=bai_ghep_id)
    return svc._get(bai_ghep_id)


@router.get("/{bai_ghep_id}/dinh-kem", response_model=LsxDinhKemListOut)
def ds_dinh_kem(
    bai_ghep_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> LsxDinhKemListOut:
    bg = _bai_trong_pham_vi(db, bai_ghep_id, user, authz)
    return LsxDinhKemListOut(items=BaiGhepDinhKemService(db).danh_sach(bg))


@router.post("/{bai_ghep_id}/dinh-kem", response_model=LsxDinhKemOut, status_code=status.HTTP_201_CREATED)
def tai_dinh_kem(
    bai_ghep_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
    file: UploadFile = File(...),
) -> LsxDinhKemOut:
    bg = _bai_trong_pham_vi(db, bai_ghep_id, user, authz)
    data = doc_gioi_han(file, MAX_BYTES, cho_rong=True)
    try:
        out = BaiGhepDinhKemService(db).them(
            bg, actor=user, ten_goc=file.filename, data=data, content_type=file.content_type)
    except TepQuaLon as exc:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, str(exc)) from None
    except TepBiChan as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from None
    except Exception as exc:
        raise _map_lsx(exc)
    return LsxDinhKemOut.model_validate(out)


@router.delete("/{bai_ghep_id}/dinh-kem/{dinh_kem_id}", status_code=status.HTTP_204_NO_CONTENT)
def xoa_dinh_kem(
    bai_ghep_id: int,
    dinh_kem_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> Response:
    bg = _bai_trong_pham_vi(db, bai_ghep_id, user, authz)
    try:
        BaiGhepDinhKemService(db).xoa(bg, dinh_kem_id=dinh_kem_id, actor=user)
    except Exception as exc:
        raise _map_lsx(exc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{bai_ghep_id}", response_model=BaiTrongLenhOut)
def chi_tiet(
    bai_ghep_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> BaiTrongLenhOut:
    svc = _svc(db)
    _guard(db, svc, user, authz, bai_ghep_id=bai_ghep_id)
    return _ra(svc, svc._get(bai_ghep_id))


@router.put("/{bai_ghep_id}", response_model=BaiTrongLenhOut)
def luu(
    bai_ghep_id: int,
    payload: LuuBaiIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> BaiTrongLenhOut:
    svc = _svc(db)
    gac = _guard(db, svc, user, authz, bai_ghep_id=bai_ghep_id)
    try:
        bg = svc.luu(bai_ghep_id=bai_ghep_id, data=payload.model_dump(exclude_unset=True),
                     actor=user, da_gac=gac)
    except Exception as exc:
        raise _map(exc)
    _bao(user)
    return _ra(svc, bg)


@router.post("/{bai_ghep_id}/tinh-thu", response_model=TinhThuOut)
def tinh_thu(
    bai_ghep_id: int,
    payload: LuuBaiIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> TinhThuOut:
    """Số của bài theo các ô đang gõ, chưa lưu. Không ghi gì — cùng cửa quyền với đọc bài."""
    svc = _svc(db)
    _guard(db, svc, user, authz, bai_ghep_id=bai_ghep_id)
    try:
        return svc.tinh_thu(
            bai_ghep_id=bai_ghep_id, data=payload.model_dump(exclude_unset=True), actor=user,
            dong_goi=lambda bai, so_do: TinhThuOut(
                bai=BaiTrongLenhOut.model_validate(bai), so_do=SoDoOut.model_validate(so_do)))
    except Exception as exc:
        raise _map(exc)


@router.put("/{bai_ghep_id}/buoc/{step_key}", response_model=BaiTrongLenhOut)
def sua_buoc(
    bai_ghep_id: int,
    step_key: str,
    payload: BuocChungLuuIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> BaiTrongLenhOut:
    svc = _svc(db)
    gac = _guard(db, svc, user, authz, bai_ghep_id=bai_ghep_id)
    try:
        bg = svc.sua_buoc(bai_ghep_id=bai_ghep_id, step_key=step_key,
                          data=payload.model_dump(exclude_unset=True), actor=user,
                          da_gac=gac)
    except Exception as exc:
        raise _map(exc)
    _bao(user)
    return _ra(svc, bg)


@router.post("/{bai_ghep_id}/trang-thai", response_model=BaiTrongLenhOut)
def doi_trang_thai(
    bai_ghep_id: int,
    payload: TrangThaiIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> BaiTrongLenhOut:
    """Sẵn sàng / Mở lại để sửa: cả bài và mọi lệnh con một lượt (spec 6.6)."""
    svc = _svc(db)
    gac = _guard(db, svc, user, authz, bai_ghep_id=bai_ghep_id)
    truoc = svc._get(bai_ghep_id).trang_thai
    try:
        bg = svc.doi_trang_thai(bai_ghep_id=bai_ghep_id, trang_thai=payload.trang_thai, actor=user,
                                da_gac=gac)
    except Exception as exc:
        _bao(user)    # phần chung vừa đồng bộ có thể đã đổi dù chưa Sẵn sàng được
        raise _map(exc)
    _bao(user)
    out = _ra(svc, bg)
    if out.trang_thai == TT_SAN_SANG and truoc != TT_SAN_SANG:
        for tv in out.thanh_vien:
            bao(db, kenh="xep_lich", loai="lenh_cho_xep", actor_id=user.id,
                ma=db.get(Lsx, tv.lsx_id).ma)
    return out


@router.get("/{bai_ghep_id}/khuon-chon-duoc")
def khuon_chon_duoc(
    bai_ghep_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    loai: str | None = None,
    dang_chon: str | None = None,
) -> list[dict]:
    """Khuôn chọn được cho bước làm chung. `loai`, `dang_chon` cách nhau dấu phẩy."""
    svc = _svc(db)
    _guard(db, svc, user, authz, bai_ghep_id=bai_ghep_id)
    try:
        chon = [int(x) for x in (dang_chon or "").split(",") if x.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail="dang_chon chỉ nhận danh sách số, cách nhau dấu phẩy")
    return svc.khuon_chon_duoc(
        svc._get(bai_ghep_id), loai=[x for x in (loai or "").split(",") if x.strip()], dang_chon=chon)


@router.delete("/{bai_ghep_id}/lenh/{lsx_id}", response_model=RutLenhOut)
def rut(
    bai_ghep_id: int,
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> RutLenhOut:
    svc = _svc(db)
    gac = _guard(db, svc, user, authz, bai_ghep_id=bai_ghep_id)
    try:
        kq = svc.rut(bai_ghep_id=bai_ghep_id, lsx_id=lsx_id, actor=user, da_gac=gac)
    except Exception as exc:
        raise _map(exc)
    _bao(user)
    return RutLenhOut(**kq)


@router.get("/{bai_ghep_id}/so-do", response_model=SoDoOut)
def so_do(
    bai_ghep_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> SoDoOut:
    svc = _svc(db)
    _guard(db, svc, user, authz, bai_ghep_id=bai_ghep_id)
    try:
        return SoDoOut.model_validate(svc.so_do(svc._get(bai_ghep_id)))
    except Exception as exc:
        raise _map(exc)


@router.get("/{bai_ghep_id}/vat-tu-hieu-luc", response_model=VatTuHieuLucOut)
def vat_tu_hieu_luc(
    bai_ghep_id: int,
    vat_tu: Annotated[KeHoachVatTuService, Depends(get_material_service)],
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> VatTuHieuLucOut:
    _guard(db, _svc(db), user, authz, bai_ghep_id=bai_ghep_id)
    try:
        return VatTuHieuLucOut.model_validate(vat_tu.vat_tu_hieu_luc(bai_ghep_id))
    except Exception as exc:
        raise _map(exc)


@router.get("/{bai_ghep_id}/activity", response_model=BaiGhepActivityOut)
def activity(
    bai_ghep_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> BaiGhepActivityOut:
    _guard(db, _svc(db), user, authz, bai_ghep_id=bai_ghep_id)
    rows = AuditLogRepository(db).list_by_target(f"bai_ghep:{bai_ghep_id}")
    ten = actor_labels(db, {r.actor_user_id for r in rows})
    return BaiGhepActivityOut(items=[
        BaiGhepActivityItem(at=co_mui_gio(r.created_at), actor=ten.get(r.actor_user_id),
                            action=r.action, detail=r.detail)
        for r in rows
    ])
