"""G3 Phiếu giao hàng: kho ghi sổ thì từng đơn chốt riêng, giữ hàng không trừ hai lần, kho hủy phần còn
lại, sửa giảm số xuất, khách trả hàng."""
from __future__ import annotations

import pytest

from app.db import SessionLocal
from app.models.delivery import (
    LG_DA_HUY, LG_GIAO_THIEU, LG_THANH_CONG, YC_DA_HUY, DeliveryRequest, DeliveryTrip,
)
from app.models.phieu_giao_hang import PhieuGiaoHang
from app.models.stock_lot import StockLot
from app.models.stock_request import StockRequest
from app.models.thuong_mai import LXTM_CHO_XUAT, LXTM_DA_XUAT, LXTM_HUY, LuotXuatThuongMai
from app.repositories.delivery_repo import DeliveryRepository

from tests.test_don_thuong_mai import _hang
from tests.test_hoa_don_ban_api import ghi_chung_tu
from tests.test_luot_xuat_thuong_mai import _don_chot, _kho, _nhap
from tests.phieu_giao_hang.test_g2_lap_xac_nhan import (  # noqa: F401 — `h` là fixture
    GOC, _don, _khach, _lap, _than, _xac_nhan, h,
)


# --- Dựng ------------------------------------------------------------------------------------

def _gui(client, h, khach: int, *dong, **them) -> dict:
    r = _xac_nhan(client, h, _lap(client, h, khach, *dong, **them))
    assert r.status_code == 200, r.text
    return r.json()


def _xem(client, h, p: dict) -> dict:
    return client.get(f"{GOC}/{p['id']}", headers=h).json()


def _yc(phieu: dict, loai: str = "XUAT") -> StockRequest:
    with SessionLocal() as db:
        y = (db.query(StockRequest)
             .filter(StockRequest.phieu_giao_hang_id == phieu["id"], StockRequest.loai == loai)
             .order_by(StockRequest.id.desc()).first())
        assert y is not None
        list(y.lines)
        db.expunge_all()
        return y


def _dong_yc(phieu: dict, order_id: int, loai: str = "XUAT"):
    """Dòng đề nghị kho của một đơn trên phiếu."""
    cua = {d["id"]: d["order_id"] for d in phieu["dong"]}
    (rl,) = [x for x in _yc(phieu, loai).lines if cua[x.phieu_giao_hang_dong_id] == order_id]
    return rl


def _lo(rl) -> int:
    with SessionLocal() as db:
        return (db.query(StockLot.id).filter(StockLot.hang_loai == rl.hang_loai, StockLot.hang_id == rl.hang_id,
                                             StockLot.sl_con_lai > 0).order_by(StockLot.id).first()[0])


def _lap_phieu_kho(client, h, phieu: dict, *dong, loai: str = "XUAT") -> int:
    """`dong` = (dòng đề nghị, số, lô hoặc None)."""
    yc = _yc(phieu, loai)
    than = []
    for rl, so, lo in dong:
        d = {"request_line_id": rl.id, "so_luong": so, "ly_do": "thieu"}
        if loai == "XUAT":
            d["lot_id"] = lo or _lo(rl)
        than.append(d)
    r = client.post("/api/kho/phieu", headers=h, json={
        "request_id": yc.id, "kho_id": yc.kho_id, "lines": than})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _ghi_so(client, h, voucher_id: int):
    return client.post(f"/api/kho/phieu/{voucher_id}/ghi-so", headers=h)


def _xuat(client, h, phieu: dict, *dong) -> int:
    """`dong` = (order_id, số) — xuất và ghi sổ."""
    vid = _lap_phieu_kho(client, h, phieu, *[(_dong_yc(phieu, o), so, None) for o, so in dong])
    r = _ghi_so(client, h, vid)
    assert r.status_code == 200, r.text
    return vid


def _kho_huy(client, h, phieu: dict, loai: str = "XUAT"):
    r = client.post(f"/api/kho/de-nghi/{_yc(phieu, loai).id}/huy-kho", headers=h, json={"ly_do": "Het hang"})
    assert r.status_code == 200, r.text


