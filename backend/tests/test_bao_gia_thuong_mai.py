"""Báo giá thương mại ra đơn thương mại — chỉ In Hà Phương (docs/design-ha-phuong-30-11-2026.md phần 3).

Báo giá hàng thương mại không qua phiếu tính giá, giá đề xuất lấy giá bán khai theo ĐVT, không bước duyệt
đặc thù, giá vốn chỉ người có ô Xem giá vốn mới nhận, một báo giá ra một đơn."""
from __future__ import annotations

from datetime import date

import pytest

from app.config import settings
from app.db import SessionLocal
from app.models.quotation import DEFAULT_TERMS_THUONG_MAI, Quote
from tests.che_do_cu import che_do_ha_phuong  # noqa: F401
from tests.test_don_thuong_mai import _admin, _hang, _khach


@pytest.fixture
def bat_tm(che_do_ha_phuong):
    """Bản cài có thương mại: bật cờ rồi dựng lại luồng duyệt theo bản cài đó (tests/che_do_cu.py)."""


def _nguoi(username: str, quyen: dict[str, dict]) -> dict[str, str]:
    """User có vai riêng, `quyen` = {module: bit bật} (phạm vi Tất cả)."""
    from app.models.role import SCOPE_ALL
    from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
    from app.repositories.user_repo import UserRepository
    from app.security import create_access_token, hash_password

    s = SessionLocal()
    try:
        users, depts, roles = UserRepository(s), DepartmentRepository(s), RoleRepository(s)
        kd = depts.get_by_name("Kinh doanh")
        role = roles.create(name=f"role-{username}", department_id=kd.id)
        for m, bit in quyen.items():
            roles.set_permission(role_id=role.id, module_key=m, scope=SCOPE_ALL, **bit)
        u = users.create(username=username, name=username, password_hash=hash_password("x"))
        users.set_assignment(u, department_id=kd.id, role_id=role.id, is_active=True)
        return {"Authorization": f"Bearer {create_access_token(str(u.id))}"}
    finally:
        s.close()


_GHI = dict(can_read=True, can_create=True, can_update=True)


def _lo(hang_id: int, dv: str, sl: float, gia: float) -> None:
    """Một lô gốc vật tư đã nhập (giá nhập theo đơn vị gốc `dv`)."""
    from app.models.kho_hang import KhoHang
    from app.models.stock_lot import StockLot

    with SessionLocal() as db:
        kho = db.query(KhoHang).filter(KhoHang.ma == "KHO-TEST-TM").first()
        if kho is None:
            kho = KhoHang(ma="KHO-TEST-TM", ten="Kho thử")
            db.add(kho)
            db.flush()
        n = db.query(StockLot).count() + 1
        db.add(StockLot(ma_lo=f"LOT-T-{n}", hang_loai="vat_tu", hang_id=hang_id, kho_id=kho.id,
                        don_vi_goc=dv, ngay_nhap=date.today(), sl_ban_dau=sl, sl_con_lai=sl,
                        don_gia_nhap=gia))
        db.commit()


def _bao_gia(client, h, kh, hid, dv, **dong) -> dict:
    r = client.post("/api/thuong-mai/bao-gia", headers=h, json={
        "customer_id": kh, "lines": [{"hang_id": hid, "dvt": dv, "qty": 10, "vat_pct": 10, **dong}]})
    assert r.status_code == 201, r.text
    return r.json()


