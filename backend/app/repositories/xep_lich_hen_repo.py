"""Truy vấn bàn Xếp lịch (12/12/2026): hai tab Chờ đẩy và Đã đẩy. Đường đọc chính lấy đúng các cột
nhẹ cần để lọc, đếm và xếp cho MỌI lệnh còn chờ đẩy và lệnh đã đẩy trong khoảng ngày, bằng hai câu
SQL. Phần nặng (tên khách, đơn vị) chỉ nạp cho những dòng của trang đang xem. Hết hẹn giờ: không
còn đọc bảng `xep_lich_lenh`.

Lúc đẩy của lệnh = `created_at` sớm nhất của gói ĐANG CHẠY có công việc của lệnh. Không có cột nối
thẳng gói với lệnh: công việc mang cả `goi_id` lẫn `lsx_id`.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models.customer import Customer
from ..models.lsx import TT_DA_DONG, TT_DA_PHAT_HANH, Lsx, LsxCongDoan
from ..models.order import Order
from ..models.san_xuat import GOI_DANG_PHAT_HANH, SanXuatCongViec, SanXuatGoiPhatHanh
from ..models.user import User


@dataclass
class DongBan:
    """Một lệnh trên bàn Xếp lịch mới (12/12/2026): đủ để xếp, lọc và đếm."""

    id: int
    ma: str
    ten: str
    is_rush: bool
    han_giao_khach: date | None
    trang_thai: str
    da_day_luc: datetime | None = None


def _cot_da_day():
    return (
        select(func.min(SanXuatGoiPhatHanh.created_at))
        .join(SanXuatCongViec, SanXuatCongViec.goi_id == SanXuatGoiPhatHanh.id)
        .where(SanXuatCongViec.lsx_id == Lsx.id,
               SanXuatGoiPhatHanh.trang_thai == GOI_DANG_PHAT_HANH)
        .correlate(Lsx)
        .scalar_subquery()
    )


def _dk_tim(tim: str | None) -> list:
    if not (tim or "").strip():
        return []
    mau = f"%{tim.strip()}%"
    # Mã lệnh, sản phẩm, tên khách (mockup B: "Tìm mã lệnh, sản phẩm, khách").
    khach = (select(Order.id).join(Customer, Customer.id == Order.customer_id)
             .where(Order.id == Lsx.order_id, Customer.name.ilike(mau)).exists())
    return [or_(Lsx.ma.ilike(mau), Lsx.ten.ilike(mau), khach)]


def _dk_loc(khach_id: int | None, gap: bool) -> list:
    """Lọc theo khách (qua đơn hàng) và cờ Gấp."""
    ra: list = []
    if khach_id is not None:
        ra.append(select(Order.id).where(Order.id == Lsx.order_id, Order.customer_id == khach_id).exists())
    if gap:
        ra.append(Lsx.is_rush.is_(True))
    return ra


class XepLichHenRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # ---- bàn Xếp lịch mới (Chờ đẩy / Đã đẩy) ----
    def dong_cho_day(self, *, cho_day: tuple[str, ...], tim: str | None = None,
                     han_tu: date | None = None, han_den: date | None = None,
                     khach_id: int | None = None, gap: bool = False) -> list[DongBan]:
        """Lệnh còn chờ đẩy, lọc ô tìm và HẠN GIAO trong `[han_tu, han_den]` (bỏ trống = mọi hạn).
        Đã khoanh hạn thì lệnh không có hạn giao rớt khỏi tập."""
        q = select(Lsx.id, Lsx.ma, Lsx.ten, Lsx.is_rush, Lsx.han_giao_khach, Lsx.trang_thai).where(
            Lsx.trang_thai.in_(cho_day), *_dk_tim(tim), *_dk_loc(khach_id, gap))
        if han_tu is not None:
            q = q.where(Lsx.han_giao_khach >= han_tu)
        if han_den is not None:
            q = q.where(Lsx.han_giao_khach <= han_den)
        return [DongBan(int(r[0]), r[1], r[2] or "", bool(r[3]), r[4], r[5])
                for r in self.db.execute(q).all()]

    def dong_da_day(self, *, tim: str | None, day_tu: datetime, day_den: datetime,
                    khach_id: int | None = None, gap: bool = False) -> list[DongBan]:
        """Lệnh đã đẩy có lúc đẩy trong `[day_tu, day_den)` (UTC thật), kèm lúc đẩy."""
        cot_day = _cot_da_day()
        rows = self.db.execute(
            select(Lsx.id, Lsx.ma, Lsx.ten, Lsx.is_rush, Lsx.han_giao_khach, Lsx.trang_thai, cot_day)
            .where(Lsx.trang_thai.in_((TT_DA_PHAT_HANH, TT_DA_DONG)),
                   cot_day >= day_tu, cot_day < day_den, *_dk_tim(tim), *_dk_loc(khach_id, gap))
        ).all()
        return [DongBan(int(r[0]), r[1], r[2] or "", bool(r[3]), r[4], r[5], r[6]) for r in rows]

    def cong_doan_nhieu(self, lsx_ids: list[int]) -> dict[int, list[LsxCongDoan]]:
        """Routing của cả lô lệnh trong MỘT câu, theo `thu_tu`."""
        ra: dict[int, list[LsxCongDoan]] = {}
        if not lsx_ids:
            return ra
        for c in self.db.execute(
                select(LsxCongDoan).where(LsxCongDoan.lsx_id.in_(lsx_ids))
                .order_by(LsxCongDoan.lsx_id, LsxCongDoan.thu_tu, LsxCongDoan.id)).scalars():
            ra.setdefault(c.lsx_id, []).append(c)
        return ra

    def da_day_luc(self, lsx_id: int) -> datetime | None:
        return self.db.execute(select(_cot_da_day()).select_from(Lsx).where(Lsx.id == lsx_id)).scalar()

    def khach_cua_lenh(self, lsx_ids: list[int]) -> list[tuple[int, str]]:
        """Các khách có lệnh trong tập (id, tên), xếp theo tên, cho ô lọc Khách hàng."""
        if not lsx_ids:
            return []
        rows = self.db.execute(
            select(Customer.id, Customer.name).distinct()
            .join(Order, Order.customer_id == Customer.id).join(Lsx, Lsx.order_id == Order.id)
            .where(Lsx.id.in_(lsx_ids)).order_by(Customer.name)).all()
        return [(int(r[0]), r[1]) for r in rows]

    def lenh_va_khach(self, lsx_ids: list[int]) -> dict[int, tuple[Lsx, str | None]]:
        if not lsx_ids:
            return {}
        rows = self.db.execute(
            select(Lsx, Customer.name)
            .outerjoin(Order, Order.id == Lsx.order_id)
            .outerjoin(Customer, Customer.id == Order.customer_id)
            .where(Lsx.id.in_(lsx_ids))
        ).all()
        return {l.id: (l, ten) for l, ten in rows}

    def ten_nguoi(self, user_ids) -> dict[int, str]:
        ids = sorted({int(i) for i in user_ids if i})
        if not ids:
            return {}
        return {i: (t or u or f"#{i}") for i, t, u in self.db.execute(
            select(User.id, User.name, User.username).where(User.id.in_(ids)))}

    def cong_doan(self, lsx_id: int) -> list[LsxCongDoan]:
        return list(self.db.execute(
            select(LsxCongDoan).where(LsxCongDoan.lsx_id == lsx_id)
            .order_by(LsxCongDoan.thu_tu, LsxCongDoan.id)
        ).scalars())