def _chuyen(phieu: dict, order_id: int) -> DeliveryTrip:
    with SessionLocal() as db:
        t = (db.query(DeliveryTrip).join(DeliveryRequest, DeliveryRequest.id == DeliveryTrip.request_id)
             .filter(DeliveryTrip.phieu_giao_hang_id == phieu["id"], DeliveryRequest.order_id == order_id).one())
        db.expunge(t)
        return t


def _da_giao(order_id: int, lid: int) -> int:
    with SessionLocal() as db:
        return DeliveryRepository(db).da_giao_theo_dong(order_id).get(lid, 0)


def _ton(rl) -> float:
    with SessionLocal() as db:
        return sum(float(x.sl_con_lai) for x in db.query(StockLot).filter(
            StockLot.hang_loai == rl.hang_loai, StockLot.hang_id == rl.hang_id))


def _con_phai_giao(client, h, oid: int) -> int:
    (d,) = client.get(f"{GOC}/hang-cua-don", headers=h, params={"order_ids": [oid]}).json()
    return d["con_phai_giao"]


def _hai_don(client, h, so: int = 10, ton: float | None = None):
    kh = _khach()
    a, (la,) = _don(kh, ("Hop A", 100, None), ton=ton)
    b, (lb,) = _don(kh, ("Hop B", 100, None), ton=ton)
    return kh, (a, la), (b, lb), _gui(client, h, kh, (a, la, so), (b, lb, so))


# --- Kho ghi sổ ------------------------------------------------------------------------------

def test_xuat_hai_lan_moi_du(client, h):
    kh = _khach()
    a, (la,) = _don(kh)
    p = _gui(client, h, kh, (a, la, 10))
    _xuat(client, h, p, (a, 4))
    assert _da_giao(a, la) == 0 and _chuyen(p, a).trang_thai == "dang_chuan_bi"
    _xuat(client, h, p, (a, 6))
    assert _da_giao(a, la) == 10 and _chuyen(p, a).trang_thai == LG_THANH_CONG


def test_don_a_xong_ghi_hoa_don_ngay_khi_don_b_con(client, h):
    kh, (a, la), (b, lb), p = _hai_don(client, h)
    _xuat(client, h, p, (a, 10))
    assert (_da_giao(a, la), _da_giao(b, lb)) == (10, 0)
    assert _chuyen(p, b).trang_thai == "dang_chuan_bi"
    r = ghi_chung_tu(client, h, kh, [(a, la, _chuyen(p, a).id, 10)], so="0009001")
    assert r.status_code == 201, r.text


def test_cung_mat_hang_cung_lo_xuat_thieu_thi_so_vao_dung_don(client, h):
    """Hai đơn cùng một mã thành phẩm; thủ kho đổi lô và tách dòng."""
    kh = _khach()
    a, (la,) = _don(kh, ("Hop chung", 100, None), ton=15)
    with SessionLocal() as db:
        from app.models.order import Order, OrderLine, STATUS_ORDERED

        goc = db.get(OrderLine, la)
        o = Order(order_no="DH-G3-B", customer_id=kh, status=STATUS_ORDERED, delivery_address="1 Le Loi")
        o.lines.append(OrderLine(description=goc.description, qty=100, don_vi_tinh="hop", line_total=1000,
                                 vat_pct_estimate=0, thanh_pham_id=goc.thanh_pham_id))
        db.add(o)
        db.commit()
        b, lb = o.id, o.lines[0].id
    p = _gui(client, h, kh, (a, la, 8), (b, lb, 7))
    ra, rb = _dong_yc(p, a), _dong_yc(p, b)
    assert (ra.hang_loai, ra.hang_id) == (rb.hang_loai, rb.hang_id)
    # Tách lô 15 thành hai lô để thủ kho chọn lô khác nhau.
    with SessionLocal() as db:
        lo = db.get(StockLot, _lo(ra))
        cot = {c.name: getattr(lo, c.name) for c in StockLot.__table__.columns if c.name != "id"}
        cot.update(ma_lo=f"{lo.ma_lo}-2", sl_con_lai=5, sl_ban_dau=5)
        lo.sl_con_lai = 10
        moi = StockLot(**cot)
        db.add(moi)
        db.commit()
        lo1, lo2 = lo.id, moi.id
    vid = _lap_phieu_kho(client, h, p, (rb, 3, lo2), (rb, 4, lo1), (ra, 5, lo1))
    assert _ghi_so(client, h, vid).status_code == 200
    assert (_da_giao(a, la), _da_giao(b, lb)) == (0, 7)
    assert _ton(ra) == 3


