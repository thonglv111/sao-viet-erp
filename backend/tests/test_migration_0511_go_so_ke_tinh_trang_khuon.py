"""Migration 0511 — gỡ "Số kệ" và "Tình trạng" của danh mục Khuôn (11/12/2026).

Chủ dự án bỏ hẳn hai ô này cùng mọi logic đi kèm. Migration xoá hai cột, giữ nguyên phần còn lại
của dòng khuôn. Idempotent: DB trắng và DB đã xoá rồi đều là no-op.
"""
from __future__ import annotations

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app.db_migrations import MIGRATIONS, _migrate_go_so_ke_tinh_trang_khuon


def _db_cu():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as cn:
        cn.execute(text(
            "CREATE TABLE khuon_be (id INTEGER PRIMARY KEY, ma VARCHAR(30), ten VARCHAR(200), "
            "khach_hang_id INTEGER, loai VARCHAR(16), so_ke VARCHAR(120), "
            "tinh_trang VARCHAR(16) NOT NULL DEFAULT 'dang_dung', ghi_chu VARCHAR(500))"
        ))
        cn.execute(text(
            "INSERT INTO khuon_be (id, ma, ten, khach_hang_id, loai, so_ke, tinh_trang, ghi_chu) "
            "VALUES (1, 'KB-0013', 'Dao hộp pizza', 7, 'khuon_be', 'Kệ C5', 'dang_dat_lam', 'gc')"
        ))
    return engine


def _chay(engine) -> None:
    with Session(engine) as db:
        _migrate_go_so_ke_tinh_trang_khuon(db)


def _cot(engine) -> set[str]:
    return {c["name"] for c in inspect(engine).get_columns("khuon_be")}


def test_xoa_hai_cot_va_giu_phan_con_lai():
    engine = _db_cu()
    _chay(engine)

    assert _cot(engine) == {"id", "ma", "ten", "khach_hang_id", "loai", "ghi_chu"}
    with engine.begin() as cn:
        r = cn.execute(text("SELECT ma, ten, khach_hang_id, loai, ghi_chu FROM khuon_be")).one()
    assert list(r) == ["KB-0013", "Dao hộp pizza", 7, "khuon_be", "gc"]


def test_chay_lai_khong_nem():
    engine = _db_cu()
    _chay(engine)
    _chay(engine)
    assert "so_ke" not in _cot(engine)


def test_db_trang_chua_co_bang_thi_bo_qua():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    _chay(engine)
    assert set(inspect(engine).get_table_names()) == set()


def test_migration_da_duoc_dang_ky():
    assert ("0511_go_so_ke_tinh_trang_khuon", _migrate_go_so_ke_tinh_trang_khuon) in MIGRATIONS
