"""Danh mục Giấy & Vật tư khác — DANH MỤC GỐC của mặt hàng (Kho + NCC đều trỏ về đây).

Các danh mục trên một router, cùng sinh từ `routers/catalog_base.make_catalog_router`
(`/giay`, `/vat-tu-in-an`, `/thanh-pham`). Ngoài ra router phơi ba cửa dùng chung:
  · `GET /mat-hang`                      — tìm gộp Giấy + Vật tư khác (picker mặt hàng)
  · `GET /mat-hang/{loai}/{id}/don-vi`   — đơn vị gốc + mọi đơn vị đổi được (dropdown ĐVT)
  · `GET|POST /giay/{id}/versions`       — lịch sử giá giấy

Dependency INLINE để không đụng deps.py.
"""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from ..services.nhat_ky_thao_tac import ghi_thao_tac
from ..db import get_db
from ..deps import (
    CurrentUser, get_authorization_service, require_any_permission, require_permission,
    require_quyen_to,
)
from ..models.user import User
from ..phan_he import THUONG_MAI, tat
from ..repositories.audit_repo import AuditLogRepository
from ..repositories.don_vi_do_repo import DonViDoRepository
from ..repositories.purchase_repo import SupplierRepository
from ..repositories.rbac_repo import RoleRepository
from ..repositories.vat_lieu_kho_repo import VatLieuKhoRepository
from ..schemas.vat_lieu_kho import (
    DonViCuaMatHangOut, DonViNhieuMatHangOut, ThemDonViChuyenDoiIn, GiayGiaVersionIn, GiayGiaVersionRow,
    GiayIn, GiayRow, HangThuongMaiIn, HangThuongMaiRow, ListOut, MatHangRow, ThanhPhamIn,
    ThanhPhamRow, TonTheoKhoRow, VatLieuAnhOut,
    VatTuIn, VatTuRow,
)
from ..services.catalog_base import CatalogError
from ..services.rbac_service import AuthorizationService
from ..services.vat_lieu_kho_service import (
    MotDanhMucVatLieu, VatLieuKhoNotFound, VatLieuKhoService, VatLieuKhoValidationError,
)
from ..storage import get_storage, key_from_url, make_key, url_from_key
from ..tai_len import doc_gioi_han, kiem_anh
from ..services.catalog_excel_specs import (
    GIAY, HANG_THUONG_MAI, HANG_THUONG_MAI_KHONG_GIA, THANH_PHAM, VAT_TU,
)
from .catalog_base import loi_http, make_catalog_router

router = APIRouter(prefix="/api/vat-lieu-kho", tags=["vat-lieu-kho"])

# MỘT MÀN = MỘT QUYỀN. Ba danh mục ở router này là ba màn riêng trong menu nên ba module riêng —
# KHÔNG dùng chung `kho` như trước (kho hàng là chứng từ nhập/xuất + tồn; đây là danh mục khai
# hàng, kèm đơn giá giấy → hai việc khác nhau, thường hai người khác nhau).
MODULE_BY_KIND = {
    "giay": "dm_giay",
    "vat_tu": "dm_vat_tu",
    # Màn danh mục THỨ TƯ trên cùng router — chung bảng `vat_tu_in_an` với "vat_tu", chia nhau
    # bằng `customer_id` (docs/prd-thanh-pham.md §3). Ô quyền riêng vì chủ dự án muốn menu
    # riêng ở Cấu hình danh mục.
    "thanh_pham": "dm_thanh_pham",
    # Hàng thương mại (08/11/2026, chỉ In Hà Phương — phân hệ `thuong_mai`). Cùng bảng, màn thứ ba.
    "hang_thuong_mai": "hang_thuong_mai",
}
MODULE = MODULE_BY_KIND["giay"]   # dùng cho các route giá giấy bên dưới

# Ai ĐỌC được danh mục: người khai (3 module trên) + kho (lập phiếu) + tính giá (dropdown giấy) +
# sản xuất (đổi giấy cùng chủng loại ở lệnh). Rộng vì chỉ là tra cứu; GHI thì đúng module của màn.
_DOC_CHUNG = (
    ("kho", "read"), ("tinh_gia_thanh", "read"), ("san_xuat", "read"),
)


