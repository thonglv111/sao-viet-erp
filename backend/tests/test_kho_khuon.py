"""Kho nhận mặt hàng khuôn (Task 8, kế hoạch bốn loại khuôn, 12/12/2026).

Khuôn là `hang_loai="khuon"`: mỗi khuôn một cái, không đổi đơn vị, không xuất âm. Dòng khuôn nằm trong
kho không được làm vỡ Kế hoạch vật tư, báo cáo kho, tồn kho theo nhóm, mã QR lô hay xuất MISA.
"""
from __future__ import annotations

from datetime import date

import pytest

from app.db import SessionLocal
from app.models.khuon_be import KhuonBe
from app.models.kho_hang import KhoHang
from app.models.stock_lot import StockLot
from app.services.khuon_kho import dang_o_kho
from tests.test_kho_de_nghi import _admin, _approved_request, _login, _nhap, _setup


def _khuon(ma="KB-K001", loai="khuon_be") -> int:
    with SessionLocal() as db:
        k = db.query(KhuonBe).filter(KhuonBe.ma == ma).first()
        if k is None:
            k = KhuonBe(ma=ma, ten=f"Khuôn {ma}", loai=loai)
            db.add(k)
            db.commit()
        return k.id


def _kho(ten="Kho khuôn thử") -> int:
    with SessionLocal() as db:
        k = db.query(KhoHang).filter(KhoHang.ten == ten).first()
        if k is None:
            k = KhoHang(ma=f"KK-{ten[-3:]}", ten=ten)
            db.add(k)
            db.commit()
        return k.id


def _lo_khuon(khuon_id: int, kho_id: int, vi_tri: str | None = "Kệ A2", sl=1.0) -> int:
    with SessionLocal() as db:
        lo = StockLot(ma_lo=f"LOT-KHUON-{khuon_id}-{kho_id}-{sl:g}", hang_loai="khuon", hang_id=khuon_id,
                      kho_id=kho_id, vi_tri=vi_tri, ngay_nhap=date(2026, 12, 1), don_gia_nhap=0,
                      sl_ban_dau=1.0, sl_con_lai=sl)
        db.add(lo)
        db.commit()
        return lo.id


def test_dang_o_kho_doc_theo_lo_con_ton(client):
    a, b = _khuon("KB-D001"), _khuon("KB-D002")
    kho = _kho()
    _lo_khuon(a, kho, "Kệ B3")
    _lo_khuon(b, kho, sl=0.0)           # đã xuất hết: không còn ở kho
    with SessionLocal() as db:
        ra = dang_o_kho(db, [a, b])
    assert set(ra) == {a}
    assert ra[a]["vi_tri"] == "Kệ B3" and ra[a]["kho_ten"] == "Kho khuôn thử"


def test_khuon_la_mat_hang_cua_kho_dem_theo_cai(client):
    from app.repositories.don_vi_do_repo import DonViDoRepository
    from app.repositories.vat_lieu_kho_repo import VatLieuKhoRepository
    from app.services.vat_lieu_kho_service import VatLieuKhoService

    k = _khuon("KB-M001")
    with SessionLocal() as db:
        assert VatLieuKhoRepository(db).get("khuon", k).ma == "KB-M001"
        svc = VatLieuKhoService(VatLieuKhoRepository(db), DonViDoRepository(db))
        r = svc.don_vi_cua_mat_hang("khuon", k)
        assert r["don_vi_goc"] == "cai" and [d["ma"] for d in r["ds"]] == ["cai"]
        q = svc.quy_ve_goc("khuon", k, "cai", 1)
        assert q["sl_goc"] == 1 and q["don_vi_goc"] == "cai"
        # Ô chọn hàng của Yêu cầu mua và nhà cung cấp không thấy khuôn; ô của Kho thấy.
        assert not [r for r in svc.tim_mat_hang("KB-M001") if r["hang_loai"] == "khuon"]
        thay = [r for r in svc.tim_mat_hang("KB-M001", gom_khuon=True) if r["hang_loai"] == "khuon"]
        assert thay and thay[0]["nhom"] == "Khuôn" and thay[0]["hang_id"] == k


# --- Điều dễ sai 4: khuôn trong kho + yêu cầu mua khuôn đang mở không làm vỡ các màn kho ---------

def _dung_khuon_trong_kho_va_ycmh() -> tuple[int, int]:
    from app.models.purchase import DPR_OPEN, DepartmentPurchaseRequest, DepartmentPurchaseRequestLine

    k = _khuon("KB-V4-1")
    kho = _kho("Kho khuôn V4")
    _lo_khuon(k, kho, "Kệ V4")
    with SessionLocal() as db:
        dpr = DepartmentPurchaseRequest(
            code="YCMH-KHUON-V4", status=DPR_OPEN, source_type="khuon", requesting_department_id=None,
            purpose="Mua khuôn", needed_date=date(2026, 12, 20))
        dpr.lines.append(DepartmentPurchaseRequestLine(
            hang_loai="khuon", hang_id=k, item_name="Khuôn KB-V4-1", unit="cai", quantity=1))
        db.add(dpr)
        db.commit()
    return k, kho


