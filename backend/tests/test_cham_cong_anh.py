"""Chấm công kèm ảnh khuôn mặt (spec 2026-12-08).

Luật số một: khuôn mặt KHÔNG BAO GIỜ chặn hay làm hỏng một lượt chấm. Ảnh hỏng, kho ảnh treo, hàng
đợi lỗi — lượt vẫn ghi.
"""
from __future__ import annotations

import base64
import io
import threading
import time

import pytest
from PIL import Image
from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal
from app.models.attendance import AttendanceLog
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.security import create_access_token, create_file_token, hash_password
from app.services import anh_cham_cong, hang_doi
from app.deps import FILE_COOKIE
from app.storage import LocalStorage
from tests.test_attendance_api import (
    _admin_token, _dept_id, _h, _link_employee, _make_location, _make_worker,
)

TAI_XUONG = {"latitude": 10.0, "longitude": 106.0}
SAN_XUAT, KINH_DOANH = "Sản xuất", "Kinh doanh"


def _jpeg() -> bytes:
    ra = io.BytesIO()
    Image.new("RGB", (320, 320), (120, 90, 60)).save(ra, "JPEG", quality=80)
    return ra.getvalue()


def _b64(du_lieu: bytes) -> str:
    return base64.b64encode(du_lieu).decode()


@pytest.fixture(autouse=True)
def _bat_khuon_mat(monkeypatch):
    monkeypatch.setattr(settings, "khuon_mat", True)
    hang_doi.xoa_het()
    yield
    hang_doi.xoa_het()


@pytest.fixture
def kho(monkeypatch, tmp_path):
    """Kho tệp riêng của test — không ghi vào `backend/static` thật."""
    store = LocalStorage(tmp_path)
    monkeypatch.setattr("app.services.anh_cham_cong.get_storage", lambda: store)
    monkeypatch.setattr("app.routers.files.get_storage", lambda: store)
    return store


def _tep(kho) -> list[str]:
    return [k for k, _ in kho.liet_ke()]


def _nv(client, admin, username: str, dept: str = SAN_XUAT):
    uid = _make_worker(username, _dept_id(dept))
    emp_id = _link_employee(client, admin, full_name=f"NV {username}", dept_id=_dept_id(dept), user_id=uid)
    return emp_id, uid, create_access_token(str(uid))


def _dung(client, username="nv-anh"):
    admin = _admin_token(client)
    _make_location(client, admin)
    emp_id, uid, tok = _nv(client, admin, username)
    client.cookies.clear()
    return admin, emp_id, uid, tok


def _cham(client, tok, **them):
    r = client.post("/api/attendance/check", json={**TAI_XUONG, **them}, headers=_h(tok))
    assert r.status_code == 200, r.text
    return r.json()


def _luot(emp_id: int) -> list[AttendanceLog]:
    db = SessionLocal()
    try:
        return db.query(AttendanceLog).filter(AttendanceLog.employee_id == emp_id).all()
    finally:
        db.close()


def _viec_trong_hang() -> list[dict]:
    db = SessionLocal()
    try:
        ra = []
        while (viec := hang_doi.lay(db, hang_doi.HANG_KHUON_MAT)) is not None:
            ra.append(viec.noi_dung)
        return ra
    finally:
        db.close()


# --- lượt chấm ------------------------------------------------------------------------------


def test_cham_co_anh(client, kho):
    _, emp_id, _, tok = _dung(client)
    anh = _jpeg()
    r = _cham(client, tok, anh=_b64(anh))
    assert r["success"]
    [log] = _luot(emp_id)
    assert log.anh_url.startswith(f"/api/files/cham-cong-anh/{emp_id}/") and log.anh_url.endswith(".jpg")
    assert log.mat_ket_qua == "cho"
    [khoa] = _tep(kho)
    assert (kho.root / khoa).read_bytes() == anh
    assert _viec_trong_hang() == [{"log_id": log.id}]
    # Người chấm không nhận kết quả so mặt.
    assert r["log"]["anh_url"] == log.anh_url and r["log"]["mat_ket_qua"] is None


