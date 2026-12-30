"""Xuất Excel báo cáo kho với người KHÔNG có ô Xem giá thành (26/12/2026).

Máy chủ che số tiền thành None trước khi dựng tệp; bản Nhập-Xuất-Tồn từng cộng dồn các ô đó và trả 500.
Người không có ô phải tải được tệp, tệp không còn cột Giá trị, đúng như bảng trên màn của họ.
"""
from __future__ import annotations

from datetime import date
from io import BytesIO

from openpyxl import load_workbook

from app.db import SessionLocal
from app.models.role import SCOPE_ALL
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.security import hash_password
from tests.test_kho_de_nghi import PW, _admin, _login, _nhap, _setup

GIA = 7391


def _nguoi_khong_xem_gia(username="t_xem_bc") -> None:
    db = SessionLocal()
    try:
        depts, roles, users = DepartmentRepository(db), RoleRepository(db), UserRepository(db)
        dept = depts.get_by_name("Kho") or depts.create(name="Kho")
        role = roles.create(name=f"Vai {username}", department_id=dept.id)
        roles.set_permission(role_id=role.id, module_key="bao_cao_kho", can_read=True,
                             can_view_cost=False, scope=SCOPE_ALL)
        user = users.create(username=username, password_hash=hash_password(PW), name=username)
        user.role_id, user.department_id = role.id, dept.id
        db.commit()
    finally:
        db.close()


def _o(noi_dung: bytes) -> list:
    wb = load_workbook(BytesIO(noi_dung), data_only=True)
    return [c for ws in wb for hang in ws.iter_rows(values_only=True) for c in hang if c is not None]


def _tai(client, headers, duong: str) -> list:
    r = client.get(duong, headers=headers)
    assert r.status_code == 200, f"{duong}: {r.status_code} {r.text[:300]}"
    return _o(r.content)


def _dung_kho(client) -> str:
    kho_id, mat_id = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat_id, qty=100, gia=GIA)
    _nguoi_khong_xem_gia()
    hom_nay = date.today()
    return f"tu={hom_nay.replace(day=1).isoformat()}&den={hom_nay.isoformat()}"


def test_nxt_nguoi_khong_xem_gia_tai_duoc_va_khong_co_cot_gia_tri(client):
    ky = _dung_kho(client)
    o = _tai(client, _login(client, "t_xem_bc"), f"/api/kho/bao-cao/nxt/export.xlsx?{ky}")
    chu = [c for c in o if isinstance(c, str)]
    assert not [c for c in chu if "Giá trị" in c], chu
    assert chu.count("Số lượng") == 4
    assert 100 in o
    assert GIA not in o and GIA * 100 not in o


def test_nxt_nguoi_xem_gia_van_du_cot_gia_tri(client):
    ky = _dung_kho(client)
    o = _tai(client, _admin(client), f"/api/kho/bao-cao/nxt/export.xlsx?{ky}")
    assert o.count("Giá trị") == 4
    assert GIA * 100 in o


def test_cac_tep_kho_con_lai_tai_duoc_va_khong_lo_gia(client):
    _dung_kho(client)
    nguoi = _login(client, "t_xem_bc")
    for duong in ("/api/kho/bao-cao/export.xlsx?loai=NHAP", "/api/kho/bao-cao/export.xlsx?loai=XUAT",
                  "/api/kho/bao-cao/chuyen-kho/export.xlsx"):
        o = _tai(client, nguoi, duong)
        assert GIA not in o and GIA * 100 not in o, duong
    assert GIA * 100 in _tai(client, _admin(client), "/api/kho/bao-cao/export.xlsx?loai=NHAP")


#: Đường xuất Excel còn lại ở kho và ở các màn có che tiền (Phiếu giao hàng có test riêng, SVN tắt phân hệ).
_TEP_KHAC = (
    "/api/kho/bao-cao/nxt/export.xlsx?tu=2026-12-01&den=2026-12-31",
    "/api/vat-lieu-kho/giay/mau-excel",
    "/api/vat-lieu-kho/vat-tu-in-an/mau-excel",
    "/api/cong-doan/mau-excel",
    "/api/khuon-be/mau-excel",
    "/api/may-thiet-bi/mau-excel",
    "/api/kho/mau-excel",
    "/api/ke-hoach-vat-tu/luoi/xuat.xlsx",
    "/api/customers/xuat-excel",
    "/api/employees/export.xlsx",
    "/api/suppliers/items/template.xlsx",
)


def _nguoi_chi_xem_moi_man(username="t_xem_het") -> None:
    """Có Xem ở mọi dòng quyền của quản trị, không ô xem tiền nào (chỉ thêm ô Xuất Excel hồ sơ)."""
    db = SessionLocal()
    try:
        depts, roles, users = DepartmentRepository(db), RoleRepository(db), UserRepository(db)
        dept = depts.get_by_name("Kho") or depts.create(name="Kho")
        role = roles.create(name=f"Vai {username}", department_id=dept.id)
        admin = users.get_by_username("admin")
        for key in {p.module_key for p in roles.permissions_for(admin.role_id)}:
            roles.set_permission(role_id=role.id, module_key=key, can_read=True, scope=SCOPE_ALL,
                                 can_export=key == "nhan_su")
        user = users.create(username=username, password_hash=hash_password(PW), name=username)
        user.role_id, user.department_id = role.id, dept.id
        db.commit()
    finally:
        db.close()


def test_moi_tep_excel_khac_khong_vo_voi_nguoi_khong_o_xem_tien(client):
    _dung_kho(client)
    _nguoi_chi_xem_moi_man()
    headers = _login(client, "t_xem_het")
    loi = {}
    for duong in _TEP_KHAC:
        r = client.get(duong, headers=headers)
        if r.status_code != 200:
            loi[duong] = (r.status_code, r.text[:200])
    assert not loi, loi