def test_tat_phan_he_thi_khong_co(client, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_bat", "")
    h = _admin(client)
    r = client.post("/api/thuong-mai/bao-gia", headers=h, json={
        "customer_id": 1, "lines": [{"hang_id": 1, "qty": 1}]})
    assert r.status_code == 404


def test_tao_bao_gia_khong_can_phieu_tinh_gia(client, bat_tm):
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-BG1", gia=5000)
    kh = _khach(client, h, "KH báo giá TM")
    _lo(hid, dv, 100, 3000)
    _lo(hid, dv, 100, 4000)
    d = _bao_gia(client, h, kh, hid, dv, ck_pct=10)
    assert d["loai"] == "thuong_mai" and d["status"] == "draft"
    assert d["phieu_tinh_gia_id"] is None
    assert d["terms_text"] == DEFAULT_TERMS_THUONG_MAI
    assert len(DEFAULT_TERMS_THUONG_MAI.splitlines()) == 7
    it = d["items"][0]
    # Giá bán khai theo ĐVT; CK 10% giảm thẳng thành tiền; VAT sau CK.
    assert it["unit_price"] == 5000 and it["selling_price"] == 45000 and it["discount_amount"] == 5000
    assert it["final_amount"] == 49500 and d["total"] == 49500
    assert it["hang_thuong_mai_id"] == hid
    # Giá vốn = bình quân lô gốc (3.500 đ) × 10.
    assert it["total_cost_snapshot"] == 35000 and d["total_cost"] == 35000
    # Không bước duyệt đặc thù: gửi khách thẳng.
    assert d["exception_required"] is False
    r = client.post(f"/api/quotations/{d['id']}/transition", headers=h, json={"to_status": "sent"})
    assert r.status_code == 200, r.text
    # Đã gửi thì khoá sửa.
    r = client.put(f"/api/thuong-mai/bao-gia/{d['id']}", headers=h, json={
        "customer_id": kh, "lines": [{"hang_id": hid, "dvt": dv, "qty": 1}]})
    assert r.status_code == 400
    # Đường sửa báo giá in ấn không nhận báo giá thương mại.
    r = client.put(f"/api/quotations/{d['id']}", headers=h, json={"terms_text": "x"})
    assert r.status_code in (409, 422)


def test_sua_nhap_va_danh_sach_theo_loai(client, bat_tm):
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-BG2", gia=2000)
    kh = _khach(client, h, "KH sửa TM")
    d = _bao_gia(client, h, kh, hid, dv)
    r = client.put(f"/api/thuong-mai/bao-gia/{d['id']}", headers=h, json={
        "customer_id": kh, "terms_text": "Điều khoản riêng",
        "lines": [{"hang_id": hid, "dvt": dv, "qty": 3, "don_gia": 2500, "ck_tien": 500}]})
    assert r.status_code == 200, r.text
    x = r.json()
    assert x["terms_text"] == "Điều khoản riêng"
    assert len(x["items"]) == 1 and x["items"][0]["selling_price"] == 7000
    assert x["items"][0]["discount_percent"] == 0 and x["items"][0]["discount_amount"] == 500
    # Giao tới in lên bản báo giá: gửi thì lưu, lần sửa sau không gửi thì giữ, gửi rỗng thì xoá.
    dong = [{"hang_id": hid, "dvt": dv, "qty": 3}]
    r = client.put(f"/api/thuong-mai/bao-gia/{d['id']}", headers=h, json={
        "customer_id": kh, "lines": dong, "delivery_address": "  12 Lê Lợi, Huế "})
    assert r.status_code == 200, r.text
    assert r.json()["delivery_address"] == "12 Lê Lợi, Huế"
    r = client.put(f"/api/thuong-mai/bao-gia/{d['id']}", headers=h, json={"customer_id": kh, "lines": dong})
    assert r.json()["delivery_address"] == "12 Lê Lợi, Huế"
    r = client.put(f"/api/thuong-mai/bao-gia/{d['id']}", headers=h, json={
        "customer_id": kh, "lines": dong, "delivery_address": ""})
    assert r.json()["delivery_address"] is None
    tm = {q["id"] for q in client.get("/api/quotations?loai=thuong_mai&size=50", headers=h).json()["items"]}
    in_an = {q["id"] for q in client.get("/api/quotations?size=50", headers=h).json()["items"]}
    assert d["id"] in tm and d["id"] not in in_an


def test_khach_dong_y_roi_len_mot_don(client, bat_tm):
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-BG3", gia=1000)
    kh = _khach(client, h, "KH lên đơn TM")
    d = _bao_gia(client, h, kh, hid, dv, ck_pct=5)
    # Chưa đồng ý thì chưa lên đơn.
    assert client.get(f"/api/thuong-mai/bao-gia/{d['id']}/khung-don", headers=h).status_code == 400
    client.post(f"/api/quotations/{d['id']}/transition", headers=h, json={"to_status": "sent"})
    r = client.post(f"/api/quotations/{d['id']}/transition", headers=h, json={"to_status": "accepted"})
    assert r.status_code == 200, r.text
    k = client.get(f"/api/thuong-mai/bao-gia/{d['id']}/khung-don", headers=h)
    assert k.status_code == 200, k.text
    k = k.json()
    assert k["customer_id"] == kh and k["lines"][0]["don_gia"] == 1000 and k["lines"][0]["ck_pct"] == 5
    r = client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": kh, "quotation_id": d["id"], "lines": k["lines"]})
    assert r.status_code == 201, r.text
    o = r.json()
    assert o["lines"][0]["line_total"] == 9500
    with SessionLocal() as db:
        assert db.get(Quote, d["id"]).status == "converted_to_order"
    from app.models.order import Order

    with SessionLocal() as db:
        assert db.get(Order, o["id"]).quotation_id == d["id"]
    chi_tiet = client.get(f"/api/quotations/{d['id']}", headers=h).json()
    assert chi_tiet["order_id"] == o["id"]
    # Đơn thứ hai từ cùng báo giá bị chặn.
    r = client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": kh, "quotation_id": d["id"], "lines": k["lines"]})
    assert r.status_code == 400 and "đã lên đơn" in r.json()["detail"]


def test_khong_co_o_xem_gia_von_thi_khong_nhan_von(client, bat_tm):
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-BG4", gia=5000)
    kh = _khach(client, h, "KH vốn TM")
    _lo(hid, dv, 10, 3000)
    d = _bao_gia(client, h, kh, hid, dv)
    an = _nguoi("bg_tm_khong_von", {"bao_gia_thuong_mai": _GHI})
    x = client.get(f"/api/quotations/{d['id']}", headers=an).json()
    assert x["total_cost"] is None
    assert x["items"][0]["total_cost_snapshot"] is None and x["items"][0]["margin_percent"] is None
    assert all(v["total_cost"] is None for v in x["versions"])
    row = client.get("/api/quotations?loai=thuong_mai&size=50", headers=an).json()["items"]
    assert all(r["margin_percent"] is None for r in row)
    co = _nguoi("bg_tm_co_von", {"bao_gia_thuong_mai": {**_GHI, "can_view_cost": True}})
    assert client.get(f"/api/quotations/{d['id']}", headers=co).json()["total_cost"] == 30000


def test_quyen_bao_gia_tach_theo_loai(client, bat_tm):
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-BG5")
    kh = _khach(client, h, "KH quyền BG")
    tm = _bao_gia(client, h, kh, hid, dv)["id"]
    with SessionLocal() as db:   # báo giá in ấn giả: đổi loại một báo giá thương mại
        sx = _bao_gia(client, h, kh, hid, dv)["id"]
        db.get(Quote, sx).loai = "in_an"
        db.commit()
    chi_tm = _nguoi("bg_chi_tm", {"bao_gia_thuong_mai": _GHI})
    assert client.get(f"/api/quotations/{tm}", headers=chi_tm).status_code == 200
    assert client.get(f"/api/quotations/{sx}", headers=chi_tm).status_code == 403
    assert client.get("/api/quotations", headers=chi_tm).status_code == 403
    assert client.get("/api/quotations/stats?loai=thuong_mai", headers=chi_tm).status_code == 200
    chi_sx = _nguoi("bg_chi_sx", {"bao_gia": _GHI})
    assert client.get(f"/api/quotations/{sx}", headers=chi_sx).status_code == 200
    assert client.get(f"/api/quotations/{tm}", headers=chi_sx).status_code == 403
    assert client.post(f"/api/quotations/{tm}/transition", headers=chi_sx,
                       json={"to_status": "sent"}).status_code == 403
    assert client.get("/api/quotations?loai=thuong_mai", headers=chi_sx).status_code == 403
    assert client.post("/api/thuong-mai/bao-gia", headers=chi_sx, json={
        "customer_id": kh, "lines": [{"hang_id": hid, "dvt": dv, "qty": 1}]}).status_code == 403
    # Ngăn khách: lịch sử báo giá chỉ loại được xem.
    ca_hai = _nguoi("bg_ca_hai", {"bao_gia": _GHI, "bao_gia_thuong_mai": _GHI, "khach_hang": _GHI})
    chi_sx_kh = _nguoi("bg_sx_kh", {"bao_gia": _GHI, "khach_hang": _GHI})
    url = f"/api/customers/{kh}/quotations?tu=2026-01-01&den=2030-01-01"

    def ids(hh):
        r = client.get(url, headers=hh)
        assert r.status_code == 200, r.text
        return {x["id"] for x in r.json()["items"]}

    assert ids(ca_hai) == {tm, sx}
    assert ids(chi_sx_kh) == {sx}


# --- Người nhận lấy từ HỒ SƠ khách (khách chưa có dòng danh bạ nào) ---------------------------

def _khach_chi_co_ho_so(client, h, ten: str) -> int:
    from app.models.customer import Customer, CustomerContact

    kh = _khach(client, h, ten)
    with SessionLocal() as db:
        db.query(CustomerContact).filter(CustomerContact.customer_id == kh).delete()
        c = db.get(Customer, kh)
        c.contact_name, c.phone = "Chị Ngọc", "0908123456"
        db.commit()
    return kh


def _da_luu(qid: int) -> tuple:
    """Đọc thẳng DB: chi tiết báo giá tự lấy tạm liên hệ của khách khi cột trống nên không chứng minh gì."""
    with SessionLocal() as db:
        q = db.get(Quote, qid)
        return q.contact_id, q.contact_name_snapshot, q.contact_phone_snapshot


def _dong_y(client, h, qid: int) -> dict:
    client.post(f"/api/quotations/{qid}/transition", headers=h, json={"to_status": "sent"})
    client.post(f"/api/quotations/{qid}/transition", headers=h, json={"to_status": "accepted"})
    r = client.get(f"/api/thuong-mai/bao-gia/{qid}/khung-don", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_nguoi_nhan_tu_ho_so_khach_duoc_luu_va_theo_sang_don(client, bat_tm):
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-NN1")
    kh = _khach_chi_co_ho_so(client, h, "KH chỉ có hồ sơ")
    dong = [{"hang_id": hid, "dvt": dv, "qty": 2}]
    # Màn gửi contact_id null vì không có ai trong danh bạ, trong khi ô đang hiện tên ở hồ sơ.
    r = client.post("/api/thuong-mai/bao-gia", headers=h,
                    json={"customer_id": kh, "lines": dong, "contact_id": None})
    assert r.status_code == 201, r.text
    bg = r.json()
    assert _da_luu(bg["id"]) == (None, "Chị Ngọc", "0908123456")
    # Sửa lại cũng không xoá mất.
    r = client.put(f"/api/thuong-mai/bao-gia/{bg['id']}", headers=h,
                   json={"customer_id": kh, "lines": dong, "contact_id": None})
    assert _da_luu(bg["id"]) == (None, "Chị Ngọc", "0908123456")
    k = _dong_y(client, h, bg["id"])
    assert (k["contact_name"], k["contact_phone"]) == ("Chị Ngọc", "0908123456")
    r = client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": kh, "quotation_id": bg["id"], "lines": k["lines"], "contact_id": None})
    assert r.status_code == 201, r.text
    assert (r.json()["delivery_contact_name"], r.json()["delivery_contact_phone"]) == ("Chị Ngọc", "0908123456")
    # Lưu nháp lại từ trang Sửa đơn vẫn giữ.
    r = client.put(f"/api/thuong-mai/don/{r.json()['id']}", headers=h,
                   json={"customer_id": kh, "lines": k["lines"], "contact_id": None})
    assert r.status_code == 200, r.text
    assert r.json()["delivery_contact_name"] == "Chị Ngọc"


def test_co_y_bo_nguoi_nhan_thi_don_de_trong(client, bat_tm):
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-NN2")
    kh = _khach_chi_co_ho_so(client, h, "KH bỏ người nhận")
    r = client.post("/api/thuong-mai/bao-gia", headers=h, json={
        "customer_id": kh, "lines": [{"hang_id": hid, "dvt": dv, "qty": 2}], "contact_id": None})
    bg = r.json()
    k = _dong_y(client, h, bg["id"])
    r = client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": kh, "quotation_id": bg["id"], "lines": k["lines"], "contact_id": None,
        "bo_nguoi_nhan": True})
    assert r.status_code == 201, r.text
    o = r.json()
    assert o["delivery_contact_name"] is None and o["delivery_contact_phone"] is None


