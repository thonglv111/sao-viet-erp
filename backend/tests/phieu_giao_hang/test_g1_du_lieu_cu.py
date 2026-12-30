"""G1 Phiếu giao hàng: mg 0544 gói mỗi lần xuất đã có thành một phiếu, không đổi một con số nào."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.db_migrations import _migrate_phieu_giao_hang
from app.models.delivery import DeliveryRequest, DeliveryTrip
from app.models.giao_hang_hp import PhuongThucGiaoHp
from app.models.order import STATUS_ORDERED, Order, OrderLine
from app.models.customer import Customer
from app.models.phieu_giao_hang import PhieuGiaoHang, PhieuGiaoHangDong
from app.models.stock_request import StockRequest, StockRequestLine
from app.models.thuong_mai import LuotXuatThuongMai
from app.repositories.delivery_repo import DeliveryRepository
from app.repositories.order_repo import OrderRepository
from app.repositories.kho_hang_repo import KhoHangRepository
from app.services.delivery_service import DeliveryService

from tests.helpers_hoa_don_ban import ghi_chung_tu
from tests.test_don_thuong_mai import _hang
from tests.test_giao_hang_api import _admin, _don_da_chot, _kho_lap_phieu, _kho_xuat, _nap_ton
from tests.test_luot_xuat_thuong_mai import _don_chot, _kho, _nhap
from tests.test_xuat_hang_don_ban import _chuyen, _gan_ho_so_admin, _xuat_nhieu


def _xuat(client, h, oid, lines) -> str:
    r = _xuat_nhieu(oid, lines)
    assert r.status_code == 201, r.text
    return r.json()["request_code"]


def _don_ruot_bia(qty: int = 50) -> tuple[int, int, int]:
    with SessionLocal() as db:
        kh = Customer(code="KH-PGH-RB", name="Khach ruot bia")
        db.add(kh)
        db.flush()
        o = Order(order_no="DH-PGH-RB", customer_id=kh.id, status=STATUS_ORDERED, delivery_address="1 A")
        for ten in ("Ruot", "Bia"):
            o.lines.append(OrderLine(description=ten, qty=qty, don_vi_tinh="to", nhom="Cuon sach",
                                     dvt_nhom="cuon", line_total=500_000, vat_pct_estimate=0))
        db.add(o)
        db.commit()
        oid, a, b = o.id, o.lines[0].id, o.lines[1].id
    _nap_ton(oid)
    return oid, a, b


def _bo_nhan(luot: list[dict]) -> list[dict]:
    """Số phiếu trên lượt là nhãn chỉ có sau khi dữ liệu cũ thành phiếu, không phải con số."""
    nhan = ("phieu_giao_hang_id", "phieu_giao_hang_ma", "cua_phieu")
    return [{x: y for x, y in d.items() if x not in nhan} for d in luot]


def _so_lieu(client, h, don: list[int], khach: list[int]) -> dict:
    """Mọi con số mà màn đơn và màn hóa đơn đang đọc: đã giao, còn phải giao/đang giữ, còn phải ghi hóa đơn."""
    with SessionLocal() as db:
        repo = DeliveryRepository(db)
        svc = DeliveryService(repo, OrderRepository(db), None, None, None)
        ra = {
            "da_giao": {o: repo.da_giao_theo_dong(o) for o in don},
            # Bỏ đối tượng cụm (mang địa chỉ bộ nhớ), giữ khoá cụm và mọi con số.
            "cum": {o: [{**{k: v for k, v in m.items() if k != "cum"}, "khoa": m["cum"].khoa}
                        for m in ds if "cum" in m]
                    for o, ds in svc.nguon_giao_theo_cum_nhieu([db.get(Order, o) for o in don]).items()},
        }
    for k in khach:
        r = client.get("/api/hoa-don-ban/luot-chua-ghi", headers=h, params={"customer_id": k})
        assert r.status_code == 200, r.text
        ra[f"chua_ghi_{k}"] = _bo_nhan(r.json())
    return ra


def _khach_cua(oid: int) -> int:
    with SessionLocal() as db:
        return int(db.get(Order, oid).customer_id)


def _chay() -> None:
    with SessionLocal() as db:
        _migrate_phieu_giao_hang(db)


def _dem() -> tuple[int, int]:
    with SessionLocal() as db:
        return db.query(PhieuGiaoHang).count(), db.query(PhieuGiaoHangDong).count()


def _phieu_cua(code: str):
    """(phiếu, dòng phiếu, chuyến, đề nghị kho, dòng đề nghị) của một yêu cầu giao cũ."""
    with SessionLocal() as db:
        req = db.query(DeliveryRequest).filter(DeliveryRequest.code == code).one()
        trip = db.query(DeliveryTrip).filter(DeliveryTrip.request_id == req.id).one()
        assert req.phieu_giao_hang_id and trip.phieu_giao_hang_id == req.phieu_giao_hang_id
        p = db.get(PhieuGiaoHang, req.phieu_giao_hang_id)
        dong = db.query(PhieuGiaoHangDong).filter_by(phieu_id=p.id).order_by(PhieuGiaoHangDong.thu_tu).all()
        yc = db.query(StockRequest).filter(StockRequest.delivery_trip_id == trip.id).all()
        yc_dong = db.query(StockRequestLine).filter(
            StockRequestLine.request_id.in_([y.id for y in yc])).all()
        db.expunge_all()
        return p, dong, req, yc, yc_dong


def test_du_lieu_cu_thanh_phieu_va_khong_doi_so(client, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")
    _gan_ho_so_admin()
    h = _admin(client)

    cho_o, cho_l = _don_da_chot(suffix="PGH1", qty=100)
    cho = _xuat(client, h, cho_o, [(cho_l, 40)])          # đang chờ kho
    xong_o, xong_l = _don_da_chot(suffix="PGH2", qty=100)
    xong = _xuat(client, h, xong_o, [(xong_l, 30)])       # đã xuất, đã ghi hóa đơn một phần
    _kho_xuat(client, h, _chuyen(xong).id)
    r = ghi_chung_tu(client, h, _khach_cua(xong_o), [(xong_o, xong_l, _chuyen(xong).id, 10)])
    assert r.status_code == 201, r.text
    huy_o, huy_l = _don_da_chot(suffix="PGH3", qty=100)
    huy = _xuat(client, h, huy_o, [(huy_l, 20)])          # đã hủy
    phieu_kho = _kho_lap_phieu(client, h, _chuyen(huy).id)
    assert client.post(f"/api/kho/phieu/{phieu_kho}/huy", headers=h,
                       json={"ly_do": "Khách hoãn"}).status_code == 200
    rb_o, ruot, bia = _don_ruot_bia()
    rb = _xuat(client, h, rb_o, [(ruot, 50), (bia, 50)])

    with SessionLocal() as db:
        yc = db.query(StockRequest).filter(StockRequest.delivery_trip_id == _chuyen(cho).id).one()
        db.add(PhuongThucGiaoHp(order_id=cho_o, stock_request_id=yc.id, loai="noi_bo"))
        db.commit()

    don = [cho_o, xong_o, huy_o, rb_o]
    khach = [_khach_cua(o) for o in don]
    truoc = _so_lieu(client, h, don, khach)
    _chay()
    assert _so_lieu(client, h, don, khach) == truoc
    assert _dem() == (4, 4)

    p, dong, req, yc, yc_dong = _phieu_cua(cho)
    with SessionLocal() as db:
        kho_tp = KhoHangRepository(db).id_theo_ma("KHO-TP")
        assert db.query(PhuongThucGiaoHp).one().phieu_giao_hang_id == p.id
    assert (p.trang_thai, p.customer_id, p.kho_id) == ("da_gui_kho", req.customer_id, kho_tp)
    assert (p.ngay_giao, p.dia_chi, p.nguoi_lap_id) == (req.ngay_can_giao, req.dia_chi, req.created_by)
    assert p.ma.startswith("PGH")
    assert [(d.order_id, d.order_line_id, d.so_luong) for d in dong] == [(cho_o, cho_l, 40)]
    assert yc and all(y.phieu_giao_hang_id == p.id for y in yc)
    assert [x.phieu_giao_hang_dong_id for x in yc_dong] == [dong[0].id]

    assert _phieu_cua(xong)[0].trang_thai == "da_gui_kho"
    p_huy = _phieu_cua(huy)[0]
    assert p_huy.trang_thai == "da_huy" and p_huy.ly_do_huy

    _p, dong, _req, _yc, yc_dong = _phieu_cua(rb)        # ruột + bìa là MỘT dòng, đứng tên dòng đầu cụm
    assert [(d.order_line_id, d.so_luong) for d in dong] == [(ruot, 50)]
    assert [x.phieu_giao_hang_dong_id for x in yc_dong] == [dong[0].id]

    dem = _dem()
    _chay()
    assert _dem() == dem and _so_lieu(client, h, don, khach) == truoc


def test_luot_xuat_thuong_mai_thanh_phieu(client, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-PGH", gia=5000)
    kho = _kho(client, h, "Kho PGH")
    _nhap(client, h, kho, hid, dv, 10, 3000)
    d = _don_chot(client, h, hid, dv, qty=6, kh="KH PGH TM")
    ol = d["lines"][0]["id"]
    for than in ({"qty": 2, "ghi_so": True}, {"qty": 3, "ghi_so": False}):
        r = client.post(f"/api/thuong-mai/don/{d['id']}/xuat", headers=h, json={
            "kho_id": kho, "ghi_so": than["ghi_so"], "lines": [{"order_line_id": ol, "qty": than["qty"]}]})
        assert r.status_code == 201, r.text
    with SessionLocal() as db:
        l2 = db.query(LuotXuatThuongMai).order_by(LuotXuatThuongMai.id.desc()).first()
        req_id = l2.stock_request_id
        # Lượt lập 02:00 giờ Việt Nam ngày 10/03 = 19:00 ngày 09/03 giờ quốc tế.
        l2.created_at = datetime(2026, 3, 9, 19, 0, tzinfo=timezone.utc)
        db.commit()
    assert client.post(f"/api/kho/de-nghi/{req_id}/huy-kho", headers=h,
                       json={"ly_do": "Hết hàng"}).status_code == 200

    khach = d["customer_id"]
    def xem():
        don = client.get(f"/api/thuong-mai/don/{d['id']}/xuat", headers=h).json()
        don["luot"] = _bo_nhan(don["luot"])
        return don, _bo_nhan(client.get("/api/hoa-don-ban/luot-chua-ghi", headers=h,
                                        params={"customer_id": khach}).json())

    truoc = xem()
    _chay()
    _chay()
    assert xem() == truoc
    assert _dem() == (2, 2)
    with SessionLocal() as db:
        luot = db.query(LuotXuatThuongMai).order_by(LuotXuatThuongMai.id).all()
        ph = [db.get(PhieuGiaoHang, x.phieu_giao_hang_id) for x in luot]
        assert [p.trang_thai for p in ph] == ["da_gui_kho", "da_huy"]
        assert ph[1].ngay_giao == date(2026, 3, 10)
        tren_don = client.get(f"/api/thuong-mai/don/{d['id']}/xuat", headers=h).json()["luot"]
        assert {(x["phieu_giao_hang_id"], x["phieu_giao_hang_ma"]) for x in tren_don} == {(p.id, p.ma) for p in ph}
        assert all(p.kho_id == kho and p.customer_id == khach for p in ph)
        for x, p in zip(luot, ph):
            (dong,) = db.query(PhieuGiaoHangDong).filter_by(phieu_id=p.id).all()
            assert (dong.order_line_id, dong.so_luong) == (ol, x.dong[0].qty)
            yc = db.get(StockRequest, x.stock_request_id)
            assert yc.phieu_giao_hang_id == p.id
            assert [ln.phieu_giao_hang_dong_id for ln in yc.lines] == [dong.id]


def test_db_cu_duoc_them_cot():
    """DB đang chạy: bảng cũ chưa có cột nối ⇒ ADD COLUMN, không đụng dòng nào."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    bang = ("delivery_requests", "delivery_trips", "luot_xuat_thuong_mai", "stock_requests",
            "phuong_thuc_giao_hp", "stock_request_lines")
    with engine.begin() as cn:
        for b in bang:
            cn.execute(text(f"CREATE TABLE {b} (id INTEGER PRIMARY KEY)"))
            cn.execute(text(f"INSERT INTO {b} VALUES (1)"))
    for _ in range(2):
        with Session(engine) as db:
            _migrate_phieu_giao_hang(db)
    cot = {b: {c["name"] for c in inspect(engine).get_columns(b)} for b in bang}
    for b in bang[:-1]:
        assert "phieu_giao_hang_id" in cot[b], b
    assert "phieu_giao_hang_dong_id" in cot["stock_request_lines"]
