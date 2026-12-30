"""Màn Xếp lịch làm lại (12/12/2026): "đủ vật tư" = đã GIỮ đủ trong kho, không tính hàng đang về.

Task 1: hàm `tinh_trang_day` theo chủ thể giữ chỗ. Task 2: cửa chặn ở máy chủ (phía dưới file).
Dựng dữ liệu bằng các hàm của `test_giu_cho_vat_tu.py` — cái đang kiểm là phép cộng trừ của giữ chỗ.
"""
from __future__ import annotations

from datetime import timedelta

import pytest

from tests.conftest import phien_da_seed
from tests.test_giu_cho_vat_tu import (  # noqa: F401 — hàm dựng dữ liệu dùng chung
    HOM_NAY, KHO, _giay, _giay_hang, _lenh, _may, _phieu_mua, _ton,
)

from app.models.bai_ghep import BaiGhep, BaiGhepThanhVien
from app.models.customer import Customer
from app.models.lsx import LsxCongDoan, LsxCongDoanVatTu
from app.models.vat_lieu_kho import GiayNguyen, VatTuInAn
from app.repositories.bai_ghep_repo import BaiGhepRepository
from app.repositories.don_vi_do_repo import DonViDoRepository
from app.repositories.lsx_repo import LsxRepository
from app.repositories.purchase_repo import PurchaseRequestRepository, SupplierRepository
from app.repositories.stock_lot_repo import StockLotRepository
from app.repositories.stock_request_repo import StockRequestRepository
from app.repositories.vat_lieu_kho_repo import VatLieuKhoRepository
from app.services.giu_cho_service import GiuChoService, xau_hon
from app.services.ke_hoach_vat_tu_service import KeHoachVatTuService
from app.services.lsx_tong_quan import MUC_OK, den_vat_tu_va_bang
from app.services.xep_lich.du_vat_tu import danh_gia
from app.services.vat_lieu_kho_service import VatLieuKhoService


@pytest.fixture
def db():
    yield from phien_da_seed()


@pytest.fixture
def kh(db):
    return KeHoachVatTuService(
        db, lsx_repo=LsxRepository(db), bai_ghep_repo=BaiGhepRepository(db),
        hang=VatLieuKhoService(VatLieuKhoRepository(db), DonViDoRepository(db)),
        lots=StockLotRepository(db), requests=StockRequestRepository(db),
        purchases=PurchaseRequestRepository(db), suppliers=SupplierRepository(db),
        don_vi=DonViDoRepository(db),
    )


@pytest.fixture
def svc(db, kh):
    return GiuChoService(db, kh)


@pytest.fixture
def customer(db):
    c = Customer(code="KH-1", name="Khách test")
    db.add(c)
    db.commit()
    return c


def _tt(svc, lsx_id=None, bai_ghep_id=None) -> dict:
    return svc.trang_thai(lsx_id=lsx_id, bai_ghep_id=bai_ghep_id)


# ================== TASK 1: tình trạng đẩy ==================


def test_giu_du_trong_kho_la_du(db, svc, customer):
    g = _giay(db)
    _ton(db, _giay_hang(g), 100)
    a = _lenh(db, customer, ma="LSX-A", giay_id=g.id, so_to_nguyen=200)
    svc.bat(lsx_id=a.id)
    tt = _tt(svc, a.id)
    assert tt["tinh_trang_day"] == "du"
    assert tt["thieu_kho"] == {}


def test_giu_mot_phan_tren_hang_dang_ve_la_thieu_con_du_cu_giu_nguyen(db, svc, customer):
    """Kho 5 kg + hứa 100 kg trên hàng đang về: cờ `du` cũ ghi đủ (giữ nguyên cho KHVT), tình trạng
    đẩy ghi thiếu vì chỉ phần trong kho mới đi được."""
    g = _giay(db)
    _ton(db, _giay_hang(g), 5)
    _phieu_mua(db, hang=_giay_hang(g), so_luong=100, ngay_ve=HOM_NAY + timedelta(days=10))
    a = _lenh(db, customer, ma="LSX-A", giay_id=g.id, so_to_nguyen=200)   # ≈ 16,77
    svc.bat(lsx_id=a.id)
    tt = _tt(svc, a.id)
    assert tt["du"] is True, "cờ du cũ cộng cả hàng đang về, không đổi"
    assert tt["tinh_trang_day"] == "thieu"
    assert tt["thieu_kho"][_giay_hang(g)] == pytest.approx(16.77 - 5, abs=0.05)


