"""Đơn nhân sự đi qua bộ máy duyệt: một cửa đổi trạng thái, số công / phép ra như trước, chốt lúc duyệt."""
from __future__ import annotations

import ast
import pathlib
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import event, func, select

from app.db import SessionLocal
from app.models.attendance import APERIOD_LOCKED, AttendancePeriod
from app.models.audit import AuditLog
from app.models.duyet import DuyetLuot, DuyetViec
from app.models.leave import LeaveRequest
from app.models.overtime import OvertimeRequest
from app.models.user import User
from app.repositories.attendance_repo import AttendanceRepository
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.calendar_repo import CalendarRepository
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.late_early_repo import LateEarlyRepository
from app.repositories.leave_repo import LeaveRepository
from app.repositories.overtime_repo import OvertimeRepository
from app.repositories.yeu_cau_huy_repo import YeuCauHuyRepository
from app.services.attendance_service import AttendanceService
from app.services.calendar_service import CalendarService
from app.services.duyet import dang_ky, may
from tests.duyet.luong_nhan_su import gui_don
from tests.test_leaves_api import _admin_token, _h, _link_admin_employee, _make_type

APP = pathlib.Path(__file__).resolve().parents[2] / "app"
NAM_LOAI = ("nghi_phep", "huy_nghi_phep", "tang_ca", "huy_tang_ca", "di_muon")
# Thứ Hai tới Thứ Năm trong tương lai (ngày làm việc, xin hủy được).
THU_HAI, THU_BA, THU_TU = date(2027, 3, 1), date(2027, 3, 2), date(2027, 3, 3)


@pytest.fixture
def luong_don_nhan_su() -> bool:
    return True


def _db(ham):
    db = SessionLocal()
    try:
        return ham(db)
    finally:
        db.close()


def _luot(khoa: str, ban_ghi_id: int) -> list[str]:
    return _db(lambda db: [x.trang_thai for x in db.scalars(
        select(DuyetLuot).where(DuyetLuot.loai == khoa, DuyetLuot.ban_ghi_id == ban_ghi_id)
        .order_by(DuyetLuot.vong))])


def _nv(client, token, ten: str) -> int:
    from tests.test_duyet_dung_pham_vi_api import _emp

    return _emp(client, token, name=ten, dept="Sản xuất")


def _don_nghi(client, token, loai: int, ngay: date) -> dict:
    body = {"leave_type_id": loai, "start_date": ngay.isoformat(), "end_date": ngay.isoformat()}
    r = client.post("/api/leaves", json=body, headers=_h(token))
    assert r.status_code == 201, r.text
    return r.json()


def test_chi_cac_loai_duyet_moi_doi_trang_thai_duyet():
    """Quét mã: ngoài `services/duyet/loai/`, không chỗ nào gán `approved` / `rejected` cho đơn."""
    cam = {"STATUS_APPROVED", "STATUS_REJECTED", "TT_DONG_Y", "TT_GIU_NGUYEN"}
    tep = [APP / "services" / f"{x}_service.py" for x in ("leave", "overtime", "late_early")]
    tep += [APP / "routers" / f"{x}.py" for x in ("leaves", "overtime", "late_early")]
    vi_pham = []
    for f in tep:
        for ham in [n for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))) if isinstance(n, ast.FunctionDef)]:
            # Hủy thẳng đơn đã duyệt ghi một dòng "đã đồng ý hủy" để giữ lý do: không phải duyệt.
            if ham.name == "cancel":
                continue
            for n in ast.walk(ham):
                if not isinstance(n, ast.Call):
                    continue
                for kw in n.keywords:
                    if kw.arg in ("status", "trang_thai") and any(
                            isinstance(x, ast.Name) and x.id in cam for x in ast.walk(kw.value)):
                        # Đếm và lọc danh sách truyền `status=` để ĐỌC, không phải ghi.
                        ten = n.func.attr if isinstance(n.func, ast.Attribute) else ""
                        if ten.startswith(("create", "update")):
                            vi_pham.append(f"{f.name}:{n.lineno}")
    assert vi_pham == []


