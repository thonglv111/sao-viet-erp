"""Migration 0531 — người phụ trách gắn vào LỆNH: `lsx.giao_luc`, `nguoi_giao_id`, `phu_trach_mo_luc`
(spec 2026-12-23 ghép bài trong Lệnh sản xuất, mục 5.2)."""
from __future__ import annotations

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app.db_migrations import MIGRATIONS, _migrate_giao_lenh

MOI = {"giao_luc", "nguoi_giao_id", "phu_trach_mo_luc"}


def _db_cu():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as cn:
        cn.execute(text("CREATE TABLE orders (id INTEGER PRIMARY KEY, giao_lam_lenh_at TIMESTAMP, "
                        "nguoi_giao_lam_lenh_id INTEGER)"))
        cn.execute(text("CREATE TABLE lsx (id INTEGER PRIMARY KEY, order_id INTEGER, "
                        "nguoi_phu_trach_id INTEGER, created_by INTEGER, created_at TIMESTAMP)"))
        cn.execute(text("INSERT INTO orders VALUES (1, '2026-11-09 08:00:00', 7), (2, NULL, NULL)"))
        cn.execute(text(
            "INSERT INTO lsx VALUES "
            "(1, 1, NULL, 3, '2026-11-01 01:00:00'), "   # NULL ⇒ người tạo; giao_luc theo đơn
            "(2, 2, 5, 3, '2026-11-02 02:00:00'), "      # đã có người; đơn thiếu mốc ⇒ created_at
            "(3, 2, NULL, NULL, '2026-11-03 03:00:00')"  # không biết ai ⇒ vẫn Chưa giao
        ))
    return engine


def _chay(engine) -> None:
    with Session(engine) as db:
        _migrate_giao_lenh(db)


def _doc(engine):
    with engine.begin() as cn:
        return [tuple(r) for r in cn.execute(text(
            "SELECT id, nguoi_phu_trach_id, giao_luc, nguoi_giao_id, phu_trach_mo_luc "
            "FROM lsx ORDER BY id")).all()]


def test_dien_nguoi_phu_trach_va_moc_giao():
    engine = _db_cu()
    _chay(engine)
    assert MOI <= {c["name"] for c in inspect(engine).get_columns("lsx")}
    assert _doc(engine) == [
        (1, 3, "2026-11-09 08:00:00", 7, "2026-11-09 08:00:00"),
        (2, 5, "2026-11-02 02:00:00", None, "2026-11-02 02:00:00"),
        (3, None, None, None, None),
    ]


def test_chay_lai_khong_dung_lenh_chua_giao_moi():
    """Sau bản này lệnh mới sinh ra là Chưa giao — chạy lại migration không được gán hộ."""
    engine = _db_cu()
    _chay(engine)
    with engine.begin() as cn:
        cn.execute(text("INSERT INTO lsx (id, order_id, created_by, created_at) "
                        "VALUES (4, 1, 3, '2026-12-23 00:00:00')"))
    truoc = _doc(engine)
    _chay(engine)
    assert _doc(engine) == truoc


def test_db_trang_chua_co_bang_thi_bo_qua():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    _chay(engine)
    assert set(inspect(engine).get_table_names()) == set()


def test_migration_da_duoc_dang_ky():
    assert ("0531_giao_lenh", _migrate_giao_lenh) in MIGRATIONS