def test_cong_tac_tat_co_nhu_cau_la_chua_giu(db, svc, customer):
    g = _giay(db)
    _ton(db, _giay_hang(g), 100)
    a = _lenh(db, customer, ma="LSX-A", giay_id=g.id, so_to_nguyen=200)
    tt = _tt(svc, a.id)
    assert tt["bat"] is False
    assert tt["tinh_trang_day"] == "chua_giu"


def test_khong_mon_nao_la_khong_can(db, svc, customer):
    g = _giay(db)
    a = _lenh(db, customer, ma="LSX-A", giay_id=g.id, so_to_nguyen=200, giay_o_buoc=False)
    assert _tt(svc, a.id)["tinh_trang_day"] == "khong_can"


def test_chu_the_khong_co_trong_bang_la_khong_can(db, svc):
    assert _tt(svc, 987654)["tinh_trang_day"] == "khong_can"


def test_moi_mon_da_xuat_het_la_khong_can(db, svc, customer, monkeypatch):
    """Nhu cầu đã trừ phần kho cấp (`con_phai_co` = 0) thì không cần giữ chỗ nữa."""
    g = _giay(db)
    a = _lenh(db, customer, ma="LSX-A", giay_id=g.id, so_to_nguyen=200)
    bang = svc.kh.can_doi()
    for nhom in bang["items"]:
        for d in nhom.get("dong", []):
            d["con_phai_co"] = 0
    tt = svc.trang_thai(lsx_id=a.id, bang=bang)
    assert tt["tinh_trang_day"] == "khong_can"


def test_dong_khong_quy_doi_duoc_la_khong_ro_du_kho_ton_nhieu(db, svc, customer):
    """Dòng `khong_ro` có `can = 0` vì máy chưa tính nổi: không được nuốt thành "không cần"."""
    g = _giay(db)
    _ton(db, _giay_hang(g), 1_000)
    a = _lenh(db, customer, ma="LSX-A", giay_id=g.id, so_to_nguyen=200)
    svc.bat(lsx_id=a.id)
    bang = svc.kh.can_doi()
    for nhom in bang["items"]:
        for d in nhom.get("dong", []):
            if d.get("lsx_id") == a.id:
                d["trang_thai"] = "khong_ro"
                d["con_phai_co"] = 0
    assert svc.trang_thai(lsx_id=a.id, bang=bang)["tinh_trang_day"] == "khong_ro"


def test_giay_cung_ma_khac_kho_van_thieu(db, svc, customer):
    """Review Focus 3: giữ 2.100 tờ khổ 650×860 không đủ cho nhu cầu khổ 780×905."""
    g = _giay(db)
    _ton(db, _giay_hang(g, (650, 860)), 2_100)
    a = _lenh(db, customer, ma="LSX-A", giay_id=g.id, so_to_nguyen=200)
    svc.bat(lsx_id=a.id)
    tt = _tt(svc, a.id)
    assert tt["tinh_trang_day"] == "thieu"
    assert _giay_hang(g) in tt["thieu_kho"]
    assert _giay_hang(g, (650, 860)) not in tt["thieu_kho"]