def test_dang_giu_khong_tru_hai_lan_sau_khi_xuat(client, h):
    """Tồn 20, phiếu 10, kho xuất 4 ⇒ còn 16 tồn, giữ 6, giao được 10."""
    kh = _khach()
    a, (la,) = _don(kh, ton=20)
    p = _gui(client, h, kh, (a, la, 10))
    _xuat(client, h, p, (a, 4))
    (d,) = client.get(f"{GOC}/hang-cua-don", headers=h, params={"order_ids": [a]}).json()
    assert (d["ton"], d["giao_duoc"]) == (16, 10), d


def test_khong_luc_nao_ton_am(client, h):
    kh = _khach()
    a, (la,) = _don(kh, ton=10)
    p = _gui(client, h, kh, (a, la, 10))
    yc = _yc(p)
    r = client.post("/api/kho/phieu", headers=h, json={"request_id": yc.id, "kho_id": yc.kho_id, "lines": [
        {"request_line_id": yc.lines[0].id, "so_luong": 11, "lot_id": _lo(yc.lines[0])}]})
    assert r.status_code == 400, r.text


# --- Kho hủy ---------------------------------------------------------------------------------

def test_kho_huy_khi_chua_xuat_thi_phieu_huy(client, h):
    _kh, (a, la), (b, lb), p = _hai_don(client, h)
    _kho_huy(client, h, p)
    ra = _xem(client, h, p)
    assert ra["trang_thai"] == "da_huy" and "Het hang" in ra["ly_do_huy"]
    assert _chuyen(p, a).trang_thai == LG_DA_HUY and _chuyen(p, b).trang_thai == LG_DA_HUY
    assert _con_phai_giao(client, h, a) == 100 and _con_phai_giao(client, h, b) == 100


def test_kho_huy_khi_da_xuat_mot_phan_thi_chot_dung_so_da_ra(client, h):
    _kh, (a, la), (b, lb), p = _hai_don(client, h)
    _xuat(client, h, p, (a, 4))
    _kho_huy(client, h, p)
    assert _xem(client, h, p)["trang_thai"] == "da_gui_kho"
    assert _da_giao(a, la) == 4 and _chuyen(p, a).trang_thai == LG_GIAO_THIEU
    assert _chuyen(p, b).trang_thai == LG_DA_HUY
    with SessionLocal() as db:
        assert db.get(DeliveryRequest, _chuyen(p, b).request_id).trang_thai == YC_DA_HUY
    assert _con_phai_giao(client, h, a) == 96 and _con_phai_giao(client, h, b) == 100
    # Đã xuất thì không hủy phiếu được nữa.
    r = client.post(f"{GOC}/{p['id']}/huy", headers=h,
                    json={"ban": _xem(client, h, p)["ban_sua"], "ly_do": "x"})
    assert r.status_code == 400 and "Khách trả hàng" in r.json()["detail"]


def test_huy_phieu_nhap_cua_kho_cung_dong_phieu(client, h):
    kh = _khach()
    a, (la,) = _don(kh)
    p = _gui(client, h, kh, (a, la, 10))
    vid = _lap_phieu_kho(client, h, p, (_dong_yc(p, a), 10, None))
    r = client.post(f"/api/kho/phieu/{vid}/huy", headers=h, json={"ly_do": "Khach hoan"})
    assert r.status_code == 200, r.text
    assert _xem(client, h, p)["trang_thai"] == "da_huy" and _chuyen(p, a).trang_thai == LG_DA_HUY


