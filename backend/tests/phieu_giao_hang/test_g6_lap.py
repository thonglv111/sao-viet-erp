"""G6 bước 1: số liệu máy chủ đưa cho màn Phiếu mới (khách, nơi nhận, mã hàng, tồn dùng chung, kho)."""
from __future__ import annotations

from app.db import SessionLocal
from app.models.customer import Customer

from tests.phieu_giao_hang.test_g2_lap_xac_nhan import GOC, _de_nghi, _don, _hang_don, _khach, _lap, _xac_nhan, h  # noqa: F401
from tests.test_bao_gia_thuong_mai import _nguoi


def test_don_lay_duoc_kem_khach_va_noi_nhan_va_tim_theo_ten_khach(client, h):
    kh = _khach("Dong Tien")
    with SessionLocal() as db:
        k = db.get(Customer, kh)
        k.tax_code, k.address = "0312345678", "Lo C7 Tan Binh"
        db.commit()
    _don(kh)
    _don(_khach("Khac"))
    (d,) = client.get(f"{GOC}/don-lay-duoc", headers=h, params={"q": "dong ti"}).json()["items"]
    assert (d["khach_ma_so_thue"], d["khach_dia_chi"]) == ("0312345678", "Lo C7 Tan Binh")
    assert (d["dia_chi_giao"], d["nguoi_nhan"], d["sdt_nguoi_nhan"]) == ("12 Le Loi", "Chi Lan", None)


def test_hai_don_cung_mot_ma_hang_chung_mot_so_ton(client, h):
    kh = _khach()
    a, _ = _don(kh, ("Hop chung", 100, None), ton=60)
    b, _ = _don(kh, ("Hop chung", 40, None), nap=False)
    x, y = _hang_don(client, h, a, b)
    assert x["ton_khoa"] == y["ton_khoa"]
    assert (x["ton_kha_dung"], y["ton_kha_dung"], x["he_so"], y["he_so"]) == (60, 60, 1, 1)
    assert x["ma_hang"] and x["ma_hang"] == y["ma_hang"]


def test_kho_xuat_cho_hai_loai_don(client, h):
    r = client.get(f"{GOC}/kho-xuat", headers=h)
    assert r.status_code == 200, r.text
    assert [k["ten"] for k in r.json()["san_xuat"]] == ["Kho thành phẩm"]
    assert isinstance(r.json()["thuong_mai"], list)
    assert client.get(f"{GOC}/kho-xuat", headers=_nguoi("khongquyen", {})).status_code == 403


def test_dong_de_nghi_kho_ghi_so_don_cua_no(client, h):
    kh = _khach()
    a, la = _don(kh, ("Hop chung", 100, None), ton=60)
    b, lb = _don(kh, ("Hop chung", 40, None), nap=False)
    p = _lap(client, h, kh, (a, la[0], 50), (b, lb[0], 10))
    assert _xac_nhan(client, h, p).status_code == 200
    (req,) = _de_nghi(p["id"])
    r = client.get(f"/api/kho/de-nghi/{req.id}", headers=h)
    assert r.status_code == 200, r.text
    so = {x["order_id"]: x["order_no"] for x in p["dong"]}
    assert [(ln["sl_de_nghi"], ln["don_ban_ma"]) for ln in r.json()["lines"]] == [(50, so[a]), (10, so[b])]


def test_hang_cua_don_kem_noi_giao_cua_tung_don(client, h):
    kh = _khach()
    a, _la = _don(kh, ("Hop", 10, None))
    (dong,) = _hang_don(client, h, a)
    assert dong["dia_chi_giao"] and {"nguoi_nhan", "sdt_nguoi_nhan"} <= set(dong)
