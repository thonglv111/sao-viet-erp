"""Câu đọc cho hai loại chứng từ duyệt Báo giá và Đơn mua hàng. Không commit."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models.customer import Customer
from ..models.purchase import PurchaseRequest, Supplier
from ..models.quotation import Quote, QuoteVersion
from ..models.user import User


def doc(db: Session, model: type[Quote] | type[PurchaseRequest], ids: list[int], *, khoa: bool = False) -> dict:
    """Chứng từ theo mã; `khoa` là khóa dòng, theo thứ tự mã để hai người không khóa chéo nhau."""
    cau = select(model).where(model.id.in_(ids)).order_by(model.id)
    return {o.id: o for o in db.scalars(cau.with_for_update() if khoa else cau)}


def danh_muc(db: Session, model: type[Customer] | type[Supplier], tim: str, ids) -> list[tuple[str, str]]:
    """Khách hàng hoặc nhà cung cấp cho ô chọn điều kiện: theo `ids`, hoặc tìm theo tên."""
    cau = select(model.id, model.name).order_by(model.name)
    if ids:
        cau = cau.where(model.id.in_([int(i) for i in ids if str(i).isdigit()]))
    else:
        cau = (cau.where(model.name.ilike(f"%{tim}%")) if tim else cau).limit(50)
    return [(str(i), ten) for i, ten in db.execute(cau)]


def bao_gia_trong_pham_vi(db: Session, ids: list[int], loai: str, pham_vi) -> set[int]:
    cau = select(Quote.id).where(Quote.id.in_(ids), Quote.loai == loai)
    return set(db.scalars(cau if pham_vi is None else cau.where(pham_vi)))


def don_mua_cua_nguoi_lap(db: Session, ids: list[int], nguoi_lap_ids: list[int] | None) -> set[int]:
    """`nguoi_lap_ids` None là không lọc theo người lập."""
    cau = select(PurchaseRequest.id).where(PurchaseRequest.id.in_(ids))
    if nguoi_lap_ids is not None:
        cau = cau.where(PurchaseRequest.created_by_user_id.in_(nguoi_lap_ids))
    return set(db.scalars(cau))


def bao_gia_va_tong(db: Session, ids: list[int]) -> list[tuple]:
    """`(báo giá, tổng tiền bản hiện tại)` trong một câu."""
    cau = select(Quote, QuoteVersion.final_amount).outerjoin(
        QuoteVersion, QuoteVersion.id == Quote.current_version_id).where(Quote.id.in_(ids))
    return list(db.execute(cau))


def don_mua_kem_dong(db: Session, ids: list[int]) -> list[PurchaseRequest]:
    cau = select(PurchaseRequest).options(selectinload(PurchaseRequest.lines)).where(PurchaseRequest.id.in_(ids))
    return list(db.scalars(cau))


def sale_cua_khach(db: Session, ids: set[int]) -> dict[int, int | None]:
    return dict(db.execute(select(Customer.id, Customer.sale_user_id).where(Customer.id.in_(ids))).all())


def ten_nha_cung_cap(db: Session, ids: set[int]) -> dict[int, str]:
    return dict(db.execute(select(Supplier.id, Supplier.name).where(Supplier.id.in_(ids))).all())


def phong_cua_nguoi(db: Session, ids: set[int]) -> dict[int, int | None]:
    return dict(db.execute(select(User.id, User.department_id).where(User.id.in_(ids))).all())


def moi_nhat(db: Session, model, cot_so, cot_nguoi_lap, limit: int) -> list[tuple]:
    """`(mã, số, giờ lập, tên người lập)` của chứng từ mới nhất, cho ô "Chứng từ mẫu"."""
    return list(db.execute(select(model.id, cot_so, model.created_at, User.name)
                           .outerjoin(User, User.id == cot_nguoi_lap)
                           .order_by(model.created_at.desc(), model.id.desc()).limit(limit)))
