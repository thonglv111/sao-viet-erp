"""Tin bật nổi gửi đích danh phải nằm lại ở Hộp thư và chuông (27/12).

Trước đó thu hồi ngày công, công bố phiếu lương, giao việc cho thợ… chỉ đẩy SSE: người không mở phần
mềm đúng lúc đó không bao giờ biết. Mỗi ca dưới đây đi qua đúng cửa nghiệp vụ rồi đọc chuông của
NGƯỜI NHẬN."""
from __future__ import annotations

from types import SimpleNamespace

from app.db import SessionLocal
from app.models.role import SCOPE_OWN
from app.security import create_access_token

from .test_san_xuat_board import admin, customer, db, lsx_svc, orders  # noqa: F401  (fixtures)
from .thong_bao_helpers import dang_nhap, tao_nguoi

CUA_TOI = {"self_service": dict(can_read=True, scope=SCOPE_OWN)}


def _chuong(client, h) -> list[dict]:
    r = client.get("/api/module-notifications/chuong", headers=h)
    assert r.status_code == 200, r.text
    dem = client.get("/api/module-notifications/chuong/dem", headers=h).json()["chua_xem"]
    ra = r.json()
    assert ra["chua_xem"] == dem  # số trên chuông là số của Hộp thư
    return ra["dong"]


def _h_uid(uid: int) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(uid))}"}


# --- Phiếu lương --------------------------------------------------------------------------------

def test_cong_bo_va_thu_hoi_phieu_luong_nam_lai_o_hop_thu_khong_kem_so_tien(client):
    from .test_cong_bo_phieu_va_de_khoan import NAM, THANG, _chot_luong, _h, _nv_gan_admin

    h = _h(client)
    _nv_gan_admin(client, h)
    _chot_luong(client, h)
    ky = {"year": NAM, "month": THANG}
    assert client.post("/api/luong/cong-bo", json=ky, headers=h).status_code == 200
    ten = f"{THANG:02d}/{NAM}"
    dong = next(d for d in _chuong(client, h) if d["cau"] == f"Phiếu lương {ten} đã công bố")
    assert dong["chua_xem"] is True
    assert dong["dich"] == {"kenh": "luong", "nav": None, "params": {"luongTab": "phieu", "ky": f"{NAM}-{THANG:02d}"}}
    assert "amount" not in dong and not any(k in str(dong) for k in ("thuc_linh", "tong_luong"))

    r = client.post("/api/luong/thu-hoi", json=ky, headers=h)
    assert r.status_code == 200, r.text
    assert any(d["cau"] == f"Phiếu lương {ten} đã được thu hồi để sửa" for d in _chuong(client, h))


# --- Ngày công và máy chấm công -------------------------------------------------------------------

def test_thu_hoi_va_khoi_phuc_ngay_cong(client, monkeypatch):
    from app.config import settings

    from .test_bo_luot_cham import NAM, THANG, _dung, _phuc_duoc, _them, _thu_duoc

    monkeypatch.setattr(settings, "khuon_mat", True)
    d = _dung(client, ten="tho-tin")
    _them(d.eid, 2, "08:00", "IN")
    _them(d.eid, 2, "17:00", "OUT")
    _thu_duoc(client, d, 2)
    _phuc_duoc(client, d, 2)

    dong = {x["cau"]: x for x in _chuong(client, _h_uid(d.uid))}
    ngay = f"02/{THANG:02d}/{NAM}"
    thu = dong[f"Công ngày {ngay} của bạn đã bị thu hồi"]
    assert f"Công ngày {ngay} của bạn đã được khôi phục" in dong
    assert thu["dich"] == {"kenh": "cham_cong", "nav": None,
                           "params": {"chamCongTab": "my-timesheet", "thang": f"{NAM}-{THANG:02d}"}}
    # Ngăn đọc phải nói vì sao: người nhận cần lý do mới biết làm gì tiếp.
    assert thu["chi_tiet"].startswith("Lý do: ") and len(thu["chi_tiet"]) > len("Lý do: ")


