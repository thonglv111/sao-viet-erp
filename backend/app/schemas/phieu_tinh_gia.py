"""Pydantic schemas — Phiếu tính giá THEO THÀNH PHẦN (component-based costing).

Cây lồng: Phiếu → thanh_phans[] (thành phần / tờ giấy) → thanh_phams[] (dòng gia công sau in).
`PhieuTinhGiaOut` map `result_json → result`, `warnings_json → warnings`. Mọi trường đầu vào
optional (cho phép tạo nháp trắng / thành phần thiếu). SAVE = engine tính lại + ảnh chụp.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator


# ============================ VẬT TƯ CỦA BƯỚC (spec 2026-10-01) ============================
class BuocVatTuIn(BaseModel):
    """1 vật tư của một bước (đầu vào). `gia_tri_chip` = {mã chip riêng của vật tư: số}.

    `hang_loai` chỉ còn `vat_tu` (24/10/2026, spec 2026-10-24-chuan-bi-giay §4): giấy và sóng chọn ở
    SẢN PHẨM (`ThanhPhanIn.giay_id`/`song_id`), gửi `giay` ở bước là 422."""
    thu_tu: int | None = None
    hang_loai: Literal["vat_tu"] = "vat_tu"
    vat_tu_id: int
    gia_tri_chip: dict[str, float] | None = None


class BuocVatTuOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    thu_tu: int
    hang_loai: str = "vat_tu"
    vat_tu_id: int
    gia_tri_chip: dict[str, float] = Field(default_factory=dict)

    @field_validator("gia_tri_chip", mode="before")
    @classmethod
    def _none_thanh_rong(cls, v):
        return v or {}


# ============================ KHUÔN CỦA BƯỚC ============================
class KhuonDongIn(BaseModel):
    """Một khuôn của bước. `co_san` chỉ cần `khuon_be_id` (loại, kích thước máy chủ chụp từ danh mục,
    tiền luôn 0); `lam_moi` gõ loại, kích thước (cm) và chi phí."""
    nguon: Literal["co_san", "lam_moi"]
    khuon_be_id: int | None = None
    loai: str | None = Field(default=None, max_length=16)
    dai_cm: float | None = Field(default=None, gt=0, lt=1_000_000)
    rong_cm: float | None = Field(default=None, gt=0, lt=1_000_000)
    chi_phi: float | None = Field(default=None, ge=0)


class KhuonDongOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    thu_tu: int
    nguon: str
    khuon_be_id: int | None = None
    loai: str | None = None
    dai_cm: float | None = None
    rong_cm: float | None = None
    chi_phi: float = 0


class KhuonCuaKhachOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ma: str
    ten: str
    loai: str
    dai_cm: float | None = None
    rong_cm: float | None = None


# ============================ THÀNH PHẨM (finishing op) ============================
class ThanhPhamIn(BaseModel):
    """1 dòng gia công sau in (đầu vào — mọi trường optional)."""
    thu_tu: int | None = None
    cong_doan_id: int | None = None
    ten: str | None = None
    don_gia: float | None = None
    so_luong: int | None = Field(default=None, ge=0)
    bu_hao: bool | None = None
    so_mat: int | None = None
    so_vi_tri: int | None = None
    dien_tich: float | None = None
    nha_cung_cap: str | None = None
    ghi_chu: str | None = None
    # Phí làm khuôn của CHÍNH bước này — MỘT LẦN, không nhân SL. 0 = dùng lại dao cũ.
    phi_khuon: float | None = Field(default=None, ge=0)
    # Khuôn có sẵn hay làm mới (`co_san`/`lam_moi`). None = chưa chọn.
    khuon_nguon: str | None = None
    # Các khuôn của bước. Có gửi (kể cả rỗng) thì máy chủ tự chốt `phi_khuon` + `khuon_nguon` từ đây;
    # không gửi thì giữ hai ô trên.
    khuons: list[KhuonDongIn] | None = None
    # Vật tư của bước. None/vắng = bước không mang vật tư nào.
    vat_tus: list[BuocVatTuIn] | None = None


class ThanhPhamKhaiOut(BaseModel):
    """Dòng gia công cho người KHAI phiếu mà không xem chi tiết giá vốn: đủ ô để sửa, không có đơn giá.
    `phi_khuon` / `khuons[].chi_phi` vẫn trả vì chính người khai gõ vào."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    thanh_phan_id: int
    thu_tu: int
    cong_doan_id: int | None = None
    ten: str
    so_luong: int
    bu_hao: bool
    so_mat: int
    so_vi_tri: int
    dien_tich: float
    nha_cung_cap: str | None = None
    ghi_chu: str | None = None
    phi_khuon: float = 0
    khuon_nguon: str | None = None
    khuons: list[KhuonDongOut] = Field(default_factory=list)
    vat_tus: list[BuocVatTuOut] = Field(default_factory=list)


