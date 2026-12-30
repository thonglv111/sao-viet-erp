"""Mười khâu phân việc (gói I, bước I2): số còn lại phải bằng đúng màn hàng chờ đang chạy.

Mỗi test dựng dữ liệu, đọc màn cũ, rồi so với `do_con_lai` trên cùng dữ liệu.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.db import SessionLocal
from app.models.order import STATUS_DRAFT, Order
from app.models.quotation import Quote
from app.models.stock_request import REQ_APPROVED, REQ_DRAFT, StockRequest, StockRequestLine
from app.services.phan_viec.khau import KHAU, khau_dang_dung, khau_theo_khoa
from tests.giao_hang_fixtures import giao_het
from tests.helpers_hoa_don_ban import ghi_theo_payload_cu
from tests.test_hoa_don_mua_api import URL as URL_HDM, _dot_1000, _hang, _tao
from tests.test_payables_api import (
    _da_mua, _don, _dong_dau_tien, _ghi_dot, _headers, _needed_date, _phieu_chi, _supplier,
)
from tests.test_sales_invoices_api import _invoice_payload, _sales_order

MUOI_KHAU = (
    "lap_don_ban", "lap_lenh_sx", "lap_phieu_giao", "lap_hoa_don_ban", "dat_mua",
    "nhan_hang", "ghi_hoa_don_mua", "lap_phieu_kho", "lap_phieu_thu", "lap_phieu_chi",
)


def _do(khoa: str, *ids: int) -> dict:
    with SessionLocal() as db:
        return khau_theo_khoa(khoa).do_con_lai(db, list(ids))


def _sua_don(order_id: int, **cot) -> None:
    with SessionLocal() as db:
        don = db.get(Order, order_id)
        for k, v in cot.items():
            setattr(don, k, v)
        db.commit()


def _dong_don(order_id: int) -> list[int]:
    with SessionLocal() as db:
        return [ln.id for ln in db.get(Order, order_id).lines]


def test_du_muoi_khau():
    assert tuple(k.khoa for k in KHAU) == MUOI_KHAU
    # Loại phải lập không trùng nhau: mỗi loại một vai nhận (`phan_viec_nhan`).
    assert len({k.loai_dich for k in KHAU}) == len(KHAU)


def test_moi_khau_tra_du_id_da_hoi(client):
    for khoa in MUOI_KHAU:
        ra = _do(khoa, 999_991, 999_992)
        assert set(ra) == {999_991, 999_992}, khoa
        assert all(x.con == 0 and x.dong == {} for x in ra.values()), khoa


def test_phan_he_tat_thi_khau_khong_dung(monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "phan_he_tat", "")  # bản còn màn Giao hàng: không có phiếu giao
    khoa = [k.khoa for k in khau_dang_dung()]
    assert "lap_phieu_giao" not in khoa and len(khoa) == len(MUOI_KHAU) - 1


def test_bao_gia_khach_dong_y_chua_len_don(client):
    with SessionLocal() as db:
        bg = [Quote(quote_number=f"BG-PV-{i}", status=s) for i, s in
              enumerate(("accepted", "sent", "converted_to_order"))]
        db.add_all(bg)
        db.commit()
        ids = [x.id for x in bg]
    ra = _do("lap_don_ban", *ids)
    assert [ra[i].con for i in ids] == [1, 0, 0]


def test_lap_lenh_bang_man_chua_co_lenh(client):
    h = _headers(client)
    a, _ = _sales_order(suffix="PV1")
    b, _ = _sales_order(suffix="PV2")
    _sua_don(a, san_xuat_released_at=datetime.now(timezone.utc))
    ra = _do("lap_lenh_sx", a, b)
    r = client.get("/api/lsx/chua-co-lenh", headers=h)
    assert r.status_code == 200, r.text
    assert sum(x.con for x in ra.values()) == r.json()["tong"] == 1
    assert ra[a].dong == {_dong_don(a)[0]: 1}


def test_lap_phieu_giao_bang_con_phai_giao(client):
    don, _ = _sales_order(suffix="PV3")
    nhap, _ = _sales_order(suffix="PV4")
    _sua_don(nhap, status=STATUS_DRAFT)
    dong = _dong_don(don)[0]
    giao_het(don, {dong: 30})
    ra = _do("lap_phieu_giao", don, nhap)
    assert (ra[don].con, ra[don].dong) == (70, {dong: 70})
    assert ra[nhap].con == 0


def test_lap_hoa_don_ban_bang_hang_cho(client):
    h = _headers(client)
    don, _ = _sales_order(total=1_000_000, suffix="PV5")
    r = ghi_theo_payload_cu(client, h, _invoice_payload(don, number="PV-5", amount=400_000))
    assert r.status_code == 201, r.text
    cho = client.get("/api/hoa-don-ban/hang-cho", headers=h).json()
    ra = _do("lap_hoa_don_ban", don)
    assert ra[don].tien == sum(x["gia_tri_con"] for x in cho)
    assert ra[don].tien > 0 and ra[don].con > 0


def test_dat_mua_bang_so_mon_cho_lap_don(client):
    h = _headers(client)
    # Món xin mua phải có nhà cung cấp đang khai bán.
    ncc = _supplier(client, h, name="NCC Phan Viec Dat")
    _supplier(client, h, name="NCC Phan Viec Kraft", item="Giấy Kraft")
    r = client.post("/api/department-purchase-requests", json={
        "source_type": "kinh_doanh", "purpose": "Mua giấy", "needed_date": _needed_date(),
        "lines": [{"item_name": "Giấy Duplex", "unit": "tờ", "quantity": 500},
                  {"item_name": "Giấy Kraft", "unit": "tờ", "quantity": 200}],
    }, headers=h)
    assert r.status_code == 201, r.text
    yc = r.json()
    r = client.post("/api/purchase-requests", json={
        "supplier_id": ncc["id"], "source_request_ids": [yc["id"]], "purpose": "Mua giấy",
        "needed_date": _needed_date(),
        "lines": [{"item_name": "Giấy Duplex", "unit": "tờ", "quantity": 500, "expected_unit_price": 2200,
                   "department_request_line_id": yc["lines"][0]["id"]}],
    }, headers=h)
    assert r.status_code == 201, r.text
    mon = client.get("/api/department-purchase-requests/mon", params={"tinh_trang": "cho_lap"},
                     headers=h).json()["items"]
    assert {m["line_id"]: m["quantity"] for m in mon} == {yc["lines"][1]["id"]: 200}
    # Đơn còn Nháp thì món trong đơn vẫn tính là còn phải lo; gửi đi rồi mới còn đúng món chờ lập.
    assert _do("dat_mua", yc["id"])[yc["id"]].dong == {yc["lines"][0]["id"]: 500, yc["lines"][1]["id"]: 200}
    assert client.post(f"/api/purchase-requests/{r.json()['id']}/submit", headers=h).status_code == 200
    ra = _do("dat_mua", yc["id"])
    assert ra[yc["id"]].dong == {yc["lines"][1]["id"]: 200}
    assert ra[yc["id"]].con == 200


def test_nhan_hang_la_so_dat_tru_so_da_nhan(client):
    h = _headers(client)
    ncc = _supplier(client, h, name="NCC Phan Viec Nhan")
    don = _don(client, h, ncc["id"])
    nhap = _don(client, h, ncc["id"], duyet=False)
    dong = _dong_dau_tien(don)
    assert _do("nhan_hang", don["id"], nhap["id"])[don["id"]].dong == {dong: 1000}
    _da_mua(client, h, don["id"])
    _ghi_dot(client, h, don["id"], lines=[{"purchase_request_line_id": dong, "quantity": 400}])
    ra = _do("nhan_hang", don["id"], nhap["id"])
    assert (ra[don["id"]].con, ra[nhap["id"]].con) == (600, 0)


def test_ghi_hoa_don_mua_bang_hang_cho(client):
    h = _headers(client)
    ncc, dong_dot, dot, _ = _dot_1000(client, h, "NCC Phan Viec HDM")
    _tao(client, h, ncc["id"], [_hang(dong_dot, 400)], so="PV")
    cho = client.get(f"{URL_HDM}/hang-cho", headers=h).json()
    ra = _do("ghi_hoa_don_mua", dot)
    assert ra[dot].tien == sum(x["gia_tri_chua_ghi"] for x in cho) == 1_320_000
    assert ra[dot].dong == {dong_dot: 600}


def test_lap_phieu_kho_bang_con_lai_cua_yeu_cau(client):
    with SessionLocal() as db:
        def yc(ma: str, trang_thai: str) -> StockRequest:
            r = StockRequest(ma=ma, loai="XUAT", trang_thai=trang_thai, nguoi_tao_id=1)
            r.lines.append(StockRequestLine(hang_loai="vat_tu", hang_id=1, dvt="kg",
                                            sl_de_nghi=10, sl_duyet=8, sl_da_ung=3))
            db.add(r)
            return r

        cho, nhap = yc("YC-PV-1", REQ_APPROVED), yc("YC-PV-2", REQ_DRAFT)
        db.commit()
        cho_id, nhap_id, dong = cho.id, nhap.id, cho.lines[0].id
    ra = _do("lap_phieu_kho", cho_id, nhap_id)
    assert (ra[cho_id].con, ra[cho_id].dong, ra[nhap_id].con) == (5, {dong: 5}, 0)


def test_lap_phieu_thu_bang_hang_cho_thu(client):
    h = _headers(client)
    don, _ = _sales_order(total=1_000_000, suffix="PV6")
    r = ghi_theo_payload_cu(client, h, _invoice_payload(don, number="PV-6", amount=600_000))
    assert r.status_code == 201, r.text
    _sua_don(don, deposit_pct=30)
    cho = client.get("/api/accounting/don-hang-cho-thu", headers=h).json()
    tong = (sum(x["con_thieu"] for x in cho["coc"] if x["order_id"] == don)
            + sum(x["con_no"] for x in cho["hoa_don"] if x["order_id"] == don))
    assert tong > 0
    ra = _do("lap_phieu_thu", don)
    assert ra[don].tien == ra[don].con == tong


def test_lap_phieu_chi_bang_mua_hang_cho_chi(client):
    h = _headers(client)
    ncc = _supplier(client, h, name="NCC Phan Viec Chi")
    don = _don(client, h, ncc["id"], coc=1_000_000)
    _phieu_chi(client, h, don["id"], 400_000)
    cho = client.get("/api/accounting/mua-hang-cho-chi", headers=h).json()
    ra = _do("lap_phieu_chi", don["id"])
    assert ra[don["id"]].tien == sum(x["tong_can_chi"] for x in cho) == 600_000
