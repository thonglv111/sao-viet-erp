"""Giao hàng kiểu In Hà Phương (docs/design-giao-hang-ha-phuong.md) — chỉ bản cài bật `giao_hang_hp`."""
from __future__ import annotations

from datetime import date

import pytest

from app.config import settings
from app.db import SessionLocal
from app.models.customer import Customer
from app.models.delivery import DeliveryRequest
from app.models.department import Department
from app.models.giao_hang_hp import PhuongThucGiaoHp
from app.models.order import Order
from app.models.stock_lot import StockLot
from app.models.stock_request import StockRequest, StockRequestLine
from app.models.thuong_mai import LuotXuatThuongMai
from app.models.user import User

from tests.test_giao_hang_api import _admin, _don_da_chot, _nap_ton
from tests.test_xuat_hang_don_ban import _gan_ho_so_admin


@pytest.fixture
def hp(monkeypatch):
    """Cấu hình In Hà Phương: tắt Giao hàng cũ, bật thương mại + giao hàng kiểu Hà Phương."""
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai,giao_hang_hp")


def _nguoi_giao(ma: str, co_bo_phan: bool = True) -> int:
    db = SessionLocal()
    try:
        d = Department(name=f"Tổ giao {ma}", code=f"GH{ma}", la_giao_hang=co_bo_phan)
        db.add(d)
        db.flush()
        u = User(username=f"giao_{ma}", name=f"Tài xế {ma}", password_hash="x", department_id=d.id)
        db.add(u)
        db.commit()
        return u.id
    finally:
        db.close()


def _dvvc(client, h, ten: str) -> int:
    """Thêm đơn vị vận chuyển ngay ở danh sách riêng (không dính nhà cung cấp)."""
    r = client.post("/api/giao-hang-hp/don-vi-van-chuyen", headers=h, json={"ten": ten})
    assert r.status_code == 201, r.text
    return r.json()["id"]


GOC = "/api/phieu-giao-hang"


def _than_phieu(oid, lid, qty, pt) -> dict:
    with SessionLocal() as db:
        khach = db.get(Order, oid).customer_id
    body = {"customer_id": khach, "ngay_giao": date.today().isoformat(), "dia_chi": "12 Le Loi",
            "dong": [{"order_id": oid, "order_line_id": lid, "so_luong": qty}]}
    if pt is not None:
        body["phuong_thuc"] = pt
    return body


def _lap(client, h, oid, lid, qty, pt):
    return client.post(GOC, headers=h, json=_than_phieu(oid, lid, qty, pt))


def _xuat(client, h, oid, lid, qty, pt):
    """Lập phiếu rồi xác nhận. Trả câu trả lời của bước đầu tiên bị từ chối, không thì của bước xác nhận."""
    r = _lap(client, h, oid, lid, qty, pt)
    if r.status_code != 201:
        return r
    p = r.json()
    return client.post(f"{GOC}/{p['id']}/xac-nhan", headers=h, json={"ban": p["ban_sua"]})


def _de_nghi(phieu_id: int) -> StockRequest:
    with SessionLocal() as db:
        return db.query(StockRequest).filter(StockRequest.phieu_giao_hang_id == phieu_id).one()


def test_tat_phan_he_thi_404_va_svn_y_nguyen(client, monkeypatch):
    """Sao Việt Nhật (mặc định): không có đường nào của giao hàng HP, không danh mục xe mới."""
    monkeypatch.setattr(settings, "phan_he_bat", "")
    h = _admin(client)
    assert client.get("/api/xe-giao-hang", headers=h).status_code == 404
    assert client.get("/api/giao-hang-hp/nguoi-giao", headers=h).status_code == 404
    assert client.get("/api/giao-hang-hp/cuoc-cho-chi", headers=h).status_code == 404
    perms = client.get("/api/auth/permissions", headers=h).json()
    assert "giao_hang_hp" in perms["phan_he_tat"]
    # Ô quyền vẫn seed trong DB, chỉ không ai có quyền khi tắt nên ma trận không bày dòng đó.
    from app.models.module import Module
    with SessionLocal() as db:
        assert db.query(Module).filter_by(key="xe_giao_hang").count() == 1
    mods = {m["key"] for m in client.get("/api/rbac/modules", headers=h).json()}
    assert "xe_giao_hang" not in mods


def test_danh_muc_xe_va_nguoi_phu_trach(client, hp):
    h = _admin(client)
    uid = _nguoi_giao("A")
    ngoai = _nguoi_giao("B", co_bo_phan=False)
    r = client.post("/api/xe-giao-hang", headers=h, json={"ma": "29C-123.45", "ten": "Xe tải nhỏ",
                                                          "nguoi_phu_trach_id": ngoai})
    assert r.status_code == 422 and "bộ phận giao hàng" in r.json()["detail"]
    r = client.post("/api/xe-giao-hang", headers=h, json={"ma": "29C-123.45", "ten": "Xe tải nhỏ",
                                                          "nguoi_phu_trach_id": uid})
    assert r.status_code == 201, r.text
    xe_id = r.json()["id"]
    ds = client.get("/api/xe-giao-hang", headers=h).json()["items"]
    assert ds[0]["nguoi_phu_trach_ten"] == "Tài xế A"
    nguoi = client.get("/api/giao-hang-hp/nguoi-giao", headers=h).json()["items"]
    assert [(n["id"], n["xe_id"]) for n in nguoi] == [(uid, xe_id)]


