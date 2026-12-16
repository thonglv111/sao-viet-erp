"""API đọc của "Sản xuất tại xưởng": danh sách theo lệnh, chi tiết, lệnh liền trước/sau.

Soi tầng service (`services/san_xuat/xuong.py`) + một cửa HTTP (cờ tắt ⇒ 404). Dàn cảnh dùng lại
`_phat_hanh_vao_to` của bàn tổ: hai lệnh đã phát hành, mọi bước về một tổ.
"""
from __future__ import annotations

import json

import pytest

from app.config import settings
from app.models.lsx import TT_DA_PHAT_HANH, Lsx
from app.models.san_xuat import CV_DANG_CHAY, CV_HOAN_THANH
from app.services.san_xuat import thuc_thi, xuong
from tests.test_san_xuat_thuc_thi import (  # noqa: F401
    _cvs,
    _phat_hanh_vao_to,
    _to_khoan,
    admin,
    customer,
    db,
    lsx_svc,
    orders,
)
from tests.test_san_xuat_xuong import _nguoi, bat_xuong  # noqa: F401


@pytest.fixture
def hai_lenh(db, orders, lsx_svc, admin, customer, bat_xuong):
    to = _to_khoan(db, admin, ma="TO-XD")
    a, b, _goi = _phat_hanh_vao_to(db, orders, lsx_svc, admin, customer, to.id)
    for lid in (a.id, b.id):
        db.get(Lsx, lid).trang_thai = TT_DA_PHAT_HANH
    for cv in _cvs(db, to):
        cv.du_kien_bat_dau = cv.du_kien_ket_thuc = None
    db.commit()
    return to, a, b


def _xem(db):
    return _nguoi(db, "xem_xuong")


def test_danh_sach_chi_lenh_da_phat_hanh_va_phan_trang(db, hai_lenh):
    _to, a, b = hai_lenh
    u = _xem(db)
    r = xuong.danh_sach(db, u, xuong.Loc(), page=1, page_size=1)
    assert r["total"] == 2 and len(r["items"]) == 1 and r["page_size"] == 1
    r2 = xuong.danh_sach(db, u, xuong.Loc(), page=2, page_size=1)
    assert {r["items"][0]["lsx_id"], r2["items"][0]["lsx_id"]} == {a.id, b.id}


def test_cot_buoc_dang_lam_xong_n_tren_m(db, hai_lenh):
    to, a, _b = hai_lenh
    u = _xem(db)
    dong = next(d for d in xuong.danh_sach(db, u, xuong.Loc())["items"] if d["lsx_id"] == a.id)
    assert dong["trang_thai"] == "chua_bat_dau"
    assert dong["buoc_dang_lam"]["vi_tri"].startswith("xong 0/")
    assert dong["buoc_dang_lam"]["ten"]


def test_loc_trang_thai_va_facets_khong_tinh_chinh_chip_dang_chon(db, hai_lenh):
    to, a, b = hai_lenh
    quan_doc = _nguoi(db, "qd_doc", can_update=True)
    cv = next(c for c in _cvs(db, to) if c.lsx_id == a.id)
    thuc_thi.bat_dau(db, user=quan_doc, cong_viec_id=cv.id)
    u = _xem(db)
    r = xuong.danh_sach(db, u, xuong.Loc(trang_thai=["dang_lam"]))
    assert [d["lsx_id"] for d in r["items"]] == [a.id]
    # Chip đang chọn là "dang_lam" nhưng số của các chip trạng thái vẫn đếm trên cả tập.
    assert r["facets"]["tong"] == 2 and r["facets"]["dang_lam"] == 1 and r["facets"]["chua_bat_dau"] == 1


def test_loc_co_viec_can_ghi(db, hai_lenh):
    to, a, b = hai_lenh
    quan_doc = _nguoi(db, "qd_ghi", can_update=True)
    cv = next(c for c in _cvs(db, to) if c.lsx_id == a.id)
    thuc_thi.bat_dau(db, user=quan_doc, cong_viec_id=cv.id)
    u = _xem(db)
    r = xuong.danh_sach(db, u, xuong.Loc(co_viec_can_ghi=True))
    assert [d["lsx_id"] for d in r["items"]] == [a.id]
    cv.trang_thai = CV_HOAN_THANH
    db.commit()
    assert xuong.danh_sach(db, u, xuong.Loc(co_viec_can_ghi=True))["total"] == 0


def test_chi_tiet_chuoi_buoc_dung_thu_tu_routing_va_khong_lo_tien(db, hai_lenh):
    _to, a, _b = hai_lenh
    u = _xem(db)
    ct = xuong.chi_tiet(db, u, a.id)
    assert ct["lsx_id"] == a.id and len(ct["buoc"]) >= 1
    ten = [x["ten"] for x in ct["buoc"]]
    from app.repositories.san_xuat_repo import SanXuatRepository
    thu_tu = [s.step_key for s in SanXuatRepository(db).routing_steps(a.id)]
    keys = [next(c.step_key for c in _cvs(db, _to) if c.id == x["cong_viec_id"]) for x in ct["buoc"]]
    assert keys == [k for k in thu_tu if k in keys]
    assert all(x["la_thue_ngoai"] is False for x in ct["buoc"]) and ten
    assert ct["quyen"] == {"run_order": False, "confirm_output": False, "warehouse": False,
                           "xem_loi_kcs": False}
    cam = ("don_gia", "gia_von", "thanh_tien", "luong", "chi_phi", "tien")
    txt = json.dumps(ct, default=str).lower()
    assert not any(f'"{k}' in txt for k in cam)


