"""Hàng khách trả đang chờ kho nhập lại không còn lập được hóa đơn; kho từ chối nhận thì lập lại được."""
from __future__ import annotations

from app.repositories.phieu_giao_hang_repo import PhieuGiaoHangRepository

from tests.test_hoa_don_ban_api import ghi_chung_tu
from tests.phieu_giao_hang.test_g3_kho import (  # noqa: F401 — `h` là fixture
    GOC, _chuyen, _don, _ghi_so, _gui, _hai_don, _khach, _kho_huy, _nhap_tra, _tra, _xem, _xuat, _yc, h,
)


def _da_xuat(client, h, so: int = 10):
    kh = _khach()
    a, (la,) = _don(kh)
    p = _gui(client, h, kh, (a, la, so))
    _xuat(client, h, p, (a, so))
    return kh, a, la, p


def _ghi(client, h, kh, a, la, p, so: int, sohd: str):
    return ghi_chung_tu(client, h, kh, [(a, la, _chuyen(p, a).id, so)], so=sohd)


def _con_lap_duoc(client, h, kh: int) -> int:
    r = client.get("/api/hoa-don-ban/luot-chua-ghi", headers=h, params={"customer_id": kh})
    assert r.status_code == 200, r.text
    return sum(d["qty_con"] for l in r.json() for d in l["dong"])


def _ids(client, h, **loc) -> list[int]:
    r = client.get(GOC, headers=h, params={"moi_trang": 100, **loc})
    assert r.status_code == 200, r.text
    return [x["id"] for x in r.json()["items"]]


def _trong_hang_cho(client, h, kh: int) -> bool:
    return any(x["customer_id"] == kh for x in client.get("/api/hoa-don-ban/hang-cho", headers=h).json())


def test_tra_het_dang_cho_kho_thi_khong_lap_duoc_hoa_don_va_kho_nhap_duoc(client, h):
    kh, a, la, p = _da_xuat(client, h)
    assert _tra(client, h, p, a, 10).status_code == 200
    for so, sohd in ((10, "0007001"), (1, "0007002")):
        r = _ghi(client, h, kh, a, la, p, so, sohd)
        assert r.status_code == 422, r.text
        cau = r.json()["detail"]
        assert p["ma"] in cau and "chờ kho nhập lại 10" in cau, cau
    assert _con_lap_duoc(client, h, kh) == 0 and not _trong_hang_cho(client, h, kh)
    ra = _xem(client, h, p)
    assert ra["trang_thai_hien"] == "da_tra_hang" and ra["tong_quan"]["hoa_don"]["tien_con_lai"] == 0
    assert p["id"] not in _ids(client, h, tab="cho_hoa_don") + _ids(client, h, trang_thai="cho_hoa_don")
    assert p["id"] in _ids(client, h, trang_thai="da_tra_hang")
    r = _ghi_so(client, h, _nhap_tra(client, h, p, a, 10))
    assert r.status_code == 200, r.text


def test_kho_khong_nhan_thi_lap_hoa_don_lai_duoc(client, h):
    kh, a, la, p = _da_xuat(client, h)
    assert _tra(client, h, p, a, 10).status_code == 200
    _kho_huy(client, h, p, "NHAP")
    assert _con_lap_duoc(client, h, kh) == 10 and _trong_hang_cho(client, h, kh)
    assert _xem(client, h, p)["trang_thai_hien"] == "cho_hoa_don"
    assert p["id"] in _ids(client, h, tab="cho_hoa_don")
    r = _ghi(client, h, kh, a, la, p, 10, "0007003")
    assert r.status_code == 201, r.text


def test_tra_mot_phan_chi_lap_duoc_phan_con_lai(client, h):
    kh, a, la, p = _da_xuat(client, h)
    assert _tra(client, h, p, a, 4).status_code == 200
    r = _ghi(client, h, kh, a, la, p, 7, "0007004")
    assert r.status_code == 422 and "chờ kho nhập lại 4" in r.json()["detail"], r.text
    assert _con_lap_duoc(client, h, kh) == 6
    assert _ghi(client, h, kh, a, la, p, 6, "0007005").status_code == 201
    ra = _xem(client, h, p)
    assert ra["trang_thai_hien"] == "hoan_thanh"
    assert p["id"] in _ids(client, h, trang_thai="hoan_thanh")
    assert p["id"] not in _ids(client, h, trang_thai="hoa_don_mot_phan")
    assert _ghi_so(client, h, _nhap_tra(client, h, p, a, 4)).status_code == 200
    assert _xem(client, h, p)["trang_thai_hien"] == "hoan_thanh"