def test_xuat_hang_bat_chon_cach_giao(client, hp):
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="HP1", qty=1000)
    assert _xuat(client, h, oid, lid, 10, None).status_code == 400
    r = _xuat(client, h, oid, lid, 10, {"loai": "noi_bo"})
    assert r.status_code == 400 and "người giao" in r.json()["detail"]
    ngoai = _nguoi_giao("C", co_bo_phan=False)
    r = _xuat(client, h, oid, lid, 10, {"loai": "noi_bo", "nguoi_giao_id": ngoai})
    assert r.status_code == 400
    r = _xuat(client, h, oid, lid, 10, {"loai": "dich_vu", "don_vi_vc_id": 987654, "tien_cuoc": 50000})
    assert r.status_code == 400 and "Đơn vị vận chuyển" in r.json()["detail"]

    uid = _nguoi_giao("D")
    r = _xuat(client, h, oid, lid, 10, {"loai": "noi_bo", "nguoi_giao_id": uid})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["trang_thai"] == "da_gui_kho"
    assert p["cach_giao"]["loai"] == "noi_bo" and p["cach_giao"]["nguoi_giao_ten"] == "Tài xế D"
    ds = client.get(f"/api/giao-hang-hp/don/{oid}", headers=h).json()["items"]
    assert len(ds) == 1 and ds[0]["loai"] == "noi_bo" and ds[0]["ma_lan_xuat"] == p["ma"]
    with SessionLocal() as db:
        pt = db.query(PhuongThucGiaoHp).filter_by(phieu_giao_hang_id=p["id"]).one()
        assert pt.order_id is None and pt.nguoi_chon_id is not None
    dong = client.get(GOC, headers=h).json()["items"][0]
    assert dong["cach_giao"] == "noi_bo" and dong["nguoi_giao_ten"] == "Tài xế D"


def test_nhap_chua_chon_cach_giao_luu_duoc_va_chua_vao_don(client, hp):
    """Nháp được dở dang; nháp chưa gửi kho thì không hiện ở đơn và cước chưa chờ chi."""
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="HPNHAP", qty=100)
    r = _lap(client, h, oid, lid, 10, None)
    assert r.status_code == 201, r.text
    assert r.json()["cach_giao"] is None
    vc = _dvvc(client, h, "GHN nháp")
    p = client.put(f"{GOC}/{r.json()['id']}", headers=h, json={
        **_than_phieu(oid, lid, 10, {"loai": "dich_vu", "don_vi_vc_id": vc}), "ban": r.json()["ban_sua"]}).json()
    assert p["cach_giao"]["don_vi_vc_id"] == vc and p["cach_giao"]["tien_cuoc"] is None
    r = client.post(f"{GOC}/{p['id']}/xac-nhan", headers=h, json={"ban": p["ban_sua"]})
    assert r.status_code == 400 and "tiền cước" in r.json()["detail"]
    r = client.put(f"{GOC}/{p['id']}", headers=h, json={
        **_than_phieu(oid, lid, 10, {"loai": "dich_vu", "don_vi_vc_id": vc, "tien_cuoc": 15000}),
        "ban": p["ban_sua"]})
    assert r.status_code == 200, r.text
    assert client.get("/api/giao-hang-hp/cuoc-cho-chi", headers=h).json()["items"] == []
    assert client.get(f"/api/giao-hang-hp/don/{oid}", headers=h).json()["items"] == []
    assert client.get(f"/api/giao-hang-hp/moi-nhat?order_ids={oid}", headers=h).json()["items"] == {}


def test_cach_giao_tra_yeu_cau_giao_cua_tung_lan_xuat(client, hp):
    """Bảng Lần xuất ghép cột Cách giao theo id yêu cầu giao, không dò theo mã."""
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="HPYC", qty=1000)
    vc = _dvvc(client, h, "Ahamove")
    for qty, pt in ((10, {"loai": "khong_giao"}), (20, {"loai": "dich_vu", "don_vi_vc_id": vc, "tien_cuoc": 0})):
        r = _xuat(client, h, oid, lid, qty, pt)
        assert r.status_code == 200, r.text
    yc = client.get(f"/api/orders/{oid}/tien-do", headers=h).json()["yeu_cau"]
    theo_so = {y["dong"][0]["qty"]: y["id"] for y in yc}
    ds = client.get(f"/api/giao-hang-hp/don/{oid}", headers=h).json()["items"]
    assert {d["loai"]: d["delivery_request_id"] for d in ds} == {"khong_giao": theo_so[10], "dich_vu": theo_so[20]}


