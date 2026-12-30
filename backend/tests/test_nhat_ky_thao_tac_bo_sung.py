"""Thao tác ghi dữ liệu phải có dòng ở Nhật ký hoạt động (bổ sung 28/12/2026)."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select, update

from app.audit_registry import THEO_MA
from app.db import SessionLocal
from app.models.attendance import AttendanceLog
from app.models.audit import AuditLog
from app.services.duyet import may
from tests.duyet.test_may import (  # noqa: F401 (fixture)
    buoc, cho, ct, dat_luong, db, gui, loai, nguoi, quyet, thang,
)
from tests.test_attendance_api import _admin_token, _h, _link_admin_employee, _make_location

TAI_XUONG = {"latitude": 10.0, "longitude": 106.0}


def _dong(*actions) -> list[AuditLog]:
    s = SessionLocal()
    try:
        return list(s.scalars(select(AuditLog).where(AuditLog.action.in_(actions)).order_by(AuditLog.id)))
    finally:
        s.close()


def test_cham_vao_ra_va_gui_giai_trinh(client):
    token = _admin_token(client)
    _make_location(client, token)
    _link_admin_employee(client, token)

    r1 = client.post("/api/attendance/check", json=TAI_XUONG, headers=_h(token)).json()
    client.post("/api/attendance/check", json=TAI_XUONG, headers=_h(token))  # bấm lại trong 90 giây
    (vao,) = _dong("attendance_check_in", "attendance_check_out")
    assert vao.action == "attendance_check_in"
    assert vao.target == f"attendance_log:{r1['log']['id']}"
    assert "NV Admin" in vao.detail and "chấm vào" in vao.detail and vao.detail.endswith("bằng web")
    # Không lộ toạ độ.
    assert "10.0" not in vao.detail and "106" not in vao.detail

    s = SessionLocal()
    try:
        log = s.get(AttendanceLog, r1["log"]["id"])
        s.execute(update(AttendanceLog).where(AttendanceLog.id == log.id)
                  .values(checked_at=log.checked_at - timedelta(seconds=120)))
        s.commit()
    finally:
        s.close()
    client.post("/api/attendance/check", json=TAI_XUONG, headers=_h(token))
    assert [d.action for d in _dong("attendance_check_in", "attendance_check_out")] == [
        "attendance_check_in", "attendance_check_out"]

    r = client.post("/api/attendance/me/adjust-request", headers=_h(token), json={
        "date": date.today().isoformat(), "check_type": "in", "suggested_time": "08:00", "reason": "Quên chấm"})
    assert r.status_code < 300, r.text
    assert len(_dong("create_attendance_adjust_request")) == 1

    nk = client.get("/api/audit?action=attendance_check_in", headers=_h(token)).json()["items"]
    assert len(nk) == 1


def test_doi_mat_khau_khong_lo_mat_khau(client):
    token = _admin_token(client)
    moi = "matkhau-thu-123"
    r = client.post("/api/auth/change-password", headers=_h(token),
                    json={"current_password": "admin123", "new_password": moi})
    assert r.status_code == 204, r.text
    (d,) = _dong("doi_mat_khau")
    assert moi not in (d.detail or "") and "admin123" not in (d.detail or "")


def test_duyet_ghi_buoc_giua_khong_trung_buoc_cuoi(db, loai, ct):  # noqa: F811
    dat_luong(db, thang(buoc("s1", "", nguoi(ct.a)), buoc("s2", "", nguoi(ct.b), allowTransfer=True)))
    gui(db, loai, ct)
    quyet(db, ct, ct.a)
    ds = list(db.scalars(select(AuditLog).where(AuditLog.action.like("duyet_%"))))
    assert [(d.action, d.actor_user_id) for d in ds] == [("duyet_buoc_dong_y", ct.a.id)]
    assert "Bước S1" in ds[0].detail

    may.chuyen(db, cho(db)[ct.b.id].id, actor=ct.b, user_id=ct.c.id, ly_do="Đi vắng")
    db.commit()
    assert len(list(db.scalars(select(AuditLog).where(AuditLog.action == "duyet_chuyen_viec")))) == 1
    assert all(d.action in THEO_MA for d in db.scalars(select(AuditLog).where(AuditLog.action.like("duyet_%"))))


def test_them_xoa_nhom_may(client):
    token = _admin_token(client)
    r = client.post("/api/nhom-may", json={"ten": "Nhóm thử nhật ký"}, headers=_h(token))
    assert r.status_code < 300, r.text
    goc = "/api/nhom-may"
    assert client.delete(f"{goc}/{r.json()['id']}", headers=_h(token)).status_code == 204
    assert [d.action for d in _dong("nhom_may_tao", "nhom_may_xoa")] == ["nhom_may_tao", "nhom_may_xoa"]