class ThanhPhamOut(ThanhPhamKhaiOut):
    don_gia: float


# ============================ SẢN PHẨM TÁI BẢN (docs/spec-san-pham-tai-ban.md) ============================
class SanPhamTaiBanGoiY(BaseModel):
    """1 thành phẩm CỦA KHÁCH để chọn tái bản (11/10/2026). `so_thanh_phan = 0` = mã chưa từng chốt
    qua phiếu tính giá — chọn được, chỉ gắn mã, không có cấu hình để nạp."""
    id: int
    ma: str
    ten: str
    don_vi: str | None = None
    so_thanh_phan: int = 0
    tai_ban_luc: datetime | None = None
    # Hàng của KHÁCH KHÁC (In Hà Phương, cờ `chep_hang_khach_khac`): chọn là chép cấu hình, KHÔNG gắn mã.
    khach_ten: str | None = None
    cua_khach_khac: bool = False


class SanPhamTaiBanChiTiet(BaseModel):
    """Mã tái bản + cấu hình từng thành phần (ruột + bìa…) để nạp vào phiếu. Rỗng = chỉ gắn mã."""
    id: int
    ma: str
    ten: str
    thanh_phans: list["ThanhPhanIn"] = Field(default_factory=list)
    khach_ten: str | None = None


class TaiBanNhan(BaseModel):
    """Nhãn mã tái bản đang gắn trên thẻ phiếu — đủ để hiện "Tái bản TP-00002 Sách A5 64 trang"."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    ma: str
    ten: str


# ============================ CHI PHÍ KHÁC (khoản lẻ một lần) ============================
class ChiPhiKhacIn(BaseModel):
    """1 dòng chi phí khác — cặp (tên tự gõ, số tiền). Khoản MỘT LẦN cho cả sản lượng."""
    thu_tu: int | None = None
    ten: str | None = Field(default=None, max_length=255)
    so_tien: float | None = Field(default=None, ge=0)


class ChiPhiKhacOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    thanh_phan_id: int
    thu_tu: int
    ten: str
    so_tien: float


# ============================ THÀNH PHẦN (paper component) ============================
class ThanhPhanIn(BaseModel):
    """1 thành phần (tờ giấy) — đầu vào (mọi trường optional)."""
    thu_tu: int | None = None
    loai_thanh_phan: str | None = None
    ten: str | None = None
    # mm — SỐ THỰC (khổ hay lẻ nửa ly: name card 88.9×50.8, letter 215.9×279.4).
    dai_thanh_pham: float | None = None
    rong_thanh_pham: float | None = None
    cao_thanh_pham: float | None = Field(default=None, ge=0)   # hộp; trống/0 = không có chiều cao
    so_to_per_sp: int | None = Field(default=None, ge=1)   # DẪN XUẤT (engine ghi) — client gửi cũng bị đè
    so_trang: int | None = Field(default=None, ge=1)        # số trang nội dung của 1 sản phẩm
    trang_moi_tay: int | None = Field(default=None, ge=1)   # số trang mỗi tay gấp
    so_kem_tay: int | None = Field(default=None, ge=0)      # số kẽm gõ tay; None = dùng số máy gợi ý
    so_luong: int | None = Field(default=None, ge=0)   # SL của sản phẩm này
    don_vi_tinh: str | None = Field(default=None, max_length=30)   # ĐVT sản phẩm (text tự do)
    # Nhãn gộp dòng KHI IN báo giá (ruột + bìa 1 cuốn gõ giống nhau). Không vào công thức giá.
    nhom_bao_gia: str | None = Field(default=None, max_length=120)
    # ĐVT của cả nhóm gộp khi in cho khách (trống = lấy ĐVT dòng đầu nhóm như cũ).
    dvt_nhom: str | None = Field(default=None, max_length=30)
    # Giấy + sóng của sản phẩm (mã loại `giay` / `song` — sai loại là 422)
    giay_id: int | None = None
    song_id: int | None = None
    kho_nguyen: str | None = None
    kho_nguyen_dai: float | None = None
    kho_nguyen_rong: float | None = None
    don_gia_giay: float | None = None
    don_gia_don_vi: str | None = None
    nguon_giay: str | None = None
    chua_nhip: float | None = None
    # In
    co_in: bool | None = None
    che_ban_loai: str | None = None
    che_ban_don_gia: float | None = None
    quy_cach_in: str | None = None
    kho_in_dai: float | None = None
    kho_in_rong: float | None = None
    so_con: int | None = Field(default=None, ge=1)
    con_auto: bool | None = None
    may_id: int | None = None
    don_gia_cong_in: float | None = None
    # Mực in: TẬP mã mỗi mặt (`["C","M","Y","K"]`) — nguồn sự thật của số kẽm, vì tự trở dùng
    # chung một bộ bản nên kẽm là `|A ∪ B|`, không suy được từ hai con số.
    muc_a: list[str] | None = None
    muc_b: list[str] | None = None
    # Ba số màu: DẪN XUẤT, engine tính lại từ tập rồi ghi đè. Còn nhận từ client để phiếu cũ
    # (chưa có tập mực) lưu lại không mất số — đừng dựa vào chúng để tính gì.
    so_mau_a: int | None = None
    so_mau_b: int | None = None
    so_mau_pha: int | None = Field(default=None, ge=0)
    ghi_chu_ky_thuat: str | None = None   # note KỸ THUẬT/SX theo sản phẩm (canh màu/kẽm cũ/bù hao) → drawer lệnh
    # ⑤ Phí giao hàng: TỔNG tiền chở cho toàn bộ sản lượng của sản phẩm này — khoản MỘT LẦN, cộng
    # thẳng vào giá vốn (⇒ chịu markup ở Báo giá). 0 = không thu.
    phi_giao_hang: float | None = Field(default=None, ge=0)
    thanh_phams: list[ThanhPhamIn] | None = None
    # ⑥ Chi phí khác: các khoản lẻ MỘT LẦN (làm kẽm ngoài, phí thiết kế…) — mỗi dòng một cặp
    # (tên tự gõ, số tiền), cộng thẳng vào giá vốn như `phi_giao_hang`.
    chi_phi_khacs: list[ChiPhiKhacIn] | None = None
    # Sản phẩm tái bản đang gắn (mã thành phẩm của khách, mg 0394). NULL = sản phẩm mới.
    tai_ban_thanh_pham_id: int | None = None


class ThanhPhanKhaiOut(BaseModel):
    """Cấu hình một sản phẩm KHÔNG kèm đơn giá giấy, chế bản, công in — cho người khai phiếu mà không có ô
    "Xem chi tiết giá vốn". Bản đủ tiền là `ThanhPhanOut` kế thừa thêm, nên thiếu cắt là chuyện không có."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    phieu_id: int
    thu_tu: int
    loai_thanh_phan: str
    ten: str
    dai_thanh_pham: float
    rong_thanh_pham: float
    cao_thanh_pham: float = 0
    so_to_per_sp: int
    so_trang: int = 1
    trang_moi_tay: int = 1
    so_kem_tay: int | None = None
    so_luong: int
    don_vi_tinh: str = "cái"
    nhom_bao_gia: str | None = None
    dvt_nhom: str | None = None
    # Giấy
    giay_id: int | None = None
    song_id: int | None = None
    kho_nguyen: str | None = None
    kho_nguyen_dai: float = 0
    kho_nguyen_rong: float = 0
    don_gia_don_vi: str
    nguon_giay: str
    chua_nhip: float
    # In
    co_in: bool
    che_ban_loai: str | None = None
    quy_cach_in: str
    kho_in_dai: float
    kho_in_rong: float
    so_con: int
    con_auto: bool
    may_id: int | None = None
    # Mực in — tập mã mỗi mặt; ba số dưới là dẫn xuất engine đã chốt.
    muc_a: list[str] = Field(default_factory=list)
    muc_b: list[str] = Field(default_factory=list)
    so_mau_a: int
    so_mau_b: int
    so_mau_pha: int = 0
    ghi_chu_ky_thuat: str | None = None   # note KỸ THUẬT/SX theo sản phẩm → drawer lệnh
    phi_giao_hang: float = 0
    gia_von_tp: float | None = None    # None = không có ô "Xem tổng giá vốn"
    thanh_phams: list[ThanhPhamKhaiOut] = Field(default_factory=list)
    chi_phi_khacs: list[ChiPhiKhacOut] = Field(default_factory=list)
    tai_ban_thanh_pham_id: int | None = None
    tai_ban_thanh_pham: TaiBanNhan | None = None


