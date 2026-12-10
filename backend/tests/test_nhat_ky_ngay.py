"""Nhật ký chấm công theo ngày: cột `ngay_cong`, migration 0507 và `GET /nhat-ky-ngay`."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal, engine
from app.db_migrations import MIGRATIONS, _migrate_ngay_cong_luot_cham
from app.models.attendance import AttendanceLog
from app.security import create_access_token
from tests.test_attendance_api import _dept_id, _h, _link_employee, _make_worker
from tests.test_bo_luot_cham import (  # noqa: F401
    KINH_DOANH, SAN_XUAT, THANG, VN, _bat_khuon_mat, _ca, _cham, _cham_bu, _dung, _log, _ngay,
    _nguoi_xem, _them, _thu_duoc, tin,
)


def _lay(client, tok, **loc) -> dict:
    r = client.get("/api/attendance/nhat-ky-ngay", params=loc, headers=_h(tok))
    assert r.status_code == 200, r.text
    return r.json()


def _cot(log_id: int) -> date:
    return _log(log_id).ngay_cong


def test_mac_dinh_la_ngay_viet_nam(client):
    d = _dung(client)
    # 00:30 giờ VN ngày 13 là 17:30 UTC ngày 12.
    assert _cot(_them(d.eid, 13, "00:30", "in")) == date(2026, THANG, 13)


def test_mot_nguoi_mot_ngay_mot_dong(client):
    d = _dung(client)
    ra = _them(d.eid, 12, "17:00", "out", anh_url="/api/files/cham-cong-anh/1/b.jpg",
               mat_ket_qua="khong_ro")
    vao = _them(d.eid, 12, "08:00", "in", anh_url="/api/files/cham-cong-anh/1/a.jpg",
                mat_ket_qua="khong_dung")
    kq = _lay(client, d.bo)
    assert (kq["total"], kq["page"], kq["size"]) == (1, 1, 50)
    [dong] = kq["items"]
    assert dong["employee_id"] == d.eid and dong["employee_name"] == "NV tho-bo"
    assert dong["employee_code"] and dong["ngay"] == _ngay(12) and dong["thu_hoi"] is None
    assert [x["id"] for x in dong["luot"]] == [vao, ra]
    assert dong["luot"][0]["ngay_cong"] == _ngay(12) and dong["luot"][0]["is_manual"] is False
    assert dong["luot"][0]["anh_url"] and dong["luot"][0]["mat_ket_qua"] == "khong_dung"


def test_cham_bu_va_xoa_tinh_lai_ngay_cong_ca_dem(client):
    d = _dung(client, ("22:00", "06:00"), qua_dem=True)
    _cham_bu(client, d, 12, "in", "22:00")
    _cham_bu(client, d, 12, "out", "06:00", hom_sau=True)
    [dong] = _lay(client, d.bo)["items"]
    assert dong["ngay"] == _ngay(12) and [x["ngay_cong"] for x in dong["luot"]] == [_ngay(12)] * 2
    assert all(x["is_manual"] for x in dong["luot"])
    # Lọc theo kỳ mốc "chấm" so với NGÀY CÔNG, không phải giờ bấm.
    assert _lay(client, d.bo, tu_ngay=_ngay(13), den_ngay=_ngay(13))["total"] == 0
    assert _lay(client, d.bo, tu_ngay=_ngay(12), den_ngay=_ngay(12))["total"] == 1


def test_tang_ca_qua_nua_dem_ve_ngay_vao_ca_va_xoa_luot_vao_thi_tinh_lai(client):
    d = _dung(client)
    chi_tiet = _cham_bu(client, d, 12, "in", "08:00")
    vao = chi_tiet["punches"][0]["id"]
    ra = _them(d.eid, 13, "00:30", "out")
    assert _cot(ra) == date(2026, THANG, 13)
    # Một lượt ghi mới quanh đó làm lượt RA được tính lại về ngày vào ca.
    _cham_bu(client, d, 12, "in", "07:55")           # đè lượt VÀO
    assert _cot(ra) == date(2026, THANG, 12)
    r = client.delete(f"/api/attendance/logs/{vao}", params={"employee_id": d.eid, "date": _ngay(12)},
                      headers=_h(d.admin))
    assert r.status_code == 200, r.text
    assert _cot(ra) == date(2026, THANG, 13)


def test_cham_ra_lay_ngay_cong_cua_luot_vao_va_khong_ghi_de_gi(client):
    d = _dung(client, ("00:00", "23:59"))
    vao = _cham(client, d.tok)["log"]
    hom_nay = datetime.now(VN).date()
    assert vao["ngay_cong"] == hom_nay.isoformat()
    db = SessionLocal()
    try:                                              # giả như VÀO thuộc ca hôm trước
        db.get(AttendanceLog, vao["id"]).ngay_cong = hom_nay - timedelta(days=1)
        db.commit()
    finally:
        db.close()
    cau: list[str] = []
    ghi = lambda *a: cau.append(a[2])  # noqa: E731
    event.listen(engine, "before_cursor_execute", ghi)
    try:
        ra = _cham(client, d.tok, luot="out")["log"]
    finally:
        event.remove(engine, "before_cursor_execute", ghi)
    assert ra["ngay_cong"] == (hom_nay - timedelta(days=1)).isoformat()
    assert not [c for c in cau if c.lstrip().upper().startswith("UPDATE ATTENDANCE_LOGS")]


def test_sap_xep_phan_trang_va_loc_tra_du_luot_cua_ngay(client):
    d = _dung(client)
    khac = _link_employee(client, d.admin, full_name="Bình", dept_id=_dept_id(SAN_XUAT),
                          user_id=_make_worker("binh-nk", _dept_id(SAN_XUAT)))
    a12 = [_them(d.eid, 12, "08:00", "in", mat_ket_qua="khong_dung"),
           _them(d.eid, 12, "17:00", "out", mat_ket_qua="dung")]
    _them(khac, 12, "18:00", "in", mat_ket_qua="khong_ro")
    _them(d.eid, 13, "07:00", "in", mat_ket_qua="khong_anh")
    thu_tu = [(x["employee_id"], x["ngay"]) for x in _lay(client, d.bo)["items"]]
    assert thu_tu == [(d.eid, _ngay(13)), (khac, _ngay(12)), (d.eid, _ngay(12))]
    trang = _lay(client, d.bo, size=2, page=2)
    assert trang["total"] == 3 and [x["ngay"] for x in trang["items"]] == [_ngay(12)]
    loc = _lay(client, d.bo, nhan="khong_dung")
    assert loc["total"] == 1 and [x["id"] for x in loc["items"][0]["luot"]] == a12
    assert _lay(client, d.bo, employee_id=khac)["total"] == 1
    assert _lay(client, d.bo, q="bình")["total"] == 1
    assert _lay(client, d.bo, q="không có ai")["items"] == []


def test_dem_theo_dong_va_thu_hoi_hien_tren_dong(client):
    d = _dung(client)
    _them(d.eid, 12, "08:00", "in", mat_ket_qua="khong_dung")
    _them(d.eid, 12, "17:00", "out", mat_ket_qua="khong_dung")
    _them(d.eid, 13, "08:00", "in", mat_ket_qua="khong_ro")
    _them(d.eid, 13, "17:00", "out", mat_ket_qua="khong_anh")
    _them(d.eid, 14, "08:00", "in")
    _thu_duoc(client, d, 14, "Ảnh không phải nhân viên")
    du = {"tat_ca": 3, "khong_dung": 1, "nghi_gia": 0, "khong_ro": 1, "khong_anh": 1, "da_bo": 1}
    kq = _lay(client, d.bo)
    assert kq["facets"] == du
    assert _lay(client, d.bo, nhan="khong_ro")["facets"] == du
    [bo] = _lay(client, d.bo, nhan="da_bo")["items"]
    assert bo["ngay"] == _ngay(14)
    assert bo["thu_hoi"]["ly_do"] == "Ảnh không phải nhân viên" and bo["thu_hoi"]["nguoi"] == "nguoi-bo"


def test_nghi_mat_gia_bao_them_khi_mat_cung_khong_giong(client):
    d = _dung(client)
    _them(d.eid, 12, "08:00", "in", mat_ket_qua="nghi_gia", mat_diem=0.1)
    _them(d.eid, 12, "12:00", "out", mat_ket_qua="nghi_gia", mat_diem=0.9)
    _them(d.eid, 12, "13:00", "in", mat_ket_qua="khong_dung", mat_diem=0.1)
    [dong] = _lay(client, d.bo)["items"]
    assert [x["mat_khong_giong"] for x in dong["luot"]] == [True, False, False]
    # Chính người chấm không được biết kết quả so mặt, kể cả cờ này.
    r = client.get("/api/attendance/me/logs", headers=_h(d.tok))
    assert r.status_code == 200, r.text
    cua_minh = r.json()["items"]
    assert len(cua_minh) == 3 and not any(x["mat_khong_giong"] for x in cua_minh)


def test_gac_quyen_anh_nhan_va_pham_vi(client, monkeypatch):
    d = _dung(client)
    _them(d.eid, 12, "08:00", "in", anh_url="/api/files/cham-cong-anh/1/a.jpg",
          mat_ket_qua="khong_dung", mat_giong_employee_id=d.eid)
    [co] = _lay(client, d.bo)["items"]
    assert co["luot"][0]["mat_giong_ten"] == "NV tho-bo"
    chi_nhat_ky = create_access_token(str(_nguoi_xem(
        "chi-nhat-ky", "all", KINH_DOANH, can_view_log=True)))

    def sach(kq: dict) -> None:
        assert kq["facets"] is None and kq["total"] == 1
        x = kq["items"][0]["luot"][0]
        assert (x["anh_url"], x["mat_ket_qua"], x["mat_giong_ten"]) == (None, None, None)

    sach(_lay(client, chi_nhat_ky, nhan="khong_ro"))   # lọc bị bỏ qua
    khong = create_access_token(str(_nguoi_xem("khong-nk", "all", KINH_DOANH)))
    assert client.get("/api/attendance/nhat-ky-ngay", headers=_h(khong)).status_code == 403
    phong_khac = create_access_token(str(_nguoi_xem(
        "nk-phong-khac", "department", KINH_DOANH, can_view_log=True)))
    assert _lay(client, phong_khac)["total"] == 0
    monkeypatch.setattr(settings, "khuon_mat", False)
    monkeypatch.setattr(settings, "phan_he_bat", "")
    sach(_lay(client, d.bo))


def test_so_cau_truy_van_khong_tang_theo_so_dong(client):
    d = _dung(client)

    def dem() -> int:
        cau: list[str] = []
        ghi = lambda *a: cau.append(a[2])  # noqa: E731
        event.listen(engine, "before_cursor_execute", ghi)
        try:
            _lay(client, d.bo)
        finally:
            event.remove(engine, "before_cursor_execute", ghi)
        return len(cau)

    _them(d.eid, 12, "08:00", "in")
    _thu_duoc(client, d, 12)
    mot = dem()
    for i, ngay in enumerate((13, 14, 15, 16)):
        eid = _link_employee(client, d.admin, full_name=f"Người {i}", dept_id=_dept_id(SAN_XUAT),
                             user_id=_make_worker(f"nguoi-{i}", _dept_id(SAN_XUAT)))
        _them(eid, ngay, "08:00", "in")
        _them(d.eid, ngay, "08:00", "in")
        _thu_duoc(client, d, ngay)
    assert dem() == mot


def test_migration_0507_backfill_va_chay_lai_vo_hai():
    eng = create_engine("sqlite+pysqlite:///:memory:")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE attendance_logs (id INTEGER PRIMARY KEY, employee_id INTEGER, "
                       "check_type VARCHAR(8), checked_at DATETIME)"))
        for i, eid, loai, luc in (
            (1, 1, "in", "2026-05-12 15:00:00.000000"),    # 22:00 ngày 12 giờ VN
            (2, 1, "out", "2026-05-12 23:00:00.000000"),   # 06:00 ngày 13 → về ngày 12
            (3, 1, "in", "2026-05-13 17:30:00.000000"),    # 00:30 ngày 14
            (4, 2, "in", "2026-05-12 01:00:00.000000"),
            (5, 2, "out", "2026-05-12 18:00:00.000000"),   # 17 giờ sau: quá hạn → ngày 13
            (6, 3, "out", "2026-05-12 18:00:00.000000"),   # không có lượt trước → ngày 13
        ):
            c.execute(text("INSERT INTO attendance_logs VALUES (:i, :e, :l, :c)"),
                      {"i": i, "e": eid, "l": loai, "c": luc})
    with Session(eng) as s:
        _migrate_ngay_cong_luot_cham(s)
        _migrate_ngay_cong_luot_cham(s)
        assert dict(s.execute(text("SELECT id, ngay_cong FROM attendance_logs")).all()) == {
            1: "2026-05-12", 2: "2026-05-12", 3: "2026-05-14", 4: "2026-05-12", 5: "2026-05-13",
            6: "2026-05-13"}
        assert "ix_attendance_logs_ngay_emp" in {
            i["name"] for i in inspect(s.connection()).get_indexes("attendance_logs")}
    assert "0507_ngay_cong_luot_cham" in [m for m, _ in MIGRATIONS]
