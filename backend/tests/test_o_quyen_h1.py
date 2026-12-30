"""Gói H1 bước 2: ô quyền của huỷ đơn mua, tạm ứng hộ, dòng Đơn mua hàng đã gỡ, migration 0548."""
import pytest

from app.db import SessionLocal
from app.db_migrations import _migrate_o_huy_don_mua
from app.models.purchase import PurchaseRequest
from app.models.role import Role, RolePermission
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository

from tests.test_purchases_api import _create_purchase_request, _supplier
from tests.thong_bao_helpers import dang_nhap, tao_nguoi

MUA = {"can_read": True, "can_create": True, "can_update": True, "scope": "all"}
O_HUY = {**MUA, "can_cancel": True}
CHI_XEM = {"can_read": True, "scope": "all"}

NGUOI = {
    "h1_lap": {"thu_mua": MUA},  # người lập
    "h1_khac": {"thu_mua": MUA},  # Thao tác nhưng không phải người lập, không có ô huỷ
    "h1_o_huy": {"thu_mua": O_HUY},
    "h1_lap_mat_thao_tac": {"thu_mua": CHI_XEM},
}


@pytest.fixture
def quan_tri(client, seed_credentials) -> dict[str, str]:
    r = client.post("/api/auth/login", json=seed_credentials)
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _don(client, quan_tri, *, trang_thai: str, nguoi_lap: int) -> int:
    ncc = _supplier(client, quan_tri, name=f"NCC {trang_thai} {nguoi_lap}")
    pid = _create_purchase_request(client, quan_tri, ncc["id"])["id"]
    with SessionLocal() as db:
        row = db.get(PurchaseRequest, pid)
        row.status, row.created_by_user_id = trang_thai, nguoi_lap
        db.commit()
    return pid


def _huy(client, pid: int, ai: str):
    h = dang_nhap(client, ai)
    co = client.get(f"/api/purchase-requests/{pid}", headers=h).json().get("duoc_huy")
    r = client.post(f"/api/purchase-requests/{pid}/cancel", json={"reason": "Đặt nhầm"}, headers=h)
    return co, r.status_code


@pytest.mark.parametrize("trang_thai, ai, ma", [
    ("draft", "h1_lap", 200),
    ("rejected", "h1_lap", 200),
    ("pending_approval", "h1_lap", 409),
    ("approved", "h1_lap", 403),
    ("purchased", "h1_lap", 403),
    ("draft", "h1_khac", 403),
    ("rejected", "h1_khac", 403),
    ("pending_approval", "h1_khac", 403),
    ("approved", "h1_khac", 403),
    ("draft", "h1_o_huy", 200),
    ("rejected", "h1_o_huy", 200),
    ("pending_approval", "h1_o_huy", 409),
    ("approved", "h1_o_huy", 200),
    ("purchased", "h1_o_huy", 200),
    ("received", "h1_o_huy", 409),
    ("partially_received", "h1_o_huy", 409),
    ("cancelled", "h1_o_huy", 409),
])
def test_huy_don_mua_theo_trang_thai(client, quan_tri, trang_thai, ai, ma):
    ids = {ten: tao_nguoi(ten, perms) for ten, perms in NGUOI.items()}
    pid = _don(client, quan_tri, trang_thai=trang_thai, nguoi_lap=ids["h1_lap"])
    co, status = _huy(client, pid, ai)
    assert status == ma
    assert co is (ma == 200)  # nút hiện đúng khi máy chủ cho


def test_nguoi_lap_da_mat_thao_tac_thi_khong_huy(client, quan_tri):
    uid = tao_nguoi("h1_lap_mat_thao_tac", NGUOI["h1_lap_mat_thao_tac"])
    pid = _don(client, quan_tri, trang_thai="draft", nguoi_lap=uid)
    assert _huy(client, pid, "h1_lap_mat_thao_tac") == (False, 403)