def test_cuoc_mot_lan_cho_ca_phieu_nhieu_don(client, hp):
    """Một phiếu gom hai đơn: một khoản cước, hàng chờ chi hiện số phiếu và cả hai đơn."""
    _gan_ho_so_admin()
    h = _admin(client)
    a, la = _don_da_chot(suffix="HPG1", qty=100)
    b, lb = _don_da_chot(suffix="HPG2", qty=100)
    with SessionLocal() as db:
        db.get(Order, b).customer_id = db.get(Order, a).customer_id
        db.commit()
    vc = _dvvc(client, h, "Xe tải anh Hai")
    than = _than_phieu(a, la, 10, {"loai": "dich_vu", "don_vi_vc_id": vc, "tien_cuoc": 70000})
    than["dong"].append({"order_id": b, "order_line_id": lb, "so_luong": 20})
    p = client.post(GOC, headers=h, json=than).json()
    r = client.post(f"{GOC}/{p['id']}/xac-nhan", headers=h, json={"ban": p["ban_sua"]})
    assert r.status_code == 200, r.text
    cho = client.get("/api/giao-hang-hp/cuoc-cho-chi", headers=h).json()["items"]
    # Mỗi số đơn đi kèm id để Kế toán bấm mở.
    for c in cho:
        assert [client.get(f"/api/orders/{i}", headers=h).json()["order_no"] for i in c["don_ids"]] == c["don"]
    assert [(c["phieu_ma"], c["don"], c["con"], c["order_id"]) for c in cho] == [
        (p["ma"], ["DH-GH-HPG1", "DH-GH-HPG2"], 70000, None)]
    for oid in (a, b):
        assert [d["ma_lan_xuat"] for d in
                client.get(f"/api/giao-hang-hp/don/{oid}", headers=h).json()["items"]] == [p["ma"]]
        r = client.get(f"/api/orders?don_vi_vc={vc}&size=100", headers=h)
        assert oid in {x["id"] for x in r.json()["items"]}
    moi = client.get(f"/api/giao-hang-hp/moi-nhat?order_ids={a},{b}", headers=h).json()["items"]
    assert {k: v["don_vi_vc_ten"] for k, v in moi.items()} == {str(a): "Xe tải anh Hai", str(b): "Xe tải anh Hai"}

    # Huỷ phiếu giao ⇒ hết cước chờ chi.
    p = client.get(f"{GOC}/{p['id']}", headers=h).json()
    r = client.post(f"{GOC}/{p['id']}/huy", headers=h, json={"ban": p["ban_sua"], "ly_do": "Khách hoãn"})
    assert r.status_code == 200, r.text
    assert client.get("/api/giao-hang-hp/cuoc-cho-chi", headers=h).json()["items"] == []
    assert client.get(f"/api/giao-hang-hp/don/{a}", headers=h).json()["items"] == []


def test_cuoc_va_lan_xuat_cu_van_xem_va_chi_duoc(client, hp):
    """Cách giao ghi trước khi có phiếu (theo đơn, trỏ yêu cầu kho) vẫn ở hàng chờ chi và ở đơn."""
    _gan_ho_so_admin()
    h = _admin(client)
    oid, _lid = _don_da_chot(suffix="HPCU", qty=100)
    vc = _dvvc(client, h, "VC cũ")
    with SessionLocal() as db:
        db.add(PhuongThucGiaoHp(order_id=oid, loai="dich_vu", don_vi_vc_id=vc, tien_cuoc=25000,
                                ma_lan_xuat="XK-CU-1"))
        db.commit()
    cho = client.get("/api/giao-hang-hp/cuoc-cho-chi", headers=h).json()["items"]
    assert [(c["order_id"], c["phieu_ma"], c["don"], c["ma_lan_xuat"], c["con"]) for c in cho] == [
        (oid, None, ["DH-GH-HPCU"], "XK-CU-1", 25000)]
    assert client.get(f"/api/giao-hang-hp/don/{oid}", headers=h).json()["items"][0]["tien_cuoc"] == 25000


def test_duong_xuat_hang_cu_da_go(client, hp):
    h = _admin(client)
    assert client.post("/api/giao-hang-hp/xuat-hang", headers=h, json={}).status_code == 404
    mods = {m["key"] for m in client.get("/api/rbac/modules", headers=h).json()}
    assert "phieu_giao_hang" in mods


