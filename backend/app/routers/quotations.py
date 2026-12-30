"""Báo giá (Quotation / Quote) routes — spec-09-bao-gia.
"""
from __future__ import annotations

import asyncio
import io
import json
from datetime import date
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..cong_dong_thoi import chay_ngoai_cong
from ..doi_tuong_nhan import nap_quyen_nhan
from ..db import SessionLocal, get_db
from ..models.order import EXC_THIEU_GIAY
from ..models.role import SCOPE_ALL
from ..deps import (
    da_dinh_duyet,
    giu_viec_duyet,
    O_QUYEN_DUOC_GAC,
    CurrentUser,
    get_authorization_service,
    get_quotation_service,
    require_any_permission,
    require_permission,
    require_quyen_bao_gia,
)
from ..doi_tuong_nhan import MAN_BAN_HANG
from ..realtime import hub
from ..repositories.user_repo import UserRepository
from ..security import decode_access_token
from ..services.thanh_phan_engine import cum_san_pham
from ..services.auth_service import AuthError, AuthService
from ..services.pdf_font import DAM, THUONG, cat_vua, dang_ky_font
from ..models.quotation import (
    DEFAULT_TERMS,
    QUOTE_STATUSES,
    STATUS_CANCELLED,
    Quote,
    QuoteVersion,
)
from ..models.user import User
from ..schemas.quotation import (
    CustomerDisplayOut,
    DuyetTomTat,
    EnumOption,
    QuotationCreate,
    QuotationDetailOut,
    QuotationEnumsOut,
    QuoteApprovalIn,
    QuoteApprovalListOut,
    QuoteApprovalOut,
    QuotationListOut,
    QuotationRow,
    QuotationStatsOut,
    QuotationUpdate,
    QuoteActivityItem,
    QuoteActivityOut,
    QuoteAttachmentOut,
    QuoteAttachmentsOut,
    QuoteItemImageOut,
    RequoteRequest,
    TransitionRequest,
    VersionRow,
    QuoteItemOut,
)
from ..services.quotation_service import (
    STATUS_LABELS,
    QuotationConflict,
    QuotationForbidden,
    QuotationLocked,
    QuotationNotFound,
    QuotationService,
    QuotationValidationError,
    markup_binh_quan, thieu_gia_von,
)
from ..services.quotation_state import TRANSITIONS
from ..schemas.customer import SaleOption
from ..schemas.loc_danh_sach import LuaChonLoc
from ..repositories.quotation_repo import LocBaoGia
from ..services.nguoi_phu_trach_service import lua_chon_nguoi
from ..services.quyen_loai_chung_tu import (
    BAO_GIA_SAN_XUAT,
    BAO_GIA_THUONG_MAI,
    module_cua_bao_gia,
    module_cua_bao_gia_id,
    module_cua_loai_bao_gia,
    tach_loai,
)
from ..services.rbac_service import AuthorizationService
from ..storage import get_storage, key_from_url, make_key, url_from_key
from ..tai_len import doc_gioi_han

router = APIRouter(prefix="/api/quotations", tags=["quotations"])

MODULE = "bao_gia"

Service = Annotated[QuotationService, Depends(get_quotation_service)]
Authz = Annotated[AuthorizationService, Depends(get_authorization_service)]

# Nhãn trạng thái nằm ở service (nhật ký cũng cần — #70); router dùng lại.


def _scope_for(authz: AuthorizationService, user: User, module: str = MODULE) -> str:
    return authz.scope_for(user, module) or "own"


# --- Báo giá thương mại tách quyền khỏi báo giá in ấn (docs/design-ha-phuong-30-11-2026.md phần 3–4,
# chỉ In Hà Phương). Bản cài không tách thì mọi thứ dưới đây trả về đúng ô `bao_gia` như cũ.

def _mod_bg(svc: QuotationService, quotation_id: int) -> str:
    return module_cua_bao_gia_id(svc.quotations.db, quotation_id)


def _scope_bg(authz: AuthorizationService, user: User, svc: QuotationService, quotation_id: int) -> str:
    """Phạm vi theo ô quyền của LOẠI báo giá này (`require_quyen_bao_gia`)."""
    return _scope_for(authz, user, _mod_bg(svc, quotation_id))


def _loai(loai: str = Query(default="in_an", pattern="^(in_an|thuong_mai)$")) -> str | None:
    """Loại báo giá của màn đang xem. Bản cài không tách ⇒ None = mọi báo giá, như cũ."""
    return loai if tach_loai() else None


LoaiBG = Annotated[str | None, Depends(_loai)]


def _cong_loai(action: str):
    """Cổng các route cấp danh sách: hỏi ô quyền của loại báo giá đang xem, rồi khoá repo vào loại đó
    để danh sách, thanh tab, số đếm và hộp lọc chỉ thấy báo giá loại đó."""
    O_QUYEN_DUOC_GAC.update({(BAO_GIA_SAN_XUAT, action), (BAO_GIA_THUONG_MAI, action)})

    def dependency(user: CurrentUser, authz: Authz, svc: Service, loai: LoaiBG) -> User:
        if not authz.can(user, module_cua_loai_bao_gia(loai), action):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                detail="Bạn không có quyền thực hiện thao tác này")
        svc.quotations.chi_loai = loai
        return user

    return dependency


def _xem_von(authz: AuthorizationService, user: User, q) -> bool:
    """Giá vốn và lãi của báo giá THƯƠNG MẠI chỉ người có ô Xem giá vốn của Báo giá thương mại mới
    nhận (giá nhập bình quân là tiền mua hàng). Báo giá in ấn: ai có ô Xem màn thì thấy như cũ (Sale tự gõ
    markup); người chỉ giữ việc duyệt, không có ô Xem, thì không nhận."""
    if getattr(q, "loai", None) == "thuong_mai":
        return authz.can(user, BAO_GIA_THUONG_MAI, "view_cost")
    return authz.can(user, module_cua_bao_gia(q), "read")


def _ra(svc: QuotationService, q: Quote, scope: str, authz: AuthorizationService,
        user: User) -> QuotationDetailOut:
    return _detail(svc, q, scope,
                   can_approve_exception=authz.can(user, module_cua_bao_gia(q), "approve_exception"),
                   xem_von=_xem_von(authz, user, q))


# "Tạo phiên bản mới" (requote) CHỈ khi báo giá BỊ TỪ CHỐI (khách từ chối HOẶC GĐ/TP từ chối đặc
# thù — cả hai đều status `rejected`) → sale sửa lại + trình duyệt/gửi lại. `change_order` KHÔNG
# phải transition state-machine nên gắn tay ở đây để FE hiện nút. KHỚP với svc.requote.
_REQUOTE_FROM = {"rejected"}


