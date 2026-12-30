"""Pydantic schemas — Bài ghép (print gang).

Service trả DICT (đã tính số tờ/dư + checklist); response model chỉ để validate + tài liệu OpenAPI.
Số dẫn xuất gói trong `so_to` (giữ `dict` cho gọn — UI đọc trực tiếp).
"""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

from .lsx import VatLieuDauVaoOut


# ============================ Request ============================
class TrangThaiIn(BaseModel):
    trang_thai: str


# ============================ Chi tiết ============================
class ThanhVienOut(BaseModel):
    thanh_vien_id: int
    lsx_id: int
    lsx_ma: str | None = None
    lsx_ten: str | None = None
    customer_name: str | None = None
    so_luong_dat: int = 0
    don_vi_tinh: str | None = None
    is_rush: bool = False
    trang_thai_lsx: str | None = None
    so_con_tren_to: int = 1
    toa_step_key: str | None = None    # bước gộp cuối cùng; None = lệnh chưa gộp bước nào
    # Số tờ lệnh này THẬT SỰ cần — đã gồm hao các bước riêng, khác `ceil(SL đặt / con)`.
    nhu_cau_to: int = 0
    du_to: int = 0            # dư TỜ ngay tại điểm toả — khác dư con ở cuối chuỗi
    # Phần giấy lệnh này gánh, chia theo CON (cùng khoá chia sản lượng). Tờ dùng chung nên không
    # có "tờ của lệnh nào" — chia được là CHI PHÍ giấy, theo diện tích chiếm trên tờ.
    phan_giay_to: int = 0
    ty_le_giay: float = 0
    san_luong_du_kien: int = 0
    du: int = 0
    # Trần con/tờ theo khổ (ước lượng). Thêm field mới phải đi hết dict → schema → type TS.
    con_toi_da: int = 0
    giay_id: int | None = None
    giay_ten: str | None = None
    so_mau_a: int | None = None
    so_mau_b: int | None = None
    # TẬP mực, không chỉ số đếm: "4/1" của hai lệnh có thể là hai bộ mực khác nhau (CMYK/K với
    # CMYK/185C) — chung tờ là chung bản, nên người ghép phải thấy tên mực chứ không chỉ con số.
    # Cùng lý do với hai field trên: service trả sẵn, thiếu ở đây là frontend nhận rỗng.
    muc_a: list[str] = Field(default_factory=list)
    muc_b: list[str] = Field(default_factory=list)
    quy_cach_in: str | None = None
    kho_tp: str | None = None
    han_hoan_thanh_sx: date | None = None
    #: Hạn giao khách — bài: SỚM NHẤT của các lệnh con (thay hạn SX đã gỡ 08/11/2026).
    han_giao_khach: date | None = None


class BaiGhepDetailOut(BaseModel):
    id: int
    ma: str
    ten: str = ""
    han_hoan_thanh_sx: date | None = None
    #: Hạn giao khách — bài: SỚM NHẤT của các lệnh con (thay hạn SX đã gỡ 08/11/2026).
    han_giao_khach: date | None = None
    is_rush: bool = False
    nguoi_phu_trach_id: int | None = None
    nguoi_phu_trach_ten: str | None = None
    trang_thai: str
    giay_id: int | None = None
    giay_ten: str | None = None
    # Quy cách CẢ TỜ GHÉP — dẫn xuất lúc đọc, không có cột nào cạnh bài. Định lượng + khổ tờ mua
    # về đọc thẳng danh mục giấy; mực/kẽm là HỢP tập của mọi thành viên (chung tờ = chung bản).
    gsm: int | None = None
    kho_nguyen_dai: int | None = None
    kho_nguyen_rong: int | None = None
    quy_cach_in: str | None = None
    #: Các thành viên khai cách in KHÁC nhau → số kẽm dưới đây đếm theo cái đầu tiên.
    quy_cach_in_lech: bool = False
    muc_a: list[str] = Field(default_factory=list)
    muc_b: list[str] = Field(default_factory=list)
    so_mau_a: int = 0
    so_mau_b: int = 0
    so_mau_pha: int = 0
    so_kem: int = 0
    kho_in_dai: int | None = None
    kho_in_rong: int | None = None
    may_id: int | None = None
    may_ten: str | None = None
    # None = CHƯA KHAI (bài dùng số máy đề xuất) · 0 = khai "chạy đúng số, không bù". Khai
    # `int = 0` ở đây là ép NULL thành 0 ngay tại response model — form sẽ hiện 0 và người dùng
    # tưởng đã khai không-hao, trong khi bài vẫn đang cộng hao đề xuất.
    hao_hut_setup: int | None = None
    hao_hut_chay: int | None = None
    ghi_chu: str | None = None
    thanh_vien: list[ThanhVienOut] = Field(default_factory=list)
    so_to: dict = Field(default_factory=dict)          # so_to_tot · tong_to · fill_pct · han · rows
    thieu: list[str] = Field(default_factory=list)     # checklist CHẶN sẵn sàng
    canh_bao: list[str] = Field(default_factory=list)  # cảnh báo MỀM