class ThanhPhanOut(ThanhPhanKhaiOut):
    don_gia_giay: float
    che_ban_don_gia: float
    don_gia_cong_in: float
    gia_von_tp: float
    thanh_phams: list[ThanhPhamOut] = Field(default_factory=list)


# ============================ PHIẾU (header) ============================
class PhieuTinhGiaCreate(BaseModel):
    """Tạo phiếu — mọi trường optional (cho phép nháp trắng)."""
    ten_san_pham: str | None = None
    kho_thanh_pham: str | None = None
    so_luong: int | None = Field(default=None, ge=0)
    ghi_chu: str | None = None
    # Khách hàng chọn Ở PHIẾU (mg 0363) — báo giá chép sang, không sửa được ở báo giá.
    customer_id: int | None = None
    delivery_address: str | None = Field(default=None, max_length=500)
    contact_name_snapshot: str | None = Field(default=None, max_length=255)
    contact_phone_snapshot: str | None = Field(default=None, max_length=30)
    contact_title_snapshot: str | None = Field(default=None, max_length=120)
    contact_email_snapshot: str | None = Field(default=None, max_length=255)
    contact_id: int | None = None   # người nhận chọn từ danh bạ khách (lọc theo người liên hệ)
    thanh_phans: list[ThanhPhanIn] | None = None