def test_bao_gia_cu_cot_trong_thi_don_lay_dung_nguoi_dang_hien(client, bat_tm):
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-NN4")
    kh = _khach_chi_co_ho_so(client, h, "KH báo giá cũ")
    bg = client.post("/api/thuong-mai/bao-gia", headers=h, json={
        "customer_id": kh, "lines": [{"hang_id": hid, "dvt": dv, "qty": 2}], "contact_id": None}).json()
    with SessionLocal() as db:
        q = db.get(Quote, bg["id"])
        q.contact_name_snapshot = q.contact_phone_snapshot = None
        db.commit()
    k = _dong_y(client, h, bg["id"])
    assert (k["contact_name"], k["contact_phone"]) == ("Chị Ngọc", "0908123456")
    r = client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": kh, "quotation_id": bg["id"], "lines": k["lines"], "contact_id": None})
    assert r.status_code == 201, r.text
    assert r.json()["delivery_contact_name"] == "Chị Ngọc"


def test_bo_chon_nguoi_trong_danh_ba_thi_bao_gia_de_trong(client, bat_tm):
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-NN3")
    kh = _khach(client, h, "KH có danh bạ")
    r = client.post(f"/api/customers/{kh}/contacts", headers=h, json={"name": "Anh Danh Bạ", "is_primary": True})
    assert r.status_code in (200, 201), r.text
    r = client.post("/api/thuong-mai/bao-gia", headers=h, json={
        "customer_id": kh, "lines": [{"hang_id": hid, "dvt": dv, "qty": 2}], "contact_id": None})
    assert r.status_code == 201, r.text
    assert _da_luu(r.json()["id"]) == (None, None, None)