def test_cham_khong_anh(client, kho):
    _, emp_id, _, tok = _dung(client)
    assert _cham(client, tok)["success"]
    [log] = _luot(emp_id)
    assert log.mat_ket_qua == "khong_anh" and log.anh_url is None
    assert _viec_trong_hang() == [] and _tep(kho) == []


def test_ngoai_vung_khong_luu_anh(client, kho):
    _, emp_id, _, tok = _dung(client)
    r = _cham(client, tok, anh=_b64(_jpeg()), latitude=11.0, longitude=107.0)
    assert r["success"] is False
    assert _luot(emp_id) == [] and _tep(kho) == [] and _viec_trong_hang() == []


def test_bam_lai_90s_khong_luu_them(client, kho):
    _, emp_id, _, tok = _dung(client)
    mot = _cham(client, tok, anh=_b64(_jpeg()))
    hai = _cham(client, tok, anh=_b64(_jpeg()))
    assert hai["log"]["id"] == mot["log"]["id"]
    assert len(_luot(emp_id)) == 1 and len(_tep(kho)) == 1 and len(_viec_trong_hang()) == 1


def test_kho_anh_treo_van_cham(client, kho, monkeypatch):
    _, emp_id, _, tok = _dung(client)
    tha = threading.Event()
    monkeypatch.setattr(kho, "save", lambda *a, **k: tha.wait(10))
    try:
        bat_dau = time.monotonic()
        r = _cham(client, tok, anh=_b64(_jpeg()))
        mat = time.monotonic() - bat_dau
    finally:
        tha.set()
    assert r["success"] and mat < 4, mat
    [log] = _luot(emp_id)
    assert log.mat_ket_qua == "khong_anh" and log.anh_url is None
    assert _viec_trong_hang() == []


def test_kho_anh_loi_van_cham(client, kho, monkeypatch):
    _, emp_id, _, tok = _dung(client)

    def hong(*a, **k):
        raise OSError("đĩa đầy")

    monkeypatch.setattr(kho, "save", hong)
    assert _cham(client, tok, anh=_b64(_jpeg()))["success"]
    [log] = _luot(emp_id)
    assert log.mat_ket_qua == "khong_anh" and log.anh_url is None


def test_hang_doi_loi_van_cham(client, kho, monkeypatch):
    """Lỗi THẬT ở tầng SQL trong lúc gửi (vd chưa cài PGMQ): savepoint giữ lượt chấm."""
    _, emp_id, _, tok = _dung(client)
    trong_savepoint = []

    def gui_hong(db, hang, noi_dung):
        # Trên Postgres một câu SQL lỗi làm hỏng cả giao dịch nếu không bọc savepoint; SQLite thì
        # không, nên phải hỏi thẳng.
        trong_savepoint.append(db.in_nested_transaction())
        db.execute(text("SELECT pgmq_chua_cai()"))

    monkeypatch.setattr(hang_doi, "gui", gui_hong)
    assert _cham(client, tok, anh=_b64(_jpeg()))["success"]
    assert trong_savepoint == [True]
    [log] = _luot(emp_id)
    assert log.anh_url and log.mat_ket_qua == "cho"


def test_luot_va_viec_chung_mot_commit(client, kho, monkeypatch):
    """Commit hỏng sau khi đã gửi việc: không còn lượt, cũng không còn việc mồ côi."""
    _, emp_id, _, tok = _dung(client)
    that = hang_doi.gui

    def gui_roi_hong_commit(db, hang, noi_dung):
        that(db, hang, noi_dung)

        def hong():
            raise RuntimeError("commit hỏng")

        monkeypatch.setattr(db, "commit", hong)

    monkeypatch.setattr(hang_doi, "gui", gui_roi_hong_commit)
    with pytest.raises(RuntimeError, match="commit hỏng"):
        client.post("/api/attendance/check", json={**TAI_XUONG, "anh": _b64(_jpeg())}, headers=_h(tok))
    assert _luot(emp_id) == [] and _viec_trong_hang() == []