def test_may_cham_cong_bi_thu_hoi(client):
    from app.services import tin_dich_danh

    uid = tao_nguoi("tin_may", CUA_TOI)
    db = SessionLocal()
    try:
        tin_dich_danh.may_bi_thu_hoi(db, uid, actor_id=None)
    finally:
        db.close()
    d = _chuong(client, dang_nhap(client, "tin_may"))[0]
    assert d["cau"] == "Máy chấm công của bạn đã bị thu hồi"
    assert d["dich"] == {"kenh": "cham_cong", "nav": None, "params": {"chamCongTab": "me"}}
    assert d["chi_tiet"] is None

    db = SessionLocal()
    try:
        tin_dich_danh.may_bi_thu_hoi(db, uid, actor_id=None, ly_do="Máy đã bàn giao người khác")
    finally:
        db.close()
    d = _chuong(client, dang_nhap(client, "tin_may"))[0]
    assert d["cau"] == "Máy chấm công của bạn đã bị thu hồi"
    assert d["chi_tiet"] == "Lý do: Máy đã bàn giao người khác"
    assert d["dich"]["params"] == {"chamCongTab": "me"}


def test_khong_co_quyen_tu_phuc_vu_thi_khong_co_nut_mo(client):
    from app.services import tin_dich_danh

    uid = tao_nguoi("tin_khong_quyen", {"self_service": dict(can_read=False, scope=SCOPE_OWN)})
    db = SessionLocal()
    try:
        tin_dich_danh.may_bi_thu_hoi(db, uid, actor_id=None)
    finally:
        db.close()
    d = _chuong(client, dang_nhap(client, "tin_khong_quyen"))[0]
    assert d["dich"]["kenh"] is None and d["dich"]["params"] == {}


# --- Khách hàng, sửa chữa máy ---------------------------------------------------------------------

def test_hen_cham_soc_di_theo_khach_khi_dieu_chuyen(client):
    from app.repositories.customer_repo import CustomerRepository
    from app.services.customer_service import CustomerService

    uid = tao_nguoi("tin_sale", {"khach_hang": dict(can_read=True, scope=SCOPE_OWN)})
    db = SessionLocal()
    try:
        svc = CustomerService.__new__(CustomerService)
        svc.customers = CustomerRepository(db)
        svc._bao_hen_di_theo({999999: 2}, den_sale=uid, actor=SimpleNamespace(id=None))
    finally:
        db.close()
    d = _chuong(client, dang_nhap(client, "tin_sale"))[0]
    assert d["cau"] == "Bạn nhận 2 hẹn chăm sóc do điều chuyển khách"
    assert d["dich"]["kenh"] == "khach_hang"


def test_ket_qua_bao_hong_toi_nguoi_bao_va_bao_lai_toi_to_sua(client):
    from app.repositories.ky_thuat_may_repo import KyThuatMayRepository
    from app.services.ky_thuat_may_service import KyThuatMayService

    from .test_san_xuat_su_co import _may

    bao_id = tao_nguoi("tin_bao_hong", {})
    sua_id = tao_nguoi("tin_to_sua", {"ky_thuat_may": dict(can_read=True, can_create=True, scope=SCOPE_OWN)})
    db = SessionLocal()
    try:
        may = _may(db, "MTIN-1")
        db.commit()
        svc = KyThuatMayService(db, KyThuatMayRepository(db))
        svc._nguoi_to_sua_chua = lambda: [sua_id]
        yc = SimpleNamespace(id=1, ma="BH-1", nguoi_bao_id=bao_id, phieu_id=None, ly_do_tu_choi="hết việc",
                             xu_ly_ten="Tổ sửa", xu_ly_id=None)
        svc._bao_nguoi_bao(yc, "da_tao_phieu", phieu_ma="SC-1")
        svc._bao_nguoi_bao(yc, "tu_choi")
        svc.bao_lai_phieu(SimpleNamespace(id=1, ma="SC-1", may_id=may.id), nguoi_bao="A", may_dung=True)
    finally:
        db.close()
    cua_bao = {d["cau"]: d for d in _chuong(client, dang_nhap(client, "tin_bao_hong"))}
    assert set(cua_bao) == {"Báo hỏng BH-1 đã được lập phiếu", "Báo hỏng BH-1 không lập phiếu"}
    assert cua_bao["Báo hỏng BH-1 không lập phiếu"]["chi_tiet"] == "Lý do: hết việc"
    d = _chuong(client, dang_nhap(client, "tin_to_sua"))[0]
    assert d["cau"] == "Tổ báo thêm về máy đang có phiếu SC-1"
    assert d["dich"]["kenh"] == "ky_thuat_may"


# --- Sản xuất -------------------------------------------------------------------------------------

