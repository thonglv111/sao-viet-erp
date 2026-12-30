"""Máy chấm công — chặn chấm công hộ (spec 2026-12-04-may-cham-cong-design).

Lượt chấm GPS chỉ nhận từ trình duyệt là máy chấm công của chính nhân viên (đợt 2, 05/12/2026: lần chấm đầu tự
nhận máy, máy khác tự gửi yêu cầu đổi máy, trùng vân tay thì chờ duyệt), nhận diện bằng cookie HttpOnly `cham_cong_may`.
TestClient dùng MỘT kho cookie cho mọi người gọi, nên mỗi lần gọi đều dọn kho rồi nạp đúng cookie
của "trình duyệt" đang đóng vai — nếu không thì cookie của người này lọt sang người kia.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.db_migrations import (
    _migrate_may_cham_cong, _migrate_may_cham_cong_dot2, _migrate_tach_o_duyet_may_cham_cong,
)
from app.models.attendance import AttendanceDevice, AttendanceLog
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.security import create_access_token, hash_password
from app.services.may_cham_cong import ten_may_tu_ua
from tests.test_attendance_api import (
    _admin_token, _dept_id, _h, _link_employee, _make_location, _make_worker,
)

CK = "cham_cong_may"
TAI_XUONG = {"latitude": 10.0, "longitude": 106.0}
UA_ANDROID = ("Mozilla/5.0 (Linux; Android 13; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/120.0.0.0 Mobile Safari/537.36")
UA_IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
             "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
from tests.duyet.luong_nhan_su import dung_luong_nhan_su, gui_don


def _goi(client, method: str, url: str, token: str, *, cookie: str | None = None, ua: str | None = None,
         json=None):
    """Một lần gọi từ một 'trình duyệt' có (hoặc không có) cookie máy chấm công."""
    client.cookies.clear()
    if cookie:
        client.cookies.set(CK, cookie, path="/api/attendance")
    headers = dict(_h(token))
    if ua:
        headers["user-agent"] = ua
    r = client.request(method, url, headers=headers, json=json)
    client.cookies.clear()
    return r


def _nv(client, admin, username: str, ten: str, dept: str = "Hành chính nhân sự"):
    uid = _make_worker(username, _dept_id(dept))
    emp_id = _link_employee(client, admin, full_name=ten, dept_id=_dept_id(dept), user_id=uid)
    return emp_id, create_access_token(str(uid))


def _db_may(emp_id: int, ma: str, *, trang_thai: str = "dang_dung", van_tay: str | None = None,
            ten: str = "Chrome trên Android", tu_nhan: bool = False) -> int:
    """Chèn thẳng một máy vào DB (mã thô `ma` ⇒ SHA-256) để dựng sẵn trạng thái, khỏi đi qua `check`."""
    db = SessionLocal()
    try:
        dev = AttendanceDevice(
            employee_id=emp_id, token_hash=hashlib.sha256(ma.encode()).hexdigest(), ten_may=ten,
            trang_thai=trang_thai, van_tay=van_tay,
            decided_by=None if (tu_nhan or trang_thai == "cho_duyet") else 1,
            decided_at=None if trang_thai == "cho_duyet" else datetime.now(timezone.utc))
        db.add(dev)
        db.commit()
        return dev.id
    finally:
        db.close()


def _cham(client, tok, *, cookie=None, ua=UA_ANDROID, van_tay=None, toa_do=None):
    body = dict(toa_do or TAI_XUONG)
    if van_tay is not None:
        body["van_tay"] = van_tay
    return _goi(client, "POST", "/api/attendance/check", tok, cookie=cookie, ua=ua, json=body)


def _duyet(client, admin, dev_id: int):
    r = client.post(f"/api/attendance/devices/{dev_id}/approve", headers=_h(admin))
    assert r.status_code == 200, r.text
    return r.json()


def _chu_hop_le(client, admin, username="nv-may", ten="NV May", van_tay=None):
    """NV đã có máy `dang_dung` (được duyệt): trả (emp_id, token đăng nhập, cookie máy, id máy)."""
    emp_id, tok = _nv(client, admin, username, ten)
    ma = f"ma-{username}"
    return emp_id, tok, ma, _db_may(emp_id, ma, van_tay=van_tay)


def _cho_duyet(client, admin, username="nv-cd", ten="NV Cho Duyet", dept="Hành chính nhân sự"):
    """NV có một yêu cầu `cho_duyet`: trả (emp_id, token đăng nhập, cookie của yêu cầu, id yêu cầu)."""
    emp_id, tok = _nv(client, admin, username, ten, dept)
    ma = f"cd-{username}"
    did = _db_may(emp_id, ma, trang_thai="cho_duyet")
    gui_don("may_cham_cong", did)  # dựng tay vẫn phải qua cửa gửi duyệt như yêu cầu sinh từ lượt chấm
    return emp_id, tok, ma, did


def _dem_may(emp_id: int | None = None, trang_thai: str | None = None) -> int:
    db = SessionLocal()
    try:
        q = db.query(AttendanceDevice)
        if emp_id is not None:
            q = q.filter(AttendanceDevice.employee_id == emp_id)
        if trang_thai is not None:
            q = q.filter(AttendanceDevice.trang_thai == trang_thai)
        return q.count()
    finally:
        db.close()


def _dem_log(emp_id: int) -> int:
    db = SessionLocal()
    try:
        return db.query(AttendanceLog).filter(AttendanceLog.employee_id == emp_id).count()
    finally:
        db.close()


def _setup_cham(client):
    admin = _admin_token(client)
    _make_location(client, admin)
    return admin


VT_A = "a" * 64
VT_B = "b" * 64


# --- lần chấm đầu tự nhận máy (luật B) ----------------------------------------------------------


def test_lan_cham_dau_tu_nhan_may_va_dat_cookie(client):
    admin = _setup_cham(client)
    emp_id, tok = _nv(client, admin, "nv-dau", "NV Lan Dau")
    r = _cham(client, tok, van_tay=VT_A)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["success"] is True and body["may_cho_duyet"] is False
    ck = r.cookies.get(CK)
    assert ck and len(ck) >= 40
    set_cookie = r.headers["set-cookie"].lower()
    assert "httponly" in set_cookie and "path=/api/attendance" in set_cookie
    assert "samesite=lax" in set_cookie and f"max-age={400 * 24 * 3600}" in set_cookie
    db = SessionLocal()
    try:
        dev = db.query(AttendanceDevice).filter(AttendanceDevice.employee_id == emp_id).one()
        # DB chỉ giữ SHA-256 của mã; máy tự nhận: dang_dung, không người duyệt, requested = decided.
        assert dev.token_hash == hashlib.sha256(ck.encode()).hexdigest() != ck
        assert dev.trang_thai == "dang_dung" and dev.decided_by is None and dev.decision_note is None
        assert dev.decided_at is not None and dev.decided_at == dev.requested_at
        assert dev.ten_may == "Chrome trên Android" and dev.van_tay == VT_A
        log = db.query(AttendanceLog).filter(AttendanceLog.employee_id == emp_id).one()
        assert log.device_id == dev.id and body["log"]["device_id"] == dev.id
    finally:
        db.close()
    st = _goi(client, "GET", "/api/attendance/me/status", tok, cookie=ck).json()
    assert st["may_cham"]["trang_thai_may_nay"] == "dang_dung" and st["can_check"] is True
    assert st["may_cham"]["may_nay"]["tu_nhan"] is True


def test_lan_dau_ngoai_vung_khong_tao_may(client):
    admin = _setup_cham(client)
    emp_id, tok = _nv(client, admin, "nv-xa", "NV Xa")
    r = _cham(client, tok, toa_do={"latitude": 11.0, "longitude": 106.0})
    assert r.status_code == 200 and r.json()["success"] is False and r.json()["within_range"] is False
    assert r.json()["may_cho_duyet"] is False and CK not in r.cookies
    assert _dem_may(emp_id) == 0 and _dem_log(emp_id) == 0


def test_van_tay_sai_dang_coi_nhu_khong_gui_khong_422(client):
    admin = _setup_cham(client)
    emp_id, tok = _nv(client, admin, "nv-vt-sai", "NV Van Tay Sai")
    r = _cham(client, tok, van_tay="khong-phai-hex")
    assert r.status_code == 200 and r.json()["success"] is True
    db = SessionLocal()
    try:
        assert db.query(AttendanceDevice).filter(AttendanceDevice.employee_id == emp_id).one().van_tay is None
    finally:
        db.close()
    emp2, tok2 = _nv(client, admin, "nv-vt-dai", "NV Van Tay Dai")
    assert _cham(client, tok2, van_tay="a" * 65).status_code == 200


# --- máy khác ⇒ tự gửi yêu cầu đổi máy (luật C) ------------------------------------------------


def test_cham_tu_trinh_duyet_khac_tao_dung_mot_yeu_cau_roi_huy_cai_cu(client, monkeypatch):
    admin = _setup_cham(client)
    emp_id, tok, ck_cu, id_cu = _chu_hop_le(client, admin, "nv-doi-may", "NV Doi May")
    goi_sse = []
    monkeypatch.setattr("app.routers.attendance._notify_device_pending", lambda: goi_sse.append(1))
    r1 = _cham(client, tok, ua=UA_IPHONE)  # không cookie
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["success"] is False and b1["within_range"] is True and b1["may_cho_duyet"] is True
    assert b1["log"] is None and 'Máy chấm công của bạn là "Chrome trên Android"' in b1["message"]
    ck1 = r1.cookies.get(CK)
    assert ck1 and ck1 != ck_cu and "httponly" in r1.headers["set-cookie"].lower()
    assert _dem_log(emp_id) == 0 and _dem_may(emp_id, "cho_duyet") == 1 and len(goi_sse) == 1
    # Bấm lại từ một trình duyệt khác nữa: yêu cầu cũ thành huy, vẫn một yêu cầu chờ, không báo SSE lại.
    r2 = _cham(client, tok, ua=UA_ANDROID)
    ck2 = r2.cookies.get(CK)
    assert r2.json()["may_cho_duyet"] is True and ck2 and ck2 != ck1
    assert _dem_may(emp_id, "cho_duyet") == 1 and _dem_may(emp_id, "huy") == 1 and len(goi_sse) == 1
    assert _dem_may(emp_id, "dang_dung") == 1  # máy cũ không bị đụng
    db = SessionLocal()
    try:
        cu = db.query(AttendanceDevice).filter(AttendanceDevice.token_hash ==
                                               hashlib.sha256(ck1.encode()).hexdigest()).one()
        assert cu.trang_thai == "huy"
    finally:
        db.close()
    # Người duyệt thấy dòng chờ, biết đây là đổi máy.
    ds = client.get("/api/attendance/devices?trang_thai=cho_duyet", headers=_h(admin)).json()
    dong = ds["items"][0]
    assert dong["may_dang_dung_cu"] == "Chrome trên Android" and dong["ten_nhan_vien"] == "NV Doi May"
    assert dong["tu_nhan"] is False and dong["trung_voi"] is None
    # Máy cũ vẫn chấm được.
    ok = _cham(client, tok, cookie=ck_cu)
    assert ok.json()["success"] is True and ok.json()["log"]["device_id"] == id_cu


def test_cham_ra_tu_trinh_duyet_khac_cung_bi_giu_cham_ra_bang_may_minh_thanh_cong(client, monkeypatch):
    from app.services.attendance_service import AttendanceService
    admin = _setup_cham(client)
    emp_id, tok, ck, dev_id = _chu_hop_le(client, admin, "nv-ra", "NV Cham Ra")
    vao = _cham(client, tok, cookie=ck)
    assert vao.json()["success"] is True and vao.json()["check_type"] == "in"
    # Ngay sau lượt vào (trong 90 giây, KHÔNG tắt chống bấm lại): trình duyệt khác chấm RA vẫn bị giữ.
    r = _cham(client, tok, ua=UA_IPHONE)
    b = r.json()
    assert r.status_code == 200 and b["success"] is False and b["may_cho_duyet"] is True
    assert b["log"] is None and CK in r.cookies
    assert _dem_log(emp_id) == 1 and _dem_may(emp_id, "cho_duyet") == 1
    # Chấm RA bằng máy mình (tắt chống bấm lại để lượt ra không bị coi là bấm lại) ⇒ thành công.
    monkeypatch.setattr(AttendanceService, "CHONG_BAM_LAI_GIAY", 0)
    ra = _cham(client, tok, cookie=ck)
    assert ra.json()["success"] is True and ra.json()["check_type"] == "out"
    assert ra.json()["log"]["device_id"] == dev_id and _dem_log(emp_id) == 2


def test_may_bi_thu_hoi_thi_lan_sau_tu_nhan_nhu_lan_dau(client):
    # Chủ dự án chốt 06/12/2026: thu hồi xong thì lần chấm tiếp theo tự nhận máy, không tạo yêu cầu.
    admin = _setup_cham(client)
    emp_id, tok = _nv(client, admin, "nv-thu-hoi", "NV Thu Hoi")
    ck_cu = "ma-thu-hoi-cu"
    _db_may(emp_id, ck_cu, trang_thai="thu_hoi")
    r = _cham(client, tok, cookie=ck_cu)  # chính máy đã bị thu hồi
    b = r.json()
    assert r.status_code == 200 and b["success"] is True and not b.get("may_cho_duyet")
    assert _dem_may(emp_id, "dang_dung") == 1 and _dem_may(emp_id, "cho_duyet") == 0
    assert _dem_log(emp_id) == 1


def test_thu_hoi_roi_cham_may_khac_cung_tu_nhan(client):
    admin = _setup_cham(client)
    emp_id, tok = _nv(client, admin, "nv-th-khac", "NV Thu Hoi Khac")
    _db_may(emp_id, "ma-th-khac-cu", trang_thai="thu_hoi")
    r = _cham(client, tok)  # trình duyệt khác, không cookie
    assert r.json()["success"] is True and _dem_may(emp_id, "dang_dung") == 1
    assert _dem_may(emp_id, "cho_duyet") == 0


def test_thu_hoi_roi_van_tay_trung_nguoi_khac_van_phai_duyet(client):
    # Luật D vẫn giữ: không có máy đang dùng nhưng vân tay trùng máy người khác thì chờ duyệt.
    admin = _setup_cham(client)
    _chu_hop_le(client, admin, "nv-th-chu", "NV Chu May", van_tay=VT_A)
    emp_b, tok_b = _nv(client, admin, "nv-th-b", "NV B Thu Hoi")
    _db_may(emp_b, "ma-th-b-cu", trang_thai="thu_hoi")
    r = _cham(client, tok_b, van_tay=VT_A, ua=UA_IPHONE)
    assert r.json()["may_cho_duyet"] is True and _dem_may(emp_b, "dang_dung") == 0


def test_may_tu_nhan_bi_thu_hoi_thi_lan_sau_tu_nhan_lai(client, monkeypatch):
    # Lượt chấm thứ hai trong 90 giây bị coi là bấm lại (trả lượt vừa ghi) nên tắt chống bấm lại ở ca này.
    from app.services.attendance_service import AttendanceService
    monkeypatch.setattr(AttendanceService, "CHONG_BAM_LAI_GIAY", 0)
    admin = _setup_cham(client)
    emp_id, tok = _nv(client, admin, "nv-tn-th", "NV Tu Nhan Thu Hoi")
    ck = _cham(client, tok).cookies.get(CK)
    dev_id = client.get("/api/attendance/devices?trang_thai=dang_dung", headers=_h(admin)).json()["items"][0]["id"]
    assert client.post(f"/api/attendance/devices/{dev_id}/revoke", json={}, headers=_h(admin)).status_code == 200
    r = _cham(client, tok, cookie=ck)
    assert r.json()["success"] is True and _dem_may(emp_id, "dang_dung") == 1


# --- chặn sớm (luật E) ---------------------------------------------------------------------------


def test_cookie_la_yeu_cau_cho_cua_chinh_minh_bi_400(client):
    admin = _setup_cham(client)
    emp_id, tok, ck, _ = _cho_duyet(client, admin, "nv-e1", "NV E Mot")
    r = _cham(client, tok, cookie=ck)
    assert r.status_code == 400 and "đang chờ duyệt" in r.json()["detail"]
    assert _dem_log(emp_id) == 0 and _dem_may(emp_id) == 1


def test_cookie_la_may_cua_nguoi_khac_bi_400_khong_tao_gi(client):
    admin = _setup_cham(client)
    _, _, ck_a, _ = _chu_hop_le(client, admin, "nv-a", "Nguyễn Văn A")
    emp_b, tok_b = _nv(client, admin, "nv-b", "NV B")
    r = _cham(client, tok_b, cookie=ck_a)
    assert r.status_code == 400 and "máy chấm công của người khác" in r.json()["detail"]
    assert _dem_may() == 1 and _dem_log(emp_b) == 0
    # Cả máy đang chờ duyệt của người khác cũng chặn.
    _, _, ck_c, _ = _cho_duyet(client, admin, "nv-c", "NV C")
    assert _cham(client, tok_b, cookie=ck_c).status_code == 400
    assert _dem_may(emp_b) == 0


# --- trùng vân tay (luật D) ---------------------------------------------------------------------


def test_trung_van_tay_voi_may_cua_nguoi_khac_thi_khong_tu_nhan(client):
    admin = _setup_cham(client)
    _chu_hop_le(client, admin, "nv-chu-may", "Trần Thị Chủ", van_tay=VT_A)
    emp_b, tok_b = _nv(client, admin, "nv-muon", "NV Muon May")
    r = _cham(client, tok_b, van_tay=VT_A, ua=UA_IPHONE)
    b = r.json()
    assert r.status_code == 200 and b["success"] is False and b["may_cho_duyet"] is True
    assert "cần người duyệt xác nhận" in b["message"] and "Trần Thị Chủ" not in b["message"]
    assert CK in r.cookies and _dem_log(emp_b) == 0
    assert _dem_may(emp_b, "dang_dung") == 0 and _dem_may(emp_b, "cho_duyet") == 1
    ds = client.get("/api/attendance/devices?trang_thai=cho_duyet", headers=_h(admin)).json()
    dong = next(x for x in ds["items"] if x["employee_id"] == emp_b)
    assert dong["trung_voi"] == "Trần Thị Chủ" and dong["may_dang_dung_cu"] is None
    # Luật N (app chấm công 05/12/2026): dòng đang dùng cũng có `trung_voi`.
    dang = client.get("/api/attendance/devices?trang_thai=dang_dung", headers=_h(admin)).json()["items"][0]
    assert dang["trung_voi"] == "NV Muon May"


def test_van_tay_khac_thi_tu_nhan_va_may_tu_choi_hay_thu_hoi_cua_nguoi_khac_khong_tinh(client):
    admin = _setup_cham(client)
    emp_a, _ = _nv(client, admin, "nv-vt-a", "NV A")
    _db_may(emp_a, "ma-a-th", trang_thai="thu_hoi", van_tay=VT_B)  # không tính: không sống
    _chu_hop_le(client, admin, "nv-vt-c", "NV C", van_tay=VT_A)
    emp_b, tok_b = _nv(client, admin, "nv-vt-b", "NV B")
    r = _cham(client, tok_b, van_tay=VT_B)
    assert r.json()["success"] is True and _dem_may(emp_b, "dang_dung") == 1


def test_may_dang_dung_cu_chua_co_van_tay_duoc_dien_khi_cham_thanh_cong(client):
    admin = _setup_cham(client)
    emp_id, tok, ck, dev_id = _chu_hop_le(client, admin, "nv-dien-vt", "NV Dien Van Tay")
    r = _cham(client, tok, cookie=ck, van_tay=VT_A)
    assert r.json()["success"] is True
    db = SessionLocal()
    try:
        dev = db.get(AttendanceDevice, dev_id)
        assert dev.van_tay == VT_A and dev.last_used_at is not None
    finally:
        db.close()
    # Gia hạn cookie 400 ngày với cùng mã.
    assert r.cookies.get(CK) == ck and f"max-age={400 * 24 * 3600}" in r.headers["set-cookie"].lower()


# --- /me/status: năm trạng thái ------------------------------------------------------------------


def test_me_status_nam_trang_thai(client):
    admin = _setup_cham(client)

    def st(tok, cookie=None):
        return _goi(client, "GET", "/api/attendance/me/status", tok, cookie=cookie).json()

    # chua_co_may: không cookie; hoặc cookie là máy tu_choi/huy của chính mình.
    emp0, tok0 = _nv(client, admin, "nv-s0", "NV S0")
    s0 = st(tok0)
    assert s0["may_cham"]["trang_thai_may_nay"] == "chua_co_may" and s0["can_check"] is True
    assert s0["check_block_reason"] is None and "bat_buoc" not in s0["may_cham"]
    _db_may(emp0, "ma-s0-tc", trang_thai="tu_choi")
    _db_may(emp0, "ma-s0-huy", trang_thai="huy")
    assert st(tok0, "ma-s0-tc")["may_cham"]["trang_thai_may_nay"] == "chua_co_may"
    assert st(tok0, "ma-s0-huy")["may_cham"]["trang_thai_may_nay"] == "chua_co_may"
    assert st(tok0, "ma-s0-tc")["may_cham"]["may_nay"]["trang_thai"] == "tu_choi"
    # dang_dung.
    emp1, tok1, ck1, id1 = _chu_hop_le(client, admin, "nv-s1", "NV S1")
    s1 = st(tok1, ck1)
    assert s1["may_cham"]["trang_thai_may_nay"] == "dang_dung" and s1["can_check"] is True
    assert s1["may_cham"]["may_dang_dung"]["id"] == id1 and s1["may_cham"]["may_nay"]["tu_nhan"] is False
    # can_duyet: có máy đang dùng, đứng ở trình duyệt khác. Máy đã thu hồi thì như chưa có máy.
    s2 = st(tok1)
    assert s2["may_cham"]["trang_thai_may_nay"] == "can_duyet" and s2["can_check"] is True
    assert s2["check_block_reason"] is None and s2["may_cham"]["may_dang_dung"]["id"] == id1
    emp3, tok3 = _nv(client, admin, "nv-s3", "NV S3")
    _db_may(emp3, "ma-s3-th", trang_thai="thu_hoi")
    s3 = st(tok3, "ma-s3-th")
    assert s3["may_cham"]["trang_thai_may_nay"] == "chua_co_may" and s3["may_cham"]["may_dang_dung"] is None
    # cho_duyet: khoá, có lý do.
    _, tok4, ck4, _ = _cho_duyet(client, admin, "nv-s4", "NV S4")
    s4 = st(tok4, ck4)
    assert s4["may_cham"]["trang_thai_may_nay"] == "cho_duyet" and s4["can_check"] is False
    assert "chờ duyệt" in s4["check_block_reason"]
    # cua_nguoi_khac: khoá, có lý do; máy chờ của người khác cũng vậy.
    s5 = st(tok0, ck1)
    assert s5["may_cham"]["trang_thai_may_nay"] == "cua_nguoi_khac" and s5["can_check"] is False
    assert "người khác" in s5["check_block_reason"] and s5["may_cham"]["may_nay"] is None
    assert st(tok0, ck4)["may_cham"]["trang_thai_may_nay"] == "cua_nguoi_khac"
    # Preview không áp luật máy (chỉ vẽ vòng địa lý).
    assert _goi(client, "POST", "/api/attendance/me/preview", tok0, cookie=ck1, json=TAI_XUONG).status_code == 200


# --- đã gỡ ------------------------------------------------------------------------------------


def test_endpoint_dang_ky_va_cong_tac_da_go(client):
    admin = _setup_cham(client)
    _, tok = _nv(client, admin, "nv-go", "NV Go")
    assert _goi(client, "POST", "/api/attendance/me/device/register", tok).status_code in (404, 405)
    for token in (admin, tok):
        assert client.get("/api/attendance/device-settings", headers=_h(token)).status_code in (404, 405)
        assert client.put("/api/attendance/device-settings", json={"bat_buoc": True},
                          headers=_h(token)).status_code in (404, 405)


# --- duyệt / từ chối / thu hồi / huỷ ---------------------------------------------------------


def test_huy_yeu_cau_cua_chinh_minh(client):
    admin = _setup_cham(client)
    emp_id, tok, _, did = _cho_duyet(client, admin, "nv-huy", "NV Huy")
    c = _goi(client, "POST", "/api/attendance/me/device/cancel", tok)
    assert c.status_code == 200 and c.json()["trang_thai"] == "huy" and c.json()["id"] == did
    assert _goi(client, "POST", "/api/attendance/me/device/cancel", tok).status_code == 400


def test_duyet_may_moi_thu_hoi_may_cu(client):
    admin = _setup_cham(client)
    _, tok, ck_cu, id_cu = _chu_hop_le(client, admin, "nv-doi", "NV Doi")
    assert _cham(client, tok, ua=UA_IPHONE).json()["may_cho_duyet"] is True
    ds = client.get("/api/attendance/devices?trang_thai=cho_duyet", headers=_h(admin)).json()
    id_moi = ds["items"][0]["id"]
    assert ds["items"][0]["may_dang_dung_cu"] == "Chrome trên Android"
    assert ds["dem_theo_tab"] == {"cho_duyet": 1, "dang_dung": 1, "all": 2}
    ap = _duyet(client, admin, id_moi)
    assert ap["trang_thai"] == "dang_dung" and ap["decided_by_name"] and ap["tu_nhan"] is False
    db = SessionLocal()
    try:
        cu = db.get(AttendanceDevice, id_cu)
        assert cu.trang_thai == "thu_hoi" and cu.revoked_at is not None
    finally:
        db.close()
    # Duyệt lại bản ghi đã xử lý ⇒ 400.
    assert client.post(f"/api/attendance/devices/{id_moi}/approve", headers=_h(admin)).status_code == 400


def test_reject_bat_buoc_ly_do_va_revoke(client):
    admin = _setup_cham(client)
    emp_id, tok, ck, did = _cho_duyet(client, admin, "nv-tc", "NV Tu Choi")
    assert client.post(f"/api/attendance/devices/{did}/reject", json={}, headers=_h(admin)).status_code == 422
    assert client.post(f"/api/attendance/devices/{did}/reject", json={"note": "   "},
                       headers=_h(admin)).status_code == 400
    rj = client.post(f"/api/attendance/devices/{did}/reject", json={"note": "Máy lạ"}, headers=_h(admin))
    assert rj.status_code == 200 and rj.json()["trang_thai"] == "tu_choi"
    assert rj.json()["decision_note"] == "Máy lạ"
    # Chỉ thu hồi được máy đang dùng.
    assert client.post(f"/api/attendance/devices/{did}/revoke", json={}, headers=_h(admin)).status_code == 400
    _, tok2, _, id2 = _chu_hop_le(client, admin, "nv-th", "NV Thu Hoi")
    rv = client.post(f"/api/attendance/devices/{id2}/revoke", json={"note": "Mất máy"}, headers=_h(admin))
    assert rv.status_code == 200 and rv.json()["trang_thai"] == "thu_hoi"
    # Bị từ chối thì chưa từng có máy: chấm lại từ chính trình duyệt đó ⇒ tự nhận với mã mới.
    r2 = _cham(client, tok, cookie=ck)
    assert r2.json()["success"] is True and r2.cookies.get(CK) not in (None, ck)
    assert _dem_may(emp_id, "dang_dung") == 1


def _vai_duyet(ten_vai: str, pham_vi: str, dept_name: str, *, update=False, manage_locations=False,
               duyet_may=True, chinh_cong=False):
    db = SessionLocal()
    try:
        depts, roles, users = DepartmentRepository(db), RoleRepository(db), UserRepository(db)
        dept = depts.get_by_name(dept_name)
        role = roles.get_by_name_and_department(ten_vai, dept.id) or roles.create(
            name=ten_vai, department_id=dept.id)
        roles.set_permission(role_id=role.id, module_key="cham_cong", scope=pham_vi, can_read=True,
                             can_create=True, can_approve=chinh_cong, can_update=update,
                             can_approve_devices=duyet_may, can_manage_locations=manage_locations)
        u = users.create(username=f"probe-{ten_vai.lower().replace(' ', '-')}", name=ten_vai,
                         password_hash=hash_password("x"))
        users.set_assignment(u, department_id=dept.id, role_id=role.id, is_active=True)
        db.commit()
        dung_luong_nhan_su()  # vai tạo sau lúc khởi động: ghi lại luồng cho có vai này
        return create_access_token(str(u.id))
    finally:
        db.close()


def test_ngoai_pham_vi_phong_khong_duyet_duoc(client):
    admin = _setup_cham(client)
    _, tok, _, did = _cho_duyet(client, admin, "nv-pv", "NV Phong Khac", dept="Kinh doanh")
    qua_ly = _vai_duyet("Probe Duyet Dept", "department", "Sản xuất")
    assert client.get("/api/attendance/devices?trang_thai=all", headers=_h(qua_ly)).json()["total"] == 0
    for viec, body in (("approve", None), ("reject", {"note": "x"}), ("revoke", {})):
        rr = client.post(f"/api/attendance/devices/{did}/{viec}", json=body, headers=_h(qua_ly))
        assert rr.status_code == 404, (viec, rr.text)
    assert client.get("/api/attendance/notify-summary", headers=_h(qua_ly)).json()["may_cham_cho_duyet"] == 0
    assert client.get("/api/attendance/notify-summary", headers=_h(admin)).json()["may_cham_cho_duyet"] == 1
    # Người không có ô duyệt: không xem danh sách, đếm = 0.
    assert client.get("/api/attendance/devices", headers=_h(tok)).status_code == 403
    assert client.get("/api/attendance/notify-summary", headers=_h(tok)).json()["may_cham_cho_duyet"] == 0


def test_ho_chi_co_o_chinh_cong_khong_duyet_duoc_may_403(client):
    admin = _setup_cham(client)
    _, tok, _, did = _cho_duyet(client, admin, "nv-o1", "NV O Mot")
    chi_chinh_cong = _vai_duyet("Probe Chi Chinh Cong", "all", "Hành chính nhân sự",
                                duyet_may=False, chinh_cong=True)
    assert client.get("/api/attendance/devices", headers=_h(chi_chinh_cong)).status_code == 403
    for viec, body in (("approve", None), ("reject", {"note": "x"}), ("revoke", {})):
        rr = client.post(f"/api/attendance/devices/{did}/{viec}", json=body, headers=_h(chi_chinh_cong))
        assert rr.status_code == 403, (viec, rr.text)
    assert client.get("/api/attendance/notify-summary",
                      headers=_h(chi_chinh_cong)).json()["may_cham_cho_duyet"] == 0
    # Máy vẫn chờ duyệt, chưa ai đổi được trạng thái.
    assert client.get("/api/attendance/devices", headers=_h(admin)).json()["dem_theo_tab"]["cho_duyet"] == 1


def test_ho_chi_co_o_duyet_may_duyet_duoc_may_nhung_khong_duyet_chinh_cong(client):
    admin = _setup_cham(client)
    chi_may = _vai_duyet("Probe Chi Duyet May", "all", "Hành chính nhân sự")  # có vai trước khi gửi
    _, tok, _, did = _cho_duyet(client, admin, "nv-o2", "NV O Hai")
    assert client.get("/api/attendance/devices", headers=_h(chi_may)).status_code == 200
    assert client.get("/api/attendance/notify-summary", headers=_h(chi_may)).json()["may_cham_cho_duyet"] == 1
    ok = client.post(f"/api/attendance/devices/{did}/approve", json=None, headers=_h(chi_may))
    assert ok.status_code == 200 and ok.json()["trang_thai"] == "dang_dung"
    # Ô Duyệt yêu cầu chỉnh công là ô khác: vẫn 403.
    assert client.get("/api/attendance/adjust-requests", headers=_h(chi_may)).status_code == 403


def test_migration_tach_o_duyet_may_rot_tu_can_approve():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE role_permissions (id INTEGER PRIMARY KEY, role_id INTEGER, "
                       "module_key VARCHAR(50), can_approve BOOLEAN NOT NULL DEFAULT 0)"))
        c.execute(text("INSERT INTO role_permissions (id, role_id, module_key, can_approve) VALUES "
                       "(1, 1, 'cham_cong', 1), (2, 2, 'cham_cong', 0), (3, 3, 'nghi_phep', 1)"))
    with Session(engine) as db:
        _migrate_tach_o_duyet_may_cham_cong(db)
        _migrate_tach_o_duyet_may_cham_cong(db)  # chạy lại không lỗi, không đổi thêm
        kq = dict(db.execute(text("SELECT id, can_approve_devices FROM role_permissions")).all())
    # Vai đang duyệt chỉnh công ở Chấm công được ô mới; vai không có hoặc module khác thì không.
    assert [bool(kq[1]), bool(kq[2]), bool(kq[3])] == [True, False, False]


# --- tên máy + migration -----------------------------------------------------------------------


@pytest.mark.parametrize("ua,ten", [
    (UA_ANDROID, "Chrome trên Android"),
    (UA_IPHONE, "Safari trên iPhone"),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36 Edg/120.0",
     "Edge trên Windows"),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/118.0 Safari/537.36 coc_coc_browser/118",
     "Cốc Cốc trên Windows"),
    ("Mozilla/5.0 (Linux; Android 12) AppleWebKit/537.36 Chrome/110.0 Mobile Safari/537.36 Zalo/12.3", "Zalo trên Android"),
    ("curl/8.0", "Trình duyệt không rõ"),
    (None, "Trình duyệt không rõ"),
])
def test_ten_may_tu_user_agent(ua, ten):
    assert ten_may_tu_ua(ua) == ten
    assert "·" not in ten_may_tu_ua(ua)


def test_migration_may_cham_cong_chay_hai_lan_khong_loi():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE employees (id INTEGER PRIMARY KEY)"))
        c.execute(text("CREATE TABLE attendance_logs (id INTEGER PRIMARY KEY, employee_id INTEGER)"))
        c.execute(text("INSERT INTO attendance_logs (id, employee_id) VALUES (1, 1)"))
    with Session(engine) as db:
        _migrate_may_cham_cong(db)
        _migrate_may_cham_cong(db)
        insp = inspect(db.get_bind())
        assert {"attendance_devices", "attendance_settings"} <= set(insp.get_table_names())
        assert "device_id" in {c["name"] for c in insp.get_columns("attendance_logs")}
        assert db.execute(text("SELECT device_id FROM attendance_logs WHERE id = 1")).scalar() is None
        assert db.execute(text("SELECT COUNT(*) FROM attendance_settings")).scalar() == 0


def test_migration_may_cham_cong_dot2_them_van_tay_go_bang_cai_dat_chay_hai_lan():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE employees (id INTEGER PRIMARY KEY)"))
        c.execute(text("CREATE TABLE attendance_logs (id INTEGER PRIMARY KEY, employee_id INTEGER)"))
    with Session(engine) as db:
        _migrate_may_cham_cong(db)  # dựng trạng thái đợt 1: có attendance_settings, chưa có van_tay
        db.execute(text("INSERT INTO attendance_settings (bat_buoc_may_cham) VALUES (1)"))
        db.execute(text("INSERT INTO employees (id) VALUES (1)"))
        db.execute(text("INSERT INTO attendance_devices (employee_id, token_hash, ten_may, trang_thai, "
                        "requested_at, created_at) VALUES (1, 'h', 'Chrome trên Android', 'dang_dung', "
                        "'2026-12-04 00:00:00', '2026-12-04 00:00:00')"))
        db.commit()
        assert "van_tay" not in {c["name"] for c in inspect(db.get_bind()).get_columns("attendance_devices")}
        _migrate_may_cham_cong_dot2(db)
        _migrate_may_cham_cong_dot2(db)  # chạy lại không lỗi
        insp = inspect(db.get_bind())
        assert "van_tay" in {c["name"] for c in insp.get_columns("attendance_devices")}
        assert "attendance_settings" not in insp.get_table_names()
        assert "ix_attendance_devices_van_tay" in {i["name"] for i in insp.get_indexes("attendance_devices")}
        # Dòng cũ còn nguyên, van_tay NULL.
        assert db.execute(text("SELECT van_tay FROM attendance_devices WHERE employee_id = 1")).scalar() is None
    # DB chưa có bảng máy (trạng thái lạ): chỉ DROP IF EXISTS, không lỗi.
    engine2 = create_engine("sqlite+pysqlite:///:memory:")
    with Session(engine2) as db:
        _migrate_may_cham_cong_dot2(db)
