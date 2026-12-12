"""Chữ mờ gợi ý tỷ lệ ở ô "1 thùng = ? kg" của form lập đơn mua (spec 2026-12-12 §2): lần mua gần nhất của
cùng vật tư, cùng đơn vị. Đi qua cả cửa đơn vị của một mặt hàng lẫn cửa nhiều mặt hàng (form dùng cửa này)."""
from __future__ import annotations

from tests.test_nhap_kho_quy_doi import _den_dot_giao
from tests.test_purchases_api import auth_headers, token  # noqa: F401


def test_ty_le_cu_cua_lan_mua_gan_nhat(client, auth_headers):
    vid, _, _ = _den_dot_giao(client, auth_headers, "ZZKEO-GY1", quy_doi=15)
    r = client.get(f"/api/vat-lieu-kho/mat-hang/vat_tu/{vid}/don-vi", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["ty_le_cu"] == {"thung": 15.0}
    r = client.get("/api/vat-lieu-kho/mat-hang/don-vi-lo", params={"cap": f"vat_tu:{vid}"}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["ty_le_cu"] == {"thung": 15.0}


def test_chua_mua_theo_thung_thi_khong_goi_y(client, auth_headers):
    from tests.test_mua_quy_doi import _vat_tu

    vid = _vat_tu("ZZKEO-GY2")
    r = client.get(f"/api/vat-lieu-kho/mat-hang/vat_tu/{vid}/don-vi", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["ty_le_cu"] == {}
