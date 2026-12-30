"""Ghi sản lượng và lỗi TỪNG NGƯỜI ở màn Sản xuất tại xưởng (17/12/2026, chỉ In Hà Phương: bật cả
`san_xuat_tai_xuong` lẫn `san_luong_tung_nguoi`). Soi tầng service."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.config import settings
from app.models.department import Department
from app.models.employee import (
    STATUS_ACTIVE, STATUS_ON_LEAVE, STATUS_RESIGNED, STATUS_SUSPENDED, EmployeeEvent,
)
from app.models.leave import STATUS_APPROVED, LeaveRequest
from app.models.san_xuat import CV_DANG_CHAY, CV_HOAN_THANH, CV_PHAT_HANH
from app.models.san_xuat_san_luong import SanXuatBanGiao, SanXuatBatch, SanXuatBatchNguoi
from app.services.gio_xuong import ve_gio_xuong
from app.services.san_xuat import board, san_luong, thuc_thi
from app.services.san_xuat.nguoi_trong_me import nguoi_theo_me
from tests.test_san_xuat_thuc_thi import (  # noqa: F401
    _cvs,
    _emp,
    _phat_hanh_vao_to,
    _to_khoan,
    admin,
    customer,
    db,
    lsx_svc,
    orders,
)
from tests.test_san_xuat_xuong import _mot_cv, _nguoi


def _chi_tiet(db, user, cv) -> dict:
    from app.repositories.rbac_repo import RoleRepository
    from app.services.rbac_service import AuthorizationService

    return board.chi_tiet_cong_viec(db, user, AuthorizationService(RoleRepository(db)), cong_viec_id=cv.id)


def _co(monkeypatch, bat: str):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", bat)


@pytest.fixture
def hai_co(monkeypatch):
    _co(monkeypatch, "san_xuat_tai_xuong,san_luong_tung_nguoi")


def _hom_nay() -> date:
    return ve_gio_xuong(thuc_thi._moc()).date()


def _canh(db, orders, lsx_svc, admin, customer, ma="TO-TN", tran=None):
    """Tổ (A, B) + tổ con (C) + tổ khác (D) + một việc đang chạy + kế toán chỉ có Ghi sản lượng."""
    to, cv = _mot_cv(db, orders, lsx_svc, admin, customer, ma=ma)
    cv.trang_thai = CV_DANG_CHAY
    cv.don_vi_ra = cv.don_vi_vao = "tờ"
    cv.so_luong_vao = tran
    cv.he_so_quy_doi = 1
    con = Department(name=f"Nhóm con {ma}", code=f"{ma}-C", la_san_xuat=True, parent_id=to.id)
    khac = Department(name=f"Tổ khác {ma}", code=f"{ma}-K", la_san_xuat=True)
    db.add_all([con, khac])
    db.flush()
    a = _emp(db, to, f"{ma}-A", ten="Nguyễn Văn An")
    b = _emp(db, to, f"{ma}-B", ten="Trần Thị Bình")
    c = _emp(db, con, f"{ma}-C", ten="Lê Văn Cường")
    d = _emp(db, khac, f"{ma}-D", ten="Đỗ Thị Dung")
    db.commit()
    ke_toan = _nguoi(db, f"kt_{ma}", can_record_output=True)
    return to, cv, ke_toan, a, b, c, d


def _ghi(db, ke_toan, cv, so: dict, *, hong_ds: dict | None = None, **kw):
    """`so` = {emp_id: (tot, hong)}; tot/hong của lần ghi = tổng. Ghi đè bằng kw."""
    tot = {e: v[0] for e, v in so.items()}
    hg = hong_ds if hong_ds is not None else {e: v[1] for e, v in so.items()}
    body = dict(tot=sum(tot.values()), hong=sum(hg.values()), so_luong_nguoi=tot, hong_nguoi=hg,
                tu_giao=False)
    body.update(kw)
    body.setdefault("tong", body["tot"] + body["hong"])
    return san_luong.tao_batch(db, user=ke_toan, cong_viec_id=cv.id, **body)


def _so_dong(db, batch_id) -> dict:
    return {
        r.employee_id: (float(r.so_luong), float(r.hong) if r.hong is not None else None, r.la_ho_tro)
        for r in db.query(SanXuatBatchNguoi).filter_by(batch_id=batch_id)
    }


def _so_lan(db, cv) -> int:
    return db.query(SanXuatBatch).filter_by(cong_viec_id=cv.id).count()


# --- Cửa ghi ----------------------------------------------------------------------------------
def test_ghi_hai_nguoi_luu_du_va_doc_lai(db, orders, lsx_svc, admin, customer, hai_co):
    _to, cv, kt, a, b, _c, _d = _canh(db, orders, lsx_svc, admin, customer)
    r = _ghi(db, kt, cv, {a.id: (400, 5), b.id: (350, 12)})
    me = db.get(SanXuatBatch, r["batch_id"])
    assert (float(me.tot), float(me.hong), float(me.tong)) == (750, 17, 767)
    assert _so_dong(db, me.id) == {a.id: (400, 5, False), b.id: (350, 12, False)}

    ds = {n["employee_id"]: n for n in nguoi_theo_me(db, [me.id])[me.id]}
    assert (ds[a.id]["so_luong"], ds[a.id]["hong"], ds[a.id]["ma"]) == (400, 5, a.code)
    ct = _chi_tiet(db, kt, cv)
    nguoi = {n["employee_id"]: n for x in ct["san_luong"]["batches"] if x["id"] == me.id for n in x["nguoi_tham_gia"]}
    assert (nguoi[b.id]["so_luong"], nguoi[b.id]["hong"], nguoi[b.id]["ma"]) == (350, 12, b.code)


@pytest.mark.parametrize("so,sua,cau", [
    ({"a": (400, 5), "b": (350, 12)}, {"tot": 700}, "Số tốt phải bằng tổng số của từng người."),
    ({"a": (400, 5), "b": (350, 12)}, {"hong": 10}, "Số hỏng phải bằng tổng số hỏng của từng người."),
    ({"a": (-1, 0), "b": (350, 0)}, {"tong": 349, "tot": 349}, "Số của từng người không được âm."),
    ({}, {"so_luong_nguoi": None, "hong_nguoi": None, "tot": 5, "tong": 5}, "Nhập số của từng người."),
    ({"a": (0, 0), "b": (0, 0)}, {}, "Nhập số của ít nhất một người."),
])
def test_cau_loi_va_khong_luu(db, orders, lsx_svc, admin, customer, hai_co, so, sua, cau):
    _to, cv, kt, a, b, _c, _d = _canh(db, orders, lsx_svc, admin, customer)
    ai = {"a": a.id, "b": b.id}
    with pytest.raises(ValueError) as e:
        _ghi(db, kt, cv, {ai[k]: v for k, v in so.items()}, **sua)
    assert str(e.value) == cau
    db.rollback()
    assert _so_lan(db, cv) == 0


def test_nguoi_khong_so_khong_luu_con_nguoi_chi_hong_thi_luu(db, orders, lsx_svc, admin, customer, hai_co):
    _to, cv, kt, a, b, c, _d = _canh(db, orders, lsx_svc, admin, customer)
    r = _ghi(db, kt, cv, {a.id: (10, 0), b.id: (0, 0), c.id: (0, 3)})
    assert _so_dong(db, r["batch_id"]) == {a.id: (10, 0, False), c.id: (0, 3, False)}


def test_tran_con_ghi_duoc(db, orders, lsx_svc, admin, customer, hai_co):
    _to, cv, kt, a, b, _c, _d = _canh(db, orders, lsx_svc, admin, customer, tran=100)
    with pytest.raises(ValueError, match="Vượt|vượt|tối đa"):
        _ghi(db, kt, cv, {a.id: (60, 0), b.id: (41, 0)})
    db.rollback()
    _ghi(db, kt, cv, {a.id: (60, 0), b.id: (40, 0)})
    assert _so_lan(db, cv) == 1


def test_chong_bam_dup_phan_biet_nguoi(db, orders, lsx_svc, admin, customer, hai_co):
    _to, cv, kt, a, b, _c, _d = _canh(db, orders, lsx_svc, admin, customer)
    lan1 = _ghi(db, kt, cv, {a.id: (100, 0)})["batch_id"]
    assert _ghi(db, kt, cv, {a.id: (100, 0)})["batch_id"] == lan1
    lan2 = _ghi(db, kt, cv, {b.id: (100, 0)})["batch_id"]
    assert lan2 != lan1
    assert _ghi(db, kt, cv, {a.id: (100, 0)})["batch_id"] == lan1
    assert _so_lan(db, cv) == 2


def test_nghi_phep_dung_ngay_lam(db, orders, lsx_svc, admin, customer, hai_co):
    _to, cv, kt, a, _b, _c, _d = _canh(db, orders, lsx_svc, admin, customer)
    ngay = _hom_nay() - timedelta(days=2)
    db.add(LeaveRequest(employee_id=a.id, start_date=ngay, end_date=ngay, status=STATUS_APPROVED))
    db.commit()
    with pytest.raises(ValueError) as e:
        _ghi(db, kt, cv, {a.id: (5, 0)}, ngay_lam=ngay)
    assert str(e.value) == f"Nguyễn Văn An nghỉ ngày {ngay:%d/%m/%Y} (nghỉ phép), không ghi sản lượng được."
    db.rollback()
    _ghi(db, kt, cv, {a.id: (5, 0)}, ngay_lam=ngay - timedelta(days=1))


def test_nghi_viec_xet_theo_ngay_lam(db, orders, lsx_svc, admin, customer, hai_co):
    _to, cv, kt, a, _b, _c, _d = _canh(db, orders, lsx_svc, admin, customer)
    nghi = _hom_nay() - timedelta(days=7)
    a.status, a.resign_date = STATUS_RESIGNED, nghi
    db.add(EmployeeEvent(employee_id=a.id, event_type="resigned", field="status",
                         effective_date=nghi, from_value=STATUS_ACTIVE, to_value=STATUS_RESIGNED))
    db.commit()
    with pytest.raises(ValueError, match="đã nghỉ việc từ"):
        _ghi(db, kt, cv, {a.id: (5, 0)}, ngay_lam=nghi)
    db.rollback()
    _ghi(db, kt, cv, {a.id: (5, 0)}, ngay_lam=nghi - timedelta(days=1))


def test_la_ho_tro_theo_cay_to(db, orders, lsx_svc, admin, customer, hai_co):
    _to, cv, kt, _a, _b, c, d = _canh(db, orders, lsx_svc, admin, customer)
    r = _ghi(db, kt, cv, {c.id: (1, 0), d.id: (2, 0)})
    so = _so_dong(db, r["batch_id"])
    assert so[c.id][2] is False and so[d.id][2] is True

    cv.department_id = None
    db.commit()
    r = _ghi(db, kt, cv, {d.id: (7, 0)})
    assert _so_dong(db, r["batch_id"])[d.id][2] is False


def test_ghi_xong_van_tu_giao_dung_tong_tot(db, orders, lsx_svc, admin, customer, hai_co):
    from tests.test_san_xuat_ban_giao import _hai_cv

    to, cv1, _cv2, _lsx = _hai_cv(db, orders, lsx_svc, admin, customer, ma="TO-TN-BG")
    a, b = _emp(db, to, "BG-A", ten="An"), _emp(db, to, "BG-B", ten="Bình")
    db.commit()
    kt = _nguoi(db, "kt_bg_tn", can_record_output=True)
    r = _ghi(db, kt, cv1, {a.id: (12, 1), b.id: (8, 0)}, tu_giao=True)
    bg = db.query(SanXuatBanGiao).filter_by(nguon_cong_viec_id=cv1.id).one()
    assert float(bg.so_luong) == 20 and r["ban_giao"] is not None


def test_chi_bat_co_xuong_thi_ghi_theo_so_tong(db, orders, lsx_svc, admin, customer, monkeypatch):
    _co(monkeypatch, "san_xuat_tai_xuong")
    _to, cv, kt, a, _b, _c, _d = _canh(db, orders, lsx_svc, admin, customer)
    r = _ghi(db, kt, cv, {a.id: (10, 2)}, tong=9, tot=8, hong=1)
    me = db.get(SanXuatBatch, r["batch_id"])
    assert (float(me.tot), float(me.hong)) == (8, 1) and _so_dong(db, me.id) == {}


def test_khong_bat_co_nao(db, orders, lsx_svc, admin, customer, monkeypatch):
    _co(monkeypatch, "")
    _to, cv, _kt, a, _b, _c, _d = _canh(db, orders, lsx_svc, admin, customer)
    with pytest.raises(ValueError, match="theo số tổng"):
        san_luong.tao_batch(db, user=admin, cong_viec_id=cv.id, tong=5, tot=5, hong=0,
                            hong_nguoi={a.id: 0}, tu_giao=False)
    db.rollback()
    r = san_luong.tao_batch(db, user=admin, cong_viec_id=cv.id, tong=5, tot=5, hong=0,
                            nguoi_ids=[a.id], tu_giao=False)
    assert all(x.hong is None and x.so_luong is None for x in db.query(SanXuatBatchNguoi))
    ct = _chi_tiet(db, admin, cv)
    n = [x for x in ct["san_luong"]["batches"] if x["id"] == r["batch_id"]][0]["nguoi_tham_gia"][0]
    assert not {"so_luong", "hong", "ma"} & set(n)
    from app.schemas.san_xuat import NguoiThamGiaBatchOut

    assert not {"hong", "ma"} & set(NguoiThamGiaBatchOut(**n).model_dump())


def test_buoc_cuoi_gui_nhap_kho_dung_tong_tot(db, orders, lsx_svc, admin, customer, monkeypatch):
    from app.services.san_xuat import kho
    from tests.test_san_xuat_kcs import _cv_kcs

    _co(monkeypatch, "san_xuat_tai_xuong,san_luong_tung_nguoi")
    monkeypatch.setattr(settings, "phan_he_tat", "kcs")
    to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    cv.so_luong_vao = None
    a, b = _emp(db, to, "KHO-A", ten="An"), _emp(db, to, "KHO-B", ten="Bình")
    db.commit()
    kt = _nguoi(db, "kt_kho_tn", can_record_output=True)
    _ghi(db, kt, cv, {a.id: (6, 1), b.id: (4, 0)})
    assert kho.tao_yeu_cau_nhap_kho_xuong(db, user=kt, cong_viec_id=cv.id)["so_luong"] == 10


def test_buoc_in_chung_cua_bai_ghep_ghi_duoc(db, orders, lsx_svc, admin, customer, hai_co):
    """Bước chung của bài ghép là điểm toả: số Tốt tổng của các người chia sang nhánh từng lệnh."""
    from app.models.san_xuat import SanXuatPhuThuoc
    from tests.test_san_xuat_ban_giao import _hai_cv

    to, cv_chung, cv_a, lsx_a = _hai_cv(db, orders, lsx_svc, admin, customer, ma="TO-TN-GB")
    cv_a.lsx_id = lsx_a
    cv_chung.lsx_id = None
    db.add(SanXuatPhuThuoc(
        goi_id=cv_chung.goi_id, phien_ban_so=cv_chung.phien_ban_so, nhom_id=cv_chung.nhom_id,
        nguon_cong_viec_id=cv_chung.id, dich_cong_viec_id=cv_a.id,
        ty_le_ghep=2.0, don_vi_nguon="tờ", don_vi_dich="con",
    ))
    a, b = _emp(db, to, "GB-A", ten="An"), _emp(db, to, "GB-B", ten="Bình")
    db.commit()
    kt = _nguoi(db, "kt_gb_tn", can_record_output=True)
    r = _ghi(db, kt, cv_chung, {a.id: (7, 0), b.id: (3, 1)}, tu_giao=True)
    assert [x["so_luong"] for x in r["ket_qua_lsx"]] == [20.0]
    assert _so_dong(db, r["batch_id"]) == {a.id: (7, 0, False), b.id: (3, 1, False)}


# --- Cửa đọc danh sách người ------------------------------------------------------------------
def _ds(db, user, cv, ngay=None):
    from app.services.san_xuat import nguoi_xuong

    return nguoi_xuong.danh_sach(db, user, cv.id, ngay or _hom_nay())


def test_danh_sach_to_cha_con_to_khac_va_nguoi_tung_ghi(db, orders, lsx_svc, admin, customer, hai_co):
    to, cv, kt, a, b, c, d = _canh(db, orders, lsx_svc, admin, customer)
    r = _ds(db, kt, cv)
    nguoi = {n["employee_id"]: n for n in r["nguoi"]}
    assert r["co_to"] is True
    assert [nguoi[x.id]["san"] for x in (a, b, c, d)] == [True, True, True, False]
    assert nguoi[c.id]["to_khac"] is False and nguoi[d.id]["to_khac"] is True
    assert nguoi[a.id]["ma"] == a.code and nguoi[d.id]["to_ten"] == "Tổ khác TO-TN"
    assert set(nguoi[a.id]) == {"employee_id", "ma", "ho_ten", "to_ten", "san", "to_khac", "nghi"}
    # Theo tên gọi: An, Bình, Cường, Dung.
    assert [n["employee_id"] for n in r["nguoi"]][:4] == [a.id, b.id, c.id, d.id]

    cv.department_id = None
    db.commit()
    assert not any(n["san"] for n in _ds(db, kt, cv)["nguoi"])
    _ghi(db, kt, cv, {d.id: (1, 0)})
    r = _ds(db, kt, cv)
    assert r["co_to"] is False
    assert [n["employee_id"] for n in r["nguoi"] if n["san"]] == [d.id]
    assert not any(n["to_khac"] for n in r["nguoi"])


def test_danh_sach_nghi_theo_ngay(db, orders, lsx_svc, admin, customer, hai_co):
    _to, cv, kt, a, b, c, _d = _canh(db, orders, lsx_svc, admin, customer)
    ngay = _hom_nay() - timedelta(days=2)
    db.add(LeaveRequest(employee_id=a.id, start_date=ngay, end_date=ngay, status=STATUS_APPROVED))
    nghi = _hom_nay() - timedelta(days=7)
    b.status, b.resign_date = STATUS_RESIGNED, nghi
    db.add(EmployeeEvent(employee_id=b.id, event_type="resigned", field="status",
                         effective_date=nghi, from_value=STATUS_ACTIVE, to_value=STATUS_RESIGNED))
    c.status = STATUS_SUSPENDED
    db.commit()

    r = _ds(db, kt, cv, ngay)
    nguoi = {n["employee_id"]: n for n in r["nguoi"]}
    assert nguoi[a.id]["nghi"] == "Nghỉ phép" and nguoi[c.id]["nghi"] == "Đang đình chỉ"
    assert b.id not in nguoi                                  # đã nghỉ việc trước ngày đó
    truoc = [n["employee_id"] for n in _ds(db, kt, cv, nghi - timedelta(days=1))["nguoi"]]
    assert [n["employee_id"] for n in r["nguoi"]] == [i for i in truoc if i != b.id]   # nghỉ không đổi chỗ
    assert {n["employee_id"]: n for n in _ds(db, kt, cv, nghi - timedelta(days=1))["nguoi"]}[b.id]["nghi"] is None


def test_danh_sach_nguoi_da_nghi_viec_hay_chua_vao_lam_thi_vang_du_tung_ghi(
    db, orders, lsx_svc, admin, customer, hai_co,
):
    _to, cv, kt, a, b, _c, _d = _canh(db, orders, lsx_svc, admin, customer)
    ngay_cu = _hom_nay() - timedelta(days=9)
    _ghi(db, kt, cv, {a.id: (1, 0), b.id: (1, 0)}, ngay_lam=ngay_cu)
    a.status, a.resign_date = STATUS_RESIGNED, _hom_nay() - timedelta(days=7)
    b.hire_date = _hom_nay() - timedelta(days=3)
    db.commit()
    nguoi = {n["employee_id"] for n in _ds(db, kt, cv, _hom_nay() - timedelta(days=5))["nguoi"]}
    assert a.id not in nguoi and b.id not in nguoi


def test_khoa_ten_theo_bang_chu_cai_tieng_viet():
    from app.van_ban import khoa_ten

    dung = ["Lê Văn An", "Lê Văn Ăn", "Lê Văn Ân", "Lê Văn Bình", "Lê Văn Dũng", "Lê Văn Đạt",
            "Lê Văn Em", "Lê Văn La", "Lê Văn Là", "Lê Văn Lả", "Lê Văn Lã", "Lê Văn Lá", "Lê Văn Lạ",
            "Lê Văn Lan", "Lê Văn Oanh", "Lê Văn Ông", "Lê Văn Ơn", "Lê Văn Uy", "Lê Văn Ước",
            "Lê Thị Yến", "Lê Văn Yến"]
    assert sorted(reversed(dung), key=khoa_ten) == dung
    assert khoa_ten("LÊ VĂN ĐẠT") == khoa_ten("lê văn đạt")


def test_danh_sach_thu_tu_co_dinh_va_nguoi_bay_san_goi_rieng(db, orders, lsx_svc, admin, customer, hai_co):
    from app.services.san_xuat import nguoi_xuong

    to, cv, kt, a, b, c, d = _canh(db, orders, lsx_svc, admin, customer)
    an = _emp(db, to, "Z-9", ten="Phạm Văn Ân")
    trung2 = _emp(db, to, "Z-2", ten="Hồ Văn Đức")
    trung1 = _emp(db, to, "Z-1", ten="Hồ Văn Đức")
    db.commit()
    _ghi(db, kt, cv, {d.id: (1, 0)})                          # người tổ khác từng ghi: đứng sau người của tổ
    cho = [a.id, an.id, b.id, c.id, trung1.id, trung2.id, d.id]
    san = [n["employee_id"] for n in _ds(db, kt, cv)["nguoi"] if n["san"]]
    assert san == cho

    goi = dict(department_id=cv.department_id, ngay=_hom_nay())
    assert [n["employee_id"] for n in nguoi_xuong.nguoi_bay_san(db, cong_viec_id=cv.id, **goi)] == cho
    for trang_thai in (CV_PHAT_HANH, CV_HOAN_THANH):
        cv.trang_thai = trang_thai
        db.commit()
        assert [n["employee_id"] for n in nguoi_xuong.nguoi_bay_san(db, cong_viec_id=cv.id, **goi)] == cho
    chua_co = nguoi_xuong.nguoi_bay_san(db, cong_viec_id=None, **goi)
    assert [n["employee_id"] for n in chua_co] == cho[:-1]
    assert set(chua_co[0]) == {"employee_id", "ma", "ho_ten", "to_ten", "san", "to_khac", "nghi"}


def test_cua_doc_quyen_va_co(db, orders, lsx_svc, admin, customer, monkeypatch):
    from fastapi import HTTPException

    from app.routers import san_xuat_xuong as router_xuong

    _co(monkeypatch, "san_xuat_tai_xuong,san_luong_tung_nguoi")
    _to, cv, kt, *_ = _canh(db, orders, lsx_svc, admin, customer)

    def goi(user, ngay=None, cv_id=None):
        return router_xuong.nguoi_ghi(cv_id or cv.id, db=db, user=user, ngay=ngay or _hom_nay())

    assert goi(kt)["nguoi"]
    for loi, ma in (
        (lambda: goi(_nguoi(db, "chi_xem_tn")), 403),
        (lambda: goi(kt, ngay=_hom_nay() + timedelta(days=1)), 400),
        (lambda: goi(kt, cv_id=999_999), 404),
    ):
        with pytest.raises(HTTPException) as e:
            loi()
        assert e.value.status_code == ma
    _co(monkeypatch, "san_xuat_tai_xuong")
    with pytest.raises(HTTPException) as e:
        goi(kt)
    assert e.value.status_code == 404


def test_so_truy_van_khong_tang_theo_so_nguoi(db, orders, lsx_svc, admin, customer, hai_co):
    from sqlalchemy import event

    to, cv, kt, *_ = _canh(db, orders, lsx_svc, admin, customer)

    def dem() -> int:
        db.expire_all()
        cau = []
        ghi = lambda *a, **k: cau.append(1)  # noqa: E731
        event.listen(db.get_bind(), "before_cursor_execute", ghi)
        try:
            _ds(db, kt, cv)
        finally:
            event.remove(db.get_bind(), "before_cursor_execute", ghi)
        return len(cau)

    truoc = dem()
    for i in range(12):
        _emp(db, to, f"N-{i}", ten=f"Thợ {i}")
    db.commit()
    assert dem() == truoc


# --- Sửa một lần ghi ---------------------------------------------------------------------------
def _sua(db, kt, me_id, so: dict, **kw):
    tot = {e: v[0] for e, v in so.items()}
    hg = {e: v[1] for e, v in so.items()}
    body = dict(tot=sum(tot.values()), hong=sum(hg.values()), so_luong_nguoi=tot, hong_nguoi=hg)
    body.update(kw)
    return san_luong.sua_so_me(db, user=kt, batch_id=me_id, **body)


def _cau_lich_su(db, cv) -> list:
    from app.services.san_xuat import lich_su_viec

    return [(x["cau"], x["ct"]) for x in lich_su_viec.cac_dong(db, cv) if x["nhom"] == "san_luong"]


def test_sua_so_tong_hong_dong_nguoi_va_so_da_giao(db, orders, lsx_svc, admin, customer, hai_co):
    from tests.test_san_xuat_ban_giao import _hai_cv

    to, cv, _cv2, _lsx = _hai_cv(db, orders, lsx_svc, admin, customer, ma="TO-TN-SUA")
    a, b = _emp(db, to, "S-A", ten="An"), _emp(db, to, "S-B", ten="Bình")
    khac = Department(name="Tổ dán sửa", code="DAN-S", la_san_xuat=True)
    db.add(khac)
    db.flush()
    d = _emp(db, khac, "S-D", ten="Dung")
    db.commit()
    kt = _nguoi(db, "kt_sua", can_record_output=True)
    me_id = _ghi(db, kt, cv, {a.id: (400, 5), b.id: (350, 12)}, tu_giao=True)["batch_id"]
    ver = db.get(SanXuatBatch, me_id).version

    _sua(db, kt, me_id, {a.id: (390, 8), b.id: (350, 12)}, expected_version=ver)
    me = db.get(SanXuatBatch, me_id)
    assert (float(me.tot), float(me.hong), float(me.tong)) == (740, 20, 760)
    assert _so_dong(db, me_id) == {a.id: (390, 8, False), b.id: (350, 12, False)}
    bg = db.query(SanXuatBanGiao).filter_by(nguon_cong_viec_id=cv.id).one()
    assert float(bg.so_luong) == 740
    cau, ct = _cau_lich_su(db, cv)[0]
    assert cau == "Sửa số sản lượng từ 750 thành 740 tờ" and "hỏng từ 17 thành 20" in ct

    with pytest.raises(ValueError):                           # bản cũ
        _sua(db, kt, me_id, {a.id: (1, 0)}, expected_version=ver)
    db.rollback()

    # Chuyển 10 từ A sang B: tổng giữ.
    _sua(db, kt, me_id, {a.id: (380, 8), b.id: (360, 12)})
    assert _so_dong(db, me_id) == {a.id: (380, 8, False), b.id: (360, 12, False)}
    assert _cau_lich_su(db, cv)[0][0] == "Sửa số từng người"

    # Chỉ đổi Hỏng.
    _sua(db, kt, me_id, {a.id: (380, 0), b.id: (360, 12)})
    me = db.get(SanXuatBatch, me_id)
    assert (float(me.tot), float(me.hong), float(me.tong)) == (740, 12, 752)
    assert float(db.get(SanXuatBanGiao, bg.id).so_luong) == 740
    assert _cau_lich_su(db, cv)[0][0] == "Sửa số hỏng từ 20 thành 12 tờ"

    # Thêm người tổ khác, bỏ một người.
    _sua(db, kt, me_id, {b.id: (360, 12), d.id: (100, 1)})
    assert _so_dong(db, me_id) == {b.id: (360, 12, False), d.id: (100, 1, True)}
    me = db.get(SanXuatBatch, me_id)
    assert (float(me.tot), float(me.hong)) == (460, 13)

    with pytest.raises(ValueError, match="chưa đổi gì"):
        _sua(db, kt, me_id, {b.id: (360, 12), d.id: (100, 1)})
    db.rollback()


def test_sua_chan_tong_lech_va_thieu_so_tung_nguoi(db, orders, lsx_svc, admin, customer, hai_co):
    _to, cv, kt, a, b, _c, _d = _canh(db, orders, lsx_svc, admin, customer)
    me_id = _ghi(db, kt, cv, {a.id: (10, 1)})["batch_id"]
    for kw, cau in (
        ({"tot": 99}, "Số tốt phải bằng tổng số của từng người."),
        ({"hong": 99}, "Số hỏng phải bằng tổng số hỏng của từng người."),
        ({"so_luong_nguoi": None, "hong_nguoi": None}, "Nhập số của từng người."),
    ):
        with pytest.raises(ValueError) as e:
            _sua(db, kt, me_id, {a.id: (8, 1)}, **kw)
        assert str(e.value) == cau
        db.rollback()


def test_sua_duoi_so_da_gui_kho_bi_chan(db, orders, lsx_svc, admin, customer, monkeypatch):
    from app.services.san_xuat import kho
    from tests.test_san_xuat_kcs import _cv_kcs

    _co(monkeypatch, "san_xuat_tai_xuong,san_luong_tung_nguoi")
    monkeypatch.setattr(settings, "phan_he_tat", "kcs")
    to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    cv.so_luong_vao = None
    a = _emp(db, to, "KHO-S", ten="An")
    db.commit()
    kt = _nguoi(db, "kt_kho_sua", can_record_output=True)
    me_id = _ghi(db, kt, cv, {a.id: (10, 0)})["batch_id"]
    kho.tao_yeu_cau_nhap_kho_xuong(db, user=kt, cong_viec_id=cv.id)
    with pytest.raises(ValueError, match="Đã gửi nhập kho"):
        _sua(db, kt, me_id, {a.id: (9, 0)})


def test_sua_ngoai_xuong_gui_hong_khi_tat_co_bi_chan(db, orders, lsx_svc, admin, customer, monkeypatch):
    _co(monkeypatch, "")
    _to, cv, *_ = _canh(db, orders, lsx_svc, admin, customer)
    me = san_luong.tao_batch(db, user=admin, cong_viec_id=cv.id, tong=5, tot=5, hong=0, tu_giao=False)
    with pytest.raises(ValueError, match="theo số tổng"):
        san_luong.sua_so_me(db, user=admin, batch_id=me["batch_id"], tot=4, hong=1)


def test_chi_tiet_tra_phien_ban_dang_phat_hanh(db, orders, lsx_svc, admin, customer, hai_co):
    """Màn xưởng so số này với `pv` trên phiếu giấy vừa quét: phát hành lại thì tăng, thu hồi hết thì không có."""
    from app.services.san_xuat import release_update, xuong

    _to_, cv = _mot_cv(db, orders, lsx_svc, admin, customer)
    assert xuong.chi_tiet(db, admin, cv.lsx_id)["phien_ban"] == 1
    release_update.phat_hanh_cap_nhat(db, nguon="lsx", id=cv.lsx_id, ly_do="Đổi số", actor=admin)
    assert xuong.chi_tiet(db, admin, cv.lsx_id)["phien_ban"] == 2
    release_update.thu_hoi_goi(db, nguon="lsx", id=cv.lsx_id, actor=admin, ly_do="Thử")
    assert xuong.chi_tiet(db, admin, cv.lsx_id)["phien_ban"] is None