def test_lan_can_theo_bo_loc_va_qua_ranh_trang(db, hai_lenh):
    _to, a, b = hai_lenh
    u = _xem(db)
    thu_tu = [d["lsx_id"] for d in xuong.danh_sach(db, u, xuong.Loc(sap_xep="ma"))["items"]]
    dau, cuoi = thu_tu
    r = xuong.lan_can(db, u, xuong.Loc(sap_xep="ma"), dau)
    assert (r["vi_tri"], r["tong"], r["truoc_id"], r["sau_id"]) == (1, 2, None, cuoi)
    r = xuong.lan_can(db, u, xuong.Loc(sap_xep="ma"), cuoi)
    assert (r["truoc_id"], r["sau_id"]) == (dau, None)
    # Lệnh không còn trong tập lọc ⇒ không có vị trí.
    assert xuong.lan_can(db, u, xuong.Loc(trang_thai=["hoan_thanh"]), dau)["vi_tri"] is None


def test_khong_quyen_doc_thi_bi_chan(db, hai_lenh):
    from app.models.user import User
    la = User(username="la_xuong", name="la", password_hash="x")
    db.add(la)
    db.commit()
    with pytest.raises(PermissionError):
        xuong.danh_sach(db, la, xuong.Loc())


def test_co_tat_thi_api_404(client, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "")
    tok = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    r = client.get("/api/san-xuat-xuong/lenh", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 404


def test_vat_tu_khop_tung_so_voi_tab_vat_tu_cua_viec_cua_to(db, hai_lenh):
    """Vật tư của màn xưởng KHÔNG tự tính: mỗi bước mang đúng khối `vat_tu_cap` mà tab Vật tư của
    Việc của tổ trả cho cùng công việc (Kế hoạch, Đã xin, Kho đã xuất, Nhập lại, Thực dùng, lệch)."""
    from app.repositories.rbac_repo import RoleRepository
    from app.services.rbac_service import AuthorizationService
    from app.services.san_xuat import board

    to, a, _b = hai_lenh
    u = _xem(db)
    r = xuong.chi_tiet(db, u, a.id)
    authz = AuthorizationService(RoleRepository(db))
    cv_ids = [c.id for c in _cvs(db, to) if c.lsx_id == a.id]
    mong_doi = {}
    for cid in cv_ids:
        cap = board.chi_tiet_cong_viec(db, u, authz, cong_viec_id=cid)["vat_tu_cap"]
        if cap["doi_chieu"] or cap["cac_de_nghi"]:
            mong_doi[cid] = cap
    co = {k["cong_viec_id"]: k["vat_tu_cap"] for k in r["vat_tu"]}
    assert co == mong_doi
    print("SO_BUOC_CO_VAT_TU", len(co))


def test_loi_kcs_chua_xem_tinh_cho_cong_doan_gay_loi(db, hai_lenh):
    """KCS kiểm ở bước cuối nhưng lỗi quy về bước trước: chấm đỏ ở bước GÂY lỗi, không ở bước được kiểm."""
    from datetime import datetime, timezone

    from app.models.san_xuat_kcs import KCS_DAT_MOT_PHAN, SanXuatKcsBatch, SanXuatKcsLoi
    to, a, _b = hai_lenh
    cvs = _cvs(db, to)
    assert len(cvs) >= 2
    cuoi, gay = cvs[-1], cvs[0]
    assert cuoi.id != gay.id
    bay = datetime.now(timezone.utc)
    kb = SanXuatKcsBatch(cong_viec_id=cuoi.id, bat_dau=bay, ket_thuc=bay, so_luong_nhan=10, so_luong_dat=7,
                         so_luong_khong_dat=3, don_vi="cai", ket_luan=KCS_DAT_MOT_PHAN)
    db.add(kb)
    db.flush()
    db.add(SanXuatKcsLoi(kcs_batch_id=kb.id, mo_ta="lech mau", so_luong=3, cong_doan_ref_id=gay.id))
    db.commit()
    dem = xuong._loi_chua_xem(db, [gay.id, cuoi.id])
    assert dem == {gay.id: 1}


def test_chi_tiet_co_trang_thai_lenh_va_luu_y_dung_ba_dong_moi_buoc(db, hai_lenh):
    to, a, _b = hai_lenh
    cv = sorted(_cvs(db, to), key=lambda c: c.id)
    mot = next(c for c in cv if c.lsx_id == a.id)
    mot.ghi_chu = "Dán tem khách"
    mot.ghi_chu_ke_hoach = "Chạy trước"
    db.commit()
    r = xuong.chi_tiet(db, _xem(db), a.id)
    assert r["trang_thai"] in xuong.TRANG_THAI
    for b in r["buoc"]:
        assert [m["loai"] for m in b["luu_y"]] == ["Ghi chú kỹ thuật", "Ghi chú kế hoạch", "Dặn dò"]
    b1 = next(b for b in r["buoc"] if b["cong_viec_id"] == mot.id)
    nd = {m["loai"]: m["noi_dung"] for m in b1["luu_y"]}
    assert nd["Dặn dò"] == "Dán tem khách" and nd["Ghi chú kế hoạch"] == "Chạy trước"
    assert nd["Ghi chú kỹ thuật"] is None


def test_lenh_co_loi_chua_xem_khong_can_nap_boi_canh(db, hai_lenh):
    """Lệnh đã giao đủ không nạp bối cảnh, nhưng lỗi KCS chưa xem của nó vẫn phải được nhận ra (chip Lỗi KCS chờ xem)."""
    from datetime import datetime, timezone

    from app.models.san_xuat_kcs import KCS_DAT_MOT_PHAN, SanXuatKcsBatch, SanXuatKcsLoi
    to, a, b = hai_lenh
    cua_a = [c for c in _cvs(db, to) if c.lsx_id == a.id]
    bay = datetime.now(timezone.utc)
    kb = SanXuatKcsBatch(cong_viec_id=cua_a[-1].id, bat_dau=bay, ket_thuc=bay, so_luong_nhan=10, so_luong_dat=7,
                         so_luong_khong_dat=3, don_vi="cai", ket_luan=KCS_DAT_MOT_PHAN)
    db.add(kb)
    db.flush()
    db.add(SanXuatKcsLoi(kcs_batch_id=kb.id, mo_ta="lech mau", so_luong=3, cong_doan_ref_id=cua_a[0].id))
    db.commit()
    assert xuong._lenh_co_loi_chua_xem(db, [a.id, b.id]) == {a.id}
    assert xuong._lenh_co_loi_chua_xem(db, []) == set()


def test_lan_can_khong_loc_trang_thai_cho_cung_ket_qua_hai_duong(db, hai_lenh):
    """Bỏ nạp bối cảnh khi bộ lọc không đụng trạng thái phải cho đúng thứ tự như đường đầy đủ."""
    _to, a, b = hai_lenh
    loc = xuong.Loc()
    day_du, *_ = xuong._loc_va_sap(db, loc)
    gon, *_ = xuong._loc_va_sap(db, loc, can_thong_tin=False)
    assert gon == day_du
    r = xuong.lan_can(db, _xem(db), loc, day_du[0])
    assert r["vi_tri"] == 1 and r["sau_id"] == (day_du[1] if len(day_du) > 1 else None)


def test_loc_khach_hang_va_so_dem_theo_khach(db, hai_lenh, customer):
    """Điều kiện Khách hàng của nút Lọc (15/12/2026): lọc ở máy chủ, số mỗi khách đếm trên tập đã lọc
    nhưng bỏ chính điều kiện khách — chọn khách không làm số của khách khác về 0."""
    _to, a, b = hai_lenh
    u = _xem(db)
    r = xuong.danh_sach(db, u, xuong.Loc())
    assert r["khach_loc"] == [{"id": customer.id, "ten": customer.name, "so": 2}]
    assert all(d["ngay_tao"] is not None for d in r["items"])
    r = xuong.danh_sach(db, u, xuong.Loc(khach_hang_id=customer.id))
    assert {d["lsx_id"] for d in r["items"]} == {a.id, b.id}
    r = xuong.danh_sach(db, u, xuong.Loc(khach_hang_id=customer.id + 9999))
    assert r["total"] == 0 and r["facets"]["tong"] == 0
    assert r["khach_loc"][0]["so"] == 2
    # Lệnh trước / sau đi đúng tập đã lọc theo khách.
    assert xuong.lan_can(db, u, xuong.Loc(khach_hang_id=customer.id + 9999), a.id)["vi_tri"] is None


def test_loc_cong_doan_dang_lam(db, hai_lenh):
    to, a, b = hai_lenh
    u = _xem(db)
    r = xuong.danh_sach(db, u, xuong.Loc())
    ten = {d["lsx_id"]: d["buoc_dang_lam"]["ten"] for d in r["items"]}
    assert sum(g["so"] for g in r["buoc_loc"]) == 2
    assert {g["ten"] for g in r["buoc_loc"]} == set(ten.values())
    r = xuong.danh_sach(db, u, xuong.Loc(buoc=ten[a.id]))
    assert a.id in {d["lsx_id"] for d in r["items"]}
    assert all(d["buoc_dang_lam"]["ten"] == ten[a.id] for d in r["items"])
    assert xuong.danh_sach(db, u, xuong.Loc(buoc="Không có công đoạn này"))["total"] == 0
    assert xuong.lan_can(db, u, xuong.Loc(buoc="Không có công đoạn này"), a.id)["vi_tri"] is None
