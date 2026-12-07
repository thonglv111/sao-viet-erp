"""Ba lỗi làm sai công nợ của Hóa đơn bán (07/12/2026).

Luật: hàng đã tới tay khách thì luôn thành công nợ, đúng số lượng khách nhận.
1. Đơn đã giao hàng thì không huỷ được.
2. Kho sửa giảm số trên phiếu xuất đã ghi sổ thì số khách nhận giảm theo.
3. Điều chỉnh giảm không làm lần giao sau bị chặn ghi hóa đơn.
"""
from __future__ import annotations

import pytest

from app.config import settings
from app.db import SessionLocal
from app.models.delivery import DeliveryRequest, DeliveryTrip, DeliveryTripLine
from app.models.order import Order, OrderLine, STATUS_CANCELLED, STATUS_ORDERED
from app.models.stock_lot import StockLot
from app.models.stock_voucher import StockVoucher, StockVoucherLine
from app.models.thuong_mai import LuotXuatThuongMaiDong
from app.repositories.delivery_repo import DeliveryRepository
from tests.giao_hang_fixtures import giao_het
from tests.helpers_hoa_don_ban import ghi_chung_tu, khach_cua_don
from tests.test_don_thuong_mai import _admin, _hang
from tests.test_giao_hang_api import _don_da_chot, _kho_lap_phieu, _nap_ton
from tests.test_hoa_don_ban_api import _don, _khach
from tests.test_luot_xuat_thuong_mai import _don_chot, _kho, _nhap
from tests.test_xuat_hang_don_ban import _chuyen, _gan_ho_so_admin, _xuat