def _allowed_transitions(current_status: str, phai_duyet: bool = False, ket: bool = False) -> list[str]:
    trans = [to for (frm, to) in TRANSITIONS if frm == current_status]
    if ket:
        trans.append("draft")  # kẹt Chờ duyệt, không lượt nào chạy: rút về nháp
    if phai_duyet and current_status == "draft":
        # Công tắc "mọi báo giá phải duyệt": Nháp chỉ còn đường Trình duyệt (và Huỷ); gửi khách / khách
        # chốt phải đi qua Đã duyệt. KHỚP với svc.transition.
        trans = [to for to in trans if to not in ("sent", "accepted")]
    if current_status in _REQUOTE_FROM:
        trans.append("change_order")
    return trans


def _row(
    q: Quote,
    customer_name: str | None,
    user_names: dict[int, str] | None = None,
    duyet: dict | None = None,
    don_hang: tuple[int, str, str] | None = None,
    xem_von: bool = True,
    bi_tra: bool = False,
    tu_choi: bool = False,
) -> QuotationRow:
    active_version = None
    for v in q.versions:
        if v.id == q.current_version_id:
            active_version = v
            break

    items = list(active_version.items) if active_version else []

    # "Catalogue A4 + 2 SP khác". Đếm theo SẢN PHẨM như bản in (13/10/2026): ruột + bìa cùng nhãn
    # `nhom`, cùng SL là MỘT dòng mang tên nhóm (`cum_san_pham`), không phải "Ruột sách … +1".
    # Cụm/dòng trùng tên hiển thị gộp tiếp, đúng bản in (`utils/gop-nhom.ts`).
    product_summary = None
    names_seen: list[str] = []
    if items:
        cum = cum_san_pham([
            (it.product_name or "", it.nhom, int(it.quantity or 0))
            for it in sorted(items, key=lambda x: x.line_no or 0)
        ])
        for k in cum:
            if k["ten"] and k["ten"] not in names_seen:
                names_seen.append(k["ten"])
    if names_seen:
        product_summary = names_seen[0] + (f" + {len(names_seen) - 1} SP khác" if len(names_seen) > 1 else "")
        san_pham, so_sp_khac = names_seen[0], len(names_seen) - 1
    else:
        san_pham, so_sp_khac = None, 0
    # Cột "Số lượng": số lượng + đơn vị của dòng đầu (cùng dòng với tên sản phẩm hiện ngoài bảng).
    dau = min(items, key=lambda it: it.line_no) if items else None

    return QuotationRow(
        id=q.id,
        code=q.quote_number,
        version=active_version.version_number if active_version else 1,
        customer_id=q.customer_id,
        customer_name=customer_name or q.customer_name_snapshot,
        total=round(active_version.final_amount) if active_version else 0,
        status=q.status,
        valid_until=q.valid_until,
        version_count=len(q.versions),
        sent_at=active_version.sent_at if active_version else None,
        margin_percent=markup_binh_quan(items, q.status) if xem_von else None,
        thieu_gia_von=thieu_gia_von(items, q.status) if xem_von else False,
        product_summary=product_summary,
        updated_at=q.updated_at,
        salesperson_name=(user_names or {}).get(q.salesperson_id),
        created_at=q.created_at,
        duyet=DuyetTomTat(**duyet) if duyet else None,
        san_pham=san_pham,
        so_sp_khac=so_sp_khac,
        so_luong=int(dau.quantity) if dau else None,
        don_vi=dau.unit if dau else None,
        don_hang_id=don_hang[0] if don_hang else None,
        don_hang_ma=don_hang[1] if don_hang else None,
        don_hang_trang_thai=don_hang[2] if don_hang else None,
        loai=q.loai or "in_an",
        bi_tra_lai=bi_tra,
        bi_tu_choi=tu_choi,
    )


def _detail(
    svc: QuotationService, q: Quote, scope: str, *,
    can_approve_exception: bool = False,
    xem_von: bool = True,
) -> QuotationDetailOut:
    ref = svc.customer_display(q)
    customer = (
        CustomerDisplayOut(
            customer_id=ref.customer_id,
            name=ref.name,
            tax_code=ref.tax_code,
            credit_status_display=ref.credit_status_display,
        )
        if ref is not None
        else None
    )

    active_version = None
    for v in q.versions:
        if v.id == q.current_version_id:
            active_version = v
            break

    total_cost = 0.0
    subtotal_amount = 0.0
    discount_amount = 0.0
    vat_amount = 0.0
    total = 0.0
    items_out = []

    if active_version:
        total_cost = float(active_version.total_cost_snapshot or 0.0)
        subtotal_amount = float(active_version.subtotal_amount or 0.0)
        discount_amount = float(active_version.discount_amount or 0.0)
        vat_amount = float(active_version.vat_amount or 0.0)
        total = float(active_version.final_amount or 0.0)

        for item in active_version.items:
            items_out.append(
                QuoteItemOut(
                    id=item.id,
                    line_no=item.line_no,
                    po_code=item.po_code,
                    product_type=item.product_type,
                    product_name=item.product_name,
                    product_spec_text=item.product_spec_text,
                    dien_giai=item.dien_giai,
                    nhom=item.nhom,   # nhãn gộp dòng khi in cho khách
                    anh_minh_hoa=item.anh_minh_hoa,   # ảnh in ở cột "Hình ảnh minh họa"
                    quantity=item.quantity,
                    unit=item.unit,
                    dvt_nhom=item.dvt_nhom,   # ĐVT cụm khi in gộp — thiếu là bản in mất "cuốn"

                    total_cost_snapshot=float(item.total_cost_snapshot) if xem_von else None,
                    margin_percent=float(item.margin_percent) if xem_von else None,
                    selling_price=float(item.selling_price),
                    gia_go_tay=bool(item.gia_go_tay),
                    unit_price=float(item.unit_price),
                    discount_amount=float(item.discount_amount),
                    discount_percent=QuotationService.pct_ck_dong(item),
                    ke_gia=float(item.ke_gia or 0),
                    gia_sau_ke=float(item.selling_price) + float(item.ke_gia or 0),
                    vat_percent=float(item.vat_percent),
                    vat_amount=float(item.vat_amount),
                    final_amount=float(item.final_amount),
                    note=item.note,
                    accepted=bool(item.accepted),
                    hang_thuong_mai_id=item.hang_thuong_mai_id,
                )
            )

    versions_out = []
    for v in svc.version_history(q):
        versions_out.append(
            VersionRow(
                id=v.id,
                version=v.version_number,
                # Bản ĐANG DÙNG đi theo trạng thái báo giá: bản ghi phiên bản không có "Chờ duyệt".
                status=q.status if v.id == q.current_version_id else v.status,
                total=round(v.final_amount),   # làm tròn như thẻ giá bán — int() cắt cụt lệch 1 đ
                total_cost=(round(v.total_cost_snapshot)
                            if v.total_cost_snapshot is not None and xem_von else None),
                subtotal=round(v.subtotal_amount) if v.subtotal_amount is not None else None,
                discount=round(v.discount_amount) if v.discount_amount is not None else None,
                ke_gia=round(v.ke_gia_amount or 0),
                created_at=v.created_at,
                change_reason=v.change_reason,
            )
        )

    salesperson_name = (
        svc.user_names({q.salesperson_id}).get(q.salesperson_id) if q.salesperson_id else None
    )
    # Đơn hàng bán đã lập từ báo giá này (đơn đã hủy nhả chỗ → không tính) — để FE liên kết/ẩn nút Tạo đơn.
    from ..models.order import STATUS_CANCELLED as _ORDER_CANCELLED, Order as _Order

    linked_order = svc.quotations.db.execute(
        select(_Order)
        .where(_Order.quotation_id == q.id, _Order.status != _ORDER_CANCELLED)
        .order_by(_Order.id.desc())
        .limit(1)
    ).scalars().first()
    _contact = svc.effective_contact(q)
    return QuotationDetailOut(
        id=q.id,
        bi_tra_lai=q.id in svc.bi_tra_lai([q]),
        bi_tu_choi=q.id in svc.bi_tu_choi([q]),
        code=q.quote_number,
        version=active_version.version_number if active_version else 1,
        salesperson_id=q.salesperson_id,
        salesperson_name=salesperson_name,
        customer_id=q.customer_id,
        customer=customer,
        phieu_tinh_gia_id=q.phieu_tinh_gia_id,
        phieu_tinh_gia_ma=svc.phieu_tinh_gia_ref(q)["ma"],
        loai=q.loai or "in_an",
        phieu_doi=svc.phieu_doi_theo(q, active_version),
        valid_until=q.valid_until,
        status=q.status,
        cancel_reason=q.cancel_reason,
        terms_text=q.terms_text or DEFAULT_TERMS,
        delivery_address=q.delivery_address,
        contact_name_snapshot=_contact["name"],
        contact_phone_snapshot=_contact["phone"],
        contact_title_snapshot=_contact["title"],
        contact_email_snapshot=_contact["email"],
        contact_id=q.contact_id,
        customer_note=q.customer_note,
        internal_note=q.internal_note,
        total_cost=total_cost if xem_von else None,
        subtotal_amount=subtotal_amount,
        discount_amount=discount_amount,
        ke_gia_amount=float(active_version.ke_gia_amount or 0) if active_version else 0.0,
        vat_amount=vat_amount,
        total=total,
        versions=versions_out,
        items=items_out,
        allowed_transitions=_allowed_transitions(q.status, svc.phai_duyet_moi(q), svc.ket_duyet(q)),
        order_id=linked_order.id if linked_order else None,
        order_no=linked_order.order_no if linked_order else None,
        **_gate_fields(svc, q, xem_von),
    )


