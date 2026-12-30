"""G4 Phiếu giao hàng: đọc (danh sách, trạng thái, Excel, sổ kho, nhật ký, in), tiền, hóa đơn."""
from __future__ import annotations

from datetime import date, timedelta
from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy import event

from app.db import SessionLocal, engine
from app.models.delivery import DeliveryRequest
from app.models.order import STATUS_ORDERED, Order, OrderLine
from app.models.phieu_giao_hang import PhieuGiaoHang
from app.models.role import Role, RolePermission

from tests.helpers_hoa_don_ban import ghi_chung_tu, ghi_hoa_don_don
from tests.phieu_giao_hang.test_g2_lap_xac_nhan import (  # noqa: F401 — `h` là fixture
    GOC, _don, _khach, _lap, _nguoi, h,
)
from tests.phieu_giao_hang.test_g3_kho import (
    _chuyen, _ghi_so, _gui, _kho_huy, _nhap_tra, _tra, _xem, _xuat,
)

#: Khoá và con số tiền của đơn mẫu (10 hộp × 1.000đ = 10.000đ, VAT 0).
KHOA_TIEN = ("don_gia", "thanh_tien", "tam_tinh", "line_total", "tien_vat", "gia_von", "gia_tri")


def _ds(client, h, **params) -> dict:
    r = client.get(GOC, headers=h, params={"moi_trang": 100, **params})
    assert r.status_code == 200, r.text
    return r.json()


def _theo_id(ds: dict) -> dict[int, dict]:
    return {d["id"]: d for d in ds["items"]}


def _dat(phieu_id: int, **gia_tri) -> None:
    with SessionLocal() as db:
        p = db.get(PhieuGiaoHang, phieu_id)
        for k, v in gia_tri.items():
            setattr(p, k, v)
        db.commit()


def _mot(client, h, *, gui: bool = True, so: int = 10):
    """Một khách, một đơn, một phiếu."""
    kh = _khach()
    o, (l,) = _don(kh)
    p = (_gui if gui else _lap)(client, h, kh, (o, l, so))
    return kh, o, l, p


def _ghi_hd(client, h, kh: int, order_id: int, lid: int, qty: int, p: dict, so: str) -> None:
    r = ghi_chung_tu(client, h, kh, [(order_id, lid, _chuyen(p, order_id).id, qty)], so=so)
    assert r.status_code == 201, r.text


def _muoi_trang_thai(client, h) -> dict[str, dict]:
    ra: dict[str, dict] = {}
    ra["nhap"] = _mot(client, h, gui=False)[3]
    for tt in ("cho_duyet", "bi_tra_lai"):
        ra[tt] = _mot(client, h, gui=False)[3]
        _dat(ra[tt]["id"], trang_thai=tt)
    ra["cho_kho"] = _mot(client, h)[3]

    kh = _khach()
    a, (la,) = _don(kh)
    b, (lb,) = _don(kh)
    ra["xuat_mot_phan"] = _gui(client, h, kh, (a, la, 10), (b, lb, 10))
    _xuat(client, h, ra["xuat_mot_phan"], (a, 10))

    kh, o, l, p = _mot(client, h)
    _xuat(client, h, p, (o, 10))
    ra["cho_hoa_don"] = p
    for tt, qty in (("hoa_don_mot_phan", 4), ("hoan_thanh", 10)):
        kh, o, l, p = _mot(client, h)
        _xuat(client, h, p, (o, 10))
        _ghi_hd(client, h, kh, o, l, qty, p, so=f"G4{qty:04d}")
        ra[tt] = p

    kh, o, l, p = _mot(client, h)
    _xuat(client, h, p, (o, 10))
    assert _tra(client, h, p, o, 10).status_code == 200
    assert _ghi_so(client, h, _nhap_tra(client, h, p, o, 10)).status_code == 200
    ra["da_tra_hang"] = p

    p = _mot(client, h)[3]
    r = client.post(f"{GOC}/{p['id']}/huy", headers=h, json={"ly_do": "Khach hoan", "ban": p["ban_sua"]})
    assert r.status_code == 200, r.text
    ra["da_huy"] = p
    return ra


