"""G7 bước 1: khối Giao trên đơn, bỏ đường Xuất hàng cũ, đơn thương mại xuất ngay thì tự có phiếu."""
from __future__ import annotations

from datetime import date, datetime, timezone

from app.db import SessionLocal
from app.models.order import Order
from app.models.phieu_giao_hang import PhieuGiaoHang
from app.models.stock_request import StockRequest
from app.repositories.order_repo import OrderRepository

from tests.phieu_giao_hang.test_g2_lap_xac_nhan import GOC, _don, _khach, _lap, _xac_nhan, h  # noqa: F401
from tests.phieu_giao_hang.test_g3_kho import _xuat as _kho_xuat_phieu
from tests.test_bao_gia_thuong_mai import _nguoi
from tests.test_don_thuong_mai import _hang
from tests.test_giao_hang_api import _kho_xuat
from tests.test_luot_xuat_thuong_mai import _kho, _nhap
from tests.test_xuat_hang_don_ban import _chuyen, _xuat


def _tien_do(client, h, oid) -> dict:
    r = client.get(f"/api/orders/{oid}/tien-do", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_khoi_giao_liet_ke_moi_phieu_cua_don(client, h):
    kh = _khach()
    a, la = _don(kh, ("Hop", 100, None), ton=200)
    b, lb = _don(kh, ("Tui", 50, None), ton=50)
    cho = _lap(client, h, kh, (a, la[0], 30), (b, lb[0], 10))
    assert _xac_nhan(client, h, cho).status_code == 200
    nhap = _lap(client, h, kh, (a, la[0], 5))
    td = _tien_do(client, h, a)
    ds = td["phieu_giao"]
    assert [(p["ma"], p["trang_thai_hien"], [(d["order_line_id"], d["so_luong"]) for d in p["dong"]]) for p in ds] \
        == [(cho["ma"], "cho_kho", [(la[0], 30)]), (nhap["ma"], "nhap", [(la[0], 5)])]
    assert [y["phieu_giao_hang_id"] for y in td["yeu_cau"]] == [cho["id"]]
    assert "don_gia" not in str(ds) and "tien" not in str(ds)


def test_lan_xuat_cu_van_hien_va_tru_con_phai_giao(client, h):
    kh = _khach()
    a, la = _don(kh, ("Hop", 100, None), ton=200)
    cu = _xuat(client, h, a, la[0], 40)
    assert cu.status_code == 201, cu.text
    td = _tien_do(client, h, a)
    assert td["phieu_giao"] == [] and [y["phieu_giao_hang_id"] for y in td["yeu_cau"]] == [None]
    assert td["cum"][0]["con_phai_giao"] == 60
    _kho_xuat(client, h, _chuyen(cu.json()["request_code"]).id)
    assert _tien_do(client, h, a)["cum"][0]["da_giao"] == 40


def test_khong_con_duong_xuat_hang_cu(client, h):
    r = client.post("/api/giao-hang/xuat-hang", headers=h, json={
        "order_id": 1, "ngay_can_giao": date.today().isoformat(), "lines": []})
    assert r.status_code in (404, 405), r.text


def test_tat_giao_hang_hp_thi_khong_con_duong_xuat_hang_hp(client, h):
    kh = _khach()
    a, la = _don(kh, ("Hop", 100, None), ton=200)
    r = client.post("/api/giao-hang-hp/xuat-hang", headers=h, json={
        "order_id": a, "ngay_can_giao": date.today().isoformat(),
        "lines": [{"order_line_id": la[0], "qty": 10}], "phuong_thuc": {"loai": "khach_tu_lay"}})
    assert r.status_code == 404, r.text
    with SessionLocal() as db:
        assert db.query(StockRequest).count() == 0


def test_lay_dung_mot_don_de_chon_san(client, h):
    kh = _khach()
    a, _ = _don(kh, ("Hop", 100, None), ton=200)
    _don(kh, ("Tui", 50, None), ton=50)
    r = client.get(f"{GOC}/don-lay-duoc", headers=h, params={"order_id": a})
    assert r.status_code == 200, r.text
    assert [x["order_id"] for x in r.json()["items"]] == [a]


def test_kinh_doanh_khong_lap_duoc_phieu_va_don_het_nhap_chi_xem(client, h):
    kh = _khach()
    a, la = _don(kh, ("Hop", 100, None), ton=200)
    sale = _nguoi("g7-sale", {"don_hang_ban": dict(can_read=True, can_create=True, can_update=True),
                              "phieu_giao_hang": dict(can_read=True)})
    p = _lap(client, h, kh, (a, la[0], 10))
    than = {"customer_id": kh, "ngay_giao": date.today().isoformat(),
            "dong": [{"order_id": a, "order_line_id": la[0], "so_luong": 1}]}
    assert [client.post(GOC, headers=sale, json=than).status_code, _xac_nhan(client, sale, p).status_code,
            client.post(f"{GOC}/{p['id']}/huy", headers=sale, json={"ban": p["ban_sua"], "ly_do": "x"}).status_code,
            client.post(f"/api/orders/{a}/cancel", headers=sale,
                        json={"reason": "x", "fault": "khach"}).status_code] == [403, 403, 403, 403]
    r = client.put(f"/api/orders/{a}", headers=sale, json={"delivery_note": "đổi"})
    assert r.status_code == 409, r.text


def _ban_nhanh(client, h, khach, hid, dv, kho, *, qty, ghi_so):
    return client.post("/api/thuong-mai/ban-nhanh", headers=h, json={
        "customer_id": khach, "lines": [{"hang_id": hid, "dvt": dv, "qty": qty}],
        "xuat": {"kho_id": kho, "ghi_so": ghi_so}})


def _dem_de_nghi() -> int:
    with SessionLocal() as db:
        return db.query(StockRequest).count()


def test_don_thuong_mai_xuat_ngay_tu_co_phieu(client, h):
    hid, dv = _hang(client, h, "TM-G7A", gia=10000)
    kho = _kho(client, h, "Cua hang G7A")
    _nhap(client, h, kho, hid, dv, 5, 6000)
    r = _ban_nhanh(client, h, _khach("TM"), hid, dv, kho, qty=3, ghi_so=True)
    assert r.status_code == 201, r.text
    don = r.json()
    with SessionLocal() as db:
        p = db.query(PhieuGiaoHang).one()
        pid, ma, trang_thai = p.id, p.ma, p.trang_thai
    assert trang_thai == "da_gui_kho"
    ct = client.get(f"{GOC}/{pid}", headers=h).json()
    assert ct["ma"] == ma and ct["trang_thai_hien"] == "cho_hoa_don"
    assert [(d["order_id"], d["so_luong"], d["so_xuat"]) for d in ct["dong"]] == [(don["id"], 3, 3)]
    ton = client.post("/api/thuong-mai/ton", headers=h, json={
        "kho_id": kho, "lines": [{"hang_id": hid, "dvt": dv, "qty": 1}]}).json()
    assert ton == [{"hang_id": hid, "dvt": dv, "ton": 2}]


def test_thieu_ton_thi_khong_de_lai_de_nghi_treo(client, h):
    hid, dv = _hang(client, h, "TM-G7B", gia=10000)
    kho = _kho(client, h, "Cua hang G7B")
    _nhap(client, h, kho, hid, dv, 1, 6000)
    truoc = _dem_de_nghi()
    r = _ban_nhanh(client, h, _khach("TM"), hid, dv, kho, qty=3, ghi_so=False)
    assert r.status_code == 409, r.text
    ct = r.json()["detail"]
    # Giao diện nhận ra "đơn đã tạo" bằng loại, không đọc câu chữ.
    don = client.get(f"/api/orders/{ct['order_id']}", headers=h).json()
    assert ct["loai"] == "don_da_luu" and don["order_no"] == ct["ma_don"] and don["status"] == "ordered"
    assert "chỉ còn" in ct["message"] and ct["ma_don"] in ct["message"]
    with SessionLocal() as db:
        assert db.query(PhieuGiaoHang).count() == 0
    assert _dem_de_nghi() == truoc


_DOI_THEO_DON = {"id", "order_id", "order_no", "order_line_id", "order_line_ids", "khoa", "customer_id",
                 "created_at", "updated_at", "ordered_at", "code", "ma", "phieu_giao_hang_id", "phieu_giao",
                 "chuyen", "phieu_xuat_ma", "noi_nhan", "line_id", "hang_id", "tp_id", "khach_hang_id",
                 "khach_hang_ten", "customer_name", "ten_khach", "ghi_chu",
                 "khach_hang", "san_xuat_released_at", "giao_xuong_luc", "lich_su"}


def _bo_rieng(x):
    """Bỏ mã, id, giờ: phần còn lại là số và trạng thái hai đơn giống hệt nhau phải ra bằng nhau."""
    if isinstance(x, dict):
        return {k: _bo_rieng(v) for k, v in x.items() if k not in _DOI_THEO_DON}
    if isinstance(x, list):
        return [_bo_rieng(v) for v in x]
    return x


def _moi_cho_doc_da_giao(client, h, oid) -> dict:
    ds = client.get("/api/orders", headers=h, params={"size": 100}).json()["items"]
    theo_doi = client.get(f"/api/theo-doi-san-xuat/theo-don/{oid}", headers=h)
    assert theo_doi.status_code == 200, theo_doi.text
    with SessionLocal() as db:
        da = OrderRepository(db).da_giao_theo_dong_nhieu([oid])
    loc = []
    for trang_thai in ("ordered", "hoan_tat", "cho_coc"):
        r = client.get("/api/orders", headers=h, params={"size": 100, "status": trang_thai})
        assert r.status_code == 200, r.text
        loc.append(oid in [o["id"] for o in r.json()["items"]])
    return {"dong_danh_sach": _bo_rieng(next(o for o in ds if o["id"] == oid)), "tab_loc": loc,
            "tien_do": _bo_rieng(_tien_do(client, h, oid)), "theo_doi": _bo_rieng(theo_doi.json()),
            "bao_cao": sorted(da.values())}


def test_don_di_bang_phieu_ra_cung_so_voi_duong_cu(client, h):
    cu, lcu = _don(_khach("cu"), ("Hop", 100, None), ton=100)
    kh_moi = _khach("moi")
    moi, lmoi = _don(kh_moi, ("Hop", 100, None), ton=100)
    with SessionLocal() as db:  # đã giao xưởng ⇒ có mặt ở màn Theo dõi
        for oid in (cu, moi):
            db.get(Order, oid).san_xuat_released_at = datetime.now(timezone.utc)
        db.commit()
    for so in (40, 60):
        r = _xuat(client, h, cu, lcu[0], so)
        assert r.status_code == 201, r.text
        p = _lap(client, h, kh_moi, (moi, lmoi[0], so), dia_chi="12 Le Loi", nguoi_nhan="Chi Lan", sdt_nguoi_nhan="")
        assert _xac_nhan(client, h, p).status_code == 200
        # Chờ kho: hai đơn cùng "đang giữ".
        assert _moi_cho_doc_da_giao(client, h, cu) == _moi_cho_doc_da_giao(client, h, moi)
        _kho_xuat(client, h, _chuyen(r.json()["request_code"]).id)
        _kho_xuat_phieu(client, h, client.get(f"{GOC}/{p['id']}", headers=h).json(), (moi, so))
        a, b = _moi_cho_doc_da_giao(client, h, cu), _moi_cho_doc_da_giao(client, h, moi)
        assert a == b
    assert a["bao_cao"] == [100] and a["tien_do"]["cum"][0]["khach_nhan_du"] is True
