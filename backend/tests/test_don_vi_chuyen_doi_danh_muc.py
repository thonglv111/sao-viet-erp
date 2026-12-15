"""Danh mục lưu TỶ LỆ đơn vị chuyển đổi (mg 0528, spec 2026-12-15-quy-doi-don-vi-kieu-misa §2 §6).

Keo khai kg, thùng = 15 kg ⇒ `ty_le_them = {"thung": 15}`. Máy chủ kiểm: số > 0, khoá nằm trong
`don_vi_them`, không khai đơn vị đã đổi được qua cặp chung, không điền tỷ lệ khi còn lô tồn đếm riêng,
không đổi ĐVT chính khi còn tỷ lệ, không bỏ dòng khi còn dùng. Đi bằng HTTP thật.
"""
from __future__ import annotations

from datetime import date

from app.db import SessionLocal
from app.models.purchase import PurchaseRequest, PurchaseRequestLine
from app.models.stock_lot import StockLot
from tests.test_danh_muc_http_contract import _admin
from tests.test_kho_de_nghi import _mk_kho
from tests.test_mat_hang_nhieu_don_vi import GIAY, VT, _don_vi, _sua, _tao_vt


def _them(vt: dict, **kw) -> dict:
    """Thân sửa vật tư, giữ nguyên các đơn vị đang có trừ khi `kw` ghi đè."""
    return {"don_vi_them": vt.get("don_vi_them") or [], **kw}


def test_luu_ty_le_va_doc_lai(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, don_vi_them=["thung"], ty_le_them={"Thùng": "15"})
    assert vt["ty_le_them"] == {"thung": 15.0}, vt
    r = client.get(f"{VT}/{vt['id']}", headers=h)
    assert r.status_code == 200 and r.json()["ty_le_them"] == {"thung": 15.0}, r.text


def test_ty_le_khong_duong_bi_chan(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, don_vi_them=["thung"])
    for xau in (0, -1, "abc"):
        r = _sua(client, h, VT, vt, don_vi_them=["thung"], ty_le_them={"thung": xau})
        assert r.status_code == 422, (xau, r.text)


def test_khoa_ty_le_ngoai_don_vi_them_bi_bo(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, don_vi_them=["thung"])
    r = _sua(client, h, VT, vt, don_vi_them=["thung"], ty_le_them={"thung": 15, "hop": 3})
    assert r.status_code == 422 and "chưa có trong bảng" in r.text, r.text


