"""Hỏi trước nút Duyệt nhanh (`/api/hop-thu/xem-truoc-duyet`): chỉ đọc, và số câu SQL cho cả lô."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import event, select

from app.db import SessionLocal, engine
from app.models.attendance import AttendanceLog
from app.models.duyet import DuyetViec
from app.models.employee import Employee
from app.models.payroll import SalaryAdvance
from app.models.profile_request import ProfileUpdateRequest
from app.models.user import User
from app.repositories.late_early_repo import LateEarlyRepository
from app.repositories.leave_repo import LeaveRepository
from app.repositories.overtime_repo import OvertimeRepository
from app.repositories.yeu_cau_huy_repo import YeuCauHuyRepository
from app.services import hop_thu
from tests.duyet.luong_nhan_su import gui_don
from tests.test_leaves_api import _admin_token, _link_admin_employee, _make_type

SO_VIEC = 100
LOAI = ("tam_ung", "cap_nhat_ho_so", "nghi_phep", "tang_ca", "di_muon", "huy_nghi_phep", "huy_tang_ca")


@pytest.fixture
def luong_don_nhan_su() -> bool:
    return True


def _tao(client, loai: str, so: int) -> list[str]:
    """Mỗi việc một nhân viên riêng: hàm đọc theo người không được nhờ trùng người mà đỡ câu."""
    token = _admin_token(client)
    _link_admin_employee(client, token)
    loai_nghi = _make_type(client, token) if "nghi_phep" in loai else None
    ma = []
    with SessionLocal() as db:
        for i in range(so):
            nv = Employee(code=f"XT{i:03d}", full_name=f"Người {i}")
            db.add(nv)
            db.commit()
            ma.append(_mot_don(db, loai, nv.id, loai_nghi, date(2027, 3, 1) + timedelta(days=i), i))
        db.commit()
    for m in ma:
        gui_don(loai, m)
    with SessionLocal() as db:
        return [str(i) for i in db.scalars(select(DuyetViec.id).where(
            DuyetViec.loai == loai, DuyetViec.trang_thai == "pending").order_by(DuyetViec.id))]


def _mot_don(db, loai: str, eid: int, loai_nghi: int | None, ngay: date, i: int) -> int:
    nghi, tang = LeaveRepository(db), OvertimeRepository(db)
    if loai == "tam_ung":
        obj = SalaryAdvance(code=f"TU-XT-{i}", employee_id=eid, period_year=2027, period_month=3,
                            advance_date=ngay, amount=100_000, status="pending")
    elif loai == "cap_nhat_ho_so":
        obj = ProfileUpdateRequest(employee_id=eid, status="pending", changes={"bank_account": "0123456789"})
    elif loai == "nghi_phep":
        return nghi.create_request(employee_id=eid, leave_type_id=loai_nghi, start_date=ngay, end_date=ngay,
                                   days=1, status="pending").id
    elif loai == "tang_ca":
        return tang.create_request(employee_id=eid, work_date=ngay, from_minute=1080, to_minute=1200,
                                   status="pending").id
    elif loai == "di_muon":
        return LateEarlyRepository(db).create_request(employee_id=eid, work_date=ngay, from_minute=480,
                                                      to_minute=495, status="pending").id
    else:
        goc = "nghi_phep" if loai == "huy_nghi_phep" else "tang_ca"
        don = (nghi.create_request(employee_id=eid, leave_type_id=loai_nghi, start_date=ngay, end_date=ngay,
                                   days=1, status="approved") if goc == "nghi_phep"
               else tang.create_request(employee_id=eid, work_date=ngay, from_minute=1080, to_minute=1200,
                                        status="approved"))
        return YeuCauHuyRepository(db).create(loai=goc, request_id=don.id, employee_id=eid, ly_do="đổi lịch",
                                              trang_thai="cho").id
    db.add(obj)
    db.commit()
    return obj.id


def _hoi(ids: list[str]) -> list[str]:
    cau: list[str] = []

    def nghe(*a):
        cau.append(a[2])

    with SessionLocal() as db:
        admin = db.scalars(select(User).where(User.username == "admin")).one()
        event.listen(engine, "before_cursor_execute", nghe)
        try:
            kq = hop_thu.xem_truoc_duyet(db, admin, ids)
            assert not db.new and not db.dirty and not db.deleted
            assert kq["blocked"] == []
        finally:
            event.remove(engine, "before_cursor_execute", nghe)
    return cau


@pytest.mark.parametrize("loai", LOAI)
def test_hoi_truoc_chi_doc_va_khong_tang_theo_so_viec(client, loai):
    ids = _tao(client, loai, SO_VIEC)
    assert len(ids) == SO_VIEC
    it, nhieu = _hoi(ids[:2]), _hoi(ids)
    assert [c for c in nhieu if not c.lstrip().upper().startswith("SELECT")] == []
    print(f"\n{loai}: 2 việc {len(it)} câu, {SO_VIEC} việc {len(nhieu)} câu")
    assert len(nhieu) <= len(it) + 3, f"{loai}: {len(it)} -> {len(nhieu)}"


def test_nap_san_van_chan_dung_nguoi_vuong(client):
    """Đường nạp theo lô không được bỏ sót: người có đơn nghỉ đã duyệt, người đã chấm công vẫn bị chặn."""
    token = _admin_token(client)
    _link_admin_employee(client, token)
    loai_nghi = _make_type(client, token)
    ngay = date(2027, 3, 2)
    with SessionLocal() as db:
        nv = [Employee(code=f"XV{i}", full_name=f"Người vướng {i}") for i in range(4)]
        db.add_all(nv)
        db.commit()
        tang = [OvertimeRepository(db).create_request(employee_id=n.id, work_date=ngay, from_minute=1080,
                                                      to_minute=1200, status="pending").id for n in nv[:2]]
        LeaveRepository(db).create_request(employee_id=nv[0].id, leave_type_id=loai_nghi, start_date=ngay,
                                           end_date=ngay, days=1, status="approved")
        nghi = [LeaveRepository(db).create_request(employee_id=n.id, leave_type_id=loai_nghi, start_date=ngay,
                                                   end_date=ngay, days=1, status="pending").id for n in nv[2:]]
        db.add(AttendanceLog(employee_id=nv[2].id, checked_at=datetime(2027, 3, 2, 1, 0, tzinfo=timezone.utc),
                             check_type="in"))
        db.commit()
    for khoa, ma in (("tang_ca", tang), ("nghi_phep", nghi)):
        for m in ma:
            gui_don(khoa, m)
    with SessionLocal() as db:
        viec = {(v.loai, v.ban_ghi_id): str(v.id) for v in db.scalars(select(DuyetViec))}
        admin = db.scalars(select(User).where(User.username == "admin")).one()
        ids = [viec["tang_ca", m] for m in tang] + [viec["nghi_phep", m] for m in nghi]
        vuong = {x["taskId"]: x["reason"] for x in hop_thu.xem_truoc_duyet(db, admin, ids)["blocked"]}
    assert set(vuong) == {viec["tang_ca", tang[0]], viec["nghi_phep", nghi[0]]}, vuong
    assert "đơn nghỉ" in vuong[viec["tang_ca", tang[0]]]
    assert "đã chấm công" in vuong[viec["nghi_phep", nghi[0]]]
