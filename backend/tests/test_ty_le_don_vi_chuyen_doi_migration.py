"""Migration 0528: cột `ty_le_them` (tỷ lệ đơn vị chuyển đổi) và backfill từ lần mua gần nhất.

Spec 2026-12-15-quy-doi-don-vi-kieu-misa §5. Backfill chạy bằng `text()` nên test gọi thẳng hàm trên
dữ liệu dựng bằng ORM (DB test SQLite đã có cột vì `create_all`).
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import text

from app.db import SessionLocal
from app.db_migrations import _migrate_ty_le_don_vi_chuyen_doi
from app.models.purchase import PurchaseRequest, PurchaseRequestLine
from app.models.stock_lot import StockLot
from app.models.vat_lieu_kho import GiayNguyen, VatTuInAn


def _vt(db, ma="ZZKEO-MG", don_vi_them=("thung", "hop"), **kw) -> VatTuInAn:
    vt = VatTuInAn(ma=ma, ten=f"Keo {ma}", don_vi_gia="kg", don_vi_them=list(don_vi_them), **kw)
    db.add(vt)
    db.commit()
    return vt


def _dong(db, vt, unit, quy_doi, code) -> None:
    pr = PurchaseRequest(code=code, status="draft")
    db.add(pr)
    db.flush()
    db.add(PurchaseRequestLine(
        purchase_request_id=pr.id, hang_loai="vat_tu", hang_id=vt.id, item_name="Keo", unit=unit,
        quantity=1, expected_unit_price=1, quy_doi=quy_doi))
    db.commit()


def _ty_le(db, bang, hid):
    v = db.execute(text(f"SELECT ty_le_them FROM {bang} WHERE id = :i"), {"i": hid}).scalar()
    if isinstance(v, str):
        import json
        v = json.loads(v)
    return v


def test_backfill_lay_ty_le_lan_mua_moi_nhat(client):
    db = SessionLocal()
    try:
        keo = _vt(db)
        _dong(db, keo, "thung", 15, "MG-1")
        _dong(db, keo, "thung", 20, "MG-2")
        _migrate_ty_le_don_vi_chuyen_doi(db)
        # thùng lấy lần mới nhất (20); hộp chưa có dòng mua nào nên không có khoá.
        assert _ty_le(db, "vat_tu_in_an", keo.id) == {"thung": 20.0}
    finally:
        db.close()


def test_backfill_bo_qua_don_vi_con_lo_ton(client):
    db = SessionLocal()
    try:
        keo = _vt(db, ma="ZZKEO-MG2", don_vi_them=("thung",))
        _dong(db, keo, "thung", 15, "MG-3")
        db.add(StockLot(
            ma_lo="LOT-MG-1", hang_loai="vat_tu", hang_id=keo.id, don_vi_goc="thung",
            sl_ban_dau=3, sl_con_lai=3, kho_id=1, ngay_nhap=date.today()))
        db.commit()
        _migrate_ty_le_don_vi_chuyen_doi(db)
        assert _ty_le(db, "vat_tu_in_an", keo.id) in (None, {})
    finally:
        db.close()


def test_backfill_khong_dung_giay_thanh_pham_hang_thuong_mai(client):
    db = SessionLocal()
    try:
        tp = _vt(db, ma="ZZTP-MG", don_vi_them=("thung",), la_thanh_pham=True)
        tm = _vt(db, ma="ZZTM-MG", don_vi_them=("thung",), la_hang_thuong_mai=True)
        _dong(db, tp, "thung", 15, "MG-4")
        _dong(db, tm, "thung", 15, "MG-5")
        g = GiayNguyen(ma="ZZG-MG", ten="Giấy MG", gsm=150, loai="giay", don_vi_gia="kg", don_vi_them=["to"])
        db.add(g)
        db.commit()
        _migrate_ty_le_don_vi_chuyen_doi(db)
        assert _ty_le(db, "vat_tu_in_an", tp.id) in (None, {})
        assert _ty_le(db, "vat_tu_in_an", tm.id) in (None, {})
        assert _ty_le(db, "giay_nguyen", g.id) in (None, {})
    finally:
        db.close()


def test_chay_lai_khong_ghi_de(client):
    db = SessionLocal()
    try:
        keo = _vt(db, ma="ZZKEO-MG3", don_vi_them=("thung",), ty_le_them={"thung": 50})
        _dong(db, keo, "thung", 15, "MG-6")
        _migrate_ty_le_don_vi_chuyen_doi(db)
        _migrate_ty_le_don_vi_chuyen_doi(db)
        assert _ty_le(db, "vat_tu_in_an", keo.id) == {"thung": 50}
    finally:
        db.close()
