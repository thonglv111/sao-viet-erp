"""Bỏ KCS ở In Hà Phương (`docs/superpowers/plans/2026-12-16-bo-kcs-ha-phuong.md`, phần máy chủ).

Phân hệ `kcs` TẮT: thành phẩm sang kho bằng nút Gửi nhập kho ở bước cuối của màn Sản xuất tại xưởng.
  · số còn gửi = Σ Tốt − lỗi KCS cũ − số đã đề nghị còn hiệu lực; gửi một phần rồi ghi thêm rồi gửi tiếp;
  · bấm hai lần chỉ một yêu cầu; thiếu ô Ghi sản lượng thì 403; kho huỷ thì số quay về;
  · sửa lần ghi không xuống dưới số đã gửi; đơn làm thiếu không kẹt "chờ kho";
  · `kcs` BẬT: endpoint 404, JSON bước `nhap_kho = None`; `kcs` tắt: module KCS mất quyền, không còn số lỗi KCS.
"""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.config import settings
from app.models.lsx import TT_DA_PHAT_HANH, Lsx
from app.models.order import Order
from app.models.san_xuat import CV_HOAN_THANH
from app.models.stock_request import StockRequest
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.rbac_repo import RoleRepository
from app.routers import san_xuat_xuong as router_xuong
from app.services import don_hang_san_xuat as dhsx
from app.services.lenh_sx import boi_canh, trang_thai
from app.services.rbac_service import AuthorizationService
from app.services.san_xuat import kho, san_luong, xuong
from tests.test_san_xuat_kcs import (  # noqa: F401
    _batch,
    _cv_kcs,
    _ghi_tot,
    _to_kiem,
    admin,
    customer,
    db,
    lsx_svc,
    orders,
)
from tests.test_san_xuat_nhap_kho_tp import _huy_boi_kho, _nhan
from tests.test_san_xuat_xuong import _nguoi


@pytest.fixture
def bo_kcs(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "kcs")
    monkeypatch.setattr(settings, "phan_he_bat", "san_xuat_tai_xuong")


def _bat_kcs(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "san_xuat_tai_xuong")


def _gui(db, cv, user) -> dict:
    return kho.tao_yeu_cau_nhap_kho_xuong(db, user=user, cong_viec_id=cv.id)


def _con(db, cv) -> float:
    dong = kho.dong_nhap_kho_cua_cong_viec(db, [cv.id]).get(cv.id, [])
    return kho.so_con_gui_kho_xuong(db, cv, dong)


def _ke_toan(db, ten="kt_gui_kho"):
    return _nguoi(db, ten, can_record_output=True)


def _so_yeu_cau(db, cv) -> int:
    return db.query(StockRequest).filter_by(san_xuat_cong_viec_id=cv.id).count()


# --- Gửi một phần, ghi thêm, gửi tiếp ---------------------------------------------------------
def test_gui_mot_phan_ghi_them_gui_tiep(db, orders, lsx_svc, admin, customer, bo_kcs):
    _to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    _ghi_tot(db, cv, 90)
    kt = _ke_toan(db)
    assert _con(db, cv) == 90

    r1 = _gui(db, cv, kt)
    assert r1["so_luong"] == 90 and r1["cong_viec_id"] == cv.id and r1["ma"] and r1["request_id"]
    assert set(r1) == {"request_id", "ma", "cong_viec_id", "so_luong", "don_vi"}   # không có giá
    req = db.get(StockRequest, r1["request_id"])
    assert req.san_xuat_cong_viec_id == cv.id and "xưởng" in (req.ghi_chu or "")
    assert _con(db, cv) == 0
    with pytest.raises(kho.KhongConSoDuGuiKho):
        _gui(db, cv, kt)

    _ghi_tot(db, cv, 40)
    assert _con(db, cv) == 40
    r2 = _gui(db, cv, kt)
    assert r2["so_luong"] == 40 and r2["request_id"] != r1["request_id"]
    assert _so_yeu_cau(db, cv) == 2
    log = AuditLogRepository(db).list_for_target(f"san_xuat_cong_viec:{cv.id}")
    assert sum(1 for x in log if x.action == "san_xuat_kho_yeu_cau_nhap") == 2