@pytest.fixture
def bat_tm(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")


@pytest.fixture
def tat_giao_hang(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")


def _huy(client, h, oid):
    return client.post(f"/api/orders/{oid}/cancel", headers=h, json={"reason": "Khách đổi ý", "fault": "khach"})


def _trang_thai(oid: int) -> str:
    with SessionLocal() as db:
        return db.get(Order, oid).status


def _hang_cho(client, h, oid) -> list[tuple[int, int]]:
    """[(dòng đơn, số còn phải ghi hóa đơn)] của đơn."""
    r = client.get("/api/hoa-don-ban/luot-chua-ghi", params={"customer_id": khach_cua_don(oid)}, headers=h)
    assert r.status_code == 200, r.text
    return [(d["order_line_id"], d["qty_con"]) for g in r.json() if g["order_id"] == oid for d in g["dong"]]


def _dieu_chinh_xuat(client, h, vid: int, moi: float, dong: int = 0):
    v = client.get(f"/api/kho/phieu/{vid}", headers=h).json()
    return client.post(f"/api/kho/phieu/{vid}/dieu-chinh-xuat", headers=h, json={
        "lines": [{"line_id": v["lines"][dong]["id"], "so_luong_moi": moi}], "ly_do": "Xuất nhầm số"})


def _anh_chup_kho(vid: int) -> tuple:
    """Dòng phiếu và tồn các lô của phiếu — để chứng minh lần sửa bị chặn không ghi gì."""
    with SessionLocal() as db:
        v = db.get(StockVoucher, vid)
        dong = db.query(StockVoucherLine).filter(StockVoucherLine.voucher_id == v.id) \
            .order_by(StockVoucherLine.id).all()
        return tuple((float(d.so_luong), float(d.sl_goc), float(db.get(StockLot, d.lot_id).sl_con_lai))
                     for d in dong)


# --- Đơn thương mại ----------------------------------------------------------------------------

def _tm(client, h, ma: str, *, qty: int = 10, ton: int = 20):
    """Đơn thương mại đã chốt + kho có hàng. Trả (order_id, order_line_id, kho_id)."""
    hid, dv = _hang(client, h, ma, gia=1000)
    kho = _kho(client, h, f"Kho {ma}")
    _nhap(client, h, kho, hid, dv, ton, 600)
    d = _don_chot(client, h, hid, dv, qty=qty, kh=f"KH {ma}")
    return d["id"], d["lines"][0]["id"], kho


def _tm_xuat(client, h, oid, ol, kho, qty, *, ghi_so=True) -> dict:
    r = client.post(f"/api/thuong-mai/don/{oid}/xuat", headers=h, json={
        "kho_id": kho, "ghi_so": ghi_so, "lines": [{"order_line_id": ol, "qty": qty}]})
    assert r.status_code == 201, r.text
    return r.json()["luot"][-1]


def _phieu_cua(request_id: int) -> int:
    with SessionLocal() as db:
        return db.query(StockVoucher).filter(StockVoucher.request_id == request_id).one().id


def test_huy_don_thuong_mai_da_xuat_bi_chan(client, bat_tm):
    h = _admin(client)
    oid, ol, kho = _tm(client, h, "BL-H1")
    _tm_xuat(client, h, oid, ol, kho, 3)
    r = _huy(client, h, oid)
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == (
        "Đơn đã giao hàng cho khách nên không huỷ được. "
        "Khách trả hàng thì ghi hóa đơn rồi lập hóa đơn điều chỉnh.")
    assert _trang_thai(oid) == STATUS_ORDERED


def test_huy_don_thuong_mai_cho_kho_bi_chan_roi_huy_duoc(client, bat_tm):
    h = _admin(client)
    oid, ol, kho = _tm(client, h, "BL-H2")
    luot = _tm_xuat(client, h, oid, ol, kho, 3, ghi_so=False)
    r = _huy(client, h, oid)
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == f"Đơn còn lượt xuất đang chờ kho: {luot['ma']}. Huỷ yêu cầu xuất ở kho trước."
    assert _trang_thai(oid) == STATUS_ORDERED

    r = client.post(f"/api/kho/de-nghi/{luot['stock_request_id']}/huy-kho", headers=h, json={"ly_do": "Hoãn"})
    assert r.status_code == 200, r.text
    assert _huy(client, h, oid).status_code == 200
    assert _trang_thai(oid) == STATUS_CANCELLED


def test_sua_giam_phieu_xuat_thuong_mai(client, bat_tm):
    h = _admin(client)
    oid, ol, kho = _tm(client, h, "BL-S1")
    luot = _tm_xuat(client, h, oid, ol, kho, 10)
    xuat_luc = luot["xuat_luc"]
    vid = _phieu_cua(luot["stock_request_id"])

    r = _dieu_chinh_xuat(client, h, vid, 7)
    assert r.status_code == 200, r.text
    assert _hang_cho(client, h, oid) == [(ol, 7)]
    st = client.get(f"/api/thuong-mai/don/{oid}/xuat", headers=h).json()
    sau = st["luot"][0]
    assert sau["trang_thai"] == "da_xuat" and sau["xuat_luc"] == xuat_luc
    assert sau["dong"][0]["qty_thuc"] == 7 and sau["dong"][0]["gia_von"] == 4200
    with SessionLocal() as db:
        assert db.get(OrderLine, ol).cost_snapshot == 4200
    # Phần vừa giảm xuất lại được bằng một lượt mới.
    assert st["con_lai"][str(ol)] == 3
    _tm_xuat(client, h, oid, ol, kho, 3)
    assert sorted(_hang_cho(client, h, oid)) == [(ol, 3), (ol, 7)]


def test_sua_giam_phieu_xuat_thuong_mai_da_ghi_hoa_don(client, bat_tm):
    h = _admin(client)
    oid, ol, kho = _tm(client, h, "BL-S2")
    luot = _tm_xuat(client, h, oid, ol, kho, 10)
    vid = _phieu_cua(luot["stock_request_id"])
    hd = ghi_chung_tu(client, h, khach_cua_don(oid), [(oid, ol, ("tm", luot["id"]), 10)], so="BL-001")
    assert hd.status_code == 201, hd.text

    truoc = _anh_chup_kho(vid)
    r = _dieu_chinh_xuat(client, h, vid, 7)
    assert r.status_code == 409 or r.status_code == 400, r.text
    assert r.json()["detail"] == (
        "Lần xuất này đã ghi hóa đơn 10, không giảm còn 7 được. "
        "Sửa, thay thế hoặc huỷ hóa đơn ở Hóa đơn bán trước.")
    assert _anh_chup_kho(vid) == truoc
    with SessionLocal() as db:
        d = db.query(LuotXuatThuongMaiDong).filter(LuotXuatThuongMaiDong.luot_id == luot["id"]).one()
        assert d.qty_thuc == 10

    r = client.post(f"/api/hoa-don-ban/{hd.json()['id']}/huy", headers=h, json={"reason": "Sai số"})
    assert r.status_code == 200, r.text
    assert _dieu_chinh_xuat(client, h, vid, 7).status_code == 200
    assert _hang_cho(client, h, oid) == [(ol, 7)]


def test_sua_giam_so_le_bi_chan(client, bat_tm):
    h = _admin(client)
    oid, ol, kho = _tm(client, h, "BL-S3")
    luot = _tm_xuat(client, h, oid, ol, kho, 10)
    vid = _phieu_cua(luot["stock_request_id"])
    truoc = _anh_chup_kho(vid)
    r = _dieu_chinh_xuat(client, h, vid, 7.5)
    assert r.status_code in (400, 409) and "số nguyên" in r.json()["detail"], r.text
    assert _anh_chup_kho(vid) == truoc


# --- Đơn sản xuất, bản tắt Giao hàng -------------------------------------------------------------

def _sx_xuat(client, h, oid, lid, qty) -> tuple[int, int]:
    """Bấm "Xuất hàng" rồi kho lập phiếu + ghi sổ. Trả (trip_id, voucher_id)."""
    r = _xuat(client, h, oid, lid, qty)
    assert r.status_code == 201, r.text
    trip = _chuyen_cua_yeu_cau(r.json()["request_code"])
    vid = _kho_lap_phieu(client, h, trip)
    r = client.post(f"/api/kho/phieu/{vid}/ghi-so", headers=h)
    assert r.status_code == 200, r.text
    return trip, vid


def _chuyen_cua_yeu_cau(code: str) -> int:
    return _chuyen(code).id


def _qty_giao(trip_id: int) -> dict[int, int]:
    with SessionLocal() as db:
        return {d.order_line_id: d.qty_giao for d in
                db.query(DeliveryTripLine).filter(DeliveryTripLine.trip_id == trip_id)}


def test_huy_don_san_xuat_giao_mot_phan_bi_chan(client, tat_giao_hang):
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="BL1", qty=100)
    assert _huy_don_chua_giao_duoc_khong(client, h)
    _sx_xuat(client, h, oid, lid, 40)
    r = _huy(client, h, oid)
    assert r.status_code == 409 and "đã giao hàng cho khách" in r.json()["detail"], r.text
    assert _trang_thai(oid) == STATUS_ORDERED


def _huy_don_chua_giao_duoc_khong(client, h) -> bool:
    """Đơn đã chốt chưa giao gì vẫn huỷ được."""
    oid, _ = _don_da_chot(suffix="BL0", qty=10)
    r = _huy(client, h, oid)
    assert r.status_code == 200, r.text
    return _trang_thai(oid) == STATUS_CANCELLED


def test_sua_giam_phieu_xuat_san_xuat(client, tat_giao_hang):
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="BL2", qty=100)
    trip, vid = _sx_xuat(client, h, oid, lid, 100)

    r = _dieu_chinh_xuat(client, h, vid, 70)
    assert r.status_code == 200, r.text
    assert _qty_giao(trip) == {lid: 70}
    assert _hang_cho(client, h, oid) == [(lid, 70)]
    # Xuất tiếp đúng 30, không hơn.
    assert _xuat(client, h, oid, lid, 31).status_code == 400
    _sx_xuat(client, h, oid, lid, 30)
    with SessionLocal() as db:
        assert DeliveryRepository(db).da_giao_theo_dong(oid)[lid] == 100


