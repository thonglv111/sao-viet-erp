"""Đơn thương mại xuất ngay: địa chỉ giao gõ ở trang đơn, ghi lên đơn và lên phiếu."""
from __future__ import annotations

from datetime import date

import pytest

from app.config import settings
from app.db import SessionLocal
from app.models.order import Order
from app.models.phieu_giao_hang import PhieuGiaoHang
from tests.test_don_thuong_mai import _admin, _hang, _khach
from tests.thong_bao_helpers import dang_nhap, tao_nguoi
from tests.test_giao_hang_hp import _nguoi_giao
from tests.test_luot_xuat_thuong_mai import _kho, _nhap

GOC = "/api/thuong-mai"
_CAU = "Gõ địa chỉ giao."


@pytest.fixture
def hp(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai,giao_hang_hp")


def _ban(client, h, ma: str) -> dict:
    hid, dv = _hang(client, h, f"TM-{ma}", gia=1000)
    kho = _kho(client, h, f"Kho {ma}")
    _nhap(client, h, kho, hid, dv, 50, 500)
    khach = _khach(client, h, f"Khách {ma}")
    return {"khach": khach, "kho": kho, "than": {"customer_id": khach, "lines": [{"hang_id": hid, "dvt": dv, "qty": 2}]}}


def _xuat(b: dict, pt: dict | None, **them) -> dict:
    return {**b["than"], "xuat": {"kho_id": b["kho"], "ghi_so": False, **({"phuong_thuc": pt} if pt else {})}, **them}


def _so_don() -> int:
    with SessionLocal() as db:
        return db.query(Order).count()


def test_dia_chi_mac_dinh_cua_khach_va_xuat_ngay_giao_noi_bo(client, hp):
    h = _admin(client)
    b = _ban(client, h, "DC1")
    r = client.post(f"/api/customers/{b['khach']}/addresses", headers=h,
                    json={"label": "Kho", "address": "5 Nguyen Hue", "is_default": True})
    assert r.status_code == 201, r.text
    r = client.get(f"{GOC}/noi-giao", headers=h, params={"customer_id": b["khach"]})
    assert r.json() == {"dia_chi": "5 Nguyen Hue"}
    lh = client.post(f"/api/customers/{b['khach']}/contacts", headers=h,
                     json={"name": "Chi Lan", "phone": "0901"}).json()["id"]
    r = client.post(f"{GOC}/ban-nhanh", headers=h, json=_xuat(
        b, {"loai": "noi_bo", "nguoi_giao_id": _nguoi_giao("DC1")}, dia_chi_giao="5 Nguyen Hue", contact_id=lh))
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        p = db.query(PhieuGiaoHang).one()
        o = db.get(Order, r.json()["id"])
        assert (p.dia_chi, p.nguoi_nhan, p.sdt_nguoi_nhan) == ("5 Nguyen Hue", "Chi Lan", "0901")
        assert (o.delivery_address, o.delivery_contact_name) == ("5 Nguyen Hue", "Chi Lan")


@pytest.mark.parametrize("cach", ["noi_bo", "dich_vu"])
def test_thieu_dia_chi_thi_chan_truoc_khi_co_don(client, hp, cach):
    h = _admin(client)
    b = _ban(client, h, f"DC-{cach}")
    pt = {"loai": "noi_bo", "nguoi_giao_id": _nguoi_giao("DC2")} if cach == "noi_bo" else {
        "loai": "dich_vu", "tien_cuoc": 1000,
        "don_vi_vc_id": client.post("/api/giao-hang-hp/don-vi-van-chuyen", headers=h, json={"ten": "VC"}).json()["id"]}
    truoc = _so_don()
    r = client.post(f"{GOC}/ban-nhanh", headers=h, json=_xuat(b, pt, dia_chi_giao="  "))
    assert (r.status_code, r.json()["detail"]) == (400, _CAU)
    assert _so_don() == truoc


def test_khong_can_giao_thi_khong_doi_dia_chi(client, hp):
    h = _admin(client)
    b = _ban(client, h, "DC3")
    r = client.post(f"{GOC}/ban-nhanh", headers=h, json=_xuat(b, {"loai": "khong_giao"}))
    assert r.status_code == 201, r.text


def test_luu_nhap_giu_dia_chi_roi_chot_tren_chinh_don_do(client, hp):
    h = _admin(client)
    b = _ban(client, h, "DC4")
    oid = client.post(f"{GOC}/don", headers=h, json={**b["than"], "dia_chi_giao": "7 Le Loi"}).json()["id"]
    assert client.get(f"/api/orders/{oid}", headers=h).json()["delivery_address"] == "7 Le Loi"
    r = client.put(f"{GOC}/don/{oid}", headers=h, json={**b["than"], "dia_chi_giao": "9 Le Loi"})
    assert r.json()["delivery_address"] == "9 Le Loi"
    # Không gửi ô (đang ẩn) thì giữ địa chỉ cũ, và địa chỉ đã lưu đủ cho giao nội bộ.
    r = client.post(f"{GOC}/don/{oid}/ban-nhanh", headers=h,
                    json=_xuat(b, {"loai": "noi_bo", "nguoi_giao_id": _nguoi_giao("DC4")}))
    assert r.status_code == 200, r.text
    assert r.json()["delivery_address"] == "9 Le Loi"


def test_don_cu_khong_dia_chi_lap_phieu_tu_don_go_dia_chi_tren_phieu(client, hp):
    h = _admin(client)
    b = _ban(client, h, "DC6")
    r = client.post(f"{GOC}/ban-nhanh", headers=h, json=b["than"])  # xuất sau
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["delivery_address"] is None
    p = client.post("/api/phieu-giao-hang", headers=h, json={
        "customer_id": b["khach"], "ngay_giao": date.today().isoformat(), "kho_id": b["kho"], "dia_chi": "3 Hai Ba Trung",
        "phuong_thuc": {"loai": "noi_bo", "nguoi_giao_id": _nguoi_giao("DC6")},
        "dong": [{"order_id": d["id"], "order_line_id": d["lines"][0]["id"], "so_luong": 2}]})
    assert p.status_code == 201, p.text
    r = client.post(f"/api/phieu-giao-hang/{p.json()['id']}/xac-nhan", headers=h, json={"ban": p.json()["ban_sua"]})
    assert r.status_code == 200, r.text


def test_ban_khong_ghi_cach_giao_thi_don_thuong_mai_khong_doi_dia_chi(client, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")
    h = _admin(client)
    b = _ban(client, h, "DC5")
    r = client.post(f"{GOC}/ban-nhanh", headers=h, json=_xuat(b, None))
    assert r.status_code == 201, r.text


def test_sua_don_doi_khach_thi_bo_dia_chi_khach_cu(client, hp):
    h = _admin(client)
    b = _ban(client, h, "DC7")
    oid = client.post(f"{GOC}/don", headers=h, json={**b["than"], "dia_chi_giao": "7 Le Loi"}).json()["id"]
    r = client.put(f"{GOC}/don/{oid}", headers=h, json={**b["than"], "customer_id": _khach(client, h, "Khách khác DC7")})
    assert r.status_code == 200, r.text
    assert r.json()["delivery_address"] is None


def test_sua_don_khong_doi_nguoi_nhan_thi_giu_so_dang_co(client, hp):
    h = _admin(client)
    b = _ban(client, h, "DC8")
    oid = client.post(f"{GOC}/don", headers=h, json=b["than"]).json()["id"]
    with SessionLocal() as db:
        o = db.get(Order, oid)
        o.delivery_contact_name, o.delivery_contact_phone = "Bac Ba", "0988"
        db.commit()
    r = client.put(f"{GOC}/don/{oid}", headers=h, json={**b["than"], "dia_chi_giao": "1 Tran Phu", "contact_id": None})
    assert (r.json()["delivery_contact_name"], r.json()["delivery_contact_phone"]) == ("Bac Ba", "0988")
    # Đổi khách: số của khách cũ không còn đúng.
    r = client.put(f"{GOC}/don/{oid}", headers=h, json={**b["than"], "customer_id": _khach(client, h, "Khách khác DC8")})
    assert (r.json()["delivery_contact_name"], r.json()["delivery_contact_phone"]) == (None, None)


def test_doi_nguoi_nhan_thi_doi_theo(client, hp):
    h = _admin(client)
    b = _ban(client, h, "DC9")
    lh = [client.post(f"/api/customers/{b['khach']}/contacts", headers=h, json={"name": n, "phone": p}).json()["id"]
          for n, p in (("Chi Mot", "01"), ("Anh Hai", "02"))]
    oid = client.post(f"{GOC}/don", headers=h, json={**b["than"], "contact_id": lh[0]}).json()["id"]
    r = client.put(f"{GOC}/don/{oid}", headers=h, json={**b["than"], "contact_id": lh[1]})
    assert (r.json()["delivery_contact_name"], r.json()["delivery_contact_phone"]) == ("Anh Hai", "02")
    r = client.put(f"{GOC}/don/{oid}", headers=h, json={**b["than"], "contact_id": None})
    assert r.json()["delivery_contact_name"] is None


def test_noi_giao_theo_pham_vi_xem_khach(client, hp):
    h = _admin(client)
    khach = _khach(client, h, "Khách của admin DC10")
    xem = {"can_read": True, "scope": "own"}
    tao = {"can_read": True, "can_create": True, "scope": "all"}
    tao_nguoi("sale_ngoai", {"don_ban_thuong_mai": tao, "khach_hang": xem})
    tao_nguoi("sale_khong_xem", {"don_ban_thuong_mai": tao})
    goi = lambda ai: client.get(f"{GOC}/noi-giao", headers=ai, params={"customer_id": khach}).status_code
    assert goi(dang_nhap(client, "sale_ngoai")) == 404
    assert goi(dang_nhap(client, "sale_khong_xem")) == 403
    assert goi(h) == 200


def test_luot_xuat_sinh_tu_phieu_giao_tra_so_phieu(client, hp):
    h = _admin(client)
    b = _ban(client, h, "DC11")
    r = client.post(f"{GOC}/ban-nhanh", headers=h, json=_xuat(b, {"loai": "khong_giao"}))
    assert r.status_code == 201, r.text
    luot = client.get(f"{GOC}/don/{r.json()['id']}/xuat", headers=h).json()["luot"]
    with SessionLocal() as db:
        p = db.query(PhieuGiaoHang).one()
        assert [(x["phieu_giao_hang_id"], x["phieu_giao_hang_ma"]) for x in luot] == [(p.id, p.ma)]
