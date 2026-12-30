"""Schema API Thuê gia công (spec 2026-11-13). Tên người do máy chủ gán từ tài khoản — không có ô
người giao / người nhận / người hoàn tất trong schema nhập."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class ThongTinLenhOut(BaseModel):
    lsx_id: int
    lsx_ma: str
    khach_hang: str = ""
    don_hang_ma: str = ""
    mat_hang: str = ""
    han_giao: date | datetime | None = None


class NhaGiaCongOut(BaseModel):
    id: int
    ten: str
    active: bool = True


class NhaGiaCongIn(BaseModel):
    ten: str = Field(min_length=1, max_length=255)


class TrangThaiViecOut(BaseModel):
    viec_id: int
    version: int
    kieu: str
    ten_viec: str
    sl_can: float | None = None
    don_vi: str | None = None
    xuong_cap_giay: bool = False
    bai_ghep_id: int | None = None
    bai_ghep_ma: str | None = None
    step_keys: list[str] = []
    don_id: int | None = None
    ma_don: str | None = None
    nha_cung_cap_ten: str | None = None
    ngay_hen_ve: date | None = None
    da_giao: float = 0
    dat: float = 0
    hong: float = 0
    con_ngoai: float = 0
    sl_dat: float | None = None
    hao_hut: float | None = None
    trang_thai: str
    nhan: str


class TronGoiIn(BaseModel):
    """Màn lệnh chỉ gắn cờ — gửi `{}`; hai ô còn để dịch vụ / test truyền thẳng khi cần."""
    sl_can: float | None = Field(default=None, gt=0)
    xuong_cap_giay: bool | None = None


class HuyTronGoiIn(BaseModel):
    version: int
    ly_do: str = Field(min_length=3, max_length=500)


class VersionIn(BaseModel):
    version: int


# --- Danh sách việc (spec 2026-12-24) ---------------------------------------------------------
class ViecOut(BaseModel):
    """Một dòng của màn Thuê gia công. `phien_ban` gửi lại nguyên khi thao tác."""
    viec_id: int
    phien_ban: int
    don_id: int | None = None
    don_dong_id: int | None = None
    ma_don: str | None = None
    kieu: str
    ten_viec: str
    so_buoc: int = 1
    lsx_id: int | None = None
    bai_ghep_id: int | None = None
    bai_ghep_ma: str | None = None
    lenh: list[ThongTinLenhOut] = []
    so_luong: float | None = None
    don_vi: str | None = None
    xuong_cap_giay: bool = False
    nha_id: int | None = None
    nha_ten: str | None = None
    ngay_dat: date | None = None
    ngay_hen_ve: date | None = None
    qua_hen: bool = False
    don_gia: float | None = None
    tien_cong: float = 0
    dat: float = 0
    hong: float = 0
    hut: float | None = None
    da_mang_di: float = 0
    con_ngoai: float = 0
    co_nhan: bool = False
    tinh_trang: str
    nhan: str
    #: Việc kế tiếp: dat | di | nhan | ket_thuc | tra; None = chưa làm được gì (xem `cho`) hoặc đã xong.
    nut: str | None = None
    nut_phu: str | None = None
    cho: str | None = None
    ket_thuc_duoc: bool = False
    phieu_nhan_cho_tra: list[int] = []
    xong_luc: datetime | None = None


class ViecListOut(BaseModel):
    items: list[ViecOut]
    total: int
    page: int
    size: int
    facets: dict[str, int] = {}


class LanGhiHangOut(BaseModel):
    ten: str | None = None
    kho: str | None = None
    so_luong: float
    don_vi_ten: str = ""


class LanGhiOut(BaseModel):
    loai: str
    luc: datetime
    ma: str | None = None
    nguoi_ten: str | None = None
    la_cuoi: bool = False
    ket_thuc: bool = False
    nha_ten: str | None = None
    hang: list[LanGhiHangOut] = []
    dat: float | None = None
    hong: float | None = None
    hut: float | None = None
    noi_ve: str | None = None
    dich_ten: str | None = None
    ngay_khach_nhan: date | None = None
    so_tien: float | None = None


class ViecChiTietOut(ViecOut):
    lan_ghi: list[LanGhiOut] = []
    huy_loai: str | None = None
    ly_do_khong_huy: str | None = None


class ViecChon(BaseModel):
    viec_id: int
    phien_ban: int


class DatNhaViecIn(ViecChon):
    don_gia: float = Field(default=0, ge=0)
    #: Chỉ việc trọn gói: True = xưởng cấp giấy, False = nhà gia công tự lo; None = giữ nguyên.
    xuong_cap_giay: bool | None = None
    #: Chỉ khi việc chưa có số cần.
    sl_dat: float | None = Field(default=None, gt=0)


class DatNhaIn(BaseModel):
    nha_cung_cap_id: int
    ngay_hen_ve: date | None = None
    viec: list[DatNhaViecIn] = Field(min_length=1, max_length=50)


class SuaViecIn(BaseModel):
    phien_ban: int
    don_gia: float = Field(ge=0)
    ngay_hen_ve: date | None = None


class HuyLanIn(BaseModel):
    phien_ban: int
    ly_do: str = Field(min_length=3, max_length=500)


class KetQuaOut(BaseModel):
    viec_ids: list[int]
    canh_bao: list[str] = []


class VatTuNgoaiOut(BaseModel):
    """Vật tư từ kho của một dòng đơn: ghi trên phiếu giao, kho xuất thực, đã trả, còn ở ngoài."""
    hang_loai: str
    hang_id: int
    kho_rong: int = 0
    kho_dai: int = 0
    kho: str | None = None
    ten: str = ""
    don_vi: str | None = None
    giao: float = 0
    xuat: float = 0
    tra: float = 0
    con_ngoai: float = 0


class GoiYDonGiaOut(BaseModel):
    don_gia: float | None = None


# --- Mang đi -------------------------------------------------------------------------------
class PgBanGiaoOut(BaseModel):
    ban_giao_id: int
    so_luong: float
    don_vi: str | None = None
    nguon_ten: str = ""
    luc: datetime | None = None


class PgBanThanhPhamOut(BaseModel):
    don_vi: str | None = None
    ban_giao: list[PgBanGiaoOut] = []
    go_tay: bool = False
    cho_buoc_truoc: bool = False


class PgVatTuMoiOut(BaseModel):
    lsx_cong_doan_vat_tu_id: int
    hang_loai: str
    hang_id: int
    ten: str | None = None
    ma: str | None = None
    don_vi: str | None = None
    kho_rong: int = 0
    kho_dai: int = 0
    dinh_muc: float
    da_giao: float = 0
    goi_y: float = 0
    lsx_id: int | None = None
    #: Tồn khả dụng ở các kho người gọi được xem, cùng đơn vị + khổ của dòng; None = không xem được kho nào.
    ton: float | None = None


class GiayKhoOut(BaseModel):
    kho_rong: int
    kho_dai: int = 0
    #: None = người gọi không được xem số tồn.
    ton: float | None = None
    don_vi: str | None = None
    dung_de_xuat: bool = False


class GiayDeXuatOut(BaseModel):
    kho_rong: int
    kho_dai: int = 0
    so_to: float | None = None
    don_vi: str | None = None


class GiayGoiYOut(BaseModel):
    giay_id: int | None = None
    giay_ma: str | None = None
    giay_ten: str | None = None
    don_vi: str | None = None
    nguon: str | None = None
    de_xuat: GiayDeXuatOut | None = None
    kho: list[GiayKhoOut] = []
    ly_do: str | None = None


class MangDiMoiViecOut(BaseModel):
    viec_id: int
    phien_ban: int
    ngay_hen_ve: date | None = None
    ten_viec: str
    kieu: str
    lenh: list[ThongTinLenhOut] = []
    sl_dat: float
    don_vi: str | None = None
    da_giao: float = 0
    ban_thanh_pham: PgBanThanhPhamOut | None = None
    vat_tu: list[PgVatTuMoiOut] = []
    giay: GiayGoiYOut | None = None


class MangDiMoiOut(BaseModel):
    nha_ten: str
    #: Xem được ít nhất một kho — tồn cộng các kho đó; không thì các ô `ton` là None.
    xem_ton: bool = False
    viec: list[MangDiMoiViecOut] = []


class PgVatTuIn(BaseModel):
    lsx_cong_doan_vat_tu_id: int
    so_luong: float = Field(ge=0)


class PgGiayIn(BaseModel):
    kho_rong: int = Field(gt=0)
    kho_dai: int = Field(default=0, ge=0)
    so_luong: float = Field(gt=0)


class MangDiViecIn(ViecChon):
    giao_ban_thanh_pham: bool = False
    sl_go: float | None = Field(default=None, ge=0)
    vat_tu: list[PgVatTuIn] = []
    giay: PgGiayIn | None = None


class MangDiIn(BaseModel):
    viec: list[MangDiViecIn] = Field(min_length=1, max_length=50)


# --- Nhận về ----------------------------------------------------------------------------------
class PnBuocSauOut(BaseModel):
    cong_viec_id: int
    ten: str = ""
    xac_nhan_duoc: bool = False


class PnChiaLenhOut(BaseModel):
    lsx_id: int
    lsx_ma: str = ""
    so_con: float
    he_so_nhan: float
    thu: int | None = None          # thứ tự cạnh toả — chia đơn vị lẻ đúng như lúc ghi; trống = về kho
    don_vi: str | None = None
    buoc_nhan: str | None = None


class NhanVeMoiViecOut(BaseModel):
    viec_id: int
    phien_ban: int
    ngay_hen_ve: date | None = None
    ten_viec: str
    kieu: str
    lenh: list[ThongTinLenhOut] = []
    sl_dat: float
    don_vi: str | None = None
    don_gia: float | None = None
    da_giao: float = 0
    don_vi_giao: str | None = None
    giao_quy_doi: float = 0
    da_dat: float = 0
    da_hong: float = 0
    con_ngoai: float | None = None
    #: Phần chưa về (trọn gói: còn thiếu tới số đặt) và nhận hết phần đó thì việc có tự xong không.
    con_lai: float = 0
    het_la_xong: bool = False
    vat_tu_ngoai: list[VatTuNgoaiOut] = []
    canh_bao: str | None = None
    noi_ve_hop_le: list[str] = []
    buoc_sau: list[PnBuocSauOut] = []
    chia_theo_lenh: list[PnChiaLenhOut] = []
    ly_do_khong_nhan: str | None = None


class NhanVeMoiOut(BaseModel):
    nha_ten: str = ""
    viec: list[NhanVeMoiViecOut] = []


class TraVeIn(BaseModel):
    hang_loai: str = Field(max_length=8)
    hang_id: int
    kho_rong: int = 0
    kho_dai: int = 0
    so_luong: float = Field(ge=0)


class NhanVeViecIn(ViecChon):
    sl_dat: float = Field(default=0, ge=0)
    sl_hong: float = Field(default=0, ge=0)
    noi_ve: str | None = Field(default=None, max_length=8)
    dich_cong_viec_id: int | None = None
    ngay_khach_nhan: date | None = None
    #: Chưa đủ số thì phải chọn: False = còn về tiếp, True = kết thúc ở đây (phần thiếu tính hụt).
    khong_ve_nua: bool | None = None
    tra_ve: list[TraVeIn] = []


class NhanVeIn(BaseModel):
    viec: list[NhanVeViecIn] = Field(min_length=1, max_length=50)


class ChoTraTienDongOut(BaseModel):
    ten_viec: str
    dat: float
    hong: float
    hut: float | None = None
    don_vi: str | None = None
    don_gia: float
    tam_tinh: int


class ChoTraTienOut(BaseModel):
    """Một phiếu nhận chờ trả tiền (spec §4.6)."""
    phieu_nhan_id: int
    ma: str
    nhan_luc: datetime
    don_id: int
    ma_don: str
    nha_cung_cap_id: int | None = None
    nha_cung_cap_ten: str
    nguoi_nhan_ten: str | None = None
    lenh: list[ThongTinLenhOut] = []
    dong: list[ChoTraTienDongOut] = []
    tam_tinh: int


class DemOut(BaseModel):
    so: int