def test_bam_hai_lan_chi_mot_yeu_cau(db, orders, lsx_svc, admin, customer, bo_kcs):
    _to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    _ghi_tot(db, cv, 50)
    kt = _ke_toan(db)
    _gui(db, cv, kt)
    with pytest.raises(kho.KhongConSoDuGuiKho):
        _gui(db, cv, kt)
    assert _so_yeu_cau(db, cv) == 1


def test_thieu_quyen_ghi_san_luong_bi_chan(db, orders, lsx_svc, admin, customer, bo_kcs):
    _to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    _ghi_tot(db, cv, 50)
    quan_doc = _nguoi(db, "qd_khong_gui", can_update=True, can_request=True)
    with pytest.raises(PermissionError):
        _gui(db, cv, quan_doc)
    assert _so_yeu_cau(db, cv) == 0
    # Qua router: 403, và 409 khi hết số.
    with pytest.raises(HTTPException) as e:
        router_xuong.gui_nhap_kho(cv.id, db, quan_doc)
    assert e.value.status_code == 403
    kt = _ke_toan(db)
    assert router_xuong.gui_nhap_kho(cv.id, db, kt)["so_luong"] == 50
    with pytest.raises(HTTPException) as e:
        router_xuong.gui_nhap_kho(cv.id, db, kt)
    assert e.value.status_code == 409


def test_chi_buoc_cuoi_moi_gui(db, orders, lsx_svc, admin, customer, bo_kcs):
    _to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=False)
    _ghi_tot(db, cv, 50)
    with pytest.raises(ValueError):
        _gui(db, cv, _ke_toan(db))
    assert not isinstance(ValueError(), kho.KhongConSoDuGuiKho)


def test_kho_huy_yeu_cau_thi_so_quay_ve(db, orders, lsx_svc, admin, customer, bo_kcs):
    _to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    _ghi_tot(db, cv, 100)
    kt = _ke_toan(db)
    r = _gui(db, cv, kt)
    _nhan(db, admin, r["request_id"], 30)          # kho nhận một phần rồi huỷ phần còn lại
    _huy_boi_kho(db, r["request_id"])
    assert _con(db, cv) == 70                      # 30 đã nhận vẫn tính đã gửi, 70 quay về nút
    assert _gui(db, cv, kt)["so_luong"] == 70


# --- Sửa lần ghi ------------------------------------------------------------------------------
def test_sua_giam_duoi_so_da_gui_bi_chan(db, orders, lsx_svc, admin, customer, bo_kcs):
    _to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    b = _ghi_tot(db, cv, 90)
    kt = _ke_toan(db)
    # Chưa gửi gì: sửa giảm bình thường.
    san_luong.sua_so_me(db, user=kt, batch_id=b.id, tot=80, expected_version=b.version)
    _gui(db, cv, kt)                               # gửi 80
    db.refresh(b)
    with pytest.raises(ValueError, match="Đã gửi nhập kho"):
        san_luong.sua_so_me(db, user=kt, batch_id=b.id, tot=70, expected_version=b.version)
    assert float(b.tot) == 80


def test_co_loi_kcs_cu_thi_tru(db, orders, lsx_svc, admin, customer, monkeypatch):
    _to, cv, rb = _batch(db, orders, lsx_svc, admin, customer, dat=90, khong_dat=10, cuoi=True)
    _bat_kcs(monkeypatch)
    monkeypatch.setattr(settings, "phan_he_tat", "kcs")
    kt = _ke_toan(db)
    assert _con(db, cv) == 90                      # Tốt 100 − lỗi KCS cũ 10
    assert _gui(db, cv, kt)["so_luong"] == 90
    assert _con(db, cv) == 0
    # Lỗi cũ vẫn trừ khi sửa: 100 → 95 thì còn 85 hiệu lực, dưới 90 đã gửi.
    from app.models.san_xuat_san_luong import SanXuatBatch

    b = db.query(SanXuatBatch).filter_by(cong_viec_id=cv.id).one()
    with pytest.raises(ValueError, match="Đã gửi nhập kho"):
        san_luong.sua_so_me(db, user=kt, batch_id=b.id, tot=95, expected_version=b.version)