def test_bai_du_nhung_buoc_rieng_cua_lenh_thieu_thi_gop_ra_thieu(db, svc, customer):
    g = _giay(db)
    vt = VatTuInAn(ma="VT-KEO", ten="Keo", don_vi_gia="kg")
    db.add(vt)
    db.commit()
    _ton(db, _giay_hang(g), 100_000)
    a = _lenh(db, customer, ma="LSX-A", giay_id=g.id, so_to_nguyen=200, giay_o_buoc=False)
    b = _lenh(db, customer, ma="LSX-B", giay_id=g.id, so_to_nguyen=200, giay_o_buoc=False)
    bg = BaiGhep(ma="GB-001", giay_id=g.id, kho_in_dai=860, kho_in_rong=650)
    db.add(bg)
    db.flush()
    db.add_all([BaiGhepThanhVien(bai_ghep_id=bg.id, lsx_id=a.id, so_con_tren_to=1),
                BaiGhepThanhVien(bai_ghep_id=bg.id, lsx_id=b.id, so_con_tren_to=1)])
    # Bước riêng của A (không chạy chung trên bài) cần keo mà kho không có.
    b2 = LsxCongDoan(lsx_id=a.id, thu_tu=2, ten="Dán", loai_buoc="may", may_id=_may(db).id,
                     don_vi_vao="to", don_vi_ra="to", so_luong_vao=200, so_luong_ra=200)
    db.add(b2)
    db.flush()
    db.add(LsxCongDoanVatTu(lsx_cong_doan_id=b2.id, vat_tu_id=vt.id, vat_tu_ma_snapshot=vt.ma,
                            vat_tu_ten_snapshot=vt.ten, don_vi_snapshot="kg", so_luong=5))
    db.commit()
    svc.bat(bai_ghep_id=bg.id)
    svc.bat(lsx_id=a.id)

    ket = svc.tinh_trang_day_nhieu([(None, bg.id), (a.id, None), (b.id, None)])
    assert ket[(None, bg.id)]["tinh_trang_day"] == "du"
    assert ket[(a.id, None)]["tinh_trang_day"] == "thieu"
    assert ket[(b.id, None)]["tinh_trang_day"] == "khong_can"
    tot = xau_hon(ket[(None, bg.id)]["tinh_trang_day"], ket[(a.id, None)]["tinh_trang_day"])
    assert tot == "thieu"


def test_den_vat_tu_cua_lenh_trong_bai_tinh_ca_phan_bai_giu(db, svc, customer):
    """Giữ hàng của lệnh trong bài nằm ở BÀI: đèn đầu lệnh phải nói cùng một điều với Xếp lịch."""
    g = _giay(db)
    vt = VatTuInAn(ma="VT-KEO", ten="Keo", don_vi_gia="kg")
    db.add(vt)
    db.commit()
    _ton(db, _giay_hang(g), 100_000)
    a = _lenh(db, customer, ma="LSX-A", giay_id=g.id, so_to_nguyen=200, giay_o_buoc=False)
    b = _lenh(db, customer, ma="LSX-B", giay_id=g.id, so_to_nguyen=200, giay_o_buoc=False)
    bg = BaiGhep(ma="GB-001", giay_id=g.id, kho_in_dai=860, kho_in_rong=650)
    db.add(bg)
    db.flush()
    db.add_all([BaiGhepThanhVien(bai_ghep_id=bg.id, lsx_id=a.id, so_con_tren_to=1),
                BaiGhepThanhVien(bai_ghep_id=bg.id, lsx_id=b.id, so_con_tren_to=1)])
    db.commit()

    den, _ = den_vat_tu_va_bang(db, [a.id, b.id])
    assert {d["chu"] for d in den.values()} == {"Chưa giữ hàng"}

    svc.bat(bai_ghep_id=bg.id)
    den, _ = den_vat_tu_va_bang(db, [a.id, b.id])
    assert [den[a.id]["muc"], den[b.id]["muc"]] == [MUC_OK, MUC_OK]
    assert {k["tinh_trang_day"] for k in danh_gia(db, [a.id, b.id]).values()} == {"du"}

    # A có thêm bước riêng cần keo mà chưa giữ: A đỏ, B vẫn xanh.
    buoc = LsxCongDoan(lsx_id=a.id, thu_tu=2, ten="Dán", loai_buoc="may", may_id=_may(db).id,
                       don_vi_vao="to", don_vi_ra="to", so_luong_vao=200, so_luong_ra=200)
    db.add(buoc)
    db.flush()
    db.add(LsxCongDoanVatTu(lsx_cong_doan_id=buoc.id, vat_tu_id=vt.id, vat_tu_ma_snapshot=vt.ma,
                            vat_tu_ten_snapshot=vt.ten, don_vi_snapshot="kg", so_luong=5))
    db.commit()
    den, _ = den_vat_tu_va_bang(db, [a.id, b.id])
    assert den[a.id]["chu"] == "Chưa giữ hàng" and den[b.id]["muc"] == MUC_OK
    svc.bat(lsx_id=a.id)
    den, _ = den_vat_tu_va_bang(db, [a.id, b.id])
    assert den[a.id]["chu"] == "Mới giữ được một phần, còn thiếu 1 mặt hàng"


