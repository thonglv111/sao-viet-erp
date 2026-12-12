"""Router Lệnh sản xuất (LSX) — bàn của bộ phận Kế hoạch sản xuất.

Prefix `/api/lsx`. RBAC MODULE = "san_xuat".

Luồng: Sale bấm "Chuyển xuống sản xuất" (đơn hàng) → đơn rơi vào `/hang-cho` → Kế hoạch mở
`/preview/{order_id}` xem danh sách lệnh DỰ KIẾN (dẫn xuất tại chỗ, chưa ghi DB) → tick dòng →
`POST /tao/{order_id}` sinh lệnh Nháp/Chờ bổ sung → sửa routing/số lượng → đánh dấu Sẵn sàng.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_authorization_service, get_purchase_service, require_permission
from ..models.lsx import Lsx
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
    DoiVatLieuIn,
    VatLieuDauVaoOut,
    GiaoDonIn,
    GiaoDonOut,
    HangChoOut,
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
    PreviewOut,
    YeuCauMuaKhuonIn,
    YeuCauMuaKhuonOut,
    PhuThuocOption,
    RoutingReplaceIn,
    TaoLsxIn,
    TinhNguocOut,
    TinhNguocRow,
    TrangThaiIn,
    XemTruocRoutingIn,
    XemTruocRoutingOut,
)
from ..services import khuon_mua, lsx_nhat_ky, lsx_tong_quan
from ..services.purchase_service import PurchaseError, PurchaseForbidden, PurchaseService
from ..services.lenh_sx import pham_vi
from ..services.lsx_dinh_kem import MAX_BYTES as DINH_KEM_MAX_BYTES
from ..tai_len import doc_gioi_han
from ..services.lsx_dinh_kem import LsxDinhKemService, TepBiChan, TepQuaLon, don_kho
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
    """Phạm vi của Lệnh sản xuất và tab Tạo lệnh (08/11/2026) theo NGƯỜI PHỤ TRÁCH: Của tôi = lệnh
    và đơn mình phụ trách, Cả phòng = của người trong phòng mình (kể cả phòng con), Tất cả = không lọc.
    Trước đó (14/10/2026) tính theo chủ đơn. None = thấy tất cả."""
    return pham_vi.phu_trach_ids_theo_pham_vi(db, user, authz, MODULE)


def lenh_trong_pham_vi(db: Session, lsx, phu_trach_ids: set[int] | None) -> bool:
    """Bản Python của `dk_lenh_trong_pham_vi` cho một lệnh đã nạp."""
    if phu_trach_ids is None:
        return True
    return (lsx.nguoi_phu_trach_id or lsx.created_by) in phu_trach_ids


def la_nguoi_giao(user: User, authz: AuthorizationService) -> bool:
    """Ô "Giao đơn" (`san_xuat:reassign`, 08/11/2026) — người hứng đơn ở Hàng chờ tiếp nhận rồi chia
    cho người phụ trách. Không có ô này thì không thấy tab Hàng chờ tiếp nhận."""
    return authz.can(user, MODULE, "reassign")


def _guard_don_tao(db: Session, order_id: int, user: User, authz: AuthorizationService) -> None:
    """Cửa của `/preview` và `/tao` (08/11/2026): đơn phải ĐÃ GIAO cho người phụ trách, và người đó
    nằm trong phạm vi của người xem. Gõ id thẳng hay mở link cũ cũng không vượt được."""
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đơn hàng")
    if order.nguoi_lam_lenh_id is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Đơn này chưa giao cho ai phụ trách")
    ids = _phu_trach_ids(db, user, authz)
    if ids is not None and order.nguoi_lam_lenh_id not in ids:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Đơn này không thuộc phạm vi phụ trách của bạn")


def _guard_don_xem(db: Session, order_id: int, user: User, authz: AuthorizationService) -> None:
    """Cửa của `/preview` (10/11/2026): người có ô Giao đơn mở đơn ở Hàng chờ tiếp nhận để XEM sản phẩm
    và lệnh dự kiến, kể cả đơn chưa giao — trong đúng phạm vi tab đó (chủ đơn). Tạo lệnh vẫn qua
    `_guard_don_tao`: chưa giao cho ai thì không tạo được."""
    if la_nguoi_giao(user, authz):
        order = db.get(Order, order_id)
        if order is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đơn hàng")
        ids = _owner_ids_for_scope(db, user, authz)
        if ids is None or chu_cua(db, order.customer_id, order.sale_user_id) in ids:
            return
    _guard_don_tao(db, order_id, user, authz)


def _guard_scope(db: Session, lsx, user: User, authz: AuthorizationService) -> None:
    if lenh_trong_pham_vi(db, lsx, _phu_trach_ids(db, user, authz)):
        return
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lệnh sản xuất")


def _out(svc: LsxService, lsx) -> LsxOut:
    from ..services.thue_gia_cong.tron_goi import _DAT_DUOC, chan_tron_goi
    chan = chan_tron_goi(svc.db, lsx.id) if lsx.trang_thai in _DAT_DUOC else None
    return LsxOut.model_validate({
        **lsx.__dict__, **svc.detail_dict(lsx),
        "tron_goi_chan_ngan": chan[0] if chan else None, "tron_goi_chan": chan[1] if chan else None,
    })


# --- Hàng chờ tiếp nhận + Tạo lệnh ---------------------------------------------
# 08/11/2026: hai tab dùng chung một bảng đơn. `che_do=giao` = Hàng chờ tiếp nhận, chỉ người có ô Giao
# đơn, chỉ để giao; `che_do=tao` = Tạo lệnh, đơn đã giao trong phạm vi người phụ trách, bấm dòng để tạo.
_CHE_DO = "^(giao|tao)$"


def _nen_hang_cho(db: Session, user: User, authz: AuthorizationService, che_do: str) -> dict:
    """Điều kiện nền của tab theo người xem. Tab giao mà không có ô Giao đơn ⇒ 403."""
    if che_do == "giao":
        if not la_nguoi_giao(user, authz):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                detail="Bạn không có quyền Giao đơn ở Lệnh sản xuất")
        return {"che_do": "giao", "owner_ids": _owner_ids_for_scope(db, user, authz)}
    return {"che_do": "tao", "phu_trach_ids": _phu_trach_ids(db, user, authz)}


@router.get("/hang-cho", response_model=HangChoOut)
def hang_cho(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    che_do: str = Query(default="giao", pattern=_CHE_DO),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=SIZE_TRAN),
    chi_dem: bool = Query(default=False, description="True ⇒ chỉ trả `total` (badge), `items` rỗng"),
    # Thanh lọc (06/10/2026): kỳ theo ngày tạo đơn / lúc chuyển xuống SX + khách; 08/11/2026 thêm
    # người phụ trách và chip trạng thái.
    customer_id: int | None = Query(default=None),
    nguoi_phu_trach_id: int | None = Query(default=None),
    tu_ngay: date | None = Query(default=None),
    den_ngay: date | None = Query(default=None),
    moc: str = Query(default="tao", pattern="^(tao|chuyen)$"),
    trang_thai: str | None = Query(default=None, pattern="^(chua_giao|da_giao)$"),
) -> HangChoOut:
    """Đơn Sale đã chuyển xuống SX mà còn dòng chưa lên lệnh."""
    svc = _svc(db)
    nen = _nen_hang_cho(db, user, authz, che_do)
    loc = {"customer_id": customer_id, "nguoi_phu_trach_id": nguoi_phu_trach_id,
           "tu_ngay": tu_ngay, "den_ngay": den_ngay, "moc": moc, **nen}
    items, total = svc.hang_cho(page=page, size=size, chi_dem=chi_dem, trang_thai=trang_thai,
                                nguoi_xem_id=user.id, **loc)
    if chi_dem:   # đường badge: chỉ tổng, không thêm câu đếm chip / chấm
        return HangChoOut(items=items, total=total, page=page, size=size)
    return HangChoOut(
        items=items, total=total, page=page, size=size, la_nguoi_giao=la_nguoi_giao(user, authz),
        facets=svc.repo.dem_trang_thai_hang_cho(**loc),
        cham=svc.repo.co_cham_hang_cho(nguoi_xem_id=user.id, che_do=che_do,
                                       owner_ids=nen.get("owner_ids")),
    )


@router.get("/hang-cho/cham", response_model=dict[str, bool])
def hang_cho_cham(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> dict[str, bool]:
    """Chấm của HAI tab (không theo thanh lọc) để tab đang không mở vẫn biết có việc mới."""
    repo = _svc(db).repo
    giao = la_nguoi_giao(user, authz) and repo.co_cham_hang_cho(
        nguoi_xem_id=user.id, che_do="giao", owner_ids=_owner_ids_for_scope(db, user, authz))
    return {"giao": bool(giao), "tao": repo.co_cham_hang_cho(nguoi_xem_id=user.id, che_do="tao")}


@router.get("/hang-cho/khach-loc", response_model=list[LuaChonLoc])
def hang_cho_khach_loc(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    che_do: str = Query(default="giao", pattern=_CHE_DO),
) -> list[LuaChonLoc]:
    """Ô "Khách hàng" của thanh lọc: khách đang có đơn trong tab, kèm số đơn. Cùng cửa với `/hang-cho`."""
    cap = _svc(db).khach_hang_cho(**_nen_hang_cho(db, user, authz, che_do))
    return [LuaChonLoc(id=i, ten=t, so=n) for i, t, n in cap]


@router.get("/hang-cho/phu-trach-loc", response_model=list[LuaChonLoc])
def hang_cho_phu_trach_loc(
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
    che_do: str = Query(default="giao", pattern=_CHE_DO),
) -> list[LuaChonLoc]:
    """Ô "Người phụ trách" của thanh lọc: người đang có đơn trong tab, kèm số đơn."""
    cap = _svc(db).phu_trach_hang_cho(**_nen_hang_cho(db, user, authz, che_do))
    return [LuaChonLoc(id=i, ten=t, so=n) for i, t, n in cap]


# --- Giao đơn cho người phụ trách (08/11/2026, docs/design-giao-don-lam-lenh.md) ----------------
@router.get("/hang-cho/nguoi-lam-lenh", response_model=list[NguoiLamLenhOut])
def nguoi_lam_lenh(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_permission(MODULE, "reassign"))],
) -> list[NguoiLamLenhOut]:
    """Ô chọn người của nút Giao: người cùng phòng với người giao (kể cả phòng con) trên cây Phòng
    ban, đang hoạt động, có Thao tác ở Lệnh sản xuất — kể cả chính người giao."""
    return [NguoiLamLenhOut(**r) for r in _svc(db).nguoi_lam_lenh_chon_duoc(user)]


@router.post("/hang-cho/giao", response_model=GiaoDonOut)
def giao_don(
    payload: GiaoDonIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "reassign"))],
) -> GiaoDonOut:
    """Giao (hoặc giao lại) một hay nhiều đơn ở hàng chờ cho MỘT người. Tên người giao, người nhận
    do máy chủ lấy từ tài khoản. Người nhận có toast + chấm ngay qua SSE."""
    svc = _svc(db)
    try:
        kq = svc.giao_don(order_ids=payload.order_ids, nguoi_nhan_id=payload.nguoi_nhan_id, actor=user,
                          owner_ids=_owner_ids_for_scope(db, user, authz))
    except Exception as exc:
        raise _map(exc)
    ma_moi = kq["da_giao"] + kq["giao_lai"]
    if ma_moi:
        # Mọi màn đang mở hàng chờ nạp lại (cột Người phụ trách, đơn rời tay người cũ)…
        hub.gui({"type": "lsx_changed", "order_id": payload.order_ids[0]}, quyen=NGHE_LENH)
        if payload.nguoi_nhan_id != user.id:
            # …và người nhận có toast + chấm Lệnh sản xuất ngay, không phải tải lại màn.
            hub.gui({"type": "don_giao_lam_lenh", "codes": ma_moi, "nguoi_giao": user.name or user.username},
                    nguoi=[payload.nguoi_nhan_id])
            bao(db, kenh=MODULE, loai="giao_don_lam_lenh", actor_id=user.id,
                nguoi_nhan=payload.nguoi_nhan_id, ma=ma_moi[0])
    return GiaoDonOut(**kq)


# --- Xem trước danh sách lệnh dự kiến ----------------------------------------
@router.get("/preview/{order_id}", response_model=PreviewOut)
def preview(
    order_id: int,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> PreviewOut:
    _guard_don_xem(db, order_id, user, authz)
    svc = _svc(db)
    try:
        out = PreviewOut.model_validate(svc.preview(order_id))
    except Exception as exc:
        raise _map(exc)
    # Người được giao mở đơn ⇒ tắt chấm "chưa mở" của đơn (thấy là đã xem). Chỉ màn của CHÍNH họ
    # đổi chấm, nên chỉ đẩy cho họ.
    if svc.danh_dau_da_mo(order_id, user.id):
        hub.gui({"type": "lsx_changed", "order_id": order_id}, nguoi=[user.id])
    return out


@router.post("/tao/{order_id}", response_model=LsxListOut, status_code=status.HTTP_201_CREATED)
def tao(
    order_id: int,
    payload: TaoLsxIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
) -> LsxListOut:
    _guard_don_tao(db, order_id, user, authz)
    svc = _svc(db)
    try:
        created = svc.tao(order_id=order_id, order_line_ids=payload.order_line_ids, actor=user)
    except Exception as exc:
        raise _map(exc)
    # Người giao tạo hộ đơn đã giao cho X ⇒ X là người phụ trách lệnh và được báo ngay (design §4).
    don = db.get(Order, order_id)
    x = don.nguoi_lam_lenh_id if don else None
    if created and x and x != user.id:
        hub.gui({"type": "lsx_tao_ho", "code": don.order_no, "so_lenh": len(created),
                 "nguoi_tao": user.name or user.username}, nguoi=[x])
        bao(db, kenh=MODULE, loai="tao_lsx_ho", actor_id=user.id, nguoi_nhan=x, ma=don.order_no)
    ids = [c.id for c in created]
    # Trong PHẠM VI MỘT ĐƠN — vài chục dòng là cùng, lấy trọn trần một trang rồi lọc ra dòng vừa tạo.
    rows, _ = svc.list_rows(order_id=order_id, size=SIZE_TRAN)
    rows = [r for r in rows if r["id"] in ids]
    # Đơn hàng + hàng chờ nhảy ngay (badge/đếm) — không bắt ai refresh.
    xoa_cache_can_doi()
    hub.gui({"type": "lsx_changed", "order_id": order_id}, quyen=NGHE_LENH)
    return LsxListOut(items=[LsxListItem.model_validate(r) for r in rows], total=len(rows))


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


@router.post("/{lsx_id}/khuon/yeu-cau-mua", status_code=201, response_model=YeuCauMuaKhuonOut)
def yeu_cau_mua_khuon(
    lsx_id: int,
    payload: YeuCauMuaKhuonIn,
    db: Annotated[Session, Depends(get_db)],
    authz: Authz,
    thu_mua: Annotated[PurchaseService, Depends(get_purchase_service)],
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> YeuCauMuaKhuonOut:
    """Người lập lệnh chọn khuôn cần làm mới rồi bấm "Yêu cầu mua khuôn" (thay `/khuon-moi`, 12/12/2026).

    Một giao dịch: mã khuôn + khuôn gắn vào bước + MỘT yêu cầu mua Cho lệnh SX. Gác bằng quyền sửa
    lệnh VÀ quyền Tạo ở Yêu cầu mua hàng (người không có quyền mua không đẻ ra mã khuôn nào).
    Nhà làm khuôn, giá do người mua khuôn lo ở màn Mua hàng — người lập lệnh không gõ.
    """
    svc = _svc(db)
    try:
        lsx = svc.get(lsx_id)
    except Exception as exc:
        raise _map(exc)
    _guard_scope(db, lsx, user, authz)
    try:
        ra = khuon_mua.tao_yeu_cau(svc, lsx, payload.model_dump(), user, thu_mua)
    except PurchaseForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except PurchaseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except Exception as exc:
        raise _map(exc)
    xoa_cache_can_doi()
    hub.gui({"type": "lsx_changed", "order_id": lsx.order_id}, quyen=NGHE_LENH)
    return YeuCauMuaKhuonOut(**ra)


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
