"""Quy chuẩn ĐVT khi nhập file, mã dài 50 ký tự, dòng chân MISA (05/12/2026).

Luật tra chữ ĐVT (`TuThemDonVi.khop`), chung cho nhập Excel danh mục, nhập MISA, nhập kho:
trùng mã/tên (không phân biệt hoa thường, NFC) thì lấy; không thì bỏ dấu hai phía, đúng một đơn vị
thì lấy kèm cảnh báo; từ hai đơn vị thì lỗi dòng, không tự chọn, không tự thêm; không có thì tự thêm.
"""
from __future__ import annotations

import unicodedata
from datetime import date

from app.db import SessionLocal
from app.models.don_vi_do import DonViDo
from app.models.vat_lieu_kho import VatTuInAn
from app.services.catalog_excel_specs import SPECS
from app.services.don_vi_tu_them import TuThemDonVi
from tests.test_import_excel import PREFIX, _login, _nhap, _wb_tu
from tests.test_misa_dong_bo import _h as _h_misa
from tests.test_misa_dong_bo import _nhap as _nhap_misa
from tests.test_misa_dong_bo import _vat_tu as _file_misa

TIEU_DE = ["Mã", "Tên", "Đơn vị giá", "ĐVT thêm"]
DON_VI = [("to", "tờ"), ("hop", "hộp"), ("hop_giay", "hộp giấy"), ("bo", "bộ"), ("ke_1", "kẻ"), ("ke_2", "kê")]


def _co_don_vi() -> None:
    with SessionLocal() as s:
        for ma, ten in DON_VI:
            if s.query(DonViDo).filter(DonViDo.ma == ma).count() == 0:
                s.add(DonViDo(ma=ma, ten=ten, ho="khac", hieu_luc_tu=date.today(), active=True))
        s.commit()


def _so_don_vi() -> int:
    with SessionLocal() as s:
        return s.query(DonViDo).count()


def _file(dong: list[list]) -> bytes:
    spec = SPECS["vat_tu"]
    return _wb_tu(TIEU_DE, dong, ten_sheet=spec.tieu_de[:31], loai=spec.loai)


def _dvt_cua(ma: str) -> str | None:
    with SessionLocal() as s:
        return s.query(VatTuInAn).filter_by(ma=ma).one().don_vi_gia


# ── A. mã dài ──────────────────────────────────────────────────────────────────────────
def test_ma_45_ky_tu_nhap_duoc(client):
    h = _login(client)
    ma = "M" * 45
    kq = _nhap(client, h, PREFIX["vat_tu"], _file([[ma, "Mã dài", "kg", None]]), "commit").json()
    assert (kq["hop_le"], kq["tao_moi"]) == (True, 1), kq
    assert _dvt_cua(ma) == "kg"


def test_ma_51_ky_tu_bao_dung_cau_va_cot(client):
    h = _login(client)
    kq = _nhap(client, h, PREFIX["vat_tu"], _file([["M" * 51, "Mã dài quá", "kg", None]])).json()
    assert kq["hop_le"] is False
    assert [(x["cot"], x["ly_do"]) for x in kq["loi"]] == [
        ("Mã", 'Cột "Mã" dài quá 50 ký tự (đang 51).')], kq["loi"]


# ── B. dòng chân MISA ──────────────────────────────────────────────────────────────────
def test_dong_chan_so_dong_bi_bo_qua(client):
    h = _login(client)
    kq = _nhap(client, h, PREFIX["vat_tu"], _file([
        ["VT-CHAN-1", "Hàng một", "kg", None],
        ["Số dòng = 2183"],
    ])).json()
    assert kq["hop_le"] is True and kq["loi"] == [], kq
    assert kq["tong_dong"] == 1 and kq["tao_moi"] == 1, kq


# ── C. quy chuẩn ĐVT, đường Excel danh mục ────────────────────────────────────────────
def test_hoa_thuong_va_nfd_ve_don_vi_to(client):
    _co_don_vi()
    h = _login(client)
    nfd = unicodedata.normalize("NFD", "Tờ")
    kq = _nhap(client, h, PREFIX["vat_tu"], _file([
        ["VT-Q1", "Một", "Tờ", None], ["VT-Q2", "Hai", "TỜ", None], ["VT-Q3", "Ba", "tỜ", None],
        ["VT-Q4", "Bốn", "TO", None], ["VT-Q5", "Năm", nfd, None], ["VT-Q6", "Sáu", "Hop", None],
    ]), "commit").json()
    assert kq["loi"] == [], kq["loi"]
    assert kq["hop_le"] is True and kq["tao_moi"] == 6, kq
    assert kq["canh_bao"] == [], kq["canh_bao"]
    assert [_dvt_cua(f"VT-Q{i}") for i in range(1, 7)] == ["to"] * 5 + ["hop"]


def test_bo_dau_mot_don_vi_lay_kem_canh_bao(client):
    _co_don_vi()
    h = _login(client)
    truoc = _so_don_vi()
    f = _file([["VT-B1", "Một", "Hop giay", None], ["VT-B2", "Hai", "kg", "Hop giay, Tờ"]])
    xem = _nhap(client, h, PREFIX["vat_tu"], f).json()
    assert xem["hop_le"] is True, xem
    assert [c["noi_dung"] for c in xem["canh_bao"]] == ['ĐVT "Hop giay" hiểu là "hộp giấy" (2 dòng).']
    kq = _nhap(client, h, PREFIX["vat_tu"], f, "commit").json()
    assert kq["hop_le"] is True, kq
    assert _dvt_cua("VT-B1") == "hop_giay"
    with SessionLocal() as s:
        assert s.query(VatTuInAn).filter_by(ma="VT-B2").one().don_vi_them == ["hop_giay", "to"]
    assert _so_don_vi() == truoc


