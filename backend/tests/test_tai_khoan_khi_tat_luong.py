"""Phân hệ lương tắt (In Hà Phương): ô Xem lương, Sửa lương của Hồ sơ nhân sự bị ẩn, nên tài khoản ngân hàng
đi theo ô Thao tác (sửa thẳng) và theo Quy trình duyệt (đề nghị). Lương bật thì giữ nguyên."""
import pytest

from app.config import settings
from app.db import SessionLocal
from app.models.duyet import DuyetLuot, DuyetViec
from app.models.employee import Employee
from app.models.profile_request import ProfileUpdateRequest
from app.models.role import SCOPE_ALL
from app.models.user import User
from app.services.duyet.loai.cap_nhat_ho_so import LOAI
from app.services.duyet.chung import bay_gio

from .thong_bao_helpers import admin, dang_nhap, tao_nguoi

THAO_TAC = dict(can_read=True, can_create=True, can_update=True, scope=SCOPE_ALL)


def _nhan_vien(client) -> int:
    uid = tao_nguoi("tk_hcns", {"nhan_su": THAO_TAC}, phong="Phòng thử tài khoản")
    with SessionLocal() as db:
        nv = Employee(code="NV-TK", full_name="Người thử", department_id=db.get(User, uid).department_id,
                      bank_account="111", bank_name="Ngân hàng cũ",
                      status="active")
        db.add(nv)
        db.commit()
        return nv.id


def _tai_khoan(nv: int) -> tuple:
    with SessionLocal() as db:
        o = db.get(Employee, nv)
        return o.bank_account, o.bank_name, o.pit_tax_code


@pytest.mark.parametrize("tat, sau", [("luong", ("222", "Ngân hàng cũ", None)), ("", ("111", "Ngân hàng cũ", None))])
def test_sua_thang_tai_khoan(client, monkeypatch, tat, sau):
    monkeypatch.setattr(settings, "phan_he_tat", tat)
    admin(client)
    nv = _nhan_vien(client)
    # Ô trống là "không thấy nên không đổi"; mã số thuế không phải tài khoản nên vẫn khóa.
    r = client.put(f"/api/employees/{nv}", headers=dang_nhap(client, "tk_hcns"),
                   json={"full_name": "Người thử", "bank_account": "222", "bank_name": "" if tat else "Mới", "pit_tax_code": "999"})
    assert r.status_code == 200, r.text
    assert _tai_khoan(nv) == sau


@pytest.mark.parametrize("tat, chan", [("luong", False), ("", True)])
def test_duyet_de_nghi_doi_tai_khoan(client, monkeypatch, tat, chan):
    monkeypatch.setattr(settings, "phan_he_tat", tat)
    admin(client)
    nv = _nhan_vien(client)
    with SessionLocal() as db:
        yc = ProfileUpdateRequest(employee_id=nv, changes={"bank_account": "333"})
        nguoi = db.query(User).filter_by(username="tk_hcns").one()
        assert bool(LOAI.canh_bao_duyet(db, yc, nguoi)) is chan


@pytest.mark.parametrize("tat, ma", [("luong", 200), ("", 404)])
def test_cua_go_tai_khoan_moi(client, monkeypatch, tat, ma):
    monkeypatch.setattr(settings, "phan_he_tat", tat)
    admin(client)
    nv = _nhan_vien(client)
    h = dang_nhap(client, "tk_hcns")
    if tat:  # chỉ có ô Xem thì không gõ được
        tao_nguoi("tk_xem", {"nhan_su": dict(can_read=True, scope=SCOPE_ALL)}, phong="Phòng thử tài khoản")
        chi_xem = dang_nhap(client, "tk_xem")
        assert client.put(f"/api/employees/{nv}/tai-khoan", headers=chi_xem,
                          json={"bank_account": "9"}).status_code == 403
        h = dang_nhap(client, "tk_hcns")
    r = client.get(f"/api/employees/{nv}/tai-khoan", headers=h)
    assert r.status_code == ma, r.text
    r = client.put(f"/api/employees/{nv}/tai-khoan", headers=h, json={"bank_account": " 222 ", "bank_name": "   "})
    assert r.status_code == ma, r.text
    if ma == 200:
        assert r.json() == {"co_so_tai_khoan": True, "co_ngan_hang": True}
        assert _tai_khoan(nv)[:2] == ("222", "Ngân hàng cũ")
    else:
        assert _tai_khoan(nv)[:2] == ("111", "Ngân hàng cũ")