# --- Đơn làm thiếu không kẹt "chờ kho" -----------------------------------------------------------
def test_don_lam_thieu_khong_ket_cho_kho(db, orders, lsx_svc, admin, customer, bo_kcs):
    to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    from tests.test_san_xuat_thuc_thi import _cvs

    for c in _cvs(db, to):
        c.trang_thai = CV_HOAN_THANH
        if c.id != cv.id:
            c.la_kcs_cuoi = False
    for l in db.query(Lsx).filter(Lsx.order_id == db.get(Lsx, cv.lsx_id).order_id):
        l.trang_thai = TT_DA_PHAT_HANH
    db.commit()
    _ghi_tot(db, cv, 90)                           # đơn đặt nhiều hơn 90: làm thiếu
    lsx_ids = sorted({c.lsx_id for c in _cvs(db, to) if c.lsx_id})
    lenh = {l.id: l for l in db.query(Lsx).filter(Lsx.id.in_(lsx_ids))}
    bc = boi_canh.nap(db, lsx_ids)

    # Còn số chưa gửi ⇒ chưa phải đã đóng.
    assert cv.lsx_id not in kho.lenh_coi_nhu_dong(bc, lenh, lsx_ids)
    r = _gui(db, cv, _ke_toan(db))
    bc = boi_canh.nap(db, lsx_ids)
    assert cv.lsx_id not in kho.lenh_coi_nhu_dong(bc, lenh, lsx_ids)     # kho chưa nhận: còn chờ
    _nhan(db, admin, r["request_id"], 90)
    bc = boi_canh.nap(db, lsx_ids)
    assert cv.lsx_id in kho.lenh_coi_nhu_dong(bc, lenh, lsx_ids)         # gửi hết, kho nhận hết

    order = db.get(Order, db.get(Lsx, cv.lsx_id).order_id)
    tom = dhsx.tom_tat_nhieu_don(db, [order])[order.id]
    cum_cua_lenh = [m for m in tom["mon"] if any(x["id"] == cv.lsx_id for x in m["lenh"])]
    assert cum_cua_lenh and cum_cua_lenh[0]["o"] != dhsx.O_CHO_KHO


def test_kcs_bat_thi_lenh_chua_dong_khong_coi_nhu_dong(db, orders, lsx_svc, admin, customer, monkeypatch):
    _bat_kcs(monkeypatch)
    to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    cv.trang_thai = CV_HOAN_THANH
    db.commit()
    lenh = {cv.lsx_id: db.get(Lsx, cv.lsx_id)}
    bc = boi_canh.nap(db, [cv.lsx_id])
    assert kho.lenh_coi_nhu_dong(bc, lenh, [cv.lsx_id]) == set()


# --- Trạng thái lệnh --------------------------------------------------------------------------
def test_trang_thai_cho_nhap_kho_khi_da_gui_chua_gui_giu_tab_kcs(db, orders, lsx_svc, admin, customer, bo_kcs):
    from datetime import datetime, timezone

    to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    from tests.test_san_xuat_thuc_thi import _cvs

    for c in _cvs(db, to):
        c.trang_thai = CV_HOAN_THANH
    db.commit()
    _ghi_tot(db, cv, 90)
    bay_gio = datetime.now(timezone.utc)
    ids = sorted({c.lsx_id for c in _cvs(db, to) if c.lsx_id})
    bc = boi_canh.nap(db, ids)
    assert trang_thai.trang_thai_chinh(bc, cv.lsx_id, bay_gio) == trang_thai.TAB_KCS          # chưa gửi
    assert trang_thai.khau(bc, cv.lsx_id) == (trang_thai.KHAU_SAU_SX, trang_thai.CT_DANG_KCS)
    r = _gui(db, cv, _ke_toan(db))
    bc = boi_canh.nap(db, ids)
    assert trang_thai.trang_thai_chinh(bc, cv.lsx_id, bay_gio) == trang_thai.TAB_CHO_NHAP_KHO
    assert trang_thai.khau(bc, cv.lsx_id) == (trang_thai.KHAU_SAU_SX, trang_thai.CT_CHO_NHAP_KHO)
    _nhan(db, admin, r["request_id"], 90)
    bc = boi_canh.nap(db, ids)
    assert trang_thai.trang_thai_chinh(bc, cv.lsx_id, bay_gio) == trang_thai.TAB_SAN_SANG_GIAO


