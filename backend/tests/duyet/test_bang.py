"""Bảng của bộ máy duyệt và quyền "Quy trình duyệt" (migration 0538)."""
import pytest
from sqlalchemy import delete, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.db_migrations import MIGRATIONS
from app.models.duyet import DuyetLuong, DuyetLuongBan, DuyetLuot
from app.models.role import RolePermission
from tests.conftest import phien_da_seed

BANG = ("duyet_luong", "duyet_luong_ban", "duyet_nhat_ky_luong", "duyet_luot", "duyet_viec", "duyet_uy_quyen")


@pytest.fixture
def db():
    yield from phien_da_seed()


def _migration():
    return dict(MIGRATIONS)["0538_quy_trinh_duyet"]


def _quyen(db) -> dict[int, tuple]:
    return {
        r.role_id: (r.can_read, r.can_create, r.can_update, r.can_delete, r.scope)
        for r in db.scalars(select(RolePermission).where(RolePermission.module_key == "quy_trinh_duyet"))
    }


def _vai_sua_ma_tran(db) -> set[int]:
    return set(db.scalars(select(RolePermission.role_id).where(
        RolePermission.module_key == "phong_ban", RolePermission.can_manage_permissions.is_(True))))


def test_du_bang(db):
    co = set(inspect(db.get_bind()).get_table_names())
    assert set(BANG) <= co


def test_cap_quyen_cho_vai_sua_duoc_ma_tran_va_chay_hai_lan(db):
    """Dựng lại cảnh trước nâng cấp: chưa có khoá quyền nào, rồi chạy migration hai lần."""
    db.execute(text("DELETE FROM role_permissions WHERE module_key = 'quy_trinh_duyet'"))
    db.execute(text("DELETE FROM modules WHERE key = 'quy_trinh_duyet'"))
    db.commit()
    vai = _vai_sua_ma_tran(db)
    assert vai, "bộ nền phải có ít nhất một vai sửa được ma trận"
    _migration()(db)
    _migration()(db)
    db.expire_all()
    assert _quyen(db) == {r: (True, False, True, False, "all") for r in vai}
    assert db.execute(text("SELECT label FROM modules WHERE key = 'quy_trinh_duyet'")).scalar() == "Quy trình duyệt"


def test_quan_tri_da_bo_tich_thi_chay_lai_khong_cap_lai(db):
    _migration()(db)
    db.execute(text("UPDATE role_permissions SET can_read = FALSE, can_update = FALSE"
                    " WHERE module_key = 'quy_trinh_duyet'"))
    db.commit()
    db.expire_all()
    truoc = _quyen(db)
    _migration()(db)
    db.expire_all()
    assert _quyen(db) == truoc
    assert all(not q[0] and not q[2] for q in truoc.values())


def test_o_them_xoa_la_o_chet():
    from app.deps import O_CHET_DA_XAC_MINH
    from app.services.role_service import SCOPELESS_MODULES

    assert {("quy_trinh_duyet", "create"), ("quy_trinh_duyet", "delete")} <= O_CHET_DA_XAC_MINH
    assert "quy_trinh_duyet" in SCOPELESS_MODULES


def test_khoa_duy_nhat(db):
    db.execute(delete(DuyetLuongBan))  # migration đã dựng sẵn luồng báo giá, đơn mua
    db.execute(delete(DuyetLuong))
    db.add(DuyetLuong(loai="bao_gia", bat=True, ban_hien_tai=1))
    db.commit()
    db.add(DuyetLuong(loai="bao_gia", bat=True, ban_hien_tai=1))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    luong = db.scalars(select(DuyetLuong)).one()
    db.add(DuyetLuongBan(luong_id=luong.id, so_ban=1, so_do={}))
    db.add(DuyetLuongBan(luong_id=luong.id, so_ban=1, so_do={}))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    for _ in range(2):
        db.add(DuyetLuot(loai="x", ban_ghi_id=1, vong=1, trang_thai="running", nguoi_gui_id=1, anh_chup={}))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
