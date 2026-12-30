"""G5 Phiếu giao hàng: số máy chủ trả thêm cho màn danh sách và ngăn xem phiếu."""
from __future__ import annotations

from datetime import date, timedelta
from io import BytesIO

from openpyxl import load_workbook

from tests.phieu_giao_hang.test_g2_lap_xac_nhan import (  # noqa: F401 — `h` là fixture
    GOC, _don, _khach, _lap, _nguoi, _xac_nhan, h,
)
from tests.phieu_giao_hang.test_g3_kho import _gui, _xem, _xuat
from tests.phieu_giao_hang.test_g4_doc import KHOA_TIEN, _dat, _ghi_hd, _mot


def test_bo_loc_chi_liet_khach_kho_nguoi_lap_trong_pham_vi(client, h):
    kh1, _o, _l, p1 = _mot(client, h)
    kh2, _o2, _l2, _p2 = _mot(client, h, gui=False)
    r = client.get(f"{GOC}/bo-loc", headers=h)
    assert r.status_code == 200, r.text
    ra = r.json()
    assert {x["id"] for x in ra["khach"]} == {kh1, kh2}
    assert [x["id"] for x in ra["kho"]] == [p1["kho_id"]] and ra["kho"][0]["ten"]
    assert len(ra["nguoi_lap"]) == 1 and ra["nguoi_lap"][0]["ten"]


def test_chi_tiet_co_lo_so_giao_da_lap_hoa_don_va_dai_tong_quan(client, h):
    kh, o, lid, p = _mot(client, h)
    _xuat(client, h, p, (o, 10))
    _ghi_hd(client, h, kh, o, lid, 4, p, so="G50001")
    ra = _xem(client, h, p)
    d = ra["dong"][0]
    assert (d["so_giao"], d["da_ghi"]) == (10, 4)
    assert d["lo"] and all(isinstance(x, str) and x for x in d["lo"])
    assert "khach_ma_so_thue" in ra and "khach_dia_chi" in ra
    assert ra["orders"][0]["thuong_mai"] is False
    tq = ra["tong_quan"]
    assert tq["so_mat_hang"] == 1
    assert (tq["hoa_don"]["tien_da_ghi"], tq["hoa_don"]["tien_con_lai"]) == (4000, 6000)
    assert [c["ma"] for c in tq["hoa_don"]["chung_tu"]] and tq["thu"] == {"da_thu": 0, "tong": 4000}


def test_chi_tiet_thieu_xem_tien_khong_co_so_tien_nao(client, h):
    kh, o, lid, p = _mot(client, h)
    _xuat(client, h, p, (o, 10))
    _ghi_hd(client, h, kh, o, lid, 4, p, so="G50002")
    h2 = _nguoi("g5_mu_tien", {"phieu_giao_hang": dict(can_read=True)})
    r = client.get(f"{GOC}/{p['id']}", headers=h2)
    assert r.status_code == 200, r.text
    ra = r.json()
    tq = ra["tong_quan"]
    assert "thu" not in tq and "tien_da_ghi" not in tq["hoa_don"] and "tien_con_lai" not in tq["hoa_don"]
    assert ra["dong"][0]["da_ghi"] == 4
    for khoa in KHOA_TIEN + ("da_thu", "tien_da_ghi", "tien_con_lai"):
        assert f'"{khoa}"' not in r.text, khoa


def test_tick_tung_mon_da_len_xe(client, h):
    _kh, o, _lid, p = _mot(client, h)
    dong = p["dong"][0]["id"]
    # Kho chưa xuất thì chưa có gì để lên xe.
    r = client.post(f"{GOC}/{p['id']}/len-xe", headers=h, json={"dong_id": dong, "len_xe": True})
    assert r.status_code == 400 and r.json()["detail"] == "Kho chưa xuất hàng của phiếu này nên chưa tick lên xe được."
    _xuat(client, h, p, (o, 10))
    r = client.post(f"{GOC}/{p['id']}/len-xe", headers=h, json={"dong_id": dong, "len_xe": True})
    assert r.status_code == 200, r.text
    assert r.json()["dong"][0]["gio_len_xe"] and r.json()["ban_sua"] == p["ban_sua"]
    r = client.post(f"{GOC}/{p['id']}/len-xe", headers=h, json={"dong_id": dong, "len_xe": False})
    assert r.json()["dong"][0]["gio_len_xe"] is None
    chi_xem = _nguoi("g5_chi_xem", {"phieu_giao_hang": dict(can_read=True)})
    r = client.post(f"{GOC}/{p['id']}/len-xe", headers=chi_xem, json={"dong_id": dong, "len_xe": True})
    assert r.status_code == 403, r.text