def test_tin_san_xuat_giao_viec_ban_giao_kcs(client):
    from app.services import tin_dich_danh
    from app.services.thong_bao_man import bao  # noqa: F401  (bảng kênh nạp sẵn)

    tho = tao_nguoi("tin_tho", {})
    to_truong = tao_nguoi("tin_to_truong", {})
    tgc = tao_nguoi("tin_tgc", {"thue_gia_cong": dict(can_read=True, can_create=True, scope=SCOPE_OWN)})
    db = SessionLocal()
    try:
        tin_dich_danh.giao_viec(db, user_id=tho, department_id=7, lsx_ma="LSX-1", actor_id=None)
        tin_dich_danh.ban_giao(db, {"su_kien": "xac_nhan", "notify_user_ids": [to_truong],
                                    "nguon_department_id": 7, "lsx_ma": "LSX-1"}, actor_id=None)
        tin_dich_danh.ban_giao(db, {"su_kien": "san_sang_giao", "notify_user_ids": [tgc],
                                    "lsx_ma": "LSX-2"}, actor_id=None)
        # Lần giao mới chờ nhận: đã có dòng "bàn giao hàng tới tổ" của bàn tổ, không ghi thêm.
        tin_dich_danh.ban_giao(db, {"su_kien": "de_xuat", "notify_user_ids": [to_truong],
                                    "dich_department_id": 7, "lsx_ma": "LSX-1"}, actor_id=None)
        tin_dich_danh.kcs_dat(db, {"department_id": 7, "notify_user_ids": [to_truong], "lsx_ma": "LSX-3",
                                   "so_loi": 0}, actor_id=None)
        # Có lỗi thì bàn tổ đã có dòng "KCS báo lỗi".
        tin_dich_danh.kcs_dat(db, {"department_id": 7, "notify_user_ids": [to_truong], "lsx_ma": "LSX-4",
                                   "so_loi": 3}, actor_id=None)
    finally:
        db.close()
    assert [d["cau"] for d in _chuong(client, dang_nhap(client, "tin_tho"))] == [
        "Bạn được giao việc ở lệnh LSX-1"]
    assert {d["cau"] for d in _chuong(client, dang_nhap(client, "tin_to_truong"))} == {
        "Tổ nhận đã xác nhận bàn giao của lệnh LSX-1", "KCS đã kiểm đạt ở lệnh LSX-3"}
    d = _chuong(client, dang_nhap(client, "tin_tgc"))[0]
    assert d["cau"] == "Lệnh LSX-2 đã có hàng, mang đi gia công được"
    assert d["dich"]["kenh"] == "thue_gia_cong"


def test_giao_nguoi_vao_viec_ghi_tin_cho_tho(db, orders, lsx_svc, admin, customer):
    """Đi qua `thuc_thi.phan_cong` thật."""
    from app.models.module_notification import ModuleNotification
    from app.services.san_xuat import thuc_thi

    from .test_san_xuat_su_co import _may, _mot_cong_viec

    m = _may(db, "MTIN-2")
    cv = _mot_cong_viec(db, orders, lsx_svc, admin, customer, ma="TO-TIN", may_id=m.id, so_nguoi=1)
    from app.models.employee import Employee
    from app.models.san_xuat_thuc_thi import SanXuatPhanCong

    from .san_xuat_me_fixtures import tao_user

    u = tao_user(db, "tho_tin_moi")
    emp = db.query(Employee).filter_by(department_id=cv.department_id).first()
    emp.user_id = u.id
    db.query(SanXuatPhanCong).filter_by(cong_viec_id=cv.id).delete()
    db.commit()
    thuc_thi.phan_cong(db, user=admin, cong_viec_id=cv.id, employee_id=emp.id)
    rows = db.query(ModuleNotification).filter_by(event_type="viec_duoc_giao").all()
    assert [(r.recipient_user_id, r.channel) for r in rows] == [(u.id, f"to_sx_{cv.department_id}")]


def test_may_hu_o_to_khac_mot_dong_cho_moi_to(db):
    from app.models.module_notification import ModuleNotification
    from app.services.san_xuat import dung_may

    cv = SimpleNamespace(id=1, department_id=7, ten_cong_doan="In")
    repo = SimpleNamespace(db=db, to=lambda _: SimpleNamespace(name="Tổ Bế"),
                           may=lambda _: {3: SimpleNamespace(ma="MAY-3")})
    dung_may._bao_to_khac(repo, [(cv, "LSX-1"), (cv, "LSX-2")], department_id=9, may_id=3, ma="BH-9")
    rows = db.query(ModuleNotification).filter_by(event_type="may_hu_to_khac").all()
    assert [(r.channel, r.recipient_user_id, r.source_code) for r in rows] == [("to_sx_7", None, "BH-9")]


