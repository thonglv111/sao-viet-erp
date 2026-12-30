"""Pydantic schemas — Danh mục Giấy & Vật tư (chủng loại giấy / giấy / vật tư in ấn)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

from .loc_danh_muc import DemDieuKien

RowT = TypeVar("RowT")


# ---- Phiên bản giá giấy (lịch sử) ----
class GiayGiaVersionIn(BaseModel):
    ngay_hieu_luc: date | None = None
    kho_dai: int = Field(default=0, ge=0)
    kho_rong: int = Field(default=0, ge=0)
    gsm: int | None = None
    caliper_micron: int | None = None
    tho: str | None = None
    don_vi_gia: str = "kg"
    don_gia: float = Field(default=0, ge=0)
    gia_thi_truong: float | None = None
    ghi_chu: str | None = None


class GiayGiaVersionRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    giay_id: int
    version_no: int
    ngay_hieu_luc: date | None = None
    is_current: bool
    kho_dai: int
    kho_rong: int
    gsm: int | None = None
    caliper_micron: int | None = None
    tho: str | None = None
    don_vi_gia: str
    don_gia: float
    gia_thi_truong: float | None = None
    ghi_chu: str | None = None
    created_at: datetime | None = None


# ---- Giấy ----
class GiayIn(BaseModel):
    ma: str = Field(min_length=1, max_length=50)
    ten: str = Field(min_length=1, max_length=150)
    gsm: int | None = Field(default=None, gt=0)   # không bắt buộc (mg 0475)
    # Loại Giấy / Sóng (mg 0426) — luật "tối đa 1 mỗi loại" ở tính giá + lệnh bám vào đây.
    loai: Literal["giay", "song"] = "giay"
    caliper_micron: int | None = None
    tho: str | None = None
    # Mã đơn vị trong `don_vi_do`. None/"" = chưa chọn — KHÔNG mặc định "kg" nữa: đơn vị gốc quyết
    # định cách cộng tồn kho, điền hộ một lần là sai vĩnh viễn mà không ai để ý.
    don_vi_gia: str | None = None
    # Đơn vị khai thêm ngoài ĐVT chính (mg 0390). Vắng = không đụng; [] / None = chỉ ĐVT chính.
    don_vi_them: list[str] | None = None
    # Giấy KHÔNG có tỷ lệ (luật 24/10): gửi khác rỗng ⇒ 422. Có ở đây để câu lỗi nói đúng chuyện.
    ty_le_them: dict[str, Any] | None = None
    # None = ô giá bị che (người sửa không có ô Xem giá) — router giữ giá cũ (L-SX-39).
    don_gia: float | None = Field(default=0, ge=0)
    gia_thi_truong: float | None = None
    kho_tinh_gia: bool = True
    ghi_chu: str | None = None
    cong_thuc_gia: str | None = None
    active: bool = True


class GiayRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ma: str
    ten: str
    gsm: int | None = None
    loai: str = "giay"
    caliper_micron: int | None = None
    tho: str | None = None
    don_vi_gia: str | None = None
    # Đơn vị khai thêm ngoài ĐVT chính (mg 0390) — mỗi đơn vị một nhóm quy đổi, không cùng nhóm.
    don_vi_them: list[str] | None = None
    ty_le_them: dict[str, float] | None = None
    # Tên đơn vị để BẢNG đọc được ("bản kẽm" thay vì mã `kem`) — router gán, không có trong DB.
    don_vi_ten: str | None = None
    # None = người xem không có ô Xem giá (máy chủ che, L-SX-39).
    don_gia: float | None = None
    gia_thi_truong: float | None = None
    kho_tinh_gia: bool
    ghi_chu: str | None = None
    version_no: int = 1
    cong_thuc_gia: str | None = None
    active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---- Vật tư in ấn (phẳng: mã · tên · ĐVT · giá · ghi chú) ----
class VatTuChipIn(BaseModel):
    ma: str | None = None            # vắng = máy sinh từ `ten`; có = chip cũ, GIỮ mã (công thức trỏ vào)
    ten: str = Field(min_length=1, max_length=80)
    don_vi: str | None = Field(default=None, max_length=24)


class VatTuChipRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ma: str
    ten: str
    don_vi: str | None = None


class VatTuIn(BaseModel):
    ma: str = Field(min_length=1, max_length=50)
    ten: str = Field(min_length=1, max_length=150)
    don_vi_gia: str | None = None
    # Đơn vị khai thêm ngoài ĐVT chính (mg 0390). Vắng = không đụng; [] / None = chỉ ĐVT chính.
    don_vi_them: list[str] | None = None
    # Tỷ lệ đơn vị chuyển đổi `{mã đơn vị: tỷ lệ}` (mg 0528): 1 đơn vị đó = bao nhiêu ĐVT chính. Vắng = không đụng.
    ty_le_them: dict[str, Any] | None = None
    # None = ô giá bị che, router giữ giá cũ — cùng luật với Giấy (24/12/2026).
    don_gia: float | None = Field(default=0, ge=0)
    ghi_chu: str | None = None
    cong_thuc_gia: str | None = None
    cong_thuc_dinh_muc: str | None = None
    chips: list[VatTuChipIn] | None = None       # None/vắng = không đụng chip hiện có
    # Ô công thức tính lượng ĐÃ GỠ khỏi Vật tư khác (mg `0274`) — định mức nay khai theo
    # TỪNG DÒNG vật tư của đầu việc trong công đoạn. Schema Giấy ở trên GIỮ NGUYÊN.
    active: bool = True


class VatTuRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ma: str
    ten: str
    don_vi_gia: str | None = None
    # Đơn vị khai thêm ngoài ĐVT chính (mg 0390) — mỗi đơn vị một nhóm quy đổi, không cùng nhóm.
    don_vi_them: list[str] | None = None
    ty_le_them: dict[str, float] | None = None
    # Tên đơn vị cho BẢNG đọc được — router gán, không có trong DB.
    don_vi_ten: str | None = None
    # None = người xem không được xem giá (máy chủ che, như Giấy).
    don_gia: float | None = None
    ghi_chu: str | None = None
    cong_thuc_gia: str | None = None
    cong_thuc_dinh_muc: str | None = None
    chips: list[VatTuChipRow] = Field(default_factory=list)
    active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ThanhPhamIn(BaseModel):
    """Ô khai của màn Thành phẩm (docs/prd-thanh-pham.md L5).

    `customer_id` BẮT BUỘC về nghiệp vụ — nhưng để `None` được ở đây để `VatLieuKhoService.
    _validate` ra câu lỗi tiếng Việt đọc được, thay vì 422 khô của Pydantic.

    `ma` chỉ dùng lúc TẠO. Sửa thì `_ThanhPhamRepo.update` gỡ nó ra: mã đã nằm trong lô tồn và
    phiếu đã ghi sổ.
    """

    ma: str = Field(min_length=1, max_length=50)
    ten: str = Field(min_length=1, max_length=150)
    customer_id: int | None = None
    don_vi_gia: str | None = None
    ghi_chu: str | None = None
    active: bool = True


class ThanhPhamRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ma: str
    ten: str
    don_vi_gia: str | None = None
    # Tên đơn vị cho BẢNG đọc được — router gán, không có trong DB (như `VatTuRow`).
    don_vi_ten: str | None = None
    ghi_chu: str | None = None
    # KHÁCH ĐẶT LẦN ĐẦU — từ mg 0228 chỉ còn là vết nguồn gốc, không phải chủ. `customer_ma` /
    # `customer_ten` do service gán (`gan_nguon_goc_thanh_pham`), không có trong bảng này.
    customer_id: int | None = None
    customer_ma: str | None = None
    customer_ten: str | None = None
    # Đơn ĐẦU TIÊN đặt món này — tra nguồn gốc, KHÔNG phải khoá định danh (xem mg 0204).
    # `order_no` do service gán: id trần không nói gì với người đọc.
    order_id: int | None = None
    order_no: str | None = None
    order_line_id: int | None = None
    # Ảnh minh hoạ — kho gắn lúc lập phiếu nhập (đường `/vat_tu/{id}/anh`, thành phẩm với kho LÀ
    # "vat_tu"). Màn danh mục chỉ XEM.
    anh_url: str | None = None
    active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class HangThuongMaiIn(BaseModel):
    """Ô khai màn Hàng thương mại (chỉ In Hà Phương). Giá bán theo từng ĐVT, không quy đổi."""
    ma: str = Field(min_length=1, max_length=50)
    ten: str = Field(min_length=1, max_length=150)
    don_vi_gia: str | None = None
    don_vi_them: list[str] | None = None
    # `{ma_dvt: giá}`. Vắng = không đụng. Người không có ô Xem giá gửi lên thì máy chủ giữ giá cũ.
    gia_ban_theo_dvt: dict[str, float | None] | None = None
    ghi_chu: str | None = None
    active: bool = True


class HangThuongMaiRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ma: str
    ten: str
    don_vi_gia: str | None = None
    don_vi_them: list[str] | None = None
    don_vi_ten: str | None = None
    # Tiền: router xoá (None) khi người xem không có ô Xem giá của Hàng thương mại.
    gia_ban_theo_dvt: dict[str, int] | None = None
    # Tồn cộng mọi kho theo đơn vị gốc của lô (09/11/2026, cột Tồn) — service gắn khi dựng trang, không
    # phải cột bảng. Không phải tiền nên không gác Xem giá.
    ton_theo_dvt: dict[str, float] | None = None
    # Đơn giá của lô nhập mới nhất theo đơn vị gốc (ngăn chi tiết, 09/11/2026) — service gắn. Là giá vốn
    # nên router che cùng giá bán khi thiếu ô Xem giá.
    gia_nhap_gan_nhat: dict[str, float] | None = None
    ghi_chu: str | None = None
    anh_url: str | None = None
    active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TonTheoKhoRow(BaseModel):
    """Một dòng tab Tồn theo kho của Hàng thương mại: tồn một đơn vị ở một kho."""
    kho_id: int
    kho_ma: str
    kho_ten: str
    don_vi: str
    sl: float


class ListOut(BaseModel, Generic[RowT]):
    """Phong bì phân trang dùng chung cho CẢ BA danh mục ở router `vat_lieu_kho`.

    GENERIC chứ không `items: list` trần: các đường (`/giay` · `/vat-tu-in-an` ·
    `/thanh-pham`) trả ba kiểu dòng khác nhau, khai trần thì OpenAPI mất kiểu và client sinh
    ra `any[]`. Router dùng `ListOut[GiayRow]`, `ListOut[VatTuRow]`…
    """

    items: list[RowT]
    total: int
    page: int
    size: int
    # Giá trị + số đếm của từng điều kiện lọc (thanh lọc chung) — xem `schemas/loc_danh_muc`.
    dem: DemDieuKien = {}


class VatLieuAnhOut(BaseModel):
    """Kết quả gắn/gỡ ảnh minh hoạ — đường ảnh sau thao tác (None = đã gỡ)."""
    anh_url: str | None = None


# ---- MẶT HÀNG GỐC: cửa dùng chung cho Kho + NCC ----
class MatHangRow(BaseModel):
    """1 dòng trong picker mặt hàng — gộp Giấy + Vật tư khác."""
    hang_loai: str            # 'giay' | 'vat_tu'
    hang_id: int
    nhom: str                 # nhãn hiện trên chip ("Giấy" / "Vật tư khác")
    ma: str
    ten: str
    don_vi_goc: str | None = None
    dinh_luong: int | None = None   # gsm — chỉ giấy


class DonViDungDuocRow(BaseModel):
    ma: str
    ten: str
    # `he_so`: 1 đơn-vị-gốc = he_so <đơn vị này>. `he_so_ve_goc`: chiều ngược, dùng khi quy số
    # người dùng nhập về đơn vị gốc để cộng tồn. Trả cả hai để nơi gọi khỏi tự nghịch đảo.
    he_so: float
    he_so_ve_goc: float
    la_goc: bool
    dien_giai: str
    # Giấy (dropdown gộp họ tờ + họ đơn vị giá): đơn vị gốc của HỌ dòng này ("to" / "kg"…) + tên.
    # Hàng khác / giấy đã chọn một họ: None.
    goc: str | None = None
    goc_ten: str | None = None
    # Hệ số này đến từ đâu (spec 2026-12-15 §4): "goc" · "cap_chung" (module Đơn vị và quy đổi) · "mat_hang"
    # (bảng Đơn vị chuyển đổi của mặt hàng). `ty_le_danh_muc`: tỷ lệ khai ở danh mục, chỉ dòng "mat_hang".
    nguon: str | None = None
    ty_le_danh_muc: float | None = None


class DonViCuaMatHangOut(BaseModel):
    hang_loai: str
    hang_id: int
    ma: str
    ten: str
    don_vi_goc: str | None = None
    don_vi_goc_ten: str | None = None
    ds: list[DonViDungDuocRow] = []
    # Vì sao danh sách rỗng — UI hiện nguyên câu này thay vì im lặng khoá ô.
    ly_do: str | None = None


class ThemDonViChuyenDoiIn(BaseModel):
    """Thêm một dòng của bảng Đơn vị chuyển đổi ngay từ ô ĐVT của đơn mua (spec 2026-12-15 §6)."""
    don_vi: str = Field(min_length=1, max_length=50)
    ty_le: float = Field(gt=0)


class DonViNhieuMatHangOut(BaseModel):
    items: list[DonViCuaMatHangOut] = []
