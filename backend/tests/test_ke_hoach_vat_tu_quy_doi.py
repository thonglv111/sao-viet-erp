"""Kế hoạch vật tư: hàng đang mua bù đúng ô sau khi quy đổi đơn vị mua ra đơn vị kho (mg 0521, task 5)."""
from __future__ import annotations

import pytest

from tests.test_ke_hoach_vat_tu import (  # noqa: F401
    KHO, MAI, _giay, _lenh, _nhom, _phieu_mua, customer, db, svc,
)


def _thieu(svc, g) -> float:
    return sum(d["thieu"] for d in _nhom(svc.can_doi(), g)["dong"])


def test_giay_dat_kg_bu_nhu_cau_to_cung_kho(db, svc, customer):
    g = _giay(db)
    _lenh(db, customer, ma="LSX-QD1", giay_id=g.id, so_to_nguyen=9_000, han=MAI)
    truoc = _thieu(svc, g)
    assert truoc == pytest.approx(9_000)
    _phieu_mua(db, hang=("giay", g.id), so_luong=1_000, unit="kg", ngay_ve=MAI)
    assert _thieu(svc, g) == pytest.approx(0, abs=1)      # 1.000 kg ≈ 9.444 tờ ≥ 9.000


def test_dat_mot_nua_con_thieu_phan_con_lai(db, svc, customer):
    g = _giay(db)
    _lenh(db, customer, ma="LSX-QD2", giay_id=g.id, so_to_nguyen=9_000, han=MAI)
    _phieu_mua(db, hang=("giay", g.id), so_luong=500, unit="kg", ngay_ve=MAI)
    thieu = _thieu(svc, g)
    assert 4_200 < thieu < 4_400                          # 9.000 − ~4.722 tờ


def _keo_can_100kg(db, customer, ma):
    from app.models.vat_lieu_kho import VatTuInAn
    from tests.test_ke_hoach_vat_tu import _buoc_dau, _khai_vat_tu

    g = _giay(db, ma=f"G-{ma}")
    vt = VatTuInAn(ma=ma, ten=f"Keo {ma}", don_vi_gia="kg", don_vi_them=["thung"])
    db.add(vt)
    db.commit()
    l = _lenh(db, customer, ma=f"LSX-{ma}", giay_id=g.id, so_to_nguyen=100, han=MAI)
    _khai_vat_tu(db, _buoc_dau(db, l), vt, 100)
    return vt


def _thieu_keo(svc, vt) -> float:
    n = next(x for x in svc.can_doi()["items"] if (x["hang_loai"], x["hang_id"]) == ("vat_tu", vt.id))
    return sum(d["thieu"] for d in n["dong"])


def test_keo_dat_thung_co_ty_le_thi_du_chua_co_ty_le_van_thieu(db, svc, customer):
    from app.models.purchase import PurchaseRequestLine

    vt = _keo_can_100kg(db, customer, "KEO-KH1")
    p = _phieu_mua(db, hang=("vat_tu", vt.id), so_luong=10, unit="thung", ngay_ve=MAI)
    assert _thieu_keo(svc, vt) == pytest.approx(100)          # chưa có tỷ lệ ⇒ không đoán
    ln = db.query(PurchaseRequestLine).filter(PurchaseRequestLine.purchase_request_id == p.id).one()
    ln.quy_doi = 15
    db.commit()
    svc.__dict__.pop("_nho_quy_kho", None)
    assert _thieu_keo(svc, vt) == pytest.approx(0, abs=1e-6)   # 10 thùng × 15 = 150 kg ≥ 100


def test_dang_mua_theo_thung_bu_nhu_cau_kg_theo_danh_muc(db, svc, customer):
    """Danh mục khai 1 thùng = 15 kg: đơn mua 10 thùng không gõ tỷ lệ trên dòng vẫn bù 150 kg nhu cầu."""
    vt = _keo_can_100kg(db, customer, "KEO-KH2")
    vt.ty_le_them = {"thung": 15}
    db.commit()
    _phieu_mua(db, hang=("vat_tu", vt.id), so_luong=10, unit="thung", ngay_ve=MAI)
    svc.__dict__.pop("_nho_quy_kho", None)
    assert _thieu_keo(svc, vt) == pytest.approx(0, abs=1e-6)
