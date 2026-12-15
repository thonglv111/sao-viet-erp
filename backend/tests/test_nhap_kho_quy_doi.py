"""Nhập kho theo số thủ kho gõ (mg 0522, spec 2026-12-12-quy-doi-don-vi-mua-hang §3).

Keo khai kg, mua 10 thùng 600.000 đ/thùng, 1 thùng = 15 kg: phiếu nhập điền sẵn 150 kg, thủ kho gõ 148
thì lô là 148 kg, ghi sổ không tính lại; không có tỷ lệ thì thủ kho bắt buộc gõ số kg. Đi bằng HTTP thật:
đơn mua → đợt giao → yêu cầu nhập → phiếu nhập → ghi sổ.
"""
from __future__ import annotations

from datetime import date

from app.db import SessionLocal
from app.models.stock_lot import StockLot
from app.models.stock_request import StockRequest
from tests.test_kho_de_nghi import _login, _setup
from tests.test_mua_quy_doi import _dong, _gui, _ncc, _vat_tu
from tests.test_purchases_api import _h_duyet, auth_headers, token  # noqa: F401

BASE = "/api/kho"


def _den_dot_giao(client, h, ma, *, quy_doi=15, gia=600_000, so_thung=10, giao=(10,)):
    """Đơn keo mua theo thùng đã duyệt + đã mua, giao lần lượt các đợt `giao`. Trả (vật tư id, đơn id, [id yêu cầu])."""
    vid = _vat_tu(ma)
    ncc = _ncc(client, h, "vat_tu", vid, f"Keo {ma}")
    kw = {"quy_doi": quy_doi} if quy_doi else {}
    r = _gui(client, h, ncc, [_dong("vat_tu", vid, f"Keo {ma}", "thung", so_thung, gia, **kw)])
    assert r.status_code == 201, r.text
    don = r.json()
    for buoc, hh in (("submit", h), ("approve", _h_duyet()), ("mark-purchased", h)):
        assert client.post(f"/api/purchase-requests/{don['id']}/{buoc}", headers=hh).status_code == 200
    dong_id = don["lines"][0]["id"]
    ids = []
    for so in giao:
        r = client.post(f"/api/purchase-requests/{don['id']}/deliveries", headers=h, json={
            "delivery_date": date.today().isoformat(),
            "lines": [{"purchase_request_line_id": dong_id, "quantity": so}]})
        assert r.status_code == 200, r.text
        ids.append(r.json()["deliveries"][-1]["id"])
    return vid, don["id"], ids


def _yeu_cau_cua_dot(dot_id) -> int:
    db = SessionLocal()
    try:
        return db.query(StockRequest).filter(StockRequest.purchase_delivery_id == dot_id).one().id
    finally:
        db.close()


def _lap_phieu(client, kho_id, req_id, **dong):
    tk = _login(client, "t_thukho")
    req = client.get(f"{BASE}/de-nghi/{req_id}", headers=tk).json()
    ln = req["lines"][0]
    return req, client.post(f"{BASE}/phieu", headers=tk, json={
        "request_id": req_id, "kho_id": kho_id,
        "lines": [{"request_line_id": ln["id"], "so_luong": ln["sl_de_nghi"], **dong}]})


def _ghi_so(client, phieu_id):
    r = client.post(f"{BASE}/phieu/{phieu_id}/ghi-so", headers=_login(client, "t_thukho"))
    assert r.status_code == 200, r.text


def _lo_cua(vid) -> list[StockLot]:
    db = SessionLocal()
    try:
        ds = db.query(StockLot).filter(StockLot.hang_loai == "vat_tu", StockLot.hang_id == vid).all()
        for lo in ds:
            db.expunge(lo)
        return ds
    finally:
        db.close()


def test_nhap_gõ_148_kg_lo_148_gia_von_khop_roi_xuat_4(client, auth_headers):
    vid, _, (dot,) = _den_dot_giao(client, auth_headers, "ZZKEO-N1")
    kho_id, _ = _setup(client)
    req_id = _yeu_cau_cua_dot(dot)
    # Yêu cầu trả ô "Số nhập kho" điền sẵn 150 kg.
    tk = _login(client, "t_thukho")
    ln = client.get(f"{BASE}/de-nghi/{req_id}", headers=tk).json()["lines"][0]
    assert ln["dvt"] == "thung" and ln["don_vi_goc"] == "kg" and ln["quy_doi"] == 15
    assert ln["so_nhap_kho"] == {"so": 150.0, "ty_le": 15.0, "don_vi": "kg", "ten": "kg", "bat_buoc": False}

    _, r = _lap_phieu(client, kho_id, req_id, sl_goc=148)
    assert r.status_code == 201, r.text
    assert r.json()["lines"][0]["sl_goc"] == 148 and r.json()["lines"][0]["don_vi_goc"] == "kg"
    _ghi_so(client, r.json()["id"])

    (lo,) = _lo_cua(vid)
    assert (lo.don_vi_goc, float(lo.sl_con_lai), lo.don_vi_mua) == ("kg", 148.0, "thung")
    assert round(float(lo.quy_doi_mua), 4) == 14.8
    assert round(float(lo.don_gia_nhap) * float(lo.sl_ban_dau)) == 6_000_000

    # Tổ xin 4 kg, kho xuất: còn 144 (một lô kg, không có lô thùng riêng).
    r = client.post(f"{BASE}/de-nghi", headers=_login(client, "t_denghi"), json={
        "loai": "XUAT", "kho_id": kho_id, "lines": [
            {"hang_loai": "vat_tu", "hang_id": vid, "dvt": "kg", "sl_de_nghi": 4}]})
    assert r.status_code == 201, r.text
    xl = r.json()["lines"][0]
    r2 = client.post(f"{BASE}/phieu", headers=tk, json={"request_id": r.json()["id"], "kho_id": kho_id, "lines": [
        {"request_line_id": xl["id"], "so_luong": 4, "lot_id": lo.id}]})
    assert r2.status_code == 201, r2.text
    _ghi_so(client, r2.json()["id"])
    assert float(_lo_cua(vid)[0].sl_con_lai) == 144.0