def _gate_fields(svc: QuotationService, q: Quote, xem_von: bool = True) -> dict:
    """Khối 'báo giá đặc thù' cho detail. `markup_pct` (% trên GIÁ VỐN) và nhãn lý do (có thể nêu số lãi)
    đi cùng giá vốn: người không được xem vốn thì không nhận. Riêng "chưa có tiền giấy" không nói số tiền nào nên vẫn
    hiện: người lập cần biết vì sao phải trình duyệt."""
    ra = svc.quote_gate(q)
    if xem_von:
        return ra
    return {**ra, "markup_pct": None, "exceptions": [e for e in ra["exceptions"] if e["key"] == EXC_THIEU_GIAY]}


# --- enums + Tính giá picker (SEAM-13) ----------------------------------------

@router.get("/enums", response_model=QuotationEnumsOut)
def quotation_enums(
    user: CurrentUser, authz: Authz, db: Annotated[Session, Depends(get_db)],
) -> QuotationEnumsOut:
    # Chỉ là nhãn trạng thái: người giữ việc duyệt một báo giá cũng cần để mở đúng báo giá đó.
    if not (any(authz.can(user, m, "read") for m in (BAO_GIA_SAN_XUAT, BAO_GIA_THUONG_MAI))
            or da_dinh_duyet(db, user, "bao_gia")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bạn không có quyền thực hiện thao tác này")
    return QuotationEnumsOut(
        statuses=[
            EnumOption(value=v, label=STATUS_LABELS.get(v, v))
            for v in (*QUOTE_STATUSES, "locked", "superseded")
        ]
    )


# --- list ---------------------------------------------------------------------

def _loc_bao_gia(
    tu_ngay: date | None = Query(default=None),
    den_ngay: date | None = Query(default=None),
    moc: str = Query(default="tao", pattern="^(tao|gui|hieu_luc)$"),
    khach: int | None = Query(default=None),
    duyet: list[str] = Query(default=[]),
    nguoi_duyet: int | None = Query(default=None),
    gia_tu: int | None = Query(default=None, ge=0),
    gia_den: int | None = Query(default=None, ge=0),
    hieu_luc: str | None = Query(default=None, pattern="^(con|sap_het|het)$"),
) -> LocBaoGia:
    """Dải kỳ + bảng "Bộ lọc nâng cao" — chung cho danh sách và thanh tab."""
    return LocBaoGia(
        tu_ngay=tu_ngay, den_ngay=den_ngay, moc=moc, khach=khach,
        duyet=tuple(d for d in duyet if d in ("cho", "duyet", "tu_choi", "khong")),
        nguoi_duyet=nguoi_duyet, gia_tu=gia_tu, gia_den=gia_den, hieu_luc=hieu_luc,
    )


LocBG = Annotated[LocBaoGia, Depends(_loc_bao_gia)]


@router.get("", response_model=QuotationListOut)
def list_quotations(
    svc: Service,
    authz: Authz,
    loai: LoaiBG,
    user: Annotated[User, Depends(_cong_loai("read"))],
    loc: LocBG,
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    sort: str = Query(default="-created_at"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
    nguoi: int | None = Query(default=None),
) -> QuotationListOut:
    scope = _scope_for(authz, user, module_cua_loai_bao_gia(loai))
    rows, total, names, tong_gia_ban = svc.list_quotations(
        scope=scope, actor=user, q=q, status=status_filter, sort=sort, page=page, size=size,
        nguoi=nguoi, loc=loc,
    )

    # Bulk map cho hiển thị 2 tầng: tên người phụ trách
    user_ids: set[int] = {r.salesperson_id for r in rows if r.salesperson_id}
    user_names = svc.user_names(user_ids)
    duyet = svc.tom_tat_duyet(rows)
    don_hang = svc.don_hang_cua(rows)
    bi_tra = svc.bi_tra_lai(rows)
    tu_choi = svc.bi_tu_choi(rows)

    return QuotationListOut(
        items=[_row(r, names.get(r.id), user_names, duyet.get(r.id), don_hang.get(r.id),
                    xem_von=_xem_von(authz, user, r), bi_tra=r.id in bi_tra,
                    tu_choi=r.id in tu_choi) for r in rows],
        total=total,
        tong_gia_ban=tong_gia_ban,
        page=page,
        size=size,
    )


@router.get("/stats", response_model=QuotationStatsOut)
def quotation_stats(
    svc: Service,
    authz: Authz,
    loai: LoaiBG,
    user: Annotated[User, Depends(_cong_loai("read"))],
    loc: LocBG,
    q: str | None = Query(default=None),
    nguoi: int | None = Query(default=None),
) -> QuotationStatsOut:
    """Số đếm cho thanh tab list Báo giá — cùng phạm vi, ô tìm, dải kỳ và bộ lọc với bảng."""
    return QuotationStatsOut(**svc.stats(scope=_scope_for(authz, user, module_cua_loai_bao_gia(loai)), actor=user, nguoi=nguoi, q=q, loc=loc))


@router.get("/khach-loc", response_model=list[LuaChonLoc])
def list_khach_loc(
    svc: Service,
    authz: Authz,
    loai: LoaiBG,
    user: Annotated[User, Depends(_cong_loai("read"))],
) -> list[LuaChonLoc]:
    """Ô "Khách hàng" của bảng lọc: khách đang có báo giá trong tầm nhìn, kèm số báo giá."""
    return [
        LuaChonLoc(id=i, ten=t, so=n)
        for i, t, n in svc.dem_theo_khach(scope=_scope_for(authz, user, module_cua_loai_bao_gia(loai)), actor=user)
    ]


@router.get("/nguoi-duyet", response_model=list[LuaChonLoc])
def list_nguoi_duyet(
    svc: Service,
    authz: Authz,
    loai: LoaiBG,
    user: Annotated[User, Depends(_cong_loai("read"))],
) -> list[LuaChonLoc]:
    """Ô "Người duyệt" của bảng lọc: ai đã ra quyết định duyệt gần nhất trên báo giá trong tầm nhìn."""
    return [
        LuaChonLoc(id=i, ten=t, so=n)
        for i, t, n in svc.dem_theo_nguoi_duyet(scope=_scope_for(authz, user, module_cua_loai_bao_gia(loai)), actor=user)
    ]


@router.get("/nguoi-phu-trach", response_model=list[SaleOption])
def list_nguoi_phu_trach(
    svc: Service,
    authz: Authz,
    loai: LoaiBG,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(_cong_loai("read"))],
) -> list[SaleOption]:
    """Hộp lọc NV phụ trách: người đang giữ báo giá TRONG tầm nhìn (phạm vi + nhóm dùng chung)."""
    return lua_chon_nguoi(db, svc.dem_theo_nguoi(scope=_scope_for(authz, user, module_cua_loai_bao_gia(loai)), actor=user), user)


@router.get("/pending-approval-count")
def pending_approval_count(
    svc: Service,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> dict:
    """Số 'chờ tôi duyệt' của báo giá: theo việc duyệt đang giữ, không giữ việc nào thì 0."""
    return {"count": svc.pending_approval_count(actor=user)}


# --- Real-time luồng gửi duyệt (SSE) — CLAUDE.md "gửi nội bộ = real-time" ------

@router.get("/notify-summary")
def notify_summary(
    svc: Service,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> dict:
    """Số nuôi badge/toast real-time (SSE snapshot khi connect + REST fallback khi có event):
    `pending_approval_count` (chờ TÔI duyệt) + `my_decided_unseen` (quyết định cho báo giá của TÔI
    chưa xem)."""
    return svc.notify_summary(actor=user)


@router.post("/decisions/seen")
def mark_decisions_seen(
    svc: Service,
    _: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> dict:
    """Người soạn xác nhận đã xem các quyết định duyệt/từ chối → đóng badge/toast phía Sale."""
    svc.mark_decisions_seen(actor=_)
    return {"ok": True}


def _authenticate_sse(token: str | None) -> tuple[int, int]:
    """Xác thực bearer token cho SSE mà KHÔNG giữ session request-scoped (stream sống lâu — 200 kết
    nối giữ session sẽ cạn pool). Mở session ngắn, validate, đóng ngay; trả (user_id, token_version)."""
    unauth = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated",
                           headers={"WWW-Authenticate": "Bearer"})
    if not token:
        raise unauth
    claims = decode_access_token(token)
    if claims is None:
        raise unauth
    db = SessionLocal()
    try:
        user = AuthService(UserRepository(db)).user_from_token_subject(claims.get("sub"))
    except AuthError:
        raise unauth from None
    finally:
        db.close()
    if claims.get("tv") != user.token_version or not user.is_active:
        raise unauth
    return user.id, user.token_version


def _sse_con_hieu_luc(user_id: int, tv: int) -> bool:
    """Kênh đã nối còn được sống không: tài khoản chưa khoá, phiên chưa bị thu hồi (L-VAI-23).
    Hỏi lúc nhận `quyen_doi` — khoá / thu hồi / nghỉ việc đều đẩy sự kiện đó."""
    db = SessionLocal()
    try:
        user = UserRepository(db).get_by_id(user_id)
        return user is not None and user.is_active and user.token_version == tv
    finally:
        db.close()


@router.get("/events")
async def quote_events(
    request: Request,
    access_token: Annotated[str | None, Query()] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    """Kênh SSE đẩy sự kiện luồng gửi duyệt (in-process, 1 worker). Client dùng fetch-reader gắn
    `Authorization: Bearer` (EventSource gốc không set được header) — cũng nhận `?access_token=` để
    dự phòng. Sự kiện chỉ là tín hiệu nhẹ (`quote_decision`, `quote_pending_changed`); số chính xác
    lấy qua `/notify-summary` để không giữ DB suốt stream."""
    token = access_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:]
    # Xác thực đụng DB (đồng bộ) — chạy thẳng trong hàm async là chặn event loop của CẢ worker
    # trong lúc chờ DB; 200 người nối lại cùng lúc là mọi request khác đứng theo.
    user_id, tv = await chay_ngoai_cong(_authenticate_sse, token)
    # Bộ quyền nhận tin — hub chỉ giao sự kiện `gui(quyen=…, to=…)` cho kết nối có quyền khớp.
    queue = hub.subscribe(user_id, quyen=await chay_ngoai_cong(nap_quyen_nhan, user_id))

    async def stream():
        try:
            yield ": connected\n\n"
            while True:
                if await request.is_disconnected():
                    break
                if hub.can_nap_lai_quyen(queue):
                    # Vừa nhận `quyen_doi`: nạp lại bộ quyền trước khi nhận tin kế tiếp.
                    try:
                        if not await chay_ngoai_cong(_sse_con_hieu_luc, user_id, tv):
                            break
                    except Exception:  # noqa: BLE001 — DB chớp: giữ kênh, lần sau xét lại
                        pass
                    try:
                        hub.cap_nhat_quyen(queue, await chay_ngoai_cong(nap_quyen_nhan, user_id))
                    except Exception:  # noqa: BLE001 — DB chớp: tạm nhận hết còn hơn lọt tin
                        hub.cap_nhat_quyen(queue, None)
                try:
                    evt = await asyncio.wait_for(queue.get(), timeout=20.0)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"   # heartbeat giữ kết nối sống qua proxy
                    continue
                yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"
        finally:
            hub.unsubscribe(user_id, queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",   # nginx: tắt buffering cho stream này
            "Connection": "keep-alive",
        },
    )


# --- create / read / update ---------------------------------------------------

def _thay_phieu(db: Session, phieu_id: int, user: User, authz: AuthorizationService) -> bool:
    """Phiếu tính giá có trong phạm vi Tính giá của `user` không — cùng luật cửa xem chi tiết
    (`phieu_tinh_gia._fetch_in_scope`): chủ phiếu = sale phụ trách khách, thiếu thì người lập.
    Phiếu không tồn tại coi như thấy (đường gọi tự báo lỗi riêng)."""
    from ..models.phieu_tinh_gia import PhieuTinhGia
    from ..repositories.org_scope import chu_cua
    from .phieu_tinh_gia import _owner_ids_for_scope as _ptg_owner_ids

    ptg = db.get(PhieuTinhGia, phieu_id)
    if ptg is None:
        return True
    owner_ids = _ptg_owner_ids(db, user, authz)
    return owner_ids is None or chu_cua(db, ptg.customer_id, ptg.created_by) in owner_ids


@router.post("", response_model=QuotationDetailOut, status_code=status.HTTP_201_CREATED)
def create_quotation(
    payload: QuotationCreate,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
) -> QuotationDetailOut:
    scope = _scope_for(authz, user)
    # Phải THẤY được phiếu nguồn (phạm vi Tính giá) mới lập được báo giá từ nó — không thì ai có
    # quyền Tạo báo giá cũng chép được giá vốn phiếu người khác bằng cách gọi thẳng API. Ẩn = 404.
    if payload.phieu_tinh_gia_id is not None and not _thay_phieu(
            svc.quotations.db, payload.phieu_tinh_gia_id, user, authz):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy phiếu tính giá.")
    try:
        q = svc.create_quotation(
            customer_id=payload.customer_id,
            phieu_tinh_gia_id=payload.phieu_tinh_gia_id,
            margin_percent=payload.margin_percent,
            valid_until=payload.valid_until,
            terms_text=payload.terms_text,
            customer_note=payload.customer_note,
            internal_note=payload.internal_note,
            actor=user,
        )
    except QuotationValidationError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e)) from None
    except QuotationConflict as e:
        # BG-1: PTG đã có báo giá đang hiệu lực (1 PTG → 1 BG).
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None
    return _ra(svc, q, scope, authz, user)


