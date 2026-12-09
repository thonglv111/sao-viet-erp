"""Thu hồi cả ngày công và đổi ảnh mẫu khuôn mặt (kế hoạch 2026-12-08-nhat-ky-theo-ngay-thu-hoi).

Ngày bị thu hồi hết phải giống hệt ngày không chấm; lượt chấm SAU lúc thu hồi tính bình thường;
Khôi phục trả lại đúng như cũ.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal
from app.models.attendance import AttendanceLog, EmployeeKhuonMat
from app.models.overtime import OvertimeRequest
from app.repositories.attendance_repo import AttendanceRepository
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.rbac_repo import RoleRepository
from app.security import create_access_token
from app.services import hang_doi
from app.services.attendance_service import AttendanceService
from app.services.overtime_service import OvertimeService
from tests.test_attendance_api import (
    _admin_token, _dept_id, _h, _link_employee, _make_location, _make_worker,
)
from tests.test_cham_cong_anh import (
    KINH_DOANH, SAN_XUAT, _b64, _cham, _jpeg, _nguoi_xem, _tep, _viec_trong_hang, kho,  # noqa: F401
)

VN = timezone(timedelta(hours=7))
NAM, THANG = 2026, 5          # tháng đã qua: chốt được, không đụng "hôm nay"


@pytest.fixture(autouse=True)
def _bat_khuon_mat(monkeypatch):
    monkeypatch.setattr(settings, "khuon_mat", True)
    hang_doi.xoa_het()
    yield
    hang_doi.xoa_het()


@pytest.fixture
def tin(monkeypatch):
    """Sự kiện đẩy riêng tới từng người."""
    ra: list[tuple[int, dict]] = []
    monkeypatch.setattr("app.routers.attendance.hub.publish", lambda uid, e: ra.append((uid, e)))
    return ra


def _ca(client, admin, eid: int, bat_dau: str, ket_thuc: str, *, qua_dem: bool = False) -> None:
    sid = client.post(
        "/api/attendance/shifts",
        json={"name": f"Ca bỏ lượt {eid}", "start_time": bat_dau, "end_time": ket_thuc,
              "is_overnight": qua_dem},
        headers=_h(admin),
    ).json()["id"]
    r = client.put(f"/api/employees/{eid}/shift",
                   json={"default_shift_id": sid, "effective_from": "2020-01-01"}, headers=_h(admin))
    assert r.status_code == 200, r.text


def _dung(client, ca=("08:00", "17:00"), *, qua_dem=False, ten="tho-bo"):
    """Admin, một thợ có ca, và người được tích `view_face` phạm vi tất cả."""
    admin = _admin_token(client)
    _make_location(client, admin)
    uid = _make_worker(ten, _dept_id(SAN_XUAT))
    eid = _link_employee(client, admin, full_name=f"NV {ten}", dept_id=_dept_id(SAN_XUAT),
                         user_id=uid, assign_shift=False)
    _ca(client, admin, eid, *ca, qua_dem=qua_dem)
    nguoi_bo = _nguoi_xem("nguoi-bo", "all", KINH_DOANH, can_view_face=True, can_view_log=True)
    client.cookies.clear()
    return SimpleNamespace(admin=admin, eid=eid, uid=uid, tok=create_access_token(str(uid)),
                           bo_uid=nguoi_bo, bo=create_access_token(str(nguoi_bo)))


def _them(eid: int, ngay: int, gio: str, loai: str, *, thang: int = THANG, **them) -> int:
    hh, mm = (int(x) for x in gio.split(":"))
    db = SessionLocal()
    try:
        log = AttendanceLog(employee_id=eid, check_type=loai,
                            checked_at=datetime(NAM, thang, ngay, hh, mm, tzinfo=VN)
                            .astimezone(timezone.utc), **them)
        db.add(log)
        db.commit()
        return log.id
    finally:
        db.close()


def _log(log_id: int) -> AttendanceLog:
    db = SessionLocal()
    try:
        return db.get(AttendanceLog, log_id)
    finally:
        db.close()


def _ngay(ngay: int, thang: int = THANG) -> str:
    return f"{NAM}-{thang:02d}-{ngay:02d}"


def _thu_hoi(client, tok, eid: int, ngay: str, ly_do: str = "Chấm hộ"):
    return client.post("/api/attendance/ngay-cong/thu-hoi",
                       json={"employee_id": eid, "ngay": ngay, "ly_do": ly_do}, headers=_h(tok))


def _khoi_phuc(client, tok, eid: int, ngay: str):
    return client.post("/api/attendance/ngay-cong/khoi-phuc",
                       json={"employee_id": eid, "ngay": ngay}, headers=_h(tok))


def _thu_duoc(client, d, ngay: int | str, ly_do: str = "Chấm hộ") -> dict:
    r = _thu_hoi(client, d.bo, d.eid, ngay if isinstance(ngay, str) else _ngay(ngay), ly_do)
    assert r.status_code == 200, r.text
    return r.json()


def _phuc_duoc(client, d, ngay: int | str) -> dict:
    r = _khoi_phuc(client, d.bo, d.eid, ngay if isinstance(ngay, str) else _ngay(ngay))
    assert r.status_code == 200, r.text
    return r.json()


def _danh_dau_bo(log_id: int) -> None:
    """Đánh dấu thẳng một lượt là đã thu hồi (cho test lọc và đếm)."""
    db = SessionLocal()
    try:
        db.get(AttendanceLog, log_id).bo_luc = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()


def _o(client, d, ngay: int) -> dict:
    r = client.get(f"/api/attendance/timesheet?year={NAM}&month={THANG}", headers=_h(d.admin))
    assert r.status_code == 200, r.text
    hang = next(x for x in r.json()["rows"] if x["employee_id"] == d.eid)
    return hang["days"].get(str(ngay)) or {}


def _chi_tiet(client, d, ngay: int) -> dict:
    r = client.get(f"/api/attendance/day?employee_id={d.eid}&date={NAM}-{THANG:02d}-{ngay:02d}",
                   headers=_h(d.admin))
    assert r.status_code == 200, r.text
    return r.json()


def _hang_cong(d) -> dict:
    """Hàng Bảng công đầy đủ (có `late_off_days`, `hanging_days` — API không trả ra)."""
    db = SessionLocal()
    try:
        svc = AttendanceService(AttendanceRepository(db), EmployeeRepository(db), AuditLogRepository(db))
        ts = svc.monthly_timesheet(year=NAM, month=THANG, only_employee_id=d.eid)
        return ts["rows"][0]
    finally:
        db.close()


def _chot(client, d):
    return client.post("/api/attendance/period/lock", json={"year": NAM, "month": THANG},
                       headers=_h(d.admin))


def _ky(client, d) -> dict:
    return client.get(f"/api/attendance/period?year={NAM}&month={THANG}", headers=_h(d.admin)).json()


def _cham_bu(client, d, ngay: int, loai: str, gio: str, *, hom_sau: bool = False) -> dict:
    r = client.post("/api/attendance/adjust", json={
        "employee_id": d.eid, "date": f"{NAM}-{THANG:02d}-{ngay:02d}", "check_type": loai,
        "time": gio, "next_day": hom_sau, "reason": "chấm bù"}, headers=_h(d.admin))
    assert r.status_code == 200, r.text
    return r.json()


# --- thu hồi: ngày đó thành không chấm công ---------------------------------------------------


def _phieu_tc(eid: int, ngay: int, tu: int, den: int) -> None:
    db = SessionLocal()
    try:
        db.add(OvertimeRequest(employee_id=eid, work_date=date(NAM, THANG, ngay), from_minute=tu,
                               to_minute=den, status="approved"))
        db.commit()
    finally:
        db.close()


def _nhu_khong_cham(client, d, ngay: int) -> None:
    o = _o(client, d, ngay)
    assert o["cong"] is None and o["first_in"] is None and o["last_out"] is None
    assert o["khong_cham"] is True and not o["late"] and not o.get("ot_minutes")
    hang = _hang_cong(d)
    assert hang["late_off_days"] == [] and hang["hanging_days"] == 0


def test_ca_ngay_thu_hoi_thi_nhu_khong_cham(client):
    d = _dung(client)
    ids = [_them(d.eid, 12, "08:30", "in"), _them(d.eid, 12, "17:00", "out")]
    truoc = _o(client, d, 12)
    assert truoc["late"] is True and truoc["cong"] > 0

    hang = _thu_duoc(client, d, 12, "  Người khác chấm hộ  ")
    assert hang["employee_id"] == d.eid and hang["ngay"] == _ngay(12)
    assert [x["id"] for x in hang["luot"]] == ids
    assert all(x["bo_ly_do"] == "Người khác chấm hộ" and x["bo_luc"].endswith("Z")
               for x in hang["luot"])
    assert hang["thu_hoi"]["ly_do"] == "Người khác chấm hộ" and hang["thu_hoi"]["nguoi"] == "nguoi-bo"
    assert hang["thu_hoi"]["luc"].endswith("Z")

    _nhu_khong_cham(client, d, 12)
    assert _hang_cong(d)["total_days"] == 0
    chi_tiet = _chi_tiet(client, d, 12)
    assert chi_tiet["cong"] == 0 and chi_tiet["reason"] == "Ngày công đã bị thu hồi"
    assert len(chi_tiet["punches"]) == 2
    assert all(_log(i).bo_boi_user_id == d.bo_uid for i in ids)       # đánh dấu, không xoá


def test_thu_hoi_ngay_treo_thi_chot_duoc(client):
    d = _dung(client)
    _them(d.eid, 12, "08:00", "in")
    assert _ky(client, d)["hanging_days"] == 1
    assert _chot(client, d).status_code == 400
    _thu_duoc(client, d, 12)
    _nhu_khong_cham(client, d, 12)
    r = _chot(client, d)
    assert r.status_code == 200 and r.json()["status"] == "locked", r.text


def test_cham_lai_sau_thu_hoi_ma_thieu_ra_van_la_ngay_treo(client):
    """Lượt chấm sau khi thu hồi tính BÌNH THƯỜNG, kể cả chặn chốt công."""
    d = _dung(client)
    _them(d.eid, 12, "07:50", "in")
    _thu_duoc(client, d, 12)
    _them(d.eid, 12, "08:00", "in")
    assert _o(client, d, 12)["first_in"] == "08:00"
    assert _ky(client, d)["hanging_days"] == 1
    assert _chot(client, d).status_code == 400


def test_ca_dem_thu_hoi_ca_luot_ra_sang_hom_sau(client):
    d = _dung(client, ("22:00", "06:00"), qua_dem=True)
    dem_12 = [_them(d.eid, 12, "22:00", "in"), _them(d.eid, 13, "06:00", "out")]
    dem_13 = [_them(d.eid, 13, "22:00", "in"), _them(d.eid, 14, "06:00", "out")]
    hom_sau = _o(client, d, 13)
    assert hom_sau["cong"] == 1.0

    hang = _thu_duoc(client, d, 12)
    assert [x["id"] for x in hang["luot"]] == dem_12
    assert all(_log(i).bo_luc is not None for i in dem_12)
    assert all(_log(i).bo_luc is None for i in dem_13)
    _nhu_khong_cham(client, d, 12)
    assert _o(client, d, 13) == hom_sau


def test_tang_ca_mat_theo_ngay_thu_hoi_va_khoi_phuc_tra_lai(client):
    d = _dung(client)
    _phieu_tc(d.eid, 12, 17 * 60 + 30, 19 * 60 + 30)
    ids = [_them(d.eid, 12, g, l) for g, l in
           (("08:00", "in"), ("17:00", "out"), ("17:30", "in"), ("19:30", "out"))]
    truoc, hang_truoc = _o(client, d, 12), _hang_cong(d)
    assert truoc["cong"] == 1.0 and truoc["ot_minutes"] == 120

    _thu_duoc(client, d, 12)
    assert all(_log(i).bo_luc is not None for i in ids)
    o = _o(client, d, 12)
    assert o["cong"] is None and not o.get("ot_minutes") and o["khong_cham"] is True

    hang = _phuc_duoc(client, d, 12)
    assert hang["thu_hoi"] is None and all(x["bo_luc"] is None for x in hang["luot"])
    assert _o(client, d, 12) == truoc and _hang_cong(d) == hang_truoc


@pytest.mark.parametrize("them_lai", [False, True])
def test_cham_bu_sau_thu_hoi_tinh_theo_luot_moi_va_khoi_phuc(client, them_lai):
    d = _dung(client)
    cu = [_them(d.eid, 12, "09:00", "in"), _them(d.eid, 12, "16:00", "out")]
    goc = [_log(i).checked_at for i in cu]
    _thu_duoc(client, d, 12)
    _cham_bu(client, d, 12, "in", "07:55")
    chi_tiet = _cham_bu(client, d, 12, "out", "17:05")
    assert chi_tiet["cong"] == 1.0 and len(chi_tiet["punches"]) == 4
    o = _o(client, d, 12)
    assert o["cong"] == 1.0 and o["first_in"] == "07:55" and o["last_out"] == "17:05"
    # Chấm bù KHÔNG đè lên lượt đã thu hồi.
    assert [_log(i).checked_at for i in cu] == goc and not any(_log(i).is_manual for i in cu)
    if them_lai:
        hang = _phuc_duoc(client, d, 12)
        assert len(hang["luot"]) == 4 and hang["thu_hoi"] is None
        # Bốn lượt cùng hiệu lực thì ghép phiên như mọi ngày: 07:55 vào, 09:00 vào, 16:00 ra, 17:05 ra
        # ⇒ phiên ca chính là 09:00–16:00. Muốn tính theo lượt bù thì nhân sự xoá lượt bù hoặc lượt cũ.
        o = _o(client, d, 12)
        assert o["cong"] == 0.89 and o["first_in"] == "07:55" and o["last_out"] == "17:05"
        assert _ky(client, d)["hanging_days"] == 0


def test_thu_hoi_lan_hai_chi_dong_luot_con_hieu_luc(client):
    d = _dung(client)
    cu = _them(d.eid, 12, "08:00", "in")
    _thu_duoc(client, d, 12, "lần một")
    moi = _them(d.eid, 12, "08:10", "in")
    hang = _thu_duoc(client, d, 12, "lần hai")
    assert (_log(cu).bo_ly_do, _log(moi).bo_ly_do) == ("lần một", "lần hai")
    assert hang["thu_hoi"]["ly_do"] == "lần hai"
    _phuc_duoc(client, d, 12)
    assert _log(cu).bo_luc is None and _log(moi).bo_luc is None
    assert _log(cu).bo_ly_do is None and _log(cu).bo_boi_user_id is None


def test_co_nhan_ma_khong_thu_hoi_thi_chot_binh_thuong(client):
    d = _dung(client)
    _them(d.eid, 12, "08:00", "in", mat_ket_qua="khong_dung")
    _them(d.eid, 12, "17:00", "out", mat_ket_qua="khong_anh")
    assert _o(client, d, 12)["cong"] == 1.0
    assert _chot(client, d).status_code == 200


# --- nghỉ phép, tăng ca, đếm sau chốt, đi muộn hôm nay ----------------------------------------


def test_thu_hoi_xong_thi_duyet_duoc_don_nghi(client):
    d = _dung(client)
    db = SessionLocal()
    try:
        roles = RoleRepository(db)
        vai = roles.get_by_name_and_department("Thợ trống quyền", _dept_id(SAN_XUAT))
        roles.set_permission(role_id=vai.id, module_key="nghi_phep", scope="own",
                             can_read=True, can_create=True)
        db.commit()
    finally:
        db.close()
    loai = client.post("/api/leaves/types", json={"name": "Phép thu hồi", "is_paid": True,
                                                  "annual_quota": 12}, headers=_h(d.admin)).json()["id"]
    _them(d.eid, 12, "08:00", "in")
    _them(d.eid, 12, "17:00", "out")
    don = client.post("/api/leaves", json={"leave_type_id": loai, "start_date": _ngay(12),
                                           "end_date": _ngay(12)}, headers=_h(d.tok))
    assert don.status_code == 201, don.text
    duyet = f"/api/leaves/{don.json()['id']}/approve"
    truoc = client.post(duyet, json={}, headers=_h(d.admin))
    assert truoc.status_code == 400 and "đã chấm công" in truoc.json()["detail"]
    _thu_duoc(client, d, 12)
    sau = client.post(duyet, json={}, headers=_h(d.admin))
    assert sau.status_code == 200, sau.text


def test_luot_thu_hoi_khong_tinh_la_da_vao_tang_ca(client):
    d = _dung(client)
    _them(d.eid, 12, "17:00", "in")
    phieu = SimpleNamespace(employee_id=d.eid, work_date=date(NAM, 5, 12),
                            from_minute=17 * 60, to_minute=19 * 60)

    def da_vao() -> bool:
        db = SessionLocal()
        try:
            return OvertimeService._da_cham_vao_tang_ca(
                SimpleNamespace(_attendance=AttendanceRepository(db)), phieu)
        finally:
            db.close()

    assert da_vao()
    _thu_duoc(client, d, 12)
    assert not da_vao()


def test_luot_thu_hoi_khong_tinh_phat_sinh_sau_chot(client):
    d = _dung(client)
    _them(d.eid, 12, "08:00", "in")

    def dem() -> int:
        db = SessionLocal()
        try:
            return len(AttendanceRepository(db).list_logs_created_after(
                datetime(NAM, 5, 1, tzinfo=timezone.utc), datetime(NAM, 6, 1, tzinfo=timezone.utc),
                datetime(2000, 1, 1, tzinfo=timezone.utc)))
        finally:
            db.close()

    assert dem() == 1
    _thu_duoc(client, d, 12)
    assert dem() == 0


def test_hom_nay_thu_hoi_thi_khong_con_di_muon_va_co_mat(client):
    d = _dung(client)
    hom_nay = datetime.now(VN).date()
    db = SessionLocal()
    try:
        db.add(AttendanceLog(employee_id=d.eid, check_type="in",
                             checked_at=datetime(hom_nay.year, hom_nay.month, hom_nay.day, 11, 0,
                                                 tzinfo=VN).astimezone(timezone.utc)))
        db.commit()
    finally:
        db.close()

    def kpi() -> dict:
        return client.get("/api/attendance/kpi", headers=_h(d.admin)).json()

    assert kpi()["late_today"] == 1 and kpi()["present_now"] == 1
    _thu_duoc(client, d, hom_nay.isoformat())
    sau = kpi()
    assert sau["late_today"] == 0 and sau["present_now"] == 0 and sau["missing_out"] == 0


def test_cham_lai_sau_thu_hoi_bat_dau_bang_vao(client, tin):
    d = _dung(client, ("00:00", "23:59"))
    cu = _cham(client, d.tok)["log"]["id"]

    def trang_thai() -> dict:
        return client.get("/api/attendance/me/status", headers=_h(d.tok)).json()

    truoc = trang_thai()
    assert truoc["next_action"] == "out" and truoc["today"]["first_in"]
    hom_nay = datetime.now(VN).date()
    _thu_duoc(client, d, hom_nay.isoformat(), "Không đúng người")
    sau = trang_thai()
    assert sau["next_action"] == "in" and sau["today"] is None and not sau["last_check"]
    [cua_toi] = client.get("/api/attendance/me/logs", headers=_h(d.tok)).json()["items"]
    assert cua_toi["bo_ly_do"] == "Không đúng người" and cua_toi["bo_luc"].endswith("Z")

    # Bấm lại ngay (dưới 90 giây): là lượt VÀO MỚI, không trả lại lượt đã thu hồi.
    moi = _cham(client, d.tok)
    assert moi["check_type"] == "in" and moi["log"]["id"] != cu
    assert trang_thai()["next_action"] == "out" and trang_thai()["today"]["first_in"]

    [(uid, su_kien)] = [x for x in tin if x[1]["type"].startswith("attendance_day_")]
    assert uid == d.uid
    assert su_kien == {"type": "attendance_day_revoked", "code": f"{hom_nay:%d/%m/%Y}",
                       "note": "Không đúng người"}
    tin.clear()
    _phuc_duoc(client, d, hom_nay.isoformat())
    assert [x for x in tin if x[1]["type"].startswith("attendance_day_")] == [
        (d.uid, {"type": "attendance_day_restored", "code": f"{hom_nay:%d/%m/%Y}"})]


# --- cổng: kỳ chốt, quyền, phạm vi, lý do ------------------------------------------------------


def test_ky_da_chot_thi_mo_lai_moi_thu_hoi_va_khoi_phuc_duoc(client):
    d = _dung(client, ("22:00", "06:00"), qua_dem=True)
    _them(d.eid, 31, "22:00", "in")
    ra = _them(d.eid, 1, "06:00", "out", thang=6)     # thuộc ngày công 31/05
    mo = lambda: client.post("/api/attendance/period/reopen",  # noqa: E731
                             json={"year": NAM, "month": THANG}, headers=_h(d.admin))
    assert _chot(client, d).status_code == 200
    r = _thu_hoi(client, d.bo, d.eid, _ngay(31))
    assert r.status_code == 400 and "đã chốt" in r.json()["detail"]
    assert _log(ra).bo_luc is None
    assert mo().status_code == 200
    _thu_duoc(client, d, 31)
    assert _log(ra).bo_luc is not None
    assert _chot(client, d).status_code == 200
    r = _khoi_phuc(client, d.bo, d.eid, _ngay(31))
    assert r.status_code == 400 and "đã chốt" in r.json()["detail"]
    assert mo().status_code == 200
    _phuc_duoc(client, d, 31)
    assert _log(ra).bo_luc is None


def test_quyen_pham_vi_ly_do_va_lam_hai_lan(client):
    d = _dung(client)
    log_id = _them(d.eid, 12, "08:00", "in")
    khong_quyen = create_access_token(str(_nguoi_xem(
        "chi-cham-bu", "all", KINH_DOANH, can_view_log=True, can_adjust=True)))
    phong_khac = create_access_token(str(_nguoi_xem(
        "bo-phong-khac", "department", KINH_DOANH, can_view_face=True)))
    for tok, ma in ((khong_quyen, 403), (d.admin, 403), (phong_khac, 404)):
        assert _thu_hoi(client, tok, d.eid, _ngay(12)).status_code == ma
        assert _khoi_phuc(client, tok, d.eid, _ngay(12)).status_code == ma
    for rong in ("", "   ", "x" * 301):
        assert _thu_hoi(client, d.bo, d.eid, _ngay(12), rong).status_code == 422
    assert client.post("/api/attendance/ngay-cong/thu-hoi",
                       json={"employee_id": d.eid, "ngay": _ngay(12)},
                       headers=_h(d.bo)).status_code == 422
    assert _thu_hoi(client, d.bo, 999999, _ngay(12)).status_code == 404
    r = _thu_hoi(client, d.bo, d.eid, _ngay(20))
    assert r.status_code == 400 and "không còn lượt" in r.json()["detail"]
    r = _khoi_phuc(client, d.bo, d.eid, _ngay(12))
    assert r.status_code == 400 and "không có lượt" in r.json()["detail"]
    assert _log(log_id).bo_luc is None
    # Đường bỏ từng lượt đã gỡ.
    assert client.post(f"/api/attendance/logs/{log_id}/bo", json={"ly_do": "x"},
                       headers=_h(d.bo)).status_code in (404, 405)

    _thu_duoc(client, d, 12, "lần một")
    r = _thu_hoi(client, d.bo, d.eid, _ngay(12), "lần hai")
    assert r.status_code == 400 and _log(log_id).bo_ly_do == "lần một"
    _phuc_duoc(client, d, 12)

    db = SessionLocal()
    try:
        dong = db.execute(text(
            "SELECT action, actor_user_id, target, detail FROM audit_logs "
            "WHERE action IN ('thu_hoi_ngay_cong', 'khoi_phuc_ngay_cong') ORDER BY id")).all()
    finally:
        db.close()
    assert [x[0] for x in dong] == ["thu_hoi_ngay_cong", "khoi_phuc_ngay_cong"]
    assert all(x[1] == d.bo_uid and x[2] == f"attendance_day:{_ngay(12)}" for x in dong)
    assert "lần một" in dong[0][3] and "NV tho-bo" in dong[0][3]


# --- lọc nhãn ---------------------------------------------------------------------------------


def test_loc_nhan(client, monkeypatch):
    d = _dung(client)
    sai = _them(d.eid, 12, "08:00", "in", mat_ket_qua="khong_dung")
    mo = _them(d.eid, 12, "17:00", "out", mat_ket_qua="khong_ro")
    thieu = _them(d.eid, 13, "08:00", "in", mat_ket_qua="khong_anh")
    dung = _them(d.eid, 13, "17:00", "out", mat_ket_qua="dung")
    _danh_dau_bo(dung)
    tat_ca = {sai, mo, thieu, dung}

    def loc(tok, *nhan) -> set[int]:
        r = client.get("/api/attendance/logs", params={"nhan": list(nhan)}, headers=_h(tok))
        assert r.status_code == 200, r.text
        assert r.json()["total"] == len(r.json()["items"])
        return {x["id"] for x in r.json()["items"]}

    assert loc(d.bo) == tat_ca
    assert loc(d.bo, "khong_dung") == {sai}
    assert loc(d.bo, "khong_ro", "khong_anh") == {mo, thieu}
    assert loc(d.bo, "da_bo") == {dung}
    assert loc(d.bo, "khong_dung", "da_bo") == {sai, dung}
    assert loc(d.bo, "la_hoac") == tat_ca                    # giá trị lạ = không lọc
    # Không có quyền xem ảnh: bỏ qua lọc, không để lọc làm lộ nhãn.
    chi_nhat_ky = create_access_token(str(_nguoi_xem(
        "chi-nhat-ky", "all", KINH_DOANH, can_view_log=True)))
    assert loc(chi_nhat_ky, "khong_dung") == tat_ca
    monkeypatch.setattr(settings, "khuon_mat", False)
    monkeypatch.setattr(settings, "phan_he_bat", "")
    assert loc(d.bo, "khong_dung") == tat_ca


# --- ảnh mẫu ----------------------------------------------------------------------------------


def _mau(eid: int) -> EmployeeKhuonMat | None:
    db = SessionLocal()
    try:
        return db.query(EmployeeKhuonMat).filter(EmployeeKhuonMat.employee_id == eid).one_or_none()
    finally:
        db.close()


def _gan(log_id: int, **cot) -> None:
    db = SessionLocal()
    try:
        log = db.get(AttendanceLog, log_id)
        for k, v in cot.items():
            setattr(log, k, v)
        db.commit()
    finally:
        db.close()


def _khoa(url: str) -> str:
    return url.removeprefix("/api/files/")


def _lam_mau(client, tok, log_id: int):
    return client.post(f"/api/attendance/logs/{log_id}/lam-mau", headers=_h(tok))


def _xem_mau(client, tok, eid: int):
    return client.get(f"/api/attendance/khuon-mat/{eid}", headers=_h(tok))


def test_lam_mau(client, kho):
    d = _dung(client, ("00:00", "23:59"))
    binh = _link_employee(client, d.admin, full_name="Bình", dept_id=_dept_id(SAN_XUAT),
                          user_id=_make_worker("binh-mau", _dept_id(SAN_XUAT)))
    anh = _jpeg()
    mot = _cham(client, d.tok, anh=_b64(anh))["log"]
    hai = _them(d.eid, 12, "08:00", "in", anh_url=f"/api/files/cham-cong-anh/{d.eid}/cu.jpg",
                mat_ket_qua="dung", mat_diem=0.9)
    khong_anh = _them(d.eid, 12, "17:00", "out", mat_ket_qua="khong_anh")
    _gan(mot["id"], mat_ket_qua="khong_dung", mat_diem=0.1, mat_giong_employee_id=binh)
    _viec_trong_hang()
    hang_doi.xoa_het()

    assert _xem_mau(client, d.bo, d.eid).json() == {"anh_url": None, "updated_at": None,
                                                    "nguon": None, "nguoi_doi": None}
    r = _lam_mau(client, d.bo, mot["id"])
    assert r.status_code == 200, r.text
    kq = r.json()
    assert kq["anh_url"].startswith(f"/api/files/cham-cong-mau/{d.eid}/") and "Bình" in kq["canh_bao"]
    assert (kho.root / _khoa(kq["anh_url"])).read_bytes() == anh
    mau = _mau(d.eid)
    assert mau.anh_url == kq["anh_url"] and mau.vector is None and mau.nguon == "nhan_su"
    assert mau.log_id == mot["id"] and mau.cap_nhat_boi_user_id == d.bo_uid
    for log_id in (mot["id"], hai):
        log = _log(log_id)
        assert (log.mat_ket_qua, log.mat_diem, log.mat_giong_employee_id) == ("cho", None, None)
    assert _log(khong_anh).mat_ket_qua == "khong_anh"
    assert sorted(v["log_id"] for v in _viec_trong_hang()) == sorted([mot["id"], hai])
    xem = _xem_mau(client, d.bo, d.eid).json()
    assert xem["anh_url"] == kq["anh_url"] and xem["updated_at"].endswith("Z")

    # Bản mẫu là bản chép riêng: xoá ảnh lượt không mất mẫu.
    kho.delete(_khoa(mot["anh_url"]))
    assert (kho.root / _khoa(kq["anh_url"])).exists()

    # Đổi mẫu lần nữa: một dòng, ảnh mẫu cũ bị xoá.
    kho.save(_khoa(mot["anh_url"]), anh)
    moi = _lam_mau(client, d.bo, mot["id"]).json()
    assert moi["canh_bao"] is None and moi["anh_url"] != kq["anh_url"]
    assert not (kho.root / _khoa(kq["anh_url"])).exists()
    assert (kho.root / _khoa(moi["anh_url"])).exists()
    assert _mau(d.eid).anh_url == moi["anh_url"]

    db = SessionLocal()
    try:
        so = db.execute(text("SELECT COUNT(*) FROM audit_logs WHERE action = 'doi_anh_mau' "
                             "AND actor_user_id = :u"), {"u": d.bo_uid}).scalar()
    finally:
        db.close()
    assert so == 2


def test_lam_mau_luot_khong_con_anh(client, kho):
    d = _dung(client)
    khong = _them(d.eid, 12, "08:00", "in", mat_ket_qua="khong_anh")
    mat_tep = _them(d.eid, 12, "17:00", "out", mat_ket_qua="dung",
                    anh_url=f"/api/files/cham-cong-anh/{d.eid}/da-xoa.jpg")
    for log_id in (khong, mat_tep):
        r = _lam_mau(client, d.bo, log_id)
        assert r.status_code == 400 and "không còn ảnh" in r.json()["detail"], r.text
    assert _mau(d.eid) is None and _tep(kho) == []
    assert _log(mat_tep).mat_ket_qua == "dung"


def test_quyen_anh_mau_va_co_tat(client, kho, monkeypatch):
    d = _dung(client, ("00:00", "23:59"))
    log_id = _cham(client, d.tok, anh=_b64(_jpeg()))["log"]["id"]
    khong_quyen = create_access_token(str(_nguoi_xem(
        "khong-xem", "all", KINH_DOANH, can_view_log=True)))
    phong_khac = create_access_token(str(_nguoi_xem(
        "mau-phong-khac", "department", KINH_DOANH, can_view_face=True)))
    for tok, ma in ((khong_quyen, 403), (phong_khac, 404)):
        assert _lam_mau(client, tok, log_id).status_code == ma
        assert _xem_mau(client, tok, d.eid).status_code == ma
    assert _mau(d.eid) is None

    monkeypatch.setattr(settings, "khuon_mat", False)
    monkeypatch.setattr(settings, "phan_he_bat", "")
    hom_nay = datetime.now(VN).date().isoformat()
    assert _thu_hoi(client, d.bo, d.eid, hom_nay).status_code == 404
    assert _khoi_phuc(client, d.bo, d.eid, hom_nay).status_code == 404
    assert _lam_mau(client, d.bo, log_id).status_code == 404
    assert _xem_mau(client, d.bo, d.eid).status_code == 404
    assert _log(log_id).bo_luc is None