def test_cuoc_vao_hang_cho_chi_va_lap_phieu_chi(client, hp):
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="HP2", qty=1000)
    vc = _dvvc(client, h, "Viettel Post")
    assert [d["id"] for d in client.get("/api/giao-hang-hp/don-vi-van-chuyen", headers=h).json()["items"]] == [vc]
    for qty, cuoc in ((10, 30000), (20, 45000)):
        r = _xuat(client, h, oid, lid, qty, {"loai": "dich_vu", "don_vi_vc_id": vc, "tien_cuoc": cuoc,
                                              "ma_van_don": "VD1"})
        assert r.status_code == 200, r.text
    moi = client.get(f"/api/giao-hang-hp/moi-nhat?order_ids={oid}", headers=h).json()["items"]
    assert moi[str(oid)]["tien_cuoc"] == 45000 and moi[str(oid)]["don_vi_vc_ten"] == "Viettel Post"

    cho = client.get("/api/giao-hang-hp/cuoc-cho-chi", headers=h).json()["items"]
    assert [c["con"] for c in cho] == [30000, 45000]
    muc = client.post("/api/muc-thu-chi", headers=h, json={"ten": "Cước vận chuyển", "loai": "chi"}).json()["id"]
    r = client.post("/api/giao-hang-hp/cuoc-cho-chi/phieu-chi", headers=h, json={
        "dong": [{"phuong_thuc_giao_hp_id": c["phuong_thuc_giao_hp_id"], "amount": c["con"]} for c in cho],
        "voucher_type": "cash", "voucher_date": date.today().isoformat(), "muc_thu_chi_id": muc})
    assert r.status_code == 201, r.text
    pc = r.json()
    assert pc["amount"] == 75000 and pc["cash_recipient_name"] == "Viettel Post"
    assert client.get("/api/giao-hang-hp/cuoc-cho-chi", headers=h).json()["items"] == []

    # Huỷ phiếu chi ⇒ cước quay lại hàng chờ.
    r = client.post(f"/api/accounting/payment-vouchers/{pc['id']}/cancel", headers=h, json={"reason": "Lập nhầm"})
    assert r.status_code == 200, r.text
    assert len(client.get("/api/giao-hang-hp/cuoc-cho-chi", headers=h).json()["items"]) == 2


def test_tien_cuoc_xoa_khi_khong_quyen_phieu_chi(client, hp, monkeypatch):
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="HP3", qty=1000)
    vc = _dvvc(client, h, "GHTK")
    assert _xuat(client, h, oid, lid, 10, {"loai": "dich_vu", "don_vi_vc_id": vc, "tien_cuoc": 20000}).status_code == 200
    from app.services.rbac_service import AuthorizationService

    goc = AuthorizationService.can
    monkeypatch.setattr(AuthorizationService, "can",
                        lambda self, u, m, a: False if m == "phieu_chi" else goc(self, u, m, a))
    ds = client.get(f"/api/giao-hang-hp/don/{oid}", headers=h).json()["items"]
    assert ds[0]["tien_cuoc"] is None and ds[0]["don_vi_vc_ten"] == "GHTK"


def test_don_thuong_mai_ghi_cach_giao_theo_luot(client, hp):
    from tests.test_luot_xuat_thuong_mai import _don_chot, _hang, _kho, _nhap

    _gan_ho_so_admin()
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-GH", gia=5000)
    kho = _kho(client, h, "Kho CH GH")
    _nhap(client, h, kho, hid, dv, 10, 3000)
    d = _don_chot(client, h, hid, dv, qty=5, kh="KH giao HP")
    ol = d["lines"][0]["id"]
    # Đường xuất riêng của đơn thương mại đóng lại, mọi lần xuất đi qua phiếu.
    r = client.post(f"/api/thuong-mai/don/{d['id']}/xuat", headers=h, json={
        "kho_id": kho, "lines": [{"order_line_id": ol, "qty": 2}], "phuong_thuc": {"loai": "khong_giao"}})
    assert r.status_code == 409 and "Phiếu giao hàng" in r.json()["detail"]

    than = _than_phieu(d["id"], ol, 2, {"loai": "khong_giao"})
    than["kho_id"] = kho
    p = client.post(GOC, headers=h, json=than).json()
    r = client.post(f"{GOC}/{p['id']}/xac-nhan", headers=h, json={"ban": p["ban_sua"]})
    assert r.status_code == 200, r.text
    luot = client.get(f"/api/thuong-mai/don/{d['id']}/xuat", headers=h).json()["luot"]
    ds = client.get(f"/api/giao-hang-hp/don/{d['id']}", headers=h).json()["items"]
    assert ds[0]["loai"] == "khong_giao" and ds[0]["luot_xuat_tm_id"] == luot[0]["id"]
    assert ds[0]["ma_lan_xuat"] == p["ma"]