def get_service(db: Annotated[Session, Depends(get_db)]) -> VatLieuKhoService:
    return VatLieuKhoService(
        VatLieuKhoRepository(db), DonViDoRepository(db), AuditLogRepository(db), SupplierRepository(db),
    )


Service = Annotated[VatLieuKhoService, Depends(get_service)]


def thay_gia_giay(db: Session, user: User) -> bool:
    """Giá mua giấy và vật tư khác là giá vốn (L-SX-39): chỉ ô "Xem giá" của danh mục Giấy, hoặc ô xem
    chi tiết giá vốn của Tính giá (thẻ sản phẩm chọn giấy hiện giá từng loại), mới thấy. Vật tư khác
    không có ô Xem giá riêng nên dùng chung điều kiện này (24/12/2026)."""
    authz = AuthorizationService(RoleRepository(db))
    return authz.can(user, MODULE, "view_cost") or authz.can(user, "tinh_gia_thanh", "view_cost")


def _che_gia_giay(svc: MotDanhMucVatLieu, user: User, rows: list) -> None:
    db = svc.audit.db
    if thay_gia_giay(db, user):
        return
    # Công thức giá thường gõ thẳng đơn giá ("so_kem * 62200"). Người mở được màn danh mục thì vẫn thấy vì
    # họ sửa công thức ở đó; người chỉ mượn danh mục để chọn (Tính giá, Kho, Sản xuất) thì không.
    authz = AuthorizationService(RoleRepository(db))
    mo_danh_muc = authz.can(user, MODULE_BY_KIND[svc.kind], "read")
    for r in rows:
        r.don_gia = None
        if hasattr(r, "gia_thi_truong"):
            r.gia_thi_truong = None
        if not mo_danh_muc:
            r.cong_thuc_gia = None


def _giu_gia_giay(svc: MotDanhMucVatLieu, user: User, item_id: int | None, data: dict) -> None:
    """Người không thấy giá vẫn sửa được dòng giấy / vật tư: ô giá bị che gửi lên rỗng thì GIỮ giá cũ
    (tạo mới thì 0), không cho gõ đè giá mình không được xem."""
    if thay_gia_giay(svc.audit.db, user):
        if "don_gia" in data and data["don_gia"] is None:
            data["don_gia"] = 0
        return
    cu = svc.get(item_id) if item_id is not None else None
    data["don_gia"] = float(cu.don_gia or 0) if cu is not None else 0
    if "gia_thi_truong" in data:
        data["gia_thi_truong"] = getattr(cu, "gia_thi_truong", None)


def _mot(kind: str):
    """Provider cho MỘT trong ba danh mục — ghim sẵn `kind` (xem `MotDanhMucVatLieu`)."""
    def provider(db: Annotated[Session, Depends(get_db)]) -> MotDanhMucVatLieu:
        # Hàng thương mại chỉ In Hà Phương có: bản cài không bật `thuong_mai` thì cả màn không tồn
        # tại, kể cả với người đọc qua quyền kho / tính giá ở `_DOC_CHUNG`.
        if kind == "hang_thuong_mai" and tat(THUONG_MAI):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                detail="Phân hệ này không dùng ở bản cài hiện tại")
        return MotDanhMucVatLieu(get_service(db), kind)
    return Annotated[MotDanhMucVatLieu, Depends(provider)]


def _rows_kem_don_vi(svc: MotDanhMucVatLieu, objs: list, RowModel) -> list:
    """Dòng + TÊN đơn vị tính (mã → tên đọc được, 1 truy vấn cho cả trang)."""
    rows = [RowModel.model_validate(o) for o in objs]
    svc.gan_ten_don_vi(rows)
    return rows


def _rows_hang_thuong_mai(svc: MotDanhMucVatLieu, objs: list, RowModel) -> list:
    """Dòng + tên đơn vị + TỒN cộng mọi kho theo đơn vị gốc (cột Tồn, 09/11/2026) — một truy vấn mỗi
    thứ cho cả trang."""
    rows = _rows_kem_don_vi(svc, objs, RowModel)
    svc.gan_ton_theo_dvt(rows)
    svc.gan_gia_nhap_cuoi(rows)
    return rows


