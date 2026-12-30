"""Rà phân quyền 24/12/2026 — mỗi mục một người chỉ có ĐÚNG ô nêu ra, kèm ca người đủ quyền vẫn chạy.

Ba nhóm: đường cũ và dữ liệu lộ; bị chặn oan; phân hệ tắt mà vẫn vào được.
"""
from __future__ import annotations

from io import BytesIO

import pytest
from openpyxl import load_workbook
from sqlalchemy import Boolean

from app.config import settings
from app.db import SessionLocal
from app.models.accounting import CompanyBankAccount
from app.models.department import Department
from app.models.employee import Employee, EmployeeAttachment
from app.models.purchase import Supplier, SupplierItem
from app.models.role import SCOPE_ALL, SCOPE_DEPARTMENT, SCOPE_OWN, RolePermission
from app.models.vat_lieu_kho import VatTuInAn
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.schemas.order import OrderDetailOut, OrderLineOut
from app.security import create_access_token, create_file_token, hash_password
from app.storage import get_storage, url_from_key


def _nguoi(ten: str, o: dict[str, dict], *, phong: str = "Phòng thử quyền", scope: str = SCOPE_ALL) -> int:
    """Tài khoản chỉ có đúng các ô trong `o` = {module: {can_...: True}}."""
    with SessionLocal() as db:
        depts, roles, users = DepartmentRepository(db), RoleRepository(db), UserRepository(db)
        dept = depts.get_by_name(phong) or depts.create(name=phong)
        role = roles.create(name=f"Vai {ten}", department_id=dept.id)
        for m, co in o.items():
            roles.set_permission(role_id=role.id, module_key=m, scope=scope, **co)
        u = users.create(username=ten, name=ten, password_hash=hash_password("x"))
        users.set_assignment(u, department_id=dept.id, role_id=role.id, is_active=True)
        return u.id


def _h(uid: int) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(uid))}"}


def _chi(ten: str, *khoa: str, **kw) -> dict:
    """Header của người chỉ có ô Xem ở các module `khoa`."""
    return _h(_nguoi(ten, {k: {"can_read": True} for k in khoa}, **kw))


# --- 1, 3, 12: đường cũ đã gỡ -------------------------------------------------------------------
@pytest.mark.parametrize("duong", [
    "/api/supplier-items/catalog",
    "/api/accounting/sales-invoices/{invoice_id}/cancel",
    "/api/kho/phieu/lo/export.xlsx",
])
def test_duong_cu_da_go(client, duong):
    assert duong not in {getattr(r, "path", None) for r in client.app.routes}


# --- 2: danh sách tài khoản theo phạm vi Hồ sơ nhân sự --------------------------------------------
def _xem_tai_khoan(client, h, uid) -> list[int]:
    return [client.get(f"/api/users/{uid}{duoi}", headers=h).status_code
            for duoi in ("", "/sessions", "/activity")]


def test_tai_khoan_loc_theo_pham_vi(client):
    doc = {"nhan_su": {"can_read": True}}
    truong = _nguoi("pv-truong", doc, phong="PV Một", scope=SCOPE_DEPARTMENT)
    cung = _nguoi("pv-cung", {}, phong="PV Một")
    khac = _nguoi("pv-khac", {}, phong="PV Hai")
    rieng = _nguoi("pv-rieng", doc, phong="PV Một", scope=SCOPE_OWN)
    het = _nguoi("pv-het", doc, phong="PV Hai", scope=SCOPE_ALL)
    # Người có hồ sơ thì xét theo phòng trên HỒ SƠ, như danh sách nhân viên.
    with SessionLocal() as db:
        hai = DepartmentRepository(db).get_by_name("PV Hai").id
        mot = DepartmentRepository(db).get_by_name("PV Một").id
        db.add(Employee(code="PVK1", full_name="Khác", user_id=khac, department_id=hai))
        db.add(Employee(code="PVK2", full_name="Cùng", user_id=cung, department_id=mot))
        db.commit()

    def ds(uid):
        return {u["id"] for u in client.get("/api/users", headers=_h(uid)).json()}

    assert ds(truong) == {truong, cung, rieng}
    assert ds(rieng) == {rieng}
    assert {truong, cung, khac, rieng, het} <= ds(het)

    assert _xem_tai_khoan(client, _h(truong), cung) == [200, 200, 200]
    assert _xem_tai_khoan(client, _h(truong), khac) == [403, 403, 403]
    assert _xem_tai_khoan(client, _h(rieng), cung) == [403, 403, 403]
    assert _xem_tai_khoan(client, _h(rieng), rieng) == [200, 200, 200]
    assert _xem_tai_khoan(client, _h(het), khac) == [200, 200, 200]
    assert _xem_tai_khoan(client, _h(het), 999_999) == [404, 404, 404]