def test_nam_loai_co_du_phan(client):
    token = _admin_token(client)
    loai_nghi = _make_type(client, token)
    eid = _link_admin_employee(client, token)
    np = _don_nghi(client, token, loai_nghi, THU_HAI)["id"]
    tc = client.post("/api/overtime/me", json={"work_date": THU_BA.isoformat(), "from_minute": 1080,
                                              "to_minute": 1200, "reason": "gấp"}, headers=_h(token)).json()["id"]
    dm = client.post("/api/late-early/me", json={"work_date": THU_TU.isoformat(), "from_minute": 480,
                                                "to_minute": 510, "reason": "kẹt xe"}, headers=_h(token))
    assert dm.status_code == 201, dm.text
    ma = {"nghi_phep": np, "tang_ca": tc, "di_muon": dm.json()["id"]}

    def kiem(db):
        admin = db.scalars(select(User).where(User.username == "admin")).one()
        for khoa, i in ma.items():
            loai = dang_ky.lay(khoa)
            obj = loai.doc_dong(db, i)
            assert loai.doc_nhieu(db, [i])[i].dung_ten_id == admin.id
            assert loai.xem_duoc_nhieu(db, admin, [i, 999999]) == {i}
            assert loai.lap_duoc(db, admin)
            tom = loai.tom_tat(db, obj, admin)
            assert tom["party"] and tom["facts"] and tom["open"]["nav"]
            assert set(loai.doc(db, obj).gia_tri) == {t.ten for t in loai.truong}
            assert loai.mau_thu(db, 5)[0]["id"] == str(i)
        for khoa in NAM_LOAI:
            assert dang_ky.lay(khoa).trang_thai()["states"]
    _db(kiem)
    assert eid


def test_doc_theo_lo_va_mo_dung_don(client):
    """Đọc cả lô không tăng số câu SQL theo số đơn; "Mở chứng từ" dẫn tới đúng đơn (xin hủy: đơn gốc)."""
    token = _admin_token(client)
    loai_nghi = _make_type(client, token)
    eid = _link_admin_employee(client, token)

    def dung(db):
        nghi, ot = LeaveRepository(db), OvertimeRepository(db)
        yc = YeuCauHuyRepository(db)
        ma = {"nghi_phep": [], "huy_nghi_phep": [], "tang_ca": [], "huy_tang_ca": []}
        for i in range(4):
            ngay = date(2027, 3, 8 + i)
            don = nghi.create_request(employee_id=eid, leave_type_id=loai_nghi, start_date=ngay,
                                      end_date=ngay, days=1, status="approved")
            phieu = ot.create_request(employee_id=eid, work_date=ngay, from_minute=1080, to_minute=1200,
                                      status="approved")
            ma["nghi_phep"].append(don.id)
            ma["tang_ca"].append(phieu.id)
            ma["huy_nghi_phep"].append(yc.create(loai="nghi_phep", request_id=don.id, employee_id=eid,
                                                 ly_do="đổi lịch", trang_thai="cho").id)
            ma["huy_tang_ca"].append(yc.create(loai="tang_ca", request_id=phieu.id, employee_id=eid,
                                               ly_do="đổi lịch", trang_thai="cho").id)
        return ma
    ma = _db(dung)

    def dem(khoa, ids) -> int:
        cau = []

        def nghe(*a):
            cau.append(a[2])

        def doc(db):
            event.listen(db.get_bind(), "before_cursor_execute", nghe)
            try:
                assert len(dang_ky.lay(khoa).doc_nhieu(db, ids)) == len(ids)
            finally:
                event.remove(db.get_bind(), "before_cursor_execute", nghe)
        _db(doc)
        return len(cau)

    for khoa, ids in ma.items():
        assert dem(khoa, ids) == dem(khoa, ids[:1]), khoa

    def mo(db):
        admin = db.scalars(select(User).where(User.username == "admin")).one()
        for khoa, goc in (("nghi_phep", "nghi_phep"), ("huy_nghi_phep", "nghi_phep"),
                          ("tang_ca", "tang_ca"), ("huy_tang_ca", "tang_ca")):
            loai = dang_ky.lay(khoa)
            dich = loai.tom_tat(db, loai.doc_dong(db, ma[khoa][2]), admin)["open"]
            assert dich["params"] == {"openDonId": ma[goc][2]}, khoa
    _db(mo)