def test_sua_giam_phieu_xuat_san_xuat_da_ghi_hoa_don(client, tat_giao_hang):
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="BL3", qty=10)
    trip, vid = _sx_xuat(client, h, oid, lid, 10)
    hd = ghi_chung_tu(client, h, khach_cua_don(oid), [(oid, lid, trip, 10)], so="BL-101")
    assert hd.status_code == 201, hd.text
    truoc = _anh_chup_kho(vid)
    r = _dieu_chinh_xuat(client, h, vid, 7)
    assert r.status_code in (400, 409), r.text
    assert "đã ghi hóa đơn 10, không giảm còn 7 được" in r.json()["detail"]
    assert _anh_chup_kho(vid) == truoc and _qty_giao(trip) == {lid: 10}
    # Giảm còn đúng bằng số đã ghi thì không vướng: ghi lại 7 sau khi huỷ rồi sửa còn 7.
    r = client.post(f"/api/hoa-don-ban/{hd.json()['id']}/huy", headers=h, json={"reason": "Sai số"})
    assert r.status_code == 200, r.text
    assert ghi_chung_tu(client, h, khach_cua_don(oid), [(oid, lid, trip, 7)], so="BL-102").status_code == 201
    assert _dieu_chinh_xuat(client, h, vid, 7).status_code == 200
    assert _qty_giao(trip) == {lid: 7}


