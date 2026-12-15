"""Tồn kho xem theo đơn vị MUA của lô (mg 0522, spec 2026-12-12-quy-doi-don-vi-mua-hang §3).

Keo đếm kg, lô nhập theo thùng nhớ `don_vi_mua` + `quy_doi_mua`: ô ĐVT thêm "thùng"; 146 kg tỷ lệ 15 là 9,73 thùng
(9 thùng và 11 kg lẻ); thêm lô 100 kg tỷ lệ 20 thì 14,73 thùng và không còn số lẻ; không lô nào có tỷ lệ thì không có thùng.
"""
from __future__ import annotations

from app.db import SessionLocal
from tests.test_kho_nhap_tay import _lo, _moc, _them, _vat_tu


def _dat_don_vi_mua(lo_id, dv, qd):
    from app.models.stock_lot import StockLot

    db = SessionLocal()
    try:
        x = db.get(StockLot, lo_id)
        x.don_vi_mua, x.quy_doi_mua = dv, qd
        db.commit()
    finally:
        db.close()


def _them_lo_hai(lo_id):
    """Lô thứ hai cùng mặt hàng: 100 kg nhập theo thùng tỷ lệ 20 (thêm thẳng, màn Thêm hàng gộp vào lô cũ)."""
    from app.models.stock_lot import StockLot

    db = SessionLocal()
    try:
        g = db.get(StockLot, lo_id)
        cot = {c.name: getattr(g, c.name) for c in StockLot.__table__.columns if c.name != "id"}
        cot.update(ma_lo="LO-HAI", sl_ban_dau=100, sl_con_lai=100, don_vi_mua="thung", quy_doi_mua=20)
        db.add(StockLot(**cot))
        db.commit()
    finally:
        db.close()


def _xem(client, kho_id, h):
    r = client.get(f"/api/kho/phieu/lo/ton-nhom?kho_id={kho_id}", headers=h)
    assert r.status_code == 200, r.text
    (row,) = r.json()["items"][:1] if len(r.json()["items"]) == 1 else [r.json()["items"][0]]
    return {d["ma"]: d for d in row["don_vi_xem"]}


def test_mot_ty_le_cho_thung_va_so_le(client):
    kho_id, h = _moc(client)
    _vat_tu("KEO")
    assert _them(client, kho_id, h, ma="KEO", dvt="kg", so_luong=146, don_gia=40_000).status_code == 200
    _dat_don_vi_mua(_lo(kho_id)[0].id, "thung", 15)
    dv = _xem(client, kho_id, h)
    assert dv["thung"]["he_so"] == 15 and dv["thung"]["ty_le"] == 15
    assert round(146 / dv["thung"]["he_so"], 2) == 9.73


def test_hai_ty_le_khong_con_so_le(client):
    kho_id, h = _moc(client)
    _vat_tu("KEO")
    assert _them(client, kho_id, h, ma="KEO", dvt="kg", so_luong=146, don_gia=40_000).status_code == 200
    goc = _lo(kho_id)[0]
    _dat_don_vi_mua(goc.id, "thung", 15)
    _them_lo_hai(goc.id)
    dv = _xem(client, kho_id, h)
    assert "ty_le" not in dv["thung"]
    assert round(246 / dv["thung"]["he_so"], 2) == 14.73


def test_khong_lo_nao_co_ty_le_thi_khong_co_thung(client):
    kho_id, h = _moc(client)
    _vat_tu("KEO")
    assert _them(client, kho_id, h, ma="KEO", dvt="kg", so_luong=146, don_gia=40_000).status_code == 200
    assert "thung" not in _xem(client, kho_id, h)


def test_xem_ton_theo_thung_dung_ty_le_danh_muc(client):
    """Danh mục khai 1 thùng = 50 kg: tồn 3.360 kg xem được 67,2 thùng, không cần lô nào mang tỷ lệ."""
    from tests.test_danh_muc_http_contract import _admin

    kho_id, h = _moc(client)
    vid = _vat_tu("KEO")
    assert _them(client, kho_id, h, ma="KEO", dvt="kg", so_luong=3360, don_gia=40_000).status_code == 200
    adm = _admin(client)
    r = client.put(f"/api/vat-lieu-kho/vat-tu-in-an/{vid}", headers=adm, json={
        "ma": "KEO", "ten": "Vật tư KEO", "don_vi_gia": "kg", "don_vi_them": ["thung"],
        "ty_le_them": {"thung": 50}})
    assert r.status_code == 200, r.text
    dv = _xem(client, kho_id, h)
    assert dv["thung"]["he_so"] == 50 and dv["thung"]["ty_le"] == 50
    assert round(3360 / dv["thung"]["he_so"], 2) == 67.2