def test_quyen_quan_tri_tai_khoan_khong_bi_chan_theo_pham_vi(client):
    """Chủ chốt: người giữ ô Đặt lại mật khẩu là được tin cậy, không xét phạm vi."""
    hr = _nguoi("pv-hr", {"nhan_su": {"can_read": True, "can_reset_password": True}},
                phong="PV Một", scope=SCOPE_DEPARTMENT)
    khac = _nguoi("pv-dich", {}, phong="PV Hai")
    assert client.post(f"/api/users/{khac}/reset-password", headers=_h(hr)).status_code == 200


# --- 4 + 9: danh sách nhà cung cấp ----------------------------------------------------------------
def _ncc() -> None:
    with SessionLocal() as db:
        s = Supplier(name="NCC Che Giá", tax_code="0109", phone="09", email="a@b.vn", address="HN", contact_name="A",
                     supplier_group="paper", status="active", credit_limit=5_000_000, credit_days=30)
        s.items = [SupplierItem(item_name="Giấy C300", unit="to", unit_price=1_800, vat_percent=8)]
        db.add(s)
        db.commit()


def _doc_ncc(client, h) -> dict:
    r = client.get("/api/suppliers?q=NCC Che Giá", headers=h)
    assert r.status_code == 200, r.text
    return r.json()["items"][0]


@pytest.mark.parametrize("khoa", ["hoa_don_mua", "yeu_cau_mua_hang"])
def test_ncc_khong_co_quyen_gia_thi_che_tien(client, khoa):
    _ncc()
    d = _doc_ncc(client, _chi(f"ncc-{khoa}", khoa))
    assert d["name"] == "NCC Che Giá" and d["credit_days"] == 30
    assert d["credit_limit"] is None
    assert d["items"][0]["item_name"] == "Giấy C300"
    assert d["items"][0]["unit_price"] is None and d["items"][0]["gia_quy_doi"] is None


@pytest.mark.parametrize("khoa", ["nha_cung_cap", "thu_mua"])
def test_ncc_co_quyen_gia_thay_du(client, khoa):
    _ncc()
    d = _doc_ncc(client, _chi(f"ncc-du-{khoa}", khoa))
    assert d["credit_limit"] == 5_000_000 and d["items"][0]["unit_price"] == 1_800


def test_ncc_nguoi_khong_co_o_nao_van_403(client):
    assert client.get("/api/suppliers", headers=_chi("ncc-khong", "khach_hang")).status_code == 403


# --- 5: đơn hàng không mang giá vốn ---------------------------------------------------------------
def test_don_hang_khong_tra_gia_von():
    assert not {"order_cost", "margin_pct"} & set(OrderDetailOut.model_fields)
    assert "cost_snapshot" not in OrderLineOut.model_fields


# --- 6: giá vật tư khác ---------------------------------------------------------------------------
VT = "/api/vat-lieu-kho/vat-tu-in-an"


def _vat_tu() -> int:
    with SessionLocal() as db:
        v = VatTuInAn(ma="VT-GIA", ten="Keo che giá", don_gia=1_234, cong_thuc_gia="don_gia_vat_tu * 2")
        db.add(v)
        db.commit()
        return v.id


def _gia_db(vid: int) -> tuple:
    with SessionLocal() as db:
        v = db.get(VatTuInAn, vid)
        return float(v.don_gia), v.cong_thuc_gia, v.ten


def test_vat_tu_che_gia_va_sua_khong_mat_gia(client):
    vid = _vat_tu()
    h = _h(_nguoi("vt-sua", {"dm_vat_tu": {"can_read": True, "can_create": True, "can_update": True}}))
    ds = client.get(f"{VT}?q=VT-GIA", headers=h).json()["items"]
    assert ds[0]["don_gia"] is None
    assert client.get(f"{VT}/{vid}", headers=h).json()["don_gia"] is None

    # Sửa tên, ô giá gửi lên rỗng như form ⇒ giá và công thức cũ còn nguyên.
    r = client.put(f"{VT}/{vid}", headers=h, json={
        "ma": "VT-GIA", "ten": "Keo đổi tên", "don_gia": None, "cong_thuc_gia": "don_gia_vat_tu * 2"})
    assert r.status_code == 200, r.text
    assert r.json()["don_gia"] is None
    assert _gia_db(vid) == (1_234, "don_gia_vat_tu * 2", "Keo đổi tên")
    # Gõ đè giá mình không được xem thì không ăn.
    client.put(f"{VT}/{vid}", headers=h, json={"ma": "VT-GIA", "ten": "Keo đổi tên", "don_gia": 5})
    assert _gia_db(vid)[0] == 1_234

    # File Excel không có cột nào mang giá.
    x = client.get(f"{VT}/mau-excel", headers=h)
    assert x.status_code == 200, x.text
    o = {c for ws in load_workbook(BytesIO(x.content)) for hang in ws.iter_rows(values_only=True) for c in hang}
    assert "VT-GIA" in o and 1_234 not in o and "Đơn giá" not in o


