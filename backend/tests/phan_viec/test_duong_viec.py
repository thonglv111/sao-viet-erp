"""`GET /api/phan-viec/items/{id}/road`: đường đi quanh một việc cho ngăn việc."""
from __future__ import annotations

from datetime import datetime

import pytest
from app.db import SessionLocal
from app.models.duyet import DuyetLuot, DuyetViec
from app.models.order import Order
from app.models.purchase import PurchaseDelivery
from app.models.stock_request import REQ_APPROVED, StockRequest, StockRequestLine
from app.models.quotation import Quote
from tests.phan_viec.test_api_phan_viec import _ban, _get, _post
from tests.phan_viec.test_may_viec import _bao_gia, _mot, _nhan
from tests.phan_viec.test_api_phan_viec import _sales_order
from tests.test_hoa_don_mua_api import _dot_1000
from tests.test_payables_api import _headers


def test_nguoi_tra_lai_khong_phai_nguoi_chia_thi_het_thay_con_nguoi_chia_thay_ai_tra_va_vi_sao(client):
    n = _ban()
    v = _mot("lap_don_ban", _bao_gia("BG-DUONG-1"))
    _post(client, n["truong"], "/items/dispatch", {"itemIds": [v.id], "userId": n["a"]})

    duong = _get(client, n["a"], f"/items/{v.id}/road")
    assert duong["mode"] == "dispatch" and duong["returned"] is None
    assert duong["source"] == {"customerId": None, "supplierId": None, "submitter": None, "approvers": [], "approvedAt": None, "made": None, "approvals": []}

    _post(client, n["a"], f"/items/{v.id}/return", {"reason": "thiếu địa chỉ"})
    _get(client, n["a"], f"/items/{v.id}", ma=404)
    _get(client, n["a"], f"/items/{v.id}/road", ma=404)

    tra = _get(client, n["truong"], f"/items/{v.id}/road")["returned"]
    assert (tra["by"]["id"], tra["reason"]) == (n["a"], "thiếu địa chỉ")
    assert tra["at"]


def test_nguoi_ngoai_khong_doc_duoc_duong(client):
    n = _ban()
    v = _mot("lap_don_ban", _bao_gia("BG-DUONG-2"))
    _get(client, n["ngoai"], f"/items/{v.id}/road", ma=404)
    assert _get(client, n["truong"], f"/items/{v.id}/road")["next"] is not None


def test_duong_noi_ai_lap_va_tung_nguoi_duyet_luc_nao(client):
    n = _ban()
    bid = _bao_gia("BG-DUONG-3")
    v = _mot("lap_don_ban", bid)
    with SessionLocal() as db:
        luot = DuyetLuot(loai="bao_gia", ban_ghi_id=bid, vong=1, anh_chup={}, trang_thai="approved",
                         nguoi_gui_id=n["a"])
        db.add(luot)
        db.flush()
        for buoc, ai, ngay in ((1, n["b"], 2), (2, n["truong"], 3)):
            db.add(DuyetViec(luot_id=luot.id, loai="bao_gia", ban_ghi_id=bid, buoc=buoc, nguoi_id=ai,
                             kieu="original", trang_thai="approved", quyet_luc=datetime(2026, 12, ngay, 8)))
        db.commit()

    nguon = _get(client, n["truong"], f"/items/{v.id}/road")["source"]
    assert (nguon["made"]["id"], nguon["made"]["kind"]) == (n["a"], "submit")
    assert [(a["id"], a["at"][:10]) for a in nguon["approvals"]] == [(n["b"], "2026-12-02"), (n["truong"], "2026-12-03")]
    assert nguon["approvers"] == [a["name"] for a in nguon["approvals"]] and all(nguon["approvers"])


def test_nguon_khong_qua_duyet_thi_nguoi_lap_lay_tu_chung_tu(client):
    n = _ban()
    bid = _bao_gia("BG-DUONG-4")
    v = _mot("lap_don_ban", bid)
    with SessionLocal() as db:
        db.get(Quote, bid).created_by = n["b"]
        db.commit()
    nguon = _get(client, n["truong"], f"/items/{v.id}/road")["source"]
    assert (nguon["made"]["id"], nguon["made"]["kind"], nguon["approvals"]) == (n["b"], "create", [])
    assert nguon["made"]["name"] and nguon["made"]["at"]