@router.get("/by-phieu/{phieu_tinh_gia_id}")
def quote_id_for_phieu(
    phieu_tinh_gia_id: int,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> dict:
    """Báo giá (duy nhất, mọi trạng thái) của 1 Phiếu tính giá — để màn phiếu quyết 'Lập báo giá'
    hay 'Mở báo giá có sẵn'. Trả `{quote_id, quote_number}` hoặc `{quote_id: null}` nếu chưa có.
    Phiếu ngoài phạm vi xem cũng trả null — không lộ mã báo giá của khách người khác."""
    existing = svc.quotations.cua_phieu(phieu_tinh_gia_id)
    if existing is None or not _thay_phieu(svc.quotations.db, phieu_tinh_gia_id, user, authz):
        return {"quote_id": None, "quote_number": None}
    return {"quote_id": existing.id, "quote_number": existing.quote_number}


@router.post("/resync-from-ptg/{phieu_tinh_gia_id}")
def resync_quote_from_ptg(
    phieu_tinh_gia_id: int,
    svc: Service,
    authz: Authz,
    # Đồng bộ = sửa báo giá theo phiếu tính giá mới → cần quyền SỬA báo giá (gộp P8).
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> dict:
    """PTG đổi số → đồng bộ sang báo giá đang hiệu lực (Phương án A). Nháp = cập nhật tại chỗ;
    đã chốt = tạo phiên bản mới. Trả `{quote_id, quote_number, mode}` để màn PTG điều hướng + báo."""
    scope = _scope_for(authz, user)
    try:
        quote, mode = svc.resync_from_ptg(
            phieu_tinh_gia_id=phieu_tinh_gia_id, scope=scope, actor=user
        )
    except (QuotationNotFound, QuotationForbidden):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy báo giá.") from None
    except QuotationValidationError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e)) from None
    except QuotationConflict as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None
    return {"quote_id": quote.id, "quote_number": quote.quote_number, "mode": mode}


