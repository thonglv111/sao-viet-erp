"""Form lập phiếu giao: CK và thuế từng dòng lấy từ đơn, chỉ người có Xem tiền mới nhận trong JSON."""
from __future__ import annotations

from app.db import SessionLocal
from app.models.order import OrderLine

from tests.test_bao_gia_thuong_mai import _nguoi
from tests.phieu_giao_hang.test_g2_lap_xac_nhan import (  # noqa: F401 — `h` là fixture
    GOC, _don, _hang_don, _khach, h,
)

TRUONG = ("don_gia", "don_gia_goc", "vat_pct", "ck_pct", "ck_tien")


def _ghi_dong(line_id: int, **gia_tri) -> None:
    with SessionLocal() as db:
        ln = db.get(OrderLine, line_id)
        for k, v in gia_tri.items():
            setattr(ln, k, v)
        db.commit()


def test_ck_va_thue_lay_tu_dong_don(client, h):
    kh = _khach()
    o, (la, lb, lc) = _don(kh, ("Co CK", 100, None), ("CK tien", 100, None), ("Khong CK", 100, None))
    _ghi_dong(la, unit_price_snapshot=1000, ck_pct=10, line_total=90_000, vat_pct_estimate=8)
    _ghi_dong(lb, unit_price_snapshot=1000, ck_tien=5000, line_total=95_000, vat_pct_estimate=10)
    a, b, c = _hang_don(client, h, o)
    assert [a[t] for t in TRUONG] == [900, 1000, 8, 10, None]
    assert [b[t] for t in TRUONG] == [950, 1000, 10, None, 5000]
    assert [c[t] for t in TRUONG] == [1000, None, 0, None, None]


def test_khong_co_xem_tien_thi_json_khong_mang_ck_va_thue(client, h):
    kh = _khach()
    o, (la,) = _don(kh)
    _ghi_dong(la, unit_price_snapshot=1000, ck_pct=10, vat_pct_estimate=8)
    mu = _nguoi("g8_mu_tien", {"phieu_giao_hang": dict(can_read=True, can_create=True)})
    r = client.get(f"{GOC}/hang-cua-don", headers=mu, params={"order_ids": o})
    assert r.status_code == 200, r.text
    assert not [t for t in TRUONG if t in r.json()[0]], r.text