def test_cung_nhom_bi_chan_dung_cau(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZNHOM")
    r = _sua(client, h, VT, vt, don_vi_them=["tan"], ty_le_them={"tan": 1000})
    assert r.status_code == 422, r.text
    assert "“tấn” đã đổi được sang “kg” ở danh mục Đơn vị và quy đổi, không khai ở đây." in r.text, r.text


def test_dien_ty_le_khi_con_lo_nhom_cu_bi_chan(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZLO", don_vi_them=["thung"])
    kho_id = _mk_kho(client, h)
    db = SessionLocal()
    try:
        db.add(StockLot(ma_lo="ZZLOT-TL", kho_id=kho_id, ngay_nhap=date.today(), hang_loai="vat_tu",
                        hang_id=vt["id"], don_vi_goc="thung", sl_ban_dau=12, sl_con_lai=12))
        db.commit()
    finally:
        db.close()
    r = _sua(client, h, VT, vt, don_vi_them=["thung"], ty_le_them={"thung": 15})
    assert r.status_code == 422, r.text
    assert "Còn 12 thùng tồn đếm riêng theo thùng, xuất hết trước khi khai tỷ lệ." in r.text, r.text


def test_doi_dvt_chinh_khi_con_ty_le_bi_chan(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZDOI", don_vi_them=["thung"], ty_le_them={"thung": 15})
    r = _sua(client, h, VT, vt, don_vi_gia="to", don_vi_them=["thung"], ty_le_them={"thung": 15})
    assert r.status_code == 422, r.text
    assert ("Tỷ lệ đang tính theo kg, xoá hoặc khai lại các dòng Đơn vị chuyển đổi "
            "trước khi đổi ĐVT chính.") in r.text, r.text
    # Xoá bảng cùng lúc thì đổi được.
    r = _sua(client, h, VT, vt, don_vi_gia="to", don_vi_them=[], ty_le_them={})
    assert r.status_code == 200, r.text


def test_bo_dong_dang_dung_bi_chan(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZBO", don_vi_them=["thung"], ty_le_them={"thung": 15})
    db = SessionLocal()
    try:
        pr = PurchaseRequest(code="ZZ-BO-1", status="draft")
        db.add(pr)
        db.flush()
        db.add(PurchaseRequestLine(
            purchase_request_id=pr.id, hang_loai="vat_tu", hang_id=vt["id"], item_name="Keo", unit="thung",
            quantity=1, expected_unit_price=1, quy_doi=15))
        db.commit()
    finally:
        db.close()
    r = _sua(client, h, VT, vt, don_vi_them=[], ty_le_them={})
    assert r.status_code == 422, r.text
    assert "Chưa bỏ được đơn vị “thùng”: 1 dòng đơn mua chưa về hết." in r.text, r.text


def test_giay_gui_ty_le_bi_chan(client):
    h = _admin(client)
    _don_vi()
    r = client.post(GIAY, json={"ma": "ZZGTL", "ten": "Giấy TL", "gsm": 150, "don_vi_gia": "kg",
                                "ty_le_them": {"kien": 250}}, headers=h)
    assert r.status_code == 422, r.text


def test_lam_tron_6_chu_so(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZLT", don_vi_them=["thung"], ty_le_them={"thung": 12.3456789})
    assert vt["ty_le_them"] == {"thung": 12.345679}, vt


def test_nhat_ky_ghi_ty_le(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZNKY", don_vi_them=["thung"], ty_le_them={"thung": 15})
    r = _sua(client, h, VT, vt, don_vi_them=["thung"], ty_le_them={"thung": 20})
    assert r.status_code == 200, r.text
    nk = client.get(f"/api/nhat-ky-danh-muc/vat_tu/{vt['id']}", headers=h)
    assert nk.status_code == 200, nk.text
    assert "Tỷ lệ đơn vị chuyển đổi" in nk.text and "1 thùng = 20 kg" in nk.text, nk.text


def _dv_id(ma: str) -> int:
    from app.models.don_vi_do import DonViDo

    db = SessionLocal()
    try:
        d = db.query(DonViDo).filter(DonViDo.ma == ma).first()
        if d is None:
            d = DonViDo(ma=ma, ten=ma, ho="dem")
            db.add(d)
            db.commit()
        return d.id
    finally:
        db.close()


def test_cap_chung_noi_hai_don_vi_cua_mot_mat_hang_bi_chan(client):
    h = _admin(client)
    _don_vi()
    _dv_id("hop")
    _tao_vt(client, h, ma="ZZKEO", don_vi_them=["thung", "hop"], ty_le_them={"thung": 15, "hop": 2})
    r = client.post("/api/don-vi/quy-doi", json={"tu_id": _dv_id("thung"), "den_id": _dv_id("hop"),
                                                 "he_so": 12}, headers=h)
    assert r.status_code == 422, r.text
    assert "Keo ZZKEO" in r.text and "hai cách đổi" in r.text, r.text


def test_cap_chung_khong_mat_hang_nao_khai_ca_hai_van_luu(client):
    h = _admin(client)
    _don_vi()
    _dv_id("hop")
    _tao_vt(client, h, ma="ZZKEO", don_vi_them=["thung"], ty_le_them={"thung": 15})
    r = client.post("/api/don-vi/quy-doi", json={"tu_id": _dv_id("thung"), "den_id": _dv_id("hop"),
                                                 "he_so": 12}, headers=h)
    assert r.status_code == 201, r.text
