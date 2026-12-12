"""Danh mục KHUÔN — kho khuôn bế dùng chung của xưởng (master data nhẹ).

Mỗi con dao làm riêng cho hình của 1 ấn phẩm; đơn lặp lại thì lôi dao cũ ra dùng. Khai để TÌM LẠI:
mã / tên ấn phẩm / khách / loại / ghi chú.

Từ 16/08/2026 (mg 0205) danh mục này ĐƯỢC NỐI: bước của lệnh sản xuất trỏ vào đây qua
`lsx_cong_doan.khuon_be_id`. Người cấu hình lệnh chọn "dùng dao có sẵn" (lọc theo khách + loại) hoặc
"làm dao mới" — nhánh sau tạo thẳng một dòng ở đây. Đó là lý do hai
cột `khach_hang_id` + `loai` phải có: không lọc được thì ô chọn bày cả kho, người ta tìm không ra
rồi đặt làm con dao đã có.

Bốn loại từ 12/12/2026: bế đứt, bế nổi, ép kim, FIM (xem `LOAI_KHUON`).

PHIẾU TÍNH GIÁ KHÔNG ĐỌC danh mục này. Phiếu chỉ hỏi một câu "có sẵn hay làm mới" kèm phí làm
khuôn (`phieu_thanh_pham.khuon_nguon` / `phi_khuon`), không chọn con khuôn nào. Chọn khuôn cụ thể
là việc ở bước của lệnh sản xuất — nên khai danh mục này KHÔNG phải điều kiện để tính giá.

Khung lụa gỡ ngày 01/10/2026; dòng cũ vẫn đọc được.
11/12/2026 bỏ hẳn "Số kệ / vị trí lưu" và "Tình trạng" (mg 0511).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, true as sa_true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base

# Bốn loại khuôn (12/12/2026), chạy giống hệt nhau qua cả luồng. Mã `khuon_be` giữ nguyên, chỉ
# đổi chữ thành "Khuôn bế đứt"; `khuon_ep` gỡ ngày 01/10/2026 nay dùng lại. Công đoạn khai các loại
# này ở `cong_doan.tooling_types`, ô chọn khuôn ở bước lệnh lọc bằng cách so thẳng mã.
LOAI_KHUON = ("khuon_be", "khuon_be_noi", "khuon_ep", "fim")

#: NGUỒN NHÃN DUY NHẤT của loại khuôn ở backend (Excel, nhật ký, tên dòng tiền, phiếu in).
#: `khung_lua` đã gỡ, giữ nhãn cho dòng cũ.
NHAN_LOAI_KHUON: dict[str, str] = {
    "khuon_be": "Khuôn bế đứt",
    "khuon_be_noi": "Khuôn bế nổi",
    "khuon_ep": "Khuôn ép kim",
    "fim": "FIM",
    "khung_lua": "Khung lụa",
}


def _so_cm(v) -> str:
    return f"{float(v):.2f}".rstrip("0").rstrip(".").replace(".", ",")


def chu_kich_thuoc(dai, rong) -> str:
    """"5,1 × 9,3 cm". Thiếu một cạnh thì rỗng: nửa kích thước không nói được khuôn nào."""
    if not dai or not rong:
        return ""
    return f"{_so_cm(dai)} × {_so_cm(rong)} cm"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class KhuonBe(Base):
    """1 dòng = 1 khuôn bế đã khai báo (vd khuôn hộp bánh của khách A)."""

    __tablename__ = "khuon_be"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ma: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)  # KB-####
    ten: Mapped[str] = mapped_column(String(200), nullable=False)            # tên khuôn / ấn phẩm áp dụng
    khach_hang_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id"), index=True, nullable=True
    )
    # Loại khuôn (`LOAI_KHUON`) — ô chọn khuôn ở bước lệnh lọc theo cột này. Nullable: 6 dòng có sẵn từ trước chưa ai phân loại, ép NOT NULL là phải đoán hộ.
    loai: Mapped[str | None] = mapped_column(String(16), index=True, nullable=True)
    ghi_chu: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Kích thước tính cm, không bắt buộc (mg 0512).
    dai_cm: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    rong_cm: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    # Người phụ trách → users.id (soft ref). Khuôn làm mới từ lệnh thì chép người phụ trách lệnh;
    # sửa được ở màn Khuôn.
    nguoi_phu_trach_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    # Lệnh đã LÀM MỚI ra khuôn này → lsx.id (soft ref). Trống = khuôn khai tay (khuôn cũ đang có
    # trên kệ). Máy chủ ghi, API danh mục không nhận. Lương khoán đọc cột này để biết lần chạy đầu
    # có phải "Khuôn mới" không.
    lam_moi_lsx_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # `lazy="joined"` chứ KHÔNG tra tên khách trong property: màn danh mục trả 20 dòng/trang, tra
    # từng dòng là 20 query thừa mỗi lần mở màn (N+1). Quan hệ many-to-one nên JOIN không nhân dòng.
    khach_hang = relationship("Customer", lazy="joined")

    nguoi_phu_trach = relationship(
        "User", primaryjoin="foreign(KhuonBe.nguoi_phu_trach_id) == User.id",
        viewonly=True, lazy="joined",
    )

    @property
    def nguoi_phu_trach_ten(self) -> str | None:
        u = self.nguoi_phu_trach
        return (u.name or u.username) if u is not None else None

    @property
    def don_vi_gia(self) -> str:
        """Kho đếm khuôn theo "cái": cột chung `don_vi_gia` của mặt hàng kho đọc ra hằng số này."""
        return "cai"

    don_vi_them = None

    @property
    def khach_hang_ten(self) -> str | None:
        """Tên khách để bày ra màn — `KhuonBeRow` đọc được nhờ `from_attributes=True`."""
        return self.khach_hang.name if self.khach_hang is not None else None

    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=sa_true(), default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