def test_vat_tu_nguoi_xem_gia_thay_va_sua_duoc(client):
    vid = _vat_tu()
    h = _h(_nguoi("vt-gia", {"dm_vat_tu": {"can_read": True, "can_update": True},
                             "dm_giay": {"can_view_cost": True}}))
    assert client.get(f"{VT}/{vid}", headers=h).json()["don_gia"] == 1_234
    r = client.put(f"{VT}/{vid}", headers=h, json={"ma": "VT-GIA", "ten": "Keo", "don_gia": 2_000})
    assert r.status_code == 200 and r.json()["don_gia"] == 2_000


# --- 10: ô chọn tài khoản công ty -----------------------------------------------------------------
TK = "/api/accounting/company-bank-accounts"
O_CHON = {"id", "account_holder", "account_number", "bank_name", "bank_branch", "currency", "is_active",
          "use_for_receipts", "use_for_payments"}


def test_lap_phieu_chon_duoc_tai_khoan_cong_ty(client):
    with SessionLocal() as db:
        db.add(CompanyBankAccount(account_holder="Cong ty", account_number="0123", bank_name="VCB",
                                  bank_branch="Hà Nội", note="ghi chú nội bộ"))
        db.commit()
    for khoa in ("phieu_chi", "phieu_thu"):
        h = _chi(f"tk-{khoa}", khoa)
        r = client.get(TK, headers=h)
        assert r.status_code == 200, r.text
        assert set(r.json()[0]) == O_CHON
        # Màn Tài khoản ngân hàng (số thu chi từng tài khoản) vẫn đóng.
        assert client.get(f"{TK}/thong-ke?tu_ngay=2026-12-01&den_ngay=2026-12-24", headers=h).status_code == 403
    du = client.get(TK, headers=_chi("tk-du", "tk_ngan_hang")).json()[0]
    assert du["note"] == "ghi chú nội bộ" and "created_at" in du
    assert client.get(TK, headers=_chi("tk-khong", "khach_hang")).status_code == 403


# --- 11: tệp đính kèm -----------------------------------------------------------------------------
@pytest.fixture
def tep():
    """Đặt tệp vào kho tạm rồi dọn sau test."""
    da_dat: list[str] = []

    def dat(key: str) -> str:
        get_storage().save(key, b"noi dung", "application/pdf")
        da_dat.append(key)
        return key

    yield dat
    for k in da_dat:
        get_storage().delete(k)


def _mo(client, uid: int, key: str) -> int:
    client.cookies.clear()
    return client.get(url_from_key(key), headers={"Cookie": f"file_access={create_file_token(str(uid))}"}).status_code


def test_tep_ho_so_chi_chu_ho_so_mo_duoc(client, tep):
    toi = _nguoi("tep-toi", {})
    ban = _nguoi("tep-ban", {})
    hr = _nguoi("tep-hr", {"nhan_su": {"can_read": True}})
    with SessionLocal() as db:
        e1 = Employee(code="TEP1", full_name="Tôi", user_id=toi)
        e2 = Employee(code="TEP2", full_name="Bạn", user_id=ban)
        db.add_all([e1, e2])
        db.flush()
        k1, k2 = f"hr/{e1.id}/aa11_hd.pdf", f"hr/{e2.id}/bb22_hd.pdf"
        for e, k in ((e1, k1), (e2, k2)):
            db.add(EmployeeAttachment(employee_id=e.id, file_name="hd.pdf", file_url=url_from_key(k)))
        # Tệp nằm đúng thư mục của tôi mà không có trong hồ sơ (đã gỡ) thì cũng không mở.
        k3 = f"hr/{e1.id}/cc33_go.pdf"
        db.commit()
    for k in (k1, k2, k3):
        tep(k)
    assert _mo(client, toi, k1) == 200
    assert _mo(client, toi, k2) == 403
    assert _mo(client, toi, k3) == 403
    assert _mo(client, hr, k1) == 200 and _mo(client, hr, k2) == 200