def test_huy_va_sua_dong_luot_cu(client):
    token = _admin_token(client)
    _link_admin_employee(client, token)
    than = {"work_date": THU_BA.isoformat(), "from_minute": 1080, "to_minute": 1200, "reason": "gấp"}
    rid = client.post("/api/overtime/me", json=than, headers=_h(token)).json()["id"]
    assert _luot("tang_ca", rid) == ["running"]

    r = client.put(f"/api/overtime/{rid}", json={**than, "to_minute": 1260}, headers=_h(token))
    assert r.status_code == 200 and r.json()["status"] == "pending", r.text
    assert _luot("tang_ca", rid) == ["cancelled", "running"]

    assert client.post(f"/api/overtime/{rid}/cancel", headers=_h(token)).status_code == 200
    assert _luot("tang_ca", rid) == ["cancelled", "cancelled"]
    assert _db(lambda db: db.scalars(select(DuyetViec).where(DuyetViec.trang_thai == "pending")).all()) == []


def test_ky_cong_chot_luc_dang_cho_thi_duyet_bi_chan_don_giu_nguyen(client):
    token = _admin_token(client)
    loai = _make_type(client, token)
    _link_admin_employee(client, token)
    rid = _don_nghi(client, token, loai, THU_HAI)["id"]

    def chot(db):
        db.add(AttendancePeriod(year=THU_HAI.year, month=THU_HAI.month, status=APERIOD_LOCKED))
        db.commit()
    _db(chot)

    r = client.post(f"/api/leaves/{rid}/approve", json={}, headers=_h(token))
    assert r.status_code == 400 and "đã chốt" in r.json()["detail"], r.text
    assert _db(lambda db: db.get(LeaveRequest, rid).status) == "pending"
    assert _luot("nghi_phep", rid) == ["running"]
    assert _db(lambda db: len(db.scalars(select(DuyetViec).where(
        DuyetViec.loai == "nghi_phep", DuyetViec.trang_thai == "pending")).all())) > 0


def test_duyet_o_hop_thu_cung_doi_don_va_nguoi_sau_khong_duyet_lai(client):
    token = _admin_token(client)
    loai = _make_type(client, token)
    _link_admin_employee(client, token)
    rid = _don_nghi(client, token, loai, THU_HAI)["id"]
    viec = _db(lambda db: {v.nguoi_id: v.id for v in db.scalars(select(DuyetViec).where(
        DuyetViec.loai == "nghi_phep", DuyetViec.trang_thai == "pending"))})
    admin = _db(lambda db: db.scalars(select(User.id).where(User.username == "admin")).one())

    r = client.post(f"/api/duyet/tasks/{viec[admin]}/approve", json={}, headers=_h(token))
    assert r.status_code == 200, r.text
    assert _db(lambda db: db.get(LeaveRequest, rid).status) == "approved"
    assert _db(lambda db: db.get(LeaveRequest, rid).decided_by) == admin
    # Đơn đã xong: nút cũ trên màn đơn không duyệt lần hai.
    assert client.post(f"/api/leaves/{rid}/approve", json={}, headers=_h(token)).status_code == 400


def _cong(db, eid: int) -> dict:
    """Số công / tăng ca / miễn phạt mà bảng lương đọc cho một người, tháng 3/2027."""
    svc = AttendanceService(
        AttendanceRepository(db), EmployeeRepository(db), AuditLogRepository(db),
        leaves=LeaveRepository(db), overtime=OvertimeRepository(db), late_early=LateEarlyRepository(db),
        calendar=CalendarService(CalendarRepository(db), AuditLogRepository(db)))
    return svc.metrics_map(THU_HAI.year, THU_HAI.month).get(eid, {})


