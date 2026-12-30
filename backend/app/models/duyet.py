"""Bảng của bộ máy duyệt tự cấu hình (cột theo qt-mold `202611211900_create_approval` và `202612141000`).

Bộ máy không biết gì về báo giá hay đơn mua: chứng từ trỏ bằng cặp (`loai`, `ban_ghi_id`), không FK.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _gio(**kw):
    return mapped_column(DateTime(timezone=True), **kw)


class DuyetLuong(Base):
    """Luồng của một loại chứng từ: bật tắt và bản đang dùng."""

    __tablename__ = "duyet_luong"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    loai: Mapped[str] = mapped_column(String(48), nullable=False, unique=True)
    bat: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    ban_hien_tai: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    tao_luc: Mapped[datetime] = _gio(default=_utcnow, nullable=False)
    sua_luc: Mapped[datetime] = _gio(default=_utcnow, onupdate=_utcnow, nullable=False)


class DuyetLuongBan(Base):
    """Một bản đã lưu của luồng, không sửa sau khi lưu."""

    __tablename__ = "duyet_luong_ban"
    __table_args__ = (UniqueConstraint("luong_id", "so_ban", name="uq_duyet_luong_ban"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    luong_id: Mapped[int] = mapped_column(Integer, ForeignKey("duyet_luong.id"), nullable=False)
    so_ban: Mapped[int] = mapped_column(Integer, nullable=False)
    so_do: Mapped[dict] = mapped_column(JSON, nullable=False)
    nguoi_luu_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    luu_luc: Mapped[datetime] = _gio(default=_utcnow, nullable=False)


class DuyetNhatKyLuong(Base):
    """Thay đổi của luồng không sinh bản mới (bật, tắt Cần duyệt)."""

    __tablename__ = "duyet_nhat_ky_luong"
    __table_args__ = (Index("ix_duyet_nhat_ky_luong", "luong_id", "luc"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    luong_id: Mapped[int] = mapped_column(Integer, ForeignKey("duyet_luong.id"), nullable=False)
    viec: Mapped[str] = mapped_column(String(32), nullable=False)
    gia_tri: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nguoi_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    luc: Mapped[datetime] = _gio(default=_utcnow, nullable=False)


class DuyetLuot(Base):
    """Một lần gửi duyệt của một chứng từ: ảnh chụp đường đi, người duyệt và tiến độ từng bước."""

    __tablename__ = "duyet_luot"
    __table_args__ = (
        UniqueConstraint("loai", "ban_ghi_id", "vong", name="uq_duyet_luot_vong"),
        Index("ix_duyet_luot_nguoi_gui", "nguoi_gui_id", "gui_luc"),
        Index("ix_duyet_luot_trang_thai", "trang_thai", "bao_luc"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    loai: Mapped[str] = mapped_column(String(48), nullable=False)
    ban_ghi_id: Mapped[int] = mapped_column(Integer, nullable=False)
    vong: Mapped[int] = mapped_column(Integer, nullable=False)
    #: Mã chứng từ lúc gửi, để Hộp thư liệt kê mà không đọc chứng từ.
    so: Mapped[str | None] = mapped_column(String(64), nullable=True)
    luong_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    luong_ban_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ten_luong: Mapped[str | None] = mapped_column(String(200), nullable=True)
    #: Mọi bước kèm thiết lập, nhóm người duyệt chụp lúc gửi, và mỗi bước đi tới đâu.
    anh_chup: Mapped[dict] = mapped_column(JSON, nullable=False)
    #: Đường đã đi trên sơ đồ: các ô, nhánh đã chọn, giá trị đã đọc.
    duong_di: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    #: Bước thấp nhất đang chạy; None khi đã kết thúc.
    buoc: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: Mọi bước đang chờ (chạy song song thì nhiều).
    buoc_dang_cho: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    #: running, approved, returned, rejected, withdrawn, cancelled.
    trang_thai: Mapped[str] = mapped_column(String(16), nullable=False)
    nguoi_gui_id: Mapped[int] = mapped_column(Integer, nullable=False)
    gui_luc: Mapped[datetime] = _gio(default=_utcnow, nullable=False)
    ket_thuc_luc: Mapped[datetime | None] = _gio(nullable=True)
    #: Bước đã trả về người lập: gửi lại thì tiếp từ đây nếu bước đó khai vậy.
    buoc_tra_ve: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: Lúc đã báo người gửi kết quả; lượt quét gửi phần còn sót.
    bao_luc: Mapped[datetime | None] = _gio(nullable=True)


class DuyetViec(Base):
    """Việc duyệt: một người ở một bước của một lượt, kể cả hỏi ý kiến, người thêm và chuyển."""

    __tablename__ = "duyet_viec"
    __table_args__ = (
        Index("ix_duyet_viec_nguoi", "nguoi_id", "trang_thai"),
        Index("ix_duyet_viec_han", "trang_thai", "han_luc"),
        Index("ix_duyet_viec_nhac", "trang_thai", "nhac_luc"),
        Index("ix_duyet_viec_bao", "trang_thai", "bao_luc"),
        Index("ix_duyet_viec_luot", "luot_id"),
        Index("ix_duyet_viec_ban_ghi", "loai", "ban_ghi_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    luot_id: Mapped[int] = mapped_column(Integer, ForeignKey("duyet_luot.id"), nullable=False)
    loai: Mapped[str] = mapped_column(String(48), nullable=False)
    ban_ghi_id: Mapped[int] = mapped_column(Integer, nullable=False)
    buoc: Mapped[int] = mapped_column(Integer, nullable=False)
    #: Bước bị trả về rồi chạy lại là một lần mới; việc cũ giữ làm lịch sử.
    lan: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    nguoi_id: Mapped[int] = mapped_column(Integer, nullable=False)
    #: original, after, with, transfer, consult, escalate.
    kieu: Mapped[str] = mapped_column(String(16), nullable=False)
    #: Việc mà bước thêm treo vào: người hỏi ý kiến, người được thêm sau.
    cha_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    nguoi_them_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uy_quyen_tu_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: pending, waiting, queued, approved, rejected, transferred, agreed, disagreed, notNeeded, cancelled.
    trang_thai: Mapped[str] = mapped_column(String(16), nullable=False)
    y_kien: Mapped[str | None] = mapped_column(Text, nullable=True)
    #: Do hệ thống quyết: previousLevel (đã duyệt ở bước trước), overdue (quá hạn).
    tu_dong: Mapped[str | None] = mapped_column(String(16), nullable=True)
    quyet_luc: Mapped[datetime | None] = _gio(nullable=True)
    han_luc: Mapped[datetime | None] = _gio(nullable=True)
    nhac_luc: Mapped[datetime | None] = _gio(nullable=True)
    da_nhac_luc: Mapped[datetime | None] = _gio(nullable=True)
    qua_han_xu_ly_luc: Mapped[datetime | None] = _gio(nullable=True)
    bao_luc: Mapped[datetime | None] = _gio(nullable=True)
    tao_luc: Mapped[datetime] = _gio(default=_utcnow, nullable=False)


class DuyetUyQuyen(Base):
    """"Từ A đến B, việc duyệt của tôi giao cho X". Một bậc, không nối tiếp."""

    __tablename__ = "duyet_uy_quyen"
    __table_args__ = (
        Index("ix_duyet_uy_quyen_tu", "tu_nguoi_id", "ket_thuc"),
        Index("ix_duyet_uy_quyen_den", "den_nguoi_id", "ket_thuc"),
        Index("ix_duyet_uy_quyen_bat_dau", "da_bat_dau_luc", "bat_dau"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tu_nguoi_id: Mapped[int] = mapped_column(Integer, nullable=False)
    den_nguoi_id: Mapped[int] = mapped_column(Integer, nullable=False)
    bat_dau: Mapped[datetime] = _gio(nullable=False)
    ket_thuc: Mapped[datetime] = _gio(nullable=False)
    #: Danh sách khóa loại chứng từ; None là mọi loại.
    cac_loai: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    #: Việc đang chờ lúc bắt đầu cũng chuyển sang người nhận.
    chuyen_viec_cu: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    nguoi_tao_id: Mapped[int] = mapped_column(Integer, nullable=False)
    tao_luc: Mapped[datetime] = _gio(default=_utcnow, nullable=False)
    da_bat_dau_luc: Mapped[datetime | None] = _gio(nullable=True)
    huy_luc: Mapped[datetime | None] = _gio(nullable=True)
