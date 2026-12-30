"""Gói F2: Tạm ứng và Cập nhật hồ sơ đi qua quy trình duyệt."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import delete, event, select

from app import db_migrations, phan_he
from app.db import SessionLocal, engine
from app.models.audit import AuditLog
from app.models.duyet import DuyetLuong, DuyetLuongBan, DuyetLuot, DuyetViec
from app.models.employee import Employee
from app.models.payroll import PayrollPeriod, SalaryAdvance
from app.models.profile_request import ProfileUpdateRequest
from app.models.role import RolePermission
from app.models.user import User
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.security import hash_password
from app.services.duyet import dang_ky, luong_ban_dau, may
from app.services.duyet.dang_ky import LoiDuyet
from app.services.duyet.so_do import chuan_hoa
from app.services.rbac_service import AuthorizationService
from tests.test_quotation_approval import _h

LOAI = {"tam_ung": "luong", "cap_nhat_ho_so": "nhan_su"}


@pytest.fixture
def luong_don_nhan_su() -> bool:
    return False


def _bo_luong_va_quyen_duyet() -> None:
    """Như DB trước khi nâng cấp: chưa có luồng; chỉ vai do ca test tạo mới có ô duyệt."""
    with SessionLocal() as db:
        ma = select(DuyetLuong.id).where(DuyetLuong.loai.in_(LOAI))
        db.execute(delete(DuyetLuongBan).where(DuyetLuongBan.luong_id.in_(ma)))
        db.execute(delete(DuyetLuong).where(DuyetLuong.loai.in_(LOAI)))
        for p in db.scalars(select(RolePermission).where(RolePermission.module_key.in_(("luong", "nhan_su")))):
            p.can_approve = False
        db.commit()


def _to_chuc(*, truong_co_o: bool = True) -> dict[str, int]:
    """Giám đốc > Sản xuất > Tổ In, Tổ Bế. `gd` xem và sửa lương được, `nhansu` thì không."""
    with SessionLocal() as db:
        phong_kho, vai_kho, nguoi_kho = DepartmentRepository(db), RoleRepository(db), UserRepository(db)
        goc = phong_kho.create(name="Ban giám đốc F2")
        sx = phong_kho.create(name="Sản xuất F2")
        sx.parent_id = goc.id
        to_in, to_be = phong_kho.create(name="Tổ In F2"), phong_kho.create(name="Tổ Bế F2")
        to_in.parent_id = to_be.parent_id = sx.id
        db.commit()
        vai = {}
        for ten, pham_vi, luong in (("gd", "all", True), ("nhansu", "all", False), ("tp", "department", False),
                                    ("tt", "department", False), ("nv", None, False)):
            v = vai_kho.create(name=f"F2 {ten}", department_id=goc.id)
            vai[ten] = v.id
            if not pham_vi or (ten == "tt" and not truong_co_o):
                continue
            vai_kho.set_permission(role_id=v.id, module_key="luong", can_read=True, can_create=True,
                                   scope=pham_vi, can_approve=True)
            vai_kho.set_permission(role_id=v.id, module_key="nhan_su", can_read=True, scope=pham_vi,
                                   can_approve=True, can_view_salary=luong, can_edit_salary=luong)
        nguoi = {}
        for i, (ten, ten_vai, phong) in enumerate((
                ("giamdoc", "gd", goc), ("nhansu", "nhansu", goc), ("truongphong", "tp", sx),
                ("totruong", "tt", to_in), ("totruong_be", "tt", to_be), ("tho_in", "nv", to_in),
                ("tho_be", "nv", to_be), ("chua_phong", "nv", None))):
            u = nguoi_kho.create(username=f"f2_{ten}", name=ten, password_hash=hash_password("matkhau123"))
            nguoi_kho.set_assignment(u, department_id=phong.id if phong else None, role_id=vai[ten_vai],
                                     is_active=True)
            db.add(Employee(code=f"F2{i:03d}", full_name=ten, user_id=u.id,
                            department_id=phong.id if phong else None))
            nguoi[ten] = u.id
        goc.head_user_id, sx.head_user_id = nguoi["giamdoc"], nguoi["truongphong"]
        to_in.head_user_id, to_be.head_user_id = nguoi["totruong"], nguoi["totruong_be"]
        db.commit()
        return nguoi


def _phieu_cho(loai: str, user_id: int, *, thang: int = 8, changes: dict | None = None) -> int:
    """Phiếu đang chờ ghi thẳng vào bảng, chưa có lượt duyệt."""
    with SessionLocal() as db:
        nv = db.scalars(select(Employee).where(Employee.user_id == user_id)).one()
        if loai == "tam_ung":
            obj = SalaryAdvance(code=f"TU-F2-{nv.id}-{thang}", employee_id=nv.id, period_year=2026,
                                period_month=thang, advance_date=date(2026, thang, 10), amount=700_000,
                                status="pending", created_by=user_id)
        else:
            obj = ProfileUpdateRequest(employee_id=nv.id, status="pending",
                                       changes=changes or {"permanent_address": "12 Lê Lợi"})
        db.add(obj)
        db.commit()
        return obj.id


def _duyet_cu(loai: str, chu: int) -> set[int]:
    """Luật trước khi có bộ máy: có ô duyệt, người đứng tên trong phạm vi, không phải Tất cả thì không tự duyệt."""
    man = LOAI[loai]
    with SessionLocal() as db:
        authz, kho = AuthorizationService(RoleRepository(db)), EmployeeRepository(db)
        nv = kho.get_by_user_id(chu)
        ra = set()
        for u in db.scalars(select(User).where(User.is_active.is_(True))):
            if not authz.can(u, man, "approve"):
                continue
            pham_vi = authz.scope_for(u, man)
            if kho.can_access(employee=nv, scope=pham_vi, actor=u) and (pham_vi == "all" or u.id != chu):
                ra.add(u.id)
        return ra


def _nang_cap() -> None:
    ham = dict(db_migrations.MIGRATIONS)["0547_luong_duyet_tam_ung_ho_so"]
    with SessionLocal() as db:
        ham(db)
    with SessionLocal() as db:
        may.mo_luot_ton_dong(db)


def _dang_giu(loai: str, ma: int) -> set[int]:
    with SessionLocal() as db:
        return set(db.scalars(select(DuyetViec.nguoi_id).join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id).where(
            DuyetLuot.loai == loai, DuyetLuot.ban_ghi_id == ma, DuyetViec.trang_thai == "pending")))


def _viec(loai: str, ma: int, nguoi: int) -> int:
    with SessionLocal() as db:
        return may.viec_cua(db, loai, [ma], nguoi)[ma]


def _trang_thai(model, ma: int) -> str:
    with SessionLocal() as db:
        return db.get(model, ma).status


def _dang_nhap(client, ten: str) -> dict:
    r = client.post("/api/auth/login", json={"username": f"f2_{ten}", "password": "matkhau123"})
    return _h(r.json()["access_token"])


def _dung(client, **kw) -> dict[str, int]:
    _bo_luong_va_quyen_duyet()
    return _to_chuc(**kw)


@pytest.mark.parametrize("loai", list(LOAI))
def test_truong_don_vi_khong_co_o_thi_khong_giu_viec(client, loai):
    nguoi = _dung(client, truong_co_o=False)
    ma = _phieu_cho(loai, nguoi["tho_in"])
    truoc = _duyet_cu(loai, nguoi["tho_in"])
    assert nguoi["totruong"] not in truoc
    _nang_cap()
    assert _dang_giu(loai, ma) == truoc


@pytest.mark.parametrize("loai", list(LOAI))
def test_chua_vai_nao_co_o_thi_truong_don_vi_duyet(client, loai):
    _bo_luong_va_quyen_duyet()
    nguoi = _to_chuc(truong_co_o=False)
    with SessionLocal() as db:
        for p in db.scalars(select(RolePermission).where(RolePermission.module_key.in_(("luong", "nhan_su")))):
            p.can_approve = False
        db.commit()
    ma = _phieu_cho(loai, nguoi["tho_in"])
    _nang_cap()
    assert _dang_giu(loai, ma) == {nguoi["totruong"]}


def _khoa_ky(thang: int) -> None:
    with SessionLocal() as db:
        db.add(PayrollPeriod(year=2026, month=thang, status="locked"))
        db.commit()


@pytest.mark.parametrize("chu", ["tho_in", "totruong", "truongphong", "giamdoc", "chua_phong"])
@pytest.mark.parametrize("loai", list(LOAI))
def test_phieu_cho_cu_co_dung_nguoi_duyet_nhu_truoc(client, loai, chu):
    nguoi = _dung(client)
    ma = _phieu_cho(loai, nguoi[chu])
    truoc = _duyet_cu(loai, nguoi[chu])
    assert truoc
    _nang_cap()
    assert _dang_giu(loai, ma) == truoc


def test_ban_tat_luong_chi_con_cap_nhat_ho_so(client, monkeypatch):
    _bo_luong_va_quyen_duyet()
    monkeypatch.setattr(phan_he, "tat", lambda khoa: khoa == phan_he.LUONG)
    monkeypatch.setattr(luong_ban_dau, "tat", phan_he.tat)
    assert not dang_ky.lay("tam_ung").dang_bat()
    assert dang_ky.lay("cap_nhat_ho_so").dang_bat()
    with SessionLocal() as db:
        assert luong_ban_dau.dung_luong_tam_ung_ho_so(db) == ["cap_nhat_ho_so"]


def test_ky_khoa_chan_ca_duyet_lan_tu_choi(client):
    nguoi = _dung(client)
    ma = _phieu_cho("tam_ung", nguoi["tho_in"])
    _nang_cap()
    _khoa_ky(8)
    h = _dang_nhap(client, "giamdoc")
    for duong in ("approve", "reject"):
        r = client.post(f"/api/luong/advances/{ma}/{duong}", json={"note": "thử"}, headers=h)
        assert r.status_code == 409, r.text
        assert "Kỳ lương 08/2026 đã chốt" in r.json()["detail"]
    assert _trang_thai(SalaryAdvance, ma) == "pending" and _dang_giu("tam_ung", ma)


def test_bam_hai_lan_chi_ra_mot_ket_qua(client):
    nguoi = _dung(client)
    ma = _phieu_cho("tam_ung", nguoi["tho_in"])
    _nang_cap()
    h1, h2 = _dang_nhap(client, "giamdoc"), _dang_nhap(client, "nhansu")
    assert client.post(f"/api/luong/advances/{ma}/approve", json={}, headers=h1).status_code == 200
    r = client.post(f"/api/luong/advances/{ma}/reject", json={"note": "muộn"}, headers=h2)
    assert r.status_code == 400 and "đã được xử lý" in r.json()["detail"], r.text
    assert _trang_thai(SalaryAdvance, ma) == "approved"


def test_to_truong_khong_duyet_phieu_to_khac(client):
    nguoi = _dung(client)
    ma = _phieu_cho("tam_ung", nguoi["tho_be"])
    _nang_cap()
    r = client.post(f"/api/luong/advances/{ma}/approve", json={}, headers=_dang_nhap(client, "totruong"))
    assert r.status_code == 403, r.text
    assert _trang_thai(SalaryAdvance, ma) == "pending"


@pytest.mark.parametrize("duong", ["man", "hop_thu"])
def test_ca_lo_vuong_mot_phieu_thi_khong_phieu_nao_doi(client, duong):
    nguoi = _dung(client)
    tot = [_phieu_cho("tam_ung", nguoi["tho_in"]), _phieu_cho("tam_ung", nguoi["tho_be"])]
    xau = _phieu_cho("tam_ung", nguoi["totruong"], thang=7)
    _nang_cap()
    _khoa_ky(7)
    h = _dang_nhap(client, "giamdoc")
    if duong == "man":
        r = client.post("/api/luong/advances/bulk-decision", json={"ids": [*tot, xau], "approve": True}, headers=h)
        assert r.status_code == 400, r.text
        assert r.json()["detail"]["vuong_ids"] == [xau]
        assert "totruong" in r.json()["detail"]["message"]
    else:
        viec = {m: _viec("tam_ung", m, nguoi["giamdoc"]) for m in [*tot, xau]}
        r = client.post("/api/duyet/tasks/bulk", headers=h,
                        json={"taskIds": [str(v) for v in viec.values()], "decision": "approve"})
        assert r.status_code == 200, r.text
        assert r.json()["done"] == []
        hong = {f["taskId"]: f["message"] for f in r.json()["failed"]}
        assert set(hong) == {str(v) for v in viec.values()}
        assert "07/2026" in hong[str(viec[xau])]
    for m in [*tot, xau]:
        assert _trang_thai(SalaryAdvance, m) == "pending" and _dang_giu("tam_ung", m)


class _Dem:
    """Đếm câu SELECT: N+1 là câu đọc trong vòng lặp (câu ghi trên SQLite của test vẫn đi từng dòng)."""

    def __init__(self):
        self.n = 0

    def __enter__(self):
        event.listen(engine, "before_cursor_execute", self._cong)
        return self

    def __exit__(self, *a):
        event.remove(engine, "before_cursor_execute", self._cong)

    def _cong(self, conn, cursor, statement, *a, **k):
        if statement.lstrip().upper().startswith("SELECT"):
            self.n += 1


def test_duyet_va_tu_choi_ca_lo_o_hop_thu_khong_them_cau_doc(client):
    nguoi = _dung(client)
    _nang_cap()
    h = _dang_nhap(client, "giamdoc")

    def lo(so: int, thang: int, quyet: str) -> int:
        with SessionLocal() as db:
            nv = [Employee(code=f"L{thang}{i:03d}", full_name=f"Lô {thang} {i}") for i in range(so)]
            db.add_all(nv)
            db.flush()
            rows = [SalaryAdvance(code=f"TU-L{thang}-{e.id}", employee_id=e.id, period_year=2026,
                                  period_month=thang, advance_date=date(2026, thang, 5), amount=100_000,
                                  status="pending", created_by=nguoi["nhansu"]) for e in nv]
            db.add_all(rows)
            db.commit()
            ids = [r.id for r in rows]
            may.gui_nhieu(db, "tam_ung", ids, actor=db.get(User, nguoi["nhansu"]))
            db.commit()
        viec = [str(_viec("tam_ung", i, nguoi["giamdoc"])) for i in ids]
        with _Dem() as d:
            r = client.post("/api/duyet/tasks/bulk", headers=h,
                            json={"taskIds": viec, "decision": quyet, "comment": "xem rồi"})
        assert r.status_code == 200 and len(r.json()["done"]) == so, r.text
        mong = "approved" if quyet == "approve" else "rejected"
        assert {_trang_thai(SalaryAdvance, i) for i in ids} == {mong}
        return d.n

    for quyet, thang in (("approve", 3), ("reject", 5)):
        it, nhieu = lo(3, thang, quyet), lo(30, thang + 1, quyet)
        assert nhieu - it <= 3, (quyet, it, nhieu)


def test_huy_phieu_cho_thi_dong_luot(client):
    nguoi = _dung(client)
    ma = _phieu_cho("tam_ung", nguoi["tho_in"])
    _nang_cap()
    r = client.post(f"/api/luong/advances/{ma}/cancel", headers=_dang_nhap(client, "giamdoc"))
    assert r.status_code == 200, r.text
    assert _trang_thai(SalaryAdvance, ma) == "cancelled"
    assert not _dang_giu("tam_ung", ma)


def test_doi_so_tai_khoan_ma_thieu_o_sua_luong_thi_chan_va_che_so(client):
    nguoi = _dung(client)
    ma = _phieu_cho("cap_nhat_ho_so", nguoi["tho_in"],
                    changes={"bank_account": "0123456789", "permanent_address": "5 Hai Bà Trưng"})
    _nang_cap()
    ns, gd = _dang_nhap(client, "nhansu"), _dang_nhap(client, "giamdoc")

    thay = client.get(f"/api/duyet/tasks/{_viec('cap_nhat_ho_so', ma, nguoi['nhansu'])}", headers=ns)
    assert thay.status_code == 200, thay.text
    assert "0123456789" not in thay.text and "••••" in thay.text
    assert "Sửa lương" in thay.json()["approveWarning"]
    r = client.post(f"/api/employees/update-requests/{ma}/approve", json={}, headers=ns)
    assert r.status_code == 403 and "Sửa lương" in r.json()["detail"], r.text
    r = client.post(f"/api/duyet/tasks/{_viec('cap_nhat_ho_so', ma, nguoi['nhansu'])}/approve", json={}, headers=ns)
    assert r.status_code == 403, r.text
    with SessionLocal() as db:
        nv = db.scalars(select(Employee).where(Employee.user_id == nguoi["tho_in"])).one()
        assert nv.bank_account is None and nv.permanent_address is None
    assert _trang_thai(ProfileUpdateRequest, ma) == "pending"

    assert "0123456789" in client.get(
        f"/api/duyet/tasks/{_viec('cap_nhat_ho_so', ma, nguoi['giamdoc'])}", headers=gd).text
    r = client.post(f"/api/employees/update-requests/{ma}/approve", json={}, headers=gd)
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        nv = db.scalars(select(Employee).where(Employee.user_id == nguoi["tho_in"])).one()
        assert (nv.bank_account, nv.permanent_address) == ("0123456789", "5 Hai Bà Trưng")
    assert _trang_thai(ProfileUpdateRequest, ma) == "approved"


def test_tom_tat_ho_so_ghi_ngay_viet_o_ca_hai_ve(client):
    nguoi = _dung(client)
    with SessionLocal() as db:
        nv = db.scalars(select(Employee).where(Employee.user_id == nguoi["tho_in"])).one()
        nv.date_of_birth, nv.national_id_date = date(1990, 5, 1), date(2021, 12, 3)
        db.commit()
    ma = _phieu_cho("cap_nhat_ho_so", nguoi["tho_in"],
                    changes={"date_of_birth": "1991-06-02", "national_id_date": "2022-01-04"})
    with SessionLocal() as db:
        loai = dang_ky.lay("cap_nhat_ho_so")
        dong = dict(loai.cac_dong_tom_tat(db, loai.doc_dong(db, ma)))
    assert dong["Ngày sinh"] == "01/05/1990 thành 02/06/1991"
    assert dong["Ngày cấp CCCD"] == "03/12/2021 thành 04/01/2022"


def test_phieu_bi_hoan_lai_khong_vao_nhat_ky(client):
    nguoi = _dung(client)
    hong, dat = _phieu_cho("tam_ung", nguoi["tho_in"]), _phieu_cho("tam_ung", nguoi["tho_be"])
    _nang_cap()
    loai = dang_ky.lay("tam_ung")
    with SessionLocal() as db:
        gd = db.get(User, nguoi["giamdoc"])
        with pytest.raises(RuntimeError):
            with db.begin_nested():
                loai.khi_duyet(db, loai.khoa_dong(db, hong), nguoi=gd, y_kien=None, nhap={})
                raise RuntimeError("hỏng sau khi đổi trạng thái, trước khi ghi nhật ký")
        may.quyet(db, may.viec_cua(db, "tam_ung", [dat], gd.id)[dat], actor=gd, duyet=True, y_kien=None)
        db.commit()
        dich = set(db.scalars(select(AuditLog.target).where(AuditLog.action == "payroll_decide_advance")))
    assert dich == {f"salary_advance:{dat}"}
    assert _trang_thai(SalaryAdvance, hong) == "pending"


def test_tu_choi_van_hoi_ky_khoa_khi_con_phieu_cho_ghi(client):
    nguoi = _dung(client)
    truoc_, sau = _phieu_cho("tam_ung", nguoi["tho_in"]), _phieu_cho("tam_ung", nguoi["tho_be"], thang=7)
    _nang_cap()
    _khoa_ky(7)
    loai = dang_ky.lay("tam_ung")
    with SessionLocal() as db:
        loai.khi_duyet(db, loai.khoa_dong(db, truoc_), nguoi=None, y_kien=None, nhap={})
        with pytest.raises(LoiDuyet):
            loai.khi_tu_choi(db, loai.khoa_dong(db, sau), nguoi=None, y_kien="x", nhap={})


def test_buoc_dau_thieu_o_sua_luong_van_duyet_chi_buoc_cuoi_moi_doi(client):
    nguoi = _dung(client)
    ma = _phieu_cho("cap_nhat_ho_so", nguoi["tho_in"], changes={"bank_account": "0123456789"})
    with SessionLocal() as db:
        buoc = lambda i, sau, ai: {"id": i, "kind": "step", "next": sau, "title": i, "returnTo": "end",
                                   "who": [{"kind": "user", "userIds": [str(nguoi[ai])]}]}
        so_do = {"schema": 2, "nodes": [{"id": "start", "kind": "start", "next": "s1"},
                                        buoc("s1", "s2", "nhansu"), buoc("s2", "end", "totruong"),
                                        {"id": "end", "kind": "end"}]}
        luong_ban_dau.ghi_luong(db, "cap_nhat_ho_so",
                                chuan_hoa(so_do, dang_ky.lay("cap_nhat_ho_so").cac_truong()), ghi_de=True)
        db.commit()
    with SessionLocal() as db:
        may.mo_luot_ton_dong(db)

    def xem(ai: str) -> dict:
        r = client.get(f"/api/duyet/tasks/{_viec('cap_nhat_ho_so', ma, nguoi[ai])}", headers=_dang_nhap(client, ai))
        assert r.status_code == 200, r.text
        return r.json()

    def duyet(ai: str):
        return client.post(f"/api/duyet/tasks/{_viec('cap_nhat_ho_so', ma, nguoi[ai])}/approve", json={},
                           headers=_dang_nhap(client, ai))

    assert xem("nhansu")["approveWarning"] is None  # còn bước sau: lần duyệt này không làm phiếu xong
    assert duyet("nhansu").status_code == 200
    assert "Sửa lương" in xem("totruong")["approveWarning"]  # tổ trưởng cũng không có ô, biết trước khi bấm
    r = duyet("totruong")
    assert r.status_code == 403 and "Sửa lương" in r.text, r.text
    assert _trang_thai(ProfileUpdateRequest, ma) == "pending"


def test_duyet_gop_o_hop_thu_noi_truoc_phieu_thieu_o(client):
    nguoi = _dung(client)
    thuong = _phieu_cho("cap_nhat_ho_so", nguoi["tho_in"])
    so_tk = _phieu_cho("cap_nhat_ho_so", nguoi["tho_be"], changes={"bank_account": "0123456789"})
    _nang_cap()
    viec = [str(_viec("cap_nhat_ho_so", m, nguoi["nhansu"])) for m in (thuong, so_tk)]
    r = client.post("/api/hop-thu/xem-truoc-duyet", json={"taskIds": viec}, headers=_dang_nhap(client, "nhansu"))
    assert r.status_code == 200, r.text
    assert [(x["taskId"], "Sửa lương" in x["reason"]) for x in r.json()["blocked"]] == [(viec[1], True)]


def test_doc_mot_phieu_va_mot_de_nghi_cho_ngan_chi_tiet(client):
    nguoi = _dung(client)
    tu = _phieu_cho("tam_ung", nguoi["tho_in"])
    hs = _phieu_cho("cap_nhat_ho_so", nguoi["tho_in"], changes={"bank_account": "0123456789"})
    _nang_cap()

    def doc(duong: str, ai: str):
        return client.get(duong, headers=_dang_nhap(client, ai))

    for ai in ("giamdoc", "tho_in"):
        assert doc(f"/api/luong/advances/{tu}", ai).status_code == 200
    assert doc(f"/api/luong/advances/{tu}", "tho_be").status_code == 404
    assert doc(f"/api/employees/update-requests/{hs}", "tho_be").status_code == 404
    assert doc(f"/api/employees/update-requests/{hs}", "nhansu").json()["changes"]["bank_account"] == "••••"
    assert doc(f"/api/employees/update-requests/{hs}", "tho_in").json()["changes"]["bank_account"] == "0123456789"
    loai = dang_ky.lay("cap_nhat_ho_so")
    with SessionLocal() as db:
        obj = loai.doc_dong(db, hs)
        che = loai.tom_tat(db, obj, db.get(User, nguoi["nhansu"]))
        cua_minh = loai.tom_tat(db, obj, db.get(User, nguoi["tho_in"]))
    assert "Số đang che" in [f["label"] for f in che["facts"]]
    assert che["open"]["nav"] == "nhan-su" and cua_minh["open"]["nav"] == "ho-so-cua-toi"

    t = date.today()
    ds = doc(f"/api/luong/advances?year={t.year}&month=8", "giamdoc")
    ds = ds.json() if ds.status_code == 200 else ds.text
    assert ds["ids_cho_toi"] == [tu], ds


def test_duyet_de_nghi_doi_ngay_sinh_ghi_dung_kieu_ngay(client):
    nguoi = _dung(client)
    ma = _phieu_cho("cap_nhat_ho_so", nguoi["tho_in"], changes={"date_of_birth": "1991-06-02"})
    _nang_cap()
    r = client.post(f"/api/duyet/tasks/{_viec('cap_nhat_ho_so', ma, nguoi['giamdoc'])}/approve", json={},
                    headers=_dang_nhap(client, "giamdoc"))
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        nv = db.scalars(select(Employee).where(Employee.user_id == nguoi["tho_in"])).one()
        assert nv.date_of_birth == date(1991, 6, 2)


def test_chi_loai_duyet_moi_doi_trang_thai_tam_ung_va_ho_so():
    """Quét mã: ngoài `services/duyet/loai/`, không chỗ nào gán duyệt, từ chối hay hủy cho hai loại này.
    `paid` là của phiếu chi, `pending` là lúc lập: không phải quyết định duyệt."""
    app = Path(__file__).resolve().parents[2] / "app"
    cam = re.compile(r"status\s*=\s*\(?\s*(ADV_APPROVED|ADV_REJECTED|ADV_CANCELLED)\b")
    vi_pham = []
    for f in (app / "services" / "payroll_service.py", app / "routers" / "payroll.py"):
        for so, dong in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if cam.search(dong):
                vi_pham.append(f"{f.name}:{so}")
    ho_so = (app / "services" / "employee_service.py").read_text(encoding="utf-8")
    assert "update_update_request" not in ho_so
    assert vi_pham == []


@pytest.mark.parametrize("cach", ["mot", "tu_choi", "nhieu"])
def test_nguoi_luong_giao_viec_khong_can_o_duyet(client, cach):
    """Luồng do chủ dự án đặt: ai được giao thì quyết được, vai không tích ô duyệt cũng vậy."""
    nguoi = _dung(client)
    ma = _phieu_cho("tam_ung", nguoi["tho_in"])
    with SessionLocal() as db:
        so_do = {"schema": 2, "nodes": [
            {"id": "start", "kind": "start", "next": "s1"},
            {"id": "s1", "kind": "step", "next": "end", "title": "s1", "returnTo": "end",
             "who": [{"kind": "user", "userIds": [str(nguoi["tho_be"])]}]},
            {"id": "end", "kind": "end"}]}
        luong_ban_dau.ghi_luong(db, "tam_ung", chuan_hoa(so_do, dang_ky.lay("tam_ung").cac_truong()), ghi_de=True)
        db.commit()
    with SessionLocal() as db:
        may.mo_luot_ton_dong(db)
    h = _dang_nhap(client, "tho_be")
    if cach == "mot":
        r = client.post(f"/api/luong/advances/{ma}/approve", json={}, headers=h)
    elif cach == "tu_choi":
        r = client.post(f"/api/luong/advances/{ma}/reject", json={"note": "thiếu chứng từ"}, headers=h)
    else:
        r = client.post("/api/luong/advances/bulk-decision", json={"ids": [ma], "approve": True}, headers=h)
    assert r.status_code == 200, r.text
    assert _trang_thai(SalaryAdvance, ma) == ("rejected" if cach == "tu_choi" else "approved")


def test_nguoi_duoc_giao_chi_doc_duoc_phieu_minh_giu(client):
    """Vai không có ô duyệt: đọc đúng phiếu đang hoặc đã giữ, không đọc phiếu khác, danh sách không lộ ai."""
    nguoi = _dung(client)
    giu = _phieu_cho("tam_ung", nguoi["tho_in"])
    with SessionLocal() as db:
        so_do = {"schema": 2, "nodes": [
            {"id": "start", "kind": "start", "next": "s1"},
            {"id": "s1", "kind": "step", "next": "end", "title": "s1", "returnTo": "end",
             "who": [{"kind": "user", "userIds": [str(nguoi["tho_be"])]}]},
            {"id": "end", "kind": "end"}]}
        luong_ban_dau.ghi_luong(db, "tam_ung", chuan_hoa(so_do, dang_ky.lay("tam_ung").cac_truong()), ghi_de=True)
        db.commit()
    with SessionLocal() as db:
        may.mo_luot_ton_dong(db)
    khac = _phieu_cho("tam_ung", nguoi["tho_in"], thang=9)  # lập sau, chưa giao cho ai
    h = _dang_nhap(client, "tho_be")

    def doc(duong: str) -> int:
        return client.get(duong, headers=h).status_code

    assert doc(f"/api/luong/advances/{giu}") == 200
    assert doc(f"/api/luong/advances/{khac}") == 404
    ds = client.get("/api/luong/advances?year=2026&month=8", headers=h)  # vai nào cũng có Xem, phạm vi Của tôi
    assert ds.status_code != 200 or (ds.json()["items"], ds.json()["ids_loc"], ds.json()["tong_da_duyet"]) == ([], [], 0)
    r = client.post(f"/api/luong/advances/{giu}/approve", json={}, headers=h)
    assert r.status_code == 200, r.text
    assert doc(f"/api/luong/advances/{giu}") == 200  # đã giữ thì vẫn đọc lại được
    assert doc(f"/api/luong/advances/{khac}") == 404


def test_phieu_cho_toi_khong_theo_bo_loc(client):
    nguoi = _dung(client)
    tu = _phieu_cho("tam_ung", nguoi["tho_in"])
    _nang_cap()
    t = date.today()
    r = client.get(f"/api/luong/advances?year={t.year}&month=8&q=khong-co-ai-ten-nay",
                   headers=_dang_nhap(client, "giamdoc"))
    assert r.status_code == 200, r.text
    assert r.json()["items"] == [] and r.json()["ids_cho_toi"] == [tu]


def test_duyet_nhanh_o_hop_thu_noi_dung_cau_nhu_ngan(client):
    nguoi = _dung(client)
    ma = _phieu_cho("cap_nhat_ho_so", nguoi["tho_in"], changes={"bank_account": "0123456789"})
    _nang_cap()
    viec = str(_viec("cap_nhat_ho_so", ma, nguoi["nhansu"]))
    h = _dang_nhap(client, "nhansu")
    ngan = client.get(f"/api/duyet/tasks/{viec}", headers=h).json()["approveWarning"]
    r = client.post("/api/hop-thu/xem-truoc-duyet", json={"taskIds": [viec]}, headers=h)
    assert ngan and [x["reason"] for x in r.json()["blocked"]] == [ngan]


@pytest.mark.parametrize("quyet", ["approve", "reject"])
def test_quyet_xong_thi_tom_tat_ho_so_chi_ghi_gia_tri_de_nghi(client, quyet):
    nguoi = _dung(client)
    ma = _phieu_cho("cap_nhat_ho_so", nguoi["tho_in"], changes={"permanent_address": "12 Lê Lợi"})
    _nang_cap()
    viec = _viec("cap_nhat_ho_so", ma, nguoi["giamdoc"])
    h = _dang_nhap(client, "giamdoc")

    def dong() -> list[str]:
        r = client.get(f"/api/duyet/tasks/{viec}", headers=h)
        assert r.status_code == 200, r.text
        return [f["value"] for f in r.json()["summary"]["facts"]]

    assert "Trống thành 12 Lê Lợi" in dong()
    r = client.post(f"/api/duyet/tasks/{viec}/{quyet}", json={"comment": "sai giấy tờ"}, headers=h)
    assert r.status_code == 200, r.text
    assert dong() == ["12 Lê Lợi"]


def test_luong_dot_1_goi_dung_ten_o_moi_cho(client):
    """Cùng luồng Tạm ứng, nhưng phiếu mã L1- ở việc, tin, ngăn đều là "Lương đợt 1"; màn cấu hình kể cả hai."""
    nguoi = _dung(client)
    _nang_cap()
    with SessionLocal() as db:
        nv = db.scalars(select(Employee).where(Employee.user_id == nguoi["tho_in"])).one()
        rows = [SalaryAdvance(code=ma, employee_id=nv.id, period_year=2026, period_month=8,
                              advance_date=date(2026, 8, 10), amount=700_000, status="pending", kind=loai,
                              created_by=nguoi["tho_in"])
                for ma, loai in (("L1-F2-1", "luong_dot_1"), ("TU-F2-1", "tam_ung"))]
        db.add_all(rows)
        db.commit()
        may.gui_nhieu(db, "tam_ung", [rows[0].id], actor=db.get(User, nguoi["tho_in"]))
        may.gui_nhieu(db, "tam_ung", [rows[1].id], actor=db.get(User, nguoi["tho_in"]))
        db.commit()
    h, h_lap = _dang_nhap(client, "giamdoc"), _dang_nhap(client, "tho_in")
    dung = {"L1-F2-1": "Lương đợt 1", "TU-F2-1": "Tạm ứng"}

    hop = client.get("/api/hop-thu", headers=h).json()
    viec = {d["number"]: d for d in hop["items"] if d["kind"] == "task"}
    assert {k: v["typeTitle"] for k, v in viec.items()} == dung
    assert viec["L1-F2-1"]["title"] == "Lương đợt 1 L1-F2-1 chờ bạn duyệt"
    assert "Tạm ứng, lương đợt 1" in [t["title"] for t in hop["types"]]
    chuong = [d["cau"] for d in client.get("/api/module-notifications/chuong", headers=h).json()["dong"]]
    assert len(chuong) == 2 and any("Lương đợt 1 L1-F2-1" in c for c in chuong), chuong

    chi_tiet = client.get(f"/api/duyet/tasks/{viec['L1-F2-1']['taskId']}", headers=h).json()
    assert chi_tiet["typeTitle"] == chi_tiet["summary"]["title"] == "Lương đợt 1"
    assert {"label": "Loại", "value": "Lương đợt 1"} in chi_tiet["summary"]["facts"]
    tim = client.get("/api/hop-thu/duyet", params={"q": "lương đợt"}, headers=h).json()["items"]
    assert [d["number"] for d in tim] == ["L1-F2-1"]

    for d in viec.values():
        assert client.post(f"/api/duyet/tasks/{d['taskId']}/approve", json={}, headers=h).status_code == 200
    tin = client.get("/api/hop-thu", headers=h_lap).json()["items"]
    assert sorted(d["title"].split(" đã")[0] for d in tin) == sorted(f"{v} {k}" for k, v in dung.items()), tin


def test_duyet_nhanh_noi_truoc_ky_luong_da_khoa(client):
    """Nút Duyệt trên dòng danh sách hỏi trước: kỳ khóa thì máy chủ sẽ từ chối, gõ gì cũng vậy."""
    nguoi = _dung(client)
    ma = _phieu_cho("tam_ung", nguoi["tho_in"], thang=7)
    _nang_cap()
    viec = str(_viec("tam_ung", ma, nguoi["totruong"]))
    _khoa_ky(7)
    r = client.post("/api/hop-thu/xem-truoc-duyet", json={"taskIds": [viec]}, headers=_dang_nhap(client, "totruong"))
    [vuong] = r.json()["blocked"]
    assert vuong["input"] is False and "đã khoá" in vuong["reason"], vuong
