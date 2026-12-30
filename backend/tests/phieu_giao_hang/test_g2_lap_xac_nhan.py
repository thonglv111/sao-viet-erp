"""G2 Phiếu giao hàng: lập nháp, sửa, xác nhận (một đề nghị kho cho cả phiếu), hủy."""
from __future__ import annotations

from datetime import date, timedelta
from itertools import count

import pytest

from app.config import settings
from app.db import SessionLocal
from app.models.customer import Customer
from app.models.delivery import DeliveryRequest, DeliveryTrip
from app.models.order import STATUS_CANCELLED, STATUS_DRAFT, STATUS_ORDERED, Order, OrderLine
from app.models.phieu_giao_hang import PhieuGiaoHang
from app.models.stock_lot import StockLot
from app.models.stock_request import REQ_CANCELLED, StockRequest
from app.models.thuong_mai import LuotXuatThuongMai
from app.services.thanh_pham_khai_bao import cum_ban, khai_mot_dong

from tests.test_bao_gia_thuong_mai import _nguoi
from tests.test_don_thuong_mai import _hang
from tests.test_giao_hang_api import _admin, _kho_lap_phieu, _nap_ton
from tests.test_luot_xuat_thuong_mai import _don_chot, _kho, _nhap
from tests.test_xuat_hang_don_ban import _gan_ho_so_admin

GOC = "/api/phieu-giao-hang"
_SO = count(1)


