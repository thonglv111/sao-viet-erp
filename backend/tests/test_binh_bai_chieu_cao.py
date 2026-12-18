"""Bình bài có CHIỀU CAO (18/12/2026) — gõ dài × rộng × cao của hộp, máy trải ra tấm rồi bình.

Spec: docs/superpowers/specs/2026-12-18-binh-bai-chieu-cao-design.md
"""
from __future__ import annotations

from math import floor
from types import SimpleNamespace

import pytest

from app.services.thanh_phan_engine import (
    binh_bai_con, binh_bai_layout, compute_phieu, dien_tich_moi_con_mm2, dien_tich_tam_mm2,
    kich_thuoc_tp_chu, tam_de_binh,
)

ADMIN = {"username": "admin", "password": "admin123"}


def _cu(kho_d, kho_r, d, r, chua_d=0.0, chua_r=0.0):
    """Bản bình bài TRƯỚC khi có ô Cao — chép nguyên để so từng con."""
    ud, ur = max(kho_d - chua_d, 0.0), max(kho_r - chua_r, 0.0)
    if min(d, r, ud, ur) <= 0:
        return 0, 0, 0, False

    def sc(u, c):
        return max(floor(u / c), 0) if c > 0 and u > 0 else 0
    s_rows, s_cols, r_rows, r_cols = sc(ud, d), sc(ur, r), sc(ud, r), sc(ur, d)
    if r_rows * r_cols > s_rows * s_cols:
        rows, cols, rot = r_rows, r_cols, True
    else:
        rows, cols, rot = s_rows, s_cols, False
    if rows * cols == 0:
        return 0, 0, 0, rot
    return rows * cols, rows, cols, rot


@pytest.mark.parametrize("kho_d,kho_r,d,r,cd,cr", [
    (650, 430, 90, 54, 0, 0), (1090, 800, 210, 140, 30, 30), (1020, 720, 100, 43, 44, 20),
    (100, 100, 200, 50, 0, 0), (1023.5, 595, 340, 150, 0, 0), (790, 1090, 88.9, 50.8, 12, 10),
])
def test_cao_bang_0_ra_y_het_ham_cu(kho_d, kho_r, d, r, cd, cr):
    cu = _cu(kho_d, kho_r, d, r, cd, cr)
    for cao in (0, None):
        lay = binh_bai_layout(kho_in_dai=kho_d, kho_in_rong=kho_r, dai_tp=d, rong_tp=r,
                              cao_tp=cao or 0, chua_dai_mm=cd, chua_rong_mm=cr)
        assert (lay["con"], lay["rows"], lay["cols"], lay["rotated"]) == cu
        assert lay["long_mm"] == 0 and lay["long_truc"] is None
        assert lay["piece_dai"] == d and lay["piece_rong"] == r


def test_tam_de_binh_tiramisu():
    t = tam_de_binh(340, 150, 305)
    assert t["dai"] == pytest.approx(1003)       # 2×(340+150) + 23 tai dán
    assert t["rong"] == pytest.approx(575)       # 305 + 1,8 × 150
    assert t["long"] == pytest.approx(135)       # 0,9 × 150
    # không cao: tấm là chính dài × rộng
    assert tam_de_binh(210, 148, 0) == {"dai": 210, "rong": 148, "long": 0.0}
    assert dien_tich_tam_mm2(210, 148, 0) == 210 * 148


def test_tiramisu_mot_con_tren_to_1023_5_x_595():
    lay = binh_bai_layout(kho_in_dai=1023.5, kho_in_rong=595, dai_tp=340, rong_tp=150, cao_tp=305)
    assert lay["con"] == 1
    assert lay["piece_dai"] == pytest.approx(1003) and lay["piece_rong"] == pytest.approx(575)
    assert lay["cao_tp"] == 305
    assert lay["long_truc"] is None            # một con thì không có gì lồng


def test_long_lam_tang_so_con_95_95_240_tren_to_415_x_750():
    chua = dict(chua_dai_mm=10, chua_rong_mm=10)          # chừa của máy
    lay = binh_bai_layout(kho_in_dai=415, kho_in_rong=750, dai_tp=95, rong_tp=95, cao_tp=240, **chua)
    assert lay["piece_dai"] == pytest.approx(403) and lay["piece_rong"] == pytest.approx(411)
    assert lay["con"] == 2
    assert lay["long_truc"] == "rong" and lay["long_mm"] == pytest.approx(85.5)
    # bình hình chữ nhật thường (không lồng) cùng tấm chỉ ra 1
    assert binh_bai_con(kho_in_dai=415, kho_in_rong=750, dai_tp=403, rong_tp=411, **chua) == 1


def test_thu_ca_hai_huong_dat_tam():
    # Tờ dựng đứng (dài 750, rộng 415): tấm phải xoay mới lồng được dọc trục DÀI của tờ.
    lay = binh_bai_layout(kho_in_dai=750, kho_in_rong=415, dai_tp=95, rong_tp=95, cao_tp=240,
                          chua_dai_mm=10, chua_rong_mm=10)
    assert lay["con"] == 2 and lay["rotated"] is True and lay["long_truc"] == "dai"


