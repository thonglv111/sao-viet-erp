"""Schema Hóa đơn bán (chứng từ bán, 04/12/2026).

Người ghi / người huỷ không có trong schema nhập: máy chủ gán từ tài khoản. Tiền dòng `hang` do máy
chủ tính; người ghi chỉ gửi số lượng và (tuỳ chọn) đơn giá.
"""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class DongIn(BaseModel):
    kind: str = Field(pattern="^(hang|khac)$")
    order_id: int = Field(gt=0)
    # kind = hang: dòng đơn + đúng một lượt (chuyến giao hoặc lượt xuất thương mại).
    order_line_id: int | None = Field(default=None, gt=0)
    delivery_trip_id: int | None = Field(default=None, gt=0)
    luot_xuat_tm_id: int | None = Field(default=None, gt=0)
    qty: int | None = Field(default=None, gt=0)
    # Bỏ trống = đơn giá của dòng đơn (sau chiết khấu, trước VAT). Điền = người ghi sửa đơn giá.
    don_gia: int | None = Field(default=None, ge=0)
    # kind = khac: diễn giải + số tiền trước thuế + VAT %.
    dien_giai: str | None = Field(default=None, max_length=500)
    tien_truoc_thue: int | None = Field(default=None, ge=0)
    vat_pct: int | None = Field(default=None, ge=0, le=100)


class HoaDonBanIn(BaseModel):
    customer_id: int = Field(gt=0)
    # Bỏ trống = hôm nay (giờ xưởng).
    ngay_chung_tu: date | None = None
    # Ba ô hóa đơn để trống được = bán không hóa đơn.
    invoice_symbol: str | None = Field(default=None, max_length=64)
    invoice_number: str | None = Field(default=None, max_length=64)
    invoice_date: date | None = None
    ghi_chu: str | None = Field(default=None, max_length=2000)
    lines: list[DongIn] = Field(min_length=1)


class HoaDonBanPatch(BaseModel):
    """Chỉ gửi các trường muốn đổi. Điền / sửa số hóa đơn không đổi hạn trả. `lines` có mặt = thay
    toàn bộ dòng (chỉ khi chưa có phiếu thu trỏ vào chứng từ)."""

    invoice_symbol: str | None = Field(default=None, max_length=64)
    invoice_number: str | None = Field(default=None, max_length=64)
    invoice_date: date | None = None
    ghi_chu: str | None = Field(default=None, max_length=2000)
    lines: list[DongIn] | None = Field(default=None, min_length=1)


