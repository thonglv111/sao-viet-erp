"""Thêm đơn vị chuyển đổi NGAY TỪ Ô ĐVT của đơn mua (spec 2026-12-15-quy-doi-don-vi-kieu-misa §2 luật 5 6, §6).

`POST /api/vat-lieu-kho/mat-hang/vat_tu/{id}/don-vi-chuyen-doi {don_vi, ty_le}` ghi một dòng vào bảng của mặt
hàng, qua đúng bộ kiểm của danh mục, có nhật ký, trả danh sách đơn vị nạp lại. Thay hành vi cũ "lưu đơn tự gom
đơn vị vào Đơn vị thêm" (mg 0522).
"""
from __future__ import annotations

from tests.test_danh_muc_http_contract import _admin
from tests.test_mat_hang_nhieu_don_vi import GIAY, _don_vi, _tao_vt
from tests.test_purchases_api import _buyer_token


def _url(vid: int, loai: str = "vat_tu") -> str:
    return f"/api/vat-lieu-kho/mat-hang/{loai}/{vid}/don-vi-chuyen-doi"


def test_them_tai_cho_ghi_danh_muc_va_nhat_ky(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZKEO1")
    r = client.post(_url(vt["id"]), json={"don_vi": "thùng", "ty_le": 20}, headers=h)
    assert r.status_code == 200, r.text
    ds = {d["ma"]: d for d in r.json()["ds"]}
    assert ds["thung"]["he_so_ve_goc"] == 20 and ds["thung"]["ty_le_danh_muc"] == 20, ds["thung"]
    row = client.get(f"/api/vat-lieu-kho/vat-tu-in-an/{vt['id']}", headers=h).json()
    assert row["don_vi_them"] == ["thung"] and row["ty_le_them"] == {"thung": 20.0}
    nk = client.get(f"/api/nhat-ky-danh-muc/vat_tu/{vt['id']}", headers=h)
    assert nk.status_code == 200 and "1 thùng = 20 kg" in nk.text, nk.text


def test_dong_da_co_don_vi_chua_ty_le_thi_dien_ty_le(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZKEO1B", don_vi_them=["thung"])
    r = client.post(_url(vt["id"]), json={"don_vi": "thung", "ty_le": 15}, headers=h)
    assert r.status_code == 200, r.text
    row = client.get(f"/api/vat-lieu-kho/vat-tu-in-an/{vt['id']}", headers=h).json()
    assert row["don_vi_them"] == ["thung"] and row["ty_le_them"] == {"thung": 15.0}


def test_them_lan_hai_tra_409(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZKEO2")
    assert client.post(_url(vt["id"]), json={"don_vi": "thung", "ty_le": 20}, headers=h).status_code == 200
    r = client.post(_url(vt["id"]), json={"don_vi": "thung", "ty_le": 25}, headers=h)
    assert r.status_code == 409 and "đã có tỷ lệ 20" in r.text, r.text
    row = client.get(f"/api/vat-lieu-kho/vat-tu-in-an/{vt['id']}", headers=h).json()
    assert row["ty_le_them"] == {"thung": 20.0}              # người sau không đè người trước


def test_khong_quyen_sua_danh_muc_bi_403(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZKEO3")
    mua = {"Authorization": f"Bearer {_buyer_token()}"}
    r = client.post(_url(vt["id"]), json={"don_vi": "thung", "ty_le": 20}, headers=mua)
    assert r.status_code == 403, r.text
    row = client.get(f"/api/vat-lieu-kho/vat-tu-in-an/{vt['id']}", headers=h).json()
    assert not row["don_vi_them"]


def test_cung_nhom_bi_422(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZKEO4")
    r = client.post(_url(vt["id"]), json={"don_vi": "tan", "ty_le": 1000}, headers=h)
    assert r.status_code == 422 and "đã đổi được sang “kg”" in r.text, r.text


def test_ty_le_khong_duong_va_giay_bi_chan(client):
    h = _admin(client)
    _don_vi()
    vt = _tao_vt(client, h, ma="ZZKEO5")
    assert client.post(_url(vt["id"]), json={"don_vi": "thung", "ty_le": 0}, headers=h).status_code == 422
    g = client.post(GIAY, json={"ma": "ZZG5", "ten": "Giấy ZZ", "gsm": 150}, headers=h).json()
    r = client.post(_url(g["id"], "giay"), json={"don_vi": "thung", "ty_le": 5}, headers=h)
    assert r.status_code == 422 and "Giấy" in r.text, r.text
