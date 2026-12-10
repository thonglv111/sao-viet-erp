"""Tách quyền đơn thương mại khỏi đơn sản xuất — chỉ In Hà Phương, theo phân hệ `thuong_mai`
(docs/design-ha-phuong-30-11-2026.md phần 4). Người chỉ có một loại quyền không mở được chứng từ
loại kia, kể cả gọi thẳng API."""
from __future__ import annotations

import pytest

from app.config import settings
from app.db import SessionLocal
from app.models.order import Order
from tests.test_don_thuong_mai import _admin, _hang, _khach

_DU = dict(can_read=True, can_create=True, can_update=True, can_view_cost=True)


@pytest.fixture
def bat_tm(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")


def _nguoi(username: str, *modules: str) -> dict[str, str]:
    """User có vai riêng chỉ bật đủ bit ở `modules` (phạm vi Tất cả)."""
    from app.models.role import SCOPE_ALL
    from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
    from app.repositories.user_repo import UserRepository
    from app.security import create_access_token, hash_password

    s = SessionLocal()
    try:
        users, depts, roles = UserRepository(s), DepartmentRepository(s), RoleRepository(s)
        kd = depts.get_by_name("Kinh doanh")
        role = roles.create(name=f"role-{username}", department_id=kd.id)
        for m in modules:
            roles.set_permission(role_id=role.id, module_key=m, scope=SCOPE_ALL, **_DU)
        u = users.create(username=username, name=username, password_hash=hash_password("x"))
        users.set_assignment(u, department_id=kd.id, role_id=role.id, is_active=True)
        return {"Authorization": f"Bearer {create_access_token(str(u.id))}"}
    finally:
        s.close()


def _hai_don(client, kh_ra: list | None = None) -> tuple[int, int]:
    """(id đơn thương mại, id đơn sản xuất giả — đổi nguồn của một đơn thương mại)."""
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-QT")
    kh = _khach(client, h, "KH quyền")
    ids = [client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": kh, "lines": [{"hang_id": hid, "dvt": dv, "qty": 1}]}).json()["id"] for _ in range(2)]
    with SessionLocal() as db:
        db.get(Order, ids[1]).source_type = "bao_gia"
        db.commit()
    if kh_ra is not None:
        kh_ra.append(kh)
    return ids[0], ids[1]


def _ids(client, h, loai: str) -> set[int] | int:
    r = client.get(f"/api/orders?loai={loai}&size=50", headers=h)
    return r.status_code if r.status_code != 200 else {x["id"] for x in r.json()["items"]}


def test_chi_co_quyen_thuong_mai(client, bat_tm):
    tm, sx = _hai_don(client)
    h = _nguoi("q_tm", "don_ban_thuong_mai")
    assert client.get(f"/api/orders/{tm}", headers=h).status_code == 200
    assert client.get(f"/api/orders/{tm}/activity", headers=h).status_code == 200
    assert client.get(f"/api/orders/{sx}", headers=h).status_code == 403
    assert client.get(f"/api/orders/{sx}/tien-do", headers=h).status_code == 403
    assert client.post(f"/api/orders/{sx}/confirm", headers=h).status_code == 403
    assert _ids(client, h, "san_xuat") == 403
    assert _ids(client, h, "thuong_mai") == {tm}
    assert client.get("/api/orders/stats?loai=san_xuat", headers=h).status_code == 403
    assert client.get("/api/orders/stats?loai=thuong_mai", headers=h).status_code == 200
    assert client.get("/api/orders/enums", headers=h).status_code == 200


def test_chi_co_quyen_san_xuat(client, bat_tm):
    tm, sx = _hai_don(client)
    h = _nguoi("q_sx", "don_hang_ban")
    assert client.get(f"/api/orders/{sx}", headers=h).status_code == 200
    assert client.get(f"/api/orders/{tm}", headers=h).status_code == 403
    assert client.post(f"/api/orders/{tm}/confirm", headers=h).status_code == 403
    assert _ids(client, h, "thuong_mai") == 403
    assert _ids(client, h, "san_xuat") == {sx}
    # Đường riêng của đơn thương mại cũng chặn.
    assert client.get(f"/api/thuong-mai/don/{tm}/xuat", headers=h).status_code == 403


def test_co_ca_hai_thi_lam_duoc_ca_hai(client, bat_tm):
    tm, sx = _hai_don(client)
    h = _nguoi("q_ca2", "don_hang_ban", "don_ban_thuong_mai")
    assert client.get(f"/api/orders/{tm}", headers=h).status_code == 200
    assert client.get(f"/api/orders/{sx}", headers=h).status_code == 200
    assert _ids(client, h, "san_xuat") == {sx}
    assert _ids(client, h, "thuong_mai") == {tm}


def test_tat_phan_he_thi_nhu_cu(client, bat_tm, monkeypatch):
    tm, sx = _hai_don(client)
    monkeypatch.setattr(settings, "phan_he_bat", "")
    h = _nguoi("q_cu", "don_hang_ban", "don_ban_thuong_mai")
    # Một ô `don_hang_ban` thấy mọi đơn, tham số loai bị bỏ qua.
    assert _ids(client, h, "san_xuat") == {tm, sx}
    assert client.get(f"/api/orders/{tm}", headers=h).status_code == 200
    chi_moi = _nguoi("q_cu_moi", "don_ban_thuong_mai")
    assert client.get(f"/api/orders/{tm}", headers=chi_moi).status_code == 403
    nhan = {m["key"]: m["label"] for m in client.get("/api/rbac/modules", headers=_admin(client)).json()}
    assert nhan.get("don_hang_ban") == "Đơn hàng bán"


def test_nhan_don_san_xuat_khi_bat(client, bat_tm):
    nhan = {m["key"]: m["label"] for m in client.get("/api/rbac/modules", headers=_admin(client)).json()}
    assert nhan["don_hang_ban"] == "Đơn hàng sản xuất"
    assert nhan["don_ban_thuong_mai"] == "Đơn hàng thương mại"
    assert nhan["bao_gia_thuong_mai"] == "Báo giá thương mại"


def test_tat_thuong_mai_thi_ma_tran_khong_co_dong_thuong_mai(client, monkeypatch):
    # Sao Việt Nhật không bật thương mại: ba dòng của phân hệ không được bày ra ma trận quyền.
    monkeypatch.setattr(settings, "phan_he_bat", "")
    keys = {m["key"] for m in client.get("/api/rbac/modules", headers=_admin(client)).json()}
    assert not keys & {"hang_thuong_mai", "bao_gia_thuong_mai", "don_ban_thuong_mai"}
    assert {"bao_gia", "don_hang_ban"} <= keys


def test_migration_chep_quyen_giu_pham_vi():
    from sqlalchemy import inspect, text

    from app.db_migrations import _migrate_cap_quyen_thuong_mai
    from app.models.role import SCOPE_DEPARTMENT
    from app.repositories.rbac_repo import DepartmentRepository, RoleRepository

    s = SessionLocal()
    try:
        roles = RoleRepository(s)
        kd = DepartmentRepository(s).get_by_name("Kinh doanh")
        r = roles.create(name="role-mg0488", department_id=kd.id)
        roles.set_permission(role_id=r.id, module_key="don_hang_ban", scope=SCOPE_DEPARTMENT,
                             can_read=True, can_update=True)
        s.execute(text("DELETE FROM role_permissions WHERE role_id = :r AND module_key = 'don_ban_thuong_mai'"),
                  {"r": r.id})
        s.commit()
        _migrate_cap_quyen_thuong_mai(s)
        _migrate_cap_quyen_thuong_mai(s)   # chạy lại không nhân đôi
        dong = s.execute(text(
            "SELECT scope, can_read, can_update, can_create FROM role_permissions "
            "WHERE role_id = :r AND module_key = 'don_ban_thuong_mai'"), {"r": r.id}).all()
        assert [tuple(x) for x in dong] == [(SCOPE_DEPARTMENT, True, True, False)]
        assert inspect(s.get_bind()).has_table("modules")
    finally:
        s.close()


def test_ngan_khach_chi_hien_loai_duoc_xem(client, bat_tm):
    kh: list[int] = []
    tm, sx = _hai_don(client, kh)
    h = _nguoi("q_khach", "khach_hang", "don_hang_ban")
    r = client.get(f"/api/customers/{kh[0]}/orders?tu=2026-01-01&den=2030-01-01", headers=h)
    assert r.status_code == 200, r.text
    assert [x["id"] for x in r.json()["items"]] == [sx]
    h2 = _nguoi("q_khach2", "khach_hang", "don_hang_ban", "don_ban_thuong_mai")
    r = client.get(f"/api/customers/{kh[0]}/orders?tu=2026-01-01&den=2030-01-01", headers=h2)
    assert {x["id"] for x in r.json()["items"]} == {tm, sx}


def test_so_tren_tab_va_tong_quan_chi_cong_loai_duoc_xem(client, bat_tm):
    """Số trên nhãn tab và các số Tổng quan của ngăn khách chỉ cộng loại người xem đọc được."""
    kh: list[int] = []
    tm, sx = _hai_don(client, kh)
    with SessionLocal() as db:
        for oid in (tm, sx):
            db.get(Order, oid).status = "ordered"
        db.commit()
    ky = "tu=2026-01-01&den=2030-01-01"
    h_sx = _nguoi("q_tab_sx", "khach_hang", "don_hang_ban")
    h_ca = _nguoi("q_tab_ca", "khach_hang", "don_hang_ban", "don_ban_thuong_mai")
    assert client.get(f"/api/customers/{kh[0]}/dem-tab", headers=h_sx).json()["so_don"] == 1
    assert client.get(f"/api/customers/{kh[0]}", headers=h_sx).json()["so_don"] == 1
    assert client.get(f"/api/customers/{kh[0]}/dem-tab", headers=h_ca).json()["so_don"] == 2
    assert client.get(f"/api/customers/{kh[0]}/thong-ke?{ky}", headers=h_sx).json()["don"]["so_don"] == 1
    assert client.get(f"/api/customers/{kh[0]}/thong-ke?{ky}", headers=h_ca).json()["don"]["so_don"] == 2


def test_dong_danh_sach_khach_chi_dem_loai_duoc_xem(client, bat_tm):
    """Cột số đơn / doanh số trên từng dòng danh sách khách cộng đúng loại đơn người xem đọc được,
    khớp với ngăn hồ sơ khách."""
    kh: list[int] = []
    tm, sx = _hai_don(client, kh)
    with SessionLocal() as db:
        for oid in (tm, sx):
            db.get(Order, oid).status = "ordered"
        db.commit()

    def dong(h):
        items = client.get("/api/customers?size=200", headers=h).json()["items"]
        return next(x for x in items if x["id"] == kh[0])

    h_sx = _nguoi("q_ds_sx", "khach_hang", "don_hang_ban")
    h_ca = _nguoi("q_ds_ca", "khach_hang", "don_hang_ban", "don_ban_thuong_mai")
    assert (dong(h_sx)["orders_total"], dong(h_sx)["orders_12m"]) == (1, 1)
    assert (dong(h_ca)["orders_total"], dong(h_ca)["orders_12m"]) == (2, 2)
    assert client.get(f"/api/customers/{kh[0]}", headers=h_sx).json()["customer"]["orders_total"] == 1
