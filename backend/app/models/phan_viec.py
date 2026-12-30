"""Bảng của phân việc (cột theo qt-mold `202611212200_create_assignment` và `202612301300_work_receivers`).

Một việc là "lập chứng từ B từ chứng từ A". Chứng từ trỏ bằng cặp (loại, id), không FK, như bộ máy duyệt.
Hàng chờ thuộc một VAI (vai nhận loại chứng từ phải lập), không thuộc phòng.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON, BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base

#: Trạng thái của việc.
VIEC_CHO = "cho"            # trong hàng chờ của vai, chưa có người
VIEC_DA_GIAO = "da_giao"
VIEC_XONG = "xong"
VIEC_HUY = "huy"            # chứng từ nguồn bị hủy hay đóng trước khi việc xong

#: Ba cách một vai nhận việc.
CACH_CHIA = "chia"                # trưởng phòng chia
CACH_AI_RANH = "nhan"             # ai rảnh thì nhận
CACH_MOT_NGUOI = "mot_nguoi"      # luôn giao một người


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _gio(**kw):
    return mapped_column(DateTime(timezone=True), **kw)


class PhanViecKhau(Base):
    """Cấu hình một khâu. Khâu chưa ai sửa thì không có dòng: đang bật, không có hạn."""

    __tablename__ = "phan_viec_khau"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    khau: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    bat: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    han_chia_gio: Mapped[int | None] = mapped_column(Integer, nullable=True)
    han_lam_gio: Mapped[int | None] = mapped_column(Integer, nullable=True)
    so_ban: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    nguoi_sua_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sua_luc: Mapped[datetime] = _gio(default=_utcnow, onupdate=_utcnow, nullable=False)


class PhanViecKhauBan(Base):
    """Mỗi lần lưu cấu hình khâu là một bản; việc giữ bản lúc nó được sinh (hạn của nó)."""

    __tablename__ = "phan_viec_khau_ban"
    __table_args__ = (UniqueConstraint("khau_id", "so_ban", name="uq_phan_viec_khau_ban"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    khau_id: Mapped[int] = mapped_column(Integer, ForeignKey("phan_viec_khau.id"), nullable=False)
    so_ban: Mapped[int] = mapped_column(Integer, nullable=False)
    noi_dung: Mapped[dict] = mapped_column(JSON, nullable=False)
    nguoi_luu_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    luu_luc: Mapped[datetime] = _gio(default=_utcnow, nullable=False)


class PhanViecNhan(Base):
    """Vai nào nhận việc lập một loại chứng từ. Loại không ai nhận thì không sinh việc."""

    __tablename__ = "phan_viec_nhan"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    loai_chung_tu: Mapped[str] = mapped_column(String(48), nullable=False, unique=True)
    vai_id: Mapped[int] = mapped_column(Integer, ForeignKey("roles.id", ondelete="CASCADE"),
                                        nullable=False, index=True)
    cach: Mapped[str] = mapped_column(String(16), nullable=False)
    #: Chỉ dùng với cách `mot_nguoi`.
    nguoi_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    so_ban: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    nguoi_sua_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sua_luc: Mapped[datetime] = _gio(default=_utcnow, onupdate=_utcnow, nullable=False)


class PhanViecSo(Base):
    """Còn lại của một việc ở lần đo gần nhất, để danh sách không đo lại từng chứng từ."""

    __tablename__ = "phan_viec_so"

    viec_id: Mapped[int] = mapped_column(Integer, ForeignKey("phan_viec.id", ondelete="CASCADE"),
                                         primary_key=True, autoincrement=False)
    #: Số lượng, số món hay số dòng; với khâu thu chi là số tiền.
    con: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    #: Chỉ khâu có tiền; router chỉ trả cho người xem được chứng từ phải lập.
    tien: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    #: Đã làm, và đơn vị khi mọi món cùng một đơn vị (mg 0540).
    da: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    don_vi: Mapped[str | None] = mapped_column(String(32), nullable=True)


class PhanViecDoLai(Base):
    """Chứng từ mà phép đo việc bị lỗi lúc lưu: chứng từ vẫn lưu, lượt quét đo lại rồi xóa dòng."""

    __tablename__ = "phan_viec_do_lai"
    __table_args__ = (UniqueConstraint("loai", "ban_ghi_id", name="uq_phan_viec_do_lai"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    #: Loại chứng từ nguồn; `users` là người cần đưa việc về hàng.
    loai: Mapped[str] = mapped_column(String(48), nullable=False)
    ban_ghi_id: Mapped[int] = mapped_column(Integer, nullable=False)
    loi: Mapped[str | None] = mapped_column(Text, nullable=True)
    #: Số lượt quét đo lại mà vẫn lỗi.
    so_lan: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    tao_luc: Mapped[datetime] = _gio(default=_utcnow, nullable=False)


class PhanViec(Base):
    """Một việc: lập chứng từ `loai_dich` từ chứng từ (`loai_nguon`, `nguon_id`), cả hay vài dòng."""

    __tablename__ = "phan_viec"
    __table_args__ = (
        Index("ix_phan_viec_vai", "vai_id", "trang_thai"),
        Index("ix_phan_viec_nguoi", "nguoi_id", "trang_thai"),
        Index("ix_phan_viec_han", "trang_thai", "han_luc"),
        Index("ix_phan_viec_bao_tiep", "trang_thai", "bao_tiep_luc"),
        Index("ix_phan_viec_nguon", "loai_nguon", "nguon_id"),
        Index("ix_phan_viec_phieu", "phieu_loai", "phieu_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    khau: Mapped[str] = mapped_column(String(40), nullable=False)
    khau_ban_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    loai_nguon: Mapped[str] = mapped_column(String(48), nullable=False)
    nguon_id: Mapped[int] = mapped_column(Integer, nullable=False)
    #: Mã chứng từ nguồn lúc sinh việc, để danh sách không đọc chứng từ.
    nguon_so: Mapped[str | None] = mapped_column(String(64), nullable=True)
    loai_dich: Mapped[str] = mapped_column(String(48), nullable=False)
    #: Id các dòng nguồn khi việc được chia theo món; rỗng là cả chứng từ.
    dong_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    trang_thai: Mapped[str] = mapped_column(String(16), nullable=False, default=VIEC_CHO)
    #: Hàng chờ đang giữ việc: vai và cách vai đó làm hàng chờ (`chia` / `nhan`).
    vai_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hang_cho: Mapped[str | None] = mapped_column(String(16), nullable=True)
    nguoi_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    nguoi_giao_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: Tăng mỗi lần việc đổi chỗ; ghi đè chỉ khi còn đúng số đã đọc.
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    den_luc: Mapped[datetime] = _gio(default=_utcnow, nullable=False)
    giao_luc: Mapped[datetime | None] = _gio(nullable=True)
    #: Hạn đang chạy (hạn chia khi chờ, hạn làm khi đã giao) và lúc tới nấc báo thứ hai.
    han_luc: Mapped[datetime | None] = _gio(nullable=True)
    bao_tiep_luc: Mapped[datetime | None] = _gio(nullable=True)
    nhac_luc: Mapped[datetime | None] = _gio(nullable=True)
    bao_cap_tren_luc: Mapped[datetime | None] = _gio(nullable=True)
    #: Chứng từ đã lập (hoặc đang nháp) từ việc này.
    phieu_loai: Mapped[str | None] = mapped_column(String(48), nullable=True)
    phieu_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    nguoi_xong_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    xong_luc: Mapped[datetime | None] = _gio(nullable=True)
    huy_luc: Mapped[datetime | None] = _gio(nullable=True)
    #: Lý do trả lại việc.
    ghi_chu: Mapped[str | None] = mapped_column(Text, nullable=True)
    tao_luc: Mapped[datetime] = _gio(default=_utcnow, nullable=False)
    sua_luc: Mapped[datetime] = _gio(default=_utcnow, onupdate=_utcnow, nullable=False)