# ============================ Nhật ký ============================
class BaiGhepActivityItem(BaseModel):
    at: datetime | None = None
    actor: str | None = None
    action: str
    detail: str | None = None


class BaiGhepActivityOut(BaseModel):
    items: list[BaiGhepActivityItem]


# ============================ Vật tư hiệu lực ============================
class VatTuHieuLucDong(BaseModel):
    pham_vi: str = Field(pattern="^(bai_ghep|lsx)$")
    lsx_id: int | None = None
    bai_ghep_id: int | None = None
    buoc_id: int | None = None
    gang_step_key: str | None = None
    ma: str
    ten_viec: str | None = None
    nhu_cau: float = 0
    nhu_cau_hien_thi: str = ""


class VatTuHieuLucNhom(BaseModel):
    loai_nhom: str
    hang_loai: str
    hang_id: int
    hang_ma: str | None = None
    hang_ten: str | None = None
    kho_rong: int = 0
    kho_dai: int = 0
    don_vi_goc: str | None = None
    tong_can: float = 0
    dong: list[VatTuHieuLucDong] = Field(default_factory=list)


class VatTuHieuLucOut(BaseModel):
    """`bo_qua` GỠ 23/09/2026 cùng lúc với `CanDoiOut.bo_qua` — xem `_gom_nhu_cau`."""

    bai_ghep_id: int
    items: list[VatTuHieuLucNhom] = Field(default_factory=list)


# ============================ Sơ đồ (dẫn xuất) ============================
# Routing ĐẦY ĐỦ của từng lệnh + các bước NGƯỜI đã khai là chạy chung. Không lưu cạnh nào: hình
# tụ-rồi-toả rơi ra từ phép co nút trên đồ thị phụ thuộc sẵn có.
class SoDoNode(BaseModel):
    step_key: str
    # Sau điểm toả là số của LƯỢT ĐI (bài chạy bao nhiêu thì bước này thật sự nhận/ra bấy nhiêu);
    # trước đó là lượt về của chính lệnh. None ở bước ngoài dòng giấy (chế bản đếm kẽm).
    so_luong_vao: float | None = None
    so_luong_ra: float | None = None
    don_vi_vao: str | None = None
    don_vi_ra: str | None = None
    hao_hut: float | None = None
    ten: str
    nhom: str | None = None
    cong_doan_id: int | None = None    # khoá điều kiện gộp: cùng công đoạn mới gộp được
    loai_buoc: str
    thu_tu: int
    gop_step_key: str | None = None    # khác None = đang bị một bước chung ĐÈ
    to_ten: str | None = None
    may_ten: str | None = None
    tong_phut: float = 0
    chiem_may_phut: float = 0
    # Dải nhanh/chậm nhất (tốc độ tối đa / tối thiểu của máy). Máy chưa khai dải ⇒ = TB.
    chiem_may_phut_min: float = 0
    chiem_may_phut_max: float = 0
    phu_thuoc_step_keys: list[str] = Field(default_factory=list)


