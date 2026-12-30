"""G10 Truy vết hai chiều phiếu giao ↔ yêu cầu kho (28/12/2026): yêu cầu trả số phiếu giao, ngăn phiếu trả
yêu cầu và phiếu kho, ô tìm hai màn bắt số chứng từ của nhau."""
from __future__ import annotations

from app.db import SessionLocal
from app.models.stock_voucher import StockVoucher

from tests.phieu_giao_hang.test_g2_lap_xac_nhan import GOC, h  # noqa: F401 — `h` là fixture
from tests.phieu_giao_hang.test_g3_kho import (
    _ghi_so, _hai_don, _nhap_tra, _tra, _xem, _xuat, _yc,
)
from tests.test_quyen_xuat_hang_phieu_giao import _nguoi


def _ma_phieu_kho(vid: int) -> str:
    with SessionLocal() as db:
        return db.get(StockVoucher, vid).ma


def _tim_kho(client, h, q: str, **them) -> list[int]:
    r = client.get("/api/kho/de-nghi", headers=h, params={"q": q, **them})
    assert r.status_code == 200, r.text
    return [x["id"] for x in r.json()["items"]]


def _tim_phieu(client, h, q: str) -> list[int]:
    r = client.get(GOC, headers=h, params={"q": q})
    assert r.status_code == 200, r.text
    return [x["id"] for x in r.json()["items"]]


def test_yeu_cau_xuat_va_khach_tra_ghi_so_phieu_giao(client, h):
    _kh, (a, _la), (b, _lb), p = _hai_don(client, h, ton=10)
    r = client.get(f"/api/kho/de-nghi/{_yc(p).id}", headers=h).json()
    assert (r["phieu_giao_hang_id"], r["phieu_giao_hang_ma"]) == (p["id"], p["ma"])
    assert len(r["giao_don_mas"]) == 2
    _xuat(client, h, p, (a, 10))
    assert _tra(client, h, p, a, 3).status_code == 200
    nhap = client.get(f"/api/kho/de-nghi/{_yc(p, 'NHAP').id}", headers=h).json()
    assert nhap["phieu_giao_hang_ma"] == p["ma"] and len(nhap["giao_don_mas"]) == 1
    ds = client.get("/api/kho/de-nghi", headers=h).json()["items"]
    assert {x["phieu_giao_hang_ma"] for x in ds} == {p["ma"]}


def test_ngan_phieu_giao_liet_ke_du_yeu_cau_va_phieu_kho_da_ghi(client, h):
    _kh, (a, _la), _b, p = _hai_don(client, h, ton=10)
    (xuat,) = _xem(client, h, p)["yeu_cau_kho"]
    assert (xuat["id"], xuat["loai"], xuat["trang_thai"], xuat["phieu_kho"]) == (_yc(p).id, "XUAT", "approved", [])
    vid = _xuat(client, h, p, (a, 10))
    assert _tra(client, h, p, a, 3).status_code == 200
    xuat, nhap = _xem(client, h, p)["yeu_cau_kho"]
    assert xuat["trang_thai"] == "partial"
    assert xuat["phieu_kho"] == [{"id": vid, "ma": _ma_phieu_kho(vid)}]
    # Phiếu nhập còn nháp thì chưa phải phiếu đã ghi.
    nid = _nhap_tra(client, h, p, a, 3)
    assert _xem(client, h, p)["yeu_cau_kho"][1]["phieu_kho"] == []
    assert _ghi_so(client, h, nid).status_code == 200
    assert _xem(client, h, p)["yeu_cau_kho"][1]["phieu_kho"] == [{"id": nid, "ma": _ma_phieu_kho(nid)}]


def test_tim_o_man_kho_theo_so_phieu_giao_don_ban_va_phieu_kho(client, h):
    _kh, (a, _la), (b, _lb), p = _hai_don(client, h, ton=10)
    _kh2, _a2, _b2, khac = _hai_don(client, h, ton=10)
    yc = _yc(p).id
    assert _tim_kho(client, h, p["ma"]) == [yc]
    so_don = {d["order_id"]: d["order_no"] for d in p["dong"]}
    assert _tim_kho(client, h, so_don[a]) == [yc]
    vid = _xuat(client, h, p, (a, 10))
    assert _tim_kho(client, h, _ma_phieu_kho(vid)) == [yc]
    # Nhập trả chỉ của đơn A: tìm theo đơn B không ra nó.
    assert _tra(client, h, p, a, 3).status_code == 200
    nhap = _yc(p, "NHAP").id
    assert set(_tim_kho(client, h, so_don[a])) == {yc, nhap}
    assert _tim_kho(client, h, so_don[b]) == [yc]
    dem = client.get("/api/kho/de-nghi/counts-by-status", headers=h, params={"q": p["ma"]}).json()
    assert sum(dem.values()) == 2


def test_tim_o_man_phieu_giao_theo_so_yeu_cau_va_phieu_kho(client, h):
    _kh, (a, _la), _b, p = _hai_don(client, h, ton=10)
    _kh2, _a2, _b2, khac = _hai_don(client, h, ton=10)
    assert _tim_phieu(client, h, _yc(p).ma) == [p["id"]]
    vid = _xuat(client, h, p, (a, 10))
    assert _tim_phieu(client, h, _ma_phieu_kho(vid)) == [p["id"]]
    assert _tim_phieu(client, h, "KHONG-CO-SO-NAY") == []


def test_thieu_quyen_van_chi_thay_so_va_khong_mo_duoc_man_kia(client, h):
    _kh, _a, _b, p = _hai_don(client, h, ton=10)
    chi_kho = _nguoi("tv_kho", {"kho": dict(can_read=True)})
    r = client.get(f"/api/kho/de-nghi/{_yc(p).id}", headers=chi_kho)
    assert r.status_code == 200 and r.json()["phieu_giao_hang_ma"] == p["ma"]
    assert client.get(f"{GOC}/{p['id']}", headers=chi_kho).status_code == 403
    chi_giao = _nguoi("tv_giao", {"phieu_giao_hang": dict(can_read=True)})
    ra = client.get(f"{GOC}/{p['id']}", headers=chi_giao).json()
    assert ra["yeu_cau_kho"][0]["ma"] == _yc(p).ma
    assert client.get(f"/api/kho/de-nghi/{_yc(p).id}", headers=chi_giao).status_code == 403
