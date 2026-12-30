"""Đơn thương mại — chỉ In Hà Phương (phân hệ `thuong_mai`, docs/design-hang-thuong-mai-ha-phuong.md §6).

Ô quyền riêng `don_ban_thuong_mai` / `bao_gia_thuong_mai` (docs/design-ha-phuong-30-11-2026.md phần 3–4). Bản cài không bật phân hệ
thì mọi đường ở đây trả 404. Chốt / huỷ / cọc của đơn thương mại đi đường `/api/orders` như đơn sản xuất.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..services.nhat_ky_thao_tac import ghi_thao_tac
from ..db import get_db
from ..deps import (
    get_authorization_service, get_customer_service, get_order_service, get_quotation_service,
    require_permission, require_quyen_bao_gia,
)
from ..models.user import User
from ..phan_he import GIAO_HANG_HP, THUONG_MAI, chan_khi_tat, module_bi_tat, tat
from ..schemas.giao_hang_hp import PhuongThucGiaoIn
from ..schemas.order import OrderDetailOut
from ..schemas.quotation import QuotationDetailOut
from ..services.customer_service import CustomerForbidden, CustomerNotFound, CustomerService
from ..services.order_service import OrderService
from ..services.quotation_service import QuotationForbidden, QuotationNotFound, QuotationService
from ..services.rbac_service import AuthorizationService
from ..services.quyen_kho import kho_duoc
from ..services.thuong_mai.don_thuong_mai import (
    DonThuongMaiError, DonThuongMaiNotFound, DonThuongMaiService, la_don_thuong_mai,
)
from ..services.thuong_mai.luot_xuat import LuotXuatService, da_dung_theo_dong

router = APIRouter(prefix="/api/thuong-mai", tags=["thuong-mai"],
                   dependencies=[Depends(chan_khi_tat(THUONG_MAI))])

# Ô quyền RIÊNG của đơn thương mại (docs/design-ha-phuong-30-11-2026.md phần 4): người chỉ được cấp
# đơn sản xuất không đụng được đơn thương mại và ngược lại. Router chỉ sống khi phân hệ bật.
MODULE = "don_ban_thuong_mai"
MODULE_BG = "bao_gia_thuong_mai"
Service = Annotated[OrderService, Depends(get_order_service)]
QSvc = Annotated[QuotationService, Depends(get_quotation_service)]
Authz = Annotated[AuthorizationService, Depends(get_authorization_service)]
Db = Annotated[Session, Depends(get_db)]


class DongThuongMaiIn(BaseModel):
    hang_id: int
    dvt: str | None = Field(None, max_length=24)
    qty: float = Field(gt=0)
    # Đơn giá trước VAT. Vắng = lấy giá bán khai theo ĐVT ở danh mục.
    don_gia: float | None = Field(None, ge=0)
    vat_pct: int = Field(0, ge=0, le=100)
    # CK % giảm thẳng vào thành tiền dòng (VAT tính sau CK). Vắng = 0.
    ck_pct: float = Field(0, ge=0, le=100)
    # Hoặc CK bằng số tiền cho cả dòng (đồng). Một dòng chỉ một trong hai.
    ck_tien: float = Field(0, ge=0)


class DuKienIn(BaseModel):
    """Lựa chọn Xuất hàng + Thanh toán của đơn nháp, giữ lại để mở Sửa thấy đúng (14/11/2026)."""
    xuat_ngay: bool = True
    kho_id: int | None = None
    phuong_thuc: PhuongThucGiaoIn | None = None
    tra_ngay: bool = False
    cach_nhan: str | None = Field(None, max_length=16)
    company_bank_account_id: int | None = None


class DonThuongMaiIn(BaseModel):
    customer_id: int
    lines: list[DongThuongMaiIn] = Field(min_length=1)
    # Lên đơn từ báo giá thương mại khách đã đồng ý (docs/design-ha-phuong-30-11-2026.md phần 3). Chỉ
    # dùng lúc tạo đơn; một báo giá một đơn.
    quotation_id: int | None = None
    # Người liên hệ của khách cho đơn (được để trống). Vắng: đơn từ báo giá lấy người của báo giá, sửa đơn
    # thì giữ người cũ (docs/design-ha-phuong-30-11-2026.md phần 2).
    contact_id: int | None = None
    # Người dùng bấm "Không ghi người nhận" khi đơn đang có tên không nằm trong danh bạ.
    bo_nguoi_nhan: bool = False
    # Nơi giao gõ ở trang đơn (ô "Địa chỉ giao" hiện khi cách giao đưa hàng tới nơi). Vắng: giữ số cũ.
    dia_chi_giao: str | None = Field(None, max_length=500)
    deposit_pct: float | None = None
    deposit_amount: int | None = Field(None, ge=0)
    ghi_chu: str | None = Field(None, max_length=1000)
    # Vắng ⇒ giữ dự kiến cũ (nếu có).
    du_kien: DuKienIn | None = None


class DongDonThuongMaiIn(BaseModel):
    lines: list[DongThuongMaiIn] = Field(min_length=1)


def _scope(authz: AuthorizationService, user: User) -> str:
    return authz.scope_for(user, MODULE) or "own"


def _loi(e: Exception) -> HTTPException:
    if isinstance(e, DonThuongMaiNotFound):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


def _don_cua(svc: OrderService, authz: AuthorizationService, user: User, order_id: int):
    order = svc.repo.get_with_lines(order_id)
    if (order is None or not la_don_thuong_mai(order)
            or not svc.repo.can_access(order=order, scope=_scope(authz, user), actor=user)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đơn thương mại")
    return order


def _bao_gia_nguon(body: DonThuongMaiIn, qsvc: QuotationService, authz: AuthorizationService, user: User):
    """Báo giá thương mại mà đơn lên từ đó: người tạo phải THẤY báo giá (ô + phạm vi của Báo giá thương
    mại), báo giá khách đã đồng ý, còn hạn, chưa có đơn sống, cùng khách với đơn. Vắng ⇒ None."""
    from ..services.thuong_mai.bao_gia_thuong_mai import BaoGiaThuongMaiService

    if body.quotation_id is None:
        return None
    if not authz.can(user, MODULE_BG, "read"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn không có quyền xem báo giá thương mại")
    try:
        q = qsvc.get_quotation(quotation_id=body.quotation_id,
                               scope=authz.scope_for(user, MODULE_BG) or "own", actor=user)
    except (QuotationNotFound, QuotationForbidden):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy báo giá thương mại") from None
    try:
        BaoGiaThuongMaiService(qsvc).kiem_len_don(q)
    except (LookupError, ValueError) as e:
        raise _loi(e) from None
    if q.customer_id != body.customer_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Đơn lên từ báo giá phải cùng khách hàng với báo giá.")
    return q


def _kiem_lien_he_truoc(db: Session, body: DonThuongMaiIn, order=None) -> None:
    """Kiểm người liên hệ gửi lên TRƯỚC khi ghi đơn, để sai thì không còn đơn dở."""
    from ..services.ptg_khach_hang_service import kiem_lien_he

    if "contact_id" in body.model_fields_set:
        kiem_lien_he(db, body.customer_id, body.contact_id, cu=order.contact_id if order is not None else None)


def _gan_lien_he(db: Session, order, body: DonThuongMaiIn, quote, khach_cu: int | None = None) -> None:
    """Ghi `contact_id` và nơi giao lên đơn (chưa commit). `quote` chỉ truyền lúc tạo đơn từ báo giá."""
    cu = order.contact_id
    _gan_contact_id(db, order, body, quote)
    doi_khach = khach_cu is not None and khach_cu != order.customer_id
    _gan_noi_giao(db, order, body, doi_nguoi_nhan=doi_khach or order.contact_id != cu)
    if order.contact_id is not None:
        return
    if body.bo_nguoi_nhan:
        order.delivery_contact_name = order.delivery_contact_phone = None
    elif quote is not None and quote.contact_id is None and not order.delivery_contact_name:
        # Người nhận của báo giá không nằm trong danh bạ (khách chưa có danh bạ): chép tên và số.
        from ..services.ptg_khach_hang_service import _qs

        nguoi = _qs(db).effective_contact(quote)
        order.delivery_contact_name = nguoi["name"]
        order.delivery_contact_phone = nguoi["phone"]


def _gan_contact_id(db: Session, order, body: DonThuongMaiIn, quote) -> None:
    """Gửi thì kiểm người thuộc khách của đơn và còn dùng; vắng
    thì đơn từ báo giá lấy người của báo giá, còn lại giữ nguyên."""
    from ..repositories.customer_repo import CustomerRepository
    from ..services.ptg_khach_hang_service import kiem_lien_he

    if "contact_id" in body.model_fields_set:
        order.contact_id = kiem_lien_he(db, order.customer_id, body.contact_id, cu=order.contact_id)
    elif quote is not None:
        order.contact_id = quote.contact_id
    elif order.contact_id is not None and CustomerRepository(db).lien_he_cua(
            order.customer_id, order.contact_id) is None:
        order.contact_id = None   # đổi khách: người của khách cũ không còn đúng


def _gan_noi_giao(db: Session, order, body: DonThuongMaiIn, *, doi_nguoi_nhan: bool) -> None:
    """Địa chỉ gõ ở trang đơn, người nhận và điện thoại theo "Người nhận" đã chọn: phiếu giao đọc ở đơn.
    Không đổi Người nhận thì giữ tên và số đơn đang có (chỉ điền khi còn trống)."""
    from ..repositories.customer_repo import CustomerRepository

    if "dia_chi_giao" in body.model_fields_set:
        order.delivery_address = (body.dia_chi_giao or "").strip() or None
    lh = (None if order.contact_id is None
          else CustomerRepository(db).lien_he_cua(order.customer_id, order.contact_id))
    if doi_nguoi_nhan or (lh is not None and not order.delivery_contact_name):
        order.delivery_contact_name = lh.name if lh else None
        order.delivery_contact_phone = lh.phone if lh else None


def _thieu_dia_chi(body: DonThuongMaiIn, order, pt: dict | None) -> bool:
    """Cách giao đưa hàng tới nơi mà chưa có địa chỉ: chặn TRƯỚC khi tạo và chốt đơn."""
    from ..services.giao_hang_hp.phuong_thuc import PT_KHONG_GIAO

    if pt is None or pt["loai"] == PT_KHONG_GIAO:
        return False
    cu = order.delivery_address if order is not None and order.customer_id == body.customer_id else None
    moi = body.dia_chi_giao if "dia_chi_giao" in body.model_fields_set else cu
    return not (moi or "").strip()


def _gan_bao_gia(db: Session, qsvc: QuotationService, quote, order, user: User) -> None:
    from ..services.thuong_mai.bao_gia_thuong_mai import BaoGiaThuongMaiService

    if quote is None:
        return
    BaoGiaThuongMaiService(qsvc).ghi_len_don(quote, order)
    qsvc.audit.create(actor_user_id=user.id, action="transition_converted_to_order",
                      target=f"quote:{quote.id}",
                      detail=f"{quote.quote_number}: lên đơn thương mại {order.order_no}", commit=False)
    db.commit()


@router.post("/don", response_model=OrderDetailOut, status_code=status.HTTP_201_CREATED)
def tao_don(
    body: DonThuongMaiIn, svc: Service, db: Db, qsvc: QSvc, authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
) -> OrderDetailOut:
    from .orders import _order_changed

    quote = _bao_gia_nguon(body, qsvc, authz, user)
    _kiem_lien_he_truoc(db, body)
    tm = DonThuongMaiService(db, svc.repo, svc.audit)
    try:
        order = tm.tao(actor=user, customer_id=body.customer_id,
                       lines=[ln.model_dump() for ln in body.lines],
                       deposit_pct=body.deposit_pct, deposit_amount=body.deposit_amount,
                       ghi_chu=body.ghi_chu, du_kien=body.du_kien.model_dump() if body.du_kien else None)
    except (DonThuongMaiError, DonThuongMaiNotFound) as e:
        db.rollback()
        raise _loi(e) from None
    _gan_lien_he(db, order, body, quote)
    db.commit()
    _gan_bao_gia(db, qsvc, quote, order, user)
    _order_changed(order.order_no)
    return svc._detail(svc.repo.get_with_lines(order.id))


@router.put("/don/{order_id}/dong", response_model=OrderDetailOut)
def sua_dong(
    order_id: int, body: DongDonThuongMaiIn, svc: Service, db: Db, authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> OrderDetailOut:
    order = _don_cua(svc, authz, user, order_id)
    tm = DonThuongMaiService(db, svc.repo, svc.audit)
    try:
        tm.sua_dong(order=order, actor=user, lines=[ln.model_dump() for ln in body.lines])
    except (DonThuongMaiError, DonThuongMaiNotFound) as e:
        db.rollback()
        raise _loi(e) from None
    return svc._detail(svc.repo.get_with_lines(order_id))


@router.put("/don/{order_id}", response_model=OrderDetailOut)
def sua_don(
    order_id: int, body: DonThuongMaiIn, svc: Service, db: Db, authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> OrderDetailOut:
    """Lưu nháp từ trang Sửa đơn (14/11/2026): sửa trọn khách, dòng, cọc, ghi chú của đơn còn nháp."""
    from .orders import _order_changed

    order = _don_cua(svc, authz, user, order_id)
    _kiem_lien_he_truoc(db, body, order)
    khach_cu = order.customer_id
    tm = DonThuongMaiService(db, svc.repo, svc.audit)
    try:
        tm.sua_don(order=order, actor=user, customer_id=body.customer_id,
                   lines=[ln.model_dump() for ln in body.lines],
                   deposit_pct=body.deposit_pct, deposit_amount=body.deposit_amount, ghi_chu=body.ghi_chu,
                   du_kien=body.du_kien.model_dump() if body.du_kien else None)
    except (DonThuongMaiError, DonThuongMaiNotFound) as e:
        db.rollback()
        raise _loi(e) from None
    _gan_lien_he(db, order, body, None, khach_cu)
    db.commit()
    _order_changed(order.order_no)
    return svc._detail(svc.repo.get_with_lines(order_id))


# --- Lượt xuất ---------------------------------------------------------------------------------

class DongXuatIn(BaseModel):
    order_line_id: int
    qty: float = Field(ge=0)


class XuatHangIn(BaseModel):
    kho_id: int
    lines: list[DongXuatIn] = Field(min_length=1)
    ghi_chu: str | None = Field(None, max_length=500)
    # Người bán có quyền ghi sổ kho đó ⇒ lập phiếu + ghi sổ luôn trong một lần bấm.
    ghi_so: bool = False
    # Cách giao của lượt — chỉ đọc khi bản cài bật `giao_hang_hp` (docs/design-giao-hang-ha-phuong.md §3).
    phuong_thuc: PhuongThucGiaoIn | None = None


class DongLuotOut(BaseModel):
    order_line_id: int
    ten: str
    don_vi_tinh: str | None = None
    qty: int
    qty_thuc: int | None = None
    gia_von: int | None = None  # tiền: None khi không có ô Xem giá thành của Kho


class LuotXuatOut(BaseModel):
    id: int
    ma: str
    kho_id: int
    kho_ten: str | None = None
    trang_thai: str
    stock_request_id: int | None = None
    stock_request_ma: str | None = None
    # Lần xuất sinh từ Phiếu giao hàng: số phiếu, để ngăn đơn mở đúng phiếu.
    phieu_giao_hang_id: int | None = None
    phieu_giao_hang_ma: str | None = None
    nguoi_lap: str | None = None
    created_at: str
    xuat_luc: str | None = None
    ghi_chu: str | None = None
    dong: list[DongLuotOut]


class KhoXuatOut(BaseModel):
    id: int
    ma: str
    ten: str
    ghi_so_duoc: bool


class XuatHangState(BaseModel):
    luot: list[LuotXuatOut]
    # SL còn xuất được của từng dòng đơn (đã trừ lượt chờ + lượt đã xuất).
    con_lai: dict[int, int]
    kho: list[KhoXuatOut]


def _ghi_so_duoc(db: Session, authz: AuthorizationService, user: User, kho_id: int) -> bool:
    """Cùng luật ghi sổ ở màn Kho (`kho_voucher.post_voucher`): ô Lập phiếu của Kho. Dòng quyền từng kho
    chỉ gác đọc số tồn, không gác ghi sổ — ở đây cũng vậy. In Hà Phương: kho đã khai người quản lý thì chỉ
    người đó ghi sổ; người bán khác bấm xuất là gửi yêu cầu xuất cho người quản lý."""
    from ..services import quan_ly_kho

    return authz.can(user, "kho", "create") and quan_ly_kho.duoc_lam_o_kho(db, user, kho_id)


def _luot_out(db: Session, luots, order, xem_gia: bool) -> list[LuotXuatOut]:
    from ..models.kho_hang import KhoHang
    from ..models.phieu_giao_hang import PhieuGiaoHang
    from ..models.stock_request import StockRequest

    ten_dong = {ln.id: (ln.description, ln.don_vi_tinh) for ln in order.lines}
    ra = []
    for l in luots:
        kho = db.get(KhoHang, l.kho_id)
        req = db.get(StockRequest, l.stock_request_id) if l.stock_request_id else None
        nguoi = db.get(User, l.nguoi_lap_id) if l.nguoi_lap_id else None
        phieu = db.get(PhieuGiaoHang, l.phieu_giao_hang_id) if l.phieu_giao_hang_id else None
        ra.append(LuotXuatOut(
            id=l.id, ma=l.ma, kho_id=l.kho_id, kho_ten=(kho.ten if kho else None),
            trang_thai=l.trang_thai, stock_request_id=l.stock_request_id,
            stock_request_ma=(req.ma if req else None),
            phieu_giao_hang_id=(phieu.id if phieu else None), phieu_giao_hang_ma=(phieu.ma if phieu else None),
            nguoi_lap=(nguoi.name or nguoi.username) if nguoi else None,
            created_at=l.created_at.isoformat(), xuat_luc=(l.xuat_luc.isoformat() if l.xuat_luc else None),
            ghi_chu=l.ghi_chu,
            dong=[DongLuotOut(order_line_id=d.order_line_id, ten=ten_dong.get(d.order_line_id, ("", None))[0],
                              don_vi_tinh=ten_dong.get(d.order_line_id, ("", None))[1], qty=d.qty,
                              qty_thuc=d.qty_thuc, gia_von=(d.gia_von if xem_gia else None))
                  for d in l.dong],
        ))
    return ra


def _state(db: Session, authz: AuthorizationService, user: User, order) -> XuatHangState:
    from ..models.kho_hang import KhoHang

    svc = LuotXuatService(db, request_service=None)
    da = da_dung_theo_dong(db, order.id)
    duoc = kho_duoc(authz, user, "read")
    # Chỉ kho có cờ kho hàng thương mại (13/11/2026) — tick ở danh mục Kho hàng.
    khos = db.query(KhoHang).filter(KhoHang.active.is_(True), KhoHang.la_kho_thuong_mai.is_(True)).order_by(
        KhoHang.ten).all()
    return XuatHangState(
        luot=_luot_out(db, svc.danh_sach(order.id), order, authz.can(user, "kho", "view_cost")),
        con_lai={ln.id: max(int(ln.qty or 0) - da.get(ln.id, 0), 0) for ln in order.lines},
        # Kho người bán xuất được: mọi kho hàng thương mại đang dùng (yêu cầu xuất ai cũng gửi được).
        # Kho người đó có dòng quyền xếp trước — mặc định chọn kho đầu.
        kho=sorted([KhoXuatOut(id=k.id, ma=k.ma, ten=k.ten, ghi_so_duoc=_ghi_so_duoc(db, authz, user, k.id))
                    for k in khos], key=lambda k: (k.id not in duoc, k.ten)),
    )


class NoiGiaoOut(BaseModel):
    dia_chi: str | None = None


@router.get("/noi-giao", response_model=NoiGiaoOut)
def noi_giao(
    customer_id: int, qsvc: QSvc, authz: Authz,
    khach: Annotated[CustomerService, Depends(get_customer_service)],
    user: Annotated[User, Depends(require_permission("khach_hang", "read"))],
) -> NoiGiaoOut:
    """Địa chỉ giao mặc định của khách, điền sẵn ở trang đơn — cùng luật với báo giá. Phạm vi xem khách
    như ô tìm khách: ngoài phạm vi thì như không có."""
    if not authz.can(user, MODULE, "create"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn chưa có quyền tạo đơn thương mại.")
    try:
        khach.get_customer(customer_id=customer_id, scope=authz.scope_for(user, "khach_hang") or "own", actor=user)
    except (CustomerNotFound, CustomerForbidden):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy khách hàng.") from None
    return NoiGiaoOut(dia_chi=qsvc._customer_defaults(customer_id)["delivery_address"])


@router.get("/kho-xuat", response_model=list[KhoXuatOut])
def kho_xuat(
    db: Db, authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
) -> list[KhoXuatOut]:
    """Kho chọn được ở trang Tạo đơn (khối Xuất hàng) — cùng danh sách, cùng thứ tự hộp Xuất hàng."""
    from ..models.kho_hang import KhoHang

    duoc = kho_duoc(authz, user, "read")
    # Chỉ kho có cờ kho hàng thương mại (13/11/2026) — tick ở danh mục Kho hàng.
    khos = db.query(KhoHang).filter(KhoHang.active.is_(True), KhoHang.la_kho_thuong_mai.is_(True)).order_by(
        KhoHang.ten).all()
    return sorted([KhoXuatOut(id=k.id, ma=k.ma, ten=k.ten, ghi_so_duoc=_ghi_so_duoc(db, authz, user, k.id))
                   for k in khos], key=lambda k: (k.id not in duoc, k.ten))


class TonHoiIn(BaseModel):
    kho_id: int | None = None
    lines: list[DongThuongMaiIn] = Field(min_length=1, max_length=200)


class TonDongOut(BaseModel):
    hang_id: int
    dvt: str
    ton: float


@router.post("/ton", response_model=list[TonDongOut])
def ton_dong(
    body: TonHoiIn, db: Db,
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
) -> list[TonDongOut]:
    """Tồn từng dòng của trang Tạo đơn, tính theo ĐVT của dòng: ở kho xuất đang chọn, hoặc cộng mọi
    kho khi chưa chọn. Không có tiền."""
    from ..services.thuong_mai.ban_nhanh import ton_theo_dvt
    from .kho_voucher import _hang_service

    hang = _hang_service(db)
    ra: list[TonDongOut] = []
    for ln in body.lines:
        dvt = (ln.dvt or "").strip().lower()
        if not dvt:
            continue
        ra.append(TonDongOut(hang_id=ln.hang_id, dvt=dvt,
                             ton=ton_theo_dvt(db, hang, body.kho_id, ln.hang_id, dvt)))
    return ra


class DongXuatExcelIn(BaseModel):
    hang_id: int
    dvt: str | None = Field(None, max_length=24)
    qty: float | None = None
    vat_pct: int | None = None
    ck_pct: float | None = None
    ck_tien: float | None = None


class XuatExcelIn(BaseModel):
    # Rỗng ⇒ file mẫu chỉ có tiêu đề.
    lines: list[DongXuatExcelIn] = Field(default_factory=list, max_length=500)


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.post("/dong/xuat-excel")
def xuat_excel_dong(
    body: XuatExcelIn, db: Db,
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
) -> Response:
    """Dòng hàng đang có trên trang Tạo / Sửa đơn ra Excel (16/11/2026). File không có cột đơn giá: giá
    lấy giá bán khai trên trang, chưa khai thì gõ trên trang."""
    from ..services.thuong_mai.excel_dong import xuat

    ten = "mau-dong-don-thuong-mai" if not body.lines else "dong-don-thuong-mai"
    return Response(content=xuat(db, [ln.model_dump() for ln in body.lines]), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{ten}.xlsx"'})


class HangNhapOut(BaseModel):
    id: int
    ma: str
    ten: str
    don_vi_gia: str
    don_vi_them: list[str] | None = None
    # Vắng khi người nhập không có ô Xem giá của Hàng thương mại — như danh mục.
    gia_ban_theo_dvt: dict[str, float] | None = None
    active: bool = True


class DongNhapOut(BaseModel):
    hang_id: int
    dvt: str
    qty: int
    vat_pct: int
    ck_pct: float = 0
    ck_tien: int = 0
    hang: HangNhapOut


@router.post("/dong/nhap-excel", response_model=list[DongNhapOut])
def nhap_excel_dong(
    db: Db, authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
    file: UploadFile = File(...),
) -> list[DongNhapOut]:
    """Đọc file dòng hàng, trả các dòng đã kiểm để trang điền vào bảng. Không ghi gì vào DB."""
    from ..services.thuong_mai.excel_dong import doc

    du_lieu = file.file.read(5 * 1024 * 1024 + 1)
    if len(du_lieu) > 5 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File quá 5 MB.")
    try:
        dong = doc(db, du_lieu)
    except DonThuongMaiError as e:
        raise _loi(e) from None
    xem_gia = authz.can(user, "hang_thuong_mai", "view_cost")
    ra: list[DongNhapOut] = []
    for d in dong:
        h = d.pop("hang")
        ra.append(DongNhapOut(**d, hang=HangNhapOut(
            id=h.id, ma=h.ma or "", ten=h.ten or "", don_vi_gia=h.don_vi_gia or "",
            don_vi_them=list(h.don_vi_them or []) or None,
            gia_ban_theo_dvt=(h.gia_ban_theo_dvt or None) if xem_gia else None, active=bool(h.active))))
    return ra


class ThuNgayIn(BaseModel):
    receipt_method: str
    amount: int = Field(gt=0)
    company_bank_account_id: int | None = None
    bank_reference: str | None = Field(None, max_length=64)


class XuatNgayIn(BaseModel):
    kho_id: int
    ghi_so: bool = False
    phuong_thuc: PhuongThucGiaoIn | None = None


class BanNhanhIn(DonThuongMaiIn):
    """Trang Tạo đơn thương mại: `thu` có ⇒ khách trả ngay (phiếu thu theo đơn), `xuat` có ⇒ xuất hết
    hàng ngay. Cả hai vắng ⇒ tạo và chốt đơn."""
    thu: ThuNgayIn | None = None
    xuat: XuatNgayIn | None = None


@router.post("/ban-nhanh", response_model=OrderDetailOut, status_code=status.HTTP_201_CREATED)
def ban_nhanh(
    body: BanNhanhIn, svc: Service, db: Db, authz: Authz, qsvc: QSvc,
    user: Annotated[User, Depends(require_permission(MODULE, "create"))],
) -> OrderDetailOut:
    return _ban_nhanh(body, svc, db, authz, user, qsvc=qsvc)


@router.post("/don/{order_id}/ban-nhanh", response_model=OrderDetailOut)
def ban_nhanh_don_nhap(
    order_id: int, body: BanNhanhIn, svc: Service, db: Db, authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> OrderDetailOut:
    """Trang Sửa đơn (14/11/2026): đơn nháp có sẵn đi đúng đường của trang Tạo — lưu trọn đơn, chốt, xuất
    hết hàng và/hoặc thu tiền trong một lần bấm."""
    return _ban_nhanh(body, svc, db, authz, user, order=_don_cua(svc, authz, user, order_id))


def _xuat_bang_phieu(db: Session, order, xuat: XuatNgayIn, user: User, phieu_kho, do_dang) -> None:
    """Lập phiếu giao hàng cho đơn vừa chốt rồi (nếu chọn) ghi sổ kho ngay."""
    from ..services.stock_voucher_service import StockVoucherError
    from ..services.giao_hang_hp.phuong_thuc import bao_nguoi_giao_phieu
    from ..services.phieu_giao_hang import PhieuGiaoHangError
    from ..services.phieu_giao_hang.kho import bao_doi
    from .kho_request import get_service as yeu_cau_service
    from .phieu_giao_hang import get_service as giao_service

    svc = giao_service(db)
    try:
        p, req = svc.tu_lap_thuong_mai(
            order, kho_id=xuat.kho_id, actor=user,
            phuong_thuc=xuat.phuong_thuc.model_dump() if xuat.phuong_thuc else None)
        db.commit()
    except PhieuGiaoHangError as e:
        raise do_dang("xuất hàng", e) from None
    if req is None:  # loại Phiếu giao hàng đang bật duyệt: duyệt xong mới có đề nghị để kho ghi sổ
        bao_doi()
        return
    if not tat(GIAO_HANG_HP):
        bao_nguoi_giao_phieu(db, p.id)
    yc = yeu_cau_service(db)
    loi = None
    if xuat.ghi_so:
        try:
            LuotXuatService(db, request_service=yc, voucher_service=phieu_kho).ghi_so_ngay(req=req, actor=user)
        except (DonThuongMaiError, StockVoucherError) as e:
            db.rollback()
            loi = str(e)
    if loi or not xuat.ghi_so:
        yc.thong_bao_yeu_cau_moi(db.get(type(req), req.id))
    bao_doi()
    if loi:
        raise do_dang(f"ghi sổ kho (yêu cầu xuất {req.ma} đã gửi kho)", Exception(loi))


def _ban_nhanh(body: BanNhanhIn, svc: OrderService, db: Session, authz: AuthorizationService, user: User,
               order=None, qsvc: QuotationService | None = None) -> OrderDetailOut:
    from ..models.customer import Customer
    from ..services.ban_hang_cho_thu_chi import bao_hang_cho
    from ..services.order_service import OrderError
    from ..services.stock_voucher_service import StockVoucherError
    from ..services.thanh_pham_khai_bao import ma_don_vi
    from ..services.thuong_mai import ban_nhanh as bn
    from ..services.thuong_mai.luot_xuat import kho_ghi_so_luot_xuat
    from .kho_request import get_service as yeu_cau_service
    from .kho_voucher import get_service as phieu_service
    from .orders import _order_changed

    # Quyền gác ở máy chủ, trước mọi thứ: thu tiền = lập phiếu thu; ghi sổ = ô Lập phiếu của Kho.
    if body.thu is not None and not authz.can(user, "phieu_thu", "create"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Bạn chưa có quyền lập phiếu thu — chọn Thanh toán sau.")
    if body.xuat is not None and body.xuat.ghi_so and not _ghi_so_duoc(db, authz, user, body.xuat.kho_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Bạn chưa có quyền ghi sổ kho này — bỏ chọn ghi sổ để gửi yêu cầu cho kho.")

    # 1) Kiểm hết trước khi ghi dòng đầu tiên.
    if order is not None and body.quotation_id is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Chỉ gắn báo giá lúc tạo đơn mới.")
    quote = _bao_gia_nguon(body, qsvc, authz, user) if qsvc is not None else None
    _kiem_lien_he_truoc(db, body, order)
    pt_cot = None
    phieu = phieu_service(db)
    try:
        if not body.customer_id or db.get(Customer, int(body.customer_id)) is None:
            raise DonThuongMaiError("Chọn khách hàng cho đơn.")
        dong = bn.chuan_dong(db, [ln.model_dump() for ln in body.lines])
        tong = bn.tong_gom_vat(dong)
        if body.thu is not None:
            bn.kiem_thu(bn.ThuNgay(**body.thu.model_dump()), tong)
        if body.xuat is not None:
            bn.kiem_kho(db, body.xuat.kho_id)
            if not tat(GIAO_HANG_HP):
                from ..services.giao_hang_hp import phuong_thuc as pt_svc

                try:
                    pt_cot = pt_svc.kiem(db, body.xuat.phuong_thuc.model_dump() if body.xuat.phuong_thuc else None)
                except pt_svc.PhuongThucLoi as e:
                    raise DonThuongMaiError(str(e)) from None
                if _thieu_dia_chi(body, order, pt_cot):
                    raise DonThuongMaiError("Gõ địa chỉ giao.")
            if body.xuat.ghi_so:
                bn.kiem_ton(phieu.hang, phieu, body.xuat.kho_id, dong,
                            [ma_don_vi(db, d["don_vi_tinh"]) or "" for d in dong],
                            bn.bang_ten_dvt(db))
    except (DonThuongMaiError, DonThuongMaiNotFound) as e:
        db.rollback()
        raise _loi(e) from None

    # 2) Tạo (hoặc lưu trọn đơn nháp có sẵn) + chốt.
    tm = DonThuongMaiService(db, svc.repo, svc.audit)
    co_san = order is not None
    khach_cu = order.customer_id if co_san else None
    try:
        kw = dict(actor=user, customer_id=body.customer_id, lines=[ln.model_dump() for ln in body.lines],
                  deposit_pct=(None if body.thu else body.deposit_pct),
                  deposit_amount=(None if body.thu else body.deposit_amount), ghi_chu=body.ghi_chu)
        order = tm.sua_don(order=order, **kw) if co_san else tm.tao(**kw)
    except (DonThuongMaiError, DonThuongMaiNotFound) as e:
        db.rollback()
        raise _loi(e) from None
    _gan_lien_he(db, order, body, quote, khach_cu)
    db.commit()
    _gan_bao_gia(db, qsvc, quote, order, user)
    scope = _scope(authz, user)

    def _do_dang(buoc: str, e: Exception) -> HTTPException:
        db.rollback()
        _order_changed(order.order_no)
        # `loai` cho giao diện biết đơn đã nằm trong DB (gửi lại là thêm đơn) mà không phải đọc câu chữ.
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail={
            "loai": "don_da_luu", "order_id": order.id, "ma_don": order.order_no,
            "message": f"Đã {'lưu' if co_san else 'tạo'} đơn {order.order_no} nhưng chưa {buoc}: {e}"})

    try:
        svc.confirm(order_id=order.id, actor=user, scope=scope)
    except OrderError as e:
        raise _do_dang("chốt được", e) from None
    bao_hang_cho(db, svc.accounting_repo, actor_id=user.id, order_id=order.id,
                 order_code=order.order_no, coc_moi=body.thu is None)

    # 3) Xuất hết hàng. Bản cài có Phiếu giao hàng thì đơn tự có phiếu đã xác nhận.
    if body.xuat is not None and not module_bi_tat("phieu_giao_hang"):
        _xuat_bang_phieu(db, svc.repo.get_with_lines(order.id), body.xuat, user, phieu, _do_dang)
    elif body.xuat is not None:
        yc = yeu_cau_service(db)
        lx = LuotXuatService(db, request_service=yc, voucher_service=phieu)
        o = svc.repo.get_with_lines(order.id)
        pt_row = None
        try:
            luot, req = lx.tao(order=o, actor=user, kho_id=body.xuat.kho_id,
                               lines=[{"order_line_id": ln.id, "qty": ln.qty} for ln in o.lines])
            if pt_cot is not None:
                pt_row = pt_svc.ghi(db, order_id=o.id, actor=user, cot=pt_cot,
                                    luot_xuat_tm_id=luot.id, ma_lan_xuat=luot.ma)
            db.commit()
        except (DonThuongMaiError, DonThuongMaiNotFound) as e:
            raise _do_dang("xuất hàng", e) from None
        loi_ghi_so = None
        if body.xuat.ghi_so:
            try:
                lx.ghi_so_ngay(req=req, actor=user)
                kho_ghi_so_luot_xuat(db, req.id)
            except (DonThuongMaiError, StockVoucherError) as e:
                db.rollback()
                loi_ghi_so = str(e)
        if loi_ghi_so or not body.xuat.ghi_so:
            yc.thong_bao_yeu_cau_moi(db.get(type(req), req.id))
        if pt_row is not None:
            pt_svc.bao_nguoi_giao(db, pt_row, o)
        if loi_ghi_so:
            raise _do_dang(f"ghi sổ kho (yêu cầu xuất {req.ma} đã gửi kho)", Exception(loi_ghi_so))

    # 4) Thu tiền.
    if body.thu is not None:
        from ..schemas.order import OrderDepositReceiptIn

        try:
            svc.add_deposit_receipt(order_id=order.id, actor=user, scope=scope, payload=OrderDepositReceiptIn(
                receipt_method=body.thu.receipt_method, amount=body.thu.amount,
                company_bank_account_id=body.thu.company_bank_account_id,
                bank_reference=body.thu.bank_reference))
        except OrderError as e:
            raise _do_dang("lập phiếu thu", e) from None

    _order_changed(order.order_no)
    db.expire_all()
    return svc._detail(svc.repo.get_with_lines(order.id))


@router.get("/don/{order_id}/xuat", response_model=XuatHangState)
def xem_xuat(
    order_id: int, svc: Service, db: Db, authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> XuatHangState:
    return _state(db, authz, user, _don_cua(svc, authz, user, order_id))


@router.post("/don/{order_id}/xuat", response_model=XuatHangState, status_code=status.HTTP_201_CREATED)
def xuat_hang(
    order_id: int, body: XuatHangIn, svc: Service, db: Db, authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> XuatHangState:
    from .kho_request import get_service as yeu_cau_service
    from .kho_voucher import get_service as phieu_service

    order = _don_cua(svc, authz, user, order_id)
    if not tat(GIAO_HANG_HP) and not module_bi_tat("phieu_giao_hang"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Đơn này xuất bằng Phiếu giao hàng. Lập phiếu từ đơn rồi xác nhận.")
    if body.ghi_so and not _ghi_so_duoc(db, authz, user, body.kho_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Bạn chưa có quyền ghi sổ kho này — bỏ chọn ghi sổ để gửi yêu cầu cho kho.")
    # Bản cài bật giao hàng kiểu Hà Phương: bắt chọn cách giao, kiểm TRƯỚC khi lập lượt.
    pt_cot = None
    if not tat(GIAO_HANG_HP):
        from ..services.giao_hang_hp import phuong_thuc as pt_svc

        try:
            pt_cot = pt_svc.kiem(db, body.phuong_thuc.model_dump() if body.phuong_thuc else None)
        except pt_svc.PhuongThucLoi as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None
    yc = yeu_cau_service(db)
    lx = LuotXuatService(db, request_service=yc, voucher_service=phieu_service(db))
    pt_row = None
    try:
        luot, req = lx.tao(order=order, actor=user, kho_id=body.kho_id,
                           lines=[d.model_dump() for d in body.lines], ghi_chu=body.ghi_chu)
        if pt_cot is not None:
            pt_row = pt_svc.ghi(db, order_id=order.id, actor=user, cot=pt_cot,
                                luot_xuat_tm_id=luot.id, ma_lan_xuat=luot.ma)
        ghi_thao_tac(db, user, "xuat_hang_thuong_mai", f"order:{order.id}",
                     f"Đơn {order.order_no}. Lần xuất {luot.ma} gửi kho yêu cầu {req.ma}")
        db.commit()
    except (DonThuongMaiError, DonThuongMaiNotFound) as e:
        db.rollback()
        raise _loi(e) from None
    loi_ghi_so = None
    if body.ghi_so:
        from ..services.stock_voucher_service import StockVoucherError
        from ..services.thuong_mai.luot_xuat import kho_ghi_so_luot_xuat

        try:
            lx.ghi_so_ngay(req=req, actor=user)
            kho_ghi_so_luot_xuat(db, req.id)
        except (DonThuongMaiError, StockVoucherError) as e:
            db.rollback()
            loi_ghi_so = str(e)
    if loi_ghi_so or not body.ghi_so:
        # Yêu cầu nằm ở kho chờ lập phiếu ⇒ báo người giữ kho (badge + chuông), SAU commit.
        yc.thong_bao_yeu_cau_moi(db.get(type(req), req.id))
    if pt_row is not None:
        pt_svc.bao_nguoi_giao(db, pt_row, order)
    from .orders import _order_changed

    _order_changed(order.order_no)
    if loi_ghi_so:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail=f"Đã gửi yêu cầu xuất {req.ma} cho kho, nhưng chưa ghi sổ được: {loi_ghi_so}")
    db.expire_all()
    return _state(db, authz, user, svc.repo.get_with_lines(order_id))


# --- Báo giá thương mại (docs/design-ha-phuong-30-11-2026.md phần 3) ------------------------------
# Đọc, gửi khách, ghi kết quả, huỷ, in đi đường chung `/api/quotations/{id}` (cổng theo loại báo giá).
# Ở đây chỉ phần riêng: tạo, sửa nháp, dữ liệu điền sẵn trang Tạo đơn.

class BaoGiaThuongMaiIn(BaseModel):
    customer_id: int
    lines: list[DongThuongMaiIn] = Field(min_length=1)
    valid_until: date | None = None
    terms_text: str | None = Field(None, max_length=5000)
    customer_note: str | None = Field(None, max_length=1000)
    internal_note: str | None = Field(None, max_length=1000)
    # Người liên hệ chọn từ danh bạ khách. Vắng = liên hệ chính (lúc tạo / đổi khách) hoặc giữ người cũ.
    contact_id: int | None = None
    # Địa chỉ giao in lên bản báo giá. Vắng = địa chỉ giao mặc định của khách (lúc tạo / đổi khách) hoặc giữ cũ.
    delivery_address: str | None = Field(None, max_length=500)


class KhungDonOut(BaseModel):
    quotation_id: int
    quote_number: str
    customer_id: int | None
    customer_name: str | None = None
    contact_id: int | None = None
    # Người màn báo giá đang hiện; khách chưa có danh bạ thì chỉ có tên và số, không có `contact_id`.
    contact_name: str | None = None
    contact_phone: str | None = None
    lines: list[DongThuongMaiIn]


def _chi_tiet_bg(qsvc: QuotationService, q, authz: AuthorizationService, user: User):
    from .quotations import _ra

    return _ra(qsvc, q, authz.scope_for(user, MODULE_BG) or "own", authz, user)


def _bg_cua(qsvc: QuotationService, authz: AuthorizationService, user: User, quotation_id: int):
    from ..services.thuong_mai.bao_gia_thuong_mai import la_bao_gia_thuong_mai

    try:
        q = qsvc.get_quotation(quotation_id=quotation_id,
                               scope=authz.scope_for(user, MODULE_BG) or "own", actor=user)
    except (QuotationNotFound, QuotationForbidden):
        q = None
    if q is None or not la_bao_gia_thuong_mai(q):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy báo giá thương mại")
    return q


@router.post("/bao-gia", response_model=QuotationDetailOut, status_code=status.HTTP_201_CREATED)
def tao_bao_gia(
    body: BaoGiaThuongMaiIn, qsvc: QSvc, db: Db, authz: Authz,
    user: Annotated[User, Depends(require_permission(MODULE_BG, "create"))],
) -> QuotationDetailOut:
    from ..services.thuong_mai.bao_gia_thuong_mai import BaoGiaThuongMaiService

    try:
        q = BaoGiaThuongMaiService(qsvc).tao(
            actor=user, customer_id=body.customer_id, lines=[ln.model_dump() for ln in body.lines],
            valid_until=body.valid_until, terms_text=body.terms_text,
            customer_note=body.customer_note, internal_note=body.internal_note,
            **({"contact_id": body.contact_id} if "contact_id" in body.model_fields_set else {}),
            **({"delivery_address": body.delivery_address} if "delivery_address" in body.model_fields_set else {}))
    except (LookupError, ValueError) as e:
        db.rollback()
        raise _loi(e) from None
    _bao_gia_doi(q.quote_number)
    return _chi_tiet_bg(qsvc, q, authz, user)


@router.put("/bao-gia/{quotation_id}", response_model=QuotationDetailOut)
def sua_bao_gia(
    quotation_id: int, body: BaoGiaThuongMaiIn, qsvc: QSvc, db: Db, authz: Authz,
    user: Annotated[User, Depends(require_quyen_bao_gia("update"))],
) -> QuotationDetailOut:
    from ..services.thuong_mai.bao_gia_thuong_mai import BaoGiaThuongMaiService

    q = _bg_cua(qsvc, authz, user, quotation_id)
    try:
        BaoGiaThuongMaiService(qsvc).sua(
            quote=q, actor=user, customer_id=body.customer_id, lines=[ln.model_dump() for ln in body.lines],
            valid_until=body.valid_until, terms_text=body.terms_text,
            customer_note=body.customer_note, internal_note=body.internal_note,
            **({"contact_id": body.contact_id} if "contact_id" in body.model_fields_set else {}),
            **({"delivery_address": body.delivery_address} if "delivery_address" in body.model_fields_set else {}))
    except (LookupError, ValueError) as e:
        db.rollback()
        raise _loi(e) from None
    _bao_gia_doi(q.quote_number)
    return _chi_tiet_bg(qsvc, q, authz, user)


@router.get("/bao-gia/{quotation_id}/khung-don", response_model=KhungDonOut)
def khung_don_tu_bao_gia(
    quotation_id: int, qsvc: QSvc, authz: Authz,
    user: Annotated[User, Depends(require_quyen_bao_gia("read"))],
) -> KhungDonOut:
    """Trang Tạo đơn thương mại mở từ báo giá: khách + các dòng khách đồng ý, đúng giá đã báo."""
    from ..services.thuong_mai.bao_gia_thuong_mai import BaoGiaThuongMaiService

    if not authz.can(user, MODULE, "create"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn không có quyền tạo đơn thương mại")
    q = _bg_cua(qsvc, authz, user, quotation_id)
    try:
        return KhungDonOut(**BaoGiaThuongMaiService(qsvc).khung_don(q))
    except (LookupError, ValueError) as e:
        raise _loi(e) from None


def _bao_gia_doi(ma: str) -> None:
    """Real-time: danh sách báo giá đang mở ở máy người khác tự nạp lại (cùng sự kiện báo giá in ấn)."""
    from ..doi_tuong_nhan import MAN_BAN_HANG
    from ..realtime import hub

    hub.gui({"type": "quote_pending_changed", "code": ma}, quyen=MAN_BAN_HANG)

