"""MỘT hàm quy đổi: `VatLieuKhoService.quy_ve_goc` đọc tỷ lệ danh mục của mặt hàng sau cặp chung và luật giấy
(spec 2026-12-15-quy-doi-don-vi-kieu-misa §3 §4). Keo kg, thùng = 15 kg, tấn = 1.000 kg (cặp chung).
"""
from __future__ import annotations

from app.db import SessionLocal
from app.models.don_vi_do import DonViDo
from app.models.vat_lieu_kho import GiayNguyen, VatTuInAn
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.don_vi_do_repo import DonViDoRepository
from app.repositories.vat_lieu_kho_repo import VatLieuKhoRepository
from app.services.kho_giay import GocMatHang, don_vi_khai
from app.services.vat_lieu_kho_service import VatLieuKhoService
from tests.test_danh_muc_http_contract import _admin
from tests.test_mat_hang_nhieu_don_vi import VT, _don_vi, _tao_vt


def _svc(db) -> VatLieuKhoService:
    return VatLieuKhoService(VatLieuKhoRepository(db), DonViDoRepository(db), AuditLogRepository(db))


def _keo(client, h, ma="ZZQD", ty_le=15):
    _don_vi()
    kw = {"don_vi_them": ["thung"]}
    if ty_le:
        kw["ty_le_them"] = {"thung": ty_le}
    return _tao_vt(client, h, ma=ma, **kw)


def test_thung_quy_ve_kg_theo_danh_muc(client):
    h = _admin(client)
    keo = _keo(client, h)
    db = SessionLocal()
    try:
        r = _svc(db).quy_ve_goc("vat_tu", keo["id"], "thung", 10)
        assert r["sl_goc"] == 150 and r["don_vi_goc"] == "kg" and r["nguon"] == "mat_hang", r
    finally:
        db.close()


def test_ty_le_dong_thang_danh_muc(client):
    h = _admin(client)
    keo = _keo(client, h, ma="ZZQD2")
    db = SessionLocal()
    try:
        r = _svc(db).quy_ve_goc("vat_tu", keo["id"], "thung", 10, ty_le_dong=14.8)
        assert round(r["sl_goc"], 6) == 148 and r["nguon"] == "dong" and r["don_vi_goc"] == "kg", r
    finally:
        db.close()


def test_tan_van_di_cap_chung(client):
    h = _admin(client)
    keo = _keo(client, h, ma="ZZQD3")
    db = SessionLocal()
    try:
        r = _svc(db).quy_ve_goc("vat_tu", keo["id"], "tan", 2)
        assert r["sl_goc"] == 2000 and r["nguon"] == "cap_chung", r
        assert _svc(db).quy_ve_goc("vat_tu", keo["id"], "kg", 5)["nguon"] == "goc"
    finally:
        db.close()


def test_ds_co_thung_kem_ty_le(client):
    h = _admin(client)
    keo = _keo(client, h, ma="ZZQD4")
    r = client.get(f"/api/vat-lieu-kho/mat-hang/vat_tu/{keo['id']}/don-vi", headers=h)
    assert r.status_code == 200, r.text
    ds = {d["ma"]: d for d in r.json()["ds"]}
    assert ds["thung"]["he_so_ve_goc"] == 15 and ds["thung"]["nguon"] == "mat_hang", ds["thung"]
    assert ds["thung"]["ty_le_danh_muc"] == 15
    assert ds["tan"]["nguon"] == "cap_chung" and ds["tan"]["ty_le_danh_muc"] is None
    assert ds["kg"]["nguon"] == "goc"
    # Thùng có tỷ lệ cùng nhóm với kg: không còn hai gốc trong danh sách.
    assert {d.get("goc") for d in r.json()["ds"] if d.get("goc")} <= {"kg"}


def test_thung_chua_ty_le_van_la_nhom_rieng(client):
    h = _admin(client)
    keo = _keo(client, h, ma="ZZQD5", ty_le=None)
    db = SessionLocal()
    try:
        svc = _svc(db)
        obj = svc.get("vat_tu", keo["id"])
        assert don_vi_khai(obj) == ["kg", "thung"]
        assert svc.can_ty_le(obj, "thung") is True
        assert svc.can_ty_le(obj, "tan") is False
    finally:
        db.close()


def test_thung_co_ty_le_vao_nhom_chinh(client):
    h = _admin(client)
    keo = _keo(client, h, ma="ZZQD6")
    db = SessionLocal()
    try:
        svc = _svc(db)
        obj = svc.get("vat_tu", keo["id"])
        assert don_vi_khai(obj) == ["kg"]
        assert svc.goc_mat_hang().goc("thung", ["kg"], {"thung": 15}) == "kg"
        assert svc.goc_mat_hang().goc("thung", don_vi_khai(obj)) == "kg"      # tỷ lệ đi kèm danh sách khai
        assert svc.can_ty_le(obj, "thung") is False
        assert svc.don_vi_kho_cho_mua("vat_tu", keo["id"], "thung", obj=obj) == "kg"
        assert svc.don_vi_kho_cho_mua("vat_tu", keo["id"], "tan", obj=obj) is None
        assert svc.la_don_vi_mat_hang(obj, "thung") is True and svc.la_don_vi_mat_hang(obj, "tan") is False
        assert svc.la_don_vi_mat_hang(obj, "thùng") is True        # tên cũng nhận
    finally:
        db.close()


def test_giay_kg_ra_to_khong_doi(client):
    _don_vi()
    db = SessionLocal()
    try:
        g = GiayNguyen(ma="ZZQD-G", ten="Giấy C150", gsm=150, loai="giay", don_vi_gia="kg", don_vi_them=["to"])
        db.add(g)
        db.commit()
        r = _svc(db).quy_ve_goc("giay", g.id, "kg", 1000, kho_rong=650, kho_dai=860)
        assert round(r["sl_goc"]) == 11926 and r["don_vi_goc"] == "to" and r["nguon"] == "giay", r
    finally:
        db.close()


def test_don_vi_ngung_dung_van_quy_duoc(client):
    h = _admin(client)
    keo = _keo(client, h, ma="ZZQD7")
    db = SessionLocal()
    try:
        d = db.query(DonViDo).filter(DonViDo.ma == "thung").first()
        d.active = False
        db.commit()
        r = _svc(db).quy_ve_goc("vat_tu", keo["id"], "thung", 10)
        assert r["sl_goc"] == 150, r
    finally:
        db.close()