@pytest.mark.parametrize("loai_don", ["nghi_phep", "tang_ca"])
def test_so_cong_va_phep_ra_nhu_ghi_thang_truoc_day(client, loai_don):
    """Hai người giống hệt nhau: một đơn duyệt qua bộ máy, một đơn ghi thẳng cột như `_decide` cũ."""
    token = _admin_token(client)
    loai = _make_type(client, token)
    moi, cu = _nv(client, token, "Duyệt qua luồng"), _nv(client, token, "Ghi thẳng như cũ")
    admin = _db(lambda db: db.scalars(select(User.id).where(User.username == "admin")).one())

    if loai_don == "nghi_phep":
        # Màn đơn nghỉ không lập hộ: ghi đơn chờ cho người này rồi gửi duyệt như đơn tự lập.
        rid = _db(lambda db: LeaveRepository(db).create_request(
            employee_id=moi, leave_type_id=loai, start_date=THU_HAI, end_date=THU_HAI, days=1,
            status="pending", created_by=None).id)
        gui_don("nghi_phep", rid)
        assert client.post(f"/api/leaves/{rid}/approve", json={}, headers=_h(token)).status_code == 200
        dong = LeaveRequest(employee_id=cu, leave_type_id=loai, start_date=THU_HAI, end_date=THU_HAI, days=1)
    else:
        r = client.post("/api/overtime", json={"employee_id": moi, "work_date": THU_HAI.isoformat(),
                                              "from_minute": 1080, "to_minute": 1200}, headers=_h(token))
        assert r.status_code == 201 and r.json()["status"] == "approved", r.text
        dong = OvertimeRequest(employee_id=cu, work_date=THU_HAI, from_minute=1080, to_minute=1200)

    def ghi_thang(db):
        dong.status, dong.decided_by, dong.decided_at = "approved", admin, datetime.now(timezone.utc)
        db.add(dong)
        db.commit()
    _db(ghi_thang)

    assert _db(lambda db: _cong(db, moi)) == _db(lambda db: _cong(db, cu))
    if loai_don == "nghi_phep":
        def phep(db, eid):
            return sum(x.days for x in LeaveRepository(db).list_for_quota(eid, loai, THU_HAI.year))
        assert _db(lambda db: phep(db, moi)) == _db(lambda db: phep(db, cu)) == 1


def test_doc_mot_don_theo_quyen(client):
    """Ngăn chi tiết đọc một đơn: người trong phạm vi đọc được, đơn không có thì 404."""
    token = _admin_token(client)
    h = {"Authorization": f"Bearer {token}"}
    loai = _make_type(client, token)
    eid = _link_admin_employee(client, token)

    def dung(db):
        ngay = date(2027, 4, 5)
        a = LeaveRepository(db).create_request(employee_id=eid, leave_type_id=loai, start_date=ngay,
                                               end_date=ngay, days=1, status="approved")
        b = OvertimeRepository(db).create_request(employee_id=eid, work_date=ngay, from_minute=1080,
                                                  to_minute=1200, status="approved")
        c = LateEarlyRepository(db).create_request(employee_id=eid, work_date=ngay, from_minute=480,
                                                   to_minute=540, status="approved")
        return a.id, b.id, c.id
    for duong, ma in zip(("leaves", "overtime", "late-early"), _db(dung)):
        r = client.get(f"/api/{duong}/{ma}", headers=h)
        assert r.status_code == 200 and r.json()["id"] == ma, r.text
        assert client.get(f"/api/{duong}/999999", headers=h).status_code == 404
    assert client.get("/api/leaves/me", headers=h).status_code == 200



