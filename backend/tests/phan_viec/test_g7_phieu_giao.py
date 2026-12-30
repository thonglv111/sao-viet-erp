"""Khâu Lập phiếu giao hàng đọc số từ module Phiếu giao hàng: kho có hàng mới sinh việc."""
from __future__ import annotations

import pytest

from app.config import get_settings
from app.db import SessionLocal
from app.models.lsx import Lsx
from app.models.order import Order
from app.models.phan_viec import VIEC_CHO, VIEC_XONG
from app.repositories.phan_viec_repo import PhanViecRepository
from app.repositories.rbac_repo import RoleRepository
from app.models.user import User
from app.models.role import RolePermission
from app.models.stock_request import StockRequest, StockRequestLine
from app.services.rbac_service import AuthorizationService
from app.services.phan_viec import cau_hinh, xem
from tests.phan_viec.test_may_viec import _mot, _nguoi, _nhan, _viec
from tests.phan_viec.test_phan_viec_khau import _do
from tests.phieu_giao_hang.test_g7_duyet import _bat, _quyet
from tests.test_giao_hang_api import _nap_ton
from tests.thong_bao_helpers import dang_nhap, tao_nguoi
from tests.phieu_giao_hang.test_g3_kho import _xuat
from tests.phieu_giao_hang.test_g2_lap_xac_nhan import (  # noqa: F401 — `h` là fixture
    _don, _khach, _lap, _xac_nhan, h,
)

KHAU = "lap_phieu_giao"


@pytest.fixture
def vai(client, h):
    ai, vai = _nguoi("lap_pgh")
    _nhan("phieu_giao_hang", vai)
    return ai, vai


def _sua_don(oid: int) -> None:
    """Đụng vào đơn để khâu đo lại."""
    with SessionLocal() as db:
        db.get(Order, oid).delivery_contact_name = "Anh Do Lai"
        db.commit()


def test_kho_chua_co_hang_thi_chua_sinh_viec(client, h, vai):
    oid, _ = _don(_khach(), ton=0)
    ra = _do(KHAU, oid)[oid]
    assert (ra.con, ra.cho_hang) == (100, True)
    assert _viec(KHAU, oid) == []


def test_kho_co_hang_thi_sinh_viec_gui_kho_het_thi_xong(client, h, vai):
    kh = _khach()
    oid, (lid,) = _don(kh)
    assert _mot(KHAU, oid).trang_thai == VIEC_CHO
    p = _lap(client, h, kh, (oid, lid, 100))
    assert _mot(KHAU, oid).trang_thai == VIEC_CHO  # nháp chưa giữ hàng
    with SessionLocal() as db:
        from app.repositories.phan_viec_repo import PhanViecRepository

        assert PhanViecRepository(db).phieu_nhap("phieu_giao_hang", [oid]) == {oid: [(None, p["id"], p["ma"])]}
    assert _xac_nhan(client, h, p).status_code == 200
    assert _mot(KHAU, oid).trang_thai == VIEC_XONG


def test_so_da_lam_tinh_ca_so_da_gui_kho_nen_viec_xong_ghi_du(client, h, vai):
    """"Đã làm" của khâu lập phiếu là số đã lên phiếu, kho chưa xuất cũng tính: cộng "Còn" bằng số đặt."""
    kh = _khach()
    oid, (lid,) = _don(kh)
    assert _xac_nhan(client, h, _lap(client, h, kh, (oid, lid, 30))).status_code == 200
    ra = _do(KHAU, oid)[oid]
    assert (ra.da, ra.con) == ({lid: 30}, 70)
    assert _xac_nhan(client, h, _lap(client, h, kh, (oid, lid, 70))).status_code == 200
    viec = _mot(KHAU, oid)
    assert viec.trang_thai == VIEC_XONG
    with SessionLocal() as db:
        so = PhanViecRepository(db).so_cua([viec.id])[viec.id]
        assert (float(so.da), float(so.con)) == (100, 0)


