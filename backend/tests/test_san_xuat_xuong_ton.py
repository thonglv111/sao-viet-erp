"""Quản đốc (ô Xin vật tư của module Sản xuất tại xưởng) thấy tồn để xin vật tư, không cần quyền kho chung."""
from __future__ import annotations

from app.config import settings
from app.db import SessionLocal
from app.repositories.rbac_repo import RoleRepository
from app.repositories.user_repo import UserRepository
from app.security import hash_password
from tests.test_kho_de_nghi import PW, _login, _setup
from app.models.role import SCOPE_ALL


def _tao(username: str, **cot) -> None:
    db = SessionLocal()
    try:
        from app.repositories.rbac_repo import DepartmentRepository
        phong = DepartmentRepository(db).get_by_name("Xưởng") or DepartmentRepository(db).create(name="Xưởng")
        vai = RoleRepository(db).create(name=f"Vai {username}", department_id=phong.id)
        RoleRepository(db).set_permission(
            role_id=vai.id, module_key="san_xuat_xuong", scope=SCOPE_ALL, can_read=True, **cot)
        u = UserRepository(db).create(username=username, name=username, password_hash=hash_password(PW))
        UserRepository(db).set_assignment(u, department_id=phong.id, role_id=vai.id, is_active=True)
    finally:
        db.close()


def test_quan_doc_xem_ton_theo_khoa_khong_tien(client, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "san_xuat_tai_xuong")
    _, (loai, hid) = _setup(client)
    _tao("t_quandoc", can_request=True)
    _tao("t_ketoan_nhap", can_record_output=True)
    q = {"hang_loai": loai, "hang_id": hid}
    r = client.get("/api/kho/phieu/lo/ton-khoa", headers=_login(client, "t_quandoc"), params=q)
    assert r.status_code == 200, r.text
    assert all("gia" not in k and "cost" not in k for row in r.json() for k in row)
    # Không có ô Xin vật tư ⇒ vẫn bị chặn như cũ.
    r = client.get("/api/kho/phieu/lo/ton-khoa", headers=_login(client, "t_ketoan_nhap"), params=q)
    assert r.status_code == 403


def test_co_tat_quan_doc_khong_xem_duoc_ton(client, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "")
    _, (loai, hid) = _setup(client)
    _tao("t_quandoc2", can_request=True)
    r = client.get("/api/kho/phieu/lo/ton-khoa", headers=_login(client, "t_quandoc2"),
                   params={"hang_loai": loai, "hang_id": hid})
    assert r.status_code == 403