@router.get("/{quotation_id}", response_model=QuotationDetailOut)
def get_quotation(
    quotation_id: int,
    svc: Service,
    authz: Authz,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_quyen_bao_gia("read", hoac_nguoi_duyet=True))],
) -> QuotationDetailOut:
    # Người giữ việc duyệt đọc được báo giá ngoài phạm vi của mình; các cửa ghi vẫn gác như cũ.
    scope = SCOPE_ALL if giu_viec_duyet(db, user, "bao_gia", quotation_id) \
        else _scope_bg(authz, user, svc, quotation_id)
    try:
        q = svc.get_quotation(quotation_id=quotation_id, scope=scope, actor=user)
    except QuotationNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy báo giá.") from None
    except QuotationForbidden:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy báo giá.") from None
    return _ra(svc, q, scope, authz, user)


@router.put("/{quotation_id}", response_model=QuotationDetailOut)
def update_quotation(
    quotation_id: int,
    payload: QuotationUpdate,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_quyen_bao_gia("update"))],
) -> QuotationDetailOut:
    scope = _scope_bg(authz, user, svc, quotation_id)
    try:
        items_payload_list = None
        if payload.items is not None:
            items_payload_list = [item.model_dump() for item in payload.items]

        q = svc.update_quotation(
            quotation_id=quotation_id,
            scope=scope,
            actor=user,
            valid_until=payload.valid_until,
            terms_text=payload.terms_text,
            customer_note=payload.customer_note,
            # Ô kế thừa từ phiếu tính giá: chỉ chuyển ô client CÓ gửi, service từ chối nếu khác.
            ke_thua_gui={
                k: getattr(payload, k)
                for k in svc.KE_THUA_TU_PHIEU if k in payload.model_fields_set
            },
            items_payload=items_payload_list,
        )
    except (QuotationNotFound, QuotationForbidden):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy báo giá.") from None
    except QuotationLocked as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None
    except QuotationConflict as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None
    except QuotationValidationError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e)) from None
    return _ra(svc, q, scope, authz, user)


