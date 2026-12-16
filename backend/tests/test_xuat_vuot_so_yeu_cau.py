"""Xuất VƯỢT số yêu cầu (chủ chốt 16/12/2026: "cho vượt, không cần ghi lý do").

Xin 1.130 tờ nhưng kho đưa nguyên 3 ram là 1.500 tờ: sổ phải ghi đúng số đã đưa.
Luật nằm ở MỘT hàm (`services/kho_xuat_vuot.py`), lập phiếu và ghi sổ cùng gọi, API trả cờ `duoc_vuot`.

  · yêu cầu xuất vật tư cho sản xuất / xuất nội bộ thường ⇒ vượt được, không hỏi lý do;
  · phiếu NHẬP, điều chuyển, xuất giao khách, xuất thương mại, thuê gia công, khuôn, thành phẩm ⇒ vẫn chặn;
  · luật tồn của lô giữ nguyên; xuất thiếu vẫn phải ghi lý do;
  · hai phiếu nháp cùng một yêu cầu: phiếu ghi sổ sau khi yêu cầu đã Hoàn tất vẫn bị chặn.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.db import SessionLocal
from app.models.stock_lot import StockLot
from app.models.stock_request import REQ_DONE, StockRequest, StockRequestLine
from app.services.kho_xuat_vuot import duoc_xuat_vuot, yeu_cau_duoc_xuat_vuot
from app.services.stock_request_service import StockRequestService

from tests.test_kho_de_nghi import _approved_request, _login, _nhap, _setup


def _lap(client, req, qty, *, lot_id=None, ly_do=None, headers=None, kho_id=None):
    tk = headers or _login(client, "t_thukho")
    ln = {"request_line_id": req["lines"][0]["id"], "so_luong": qty}
    if lot_id:
        ln["lot_id"] = lot_id
    if ly_do:
        ln["ly_do"] = ly_do
    return client.post("/api/kho/phieu", headers=tk, json={
        "request_id": req["id"], "kho_id": kho_id or req["kho_id"], "lines": [ln]})


def _ton_lo(lot_id):
    with SessionLocal() as s:
        return float(s.get(StockLot, lot_id).sl_con_lai)


def _xuat_1130_cap_1500(client):
    """Kho có một lô 1.500 tờ, tổ xin 1.130, kho lập phiếu 1.500 và ghi sổ."""
    kho_id, mat_id = _setup(client)
    nhap = _nhap(client, kho_id=kho_id, mat_id=mat_id, qty=1500, gia=1_000)
    lot_id = nhap["lines"][0]["lot_id"]
    req = _approved_request(client, kho_id=kho_id, loai="XUAT", mat_id=mat_id, qty=1130)
    r = _lap(client, req, 1500, lot_id=lot_id)
    assert r.status_code == 201, r.text
    vid = r.json()["id"]
    tk = _login(client, "t_thukho")
    r = client.post(f"/api/kho/phieu/{vid}/ghi-so", headers=tk)
    assert r.status_code == 200, r.text
    return kho_id, mat_id, req, lot_id, vid, r.json()


def test_xuat_vuot_ghi_dung_so_da_dua_va_yeu_cau_hoan_tat(client):
    _kho, _mat, req, lot_id, _vid, _v = _xuat_1130_cap_1500(client)
    assert _ton_lo(lot_id) == 0
    with SessionLocal() as s:
        ln = s.get(StockRequestLine, req["lines"][0]["id"])
        assert float(ln.sl_da_ung) == 1500            # số THỰC đưa, không bị kéo về 1.130
        assert float(ln.sl_duyet) == 1130
        assert StockRequestService.con_lai(ln) == 0   # kẹp ≥ 0, không ra số âm
        assert s.get(StockRequest, req["id"]).trang_thai == REQ_DONE
    # API đọc lại: còn lại 0, không âm; tổ đọc ra số đã nhận 1.500.
    r = client.get(f"/api/kho/de-nghi/{req['id']}", headers=_login(client, "t_thukho"))
    assert r.status_code == 200, r.text
    d = r.json()["lines"][0]
    assert d["sl_da_ung"] == 1500 and d["sl_con_lai"] == 0


def test_xuat_vuot_khong_can_ly_do_nhung_xuat_thieu_van_can(client):
    kho_id, mat_id = _setup(client)
    nhap = _nhap(client, kho_id=kho_id, mat_id=mat_id, qty=1500, gia=1_000)
    lot_id = nhap["lines"][0]["lot_id"]
    req = _approved_request(client, kho_id=kho_id, loai="XUAT", mat_id=mat_id, qty=1130)
    # vượt: không ly_do vẫn lập được; ly_do_thieu để trống
    r = _lap(client, req, 1300, lot_id=lot_id)
    assert r.status_code == 201, r.text
    with SessionLocal() as s:
        assert s.get(StockRequestLine, req["lines"][0]["id"]).ly_do_thieu is None
    # thiếu: vẫn bắt lý do
    req2 = _approved_request(client, kho_id=kho_id, loai="XUAT", mat_id=mat_id, qty=100)
    r = _lap(client, req2, 50, lot_id=lot_id)
    assert r.status_code == 400 and "LÝ DO" in r.json()["detail"], r.text


def test_dieu_chinh_xuong_tu_1500_ve_1200_va_1130_van_hoan_tat(client):
    kho_id, mat_id, req, lot_id, vid, v = _xuat_1130_cap_1500(client)
    tk = _login(client, "t_thukho")
    line_id = v["lines"][0]["id"]
    r = client.post(f"/api/kho/phieu/{vid}/dieu-chinh-xuat", headers=tk, json={
        "lines": [{"line_id": line_id, "so_luong_moi": 1200}], "ly_do": "Trả bớt 300"})
    assert r.status_code == 200, r.text
    assert _ton_lo(lot_id) == 300
    with SessionLocal() as s:
        ln = s.get(StockRequestLine, req["lines"][0]["id"])
        assert float(ln.sl_da_ung) == 1200 and float(ln.sl_chot_thuc_xuat) == 1200
        assert StockRequestService.con_lai(ln) == 0
        assert s.get(StockRequest, req["id"]).trang_thai == REQ_DONE
    r = client.post(f"/api/kho/phieu/{vid}/dieu-chinh-xuat", headers=tk, json={
        "lines": [{"line_id": line_id, "so_luong_moi": 1130}], "ly_do": "Trả nốt 70"})
    assert r.status_code == 200, r.text
    assert _ton_lo(lot_id) == 370
    with SessionLocal() as s:
        ln = s.get(StockRequestLine, req["lines"][0]["id"])
        assert float(ln.sl_da_ung) == 1130 and float(ln.sl_chot_thuc_xuat) == 1130
        assert s.get(StockRequest, req["id"]).trang_thai == REQ_DONE


def test_khong_lay_qua_so_con_cua_lo(client):
    """Luật tồn giữ nguyên: cờ `xuat_kho_am` tắt thì xuất vượt cả số còn của lô vẫn bị chặn."""
    kho_id, mat_id = _setup(client)
    nhap = _nhap(client, kho_id=kho_id, mat_id=mat_id, qty=1500, gia=1_000)
    lot_id = nhap["lines"][0]["lot_id"]
    req = _approved_request(client, kho_id=kho_id, loai="XUAT", mat_id=mat_id, qty=1130)
    r = _lap(client, req, 1600, lot_id=lot_id)
    if r.status_code == 201:
        r = client.post(f"/api/kho/phieu/{r.json()['id']}/ghi-so", headers=_login(client, "t_thukho"))
    assert r.status_code == 400, r.text
    assert _ton_lo(lot_id) == 1500
    with SessionLocal() as s:
        assert float(s.get(StockRequestLine, req["lines"][0]["id"]).sl_da_ung) == 0


@pytest.mark.parametrize("cot", ["delivery_trip_id", "luot_xuat_tm_id", "tgc_phieu_giao_id",
                                 "khuon_cong_viec_id", "dieu_chuyen", "nhap_tay"])
def test_xuat_co_nguon_chung_tu_van_chan_vuot(client, cot):
    """Giao khách, thương mại, giao thuê gia công, khuôn, điều chuyển, nhập tay: số xuất phải khớp chứng từ khác."""
    kho_id, mat_id = _setup(client)
    nhap = _nhap(client, kho_id=kho_id, mat_id=mat_id, qty=1500, gia=1_000)
    lot_id = nhap["lines"][0]["lot_id"]
    req = _approved_request(client, kho_id=kho_id, loai="XUAT", mat_id=mat_id, qty=1000)
    with SessionLocal() as s:
        rq = s.get(StockRequest, req["id"])
        setattr(rq, cot, True if cot in ("dieu_chuyen", "nhap_tay") else 12345)
        s.commit()
    # cờ API cũng phải tắt, để màn hình không mở cửa vượt
    r = client.get(f"/api/kho/de-nghi/{req['id']}", headers=_login(client, "t_thukho"))
    assert r.status_code == 200, r.text
    assert r.json()["lines"][0]["duoc_vuot"] is False and r.json()["duoc_xuat_vuot"] is False
    r = _lap(client, req, 1200, lot_id=lot_id)
    assert r.status_code == 400 and "vượt số đã duyệt" in r.json()["detail"], r.text
    # đúng số vẫn lập được
    assert _lap(client, req, 1000, lot_id=lot_id).status_code == 201


def test_co_api_cho_yeu_cau_xuat_thuong_va_phieu_nhap(client):
    kho_id, mat_id = _setup(client)
    xuat = _approved_request(client, kho_id=kho_id, loai="XUAT", mat_id=mat_id, qty=10)
    nhap = _approved_request(client, kho_id=kho_id, loai="NHAP", mat_id=mat_id, qty=10)
    tk = _login(client, "t_thukho")
    a = client.get(f"/api/kho/de-nghi/{xuat['id']}", headers=tk).json()
    b = client.get(f"/api/kho/de-nghi/{nhap['id']}", headers=tk).json()
    assert a["duoc_xuat_vuot"] is True and a["lines"][0]["duoc_vuot"] is True
    assert b["duoc_xuat_vuot"] is False and b["lines"][0]["duoc_vuot"] is False
    # phiếu NHẬP vượt vẫn bị chặn như cũ
    r = _lap(client, nhap, 11, headers=tk)
    assert r.status_code == 400 and "vượt số đã duyệt" in r.json()["detail"]


def test_hai_phieu_nhap_cung_yeu_cau_phieu_sau_bi_chan_khi_da_hoan_tat(client):
    """Hành vi hiện nay giữ nguyên: ghi sổ phiếu nháp thứ hai khi yêu cầu đã Hoàn tất ⇒ chặn
    ("Ứng vượt số đã duyệt — không ghi sổ được."), lô không bị trừ thêm."""
    kho_id, mat_id = _setup(client)
    nhap = _nhap(client, kho_id=kho_id, mat_id=mat_id, qty=1000, gia=1_000)
    lot_id = nhap["lines"][0]["lot_id"]
    req = _approved_request(client, kho_id=kho_id, loai="XUAT", mat_id=mat_id, qty=100)
    tk = _login(client, "t_thukho")
    a = _lap(client, req, 100, lot_id=lot_id, headers=tk)
    b = _lap(client, req, 50, lot_id=lot_id, headers=tk, ly_do="x")
    assert a.status_code == 201 and b.status_code == 201, (a.text, b.text)
    assert client.post(f"/api/kho/phieu/{a.json()['id']}/ghi-so", headers=tk).status_code == 200
    r = client.post(f"/api/kho/phieu/{b.json()['id']}/ghi-so", headers=tk)
    assert r.status_code == 400 and "Ứng vượt số đã duyệt" in r.json()["detail"], r.text
    assert _ton_lo(lot_id) == 900


def test_ham_luat_dung_chung_thanh_pham_va_khuon_van_chan():
    req = SimpleNamespace(loai="XUAT", dieu_chuyen=False, nhap_tay=False, lines=[])
    gian = SimpleNamespace(hang_loai="vat_tu", hang_id=7)
    assert yeu_cau_duoc_xuat_vuot(req)
    assert duoc_xuat_vuot(None, req, gian, thanh_pham=set()) is True
    assert duoc_xuat_vuot(None, req, gian, thanh_pham={("vat_tu", 7)}) is False      # thành phẩm
    assert duoc_xuat_vuot(None, req, SimpleNamespace(hang_loai="khuon", hang_id=1), thanh_pham=set()) is False
    assert yeu_cau_duoc_xuat_vuot(SimpleNamespace(loai="NHAP", dieu_chuyen=False, nhap_tay=False)) is False
    assert yeu_cau_duoc_xuat_vuot(SimpleNamespace(loai="XUAT", dieu_chuyen=False, nhap_tay=False,
                                                  delivery_trip_id=3)) is False
