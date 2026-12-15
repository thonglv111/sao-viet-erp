"""Dòng mua có tỷ lệ quy đổi (mg 0521, spec 2026-12-12-quy-doi-don-vi-mua-hang §2-§4).

Keo khai kg, mua 10 thùng, 1 thùng = 15 kg ⇒ kho sẽ nhận 150 kg; giấy mua kg ra tờ theo khổ + gsm;
lưu đơn tự thêm "thùng" vào Đơn vị thêm của vật tư. Đi bằng HTTP thật.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.db import SessionLocal
from app.models.vat_lieu_kho import GiayNguyen, VatTuInAn
from tests.test_mat_hang_nhieu_don_vi import _don_vi
from tests.test_purchases_api import (  # noqa: F401 - fixture dùng lại
    _buyer_token, _create_department_request, _supplier, auth_headers, token,
)

HAN = (date.today() + timedelta(days=30)).isoformat()


def _vat_tu(ma="ZZKEO-QD", ty_le=None) -> int:
    """Keo kg có dòng thùng trong bảng Đơn vị chuyển đổi: `ty_le` điền thì danh mục khai sẵn 1 thùng = `ty_le` kg,
    để trống là dòng chưa có tỷ lệ (đơn mua gõ trên dòng)."""
    _don_vi()
    db = SessionLocal()
    try:
        vt = VatTuInAn(ma=ma, ten=f"Keo {ma}", don_vi_gia="kg", don_vi_them=["thung"],
                       ty_le_them={"thung": ty_le} if ty_le else None)
        db.add(vt)
        db.commit()
        return vt.id
    finally:
        db.close()


def _giay(gsm=150, loai="giay", dvg="kg") -> int:
    _don_vi()
    db = SessionLocal()
    try:
        g = GiayNguyen(ma=f"ZZG-{loai}-{gsm}", ten=f"Giấy {loai}", gsm=gsm, loai=loai, don_vi_gia=dvg,
                       don_vi_them=["to"])
        db.add(g)
        db.commit()
        return g.id
    finally:
        db.close()


def _ncc(client, h, loai, hid, ten, *, unit="kg", kho=(0, 0)):
    return _supplier(client, h, name=f"NCC {ten}", items=[{
        "hang_loai": loai, "hang_id": hid, "item_name": ten, "unit": unit, "unit_price": 1000,
        "vat_percent": 0, "kho_rong": kho[0], "kho_dai": kho[1]}])


def _dong(loai, hid, ten, unit, qty, gia, **kw) -> dict:
    return {"hang_loai": loai, "hang_id": hid, "item_name": ten, "unit": unit, "quantity": qty,
            "expected_unit_price": gia, "vat_percent": 0, **kw}


def _gui(client, h, ncc, lines):
    src = _create_department_request(client, h)
    return client.post("/api/purchase-requests", headers=h, json={
        "supplier_id": ncc["id"], "source_request_ids": [src["id"]], "purpose": "Mua quy đổi",
        "needed_date": HAN, "lines": lines})


def _don(client, h, don_id):
    r = client.get(f"/api/purchase-requests/{don_id}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_keo_mua_theo_thung_co_ty_le(client, auth_headers):
    vid = _vat_tu()
    ncc = _ncc(client, auth_headers, "vat_tu", vid, "Keo ZZKEO-QD")
    r = _gui(client, auth_headers, ncc, [_dong("vat_tu", vid, "Keo ZZKEO-QD", "thung", 10, 600_000, quy_doi=15)])
    assert r.status_code == 201, r.text
    ln = r.json()["lines"][0]
    assert (ln["quy_doi"], ln["so_luong_kho"], ln["don_vi_kho_ten"]) == (15, 150, "kg")
    assert ln["gia_theo"] is None and "ty_le_goi_y" not in ln
    # Lần hai cùng vật tư cùng đơn vị, danh mục chưa khai tỷ lệ: không gợi ý, không đoán (người mua gõ trên dòng).
    r2 = _gui(client, auth_headers, ncc, [_dong("vat_tu", vid, "Keo ZZKEO-QD", "thung", 4, 600_000)])
    assert r2.status_code == 201, r2.text
    ln2 = r2.json()["lines"][0]
    assert ln2["quy_doi"] is None and ln2["so_luong_kho"] is None
    # Đọc lại chi tiết vẫn ra.
    assert _don(client, auth_headers, r.json()["id"])["lines"][0]["so_luong_kho"] == 150


def test_ty_le_khong_hop_le_bi_chan(client, auth_headers):
    vid = _vat_tu("ZZKEO-QD2")
    ncc = _ncc(client, auth_headers, "vat_tu", vid, "Keo ZZKEO-QD2")
    for bad in (0, -3):
        r = _gui(client, auth_headers, ncc, [_dong("vat_tu", vid, "Keo ZZKEO-QD2", "thung", 1, 1000, quy_doi=bad)])
        assert r.status_code == 422, (bad, r.text)
    db = SessionLocal()
    try:
        assert db.get(VatTuInAn, vid).ty_le_them is None       # lưu hỏng thì danh mục không đổi
    finally:
        db.close()


def test_ty_le_gui_cho_dong_khong_can_thi_bo_qua(client, auth_headers):
    vid = _vat_tu("ZZKEO-QD3")
    ncc = _ncc(client, auth_headers, "vat_tu", vid, "Keo ZZKEO-QD3")
    r = _gui(client, auth_headers, ncc, [_dong("vat_tu", vid, "Keo ZZKEO-QD3", "tan", 2, 1000, quy_doi=15)])
    assert r.status_code == 201, r.text
    ln = r.json()["lines"][0]
    assert ln["quy_doi"] is None
    assert (ln["so_luong_kho"], ln["don_vi_kho_ten"]) == (2000, "kg")        # tấn → kg theo bảng quy đổi
    db = SessionLocal()
    try:
        assert db.get(VatTuInAn, vid).don_vi_them == ["thung"]                 # tấn đã đổi được, không thêm vào bảng
    finally:
        db.close()


def test_luu_hong_thi_danh_muc_khong_doi(client, auth_headers, monkeypatch):
    from app.repositories.purchase_repo import PurchaseRequestRepository

    vid = _vat_tu("ZZKEO-QD4")
    ncc = _ncc(client, auth_headers, "vat_tu", vid, "Keo ZZKEO-QD4")

    def no(*a, **k):
        raise RuntimeError("hỏng giữa chừng")

    monkeypatch.setattr(PurchaseRequestRepository, "create", no)
    try:
        r = _gui(client, auth_headers, ncc, [_dong("vat_tu", vid, "Keo ZZKEO-QD4", "thung", 1, 1000, quy_doi=15)])
        assert r.status_code >= 500
    except RuntimeError:
        pass
    db = SessionLocal()
    try:
        assert db.get(VatTuInAn, vid).ty_le_them is None       # đơn không lưu được, danh mục vẫn như cũ
    finally:
        db.close()


def test_giay_kg_ra_to_theo_kho_va_gsm(client, auth_headers):
    gid = _giay(150)
    ncc = _ncc(client, auth_headers, "giay", gid, "Giấy C150", kho=(650, 860))
    r = _gui(client, auth_headers, ncc, [_dong("giay", gid, "Giấy C150", "kg", 1000, 20_000, kho_rong=650, kho_dai=860)])
    assert r.status_code == 201, r.text
    ln = r.json()["lines"][0]
    assert round(ln["so_luong_kho"]) == 11926 and ln["don_vi_kho_ten"] == "tờ"
    # Không có khổ hai cạnh thì không quy được: để trống, không đoán.
    ncc2 = _ncc(client, auth_headers, "giay", gid, "Giấy C150 b", kho=(0, 0))
    r = _gui(client, auth_headers, ncc2, [_dong("giay", gid, "Giấy C150 b", "kg", 1000, 20_000)])
    assert r.status_code == 201, r.text
    assert r.json()["lines"][0]["so_luong_kho"] is None


def test_gia_theo_m2_chi_cho_song_to_du_kho(client, auth_headers):
    sid = _giay(0, loai="song", dvg="m2")
    ncc = _ncc(client, auth_headers, "giay", sid, "Sóng B", unit="m2", kho=(520, 1015))
    r = _gui(client, auth_headers, ncc, [_dong("giay", sid, "Sóng B", "to", 2100, 4820, kho_rong=520, kho_dai=1015,
                                               gia_theo="m2")])
    assert r.status_code == 201, r.text
    assert r.json()["lines"][0]["gia_theo"] == "m2"
    # Thiếu khổ hai cạnh, hay hàng không phải sóng ĐVT tờ ⇒ chặn.
    r = _gui(client, auth_headers, ncc, [_dong("giay", sid, "Sóng B", "to", 10, 4820, kho_rong=520, kho_dai=0,
                                               gia_theo="m2")])
    assert r.status_code == 422, r.text
    gid = _giay(150)
    ncc2 = _ncc(client, auth_headers, "giay", gid, "Giấy X", kho=(650, 860))
    r = _gui(client, auth_headers, ncc2, [_dong("giay", gid, "Giấy X", "to", 10, 4820, kho_rong=650, kho_dai=860,
                                                gia_theo="m2")])
    assert r.status_code == 422, r.text
    r = _gui(client, auth_headers, ncc, [_dong("giay", sid, "Sóng B", "to", 10, 4820, kho_rong=520, kho_dai=1015,
                                               gia_theo="kg")])
    assert r.status_code in (400, 422), r.text


def test_nguoi_chi_co_quyen_mua_hang_van_luu_duoc_don(client, auth_headers):
    vid = _vat_tu("ZZKEO-QD5")
    ncc = _ncc(client, auth_headers, "vat_tu", vid, "Keo ZZKEO-QD5")
    mua = {"Authorization": f"Bearer {_buyer_token()}"}
    src = _create_department_request(client, auth_headers)
    r = client.post("/api/purchase-requests", headers=mua, json={
        "supplier_id": ncc["id"], "source_request_ids": [src["id"]], "purpose": "Mua",
        "needed_date": HAN, "lines": [_dong("vat_tu", vid, "Keo ZZKEO-QD5", "thung", 3, 1000, quy_doi=20)]})
    assert r.status_code == 201, r.text
    assert r.json()["lines"][0]["so_luong_kho"] == 60
    db = SessionLocal()
    try:
        assert db.get(VatTuInAn, vid).don_vi_them == ["thung"]
    finally:
        db.close()


def test_thung_co_ty_le_danh_muc_luu_don_tu_chep(client, auth_headers):
    vid = _vat_tu("ZZKEO-QD6", ty_le=15)
    ncc = _ncc(client, auth_headers, "vat_tu", vid, "Keo ZZKEO-QD6")
    r = _gui(client, auth_headers, ncc, [_dong("vat_tu", vid, "Keo ZZKEO-QD6", "thung", 10, 600_000)])
    assert r.status_code == 201, r.text
    ln = r.json()["lines"][0]
    assert (ln["quy_doi"], ln["so_luong_kho"], ln["don_vi_kho_ten"]) == (15, 150, "kg")
    assert _don(client, auth_headers, r.json()["id"])["lines"][0]["quy_doi"] == 15


def test_dong_sua_ty_le_khac_danh_muc_giu_so_dong(client, auth_headers):
    vid = _vat_tu("ZZKEO-QD7", ty_le=15)
    ncc = _ncc(client, auth_headers, "vat_tu", vid, "Keo ZZKEO-QD7")
    r = _gui(client, auth_headers, ncc, [_dong("vat_tu", vid, "Keo ZZKEO-QD7", "thung", 10, 600_000, quy_doi=14)])
    assert r.status_code == 201, r.text
    ln = r.json()["lines"][0]
    assert (ln["quy_doi"], ln["so_luong_kho"]) == (14, 140)
    db = SessionLocal()
    try:
        assert db.get(VatTuInAn, vid).ty_le_them == {"thung": 15}   # sửa trên dòng không đổi danh mục
    finally:
        db.close()


def test_don_vi_mat_hang_chua_khai_bi_chan(client, auth_headers):
    vid = _vat_tu("ZZKEO-QD8")
    ncc = _ncc(client, auth_headers, "vat_tu", vid, "Keo ZZKEO-QD8")
    r = _gui(client, auth_headers, ncc, [_dong("vat_tu", vid, "Keo ZZKEO-QD8", "kien", 2, 1000, quy_doi=20)])
    assert r.status_code == 422 and "chưa khai ở danh mục" in r.text, r.text
    db = SessionLocal()
    try:
        assert db.get(VatTuInAn, vid).don_vi_them == ["thung"]      # danh mục không bị gom thêm
    finally:
        db.close()
