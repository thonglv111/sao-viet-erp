"""Phiếu nhập kho dòng sóng giá m² giữ tiền thật (spec 2026-12-12-quy-doi-don-vi-mua-hang §4).

2.100 tờ 520 × 1015 mm, 4.820 đ/m²: tiền đơn 5.342.392. Đơn giá dòng phiếu chỉ là số nguyên (2.544 đ/tờ) nên
2.544 × 2.100 = 5.342.400 lệch 8 đồng; sau ghi sổ phiếu, giá vốn phiếu và Báo cáo kho phải đọc giá lô (đủ lẻ).
"""
from __future__ import annotations

from datetime import date

from tests.test_kho_de_nghi import _login, _setup
from tests.test_mua_gia_m2 import TIEN, _don_song
from tests.test_nhap_kho_quy_doi import BASE, _ghi_so, _lap_phieu, _yeu_cau_cua_dot
from tests.test_payables_api import _da_mua, _dong_dau_tien, _ghi_dot, _headers


def test_ghi_so_phieu_nhap_song_gia_von_va_bao_cao_khop_tien_don(client):
    h = _headers(client)
    _, don = _don_song(client, h, "Sóng B nhập kho")
    _da_mua(client, h, don["id"])
    d = _ghi_dot(client, h, don["id"], lines=[{"purchase_request_line_id": _dong_dau_tien(don), "quantity": 2100}])
    dot_id = d["deliveries"][-1]["id"]
    kho_id, _ = _setup(client)
    _, r = _lap_phieu(client, kho_id, _yeu_cau_cua_dot(dot_id))
    assert r.status_code == 201, r.text
    _ghi_so(client, r.json()["id"])

    tk = _login(client, "t_thukho")
    ct = client.get(f"{BASE}/phieu/{r.json()['id']}", headers=h)
    assert ct.status_code == 200, ct.text
    ph = ct.json()
    assert ph["gia_von"] == TIEN, ph["gia_von"]
    assert sum(ln["thanh_tien"] for ln in ph["lines"]) == TIEN

    rep = client.get(f"{BASE}/bao-cao/dong", headers=h, params={"size": 100})
    if rep.status_code == 200:
        dong = [x for x in rep.json().get("items", []) if x.get("so_ct") == ph["ma"]]
        assert dong and dong[0]["thanh_tien"] == TIEN, dong

    # Tab Tổng hợp (N-X-T) và Excel của nó đi đường khác `/bao-cao/dong`: cũng phải ra tiền thật.
    hom_nay = date.today().isoformat()
    nxt = client.get(f"{BASE}/bao-cao/nxt", headers=h, params={"tu": hom_nay, "den": hom_nay})
    assert nxt.status_code == 200, nxt.text
    song = [x for x in nxt.json()["items"] if x["nhap_sl"] == 2100]
    assert song and song[0]["nhap_gt"] == TIEN, song
    assert round(song[0]["don_gia_bq"]) == round(TIEN / 2100)
