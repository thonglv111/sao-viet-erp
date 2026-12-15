"""Excel danh mục Vật tư khác: ô "ĐVT thêm" nhập và xuất tỷ lệ đơn vị chuyển đổi (`thùng=15; hộp; kiện=12,5`)."""
from __future__ import annotations

import pytest

from app.db import SessionLocal
from app.models.vat_lieu_kho import VatTuInAn
from app.services.catalog_excel_specs import SPECS, doc_o_dvt_them
from tests.test_import_excel import PREFIX, _bang, _login, _nhap, _wb_tu, _xuat


def test_doc_o_dvt_them_thuan():
    assert doc_o_dvt_them("thùng=15; hộp; kiện=12,5") == [("thùng", 15.0), ("hộp", None), ("kiện", 12.5)]
    assert doc_o_dvt_them("thùng, hộp") == [("thùng", None), ("hộp", None)]      # kiểu cũ chỉ tên
    assert doc_o_dvt_them("thùng=1.000") == [("thùng", 1000.0)]
    assert doc_o_dvt_them("") == []
    for xau in ("thùng=0", "thùng=abc", "thùng=-3"):
        with pytest.raises(ValueError):
            doc_o_dvt_them(xau)


def _file(rows, headers=("Mã", "Tên", "Đơn vị giá", "ĐVT thêm")):
    spec = SPECS["vat_tu"]
    return _wb_tu(list(headers), rows, ten_sheet=spec.tieu_de[:31], loai=spec.loai)


def _vt(ma):
    with SessionLocal() as s:
        v = s.query(VatTuInAn).filter_by(ma=ma).one()
        return list(v.don_vi_them or []), dict(v.ty_le_them or {})


def test_doc_o_dvt_them_co_ty_le(client):
    h = _login(client)
    kq = _nhap(client, h, PREFIX["vat_tu"],
               _file([["VT-TL1", "Băng keo", "cuon", "thùng=15; hộp; kiện=12,5"]]), "commit").json()
    assert kq["hop_le"] is True and kq["tao_moi"] == 1, kq
    assert _vt("VT-TL1") == (["thung", "hop", "kien"], {"thung": 15.0, "kien": 12.5})


def test_doc_o_kieu_cu_chi_ten_giu_ty_le_dang_luu(client):
    h = _login(client)
    _nhap(client, h, PREFIX["vat_tu"], _file([["VT-TL2", "Băng keo", "cuon", "thùng=50; hộp"]]), "commit")
    kq = _nhap(client, h, PREFIX["vat_tu"], _file([["VT-TL2", "Băng keo", "cuon", "thùng, hộp"]]), "commit").json()
    assert kq["hop_le"] is True, kq
    assert _vt("VT-TL2") == (["thung", "hop"], {"thung": 50.0})


def test_xuat_roi_nhap_lai_khong_tinh_la_sua(client):
    h = _login(client)
    _nhap(client, h, PREFIX["vat_tu"], _file([["VT-TL3", "Băng keo", "cuon", "thùng=15; hộp; kiện=12,5"]]), "commit")
    wb = _xuat(client, h, PREFIX["vat_tu"])
    tieu, hang = _bang(wb[SPECS["vat_tu"].tieu_de[:31]])
    dong = next(r for r in hang if r[tieu.index("Mã")] == "VT-TL3")
    assert dong[tieu.index("ĐVT thêm")] == "thùng=15; hộp; kiện=12,5"
    lai = _nhap(client, h, PREFIX["vat_tu"],
                _file([["VT-TL3", "Băng keo", "cuon", dong[tieu.index("ĐVT thêm")]]]), "commit").json()
    assert lai["hop_le"] is True and lai["khong_doi"] == 1 and lai["cap_nhat"] == 0, lai


def test_cung_nhom_bao_dung_o(client):
    h = _login(client)
    kq = _nhap(client, h, PREFIX["vat_tu"], _file([["VT-TL4", "Keo", "kg", "tấn=1000"]]), "commit").json()
    assert kq["hop_le"] is False, kq
    loi = kq["loi"][0]
    assert "đã đổi được sang" in loi["ly_do"], loi


def test_ty_le_xau_bao_loi_dung_o(client):
    h = _login(client)
    kq = _nhap(client, h, PREFIX["vat_tu"], _file([["VT-TL5", "Keo", "kg", "thùng=abc"]]), "commit").json()
    assert kq["hop_le"] is False, kq
    assert kq["loi"][0]["cot"] == "ĐVT thêm" and "thùng" in kq["loi"][0]["ly_do"], kq["loi"]
