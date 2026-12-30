"""Router Lệnh sản xuất (LSX) — bàn của bộ phận Kế hoạch sản xuất.

Prefix `/api/lsx`. RBAC MODULE = "san_xuat".

Luồng (spec 2026-12-23): đơn chuyển xuống sản xuất thì máy tự sinh một lệnh Nháp cho mỗi dòng, nằm ở
Hàng chờ tiếp nhận (`/danh-sach?tab=cho`) → người có ô Giao lệnh giao (`/giao`) → người phụ trách sửa
quy cách, công đoạn, ghép bài (`/bai-ghep`) → đánh dấu Sẵn sàng. Dòng đơn cũ chưa có lệnh:
`/chua-co-lenh` và `/tao-tu-dong-don`.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_authorization_service, require_permission
from ..models.lsx import TT_DA_XUONG_XUONG, Lsx
from ..models.order import Order
from ..models.user import User
from ..doi_tuong_nhan import BAN_TO, KCS, MAN_THEO_LENH, NGHE_LENH
from ..realtime import hub
from ..services.can_doi_cache import xoa_cache_can_doi
from ..repositories.audit_repo import AuditLogRepository
from ..repositories.catalog_base import SIZE_TRAN
from ..repositories.document_sequence_repo import DocumentSequenceRepository
from ..repositories.lsx_repo import LsxRepository, dk_lenh_trong_pham_vi
from ..repositories.org_scope import chu_cua
from ..schemas.loc_danh_sach import LuaChonLoc
from ..schemas.lsx import (
    BuocMacDinhOut,
    ChuaCoLenhListOut,
    GiaoLsxIn,
    LsxDanhSachOut,
    TaoTuDongDonIn,
    TaoTuDongDonOut,
    DoiVatLieuIn,
    VatLieuDauVaoOut,
    GiaoDonOut,
    LsxActivityItem,
    LsxActivityOut,
    LsxBoLocOut,
    LsxDinhKemListOut,
    LsxDinhKemOut,
    LsxListItem,
    LsxListOut,
    LsxOut,
    LsxQuyCachIn,
    LsxTongQuanItem,
    LsxTongQuanOut,
    LsxUpdateIn,
    NguoiLamLenhOut,
    KhuonMoiIn,
    KhuonMoiOut,
    PhuThuocOption,
    RoutingReplaceIn,
    TinhNguocOut,
    TinhNguocRow,
    TrangThaiIn,
    XemTruocRoutingIn,
    XemTruocRoutingOut,
)
from ..services import khuon_moi, lsx_nhat_ky, lsx_tong_quan
from ..services.lenh_sx import pham_vi
from ..services.lsx_dinh_kem import MAX_BYTES as DINH_KEM_MAX_BYTES
from ..tai_len import doc_gioi_han
from ..services.lsx_dinh_kem import LsxDinhKemService, TepBiChan, TepQuaLon, don_kho
from ..services.lsx_giao import LsxGiaoService
from ..services.lsx_service import (
    LsxConflict,
    LsxNotFound,
    LsxService,
    LsxValidationError,
)
from ..services.rbac_service import AuthorizationService
from ..services.thong_bao_man import bao
from ..services.xep_lich.service import TT_XEP_DUOC
from ..services.sequence_service import SequenceService

router = APIRouter(prefix="/api/lsx", tags=["lsx"])
MODULE = "san_xuat"
Authz = Annotated[AuthorizationService, Depends(get_authorization_service)]

# `lsx_changed` ở router này đi `NGHE_LENH` (không bàn tổ): mọi cửa ghi dưới đây — tạo, sửa, routing,
# đồng bộ danh mục, đổi trạng thái, xoá — đều chặn lệnh đã phát hành, bàn tổ chưa có gì để bày.
#
# Tệp đính kèm: ba nơi đọc (AppShell gác `san_xuat`, có Bàn tổ, hoặc Xem KCS) — tab Tệp của Kế hoạch
# SX, thẻ "Tệp của lệnh" trong drawer bàn tổ, và màn KCS (nút Tệp của lệnh + hộp Ghi lỗi, 09/10/2026).
# Không biết tổ nào đang giữ việc của lệnh ⇒ mọi người có Bàn tổ.
_NGHE_DINH_KEM = ("san_xuat", BAN_TO, KCS)


def _svc(db: Session) -> LsxService:
    return LsxService(
        db,
        LsxRepository(db),
        AuditLogRepository(db),
        SequenceService(DocumentSequenceRepository(db)),
    )


def _map(exc: Exception) -> HTTPException:
    if isinstance(exc, LsxNotFound):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, LsxConflict):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, LsxValidationError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    raise exc


def _owner_ids_for_scope(db: Session, user: User, authz: AuthorizationService) -> set[int] | None:
    """Tập user-id CHỦ ĐƠN theo scope `san_xuat` — chỉ còn dùng cho tab Hàng chờ tiếp nhận của người
    giao (đơn chưa có người phụ trách thì chỉ còn chủ đơn để khoanh). None = thấy TẤT CẢ."""
    return pham_vi.sale_ids_theo_pham_vi(db, user, authz, MODULE)


def _phu_trach_ids(db: Session, user: User, authz: AuthorizationService) -> set[int] | None:
    """Phạm vi của Lệnh sản xuất (08/11/2026) theo NGƯỜI PHỤ TRÁCH: Của tôi = lệnh
    và đơn mình phụ trách, Cả phòng = của người trong phòng mình (kể cả phòng con), Tất cả = không lọc.
    Trước đó (14/10/2026) tính theo chủ đơn. None = thấy tất cả."""
    return pham_vi.phu_trach_ids_theo_pham_vi(db, user, authz, MODULE)


def lenh_trong_pham_vi(db: Session, lsx, phu_trach_ids: set[int] | None) -> bool:
    """Bản Python của `dk_lenh_trong_pham_vi` cho một lệnh đã nạp."""
    if phu_trach_ids is None:
        return True
    return lsx.nguoi_phu_trach_id in phu_trach_ids


def la_nguoi_giao(user: User, authz: AuthorizationService) -> bool:
    """Ô "Giao lệnh" (`san_xuat:reassign`, 08/11/2026) — người hứng đơn ở Hàng chờ tiếp nhận rồi chia
    cho người phụ trách. Không có ô này thì không thấy tab Hàng chờ tiếp nhận."""
    return authz.can(user, MODULE, "reassign")


def _nguoi_giao_thay(db: Session, lsx, user: User, authz: AuthorizationService) -> bool:
    """Người có ô Giao lệnh mở được lệnh CHƯA PHÁT HÀNH của đơn trong phạm vi CHỦ ĐƠN — không thì họ
    không mở nổi lệnh Chưa giao ở Hàng chờ tiếp nhận (spec 2026-12-23 mục 8)."""
    if lsx.trang_thai in TT_DA_XUONG_XUONG or not la_nguoi_giao(user, authz):
        return False
    ids = _owner_ids_for_scope(db, user, authz)
    if ids is None:
        return True
    order = db.get(Order, lsx.order_id)
    return order is not None and chu_cua(db, order.customer_id, order.sale_user_id) in ids


def _guard_scope(db: Session, lsx, user: User, authz: AuthorizationService) -> None:
    if lenh_trong_pham_vi(db, lsx, _phu_trach_ids(db, user, authz)):
        return
    if _nguoi_giao_thay(db, lsx, user, authz):
        return
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lệnh sản xuất")


def _out(svc: LsxService, lsx) -> LsxOut:
    from ..services.thue_gia_cong.tron_goi import _DAT_DUOC, chan_tron_goi
    chan = chan_tron_goi(svc.db, lsx.id) if lsx.trang_thai in _DAT_DUOC else None
    return LsxOut.model_validate({
        **lsx.__dict__, **svc.detail_dict(lsx),
        "tron_goi_chan_ngan": chan[0] if chan else None, "tron_goi_chan": chan[1] if chan else None,
    })


# --- Danh sách / chi tiết -----------------------------------------------------
@router.get("", response_model=LsxListOut)
def list_items(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    order_id: int | None = Query(default=None),
    customer_id: int | None = Query(default=None),
    trang_thai: str | None = Query(default=None),
    q: str | None = Query(default=None),
    gia_cong: str | None = Query(default=None, pattern="^(chua_dat|da_dat|tron_goi)$"),
    # Dải kỳ (06/10/2026): khoảng ngày tính theo `moc` — ngày tạo lệnh / hạn SX / hạn giao khách.
    tu_ngay: date | None = Query(default=None),
    den_ngay: date | None = Query(default=None),
    moc: str = Query(default="tao", pattern="^(tao|han_sx|han_giao)$"),
    # Chip "Của tôi" (08/11/2026): chỉ lệnh mình phụ trách.
    cua_toi: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    # Trần 200 khớp `repositories/catalog_base.SIZE_TRAN` — chặn client gõ `?size=99999` để kéo
    # cả bảng về, đúng cái đã làm chết endpoint này ở 100.000 lệnh.
    size: int = Query(default=50, ge=1, le=SIZE_TRAN),
) -> LsxListOut:
    svc = _svc(db)
    loc = {
        "order_id": order_id, "customer_id": customer_id, "trang_thai": trang_thai, "q": q,
        "gia_cong": gia_cong,
        "tu_ngay": tu_ngay, "den_ngay": den_ngay, "moc": moc,
        "owner_ids": _phu_trach_ids(db, user, authz),
        "phu_trach_id": user.id if cua_toi else None,
    }
    rows, total = svc.list_rows(page=page, size=size, **loc)
    return LsxListOut(
        items=[LsxListItem.model_validate(r) for r in rows],
        total=total, page=page, size=size,
        # Cùng `loc` — số trên tab và số dòng trong bảng luôn nói cùng một chuyện. Bộ lọc
        # `trang_thai` bị bỏ ở tầng repo, không phải ở đây.
        facets=svc.dem_trang_thai(**loc),
    )


@router.get("/bo-loc", response_model=LsxBoLocOut)
def bo_loc(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    trang_thai: str | None = Query(default=None),
    q: str | None = Query(default=None),
    gia_cong: str | None = Query(default=None, pattern="^(chua_dat|da_dat|tron_goi)$"),
) -> LsxBoLocOut:
    """Đơn / khách để đổ vào hai ô lọc. Cùng scope với `list` — người chỉ thấy lệnh của mình thì
    ô chọn cũng chỉ chào đơn của mình."""
    return LsxBoLocOut.model_validate(_svc(db).nguon_bo_loc(
        trang_thai=trang_thai, q=q, gia_cong=gia_cong,
        owner_ids=_phu_trach_ids(db, user, authz),
    ))


@router.get("/khach-loc", response_model=list[LuaChonLoc])
def khach_loc(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> list[LuaChonLoc]:
    """Ô "Khách hàng" của thanh lọc bảng lệnh: khách đang có lệnh trong phạm vi, kèm số lệnh.
    ⚠️ Đường TĨNH — phải đứng trước `/{lsx_id}`."""
    owner_ids = _phu_trach_ids(db, user, authz)
    return [LuaChonLoc(id=i, ten=t, so=n) for i, t, n in _svc(db).khach_loc(owner_ids=owner_ids)]


@router.get("/don-loc", response_model=list[LuaChonLoc])
def don_loc(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> list[LuaChonLoc]:
    """Ô "Đơn hàng" của thanh lọc bảng lệnh: đơn đang có lệnh trong phạm vi, kèm số lệnh."""
    owner_ids = _phu_trach_ids(db, user, authz)
    return [LuaChonLoc(id=i, ten=t, so=n) for i, t, n in _svc(db).don_loc(owner_ids=owner_ids)]


# --- Hàng đèn tổng quan -------------------------------------------------------
@router.get("/tong-quan", response_model=LsxTongQuanOut)
def tong_quan(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    ids: str = Query(default="", description="lsx_id ngăn bởi dấu phẩy"),
) -> LsxTongQuanOut:
    """Ba đèn (Vật tư · Máy & giờ · Người) cho ĐÚNG các lệnh đang hiện trên bảng.

    ⚠️ PHẢI đứng TRƯỚC `/{lsx_id}`, không thì FastAPI nuốt `tong-quan` thành path param → 422.

    Gọi RỜI sau bảng lệnh, KHÔNG nhét vào `GET /api/lsx`: bên trong chạy engine cân đối vật tư +
    bộ dò vấn đề cho cả bàn. Đèn nhảy vào sau vài trăm ms thì chấp nhận được, bảng lệnh ngồi chờ
    engine thì không. Client cũng đừng gọi lại khi chỉ gõ ô tìm — `loadLenhs` chạy lại mỗi 250ms.
    """
    wanted = [int(s) for s in (ids or "").replace(" ", "").split(",") if s.isdigit()]
    if not wanted:
        return LsxTongQuanOut(items=[])
    if len(wanted) > SIZE_TRAN:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Tối đa {SIZE_TRAN} lệnh mỗi lượt")
    # Lọc về đúng lệnh CÓ THẬT và người này được thấy — cùng luật phạm vi với bảng lệnh. Không lọc
    # thì id rác cũng nhận được đèn đỏ "chưa giữ chỗ vật tư", tức là bịa trạng thái cho lệnh không
    # tồn tại và rò trạng thái của lệnh ngoài phạm vi.
    truy = select(Lsx.id).where(Lsx.id.in_(wanted))
    owner_ids = _phu_trach_ids(db, user, authz)
    if owner_ids is not None:
        truy = truy.where(dk_lenh_trong_pham_vi(owner_ids))
    thay = set(db.execute(truy).scalars())
    wanted = [i for i in wanted if i in thay]
    return LsxTongQuanOut(items=[LsxTongQuanItem.model_validate(r)
                                 for r in lsx_tong_quan.tong_quan(db, wanted)])


# --- Danh sách trộn bài + lệnh lẻ, giao lệnh (spec 2026-12-23 mục 5.3, 5.4) ------------------
def _chan_khong_giao_duoc(user: User, authz: AuthorizationService) -> None:
    if not la_nguoi_giao(user, authz):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Bạn không có quyền Giao lệnh ở Lệnh sản xuất")


def _pham_vi_tab(db: Session, user: User, authz: AuthorizationService, tab: str) -> set[int] | None:
    """`cho` = chủ đơn (chỉ người có ô Giao lệnh), `lenh` = người phụ trách."""
    if tab == "cho":
        _chan_khong_giao_duoc(user, authz)
        return _owner_ids_for_scope(db, user, authz)
    return _phu_trach_ids(db, user, authz)


@router.get("/danh-sach/{o}-loc", response_model=list[LuaChonLoc])
def nguon_loc_danh_sach(
    o: Literal["khach", "phu-trach", "don"],
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    tab: str = Query(default="lenh", pattern="^(cho|lenh)$"),
) -> list[LuaChonLoc]:
    """Ô lọc Khách hàng / Người phụ trách / Đơn hàng của danh sách trộn, kèm số dòng của tab."""
    cap = _svc(db).repo.nguon_loc_danh_sach(
        o="nguoi" if o == "phu-trach" else o, tab=tab, pham_vi=_pham_vi_tab(db, user, authz, tab))
    return [LuaChonLoc(id=i, ten=t, so=n) for i, t, n in cap]


@router.get("/danh-sach", response_model=LsxDanhSachOut)
def danh_sach(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    tab: str = Query(default="lenh", pattern="^(cho|lenh)$"),
    trang_thai: str | None = Query(default=None, pattern="^[a-z_,]*$"),
    q: str | None = Query(default=None, max_length=100),
    customer_id: int | None = Query(default=None),
    nguoi_phu_trach_id: int | None = Query(default=None),
    tu_ngay: date | None = Query(default=None),
    den_ngay: date | None = Query(default=None),
    moc: str = Query(default="tao", pattern="^(tao|han_giao|han_sx)$"),
    order_id: int | None = Query(default=None),
    gia_cong: str | None = Query(default=None, pattern="^(chua_dat|da_dat|tron_goi)$"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=SIZE_TRAN),
) -> LsxDanhSachOut:
    """Một trang "bài + lệnh lẻ". `tab=cho` = Hàng chờ tiếp nhận (người giao, phạm vi chủ đơn);
    `tab=lenh` = Lệnh sản xuất (lệnh đã giao, phạm vi người phụ trách)."""
    svc = _svc(db)
    pham_vi_ids = _pham_vi_tab(db, user, authz, tab)
    kq = LsxGiaoService(svc).danh_sach(
        tab=tab, pham_vi=pham_vi_ids, trang_thai=trang_thai, page=page, size=size,
        nguoi_xem_id=user.id, q=q, customer_id=customer_id, nguoi_phu_trach_id=nguoi_phu_trach_id,
        tu_ngay=tu_ngay, den_ngay=den_ngay, moc=moc, order_id=order_id, gia_cong=gia_cong)
    if tab == "cho":
        # Dòng đơn chưa có lệnh thì chưa có người phụ trách: đang lọc theo người ⇒ 0.
        kq["dem"]["chua_co_lenh"] = 0 if nguoi_phu_trach_id is not None else svc.repo.dem_chua_co_lenh(
            owner_ids=pham_vi_ids, q=q, customer_id=customer_id, tu_ngay=tu_ngay, den_ngay=den_ngay,
            moc=moc)
    return LsxDanhSachOut(**kq, page=page, size=size)


@router.get("/chua-co-lenh/khach-loc", response_model=list[LuaChonLoc])
def khach_loc_chua_co_lenh(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "reassign"))],
) -> list[LuaChonLoc]:
    cap = _svc(db).repo.khach_chua_co_lenh(owner_ids=_owner_ids_for_scope(db, user, authz))
    return [LuaChonLoc(id=i, ten=t, so=n) for i, t, n in cap]


@router.get("/chua-co-lenh", response_model=ChuaCoLenhListOut)
def chua_co_lenh(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "reassign"))],
    q: str | None = Query(default=None, max_length=100),
    customer_id: int | None = Query(default=None),
    tu_ngay: date | None = Query(default=None),
    den_ngay: date | None = Query(default=None),
    moc: str = Query(default="tao", pattern="^(tao|han_giao|han_sx)$"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=SIZE_TRAN),
) -> ChuaCoLenhListOut:
    """Dòng đơn đã xuống sản xuất mà chưa có lệnh (tự sinh hỏng, lệnh bị xoá)."""
    kq = LsxGiaoService(_svc(db)).chua_co_lenh(
        page=page, size=size, owner_ids=_owner_ids_for_scope(db, user, authz), q=q,
        customer_id=customer_id, tu_ngay=tu_ngay, den_ngay=den_ngay, moc=moc)
    return ChuaCoLenhListOut(**kq, page=page, size=size)


@router.post("/tao-tu-dong-don", response_model=TaoTuDongDonOut)
def tao_tu_dong_don(
    payload: TaoTuDongDonIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "reassign"))],
) -> TaoTuDongDonOut:
    """Tạo lệnh cho các dòng ở chip "Chưa có lệnh"."""
    if not authz.can(user, MODULE, "create"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Bạn không có quyền tạo lệnh sản xuất")
    svc = _svc(db)
    ids = set(payload.order_line_ids)
    cap = svc.repo.dong_don_trong_pham_vi(list(ids), owner_ids=_owner_ids_for_scope(db, user, authz))
    if len(cap) != len(ids):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Có dòng đã có lệnh hoặc ngoài phạm vi của bạn — tải lại danh sách")
    kq = svc.sinh_cho_dong(cap, actor=user)
    if kq["da_tao"]:
        xoa_cache_can_doi()
        hub.gui({"type": "lsx_changed"}, quyen=NGHE_LENH)
    return TaoTuDongDonOut(**kq)


def _bao_giao_lenh(db: Session, *, ma: list[str], nguoi_nhan_id: int, actor: User) -> None:
    """Toast + chuông cho người vừa được giao lệnh. Tự giao cho mình thì không báo. Gọi SAU commit."""
    if not ma or nguoi_nhan_id == actor.id:
        return
    hub.gui({"type": "lsx_giao", "codes": ma, "nguoi_giao": actor.name or actor.username},
            nguoi=[nguoi_nhan_id])
    bao(db, kenh=MODULE, loai="giao_lsx", actor_id=actor.id, nguoi_nhan=nguoi_nhan_id, ma=ma[0])


@router.get("/nguoi-nhan", response_model=list[NguoiLamLenhOut])
def nguoi_nhan_lenh(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_permission(MODULE, "reassign"))],
) -> list[NguoiLamLenhOut]:
    """Ô chọn người của nút Giao ."""
    return [NguoiLamLenhOut(**r) for r in _svc(db).nguoi_lam_lenh_chon_duoc(user)]


@router.post("/giao", response_model=GiaoDonOut)
def giao_lenh(
    payload: GiaoLsxIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "reassign"))],
) -> GiaoDonOut:
    """Giao (hoặc giao lại) lệnh lẻ và bài cho MỘT người."""
    try:
        kq = LsxGiaoService(_svc(db)).giao(
            lsx_ids=payload.lsx_ids, bai_ghep_ids=payload.bai_ghep_ids,
            nguoi_nhan_id=payload.nguoi_nhan_id, actor=user,
            owner_ids=_owner_ids_for_scope(db, user, authz),
            phu_trach_ids=_phu_trach_ids(db, user, authz))
    except Exception as exc:
        raise _map(exc)
    ma_moi = kq["da_giao"] + kq["giao_lai"]
    if ma_moi:
        hub.gui({"type": "lsx_changed"}, quyen=NGHE_LENH)
        _bao_giao_lenh(db, ma=ma_moi, nguoi_nhan_id=payload.nguoi_nhan_id, actor=user)
    return GiaoDonOut(**kq)


@router.get("/cham", response_model=dict[str, bool])
def cham_lenh(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> dict[str, bool]:
    """Chấm của hai tab: `cho` = còn đơn vị chưa giao (người giao), `lenh` = có lệnh giao mình chưa mở."""
    repo = _svc(db).repo
    cho = la_nguoi_giao(user, authz) and repo.co_cham_cho(
        pham_vi=_owner_ids_for_scope(db, user, authz))
    return {"cho": bool(cho), "lenh": repo.co_cham_lenh(user.id)}


@router.post("/{lsx_id}/da-mo", status_code=status.HTTP_204_NO_CONTENT)
def lenh_da_mo(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> Response:
    """Người phụ trách mở lệnh ⇒ tắt chấm (lệnh trong bài: cả bài)."""
    svc = _svc(db)
    lsx = db.get(Lsx, lsx_id)
    if lsx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lệnh sản xuất")
    _guard_scope(db, lsx, user, authz)
    if LsxGiaoService(svc).danh_dau_da_mo(lsx, user.id):
        hub.gui({"type": "lsx_changed"}, nguoi=[user.id])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{lsx_id}", response_model=LsxOut)
def get_item(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> LsxOut:
    svc = _svc(db)
    try:
        lsx = svc.get(lsx_id)
    except Exception as exc:
        raise _map(exc)
    _guard_scope(db, lsx, user, authz)
    return _out(svc, lsx)


@router.get("/{lsx_id}/phu-thuoc-options", response_model=list[PhuThuocOption])
def phu_thuoc_options(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> list[PhuThuocOption]:
    svc = _svc(db)
    try:
        _guard_scope(db, svc.get(lsx_id), user, authz)
        return [PhuThuocOption.model_validate(x) for x in svc.phu_thuoc_options(lsx_id)]
    except Exception as exc:
        raise _map(exc)


@router.get("/{lsx_id}/khuon-chon-duoc")
def khuon_chon_duoc(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    loai: str | None = None,
    dang_chon: str | None = None,
) -> list[dict]:
    """Khuôn chọn được cho một bước — đã lọc theo KHÁCH của lệnh + LOẠI của bước (xem service).

    `loai` và `dang_chon` nhận nhiều giá trị cách nhau dấu phẩy (bước có nhiều loại khuôn, nhiều
    khuôn đang chọn).

    Gác bằng quyền `lenh_san_xuat.read` chứ không phải quyền màn Khuôn: người cấu hình lệnh phải
    chọn được dao mà không cần cấp thêm quyền vào danh mục — đây là danh sách rút gọn của đúng
    một lệnh, không phải cửa vào toàn bộ kho.
    """
    svc = _svc(db)
    try:
        lsx = svc.get(lsx_id)
    except Exception as exc:
        raise _map(exc)
    _guard_scope(db, lsx, user, authz)
    loais = [x for x in (loai or "").split(",") if x.strip()]
    try:
        chon = [int(x) for x in (dang_chon or "").split(",") if x.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail="dang_chon chỉ nhận danh sách số, cách nhau dấu phẩy")
    return svc.khuon_chon_duoc(lsx, loai=loais, dang_chon=chon)


@router.post("/{lsx_id}/khuon-moi", status_code=201, response_model=KhuonMoiOut)
def them_khuon_moi(
    lsx_id: int,
    payload: KhuonMoiIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> KhuonMoiOut:
    """Nút "Khuôn mới" ở bước lệnh: tạo mã khuôn và gắn vào bước trong một giao dịch. Khuôn không đi
    qua Mua hàng (24/12/2026), kỹ thuật tự đặt rồi báo kế toán lập phiếu chi."""
    svc = _svc(db)
    try:
        lsx = svc.get(lsx_id)
    except Exception as exc:
        raise _map(exc)
    _guard_scope(db, lsx, user, authz)
    try:
        k = khuon_moi.them_vao_buoc(svc, lsx, **payload.model_dump(), actor=user)
    except Exception as exc:
        raise _map(exc)
    hub.gui({"type": "lsx_changed", "order_id": lsx.order_id}, quyen=NGHE_LENH)
    return KhuonMoiOut.model_validate(k)


# ⚠️ `GET /{lsx_id}/dau-viec-options` GỠ 18/09/2026 (mg `0320`): drawer bước thôi có ô
#    "Đầu việc thợ làm", nên không còn ai hỏi "đổi sang tổ này thì chọn được đầu việc nào".
#    Việc khoán chọn LÚC GHI MẺ ở bàn tổ — danh sách của tổ do module Thực hiện SX cấp.


@router.get("/{lsx_id}/xem-truoc-buoc")
def xem_truoc_buoc(
    lsx_id: int,
    step_key: str,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    may_id: int | None = None,
    loai_buoc: str | None = None,
    so_luot_chay: int | None = None,
    so_gio_ke_hoach: float | None = None,
    # Hai ô "Dòng chảy số lượng" đang gõ → thẳng vào chip `sl_vao`/`sl_ra` của cách đo giờ. Ô
    # TRỐNG là 0: client gửi 0, không gửi thì engine dùng số của lần lưu trước (hành vi cũ).
    so_luong_vao: float | None = None,
    so_luong_ra: float | None = None,
    # Chỉ cần cho bước CHƯA LƯU: cách đo giờ treo ở cặp (công đoạn × máy) nên không có
    # `cong_doan_id` thì chẳng tra được gì.
    cong_doan_id: int | None = None,
    don_vi_vao: str | None = None,
) -> dict:
    """Giờ chạy của bước theo bộ số ĐANG SỬA trên drawer — không ghi gì.

    Chỉ server mới quy đổi được SL vào sang đơn vị tốc độ của máy (cầu quy đổi + công thức riêng
    của cặp công đoạn × máy), nên đây là đường DUY NHẤT để ô thời gian nhảy ngay lúc sửa. Bước TỔ
    không quy đổi gì (giờ là số gõ tay) nhưng vẫn hỏi qua đây, để một màn chỉ có MỘT nguồn số.
    Tên cũ `xem-truoc-may` đổi 07/09/2026: cửa này nhận cả loại bước · số lượt · số giờ kế hoạch,
    giữ tên cũ là dạy người đọc sau tin rằng chỉ đổi máy mới phải hỏi lại — đúng cái nhầm đã sinh
    ra lỗi. Từ 20/09/2026 nhận thêm SỐ LƯỢNG VÀO / RA đang gõ (chip `sl_vao`/`sl_ra`) và, cho bước
    chưa lưu, `cong_doan_id` + `don_vi_vao`. `piece_rate_id` GỠ 18/09/2026 (mg `0320`) cùng ô đầu
    việc của bước.
    Trả `dict` trần, KHÔNG bọc response_model: thêm khoá vào diễn giải mà quên khai schema là bị
    nuốt im lặng, mà khối này chính là thứ drawer đọc từng khoá.
    """
    svc = _svc(db)
    try:
        _guard_scope(db, svc.get(lsx_id), user, authz)
        return svc.xem_truoc_buoc(
            lsx_id=lsx_id, step_key=step_key, may_id=may_id,
            loai_buoc=loai_buoc, so_luot_chay=so_luot_chay,
            so_gio_ke_hoach=so_gio_ke_hoach,
            so_luong_vao=so_luong_vao, so_luong_ra=so_luong_ra,
            cong_doan_id=cong_doan_id, don_vi_vao=don_vi_vao,
        )
    except Exception as exc:
        raise _map(exc)


@router.put("/{lsx_id}", response_model=LsxOut)
def update_item(
    lsx_id: int,
    payload: LsxUpdateIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> LsxOut:
    svc = _svc(db)
    try:
        _guard_scope(db, svc.get(lsx_id), user, authz)
        lsx = svc.update(lsx_id=lsx_id, payload=payload, actor=user)
    except Exception as exc:
        raise _map(exc)
    xoa_cache_can_doi()
    hub.gui({"type": "lsx_changed", "order_id": lsx.order_id}, quyen=NGHE_LENH)
    return _out(svc, lsx)


@router.post("/{lsx_id}/xem-truoc-quy-cach")
def xem_truoc_quy_cach(
    lsx_id: int,
    payload: LsxQuyCachIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> dict:
    """Sửa thông số này thì các số máy tự tính ra bao nhiêu? — KHÔNG ghi DB.

    Có endpoint này để màn lệnh khỏi phải chép công thức engine sang JavaScript: hai bản công
    thức là chỗ đẻ ra cảnh màn hiện một số còn DB lưu số khác. Cùng khuôn với khối "SỐ TỜ TỰ TÍNH
    · ENGINE THẬT" bên phiếu tính giá.
    """
    svc = _svc(db)
    try:
        _guard_scope(db, svc.get(lsx_id), user, authz)
        return svc.xem_truoc_quy_cach(
            lsx_id=lsx_id, patch=payload.model_dump(exclude_unset=True))
    except Exception as exc:
        raise _map(exc)


@router.post("/{lsx_id}/xem-truoc-routing", response_model=XemTruocRoutingOut)
def xem_truoc_routing(
    lsx_id: int,
    payload: XemTruocRoutingIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> XemTruocRoutingOut:
    """Đổi/chèn công đoạn thì số VÀO–RA + đơn vị cả chuỗi ra bao nhiêu? — KHÔNG ghi DB.

    Cùng lý do với `xem-truoc-quy-cach`: để drawer khỏi chép công thức chuỗi ngược sang
    JavaScript. Số nhảy ngay lúc đổi công đoạn (giống lúc đổi máy gọi thời lượng), khỏi bấm Lưu.
    """
    svc = _svc(db)
    try:
        _guard_scope(db, svc.get(lsx_id), user, authz)
        return XemTruocRoutingOut(cong_doans=svc.xem_truoc_routing(
            lsx_id=lsx_id, rows_in=payload.cong_doans, actor=user))
    except Exception as exc:
        raise _map(exc)


@router.put("/{lsx_id}/routing", response_model=LsxOut)
def replace_routing(
    lsx_id: int,
    payload: RoutingReplaceIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> LsxOut:
    """REPLACE-ALL routing của LỆNH — không đụng phiếu tính giá, không ảnh hưởng lệnh khác."""
    svc = _svc(db)
    try:
        _guard_scope(db, svc.get(lsx_id), user, authz)
        lsx = svc.replace_routing(
            lsx_id=lsx_id, rows_in=payload.cong_doans, actor=user, ly_do=payload.ly_do
        )
    except Exception as exc:
        raise _map(exc)
    xoa_cache_can_doi()
    hub.gui({"type": "lsx_changed", "order_id": lsx.order_id}, quyen=NGHE_LENH)
    # ⚠️ Lưu ý "bước bị gỡ đầu việc mồ côi" GỠ 18/09/2026 (mg `0320`) — bước thôi ghim đầu việc.
    return _out(svc, lsx)


@router.post("/{lsx_id}/dong-bo-danh-muc", response_model=LsxOut)
def dong_bo_danh_muc(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> LsxOut:
    """Lấy số MỚI của danh mục Công đoạn cho mọi bước của lệnh (nút "Cập nhật theo danh mục").

    Cửa riêng chứ không nhét vào `PUT /routing`: lưu routing là REPLACE-ALL theo đúng thứ client
    đang cầm, mà băng "Danh mục đã đổi" phải bấm được ngay cả khi màn chưa mở bảng công đoạn.
    Chặn đúng ba cửa của lưu routing (đã lập kế hoạch · đơn hủy · đang giữ chỗ) — xem
    `LsxService._ly_do_khong_cap_nhat`. Quyền tái dùng `update`, ai bấm ghi vào AuditLog.
    """
    svc = _svc(db)
    try:
        _guard_scope(db, svc.get(lsx_id), user, authz)
        lsx = svc.dong_bo_danh_muc(lsx_id=lsx_id, actor=user)
    except Exception as exc:
        raise _map(exc)
    xoa_cache_can_doi()
    hub.gui({"type": "lsx_changed", "order_id": lsx.order_id}, quyen=NGHE_LENH)
    return _out(svc, lsx)


@router.get("/{lsx_id}/vat-lieu-dau-vao", response_model=VatLieuDauVaoOut)
def xem_vat_lieu_dau_vao(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> VatLieuDauVaoOut:
    """Khối Vật liệu đầu vào: khổ cần, khổ đang lấy và tối đa 8 phương án khổ trong kho (chấm điểm
    100 = đủ tồn 50 + ít bước chuẩn bị 30 + ít thừa giấy 20) của giấy in và sóng. Không có tiền."""
    svc = _svc(db)
    try:
        lsx = svc.get(lsx_id)
        _guard_scope(db, lsx, user, authz)
        return VatLieuDauVaoOut(**svc.phuong_an_vat_lieu(lsx))
    except Exception as exc:
        raise _map(exc)


@router.put("/{lsx_id}/vat-lieu-dau-vao", response_model=LsxOut)
def doi_vat_lieu_dau_vao(
    lsx_id: int,
    payload: DoiVatLieuIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> LsxOut:
    """Đổi khổ lấy ở kho của giấy in / sóng (hoặc lề sóng, hoặc về phương án tốt nhất): dựng lại bước
    chuẩn bị của vật liệu đó. Chặn như sửa routing. Nhu cầu vật tư đổi ⇒ xoá cache cân đối."""
    svc = _svc(db)
    try:
        _guard_scope(db, svc.get(lsx_id), user, authz)
        lsx = svc.doi_vat_lieu(lsx_id=lsx_id, vat_lieu=payload.vat_lieu, rong=payload.rong, dai=payload.dai,
                               tru_le_mm=payload.tru_le_mm, ve_tot_nhat=payload.ve_tot_nhat, actor=user)
    except Exception as exc:
        raise _map(exc)
    xoa_cache_can_doi()
    hub.gui({"type": "lsx_changed", "order_id": lsx.order_id}, quyen=NGHE_LENH)
    return _out(svc, lsx)


@router.post("/{lsx_id}/cap-nhat-tieu-chi-kcs", response_model=LsxOut)
def cap_nhat_tieu_chi_kcs(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> LsxOut:
    """Nút "Cập nhật tiêu chí" của băng "Tiêu chí KCS đã đổi": thẻ việc của lệnh đã phát hành lấy bộ
    tiêu chí mới của danh mục. Cùng quyền với "Cập nhật theo danh mục"; ghi AuditLog. Báo màn KCS
    ngay (sơ đồ nhóm + form kiểm đọc tiêu chí từ thẻ việc)."""
    from ..services.san_xuat.release_update import cap_nhat_tieu_chi_kcs as _cap_nhat

    svc = _svc(db)
    try:
        lsx = svc.get(lsx_id)
        _guard_scope(db, lsx, user, authz)
        _cap_nhat(db, lsx_id=lsx_id, actor=user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except Exception as exc:
        raise _map(exc)
    db.refresh(lsx)
    hub.gui({"type": "lsx_changed", "order_id": lsx.order_id}, quyen=NGHE_LENH)
    hub.gui({"type": "san_xuat_kcs_changed", "lsx_id": lsx_id}, quyen=MAN_THEO_LENH)
    return _out(svc, lsx)


@router.get("/{lsx_id}/tinh-nguoc", response_model=TinhNguocOut)
def tinh_nguoc(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> TinhNguocOut:
    """Gợi ý SL vào/ra cho CẢ chuỗi, chạy ngược từ SL thành phẩm (BC: scrap cộng dồn từ bước cuối).

    CHỈ ĐỌC — không ghi gì. Máy đề xuất, người kế hoạch xem diff rồi mới bấm áp dụng + Lưu.
    """
    svc = _svc(db)
    try:
        lsx = svc.get(lsx_id)
    except Exception as exc:
        raise _map(exc)
    _guard_scope(db, lsx, user, authz)
    return TinhNguocOut(
        rows=[TinhNguocRow.model_validate(r) for r in svc.tinh_nguoc_routing(lsx)],
        so_to_ke_hoach=lsx.so_to_ke_hoach,
    )


@router.get("/{lsx_id}/buoc/{buoc_id}/goi-y-vat-tu")
def goi_y_vat_tu_buoc(
    lsx_id: int,
    buoc_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> list[dict]:
    """Lượng tính sẵn cho MỌI món theo một bước — ngăn bước hỏi khi mở (10/11/2026). Tách khỏi
    `GET /{lsx_id}` vì tính cho cả chuỗi × cả danh mục làm mở / lưu lệnh chậm hơn 1 giây. CHỈ ĐỌC."""
    svc = _svc(db)
    try:
        _guard_scope(db, svc.get(lsx_id), user, authz)
        return svc.goi_y_vat_tu_buoc(lsx_id, buoc_id)
    except Exception as exc:
        raise _map(exc)


@router.get("/{lsx_id}/mac-dinh-buoc/{cong_doan_id}", response_model=BuocMacDinhOut)
def mac_dinh_buoc(
    lsx_id: int,
    cong_doan_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> BuocMacDinhOut:
    """Bộ mặc định khi kế hoạch ĐỔI một bước sang công đoạn khác (loại bước · tổ · máy · đơn vị ·
    chuẩn bị · năng suất).

    Luật suy loại bước / đơn vị nằm ở service — client CHỈ áp kết quả, không tự tính lại, để hai
    nơi không trôi khỏi nhau. CHỈ ĐỌC, chưa ghi gì; người dùng vẫn phải bấm "Lưu công đoạn".
    """
    svc = _svc(db)
    try:
        _guard_scope(db, svc.get(lsx_id), user, authz)
        return BuocMacDinhOut.model_validate(
            svc.mac_dinh_buoc(lsx_id=lsx_id, cong_doan_id=cong_doan_id)
        )
    except Exception as exc:
        raise _map(exc)


@router.post("/{lsx_id}/trang-thai", response_model=LsxOut)
def set_trang_thai(
    lsx_id: int,
    payload: TrangThaiIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> LsxOut:
    svc = _svc(db)
    try:
        truoc = svc.get(lsx_id)
        _guard_scope(db, truoc, user, authz)
        tt_cu = truoc.trang_thai
        lsx = svc.set_trang_thai(lsx_id=lsx_id, trang_thai=payload.trang_thai, actor=user)
    except Exception as exc:
        raise _map(exc)
    xoa_cache_can_doi()
    hub.gui({"type": "lsx_changed", "order_id": lsx.order_id}, quyen=NGHE_LENH)
    # Dựng kết quả TRƯỚC khi báo: `bao` commit ⇒ `lsx` hết hạn, `lsx.__dict__` rỗng ⇒ 500.
    out = _out(svc, lsx)
    if out.trang_thai in TT_XEP_DUOC and tt_cu not in TT_XEP_DUOC:
        bao(db, kenh="xep_lich", loai="lenh_cho_xep", actor_id=user.id, ma=out.ma)
    return out


@router.delete("/{lsx_id}")
def delete_item(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "delete"))],
) -> dict:
    """Xoá lệnh chưa phát hành → dòng đơn quay lại hàng chờ (thay cho 'hủy lệnh' ở lát này)."""
    svc = _svc(db)
    try:
        _guard_scope(db, svc.get(lsx_id), user, authz)
        # Chụp danh sách tệp TRƯỚC khi xoá: CASCADE mất dòng là mất luôn đường tới object trong kho.
        tep = LsxDinhKemService(db).urls_cua_lenh(lsx_id)
        order_id = svc.xoa(lsx_id=lsx_id, actor=user)
    except Exception as exc:
        raise _map(exc)
    don_kho(tep)
    xoa_cache_can_doi()
    hub.gui({"type": "lsx_changed", "order_id": order_id}, quyen=NGHE_LENH)
    return {"ok": True}


@router.get("/{lsx_id}/activity", response_model=LsxActivityOut)
def activity(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> LsxActivityOut:
    """Nhật ký của 1 lệnh — gom mọi đối tượng gắn với lệnh (`services/lsx_nhat_ky.py`), mới→cũ."""
    svc = _svc(db)
    try:
        _guard_scope(db, svc.get(lsx_id), user, authz)
    except Exception as exc:
        raise _map(exc)
    return LsxActivityOut(items=[LsxActivityItem(**x) for x in lsx_nhat_ky.nhat_ky(db, lsx_id)])


# --- Tệp đính kèm -------------------------------------------------------------
# Luật nằm ở `services/lsx_dinh_kem.py`. Sự kiện SSE RIÊNG (`lsx_dinh_kem_changed`), không dùng
# `lsx_changed`: thêm tệp không đổi dữ liệu lệnh, bắn `lsx_changed` là làm sáng nút "Làm mới" và
# kéo hàng chờ của cả khối Sản xuất nạp lại vô cớ.

def _lenh_trong_pham_vi(db: Session, lsx_id: int, user: User, authz: AuthorizationService) -> Lsx:
    try:
        lsx = _svc(db).get(lsx_id)
        _guard_scope(db, lsx, user, authz)
    except Exception as exc:
        raise _map(exc)
    return lsx


@router.get("/{lsx_id}/dinh-kem", response_model=LsxDinhKemListOut)
def list_dinh_kem(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> LsxDinhKemListOut:
    lsx = _lenh_trong_pham_vi(db, lsx_id, user, authz)
    return LsxDinhKemListOut(items=LsxDinhKemService(db).danh_sach(lsx))


@router.post("/{lsx_id}/dinh-kem", response_model=LsxDinhKemOut, status_code=status.HTTP_201_CREATED)
def upload_dinh_kem(
    lsx_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
    file: UploadFile = File(...),
) -> LsxDinhKemOut:
    """MỘT tệp mỗi request — FE gửi nhiều tệp song song, tệp nào lỗi chỉ tệp đó lỗi."""
    lsx = _lenh_trong_pham_vi(db, lsx_id, user, authz)
    # Đọc theo khối, vượt trần là dừng (413) — không nạp nguyên một tệp khổng lồ vào RAM. Tệp rỗng
    # để service báo bằng câu của nó.
    data = doc_gioi_han(file, DINH_KEM_MAX_BYTES, cho_rong=True)
    try:
        out = LsxDinhKemService(db).them(
            lsx, actor=user, ten_goc=file.filename, data=data, content_type=file.content_type,
        )
    except TepQuaLon as exc:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, str(exc)) from None
    except TepBiChan as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from None
    except Exception as exc:
        raise _map(exc)
    hub.gui({"type": "lsx_dinh_kem_changed", "lsx_id": lsx_id}, quyen=_NGHE_DINH_KEM)
    return LsxDinhKemOut.model_validate(out)


@router.delete("/{lsx_id}/dinh-kem/{dinh_kem_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dinh_kem(
    lsx_id: int,
    dinh_kem_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> Response:
    lsx = _lenh_trong_pham_vi(db, lsx_id, user, authz)
    try:
        LsxDinhKemService(db).xoa(lsx, dinh_kem_id=dinh_kem_id, actor=user)
    except Exception as exc:
        raise _map(exc)
    hub.gui({"type": "lsx_dinh_kem_changed", "lsx_id": lsx_id}, quyen=_NGHE_DINH_KEM)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