def test_muoi_trang_thai_ham_python_va_bo_loc_sql_cho_cung_ket_qua(client, h):
    tat = _muoi_trang_thai(client, h)
    assert len(tat) == 10
    hien = {}
    for d in _ds(client, h, da_huy=True)["items"]:
        hien[d["id"]] = d["trang_thai_hien"]
    for tt, p in tat.items():
        assert hien[p["id"]] == tt, tt
        assert [d["id"] for d in _ds(client, h, trang_thai=tt)["items"]] == [p["id"]], tt
        assert _xem(client, h, p)["trang_thai_hien"] == tt
    # Mặc định ẩn phiếu đã hủy.
    assert tat["da_huy"]["id"] not in _theo_id(_ds(client, h))


def test_giao_thieu_va_khach_tra_hien_rieng(client, h):
    kh, o, l, p = _mot(client, h)
    _xuat(client, h, p, (o, 6))
    assert _theo_id(_ds(client, h))[p["id"]]["trang_thai_hien"] == "xuat_mot_phan"
    _kho_huy(client, h, p)
    d = _theo_id(_ds(client, h))[p["id"]]
    assert (d["trang_thai_hien"], d["giao_thieu"], d["co_hang_tra"]) == ("cho_hoa_don", True, False)

    kh, o, l, q = _mot(client, h)
    _xuat(client, h, q, (o, 10))
    assert _tra(client, h, q, o, 4).status_code == 200
    assert _ghi_so(client, h, _nhap_tra(client, h, q, o, 4)).status_code == 200
    d = _theo_id(_ds(client, h))[q["id"]]
    assert (d["trang_thai_hien"], d["giao_thieu"], d["co_hang_tra"]) == ("cho_hoa_don", False, True)
    assert _xem(client, h, q)["co_hang_tra"] is True


def test_loc_tim_phan_trang_va_dem_o_may_chu(client, h):
    kh, o, l, p = _mot(client, h)
    _xuat(client, h, p, (o, 10))
    kh2, o2, l2, nhap = _mot(client, h, gui=False)
    mai = _mot(client, h)[3]
    _dat(mai["id"], ngay_giao=date.today() + timedelta(days=3))

    ds = _ds(client, h)
    assert ds["tong"] == 3
    assert ds["dem"] == {"tat_ca": 3, "hom_nay": 2, "cho_hoa_don": 1, "nhap": 1}
    assert [d["id"] for d in _ds(client, h, tab="hom_nay")["items"]] in ([p["id"], nhap["id"]], [nhap["id"], p["id"]])
    assert [d["id"] for d in _ds(client, h, tab="cho_hoa_don")["items"]] == [p["id"]]
    assert [d["id"] for d in _ds(client, h, tab="nhap")["items"]] == [nhap["id"]]
    assert [d["id"] for d in _ds(client, h, khach_id=kh2)["items"]] == [nhap["id"]]
    so_don = _theo_id(ds)[p["id"]]["orders"]
    assert so_don == [{"id": o, "no": so_don[0]["no"], "thuong_mai": False}]
    for q in (p["ma"], so_don[0]["no"].lower()):
        assert [d["id"] for d in _ds(client, h, q=q)["items"]] == [p["id"]], q
    assert [d["id"] for d in _ds(client, h, tu=str(date.today() + timedelta(days=1)))["items"]] == [mai["id"]]
    mot = _ds(client, h, moi_trang=2, trang=2)
    assert (mot["tong"], len(mot["items"]), mot["trang"]) == (3, 1, 2)
    assert _theo_id(ds)[p["id"]]["tam_tinh"] == 10_000