@pytest.fixture
def h(client, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")
    _gan_ho_so_admin()
    return _admin(client)


def _khach(ten: str = "PGH") -> int:
    with SessionLocal() as db:
        k = Customer(code=f"KH-G2-{next(_SO)}", name=f"Khach {ten}")
        db.add(k)
        db.commit()
        return k.id


def _don(khach: int, *dong, ton: float | None = None, nap: bool = True, status: str = STATUS_ORDERED) -> tuple[int, list[int]]:
    """Đơn sản xuất. `dong` = (tên, số lượng, nhãn gộp)."""
    with SessionLocal() as db:
        o = Order(order_no=f"DH-G2-{next(_SO)}", customer_id=khach, status=status,
                  delivery_address="12 Le Loi", delivery_contact_name="Chi Lan")
        for ten, qty, nhom in dong or (("Hop", 100, None),):
            o.lines.append(OrderLine(description=ten, qty=qty, don_vi_tinh="hop", nhom=nhom,
                                     dvt_nhom="cuon" if nhom else None, line_total=qty * 1000,
                                     vat_pct_estimate=0))
        db.add(o)
        db.commit()
        oid, lids = o.id, [ln.id for ln in o.lines]
    if ton == 0:
        # Không nạp lô, chỉ đóng mã thành phẩm như lúc chốt đơn.
        with SessionLocal() as db:
            o = db.get(Order, oid)
            for c in cum_ban(o):
                khai_mot_dong(db, o, c.dong_dau)
            db.commit()
    elif nap:
        _nap_ton(oid, so=ton)
    return oid, lids


def _than(khach: int, *dong, **them) -> dict:
    """`dong` = (order_id, order_line_id, số)."""
    return {"customer_id": khach, "ngay_giao": date.today().isoformat(), "dia_chi": "99 Kho khach",
            "nguoi_nhan": "Anh Binh", "sdt_nguoi_nhan": "0900000000",
            "dong": [{"order_id": o, "order_line_id": l, "so_luong": s} for o, l, s in dong], **them}


def _lap(client, h, khach, *dong, **them) -> dict:
    r = client.post(GOC, headers=h, json=_than(khach, *dong, **them))
    assert r.status_code == 201, r.text
    return r.json()


def _xac_nhan(client, h, p: dict):
    return client.post(f"{GOC}/{p['id']}/xac-nhan", headers=h, json={"ban": p["ban_sua"]})


def _de_nghi(phieu_id: int) -> list[StockRequest]:
    with SessionLocal() as db:
        ds = db.query(StockRequest).filter(StockRequest.phieu_giao_hang_id == phieu_id).all()
        for y in ds:
            list(y.lines)
        db.expunge_all()
        return ds


def _dem_yc_giao() -> int:
    with SessionLocal() as db:
        return db.query(DeliveryRequest).count()


def _hang_don(client, h, *don) -> list[dict]:
    r = client.get(f"{GOC}/hang-cua-don", headers=h, params=[("order_ids", o) for o in don])
    assert r.status_code == 200, r.text
    return r.json()


def test_gop_ba_don_mot_de_nghi_va_nguoi_lap_do_may_chu(client, h):
    kh = _khach()
    don = [_don(kh, (ten, 100, None)) for ten in ("Hop A", "Hop B", "Hop C")]
    p = _lap(client, h, kh, *[(o, l[0], 10) for o, l in don], nguoi_lap_id=99999)
    assert (p["trang_thai"], p["ban_sua"]) == ("nhap", 1)
    assert p["ma"].startswith("PGH") and not _de_nghi(p["id"]) and _dem_yc_giao() == 0

    r = _xac_nhan(client, h, p)
    assert r.status_code == 200, r.text
    assert r.json()["trang_thai"] == "da_gui_kho"
    (yc,) = _de_nghi(p["id"])
    assert (yc.loai, yc.delivery_trip_id, float(sum(ln.sl_de_nghi for ln in yc.lines))) == ("XUAT", None, 30)
    assert sorted(ln.phieu_giao_hang_dong_id for ln in yc.lines) == sorted(d["id"] for d in p["dong"])
    with SessionLocal() as db:
        me = client.get("/api/auth/me", headers=h).json()["id"]
        row = db.get(PhieuGiaoHang, p["id"])
        assert (row.nguoi_lap_id, row.nguoi_xac_nhan_id) == (me, me)
        trips = db.query(DeliveryTrip).filter_by(phieu_giao_hang_id=p["id"]).all()
        assert [t.trang_thai for t in trips] == ["dang_chuan_bi"] * 3
        reqs = db.query(DeliveryRequest).filter_by(phieu_giao_hang_id=p["id"]).all()
        assert {(q.order_id, q.dia_chi, q.nguoi_nhan) for q in reqs} == {
            (o, "99 Kho khach", "Anh Binh") for o, _ in don}

    assert _xac_nhan(client, h, r.json()).status_code == 400
    assert _xac_nhan(client, h, p).status_code == 409
    assert len(_de_nghi(p["id"])) == 1 and _dem_yc_giao() == 3


def test_hai_don_cung_mat_hang_hai_dong_va_cong_lai_khong_vuot_ton(client, h):
    kh = _khach()
    a_o, (a_l,) = _don(kh, ("Hop chung", 100, None), ton=60)
    b_o, (b_l,) = _don(kh, ("Hop chung", 100, None), ton=0)
    p = _lap(client, h, kh, (a_o, a_l, 40), (b_o, b_l, 40))
    r = _xac_nhan(client, h, p)
    assert r.status_code == 400, r.text
    assert "20" in r.json()["detail"]
    assert _dem_yc_giao() == 0 and not _de_nghi(p["id"])

    r = client.put(f"{GOC}/{p['id']}", headers=h,
                   json={**_than(kh, (a_o, a_l, 40), (b_o, b_l, 20)), "ban": p["ban_sua"]})
    assert r.status_code == 200, r.text
    assert _xac_nhan(client, h, r.json()).status_code == 200
    (yc,) = _de_nghi(p["id"])
    assert len({(ln.hang_loai, ln.hang_id) for ln in yc.lines}) == 1
    assert sorted(float(ln.sl_de_nghi) for ln in yc.lines) == [20, 40]
    assert len({ln.phieu_giao_hang_dong_id for ln in yc.lines}) == 2


def test_phieu_sau_vuot_so_con_lai_bi_chan(client, h):
    kh = _khach()
    o, (l,) = _don(kh)
    p1, p2 = _lap(client, h, kh, (o, l, 60)), _lap(client, h, kh, (o, l, 60))
    assert _xac_nhan(client, h, p1).status_code == 200
    r = _xac_nhan(client, h, p2)
    assert r.status_code == 400 and "40" in r.json()["detail"], r.text
    assert not _de_nghi(p2["id"])


def test_nhap_khong_giu_hang_cho_duyet_thi_giu(client, h):
    kh = _khach()
    o, (l,) = _don(kh)
    cho = _lap(client, h, kh, (o, l, 60))
    (dong,) = _hang_don(client, h, o)
    assert (dong["con_phai_giao"], dong["giao_duoc"]) == (100, 100)
    with SessionLocal() as db:
        db.get(PhieuGiaoHang, cho["id"]).trang_thai = "cho_duyet"
        db.commit()
    (dong,) = _hang_don(client, h, o)
    assert (dong["con_phai_giao"], dong["giao_duoc"]) == (40, 40)
    r = _xac_nhan(client, h, _lap(client, h, kh, (o, l, 60)))
    assert r.status_code == 400 and "40" in r.json()["detail"], r.text


def test_cho_duyet_giu_ton_cua_don_khac_cung_mat_hang(client, h):
    kh = _khach()
    a_o, (a_l,) = _don(kh, ("Hop chung", 100, None), ton=100)
    b_o, (b_l,) = _don(kh, ("Hop chung", 100, None), ton=0)
    cho = _lap(client, h, kh, (a_o, a_l, 70))
    with SessionLocal() as db:
        db.get(PhieuGiaoHang, cho["id"]).trang_thai = "cho_duyet"
        db.commit()
    (dong,) = _hang_don(client, h, b_o)
    assert dong["giao_duoc"] == 30


def test_tu_choi_don_khac_khach_don_nhap_don_huy_don_thuong_mai_va_kho_khac(client, h):
    kh, khac = _khach(), _khach("khac")
    o, (l,) = _don(kh)
    cua_khac = _don(khac)
    nhap = _don(kh, status=STATUS_DRAFT)
    huy = _don(kh, status=STATUS_CANCELLED)
    hid, dv = _hang(client, h, "TM-G2T", gia=5000)
    tm = client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": kh, "lines": [{"hang_id": hid, "dvt": dv, "qty": 2}]}).json()
    assert client.post(f"/api/orders/{tm['id']}/confirm", headers=h).status_code == 200
    for oid, lid, chu in ((cua_khac[0], cua_khac[1][0], "khách"), (nhap[0], nhap[1][0], "chốt"),
                          (huy[0], huy[1][0], "hủy"), (tm["id"], tm["lines"][0]["id"], "thương mại")):
        r = client.post(GOC, headers=h, json=_than(kh, (o, l, 1), (oid, lid, 1)))
        assert r.status_code == 400, (chu, r.text)
        assert chu in r.json()["detail"], r.text
    r = client.post(GOC, headers=h, json=_than(kh, (o, l, 1), kho_id=_kho(client, h, "Kho G2 la")))
    assert r.status_code == 400 and "Kho thành phẩm" in r.json()["detail"], r.text

    # Đơn bị hủy SAU khi lập nháp ⇒ xác nhận bị từ chối.
    p = _lap(client, h, kh, (o, l, 1))
    with SessionLocal() as db:
        db.get(Order, o).status = STATUS_CANCELLED
        db.commit()
    assert _xac_nhan(client, h, p).status_code == 400


def test_luu_bang_ban_cu_bi_bao(client, h):
    kh = _khach()
    o, (l,) = _don(kh)
    p = _lap(client, h, kh, (o, l, 10))
    moi = client.put(f"{GOC}/{p['id']}", headers=h, json={**_than(kh, (o, l, 20)), "ban": 1})
    assert moi.status_code == 200 and moi.json()["ban_sua"] == 2, moi.text
    cu = client.put(f"{GOC}/{p['id']}", headers=h, json={**_than(kh, (o, l, 30)), "ban": 1})
    assert cu.status_code == 409, cu.text
    assert _xac_nhan(client, h, p).status_code == 409
    assert client.get(f"{GOC}/{p['id']}", headers=h).json()["dong"][0]["so_luong"] == 20


def test_thieu_o_xem_tien_khong_thay_so_tien(client, h):
    kh = _khach()
    o, (l,) = _don(kh)
    p = _lap(client, h, kh, (o, l, 10))
    assert p["dong"][0]["don_gia"] == 1000 and p["tam_tinh"] == 10_000
    assert _hang_don(client, h, o)[0]["don_gia"] == 1000
    mu = _nguoi("g2_mu_tien", {"phieu_giao_hang": dict(can_read=True, can_create=True, can_update=True)})
    tien = ("don_gia", "thanh_tien", "tam_tinh", "line_total")
    for r in (client.get(f"{GOC}/{p['id']}", headers=mu),
              client.get(f"{GOC}/hang-cua-don", headers=mu, params={"order_ids": o}),
              client.get(f"{GOC}/don-lay-duoc", headers=mu),
              client.put(f"{GOC}/{p['id']}", headers=mu, json={**_than(kh, (o, l, 10)), "ban": 1})):
        assert r.status_code == 200, r.text
        assert not [t for t in tien if t in r.text], r.text


def test_ruot_va_bia_la_mot_dong(client, h):
    kh = _khach()
    o, (ruot, bia) = _don(kh, ("Ruot", 50, "Sach"), ("Bia", 50, "Sach"))
    (dong,) = _hang_don(client, h, o)
    assert dong["order_line_id"] == ruot and dong["don_gia"] == 2000
    r = client.post(GOC, headers=h, json=_than(kh, (o, ruot, 50), (o, bia, 40)))
    assert r.status_code == 400, r.text
    p = _lap(client, h, kh, (o, ruot, 50), (o, bia, 50))
    assert [(d["order_line_id"], d["so_luong"]) for d in p["dong"]] == [(ruot, 50)]
    assert _xac_nhan(client, h, p).status_code == 200
    (yc,) = _de_nghi(p["id"])
    assert [(float(ln.sl_de_nghi), ln.phieu_giao_hang_dong_id) for ln in yc.lines] == [(50, p["dong"][0]["id"])]


def test_thieu_ton_bi_chan_ca_hai_loai_don(client, h):
    kh = _khach()
    o, (l,) = _don(kh, ton=5)
    r = _xac_nhan(client, h, _lap(client, h, kh, (o, l, 6)))
    assert r.status_code == 400 and "5" in r.json()["detail"], r.text

    hid, dv = _hang(client, h, "TM-G2", gia=5000)
    kho = _kho(client, h, "Kho G2")
    _nhap(client, h, kho, hid, dv, 7, 3000)
    a = _don_chot(client, h, hid, dv, qty=5, kh="KH G2 TM")
    khach = a["customer_id"]
    b = client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": khach, "lines": [{"hang_id": hid, "dvt": dv, "qty": 5}]}).json()
    assert client.post(f"/api/orders/{b['id']}/confirm", headers=h).status_code == 200
    al, bl = a["lines"][0]["id"], b["lines"][0]["id"]
    qua = _lap(client, h, khach, (a["id"], al, 5), (b["id"], bl, 3), kho_id=kho)
    r = _xac_nhan(client, h, qua)
    assert r.status_code == 400 and "7" in r.json()["detail"], r.text
    assert not _de_nghi(qua["id"])

    p = _lap(client, h, khach, (a["id"], al, 4), (b["id"], bl, 2), kho_id=kho)
    r = _xac_nhan(client, h, p)
    assert r.status_code == 200, r.text
    (yc,) = _de_nghi(p["id"])
    assert (yc.kho_id, yc.luot_xuat_tm_id, sorted(float(x.sl_de_nghi) for x in yc.lines)) == (kho, None, [2, 4])
    with SessionLocal() as db:
        luot = db.query(LuotXuatThuongMai).filter_by(phieu_giao_hang_id=p["id"]).all()
        assert len(luot) == 2 and {x.stock_request_id for x in luot} == {yc.id}
        assert sorted(d.stock_request_line_id for x in luot for d in x.dong) == sorted(x.id for x in yc.lines)
    # Lượt đang chờ kho giữ 6 trên 7 ⇒ phiếu sau chỉ còn 1.
    r = _xac_nhan(client, h, _lap(client, h, khach, (b["id"], bl, 2), kho_id=kho))
    assert r.status_code == 400 and "1" in r.json()["detail"], r.text


def test_huy_phieu_tra_hang_ve_don(client, h):
    kh = _khach()
    o, (l,) = _don(kh)
    nhap = _lap(client, h, kh, (o, l, 10))
    assert client.post(f"{GOC}/{nhap['id']}/huy", headers=h,
                       json={"ban": 1, "ly_do": " "}).status_code == 400
    r = client.post(f"{GOC}/{nhap['id']}/huy", headers=h, json={"ban": 1, "ly_do": "Lap nham"})
    assert r.status_code == 200 and r.json()["trang_thai"] == "da_huy", r.text

    p = _xac_nhan(client, h, _lap(client, h, kh, (o, l, 60))).json()
    r = client.post(f"{GOC}/{p['id']}/huy", headers=h, json={"ban": p["ban_sua"], "ly_do": "Khach hoan"})
    assert r.status_code == 200, r.text
    assert [y.trang_thai for y in _de_nghi(p["id"])] == [REQ_CANCELLED]
    assert _hang_don(client, h, o)[0]["con_phai_giao"] == 100
    with SessionLocal() as db:
        assert {t.trang_thai for t in db.query(DeliveryTrip).filter_by(phieu_giao_hang_id=p["id"])} == {"da_huy"}
        assert {q.trang_thai for q in db.query(DeliveryRequest).filter_by(phieu_giao_hang_id=p["id"])} == {"da_huy"}


def test_huy_bi_chan_khi_kho_da_lap_phieu(client, h):
    kh = _khach()
    o, (l,) = _don(kh)
    p = _xac_nhan(client, h, _lap(client, h, kh, (o, l, 60))).json()
    (yc,) = _de_nghi(p["id"])
    with SessionLocal() as db:
        lo = {x.id: db.query(StockLot).filter_by(hang_id=x.hang_id, kho_id=yc.kho_id).first().id for x in yc.lines}
    r = client.post("/api/kho/phieu", headers=h, json={
        "request_id": yc.id, "kho_id": yc.kho_id,
        "lines": [{"request_line_id": x.id, "so_luong": float(x.sl_de_nghi), "lot_id": lo[x.id]} for x in yc.lines]})
    assert r.status_code == 201, r.text
    r = client.post(f"{GOC}/{p['id']}/huy", headers=h, json={"ban": p["ban_sua"], "ly_do": "Khach hoan"})
    assert r.status_code == 400 and "phiếu xuất" in r.json()["detail"], r.text


def test_don_lay_duoc_va_huy_don_dang_co_phieu_nhap(client, h):
    kh = _khach()
    o, (l,) = _don(kh)
    nhap_o, _ = _don(kh, status=STATUS_DRAFT)
    r = client.get(f"{GOC}/don-lay-duoc", headers=h, params={"khach_id": kh})
    assert r.status_code == 200, r.text
    assert [d["order_id"] for d in r.json()["items"]] == [o]
    p = _lap(client, h, kh, (o, l, 10))
    r = client.post(f"/api/orders/{o}/cancel", headers=h, json={"reason": "Khach bo", "fault": "khach"})
    assert r.status_code == 409 and p["ma"] in r.json()["detail"], r.text


def test_thuong_mai_cho_duyet_cong_don_va_huy_tra_lai(client, h):
    hid, dv = _hang(client, h, "TM-G2H", gia=5000)
    kho = _kho(client, h, "Kho G2H")
    _nhap(client, h, kho, hid, dv, 10, 3000)
    a = _don_chot(client, h, hid, dv, qty=5, kh="KH G2H")
    kh, al = a["customer_id"], a["lines"][0]["id"]
    for _ in range(2):
        cho = _lap(client, h, kh, (a["id"], al, 2), kho_id=kho)
        with SessionLocal() as db:
            db.get(PhieuGiaoHang, cho["id"]).trang_thai = "cho_duyet"
            db.commit()
    (dong,) = _hang_don(client, h, a["id"])
    assert dong["con_phai_giao"] == 1

    p = _xac_nhan(client, h, _lap(client, h, kh, (a["id"], al, 1), kho_id=kho)).json()
    r = client.post(f"{GOC}/{p['id']}/huy", headers=h, json={"ban": p["ban_sua"], "ly_do": "Khach hoan"})
    assert r.status_code == 200, r.text
    assert [y.trang_thai for y in _de_nghi(p["id"])] == [REQ_CANCELLED]
    with SessionLocal() as db:
        assert [x.trang_thai for x in db.query(LuotXuatThuongMai).filter_by(phieu_giao_hang_id=p["id"])] == ["huy"]
    assert _hang_don(client, h, a["id"])[0]["con_phai_giao"] == 1
