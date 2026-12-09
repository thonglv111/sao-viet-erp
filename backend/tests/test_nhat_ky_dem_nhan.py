"""Số lượt theo từng nhãn trả cùng danh sách nhật ký (`facets`, 08/12/2026) — hàng lối tắt trên bảng."""
from __future__ import annotations

from sqlalchemy import event

from app.config import settings
from app.db import SessionLocal, engine
from app.repositories.attendance_repo import AttendanceRepository
from app.repositories.loc_don_nhan_su import LocDon
from app.security import create_access_token
from tests.test_attendance_api import _h
from tests.test_bo_luot_cham import (  # noqa: F401
    KINH_DOANH, THANG, _bat_khuon_mat, _danh_dau_bo, _dung, _nguoi_xem, _them,
)


def _lay(client, tok, **loc) -> dict:
    r = client.get("/api/attendance/logs", params=loc, headers=_h(tok))
    assert r.status_code == 200, r.text
    return r.json()


def _du_lieu(client):
    d = _dung(client)
    _them(d.eid, 12, "08:00", "in", mat_ket_qua="khong_dung")
    _them(d.eid, 12, "17:00", "out", mat_ket_qua="khong_ro")
    _them(d.eid, 13, "08:00", "in", mat_ket_qua="khong_anh")
    dung = _them(d.eid, 13, "17:00", "out", mat_ket_qua="dung")
    sai_2 = _them(d.eid, 14, "08:00", "in", mat_ket_qua="khong_dung")
    _danh_dau_bo(dung)
    _danh_dau_bo(sai_2)                 # vừa không đúng mặt vừa đã thu hồi: đếm ở cả hai ô
    return d


def test_dem_theo_nhan_theo_ky_va_bo_loc_khong_theo_nhan_dang_chon(client):
    d = _du_lieu(client)
    du = {"tat_ca": 5, "khong_dung": 2, "nghi_gia": 0, "khong_ro": 1, "khong_anh": 1, "da_bo": 2}
    assert _lay(client, d.bo)["facets"] == du
    # Đang chọn một nhãn (hoặc đang ở trang khác) thì số của các ô kia giữ nguyên.
    loc = _lay(client, d.bo, nhan="khong_ro", size=1)
    assert loc["facets"] == du and loc["total"] == 1
    # Kỳ và bộ lọc khác thì số đổi theo.
    ngay = f"2026-{THANG:02d}-12"
    assert _lay(client, d.bo, tu_ngay=ngay, den_ngay=ngay)["facets"] == {
        "tat_ca": 2, "khong_dung": 1, "nghi_gia": 0, "khong_ro": 1, "khong_anh": 0, "da_bo": 0}
    assert set(_lay(client, d.bo, q="không có ai")["facets"].values()) == {0}


def test_khong_quyen_hoac_co_tat_thi_khong_dem(client, monkeypatch):
    d = _du_lieu(client)
    chi_nhat_ky = create_access_token(str(_nguoi_xem(
        "chi-nhat-ky", "all", KINH_DOANH, can_view_log=True)))
    assert _lay(client, chi_nhat_ky)["facets"] is None
    monkeypatch.setattr(settings, "khuon_mat", False)
    monkeypatch.setattr(settings, "phan_he_bat", "")
    assert _lay(client, d.bo)["facets"] is None


def test_dem_nhan_bang_mot_truy_van(client):
    _du_lieu(client)
    cau: list[str] = []
    ghi = lambda *a: cau.append(a[2])  # noqa: E731
    db = SessionLocal()
    try:
        event.listen(engine, "before_cursor_execute", ghi)
        AttendanceRepository(db).dem_nhan_logs(employee_ids=None, loc=LocDon(), q=None)
    finally:
        event.remove(engine, "before_cursor_execute", ghi)
        db.close()
    assert len(cau) == 1