@pytest.mark.parametrize("khoa", NAM_LOAI)
def test_duyet_tu_choi_rut_ghi_dung_ma_nhat_ky(client, khoa):
    """Mã nhật ký của duyệt, từ chối, rút giữ nguyên như trước khi đơn đi qua bộ máy duyệt."""
    token = _admin_token(client)
    loai_nghi = _make_type(client, token)
    eid = _link_admin_employee(client, token)
    xin_huy = khoa.startswith("huy_")
    goc = khoa.removeprefix("huy_")
    ten = {"nghi_phep": "leave", "tang_ca": "overtime", "di_muon": "late_early"}[goc]

    def tao(db, i: int) -> int:
        ngay = date(2027, 4, 5 + i)
        trang = "approved" if xin_huy else "pending"
        if goc == "nghi_phep":
            don = LeaveRepository(db).create_request(employee_id=eid, leave_type_id=loai_nghi, start_date=ngay,
                                                     end_date=ngay, days=1, status=trang)
        elif goc == "tang_ca":
            don = OvertimeRepository(db).create_request(employee_id=eid, work_date=ngay, from_minute=1080,
                                                        to_minute=1200, status=trang)
        else:
            don = LateEarlyRepository(db).create_request(employee_id=eid, work_date=ngay, from_minute=480,
                                                         to_minute=510, status=trang)
        if not xin_huy:
            return don.id
        return YeuCauHuyRepository(db).create(loai=goc, request_id=don.id, employee_id=eid, ly_do="đổi lịch",
                                              trang_thai="cho").id

    ma = [_db(lambda db, i=i: tao(db, i)) for i in range(3)]
    for i in ma:
        gui_don(khoa, i)

    def quyet(db, i: int, duyet: bool):
        admin = db.scalars(select(User).where(User.username == "admin")).one()
        may.quyet(db, may.viec_cua(db, khoa, [i], admin.id)[i], actor=admin, duyet=duyet, y_kien="được")
        db.commit()

    def ma_moi(lam) -> set[str]:
        cu = _db(lambda db: db.scalar(select(func.max(AuditLog.id))) or 0)
        lam()
        return _db(lambda db: set(db.scalars(select(AuditLog.action).where(AuditLog.id > cu))))

    def rut():
        r = client.post(f"/api/duyet/documents/{khoa}/{ma[2]}/withdraw", json={}, headers=_h(token))
        assert r.status_code < 300, r.text

    dau = f"{ten}_cancel_request" if xin_huy else ten
    assert ma_moi(lambda: _db(lambda db: quyet(db, ma[0], True))) == {f"{dau}_approved"}
    assert ma_moi(lambda: _db(lambda db: quyet(db, ma[1], False))) == {f"{dau}_rejected"}
    assert ma_moi(rut) == {f"{dau}_withdrawn" if xin_huy else f"{dau}_cancelled"}


def test_xem_truoc_khai_ho_theo_nguoi_duoc_khai(client):
    """Người khai hộ có tên ở bước duyệt thì không còn ai phải hỏi; loại ngày tăng ca do máy chủ tính."""
    token = _admin_token(client)
    eid = _nv(client, token, "Thợ Ba")

    def hoi(than):
        return client.post("/api/duyet/route/preview", json=than, headers=_h(token))

    r = hoi({"type": "tang_ca", "values": {"so_gio": 2, "ngay_cong": "2027-03-07"}, "employeeId": eid})
    assert r.status_code == 200, r.text
    buoc = r.json()["approval"]["steps"]
    assert [(b["status"], b["reason"]) for b in buoc] == [("skipped", "onBehalf")]

    r = hoi({"type": "tang_ca", "values": {"so_gio": 2, "ngay_cong": "2027-03-07"}})
    assert r.json()["approval"]["steps"][0]["status"] == "waiting"

    assert hoi({"type": "tang_ca", "values": {}, "employeeId": 999999}).status_code == 404
    assert hoi({"type": "nghi_phep", "values": {}, "employeeId": eid}).status_code == 404
