"""Gói F1: Chỉnh công và Máy chấm công đi qua quy trình duyệt."""
from __future__ import annotations

import ast
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import delete, select

from app import db_migrations
from app.config import get_settings
from app.db import SessionLocal
from app.models.attendance import (
    AttendanceAdjustRequest, AttendanceDevice, AttendanceLog, AttendancePeriod,
)
from app.models.duyet import DuyetLuong, DuyetLuongBan, DuyetLuot, DuyetViec
from app.models.employee import Employee
from app.models.module_notification import ModuleNotification
from app.models.role import RolePermission
from app.models.user import User
from app.repositories.attendance_repo import AttendanceRepository
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.security import hash_password
from app.services.attendance_service import dich_vu_tren_phien
from app.services.duyet import dang_ky, luong_ban_dau, may
from app.services.rbac_service import AuthorizationService
from tests.duyet.luong_nhan_su import dat_luong, dung_luong_nhan_su
from tests.test_attendance_api import (
    _admin_token, _dept_id, _h, _link_employee, _make_location, _make_worker, _shift_from_month_start, _vn_today_str,
)
from tests.test_may_cham_cong import _cham, _chu_hop_le, _cho_duyet, _db_may, _setup_cham

APP = Path(__file__).resolve().parents[2] / "app"
LOAI = ("chinh_cong", "may_cham_cong")


def _ngay(lui: int = 0) -> str:
    return (date.fromisoformat(_vn_today_str()) - timedelta(days=lui)).isoformat()


@pytest.fixture
def nen(client):
    """Admin, một nhân viên có tài khoản, luồng đúng theo ô quyền."""
    dung_luong_nhan_su()
    admin = _admin_token(client)
    _make_location(client, admin, lat=10.0, lng=106.0, radius=200)
    uid = _make_worker("cc_tho", _dept_id("Hành chính nhân sự"))
    emp = _link_employee(client, admin, full_name="Thợ Chỉnh Công", dept_id=_dept_id("Hành chính nhân sự"),
                         user_id=uid)
    _shift_from_month_start(client, admin, emp)
    from app.security import create_access_token

    return {"admin": admin, "emp": emp, "tho": create_access_token(str(uid)), "uid": uid}


def _gui(client, nen, *, ngay: str, gio: str | None = "17:00", loai: str = "out") -> int:
    r = client.post("/api/attendance/me/adjust-request",
                    json={"date": ngay, "check_type": loai, "suggested_time": gio, "reason": "Quên chấm"},
                    headers=_h(nen["tho"]))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _viec(loai: str, ma: int) -> int:
    with SessionLocal() as db:
        return db.scalars(select(DuyetViec.id).join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id).where(
            DuyetLuot.loai == loai, DuyetLuot.ban_ghi_id == ma, DuyetViec.trang_thai == "pending",
            DuyetViec.nguoi_id == 1)).one()


def _luot(loai: str, ma: int) -> str:
    with SessionLocal() as db:
        return db.scalars(select(DuyetLuot.trang_thai).where(DuyetLuot.loai == loai, DuyetLuot.ban_ghi_id == ma)).one()


def _don(ma: int) -> AttendanceAdjustRequest:
    with SessionLocal() as db:
        return db.get(AttendanceAdjustRequest, ma)


def _luot_bu(emp: int) -> list[tuple]:
    with SessionLocal() as db:
        return [(x.check_type, x.fault_party) for x in db.scalars(select(AttendanceLog).where(
            AttendanceLog.employee_id == emp, AttendanceLog.is_manual.is_(True)))]


def _quyet(client, nen, viec: int, hanh_dong: str = "approve", **than):
    return client.post(f"/api/duyet/tasks/{viec}/{hanh_dong}", json=than, headers=_h(nen["admin"]))


# --- Chỉnh công ----------------------------------------------------------------------------------------

