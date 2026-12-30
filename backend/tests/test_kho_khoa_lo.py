"""Hai người cùng đụng một lô (26/12/2026): mọi đường trừ / cộng lô phải KHOÁ lô rồi đọc SỐ MỚI.

SQLite không khoá dòng thật nên không dựng được hai giao dịch song song. Thay vào đó: nạp lô vào phiên
làm việc (số cũ), cho phiên KHÁC đổi `sl_con_lai` rồi mới ghi — số cuối phải tính từ số mới. Khoá thật
kiểm bằng câu SQL biên dịch cho Postgres.
"""
from __future__ import annotations

import pytest
from sqlalchemy.dialects import postgresql

from app.config import get_settings
from app.db import SessionLocal
from app.models.stock_lot import StockLot
from app.models.user import User
from app.repositories.stock_lot_repo import StockLotRepository
from app.routers.kho_voucher import get_service
from app.services.stock_voucher_service import StockVoucherError, XuatAmCanXacNhan

from tests.test_dieu_chuyen_hai_buoc import _chuan_bi, _chuyen, bat_co  # noqa: F401
from tests.test_kho_de_nghi import _approved_request, _login, _nhap, _setup
from tests.test_xuat_kho_am import _dong_phieu, _lap, _lo_cua, bat_am, tat_am  # noqa: F401


def test_cau_khoa_lo_la_for_update_theo_thu_tu_id():
    cau = str(StockLotRepository.cau_khoa([3, 1]).compile(dialect=postgresql.dialect()))
    assert cau.rstrip().endswith("FOR UPDATE")
    assert "ORDER BY stock_lot" in cau and ".id" in cau.split("ORDER BY")[1]


def _nguoi(db) -> User:
    return db.query(User).filter(User.username == "t_thukho").one()


def _phien_khac_doi(lot_id: int, con: float) -> None:
    with SessionLocal() as khac:
        khac.get(StockLot, lot_id).sl_con_lai = con
        khac.commit()


def _phieu_xuat_5_tu_lo_10(client):
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=10, gia=1_000)
    ((lot_id, _),) = _lo_cua(mat)
    req = _approved_request(client, kho_id=kho_id, loai="XUAT", mat_id=mat, qty=5)
    v = _lap(client, kho_id, req, [{"so_luong": 5, "lot_id": lot_id}])
    return mat, lot_id, v["id"]


def test_ghi_so_tru_tu_so_moi_cua_lo(client, tat_am):
    mat, lot_id, vid = _phieu_xuat_5_tu_lo_10(client)
    with SessionLocal() as db:
        cu = db.get(StockLot, lot_id)          # giữ tham chiếu: lô nằm sẵn trong phiên với số 10
        assert float(cu.sl_con_lai) == 10
        _phien_khac_doi(lot_id, 5)
        get_service(db).post(vid, _nguoi(db))
    assert _lo_cua(mat) == [(lot_id, 0.0)]


def test_ghi_so_thieu_hang_sau_khi_cho_thi_bao_khong_du(client, tat_am):
    mat, lot_id, vid = _phieu_xuat_5_tu_lo_10(client)
    with SessionLocal() as db:
        cu = db.get(StockLot, lot_id)
        assert float(cu.sl_con_lai) == 10
        _phien_khac_doi(lot_id, 3)
        with pytest.raises(StockVoucherError, match="chỉ còn 3"):
            get_service(db).post(vid, _nguoi(db))
    assert _lo_cua(mat) == [(lot_id, 3.0)]


def test_xuat_am_tinh_phan_thieu_tu_so_moi(client, bat_am):
    mat, lot_id, vid = _phieu_xuat_5_tu_lo_10(client)
    with SessionLocal() as db:
        cu = db.get(StockLot, lot_id)
        assert float(cu.sl_con_lai) == 10
        _phien_khac_doi(lot_id, 3)
        with pytest.raises(XuatAmCanXacNhan, match="thiếu 2"):
            get_service(db).post(vid, _nguoi(db))
        db.rollback()
        cu = db.get(StockLot, lot_id)
        float(cu.sl_con_lai)
        get_service(db).post(vid, _nguoi(db), cho_am=True)
    assert _lo_cua(mat) == [(lot_id, 0.0)]
    assert _dong_phieu(vid) == [(lot_id, 3.0, 3.0), (None, 2.0, 2.0)]


def test_dieu_chinh_xuat_tra_vao_so_moi_cua_lo(client, tat_am):
    mat, lot_id, vid = _phieu_xuat_5_tu_lo_10(client)
    r = client.post(f"/api/kho/phieu/{vid}/ghi-so", headers=_login(client, "t_thukho"))
    assert r.status_code == 200, r.text
    dong = r.json()["lines"][0]["id"]
    with SessionLocal() as db:
        cu = db.get(StockLot, lot_id)
        assert float(cu.sl_con_lai) == 5
        _phien_khac_doi(lot_id, 2)
        get_service(db).dieu_chinh_xuat(vid, {dong: 3}, _nguoi(db))
    assert _lo_cua(mat) == [(lot_id, 4.0)]


def test_huy_dieu_chuyen_tra_vao_so_moi_cua_lo(client, bat_co):
    kho_id, den, mat = _chuan_bi(client)
    dc = _chuyen(client, _login(client, "t_thukho"), kho_id, den, mat).json()
    ((lot_id, con),) = _lo_cua(mat)
    assert con == 60
    with SessionLocal() as db:
        cu = db.get(StockLot, lot_id)
        assert float(cu.sl_con_lai) == 60
        _phien_khac_doi(lot_id, 50)
        get_service(db).huy_dieu_chuyen(dc["yeu_cau_id"], "Chuyển nhầm", _nguoi(db))
    assert _lo_cua(mat) == [(lot_id, 90.0)]


def test_dieu_chuyen_hai_buoc_het_hang_luc_khoa_thi_khong_de_lai_cap_nhap(client, bat_co, monkeypatch):
    kho_id, den, mat = _chuan_bi(client)
    ((lot_id, _),) = _lo_cua(mat)
    that = StockLotRepository.khoa_nhieu

    def nguoi_khac_lay_truoc(self, ids):
        _phien_khac_doi(lot_id, 10)
        return that(self, ids)

    monkeypatch.setattr(StockLotRepository, "khoa_nhieu", nguoi_khac_lay_truoc)
    tk = _login(client, "t_thukho")
    r = _chuyen(client, tk, kho_id, den, mat)
    assert r.status_code == 400, r.text
    assert "chỉ còn 10" in r.json()["detail"]
    assert _lo_cua(mat) == [(lot_id, 10.0)]
    assert client.get("/api/kho/dieu-chuyen/dang-chuyen", headers=tk).json() == []
