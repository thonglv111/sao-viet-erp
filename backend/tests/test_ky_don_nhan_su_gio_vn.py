"""Lọc theo kỳ của đơn nhân sự tính NGÀY theo giờ Việt Nam: đơn gửi 0 đến 7 giờ sáng không lùi một ngày."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from app.db import SessionLocal
from app.repositories.late_early_repo import LateEarlyRepository
from app.repositories.leave_repo import LeaveRepository
from app.repositories.overtime_repo import OvertimeRepository
from tests.test_leaves_api import _admin_token, _h, _link_admin_employee, _make_type

# 01:47 ngày 25/12 giờ Việt Nam.
LUC_GUI = datetime(2026, 12, 24, 18, 47, tzinfo=timezone.utc)


@pytest.mark.parametrize("duong", ["leaves", "overtime", "late-early"])
def test_don_gui_luc_rang_sang_thuoc_dung_ngay(client, duong):
    token = _admin_token(client)
    loai = _make_type(client, token)
    eid = _link_admin_employee(client, token)
    ngay = date(2027, 1, 15)
    with SessionLocal() as db:
        if duong == "leaves":
            don = LeaveRepository(db).create_request(employee_id=eid, leave_type_id=loai, start_date=ngay,
                                                     end_date=ngay, days=1, status="pending")
        elif duong == "overtime":
            don = OvertimeRepository(db).create_request(employee_id=eid, work_date=ngay, from_minute=1080,
                                                        to_minute=1200, status="pending")
        else:
            don = LateEarlyRepository(db).create_request(employee_id=eid, work_date=ngay, from_minute=480,
                                                         to_minute=510, status="pending")
        don.created_at = LUC_GUI
        db.commit()

    def so(d: str) -> int:
        r = client.get(f"/api/{duong}?tu_ngay={d}&den_ngay={d}&moc=tao", headers=_h(token))
        assert r.status_code == 200, r.text
        return r.json()["total"]

    assert so("2026-12-25") == 1
    assert so("2026-12-24") == 0