def test_o_nhap_dien_san_va_duyet_tu_cong_viec_sinh_dung_mot_luot(client, nen):
    ma = _gui(client, nen, ngay=_ngay())
    v = _viec("chinh_cong", ma)
    o = {x["key"]: x for x in client.get(f"/api/duyet/tasks/{v}", headers=_h(nen["admin"])).json()["inputs"]}
    assert (o["gio"]["value"], o["sang_hom_sau"]["value"], o["loi_do_ai"]["value"]) == ("17:00", False, "nv_quen")
    r = _quyet(client, nen, v, inputs={"gio": "17:30", "loi_do_ai": "may_hong"})
    assert r.status_code == 200, r.text
    d = _don(ma)
    assert (d.status, d.fault_party, d.decided_by) == ("approved", "may_hong", 1)
    assert d.resulting_log_id and _luot_bu(nen["emp"]) == [("out", "may_hong")]
    assert _quyet(client, nen, v, inputs={"gio": "17:30"}).status_code == 409
    assert client.post(f"/api/attendance/adjust-requests/{ma}/approve", json={},
                       headers=_h(nen["admin"])).status_code == 400
    assert len(_luot_bu(nen["emp"])) == 1


def test_thieu_gio_thi_chan_va_noi_thieu_gi(client, nen):
    ma = _gui(client, nen, ngay=_ngay(), gio=None)
    r = _quyet(client, nen, _viec("chinh_cong", ma))
    assert r.status_code == 400 and "Giờ chấm bù" in r.json()["detail"]["message"] and "Thợ Chỉnh Công" in r.json()["detail"]["message"]
    assert _don(ma).status == "pending" and _luot_bu(nen["emp"]) == []


def test_duyet_gop_chi_nhan_don_du_so_don_con_lai_bao_ten(client, nen):
    du, thieu = _gui(client, nen, ngay=_ngay()), _gui(client, nen, ngay=_ngay(1), gio=None)
    viec = [_viec("chinh_cong", du), _viec("chinh_cong", thieu)]
    r = client.post("/api/duyet/tasks/bulk", json={"taskIds": [str(v) for v in viec], "decision": "approve"},
                    headers=_h(nen["admin"])).json()
    assert r["done"] == [str(viec[0])]
    assert [f["taskId"] for f in r["failed"]] == [str(viec[1])] and "Thợ Chỉnh Công" in r["failed"][0]["message"]
    assert (_don(du).status, _don(thieu).status) == ("approved", "pending")
    assert len(_luot_bu(nen["emp"])) == 1


def test_ky_cong_da_chot_thi_chan_don_giu_nguyen(client, nen):
    ma = _gui(client, nen, ngay=_ngay())
    d = date.fromisoformat(_ngay())
    with SessionLocal() as db:
        db.add(AttendancePeriod(year=d.year, month=d.month, status="locked"))
        db.commit()
    r = _quyet(client, nen, _viec("chinh_cong", ma), inputs={"gio": "17:00"})
    assert r.status_code == 400 and "đã chốt" in r.json()["detail"]["message"]
    cu = client.post(f"/api/attendance/adjust-requests/{ma}/approve", json={}, headers=_h(nen["admin"]))
    assert cu.status_code == 400 and "đã chốt" in cu.json()["detail"]
    assert _don(ma).status == "pending" and _luot(*("chinh_cong", ma)) == "running" and _luot_bu(nen["emp"]) == []


def test_tu_choi_va_huy_dong_luot(client, nen):
    tu_choi, huy = _gui(client, nen, ngay=_ngay()), _gui(client, nen, ngay=_ngay(1))
    assert _quyet(client, nen, _viec("chinh_cong", tu_choi), "reject", reason="Không đúng").status_code == 200
    assert (_don(tu_choi).status, _don(tu_choi).decision_note) == ("rejected", "Không đúng")
    r = client.post(f"/api/attendance/me/adjust-requests/{huy}/cancel", headers=_h(nen["tho"]))
    assert r.status_code == 200
    assert (_don(huy).status, _luot("chinh_cong", huy)) == ("cancelled", "cancelled")


# --- Máy chấm công -------------------------------------------------------------------------------------

def _may_tt(ma: int) -> str:
    with SessionLocal() as db:
        return db.get(AttendanceDevice, ma).trang_thai


