"""Thuê gia công — router (spec docs/superpowers/specs/2026-11-13-module-gia-cong-ngoai-design.md).

Màn chỉ có một danh sách việc (spec 2026-12-24): đường `/viec…`. Quyền module `thue_gia_cong`: Xem
(`read`) · Thao tác (`create` đặt nhà, mang đi; `update` sửa giá, hẹn về, tách việc) · Huỷ (`cancel`) ·
Nhận hàng (`handover`). Trọn gói đặt/huỷ từ màn LỆNH nên gác
bằng quyền sửa lệnh (`san_xuat:update`) + phạm vi lệnh. Tiền gia công không gác `view_cost`
(ngoại lệ 27/09). Mọi SSE bắn SAU commit.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import CurrentUser, get_authorization_service, require_any_permission, require_permission
from ..doi_tuong_nhan import MAN_KHO, MAN_MUA_KE_TOAN, MAN_THEO_LENH
from ..models.user import User
from ..phan_he import THUE_GIA_CONG, chan_khi_tat
from ..realtime import hub, phat_ban_giao
from ..repositories.bai_ghep_repo import BaiGhepRepository
from ..repositories.san_xuat_repo import SanXuatRepository
from ..repositories.thue_gia_cong_repo import ThueGiaCongRepository
from ..schemas.thue_gia_cong import (
    ChoTraTienOut, DatNhaIn, DemOut, GoiYDonGiaOut, HuyLanIn, HuyTronGoiIn, KetQuaOut, MangDiIn, MangDiMoiOut,
    NhaGiaCongIn, NhaGiaCongOut, NhanVeIn, NhanVeMoiOut, SuaViecIn, TrangThaiViecOut, TronGoiIn, VersionIn,
    ViecChiTietOut, ViecListOut,
)
from ..services.quyen_kho import kho_duoc
from ..services.rbac_service import AuthorizationService
from ..services import tin_dich_danh
from ..services.thue_gia_cong import TgcXungDot, danh_sach_viec, thao_tac, tron_goi
from ..services.thue_gia_cong import don as don_svc
from ..services.thue_gia_cong import cho_tra_tien as ctt_svc
from ..services.thue_gia_cong import viec as viec_svc
from ..services.thue_gia_cong import nha_gia_cong as nha_svc
from ..services.thue_gia_cong.trang_thai_lenh import cua_bai_ghep as trang_thai_cua_bai_ghep
from ..services.thue_gia_cong.trang_thai_lenh import cua_lenh as trang_thai_cua_lenh
from .lsx import _guard_scope

router = APIRouter(prefix="/api/thue-gia-cong", tags=["thue-gia-cong"])
MODULE = "thue_gia_cong"
Authz = Annotated[AuthorizationService, Depends(get_authorization_service)]


def _chay(fn):
    """Lỗi nghiệp vụ → mã HTTP: quyền 403 · người khác vừa đổi 409 · ràng buộc 400."""
    try:
        return fn()
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except TgcXungDot as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


def phat_doi(lsx_ids=None, **them) -> None:
    """Màn Thuê gia công + mọi màn theo lệnh (trạng thái chỉ đọc của bước thuê ngoài) nạp lại."""
    ids = sorted({int(i) for i in (lsx_ids or []) if i})
    hub.gui({"type": "tgc_changed", "lsx_id": ids[0] if ids else None, "lsx_ids": ids, **them},
            quyen=MAN_THEO_LENH + MAN_KHO)


def _gac_lenh(db: Session, authz: AuthorizationService, user: User, lsx_id: int) -> None:
    lsx = SanXuatRepository(db).lsx(lsx_id)
    if lsx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lệnh sản xuất")
    _guard_scope(db, lsx, user, authz)


@router.get("/nha-gia-cong", response_model=list[NhaGiaCongOut])
def nha_gia_cong(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_permission(MODULE, "read"))],
    ca_da_bo: bool = Query(False),
) -> list[dict]:
    """Danh sách nhà gia công (bảng riêng, không dính Nhà cung cấp — 16/11/2026). `ca_da_bo` kèm cả nhà
    đã bỏ cho bộ lọc chứng từ cũ."""
    return [{"id": n.id, "ten": n.ten, "active": n.active}
            for n in ThueGiaCongRepository(db).nha_gia_cong_options(ca_da_bo=ca_da_bo)]


# Ai đặt được nhà gia công thì thêm, bỏ nhà ngay ở ô Nhà gia công của hộp Đặt nhà.
@router.post("/nha-gia-cong", response_model=NhaGiaCongOut, status_code=status.HTTP_201_CREATED)
def nha_gia_cong_them(
    body: NhaGiaCongIn,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
) -> dict:
    try:
        n = nha_svc.them(db, ten=body.ten, actor=user)
    except nha_svc.NhaGiaCongLoi as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None
    return {"id": n.id, "ten": n.ten, "active": n.active}


@router.delete("/nha-gia-cong/{nha_id}", status_code=status.HTTP_204_NO_CONTENT)
def nha_gia_cong_bo(
    nha_id: int,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
) -> Response:
    try:
        nha_svc.bo(db, nha_id=nha_id, actor=user)
    except nha_svc.NhaGiaCongLoi as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Danh sách việc và bốn thao tác ------------------------------------------------------------
def _phat(db: Session, kq: dict, actor_id: int) -> dict:
    """Phát cho màn Thuê gia công, màn theo lệnh, kho, và tổ được giao / nhận hàng."""
    for res in kq["ban_giao"]:
        phat_ban_giao(res)
        tin_dich_danh.ban_giao(db, res, actor_id=actor_id)
    phat_doi(kq["lsx_ids"], viec_ids=kq["viec_ids"])
    return kq


def phat_cho_tra_tien() -> None:
    """Danh sách Chờ trả tiền (kế toán, màn Thuê gia công) + badge nạp lại."""
    hub.gui({"type": "tgc_cho_tra_tien_changed"}, quyen=MAN_MUA_KE_TOAN + (MODULE,))


ViecIds = Annotated[list[int], Query(min_length=1, max_length=thao_tac.MAX_VIEC)]


@router.get("/viec", response_model=ViecListOut)
def viec_ds(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_permission(MODULE, "read"))],
    tinh_trang: str = Query(danh_sach_viec.SONG, pattern="^(song|dat|di|ngoai|tra|xong)$"),
    q: str | None = Query(None, max_length=200),
    tu_ngay: date | None = Query(None),
    den_ngay: date | None = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(25, ge=1, le=200),
) -> dict:
    return danh_sach_viec.danh_sach(db, tinh_trang=tinh_trang, q=q, tu_ngay=tu_ngay, den_ngay=den_ngay,
                                    page=page, size=size)


@router.post("/viec/dat-nha", response_model=KetQuaOut)
def viec_dat_nha(
    body: DatNhaIn,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
) -> dict:
    return _phat(db, _chay(lambda: thao_tac.dat_nha(
        db, user=user, nha_cung_cap_id=body.nha_cung_cap_id, ngay_hen_ve=body.ngay_hen_ve,
        viec=[x.model_dump() for x in body.viec])), user.id)


@router.get("/viec/mang-di/moi", response_model=MangDiMoiOut)
def viec_mang_di_moi(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
    authz: Authz,
    viec_id: ViecIds,
) -> dict:
    """Điền sẵn hộp Mang đi: hàng tổ trước giao sang, vật tư xưởng cấp còn thiếu, giấy trọn gói. Số
    tồn chỉ cộng các kho người gọi được Xem (`kho_duoc`) — kho khoá không lọt vào tổng."""
    kho_xem = kho_duoc(authz, user)
    return _chay(lambda: thao_tac.mang_di_moi(db, viec_id, kho_xem=kho_xem))


@router.post("/viec/mang-di", response_model=KetQuaOut)
def viec_mang_di(
    body: MangDiIn,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
) -> dict:
    return _phat(db, _chay(lambda: thao_tac.mang_di(db, user=user, viec=[x.model_dump() for x in body.viec])), user.id)


# Nhận về mở cho người có ô `handover` HOẶC người Xác nhận sản lượng ở tổ bước sau (tổ bế nhận hàng cán
# màng về) — nên hai đường này chỉ đòi đăng nhập, service gác từng việc.
@router.get("/viec/nhan-ve/moi", response_model=NhanVeMoiOut)
def viec_nhan_ve_moi(
    db: Annotated[Session, Depends(get_db)],
    user: CurrentUser,
    authz: Authz,
    viec_id: ViecIds,
) -> dict:
    kq = _chay(lambda: thao_tac.nhan_ve_moi(db, viec_id, user=user,
                                            co_quyen_module=authz.can(user, MODULE, "handover")))
    # Đơn giá gia công chỉ cho người xem được màn (ngoại lệ 27/09). Tổ bước sau nhận hàng không cần số này.
    if not authz.can(user, MODULE, "read"):
        for v in kq["viec"]:
            v["don_gia"] = None
    return kq


@router.post("/viec/nhan-ve", response_model=KetQuaOut)
def viec_nhan_ve(
    body: NhanVeIn,
    db: Annotated[Session, Depends(get_db)],
    user: CurrentUser,
    authz: Authz,
) -> dict:
    kq = _phat(db, _chay(lambda: thao_tac.nhan_ve(
        db, user=user, co_quyen_module=authz.can(user, MODULE, "handover"),
        viec=[x.model_dump() for x in body.viec])), user.id)
    phat_cho_tra_tien()
    return kq


@router.get("/viec/{viec_id}", response_model=ViecChiTietOut)
def viec_xem(
    viec_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> dict:
    if ThueGiaCongRepository(db).viec(viec_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Việc gia công không còn")
    return thao_tac.chi_tiet(db, viec_id)


@router.post("/viec/{viec_id}/sua", response_model=KetQuaOut)
def viec_sua(
    viec_id: int,
    body: SuaViecIn,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> dict:
    kq = _phat(db, _chay(lambda: thao_tac.sua(db, user=user, viec_id=viec_id, phien_ban=body.phien_ban,
                                          don_gia=body.don_gia, ngay_hen_ve=body.ngay_hen_ve)), user.id)
    phat_cho_tra_tien()
    return kq


@router.post("/viec/{viec_id}/huy-lan-cuoi", response_model=KetQuaOut)
def viec_huy_lan_cuoi(
    viec_id: int,
    body: HuyLanIn,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_permission(MODULE, "cancel"))],
) -> dict:
    kq = _phat(db, _chay(lambda: thao_tac.huy_lan_cuoi(db, user=user, viec_id=viec_id, phien_ban=body.phien_ban,
                                                   ly_do=body.ly_do)), user.id)
    if kq["loai"] in (thao_tac.LAN_NHAN, thao_tac.LAN_XONG):
        phat_cho_tra_tien()
    return kq


@router.post("/viec/{viec_id}/tach-theo-buoc", response_model=list[int])
def tach_theo_buoc(
    viec_id: int,
    body: VersionIn,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> list[int]:
    v = ThueGiaCongRepository(db).viec(viec_id)
    lsx_ids = [v.lsx_id] if v is not None and v.lsx_id else []
    moi = _chay(lambda: viec_svc.tach_theo_buoc(db, user=user, viec_id=viec_id,
                                                expected_version=body.version))
    ids = [x.id for x in moi]
    phat_doi(lsx_ids)
    return ids


@router.get("/lenh/{lsx_id}", response_model=list[TrangThaiViecOut])
def cua_lenh(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission("san_xuat", "read"))],
) -> list[dict]:
    """Trạng thái chỉ đọc từng việc thuê gia công của lệnh — người xem lệnh không cần quyền module."""
    _gac_lenh(db, authz, user, lsx_id)
    return trang_thai_cua_lenh(db, lsx_id)


@router.get("/bai-ghep/{bai_ghep_id}", response_model=list[TrangThaiViecOut])
def cua_bai_ghep(
    bai_ghep_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission("san_xuat", "read"))],
) -> list[dict]:
    """Trạng thái chỉ đọc việc thuê gia công của bước chung bài ghép. Cùng cửa với trang bài: phải thấy
    được mọi lệnh trong bài."""
    ids = BaiGhepRepository(db).lsx_ids_cua_bai(bai_ghep_id)
    if not ids:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy bài ghép")
    for i in ids:
        _gac_lenh(db, authz, user, i)
    return trang_thai_cua_bai_ghep(db, bai_ghep_id)


# Bản cài tắt Thuê gia công: không thuê trọn gói mới (module `thue_gia_cong` đã mất quyền ở mọi vai, riêng
# đường này gác theo quyền Sản xuất nên chặn tay).
@router.post("/lenh/{lsx_id}/tron-goi", response_model=TrangThaiViecOut,
             dependencies=[Depends(chan_khi_tat(THUE_GIA_CONG))])
def dat_tron_goi(
    lsx_id: int,
    body: TronGoiIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission("san_xuat", "update"))],
) -> dict:
    _gac_lenh(db, authz, user, lsx_id)
    v = _chay(lambda: tron_goi.dat(db, user=user, lsx_id=lsx_id, sl_can=body.sl_can,
                                   xuong_cap_giay=body.xuong_cap_giay))
    vid = v.id
    phat_doi([lsx_id])
    hub.gui({"type": "lsx_changed", "lsx_id": lsx_id}, quyen=MAN_THEO_LENH)
    return next(x for x in trang_thai_cua_lenh(db, lsx_id) if x["viec_id"] == vid)


@router.post("/viec/{viec_id}/huy-tron-goi", status_code=status.HTTP_204_NO_CONTENT)
def huy_tron_goi(
    viec_id: int,
    body: HuyTronGoiIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission("san_xuat", "update"))],
) -> Response:
    v = ThueGiaCongRepository(db).viec(viec_id)
    if v is None or v.lsx_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="Không tìm thấy việc gia công trọn gói")
    _gac_lenh(db, authz, user, v.lsx_id)
    lsx_id = _chay(lambda: tron_goi.huy(db, user=user, viec_id=viec_id,
                                        expected_version=body.version, ly_do=body.ly_do))
    phat_doi([lsx_id])
    hub.gui({"type": "lsx_changed", "lsx_id": lsx_id}, quyen=MAN_THEO_LENH)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/goi-y-don-gia", response_model=GoiYDonGiaOut)
def goi_y_don_gia(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_permission(MODULE, "read"))],
    nha_cung_cap_id: int = Query(...),
    ten_viec: str = Query(..., max_length=255),
) -> dict:
    return {"don_gia": don_svc.goi_y_don_gia(db, nha_cung_cap_id, ten_viec)}


# --- Chờ trả tiền ------------------------------------------------------------------------------
_DOC_CHO_TRA = require_any_permission(("phieu_chi", "read"), (MODULE, "read"))


@router.get("/cho-tra-tien", response_model=list[ChoTraTienOut])
def cho_tra_tien(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(_DOC_CHO_TRA)],
    nha_cung_cap_id: int | None = Query(None),
    q: str | None = Query(None, max_length=200),
) -> list[dict]:
    """Phiếu nhận chưa có phiếu chi còn hiệu lực (spec §4.6) — kế toán lập phiếu chi gộp theo nhà."""
    return ctt_svc.danh_sach(db, q=q, nha_cung_cap_id=nha_cung_cap_id)


@router.get("/cho-tra-tien/dem", response_model=DemOut)
def cho_tra_tien_dem(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(_DOC_CHO_TRA)],
) -> dict:
    return {"so": ctt_svc.dem(db)}