# --- lifecycle transitions ----------------------------------------------------

@router.post("/{quotation_id}/transition", response_model=QuotationDetailOut)
def transition_quotation(
    quotation_id: int,
    payload: TransitionRequest,
    svc: Service,
    authz: Authz,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_quyen_bao_gia("read"))],
) -> QuotationDetailOut:
    scope = _scope_bg(authz, user, svc, quotation_id)
    # Vòng đời báo giá (gửi khách · ghi nhận Khách đồng ý/từ chối · hủy · hết hạn) là thao tác THƯỜNG:
    # ai SỬA được báo giá thì làm được — KHÔNG tách quyền chi tiết vụn (chủ đầu tư chốt P8). Riêng báo giá
    # ĐẶC THÙ vẫn bị chặn: phải TRÌNH DUYỆT (service) + chỉ approve_exception mới duyệt (record_approval).
    if not authz.can(user, _mod_bg(svc, quotation_id), "update"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bạn không có quyền thao tác báo giá.")
    try:
        q = svc.transition(
            quotation_id=quotation_id,
            to_status=payload.to_status,
            scope=scope,
            actor=user,
            cancel_reason=payload.cancel_reason,
            accepted_item_ids=payload.accepted_item_ids,
        )
    except (QuotationNotFound, QuotationForbidden) as e:
        if isinstance(e, QuotationForbidden) and "duyệt" in str(e):
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(e)) from None
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy báo giá.") from None
    except QuotationConflict as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None
    except QuotationValidationError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e)) from None
    # Real-time: MỌI lần đổi trạng thái (trình duyệt, gửi khách, khách chốt/từ chối, huỷ…) báo nhóm
    # `ban_hang` ngay — badge 'chờ tôi duyệt' tự refetch, màn chi tiết đang mở của người khác nạp lại
    # (lỗi #60: trước chỉ trình duyệt/huỷ mới phát nên Gửi khách đứng yên ở màn người khác).
    hub.gui({"type": "quote_pending_changed", "code": q.quote_number}, quyen=MAN_BAN_HANG)
    return _ra(svc, q, scope, authz, user)


# --- BG-2: GĐ duyệt "báo giá đặc thù" → mở khóa "gửi khách" --------------------

@router.post("/{quotation_id}/approval", response_model=QuotationDetailOut)
def record_quote_approval(
    quotation_id: int,
    payload: QuoteApprovalIn,
    svc: Service,
    authz: Authz,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_quyen_bao_gia("read"))],
) -> QuotationDetailOut:
    """DUYỆT / TỪ CHỐI báo giá theo việc đang giữ (service kiểm). Duyệt 'bao phủ' →
    cho 'gửi khách'. Trả về báo giá kèm khối gate cập nhật (người duyệt có quyền → thấy số biên)."""
    scope = _scope_bg(authz, user, svc, quotation_id)
    try:
        svc.record_approval(
            quotation_id=quotation_id, decision=payload.decision, note=payload.note,
            scope=scope, actor=user,
        )
        q = svc.get_quotation(quotation_id=quotation_id, scope=scope, actor=user)
    except (QuotationNotFound, QuotationForbidden):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy báo giá.") from None
    except QuotationValidationError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e)) from None
    return _ra(svc, q, scope, authz, user)


@router.get("/{quotation_id}/approvals", response_model=QuoteApprovalListOut)
def list_quote_approvals(
    quotation_id: int,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_quyen_bao_gia("read"))],
) -> QuoteApprovalListOut:
    """Lịch sử duyệt/từ chối báo giá đặc thù — chứa số biên/giá vốn nên CHỈ người có quyền duyệt (GĐ)."""
    scope = _scope_bg(authz, user, svc, quotation_id)
    try:
        items = svc.list_approvals(quotation_id=quotation_id, scope=scope, actor=user)
    except (QuotationNotFound, QuotationForbidden):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy báo giá.") from None
    return QuoteApprovalListOut(items=[QuoteApprovalOut.model_validate(a) for a in items])


@router.post("/{quotation_id}/requote", response_model=QuotationDetailOut, status_code=status.HTTP_201_CREATED)
def requote_quotation(
    quotation_id: int,
    payload: RequoteRequest,
    svc: Service,
    authz: Authz,
    # Tạo bản mới = thao tác thường: ai SỬA được báo giá thì làm được (gộp vào `update`, P8).
    user: Annotated[User, Depends(require_quyen_bao_gia("update"))],
) -> QuotationDetailOut:
    scope = _scope_bg(authz, user, svc, quotation_id)
    try:
        new_v = svc.requote(
            quotation_id=quotation_id, scope=scope, actor=user,
            change_reason=payload.change_reason,
        )
    except (QuotationNotFound, QuotationForbidden):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy báo giá.") from None
    except QuotationValidationError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e)) from None
    except QuotationConflict as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None
    return _ra(svc, new_v, scope, authz, user)


@router.get("/{quotation_id}/activity", response_model=QuoteActivityOut)
def quotation_activity(
    quotation_id: int,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_quyen_bao_gia("read"))],
) -> QuoteActivityOut:
    """Feed Hoạt động — nhật ký tương tác THẬT (ai làm gì) của báo giá này."""
    scope = _scope_bg(authz, user, svc, quotation_id)
    try:
        rows = svc.activity(quotation_id=quotation_id, scope=scope, actor=user)
    except (QuotationNotFound, QuotationForbidden):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy báo giá.") from None
    return QuoteActivityOut(items=[QuoteActivityItem(**r) for r in rows])


# --- PDF đối ngoại ------------------------------------------------------------

@router.get("/{quotation_id}/pdf")
def quotation_pdf(
    quotation_id: int,
    svc: Service,
    authz: Authz,
    # PDF đi theo ô THAO TÁC của Báo giá (05/10/2026, chủ chốt: "là quyền thao tác trong báo giá").
    # Trước đó gác `export` — mà ma trận không có ô `can_export` cho Báo giá ⇒ ngoài admin không ai
    # tải được PDF dù đã bật đủ Xem + Thao tác.
    user: Annotated[User, Depends(require_quyen_bao_gia("update"))],
) -> Response:
    scope = _scope_bg(authz, user, svc, quotation_id)
    try:
        q = svc.get_quotation(quotation_id=quotation_id, scope=scope, actor=user)
    except (QuotationNotFound, QuotationForbidden):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy báo giá.") from None

    ref = svc.customer_display(q)
    if not svc.da_qua_duyet(q):
        raise HTTPException(status.HTTP_409_CONFLICT, "Báo giá chưa được duyệt nên chưa in được.")
    pdf_bytes = _render_pdf(q, ref)
    return Response(content=pdf_bytes, media_type="application/pdf")


