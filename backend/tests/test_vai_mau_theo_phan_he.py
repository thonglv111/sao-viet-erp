"""Vai mẫu theo phân hệ (26/12/2026): bật Sản xuất tại xưởng, Thương mại thì vai mẫu có đủ ô để làm việc hằng
ngày; tắt (Sao Việt Nhật) thì không vai mẫu nào có các dòng đó."""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app import seed
from app.config import settings
from app.models.role import Role, RolePermission, SCOPE_ALL, SCOPE_DEPARTMENT, SCOPE_OWN
from app.models.user import User
from app.services.san_xuat import san_luong, thuc_thi
from tests.test_san_xuat_thuc_thi import db, orders, lsx_svc, admin, customer  # noqa: F401
from tests.test_san_xuat_xuong import _mot_cv

MOI = ("san_xuat_xuong", "bao_gia_thuong_mai", "don_ban_thuong_mai", "hang_thuong_mai")


def _dung_vai(db, monkeypatch, bat: str) -> dict[str, dict[str, RolePermission]]:
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")
    monkeypatch.setattr(settings, "phan_he_bat", bat)
    seed.dong_bo_danh_muc_he_thong(db)
    db.query(RolePermission).filter(RolePermission.module_key.in_(MOI)).delete()
    db.commit()
    seed.seed_roles(db)
    ra: dict[str, dict[str, RolePermission]] = {}
    for ten, p in db.execute(select(Role.name, RolePermission).join(RolePermission, RolePermission.role_id == Role.id)):
        ra.setdefault(ten, {})[p.module_key] = p
    return ra


def test_tat_phan_he_thi_vai_mau_khong_co_dong_moi(db, monkeypatch):
    vai = _dung_vai(db, monkeypatch, "")
    assert not {(t, k) for t, q in vai.items() for k in q if k in MOI and t != seed.ADMIN_ROLE}


def test_bat_xuong(db, monkeypatch):
    vai = _dung_vai(db, monkeypatch, "san_xuat_tai_xuong")
    for ten in ("Tổ trưởng SX", "Thợ SX"):
        p = vai[ten]["san_xuat_xuong"]
        assert (p.can_read, p.can_update, p.can_record_output, p.can_request, p.scope) == (
            True, True, True, False, SCOPE_ALL), ten
    for ten in ("Quản lý sản xuất", "Kế hoạch SX"):
        p = vai[ten]["san_xuat_xuong"]
        assert (p.can_read, p.can_update, p.can_record_output) == (True, False, False), ten


def test_bat_thuong_mai(db, monkeypatch):
    vai = _dung_vai(db, monkeypatch, "thuong_mai")
    for ten, pham_vi in (("NV Sales", SCOPE_OWN), ("Trưởng phòng KD", SCOPE_DEPARTMENT)):
        don, bg, hang = (vai[ten][k] for k in ("don_ban_thuong_mai", "bao_gia_thuong_mai", "hang_thuong_mai"))
        assert (don.can_read, don.can_create, don.can_update, don.scope) == (True, True, True, pham_vi), ten
        assert (bg.can_read, bg.can_create, bg.can_update, bg.scope) == (True, True, True, pham_vi), ten
        assert hang.can_read and hang.can_view_cost and not hang.can_create, ten
    don = vai["Trợ lý kinh doanh"]["don_ban_thuong_mai"]
    assert (don.can_read, don.can_create, don.can_update, don.scope) == (True, False, False, SCOPE_ALL)
    assert "bao_gia_thuong_mai" not in vai["Trợ lý kinh doanh"]


@pytest.mark.parametrize("ten_vai", ["Tổ trưởng SX", "Thợ SX"])
def test_vai_mau_bat_dau_va_ghi_duoc_san_luong(db, orders, lsx_svc, admin, customer, monkeypatch, ten_vai):
    _dung_vai(db, monkeypatch, "san_xuat_tai_xuong")
    _, cv = _mot_cv(db, orders, lsx_svc, admin, customer)
    role_id = db.execute(select(Role.id).where(Role.name == ten_vai).order_by(Role.id)).scalars().first()
    u = User(username="thu_vai_mau", name="Thử vai mẫu", password_hash="x", role_id=role_id)
    db.add(u)
    db.commit()
    thuc_thi.bat_dau(db, user=u, cong_viec_id=cv.id)
    assert san_luong.tao_batch(db, user=u, cong_viec_id=cv.id, tong=5, tot=5, hong=0, tu_giao=False)["batch_id"]


def test_o_don_thuong_mai_da_chot_theo_don_san_xuat(db, monkeypatch):
    vai = _dung_vai(db, monkeypatch, "thuong_mai")
    for ten in ("NV Sales", "Trưởng phòng KD", "Giám đốc Kinh doanh", seed.ADMIN_ROLE):
        q = vai[ten]
        assert q["don_ban_thuong_mai"].can_approve_exception == q["don_hang_ban"].can_approve_exception, ten
    assert vai[seed.ADMIN_ROLE]["don_ban_thuong_mai"].can_approve_exception
    assert not vai["NV Sales"]["don_ban_thuong_mai"].can_approve_exception
