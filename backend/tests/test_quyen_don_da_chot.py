"""Đơn hàng bán đã chốt (24/12/2026): Kinh doanh chỉ thao tác lúc nháp. Xuất hàng đi ô Lập phiếu giao hàng (Trợ lý kinh doanh),
lưu ý sản xuất và hủy đơn đi ô `approve_exception`. Đơn thương mại cùng luật (`test_don_thuong_mai_da_chot.py`)."""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.db_migrations import MIGRATIONS, _migrate_o_xuat_hang_don_ban
from app.models.employee import Employee
from app.models.order import STATUS_DRAFT, Order

from tests.test_giao_hang_api import _don_da_chot
from tests.test_phan_quyen_24_12 import _h, _nguoi

GHI = {"can_read": True, "can_create": True, "can_update": True, "can_delete": True}


def _vai(ten: str, *, lap_phieu: bool = False, **co) -> dict:
    quyen = {"don_hang_ban": {"can_read": True, **co}}
    if lap_phieu:
        quyen["phieu_giao_hang"] = {"can_read": True, "can_create": True}
    uid = _nguoi(ten, quyen)
    with SessionLocal() as db:
        db.add(Employee(code=f"NV-{ten}", full_name=ten, user_id=uid))
        db.commit()
    return _h(uid)


def _doi(oid: int, **cot) -> None:
    with SessionLocal() as db:
        o = db.get(Order, oid)
        for k, v in cot.items():
            setattr(o, k, v)
        db.commit()


def _xuat(client, h, oid, lid):
    """Xuất hàng ở đơn = lập phiếu giao hàng (nút Xuất hàng cũ đã bỏ)."""
    with SessionLocal() as db:
        khach = db.get(Order, oid).customer_id
    return client.post("/api/phieu-giao-hang", headers=h, json={
        "customer_id": khach, "ngay_giao": date.today().isoformat(),
        "dong": [{"order_id": oid, "order_line_id": lid, "so_luong": 10}]})


def _huy(client, h, oid):
    return client.post(f"/api/orders/{oid}/cancel", headers=h, json={"reason": "Khách đổi ý", "fault": "khach"})


def _luu_y(client, h, oid):
    return client.post(f"/api/orders/{oid}/production-hint", headers=h,
                       json={"is_rush": True, "production_note": "Chạy trước"})


@pytest.fixture
def tat_giao_hang(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")


def test_kinh_doanh_khong_lam_gi_duoc_khi_don_da_chot(client, tat_giao_hang):
    h = _vai("qdc-sale", can_create=True, can_update=True, can_delete=True)
    oid, lid = _don_da_chot(suffix="QDC1")
    assert [_xuat(client, h, oid, lid).status_code, _huy(client, h, oid).status_code,
            _luu_y(client, h, oid).status_code] == [403, 403, 403]
    assert client.get(f"/api/orders/{oid}", headers=h).json()["status"] == "ordered"


def test_kinh_doanh_van_huy_duoc_don_nhap(client):
    h = _vai("qdc-sale2", can_update=True)
    oid, _ = _don_da_chot(suffix="QDC2", nap_ton=False)
    _doi(oid, status=STATUS_DRAFT)
    r = _huy(client, h, oid)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled"


def test_tro_ly_lap_phieu_nhung_khong_sua_huy_don(client, tat_giao_hang):
    h = _vai("qdc-kt", lap_phieu=True)
    oid, lid = _don_da_chot(suffix="QDC3")
    # Ô Xuất hàng cũ của đơn một mình không còn mở được đường xuất nào.
    assert _xuat(client, _vai("qdc-cu", can_request=True), oid, lid).status_code == 403
    r = _xuat(client, h, oid, lid)
    assert r.status_code == 201, r.text
    assert [_huy(client, h, oid).status_code, _luu_y(client, h, oid).status_code,
            client.post(f"/api/orders/{oid}/confirm", headers=h).status_code] == [403, 403, 403]


def test_o_sua_huy_don_da_chot(client, tat_giao_hang):
    h = _vai("qdc-tp", can_approve_exception=True)
    oid, lid = _don_da_chot(suffix="QDC4")
    assert _xuat(client, h, oid, lid).status_code == 403
    r = _luu_y(client, h, oid)
    assert r.status_code == 200 and r.json()["is_rush"] is True, r.text
    r = _huy(client, h, oid)
    assert r.status_code == 200 and r.json()["status"] == "cancelled", r.text
    # Đơn nháp là việc của người có ô Sửa đơn.
    nhap, _ = _don_da_chot(suffix="QDC5", nap_ton=False)
    _doi(nhap, status=STATUS_DRAFT)
    assert _huy(client, h, nhap).status_code == 403


def test_xuat_hang_ha_phuong_cung_o(client, monkeypatch):
    """Đường xuất riêng đã gỡ (xuất bằng Phiếu giao hàng); danh sách đơn vị vận chuyển vẫn theo ô cũ."""
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")
    monkeypatch.setattr(settings, "phan_he_bat", "giao_hang_hp")
    sale, kt = _vai("qdc-hp-sale", can_update=True), _vai("qdc-hp-kt", can_request=True)
    vc = "/api/giao-hang-hp/don-vi-van-chuyen"
    assert client.post(vc, headers=sale, json={"ten": "Xe ghép A"}).status_code == 403
    assert client.post(vc, headers=kt, json={"ten": "Xe ghép A"}).status_code == 201


# --- mg 0537 -------------------------------------------------------------------------------------
def test_migration_0537():
    eng = create_engine("sqlite:///:memory:")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE role_permissions (role_id INTEGER, module_key VARCHAR(60), can_update BOOLEAN, "
                       "can_request BOOLEAN, can_approve_exception BOOLEAN, can_manage_permissions BOOLEAN)"))
        # 1 quản trị; 2 trưởng phòng KD còn cờ cũ; 3 sale; 4 sửa ma trận nhưng chỉ xem đơn.
        c.execute(text("INSERT INTO role_permissions VALUES "
                       "(1,'don_hang_ban',1,0,0,0),(1,'phong_ban',1,0,0,1),(2,'don_hang_ban',1,1,1,1),"
                       "(3,'don_hang_ban',1,1,0,0),(4,'don_hang_ban',0,1,0,0),(4,'phong_ban',1,0,0,1),"
                       "(3,'kho',1,1,0,0)"))
    with Session(eng) as db:
        _migrate_o_xuat_hang_don_ban(db)
        o = {(r[0], r[1]): (bool(r[2]), bool(r[3])) for r in db.execute(text(
            "SELECT role_id, module_key, can_request, can_approve_exception FROM role_permissions"))}
    assert [o[(i, "don_hang_ban")] for i in (1, 2, 3, 4)] == [
        (True, True), (False, True), (False, False), (False, False)]
    assert o[(3, "kho")] == (True, False)      # dòng kho giữ nguyên
    assert "0537_o_xuat_hang_don_ban" in [m[0] for m in MIGRATIONS]
    with Session(create_engine("sqlite:///:memory:")) as db:
        _migrate_o_xuat_hang_don_ban(db)       # chưa có bảng thì im
