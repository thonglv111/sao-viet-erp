"""Ma trận quyền dòng Tính giá: Thao tác KHÔNG kéo theo ô tiền nào (29/12/2026), "Xem chi tiết giá vốn" kéo theo
"Xem tổng giá vốn". Luật nằm ở MÁY CHỦ, giao diện bật kèm chỉ để người cấp quyền thấy ngay.
"""
from __future__ import annotations

from tests.test_sua_luong_keo_xem_luong import _vai_moi
from tests.test_kho_de_nghi import _admin

from app.db import SessionLocal
from app.repositories.rbac_repo import RoleRepository


def _quyen_tinh_gia(rid: int):
    db = SessionLocal()
    try:
        return RoleRepository(db).get_permission(rid, "tinh_gia_thanh")
    finally:
        db.close()


def test_thao_tac_khong_keo_theo_o_gia_von(client):
    admin = _admin(client)
    rid = _vai_moi("Vai sửa phiếu tính giá")
    r = client.put(f"/api/roles/{rid}/permissions", headers=admin, json={"permissions": [
        {"module_key": "tinh_gia_thanh", "can_read": True, "can_create": True, "can_update": True,
         "can_delete": True, "can_view_cost": False, "scope": "own"}]})
    assert r.status_code in (200, 204), r.text
    p = _quyen_tinh_gia(rid)
    assert p.can_update and not p.can_view_cost and not p.can_view_cost_total


def test_xem_chi_tiet_keo_theo_xem_tong(client):
    admin = _admin(client)
    rid = _vai_moi("Vai xem chi tiết giá vốn")
    r = client.put(f"/api/roles/{rid}/permissions", headers=admin, json={"permissions": [
        {"module_key": "tinh_gia_thanh", "can_read": True, "can_view_cost": True,
         "can_view_cost_total": False, "scope": "own"}]})
    assert r.status_code in (200, 204), r.text
    p = _quyen_tinh_gia(rid)
    assert p.can_view_cost and p.can_view_cost_total and not p.can_update


def test_chi_xem_tinh_gia_thi_khong_tu_bat(client):
    admin = _admin(client)
    rid = _vai_moi("Vai chỉ xem phiếu tính giá")
    r = client.put(f"/api/roles/{rid}/permissions", headers=admin, json={"permissions": [
        {"module_key": "tinh_gia_thanh", "can_read": True, "scope": "own"}]})
    assert r.status_code in (200, 204), r.text
    p = _quyen_tinh_gia(rid)
    assert p.can_read and not p.can_view_cost and not p.can_view_cost_total