def test_ban_nhanh_xuat_ngay_ghi_cach_giao_len_phieu(client, hp):
    from tests.test_luot_xuat_thuong_mai import _hang, _kho, _nhap

    _gan_ho_so_admin()
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-NHANH", gia=5000)
    kho = _kho(client, h, "Kho nhanh")
    _nhap(client, h, kho, hid, dv, 10, 3000)
    with SessionLocal() as db:
        k = Customer(code="KH-NHANH-HP", name="KH nhanh HP")
        db.add(k)
        db.commit()
        khach = k.id
    uid = _nguoi_giao("N")
    than = {"customer_id": khach, "lines": [{"hang_id": hid, "dvt": dv, "qty": 2}], "dia_chi_giao": "12 Le Loi",
            "xuat": {"kho_id": kho, "ghi_so": False, "phuong_thuc": {"loai": "noi_bo"}}}
    r = client.post("/api/thuong-mai/ban-nhanh", headers=h, json=than)
    assert r.status_code == 400 and "người giao" in r.json()["detail"]
    than["xuat"]["phuong_thuc"]["nguoi_giao_id"] = uid
    r = client.post("/api/thuong-mai/ban-nhanh", headers=h, json=than)
    assert r.status_code == 201, r.text
    ds = client.get(f"/api/giao-hang-hp/don/{r.json()['id']}", headers=h).json()["items"]
    assert [(x["loai"], x["nguoi_giao_id"]) for x in ds] == [("noi_bo", uid)]
    with SessionLocal() as db:
        from app.models.notification import Notification

        assert db.query(Notification).filter_by(user_id=uid, loai="giao_hang_hp").count() == 1


def test_loc_don_hang_ban_theo_cach_giao_va_nguoi_giao(client, hp):
    """Nút Lọc của Đơn hàng bán: đơn có ít nhất một lần xuất khớp cách giao / người giao / đơn vị VC."""
    from tests.test_luot_xuat_thuong_mai import _don_chot, _hang

    h = _admin(client)
    hid, dv = _hang(client, h, "TM-LOC", gia=5000)
    a = _don_chot(client, h, hid, dv, qty=1, kh="KH lọc A")["id"]
    b = _don_chot(client, h, hid, dv, qty=1, kh="KH lọc B")["id"]
    c = _don_chot(client, h, hid, dv, qty=1, kh="KH lọc C")["id"]
    uid = _nguoi_giao("L")
    vc = _dvvc(client, h, "VC lọc")
    with SessionLocal() as db:
        db.add_all([
            PhuongThucGiaoHp(order_id=a, loai="noi_bo", nguoi_giao_id=uid),
            PhuongThucGiaoHp(order_id=b, loai="dich_vu", don_vi_vc_id=vc, tien_cuoc=0),
            PhuongThucGiaoHp(order_id=c, loai="khong_giao"),
        ])
        db.commit()

    def ds(qs):
        # Đơn thương mại xem ở màn riêng (`loai=thuong_mai`, đợt 30/11): mặc định danh sách là đơn sản xuất.
        r = client.get(f"/api/orders?{qs}&loai=thuong_mai&size=100", headers=h)
        assert r.status_code == 200, r.text
        return {x["id"] for x in r.json()["items"]} & {a, b, c}

    assert ds("cach_giao=noi_bo") == {a}
    assert ds("cach_giao=khong_giao") == {c}
    assert ds(f"nguoi_giao={uid}") == {a}
    assert ds(f"don_vi_vc={vc}") == {b}
    assert ds(f"cach_giao=noi_bo&nguoi_giao={uid}") == {a}
    assert client.get("/api/orders?cach_giao=xe_om&loai=thuong_mai", headers=h).status_code == 422


def test_danh_sach_don_vi_van_chuyen_them_bo_ngay_o_hop_xuat(client, hp):
    """Đơn vị vận chuyển là danh sách riêng: gợi ý hãng phổ biến, thêm trùng tên dùng lại, bỏ đơn vị đã
    giao thì chỉ ẩn (lịch sử còn tên), chưa giao thì xoá hẳn; thêm lại tên đã bỏ thì bật lại dòng cũ."""
    _gan_ho_so_admin()
    h = _admin(client)
    url = "/api/giao-hang-hp/don-vi-van-chuyen"
    dau = client.get(url, headers=h).json()
    assert dau["items"] == [] and "Viettel Post" in dau["goi_y"]

    vt = _dvvc(client, h, "Viettel Post")
    assert _dvvc(client, h, "  viettel   post ") == vt
    sau = client.get(url, headers=h).json()
    assert [d["ten"] for d in sau["items"]] == ["Viettel Post"] and "Viettel Post" not in sau["goi_y"]
    assert client.post(url, headers=h, json={"ten": "   "}).status_code == 400

    rieng = _dvvc(client, h, "Xe ôm anh Tư")
    assert client.delete(f"{url}/{rieng}", headers=h).status_code == 204
    assert rieng not in [d["id"] for d in client.get(f"{url}?ca_da_bo=true", headers=h).json()["items"]]

    oid, lid = _don_da_chot(suffix="HP9", qty=100)
    assert _xuat(client, h, oid, lid, 5, {"loai": "dich_vu", "don_vi_vc_id": vt, "tien_cuoc": 10000}).status_code == 200
    assert client.delete(f"{url}/{vt}", headers=h).status_code == 204
    assert client.get(url, headers=h).json()["items"] == []
    da_bo = client.get(f"{url}?ca_da_bo=true", headers=h).json()["items"]
    assert [(d["id"], d["active"]) for d in da_bo] == [(vt, False)]
    assert client.get(f"/api/giao-hang-hp/don/{oid}", headers=h).json()["items"][0]["don_vi_vc_ten"] == "Viettel Post"
    r = _xuat(client, h, oid, lid, 5, {"loai": "dich_vu", "don_vi_vc_id": vt, "tien_cuoc": 10000})
    assert r.status_code == 400
    assert _dvvc(client, h, "Viettel Post") == vt
    assert client.delete(f"{url}/987654", headers=h).status_code == 404