def test_xau_hon_theo_thu_tu_te_dan():
    thu_tu = ["khong_can", "du", "thieu", "chua_giu", "khong_ro"]
    for i, x in enumerate(thu_tu):
        for j, y in enumerate(thu_tu):
            assert xau_hon(x, y) == thu_tu[max(i, j)]


def test_nhieu_chu_the_mot_lan_khop_tung_chu_the(db, svc, customer):
    g = _giay(db)
    _ton(db, _giay_hang(g), 20)                       # đủ một lệnh
    a = _lenh(db, customer, ma="LSX-A", giay_id=g.id, so_to_nguyen=200)
    b = _lenh(db, customer, ma="LSX-B", giay_id=g.id, so_to_nguyen=200,
              han=HOM_NAY + timedelta(days=30))
    svc.bat(lsx_id=a.id)
    svc.bat(lsx_id=b.id)
    ket = svc.tinh_trang_day_nhieu([(a.id, None), (b.id, None)])
    assert ket[(a.id, None)]["tinh_trang_day"] == "du"
    assert ket[(b.id, None)]["tinh_trang_day"] == "thieu"
    assert ket[(b.id, None)]["can"][_giay_hang(g)] == pytest.approx(16.77, abs=0.05)
    for chu, k in ket.items():
        assert k["tinh_trang_day"] == _tt(svc, *chu)["tinh_trang_day"]


# ================== TASK 2: cửa chặn ở máy chủ ==================

ADMIN = {"username": "admin", "password": "admin123"}
GOC = "/api/xep-lich"


def _hd(client) -> dict[str, str]:
    tok = client.post("/api/auth/login", json=ADMIN).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture
def mt(client):
    """Client + phiên + khách trên cùng DB test (client dán lại ảnh seed trước)."""
    from app.db import SessionLocal

    s = SessionLocal()
    c = Customer(code="KH-9", name="Khách cửa chặn")
    s.add(c)
    s.commit()
    try:
        yield client, _hd(client), s, c
    finally:
        s.close()


def _dung_giu_cho(s) -> GiuChoService:
    return GiuChoService(s, KeHoachVatTuService(
        s, lsx_repo=LsxRepository(s), bai_ghep_repo=BaiGhepRepository(s),
        hang=VatLieuKhoService(VatLieuKhoRepository(s), DonViDoRepository(s)),
        lots=StockLotRepository(s), requests=StockRequestRepository(s),
        purchases=PurchaseRequestRepository(s), suppliers=SupplierRepository(s),
        don_vi=DonViDoRepository(s)))


def _trang_thai_lenh(s, lsx_id: int) -> str:
    from app.models.lsx import Lsx

    s.expire_all()
    return s.get(Lsx, lsx_id).trang_thai


def test_phat_hanh_lenh_thieu_bi_chan_va_trang_thai_khong_doi(mt):
    client, h, s, c = mt
    g = _giay(s)
    a = _lenh(s, c, ma="LSX-THIEU", giay_id=g.id, so_to_nguyen=200)   # kho trống
    _dung_giu_cho(s).bat(lsx_id=a.id)
    r = client.post(f"{GOC}/phat-hanh/{a.id}", headers=h)
    assert r.status_code == 409, r.text
    assert "Chưa đẩy được cụm" in r.json()["detail"]
    assert "LSX-THIEU" in r.json()["detail"] and g.ten in r.json()["detail"]
    assert _trang_thai_lenh(s, a.id) == "san_sang"