class SoDoBuocChung(BaseModel):
    """Một lượt chạy chung — thẻ trải ngang, nhánh tụ vào trái và toả ra phải."""

    # `id` của `bai_ghep_cong_doan` — cần để neo NHÃN (cong_doan_tags). Ổn định như `step_key`:
    # cả hai sinh/mất cùng lúc theo một dòng chung (tách bài xoá cả hai). Chỉ đọc.
    id: int
    step_key: str
    ten: str
    nhom: str | None = None
    cong_doan_id: int | None = None
    loai_buoc: str
    thu_tu: int
    # `False` = bước chế bản (chung BẢN/kẽm), KHÔNG nằm trên dòng giấy → thẻ ẩn số tờ vào/ra.
    tren_giay: bool = True
    # Số của CẢ LƯỢT, tính bằng TỜ ghép: một lượt chạy thì đếm tờ, con là chuyện của điểm toả.
    so_luong_vao: float = 0
    so_luong_ra: float = 0
    don_vi_vao: str | None = None
    don_vi_ra: str | None = None
    # `san_luong_dien_giai` + `loi_quy_doi` GỠ 18/09/2026 (mg `0324`) cùng công thức sản lượng ra.
    hao_hut: float = 0          # đếm ĐÚNG MỘT LẦN cho cả lượt, ở ĐƠN VỊ VÀO
    hao_hut_pct: float = 0
    # `ra` quy về đơn vị VÀO + hệ số đã dùng — cùng bộ số `bu_hao_chi_tiet` của tính giá. Không có
    # hai số này thì dòng đổi đơn vị đọc lên vô lý và người xem không kiểm được.
    he_so_quy_doi: float = 1
    so_luong_ra_quy: float | None = None
    canh_bao_don_vi: list[str] = Field(default_factory=list)
    # ID + TÊN: <select> cần id để chọn đúng, nhãn cần tên. Chỉ trả tên là form phải lấy tên làm
    # `value` rồi so chuỗi với id — tổ đã gán vẫn hiện "— chọn tổ —".
    department_id: int | None = None
    to_ten: str | None = None
    may_id: int | None = None
    may_ten: str | None = None
    # T3: cảnh báo MỀM máy không hợp công đoạn (sai loại / vượt khổ-màu-gsm); và nhóm máy cho phép
    # để FE lọc dropdown máy theo công đoạn (bước Bế chỉ thấy máy Bế).
    may_khong_hop: list[str] = Field(default_factory=list)
    nhom_may_cho_phep: list[str] = Field(default_factory=list)
    # Tổ phụ trách công đoạn (mg `0312`) — ô chọn tổ chỉ bày các tổ này. [] = công đoạn chưa khai tổ.
    to_chon_duoc: list[int] = Field(default_factory=list)
    # Máy còn dùng của công đoạn theo thứ tự bảng máy (máy mặc định đầu). [] = công đoạn chưa khai máy.
    may_chon_duoc: list[int] = Field(default_factory=list)
    tong_phut: float = 0
    chiem_may_phut: float = 0
    # Dải nhanh/chậm nhất (tốc độ tối đa / tối thiểu của máy). Máy chưa khai dải ⇒ = TB.
    chiem_may_phut_min: float = 0
    chiem_may_phut_max: float = 0
    # SỐ GIỜ KẾ HOẠCH của bước chung — cùng hợp đồng với bước lệnh ở màn KHSX. Giá trị NGƯỜI đã
    # khai, form phải mồi lại được, không thì mở drawer là ô trống và lưu đè mất.
    so_gio_ke_hoach: float = 0
    chay_phut: float | None = None      # dẫn xuất: SL vào × 60 ÷ tốc độ máy × số lượt
    setup_phut: float = 0               # kế thừa từ máy (read-only)
    phat_sinh_phut: float = 0
    # Bóc tách thời lượng y như bước lệnh (thay giấy · thay kẽm · tra dầu · công thức chạy). Cùng
    # một `thoi_luong_buoc()` sinh ra, chỉ là trước đây bài ghép vứt đi rồi hiện MỘT dòng tổng —
    # người xem không kiểm được vì sao ra con số đó.
    thoi_luong_dien_giai: dict = Field(default_factory=dict)
    #: Chờ kỹ thuật — vào tổng thời gian dẫn, KHÔNG vào chiếm máy (mục B).
    so_luot_chay: int = 1
    # ⚠️ `khoan_rate_id` · `khoan_ten` · `khoan_chon_duoc` GỠ 18/09/2026 (mg `0320`) cùng bước lệnh:
    #    lượt chung thôi chọn đầu việc — việc khoán chọn LÚC GHI MẺ ở bàn tổ.
    vat_tus: list[dict] = Field(default_factory=list)
    khuon_ids: list[int] = Field(default_factory=list)
    #: Khuôn ĐANG chọn (mã, tên, cỡ) để bảng có chữ ngay; danh sách chọn chỉ tải khi mở ngăn bước.
    khuons: list[dict] = Field(default_factory=list)
    # Bộ phận chọn được + loại khuôn bước cần: chỉ trang bài trong Lệnh sản xuất điền.
    bo_phan_chon: list[dict] = Field(default_factory=list)
    requires_tooling: bool = False
    tooling_types: list[str] = Field(default_factory=list)
    # Lượng TÍNH SẴN cho mọi vật tư theo lượt chung này — cùng hợp đồng `{vat_tu_id, so_luong,
    # dien_giai, ly_do}` với bước lệnh. Món chưa tính ra được vẫn có mặt với `so_luong=None` kèm
    # lý do, để drawer nói được "vì sao trống" thay vì im lặng.
    vat_tu_goi_y: list[dict] = Field(default_factory=list)
    ghi_chu: str | None = None
    ma_bai_ghep: str | None = None
    # Lệnh nào bị đè + ghi chú kỹ thuật của lệnh đó (GOM, không đè — thợ chạy chung một lượt phải
    # đọc được yêu cầu của mọi khách trên tờ).
    thanh_vien: list[dict] = Field(default_factory=list)
    thieu: list[str] = Field(default_factory=list)
    # Đã khai gì đó cho lượt chung chưa — tách ra thì mất. Cờ THẬT, đừng để FE dò chuỗi `thieu`.
    da_lap_ke_hoach: bool = False