def test_khong_go_thi_dung_ty_le_150(client, auth_headers):
    vid, _, (dot,) = _den_dot_giao(client, auth_headers, "ZZKEO-N2")
    kho_id, _ = _setup(client)
    _, r = _lap_phieu(client, kho_id, _yeu_cau_cua_dot(dot))
    assert r.status_code == 201, r.text
    _ghi_so(client, r.json()["id"])
    assert float(_lo_cua(vid)[0].sl_ban_dau) == 150.0


def test_hai_dot_6_va_4_thung(client, auth_headers):
    vid, _, (d1, d2) = _den_dot_giao(client, auth_headers, "ZZKEO-N3", giao=(6, 4))
    kho_id, _ = _setup(client)
    for d, so in ((d1, 88), (d2, 60)):
        _, r = _lap_phieu(client, kho_id, _yeu_cau_cua_dot(d), sl_goc=so)
        assert r.status_code == 201, r.text
        _ghi_so(client, r.json()["id"])
    assert sorted(float(lo.sl_ban_dau) for lo in _lo_cua(vid)) == [60.0, 88.0]
    assert sorted(round(float(lo.quy_doi_mua), 4) for lo in _lo_cua(vid)) == [14.6667, 15.0]


def test_khong_ty_le_khong_go_thi_chan_go_thi_chay(client, auth_headers):
    vid, _, (dot,) = _den_dot_giao(client, auth_headers, "ZZKEO-N4", quy_doi=None)
    kho_id, _ = _setup(client)
    req_id = _yeu_cau_cua_dot(dot)
    tk = _login(client, "t_thukho")
    ln = client.get(f"{BASE}/de-nghi/{req_id}", headers=tk).json()["lines"][0]
    assert ln["so_nhap_kho"]["bat_buoc"] is True and ln["so_nhap_kho"]["so"] is None
    _, r = _lap_phieu(client, kho_id, req_id)
    assert r.status_code == 400 and "nhập số kg vào kho" in r.json()["detail"], r.text
    _, r = _lap_phieu(client, kho_id, req_id, sl_goc=0)
    assert r.status_code == 400, r.text
    _, r = _lap_phieu(client, kho_id, req_id, sl_goc=147.5)
    assert r.status_code == 201, r.text
    _ghi_so(client, r.json()["id"])
    assert float(_lo_cua(vid)[0].sl_ban_dau) == 147.5


def test_sl_goc_gui_cho_dong_khong_co_o_thi_bo_qua(client):
    """Đề nghị nhập tay theo thùng (không từ đợt giao): giữ như trước, `sl_goc` gửi lên không làm gì."""
    from tests.test_kho_vat_tu_nhieu_don_vi import _de_nghi, _dong as dong_kho, _keo, _lo

    kho_id, _ = _setup(client)
    from tests.test_mat_hang_nhieu_don_vi import _don_vi

    _don_vi()
    vt = _keo("KEO-N5")
    r = _de_nghi(client, kho_id, "NHAP", [dong_kho(vt, "thung", 2, 300_000)])
    assert r.status_code == 201, r.text
    req = r.json()
    tk = _login(client, "t_thukho")
    r = client.post(f"{BASE}/phieu", headers=tk, json={"request_id": req["id"], "kho_id": kho_id, "lines": [
        {"request_line_id": req["lines"][0]["id"], "so_luong": 2, "sl_goc": 99}]})
    assert r.status_code == 201, r.text
    _ghi_so(client, r.json()["id"])
    assert {k: v[0] for k, v in _lo(vt).items()} == {"thung": 2.0}


