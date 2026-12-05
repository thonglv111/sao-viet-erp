"""Chấm RA ngay sau VÀO không bị luật chống bấm đúp nuốt mất (05/12/2026).

Ca thật trên production: chấm VÀO 14:18:30, bấm "Chấm ra" (đã xác nhận) trước 14:20 ⇒ máy chủ coi là
bấm đúp lượt VÀO, trả lại "Bạn đã chấm VÀO…" và không ghi RA. Nay FE gửi kèm `luot` = chiều đang hiện
trên nút: chỉ gộp khi lượt vừa ghi CÙNG chiều; khác chiều với lượt máy chủ tính ra (màn đã cũ) thì từ
chối, không ghi nhầm chiều. Client cũ (không gửi `luot`) giữ hành vi cũ.
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import update

from app.db import SessionLocal
from app.models.attendance import AttendanceLog
from tests.test_attendance_api import _admin_token, _h, _link_admin_employee, _make_location

TAI_XUONG = {"latitude": 10.0, "longitude": 106.0}


def _logs(client, token) -> list[str]:
    items = client.get("/api/attendance/me/logs", headers=_h(token)).json()["items"]
    return sorted(l["check_type"] for l in items)


def _chuan_bi(client) -> str:
    token = _admin_token(client)
    _make_location(client, token)
    _link_admin_employee(client, token)
    return token


def _cham(client, token, luot=None):
    body = dict(TAI_XUONG) if luot is None else {**TAI_XUONG, "luot": luot}
    return client.post("/api/attendance/check", json=body, headers=_h(token))


def test_bam_ra_ngay_sau_vao_thi_ghi_ra(client):
    token = _chuan_bi(client)
    r1 = _cham(client, token, "in").json()
    r2 = _cham(client, token, "out").json()
    assert r1["success"] and r1["check_type"] == "in"
    assert r2["success"] and r2["check_type"] == "out"
    assert r2["log"]["id"] != r1["log"]["id"]
    assert _logs(client, token) == ["in", "out"]


def test_bam_vao_hai_lan_van_chi_ghi_mot_luot(client):
    token = _chuan_bi(client)
    r1 = _cham(client, token, "in").json()
    r2 = _cham(client, token, "in").json()
    assert r2["success"] and r2["log"]["id"] == r1["log"]["id"]
    assert "đã chấm VÀO" in r2["message"]
    assert _logs(client, token) == ["in"]


def test_man_cu_bam_sai_chieu_thi_tu_choi(client):
    """Màn mở trên máy khác còn nút VÀO, trong khi lượt kế tiếp là RA: không ghi RA thay người."""
    token = _chuan_bi(client)
    r1 = _cham(client, token, "in").json()
    db = SessionLocal()
    try:
        log = db.get(AttendanceLog, r1["log"]["id"])
        db.execute(update(AttendanceLog).where(AttendanceLog.id == log.id)
                   .values(checked_at=log.checked_at - timedelta(seconds=120)))
        db.commit()
    finally:
        db.close()

    r2 = _cham(client, token, "in")
    assert r2.status_code == 400
    assert "chưa cập nhật" in r2.json()["detail"]
    assert "chấm RA" in r2.json()["detail"]
    assert _logs(client, token) == ["in"]


def test_luot_sai_gia_tri_coi_nhu_client_cu(client):
    token = _chuan_bi(client)
    r1 = _cham(client, token, "bay").json()
    r2 = _cham(client, token, "bay").json()
    assert r1["check_type"] == "in"
    assert r2["log"]["id"] == r1["log"]["id"]
    assert _logs(client, token) == ["in"]