class SoDoNhanh(BaseModel):
    thanh_vien_id: int
    lsx_id: int
    lsx_ma: str | None = None
    lsx_ten: str | None = None
    customer_name: str | None = None
    han_hoan_thanh_sx: date | None = None
    #: Hạn giao khách — bài: SỚM NHẤT của các lệnh con (thay hạn SX đã gỡ 08/11/2026).
    han_giao_khach: date | None = None
    is_rush: bool = False
    mau: int = 0                       # chỉ số màu của nhánh (FE tự map sang bảng màu)
    so_con_tren_to: int = 1
    toa_step_key: str | None = None    # bước gộp cuối cùng; None = lệnh chưa gộp bước nào
    nhu_cau_to: int = 0
    du_to: int = 0            # dư TỜ ngay tại điểm toả — khác dư con ở cuối chuỗi
    # Phần giấy lệnh này gánh, chia theo CON (cùng khoá chia sản lượng). Tờ dùng chung nên không
    # có "tờ của lệnh nào" — chia được là CHI PHÍ giấy, theo diện tích chiếm trên tờ.
    phan_giay_to: int = 0
    ty_le_giay: float = 0
    du: int = 0
    san_luong_du_kien: int = 0
    buoc: list[SoDoNode] = Field(default_factory=list)   # routing ĐẦY ĐỦ, theo thứ tự


class SoDoNgoai(BaseModel):
    step_key: str
    ten: str
    lsx_ma: str | None = None


class SoDoOut(BaseModel):
    bai_ghep: dict = Field(default_factory=dict)
    nhanh: list[SoDoNhanh] = Field(default_factory=list)
    gop: list[SoDoBuocChung] = Field(default_factory=list)
    # Tiền nhiệm NGOÀI bài (vd ruột sách cùng đơn) → node bóng mờ.
    ngoai: list[SoDoNgoai] = Field(default_factory=list)


