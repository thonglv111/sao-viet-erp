"""Cờ phân hệ `app_dien_thoai` (06/12/2026): TẮT (mặc định, production) thì hành vi y hệt đợt 2 trước khi có
app — máy chủ bỏ qua header app, `gps_gia`, `X-Van-Tay`; các đường app trả 404."""
from __future__ import annotations

import pytest

from app.config import settings
from app.db import SessionLocal
from app.models.attendance import AttendanceAppConfig, AttendanceDevice
from tests.test_app_cham_cong import (
    MA_1, VT_A, _cham, _cham_app, _db_may_app, _dem_log, _hd, _nhat_ky, _nv, _setup_cham,
)
from tests.test_attendance_api import _h


@pytest.fixture(autouse=True)
def _tat_app_dien_thoai(monkeypatch):
    monkeypatch.setattr(settings, "app_dien_thoai", False)
    monkeypatch.setattr(settings, "phan_he_bat", "")


def test_co_tat_luat_h_header_app_bi_bo_qua(client):
    admin = _setup_cham(client)
    a, _ = _nv(client, admin, "co-h-a", "NV Co H A")
    _db_may_app(a, "ck-co-h-a", MA_1)
    b, tok_b = _nv(client, admin, "co-h-b", "NV Co H B")
    r = _cham_app(client, tok_b, hd=_hd(MA_1))
    assert r.status_code == 200 and r.json()["success"] is True  # không bị chặn vì mã điện thoại
    db = SessionLocal()
    try:
        d = db.query(AttendanceDevice).filter(AttendanceDevice.employee_id == b).one()
        assert d.loai == "web" and d.ma_thiet_bi is None
    finally:
        db.close()


def test_co_tat_luat_k_khong_ap_va_bo_qua_x_van_tay(client):
    admin = _setup_cham(client)
    a, _ = _nv(client, admin, "co-k-a", "NV Co K A")
    _db_may_app(a, "ck-co-k-a", MA_1, van_tay=VT_A)
    b, tok_b = _nv(client, admin, "co-k-b", "NV Co K B")
    st = client.get("/api/attendance/me/status", headers={**_h(tok_b), "X-Van-Tay": VT_A}).json()
    assert st["may_cham"]["trung_may_app"] is False and st["may_cham"]["trang_thai_may_nay"] != "cua_nguoi_khac"
    assert st["check_block_reason"] is None
    r = _cham(client, tok_b, van_tay=VT_A)
    assert r.status_code == 200 and "đã cài app" not in r.text  # trùng vân tay máy app: theo luật D như đợt 2
    assert r.json()["may_cho_duyet"] is True  # luật D đợt 2: giữ chờ duyệt, không phải 400 của luật K


def test_co_tat_luat_l_gps_gia_bi_bo_qua(client):
    admin = _setup_cham(client)
    b, tok = _nv(client, admin, "co-l-b", "NV Co L B")
    r = _cham_app(client, tok, hd=_hd(MA_1), gps_gia=True)
    assert r.status_code == 200 and r.json()["success"] is True
    assert not _nhat_ky("fake_gps_attempt") and _dem_log(b) == 1


def test_co_tat_luat_m_app_cu_khong_bi_chan(client):
    admin = _setup_cham(client)
    db = SessionLocal()
    try:
        db.add(AttendanceAppConfig(phien_ban_toi_thieu="9.0.0"))
        db.commit()
    finally:
        db.close()
    b, tok = _nv(client, admin, "co-m-b", "NV Co M B")
    r = _cham_app(client, tok, hd=_hd(MA_1, "1.0.0"))
    assert r.status_code == 200 and r.json()["success"] is True
    r = _cham_app(client, tok, hd=_hd(None, "1.0.0"))  # thiếu mã máy cũng không sao khi cờ tắt
    assert r.status_code == 200


def test_co_tat_cac_duong_app_tra_404_va_phan_he_nam_trong_danh_sach_tat(client):
    admin = _setup_cham(client)
    url = "/api/attendance"
    assert client.get(f"{url}/app-info").status_code == 404
    assert client.get(f"{url}/app/android.apk").status_code == 404
    assert client.get(f"{url}/app-config", headers=_h(admin)).status_code == 404
    assert client.put(f"{url}/app-config", headers=_h(admin), json={"phien_ban_toi_thieu": "1.0.1"}).status_code in (404, 405)
    assert client.post(f"{url}/app-config/apk", headers=_h(admin), data={"phien_ban": "1.0.0"},
                       files={"file": ("a.apk", b"x", "application/octet-stream")}).status_code in (404, 405)
    ds = client.get("/api/auth/permissions", headers=_h(admin)).json()["phan_he_tat"]
    assert "app_dien_thoai" in ds


def test_co_bat_bang_env_hoac_phan_he_bat(client, monkeypatch):
    admin = _setup_cham(client)
    monkeypatch.setattr(settings, "app_dien_thoai", True)
    assert client.get("/api/attendance/app-info").status_code == 200
    assert "app_dien_thoai" not in client.get("/api/auth/permissions", headers=_h(admin)).json()["phan_he_tat"]
    monkeypatch.setattr(settings, "app_dien_thoai", False)
    monkeypatch.setattr(settings, "phan_he_bat", "app_dien_thoai")
    assert client.get("/api/attendance/app-info").status_code == 200