def test_them_bo_don_vi_van_chuyen_can_quyen_sua_don_ban(client, hp):
    """Chỉ xem Đơn hàng bán thì đọc được danh sách, không thêm hay bỏ được (ô Sửa mới xuất hàng được)."""
    from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
    from app.repositories.user_repo import UserRepository
    from app.security import create_access_token, hash_password

    _gan_ho_so_admin()
    vt = _dvvc(client, _admin(client), "Ahamove")
    db = SessionLocal()
    try:
        dept = DepartmentRepository(db).get_by_name("Sản xuất")
        roles = RoleRepository(db)
        role = roles.create(name="Vai chỉ xem đơn bán", department_id=dept.id)
        roles.set_permission(role_id=role.id, module_key="don_hang_ban", scope="all", can_read=True)
        users = UserRepository(db)
        u = users.create(username="chi-xem-dhb", name="chi-xem-dhb", password_hash=hash_password("x"))
        users.set_assignment(u, department_id=dept.id, role_id=role.id, is_active=True)
        h = {"Authorization": f"Bearer {create_access_token(str(u.id))}"}
    finally:
        db.close()
    url = "/api/giao-hang-hp/don-vi-van-chuyen"
    assert client.get(url, headers=h).status_code == 200
    assert client.post(url, headers=h, json={"ten": "GHN"}).status_code == 403
    assert client.delete(f"{url}/{vt}", headers=h).status_code == 403


# ── Không cho tồn kho âm ────────────────────────────────────────────────────────
_KHONG_GIAO = {"loai": "khong_giao"}


def _dem(*model):
    with SessionLocal() as db:
        return [db.query(m).count() for m in model]


def _dem_xuat() -> int:
    with SessionLocal() as db:
        return db.query(StockRequest).filter(StockRequest.loai == "XUAT").count()


def test_san_xuat_qua_ton_bi_chan_truoc_khi_tao_yeu_cau_kho(client, hp):
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="AM1", qty=100, nap_ton=False)
    _nap_ton(oid, so=30)
    hang = client.get(f"{GOC}/hang-cua-don", headers=h, params={"order_ids": oid}).json()
    assert hang[0]["ton"] == 30 and hang[0]["giao_duoc"] == 30
    truoc = _dem(StockRequest, DeliveryRequest)
    r = _xuat(client, h, oid, lid, 31, _KHONG_GIAO)
    assert r.status_code == 400 and "30" in r.json()["detail"], r.text
    assert _dem(StockRequest, DeliveryRequest) == truoc


def test_thuong_mai_qua_ton_bi_chan_truoc_khi_tao_yeu_cau_kho(client, hp):
    from tests.test_luot_xuat_thuong_mai import _don_chot, _hang, _kho, _nhap

    _gan_ho_so_admin()
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-AM", gia=5000)
    kho = _kho(client, h, "Kho âm")
    _nhap(client, h, kho, hid, dv, 3, 3000)
    d = _don_chot(client, h, hid, dv, qty=10, kh="KH âm TM")
    ol = d["lines"][0]["id"]
    hang = client.get(f"{GOC}/hang-cua-don", headers=h, params={"order_ids": d["id"], "kho_id": kho}).json()
    assert hang[0]["ton"] == 3 and hang[0]["giao_duoc"] == 3
    truoc = _dem(StockRequest, LuotXuatThuongMai)
    than = _than_phieu(d["id"], ol, 4, _KHONG_GIAO)
    than["kho_id"] = kho
    p = client.post(GOC, headers=h, json=than).json()
    r = client.post(f"{GOC}/{p['id']}/xac-nhan", headers=h, json={"ban": p["ban_sua"]})
    assert r.status_code == 400 and "chỉ còn" in r.json()["detail"], r.text
    assert _dem(StockRequest, LuotXuatThuongMai) == truoc


def test_san_xuat_hai_phieu_cung_mon_chi_mot_phieu_duoc(client, hp):
    """Hai nháp cùng xin hết số tồn: phiếu xác nhận sau bị từ chối, không sinh thêm yêu cầu kho."""
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="AM2", qty=100, nap_ton=False)
    _nap_ton(oid, so=30)
    a, b = (_lap(client, h, oid, lid, 30, _KHONG_GIAO).json() for _ in range(2))
    ra = [client.post(f"{GOC}/{p['id']}/xac-nhan", headers=h, json={"ban": p["ban_sua"]}) for p in (a, b)]
    assert [r.status_code for r in ra] == [200, 400], [r.text for r in ra]
    assert _dem_xuat() == 1