def _rows_thanh_pham(svc: MotDanhMucVatLieu, objs: list, RowModel) -> list:
    """Dòng + tên đơn vị + NGUỒN GỐC (số đơn, mã/tên khách đặt lần đầu) — mỗi thứ một truy vấn
    cho cả trang. Bảng chỉ lưu id; không dịch ra thì màn chẳng có gì để hiện."""
    rows = _rows_kem_don_vi(svc, objs, RowModel)
    svc.gan_nguon_goc_thanh_pham(rows)
    return rows



def _khai(kind: str, InModel, RowModel, path: str, *, kem_don_vi: bool | str, enable_clone: bool = False,
          excel_spec=None, loc_them: dict | None = None, dem_them: dict | None = None,
          che_tien=None, giu_tien=None):
    mod = MODULE_BY_KIND[kind]
    make_catalog_router(
        router, goc=f"/{path}", ten=kind, ServiceDep=_mot(kind), module=mod,
        doc=require_any_permission((mod, "read"), *_DOC_CHUNG),
        InModel=InModel, RowModel=RowModel,
        # Phong bì phân trang GẮN ĐÚNG kiểu dòng của danh mục này → OpenAPI ra `GiayRow[]` chứ
        # không phải `any[]` (xem `schemas/vat_lieu_kho.ListOut`).
        ListModel=ListOut[RowModel],
        dung_rows=(
            (lambda svc, objs: _rows_thanh_pham(svc, objs, RowModel))
            if kem_don_vi == "khach"
            else (lambda svc, objs: _rows_hang_thuong_mai(svc, objs, RowModel))
            if kem_don_vi == "ton"
            else (lambda svc, objs: _rows_kem_don_vi(svc, objs, RowModel)) if kem_don_vi
            else None
        ),
        # Không mở `/ma-goi-y`: mã ở ba danh mục này là chữ có nghĩa (`COUCHE`, `MUC-CMYK`,
        # `COUCHE-300-65x86`), không phải một dãy số ⇒ không có "mã kế tiếp" nào đúng.
        enable_clone=enable_clone,
        excel_spec=excel_spec,
        # Thanh lọc chung (06/10/2026): kỳ Ngày tạo + điều kiện riêng của từng danh mục.
        co_ky=True,
        loc_them=loc_them,
        dem_them=dem_them,
        che_tien=che_tien,
        giu_tien=giu_tien,
    )


# Đơn vị giá: lọc + đếm theo mã đơn vị, nhãn = tên đơn vị (repo tra danh mục Đơn vị).
_DON_VI_GIA = {"loc_them": {"don_vi_gia": str}, "dem_them": {"don_vi_gia": "don_vi_gia"}}
# Giấy lọc thêm theo LOẠI Giấy/Sóng (mg 0426) — nhãn do repo (`nhan_cot`).
_khai("giay", GiayIn, GiayRow, "giay", kem_don_vi=True, enable_clone=True, excel_spec=GIAY,
      loc_them={**_DON_VI_GIA["loc_them"], "loai": str},
      dem_them={**_DON_VI_GIA["dem_them"], "loai": "loai"},
      che_tien=_che_gia_giay, giu_tien=_giu_gia_giay)
_khai("vat_tu", VatTuIn, VatTuRow, "vat-tu-in-an", kem_don_vi=True, enable_clone=True,
      excel_spec=VAT_TU, che_tien=_che_gia_giay, giu_tien=_giu_gia_giay, **_DON_VI_GIA)
# Thành phẩm: CÙNG nền CRUD, nhưng `VatLieuKhoService._chan_tao_tay` / `_chan_go_tay` chặn tạo/xoá — dòng ở
# đây chỉ do `OrderService.confirm()` sinh ra (docs/prd-thanh-pham.md L1, L5). Không nhân bản được
# vì cùng lý do: đây không phải danh mục khai tay.
def _thay_gia_ban(db: Session, user: User) -> bool:
    return AuthorizationService(RoleRepository(db)).can(user, "hang_thuong_mai", "view_cost")