def test_sua_giam_cum_ban_moi_dong_ha_nhu_nhau(client, tat_giao_hang):
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="BL4", qty=100, nap_ton=False)
    with SessionLocal() as db:
        o = db.get(Order, oid)
        o.lines[0].nhom = "Cuốn sổ"
        o.lines.append(OrderLine(description="Ruot so", qty=100, don_vi_tinh="hop", line_total=500_000,
                                 vat_pct_estimate=0, nhom="Cuốn sổ"))
        # Thêm một sản phẩm lẻ để phép nối dòng kho ↔ dòng chuyến phải chọn đúng dòng.
        o.lines.append(OrderLine(description="Tui giay", qty=50, don_vi_tinh="cai", line_total=200_000,
                                 vat_pct_estimate=0))
        db.commit()
        ruot, tui = o.lines[1].id, o.lines[2].id
    _nap_ton(oid)
    from datetime import date

    r = client.post("/api/giao-hang/xuat-hang", headers=h, json={
        "order_id": oid, "ngay_can_giao": date.today().isoformat(),
        "lines": [{"order_line_id": lid, "qty": 100}, {"order_line_id": tui, "qty": 50}]})
    assert r.status_code == 201, r.text
    trip = _chuyen_cua_yeu_cau(r.json()["request_code"])
    vid = _kho_lap_phieu(client, h, trip)
    assert client.post(f"/api/kho/phieu/{vid}/ghi-so", headers=h).status_code == 200
    assert _qty_giao(trip) == {lid: 100, ruot: 100, tui: 50}

    r = _dieu_chinh_xuat(client, h, vid, 70, dong=0)
    assert r.status_code == 200, r.text
    assert _qty_giao(trip) == {lid: 70, ruot: 70, tui: 50}


def test_bat_giao_hang_sua_xuat_khong_doi_so_khach_nhan(client):
    from tests.test_giao_hang_api import _di_toi_dang_giao, _len_kh, _tai_xe, _tao_yc

    h = _admin(client)
    oid, lid = _don_da_chot(suffix="BL5", qty=100)
    yc = _tao_yc(client, h, oid, lid, qty=40)
    r = _len_kh(client, h, yc["id"], _tai_xe("Tai xe BL5"))
    assert r.status_code == 201, r.text
    trip = r.json()["trip"]["id"]
    _di_toi_dang_giao(client, h, trip)
    r = client.post(f"/api/giao-hang/trips/{trip}/ket-qua", headers=h, json={
        "ket_qua": "thanh_cong", "km": 3, "nguoi_nhan_thuc_te": "Anh Ba"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        from app.models.stock_request import StockRequest

        req_id = db.query(StockRequest).filter(StockRequest.delivery_trip_id == trip,
                                               StockRequest.loai == "XUAT").one().id
    r = _dieu_chinh_xuat(client, h, _phieu_cua(req_id), 30)
    assert r.status_code == 200, r.text
    assert _qty_giao(trip) == {lid: 40}


# --- Ghi hóa đơn sau điều chỉnh giảm ---------------------------------------------------------------

def test_ghi_lan_giao_sau_khi_da_dieu_chinh_giam(client):
    h = _admin(client)
    kh = _khach("BLDC")
    oid, (lid,) = _don(kh, "BLDC", [(1000, 1_000_000, 8)])
    t1 = giao_het(oid, {lid: 500})
    r = ghi_chung_tu(client, h, kh, [(oid, lid, t1, 500)], so="BL-201")
    assert r.status_code == 201, r.text
    goc_line = r.json()["lines"][0]["id"]
    r = client.post("/api/hoa-don-ban/dieu-chinh", headers=h, json={
        "lines": [{"goc_line_id": goc_line, "qty": -50, "dien_giai": "Khách trả"}]})
    assert r.status_code == 201, r.text

    t2 = giao_het(oid)
    # Ghi vượt tổng đơn thật (đội đơn giá) vẫn bị chặn.
    r = client.post("/api/hoa-don-ban/", headers=h, json={"customer_id": kh, "lines": [
        {"kind": "hang", "order_id": oid, "order_line_id": lid, "delivery_trip_id": t2, "qty": 500,
         "don_gia": 1100}]})
    assert r.status_code == 422 and "vượt tổng đơn (1.026.000 đ)" in r.json()["detail"], r.text
    r = ghi_chung_tu(client, h, kh, [(oid, lid, t2, 500)], so="BL-202")
    assert r.status_code == 201, r.text
    assert r.json()["amount_vnd"] == 540_000 and r.json()["canh_bao"] == []
