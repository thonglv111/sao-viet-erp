"""Migration 0512 — khuôn thêm dài, rộng, người phụ trách và lệnh đã làm mới nó (12/12/2026)."""
from __future__ import annotations

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app.db_migrations import MIGRATIONS, _migrate_khuon_kich_thuoc_phu_trach

MOI = {"dai_cm", "rong_cm", "nguoi_phu_trach_id", "lam_moi_lsx_id"}


def _db_cu():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as cn:
        cn.execute(text(
            "CREATE TABLE khuon_be (id INTEGER PRIMARY KEY, ma VARCHAR(30), ten VARCHAR(200), "
            "loai VARCHAR(16))"
        ))
        cn.execute(text("INSERT INTO khuon_be (id, ma, ten, loai) VALUES (1, 'KB-0013', 'Dao', 'khuon_be')"))
    return engine


def _chay(engine) -> None:
    with Session(engine) as db:
        _migrate_khuon_kich_thuoc_phu_trach(db)


def _cot(engine) -> set[str]:
    return {c["name"] for c in inspect(engine).get_columns("khuon_be")}


def test_them_bon_cot_de_trong_va_giu_dong_cu():
    engine = _db_cu()
    _chay(engine)

    assert MOI <= _cot(engine)
    with engine.begin() as cn:
        r = cn.execute(text(
            "SELECT ma, dai_cm, rong_cm, nguoi_phu_trach_id, lam_moi_lsx_id FROM khuon_be")).one()
    assert list(r) == ["KB-0013", None, None, None, None]


def test_chay_lai_khong_nem():
    engine = _db_cu()
    _chay(engine)
    _chay(engine)
    assert MOI <= _cot(engine)


def test_db_trang_chua_co_bang_thi_bo_qua():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    _chay(engine)
    assert set(inspect(engine).get_table_names()) == set()


def test_migration_da_duoc_dang_ky():
    assert ("0512_khuon_kich_thuoc_phu_trach", _migrate_khuon_kich_thuoc_phu_trach) in MIGRATIONS