@pytest.mark.parametrize("duong", [
    "/api/ke-hoach-vat-tu/can-doi",
    "/api/ke-hoach-vat-tu/theo-lenh",
    "/api/ke-hoach-vat-tu/luoi?xem=lenh",
    "/api/ke-hoach-vat-tu/luoi?xem=hang",
    "/api/ke-hoach-vat-tu/luoi/xuat.xlsx",
    "/api/kho/phieu/lo/ton-nhom?kho_id={kho}",
    "/api/kho/phieu/lo/ton-khoa?kho_id={kho}&hang_loai=vat_tu&hang_id=1",
    "/api/kho/phieu/lo/danh-sach?kho_id={kho}",
    "/api/kho/phieu/lo/du-bao?kho_id={kho}",
    "/api/kho/bao-cao/dong",
    "/api/kho/bao-cao/nxt?tu=2026-12-01&den=2026-12-31",
    "/api/kho/bao-cao/chuyen-kho",
    "/api/kho/bao-cao/export.xlsx?loai=NHAP",
    "/api/kho/bao-cao/nxt/export.xlsx?tu=2026-12-01&den=2026-12-31",
    "/api/kho/bao-cao/chuyen-kho/export.xlsx",
    "/api/kho/bao-cao/thanh-pham-chua-gia-goc",
    "/api/misa/vat-tu.xlsx",
    "/api/vat-lieu-kho/mat-hang?size=50",
])
def test_khuon_trong_kho_khong_lam_vo_man_nao(client, duong):
    k, kho = _dung_khuon_trong_kho_va_ycmh()
    r = client.get(duong.format(kho=kho), headers=_admin(client))
    assert r.status_code == 200, f"{duong}: {r.status_code} {r.text[:300]}"
    if "ke-hoach-vat-tu" in duong and "xlsx" not in duong:
        # Khuôn không phải vật tư thiếu: Kế hoạch vật tư không có dòng khuôn.
        assert "KB-V4-1" not in r.text and '"khuon"' not in r.text


def test_bao_cao_dong_ghi_loai_hang_khuon(client):
    k, kho = _dung_khuon_trong_kho_va_ycmh()
    r = client.get(f"/api/kho/phieu/lo/ton-nhom?kho_id={kho}", headers=_admin(client))
    assert r.status_code == 200, r.text
    assert "Khuôn" in r.text and "KB-V4-1" in r.text


def test_ma_qr_lo_khuon_ky_va_doc_duoc(client):
    from app.services.qr_token import verify_scan

    k, kho = _dung_khuon_trong_kho_va_ycmh()
    r = client.get(f"/api/kho/phieu/mat-hang/khuon/{k}/qr-token", params={"kho_id": kho}, headers=_admin(client))
    assert r.status_code == 200, r.text
    assert verify_scan(r.json()["token"]) == (kho, "khuon", k)


# --- Luồng thật qua API: yêu cầu nhập khuôn khai tay → phiếu → ghi sổ ---------------------------

def _de_nghi(client, kho_id, loai, khuon_id, qty=1, *, mong=201):
    r = client.post("/api/kho/de-nghi", headers=_login(client, "t_denghi"), json={
        "loai": loai, "kho_id": kho_id,
        "lines": [{"hang_loai": "khuon", "hang_id": khuon_id, "dvt": "cai", "sl_de_nghi": qty}]})
    assert r.status_code == mong, r.text
    return r.json()


def _phieu(client, kho_id, req, so_luong=1, *, vi_tri=None, mong=201, lot_id=None):
    dong = {"request_line_id": req["lines"][0]["id"], "so_luong": so_luong}
    if vi_tri:
        dong["vi_tri"] = vi_tri
    if lot_id:
        dong["lot_id"] = lot_id
    r = client.post("/api/kho/phieu", headers=_login(client, "t_thukho"),
                    json={"request_id": req["id"], "kho_id": kho_id, "lines": [dong]})
    assert r.status_code == mong, r.text
    return r.json()


def _ghi_so(client, vid, *, mong=200):
    r = client.post(f"/api/kho/phieu/{vid}/ghi-so", headers=_login(client, "t_thukho"))
    assert r.status_code == mong, r.text
    return r


def test_nhap_khuon_khai_tay_co_ton_1_tai_vi_tri_da_chon(client):
    kho_id, _ = _setup(client)
    k = _khuon("KB-N001")
    req = _de_nghi(client, kho_id, "NHAP", k)
    _ghi_so(client, _phieu(client, kho_id, req, vi_tri="Kệ C4")["id"])
    with SessionLocal() as db:
        co = dang_o_kho(db, [k])[k]
    assert co["kho_id"] == kho_id and co["vi_tri"] == "Kệ C4"
    with SessionLocal() as db:
        lo = db.query(StockLot).filter(StockLot.hang_loai == "khuon", StockLot.hang_id == k).one()
        assert float(lo.sl_con_lai) == 1.0 and lo.don_vi_goc == ""