class PhieuTinhGiaKhachHangPatch(BaseModel):
    """`PATCH /phieu-tinh-gia/{id}/khach-hang` — khách, điểm giao, người nhận, ghi chú của phiếu.

    Chỉ ô GỬI LÊN mới đổi (`exclude_unset`). Đổi `customer_id` mà không gửi kèm điểm giao / người
    nhận thì máy điền điểm giao mặc định + liên hệ chính của khách mới. Không tính lại giá.
    """
    ghi_chu: str | None = None
    # Khách hàng chọn Ở PHIẾU (mg 0363) — báo giá chép sang, không sửa được ở báo giá.
    customer_id: int | None = None
    delivery_address: str | None = Field(default=None, max_length=500)
    contact_name_snapshot: str | None = Field(default=None, max_length=255)
    contact_phone_snapshot: str | None = Field(default=None, max_length=30)
    contact_title_snapshot: str | None = Field(default=None, max_length=120)
    contact_email_snapshot: str | None = Field(default=None, max_length=255)
    contact_id: int | None = None   # người nhận chọn từ danh bạ khách (lọc theo người liên hệ)


class PhieuTinhGiaUpdate(BaseModel):
    """Sửa phiếu — replace-all con (nếu gửi thanh_phans thì thay toàn bộ)."""
    ten_san_pham: str | None = None
    kho_thanh_pham: str | None = None
    so_luong: int | None = Field(default=None, ge=0)
    ghi_chu: str | None = None
    thanh_phans: list[ThanhPhanIn] | None = None


class DanhMucDoi(BaseModel):
    """Danh mục đã lệch SAU lần tính gần nhất của phiếu — nuôi câu nhắc "bấm Tính giá để cập nhật".

    Chỉ là LỜI NHẮC: số tiền và tên trong phiếu vẫn giữ nguyên ảnh chụp cũ cho tới khi người lập
    phiếu chủ động bấm tính lại. Xem `services.tinh_gia_service.danh_muc_doi_sau_khi_tinh`.

    Ba rổ TÁCH RIÊNG vì việc phải làm khác nhau: `ten` sửa cấu hình (tính lại là xong) · `ngung`
    bị ngừng dùng (tính lại vẫn ra số nhưng lần sau không chọn lại được) · `xoa` đã xoá hẳn khỏi
    danh mục (dòng phiếu trỏ vào hư không, phải thay bước).
    """
    luc: datetime                                  # mốc tính gần nhất của phiếu
    ten: list[str]                                 # mục ĐỔI cấu hình/tên (công đoạn · giấy · máy · vật tư · bù hao)
    ngung: list[str] = Field(default_factory=list)  # mục bị NGỪNG DÙNG (active = false)
    xoa: list[str] = Field(default_factory=list)    # mục đã XOÁ HẲN khỏi danh mục