def test_nguoi_lap_thay_phieu_minh_nguoi_khac_phai_xem_duoc_moi_don(client, h):
    p = _mot(client, h)[3]
    xem = _nguoi("g4_xem_rieng", {"phieu_giao_hang": dict(can_read=True)})
    with SessionLocal() as db:
        db.query(RolePermission).filter(RolePermission.module_key == "phieu_giao_hang",
                                        RolePermission.scope == "all",
                                        RolePermission.can_create.is_(False),
                                        RolePermission.role_id == db.query(Role.id).filter(
                                            Role.name == "role-g4_xem_rieng").scalar_subquery()
                                        ).update({"scope": "own"}, synchronize_session=False)
        db.commit()
    assert _ds(client, xem)["tong"] == 0 and _ds(client, xem)["dem"]["tat_ca"] == 0
    assert client.get(f"{GOC}/{p['id']}", headers=xem).status_code == 404
    for duong in ("so-kho", "nhat-ky", "du-lieu-in"):
        assert client.get(f"{GOC}/{p['id']}/{duong}", headers=xem).status_code == 404, duong


def _so_cau(client, h) -> int:
    dem = [0]

    def nghe(*_a):
        dem[0] += 1

    event.listen(engine, "before_cursor_execute", nghe)
    try:
        _ds(client, h)
    finally:
        event.remove(engine, "before_cursor_execute", nghe)
    return dem[0]


def test_so_cau_danh_sach_khong_tang_theo_so_dong(client, h):
    kh, o, l, p = _mot(client, h)
    _xuat(client, h, p, (o, 10))
    it = _so_cau(client, h)
    for _ in range(3):
        kh, o, l, q = _mot(client, h)
        _xuat(client, h, q, (o, 10))
    assert _so_cau(client, h) == it


def test_thieu_xem_tien_khong_co_so_tien_o_json_excel_in_nhat_ky(client, h):
    kh, o, l, p = _mot(client, h)
    _xuat(client, h, p, (o, 10))
    mu = _nguoi("g4_mu_tien", {"phieu_giao_hang": dict(can_read=True)})
    for url in (GOC, f"{GOC}/{p['id']}", f"{GOC}/{p['id']}/so-kho", f"{GOC}/{p['id']}/nhat-ky",
                f"{GOC}/{p['id']}/du-lieu-in"):
        r = client.get(url, headers=mu)
        assert r.status_code == 200, r.text
        assert not [t for t in KHOA_TIEN if t in r.text], (url, r.text)
        assert "10000" not in r.text and "10.000" not in r.text, (url, r.text)

    def o_excel(nguoi):
        r = client.get(f"{GOC}/xuat-excel", headers=nguoi)
        assert r.status_code == 200, r.text
        return [c for dong in load_workbook(BytesIO(r.content)).active.iter_rows(values_only=True) for c in dong]

    co, khong = o_excel(h), o_excel(mu)
    assert p["ma"] in co and 10_000 in co and "Tạm tính chưa thuế" in co
    assert p["ma"] in khong and 10_000 not in khong and "Tạm tính chưa thuế" not in khong
    assert client.get(f"{GOC}/{p['id']}/du-lieu-in", headers=h).json()["dong"][0]["thanh_tien"] == 10_000


def test_du_lieu_in_mot_don_va_nhieu_don(client, h):
    kh = _khach()
    a, (la,) = _don(kh)
    b, (lb,) = _don(kh)
    p = _gui(client, h, kh, (a, la, 10), (b, lb, 5))
    r = client.get(f"{GOC}/{p['id']}/du-lieu-in", headers=h)
    assert r.status_code == 400, r.text  # kho chưa ghi sổ thì chưa có số để in
    _xuat(client, h, p, (a, 10), (b, 5))
    ra = client.get(f"{GOC}/{p['id']}/du-lieu-in", headers=h).json()
    assert [d["so_xuat"] for d in ra["dong"]] == [10, 5]
    assert [d["so_luong"] for d in ra["dong"]] == [10, 5]
    assert [d["order_id"] for d in ra["dong"]] == [a, b]
    assert [x["id"] for x in ra["orders"]] == [a, b]
    assert all(d["order_no"] and d["ma_hang"] and d["ten"] == "Hop" and d["dvt"] == "hop" for d in ra["dong"])
    assert len(ra["so_phieu"]) == 1 and ra["ngay"] and ra["khach_ten"]
    assert sum(d["thanh_tien"] for d in ra["dong"]) == 15_000
    # Mẫu 02-VT in cột "Yêu cầu" và dòng "Xuất tại kho".
    assert [d["so_yeu_cau"] for d in ra["dong"]] == [10, 5] and ra["kho_ten"]


