"""Nạp sẵn cho một lượt CHỈ ĐỌC trên nhiều chứng từ (hỏi trước nút Duyệt nhanh): hàm đọc từng dòng lấy lại từ
đây thay vì hỏi DB, luật kiểm giữ nguyên một chỗ. Ngoài `chi_doc` thì không có gì được nhớ."""
from __future__ import annotations

from contextlib import contextmanager

from sqlalchemy.orm import Session

_KHOA = "nap_truoc"


@contextmanager
def chi_doc(db: Session):
    """Chỉ bọc đoạn KHÔNG ghi gì: trong đó số đã đọc được coi là còn đúng."""
    db.info[_KHOA] = {}
    try:
        yield
    finally:
        db.info.pop(_KHOA, None)


def nho(db: Session, khoa: tuple, tai):
    """Kết quả đã nhớ của `khoa`; chưa có thì gọi `tai` và nhớ lại."""
    bo = db.info.get(_KHOA)
    if bo is None:
        return tai()
    if khoa not in bo:
        bo[khoa] = tai()
    return bo[khoa]


def co_san(db: Session, khoa: tuple):
    """Thứ đã nạp theo lô, hoặc None."""
    return (db.info.get(_KHOA) or {}).get(khoa)


def cat(db: Session, khoa: tuple, gia_tri) -> None:
    bo = db.info.get(_KHOA)
    if bo is not None:
        bo[khoa] = gia_tri