# --- Màn xưởng: nhap_kho, chua_gui_kho, không còn lỗi KCS ---------------------------------------------
def test_man_xuong_nhap_kho_va_chua_gui_kho(db, orders, lsx_svc, admin, customer, bo_kcs):
    _to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    db.get(Lsx, cv.lsx_id).trang_thai = TT_DA_PHAT_HANH
    db.commit()
    _ghi_tot(db, cv, 90)
    xem = _nguoi(db, "xem_nhap_kho")
    kt = _ke_toan(db)

    ct = xuong.chi_tiet(db, xem, cv.lsx_id)
    b = next(x for x in ct["buoc"] if x["cong_viec_id"] == cv.id)
    assert b["nhap_kho"] == {"con_gui": 90, "da_gui": 0, "da_nhan": 0}
    assert all(x["nhap_kho"] is None for x in ct["buoc"] if x["cong_viec_id"] != cv.id)
    ds = xuong.danh_sach(db, xem, xuong.Loc())
    dong = next(d for d in ds["items"] if d["lsx_id"] == cv.lsx_id)
    assert dong["chua_gui_kho"] is True and ds["facets"]["chua_gui_kho"] >= 1
    loc = xuong.danh_sach(db, xem, xuong.Loc(chua_gui_kho=True))
    assert cv.lsx_id in [d["lsx_id"] for d in loc["items"]]
    assert xuong.lan_can(db, xem, xuong.Loc(chua_gui_kho=True), cv.lsx_id)["vi_tri"] is not None

    r = _gui(db, cv, kt)
    _nhan(db, admin, r["request_id"], 30)
    b = next(x for x in xuong.chi_tiet(db, xem, cv.lsx_id)["buoc"] if x["cong_viec_id"] == cv.id)
    assert b["nhap_kho"] == {"con_gui": 0, "da_gui": 90, "da_nhan": 30}
    dong = next(d for d in xuong.danh_sach(db, xem, xuong.Loc())["items"] if d["lsx_id"] == cv.lsx_id)
    assert dong["chua_gui_kho"] is False
    assert cv.lsx_id not in [d["lsx_id"] for d in xuong.danh_sach(db, xem, xuong.Loc(chua_gui_kho=True))["items"]]

    # Lệnh đã đóng: con_gui = 0 dù còn số.
    _ghi_tot(db, cv, 10)
    db.get(Lsx, cv.lsx_id).trang_thai = "da_dong"
    db.commit()
    b = next(x for x in xuong.chi_tiet(db, xem, cv.lsx_id)["buoc"] if x["cong_viec_id"] == cv.id)
    assert b["nhap_kho"]["con_gui"] == 0