def test_nhap_hai_cai_khuon_bi_chan(client):
    kho_id, _ = _setup(client)
    k = _khuon("KB-N002")
    r = client.post("/api/kho/de-nghi", headers=_login(client, "t_denghi"), json={
        "loai": "NHAP", "kho_id": kho_id,
        "lines": [{"hang_loai": "khuon", "hang_id": k, "dvt": "cai", "sl_de_nghi": 2}]})
    assert r.status_code == 400, r.text
    assert "số lượng phải là 1" in r.text
    # Dòng yêu cầu đúng 1 cái nhưng phiếu ghi 2 cũng bị chặn.
    req = _de_nghi(client, kho_id, "NHAP", k)
    r = client.post("/api/kho/phieu", headers=_login(client, "t_thukho"), json={
        "request_id": req["id"], "kho_id": kho_id,
        "lines": [{"request_line_id": req["lines"][0]["id"], "so_luong": 2}]})
    assert r.status_code == 400, r.text
    assert "số lượng phải là 1" in r.text


def test_khuon_dang_trong_kho_khong_nhap_lan_nua(client):
    kho_id, _ = _setup(client)
    k = _khuon("KB-N003")
    _ghi_so(client, _phieu(client, kho_id, _de_nghi(client, kho_id, "NHAP", k))["id"])
    r = client.post("/api/kho/de-nghi", headers=_login(client, "t_denghi"), json={
        "loai": "NHAP", "kho_id": kho_id,
        "lines": [{"hang_loai": "khuon", "hang_id": k, "dvt": "cai", "sl_de_nghi": 1}]})
    assert r.status_code == 400, r.text
    assert "KB-N003 đang có trong" in r.json()["detail"]


def test_hai_phieu_nhap_cung_khuon_phieu_ghi_so_sau_bi_chan(client):
    kho_id, _ = _setup(client)
    k = _khuon("KB-N004")
    kho_2 = _kho("Kho khuôn 3")
    p1 = _phieu(client, kho_id, _de_nghi(client, kho_id, "NHAP", k))
    p2 = _phieu(client, kho_2, _de_nghi(client, kho_2, "NHAP", k))       # cả hai còn nháp: lập được
    _ghi_so(client, p1["id"])
    r = _ghi_so(client, p2["id"], mong=400)
    assert "KB-N004 đang có trong" in r.json()["detail"]
    with SessionLocal() as db:
        assert db.query(StockLot).filter(StockLot.hang_loai == "khuon", StockLot.hang_id == k).count() == 1


def test_xuat_khuon_khong_co_ton_bi_chan_ke_ca_khi_bat_xuat_am(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "xuat_kho_am", True)
    kho_id, _ = _setup(client)
    k = _khuon("KB-N005")
    req = _de_nghi(client, kho_id, "XUAT", k)
    r = client.post("/api/kho/phieu", headers=_login(client, "t_thukho"), json={
        "request_id": req["id"], "kho_id": kho_id,
        "lines": [{"request_line_id": req["lines"][0]["id"], "so_luong": 1}]})
    # Không có lô để xuất: lập phiếu không chọn lô là xuất âm, khuôn không được phép.
    assert r.status_code in (400, 409), r.text
    with SessionLocal() as db:
        assert db.query(StockLot).filter(StockLot.hang_loai == "khuon", StockLot.hang_id == k).count() == 0


def test_dieu_chuyen_khuon_sang_kho_khac_duoc(client):
    kho_id, _ = _setup(client)
    kho_2 = _kho("Kho khuôn 2")
    k = _khuon("KB-N006")
    _ghi_so(client, _phieu(client, kho_id, _de_nghi(client, kho_id, "NHAP", k), vi_tri="Kệ 1")["id"])
    r = client.post("/api/kho/dieu-chuyen", headers=_login(client, "t_thukho"), json={
        "kho_nguon_id": kho_id, "kho_den_id": kho_2, "items": [{"hang_loai": "khuon", "hang_id": k, "so_luong": 1}]})
    assert r.status_code in (200, 201), r.text
    with SessionLocal() as db:
        assert dang_o_kho(db, [k])[k]["kho_id"] == kho_2


def test_khuon_con_ton_hay_da_co_phieu_khong_xoa_han_duoc(client):
    kho_id, _ = _setup(client)
    k = _khuon("KB-N007")
    h = _admin(client)
    r = client.get(f"/api/danh-muc/khuon_be/{k}/kiem-xoa", headers=h)
    assert r.status_code == 200 and r.json()["xoa_han_duoc"] is True, r.text
    _ghi_so(client, _phieu(client, kho_id, _de_nghi(client, kho_id, "NHAP", k))["id"])
    r = client.get(f"/api/danh-muc/khuon_be/{k}/kiem-xoa", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["xoa_han_duoc"] is False
    assert any("lô còn tồn" in c for c in r.json()["chan"]) and any("phiếu kho" in c for c in r.json()["chan"])