class DanhMucDoiOut(BaseModel):
    """`GET /phieu-tinh-gia/{id}/danh-muc-doi` — chỉ lời nhắc, `None` = phiếu còn khớp danh mục."""
    danh_muc_doi: DanhMucDoi | None = None


class PhieuTinhGiaOut(BaseModel):
    """Phiếu đầy đủ — kèm thành phần lồng + result (ảnh chụp engine) + warnings."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    ma: str
    ten_san_pham: str
    kho_thanh_pham: str | None = None
    so_luong: int
    tong_gia_von: float
    gia_von_don: float
    result: dict | None = Field(default=None, validation_alias="result_json")
    warnings: list[str] | None = Field(default=None, validation_alias="warnings_json")
    ktv: str | None = None
    ghi_chu: str | None = None
    customer_id: int | None = None
    customer_name: str | None = None     # router tra tên từ `customers` (không lưu ở phiếu)
    # Dải khách ở màn phiếu: MST dưới tên khách + nhãn điểm giao khớp địa chỉ phiếu — trả kèm để
    # màn khỏi gọi thêm 3 API khách lúc mở (xem `ptg_khach_hang_service.gan_khach_out`).
    customer_tax_code: str | None = None
    delivery_label: str | None = None
    delivery_address: str | None = None
    contact_name_snapshot: str | None = None
    contact_phone_snapshot: str | None = None
    contact_title_snapshot: str | None = None
    contact_email_snapshot: str | None = None
    contact_id: int | None = None
    thanh_phans: list[ThanhPhanOut] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # None = phiếu còn khớp danh mục. Router gán tay (không đọc được từ ORM) — xem router GET/PUT.
    danh_muc_doi: DanhMucDoi | None = None


class ThanhPhanRutGonOut(BaseModel):
    """1 dòng sản phẩm KHÔNG kèm cấu hình — cho vai chỉ XEM, không có ô "Xem chi tiết giá vốn".

    Đủ để bày bảng "Sản phẩm trong phiếu" (tên · loại · SL · giá vốn) và đi chào khách; KHÔNG
    có giấy/khổ/máy/công đoạn ⇒ không suy ngược ra định mức hay giá mua vào.
    """
    model_config = ConfigDict(from_attributes=True)

    id: int
    thu_tu: int
    ten: str
    loai_thanh_phan: str
    so_luong: int
    don_vi_tinh: str
    gia_von_tp: float | None = None    # None = không có ô "Xem tổng giá vốn"


class NhomTongOut(BaseModel):
    """Tên rổ + TỔNG TIỀN của rổ (Nguyên vật liệu · Công đoạn · Giao hàng) — không kèm dòng nào.

    Thiếu `view_cost` vẫn phải thấy ba con số này (đi chào khách cần biết tiền nằm ở đâu), nhưng
    KHÔNG thấy dòng nào cộng vào đó. Router lọc từ `result_json["groups"]`, chỉ lấy hai khoá.
    """
    ten: str
    tong: float


class PhieuTinhGiaOutRutGon(BaseModel):
    """Phiếu KHÔNG kèm ruột giá — vai chỉ xem, thiếu `view_cost` thì `GET /{id}` trả cái này. Thiếu nốt
    `view_cost_total` thì mọi ô tiền là None, `nhom_tong` rỗng.

    CỐ Ý là model RIÊNG chứ không phải `PhieuTinhGiaOut` với vài field để None: model riêng thì
    field thừa không thể lọt ra theo đường "quên cắt một chỗ" (Pydantic nuốt field im lặng).
    """
    model_config = ConfigDict(from_attributes=True)

    id: int
    ma: str
    ten_san_pham: str
    kho_thanh_pham: str | None = None
    so_luong: int
    tong_gia_von: float | None = None
    gia_von_don: float | None = None
    ktv: str | None = None
    ghi_chu: str | None = None
    customer_id: int | None = None
    customer_name: str | None = None     # router tra tên từ `customers` (không lưu ở phiếu)
    # Dải khách ở màn phiếu: MST dưới tên khách + nhãn điểm giao khớp địa chỉ phiếu — trả kèm để
    # màn khỏi gọi thêm 3 API khách lúc mở (xem `ptg_khach_hang_service.gan_khach_out`).
    customer_tax_code: str | None = None
    delivery_label: str | None = None
    delivery_address: str | None = None
    contact_name_snapshot: str | None = None
    contact_phone_snapshot: str | None = None
    contact_title_snapshot: str | None = None
    contact_email_snapshot: str | None = None
    contact_id: int | None = None
    thanh_phans: list[ThanhPhanRutGonOut] = Field(default_factory=list)
    # Router gán tay từ `result_json` (không đọc được từ ORM) — xem `get_item`.
    nhom_tong: list[NhomTongOut] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PhieuTinhGiaOutKhai(PhieuTinhGiaOutRutGon):
    """Phiếu cho người có Thao tác mà KHÔNG có "Xem chi tiết giá vốn" (29/12/2026): đủ cấu hình để khai và
    lưu, không có đơn giá hay dòng tiền nào. `result` là bản đã lọc của `ptg_an_tien.ket_qua_khong_tien`."""
    thanh_phans: list[ThanhPhanKhaiOut] = Field(default_factory=list)
    result: dict | None = None
    warnings: list[str] | None = Field(default=None, validation_alias="warnings_json")
    danh_muc_doi: DanhMucDoi | None = None


class PhieuTinhGiaListItem(BaseModel):
    """Dòng nhẹ cho bảng — KHÔNG kèm result_json / thành phần."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    ma: str
    ten_san_pham: str
    kho_thanh_pham: str | None = None
    # Σ SL CÁC SẢN PHẨM bên trong phiếu — không phải ô SL mặc định ở đầu phiếu. Router tính lại
    # (xem `list_items`) để cột SL × cột giá vốn/đơn ra đúng cột tổng giá vốn.
    so_luong: int
    gia_von_don: float | None = None    # None = không có ô "Xem tổng giá vốn"
    tong_gia_von: float | None = None
    # Phiếu đã ra giá chưa: nhãn trạng thái đọc cờ này, người không xem giá vốn vẫn biết phiếu tính xong.
    da_tinh: bool = False
    ktv: str | None = None
    ghi_chu: str | None = None
    customer_id: int | None = None
    customer_name: str | None = None     # router tra tên (xem `list_items`)
    so_thanh_phan: int = 0
    # Tên các sản phẩm BÊN TRONG phiếu. Ô `ten_san_pham` ở đầu phiếu là chữ tự do người lập
    # gõ, bỏ trống được — bỏ trống thì bảng ngoài này chẳng biết phiếu báo cái gì. Gửi kèm
    # tên hàng bên trong để cột "Sản phẩm" có cái mà rơi về. Danh sách đã selectinload sẵn,
    # không thêm truy vấn nào. Mỗi tên là một SẢN PHẨM khách mua: ruột + bìa cùng nhóm báo giá
    # gộp về tên nhóm (`thanh_phan_engine.cum_san_pham`).
    ten_thanh_phans: list[str] = Field(default_factory=list)
    # Báo giá lập từ phiếu này (một phiếu một báo giá) — router tra theo trang.
    bao_gia_id: int | None = None
    bao_gia_ma: str | None = None
    ngay: datetime | None = Field(default=None, validation_alias="created_at")

    @field_serializer("ngay")
    def _ser_ngay(self, v: datetime | None) -> str | None:
        return v.date().isoformat() if v is not None else None


class PhieuTinhGiaListOut(BaseModel):
    items: list[PhieuTinhGiaListItem]
    total: int
    tong_gia_von: float | None = 0   # Σ của mọi dòng khớp bộ lọc — dòng "Cộng" cuối bảng


class PhieuTinhGiaStatsOut(BaseModel):
    """Đếm cho thanh tab — độc lập với trang/tìm kiếm hiện tại (đúng phạm vi scope người xem)."""
    all: int
    draft: int
    dang_tinh: int = 0
    calculated: int


# ============================ NHẬT KÝ HOẠT ĐỘNG ============================
class PtgActivityItem(BaseModel):
    """1 dòng nhật ký hoạt động (ai làm gì · khi nào) của 1 phiếu tính giá."""
    action: str
    actor_name: str | None = None
    detail: str
    at: datetime


class PtgActivityOut(BaseModel):
    items: list[PtgActivityItem]


SanPhamTaiBanChiTiet.model_rebuild()