def test_duyet_may_moi_tu_cong_viec_thu_hoi_may_cu(client, nen):
    cu = _db_may(nen["emp"], "may-cu")
    moi = _db_may(nen["emp"], "may-moi", trang_thai="cho_duyet")
    with SessionLocal() as db:
        may.gui_duyet(db, "may_cham_cong", moi, actor=db.get(User, nen["uid"]))
        db.commit()
    r = _quyet(client, nen, _viec("may_cham_cong", moi))
    assert r.status_code == 200, r.text
    assert (_may_tt(cu), _may_tt(moi)) == ("thu_hoi", "dang_dung")


def test_nhan_vien_huy_yeu_cau_may_thi_dong_luot(client, nen):
    _, tok, ck, did = _cho_duyet(client, nen["admin"], "cc-may", "Thợ Đổi Máy")
    r = client.post("/api/attendance/me/device/cancel", headers=_h(tok))
    assert r.status_code == 200, r.text
    assert (_may_tt(did), _luot("may_cham_cong", did)) == ("huy", "cancelled")


# --- Luồng ban đầu -------------------------------------------------------------------------------------

def _bo_luong_va_quyen() -> None:
    with SessionLocal() as db:
        ma = select(DuyetLuong.id).where(DuyetLuong.loai.in_(LOAI))
        db.execute(delete(DuyetLuongBan).where(DuyetLuongBan.luong_id.in_(ma)))
        db.execute(delete(DuyetLuong).where(DuyetLuong.loai.in_(LOAI)))
        for p in db.scalars(select(RolePermission).where(RolePermission.module_key == "cham_cong")):
            p.can_approve = p.can_approve_devices = False
        db.commit()


def _to_chuc() -> dict[str, int]:
    with SessionLocal() as db:
        phong_kho, vai_kho, nguoi_kho = DepartmentRepository(db), RoleRepository(db), UserRepository(db)
        goc = phong_kho.create(name="Ban giám đốc F1")
        sx = phong_kho.create(name="Sản xuất F1")
        sx.parent_id = goc.id
        to_in = phong_kho.create(name="Tổ In F1")
        to_in.parent_id = sx.id
        db.commit()
        vai = {}
        for ten, pham_vi in (("gd", "all"), ("tp", "department"), ("tt", "department"), ("nv", None)):
            v = vai_kho.create(name=f"F1 {ten}", department_id=goc.id)
            vai[ten] = v.id
            if pham_vi:
                vai_kho.set_permission(role_id=v.id, module_key="cham_cong", can_read=True, scope=pham_vi,
                                       can_approve=True, can_approve_devices=True)
        nguoi = {}
        for i, (ten, ten_vai, phong) in enumerate((
                ("giamdoc", "gd", goc), ("truongphong", "tp", sx), ("totruong", "tt", to_in),
                ("tho_in", "nv", to_in), ("chua_phong", "nv", None))):
            u = nguoi_kho.create(username=f"f1_{ten}", name=ten, password_hash=hash_password("x"))
            nguoi_kho.set_assignment(u, department_id=phong.id if phong else None, role_id=vai[ten_vai],
                                     is_active=True)
            db.add(Employee(code=f"F1{i:03d}", full_name=ten, user_id=u.id,
                            department_id=phong.id if phong else None))
            nguoi[ten] = u.id
        sx.head_user_id, to_in.head_user_id = nguoi["truongphong"], nguoi["totruong"]
        db.commit()
        return nguoi


def _don_cho(loai: str, user_id: int) -> int:
    with SessionLocal() as db:
        nv = db.scalars(select(Employee).where(Employee.user_id == user_id)).one()
        if loai == "chinh_cong":
            obj = AttendanceAdjustRequest(employee_id=nv.id, work_date=date(2027, 3, 1), check_type="in",
                                          reason="quên", status="pending", created_by_user_id=user_id)
        else:
            obj = AttendanceDevice(employee_id=nv.id, token_hash=f"f1-{user_id}".ljust(64, "0"),
                                   ten_may="Máy F1", trang_thai="cho_duyet")
        db.add(obj)
        db.commit()
        return obj.id


