"""Vai mẫu theo quyết định điều phối 26/12/2026: giao hàng, kế toán, tổ trưởng và thợ theo tổ, thủ kho."""
from __future__ import annotations

from sqlalchemy import select

from app.db import SessionLocal
from app.models.role import Role, RolePermission
from app.repositories.rbac_repo import DepartmentRepository
from app.seed import seed_du_lieu


def _vai(db) -> dict[tuple[str, str], dict[str, RolePermission]]:
    phong = {d.id: d.name for d in DepartmentRepository(db).list_all()}
    ra: dict[tuple[str, str], dict[str, RolePermission]] = {}
    q = select(Role.name, Role.department_id, RolePermission).join(RolePermission, RolePermission.role_id == Role.id)
    for ten, phong_id, p in db.execute(q):
        ra.setdefault((phong[phong_id], ten), {})[p.module_key] = p
    return ra


def _xem(q: dict, man: str) -> tuple:
    p = q.get(man)
    return (False, None) if p is None or not p.can_read else (True, p.scope)


def test_vai_mau_theo_quyet_dinh(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang,tai_san,kcs")
    with SessionLocal() as db:
        seed_du_lieu(db, demo=True)
        vai = _vai(db)
        depts = DepartmentRepository(db)
        to = {d.id: d.name for d in depts.to_san_xuat()}

        for ten in ("Quản lý giao hàng", "Nhân viên giao hàng"):
            p = vai[("Giao hàng", ten)]["phieu_giao_hang"]
            assert (p.can_read, p.can_view_cost, p.can_create, p.can_update, p.scope) == (
                True, False, False, False, "all"), ten
        # Không bước giao hàng nào cần doanh số khách hay báo cáo kinh doanh.
        for man in ("khach_hang", "bao_cao_kinh_doanh"):
            assert not _xem(vai[("Giao hàng", "Quản lý giao hàng")], man)[0], man
        gd = vai[("Kinh doanh", "Giám đốc Kinh doanh")]["phieu_giao_hang"]
        assert (gd.can_read, gd.can_view_cost, gd.can_update, gd.scope) == (True, False, False, "all")

        ban_hang = vai[("Kế toán", "Kế toán bán hàng")]
        for man in ("cong_no_phai_thu", "khach_hang"):
            assert _xem(ban_hang, man) == (True, "all"), man
            assert not ban_hang[man].can_update, man
        tong_hop = vai[("Kế toán", "Kế toán tổng hợp")]
        for man in ("bao_cao_cong_no", "bao_cao_thu_chi"):
            assert _xem(tong_hop, man) == (True, "all"), man

        assert to, "bộ mẫu phải có tổ"
        for tid, ten_to in to.items():
            for ten, chi_tiet in (("Tổ trưởng SX", (True, True, True)), ("Thợ SX", (True, False, False))):
                dong = {k: p for k, p in vai[(ten_to, ten)].items() if k.startswith("to_sx_") and p.can_read}
                assert list(dong) == [f"to_sx_{tid}"], (ten_to, ten)
                p = dong[f"to_sx_{tid}"]
                assert (p.can_run_order, p.can_confirm_output, p.can_warehouse) == chi_tiet, (ten_to, ten)
        # Vai ở phòng cha giữ như cũ: thấy mọi tổ.
        assert sum(k.startswith("to_sx_") and p.can_read
                   for k, p in vai[("Sản xuất", "Tổ trưởng SX")].items()) == len(to)

        for ten in ("Thủ kho", "Quản lý kho"):
            q = vai[("Kho", ten)]
            assert not [k for k, p in q.items() if k.startswith("to_sx_") and p.can_read], ten
            assert not _xem(q, "xep_lich")[0], ten


def test_ke_toan_xem_don_thuong_mai(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")
    with SessionLocal() as db:
        seed_du_lieu(db, demo=False)
        vai = _vai(db)
        for ten in ("Kế toán bán hàng", "Kế toán tổng hợp"):
            q = vai[("Kế toán", ten)]
            assert _xem(q, "don_ban_thuong_mai") == (True, "all"), ten
            assert not q["don_ban_thuong_mai"].can_update, ten


def test_to_truong_cua_bo_phan_giao_viec_o_ke_hoach_bo_phan_minh(client):
    """Mỗi bộ phận tự chọn máy và nhóm thợ (07/11): vai mẫu phải có người bấm được Giao việc, không
    thì ngoài Giám đốc chẳng ai đi tiếp được sau khi phát lệnh."""
    from app.services.quyen_to import doc_cay
    from app.services.san_xuat.bo_phan import danh_sach_bo_phan

    with SessionLocal() as db:
        seed_du_lieu(db, demo=True)
        vai = _vai(db)
        cay = doc_cay(db)
        bo_phan = danh_sach_bo_phan(cay)
        assert bo_phan
        for bp in bo_phan:
            ten = cay.ten[bp]
            dong = {k: p for k, p in vai[(ten, "Tổ trưởng SX")].items()
                    if k.startswith("ke_hoach_bp_") and p.can_read}
            assert list(dong) == [f"ke_hoach_bp_{bp}"], ten
            assert dong[f"ke_hoach_bp_{bp}"].can_update, ten
            assert not [k for k, p in vai[(ten, "Thợ SX")].items()
                        if k.startswith("ke_hoach_bp_") and (p.can_read or p.can_update)], ten