def test_thuong_mai_hai_phieu_cung_mon_chi_mot_phieu_duoc(client, hp):
    """Hai khách khác nhau lấy cùng một món: chỉ một người được."""
    from tests.test_luot_xuat_thuong_mai import _don_chot, _hang, _kho, _nhap

    _gan_ho_so_admin()
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-HAI", gia=5000)
    kho = _kho(client, h, "Kho hai")
    _nhap(client, h, kho, hid, dv, 5, 3000)
    phieu = []
    for ten in ("KH một", "KH hai"):
        d = _don_chot(client, h, hid, dv, qty=5, kh=ten)
        than = _than_phieu(d["id"], d["lines"][0]["id"], 5, _KHONG_GIAO)
        than["kho_id"] = kho
        phieu.append(client.post(GOC, headers=h, json=than).json())
    ra = [client.post(f"{GOC}/{p['id']}/xac-nhan", headers=h, json={"ban": p["ban_sua"]}) for p in phieu]
    assert [r.status_code for r in ra] == [200, 400], [r.text for r in ra]
    assert _dem_xuat() == 1


def test_khoa_khach_va_kho_truoc_khi_dem_ton(client, hp, monkeypatch):
    """Hai người bấm cùng lúc: Postgres cho người sau đợi ở khoá kho, nên phải khoá TRƯỚC khi đếm tồn.
    SQLite của test bỏ qua `FOR UPDATE`, ở đây chỉ kiểm thứ tự gọi."""
    from app.repositories.phieu_giao_hang_repo import PhieuGiaoHangRepository
    from app.services.delivery_service import DeliveryService

    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="AM3", qty=100)
    p = _lap(client, h, oid, lid, 10, _KHONG_GIAO).json()
    goi: list[str] = []

    def ghi_lai(lop, ten):
        goc = getattr(lop, ten)
        monkeypatch.setattr(lop, ten, lambda self, *a, **k: (goi.append(ten), goc(self, *a, **k))[1])

    ghi_lai(PhieuGiaoHangRepository, "khoa_kho")
    ghi_lai(DeliveryService, "nguon_giao_theo_cum_nhieu")
    ghi_lai(DeliveryService, "tao_yeu_cau")
    r = client.post(f"{GOC}/{p['id']}/xac-nhan", headers=h, json={"ban": p["ban_sua"]})
    assert r.status_code == 200, r.text
    assert goi[0] == "khoa_kho" and "tao_yeu_cau" in goi


def test_kho_ghi_so_qua_ton_bi_tu_choi(client, hp):
    """Tồn tụt sau khi phiếu đã gửi kho: kho ghi sổ thì máy chủ từ chối, không âm."""
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="AM4", qty=100, nap_ton=False)
    _nap_ton(oid, so=30)
    r = _xuat(client, h, oid, lid, 30, _KHONG_GIAO)
    assert r.status_code == 200, r.text
    req = _de_nghi(r.json()["id"])
    with SessionLocal() as db:
        dong = db.query(StockRequestLine).filter_by(request_id=req.id).one()
        lo = db.query(StockLot).filter_by(hang_loai=dong.hang_loai, hang_id=dong.hang_id).one()
        lo_id, dong_id, dvt, kho_id = lo.id, dong.id, dong.dvt, req.kho_id
        lo.sl_con_lai = 20
        db.commit()
    r = client.post("/api/kho/phieu", headers=h, json={
        "request_id": req.id, "kho_id": kho_id, "lines": [{"request_line_id": dong_id, "lot_id": lo_id, "so_luong": 30, "dvt": dvt}]})
    if r.status_code == 201:
        r = client.post(f"/api/kho/phieu/{r.json()['id']}/ghi-so", headers=h)
    assert r.status_code in (400, 409) and "không đủ" in r.json()["detail"], r.text
    with SessionLocal() as db:
        assert db.get(StockLot, lo_id).sl_con_lai == 20