def test_co_tat_bo_qua_anh(client, kho, monkeypatch):
    monkeypatch.setattr(settings, "khuon_mat", False)
    monkeypatch.setattr(settings, "phan_he_bat", "")
    _, emp_id, _, tok = _dung(client)
    r = _cham(client, tok, anh=_b64(_jpeg()))
    assert r["success"] and r["log"]["anh_url"] is None
    [log] = _luot(emp_id)
    assert log.mat_ket_qua is None and log.anh_url is None
    assert _tep(kho) == [] and _viec_trong_hang() == []


PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 100).decode()


@pytest.mark.parametrize("rac", [
    "khong-phai-base64!!!",
    "data:image/jpeg;base64,/9j/4AAQ",
    "tiếng Việt có dấu",
    PNG,
    base64.b64encode(b"\xff\xd8\xff" + b"0" * anh_cham_cong.KICH_THUOC_TOI_DA).decode(),
    "",
    12345,
    {"a": 1},
], ids=["bay", "tien-to-data", "co-dau", "png", "qua-to", "rong", "so", "doi-tuong"])
def test_anh_rac_khong_422(client, kho, rac):
    _, emp_id, _, tok = _dung(client)
    assert _cham(client, tok, anh=rac)["success"]
    [log] = _luot(emp_id)
    assert log.mat_ket_qua == "khong_anh" and log.anh_url is None
    assert _tep(kho) == []


def test_giai_ma_dung_nguong():
    vua = b"\xff\xd8\xff" + b"0" * (anh_cham_cong.KICH_THUOC_TOI_DA - 3)
    assert anh_cham_cong.giai_ma(_b64(vua)) == vua
    assert anh_cham_cong.giai_ma(_b64(vua + b"0")) is None


# --- quyền xem ảnh --------------------------------------------------------------------------


def _nguoi_xem(ten: str, pham_vi: str, dept_name: str, **o) -> int:
    db = SessionLocal()
    try:
        dept = DepartmentRepository(db).get_by_name(dept_name)
        roles, users = RoleRepository(db), UserRepository(db)
        role = roles.create(name=ten, department_id=dept.id)
        roles.set_permission(role_id=role.id, module_key="cham_cong", scope=pham_vi, can_read=True, **o)
        u = users.create(username=ten, name=ten, password_hash=hash_password("x"))
        users.set_assignment(u, department_id=dept.id, role_id=role.id, is_active=True)
        db.commit()
        return u.id
    finally:
        db.close()


def _mo(client, uid: int, url: str, **kw):
    client.cookies.clear()
    client.cookies.set(FILE_COOKIE, create_file_token(str(uid)))
    return client.get(url, **kw)


@pytest.mark.parametrize("thu_muc", ["cham-cong-anh", "cham-cong-mau"])
def test_quyen_xem_anh(client, kho, thu_muc):
    admin, emp_id, chu, tok = _dung(client)
    if thu_muc == "cham-cong-anh":
        url = _cham(client, tok, anh=_b64(_jpeg()))["log"]["anh_url"]
    else:
        kho.save(f"cham-cong-mau/{emp_id}/mau.jpg", _jpeg())
        url = f"/api/files/cham-cong-mau/{emp_id}/mau.jpg"
    _, dong_nghiep, _ = _nv(client, admin, "dong-nghiep")
    cung_phong = _nguoi_xem("xem-cung-phong", "department", SAN_XUAT, can_view_face=True)
    phong_khac = _nguoi_xem("xem-phong-khac", "department", KINH_DOANH, can_view_face=True)
    toan_cty = _nguoi_xem("xem-tat-ca", "all", KINH_DOANH, can_view_face=True)
    chi_nhat_ky = _nguoi_xem("chi-nhat-ky", "all", KINH_DOANH, can_view_log=True)

    for bien_the in (url, url + "?w=160"):
        for uid, ma in ((chu, 200), (cung_phong, 200), (toan_cty, 200),
                        (dong_nghiep, 403), (phong_khac, 403), (chi_nhat_ky, 403)):
            r = _mo(client, uid, bien_the)
            assert r.status_code == ma, (bien_the, uid, r.status_code, r.text)
        etag = _mo(client, chu, bien_the).headers["etag"]
        # Người không có quyền gửi đúng ETag vẫn 403 (kiểm trước nhánh 304).
        co_etag = {"If-None-Match": etag}
        assert _mo(client, chu, bien_the, headers=co_etag).status_code == 304
        for uid in (dong_nghiep, phong_khac, chi_nhat_ky):
            assert _mo(client, uid, bien_the, headers=co_etag).status_code == 403


