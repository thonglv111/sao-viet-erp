"""Migration 0535: gỡ khoá quyền `bai_ghep_2` khi bài ghép về trong Lệnh sản xuất (spec 2026-12-23 mục 8)."""
from __future__ import annotations

import logging

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.db_migrations import MIGRATIONS, _migrate_go_quyen_bai_ghep


def _db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as cn:
        for lenh in (
            "CREATE TABLE modules (key VARCHAR(50) PRIMARY KEY, label VARCHAR(100))",
            "CREATE TABLE roles (id INTEGER PRIMARY KEY, name VARCHAR(100))",
            "CREATE TABLE role_permissions (id INTEGER PRIMARY KEY, role_id INTEGER, module_key VARCHAR(50),"
            " can_read BOOLEAN, can_update BOOLEAN)",
            "CREATE TABLE bai_ghep (id INTEGER PRIMARY KEY, trang_thai VARCHAR(20), giu_cho_bat BOOLEAN)",
            "INSERT INTO modules VALUES ('bai_ghep_2', 'Bài ghép'), ('san_xuat', 'Lệnh sản xuất')",
            "INSERT INTO roles VALUES (1, 'Kế hoạch'), (2, 'Bình bài'), (3, 'Kho'), (4, 'Xem lệnh')",
            "INSERT INTO role_permissions (role_id, module_key, can_read, can_update) VALUES"
            " (1, 'bai_ghep_2', 1, 1), (1, 'san_xuat', 1, 1),"
            " (2, 'bai_ghep_2', 1, 1), (2, 'san_xuat', 0, 0),"      # có dòng nhưng không được xem
            " (3, 'bai_ghep_2', 1, 0),"                             # không có dòng nào
            " (4, 'bai_ghep_2', 0, 0), (4, 'san_xuat', 1, 0)",
            "INSERT INTO bai_ghep VALUES (1, 'nhap', 0), (2, 'san_sang', 1), (3, 'da_phat_hanh', 0)",
        ):
            cn.execute(text(lenh))
    return engine


def _doc(engine):
    with engine.begin() as cn:
        return {
            b: [tuple(r) for r in cn.execute(text(f"SELECT * FROM {b} ORDER BY 1")).all()]
            for b in ("modules", "role_permissions", "bai_ghep", "roles")}


def _chay(engine) -> None:
    with Session(engine) as db:
        _migrate_go_quyen_bai_ghep(db)


def test_go_khoa_khong_tu_cap_quyen_va_neu_ten_vai(caplog):
    engine = _db()
    truoc = _doc(engine)
    with caplog.at_level(logging.WARNING):
        _chay(engine)
    sau = _doc(engine)
    assert [m[0] for m in sau["modules"]] == ["san_xuat"]
    # Chỉ mất dòng của khoá cũ, không đẻ thêm quyền `san_xuat` cho ai.
    assert sau["role_permissions"] == [r for r in truoc["role_permissions"] if r[2] != "bai_ghep_2"]
    assert sau["bai_ghep"] == truoc["bai_ghep"] and sau["roles"] == truoc["roles"]
    chu = caplog.text
    assert "Bình bài" in chu and "Kho" in chu
    assert "Kế hoạch" not in chu and "Xem lệnh" not in chu


def test_chay_lan_hai_khong_doi_gi_va_im(caplog):
    engine = _db()
    _chay(engine)
    mot = _doc(engine)
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        _chay(engine)
    assert _doc(engine) == mot and caplog.text == ""


def test_db_chua_co_bang_quyen_thi_bo_qua():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    _chay(engine)


def test_da_dang_ky_sau_0534():
    ds = [m for m, _f in MIGRATIONS]
    assert ds.index("0535_go_quyen_bai_ghep") > ds.index("0534_phu_thuoc_he_so_chia")