def test_don_hang_khong_ghi_nguoi_lap_thi_lay_nguoi_chot(client):
    n = _ban()
    _nhan("lenh_san_xuat", n["vai"])
    don, _ = _sales_order(suffix="DUONG-DON")
    with SessionLocal() as db:
        d = db.get(Order, don)
        d.ordered_by, d.ordered_at = n["a"], datetime(2026, 12, 5, 9)
        d.san_xuat_released_at = datetime(2026, 12, 5, 10)
        db.commit()
    v = _mot("lap_lenh_sx", don)
    made = _get(client, n["truong"], f"/items/{v.id}/road")["source"]["made"]
    assert (made["id"], made["kind"], made["at"][:10]) == (n["a"], "confirm", "2026-12-05")


def test_nguon_la_don_ban_thi_co_khach_de_man_ghi_hoa_don_chon_san(client):
    n = _ban()
    _nhan("lenh_san_xuat", n["vai"])
    don, khach = _sales_order(suffix="DUONG-KH")
    with SessionLocal() as db:
        db.get(Order, don).san_xuat_released_at = datetime(2026, 12, 5, 10)
        db.commit()
        cho = db.get(Order, don).customer_id
    v = _mot("lap_lenh_sx", don)
    assert cho and _get(client, n["truong"], f"/items/{v.id}/road")["source"]["customerId"] == cho


def test_yeu_cau_kho_thi_nguoi_lap_la_nguoi_tao_yeu_cau(client):
    n = _ban()
    _nhan("phieu_kho", n["vai"])
    with SessionLocal() as db:
        yc = StockRequest(ma="YC-DUONG-1", loai="XUAT", trang_thai=REQ_APPROVED, nguoi_tao_id=n["b"])
        yc.lines.append(StockRequestLine(hang_loai="vat_tu", hang_id=1, dvt="kg", sl_de_nghi=10, sl_duyet=8))
        db.add(yc)
        db.commit()
        yid = yc.id
    v = _mot("lap_phieu_kho", yid)
    made = _get(client, n["truong"], f"/items/{v.id}/road")["source"]["made"]
    assert (made["id"], made["kind"]) == (n["b"], "create") and made["at"]


@pytest.mark.parametrize("loai,chieu", [("NHAP", "nhap"), ("XUAT", "xuat")])
def test_viec_phieu_kho_noi_chieu_nhap_hay_xuat_de_nut_ghi_dung_viec(client, loai, chieu):
    n = _ban()
    _nhan("phieu_kho", n["vai"])
    with SessionLocal() as db:
        yc = StockRequest(ma=f"YC-CHIEU-{loai}", loai=loai, trang_thai=REQ_APPROVED, nguoi_tao_id=n["b"])
        yc.lines.append(StockRequestLine(hang_loai="vat_tu", hang_id=1, dvt="kg", sl_de_nghi=10, sl_duyet=8))
        db.add(yc)
        db.commit()
        yid = yc.id
    v = _mot("lap_phieu_kho", yid)
    assert _get(client, n["truong"], f"/items/{v.id}")["item"]["source"]["direction"] == chieu


def test_nguon_la_dot_nhan_thi_co_nha_cung_cap_de_man_ghi_hoa_don_mua_chon_san(client):
    n = _ban()
    _nhan("hoa_don_mua", n["vai"])
    ncc, _, dot, _ = _dot_1000(client, _headers(client), "NCC DUONG HDM")
    v = _mot("ghi_hoa_don_mua", dot)
    assert _get(client, n["truong"], f"/items/{v.id}/road")["source"]["supplierId"] == ncc["id"]


def test_viec_ghi_hoa_don_mua_noi_ai_nhan_hang(client):
    n = _ban()
    _nhan("hoa_don_mua", n["vai"])
    _, _, dot, _ = _dot_1000(client, _headers(client), "NCC DUONG NHAN")
    with SessionLocal() as db:
        db.get(PurchaseDelivery, dot).created_by_user_id = n["b"]
        db.commit()
    v = _mot("ghi_hoa_don_mua", dot)
    made = _get(client, n["truong"], f"/items/{v.id}/road")["source"]["made"]
    assert (made["id"], made["kind"]) == (n["b"], "receive") and made["name"] and made["at"]
