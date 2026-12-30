"""Giao lệnh cho người phụ trách, đi trọn luồng (spec 2026-12-23 mục 5, thay bản giao ĐƠN 08/11/2026).

Người có ô "Giao lệnh" (`san_xuat:reassign`) chia lệnh ở tab Hàng chờ tiếp nhận cho MỘT người cùng phòng
(kể cả phòng con, kể cả bản thân) có Thao tác ở Lệnh sản xuất. Lệnh có sẵn từ lúc đơn xuống sản xuất
nên không còn bước Tạo lệnh; người phụ trách nằm ở LỆNH, hai lệnh cùng đơn có thể hai người. Tab Lệnh
sản xuất theo phạm vi người phụ trách (Của tôi = mình, Cả phòng = người trong phòng, Tất cả = mọi
người). Chặn ở máy chủ.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from app.db import SessionLocal
from app.models.audit import AuditLog
from app.models.lsx import TT_NHAP, Lsx
from app.models.module_notification import ModuleNotification
from app.models.order import STATUS_ORDERED, Order, OrderLine
from app.models.role import SCOPE_ALL, SCOPE_DEPARTMENT, SCOPE_OWN
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.security import hash_password
from tests.test_duong_nong import PW, _login

SX_LAM = dict(can_read=True, can_create=True, can_update=True, scope=SCOPE_OWN)
SX_GIAO = dict(can_read=True, can_create=True, can_update=True, can_reassign=True, scope=SCOPE_ALL)


def _nguoi(db, username: str, dept_id: int, perms: dict) -> int:
    role = RoleRepository(db).create(name=f"Vai {username}", department_id=dept_id)
    RoleRepository(db).set_permission(role_id=role.id, module_key="san_xuat", **perms)
    users = UserRepository(db)
    u = users.create(username=username, name=f"Tên {username}", password_hash=hash_password(PW))
    users.set_assignment(u, department_id=dept_id, role_id=role.id, is_active=True)
    return u.id


def _don_co_lenh(db, so: str, so_dong: int = 1) -> list[int]:
    """Đơn đã xuống sản xuất, mỗi dòng một lệnh Chưa giao. Trả id các lệnh theo thứ tự dòng."""
    don = Order(order_no=so, status=STATUS_ORDERED,
                san_xuat_released_at=datetime(2026, 11, 8, 3, tzinfo=timezone.utc))
    don.lines.extend(OrderLine(description=f"Hộp {i}", qty=10) for i in range(so_dong))
    db.add(don)
    db.flush()
    lenh = [Lsx(ma=f"L-{so}-{i}", ten=ln.description, order_id=don.id, order_line_id=ln.id,
                so_luong_dat=10, don_vi_tinh="cái", trang_thai=TT_NHAP)
            for i, ln in enumerate(sorted(don.lines, key=lambda x: x.id), 1)]
    db.add_all(lenh)
    db.commit()
    return [x.id for x in lenh]


def _cay():
    db = SessionLocal()
    try:
        d = DepartmentRepository(db)
        phong = d.create(name="Phòng Kế hoạch thử giao")
        to = d.create(name="Tổ lệnh thử giao", parent_id=phong.id)
        khac = d.create(name="Phòng khác thử giao")
        ids = {
            "giao": _nguoi(db, "giao_don_kh", phong.id, SX_GIAO),
            "lam": _nguoi(db, "lam_lenh_kh", to.id, SX_LAM),
            "lam2": _nguoi(db, "lam_lenh_kh2", phong.id, SX_LAM),
            "ngoai": _nguoi(db, "lam_lenh_ngoai", khac.id, SX_LAM),
            "chi_xem": _nguoi(db, "chi_xem_kh", phong.id, dict(can_read=True, scope=SCOPE_ALL)),
            "ca_phong": _nguoi(db, "ca_phong_kh", phong.id, {**SX_LAM, "scope": SCOPE_DEPARTMENT}),
        }
        (l1,), (l2,), l3 = (_don_co_lenh(db, "DH-GIAO-1"), _don_co_lenh(db, "DH-GIAO-2"),
                            _don_co_lenh(db, "DH-GIAO-3", 2))
        ids.update(l1=l1, l2=l2, l3a=l3[0], l3b=l3[1])
        return ids
    finally:
        db.close()


def _ds(client, h, tab: str, **params) -> dict[str, dict]:
    r = client.get("/api/lsx/danh-sach", headers=h, params={"tab": tab, **params})
    assert r.status_code == 200, r.text
    return {i["ma"]: i for i in r.json()["dong"]}


def _giao(client, h, lsx_ids: list[int], nguoi: int):
    return client.post("/api/lsx/giao", headers=h, json={"lsx_ids": lsx_ids, "nguoi_nhan_id": nguoi})


L1, L2 = "L-DH-GIAO-1-1", "L-DH-GIAO-2-1"


def test_giao_lenh_va_cua_chan_may_chu(client):
    ids = _cay()
    hg, hl = _login(client, "giao_don_kh"), _login(client, "lam_lenh_kh")

    # Không có ô Giao lệnh: không mở được Hàng chờ tiếp nhận, không giao, không xem ai nhận được.
    # Lệnh chưa giao không có ở tab Lệnh sản xuất của họ, mở và sửa thẳng cũng không được.
    assert client.get("/api/lsx/danh-sach", headers=hl, params={"tab": "cho"}).status_code == 403
    assert client.get("/api/lsx/nguoi-nhan", headers=hl).status_code == 403
    assert _giao(client, hl, [ids["l1"]], ids["lam"]).status_code == 403
    assert not {L1, L2} & set(_ds(client, hl, "lenh"))
    assert client.get(f"/api/lsx/{ids['l1']}", headers=hl).status_code == 404
    assert client.put(f"/api/lsx/{ids['l1']}", headers=hl, json={"ghi_chu": "x"}).status_code == 404
    # Người giao mở xem được lệnh chưa giao để biết giao cho ai.
    assert client.get(f"/api/lsx/{ids['l1']}", headers=hg).status_code == 200

    # Danh sách người chọn được: cùng phòng (kể cả phòng con) + bản thân, có Thao tác.
    r = client.get("/api/lsx/nguoi-nhan", headers=hg)
    assert r.status_code == 200, r.text
    chon = {x["id"] for x in r.json()}
    assert {ids["giao"], ids["lam"], ids["lam2"]} <= chon
    assert ids["ngoai"] not in chon and ids["chi_xem"] not in chon

    # Giao cho người phòng khác ⇒ 400; giao đúng ⇒ hai lệnh sang người phụ trách.
    assert _giao(client, hg, [ids["l1"], ids["l2"]], ids["ngoai"]).status_code == 400
    r = _giao(client, hg, [ids["l1"], ids["l2"]], ids["lam"])
    assert r.status_code == 200, r.text
    assert sorted(r.json()["da_giao"]) == [L1, L2]
    assert r.json()["nguoi_nhan_ten"] == "Tên lam_lenh_kh"

    # Hàng chờ tiếp nhận: chip Chưa giao / Đã giao, ô lọc người phụ trách kèm số dòng.
    chua = _ds(client, hg, "cho", trang_thai="chua_giao")
    assert not {L1, L2} & set(chua) and {"L-DH-GIAO-3-1", "L-DH-GIAO-3-2"} <= set(chua)
    da = _ds(client, hg, "cho", trang_thai="da_giao")
    assert set(da) == {L1, L2} and da[L1]["nguoi_phu_trach_ten"] == "Tên lam_lenh_kh"
    assert set(_ds(client, hg, "cho", nguoi_phu_trach_id=ids["lam"])) == {L1, L2}
    r = client.get("/api/lsx/danh-sach/phu-trach-loc", headers=hg, params={"tab": "cho"})
    assert {"id": ids["lam"], "ten": "Tên lam_lenh_kh", "so": 2} in r.json()

    # Tab Lệnh sản xuất, phạm vi Của tôi: đúng hai lệnh của mình, chấm từng dòng và chấm tab.
    cua_lam = _ds(client, hl, "lenh")
    assert set(cua_lam) == {L1, L2} and cua_lam[L1]["chua_mo"] is True
    assert client.get("/api/lsx/cham", headers=hl).json() == {"cho": False, "lenh": True}
    assert client.post(f"/api/lsx/{ids['l1']}/da-mo", headers=hl).status_code == 204
    cua_lam = _ds(client, hl, "lenh")
    assert cua_lam[L1]["chua_mo"] is False and cua_lam[L2]["chua_mo"] is True
    assert client.get("/api/lsx/cham", headers=hl).json()["lenh"] is True   # còn lệnh 2
    # Người cùng phòng phạm vi Của tôi: không thấy, không mở được lệnh người khác phụ trách.
    h2 = _login(client, "lam_lenh_kh2")
    assert not {L1, L2} & set(_ds(client, h2, "lenh"))
    assert client.get(f"/api/lsx/{ids['l1']}", headers=h2).status_code == 404
    # Phạm vi Cả phòng: thấy lệnh của người trong phòng (kể cả phòng con).
    assert {L1, L2} <= set(_ds(client, _login(client, "ca_phong_kh"), "lenh"))

    # Người phụ trách sửa lệnh mình; người giao (Tất cả) sửa hộ ⇒ phụ trách vẫn là người được giao.
    assert client.put(f"/api/lsx/{ids['l1']}", headers=hl, json={"ghi_chu": "tự sửa"}).status_code == 200
    assert client.put(f"/api/lsx/{ids['l2']}", headers=hg, json={"ghi_chu": "sửa hộ"}).status_code == 200
    db = SessionLocal()
    try:
        assert {db.get(Lsx, ids[k]).nguoi_phu_trach_id for k in ("l1", "l2")} == {ids["lam"]}
        ma = {a.action for a in db.execute(select(AuditLog).where(
            AuditLog.target.in_([f"lsx:{ids['l1']}", f"lsx:{ids['l2']}"]))).scalars()}
        assert "giao_lsx" in ma
        bao = {(n.event_type, n.recipient_user_id) for n in db.execute(
            select(ModuleNotification).where(ModuleNotification.channel == "san_xuat")).scalars()}
        assert ("giao_lsx", ids["lam"]) in bao
    finally:
        db.close()


def test_giao_lai_chi_doi_dung_lenh_duoc_chon(client):
    ids = _cay()
    hg, hl = _login(client, "giao_don_kh"), _login(client, "lam_lenh_kh")
    a, b = ids["l3a"], ids["l3b"]
    ma_a, ma_b = "L-DH-GIAO-3-1", "L-DH-GIAO-3-2"
    assert _giao(client, hg, [a, b], ids["lam"]).status_code == 200
    # Giao lại MỘT lệnh cho chính người giao: lệnh kia của cùng đơn giữ người cũ.
    r = _giao(client, hg, [b], ids["giao"])
    assert r.status_code == 200 and r.json()["giao_lai"] == [ma_b], r.text
    # Giao lại đúng người đang giữ ⇒ bỏ qua.
    assert _giao(client, hg, [b], ids["giao"]).json()["bo_qua"] == 1
    # Người cũ không còn thấy, không sửa tiếp được lệnh đã chuyển; lệnh còn lại vẫn của mình.
    assert set(_ds(client, hl, "lenh")) == {ma_a}
    assert client.put(f"/api/lsx/{b}", headers=hl, json={"ghi_chu": "x"}).status_code == 404
    assert client.put(f"/api/lsx/{b}", headers=hg, json={"ghi_chu": "x"}).status_code == 200
    db = SessionLocal()
    try:
        assert {i: db.get(Lsx, i).nguoi_phu_trach_id for i in (a, b)} == {a: ids["lam"], b: ids["giao"]}
        assert db.execute(select(AuditLog.id).where(
            AuditLog.action == "giao_lai_lsx", AuditLog.target == f"lsx:{b}")).first() is not None
    finally:
        db.close()
    assert set(_ds(client, hg, "lenh", nguoi_phu_trach_id=ids["giao"])) == {ma_b}


def test_don_moi_chi_bao_nguoi_giao():
    """Chấm đơn mới vào hàng chờ đòi ô Giao lệnh (`required_action = reassign`)."""
    from app.services.thong_bao_man import KENH

    assert "reassign" in KENH["san_xuat"]
