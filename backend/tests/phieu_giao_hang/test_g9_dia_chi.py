"""Nơi nhận ghi trên PHIẾU là nơi nhận của lượt giao, không đòi hồ sơ khách hay đơn đã chốt."""
from __future__ import annotations

from app.config import settings
from app.db import SessionLocal
from app.models.delivery import DeliveryRequest
from app.models.order import Order

from tests.phieu_giao_hang.test_g2_lap_xac_nhan import (  # noqa: F401 — `h` là fixture
    GOC, _don, _khach, _lap, _xac_nhan, h,
)

_CAU = "Gõ địa chỉ giao trên phiếu."


def _don_khong_dia_chi(kh: int) -> tuple[int, int]:
    o, (l,) = _don(kh)
    with SessionLocal() as db:
        db.get(Order, o).delivery_address = None
        db.commit()
    return o, l


def _noi_giao(phieu_id: int) -> list[tuple]:
    with SessionLocal() as db:
        return [(r.dia_chi, r.nguoi_nhan, r.sdt_nguoi_nhan) for r in
                db.query(DeliveryRequest).filter(DeliveryRequest.phieu_giao_hang_id == phieu_id)]


def test_don_khong_dia_chi_xac_nhan_bang_dia_chi_tren_phieu(client, h):
    kh = _khach()
    o, l = _don_khong_dia_chi(kh)
    p = _lap(client, h, kh, (o, l, 10))
    r = _xac_nhan(client, h, p)
    assert r.status_code == 200, r.text
    assert _noi_giao(p["id"]) == [("99 Kho khach", "Anh Binh", "0900000000")]


def test_phieu_trong_dia_chi_bao_ngay_tren_phieu(client, h):
    kh = _khach()
    o, l = _don_khong_dia_chi(kh)
    r = _xac_nhan(client, h, _lap(client, h, kh, (o, l, 10), dia_chi=""))
    assert (r.status_code, r.json()["detail"]) == (400, _CAU)


def test_khach_tu_lay_hang_khong_doi_dia_chi(client, h, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai,giao_hang_hp")
    kh = _khach()
    o, l = _don_khong_dia_chi(kh)
    p = _lap(client, h, kh, (o, l, 10), dia_chi="", phuong_thuc={"loai": "khong_giao"})
    r = _xac_nhan(client, h, p)
    assert r.status_code == 200, r.text
    assert _noi_giao(p["id"])[0][0] == ""


def test_thue_van_chuyen_ma_trong_dia_chi_thi_chan(client, h, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai,giao_hang_hp")
    dv = client.post("/api/giao-hang-hp/don-vi-van-chuyen", headers=h, json={"ten": "Viettel Post"}).json()["id"]
    kh = _khach()
    o, l = _don_khong_dia_chi(kh)
    p = _lap(client, h, kh, (o, l, 10), dia_chi="",
             phuong_thuc={"loai": "dich_vu", "don_vi_vc_id": dv, "tien_cuoc": 1000})
    r = _xac_nhan(client, h, p)
    assert (r.status_code, r.json()["detail"]) == (400, _CAU)
