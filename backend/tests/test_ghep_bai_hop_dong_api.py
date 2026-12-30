"""Hợp đồng HTTP của bài ghép: chỉ còn `/api/lsx/bai-ghep`, gác bằng quyền Lệnh sản xuất.

Thay `test_bai_ghep_2_api.py` (màn Bài ghép riêng gỡ 23/12/2026)."""
from __future__ import annotations

from app.db import SessionLocal
from app.main import app
from app.models.module import Module
from app.models.role import SCOPE_ALL, RolePermission
from app.routers.ke_hoach_vat_tu import get_service as get_material_service
from tests.test_duong_nong import _admin, _login, _mk_user
from tests.test_giao_lenh import _don, _lenh

API = "/api/lsx/bai-ghep"

#: Chép tay để đổi hay gỡ route là test đỏ, không im lặng.
HOP_DONG = {
    ("/ghep", "POST"), ("/{bai_ghep_id}", "GET"), ("/{bai_ghep_id}", "PUT"),
    ("/{bai_ghep_id}/buoc/{step_key}", "PUT"), ("/{bai_ghep_id}/khuon-chon-duoc", "GET"),
    ("/{bai_ghep_id}/lenh/{lsx_id}", "DELETE"), ("/{bai_ghep_id}/trang-thai", "POST"),
    ("/{bai_ghep_id}/so-do", "GET"), ("/{bai_ghep_id}/vat-tu-hieu-luc", "GET"),
    ("/{bai_ghep_id}/activity", "GET"), ("/{bai_ghep_id}/tinh-thu", "POST"),
    ("/{bai_ghep_id}/dinh-kem", "GET"), ("/{bai_ghep_id}/dinh-kem", "POST"),
    ("/{bai_ghep_id}/dinh-kem/{dinh_kem_id}", "DELETE"),
}


def _duong() -> set[tuple[str, str]]:
    return {(r.path, m) for r in app.routes for m in getattr(r, "methods", None) or ()
            if m not in {"HEAD", "OPTIONS"}}


def test_hop_dong_bai_ghep_va_duong_cu_da_go():
    duong = _duong()
    assert {(p[len(API):], m) for p, m in duong if p.startswith(API + "/")} == HOP_DONG
    con_sot = sorted({p for p, _ in duong if p.startswith((
        "/api/bai-ghep", "/api/lsx/hang-cho", "/api/lsx/preview", "/api/lsx/tao/"))})
    assert not con_sot, f"đường cũ còn mount: {con_sot}"


def _bai(client, h) -> int:
    db = SessionLocal()
    try:
        don, dong = _don(db, "DH-HD-BG", so_dong=2)
        ids = [_lenh(db, f"LSX-HD-{i}", don, d) for i, d in enumerate(dong)]
    finally:
        db.close()
    r = client.post(f"{API}/ghep", headers=h, json={"lsx_ids": ids})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def test_bai_ghep_theo_quyen_lenh_san_xuat(client):
    ha = _admin(client)
    db = SessionLocal()
    try:
        assert db.query(Module).filter(Module.key.in_(["bai_ghep", "bai_ghep_2"])).count() == 0
        assert db.query(RolePermission).filter(
            RolePermission.module_key.in_(["bai_ghep", "bai_ghep_2"])).count() == 0
    finally:
        db.close()
    bai = _bai(client, ha)

    _mk_user("hd_khong", {"dashboard": dict(can_read=True, scope=SCOPE_ALL)})
    _mk_user("hd_xem", {"san_xuat": dict(can_read=True, scope=SCOPE_ALL)})
    hk, hx = _login(client, "hd_khong"), _login(client, "hd_xem")
    assert client.get(f"{API}/{bai}", headers=hk).status_code == 403
    assert client.get(f"/api/thue-gia-cong/bai-ghep/{bai}", headers=hk).status_code == 403
    assert client.get(f"{API}/{bai}", headers=hx).status_code == 200
    assert client.get(f"/api/thue-gia-cong/bai-ghep/{bai}", headers=hx).status_code == 200
    assert client.put(f"{API}/{bai}", headers=hx, json={"ghi_chu": "x"}).status_code == 403
    assert client.post(f"{API}/ghep", headers=hx, json={"lsx_ids": [1, 2]}).status_code == 403
    assert client.delete(f"{API}/{bai}/lenh/1", headers=hx).status_code == 403
    assert client.get(f"{API}/999999", headers=ha).status_code == 404
    assert client.get("/api/thue-gia-cong/bai-ghep/999999", headers=ha).status_code == 404


def test_thue_gia_cong_cua_bai_chi_cho_nguoi_thay_du_lenh(client):
    from app.models.role import SCOPE_OWN

    bai = _bai(client, _admin(client))
    _mk_user("hd_ngoai", {"san_xuat": dict(can_read=True, scope=SCOPE_OWN)})
    assert client.get(f"/api/thue-gia-cong/bai-ghep/{bai}",
                      headers=_login(client, "hd_ngoai")).status_code == 404


def test_vat_tu_hieu_luc_khong_phoi_ton_kho(client):
    h = _admin(client)
    bai = _bai(client, h)
    dong = {"pham_vi": "bai_ghep", "lsx_id": None, "bai_ghep_id": bai, "buoc_id": 4,
            "gang_step_key": "gang-4", "ma": "GB-001", "ten_viec": "In chung",
            "nhu_cau": 12, "nhu_cau_hien_thi": "12 kg"}
    mon = {"loai_nhom": "vat_tu", "hang_loai": "vat_tu", "hang_id": 7, "hang_ma": "VT-07",
           "hang_ten": "Mực đen", "don_vi_goc": "kg", "tong_can": 12}

    class _VatTuGia:
        def vat_tu_hieu_luc(self, bai_ghep_id: int) -> dict:
            return {"bai_ghep_id": bai_ghep_id, "items": [{**mon, "ton": 999, "dong": [dong]}]}

    app.dependency_overrides[get_material_service] = lambda: _VatTuGia()
    try:
        r = client.get(f"{API}/{bai}/vat-tu-hieu-luc", headers=h)
    finally:
        app.dependency_overrides.pop(get_material_service, None)
    assert r.status_code == 200, r.text
    assert r.json() == {"bai_ghep_id": bai,
                        "items": [{**mon, "kho_rong": 0, "kho_dai": 0, "dong": [dong]}]}