def test_chuyen_cua_phieu_khong_huy_rieng_o_don_ban(client, h):
    _kh, (a, _la), _b, p = _hai_don(client, h)
    r = client.post(f"/api/giao-hang/trips/{_chuyen(p, a).id}/huy-ke-hoach", headers=h, json={"ly_do": "x"})
    assert r.status_code in (400, 404), r.text
    assert _yc(p).trang_thai != "cancelled"


def test_huy_don_con_phieu_cho_kho_thi_noi_so_phieu(client, h):
    _kh, (a, _la), _b, p = _hai_don(client, h)
    r = client.post(f"/api/orders/{a}/cancel", headers=h, json={"reason": "x", "fault": "khach"})
    assert r.status_code == 409 and p["ma"] in r.json()["detail"], r.text


# --- Sửa giảm --------------------------------------------------------------------------------

def _sua_giam(client, h, voucher_id: int, so: float):
    v = client.get(f"/api/kho/phieu/{voucher_id}", headers=h).json()
    (ln,) = v["lines"]
    return client.post(f"/api/kho/phieu/{voucher_id}/dieu-chinh-xuat", headers=h,
                       json={"ly_do": "nham", "lines": [{"line_id": ln["id"], "so_luong_moi": so}]})


def test_sua_giam_ha_so_khach_nhan_va_chan_duoi_so_da_ghi_hoa_don(client, h):
    kh = _khach()
    a, (la,) = _don(kh)
    p = _gui(client, h, kh, (a, la, 10))
    vid = _xuat(client, h, p, (a, 10))
    assert ghi_chung_tu(client, h, kh, [(a, la, _chuyen(p, a).id, 6)], so="0009002").status_code == 201
    r = _sua_giam(client, h, vid, 5)
    assert r.status_code == 400 and "đã ghi hóa đơn" in r.json()["detail"], r.text
    assert _da_giao(a, la) == 10
    r = _sua_giam(client, h, vid, 8)
    assert r.status_code == 200, r.text
    assert _da_giao(a, la) == 8 and _con_phai_giao(client, h, a) == 92
    assert _chuyen(p, a).trang_thai == LG_GIAO_THIEU


# --- Khách trả hàng --------------------------------------------------------------------------

def _tra(client, h, p: dict, order_id: int, so: int):
    ra = _xem(client, h, p)
    (d,) = [x for x in ra["dong"] if x["order_id"] == order_id]
    return client.post(f"{GOC}/{p['id']}/tra-hang", headers=h,
                       json={"ban": ra["ban_sua"], "dong": [{"dong_id": d["id"], "so_luong": so}]})


def _nhap_tra(client, h, p: dict, order_id: int, so: int) -> int:
    return _lap_phieu_kho(client, h, p, (_dong_yc(p, order_id, "NHAP"), so, None), loai="NHAP")


def test_tra_hang_roi_giao_lai(client, h):
    kh, (a, la), _b, p = _hai_don(client, h, ton=10)
    _xuat(client, h, p, (a, 10))
    r = _tra(client, h, p, a, 3)
    assert r.status_code == 200, r.text
    assert _da_giao(a, la) == 10  # chưa về kho thì chưa trừ
    ton = _ton(_dong_yc(p, a))
    assert _ghi_so(client, h, _nhap_tra(client, h, p, a, 3)).status_code == 200
    assert _da_giao(a, la) == 7 and _con_phai_giao(client, h, a) == 93
    assert _ton(_dong_yc(p, a)) == ton + 3
    lai = _gui(client, h, kh, (a, la, 3))
    _xuat(client, h, lai, (a, 3))
    assert _da_giao(a, la) == 10