def test_doi_khach_tren_don_nhap_thi_bo_ten_cua_khach_cu(client, bat_tm):
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-NN5")
    kh = _khach_chi_co_ho_so(client, h, "KH cũ")
    bg = client.post("/api/thuong-mai/bao-gia", headers=h, json={
        "customer_id": kh, "lines": [{"hang_id": hid, "dvt": dv, "qty": 2}], "contact_id": None}).json()
    k = _dong_y(client, h, bg["id"])
    don = client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": kh, "quotation_id": bg["id"], "lines": k["lines"], "contact_id": None}).json()
    moi = _khach(client, h, "KH mới chưa có ai")
    r = client.put(f"/api/thuong-mai/don/{don['id']}", headers=h,
                   json={"customer_id": moi, "lines": k["lines"], "contact_id": None})
    if r.status_code == 200:   # đơn từ báo giá có thể không cho đổi khách
        assert r.json()["delivery_contact_name"] is None
    else:
        assert r.status_code == 400, r.text


def test_hang_chua_co_gia_von_thi_khong_tinh_lai(client, bat_tm):
    """27/12/2026: hàng chưa từng nhập mà tính vốn 0 thì cột Lãi ra hàng nghìn phần trăm."""
    h = _admin(client)
    co, dv = _hang(client, h, "TM-VON1", gia=5000)
    chua, dv2 = _hang(client, h, "TM-VON2", gia=900000)
    kh = _khach(client, h, "KH thiếu vốn")
    _lo(co, dv, 100, 3000)
    r = client.post("/api/thuong-mai/bao-gia", headers=h, json={"customer_id": kh, "lines": [
        {"hang_id": co, "dvt": dv, "qty": 10}, {"hang_id": chua, "dvt": dv2, "qty": 10}]})
    assert r.status_code == 201, r.text

    def dong_ds(headers):
        ds = client.get("/api/quotations?loai=thuong_mai&size=50", headers=headers).json()["items"]
        return next(x for x in ds if x["id"] == r.json()["id"])

    row = dong_ds(h)
    assert row["margin_percent"] is None and row["thieu_gia_von"] is True
    # Người không có ô Xem giá vốn không được biết gì về giá vốn, kể cả việc thiếu.
    row = dong_ds(_nguoi("bg_tm_thieu_von", {"bao_gia_thuong_mai": _GHI}))
    assert row["margin_percent"] is None and row["thieu_gia_von"] is False


def test_cong_duyet_khong_mang_lai_cua_bao_gia_thuong_mai(client, bat_tm):
    """Quy trình duyệt rẽ nhánh theo "Lãi trên giá vốn": báo giá thương mại (thiếu vốn hay đủ vốn) không
    được mang con số lãi nào vào cổng, không thì dòng thiếu vốn làm lãi ảo và đi sai nhánh."""
    from app.services.duyet.loai.bao_gia import BaoGia

    h = _admin(client)
    co, dv = _hang(client, h, "TM-CONG1", gia=5000)
    chua, dv2 = _hang(client, h, "TM-CONG2", gia=900000)
    kh = _khach(client, h, "KH cổng duyệt")
    _lo(co, dv, 100, 3000)
    r = client.post("/api/thuong-mai/bao-gia", headers=h, json={"customer_id": kh, "lines": [
        {"hang_id": co, "dvt": dv, "qty": 10}, {"hang_id": chua, "dvt": dv2, "qty": 10}]})
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        gia_tri = BaoGia().doc(db, db.get(Quote, r.json()["id"])).gia_tri
    assert gia_tri["lai_tren_von"] is None and gia_tri["duoi_von"] is False
