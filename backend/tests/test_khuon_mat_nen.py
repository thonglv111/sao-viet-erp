"""Nền của chấm công khuôn mặt (spec 2026-12-08): cờ phân hệ, ô quyền, cột mới, hàng đợi.

Pytest chạy SQLite nên hàng đợi ở đây là bản trong bộ nhớ; bản PGMQ thật phải thử tay trên Postgres.
"""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app import phan_he
from app.config import Settings, settings
from app.db import SessionLocal
from app.db_migrations import (
    MIGRATIONS, _migrate_khuon_mat_nen, _migrate_quyen_xem_anh_cham_cong,
)
from app.models.role import RolePermission
from app.repositories.rbac_repo import RoleRepository
from app.repositories.user_repo import UserRepository
from app.services import hang_doi
from app.services.rbac_service import AuthorizationService
from tests.conftest import phien_da_seed


@pytest.fixture
def db():
    yield from phien_da_seed()


@pytest.fixture(autouse=True)
def _don_hang_doi():
    hang_doi.xoa_het()
    yield
    hang_doi.xoa_het()


def test_co_tat_mac_dinh(monkeypatch):
    assert Settings.model_fields["khuon_mat"].default is False
    monkeypatch.setattr(settings, "khuon_mat", False)
    monkeypatch.setattr(settings, "phan_he_bat", "")
    assert phan_he.tat("khuon_mat")
    monkeypatch.setattr(settings, "khuon_mat", True)
    assert not phan_he.tat("khuon_mat")


def test_quyen_view_face_mac_dinh_tat(db):
    assert db.query(RolePermission).count() > 0
    assert db.query(RolePermission).filter(RolePermission.can_view_face.is_(True)).count() == 0
    admin = UserRepository(db).get_by_username("admin")
    authz = AuthorizationService(RoleRepository(db))
    assert authz.can(admin, "cham_cong", "view_face") is False


def test_quyen_view_face_toi_duoc_trinh_duyet(client, seed_credentials):
    """Ô tích ở ma trận phải đi hết chuỗi: lưu được và trình duyệt nhận được cờ."""
    token = client.post("/api/auth/login", json=seed_credentials).json()["access_token"]
    r = client.get("/api/auth/permissions", headers={"Authorization": f"Bearer {token}"}).json()
    dong = r["permissions"]
    dong = dong if isinstance(dong, dict) else {p["module_key"]: p for p in dong}
    assert dong["cham_cong"]["can_view_face"] is False


def test_migration_0505_them_cot_chay_lai_vo_hai():
    eng = create_engine("sqlite+pysqlite:///:memory:")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE employees (id INTEGER PRIMARY KEY)"))
        c.execute(text("CREATE TABLE attendance_logs (id INTEGER PRIMARY KEY, employee_id INTEGER, "
                       "checked_at DATETIME)"))
        c.execute(text("INSERT INTO attendance_logs (id, employee_id) VALUES (1, 1)"))
    with Session(eng) as s:
        _migrate_khuon_mat_nen(s)
        _migrate_khuon_mat_nen(s)
        insp = inspect(s.connection())
        cot = {c["name"] for c in insp.get_columns("attendance_logs")}
        assert {"anh_url", "mat_ket_qua", "mat_diem", "mat_giong_employee_id", "bo_luc",
                "bo_boi_user_id", "bo_ly_do"} <= cot
        assert "ix_attendance_logs_mat_checked" in {i["name"] for i in insp.get_indexes("attendance_logs")}
        assert {c["name"] for c in insp.get_columns("employee_khuon_mat")} == {
            "id", "employee_id", "anh_url", "vector", "nguon", "log_id", "cap_nhat_boi_user_id",
            "updated_at"}
        assert s.execute(text("SELECT mat_ket_qua FROM attendance_logs")).scalar() is None
    assert "0505_khuon_mat_nen" in [m for m, _ in MIGRATIONS]


def test_migration_0506_o_quyen_khong_bat_cho_ai():
    eng = create_engine("sqlite+pysqlite:///:memory:")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE role_permissions (id INTEGER PRIMARY KEY, module_key VARCHAR(50), "
                       "can_approve BOOLEAN NOT NULL DEFAULT 1, can_view_log BOOLEAN NOT NULL DEFAULT 1)"))
        c.execute(text("INSERT INTO role_permissions (id, module_key) VALUES (1, 'cham_cong')"))
    with Session(eng) as s:
        _migrate_quyen_xem_anh_cham_cong(s)
        _migrate_quyen_xem_anh_cham_cong(s)
        assert not s.execute(text("SELECT can_view_face FROM role_permissions")).scalar()
    assert "0506_quyen_xem_anh_cham_cong" in [m for m, _ in MIGRATIONS]


def test_hang_doi_gui_lay_xong(db):
    hang = hang_doi.HANG_KHUON_MAT
    assert hang == "cham_cong_mat"
    hang_doi.gui(db, hang, {"log_id": 1})
    db.commit()
    viec = hang_doi.lay(db, hang)
    assert viec.noi_dung == {"log_id": 1} and viec.so_lan == 1 and viec.id
    # Đang ẩn: người khác lấy không ra.
    assert hang_doi.lay(db, hang) is None
    hang_doi.xong(db, hang, viec.id)
    assert hang_doi.lay(db, hang, an_giay=0) is None


def test_hang_doi_het_han_an_thi_hien_lai(db):
    hang = hang_doi.HANG_KHUON_MAT
    hang_doi.gui(db, hang, {"log_id": 2})
    db.commit()
    mot = hang_doi.lay(db, hang, an_giay=0)
    hai = hang_doi.lay(db, hang, an_giay=0)
    assert hai.id == mot.id and hai.so_lan == 2
    hang_doi.cat_di(db, hang, hai.id)
    assert hang_doi.lay(db, hang, an_giay=0) is None


def test_hang_doi_chua_commit_thi_chua_thay(db):
    hang_doi.gui(db, hang_doi.HANG_KHUON_MAT, {"log_id": 3})
    khac = SessionLocal()
    try:
        assert hang_doi.lay(khac, hang_doi.HANG_KHUON_MAT) is None
    finally:
        khac.close()


def test_hang_doi_rollback_thi_mat(db):
    hang_doi.gui(db, hang_doi.HANG_KHUON_MAT, {"log_id": 1})
    db.rollback()
    db.commit()
    assert hang_doi.lay(db, hang_doi.HANG_KHUON_MAT) is None


def test_hang_doi_dong_phien_khong_commit_thi_mat(db):
    hang_doi.gui(db, hang_doi.HANG_KHUON_MAT, {"log_id": 1})
    db.close()
    db.execute(text("SELECT 1"))
    db.commit()
    assert hang_doi.lay(db, hang_doi.HANG_KHUON_MAT) is None


def test_hang_doi_savepoint(db):
    hang = hang_doi.HANG_KHUON_MAT
    db.execute(text("SELECT 1"))
    sp = db.begin_nested()
    hang_doi.gui(db, hang, {"log_id": 1})
    sp.rollback()
    with db.begin_nested():
        hang_doi.gui(db, hang, {"log_id": 2})
    db.commit()
    assert hang_doi.lay(db, hang).noi_dung == {"log_id": 2}
    assert hang_doi.lay(db, hang) is None
    # Savepoint đã nhả nhưng giao dịch ngoài rollback thì cũng mất.
    db.execute(text("SELECT 1"))
    with db.begin_nested():
        hang_doi.gui(db, hang, {"log_id": 3})
    db.rollback()
    db.commit()
    assert hang_doi.lay(db, hang) is None