def test_tra_hang_qua_so_da_giao_hay_da_ghi_hoa_don_bi_chan(client, h, monkeypatch):
    kh, (a, la), (b, _lb), p = _hai_don(client, h)
    _xuat(client, h, p, (a, 10))
    assert _tra(client, h, p, a, 11).status_code == 400
    assert _tra(client, h, p, b, 1).status_code == 400  # đơn B chưa xuất
    assert _tra(client, h, p, a, 3).status_code == 200
    r = _tra(client, h, p, a, 8)  # 3 đang chờ về, chỉ còn 7
    assert r.status_code == 400 and "7" in r.json()["detail"], r.text
    # Ghi hóa đơn hết 10 trong lúc hàng chưa về ⇒ kho không ghi sổ nhập trả được.
    assert ghi_chung_tu(client, h, kh, [(a, la, _chuyen(p, a).id, 10)], so="0009003").status_code == 422
    # Dữ liệu đã lỡ ghi trước khi có lớp chặn ở hóa đơn: kho vẫn phải chặn.
    with monkeypatch.context() as m:
        m.setattr("app.services.phieu_giao_hang.kho.tra_cho_kho", lambda *_: {})
        assert ghi_chung_tu(client, h, kh, [(a, la, _chuyen(p, a).id, 10)], so="0009003").status_code == 201
    r = _ghi_so(client, h, _nhap_tra(client, h, p, a, 3))
    assert r.status_code == 400 and "đã ghi hóa đơn" in r.json()["detail"], r.text
    r = _tra(client, h, p, a, 1)
    assert r.status_code == 400 and "đã ghi hóa đơn" in r.json()["detail"], r.text


# --- Thương mại ------------------------------------------------------------------------------

def test_thuong_mai_tung_don_chot_rieng_va_kho_huy_phan_con_lai(client, h):
    hid, dv = _hang(client, h, "TM-G3", gia=5000)
    kho = _kho(client, h, "Kho G3")
    _nhap(client, h, kho, hid, dv, 30, 3000)
    a = _don_chot(client, h, hid, dv, qty=10, kh="KH G3")
    kh, al = a["customer_id"], a["lines"][0]["id"]
    d = client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": kh, "lines": [{"hang_id": hid, "dvt": dv, "qty": 10}]}).json()
    assert client.post(f"/api/orders/{d['id']}/confirm", headers=h).status_code == 200
    bl = d["lines"][0]["id"]
    p = _gui(client, h, kh, (a["id"], al, 10), (d["id"], bl, 10), kho_id=kho)

    def luot(oid):
        with SessionLocal() as db:
            x = db.query(LuotXuatThuongMai).filter(
                LuotXuatThuongMai.phieu_giao_hang_id == p["id"], LuotXuatThuongMai.order_id == oid).one()
            return x.trang_thai, [(y.qty_thuc, y.gia_von) for y in x.dong]

    vid = _xuat(client, h, p, (a["id"], 10), (d["id"], 4))
    assert luot(a["id"]) == (LXTM_DA_XUAT, [(10, 30000)])
    assert luot(d["id"])[0] == LXTM_CHO_XUAT
    _kho_huy(client, h, p)
    assert luot(d["id"]) == (LXTM_DA_XUAT, [(4, 12000)])
    assert _con_phai_giao(client, h, d["id"]) == 6

    # Khách trả 3 của đơn A: số đã xuất và giá vốn giảm theo.
    assert _tra(client, h, p, a["id"], 3).status_code == 200
    assert _ghi_so(client, h, _nhap_tra(client, h, p, a["id"], 3)).status_code == 200
    assert luot(a["id"]) == (LXTM_DA_XUAT, [(7, 21000)])
    assert _con_phai_giao(client, h, a["id"]) == 3
    assert vid


def test_thuong_mai_kho_huy_khi_chua_xuat(client, h):
    hid, dv = _hang(client, h, "TM-G3H", gia=5000)
    kho = _kho(client, h, "Kho G3H")
    _nhap(client, h, kho, hid, dv, 10, 3000)
    a = _don_chot(client, h, hid, dv, qty=5, kh="KH G3H")
    p = _gui(client, h, a["customer_id"], (a["id"], a["lines"][0]["id"], 5), kho_id=kho)
    _kho_huy(client, h, p)
    with SessionLocal() as db:
        assert db.query(LuotXuatThuongMai).filter_by(phieu_giao_hang_id=p["id"]).one().trang_thai == LXTM_HUY
        assert db.get(PhieuGiaoHang, p["id"]).trang_thai == "da_huy"


