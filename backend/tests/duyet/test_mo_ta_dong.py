"""Dòng danh sách duyệt phải phân biệt được hai đơn cùng người cùng loại: loại tự khai câu mô tả ngắn."""
from __future__ import annotations

from datetime import date

import pytest

from app.db import SessionLocal
from app.repositories.attendance_repo import AttendanceRepository
from tests.duyet.luong_nhan_su import gui_don
from tests.test_leaves_api import _admin_token, _h, _link_admin_employee


@pytest.fixture
def luong_don_nhan_su() -> bool:
    return True


def test_hai_luot_chinh_cong_cung_ngay_khac_dong_chu(client):
    token = _admin_token(client)
    eid = _link_admin_employee(client, token)
    with SessionLocal() as db:
        ma = [AttendanceRepository(db).create_request(employee_id=eid, work_date=date(2027, 3, 2), check_type=c,
                                                      reason="quên bấm", status="pending").id for c in ("in", "out")]
    for m in ma:
        gui_don("chinh_cong", m)
    cho = {"Chấm vào ngày 02/03/2027", "Chấm ra ngày 02/03/2027"}
    for duong in ("/api/hop-thu", "/api/duyet/tasks", "/api/hop-thu/duyet"):
        r = client.get(duong, headers=_h(token))
        assert r.status_code == 200, r.text
        assert {d.get("note") for d in r.json()["items"] if d.get("type") == "chinh_cong"} == cho, duong
