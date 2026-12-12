"""Lập đơn mua chọn đơn vị chưa khai thì Đơn vị thêm của vật tư khác tự có đơn vị đó
(spec 2026-12-12-quy-doi-don-vi-mua-hang §1). Không cột mới, dùng `don_vi_them` sẵn có."""
from __future__ import annotations

import pytest

from app.db import SessionLocal
from app.models.vat_lieu_kho import VatTuInAn
from app.services.vat_lieu_kho_service import VatLieuKhoService, VatLieuKhoValidationError
from tests.test_danh_muc_http_contract import _admin
from tests.test_mat_hang_nhieu_don_vi import _don_vi, _tao_vt


def _svc(db) -> VatLieuKhoService:
    from app.repositories.audit_repo import AuditLogRepository
    from app.repositories.don_vi_do_repo import DonViDoRepository
    from app.repositories.vat_lieu_kho_repo import VatLieuKhoRepository

    return VatLieuKhoService(VatLieuKhoRepository(db), DonViDoRepository(db), AuditLogRepository(db))


def test_them_don_vi_them_khong_trung_va_co_nhat_ky(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZKEO1")
    db = SessionLocal()
    try:
        svc = _svc(db)
        assert svc.them_don_vi_them(vt["id"], "thung", actor=None) is True
        assert svc.them_don_vi_them(vt["id"], "Thùng", actor=None) is False      # đã khai (tên quy về mã)
        db.commit()
        db.expire_all()
        assert svc.get("vat_tu", vt["id"]).don_vi_them == ["thung"]
    finally:
        db.close()
    r = client.get("/api/audit-logs", headers=h)
    if r.status_code == 200:
        assert "Đơn vị thêm" in r.text


def test_don_vi_doi_duoc_sang_dvt_chinh_khong_them(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZKEO2")
    db = SessionLocal()
    try:
        svc = _svc(db)
        assert svc.them_don_vi_them(vt["id"], "tan", actor=None) is False
        assert svc.them_don_vi_them(vt["id"], "kg", actor=None) is False
        assert svc.get("vat_tu", vt["id"]).don_vi_them in (None, [])
    finally:
        db.close()


def test_ma_la_hoac_ngung_dung_bao_loi(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZKEO3")
    db = SessionLocal()
    try:
        svc = _svc(db)
        with pytest.raises(VatLieuKhoValidationError):
            svc.them_don_vi_them(vt["id"], "khongcothat", actor=None)
        from app.models.don_vi_do import DonViDo
        d = db.query(DonViDo).filter(DonViDo.ma == "thung").first()
        d.active = False
        db.commit()
        with pytest.raises(VatLieuKhoValidationError):
            svc.them_don_vi_them(vt["id"], "thung", actor=None)
    finally:
        db.close()


def test_thanh_pham_va_hang_thuong_mai_khong_them(client):
    _admin(client)
    _don_vi()
    db = SessionLocal()
    try:
        tp = VatTuInAn(ma="ZZTP", ten="TP", don_vi_gia="kg", la_thanh_pham=True)
        tm = VatTuInAn(ma="ZZTM", ten="TM", don_vi_gia="kg", la_hang_thuong_mai=True)
        db.add_all([tp, tm])
        db.commit()
        svc = _svc(db)
        assert svc.them_don_vi_them(tp.id, "thung", actor=None) is False
        assert svc.them_don_vi_them(tm.id, "thung", actor=None) is False
        assert svc.can_ty_le(tp, "thung") is False
    finally:
        db.close()


def test_can_ty_le(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZKEO4", don_vi_them=["thung"])
    g = client.post("/api/vat-lieu-kho/giay", json={"ma": "ZZGG", "ten": "G", "gsm": 150}, headers=h).json()
    db = SessionLocal()
    try:
        svc = _svc(db)
        obj = svc.get("vat_tu", vt["id"])
        assert svc.can_ty_le(obj, "kg") is False
        assert svc.can_ty_le(obj, "tan") is False
        assert svc.can_ty_le(obj, "thung") is True
        assert svc.can_ty_le(obj, "") is False
        assert svc.can_ty_le(svc.get("giay", g["id"]), "thung") is False
    finally:
        db.close()