def _ba_phieu_khac_tien(client, h) -> list[dict]:
    """Ba phiếu nháp số lượng 3, 9, 1 ⇒ tạm tính 3.000, 9.000, 1.000."""
    ra = []
    for sl in (3, 9, 1):
        kh = _khach(f"Sap {sl}")
        o, (lid,) = _don(kh, ("Hop", 10, None))
        ra.append(_lap(client, h, kh, (o, lid, sl)))
    return ra


def _ids(client, headers, **params) -> list[int]:
    r = client.get(GOC, headers=headers, params=params)
    assert r.status_code == 200, r.text
    return [d["id"] for d in r.json()["items"]]


def test_sap_xep_o_may_chu_theo_so_tam_tinh_trang_thai_ngay_giao(client, h):
    a, b, c = _ba_phieu_khac_tien(client, h)
    assert _ids(client, h, sap_xep="ma", chieu="asc") == [a["id"], b["id"], c["id"]]
    assert _ids(client, h, sap_xep="ma", chieu="desc") == [c["id"], b["id"], a["id"]]
    assert _ids(client, h, sap_xep="tam_tinh", chieu="desc") == [b["id"], a["id"], c["id"]]
    # Phân trang cắt SAU khi sắp.
    assert _ids(client, h, sap_xep="tam_tinh", chieu="asc", moi_trang=1, trang=2) == [a["id"]]
    _xac_nhan(client, h, b)  # b rời Nháp ⇒ đứng sau khi sắp theo thứ tự việc
    assert _ids(client, h, sap_xep="trang_thai", chieu="asc")[-1] == b["id"]
    _dat(a["id"], ngay_giao=date.today() - timedelta(days=2))
    assert _ids(client, h, sap_xep="ngay_giao", chieu="asc")[0] == a["id"]
    assert client.get(GOC, headers=h, params={"sap_xep": "khach"}).status_code == 422


def test_thieu_xem_tien_thi_bo_qua_sap_theo_tam_tinh(client, h):
    _ba_phieu_khac_tien(client, h)
    mu = _nguoi("g5_mu_sap", {"phieu_giao_hang": dict(can_read=True)})
    mac_dinh = _ids(client, mu)
    for chieu in ("asc", "desc"):
        r = client.get(GOC, headers=mu, params={"sap_xep": "tam_tinh", "chieu": chieu})
        assert [d["id"] for d in r.json()["items"]] == mac_dinh
        assert '"tam_tinh"' not in r.text


def test_excel_chi_ra_phieu_da_tick_va_khong_lo_tien(client, h):
    a, b, c = _ba_phieu_khac_tien(client, h)
    mu = _nguoi("g5_mu_excel", {"phieu_giao_hang": dict(can_read=True)})

    def cot_so(headers, params):
        r = client.get(f"{GOC}/xuat-excel", headers=headers, params=params)
        assert r.status_code == 200, r.text
        return [list(d) for d in load_workbook(BytesIO(r.content)).active.iter_rows(values_only=True)]

    # Đã tick thì ra đúng các phiếu đó, không theo bộ lọc đang đặt.
    tick = cot_so(h, [("ids", a["id"]), ("ids", c["id"]), ("q", "khong-co-gi")])
    assert {d[0] for d in tick[1:]} == {a["ma"], c["ma"]}
    khong = cot_so(mu, [("ids", a["id"]), ("sap_xep", "tam_tinh")])
    assert "Tạm tính chưa thuế" not in khong[0] and 3000 not in khong[1]


def test_nhat_ky_va_tim_kiem_khong_lo_tien_khi_thieu_xem_tien(client, h):
    kh, o, lid, p = _mot(client, h)
    _xuat(client, h, p, (o, 10))
    _ghi_hd(client, h, kh, o, lid, 10, p, so="G50003")
    mu = _nguoi("g5_mu_nk", {"phieu_giao_hang": dict(can_read=True)})
    nk = client.get(f"{GOC}/{p['id']}/nhat-ky", headers=mu)
    assert nk.status_code == 200, nk.text
    so = client.get(f"{GOC}/{p['id']}/so-kho", headers=mu)
    for chu in ("10000", "10.000", "10,000", "don_gia", "thanh_tien"):
        assert chu not in nk.text and chu not in so.text, chu
    assert _ids(client, mu, q="10000") == []
    r = client.get(f"{GOC}/{p['id']}/du-lieu-in", headers=mu)
    assert r.status_code == 200 and '"thanh_tien"' not in r.text and '"tien_vat"' not in r.text