def test_so_kho_va_nhat_ky(client, h):
    kh, o, l, p = _mot(client, h)
    assert client.get(f"{GOC}/{p['id']}/so-kho", headers=h).json() == []
    _xuat(client, h, p, (o, 10))
    (d,) = client.get(f"{GOC}/{p['id']}/so-kho", headers=h).json()
    assert d["loai"] == "XUAT" and d["so_luong"] == 10 and d["order_id"] == o and d["phieu_ma"] and d["voucher_id"]
    r = client.post(f"{GOC}/{p['id']}/in", headers=h, json={"mau": "khong_gia"})
    assert r.status_code == 204, r.text
    cau = " | ".join(x["noi_dung"] for x in client.get(f"{GOC}/{p['id']}/nhat-ky", headers=h).json())
    assert "02-VT" in cau and "Xác nhận" in cau and d["phieu_ma"] in cau


def test_luot_chua_ghi_tick_san_luot_cua_phieu_va_noi_ro_don_chua_chot(client, h):
    kh = _khach()
    a, (la,) = _don(kh)
    b, (lb,) = _don(kh)
    khac = _don(kh)[0]
    p = _gui(client, h, kh, (a, la, 10), (b, lb, 10))
    q = _gui(client, h, kh, (khac, _lid(khac), 10))
    _xuat(client, h, p, (a, 10))
    _xuat(client, h, q, (khac, 10))
    r = client.get("/api/hoa-don-ban/luot-chua-ghi", headers=h,
                   params={"customer_id": kh, "phieu_giao_hang_id": p["id"]})
    assert r.status_code == 200, r.text
    theo = {x["order_id"]: x for x in r.json()}
    assert (theo[a]["cua_phieu"], theo[a]["phieu_giao_hang_ma"]) == (True, p["ma"])
    assert (theo[khac]["cua_phieu"], theo[khac]["phieu_giao_hang_ma"]) == (False, q["ma"])
    assert b not in theo
    don = {x["id"]: x for x in _xem(client, h, p)["orders"]}
    assert don[a]["chua_ghi_duoc_vi"] is None
    assert "chưa xuất" in don[b]["chua_ghi_duoc_vi"]


def _lid(order_id: int) -> int:
    from app.models.order import OrderLine

    with SessionLocal() as db:
        return db.query(OrderLine.id).filter(OrderLine.order_id == order_id).scalar()


def _yc_giao(p: dict, order_id: int) -> int:
    with SessionLocal() as db:
        return db.query(DeliveryRequest.id).filter(
            DeliveryRequest.phieu_giao_hang_id == p["id"], DeliveryRequest.order_id == order_id).scalar()


def _don_cung_hang(khach: int, mau_line_id: int, so: str) -> tuple[int, int]:
    """Thêm một đơn lấy đúng mã thành phẩm của dòng đơn `mau_line_id`."""
    with SessionLocal() as db:
        goc = db.get(OrderLine, mau_line_id)
        o = Order(order_no=so, customer_id=khach, status=STATUS_ORDERED, delivery_address="1 Le Loi")
        o.lines.append(OrderLine(description=goc.description, qty=100, don_vi_tinh="hop", line_total=100_000,
                                 vat_pct_estimate=0, thanh_pham_id=goc.thanh_pham_id))
        db.add(o)
        db.commit()
        return o.id, o.lines[0].id