def _fmt_vnd(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{int(value):,} đ".replace(",", ".")



def _render_pdf(q: Quote, ref) -> bytes:
    """Bảng báo giá A4 gửi khách — TIẾNG VIỆT CÓ DẤU.

    Bản trước bỏ dấu toàn bộ (`_ascii`, gỡ 02/09/2026) vì font mặc định Helvetica của ReportLab
    không có glyph chữ có dấu. Chủ dự án bác: đây là giấy gửi ra ngoài mang tên khách và tên sản
    phẩm, "Cong ty TNHH An Phat" / "Hop thuoc 10 vi" là sai chính tả tên riêng chứ không phải
    viết tắt. Nay nhúng DejaVu Sans qua `services/pdf_font.py` (dùng chung với phiếu công nghệ).

    Ký hiệu tiền "đ" của `_fmt_vnd` cũng nằm ngoài Helvetica — trước đây nó đi thẳng vào
    `drawRightString` KHÔNG qua `_ascii`, nên cột Đơn giá / Thành tiền in ra ô vuông thiếu glyph.
    Đổi font là hết luôn lỗi đó.

    KHÔNG có bản nghiêng trong repo ⇒ dòng "Ghi chú" của từng dòng hàng dùng chữ THƯỜNG cỡ nhỏ
    thay cho `Helvetica-Oblique`: thà chữ đứng có dấu còn hơn chữ nghiêng mất dấu.

    Hai lỗi BÀY BIỆN thấy trên bản in mẫu lúc nghiệm thu đổi font, sửa cùng lượt: dòng hàng đầu
    tiên vẽ ĐÈ lên gạch ngang dưới tiêu đề cột, và tên sản phẩm dài chạy đè lên cột Số lượng /
    Đơn giá (bản cũ không cắt, không xuống dòng). Đây là bản in gửi khách nên hai lỗi đó làm hỏng
    tờ giấy y như việc bỏ dấu.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas

    dang_ky_font()

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 30 * mm

    c.setFont(DAM, 18)
    c.drawString(25 * mm, y, "BẢNG BÁO GIÁ")
    y -= 10 * mm
    c.setFont(THUONG, 11)

    active_version = None
    for v in q.versions:
        if v.id == q.current_version_id:
            active_version = v
            break

    c.drawString(25 * mm, y, f"Số báo giá: {q.quote_number}")
    y -= 7 * mm
    if ref is not None:
        c.drawString(25 * mm, y, f"Khách hàng: {ref.name}")
        y -= 7 * mm
        if ref.tax_code:
            c.drawString(25 * mm, y, f"MST: {ref.tax_code}")
            y -= 7 * mm
    if q.valid_until is not None:
        c.drawString(25 * mm, y, f"Hiệu lực đến: {q.valid_until.isoformat()}")
        y -= 10 * mm

    # Draw Items table
    c.setFont(DAM, 12)
    c.drawString(25 * mm, y, "Chi tiết báo giá")
    y -= 10 * mm

    # Draw table headers
    c.setFont(DAM, 10)
    c.drawString(25 * mm, y, "STT")
    c.drawString(38 * mm, y, "Tên sản phẩm / Quy cách")
    c.drawRightString(110 * mm, y, "Số lượng")
    c.drawRightString(135 * mm, y, "Đơn giá")
    c.drawRightString(160 * mm, y, "VAT %")
    c.drawRightString(width - 25 * mm, y, "Thành tiền")
    y -= 5 * mm
    c.line(25 * mm, y + 2 * mm, width - 25 * mm, y + 2 * mm)
    # Chừa dòng đầu tiên xuống dưới gạch ngang: `y` đang là chân chữ tiêu đề cột, vẽ dòng hàng ở
    # đúng đó thì chữ nằm ĐÈ lên vạch (thấy trên bản in mẫu 02/09/2026).
    y -= 4 * mm

    c.setFont(THUONG, 10)
    if active_version:
        for idx, item in enumerate(active_version.items, 1):
            c.drawString(25 * mm, y, str(idx))
            # Cột Tên bắt đầu ở 38mm, cột Số lượng CANH PHẢI ở 110mm — mép trái của nó phụ thuộc
            # con số dài bao nhiêu ("1.000" khác "1.000.000"), nên bề rộng còn lại cho tên phải
            # tính theo TỪNG DÒNG chứ không chốt một hằng số. Chừa 2mm khe giữa hai cột.
            so_luong = f"{item.quantity:,}".replace(",", ".")
            rong_ten = 110 * mm - stringWidth(so_luong, THUONG, 10) - 38 * mm - 2 * mm
            c.drawString(38 * mm, y, cat_vua(f"{item.product_name} ({item.product_type})",
                                             rong_ten, THUONG, 10))
            c.drawRightString(110 * mm, y, so_luong)
            c.drawRightString(135 * mm, y, _fmt_vnd(item.unit_price))
            c.drawRightString(160 * mm, y, f"{int(item.vat_percent)}%")
            c.drawRightString(width - 25 * mm, y, _fmt_vnd(item.final_amount))
            y -= 7 * mm

            if item.note:
                c.setFont(THUONG, 8)
                # Ghi chú chạy hết bề ngang khung (không có cột nào bên phải nó ở dòng này) —
                # cắt theo mép phải 25mm để không tràn ra ngoài lề giấy.
                c.drawString(38 * mm, y + 1 * mm,
                             cat_vua(f"Ghi chú: {item.note}", width - 25 * mm - 38 * mm,
                                     THUONG, 8))
                c.setFont(THUONG, 10)
                y -= 5 * mm

    y -= 5 * mm
    c.line(25 * mm, y + 7 * mm, width - 25 * mm, y + 7 * mm)

    # Điều khoản — mỗi dòng của `terms_text` = 1 điều khoản, đánh số 1..N như bản in trên màn hình.
    lines = [ln.strip() for ln in (q.terms_text or DEFAULT_TERMS).splitlines() if ln.strip()]
    if lines:
        c.setFont(DAM, 11)
        c.drawString(25 * mm, y, "Điều khoản:")
        y -= 6 * mm
        c.setFont(THUONG, 10)
        for idx, ln in enumerate(lines, 1):
            c.drawString(30 * mm, y, f"{idx}. {ln}")
            y -= 5 * mm

    c.showPage()
    c.save()
    return buf.getvalue()


# --- Tài liệu đính kèm (NỘI BỘ) -----------------------------------------------
# File khách gửi / mẫu thiết kế / ảnh tham khảo — neo vào báo giá, KHÔNG in ra bản gửi khách.
# Lưu qua storage (đọc lại qua /api/files/bao-gia/... có kiểm quyền `bao_gia`), mẫu = đính kèm KH.

_BAO_GIA_SUBDIR = "bao-gia"
_MAX_ATTACH_BYTES = 25 * 1024 * 1024   # 25MB/tệp (chặn ở cả FE lẫn BE)


def _quote_404():
    return HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy báo giá.")


@router.get("/{quotation_id}/attachments", response_model=QuoteAttachmentsOut)
def list_quote_attachments(
    quotation_id: int,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_quyen_bao_gia("read"))],
) -> QuoteAttachmentsOut:
    try:
        items = svc.list_attachments(
            quotation_id=quotation_id, scope=_scope_bg(authz, user, svc, quotation_id), actor=user
        )
    except (QuotationNotFound, QuotationForbidden):
        raise _quote_404() from None
    return QuoteAttachmentsOut(items=[QuoteAttachmentOut.model_validate(a) for a in items])


@router.post("/{quotation_id}/attachments", response_model=QuoteAttachmentOut, status_code=201)
def upload_quote_attachment(
    quotation_id: int,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_quyen_bao_gia("update"))],
    file: UploadFile = File(...),
) -> QuoteAttachmentOut:
    scope = _scope_bg(authz, user, svc, quotation_id)
    # Kiểm quyền truy cập + trạng thái TRƯỚC khi ghi file (né ghi rác cho phiếu ngoài phạm vi / đã hủy).
    try:
        quote = svc.get_quotation(quotation_id=quotation_id, scope=scope, actor=user)
    except (QuotationNotFound, QuotationForbidden):
        raise _quote_404() from None
    if quote.status == STATUS_CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Báo giá đã hủy — không đính kèm tài liệu được.")

    data = doc_gioi_han(
        file, _MAX_ATTACH_BYTES, ma_rong=status.HTTP_400_BAD_REQUEST, loi_rong="Tệp rỗng.",
    )

    key, safe = make_key(_BAO_GIA_SUBDIR, quotation_id, file.filename)
    get_storage().save(key, data, file.content_type)
    try:
        att = svc.add_attachment(
            quotation_id=quotation_id, scope=scope, actor=user,
            file_name=safe, file_url=url_from_key(key), file_type=file.content_type,
        )
    except (QuotationNotFound, QuotationForbidden):
        get_storage().delete(key)
        raise _quote_404() from None
    except QuotationLocked as exc:
        get_storage().delete(key)
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return QuoteAttachmentOut.model_validate(att)


@router.delete("/{quotation_id}/attachments/{attachment_id}", status_code=204)
def delete_quote_attachment(
    quotation_id: int,
    attachment_id: int,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_quyen_bao_gia("update"))],
):
    try:
        file_url = svc.delete_attachment(
            quotation_id=quotation_id, attachment_id=attachment_id,
            scope=_scope_bg(authz, user, svc, quotation_id), actor=user,
        )
    except (QuotationNotFound, QuotationForbidden):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài liệu.") from None
    except QuotationLocked as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    # Dọn object trong storage (best-effort) — xóa row mới là việc chính.
    key = key_from_url(file_url)
    if key:
        get_storage().delete(key)


# --- Ảnh minh họa của DÒNG báo giá ------------------------------------------------------------
# Bản in gửi khách bỏ cột "Thành tiền", thay bằng cột "Hình ảnh minh họa". Ảnh gắn theo CỤM IN
# (mọi dòng cùng nhãn `nhom` / cùng tên) chứ không theo từng dòng dữ liệu — xem
# `quotation_service.set_item_image`. Chỉ nhận ẢNH và giới hạn 5MB: tệp này IN RA GIẤY, không
# phải kho tài liệu nội bộ như `/attachments` (25MB, mọi định dạng).
_MAX_ANH_BYTES = 5 * 1024 * 1024
_ANH_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


@router.post("/{quotation_id}/items/{item_id}/anh-minh-hoa", response_model=QuoteItemImageOut)
def set_quote_item_image(
    quotation_id: int,
    item_id: int,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_quyen_bao_gia("update"))],
    file: UploadFile = File(...),
) -> QuoteItemImageOut:
    scope = _scope_bg(authz, user, svc, quotation_id)
    # Kiểm quyền + trạng thái TRƯỚC khi ghi file (né file rác cho phiếu ngoài phạm vi / đã hủy).
    try:
        quote = svc.get_quotation(quotation_id=quotation_id, scope=scope, actor=user)
    except (QuotationNotFound, QuotationForbidden):
        raise _quote_404() from None
    if quote.status == STATUS_CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Báo giá đã hủy — không đổi ảnh minh họa được.")

    data = doc_gioi_han(
        file, _MAX_ANH_BYTES, ten="Ảnh",
        ma_rong=status.HTTP_400_BAD_REQUEST, loi_rong="Tệp rỗng.",
    )
    if (file.content_type or "").lower() not in _ANH_CONTENT_TYPES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Ảnh minh họa chỉ nhận tệp ảnh (JPG, PNG, WEBP, GIF).",
        )

    key, _safe = make_key(_BAO_GIA_SUBDIR, quotation_id, file.filename)
    get_storage().save(key, data, file.content_type)
    url = url_from_key(key)
    try:
        item_ids, don_dep = svc.set_item_image(
            quotation_id=quotation_id, item_id=item_id, file_url=url, scope=scope, actor=user,
        )
    except (QuotationNotFound, QuotationForbidden):
        get_storage().delete(key)
        raise _quote_404() from None
    except QuotationLocked as exc:
        get_storage().delete(key)
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    _don_anh(don_dep)
    return QuoteItemImageOut(anh_minh_hoa=url, item_ids=item_ids)


@router.delete("/{quotation_id}/items/{item_id}/anh-minh-hoa", status_code=204)
def clear_quote_item_image(
    quotation_id: int,
    item_id: int,
    svc: Service,
    authz: Authz,
    user: Annotated[User, Depends(require_quyen_bao_gia("update"))],
):
    try:
        don_dep = svc.clear_item_image(
            quotation_id=quotation_id, item_id=item_id,
            scope=_scope_bg(authz, user, svc, quotation_id), actor=user,
        )
    except (QuotationNotFound, QuotationForbidden):
        raise _quote_404() from None
    except QuotationLocked as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    _don_anh(don_dep)


def _don_anh(urls: list[str]) -> None:
    """Xóa các object ảnh không còn dòng nào trỏ tới (best-effort — ghi DB mới là việc chính)."""
    for u in urls:
        key = key_from_url(u)
        if key:
            get_storage().delete(key)