def test_tep_ho_so_theo_pham_vi_nhan_su(client, tep):
    """Ô Hồ sơ nhân sự phạm vi hẹp: tệp của người ngoài phạm vi không mở được dù biết đường dẫn."""
    trong = _nguoi("tep-pv-trong", {}, phong="Phòng tệp A")
    ngoai = _nguoi("tep-pv-ngoai", {}, phong="Phòng tệp B")
    xem = {"nhan_su": {"can_read": True}}
    ca_phong = _nguoi("tep-pv-phong", xem, phong="Phòng tệp A", scope="department")
    cua_toi = _nguoi("tep-pv-toi", xem, phong="Phòng tệp A", scope="own")
    toan_ct = _nguoi("tep-pv-all", xem, phong="Phòng tệp A")
    khoa = []
    with SessionLocal() as db:
        for i, uid in enumerate((trong, ngoai)):
            phong = UserRepository(db).get_by_id(uid).department_id
            e = Employee(code=f"TEPPV{i}", full_name=f"Người {i}", user_id=uid, department_id=phong)
            db.add(e)
            db.flush()
            khoa.append(f"hr/{e.id}/ee5{i}_cccd.pdf")
            db.add(EmployeeAttachment(employee_id=e.id, file_name="cccd.pdf", file_url=url_from_key(khoa[-1])))
        db.commit()
    for k in khoa:
        tep(k)
    k_trong, k_ngoai = khoa
    assert _mo(client, ca_phong, k_trong) == 200 and _mo(client, ca_phong, k_ngoai) == 403
    assert _mo(client, cua_toi, k_trong) == 403 and _mo(client, cua_toi, k_ngoai) == 403
    assert _mo(client, toan_ct, k_trong) == 200 and _mo(client, toan_ct, k_ngoai) == 200


def test_hoa_don_mua_doc_duoc_don_vi(client):
    """Form ghi hóa đơn mua có ô ĐVT: thiếu cổng đọc thì ô rỗng và báo 403."""
    assert client.get("/api/don-vi", headers=_chi("dv-hdm", "hoa_don_mua")).status_code == 200
    assert client.get("/api/don-vi", headers=_chi("dv-khac", "phieu_thu")).status_code == 403


def test_so_gia_mat_hang_khong_co_bao_loi_ro(client):
    """Mặt hàng không còn: báo 404 có chữ, trước đây đứt vì thiếu import."""
    r = client.get("/api/supplier-items/so-gia?hang_loai=vat_tu&hang_id=99999999",
                   headers=_chi("so-gia", "nha_cung_cap"))
    assert r.status_code == 404, r.text


def test_tep_don_mua_mo_theo_ai_xem_duoc_don(client, tep):
    """Ai mở được đơn mua (kể cả ngăn chỉ xem từ Phiếu chi, Công nợ) thì mở được tệp của đơn.
    Ô `ke_toan` đã thôi có tác dụng ở đây."""
    k = tep("mua-hang/7/dd44_hop-dong.pdf")
    for ten, o, ma in (("tep-kt", "ke_toan", 403), ("tep-tm", "thu_mua", 200), ("tep-pc", "phieu_chi", 200),
                       ("tep-cn", "cong_no_phai_tra", 200), ("tep-khac", "phieu_thu", 403)):
        assert _mo(client, _nguoi(ten, {o: {"can_read": True}}), k) == ma, o