def test_khop_nhieu_don_vi_bao_loi_khong_them_don_vi(client):
    _co_don_vi()
    h = _login(client)
    truoc = _so_don_vi()
    kq = _nhap(client, h, PREFIX["vat_tu"], _file([["VT-N1", "Kẻ hay kê", "KE", None]]),
               "commit").json()
    assert kq["hop_le"] is False and kq["da_ghi"] is False, kq
    assert [(x["dong"], x["cot"], x["ly_do"]) for x in kq["loi"]] == [
        (2, "Đơn vị giá", 'ĐVT "KE" khớp nhiều đơn vị: kẻ, kê. Ghi đúng dấu.')], kq["loi"]
    assert _so_don_vi() == truoc


def test_trung_ma_nhung_bo_dau_ra_nhieu_don_vi_van_bao_loi(client):
    _co_don_vi()
    with SessionLocal() as s:   # bộ mã bo đã có; thêm bó mã bo_2 (mã sinh từ tên bỏ dấu)
        s.add(DonViDo(ma="bo_2", ten="bó", ho="khac", hieu_luc_tu=date.today(), active=True))
        s.commit()
    try:
        h = _login(client)
        truoc = _so_don_vi()
        kq = _nhap(client, h, PREFIX["vat_tu"], _file([["VT-W1", "Chữ trần", "BO", None]]),
                   "commit").json()
        assert kq["hop_le"] is False and kq["da_ghi"] is False, kq
        assert [(x["dong"], x["cot"], x["ly_do"]) for x in kq["loi"]] == [
            (2, "Đơn vị giá", 'ĐVT "BO" khớp nhiều đơn vị: bộ, bó. Ghi đúng dấu.')], kq["loi"]
        assert _so_don_vi() == truoc
        kq = _nhap(client, h, PREFIX["vat_tu"], _file([["VT-W2", "Bó", "bó", None],
                                                       ["VT-W3", "Bộ", "BỘ", None]]), "commit").json()
        assert kq["hop_le"] is True and kq["canh_bao"] == [], kq
        assert (_dvt_cua("VT-W2"), _dvt_cua("VT-W3")) == ("bo_2", "bo")
    finally:
        with SessionLocal() as s:
            s.query(DonViDo).filter(DonViDo.ma == "bo_2").delete()
            s.commit()


def test_trung_ma_mot_don_vi_lay_luon(client):
    _co_don_vi()
    h = _login(client)
    kq = _nhap(client, h, PREFIX["vat_tu"], _file([["VT-T1", "Một tờ", "TO", None]]), "commit").json()
    assert kq["hop_le"] is True and kq["loi"] == [] and kq["canh_bao"] == [], kq
    assert _dvt_cua("VT-T1") == "to"


def test_chu_la_van_tu_them_don_vi(client):
    _co_don_vi()
    h = _login(client)
    kq = _nhap(client, h, PREFIX["vat_tu"], _file([["VT-L1", "Lạ", "Cuộn xoắn", None]]),
               "commit").json()
    assert kq["hop_le"] is True, kq
    assert [c["noi_dung"] for c in kq["canh_bao"]] == [
        'ĐVT "Cuộn xoắn" chưa có trong danh mục Đơn vị & quy đổi — đã thêm đơn vị mới mã "cuon_xoan" (1 dòng).']
    assert _dvt_cua("VT-L1") == "cuon_xoan"


# ── luật chung, các đường nhập khác ────────────────────────────────────────────────────
def test_khop_luat_chung_o_tu_them_don_vi(client):
    _co_don_vi()
    with SessionLocal() as s:
        tt = TuThemDonVi(s, actor_id=None, nguon="thử")
        assert (tt.khop("TỜ").loai, tt.khop("TỜ").ma) == ("dung", "to")
        k = tt.khop("Hop Giay")
        assert (k.loai, k.ma, k.ten) == ("bo_dau", "hop_giay", "hộp giấy")
        k = tt.khop("ke")
        assert k.loai == "nhieu" and k.ung_vien == ("kẻ", "kê")
        assert (tt.khop("BO").loai, tt.khop("BO").ma) == ("dung", "bo")   # trùng mã thì lấy luôn
        assert tt.khop("xyz").loai == "khong" and tt.khop("").loai == "khong"
        assert tt.dam_bao("ke") is None and tt.da_them == []
        assert tt.ma_se_them("Hop giay") is None


def test_misa_dung_chung_luat(client):
    _co_don_vi()
    h = _h_misa(client)
    f = _file_misa([("Kho NVL", [
        ["M-1", "Hộp A", "Hop giay", "Vật tư khác"],
        ["M-2", "Kẻ hay kê", "KE", "Vật tư khác"],
    ])], co_loai=True)
    thu = _nhap_misa(client, h, "vat-tu", f).json()
    assert thu["hop_le"] is False, thu
    assert [x["ly_do"] for x in thu["loi"]] == ['ĐVT "KE" khớp nhiều đơn vị: kẻ, kê. Ghi đúng dấu.']

    f = _file_misa([("Kho NVL", [["M-1", "Hộp A", "Hop giay", "Vật tư khác"]])], co_loai=True)
    thu = _nhap_misa(client, h, "vat-tu", f).json()
    assert thu["hop_le"] is True, thu
    assert [c["ly_do"] for c in thu["canh_bao"]] == ['ĐVT "Hop giay" hiểu là "hộp giấy" (1 dòng).']
    _nhap_misa(client, h, "vat-tu", f, "commit")
    assert _dvt_cua("M-1") == "hop_giay"