def _che_gia_ban(svc: MotDanhMucVatLieu, user: User, rows: list) -> None:
    if not _thay_gia_ban(svc.audit.db, user):
        for r in rows:
            r.gia_ban_theo_dvt = None
            r.gia_nhap_gan_nhat = None


def _giu_gia_ban(svc: MotDanhMucVatLieu, user: User, item_id: int | None, data: dict) -> None:
    """Không có ô Xem giá thì không gõ đè được giá bán: tạo mới để trống, sửa thì giữ giá cũ."""
    if _thay_gia_ban(svc.audit.db, user):
        return
    if item_id is None:
        data.pop("gia_ban_theo_dvt", None)
    else:
        data["gia_ban_theo_dvt"] = svc.get(item_id).gia_ban_theo_dvt


def _excel_hang_thuong_mai(svc: MotDanhMucVatLieu, user: User):
    """Excel Hàng thương mại (13/11/2026): có ô Xem giá thì file mang cột Giá bán, không thì không."""
    return HANG_THUONG_MAI if _thay_gia_ban(svc.audit.db, user) else HANG_THUONG_MAI_KHONG_GIA


_khai("hang_thuong_mai", HangThuongMaiIn, HangThuongMaiRow, "hang-thuong-mai", kem_don_vi="ton",
      enable_clone=True, excel_spec=_excel_hang_thuong_mai,
      che_tien=_che_gia_ban, giu_tien=_giu_gia_ban, **_DON_VI_GIA)


@router.get("/hang-thuong-mai/{item_id}/ton-theo-kho", response_model=list[TonTheoKhoRow],
            name="ton_theo_kho_hang_thuong_mai")
def ton_theo_kho_hang_thuong_mai(
    item_id: int,
    svc: _mot("hang_thuong_mai"),
    _: Annotated[User, Depends(require_any_permission(("hang_thuong_mai", "read"), *_DOC_CHUNG))],
) -> list[TonTheoKhoRow]:
    """Tab Tồn theo kho của ngăn Hàng thương mại: tồn từng kho, mỗi đơn vị một dòng. Không có tiền."""
    try:
        return [TonTheoKhoRow(**d) for d in svc.ton_theo_kho(item_id)]
    except VatLieuKhoNotFound as e:
        raise loi_http(e) from None
_khai("thanh_pham", ThanhPhamIn, ThanhPhamRow, "thanh-pham", kem_don_vi="khach",
      excel_spec=THANH_PHAM,
      # Khách đặt lần đầu (vết `customer_id`) — tham số mang tên chung với màn Khuôn.
      loc_them={"khach_hang_id": int}, dem_them={"khach_hang_id": "customer_id"})


# -- MẶT HÀNG GỐC: hai cửa Kho + NCC dùng để chọn hàng và chọn đơn vị --
#
# Quyền rộng hơn CRUD: người lập đề nghị kho/YCMH và người khai bảng giá NCC đều phải CHỌN được
# mặt hàng, nhưng không được sửa danh mục. Chỉ trả mã · tên · đơn vị — không có giá.
_O_HANG_SAN_XUAT = (
    ("dm_giay", "read"), ("dm_vat_tu", "read"), ("kho", "read"), ("thu_mua", "read"),
    ("yeu_cau_mua_hang", "read"), ("tinh_gia_thanh", "read"), ("san_xuat", "read"))
_doc_mat_hang = require_quyen_to("read", *_O_HANG_SAN_XUAT, ("hang_thuong_mai", "read"))


def _nhom_hang_duoc_xem(db: Session, user: User) -> tuple[bool, bool]:
    """`(hàng sản xuất, hàng thương mại)` người này được thấy trong ô chọn mặt hàng (13/11/2026).

    Hàng thương mại chỉ người có Xem ở màn Hàng thương mại. Hàng sản xuất cho người có một trong các ô
    phía sản xuất / kho / mua như trước, hoặc một dòng quyền theo tổ."""
    from ..services.quyen_to import quyen_to_cua

    authz = AuthorizationService(RoleRepository(db))
    san_xuat = any(authz.can(user, k, a) for k, a in _O_HANG_SAN_XUAT) or quyen_to_cua(db, user).co_viec("read")
    return san_xuat, authz.can(user, "hang_thuong_mai", "read")


