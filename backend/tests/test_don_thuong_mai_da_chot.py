"""Đơn thương mại đã chốt theo đúng luật đơn sản xuất (26/12/2026, mg 0549): hủy đi ô "Sửa, hủy đơn đã chốt",
đơn nháp vẫn đi ô Chỉnh sửa. Chạy ở cấu hình In Hà Phương."""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.config import settings
from app.db_migrations import MIGRATIONS, _migrate_o_don_thuong_mai_da_chot
from tests.test_don_thuong_mai import _admin, _hang, _khach
from tests.test_luot_xuat_thuong_mai import _kho, _nhap
from tests.test_phan_quyen_24_12 import _h, _nguoi

SALE = {"can_read": True, "can_create": True, "can_update": True, "can_delete": True}


@pytest.fixture
def ha_phuong(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai,giao_hang_hp")


def _sale(ten: str, **them) -> dict:
    return _h(_nguoi(ten, {"don_ban_thuong_mai": {**SALE, **them}}))


def _don(client, h, ma: str) -> int:
    hid, dv = _hang(client, h, ma)
    r = client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": _khach(client, h, f"Khách {ma}"), "lines": [{"hang_id": hid, "dvt": dv, "qty": 1}]})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _chot(client, h, oid: int) -> None:
    r = client.post(f"/api/orders/{oid}/confirm", headers=h)
    assert r.status_code == 200, r.text


def _huy(client, h, oid: int):
    return client.post(f"/api/orders/{oid}/cancel", headers=h, json={"reason": "Khách đổi ý", "fault": "khach"})


def test_sale_huy_duoc_nhap_khong_huy_duoc_don_da_chot(client, ha_phuong):
    admin = _admin(client)
    nhap, chot = _don(client, admin, "TM-DC1"), _don(client, admin, "TM-DC2")
    _chot(client, admin, chot)
    h = _sale("dc-sale")
    assert _huy(client, h, chot).status_code == 403
    assert client.get(f"/api/orders/{chot}", headers=h).json()["status"] == "ordered"
    r = _huy(client, h, nhap)
    assert r.status_code == 200 and r.json()["status"] == "cancelled", r.text


def test_co_o_thi_huy_duoc_don_da_chot(client, ha_phuong):
    admin = _admin(client)
    chot = _don(client, admin, "TM-DC3")
    _chot(client, admin, chot)
    r = _huy(client, _sale("dc-tp", can_approve_exception=True), chot)
    assert r.status_code == 200 and r.json()["status"] == "cancelled", r.text


def test_sale_van_xuat_ngay_duoc(client, ha_phuong):
    admin = _admin(client)
    hid, dv = _hang(client, admin, "TM-DC4", gia=10000)
    kho = _kho(client, admin, "Cửa hàng DC4")
    _nhap(client, admin, kho, hid, dv, 5, 8000)
    r = client.post("/api/thuong-mai/ban-nhanh", headers=_sale("dc-quay"), json={
        "customer_id": _khach(client, admin, "Khách DC4"),
        "lines": [{"hang_id": hid, "dvt": dv, "qty": 2}],
        "xuat": {"kho_id": kho, "ghi_so": False, "phuong_thuc": {"loai": "khong_giao"}}})
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "ordered"


def test_migration_0549():
    eng = create_engine("sqlite:///:memory:")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE role_permissions (role_id INTEGER, module_key VARCHAR(60), can_update BOOLEAN, "
                       "can_approve_exception BOOLEAN)"))
        c.execute(text("INSERT INTO role_permissions VALUES (1,'don_ban_thuong_mai',1,0),"
                       "(2,'don_ban_thuong_mai',0,0),(3,'don_hang_ban',1,0),(4,'don_ban_thuong_mai',0,1)"))
    for _ in range(2):
        with Session(eng) as db:
            _migrate_o_don_thuong_mai_da_chot(db)
        with eng.connect() as c:
            assert c.execute(text("SELECT role_id, can_approve_exception FROM role_permissions ORDER BY role_id")
                             ).all() == [(1, 1), (2, 0), (3, 0), (4, 1)]
    assert [m for m, _ in MIGRATIONS].count("0549_o_don_thuong_mai_da_chot") == 1
