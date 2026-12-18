"""Phiếu tính giá (Costing ticket) — mô hình THEO THÀNH PHẦN (component-based).

1 phiếu = header + NHIỀU "Thành phần" (mỗi thành phần = 1 tờ giấy riêng: giấy + kỹ thuật in
+ màu + gia công sau in). Mỗi thành phần lại có NHIỀU dòng "công đoạn sau in" (finishing).
Engine tính giá vốn từng thành phần rồi CỘNG lại → `tong_gia_von` / `gia_von_don`.

Thay cho mô hình 1-form cũ (số con/màu/mặt + 1 giấy nằm ngay header): các trường đó DỜI xuống
`phieu_thanh_phan`. Header chỉ giữ thông tin chung + ảnh chụp kết quả engine.

Module MỚI (song song máy tính stateless). RBAC MODULE quyền = "tinh_gia_thanh".
Các FK danh mục là MỀM (plain int) — khớp convention soft-ref của repo. FK cha-con trong phiếu
(`phieu_id`, `thanh_phan_id`) là FK THẬT để cascade xoá + quan hệ ORM.
Gotcha Postgres: JSON default = `default=list`/`default=dict` (Python), KHÔNG server_default;
Boolean default = Python True/False, KHÔNG server_default.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, true as sa_true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PhieuTinhGia(Base):
    __tablename__ = "phieu_tinh_gia"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ma: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)  # PTG-2026-0001

    # --- Thông tin phiếu ---
    ten_san_pham: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    kho_thanh_pham: Mapped[str | None] = mapped_column(String(100), nullable=True)   # spec tự do, vd "20×30×5 cm"
    so_luong: Mapped[int] = mapped_column(Integer, nullable=False, default=0)        # SL đặt

    # --- Ảnh chụp kết quả (Σ mọi thành phần) ---
    tong_gia_von: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    gia_von_don: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    result_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)   # dict engine đầy đủ
    warnings_json: Mapped[list | None] = mapped_column(JSON, nullable=True)  # list[str]

    ktv: Mapped[str | None] = mapped_column(String(255), nullable=True)     # tên người tạo (hiển thị)
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)  # → users.id: chủ sở hữu (lọc scope)
    # Ghi chú NỘI BỘ của phiếu — báo giá lập từ phiếu hiện nó ở ô "Ghi chú nội bộ" (chỉ đọc), không in.
    ghi_chu: Mapped[str | None] = mapped_column(Text, nullable=True)

    # --- Khách hàng (chọn Ở PHIẾU từ 04/10/2026, mg 0363) ---
    # Báo giá lập từ phiếu CHÉP bốn thứ này và KHÔNG sửa được ở báo giá; báo giá nháp tự theo khi
    # phiếu đổi (`quotation_service.dong_bo_nhap_theo_phieu`). Cùng khuôn với `quotes` để chép thẳng.
    customer_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)  # soft → customers.id
    delivery_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    contact_name_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_phone_snapshot: Mapped[str | None] = mapped_column(String(30), nullable=True)
    contact_title_snapshot: Mapped[str | None] = mapped_column(String(120), nullable=True)
    contact_email_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Người nhận trỏ về danh bạ (soft → customer_contacts.id): bản chụp ở trên để in, cột này để lọc
    # theo người (docs/design-ha-phuong-30-11-2026.md phần 2). Báo giá lập từ phiếu chép theo.
    contact_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    thanh_phans: Mapped[list["PhieuThanhPhan"]] = relationship(
        "PhieuThanhPhan",
        back_populates="phieu",
        order_by="PhieuThanhPhan.thu_tu",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class PhieuThanhPhan(Base):
    """1 SẢN PHẨM (dòng hạng mục) của phiếu — có SL + loại + khổ + giấy/in/màu/gia công RIÊNG → giá vốn riêng.

    (Tên bảng/lớp giữ `thanh_phan` vì lý do lịch sử; khái niệm nay là "sản phẩm": 1 phiếu = nhiều sản phẩm,
    mỗi sản phẩm tính giá vốn độc lập với `so_luong` của nó. Sách/hộp = tách thành nhiều sản phẩm: ruột/bìa/đóng cuốn.)
    """

    __tablename__ = "phieu_thanh_phan"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phieu_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("phieu_tinh_gia.id", ondelete="CASCADE"), index=True, nullable=False
    )
    thu_tu: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    loai_thanh_phan: Mapped[str] = mapped_column(String(30), nullable=False, default="to_roi")
    ten: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    # `kho_thanh_pham` / `kho_mo_rong` / `tay_gap` đã DROP (mig 0144): ô nhập gỡ từ 2026-07-29 nên
    # phiếu mới luôn rỗng, mà bản lệnh vẫn vẽ ra ba dòng "—". Khổ thành phẩm THẬT là
    # `dai_thanh_pham` / `rong_thanh_pham` ngay dưới (mm, nuôi bình bài).
    # SỐ LẺ ĐƯỢC (mig 0236, Numeric): khổ thật hay lẻ nửa
    # ly — name card 88.9×50.8 (3.5×2 inch), thư mời 215.9×279.4 (khổ letter), bìa cộng gáy 3.5mm.
    # Thời còn INTEGER, gõ 215.9 là engine trả 422 `int_from_float` và ô bình bài đứng im.
    dai_thanh_pham: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)   # mm — khổ thành phẩm ③ (bình bài)
    rong_thanh_pham: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)  # mm ★
    # Cao của HỘP (mm, mg 0470). 0 = không phải hộp: bình bài trên dài × rộng như trước. > 0: máy trải
    # hộp ra tấm rồi bình (`thanh_phan_engine.tam_de_binh`) — người dùng chỉ thấy dài, rộng, cao.
    cao_thanh_pham: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0, server_default="0")
    # Số TỜ IN mỗi sản phẩm. Sách (trang mỗi tay > 1): số tay = ceil(so_trang / trang_moi_tay).
    # Tờ rời: ceil(so_trang / số mặt in). DẪN XUẤT; engine ghi lại mỗi lần tính, người dùng không nhập.
    so_to_per_sp: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # Số TRANG NỘI DUNG của 1 sản phẩm (tờ rời 1 mặt = 1, 2 mặt = 2, sách = số trang thật) và số
    # trang mỗi tay gấp. Người dùng khai, LƯU lại (trước đây popover tính xong là mất).
    # Số tờ in: sách = SL × số tay / 1 (mỗi tờ một tay); tờ rời = ceil(SL × k / con) với
    # k = ceil(so_trang / số mặt), số mặt suy từ `quy_cach_in`.
    so_trang: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    trang_moi_tay: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    so_luong: Mapped[int] = mapped_column(Integer, nullable=False, default=0)   # SL đặt của SẢN PHẨM này (0 = lấy SL mặc định phiếu)
    don_vi_tinh: Mapped[str] = mapped_column(String(30), nullable=False, default="cái")  # ĐVT sản phẩm (text tự do) → chảy sang Báo giá
    # Nhóm GỘP KHI BÁO GIÁ: các sản phẩm cùng nhãn này (ruột + bìa của 1 cuốn) in ra báo giá
    # thành 1 DÒNG duy nhất. CHỈ ảnh hưởng báo giá — tính giá vẫn tính riêng từng dòng, và
    # xuống sản xuất vẫn tách lệnh riêng cho ruột/bìa. Trống = không gộp (1 dòng như cũ).
    nhom_bao_gia: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # ĐVT của CẢ NHÓM khi in cho khách (chọn từ danh mục Đơn vị & quy đổi, lưu TÊN như
    # `don_vi_tinh`). Ruột/bìa mỗi phần vẫn giữ ĐVT riêng của nó cho các số nội bộ; chỉ dòng GỘP
    # gửi khách mang nhãn này ("cuốn"). Trống = rơi về ĐVT của dòng ĐẦU nhóm (luật cũ), nên phiếu
    # cũ không đổi một chữ. Gắn trên từng thành phần vì nhóm chỉ là cái nhãn, không có bảng riêng —
    # mọi dòng cùng nhãn mang cùng giá trị, màn Tính giá ghi đồng loạt.
    dvt_nhom: Mapped[str | None] = mapped_column(String(30), nullable=True)
    # SẢN PHẨM TÁI BẢN đang gắn (soft → vat_tu_in_an.id, thành phẩm của khách, mg 0394): người lập
    # phiếu chọn ở ô "Sản phẩm tái bản" ⇒ chốt đơn gắn cụm vào ĐÚNG mã này. NULL = sản phẩm mới
    # (chốt đơn đẻ mã mới) — kể cả khi đã chọn rồi bấm "Tách thành sản phẩm mới".
    tai_ban_thanh_pham_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tai_ban_thanh_pham = relationship(
        "VatTuInAn",
        primaryjoin="foreign(PhieuThanhPhan.tai_ban_thanh_pham_id) == VatTuInAn.id",
        viewonly=True, lazy="selectin",
    )

    # --- Giấy ---
    giay_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)  # → giay_nguyen.id (soft)
    # Sóng của sản phẩm (24/10/2026, mg 0445): mã loại `song` của `giay_nguyen`, chọn MỘT lần cạnh
    # Giấy. Có sóng thì chuỗi phải có bước bồi hệ thống (`CD_BOI`) — số tờ sóng là SL vào của bước đó.
    song_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # → giay_nguyen.id (soft)
    kho_nguyen: Mapped[str | None] = mapped_column(String(100), nullable=True)      # nhãn hiển thị "rộng×dài" (giay_ten fallback)
    kho_nguyen_dai: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)   # mm — khổ giấy nguyên ① dài (ĐÈ danh mục khi > 0) · số lẻ được
    kho_nguyen_rong: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)  # mm — rộng ①
    don_gia_giay: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    don_gia_don_vi: Mapped[str] = mapped_column(String(8), nullable=False, default="to")   # to|tan
    nguon_giay: Mapped[str] = mapped_column(String(12), nullable=False, default="cong_ty")  # cong_ty|khach
    chua_nhip: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    # `bleed_mm` / `khe_cat_mm` đã DROP (mg 0454, 07/11/2026): bình bài lấy đúng thành phẩm ③,
    # xếp sát nhau.

    # --- In ---
    co_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    che_ban_loai: Mapped[str | None] = mapped_column(String(30), nullable=True)
    che_ban_don_gia: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    quy_cach_in: Mapped[str] = mapped_column(String(12), nullable=False, default="mot_mat")  # mot_mat|hai_mat(AB)|tu_tro|tro_nhip
    kho_in_dai: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)     # mm — khổ tờ in ② (bình bài + số lượt) · số lẻ được
    kho_in_rong: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)    # mm ★
    so_con: Mapped[int] = mapped_column(Integer, nullable=False, default=1)         # con/tờ ④ (auto bình bài; override được)
    con_auto: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)   # True: engine tự bình bài; False: dùng so_con
    # SỐ KẼM gõ tay của sản phẩm (mg 0492). NULL = dùng số máy gợi ý; có số (kể cả 0: khách cấp kẽm)
    # = dùng đúng số đó. Đổi mực / quy cách in / số trang / trang mỗi tay thì client đặt lại NULL.
    so_kem_tay: Mapped[int | None] = mapped_column(Integer, nullable=True)
    may_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)   # → may_thiet_bi.id (soft)
    don_gia_cong_in: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False, default=0)  # mực GỘP trong đơn giá

    # --- Mực in: TẬP MÃ MỰC mỗi mặt, không phải con số ---
    # `["C","M","Y","K"]` · `["K","185C"]`. C/M/Y/K là bốn mã process cố định; mọi mã khác là màu
    # pha, chuỗi tự do đã chuẩn hoá (viết hoa, bỏ khoảng trắng thừa) — KHÔNG có danh mục mực.
    #
    # Phải là TẬP chứ không phải số, vì tự trở/trở nhíp dùng chung một bộ bản nên số kẽm là
    # `|A ∪ B|`: 4 màu CMYK ở mặt A với 1 Pantone ở mặt B ra 5 kẽm, còn `max(4,1)` ra 4 — thiếu
    # đúng cái bản Pantone, ra tới máy mới lộ. Con số không mang đủ thông tin để tính hợp.
    #
    # An toàn khi gõ tự do vì hợp CHỈ tính trong phạm vi MỘT thành phần (ruột và bìa là hai bộ
    # bản riêng): mã chỉ cần thống nhất giữa mặt A và mặt B của cùng sản phẩm, tức trong tầm một
    # cái form. UI cho bấm lại mã của mặt kia thay vì gõ lại nên không lệch.
    muc_a: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    muc_b: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)

    # --- Ba số màu: nay là DẪN XUẤT của `muc_a`/`muc_b`, engine ghi lại. GIỮ NGUYÊN NGHĨA CŨ ---
    # `so_mau_a/b` = số mực PROCESS mỗi mặt; `so_mau_pha` = số mực pha PHÂN BIỆT của cả hai mặt.
    # Giữ cột + giữ nghĩa để ~28 chỗ đang đọc (công thức mực, `_may_fit`, lệnh SX, bài ghép, báo
    # giá) không phải sửa dòng nào, và để tiền mực của phiếu cũ không nhúc nhích sau backfill.
    so_mau_a: Mapped[int] = mapped_column(Integer, nullable=False, default=0)   # số màu mặt A
    so_mau_b: Mapped[int] = mapped_column(Integer, nullable=False, default=0)   # số màu mặt B
    so_mau_pha: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Ghi chú KỸ THUẬT/SX theo SẢN PHẨM (canh màu như mẫu · kẽm cũ · bù hao…) — kỹ thuật, KHÔNG giá;
    # xuống lệnh sản xuất (drawer chi tiết ấn phẩm). Khác `production_note` cấp đơn.
    ghi_chu_ky_thuat: Mapped[str | None] = mapped_column(Text, nullable=True)

    # PHÍ GIAO HÀNG của CẢ SẢN PHẨM — khoản MỘT LẦN cho toàn bộ sản lượng, KHÔNG nhân số lượng và
    # KHÔNG gắn với bước nào (khác `phieu_thanh_pham.phi_khuon` — cái đó là của một BƯỚC).
    #
    # v1: số PHẲNG người lập phiếu gõ tay. Chưa tính theo vùng/km/khối lượng — xem docs/spec-tinh-gia.md §4.9.
    #
    # ⚠️ CÓ cộng vào `gia_von_tp` (engine đẻ nó thành một dòng của nhóm "Giao hàng") ⇒ sang Báo giá
    # nó chịu markup cùng phần còn lại. Hệ quả giống tiền dao: khoản này KHÔNG co giãn theo sản
    # lượng nên khi bị chia, đơn nhỏ gánh nặng hơn đơn lớn. Đây là chủ ý, đừng "sửa" bằng cách rút
    # nó ra khỏi giá vốn. 0 = không thu tiền chở.
    phi_giao_hang: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)

    gia_von_tp: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    phieu: Mapped["PhieuTinhGia"] = relationship("PhieuTinhGia", back_populates="thanh_phans")
    thanh_phams: Mapped[list["PhieuThanhPham"]] = relationship(
        "PhieuThanhPham",
        back_populates="thanh_phan",
        order_by="PhieuThanhPham.thu_tu",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    # CHI PHÍ KHÁC: cặp (tên tự gõ, số tiền) — khoản MỘT LẦN không gắn bước nào, số dòng tuỳ ý.
    # Khác `vat_tus` ở chỗ KHÔNG trỏ danh mục và KHÔNG có công thức: đây là chỗ hứng những khoản
    # chưa ai lường trước để lập danh mục (làm kẽm ngoài, phí thiết kế, tiền mẫu).
    chi_phi_khacs: Mapped[list["PhieuChiPhiKhac"]] = relationship(
        "PhieuChiPhiKhac",
        back_populates="thanh_phan",
        order_by="PhieuChiPhiKhac.thu_tu",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class PhieuThanhPham(Base):
    """1 dòng công đoạn gia công sau in (finishing) của 1 thành phần."""

    __tablename__ = "phieu_thanh_pham"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    thanh_phan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("phieu_thanh_phan.id", ondelete="CASCADE"), index=True, nullable=False
    )
    thu_tu: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cong_doan_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)  # → cong_doan.id (soft)
    ten: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    don_gia: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    so_luong: Mapped[int] = mapped_column(Integer, nullable=False, default=0)   # 0 = dùng SL đặt
    bu_hao: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    so_mat: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    so_vi_tri: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dien_tich: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)  # cm²/thành phẩm
    nha_cung_cap: Mapped[str | None] = mapped_column(String(150), nullable=True)   # thuê ngoài
    ghi_chu: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # PHÍ KHUÔN của CHÍNH bước này — khoản MỘT LẦN (không nhân số lượng).
    #
    # Chỉ có nghĩa khi công đoạn nguồn bật `requires_tooling` với `tooling_type = khuon_be` (ép kim /
    # khung lụa gỡ 01/10/2026). Phiếu KHÔNG chọn con khuôn nào trong danh mục Khuôn — chỉ có phí này
    # và `khuon_nguon`; chọn khuôn cụ thể là việc của bước lệnh SX. `kem` KHÔNG có ô: bản kẽm là vật tư tiêu hao, mỗi
    # bài phơi mới, và tiền nó đã nằm trong công thức của bước chế bản (`so_kem × đơn giá`) — thêm
    # ô là tính hai lần.
    #
    # 0 / để trống = DÙNG LẠI dao cũ ⇒ không tính tiền. Đúng thông lệ ngành: phí dao thu ở đơn đầu,
    # dao giữ lại trong kho, đơn tái đặt không thu lại.
    #
    # ⚠️ CÓ cộng vào `gia_von_tp` — engine đẻ nó thành một dòng tiền trong nhóm Công đoạn (chốt
    # 15/08/2026: gộp để báo giá chỉ còn MỘT dòng). Nghĩa là tiền dao BỊ CHIA theo sản lượng: cùng
    # con dao 734.300đ, đơn 500 cuốn gánh 1.469 đ/cuốn còn đơn 5.000 cuốn chỉ 147 đ/cuốn. Đây là
    # đánh đổi đã biết và đã chọn, KHÔNG phải lỗi — đừng "sửa" bằng cách rút nó ra khỏi giá vốn.
    phi_khuon: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)
    # NGUỒN KHUÔN — sale trả lời ĐÚNG MỘT CÂU: dao này có sẵn hay phải làm mới (chốt 04/09/2026).
    #
    # Trước đây chỉ có ô tiền ở trên, với quy ước NGẦM "để trống = dùng dao cũ" — nên hệ thống
    # không phân biệt được "đã cân nhắc và dùng dao cũ" với "quên nhập". Kế hoạch đọc phiếu không
    # biết sale định thế nào, tới lúc lập lệnh mới lòi ra phải đặt dao mới: mất tiền và mất luôn
    # thời gian chờ dao.
    #
    # NULL = chưa chọn (phiếu cũ, hoặc người lập bỏ qua) → engine giữ nguyên lời nhắc như trước.
    #
    # Ô "Dự kiến có khuôn" đi kèm (`khuon_ngay_du_kien`) ĐÃ GỠ 06/09/2026, migration `0269`: nó chỉ
    # là DỰ TRÙ, không nơi nào đọc. Ngày dự kiến bên kho khuôn (`khuon_be.ngay_ve_du_kien`) sau đó
    # cũng gỡ nốt (mg `0293`) — không còn mốc "bao giờ có dao" ở đâu trong hệ, chỉ còn tình trạng.
    khuon_nguon: Mapped[str | None] = mapped_column(String(10), nullable=True)  # co_san|lam_moi
    # 🔴 NGƯNG 01/10/2026 (mg `0359`): ba ô Dài/Rộng/Số khuôn của khuôn ÉP KIM + ba chip công thức
    # `dai_khuon`/`rong_khuon`/`so_khuon` đã gỡ — API không còn nhận/trả, engine không còn bơm. Cột
    # GIỮ nguyên (không drop) để tra dữ liệu cũ; `server_default` để insert không ghi chúng vẫn qua
    # được ràng buộc NOT NULL.
    dai_khuon: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0, server_default="0")
    rong_khuon: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0, server_default="0")
    so_khuon: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    thanh_phan: Mapped["PhieuThanhPhan"] = relationship("PhieuThanhPhan", back_populates="thanh_phams")
    # VẬT TƯ CỦA BƯỚC (spec 2026-10-01): chép từ công đoạn lúc thêm bước, thêm/xoá bớt được.
    vat_tus: Mapped[list["PhieuBuocVatTu"]] = relationship(
        "PhieuBuocVatTu", back_populates="buoc", order_by="PhieuBuocVatTu.thu_tu",
        cascade="all, delete-orphan", passive_deletes=True,
        # selectin: nạp vật tư của MỌI bước trong MỘT câu thay vì mỗi bước một câu lazy-load.
        lazy="selectin",
    )
    # KHUÔN CỦA BƯỚC (12/12/2026): nhiều dòng, mỗi dòng có sẵn hoặc làm mới. `phi_khuon` ở trên là
    # TỔNG các dòng làm mới, máy chủ chốt lúc lưu (`services/ptg_khuon.py`).
    khuons: Mapped[list["PhieuThanhPhamKhuon"]] = relationship(
        "PhieuThanhPhamKhuon", order_by="PhieuThanhPhamKhuon.thu_tu",
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin",
    )


class PhieuThanhPhamKhuon(Base):
    """Một khuôn của một bước trong phiếu tính giá."""

    __tablename__ = "phieu_thanh_pham_khuon"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phieu_thanh_pham_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("phieu_thanh_pham.id", ondelete="CASCADE"), index=True, nullable=False
    )
    thu_tu: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    nguon: Mapped[str] = mapped_column(String(10), nullable=False)               # co_san|lam_moi
    khuon_be_id: Mapped[int | None] = mapped_column(Integer, nullable=True)      # → khuon_be.id (soft), chỉ có sẵn
    loai: Mapped[str | None] = mapped_column(String(16), nullable=True)
    dai_cm: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    rong_cm: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    chi_phi: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)


class SanPhamTaiBan(Base):
    """⚠️ NGƯNG GHI/ĐỌC từ 11/10/2026 (mg 0394): cấu hình tái bản nay nằm trên chính mã thành phẩm
    của khách (`vat_tu_in_an.cau_hinh_tai_ban`), tra theo KHÁCH chứ không theo tên. Giữ bảng theo lệ
    không drop; mg 0394 chép cấu hình từ đây sang mã thành phẩm một lần.

    Kho cấu hình sản phẩm ĐÃ TỪNG chốt đơn — tra theo TÊN để tái bản (docs/spec-san-pham-tai-ban.md).

    1 dòng = ảnh chụp NGUYÊN cấu hình kỹ thuật của 1 `phieu_thanh_phan` (giấy/in/màu/công đoạn/vật
    tư) tại thời điểm CHỐT ĐƠN — dạng `ThanhPhanIn`, KHÔNG có số lượng của đơn / giá vốn đã tính /
    số bài in & số màu dẫn xuất. `ten_chuan_hoa` (bỏ dấu, lowercase, gộp khoảng trắng) là khoá DÙNG
    CHUNG toàn hệ thống — không lọc khách hàng; cùng tên thì lần chốt sau GHI ĐÈ. Nguồn ghi DUY NHẤT
    là `OrderService.confirm()` (`san_pham_tai_ban_service.snapshot_tu_thanh_phan`) — không có
    API tạo/sửa tay.
    """

    __tablename__ = "san_pham_tai_ban"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ten: Mapped[str] = mapped_column(String(255), nullable=False)
    ten_chuan_hoa: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    cau_hinh_json: Mapped[dict] = mapped_column(JSON, nullable=False)   # dạng ThanhPhanIn (kèm thanh_phams/vat_tus)
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)   # → users.id (soft)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class PhieuVatTu(Base):
    """NGƯNG ĐỌC/GHI từ 01/10/2026 — thay bằng `PhieuBuocVatTu` (vật tư theo BƯỚC). Giữ bảng + class
    (không drop, quy ước dự án; script seed cũ còn tạo trực tiếp).

    1 dòng VẬT TƯ IN ẤN (mực/màng/keo…) của 1 thành phần → NGUYÊN VẬT LIỆU.

    Trỏ 1 mã `vat_tu_id` (soft → vat_tu_in_an.id). Engine kéo `cong_thuc_gia` + `don_gia` +
    `don_vi_gia` từ danh mục rồi thế biến vào — giống hệt Giấy. `don_gia` ở đây = ghi đè
    (0 = lấy theo danh mục). `so_luong` (0 = SL đặt) chỉ để công thức dùng nếu cần.
    """

    __tablename__ = "phieu_vat_tu"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    thanh_phan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("phieu_thanh_phan.id", ondelete="CASCADE"), index=True, nullable=False
    )
    thu_tu: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    vat_tu_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)  # → vat_tu_in_an.id (soft)
    ten: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    don_gia: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False, default=0)  # 0 = lấy danh mục
    so_luong: Mapped[int] = mapped_column(Integer, nullable=False, default=0)   # 0 = dùng SL đặt
    ghi_chu: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )



class PhieuBuocVatTu(Base):
    """Một VẬT TƯ của một BƯỚC trong phiếu tính giá (spec 2026-10-01 Đ3).

    Chép từ danh sách vật tư của công đoạn lúc thêm bước (ở frontend); người lập phiếu thêm/xoá
    bớt được. Vắng dòng = đã xoá — KHÔNG tự mọc lại khi mở phiếu. `gia_tri_chip` = {mã chip: số}
    cho các chip riêng của vật tư (xem `vat_tu_chip`); lệnh sản xuất chép nó xuống bước lệnh.
    Không có đơn giá riêng: giá chỉ tính theo công thức của vật tư. Replace-all như mọi bảng con của
    phiếu, nên id đổi mỗi lần lưu — không nơi nào được ghim `phieu_buoc_vat_tu.id`."""

    __tablename__ = "phieu_buoc_vat_tu"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    thanh_pham_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("phieu_thanh_pham.id", ondelete="CASCADE"), index=True, nullable=False
    )
    thu_tu: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Món thuộc danh mục nào (18/10/2026, mg 0419). Từ 24/10/2026 (mg 0445) giấy/sóng chọn ở SẢN PHẨM
    # (`phieu_thanh_phan.giay_id`/`song_id`), bước chỉ còn `vat_tu` — máy chủ chặn `giay` ở bước.
    hang_loai: Mapped[str] = mapped_column(
        String(10), nullable=False, default="vat_tu", server_default="vat_tu")
    vat_tu_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)  # → vat_tu_in_an.id | giay_nguyen.id (soft)
    gia_tri_chip: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    buoc: Mapped["PhieuThanhPham"] = relationship("PhieuThanhPham", back_populates="vat_tus")


class PhieuChiPhiKhac(Base):
    """1 dòng CHI PHÍ KHÁC của 1 sản phẩm — cặp (tên tự gõ, số tiền), khoản MỘT LẦN.

    Ô để hứng những khoản có thật mà hệ thống không có chỗ khai: làm kẽm ngoài, phí thiết kế,
    tiền mẫu, cước gửi bản… Người lập phiếu gõ TÊN tự do — máy KHÔNG hiểu chữ đó là gì, không tra
    danh mục, không suy ra công đoạn nào; nó chỉ ghi nhận đúng cái tên ấy để người đọc phiếu sau
    này biết tiền đi đâu.

    MỘT LẦN cho cả sản lượng, KHÔNG nhân số lượng — cùng bản chất với `phieu_thanh_phan.
    phi_giao_hang` và `phieu_thanh_pham.phi_khuon`, khác cả hai ở chỗ không gắn bước nào và số
    dòng thì tuỳ ý.

    ⚠️ CÓ cộng vào `gia_von_tp` (engine đẻ mỗi dòng thành một dòng tiền của nhóm kết quả
    `chi_phi_khac`) ⇒ sang Báo giá nó chịu markup cùng phần còn lại, và BỊ CHIA theo sản lượng:
    800.000đ làm kẽm thì đơn 10.000 hộp gánh 80 đ/hộp, đơn 1.000 hộp gánh 800 đ/hộp. Giống tiền
    dao và tiền chở, đây là chủ ý — đừng "sửa" bằng cách rút nó ra khỏi giá vốn.

    KHÔNG xuống tới màn xưởng: `lsx_service._tinh_dong` chỉ chép các trường VÔ HƯỚNG của phiếu vào
    `quy_cach_json`, danh sách này là `list` nên bị bộ lọc ở đó bỏ qua — thợ không thấy tiền.
    """

    __tablename__ = "phieu_chi_phi_khac"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    thanh_phan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("phieu_thanh_phan.id", ondelete="CASCADE"), index=True, nullable=False
    )
    thu_tu: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Tên khoản chi — CHỮ TỰ DO người lập phiếu gõ ("làm kẽm", "phí thiết kế"). Không có danh mục
    # để chọn: cái hay rơi vào đây đúng là thứ chưa ai lường trước để lập danh mục.
    ten: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    so_tien: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    thanh_phan: Mapped["PhieuThanhPhan"] = relationship("PhieuThanhPhan", back_populates="chi_phi_khacs")