def test_chua_bat_giu_cho_cung_bi_chan(mt):
    client, h, s, c = mt
    g = _giay(s)
    _ton(s, _giay_hang(g), 100)
    a = _lenh(s, c, ma="LSX-CHUA", giay_id=g.id, so_to_nguyen=200)
    r = client.post(f"{GOC}/phat-hanh/{a.id}", headers=h)
    assert r.status_code == 409 and "chưa giữ hàng" in r.json()["detail"]
    assert _trang_thai_lenh(s, a.id) == "san_sang"


def test_day_ngay_lenh_thieu_nam_lai_kem_ly_do(mt):
    client, h, s, c = mt
    g = _giay(s)
    a = _lenh(s, c, ma="LSX-THIEU", giay_id=g.id, so_to_nguyen=200)
    _dung_giu_cho(s).bat(lsx_id=a.id)
    r = client.post(f"{GOC}/day-ngay", json={"lsx_ids": [a.id]}, headers=h)
    assert r.status_code == 200, r.text
    kq = r.json()
    assert kq["da_day"] == []
    assert kq["loi"][0]["ma"] == "LSX-THIEU" and "Chưa đẩy được" in kq["loi"][0]["ly_do"]
    assert _trang_thai_lenh(s, a.id) == "san_sang"


def test_lenh_du_thi_day_duoc(mt):
    client, h, s, c = mt
    g = _giay(s)
    _ton(s, _giay_hang(g), 100)
    a = _lenh(s, c, ma="LSX-DU", giay_id=g.id, so_to_nguyen=200)
    _dung_giu_cho(s).bat(lsx_id=a.id)
    assert client.post(f"{GOC}/phat-hanh/{a.id}", headers=h).status_code == 200
    assert _trang_thai_lenh(s, a.id) == "da_phat_hanh"


def test_lenh_khong_can_vat_tu_day_duoc(mt):
    client, h, s, c = mt
    g = _giay(s)
    a = _lenh(s, c, ma="LSX-KC", giay_id=g.id, so_to_nguyen=200, giay_o_buoc=False)
    assert client.post(f"{GOC}/phat-hanh/{a.id}", headers=h).status_code == 200


def test_nha_cho_sau_khi_man_da_tai_cua_van_chan_khong_doc_dem(mt, monkeypatch):
    """Review Focus 1: đệm còn số cũ (đủ) nhưng chỗ giữ đã bị nhả — cửa phải tính số MỚI."""
    from app.models.vat_tu_giu_cho import VatTuGiuCho
    from app.services import can_doi_cache

    client, h, s, c = mt
    g = _giay(s)
    _ton(s, _giay_hang(g), 100)
    a = _lenh(s, c, ma="LSX-NHA", giay_id=g.id, so_to_nguyen=200)
    gc = _dung_giu_cho(s)
    gc.bat(lsx_id=a.id)
    assert gc.trang_thai(lsx_id=a.id)["tinh_trang_day"] == "du"
    # Nhả thẳng vào DB, KHÔNG qua GiuChoService.tat nên đệm không bị xoá.
    s.query(VatTuGiuCho).filter(VatTuGiuCho.lsx_id == a.id).delete()
    from app.models.lsx import Lsx
    s.get(Lsx, a.id).giu_cho_bat = False
    s.commit()

    def cam_doc_dem(*_a, **_k):
        raise AssertionError("cửa chặn không được đọc đệm can_doi")

    monkeypatch.setattr(can_doi_cache, "lay_hoac_tinh", cam_doc_dem)
    r = client.post(f"{GOC}/phat-hanh/{a.id}", headers=h)
    assert r.status_code == 409, r.text
    assert _trang_thai_lenh(s, a.id) == "san_sang"


def test_phat_hanh_cap_nhat_khong_co_cua_nay():
    import inspect

    from app.services.xep_lich.service import XepLichLenhService

    assert "tinh_trang_day" not in inspect.getsource(XepLichLenhService.phat_hanh_cap_nhat)