# --- Kho ------------------------------------------------------------------------------------------

def test_tien_do_yeu_cau_kho_la_mot_dong_cho_moi_yeu_cau(client):
    from app.repositories.stock_request_repo import StockRequestRepository
    from app.services.stock_request_service import StockRequestService

    uid = tao_nguoi("tin_xin_vat_tu", {"kho": dict(can_read=True, scope=SCOPE_OWN)})
    db = SessionLocal()
    try:
        svc = StockRequestService.__new__(StockRequestService)
        svc.requests = StockRequestRepository(db)
        req = SimpleNamespace(id=987654, ma="YC-K1", nguoi_tao_id=uid, nguoi_duyet_id=None, bo_phan_id=None,
                              loai="XUAT", trang_thai="approved", purchase_delivery_id=None)
        svc._notify(req, "Yêu cầu đã được duyệt")
        req.trang_thai = "received"
        svc._notify(req, "Kho đã tiếp nhận yêu cầu")
    finally:
        db.close()
    dong = _chuong(client, dang_nhap(client, "tin_xin_vat_tu"))
    assert [(d["cau"], d["chi_tiet"]) for d in dong] == [("Kho đã tiếp nhận yêu cầu", "YC-K1")]
    assert dong[0]["dich"]["params"] == {"khoOpenRequest": {"id": 987654, "view": "yeucau"}}


def test_tin_giao_hang_toi_nguoi_nhan_mo_dung_man(client):
    from app.services import tin_dich_danh

    # Bộ test bật `giao_hang` (tài xế); `phieu_giao_hang` chỉ mở khi giao_hang tắt.
    uid = tao_nguoi("tin_tai_xe", {"giao_hang": dict(can_read=True, scope=SCOPE_OWN)})
    db = SessionLocal()
    try:
        tin_dich_danh.giao_hang(db, uid, "Phiếu giao hàng PGH1 đã hủy",
                                "Kho hủy đề nghị xuất YC1. Lý do: Hết hàng", link_loai="giao_hang", link_id=5)
    finally:
        db.close()
    d = _chuong(client, dang_nhap(client, "tin_tai_xe"))[0]
    # Tiêu đề nói chuyện gì xảy ra, dòng phụ nói vì sao.
    assert d["cau"] == "Phiếu giao hàng PGH1 đã hủy"
    assert d["chi_tiet"] == "Kho hủy đề nghị xuất YC1. Lý do: Hết hàng"
    assert d["dich"]["kenh"] == "giao_hang"


# --- Lệnh sản xuất đóng ---------------------------------------------------------------------------

def test_lenh_dong_ghi_mot_dong_cho_nguoi_phu_trach_don(client, monkeypatch):
    from app.models.order import Order
    from app.routers import san_xuat as router

    sale = tao_nguoi("tin_sale_don", {"don_hang_ban": dict(can_read=True, scope=SCOPE_OWN)})
    ngoai = tao_nguoi("tin_sale_khong_nhan", {})
    db = SessionLocal()
    try:
        don = Order(order_no="DH-TIN-1", sale_user_id=sale)
        khac = Order(order_no="DH-TIN-2", sale_user_id=ngoai)
        db.add_all([don, khac])
        db.commit()
        ket = {"order_id": don.id, "kieu": "dong", "lenh_ma": ["LSX-7", "LSX-8"], "da_dat": 3000.0,
               "muc_tieu": 3000.0, "don_vi": "cái"}
        router._phat_dong_lenh(db, ket, actor_id=None)
        # Người phụ trách tự bấm, hay người không nhận tin nổi: không ghi.
        router._phat_dong_lenh(db, ket, actor_id=sale)
        router._phat_dong_lenh(db, {**ket, "order_id": khac.id}, actor_id=None)
    finally:
        db.close()
    (d,) = _chuong(client, _h_uid(sale))
    assert d["cau"] == "Lệnh LSX-7, LSX-8 đã đóng" and d["so_lan"] == 1
    assert d["chi_tiet"] == "Đơn DH-TIN-1 đạt 3.000/3.000 cái"
    assert d["dich"]["kenh"] == "don_hang_ban" and d["dich"]["params"]["openOrderId"]
    assert _chuong(client, _h_uid(ngoai)) == []