def _duyet_cu(loai: str, chu: int) -> set[int]:
    """Luật trước: có ô duyệt, người đứng tên trong phạm vi; chỉnh công thì ngoài phạm vi Tất cả không tự duyệt."""
    o = "approve" if loai == "chinh_cong" else "approve_devices"
    with SessionLocal() as db:
        authz, kho = AuthorizationService(RoleRepository(db)), EmployeeRepository(db)
        nv = kho.get_by_user_id(chu)
        ra = set()
        for u in db.scalars(select(User).where(User.is_active.is_(True))):
            if not authz.can(u, "cham_cong", o):
                continue
            pham_vi = authz.scope_for(u, "cham_cong")
            if kho.can_access(employee=nv, scope=pham_vi, actor=u) and (
                    loai != "chinh_cong" or pham_vi == "all" or u.id != chu):
                ra.add(u.id)
        return ra


def _nang_cap() -> None:
    ham = dict(db_migrations.MIGRATIONS)["0545_luong_duyet_cham_cong"]
    with SessionLocal() as db:
        ham(db)
    with SessionLocal() as db:
        may.mo_luot_ton_dong(db)


def _dang_giu(loai: str, ma: int) -> set[int]:
    with SessionLocal() as db:
        return set(db.scalars(select(DuyetViec.nguoi_id).join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id).where(
            DuyetLuot.loai == loai, DuyetLuot.ban_ghi_id == ma, DuyetViec.trang_thai == "pending")))


@pytest.mark.parametrize("chu", ["tho_in", "totruong", "truongphong", "giamdoc", "chua_phong"])
@pytest.mark.parametrize("loai", LOAI)
def test_don_cho_cu_co_dung_nguoi_duyet_nhu_truoc(client, loai, chu):
    _bo_luong_va_quyen()
    nguoi = _to_chuc()
    ma = _don_cho(loai, nguoi[chu])
    truoc = _duyet_cu(loai, nguoi[chu])
    assert truoc
    _nang_cap()
    assert _dang_giu(loai, ma) == truoc


def test_chay_hai_lan_khong_sinh_them(client):
    _bo_luong_va_quyen()
    nguoi = _to_chuc()
    ma = _don_cho("chinh_cong", nguoi["tho_in"])
    _nang_cap()
    _nang_cap()
    with SessionLocal() as db:
        assert luong_ban_dau.dung_luong_cham_cong(db) == []
        assert len(list(db.scalars(select(DuyetLuong).where(DuyetLuong.loai.in_(LOAI))))) == 2
        assert len(list(db.scalars(select(DuyetLuot).where(DuyetLuot.ban_ghi_id == ma,
                                                           DuyetLuot.loai == "chinh_cong")))) == 1


def test_tat_cham_cong_thi_khong_dung_va_khong_hien(client, monkeypatch):
    _bo_luong_va_quyen()
    nguoi = _to_chuc()
    ma = _don_cho("chinh_cong", nguoi["tho_in"])
    monkeypatch.setattr(get_settings(), "phan_he_tat", "cham_cong")
    _nang_cap()
    with SessionLocal() as db:
        assert list(db.scalars(select(DuyetLuong).where(DuyetLuong.loai.in_(LOAI)))) == []
        assert list(db.scalars(select(DuyetLuot).where(DuyetLuot.ban_ghi_id == ma))) == []
    admin = _admin_token(client)
    r = client.get("/api/duyet/types", headers=_h(admin))
    assert r.status_code == 200, r.text
    assert not {"chinh_cong", "may_cham_cong"} & {t for t in _khoa_loai(r.json())}


def _khoa_loai(du_lieu):
    if isinstance(du_lieu, dict):
        for k, v in du_lieu.items():
            if k in ("key", "type") and isinstance(v, str):
                yield v
            yield from _khoa_loai(v)
    elif isinstance(du_lieu, list):
        for v in du_lieu:
            yield from _khoa_loai(v)


# --- Quét mã -------------------------------------------------------------------------------------------