# --- Nguồn ở màn Kho và phiếu cũ ---------------------------------------------------------------

def test_de_nghi_kho_ghi_nguon_la_so_phieu_va_khong_cho_xuat_vuot(client, h):
    _kh, (a, _la), (b, _lb), p = _hai_don(client, h)
    r = client.get(f"/api/kho/de-nghi/{_yc(p).id}", headers=h).json()
    assert r["giao_yeu_cau_ma"] == p["ma"] and r["giao_khach_ten"]
    assert len(r["giao_don_mas"]) == 2 and not any("," in x for x in r["giao_don_mas"])
    assert r["duoc_xuat_vuot"] is False
    ds = client.get("/api/kho/de-nghi", headers=h, params={"nguon": "giao_hang"}).json()
    assert [x["id"] for x in ds["items"]] == [r["id"]]


def test_lan_xuat_cu_khong_co_cot_noi_giu_cach_cu(client, h):
    from tests.test_giao_hang_api import _kho_xuat
    from tests.test_xuat_hang_don_ban import _chuyen as chuyen_cu, _xuat as xuat_cu

    kh = _khach()
    a, (la,) = _don(kh)
    r = xuat_cu(client, h, a, la, 10)
    assert r.status_code == 201, r.text
    _kho_xuat(client, h, chuyen_cu(r.json()["request_code"]).id)
    assert chuyen_cu(r.json()["request_code"]).trang_thai == LG_THANH_CONG
    assert _da_giao(a, la) == 10
    with SessionLocal() as db:
        assert db.query(PhieuGiaoHang).count() == 0


# --- Phiếu đổi cùng giao dịch với kho ------------------------------------------------------------

def _hong(monkeypatch):
    from app.services.phieu_giao_hang import kho

    def no(*_a, **_k):
        raise RuntimeError("khóa quá hạn")

    monkeypatch.setattr(kho, "dong_bo", no)


def _trang_thai_phieu_kho(client, h, vid: int) -> str:
    return client.get(f"/api/kho/phieu/{vid}", headers=h).json()["trang_thai"]


def test_cap_nhat_phieu_loi_thi_kho_khong_ghi_so(client, h, monkeypatch):
    kh = _khach()
    a, (la,) = _don(kh, ton=20)
    p = _gui(client, h, kh, (a, la, 10))
    rl = _dong_yc(p, a)
    vid = _lap_phieu_kho(client, h, p, (rl, 10, None))
    with monkeypatch.context() as m:
        _hong(m)
        r = _ghi_so(client, h, vid)
        assert r.status_code == 400 and p["ma"] in r.json()["detail"], r.text
    assert _trang_thai_phieu_kho(client, h, vid) == "draft" and _ton(rl) == 20
    assert float(_dong_yc(p, a).sl_da_ung or 0) == 0 and _chuyen(p, a).trang_thai == "dang_chuan_bi"
    assert _ghi_so(client, h, vid).status_code == 200
    assert _da_giao(a, la) == 10 and _ton(rl) == 10


@pytest.mark.parametrize("cach", ["huy_de_nghi", "huy_phieu_nhap"])
def test_cap_nhat_phieu_loi_thi_kho_khong_huy(client, h, monkeypatch, cach):
    kh = _khach()
    a, (la,) = _don(kh)
    p = _gui(client, h, kh, (a, la, 10))
    vid = _lap_phieu_kho(client, h, p, (_dong_yc(p, a), 10, None))

    def huy():
        url = (f"/api/kho/de-nghi/{_yc(p).id}/huy-kho" if cach == "huy_de_nghi" else f"/api/kho/phieu/{vid}/huy")
        return client.post(url, headers=h, json={"ly_do": "Het hang"})

    with monkeypatch.context() as m:
        _hong(m)
        r = huy()
        assert r.status_code == 400 and p["ma"] in r.json()["detail"], r.text
    assert _yc(p).trang_thai != "cancelled" and _trang_thai_phieu_kho(client, h, vid) == "draft"
    assert _xem(client, h, p)["trang_thai"] == "da_gui_kho"
    assert huy().status_code == 200
    assert _xem(client, h, p)["trang_thai"] == "da_huy" and _chuyen(p, a).trang_thai == LG_DA_HUY


