"""Trưởng đơn vị không có ô duyệt: được giao việc thì duyệt được, và không thấy nút của chủ đơn."""
from __future__ import annotations

from app.db import SessionLocal
from app.services.duyet import luong_ban_dau, may
from tests.duyet.test_luong_ban_dau_nhan_su import _bo_luong_va_quyen_duyet, _don_cho, _to_chuc
from tests.test_quotation_approval import _h

import pytest


@pytest.fixture
def luong_don_nhan_su() -> bool:
    return False


def _dang_nhap(client, ten: str) -> dict:
    r = client.post("/api/auth/login", json={"username": f"e2_{ten}", "password": "matkhau123"})
    assert r.status_code == 200, r.text
    return _h(r.json()["access_token"])


@pytest.mark.parametrize("loai,duong,doc", [
    ("nghi_phep", "leaves", False), ("tang_ca", "overtime", False), ("di_muon", "late-early", False),
    ("huy_nghi_phep", "leaves", True), ("huy_tang_ca", "overtime", True)])
def test_truong_khong_o_duyet_mo_don_duoc(client, loai, duong, doc):
    """Người giữ việc (kể cả việc duyệt yêu cầu hủy) mở được đơn, máy chủ báo đó không phải đơn của họ."""
    _bo_luong_va_quyen_duyet()
    nguoi = _to_chuc(co_vai=False)
    ma = _don_cho(loai, nguoi["tho_in"])
    with SessionLocal() as db:
        luong_ban_dau.dung_luong_don_nhan_su(db)
        may.mo_luot_ton_dong(db)
        db.commit()
    if doc:
        from app.models.yeu_cau_huy import YeuCauHuy
        with SessionLocal() as db:
            ma = db.get(YeuCauHuy, ma).request_id
    truong = client.get(f"/api/{duong}/{ma}", headers=_dang_nhap(client, "totruong"))
    assert truong.status_code == 200, truong.text
    assert truong.json()["cua_toi"] is False
    chu = client.get(f"/api/{duong}/{ma}", headers=_dang_nhap(client, "tho_in"))
    assert chu.status_code != 200 or chu.json()["cua_toi"] is True
    assert client.get(f"/api/{duong}/{ma}", headers=_dang_nhap(client, "tho_be")).status_code in (403, 404)


@pytest.mark.parametrize("hanh_dong,ket_qua", [("approve", "approved"), ("reject", "rejected")])
def test_truong_khong_o_duyet_quyet_duoc_nguoi_ngoai_403(client, hanh_dong, ket_qua):
    """Máy chủ gác theo người đang giữ việc, không theo ô duyệt của vai."""
    _bo_luong_va_quyen_duyet()
    nguoi = _to_chuc(co_vai=False)
    ma = _don_cho("nghi_phep", nguoi["tho_in"])
    with SessionLocal() as db:
        luong_ban_dau.dung_luong_don_nhan_su(db)
        may.mo_luot_ton_dong(db)
        db.commit()
    truong, ngoai = _dang_nhap(client, "totruong"), _dang_nhap(client, "tho_be")
    viec = client.get(f"/api/duyet/documents/nghi_phep/{ma}/summary", headers=truong).json()["taskId"]
    assert viec
    than = {"reason": "Thiếu người", "comment": "Thiếu người"}
    assert client.post(f"/api/duyet/tasks/{viec}/{hanh_dong}", json=than, headers=ngoai).status_code in (403, 404)
    assert client.post(f"/api/leaves/{ma}/approve", json={}, headers=ngoai).status_code == 403
    r = client.post(f"/api/duyet/tasks/{viec}/{hanh_dong}", json=than, headers=truong)
    assert r.status_code == 200, r.text
    assert client.get(f"/api/leaves/{ma}", headers=_dang_nhap(client, "tho_in")).json()["status"] == ket_qua


def test_khong_co_truong_thi_cau_bao_chi_cho_sua(client):
    """DB trắng: không có trưởng, không vai nào có ô duyệt. Câu báo nói thiếu gì và sửa ở đâu."""
    _bo_luong_va_quyen_duyet()
    _to_chuc(co_vai=False)
    with SessionLocal() as db:
        luong_ban_dau.dung_luong_don_nhan_su(db)
        from app.models.department import Department
        for p in db.query(Department):
            p.head_user_id = None
        from app.models.leave import LeaveType
        phep = LeaveType(name="Phép câu báo")
        db.add(phep)
        db.commit()
        loai = phep.id
    from app.models.role import RolePermission
    with SessionLocal() as db:
        for p in db.query(RolePermission).filter(RolePermission.module_key == "self_service"):
            p.can_create = True
        for p in db.query(RolePermission).filter(RolePermission.module_key == "nghi_phep"):
            p.can_create = True
        db.commit()
    with SessionLocal() as db:
        from app.models.user import User
        from app.repositories.rbac_repo import RoleRepository
        u = db.query(User).filter(User.username == "e2_tho_in").one()
        RoleRepository(db).set_permission(role_id=u.role_id, module_key="nghi_phep", can_read=True,
                                          can_create=True, scope="own")
        db.commit()
    r = client.post("/api/leaves", json={"leave_type_id": loai, "start_date": "2027-03-10", "end_date": "2027-03-10",
                                         "reason": "bận"}, headers=_dang_nhap(client, "tho_in"))
    assert r.status_code >= 400, r.text
    assert "Quy trình duyệt, loại “Nghỉ phép”, hoặc khai trưởng đơn vị ở màn Phòng ban" in r.text