@pytest.mark.parametrize("tat", ["luong", ""])
def test_chi_nguoi_dang_giu_viec_thay_so_moi(client, monkeypatch, tat):
    monkeypatch.setattr(settings, "phan_he_tat", tat)
    admin(client)
    nv = _nhan_vien(client)
    xem = dict(can_read=True, can_update=True, scope=SCOPE_ALL)
    ids = {ten: tao_nguoi(ten, {"nhan_su": xem}, phong="Phòng thử tài khoản")
           for ten in ("tk_giu", "tk_uy_quyen", "tk_het_giu", "tk_hoi", "tk_ngoai")}
    with SessionLocal() as db:
        yc = ProfileUpdateRequest(employee_id=nv, changes={"bank_account": "333"})
        db.add(yc)
        db.commit()
        luot = DuyetLuot(loai=LOAI.khoa, ban_ghi_id=yc.id, so="HS-T", vong=1, trang_thai="running",
                         anh_chup={"levels": []}, nguoi_gui_id=ids["tk_ngoai"], gui_luc=bay_gio())
        db.add(luot)
        db.flush()
        for ten, kieu, trang_thai, tu in (("tk_giu", "original", "pending", None),
                                          ("tk_uy_quyen", "original", "pending", "tk_het_giu"),
                                          ("tk_het_giu", "original", "transferred", None),
                                          ("tk_hoi", "consult", "pending", None)):
            db.add(DuyetViec(luot_id=luot.id, loai=LOAI.khoa, ban_ghi_id=yc.id, buoc=0, lan=1,
                             nguoi_id=ids[ten], kieu=kieu, trang_thai=trang_thai,
                             uy_quyen_tu_id=ids[tu] if tu else None, tao_luc=bay_gio()))
        db.commit()
        ma = yc.id

    for ten in ids:
        thay = bool(tat) and ten in ("tk_giu", "tk_uy_quyen")
        with SessionLocal() as db:
            the = LOAI.tom_tat(db, db.get(ProfileUpdateRequest, ma), db.get(User, ids[ten]))
        dong = {f["label"]: f["value"] for f in the["facts"]}
        assert dong["Số tài khoản"] == ("•••• thành 333" if thay else "•••• thành ••••"), ten
        assert "111" not in str(the)
        r = client.get(f"/api/employees/update-requests/{ma}", headers=dang_nhap(client, ten))
        if tat:  # bản bật lương không cấp ô Xem lương cho các vai này nên cũng che
            assert r.status_code in (200, 404), r.text
        if r.status_code == 200:
            assert r.json()["changes"]["bank_account"] == ("333" if thay else "••••"), ten
            assert r.json()["current"]["bank_account"] == "••••"
    ds = client.get("/api/employees/update-requests", headers=dang_nhap(client, "tk_giu")).json()
    assert [x["changes"]["bank_account"] for x in ds["items"]] == ["••••"]


@pytest.mark.parametrize("cu, dong_che", [(None, None), ("111", "Số tài khoản đang có được che.")])
def test_chi_bao_dang_che_khi_co_so_bi_che(client, monkeypatch, cu, dong_che):
    monkeypatch.setattr(settings, "phan_he_tat", "luong")
    admin(client)
    nv = _nhan_vien(client)
    uid = tao_nguoi("tk_giu", {"nhan_su": THAO_TAC}, phong="Phòng thử tài khoản")
    with SessionLocal() as db:
        db.get(Employee, nv).bank_account = cu
        yc = ProfileUpdateRequest(employee_id=nv, changes={"bank_account": "333"})
        db.add(yc)
        db.commit()
        luot = DuyetLuot(loai=LOAI.khoa, ban_ghi_id=yc.id, so="HS-T", vong=1, trang_thai="running",
                         anh_chup={"levels": []}, nguoi_gui_id=uid, gui_luc=bay_gio())
        db.add(luot)
        db.flush()
        db.add(DuyetViec(luot_id=luot.id, loai=LOAI.khoa, ban_ghi_id=yc.id, buoc=0, lan=1,
                         nguoi_id=uid, kieu="original", trang_thai="pending", tao_luc=bay_gio()))
        db.commit()
        the = LOAI.tom_tat(db, db.get(ProfileUpdateRequest, yc.id), db.get(User, uid))
    assert {f["label"]: f["value"] for f in the["facts"]}.get("Số đang che") == dong_che