def test_giay_mua_kg_gõ_so_to_thuc_nhan(client, auth_headers):
    """Giấy mua 40 kg khổ 790 × 1090: ô Số nhập kho điền sẵn số tờ máy quy theo gsm, thủ kho gõ số khác thì lô theo số gõ."""
    from tests.test_purchases_api import _dot, _pmh_giay_da_mua

    pr_id, dong_id = _pmh_giay_da_mua(client, auth_headers)
    dot = _dot(client, auth_headers, pr_id, dong_id).json()["deliveries"][-1]
    kho_id, _ = _setup(client)
    req_id = _yeu_cau_cua_dot(dot["id"])
    tk = _login(client, "t_thukho")
    ln = client.get(f"{BASE}/de-nghi/{req_id}", headers=tk).json()["lines"][0]
    so = ln["so_nhap_kho"]
    assert so["don_vi"] == "to" and so["bat_buoc"] is False and so["so"] > 0
    _, r = _lap_phieu(client, kho_id, req_id, sl_goc=so["so"] - 3)
    assert r.status_code == 201, r.text
    _ghi_so(client, r.json()["id"])
    db = SessionLocal()
    try:
        lo = db.query(StockLot).filter(StockLot.hang_loai == "giay").one()
        assert (lo.don_vi_goc, round(float(lo.sl_ban_dau), 4), lo.don_vi_mua) == ("to", round(so["so"] - 3, 4), None)
    finally:
        db.close()


def _dat_ty_le_danh_muc(client, vid, ty_le):
    """Sửa danh mục Vật tư khác: thùng = `ty_le` kg (bảng Đơn vị chuyển đổi)."""
    from tests.test_danh_muc_http_contract import _admin

    h = _admin(client)
    vt = client.get(f"/api/vat-lieu-kho/vat-tu-in-an/{vid}", headers=h).json()
    r = client.put(f"/api/vat-lieu-kho/vat-tu-in-an/{vid}", headers=h, json={
        "ma": vt["ma"], "ten": vt["ten"], "don_vi_gia": "kg", "don_vi_them": ["thung"],
        "ty_le_them": {"thung": ty_le}})
    assert r.status_code == 200, r.text


def test_phieu_nhap_dien_san_tu_ty_le_danh_muc(client, auth_headers):
    # Đơn mua lập khi danh mục chưa khai tỷ lệ và dòng không gõ: dòng yêu cầu nhập trống tỷ lệ.
    vid, _, (dot,) = _den_dot_giao(client, auth_headers, "ZZKEO-N5", quy_doi=None)
    _dat_ty_le_danh_muc(client, vid, 15)
    kho_id, _ = _setup(client)
    req_id = _yeu_cau_cua_dot(dot)
    tk = _login(client, "t_thukho")
    ln = client.get(f"{BASE}/de-nghi/{req_id}", headers=tk).json()["lines"][0]
    assert ln["so_nhap_kho"] == {"so": 150.0, "ty_le": 15.0, "don_vi": "kg", "ten": "kg", "bat_buoc": False}
    _, r = _lap_phieu(client, kho_id, req_id)           # không gõ số: điền sẵn từ danh mục
    assert r.status_code == 201, r.text
    _ghi_so(client, r.json()["id"])
    assert float(_lo_cua(vid)[0].sl_ban_dau) == 150.0


def test_yeu_cau_xuat_theo_thung_ghi_so_kg(client, auth_headers):
    vid, _, (dot,) = _den_dot_giao(client, auth_headers, "ZZKEO-N6")
    _dat_ty_le_danh_muc(client, vid, 15)
    kho_id, _ = _setup(client)
    _, r = _lap_phieu(client, kho_id, _yeu_cau_cua_dot(dot))
    assert r.status_code == 201, r.text
    _ghi_so(client, r.json()["id"])
    (lo,) = _lo_cua(vid)
    tk = _login(client, "t_thukho")
    r = client.post(f"{BASE}/de-nghi", headers=_login(client, "t_denghi"), json={
        "loai": "XUAT", "kho_id": kho_id, "lines": [
            {"hang_loai": "vat_tu", "hang_id": vid, "dvt": "thung", "sl_de_nghi": 2}]})
    assert r.status_code == 201, r.text
    xl = r.json()["lines"][0]
    assert xl["don_vi_goc"] == "kg"
    r2 = client.post(f"{BASE}/phieu", headers=tk, json={"request_id": r.json()["id"], "kho_id": kho_id, "lines": [
        {"request_line_id": xl["id"], "so_luong": 2, "lot_id": lo.id}]})
    assert r2.status_code == 201, r2.text
    _ghi_so(client, r2.json()["id"])
    assert float(_lo_cua(vid)[0].sl_con_lai) == 120.0        # 2 thùng × 15 kg = 30 kg


def test_doi_ty_le_danh_muc_khong_dung_don_da_luu(client, auth_headers):
    vid = _vat_tu("ZZKEO-N7", ty_le=15)
    ncc = _ncc(client, auth_headers, "vat_tu", vid, "Keo ZZKEO-N7")
    r = _gui(client, auth_headers, ncc, [_dong("vat_tu", vid, "Keo ZZKEO-N7", "thung", 10, 600_000)])
    assert r.status_code == 201, r.text
    _dat_ty_le_danh_muc(client, vid, 20)
    ln = client.get(f"/api/purchase-requests/{r.json()['id']}", headers=auth_headers).json()["lines"][0]
    assert (ln["quy_doi"], ln["so_luong_kho"]) == (15, 150)  # đơn đã chép 15, danh mục đổi 20 không đụng