def test_chi_bo_may_moi_doi_ket_qua_duyet_cham_cong():
    """Ngoài `services/duyet/loai/`: không chỗ nào duyệt hay từ chối yêu cầu chỉnh công, máy chờ duyệt."""
    cam = {"REQ_APPROVED", "REQ_REJECTED", "DEV_TU_CHOI"}
    vi_pham = []
    for f in (APP / "services" / "attendance_service.py", APP / "services" / "may_cham_cong.py",
              APP / "routers" / "attendance.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not isinstance(n, ast.Call):
                continue
            ten = n.func.attr if isinstance(n.func, ast.Attribute) else ""
            if not ten.startswith(("create", "update")):
                continue
            for kw in n.keywords:
                if kw.arg in ("status", "trang_thai") and any(
                        isinstance(x, ast.Name) and x.id in cam for x in ast.walk(kw.value)):
                    vi_pham.append(f"{f.name}:{n.lineno}")
    assert vi_pham == []


# --- Thiếu người duyệt, một giao dịch, điều kiện rẽ nhánh ----------------------------------------------

def test_may_khong_co_nguoi_duyet_thi_bao_nguoi_gui_va_nguoi_sua_quy_trinh(client):
    admin = _setup_cham(client)
    emp, tok, _ck, _cu = _chu_hop_le(client, admin, "cc-khong-ai", "Thợ Không Ai")
    with SessionLocal() as db:
        dat_luong(db, "may_cham_cong", [{"kind": "role", "role": "999999"}])
        db.commit()
    r = _cham(client, tok, cookie="ma-la")
    assert r.status_code == 200, r.text
    assert "chưa có người duyệt" in r.json()["message"] and "Máy chấm công" in r.json()["message"]
    with SessionLocal() as db:
        dev = db.scalars(select(AttendanceDevice).where(
            AttendanceDevice.employee_id == emp, AttendanceDevice.trang_thai == "cho_duyet")).one()
        assert list(db.scalars(select(DuyetLuot).where(DuyetLuot.ban_ghi_id == dev.id,
                                                       DuyetLuot.loai == "may_cham_cong"))) == []
        tin = list(db.scalars(select(ModuleNotification).where(
            ModuleNotification.event_type == "duyet_thieu_nguoi")))
        assert [t.recipient_user_id for t in tin] == [1]
        assert tin[0].source_code.startswith("máy của Thợ Không Ai (")


def _hong(*_a, **_kw):
    raise RuntimeError("hỏng giữa chừng")


def test_huy_yeu_cau_may_hong_giua_chung_thi_may_va_luot_giu_nguyen(client, monkeypatch):
    dung_luong_nhan_su()
    admin = _setup_cham(client)
    emp, _tok, _ck, did = _cho_duyet(client, admin, "cc-gd", "Thợ Giao Dịch")
    with SessionLocal() as db:
        uid = db.get(Employee, emp).user_id
        svc = dich_vu_tren_phien(db)
        monkeypatch.setattr(svc.audit, "create", _hong)
        with pytest.raises(RuntimeError):
            svc.may.huy_yeu_cau(user=db.get(User, uid))
    assert (_may_tt(did), _luot("may_cham_cong", did)) == ("cho_duyet", "running")


def test_thay_yeu_cau_may_hong_giua_chung_thi_yeu_cau_cu_con_cho(client, monkeypatch):
    dung_luong_nhan_su()
    admin = _setup_cham(client)
    emp, tok, _ck, did = _cho_duyet(client, admin, "cc-gd2", "Thợ Giao Dịch Hai")
    _db_may(emp, "may-dang-dung")
    monkeypatch.setattr(AttendanceRepository, "create_device", _hong)
    with pytest.raises(RuntimeError):
        _cham(client, tok, cookie="may-khac")
    assert (_may_tt(did), _luot("may_cham_cong", did)) == ("cho_duyet", "running")


def test_dieu_kien_re_nhanh_chinh_cong_theo_phong_va_vao_hay_ra(client, nen):
    truong = {t.ten: t.nhan for t in dang_ky.lay("chinh_cong").cac_truong()}
    assert (truong["phong_id"], truong["loai_cham"]) == ("Phòng của đơn", "Vào hay ra")
    phong = str(_dept_id("Hành chính nhân sự"))
    with SessionLocal() as db:  # lượt RA của phòng này không cần duyệt
        so_do = luong_ban_dau.so_do_mot_buoc(
            [{"kind": "role", "role": "1", "allowSelf": True}],
            [("Lượt ra của phòng này", [{"field": "phong_id", "op": "within", "value": phong},
                                        {"field": "loai_cham", "op": "eq", "value": "out"}])])
        luong_ban_dau.ghi_luong(db, "chinh_cong", so_do, ghi_de=True)
        db.commit()
    ra, vao = _gui(client, nen, ngay=_ngay(), loai="out"), _gui(client, nen, ngay=_ngay(1), gio="08:00", loai="in")
    assert (_don(ra).status, _don(vao).status) == ("approved", "pending")


def test_duyet_gop_bao_don_thieu_gio_va_don_se_ghi_nv_quen_cham(client, nen):
    co, thieu = _gui(client, nen, ngay=_ngay()), _gui(client, nen, ngay=_ngay(1), gio=None)
    viec = [str(_viec("chinh_cong", co)), str(_viec("chinh_cong", thieu))]
    r = client.post("/api/hop-thu/xem-truoc-duyet", json={"taskIds": viec}, headers=_h(nen["admin"]))
    assert r.status_code == 200, r.text
    assert [v["taskId"] for v in r.json()["blocked"]] == [viec[1]]
    assert r.json()["warnings"] == [{
        "taskId": viec[0], "note": "Ghi lỗi: NV quên chấm",
        "message": 'đơn chỉnh công sẽ ghi lỗi "NV quên chấm". Muốn ghi lỗi khác thì bấm Thôi rồi mở từng đơn.'}]
    client.post("/api/duyet/tasks/bulk", json={"taskIds": viec[:1], "decision": "approve"}, headers=_h(nen["admin"]))
    assert (_don(co).status, _don(co).fault_party) == ("approved", "nv_quen")


def test_nguoi_giu_viec_doc_duoc_mot_yeu_cau_nguoi_ngoai_thi_khong(client, nen):
    did = _gui(client, nen, ngay=_ngay())
    assert client.get(f"/api/attendance/adjust-requests/{did}", headers=_h(nen["admin"])).json()["id"] == did
    assert client.get("/api/attendance/adjust-requests/999999", headers=_h(nen["admin"])).status_code == 404


def test_tin_thieu_nguoi_duyet_bam_mo_quy_trinh_o_chuong_va_hop_thu(client):
    admin = _setup_cham(client)
    _emp, tok, _ck, _cu = _chu_hop_le(client, admin, "cc-chuong", "Thợ Bấm Chuông")
    with SessionLocal() as db:
        dat_luong(db, "may_cham_cong", [{"kind": "role", "role": "999999"}])
        db.commit()
    assert _cham(client, tok, cookie="ma-khac").status_code == 200
    dich = {"quyTrinhLoai": "may_cham_cong"}
    chuong = client.get("/api/module-notifications/chuong", headers=_h(admin)).json()["dong"]
    assert [d["dich"]["params"] for d in chuong if d["cau"].startswith("Chưa có người duyệt")] == [dich]
    hop = client.get("/api/hop-thu", headers=_h(admin)).json()["items"]
    assert [d["target"]["params"] for d in hop if d["title"].startswith("Chưa có người duyệt")] == [dich]


def test_cau_trung_dien_thoai_chi_nguoi_duyet_doc_nguoi_dung_ten_thi_khong(client):
    dung_luong_nhan_su()
    admin = _setup_cham(client)
    _chu_hop_le(client, admin, "cc-trung-a", "Đồng Nghiệp A", van_tay="a" * 64)
    _emp, tok, _ck, _cu = _chu_hop_le(client, admin, "cc-trung-b", "Người Đổi Máy")
    assert _cham(client, tok, cookie="ma-khac", van_tay="a" * 64).status_code == 200
    with SessionLocal() as db:
        ma = db.scalar(select(DuyetViec.ban_ghi_id).where(DuyetViec.loai == "may_cham_cong"))

    def doc(token):
        may_ = client.get(f"/api/attendance/devices/{ma}", headers=_h(token))
        assert may_.status_code == 200
        chung_tu = client.get(f"/api/duyet/documents/may_cham_cong/{ma}/progress", headers=_h(token))
        assert chung_tu.status_code == 200
        return may_.json()["trung_voi"], chung_tu.text

    ten, than = doc(tok)
    assert ten is None and "Đồng Nghiệp A" not in than and "cùng một điện thoại" not in than
    assert doc(admin)[0] == "Đồng Nghiệp A"
    viec = client.get(f"/api/duyet/tasks/{_viec('may_cham_cong', ma)}", headers=_h(admin))
    assert "máy chấm công của Đồng Nghiệp A." in viec.text


def test_nguoi_dung_ten_co_quyen_duyet_may_van_khong_thay_cau_trung_tren_may_cua_minh(client):
    dung_luong_nhan_su()
    admin = _setup_cham(client)
    _chu_hop_le(client, admin, "cc-q-a", "Đồng Nghiệp A", van_tay="a" * 64)
    emp = _link_employee(client, admin, full_name="Quản Đốc", dept_id=_dept_id("Hành chính nhân sự"), user_id=1)
    with SessionLocal() as db:
        for cu in db.scalars(select(Employee).where(Employee.user_id == 1)):
            cu.user_id = None
        db.flush()
        db.get(Employee, emp).user_id = 1
        db.commit()
    ma = _db_may(emp, "ma-cua-admin", van_tay="a" * 64)
    assert client.get(f"/api/attendance/devices/{ma}", headers=_h(admin)).json()["trung_voi"] is None
    dong = client.get("/api/attendance/devices?size=100&trang_thai=all", headers=_h(admin)).json()["items"]
    assert [d["trung_voi"] for d in dong if d["id"] == ma] == [None]
    assert [d["trung_voi"] for d in dong if d["id"] != ma] == ["Quản Đốc"]


def test_hoi_viec_dang_giu_theo_dong_dang_hien_qua_100_viec(client, nen):
    with SessionLocal() as db:
        don = [AttendanceAdjustRequest(employee_id=nen["emp"], work_date=date.fromisoformat(_ngay(1)), check_type="out", reason="Quên chấm",
                                       status="pending") for _ in range(105)]
        db.add_all(don)
        db.commit()
        ids = [d.id for d in don]
        for i in ids:
            may.gui_duyet(db, "chinh_cong", i, actor=db.get(User, nen["uid"]))
        db.commit()
    chuoi = ",".join(map(str, ids))

    def hoi(token):
        r = client.get(f"/api/duyet/tasks/holding?type=chinh_cong&ids={chuoi}", headers=_h(token))
        assert r.status_code == 200, r.text
        return r.json()["recordIds"]

    assert hoi(nen["admin"]) == ids
    assert hoi(nen["tho"]) == []


@pytest.mark.parametrize("nhap, mong", [
    ({"gio": "07:30", "sang_hom_sau": True}, ("07:30", True, "07:30 (hôm sau)")),  # đổi khác giờ đề nghị
    ({}, ("17:00", False, "17:00")),
])
def test_don_da_duyet_noi_gio_da_ghi(client, nen, nhap, mong):
    ma = _gui(client, nen, ngay=_ngay(1))
    v = _viec("chinh_cong", ma)
    truoc = client.get(f"/api/attendance/adjust-requests/{ma}", headers=_h(nen["tho"])).json()
    assert truoc["logged_time"] is None
    assert _quyet(client, nen, v, inputs=nhap).status_code == 200
    d = client.get(f"/api/attendance/adjust-requests/{ma}", headers=_h(nen["tho"])).json()
    assert (d["suggested_time"], d["logged_time"], d["logged_next_day"]) == ("17:00", mong[0], mong[1])
    facts = client.get(f"/api/duyet/tasks/{v}", headers=_h(nen["admin"])).json()["summary"]["facts"]
    assert ("Giờ đã ghi", mong[2]) in [(f["label"], f["value"]) for f in facts]


def test_so_don_chinh_cong_cho_toi_giam_khi_duyet(client, nen):
    ma = _gui(client, nen, ngay=_ngay())

    def so() -> int:
        return client.get("/api/attendance/notify-summary", headers=_h(nen["admin"])).json()["chinh_cong_cho_toi"]

    assert so() == 1
    assert _quyet(client, nen, _viec("chinh_cong", ma)).status_code == 200
    assert so() == 0