def test_thay_the_va_dieu_chinh_tang_cung_bi_chan(client, h):
    kh, a, la, p = _da_xuat(client, h)
    goc = _ghi(client, h, kh, a, la, p, 6, "0007006").json()
    assert _tra(client, h, p, a, 4).status_code == 200
    dong = {"kind": "hang", "order_id": a, "order_line_id": la, "delivery_trip_id": _chuyen(p, a).id}
    r = client.post("/api/hoa-don-ban/dieu-chinh", headers=h, json={
        "lines": [{"goc_line_id": goc["lines"][0]["id"], "qty": 1}]})
    assert r.status_code == 422, r.text
    r = client.post("/api/hoa-don-ban/thay-the", headers=h, json={
        "goc_ids": [goc["id"]], "lines": [{**dong, "qty": 7}]})
    assert r.status_code == 422 and p["ma"] in r.json()["detail"], r.text
    r = client.post("/api/hoa-don-ban/thay-the", headers=h, json={
        "goc_ids": [goc["id"]], "lines": [{**dong, "qty": 6}]})
    assert r.status_code == 201, r.text
    r = client.patch(f"/api/hoa-don-ban/{r.json()['id']}", headers=h, json={"lines": [{**dong, "qty": 7}]})
    assert r.status_code == 422 and p["ma"] in r.json()["detail"], r.text


def test_cum_ruot_bia_tra_het_thi_roi_cho_lap_hoa_don(client, h):
    kh = _khach()
    a, (ruot, bia) = _don(kh, ("Ruot", 100, "So tay"), ("Bia", 100, "So tay"))
    p = _gui(client, h, kh, (a, ruot, 10))
    _xuat(client, h, p, (a, 10))
    assert _tra(client, h, p, a, 4).status_code == 200
    assert _xem(client, h, p)["trang_thai_hien"] == "cho_hoa_don"
    assert p["id"] in _ids(client, h, trang_thai="cho_hoa_don")
    assert _tra(client, h, p, a, 6).status_code == 200
    assert _xem(client, h, p)["trang_thai_hien"] == "da_tra_hang"
    assert p["id"] in _ids(client, h, trang_thai="da_tra_hang")
    r = ghi_chung_tu(client, h, kh, [(a, bia, _chuyen(p, a).id, 1)], so="0007007")
    assert r.status_code == 422 and "chờ kho nhập lại 10" in r.json()["detail"], r.text


def test_so_tra_ngay_duoc_tru_phan_da_lap_hoa_don(client, h):
    kh, a, la, p = _da_xuat(client, h)
    assert _ghi(client, h, kh, a, la, p, 6, "0007008").status_code == 201
    (d,) = _xem(client, h, p)["dong"]
    assert (d["con_tra"], d["tra_ngay"], d["da_ghi"]) == (10, 4, 6)


def test_ghi_hoa_don_khoa_khach_truoc_khi_doc_so_cho_nhap(client, h, monkeypatch):
    """Cùng khóa dòng khách với đường khách trả hàng nên hai người bấm cùng lúc phải xếp hàng."""
    from app.repositories.hoa_don_ban_repo import HoaDonBanRepository

    kh, a, la, p = _da_xuat(client, h)
    thu_tu: list = []
    khoa, doc = PhieuGiaoHangRepository.khoa_khach, HoaDonBanRepository.da_ghi_theo_cap
    monkeypatch.setattr(PhieuGiaoHangRepository, "khoa_khach",
                        lambda self, k: (thu_tu.append(("khoa", k)), khoa(self, k))[1])
    monkeypatch.setattr(HoaDonBanRepository, "da_ghi_theo_cap",
                        lambda self, *x, **y: (thu_tu.append(("doc",)), doc(self, *x, **y))[1])
    assert _ghi(client, h, kh, a, la, p, 2, "0007009").status_code == 201
    assert thu_tu[0] == ("khoa", kh), thu_tu[:3]
    ra = _xem(client, h, p)
    thu_tu.clear()
    r = client.post(f"{GOC}/{p['id']}/tra-hang", headers=h,
                    json={"ban": ra["ban_sua"], "dong": [{"dong_id": ra["dong"][0]["id"], "so_luong": 2}]})
    assert r.status_code == 200, r.text
    assert thu_tu[0] == ("khoa", kh), thu_tu[:3]


def test_nguon_cua_de_nghi_kho_chi_gom_don_co_dong_trong_do(client, h):
    _kh, (a, _la), (b, _lb), p = _hai_don(client, h)
    _xuat(client, h, p, (a, 10), (b, 10))
    assert _tra(client, h, p, a, 3).status_code == 200
    ten = {d["order_id"]: d["order_no"] for d in p["dong"]}

    def nguon(loai: str) -> list[str]:
        r = client.get(f"/api/kho/de-nghi/{_yc(p, loai).id}", headers=h)
        assert r.status_code == 200, r.text
        return r.json()["giao_don_mas"]

    assert nguon("NHAP") == [ten[a]]
    assert nguon("XUAT") == [ten[a], ten[b]]