def test_dot_xuat_cu_da_thanh_phieu_van_xem_duoc_cach_giao(client, hp):
    """Dữ liệu cũ: migration gắn số phiếu vào dòng cách giao đang có (vẫn giữ đơn). Phiếu đó và đơn đều
    đọc được, không hiện hai lần."""
    _gan_ho_so_admin()
    h = _admin(client)
    oid, lid = _don_da_chot(suffix="HPMG", qty=100)
    p = _xuat(client, h, oid, lid, 10, _KHONG_GIAO).json()
    vc = _dvvc(client, h, "VC mg")
    with SessionLocal() as db:
        db.query(PhuongThucGiaoHp).delete()
        db.add(PhuongThucGiaoHp(order_id=oid, phieu_giao_hang_id=p["id"], loai="dich_vu", don_vi_vc_id=vc,
                                tien_cuoc=12000, ma_lan_xuat="XK-MG-1"))
        db.commit()
    ct = client.get(f"{GOC}/{p['id']}", headers=h).json()
    assert ct["cach_giao"]["don_vi_vc_ten"] == "VC mg" and ct["cach_giao"]["tien_cuoc"] == 12000
    assert client.get(GOC, headers=h).json()["items"][0]["cach_giao"] == "dich_vu"
    ds = client.get(f"/api/giao-hang-hp/don/{oid}", headers=h).json()["items"]
    assert [d["ma_lan_xuat"] for d in ds] == ["XK-MG-1"]
    cho = client.get("/api/giao-hang-hp/cuoc-cho-chi", headers=h).json()["items"]
    assert [(c["order_id"], c["con"]) for c in cho] == [(oid, 12000)]


def test_xac_nhan_phieu_giao_noi_bo_bao_nguoi_giao(client, hp):
    from app.models.notification import Notification

    _gan_ho_so_admin()
    h = _admin(client)
    uid = _nguoi_giao("BAO")
    oid, lid = _don_da_chot(suffix="HPBAO", qty=100)
    r = _xuat(client, h, oid, lid, 10, {"loai": "noi_bo", "nguoi_giao_id": uid})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        assert db.query(Notification).filter_by(user_id=uid, loai="giao_hang_hp").count() == 1


def _xe(client, h, bien_so: str, uid: int) -> int:
    r = client.post("/api/xe-giao-hang", headers=h,
                    json={"ma": bien_so, "ten": "Xe tải nhỏ", "nguoi_phu_trach_id": uid})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_giao_noi_bo_thi_bien_so_cua_phieu_la_cua_xe_da_chon(client, hp):
    """Một ô biển số: chọn xe là phiếu mang biển số xe đó, đổi cách giao thì không giữ lại số đã chép."""
    _gan_ho_so_admin()
    h = _admin(client)
    uid = _nguoi_giao("BS")
    xe = _xe(client, h, "29C-555.55", uid)
    oid, lid = _don_da_chot(suffix="HPBS", qty=100)
    noi_bo = {"loai": "noi_bo", "nguoi_giao_id": uid, "xe_id": xe}
    p = _lap(client, h, oid, lid, 10, noi_bo).json()
    assert p["bien_so_xe"] == "29C-555.55"

    def sua(ban, pt, **them):
        body = {**_than_phieu(oid, lid, 10, pt), "ban": ban, **them}
        r = client.put(f"{GOC}/{p['id']}", headers=h, json=body)
        assert r.status_code == 200, r.text
        return r.json()

    # Lưu lại không gửi cách giao: vẫn là biển số của xe.
    q = sua(p["ban_sua"], None)
    assert q["bien_so_xe"] == "29C-555.55"
    # Đổi sang khách tự lấy: form gửi lại đúng số đang có, số đó không được ở lại.
    q = sua(q["ban_sua"], _KHONG_GIAO, bien_so_xe="29C-555.55")
    assert q["bien_so_xe"] is None
    # Số gõ tay của phiếu cũ thì giữ.
    q = sua(q["ban_sua"], _KHONG_GIAO, bien_so_xe="61C-111.11")
    assert q["bien_so_xe"] == "61C-111.11"


def test_du_lieu_in_co_bien_so_xe_chi_o_ha_phuong(client, hp, monkeypatch):
    _gan_ho_so_admin()
    h = _admin(client)
    uid = _nguoi_giao("IN")
    xe = _xe(client, h, "29C-777.77", uid)
    oid, lid = _don_da_chot(suffix="HPIN", qty=100)
    r = _xuat(client, h, oid, lid, 10, {"loai": "noi_bo", "nguoi_giao_id": uid, "xe_id": xe})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    req = _de_nghi(pid)
    with SessionLocal() as db:
        dong = db.query(StockRequestLine).filter_by(request_id=req.id).one()
        lo = db.query(StockLot).filter_by(hang_loai=dong.hang_loai, hang_id=dong.hang_id).one()
    v = client.post("/api/kho/phieu", headers=h, json={"request_id": req.id, "kho_id": req.kho_id, "lines": [
        {"request_line_id": dong.id, "lot_id": lo.id, "so_luong": 10, "dvt": dong.dvt}]})
    assert v.status_code == 201, v.text
    r = client.post(f"/api/kho/phieu/{v.json()['id']}/ghi-so", headers=h)
    assert r.status_code == 200, r.text
    d = client.get(f"{GOC}/{pid}/du-lieu-in", headers=h)
    assert d.status_code == 200, d.text
    assert d.json()["bien_so_xe"] == "29C-777.77"
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")
    assert client.get(f"{GOC}/{pid}/du-lieu-in", headers=h).json()["bien_so_xe"] is None