def test_vai_chi_con_o_ke_toan_khong_mo_duoc_don_mua(client, quan_tri):
    tao_nguoi("h1_ke_toan", {"ke_toan": {"can_read": True, "can_approve": True, "scope": "all"}})
    tao_nguoi("h1_phieu_chi", {"phieu_chi": CHI_XEM})
    pid = _don(client, quan_tri, trang_thai="approved", nguoi_lap=1)
    cu = dang_nhap(client, "h1_ke_toan")
    for duong in ("/api/purchase-requests", f"/api/purchase-requests/{pid}", "/api/suppliers"):
        assert client.get(duong, headers=cu).status_code == 403, duong
    pc = dang_nhap(client, "h1_phieu_chi")
    assert client.get(f"/api/purchase-requests/{pid}", headers=pc).status_code == 200


def test_tam_ung_ho_doi_o_quan_ly_tam_ung(client):
    tao_nguoi("h1_tu_xin", {"luong": {"can_read": True, "can_create": True, "scope": "all"}})
    h = dang_nhap(client, "h1_tu_xin")
    than = {"employee_id": 999999, "period_year": 2026, "period_month": 12,
            "advance_date": "2026-12-20", "amount": 100000}
    r = client.post("/api/luong/advances", json=than, headers=h)
    assert r.status_code == 403 and "Quản lý tạm ứng" in r.text, r.text
    r = client.post("/api/luong/advances/bulk", headers=h, json={
        "period_year": 2026, "period_month": 12, "advance_date": "2026-12-20", "kind": "tam_ung",
        "items": [{"employee_id": 999999, "amount": 100000}]})
    assert r.status_code == 403, r.text
    r = client.get("/api/luong/advances/ung-vien?year=2026&month=12&advance_date=2026-12-20", headers=h)
    assert r.status_code == 403, r.text


def _o(db, role_id: int) -> dict[str, tuple]:
    db.expire_all()
    return {p.module_key: (p.can_read, p.can_cancel, p.scope)
            for p in db.query(RolePermission).filter_by(role_id=role_id)}


def test_migration_0548_tung_vai(client):
    with SessionLocal() as db:
        roles = RoleRepository(db)
        phong = DepartmentRepository(db).create(name="Phòng 0548")

        def vai(ten, **o):
            r = roles.create(name=ten, department_id=phong.id)
            for khoa, p in o.items():
                roles.set_permission(role_id=r.id, module_key=khoa, **p)
            return r.id

        duyet = {"can_read": True, "can_approve": True, "scope": "department"}
        co_hai = vai("0548 duyệt có Mua hàng", ke_toan=duyet, thu_mua={"can_read": True, "scope": "all"})
        chi_kt = vai("0548 duyệt không Mua hàng", ke_toan=duyet)
        gia_tri_cu = vai("0548 ô Hủy PMH cũ", thu_mua={"can_read": True, "can_cancel": True, "scope": "all"})
        chi_xem = vai("0548 chỉ xem Kế toán", ke_toan={"can_read": True, "scope": "all"},
                      thu_mua={"can_read": True, "scope": "all"})
        yeu_cau = vai("0548 module khác", yeu_cau_mua_hang={"can_read": True, "can_cancel": True, "scope": "own"})

        for _ in range(2):  # chạy hai lần không đổi thêm
            _migrate_o_huy_don_mua(db)
            assert _o(db, co_hai)["thu_mua"] == (True, True, "all")
            assert _o(db, chi_kt)["thu_mua"] == (False, True, "department")
            assert _o(db, gia_tri_cu)["thu_mua"] == (True, False, "all")
            assert _o(db, chi_xem)["thu_mua"] == (True, False, "all")
            assert _o(db, yeu_cau) == {**_o(db, yeu_cau), "yeu_cau_mua_hang": (True, True, "own")}
            assert "thu_mua" not in _o(db, yeu_cau)


