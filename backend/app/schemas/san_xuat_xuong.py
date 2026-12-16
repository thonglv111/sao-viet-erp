"""Schema ra của màn "Sản xuất tại xưởng" (In Hà Phương).

BẪY PYDANTIC CỦA REPO: service trả `dict`, router khai `response_model`, nên trường KHÔNG có mặt ở
đây bị nuốt im lặng. Thêm trường ở `services/san_xuat/xuong.py` là phải thêm ở đây và ở type TS
`LenhXuong*` bên `frontend/src/api/client.ts`.

KHÔNG MỘT SỐ TIỀN NÀO: màn cho quản đốc và kế toán nhập hộ xem tiến độ, không xem giá.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel

from .loc_danh_sach import LuaChonLoc


class BuocDangLamOut(BaseModel):
    ten: str = ""
    vi_tri: str


class LenhXuongDongOut(BaseModel):
    lsx_id: int
    ma: str | None = None
    san_pham: str | None = None
    khach: str | None = None
    don: str | None = None
    so_luong: float | None = None
    don_vi: str | None = None
    han_giao: date | None = None
    gap: bool = False
    ngay_tao: datetime | None = None
    buoc_dang_lam: BuocDangLamOut | None = None
    trang_thai: str
    vat_tu_muc: str | None = None
    co_viec_can_ghi: bool = False
    loi_kcs_cho_xem: bool = False
    ghi_chu: str | None = None


class BuocLocOut(BaseModel):
    """Một giá trị của điều kiện "Công đoạn đang làm": tên công đoạn và số lệnh đang ở công đoạn đó."""
    ten: str
    so: int = 0


class LenhXuongListOut(BaseModel):
    items: list[LenhXuongDongOut]
    total: int
    page: int
    page_size: int
    facets: dict[str, int]
    khach_loc: list[LuaChonLoc] = []
    buoc_loc: list[BuocLocOut] = []


class LanCanOut(BaseModel):
    vi_tri: int | None = None
    tong: int
    truoc_id: int | None = None
    sau_id: int | None = None


class LuuYBuocOut(BaseModel):
    """Một dòng lưu ý của bước: loại, nội dung (None = không có), người ghi và lúc ghi (chỉ ghi chú kế hoạch có)."""
    loai: str
    noi_dung: str | None = None
    nguoi: str | None = None
    luc: datetime | None = None


class BuocXuongOut(BaseModel):
    cong_viec_id: int
    ten: str | None = None
    to: str | None = None
    trang_thai: str
    da_nhan: float | None = None
    da_nhan_la_ke_hoach: bool = False
    da_lam: float = 0
    hong: float = 0
    tran_ghi: float | None = None
    don_vi: str | None = None
    don_vi_vao: str | None = None
    bat_dau_luc: datetime | None = None
    ket_thuc_luc: datetime | None = None
    ghi_chu_buoc: str | None = None
    so_loi_kcs: float = 0
    so_loi_chua_xem: int = 0
    luu_y: list[LuuYBuocOut] = []
    la_thue_ngoai: bool = False
    version: int


class VatTuXuongOut(BaseModel):
    """Khối vật tư của MỘT bước: nguyên `vat_tu_cap` của tab Vật tư cũ (không cộng gộp)."""
    cong_viec_id: int
    buoc: str | None = None
    vat_tu_cap: dict[str, Any]


class LuuYXuongOut(BaseModel):
    ghi_chu_lenh: str | None = None


class QuyenXuongOut(BaseModel):
    run_order: bool = False
    confirm_output: bool = False
    warehouse: bool = False
    xem_loi_kcs: bool = False


class LenhXuongChiTietOut(BaseModel):
    lsx_id: int
    ma: str | None = None
    san_pham: str | None = None
    khach: str | None = None
    don: str | None = None
    so_luong: float | None = None
    don_vi: str | None = None
    han_giao: date | None = None
    gap: bool = False
    trang_thai: str = "chua_bat_dau"
    buoc: list[BuocXuongOut]
    vat_tu: list[VatTuXuongOut]
    quy_cach: Any = None
    luu_y: LuuYXuongOut
    quyen: QuyenXuongOut
