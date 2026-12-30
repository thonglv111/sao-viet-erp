"""Quyền ở đường GHI xuất hàng đơn thương mại và lập / sửa phiếu giao, bằng lời gọi thật (26/12/2026).

Ba câu hỏi cho mỗi đường: thiếu ô thì chặn, ngoài phạm vi thì chặn, phản hồi có mang tiền không."""
from __future__ import annotations

from app.db import SessionLocal
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.security import create_access_token, hash_password

from tests.phieu_giao_hang.test_g2_lap_xac_nhan import GOC, _don, _khach, _lap, _than, h  # noqa: F401
from tests.test_don_thuong_mai import _admin, _hang
from tests.test_luot_xuat_thuong_mai import _don_chot, _kho, _nhap, bat_tm  # noqa: F401


def _nguoi(ten: str, quyen: dict[str, dict]) -> dict[str, str]:
    """Tài khoản có vai riêng. Không khai `scope` là Tất cả."""
    with SessionLocal() as db:
        users, roles = UserRepository(db), RoleRepository(db)
        phong = DepartmentRepository(db).get_by_name("Kinh doanh")
        vai = roles.create(name=f"vai-{ten}", department_id=phong.id)
        for man, o in quyen.items():
            roles.set_permission(role_id=vai.id, module_key=man, **{"scope": "all", **o})
        u = users.create(username=ten, name=ten, password_hash=hash_password("x"))
        users.set_assignment(u, department_id=phong.id, role_id=vai.id, is_active=True)
        return {"Authorization": f"Bearer {create_access_token(str(u.id))}"}


def test_lap_sua_phieu_giao_thieu_o_hoac_ngoai_pham_vi_thi_chan(client, h):
    kh = _khach()
    o, (l,) = _don(kh)
    p = _lap(client, h, kh, (o, l, 10))
    sua = {**_than(kh, (o, l, 5)), "ban": p["ban_sua"]}

    chi_xem = _nguoi("xh_xem", {"phieu_giao_hang": dict(can_read=True)})
    assert client.post(GOC, headers=chi_xem, json=_than(kh, (o, l, 1))).status_code == 403
    assert client.put(f"{GOC}/{p['id']}", headers=chi_xem, json=sua).status_code == 403
    assert client.post(f"{GOC}/{p['id']}/xac-nhan", headers=chi_xem, json={"ban": 1}).status_code == 403

    cua_minh = _nguoi("xh_minh", {"phieu_giao_hang": dict(
        can_read=True, can_create=True, can_update=True, scope="own")})
    for r in (client.post(GOC, headers=cua_minh, json=_than(kh, (o, l, 1))),
              client.put(f"{GOC}/{p['id']}", headers=cua_minh, json=sua),
              client.post(f"{GOC}/{p['id']}/xac-nhan", headers=cua_minh, json={"ban": p["ban_sua"]})):
        assert r.status_code in (400, 403, 404), f"{r.status_code} {r.text}"
    assert client.get(f"{GOC}/{p['id']}", headers=h).json()["ban_sua"] == p["ban_sua"]


def test_xuat_hang_thuong_mai_thieu_o_hoac_ngoai_pham_vi_thi_chan_va_khong_lo_gia_von(client, bat_tm):
    ad = _admin(client)
    hid, dv = _hang(client, ad, "TM-QX", gia=5000)
    kho = _kho(client, ad)
    _nhap(client, ad, kho, hid, dv, 10, 3000)
    d = _don_chot(client, ad, hid, dv, qty=5)
    duong = f"/api/thuong-mai/don/{d['id']}/xuat"
    than = {"kho_id": kho, "lines": [{"order_line_id": d["lines"][0]["id"], "qty": 2}]}

    chi_xem = _nguoi("tm_xem", {"don_ban_thuong_mai": dict(can_read=True)})
    assert client.post(duong, headers=chi_xem, json=than).status_code == 403

    cua_minh = _nguoi("tm_minh", {"don_ban_thuong_mai": dict(
        can_read=True, can_create=True, can_update=True, scope="own")})
    assert client.post(duong, headers=cua_minh, json=than).status_code == 404
    assert client.get(duong, headers=cua_minh).status_code == 404

    ban = _nguoi("tm_ban", {"don_ban_thuong_mai": dict(can_read=True, can_update=True)})
    # Ghi sổ luôn cần ô của kho, không đi theo ô đơn bán.
    assert client.post(duong, headers=ban, json={**than, "ghi_so": True}).status_code == 403
    r = client.post(duong, headers=ban, json=than)
    assert r.status_code == 201, r.text
    assert all(dg.get("gia_von") in (None, 0) for lu in r.json()["luot"] for dg in lu["dong"]), r.text
