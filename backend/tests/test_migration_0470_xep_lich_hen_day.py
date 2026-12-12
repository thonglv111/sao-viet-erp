"""Migration 0470 (bàn hẹn đẩy 08/11/2026): thêm ba cột hẹn cho `xep_lich_lenh`. Bàn hẹn giờ đã gỡ
12/12/2026 (migration 0523 xoá các cột đó) nhưng 0470 vẫn là lịch sử phải chạy được trên DB cũ."""
from __future__ import annotations


# ============================================================== migration
def test_migration_0470_chay_hai_lan_va_dua_moc_cu_vao_ket():
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.orm import Session

    from app.db_migrations import _migrate_xep_lich_hen_day

    eng = create_engine("sqlite://")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE lsx (id INTEGER PRIMARY KEY, trang_thai VARCHAR(30))"))
        c.execute(text("CREATE TABLE xep_lich_lenh (id INTEGER PRIMARY KEY, lsx_id INTEGER, "
                       "bat_dau_at DATETIME, created_by INTEGER, created_at DATETIME, updated_at DATETIME)"))
        c.execute(text("INSERT INTO lsx VALUES (1, 'san_sang'), (2, 'da_phat_hanh')"))
        c.execute(text("INSERT INTO xep_lich_lenh VALUES (1, 1, '2026-09-01 08:00', 7, NULL, NULL), "
                       "(2, 2, '2026-09-01 08:00', 8, NULL, NULL)"))
    with Session(eng) as db:
        _migrate_xep_lich_hen_day(db)
        _migrate_xep_lich_hen_day(db)
    cot = {c["name"] for c in inspect(eng).get_columns("xep_lich_lenh")}
    assert {"nguoi_hen_id", "ket_ly_do", "ket_luc"} <= cot
    with eng.connect() as c:
        hang = {r[0]: r[1:] for r in c.execute(text(
            "SELECT lsx_id, nguoi_hen_id, ket_ly_do, ket_luc FROM xep_lich_lenh"))}
    assert hang[1][0] == 7 and "Hẹn lại giờ" in hang[1][1] and hang[1][2] is not None
    assert hang[2][0] == 8 and hang[2][1] is None   # lệnh đã đẩy: mốc cũ không đụng tới ai
