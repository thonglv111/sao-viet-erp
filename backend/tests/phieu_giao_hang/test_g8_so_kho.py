"""Tab Sổ kho của phiếu giao: mỗi dòng có mã lô và tồn của mặt hàng ở kho đó ngay sau lần ghi sổ."""
from __future__ import annotations

from app.db import SessionLocal
from app.models.stock_lot import StockLot

from tests.phieu_giao_hang.test_g2_lap_xac_nhan import (  # noqa: F401 — `h` là fixture
    GOC, _don, _khach, h,
)
from tests.phieu_giao_hang.test_g3_kho import _dong_yc, _ghi_so, _gui, _lo, _xuat
from tests.phieu_giao_hang.test_g6_tra_huy import _nhap_tra, _tra


def _so(client, h, p) -> list[tuple]:
    r = client.get(f"{GOC}/{p['id']}/so-kho", headers=h)
    assert r.status_code == 200, r.text
    return [(d["loai"], d["so_luong"], d["ton_sau"]) for d in r.json()]


def test_ton_sau_theo_thu_tu_ghi_so_va_ma_lo(client, h):
    kh = _khach()
    a, (la,) = _don(kh, ("Hop", 100, None), ton=100)
    p1 = _gui(client, h, kh, (a, la, 10))
    with SessionLocal() as db:
        ma_lo = db.get(StockLot, _lo(_dong_yc(p1, a))).ma_lo
    _xuat(client, h, p1, (a, 10))
    assert _so(client, h, p1) == [("XUAT", 10, 90)]
    assert client.get(f"{GOC}/{p1['id']}/so-kho", headers=h).json()[0]["ma_lo"] == ma_lo

    p2 = _gui(client, h, kh, (a, la, 20))
    _xuat(client, h, p2, (a, 20))
    # Lần xuất sau không làm đổi số đã ghi của phiếu trước.
    assert _so(client, h, p1) == [("XUAT", 10, 90)]
    assert _so(client, h, p2) == [("XUAT", 20, 70)]

    assert _tra(client, h, p1, a, 4).status_code == 200
    assert _ghi_so(client, h, _nhap_tra(client, h, p1, a, 4)).status_code == 200
    assert _so(client, h, p1) == [("XUAT", 10, 90), ("NHAP", 4, 74)]
    assert _so(client, h, p2) == [("XUAT", 20, 70)]
    assert client.get(f"{GOC}/{p1['id']}/so-kho", headers=h).json()[1]["ma_lo"]