class HuyIn(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


class ThayTheIn(BaseModel):
    """Chứng từ thay thế một hay nhiều chứng từ gốc CÙNG KHÁCH. `lines` ghi như chứng từ gốc (dòng hàng
    dùng lại được chính lượt của gốc). Ngày chứng từ bỏ trống = hôm nay."""

    goc_ids: list[int] = Field(min_length=1)
    ngay_chung_tu: date | None = None
    invoice_symbol: str | None = Field(default=None, max_length=64)
    invoice_number: str | None = Field(default=None, max_length=64)
    invoice_date: date | None = None
    ghi_chu: str | None = Field(default=None, max_length=2000)
    lines: list[DongIn] = Field(min_length=1)


class DongDieuChinhIn(BaseModel):
    """Một dòng điều chỉnh trỏ một dòng của chứng từ gốc / thay thế. Đúng MỘT trong hai: `qty` (số lượng
    dương hoặc âm, tiền và chiết khấu / kê tính theo tỷ lệ) hoặc `tien_truoc_thue` (tiền trước thuế dương
    hoặc âm, VAT theo dòng gốc)."""

    goc_line_id: int = Field(gt=0)
    qty: int | None = None
    tien_truoc_thue: int | None = None
    dien_giai: str | None = Field(default=None, max_length=500)


class DieuChinhIn(BaseModel):
    ngay_chung_tu: date | None = None
    invoice_symbol: str | None = Field(default=None, max_length=64)
    invoice_number: str | None = Field(default=None, max_length=64)
    invoice_date: date | None = None
    ghi_chu: str | None = Field(default=None, max_length=2000)
    lines: list[DongDieuChinhIn] = Field(min_length=1)


class DongOut(BaseModel):
    id: int
    kind: str
    order_id: int
    order_code: str | None = None
    order_line_id: int | None = None
    mo_ta_hang: str | None = None
    delivery_trip_id: int | None = None
    luot_xuat_tm_id: int | None = None
    # Số phiếu giao của chuyến, hoặc mã lượt xuất thương mại; dòng khác thì None.
    luot_ma: str | None = None
    goc_line_id: int | None = None
    dien_giai: str | None = None
    qty: int | None = None
    don_gia: int | None = None
    vat_pct: int = 0
    tien_truoc_thue: int = 0
    tien_thue: int = 0
    thanh_tien: int = 0
    chiet_khau: int = 0
    ke_gia: int = 0


class PhanOut(BaseModel):
    id: int
    order_id: int
    order_code: str | None = None
    contact_id: int | None = None
    amount_vnd: int
    tien_truoc_thue: int = 0
    tien_thue: int = 0
    chiet_khau: int = 0
    ke_gia: int = 0
    ke_thue_tndn: int = 0
    # Chỉ chi tiết mới có (đọc từ công nợ): tiền đã thu cho phần này và còn nợ.
    da_thu: int | None = None
    con_no: int | None = None


class LichSuOut(BaseModel):
    at: datetime | None = None
    action: str
    nhan: str
    nguoi: str | None = None
    detail: str | None = None


class LienKetOut(BaseModel):
    """Chứng từ liên quan, đủ để vẽ nút chuyển ngăn: `so` là "ký hiệu số" hoặc "Không số"."""

    id: int
    ma: str | None = None
    so: str
    ngay_chung_tu: date


class LienKetDieuChinhOut(LienKetOut):
    status: str
    tong: int = 0


class HoaDonBanOut(BaseModel):
    id: int
    ma: str | None = None
    customer_id: int
    customer_name: str
    ngay_chung_tu: date
    loai: str
    status: str
    invoice_symbol: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    co_so: bool = False
    ngay_tinh_han: date
    due_date: date | None = None
    payment_term_days_snapshot: int | None = None
    thay_boi_id: int | None = None
    het_hieu_luc_tu: date | None = None
    ghi_chu: str | None = None
    amount_vnd: int
    tien_truoc_thue: int = 0
    tien_thue: int = 0
    chiet_khau: int = 0
    ke_gia: int = 0
    so_dong: int = 0
    so_don: int = 0
    don_hang: list[str] = []
    created_by_user_id: int | None = None
    created_by_name: str | None = None
    created_at: datetime | None = None
    cancelled_by_user_id: int | None = None
    cancelled_by_name: str | None = None
    cancelled_at: datetime | None = None
    cancel_reason: str | None = None
    # Tổng đã thu và còn nợ của các phần (cả danh sách lẫn chi tiết; chứng từ không còn sinh nợ và chứng từ
    # điều chỉnh thì 0 — điều chỉnh đã cộng vào phần của gốc).
    received_amount: int = 0
    remaining_amount: int = 0
    # Tách đã thu: thu thẳng vào chứng từ / cọc của đơn cấn vào (chứng từ một đơn).
    direct_received_amount: int = 0
    deposit_offset_amount: int = 0
    ke_thue_tndn_pct: float | None = None
    ke_thue_tndn: int = 0
    # Chi tiết.
    lines: list[DongOut] = []
    parts: list[PhanOut] = []
    lich_su: list[LichSuOut] = []
    # Liên kết (chỉ chi tiết): chứng từ thay mình, các gốc mình thay, các điều chỉnh của mình, và với
    # chứng từ điều chỉnh thì các gốc nó điều chỉnh.
    thay_boi: LienKetOut | None = None
    thay_cho: list[LienKetOut] = []
    dieu_chinh: list[LienKetDieuChinhOut] = []
    dieu_chinh_cho: list[LienKetOut] = []
    #: Cảnh báo không chặn (dòng khác ngoài trần đơn…).
    canh_bao: list[str] = []


class HoaDonBanListOut(BaseModel):
    items: list[HoaDonBanOut]
    total: int
    page: int
    size: int
    facets: dict = {}
    # Tổng thanh toán của mọi chứng từ CÒN HIỆU LỰC khớp bộ lọc (không theo trang) — dòng Cộng của bảng.
    tong_tien: int = 0


class DongGoiYOut(BaseModel):
    """Dòng gợi ý cho phần còn chưa ghi của một cặp (dòng đơn, lượt)."""

    order_id: int
    order_code: str | None = None
    order_line_id: int
    mo_ta_hang: str | None = None
    kind_luot: str  # trip | tm
    luot_id: int
    qty_giao: int
    qty_da_ghi: int
    qty_con: int
    don_gia: int
    vat_pct: int
    tien_truoc_thue: int
    tien_thue: int
    thanh_tien: int
    chiet_khau: int
    ke_gia: int


class LuotChuaGhiOut(BaseModel):
    order_id: int
    order_code: str | None = None
    kind_luot: str
    luot_id: int
    ma: str
    ngay_giao: date | None = None
    gia_tri: int
    gia_tri_con: int
    dong: list[DongGoiYOut]
    phieu_giao_hang_id: int | None = None
    phieu_giao_hang_ma: str | None = None
    cua_phieu: bool = False


class HangChoKhachOut(BaseModel):
    customer_id: int
    customer_name: str
    so_luot: int
    so_don: int
    gia_tri_con: int
    # Ngày nhận sớm nhất trong các lượt còn chưa ghi của khách (cột "Nhận sớm nhất" của hàng chờ).
    ngay_giao_som_nhat: date | None = None