# ============================ Ghép bài trong Lệnh sản xuất (/api/lsx/bai-ghep) ============
class GhepBaiIn(BaseModel):
    lsx_ids: list[int] = Field(min_length=1)
    #: Đã tick một bài sẵn có ⇒ thêm lệnh vào bài đó.
    bai_ghep_id: int | None = None
    #: Chỉ cần khi các lệnh khác người phụ trách.
    nguoi_phu_trach_id: int | None = None


class SoConBaiIn(BaseModel):
    lsx_id: int
    so_con_tren_to: int = Field(ge=0)


class KhoLayBaiIn(BaseModel):
    rong: int = Field(gt=0)
    #: 0 = lấy cuộn.
    dai: int = Field(ge=0)


class LuuBaiIn(BaseModel):
    """Một nút lưu của trang bài: chỉ trường GỬI LÊN mới đổi. Người phụ trách không đổi ở đây."""

    giay_id: int | None = None
    kho_in_dai: int | None = Field(default=None, ge=0)
    kho_in_rong: int | None = Field(default=None, ge=0)
    tach_sau_cong_doan_id: int | None = None
    so_con: list[SoConBaiIn] | None = None
    #: Khổ giấy lấy ở kho người chọn; null = về phương án điểm cao nhất.
    giay_kho: KhoLayBaiIn | None = None
    ghi_chu: str | None = None
    #: Mốc bài lúc mở trang; khác mốc đang lưu thì người khác vừa sửa.
    updated_at: datetime | None = None


class BaiThieuOut(BaseModel):
    ma: str
    chu: str
    lsx_id: int | None = None
    step_key: str | None = None


class BaiTrongLenhOut(BaiGhepDetailOut):
    #: Mọi thứ còn chặn Sẵn sàng (đè danh sách mã của màn bài cũ).
    thieu: list[BaiThieuOut] = Field(default_factory=list)
    updated_at: datetime
    #: Kế hoạch vật tư đang giữ chỗ cho bài: trang bài chỉ đọc cho tới khi nhả.
    giu_cho_bat: bool = False
    #: Người đã chọn tay khổ giấy lấy kho (máy không tự đổi).
    giay_kho_tay: bool = False
    #: Khối Vật liệu đầu vào của bài.
    vat_lieu: VatLieuDauVaoOut | None = None
    #: NULL = tự động làm chung; có giá trị = công đoạn cuối người đã chọn làm chung.
    tach_sau_cong_doan_id: int | None = None
    #: Công đoạn mà luật tự động làm chung tới.
    tach_tu_dong: int | None = None
    #: Nguồn cột "Làm chung": bước In rồi tới các bước sau In còn khớp ở mọi lệnh
    #: (`cong_doan_id`, `ten`, `buoc` = step_key các bước con, `ra_con`).
    doan_chung: list[dict] = Field(default_factory=list)
    #: Vì sao các lệnh không in chung được (null = in chung được).
    loi_in: str | None = None
    #: Câu thiếu viết sẵn (in không chung được, lệnh chưa có công đoạn sau In).
    thieu_chu: list[str] = Field(default_factory=list)


class TinhThuOut(BaseModel):
    bai: BaiTrongLenhOut
    so_do: SoDoOut


class BuocChungLuuIn(BaseModel):
    """Sửa một bước làm chung: chỉ trường GỬI LÊN mới đổi. Không chọn máy."""

    department_id: int | None = None
    so_gio_ke_hoach: float | None = Field(default=None, ge=0)
    ghi_chu: str | None = None
    #: `[{vat_tu_id, so_luong, nguon_so_luong}]` — gửi lên là THAY cả danh sách.
    vat_tus: list[dict] | None = None
    khuon_be_ids: list[int] | None = None
    #: Mốc bài lúc mở trang, cùng luật với `LuuBaiIn`.
    updated_at: datetime | None = None


class RutLenhOut(BaseModel):
    da_tan: bool
    ma_bai: str