def test_duong_dan_la_khong_mo_duoc(client, kho):
    _, emp_id, chu, _ = _dung(client)
    kho.save("cham-cong-anh/khong-phai-so/a.jpg", _jpeg())
    kho.save("cham-cong-anh/a.jpg", _jpeg())
    toan_cty = _nguoi_xem("xem-tat-ca", "all", KINH_DOANH, can_view_face=True)
    for duong in ("cham-cong-anh/khong-phai-so/a.jpg", "cham-cong-anh/a.jpg"):
        for uid in (chu, toan_cty):
            assert _mo(client, uid, f"/api/files/{duong}").status_code == 403


def test_co_tat_anh_tra_404(client, kho, monkeypatch):
    _, emp_id, chu, tok = _dung(client)
    url = _cham(client, tok, anh=_b64(_jpeg()))["log"]["anh_url"]
    assert _mo(client, chu, url).status_code == 200
    monkeypatch.setattr(settings, "khuon_mat", False)
    monkeypatch.setattr(settings, "phan_he_bat", "")
    assert _mo(client, chu, url).status_code == 404
    assert _mo(client, chu, url + "?w=160").status_code == 404


# --- API nhật ký ----------------------------------------------------------------------------


def _gan_ket_qua(log_id: int, giong: int) -> None:
    db = SessionLocal()
    try:
        log = db.get(AttendanceLog, log_id)
        log.mat_ket_qua, log.mat_giong_employee_id = "khong_dung", giong
        db.commit()
    finally:
        db.close()


def test_nhat_ky_chi_tra_ket_qua_mat_cho_nguoi_co_quyen(client, kho, monkeypatch):
    admin, emp_id, chu, tok = _dung(client)
    giong, _, _ = _nv(client, admin, "binh")
    client.cookies.clear()
    log_id = _cham(client, tok, anh=_b64(_jpeg()))["log"]["id"]
    _gan_ket_qua(log_id, giong)
    co = _nguoi_xem("xem-mat", "all", KINH_DOANH, can_view_log=True, can_view_face=True)
    khong = _nguoi_xem("khong-xem-mat", "all", KINH_DOANH, can_view_log=True)

    def dong(uid):
        r = client.get("/api/attendance/logs", headers=_h(create_access_token(str(uid))))
        assert r.status_code == 200, r.text
        return next(x for x in r.json()["items"] if x["id"] == log_id)

    d = dong(co)
    assert d["anh_url"] and d["mat_ket_qua"] == "khong_dung" and d["mat_giong_ten"] == "NV binh"
    d = dong(khong)
    assert d["anh_url"] is None and d["mat_ket_qua"] is None and d["mat_giong_ten"] is None

    # Lịch sử của chính mình: thấy ảnh mình, không thấy kết quả so mặt.
    [cua_toi] = client.get("/api/attendance/me/logs", headers=_h(tok)).json()["items"]
    assert cua_toi["anh_url"] and cua_toi["mat_ket_qua"] is None and cua_toi["mat_giong_ten"] is None
    cuoi = client.get("/api/attendance/me/status", headers=_h(tok)).json()["last_check"]
    assert cuoi["mat_ket_qua"] is None and cuoi["mat_giong_ten"] is None

    monkeypatch.setattr(settings, "khuon_mat", False)
    monkeypatch.setattr(settings, "phan_he_bat", "")
    d = dong(co)
    assert d["anh_url"] is None and d["mat_ket_qua"] is None and d["mat_giong_ten"] is None


def test_bo_don_tep_nhan_ra_anh_con_dung(client, kho):
    from app.services.don_tep_mo_coi import tap_tham_chieu

    _, emp_id, _, tok = _dung(client)
    url = _cham(client, tok, anh=_b64(_jpeg()))["log"]["anh_url"]
    db = SessionLocal()
    try:
        assert url.removeprefix("/api/files/") in tap_tham_chieu(db)
    finally:
        db.close()