@pytest.mark.parametrize("cach", ["huy_de_nghi", "huy_phieu_nhap"])
def test_kho_khong_nhan_hang_tra_thi_bao_nguoi_xin_va_so_tra_duoc_tro_lai(client, h, monkeypatch, cach):
    from app.realtime import hub

    kh = _khach()
    a, (la,) = _don(kh)
    p = _gui(client, h, kh, (a, la, 10))
    _xuat(client, h, p, (a, 10))
    assert _tra(client, h, p, a, 10).status_code == 200
    assert _tra(client, h, p, a, 1).status_code == 400
    nhan: list = []
    monkeypatch.setattr(hub, "publish", lambda uid, su_kien: nhan.append((uid, su_kien)))
    if cach == "huy_de_nghi":
        _kho_huy(client, h, p, "NHAP")
    else:
        vid = _nhap_tra(client, h, p, a, 10)
        r = client.post(f"/api/kho/phieu/{vid}/huy", headers=h, json={"ly_do": "Het hang"})
        assert r.status_code == 200, r.text
    nguoi = _yc(p, "NHAP").nguoi_tao_id
    (tin,) = [s["message"] for uid, s in nhan
              if uid == nguoi and "không nhận hàng trả" in str(s.get("message", ""))]
    assert p["ma"] in tin and "Het hang" in tin
    assert _da_giao(a, la) == 10 and _xem(client, h, p)["trang_thai"] == "da_gui_kho"
    assert _tra(client, h, p, a, 10).status_code == 200


def test_cap_nhat_phieu_loi_thi_kho_khong_nhap_hang_tra(client, h, monkeypatch):
    kh = _khach()
    a, (la,) = _don(kh, ton=20)
    p = _gui(client, h, kh, (a, la, 10))
    rl = _dong_yc(p, a)
    _xuat(client, h, p, (a, 10))
    assert _tra(client, h, p, a, 4).status_code == 200
    vid = _nhap_tra(client, h, p, a, 4)
    with monkeypatch.context() as m:
        _hong(m)
        r = _ghi_so(client, h, vid)
        assert r.status_code == 400 and p["ma"] in r.json()["detail"], r.text
    assert _trang_thai_phieu_kho(client, h, vid) == "draft" and _ton(rl) == 10 and _da_giao(a, la) == 10
    assert _ghi_so(client, h, vid).status_code == 200
    assert _da_giao(a, la) == 6 and _ton(rl) == 14


def test_phieu_kho_ghi_nguoi_nhan_cua_phieu_giao_trong_thi_ten_khach(client, h):
    """Người nhận hàng ở cửa kho là người ghi trên phiếu giao, không phải người lập yêu cầu."""
    from app.models.customer import Customer
    from app.models.stock_voucher import StockVoucher

    for nguoi_nhan in ("Chi Lan", None):
        kh = _khach()
        a, (la,) = _don(kh)
        p = _gui(client, h, kh, (a, la, 2))
        with SessionLocal() as db:
            db.get(PhieuGiaoHang, p["id"]).nguoi_nhan = nguoi_nhan
            db.commit()
            mong = nguoi_nhan or db.get(Customer, kh).name
        yc = client.get(f"/api/kho/de-nghi/{_yc(p).id}", headers=h).json()
        assert yc["nguoi_giao_nhan"] == mong
        vid = _lap_phieu_kho(client, h, p, (_dong_yc(p, a), 2, None))
        with SessionLocal() as db:
            assert db.get(StockVoucher, vid).nguoi_giao_nhan == mong
