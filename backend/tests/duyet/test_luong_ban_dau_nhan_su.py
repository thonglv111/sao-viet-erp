"""Gói E2: luồng ban đầu của năm loại đơn nhân sự đúng bằng cách đang duyệt, đơn đang chờ được mở lượt."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import delete, select

from app import db_migrations
from app.db import SessionLocal
from app.models.duyet import DuyetLuong, DuyetLuongBan, DuyetLuot, DuyetViec
from app.models.employee import Employee
from app.models.late_early import LateEarlyRequest
from app.models.leave import LeaveRequest, LeaveType
from app.models.overtime import OvertimeRequest
from app.models.role import RolePermission
from app.models.user import User
from app.models.yeu_cau_huy import LOAI_NGHI_PHEP, LOAI_TANG_CA, YeuCauHuy
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.security import hash_password
from app.services.duyet import luong_ban_dau, may
from app.services.rbac_service import AuthorizationService
from tests.test_quotation_approval import _h

#: loại → (màn, ô duyệt theo tên hành động của rbac, đường của nút duyệt cũ)
LOAI = {
    "nghi_phep": ("nghi_phep", "approve", "/api/leaves/{}/approve"),
    "huy_nghi_phep": ("nghi_phep", "approve", "/api/leaves/xin-huy/{}/quyet"),
    "tang_ca": ("tang_ca", "approve", "/api/overtime/{}/approve"),
    "huy_tang_ca": ("tang_ca", "approve", "/api/overtime/xin-huy/{}/quyet"),
    "di_muon": ("cham_cong", "approve_late_early", "/api/late-early/{}/approve"),
}
NGAY = date(2027, 3, 1)


@pytest.fixture
def luong_don_nhan_su() -> bool:
    return False


def _bo_luong_va_quyen_duyet() -> None:
    """Như DB trước khi nâng cấp: chưa có luồng nhân sự; chỉ vai do ca test tạo mới có ô duyệt."""
    with SessionLocal() as db:
        ma = select(DuyetLuong.id).where(DuyetLuong.loai.in_(LOAI))
        db.execute(delete(DuyetLuongBan).where(DuyetLuongBan.luong_id.in_(ma)))
        db.execute(delete(DuyetLuong).where(DuyetLuong.loai.in_(LOAI)))
        for p in db.scalars(select(RolePermission).where(
                RolePermission.module_key.in_(("nghi_phep", "tang_ca", "cham_cong")))):
            p.can_approve = p.can_approve_late_early = False
        db.commit()


def _to_chuc(*, co_vai: bool = True) -> dict[str, int]:
    """Giám đốc > Sản xuất > Tổ In, Tổ Bế. Trả `{tên: mã tài khoản}`; mỗi người một hồ sơ."""
    with SessionLocal() as db:
        phong_kho, vai_kho, nguoi_kho = DepartmentRepository(db), RoleRepository(db), UserRepository(db)
        goc = phong_kho.create(name="Ban giám đốc E2")
        sx = phong_kho.create(name="Sản xuất E2")
        sx.parent_id = goc.id
        to_in, to_be = phong_kho.create(name="Tổ In E2"), phong_kho.create(name="Tổ Bế E2")
        to_in.parent_id = to_be.parent_id = sx.id
        db.commit()
        vai = {}
        for ten, pham_vi in (("gd", "all"), ("nhansu", "all"), ("tp", "department"), ("tt", "department"),
                             ("nv", None)):
            v = vai_kho.create(name=f"E2 {ten}", department_id=goc.id)
            vai[ten] = v.id
            if pham_vi and co_vai:
                for man, o in (("nghi_phep", "can_approve"), ("tang_ca", "can_approve"),
                               ("cham_cong", "can_approve_late_early")):
                    vai_kho.set_permission(role_id=v.id, module_key=man, can_read=True, scope=pham_vi, **{o: True})
        nguoi = {}
        for i, (ten, ten_vai, phong) in enumerate((
                ("giamdoc", "gd", goc), ("nhansu", "nhansu", goc), ("truongphong", "tp", sx),
                ("totruong", "tt", to_in), ("totruong_be", "tt", to_be), ("tho_in", "nv", to_in),
                ("tho_be", "nv", to_be), ("chua_phong", "nv", None))):
            u = nguoi_kho.create(username=f"e2_{ten}", name=ten, password_hash=hash_password("matkhau123"))
            nguoi_kho.set_assignment(u, department_id=phong.id if phong else None, role_id=vai[ten_vai],
                                     is_active=True)
            db.add(Employee(code=f"E2{i:03d}", full_name=ten, user_id=u.id,
                            department_id=phong.id if phong else None))
            nguoi[ten] = u.id
        goc.head_user_id, sx.head_user_id = nguoi["giamdoc"], nguoi["truongphong"]
        to_in.head_user_id, to_be.head_user_id = nguoi["totruong"], nguoi["totruong_be"]
        db.commit()
        return nguoi


def _don_cho(loai: str, user_id: int) -> int:
    """Đơn đang chờ ghi thẳng vào bảng, chưa có lượt duyệt."""
    with SessionLocal() as db:
        nv = db.scalars(select(Employee).where(Employee.user_id == user_id)).one()
        chung = {"employee_id": nv.id, "created_by": user_id}
        phep = db.scalars(select(LeaveType)).first()
        if phep is None:
            phep = LeaveType(name="Phép E2")
            db.add(phep)
            db.flush()
        nghi = lambda tt: LeaveRequest(leave_type_id=phep.id, start_date=NGAY, end_date=NGAY, days=1,
                                       status=tt, **chung)
        ca = lambda tt: OvertimeRequest(work_date=NGAY + timedelta(days=1), from_minute=1080, to_minute=1200,
                                        status=tt, **chung)
        if loai == "nghi_phep":
            obj = nghi("pending")
        elif loai == "tang_ca":
            obj = ca("pending")
        elif loai == "di_muon":
            obj = LateEarlyRequest(work_date=NGAY + timedelta(days=2), from_minute=480, to_minute=510,
                                   status="pending", **chung)
        else:
            goc = nghi("approved") if loai == "huy_nghi_phep" else ca("approved")
            db.add(goc)
            db.flush()
            obj = YeuCauHuy(loai=LOAI_NGHI_PHEP if loai == "huy_nghi_phep" else LOAI_TANG_CA,
                            request_id=goc.id, ly_do="bận", **chung)
        db.add(obj)
        db.commit()
        return obj.id


def _duyet_cu(loai: str, chu: int) -> set[int]:
    """Luật trước khi có bộ máy: có ô duyệt, người đứng tên trong phạm vi, không phải Tất cả thì không tự duyệt."""
    man, o, _ = LOAI[loai]
    with SessionLocal() as db:
        authz, kho = AuthorizationService(RoleRepository(db)), EmployeeRepository(db)
        nv = kho.get_by_user_id(chu)
        ra = set()
        for u in db.scalars(select(User).where(User.is_active.is_(True))):
            if not authz.can(u, man, o):
                continue
            pham_vi = authz.scope_for(u, man)
            if kho.can_access(employee=nv, scope=pham_vi, actor=u) and (pham_vi == "all" or u.id != chu):
                ra.add(u.id)
        return ra


def _nang_cap() -> None:
    """Đúng hai bước của lúc khởi động bản mới: migration rồi mở lượt cho đơn đang chờ."""
    ham = dict(db_migrations.MIGRATIONS)["0541_luong_duyet_don_nhan_su"]
    with SessionLocal() as db:
        ham(db)
    with SessionLocal() as db:
        may.mo_luot_ton_dong(db)


def _dang_giu(loai: str, ma: int) -> set[int]:
    with SessionLocal() as db:
        return set(db.scalars(select(DuyetViec.nguoi_id).join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id).where(
            DuyetLuot.loai == loai, DuyetLuot.ban_ghi_id == ma, DuyetViec.trang_thai == "pending")))


@pytest.mark.parametrize("chu", ["tho_in", "totruong", "truongphong", "giamdoc", "chua_phong"])
@pytest.mark.parametrize("loai", list(LOAI))
def test_don_cho_cu_co_dung_nguoi_duyet_nhu_truoc(client, loai, chu):
    _bo_luong_va_quyen_duyet()
    nguoi = _to_chuc()
    ma = _don_cho(loai, nguoi[chu])
    truoc = _duyet_cu(loai, nguoi[chu])
    assert truoc
    _nang_cap()
    assert _dang_giu(loai, ma) == truoc


@pytest.mark.parametrize("loai", list(LOAI))
def test_khong_co_luong_thi_gui_la_duyet_ngay_co_luong_thi_cho(client, loai):
    _bo_luong_va_quyen_duyet()
    nguoi = _to_chuc()

    def gui() -> tuple[int, int]:
        ma = _don_cho(loai, nguoi["tho_in"])
        with SessionLocal() as db:
            may.gui_duyet(db, loai, ma, actor=db.get(User, nguoi["tho_in"]))
            db.commit()
        return ma, len(_dang_giu(loai, ma))

    assert gui()[1] == 0  # chưa có luồng: không ai phải duyệt
    with SessionLocal() as db:
        luong_ban_dau.dung_luong_don_nhan_su(db)
        db.commit()
    assert gui()[1] > 0


@pytest.mark.parametrize("loai", list(LOAI))
def test_to_truong_khong_thay_khong_duyet_don_to_khac(client, loai):
    _bo_luong_va_quyen_duyet()
    nguoi = _to_chuc()
    ma = _don_cho(loai, nguoi["tho_be"])
    _nang_cap()
    assert nguoi["totruong"] not in _dang_giu(loai, ma)
    tt = _h(client.post("/api/auth/login", json={"username": "e2_totruong", "password": "matkhau123"})
            .json()["access_token"])
    than = {"dong_y": True} if loai.startswith("huy_") else {}
    r = client.post(LOAI[loai][2].format(ma), json=than, headers=tt)
    assert r.status_code == 403, r.text
    assert client.get(f"/api/duyet/documents/{loai}/{ma}/road", headers=tt).status_code in (403, 404)
    assert _dang_giu(loai, ma)


def test_nguoi_khong_phong_khong_truong_van_co_vai_tat_ca_duyet(client):
    _bo_luong_va_quyen_duyet()
    nguoi = _to_chuc()
    ma = _don_cho("nghi_phep", nguoi["chua_phong"])
    _nang_cap()
    assert {nguoi["giamdoc"], nguoi["nhansu"]} <= _dang_giu("nghi_phep", ma)
    assert nguoi["totruong"] not in _dang_giu("nghi_phep", ma)


def test_truong_don_vi_chua_tich_o_duyet_van_duoc_duyet(client):
    """Chỗ duy nhất rộng hơn trước: nguồn Trưởng đơn vị không đòi ô duyệt."""
    _bo_luong_va_quyen_duyet()
    nguoi = _to_chuc()
    with SessionLocal() as db:
        vai = db.get(User, nguoi["totruong"]).role_id
        for p in db.scalars(select(RolePermission).where(RolePermission.role_id == vai)):
            p.can_approve = p.can_approve_late_early = False
        db.commit()
    ma = _don_cho("nghi_phep", nguoi["tho_in"])
    truoc = _duyet_cu("nghi_phep", nguoi["tho_in"])
    _nang_cap()
    assert _dang_giu("nghi_phep", ma) == truoc | {nguoi["totruong"]}


def test_db_trang_chua_co_vai_nao_van_co_luong_truong_don_vi(client):
    _bo_luong_va_quyen_duyet()
    nguoi = _to_chuc(co_vai=False)
    ma = {loai: _don_cho(loai, nguoi["tho_in"]) for loai in LOAI}
    _nang_cap()
    for loai, i in ma.items():
        assert _dang_giu(loai, i) == {nguoi["totruong"]}, loai


def test_chay_hai_lan_khong_trung_va_khong_de_luong_da_sua(client):
    _bo_luong_va_quyen_duyet()

    def dung() -> list[str]:
        with SessionLocal() as db:
            xong = luong_ban_dau.dung_luong_don_nhan_su(db)
            db.commit()
            return xong

    def ban() -> list[tuple]:
        with SessionLocal() as db:
            return sorted(db.execute(select(DuyetLuong.loai, DuyetLuong.ban_hien_tai, DuyetLuongBan.so_ban)
                                     .join(DuyetLuongBan, DuyetLuongBan.luong_id == DuyetLuong.id)
                                     .where(DuyetLuong.loai.in_(LOAI))).all())

    with SessionLocal() as db:
        sua = {"schema": 2, "nodes": [{"id": "start", "kind": "start", "next": "end"}, {"id": "end", "kind": "end"}]}
        luong_ban_dau.ghi_luong(db, "tang_ca", sua)
        db.commit()
    assert sorted(dung()) == ["di_muon", "huy_nghi_phep", "huy_tang_ca", "nghi_phep"]
    lan_dau = ban()
    assert dung() == [] and ban() == lan_dau and len(lan_dau) == 5
    with SessionLocal() as db:
        so_do = db.scalar(select(DuyetLuongBan.so_do).join(DuyetLuong, DuyetLuong.id == DuyetLuongBan.luong_id)
                          .where(DuyetLuong.loai == "tang_ca"))
        assert so_do == sua
