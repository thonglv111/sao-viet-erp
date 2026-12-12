"""Bỏ hẹn giờ tự đẩy của Xếp lịch (12/12/2026, migration 0523)."""
from __future__ import annotations

from pathlib import Path


def _dung_db():
    from sqlalchemy import create_engine, text

    eng = create_engine("sqlite://")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE lsx (id INTEGER PRIMARY KEY, trang_thai VARCHAR(30))"))
        c.execute(text(
            "CREATE TABLE xep_lich_lenh (id INTEGER PRIMARY KEY, lsx_id INTEGER, bat_dau_at DATETIME, "
            "created_by INTEGER, created_at DATETIME, updated_at DATETIME, nguoi_hen_id INTEGER, "
            "ket_ly_do TEXT, ket_luc DATETIME)"))
        c.execute(text("INSERT INTO lsx VALUES (1,'san_sang'),(2,'san_sang'),(3,'da_phat_hanh'),(4,'da_lap_ke_hoach')"))
        c.execute(text(
            "INSERT INTO xep_lich_lenh VALUES "
            "(1,1,'2026-09-01 08:00',7,NULL,NULL,7,NULL,NULL),"
            "(2,2,'2026-09-01 08:00',7,NULL,NULL,7,'Kẹt vì thiếu giấy','2026-09-01 09:00'),"
            "(3,3,'2026-09-02 08:00',8,NULL,NULL,8,NULL,NULL)"))
    return eng


def test_migration_0523_xoa_hen_chua_day_gi_lich_su_da_day_va_go_cot():
    from sqlalchemy import inspect, text
    from sqlalchemy.orm import Session

    from app.db_migrations import _migrate_xep_lich_bo_hen

    eng = _dung_db()
    with Session(eng) as db:
        _migrate_xep_lich_bo_hen(db)
        _migrate_xep_lich_bo_hen(db)   # chạy lần hai không lỗi
    cot = {c["name"] for c in inspect(eng).get_columns("xep_lich_lenh")}
    assert not ({"nguoi_hen_id", "ket_ly_do", "ket_luc"} & cot)
    with eng.connect() as c:
        hang = [tuple(r) for r in c.execute(text("SELECT lsx_id, bat_dau_at FROM xep_lich_lenh"))]
        tt = {r[0]: r[1] for r in c.execute(text("SELECT id, trang_thai FROM lsx"))}
    assert [h[0] for h in hang] == [3] and "2026-09-02" in str(hang[0][1])
    assert tt[1] == "san_sang" and tt[2] == "san_sang"   # lệnh vẫn ở Chờ đẩy


def test_khong_con_vong_nen_tu_day_o_main():
    ma = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert "run_tu_day_loop" not in ma and "tu_day_task" not in ma
    assert not (Path(__file__).resolve().parents[1] / "app" / "services" / "xep_lich" / "hen_day.py").exists()


def test_giu_cho_bao_toi_nguoi_co_quyen_xep_lich():
    from app.doi_tuong_nhan import MAN_KHVT, MAN_THEO_LENH, hop

    assert "xep_lich" in hop(MAN_KHVT, MAN_THEO_LENH)


def test_mua_hang_doi_bao_toi_nguoi_xep_lich():
    ma = (Path(__file__).resolve().parents[1] / "app" / "routers" / "purchases.py").read_text(encoding="utf-8")
    assert "hop(MAN_MUA_KE_TOAN, MAN_KHVT, MAN_THEO_LENH)" in ma
