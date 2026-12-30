"""Bật `san_xuat_tai_xuong` (In Hà Phương): màn Việc của tổ và Kế hoạch từng bộ phận không còn ⇒ dòng quyền
của chúng (`to_sx_<id>`, `ke_hoach_bp_<id>`) cũng không còn, cả trên ma trận lẫn trong cổng quyền.

Luật: một mục thanh bên = một dòng quyền. Việc ở xưởng gác bằng đúng module `san_xuat_xuong`, kể cả các cửa
dùng chung từng hỏi quyền theo tổ (trả khuôn, ảnh sản xuất, ô chọn mặt hàng, thông báo)."""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.config import settings
from app.models.role import SCOPE_ALL
from app.phan_he import module_bi_tat
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.rbac_repo import DepartmentRepository
from app.repositories.rbac_repo import ModuleRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.routers.files import _xem_ban_to
from app.routers.san_xuat import _cong_tra_khuon
from app.seed import seed_modules
from app.services import quyen_to
from app.services.quyen_ke_hoach import bo_phan_duoc, dong_bo_dong_quyen_ke_hoach, khoa_ke_hoach
from app.services.rbac_service import AuthorizationService
from app.services.role_service import RoleService
from app.services.thong_bao_man import dieu_kien_cua
from tests.test_san_xuat_thuc_thi import (  # noqa: F401
    _to_khoan,
    admin,
    customer,
    db,
    lsx_svc,
    orders,
)
from tests.test_san_xuat_xuong import _nguoi, bat_xuong  # noqa: F401


def _cap_to(db, user, to_id):
    """Quyền tổ kiểu cũ còn sót trong DB (cấp trước khi bật Sản xuất tại xưởng)."""
    quyen_to.dong_bo_dong_quyen_to(db)
    dong_bo_dong_quyen_ke_hoach(db)
    repo = RoleRepository(db)
    repo.set_permission(role_id=user.role_id, module_key=quyen_to.khoa_to(to_id), scope=SCOPE_ALL, can_read=True,
                        can_run_order=True, can_confirm_output=True, can_warehouse=True)
    db.commit()


def _tat_xuong(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "")


def test_dong_to_va_ke_hoach_tat_khi_bat_xuong(monkeypatch):
    _tat_xuong(monkeypatch)
    assert not module_bi_tat("to_sx_7") and not module_bi_tat("ke_hoach_bp_7")
    monkeypatch.setattr(settings, "phan_he_bat", "san_xuat_tai_xuong")
    assert module_bi_tat("to_sx_7") and module_bi_tat("ke_hoach_bp_7")
    assert not module_bi_tat("san_xuat_xuong") and not module_bi_tat("ke_hoach_vat_tu")


def test_ma_tran_khong_bay_dong_to(db, admin, monkeypatch):
    _tat_xuong(monkeypatch)
    _to_khoan(db, admin, ma="TO-MT")
    quyen_to.dong_bo_dong_quyen_to(db)
    seed_modules(db)

    def khoa():
        svc = RoleService(RoleRepository(db), ModuleRepository(db), DepartmentRepository(db),
                          AuditLogRepository(db), UserRepository(db))
        return {m["key"] for m in svc.list_modules()}

    cu = {k for k in khoa() if k.startswith(("to_sx_", "ke_hoach_bp_"))}
    monkeypatch.setattr(settings, "phan_he_bat", "san_xuat_tai_xuong")
    moi = khoa()
    assert cu and not cu & moi
    assert "san_xuat_xuong" in moi


def test_quyen_to_con_sot_khong_con_tac_dung(db, admin, bat_xuong):
    to = _to_khoan(db, admin, ma="TO-SOT")
    tho = _nguoi(db, "con_sot")
    _cap_to(db, tho, to.id)
    q = quyen_to.quyen_to_cua(db, tho)
    assert q.co_viec("read")  # từ ô Xem của Sản xuất tại xưởng
    assert not any(q.co_viec(v) for v in ("run_order", "confirm_output", "warehouse"))
    # Chỉ còn Giám đốc (vai đủ ô); người giữ quyền tổ cũ không được tính.
    assert quyen_to.nguoi_co_quyen(db, to.id, "confirm_output") == [admin.id]
    with pytest.raises(HTTPException):
        _cong_tra_khuon(tho, db)


def test_co_o_xuong_thi_qua_cac_cua_dung_chung(db, admin, bat_xuong):
    to = _to_khoan(db, admin, ma="TO-CUA")
    quan_doc = _nguoi(db, "quan_doc_cua", can_request=True)
    ke_toan = _nguoi(db, "ke_toan_cua", can_record_output=True)
    assert _cong_tra_khuon(quan_doc, db) is quan_doc
    assert _xem_ban_to(db, "san-xuat", ke_toan)
    assert quyen_to.nguoi_co_quyen(db, to.id, "confirm_output") == sorted([admin.id, ke_toan.id])
    # Kênh chấm đỏ của tổ dẫn tới màn đã ẩn nên không gửi.
    authz = AuthorizationService(RoleRepository(db))
    assert not [d for d in dieu_kien_cua(db, authz, quan_doc) if d.kenh.startswith("to_sx_")]


def test_sao_viet_nhat_van_theo_to(db, admin, monkeypatch):
    _tat_xuong(monkeypatch)
    to = _to_khoan(db, admin, ma="TO-SVN")
    tho = _nguoi(db, "tho_svn", can_update=True, can_record_output=True)
    assert not quyen_to.quyen_to_cua(db, tho).co_gi()
    _cap_to(db, tho, to.id)
    assert quyen_to.quyen_to_cua(db, tho).co_tron("confirm_output", to.id)
    assert quyen_to.nguoi_co_quyen(db, to.id, "confirm_output") == sorted([admin.id, tho.id])
    authz = AuthorizationService(RoleRepository(db))
    assert [d for d in dieu_kien_cua(db, authz, tho) if d.kenh == quyen_to.khoa_to(to.id)]


def test_ke_hoach_bo_phan_tat_theo(db, admin, bat_xuong):
    to = _to_khoan(db, admin, ma="TO-KH")
    nguoi = _nguoi(db, "kh_sot")
    _cap_to(db, nguoi, to.id)
    from app.models.module import Module

    k = khoa_ke_hoach(to.id)
    if db.query(Module).filter_by(key=k).first() is None:
        db.add(Module(key=k, label="Kế hoạch thử"))
        db.flush()
    RoleRepository(db).set_permission(role_id=nguoi.role_id, module_key=k, scope=SCOPE_ALL,
                                      can_read=True, can_update=True)
    db.commit()
    assert bo_phan_duoc(AuthorizationService(RoleRepository(db)), nguoi, "update") == set()