def test_man_xuong_khong_con_loi_kcs_khi_tat(db, orders, lsx_svc, admin, customer, monkeypatch):
    _to, cv, _rb = _batch(db, orders, lsx_svc, admin, customer, dat=60, khong_dat=40, cuoi=True)
    db.get(Lsx, cv.lsx_id).trang_thai = TT_DA_PHAT_HANH
    db.commit()
    xem = _nguoi(db, "xem_loi_kcs")

    _bat_kcs(monkeypatch)                          # KCS bật: số lỗi và JSON nhap_kho cũ y nguyên
    ct = xuong.chi_tiet(db, xem, cv.lsx_id)
    b = next(x for x in ct["buoc"] if x["cong_viec_id"] == cv.id)
    assert b["so_loi_kcs"] == 40 and b["so_loi_chua_xem"] == 1 and b["nhap_kho"] is None
    ds = xuong.danh_sach(db, xem, xuong.Loc())
    assert next(d for d in ds["items"] if d["lsx_id"] == cv.lsx_id)["loi_kcs_cho_xem"] is True
    assert ds["facets"]["chua_gui_kho"] == 0

    monkeypatch.setattr(settings, "phan_he_tat", "kcs")        # KCS tắt
    ct = xuong.chi_tiet(db, xem, cv.lsx_id)
    b = next(x for x in ct["buoc"] if x["cong_viec_id"] == cv.id)
    assert b["so_loi_kcs"] == 0 and b["so_loi_chua_xem"] == 0 and b["nhap_kho"] is not None
    ds = xuong.danh_sach(db, xem, xuong.Loc())
    assert next(d for d in ds["items"] if d["lsx_id"] == cv.lsx_id)["loi_kcs_cho_xem"] is False
    assert ds["facets"]["loi_kcs_cho_xem"] == 0


# --- KCS còn bật: endpoint 404, quyền KCS còn ----------------------------------------------------
def test_kcs_bat_thi_endpoint_404_va_nhap_kho_null(db, orders, lsx_svc, admin, customer, monkeypatch):
    _bat_kcs(monkeypatch)
    _to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    db.get(Lsx, cv.lsx_id).trang_thai = TT_DA_PHAT_HANH
    db.commit()
    _ghi_tot(db, cv, 50)
    kt = _ke_toan(db)
    with pytest.raises(HTTPException) as e:
        router_xuong.gui_nhap_kho(cv.id, db, kt)
    assert e.value.status_code == 404
    with pytest.raises(ValueError):
        _gui(db, cv, kt)
    ct = xuong.chi_tiet(db, _nguoi(db, "xem_kcs_bat"), cv.lsx_id)
    assert all(b["nhap_kho"] is None for b in ct["buoc"])
    assert _so_yeu_cau(db, cv) == 0


def test_tat_kcs_thi_mat_quyen_kcs_va_tieu_chi(db, monkeypatch):
    _bat_kcs(monkeypatch)
    _d, u = _to_kiem(db, ten="Tổ KCS quyền", ma="TO-KCS-Q")
    db.commit()
    authz = AuthorizationService(RoleRepository(db))
    assert authz.can(u, "kcs", "create") and authz.can(u, "kcs", "read")
    monkeypatch.setattr(settings, "phan_he_tat", "kcs")
    authz = AuthorizationService(RoleRepository(db))
    for mod in ("kcs", "dm_kcs_tieu_chi"):
        for act in ("read", "create", "update"):
            assert not authz.can(u, mod, act), (mod, act)
    from app.phan_he import module_bi_tat

    assert module_bi_tat("kcs") and module_bi_tat("dm_kcs_tieu_chi")


# --- Tin tới màn xưởng ngay, cờ KCS cũ im ------------------------------------------------------
def test_man_xuong_nhan_tin_lenh_va_kho():
    """Quản đốc / kế toán chỉ có quyền màn xưởng vẫn nhận tin khi bước đổi và khi kho nhận hàng."""
    from app.doi_tuong_nhan import MAN_KHO, MAN_THEO_LENH

    assert "san_xuat_xuong" in MAN_THEO_LENH and "san_xuat_xuong" in MAN_KHO


def test_tat_kcs_thi_khong_dung_co_kcs_khong_dat(db, orders, lsx_svc, admin, customer, monkeypatch):
    _to, cv, _rb = _batch(db, orders, lsx_svc, admin, customer, dat=0, khong_dat=40, cuoi=True)
    _bat_kcs(monkeypatch)
    assert trang_thai._co_kcs_khong_dat(boi_canh.nap(db, [cv.lsx_id]), cv.lsx_id) is True
    monkeypatch.setattr(settings, "phan_he_tat", "kcs")
    assert trang_thai._co_kcs_khong_dat(boi_canh.nap(db, [cv.lsx_id]), cv.lsx_id) is False
