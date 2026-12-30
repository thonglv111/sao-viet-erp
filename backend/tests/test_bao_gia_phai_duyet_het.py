"""Sao Việt Nhật (15/12/2026): MỌI báo giá in ấn phải trình duyệt; duyệt xong mới được in và gửi khách.
Công tắc suy từ phân hệ `thuong_mai`: tắt (Sao Việt Nhật) = luật mới; bật (Hà Phương) = như cũ."""
from __future__ import annotations

import pytest

from app.config import settings
from tests.che_do_cu import dung_lai_luong
from tests.test_quotation_approval import _h, _seed_ptg, _token


def _bg_thuong(client, token) -> dict:
    pid = _seed_ptg(gia_von_tp=1_000_000)   # giá bán ~1,25tr: KHÔNG đặc thù
    r = client.post("/api/quotations", json={"phieu_tinh_gia_id": pid}, headers=_h(token))
    assert r.status_code in (200, 201), r.text
    return r.json()


def _tr(client, token, q, to):
    return client.post(f"/api/quotations/{q['id']}/transition", json={"to_status": to}, headers=_h(token))


@pytest.fixture
def sao_viet_nhat(client, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_bat", "")
    dung_lai_luong()


@pytest.fixture
def ha_phuong(client, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")
    dung_lai_luong()


def test_bat_nhap_khong_gui_khong_chot_duoc(client, sao_viet_nhat):
    t = _token(client)
    q = _bg_thuong(client, t)
    assert q["exception_required"] is False
    assert q["phai_duyet"] is True and q["duoc_in"] is False
    assert "pending_approval" in q["allowed_transitions"]
    assert "sent" not in q["allowed_transitions"] and "accepted" not in q["allowed_transitions"]
    assert _tr(client, t, q, "sent").status_code == 422
    assert _tr(client, t, q, "accepted").status_code == 422
    assert client.get(f"/api/quotations/{q['id']}/pdf", headers=_h(t)).status_code == 409


def test_bat_luong_thuong_trinh_duyet_in_gui(client, sao_viet_nhat):
    t = _token(client)
    q = _bg_thuong(client, t)
    r = _tr(client, t, q, "pending_approval")
    assert r.status_code == 200, r.text
    assert r.json()["duoc_in"] is False
    assert client.get(f"/api/quotations/{q['id']}/pdf", headers=_h(t)).status_code == 409
    # Duyệt vẫn bắt buộc lý do.
    assert client.post(f"/api/quotations/{q['id']}/approval", json={"decision": "approved", "note": ""},
                       headers=_h(t)).status_code == 422
    r = client.post(f"/api/quotations/{q['id']}/approval", json={"decision": "approved", "note": "ok"},
                    headers=_h(t))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved" and r.json()["duoc_in"] is True
    assert r.json()["exceptions"] == []
    assert client.get(f"/api/quotations/{q['id']}/pdf", headers=_h(t)).status_code == 200
    assert _tr(client, t, q, "sent").json()["status"] == "sent"
    # Nhật ký không gọi báo giá thường là "đặc thù".
    acts = client.get(f"/api/quotations/{q['id']}/activity", headers=_h(t)).json()["items"]
    assert not any("đặc thù" in (a["detail"] or "") for a in acts)


def test_bat_tu_choi_roi_tao_ban_moi_trinh_lai(client, sao_viet_nhat):
    t = _token(client)
    q = _bg_thuong(client, t)
    _tr(client, t, q, "pending_approval")
    r = client.post(f"/api/quotations/{q['id']}/approval", json={"decision": "rejected", "note": "giá thấp"},
                    headers=_h(t))
    assert r.json()["status"] == "rejected" and r.json()["duoc_in"] is False
    assert client.get(f"/api/quotations/{q['id']}/pdf", headers=_h(t)).status_code == 409
    rq = client.post(f"/api/quotations/{q['id']}/requote", json={"change_reason": "sửa giá"}, headers=_h(t))
    assert rq.status_code in (200, 201), rq.text
    assert rq.json()["status"] == "draft"
    assert _tr(client, t, q, "pending_approval").status_code == 200


def test_tat_giu_hanh_vi_cu(client, ha_phuong):
    t = _token(client)
    q = _bg_thuong(client, t)
    assert q["phai_duyet"] is False and q["duoc_in"] is True
    assert "sent" in q["allowed_transitions"]
    assert _tr(client, t, q, "pending_approval").status_code == 422   # thường: không trình duyệt
    assert client.get(f"/api/quotations/{q['id']}/pdf", headers=_h(t)).status_code == 200
    assert _tr(client, t, q, "sent").status_code == 200
