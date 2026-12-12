"""Tiền dòng sóng đếm tờ giá theo m² (spec 2026-12-12-quy-doi-don-vi-mua-hang §4).

2.100 tờ 520 × 1015 mm, 4.820 đ/m²: tiền = số tờ × rộng × dài × giá m², chỉ làm tròn MỘT lần ở tiền hàng
của dòng, ra 5.342.392 ở MỌI nơi tính tiền (chi tiết đơn, tổng SQL của danh sách, đợt giao, công nợ,
hàng chờ chi, hoá đơn mua).
"""
from __future__ import annotations

from datetime import date, timedelta

from app.models.purchase import PurchaseRequestLine
from app.services.purchase_service import _purchase_line_amounts, don_gia_theo_dvt
from tests.test_hoa_don_mua_api import URL as URL_HD, _hang, _tao
from tests.test_mua_quy_doi import _dong, _giay, _ncc
from tests.test_payables_api import (
    _cong_no_ncc, _da_mua, _dong_dau_tien, _duyet, _ghi_dot, _headers, _needed_date,
)

TIEN = 5_342_392


def _don_song(client, h, ten, *, so_to=2100, ck=0, vat=0, ghi_chu_theo="m2"):
    sid = _giay(0, loai="song", dvg="m2")
    ncc = _ncc(client, h, "giay", sid, ten, unit="m2", kho=(520, 1015))
    src = client.post("/api/department-purchase-requests", headers=h, json={
        "source_type": "kinh_doanh", "purpose": "Mua sóng", "needed_date": _needed_date(),
        "lines": [{"item_name": ten, "unit": "tờ", "quantity": so_to}]}).json()
    dong = _dong("giay", sid, ten, "to", so_to, 4820, kho_rong=520, kho_dai=1015, gia_theo=ghi_chu_theo,
                 discount_percent=ck, vat_percent=vat)
    r = client.post("/api/purchase-requests", headers=h, json={
        "supplier_id": ncc["id"], "source_request_ids": [src["id"]], "purpose": "Mua sóng",
        "needed_date": _needed_date(), "lines": [dong]})
    assert r.status_code == 201, r.text
    don = r.json()
    assert client.post(f"/api/purchase-requests/{don['id']}/submit", headers=h).status_code == 200
    _duyet(client, don["id"])
    return ncc, don


def test_don_gia_theo_dvt_thuan():
    class L:
        expected_unit_price, kho_rong, kho_dai, gia_theo = 4820, 520, 1015, "m2"

    class T(L):
        gia_theo = None

    assert round(float(don_gia_theo_dvt(L)), 4) == 2543.996       # KHÔNG làm tròn đơn giá tờ
    assert don_gia_theo_dvt(T) == 4820
    assert _purchase_line_amounts(quantity=2100, unit_price=don_gia_theo_dvt(L), discount_percent=0,
                                  vat_percent=0)[3] == TIEN


def test_tien_o_chi_tiet_danh_sach_va_tong_sql(client):
    h = _headers(client)
    ncc, don = _don_song(client, h, "Sóng B tiền")
    assert don["lines"][0]["line_total"] == TIEN and don["total_estimate"] == TIEN
    assert don["lines"][0]["expected_unit_price"] == 4820 and don["lines"][0]["gia_theo"] == "m2"
    assert round(don["lines"][0]["don_gia_dvt"], 3) == 2543.996
    # Tổng SQL của danh sách: khoảng quanh 5.342.392 phải có đơn này, khoảng ≥ 9.000.000 (4.820 × 2.100) thì không.
    r = client.get("/api/purchase-requests", headers=h, params={"tong_tu": TIEN - 5, "tong_den": TIEN + 5})
    assert r.status_code == 200, r.text
    ids = [x["id"] for x in (r.json()["items"] if isinstance(r.json(), dict) else r.json())]
    assert don["id"] in ids
    r = client.get("/api/purchase-requests", headers=h, params={"tong_tu": 9_000_000})
    ids = [x["id"] for x in (r.json()["items"] if isinstance(r.json(), dict) else r.json())]
    assert don["id"] not in ids


def test_chiet_khau_va_vat_khop_luat_lam_tron_cu(client):
    h = _headers(client)
    _, don = _don_song(client, h, "Sóng B ck", ck=5, vat=8)
    # gộp 5.342.392 − 5% (267.120) = 5.075.272, VAT 8% = 406.022 ⇒ 5.481.294
    assert don["lines"][0]["discount_amount"] == 267_120
    assert don["lines"][0]["vat_amount"] == 406_022
    assert don["lines"][0]["line_total"] == 5_481_294


def test_hai_dot_giao_cong_lai_bang_tong_va_cac_noi_tinh_tien(client):
    h = _headers(client)
    ncc, don = _don_song(client, h, "Sóng B dot")
    _da_mua(client, h, don["id"])
    d1 = _ghi_dot(client, h, don["id"], lines=[{"purchase_request_line_id": _dong_dau_tien(don), "quantity": 1000}])
    d2 = _ghi_dot(client, h, don["id"], lines=[{"purchase_request_line_id": _dong_dau_tien(don), "quantity": 1100}])
    tien = [d["amount"] if "amount" in d else d["gia_tri"] for d in d2["deliveries"]]
    assert abs(sum(tien) - TIEN) <= 2, tien
    assert d2["gia_tri_da_giao"] == sum(tien) and abs(d2["gia_tri_da_giao"] - TIEN) <= 2
    # công nợ phải trả
    ct = _cong_no_ncc(client, h, ncc["id"])
    assert abs(sum(x["con_no"] for x in ct["items"]) - TIEN) <= 2
    # hàng chờ chi
    r = client.get("/api/accounting/mua-hang-cho-chi", headers=h, params={"supplier_id": ncc["id"]})
    assert r.status_code == 200, r.text
    assert abs(r.json()[0]["no_dot"] - TIEN) <= 2
    # hoá đơn mua ghi từ đợt giao
    dl1, dl2 = d2["deliveries"][0]["lines"][0]["id"], d2["deliveries"][1]["lines"][0]["id"]
    hd = _tao(client, h, ncc["id"], [_hang(dl1, 1000), _hang(dl2, 1100)], so="M2", truoc=TIEN, tong=TIEN)
    assert abs(sum(x["thanh_tien"] for x in hd["lines"]) - TIEN) <= 2
    r = client.get(f"{URL_HD}/hang-cho", headers=h)
    assert ncc["id"] not in {x["supplier_id"] for x in r.json()}


def test_don_thuong_khong_doi_mot_dong(client):
    h = _headers(client)
    from tests.test_payables_api import _don, _supplier

    ncc = _supplier(client, h, name="NCC Thuong M2")
    don = _don(client, h, ncc["id"])
    assert don["lines"][0]["line_total"] == 2_200_000 and don["lines"][0]["gia_theo"] is None
    assert don["lines"][0]["don_gia_dvt"] == 2200