def test_tep_don_va_bao_gia_theo_loai_chung_tu(client, tep, monkeypatch):
    """Bản cài có thương mại: tệp của đơn / báo giá thương mại mở bằng ô thương mại."""
    from app.models.customer import Customer
    from app.models.order import SOURCE_THUONG_MAI, Order
    from app.models.quotation import Quote

    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")
    with SessionLocal() as db:
        kh = Customer(code="KH-TEP", name="Khách tệp")
        db.add(kh)
        db.flush()
        tm = Order(order_no="DH-TEP1", customer_id=kh.id, source_type=SOURCE_THUONG_MAI)
        sx = Order(order_no="DH-TEP2", customer_id=kh.id)
        bg = Quote(quote_number="BG-TEP1", customer_id=kh.id, loai="thuong_mai")
        db.add_all([tm, sx, bg])
        db.commit()
        k_tm, k_sx, k_bg = f"don-hang/{tm.id}/a_po.pdf", f"don-hang/{sx.id}/b_po.pdf", f"bao-gia/{bg.id}/c.pdf"
    for k in (k_tm, k_sx, k_bg):
        tep(k)
    don_tm = _nguoi("tep-dtm", {"don_ban_thuong_mai": {"can_read": True}})
    don_sx = _nguoi("tep-dsx", {"don_hang_ban": {"can_read": True}})
    bg_tm = _nguoi("tep-bgtm", {"bao_gia_thuong_mai": {"can_read": True}})
    assert (_mo(client, don_tm, k_tm), _mo(client, don_tm, k_sx)) == (200, 403)
    assert (_mo(client, don_sx, k_tm), _mo(client, don_sx, k_sx)) == (403, 200)
    assert (_mo(client, bg_tm, k_bg), _mo(client, don_tm, k_bg)) == (200, 403)
    # Bản cài không có thương mại: mọi đơn đi ô Đơn hàng bán như cũ.
    monkeypatch.setattr(settings, "phan_he_bat", "")
    assert _mo(client, don_sx, k_tm) == 200


# --- 13: vai Giám đốc của DB trắng ----------------------------------------------------------------
def test_vai_giam_doc_db_trang_du_o(client):
    """`_full` là "toàn quyền một màn": mọi cột quyền phải bật, trừ ảnh khuôn mặt (chủ tự tích) và các ô
    khai riêng theo vai hoặc theo dòng quyền của tổ. `can_assign_work` là ô chết, không route nào hỏi."""
    from app.seed import _full

    rieng = {"can_approve_exception", "can_view_face", "can_run_order", "can_confirm_output", "can_warehouse",
             "can_assign_work"}
    cot = {c.name for c in RolePermission.__table__.columns
           if c.name.startswith("can_") and isinstance(c.type, Boolean)}
    bat = {k for k, v in _full(SCOPE_ALL).items() if v is True}
    assert {"can_handover", "can_record_output"} <= bat
    assert cot - bat <= rieng, cot - bat - rieng
    assert "can_view_face" not in bat


# --- 15, 16: phân hệ tắt ---------------------------------------------------------------------------
KM = ("/api/giao-hang/muc-khoan-km", "/api/giao-hang/departments/{d}/khoan-km-pct")
KCS = ("/api/san-xuat-kcs-tieu-chi", "/api/san-xuat-kcs-tieu-chi/khai-bao", "/api/san-xuat/kcs/cong-doan",
       "/api/san-xuat/kcs/bao-cao")


def test_khoan_km_chan_khi_tat_giao_hang(client, monkeypatch):
    h = _h(_nguoi("km-pb", {"phong_ban": {"can_read": True, "can_update": True}}))
    with SessionLocal() as db:
        d = DepartmentRepository(db).get_by_name("Phòng thử quyền").id
    duong = [u.format(d=d) for u in KM]
    assert [client.get(u, headers=h).status_code for u in duong] == [200, 200]
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")
    assert [client.get(u, headers=h).status_code for u in duong] == [404, 404]
    assert client.post(duong[0], headers=h, json={"ten": "Mức thử"}).status_code == 404
    assert client.put(duong[1], headers=h, json={"pct_tai_xe": 60, "pct_phu_xe": 40}).status_code == 404
    monkeypatch.setattr(settings, "phan_he_tat", "")
    assert [client.get(u, headers=h).status_code for u in duong] == [200, 200]


def test_kcs_chan_khi_tat(client, monkeypatch):
    from tests.quyen_to_fixtures import cap_quyen_to

    uid = _nguoi("kcs-sx", {"san_xuat": {"can_read": True}})
    with SessionLocal() as db:
        u = UserRepository(db).get_by_id(uid)
        to = db.get(Department, u.department_id)
        to.la_san_xuat = True
        cap_quyen_to(db, u, to, viec=())
        db.commit()
    h = _h(uid)
    assert [client.get(u, headers=h).status_code for u in KCS] == [200] * 4
    monkeypatch.setattr(settings, "phan_he_tat", "kcs")
    r = [client.get(u, headers=h) for u in (*KCS, "/api/san-xuat/kcs/nhom/999999/dong")]
    assert [x.status_code for x in r] == [404] * 5
    assert all("Phân hệ này không dùng" in x.json()["detail"] for x in r)
    monkeypatch.setattr(settings, "phan_he_tat", "")
    assert [client.get(u, headers=h).status_code for u in KCS] == [200] * 4
