"""Một lần quyết, mỗi người nhận đúng một tin: tự lập, lập hộ, duyệt nhiều phiếu, phiếu không có lượt."""
from __future__ import annotations

import pytest

from tests.duyet.test_tam_ung_ho_so import _dang_nhap, _dung, _nang_cap, _phieu_cho
from sqlalchemy import select

from app.db import SessionLocal
from app.models.employee import Employee
from app.models.payroll import SalaryAdvance
from app.models.role import SCOPE_ALL, SCOPE_OWN
from tests.duyet.luong_nhan_su import dung_luong_nhan_su
from tests.thong_bao_helpers import admin, dang_nhap, tao_ho_so, tao_nguoi


@pytest.fixture
def luong_don_nhan_su() -> bool:
    return True


def _hop(client, ten: str) -> list[dict]:
    h = _dang_nhap(client, ten)
    return [d for d in client.get("/api/hop-thu", headers=h).json()["items"] if d["kind"] == "notice"]


def _lap(client, nguoi_lap: str, cho: int, thang: int = 8) -> int:
    with SessionLocal() as db:
        nv = db.scalars(select(Employee.id).where(Employee.user_id == cho)).one()
    r = client.post("/api/luong/advances", headers=_dang_nhap(client, nguoi_lap),
                    json={"employee_id": nv, "period_year": 2027, "period_month": thang, "amount": 500000,
                          "advance_date": f"2027-{thang:02d}-05", "reason": "việc nhà"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _viec(client, ten: str) -> list[str]:
    h = _dang_nhap(client, ten)
    return [d["taskId"] for d in client.get("/api/hop-thu?tab=todo", headers=h).json()["items"]]


@pytest.mark.parametrize("cach, cau", [("approve", "đã được duyệt"), ("reject", "bị từ chối")])
def test_lap_ho_moi_nguoi_mot_tin_neu_ro_so_phieu(client, cach, cau):
    nguoi = _dung(client)
    _nang_cap()
    _lap(client, "totruong", nguoi["tho_in"])
    [viec] = _viec(client, "truongphong")
    r = client.post(f"/api/duyet/tasks/{viec}/{cach}", headers=_dang_nhap(client, "truongphong"),
                    json={"comment": "ok"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        so = db.scalars(select(SalaryAdvance.code)).one()
    for ten in ("totruong", "tho_in"):
        [tin] = _hop(client, ten)
        assert so in tin["title"] and tin["title"].endswith(cau), tin
    # Người đứng tên mở được phiếu từ tin của mình.
    [tin] = _hop(client, "tho_in")
    r = client.get(f"/api/hop-thu/tin/{tin['noticeIds'][0].split(':')[1]}/chung-tu",
                   headers=_dang_nhap(client, "tho_in"))
    assert r.status_code == 200 and r.json(), r.text


def test_tu_lap_duyet_nhieu_phieu_moi_phieu_mot_tin(client):
    nguoi = _dung(client)
    _nang_cap()
    _lap(client, "totruong", nguoi["tho_in"], 8)
    _lap(client, "totruong", nguoi["tho_in"], 9)
    ds = _viec(client, "truongphong")
    r = client.post("/api/duyet/tasks/bulk", headers=_dang_nhap(client, "truongphong"),
                    json={"taskIds": ds, "decision": "approve"})
    assert r.status_code == 200 and len(r.json()["done"]) == 2, r.text
    for ten in ("totruong", "tho_in"):
        tin = _hop(client, ten)
        assert len(tin) == 2 and all(d["title"].endswith("đã được duyệt") for d in tin), tin


def test_phieu_cho_tu_truoc_khi_co_luot_van_dung_mot_tin(client):
    """Phiếu cũ nằm trong bảng, chưa có lượt: nâng cấp mở lượt, quyết xong vẫn chỉ một tin."""
    nguoi = _dung(client)
    ma = _phieu_cho("tam_ung", nguoi["tho_in"])
    _nang_cap()
    r = client.post(f"/api/luong/advances/{ma}/approve", headers=_dang_nhap(client, "giamdoc"),
                    json={})
    assert r.status_code == 200, r.text
    [tin] = _hop(client, "tho_in")
    assert tin["title"].endswith("đã được duyệt"), tin


def test_lap_ho_tang_ca_nguoi_dung_ten_biet_so_phieu(client):
    """Đơn nhân sự khai hộ được duyệt ngay: người đứng tên một tin có số phiếu, người khai không tin thừa."""
    ha = admin(client)
    nv = tao_nguoi("ho_tho", {"tang_ca": dict(can_read=True, scope=SCOPE_OWN)})
    tho = tao_ho_so(client, ha, ten="Thợ Được Khai", phong="Phòng thử chấm", user_id=nv)
    tao_nguoi("ho_tt", {"tang_ca": dict(can_read=True, can_create=True, can_approve=True, scope=SCOPE_ALL)})
    dung_luong_nhan_su()
    hx, htt = dang_nhap(client, "ho_tho"), dang_nhap(client, "ho_tt")
    r = client.post("/api/overtime", headers=htt,
                    json={"employee_id": tho, "work_date": "2027-03-01", "from_minute": 1080,
                          "to_minute": 1110, "reason": "gấp"})
    assert r.status_code == 201, r.text
    [tin] = [d for d in client.get("/api/hop-thu", headers=hx).json()["items"] if d["kind"] == "notice"]
    assert f"TC{r.json()['id']}" in tin["title"] or str(r.json()["id"]) in tin["title"], tin
    assert tin["title"].endswith("đã được duyệt"), tin
    assert len(client.get("/api/module-notifications/chuong", headers=hx).json()["dong"]) == 1
    assert client.get("/api/module-notifications/chuong", headers=htt).json()["dong"] == []


@pytest.mark.parametrize("cach", ["mot", "nhieu"])
def test_nguoi_duyet_tam_ung_chi_co_dong_viec(client, cach):
    """Đơn chờ duyệt: người duyệt chỉ thấy dòng việc, không thêm tin "có đề nghị mới"."""
    nguoi = _dung(client)
    _nang_cap()
    if cach == "mot":
        _lap(client, "totruong", nguoi["tho_in"])
    else:
        with SessionLocal() as db:
            nv = db.scalars(select(Employee.id).where(Employee.user_id == nguoi["tho_in"])).one()
            nv2 = db.scalars(select(Employee.id).where(Employee.user_id == nguoi["totruong"])).one()
        r = client.post("/api/luong/advances/bulk", headers=_dang_nhap(client, "totruong"), json={
            "period_year": 2027, "period_month": 8, "advance_date": "2027-08-05",
            "items": [{"employee_id": nv, "amount": 100000}, {"employee_id": nv2, "amount": 100000}]})
        assert r.status_code == 201, r.text
    h = _dang_nhap(client, "truongphong")
    ds = client.get("/api/hop-thu", headers=h).json()["items"]
    assert ds and all(d["kind"] == "task" for d in ds), [d["title"] for d in ds]
    assert client.get("/api/module-notifications/chuong", headers=h).json()["dong"] == [] or all(
        "Có đề nghị" not in d["cau"] for d in client.get("/api/module-notifications/chuong", headers=h).json()["dong"])
