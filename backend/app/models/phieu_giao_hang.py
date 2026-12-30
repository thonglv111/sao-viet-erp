"""Phiếu giao hàng (docs/superpowers/specs/2026-12-24-phieu-giao-hang-design.md) — bản cài tắt Giao hàng.

Một đầu phiếu gộp nhiều đơn cùng khách, cùng kho. Bên dưới mỗi đơn vẫn một yêu cầu giao và một chuyến (đơn
thương mại: một lượt xuất), nên số đã giao, tiến độ đơn và hóa đơn đọc như cũ. Năm bảng đó và đề nghị kho trỏ
ngược lên phiếu bằng cột `phieu_giao_hang_id` (soft ref).

Chỉ LƯU trạng thái mà phiếu tự sở hữu. Sau khi gửi kho, mọi trạng thái (chờ kho, chờ lập hóa đơn, hoàn
thành, đã trả hàng) tính từ phiếu kho và hóa đơn thật.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    false as sa_false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base

PGH_NHAP = "nhap"
PGH_CHO_DUYET = "cho_duyet"
PGH_BI_TRA_LAI = "bi_tra_lai"
PGH_DA_GUI_KHO = "da_gui_kho"
PGH_DA_HUY = "da_huy"
PGH_TRANG_THAI = (PGH_NHAP, PGH_CHO_DUYET, PGH_BI_TRA_LAI, PGH_DA_GUI_KHO, PGH_DA_HUY)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PhieuGiaoHang(Base):
    __tablename__ = "phieu_giao_hang"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ma: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)
    # Để trống được vì dữ liệu cũ có đơn không gắn khách, đề nghị kho không ghi kho.
    customer_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    kho_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("kho_hang.id"), index=True, nullable=True)
    ngay_giao: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    dia_chi: Mapped[str] = mapped_column(String(500), nullable=False, server_default="", default="")
    nguoi_nhan: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sdt_nguoi_nhan: Mapped[str | None] = mapped_column(String(30), nullable=True)
    bien_so_xe: Mapped[str | None] = mapped_column(String(30), nullable=True)
    ghi_chu: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    #: Không dùng nữa (28/12/2026, mẫu in chọn lúc in). Giữ cột vì migration dựng phiếu cũ còn ghi vào.
    in_khong_tien: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=sa_false(), default=False)
    trang_thai: Mapped[str] = mapped_column(
        String(16), index=True, nullable=False, server_default=PGH_NHAP, default=PGH_NHAP)
    ly_do_huy: Mapped[str | None] = mapped_column(String(500), nullable=True)
    nguoi_lap_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True)
    nguoi_xac_nhan_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    xac_nhan_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Tăng mỗi lần sửa: ai lưu bằng bản cũ bị báo, không đè người khác.
    ban_sua: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1", default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    dong: Mapped[list["PhieuGiaoHangDong"]] = relationship(
        "PhieuGiaoHangDong", back_populates="phieu", cascade="all, delete-orphan",
        order_by="PhieuGiaoHangDong.thu_tu, PhieuGiaoHangDong.id")

    __table_args__ = (
        CheckConstraint(
            "trang_thai IN ('nhap','cho_duyet','bi_tra_lai','da_gui_kho','da_huy')",
            name="chk_phieu_giao_hang_trang_thai"),
    )


class PhieuGiaoHangDong(Base):
    """Một mặt hàng giao. `order_line_id` là dòng ĐẦU cụm (ruột và bìa của một sản phẩm là một dòng)."""

    __tablename__ = "phieu_giao_hang_dong"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phieu_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("phieu_giao_hang.id", ondelete="CASCADE"), index=True, nullable=False)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id"), index=True, nullable=False)
    order_line_id: Mapped[int] = mapped_column(Integer, ForeignKey("order_lines.id"), index=True, nullable=False)
    so_luong: Mapped[int] = mapped_column(
        Integer, CheckConstraint("so_luong > 0", name="chk_phieu_giao_hang_dong_so_luong"), nullable=False)
    thu_tu: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", default=0)
    gio_len_xe: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    phieu: Mapped["PhieuGiaoHang"] = relationship("PhieuGiaoHang", back_populates="dong")
