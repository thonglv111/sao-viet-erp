"""Schema API Hóa đơn mua (04/12/2026)."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class DongHoaDonIn(BaseModel):
    """Một dòng hoá đơn. Dòng `hang` chỉ cần dòng đợt giao + số lượng (tiền do máy chia); dòng
    `dich_vu` tự khai diễn giải, số lượng, đơn giá, VAT, mục chi."""

    model_config = ConfigDict(extra="forbid")

    kind: str = Field(pattern="^(hang|dich_vu)$")
    purchase_delivery_line_id: int | None = Field(default=None, gt=0)
    qty: float = Field(gt=0, le=1_000_000_000)
    dien_giai: str | None = Field(default=None, max_length=500)
    don_gia: int = Field(default=0, ge=0, le=1_000_000_000_000)
    vat_pct: float = Field(default=0, ge=0, le=100)
    muc_thu_chi_id: int | None = Field(default=None, gt=0)


class HoaDonMuaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_id: int = Field(gt=0)
    invoice_symbol: str | None = Field(default=None, max_length=64)
    invoice_number: str = Field(min_length=1, max_length=64)
    invoice_date: date
    # Bắt buộc, nhưng để `None` lọt qua đây cho service nói rõ thiếu ô nào bằng tiếng Việt.
    tien_truoc_thue_go: int | None = Field(default=None, ge=0, le=1_000_000_000_000)
    tien_thue_go: int | None = Field(default=None, ge=0, le=1_000_000_000_000)
    tong_go: int | None = Field(default=None, ge=0, le=1_000_000_000_000)
    note: str | None = Field(default=None, max_length=500)
    lines: list[DongHoaDonIn] = Field(min_length=1, max_length=500)


class HoaDonMuaPatch(BaseModel):
    """Trường không gửi = giữ nguyên. `lines` có giá trị = thay cả bộ dòng."""

    model_config = ConfigDict(extra="forbid")

    invoice_symbol: str | None = Field(default=None, max_length=64)
    invoice_number: str | None = Field(default=None, min_length=1, max_length=64)
    invoice_date: date | None = None
    tien_truoc_thue_go: int | None = Field(default=None, ge=0, le=1_000_000_000_000)
    tien_thue_go: int | None = Field(default=None, ge=0, le=1_000_000_000_000)
    tong_go: int | None = Field(default=None, ge=0, le=1_000_000_000_000)
    note: str | None = Field(default=None, max_length=500)
    lines: list[DongHoaDonIn] | None = Field(default=None, min_length=1, max_length=500)


class HuyHoaDonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=500)


class DoiChieuOut(BaseModel):
    tien_truoc_thue_dong: int
    tien_thue_dong: int
    tong_dong: int
    tien_truoc_thue_go: int
    tien_thue_go: int
    tong_go: int
    lech_truoc_thue: int
    lech_thue: int
    lech_tong: int
    lech: bool


class PhieuMuaRefOut(BaseModel):
    id: int
    code: str


class HoaDonMuaDauOut(BaseModel):
    id: int
    ma: str | None = None
    supplier_id: int
    supplier_name: str | None = None
    supplier_code: str | None = None
    invoice_symbol: str | None = None
    invoice_number: str
    invoice_date: date
    tien_truoc_thue_go: int
    tien_thue_go: int
    tong_go: int
    status: str
    due_date: date | None = None
    note: str | None = None
    cancel_reason: str | None = None
    cancelled_at: datetime | None = None
    created_by_id: int | None = None
    created_by_name: str | None = None
    created_at: datetime
    updated_at: datetime | None = None
    so_dong_hang: int = 0
    so_dong_dich_vu: int = 0
    phieu_mua: list[PhieuMuaRefOut] = []
    doi_chieu: DoiChieuOut
    lech: bool = False


class DongHoaDonOut(BaseModel):
    id: int
    kind: str
    purchase_delivery_line_id: int | None = None
    purchase_request_id: int | None = None
    phieu_ma: str | None = None
    delivery_id: int | None = None
    dot_seq: int | None = None
    delivery_date: date | None = None
    item_name: str | None = None
    unit: str | None = None
    so_nhan: float | None = None
    dien_giai: str | None = None
    qty: float
    don_gia: int
    vat_pct: float
    tien_truoc_thue: int
    tien_thue: int
    thanh_tien: int
    muc_thu_chi_id: int | None = None


class FileHoaDonOut(BaseModel):
    id: int
    file_name: str
    file_url: str
    file_type: str | None = None
    uploaded_by_name: str | None = None
    uploaded_at: datetime | None = None


class LichSuHoaDonOut(BaseModel):
    action: str
    nhan: str
    detail: str | None = None
    actor_name: str | None = None
    created_at: datetime


class HoaDonMuaOut(HoaDonMuaDauOut):
    canh_bao: list[str] = []
    lines: list[DongHoaDonOut] = []
    files: list[FileHoaDonOut] = []
    lich_su: list[LichSuHoaDonOut] = []


class HoaDonMuaListOut(BaseModel):
    items: list[HoaDonMuaDauOut]
    total: int
    page: int
    size: int
    facets: dict = {}
    # Tổng thanh toán theo hóa đơn (số gõ) của mọi hóa đơn CÒN HIỆU LỰC khớp bộ lọc (không theo trang).
    tong_tien: int = 0


class HangChoHoaDonMuaOut(BaseModel):
    """Một nhà cung cấp trong hàng chờ "Đã nhận chưa có hóa đơn"."""
    supplier_id: int
    supplier_name: str
    so_dot: int
    gia_tri_chua_ghi: int
    ngay_nhan_som_nhat: date | None = None
    dong_dot_ids: list[int]


class DongChuaGhiOut(BaseModel):
    purchase_delivery_line_id: int
    purchase_request_id: int
    phieu_ma: str
    delivery_id: int
    dot_seq: int
    delivery_date: date
    item_name: str
    unit: str
    so_nhan: float
    da_ghi: float
    con_lai: float
    don_gia: int
    #: "m2" ⇒ `don_gia_m2` là giá một mét vuông của dòng sóng đặt (`don_gia` là giá tờ làm tròn để hiện).
    gia_theo: str | None = None
    don_gia_m2: int | None = None
    vat_pct: float
    tien_truoc_thue_goi_y: int
    tien_thue_goi_y: int
    thanh_tien_goi_y: int