def test_in_o_don_ban_cua_phieu_nhieu_don_khong_lan_so_don_khac(client, h):
    kh = _khach()
    a, (la,) = _don(kh, ("Hop chung", 100, None), ton=30)
    b, lb = _don_cung_hang(kh, la, "DH-G4-B")
    p = _gui(client, h, kh, (a, la, 8), (b, lb, 7))
    _xuat(client, h, p, (a, 8), (b, 7))
    for oid, so in ((a, 8), (b, 7)):
        r = client.get(f"/api/orders/{oid}/yeu-cau-giao/{_yc_giao(p, oid)}/phieu-xuat", headers=h)
        assert r.status_code == 200, r.text
        assert [x["so_xuat"] for x in r.json()["thuc_xuat"]] == [so], oid
    assert [d["so_xuat"] for d in client.get(f"{GOC}/{p['id']}/du-lieu-in", headers=h).json()["dong"]] == [8, 7]


def test_in_phieu_mot_don_ra_cung_so_voi_in_o_don_ban(client, h):
    kh = _khach()
    o, (ruot, bia) = _don(kh, ("Ruot", 50, "Cuon sach"), ("Bia", 50, "Cuon sach"))
    p = _gui(client, h, kh, (o, ruot, 20))
    _xuat(client, h, p, (o, 20))
    cu = client.get(f"/api/orders/{o}/yeu-cau-giao/{_yc_giao(p, o)}/phieu-xuat", headers=h).json()
    moi = client.get(f"{GOC}/{p['id']}/du-lieu-in", headers=h).json()
    for k in ("so_phieu", "ngay", "nguoi_mua", "khach_dia_chi", "khach_dien_thoai", "khach_ma_so_thue"):
        assert moi[k] == cu[k], k
    (dong,) = moi["dong"]
    (tx,) = [x for x in cu["thuc_xuat"] if x["order_line_id"] == ruot]
    assert (dong["so_luong"], dong["so_xuat"], dong["ma_hang"]) == (tx["so_luong"], tx["so_xuat"], tx["ma_hang"])
    # Ruột và bìa in một dòng, tên và đơn vị như mẫu đang in (theo nhãn gộp), tiền của cả cụm.
    assert (dong["ten"], dong["dvt"], dong["thanh_tien"]) == ("Cuon sach", "cuon", 40_000)


def test_ban_in_lay_dien_thoai_dia_chi_cua_phieu_khi_khach_chua_khai(client, h):
    from app.db import SessionLocal
    from app.models.customer import Customer
    from app.models.delivery import DeliveryRequest
    from app.models.phieu_giao_hang import PhieuGiaoHang

    kh = _khach()
    o, (la,) = _don(kh)
    p = _gui(client, h, kh, (o, la, 5))
    _xuat(client, h, p, (o, 5))
    with SessionLocal() as db:
        for chung_tu in (db.get(PhieuGiaoHang, p["id"]), db.get(DeliveryRequest, _yc_giao(p, o))):
            chung_tu.dia_chi, chung_tu.sdt_nguoi_nhan = "12 Le Loi", "0901234567"
        db.commit()

    def hai_duong() -> list:
        cu = client.get(f"/api/orders/{o}/yeu-cau-giao/{_yc_giao(p, o)}/phieu-xuat", headers=h).json()
        moi = client.get(f"{GOC}/{p['id']}/du-lieu-in", headers=h).json()
        return [(x["khach_dia_chi"], x["khach_dien_thoai"]) for x in (moi, cu)]

    assert hai_duong() == [("12 Le Loi", "0901234567")] * 2
    with SessionLocal() as db:
        khach = db.get(Customer, kh)
        khach.address, khach.phone = "Lo C7", "02873000000"
        db.commit()
    assert hai_duong() == [("Lo C7", "02873000000")] * 2


def test_ngan_hoa_don_ghi_so_phieu_giao_thay_ma_luot(client, h):
    kh = _khach()
    a, (la,) = _don(kh)
    p = _gui(client, h, kh, (a, la, 10))
    _xuat(client, h, p, (a, 10))
    r = ghi_hoa_don_don(client, h, a, number="PGH-LUOT-1")
    assert r.status_code == 201, r.text
    xem = client.get(f"/api/hoa-don-ban/{r.json()['id']}", headers=h)
    assert xem.status_code == 200, xem.text
    assert [d["luot_ma"] for d in xem.json()["lines"]] == [p["ma"]]