def test_viec_dang_mo_ma_kho_het_hang_thi_khong_tinh_la_xong(client, h, vai):
    oid, (lid,) = _don(_khach())
    with SessionLocal() as db:
        from app.models.stock_lot import StockLot

        for lo in db.query(StockLot).all():
            lo.sl_con_lai = 0
        db.commit()
    _sua_don(oid)
    assert _do(KHAU, oid)[oid].cho_hang is True
    assert _mot(KHAU, oid).trang_thai == VIEC_CHO


def test_thieu_quyen_goi_dung_ten_o_va_canh_bao_vai(client, h, vai):
    ai, vai_id = vai
    oid, _ = _don(_khach())
    viec = _mot(KHAU, oid)
    with SessionLocal() as db:
        ra = xem._thieu_quyen(db, db.get(User, ai), AuthorizationService(RoleRepository(db)), [viec])
    assert ra[viec.id] == ["Xem và Thao tác ở Phiếu giao hàng", "Xem đơn này ở Phiếu giao hàng"]
    with SessionLocal() as db:
        canh = next(m for m in cau_hinh.nguoi_nhan(db)["modules"] if m["type"] == "phieu_giao_hang")
    assert "cannotDeliver" in canh["warnings"]
    with SessionLocal() as db:
        db.add(RolePermission(role_id=vai_id, module_key="phieu_giao_hang", scope="all",
                              can_read=True, can_create=True))
        db.commit()
    with SessionLocal() as db:
        ra = xem._thieu_quyen(db, db.get(User, ai), AuthorizationService(RoleRepository(db)), [viec])
    assert ra[viec.id] == []


def test_kho_ghi_so_cho_phieu_thi_sinh_viec_lap_hoa_don(client, h, vai):
    _nhan("hoa_don_ban", vai[1])
    kh = _khach()
    oid, (lid,) = _don(kh)
    p = _lap(client, h, kh, (oid, lid, 10))
    r = _xac_nhan(client, h, p)
    assert r.status_code == 200, r.text
    assert _viec("lap_hoa_don_ban", oid) == []
    _xuat(client, h, r.json(), (oid, 10))
    assert _mot("lap_hoa_don_ban", oid).trang_thai == VIEC_CHO


def test_phieu_cho_duyet_giu_hang_thi_viec_xong_tu_choi_thi_mo_lai(client, h, vai):
    sep = tao_nguoi("sep_pgh_viec", {})
    _bat(client, h, sep)
    kh = _khach()
    oid, (lid,) = _don(kh)
    p = _lap(client, h, kh, (oid, lid, 100))
    assert _xac_nhan(client, h, p).json()["trang_thai"] == "cho_duyet"
    assert _mot(KHAU, oid).trang_thai == VIEC_XONG
    r = _quyet(client, dang_nhap(client, "sep_pgh_viec"), "reject", reason="Sai so")
    assert r.status_code == 200, r.text
    assert _mot(KHAU, oid).trang_thai == VIEC_CHO


def test_thanh_pham_nhap_kho_thi_don_duoc_do_lai(client, h, vai):
    oid, (lid,) = _don(_khach(), ton=0)
    assert _viec(KHAU, oid) == []
    with SessionLocal() as db:
        lenh = Lsx(ma="LSX-G7-1", order_id=oid, order_line_id=lid)
        db.add(lenh)
        db.commit()
        lenh_id = lenh.id
    _nap_ton(oid)  # lô vào thẳng bảng tồn, đơn chưa được đụng tới
    assert _viec(KHAU, oid) == []
    with SessionLocal() as db:
        y = StockRequest(ma="YC-G7-1", loai="NHAP", nguoi_tao_id=vai[0])
        y.lines.append(StockRequestLine(hang_loai="vat_tu", hang_id=1, dvt="cai", sl_de_nghi=100, lsx_id=lenh_id))
        db.add(y)
        db.commit()
    assert _mot(KHAU, oid).trang_thai == VIEC_CHO