@router.get("/kiem-ma", name="kiem_ma_vat_lieu")
def kiem_ma_vat_lieu(
    svc: Service,
    user: CurrentUser,
    authz: Annotated[AuthorizationService, Depends(get_authorization_service)],
    ma: str,
    loai: Literal["giay", "vat_tu"],
    id: int | None = None,
) -> dict:
    """Mã đã dùng chưa — hỏi lúc gõ ô Mã của form Giấy / Vật tư khác (cả thêm lẫn sửa). Trả
    `{trung, thong_bao}`; `thong_bao` là đúng câu máy chủ sẽ báo khi lưu. `id` = dòng đang sửa."""
    if not authz.can(user, MODULE_BY_KIND[loai], "read"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Bạn không có quyền xem danh mục này.")
    try:
        cau = svc.kiem_ma(loai, ma, id)
    except CatalogError as e:
        raise loi_http(e)
    return {"trung": cau is not None, "thong_bao": cau}


@router.get("/mat-hang", response_model=list[MatHangRow], name="tim_mat_hang")
def tim_mat_hang(
    svc: Service,
    user: Annotated[User, Depends(_doc_mat_hang)],
    db: Annotated[Session, Depends(get_db)],
    q: str | None = Query(default=None),
    # Trần 2000: ô chọn vật tư ở Tồn kho nạp cả danh mục một lần để lọc gần đúng (bỏ dấu) tại chỗ.
    size: int = Query(default=20, ge=1, le=2000),
    chi_co_nha_cung_cap: bool = Query(default=False),
    gom_khuon: bool = Query(default=False, description="Ô chọn hàng của Kho: gộp cả khuôn"),
) -> list[MatHangRow]:
    """Tìm gộp Giấy + Vật tư khác. Thay `GET /api/kho/de-nghi/vat-tu` (đọc bảng `materials` cũ)."""
    san_xuat, thuong_mai = _nhom_hang_duoc_xem(db, user)
    return [
        MatHangRow(**r)
        for r in svc.tim_mat_hang(q=q, size=size, chi_co_nha_cung_cap=chi_co_nha_cung_cap,
                                  gom_san_xuat=san_xuat, gom_thuong_mai=thuong_mai, gom_khuon=gom_khuon)
    ]


@router.get("/mat-hang/{hang_loai}/{hang_id}/don-vi", response_model=DonViCuaMatHangOut,
            name="don_vi_cua_mat_hang")
def don_vi_cua_mat_hang(
    hang_loai: str,
    hang_id: int,
    svc: Service,
    _: Annotated[User, Depends(_doc_mat_hang)],
    db: Annotated[Session, Depends(get_db)],
    goc: Annotated[str | None, Query(max_length=16, description=(
        "Giấy: đơn vị gốc của dòng (to ⇒ chỉ họ tờ; đơn vị khác ⇒ họ của nó). Bỏ trống ⇒ gộp họ tờ "
        "+ họ đơn vị giá, mỗi dòng `ds` kèm `goc`/`goc_ten`"))] = None,
) -> DonViCuaMatHangOut:
    """Đơn vị gốc + mọi đơn vị đổi được với nó, TÍNH THEO CHÍNH MẶT HÀNG.

    Giấy KHÔNG còn dạng cuộn/tờ: tờ và kg không quy đổi, mỗi họ một gốc — không gửi `goc` thì dropdown
    cho chọn cả hai họ. Hoá chất chỉ khai kg thì chỉ thấy kg/g/tấn. Chưa khai đơn vị gốc → `ds` rỗng
    kèm `ly_do` để UI khoá ô và chỉ đường về danh mục.
    """
    try:
        ra = DonViCuaMatHangOut(**svc.don_vi_cua_mat_hang(
            hang_loai, hang_id, goc=(goc or "").strip().lower() or None))
    except (VatLieuKhoNotFound, VatLieuKhoValidationError) as e:
        raise loi_http(e) from None
    return ra


@router.post("/mat-hang/{hang_loai}/{hang_id}/don-vi-chuyen-doi", response_model=DonViCuaMatHangOut,
             name="them_don_vi_chuyen_doi")
def them_don_vi_chuyen_doi(
    hang_loai: str,
    hang_id: int,
    payload: ThemDonViChuyenDoiIn,
    svc: Service,
    user: CurrentUser,
    authz: Annotated[AuthorizationService, Depends(get_authorization_service)],
) -> DonViCuaMatHangOut:
    """Thêm một dòng bảng Đơn vị chuyển đổi của mặt hàng ngay từ ô ĐVT của đơn mua (spec 2026-12-15 §6).

    Cùng quyền sửa danh mục của màn đó (`dm_vat_tu:update` cho Vật tư khác), vì đây là sửa danh mục. Người chỉ
    có quyền Mua hàng nhận 403 và ô ĐVT hiện câu nhờ người quản lý danh mục."""
    modul = MODULE_BY_KIND.get(hang_loai)
    if modul is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Loại mặt hàng không hợp lệ.")
    if not authz.can(user, modul, "update"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bạn không có quyền sửa danh mục mặt hàng này.")
    try:
        return DonViCuaMatHangOut(**svc.them_don_vi_chuyen_doi(
            hang_loai, hang_id, payload.don_vi, payload.ty_le, actor=user.id))
    except CatalogError as e:
        raise loi_http(e) from None


@router.get("/mat-hang/don-vi-lo", response_model=DonViNhieuMatHangOut,
            name="don_vi_nhieu_mat_hang")
def don_vi_nhieu_mat_hang(
    svc: Service,
    _: Annotated[User, Depends(_doc_mat_hang)],
    db: Annotated[Session, Depends(get_db)],
    cap: str = Query(default="", max_length=8000,
                     description="Các cặp `hang_loai:hang_id` cách nhau dấu phẩy"),
) -> DonViNhieuMatHangOut:
    """Như `/mat-hang/{hang_loai}/{hang_id}/don-vi` cho NHIỀU mặt hàng một lượt.

    Form có nhiều dòng vật tư (bảng giá NCC, yêu cầu mua hàng) từng gọi cửa lẻ cho TỪNG dòng: bảng
    giá 23 dòng là 23 request, mỗi request đọc lại cả bảng đơn vị + bảng cặp quy đổi. Món không
    tồn tại / cặp sai cú pháp thì vắng mặt trong `items` — bên gọi tự báo "không tải được".
    """
    caps: set[tuple[str, int]] = set()
    for manh in cap.split(","):
        loai, _sep, so = manh.strip().partition(":")
        if loai and so.isdigit():
            caps.add((loai, int(so)))
    if len(caps) > 500:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Tối đa 500 mặt hàng một lượt.")
    items = [DonViCuaMatHangOut(**r) for r in svc.don_vi_nhieu_mat_hang(caps).values()]
    return DonViNhieuMatHangOut(items=items)


# -- Phiên bản giá giấy (lịch sử) — route custom, KHÔNG theo khuôn danh mục --
@router.get("/giay/{giay_id}/versions", response_model=list[GiayGiaVersionRow],
            name="list_giay_versions")
def list_giay_versions(
    giay_id: int,
    svc: Service,
    # Lịch sử giá chỉ có giá — đọc được danh mục mà không có ô Xem giá thì không mở (L-SX-39).
    _: Annotated[User, Depends(require_permission(MODULE, "view_cost"))],
) -> list[GiayGiaVersionRow]:
    try:
        rows = svc.list_giay_versions(giay_id)
    except VatLieuKhoNotFound as e:
        raise loi_http(e) from None
    return [GiayGiaVersionRow.model_validate(r) for r in rows]


@router.post("/giay/{giay_id}/versions", response_model=GiayGiaVersionRow,
             status_code=status.HTTP_201_CREATED, name="add_giay_version")
def add_giay_version(
    giay_id: int,
    payload: GiayGiaVersionIn,
    svc: Service,
    user: Annotated[User, Depends(require_permission(MODULE, "update"))],
) -> GiayGiaVersionRow:
    try:
        v = svc.add_giay_version(giay_id, payload.model_dump(), created_by=user.id)
    except (VatLieuKhoNotFound, VatLieuKhoValidationError) as e:
        raise loi_http(e) from None
    return GiayGiaVersionRow.model_validate(v)


# -- Ảnh minh hoạ mặt hàng (chỉ giấy / vật tư khác) — upload lúc LẬP PHIẾU NHẬP kho --
#
# Ảnh là master-data của mặt hàng nhưng chụp lúc NHẬP HÀNG, nên cho cả người LẬP PHIẾU KHO
# (`kho` create) lẫn người sửa DANH MỤC (`dm_giay`/`dm_vat_tu` update) gắn/đổi/gỡ. `loai` là path
# param nên kiểm quyền THỦ CÔNG. Lưu qua kho file, prefix `materials/` (không có trong
# `_PREFIX_PERMISSION` ⇒ chỉ cần đăng nhập là xem ở màn nội bộ); trang QR serve lại bằng token.
_MAX_ANH_BYTES = 5 * 1024 * 1024  # 5 MB — ảnh minh hoạ, không cần lớn hơn


def _guard_anh(loai: str, user: User, authz: AuthorizationService) -> None:
    if loai not in ("giay", "vat_tu"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Loại mặt hàng không nhận ảnh.")
    if not (authz.can(user, "kho", "create") or authz.can(user, MODULE_BY_KIND[loai], "update")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bạn không có quyền sửa ảnh mặt hàng này.")


@router.post("/{loai}/{item_id}/anh", response_model=VatLieuAnhOut, name="set_vat_lieu_anh")
def set_vat_lieu_anh(
    loai: str, item_id: int, svc: Service, user: CurrentUser,
    authz: Annotated[AuthorizationService, Depends(get_authorization_service)],
    file: UploadFile = File(...),
) -> VatLieuAnhOut:
    _guard_anh(loai, user, authz)
    # Chỉ ảnh raster — SVG bị chặn: ảnh này còn được phục vụ CÔNG KHAI ở trang quét QR
    # (`public_scan.py`), một SVG chèn script mở thẳng là chạy cùng origin với app.
    kiem_anh(file.content_type, file.filename)
    data = doc_gioi_han(file, _MAX_ANH_BYTES, ten="Ảnh", loi_rong="Tệp rỗng.")
    try:
        obj = svc.get(loai, item_id)
    except VatLieuKhoNotFound as e:
        raise loi_http(e) from None
    old_key = key_from_url(getattr(obj, "anh_url", None))
    key, _name = make_key("materials", f"{loai}-{item_id}", file.filename)
    get_storage().save(key, data, file.content_type)
    svc.set_anh(loai, item_id, url_from_key(key))
    ghi_thao_tac(svc.repo.db, user, "vat_tu_anh_dat", f"{loai}:{item_id}", f"Ảnh của {obj.ten}", commit=True)
    if old_key and old_key != key:
        try:
            get_storage().delete(old_key)   # ảnh cũ mồ côi không được chặn thao tác chính
        except Exception:
            pass
    return VatLieuAnhOut(anh_url=url_from_key(key))


@router.delete("/{loai}/{item_id}/anh", response_model=VatLieuAnhOut, name="clear_vat_lieu_anh")
def clear_vat_lieu_anh(
    loai: str, item_id: int, svc: Service, user: CurrentUser,
    authz: Annotated[AuthorizationService, Depends(get_authorization_service)],
) -> VatLieuAnhOut:
    _guard_anh(loai, user, authz)
    try:
        obj = svc.get(loai, item_id)
    except VatLieuKhoNotFound as e:
        raise loi_http(e) from None
    old_key = key_from_url(getattr(obj, "anh_url", None))
    svc.set_anh(loai, item_id, None)
    ghi_thao_tac(svc.repo.db, user, "vat_tu_anh_go", f"{loai}:{item_id}", f"Ảnh của {obj.ten}", commit=True)
    if old_key:
        try:
            get_storage().delete(old_key)
        except Exception:
            pass
    return VatLieuAnhOut(anh_url=None)
