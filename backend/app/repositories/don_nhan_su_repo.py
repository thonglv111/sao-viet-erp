"""Đọc và khóa đơn nhân sự cho bộ máy duyệt (nghỉ phép, tăng ca, đi muộn, yêu cầu hủy)."""
from __future__ import annotations

from sqlalchemy import null, select
from sqlalchemy.orm import Session

from ..models.duyet import DuyetLuot
from ..models.yeu_cau_huy import YeuCauHuy


def doc(db: Session, model, ids, *, khoa: bool = False, loai: str | None = None) -> dict:
    """`{id: dòng}`. `khoa` = `SELECT ... FOR UPDATE` theo thứ tự id (tránh khóa chéo), đọc lại từ DB.
    `loai` chỉ dùng cho `yeu_cau_huy` (một bảng chứa yêu cầu hủy của hai loại đơn)."""
    ma = sorted({int(i) for i in ids})
    if not ma:
        return {}
    stmt = select(model).where(model.id.in_(ma)).order_by(model.id)
    if loai is not None:
        stmt = stmt.where(model.loai == loai)
    if khoa:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return {x.id: x for x in db.execute(stmt).scalars()}


def moi_nhat(db: Session, model, limit: int, *, loai: str | None = None) -> list:
    stmt = select(model).order_by(model.id.desc()).limit(limit)
    if loai is not None:
        stmt = stmt.where(model.loai == loai)
    return list(db.execute(stmt).scalars())


def ma_yeu_cau_huy(db: Session, loai_yc: str, request_id: int) -> list[int]:
    """Mã các yêu cầu hủy của một đơn."""
    return list(db.scalars(select(YeuCauHuy.id).where(YeuCauHuy.loai == loai_yc, YeuCauHuy.request_id == request_id)))


_THEO_CREATED_BY = object()


def cho_duyet_chua_co_luot(db: Session, model, khoa: str, *, loai: str | None = None, dang_cho=None,
                           cot_nguoi_lap=_THEO_CREATED_BY) -> list[tuple[int, int | None]]:
    """`(mã, người lập)` của đơn đang chờ mà không có lượt duyệt nào đang chạy. Đọc đích danh cột."""
    if dang_cho is None:
        dang_cho = model.trang_thai == "cho" if loai is not None else model.status == "pending"
    if cot_nguoi_lap is _THEO_CREATED_BY:
        cot_nguoi_lap = model.created_by
    elif cot_nguoi_lap is None:
        cot_nguoi_lap = null()
    dang_chay = select(DuyetLuot.ban_ghi_id).where(DuyetLuot.loai == khoa, DuyetLuot.trang_thai == "running")
    stmt = select(model.id, cot_nguoi_lap).where(dang_cho, model.id.not_in(dang_chay))
    if loai is not None:
        stmt = stmt.where(model.loai == loai)
    return [(i, u) for i, u in db.execute(stmt.order_by(model.id))]