def test_phieu_tinh_gia_dung_cung_ham_voi_bo_binh_bai():
    tp = {
        "ten": "Hộp", "so_to_per_sp": 1, "quy_cach_in": "mot_mat", "con_auto": True,
        "dai_thanh_pham": 95, "rong_thanh_pham": 95, "cao_thanh_pham": 240,
        "kho_in_dai": 415, "kho_in_rong": 750, "kho_dai": 830, "kho_rong": 750, "gsm": 300,
        "giay_ten": "Ivory 300", "don_gia_giay": 5000, "don_gia_don_vi": "to",
        "nguon_giay": "cong_ty", "so_mau_a": 4, "so_mau_b": 0, "co_in": True,
    }
    res = compute_phieu(so_luong=1000, thanh_phans=[tp])
    cu = compute_phieu(so_luong=1000, thanh_phans=[{**tp, "cao_thanh_pham": 0}])
    con_hop = res["meta"]["components"][0]["con"]
    lay = binh_bai_layout(kho_in_dai=415, kho_in_rong=750, dai_tp=95, rong_tp=95, cao_tp=240)
    assert con_hop == lay["con"] == 2
    # cao = 0: tờ 415×750 chứa nhiều con 95×95 hơn nhiều; số này không đổi so với trước
    assert cu["meta"]["components"][0]["con"] == _cu(415, 750, 95, 95)[0]


def test_lenh_san_xuat_binh_lai_ra_cung_so_con_voi_phieu(client):
    from app.db import SessionLocal
    db = SessionLocal()
    from app.repositories.audit_repo import AuditLogRepository
    from app.repositories.document_sequence_repo import DocumentSequenceRepository
    from app.repositories.lsx_repo import LsxRepository
    from app.services.sequence_service import SequenceService
    from app.services.lsx_service import LsxService

    svc = LsxService(db, LsxRepository(db), AuditLogRepository(db),
                     SequenceService(DocumentSequenceRepository(db)))
    qc = {"kho_in_dai": 1023.5, "kho_in_rong": 595, "dai_thanh_pham": 340, "rong_thanh_pham": 150,
          "quy_cach_in": "mot_mat", "con_auto": True}
    lsx = SimpleNamespace(quy_cach_json=qc, so_con=0, cong_doans=[])
    moi, doi = svc.ap_quy_cach(lsx, {"cao_thanh_pham": 305})
    assert "cao_thanh_pham" in doi and moi["cao_thanh_pham"] == 305
    assert lsx.so_con == binh_bai_con(kho_in_dai=1023.5, kho_in_rong=595, dai_tp=340, rong_tp=150,
                                      cao_tp=305, chua_dai_mm=moi["chua_dai"],
                                      chua_rong_mm=moi["chua_rong"]) == 1
    # sửa tay về không cao thì quay lại cách bình cũ
    qc2 = dict(moi)
    lsx2 = SimpleNamespace(quy_cach_json=qc2, so_con=1, cong_doans=[])
    moi2, _ = svc.ap_quy_cach(lsx2, {"cao_thanh_pham": 0})
    assert lsx2.so_con == _cu(1023.5, 595, 340, 150)[0]


def test_api_binh_bai_nhan_cao_va_tinh_hieu_suat(client):
    token = client.post("/api/auth/login", json=ADMIN).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    r = client.post("/api/tinh-gia/binh-bai", headers=h, json={
        "kho_in_dai": 415, "kho_in_rong": 750, "dai_thanh_pham": 95, "rong_thanh_pham": 95,
        "cao_thanh_pham": 240, "chua_dai_mm": 10, "chua_rong_mm": 10})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["con"] == 2 and j["long_truc"] == "rong" and j["cao_tp"] == 240
    assert 0 < j["hieu_suat"] <= 100
    # không gửi cao: hành vi cũ
    r0 = client.post("/api/tinh-gia/binh-bai", headers=h, json={
        "kho_in_dai": 650, "kho_in_rong": 450, "dai_thanh_pham": 100, "rong_thanh_pham": 80})
    assert r0.status_code == 200 and r0.json()["long_truc"] is None


def test_kich_thuoc_chu_va_kho_bao_gia():
    from app.services.quotation_service import _kho_tp
    assert kich_thuoc_tp_chu(340, 150, 305) == "340×150×305 mm"
    assert kich_thuoc_tp_chu(210, 148, 0) == "210×148 mm"
    assert kich_thuoc_tp_chu(0, 148, 5) == ""
    assert _kho_tp(SimpleNamespace(dai_thanh_pham=340, rong_thanh_pham=150, cao_thanh_pham=305)) == "340×150×305mm"
    assert _kho_tp(SimpleNamespace(dai_thanh_pham=205, rong_thanh_pham=145, cao_thanh_pham=0)) == "205×145mm"
    assert _kho_tp(SimpleNamespace(dai_thanh_pham=205, rong_thanh_pham=145)) == "205×145mm"


def test_bien_cao_tp_met_va_dien_tich_moi_con():
    from app.services.bien_cong_thuc import ngu_canh_lenh
    assert ngu_canh_lenh({"cao_thanh_pham": 305})["cao_tp"] == pytest.approx(0.305)
    assert ngu_canh_lenh({})["cao_tp"] == 0
    # từ 2 con lồng nhau, mỗi con chiếm tấm trừ phần chồng
    a = tam_de_binh(95, 95, 240)
    assert dien_tich_moi_con_mm2(95, 95, 240, 1) == pytest.approx(a["dai"] * a["rong"])
    assert dien_tich_moi_con_mm2(95, 95, 240, 2) == pytest.approx(a["dai"] * (a["rong"] - a["long"]))
    assert dien_tich_moi_con_mm2(95, 95, 0, 2) == 95 * 95