def test_don_bi_tu_choi_roi_huy_van_biet_la_tu_choi(client, quan_tri):
    """Ngăn đơn đã hủy phải ghi đúng "Từ chối bởi" hay "Trả lại bởi": cờ giữ cả sau khi hủy."""
    from app.models.duyet import DuyetLuot

    uid = tao_nguoi("h1_lap", NGUOI["h1_lap"])
    pid = _don(client, quan_tri, trang_thai="cancelled", nguoi_lap=uid)
    h = dang_nhap(client, "h1_lap")
    assert client.get(f"/api/purchase-requests/{pid}", headers=h).json()["bi_tu_choi"] is False
    with SessionLocal() as db:
        db.add(DuyetLuot(loai="don_mua_hang", ban_ghi_id=pid, trang_thai="rejected", nguoi_gui_id=uid, vong=1, anh_chup={}))
        db.commit()
    assert client.get(f"/api/purchase-requests/{pid}", headers=h).json()["bi_tu_choi"] is True


def test_vai_mau_luc_cai_moi(client, monkeypatch):
    """Vai mẫu theo gói H1 bước 3, với bản cài tắt Giao hàng, Tài sản, KCS như Sao Việt Nhật."""
    from app.config import settings
    from app.seed import seed_roles

    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang,tai_san,kcs")
    with SessionLocal() as db:
        db.query(RolePermission).delete()
        db.commit()
        seed_roles(db)
        roles, depts = RoleRepository(db), DepartmentRepository(db)

        def o(phong: str, ten: str) -> dict[str, RolePermission]:
            r = roles.get_by_name_and_department(ten, depts.get_by_name(phong).id)
            return {p.module_key: p for p in db.query(RolePermission).filter_by(role_id=r.id)}

        tro_ly = o("Kinh doanh", "Trợ lý kinh doanh")
        pgh = tro_ly["phieu_giao_hang"]
        assert (pgh.can_read, pgh.can_create, pgh.can_update, pgh.can_view_cost, pgh.can_handover, pgh.scope) == (
            True, True, True, True, True, "all")
        assert not tro_ly["khach_hang"].can_update
        # Trợ lý lập phiếu tính giá, báo giá, đơn hộ mọi sale và thấy giá vốn (sách Kinh doanh, mục Trợ lý và Sale).
        for man in ("tinh_gia_thanh", "bao_gia", "don_hang_ban"):
            p = tro_ly[man]
            assert (p.can_read, p.can_create, p.can_update, p.scope) == (True, True, True, "all"), man
        assert tro_ly["tinh_gia_thanh"].can_view_cost and tro_ly["quy_trinh_kinh_doanh"].can_read
        assert not tro_ly["bao_gia"].can_approve_exception and not tro_ly["don_hang_ban"].can_request
        sale = o("Kinh doanh", "NV Sales")["phieu_giao_hang"]
        assert (sale.can_read, sale.can_update, sale.scope) == (True, False, "own")
        for ten in ("Trưởng phòng KD", "Giám đốc Kinh doanh"):
            assert not o("Kinh doanh", ten)["don_hang_ban"].can_approve_exception, ten
        assert o("Sản xuất", "Kế hoạch SX")["san_xuat"].can_reassign
        assert o("Mua hàng", "Trưởng bộ phận mua hàng")["hoa_don_mua"].can_create
        kt = o("Kế toán", "Kế toán bán hàng")["phieu_giao_hang"]
        assert (kt.can_read, kt.can_view_cost, kt.can_update) == (True, True, False)

        # Phân hệ đang tắt: vai mẫu không có ô nào; Giám đốc vẫn đủ.
        vai_khac = db.query(RolePermission).join(Role, Role.id == RolePermission.role_id).filter(
            Role.name != "Giám đốc", RolePermission.module_key.in_(("giao_hang", "tai_san", "kcs")))
        assert vai_khac.count() == 0
        assert o("Ban giám đốc", "Giám đốc")["giao_hang"].can_read
