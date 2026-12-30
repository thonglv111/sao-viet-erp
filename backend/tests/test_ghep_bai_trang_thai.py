"""Trạng thái bài và lệnh con: Sẵn sàng, Mở lại, phát hành, thu hồi, huỷ đơn (spec 2026-12-23
mục 5.5, 6.6, 8)."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import delete, select

from app import db_migrations
from app.db import SessionLocal
from app.models.audit import AuditLog
from app.models.bai_ghep import BaiGhep, BaiGhepThanhVien
from app.models.bai_ghep_cong_doan import BaiGhepCongDoan
from app.models.cong_doan import CongDoan
from app.models.department import Department
from app.models.khuon_be import KhuonBe
from app.models.lsx import (
    TT_CHO_BO_SUNG, TT_DA_DONG, TT_DA_LAP_KE_HOACH, TT_DA_PHAT_HANH, TT_NHAP, TT_SAN_SANG, Lsx, LsxCongDoan,
)
from app.models.notification import Notification
from app.models.order import Order
from app.models.stock_request import REQ_APPROVED, REQ_XUAT, StockRequest, StockRequestLine
from app.services.lsx_service import LsxConflict, LsxService
from app.services.xep_lich.service import XepLichLenhService
from tests.test_duong_nong import _login
from tests.test_ghep_bai_trong_lenh import API, BUOC_HOP, _ghep, _lsx, _nen, _ok


def _du(ids, i, *, bo_phan=True, buoc=BUOC_HOP, ai="lam", qc=None) -> int:
    """Lệnh đủ dữ liệu để Sẵn sàng (trừ thứ bài lo)."""
    lsx_id = _lsx(ids, i, ai=ai, buoc=buoc, phieu_thanh_phan_id=900 + i,
                  han_giao_khach=date(2027, 1, 20),
                  qc={"dai_thanh_pham": 200, "rong_thanh_pham": 100, **(qc or {})})
    if bo_phan:
        db = SessionLocal()
        try:
            for cd in db.get(Lsx, lsx_id).cong_doans:
                cd.department_id = ids["phong"]
            db.commit()
        finally:
            db.close()
    return lsx_id


def _bai_du(client, so_lenh=2, **kw):
    """Bài đủ dữ liệu (đã nhập số con); trả `(ids, h, lsx_ids, bài)`."""
    ids = _nen()
    lsx_ids = [_du(ids, i, **kw) for i in range(1, so_lenh + 1)]
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, lsx_ids))
    bai = _ok(client.put(f"{API}/{bai['id']}", headers=h, json={
        "so_con": [{"lsx_id": i, "so_con_tren_to": 8} for i in lsx_ids]}))
    return ids, h, lsx_ids, bai


def _tt(client, h, bai_id, trang_thai="san_sang"):
    return client.post(f"{API}/{bai_id}/trang-thai", headers=h, json={"trang_thai": trang_thai})


def _trang_thai(bai_id, lsx_ids) -> tuple[str, list[str]]:
    db = SessionLocal()
    try:
        return db.get(BaiGhep, bai_id).trang_thai, [db.get(Lsx, i).trang_thai for i in lsx_ids]
    finally:
        db.close()


def _buoc(db, lsx_id, cong_doan_id):
    return db.scalar(select(LsxCongDoan).where(
        LsxCongDoan.lsx_id == lsx_id, LsxCongDoan.cong_doan_id == cong_doan_id))


def _routing(client, h, lsx_id, sua):
    goc = _ok(client.get(f"/api/lsx/{lsx_id}", headers=h))
    rows = [{k: c[k] for k in ("step_key", "cong_doan_id", "ten", "nhom", "loai_buoc",
                               "department_id")} for c in goc["cong_doans"]]
    return client.put(f"/api/lsx/{lsx_id}/routing", headers=h, json={"cong_doans": sua(rows)})


# --- Sẵn sàng / Mở lại -----------------------------------------------------------

def test_san_sang_mot_lan_doi_ca_bai_va_lenh_roi_mo_lai(client):
    ids, h, lsx_ids, bai = _bai_du(client)
    r = _ok(_tt(client, h, bai["id"]))
    assert r["trang_thai"] == TT_SAN_SANG and r["thieu"] == []
    assert _trang_thai(bai["id"], lsx_ids) == (TT_SAN_SANG, [TT_SAN_SANG] * 2)

    _ok(_tt(client, h, bai["id"], "nhap"))
    assert _trang_thai(bai["id"], lsx_ids) == (TT_NHAP, [TT_NHAP] * 2)


def test_thieu_o_lenh_con_thi_neu_ma_lenh_va_buoc(client):
    ids, h, (a, b), bai = _bai_du(client)
    db = SessionLocal()
    try:
        dan = _buoc(db, b, ids["GB-DAN"])
        dan.department_id = None
        key = dan.step_key
        db.commit()
    finally:
        db.close()
    r = _tt(client, h, bai["id"])
    assert r.status_code == 409, r.text
    thieu = r.json()["detail"]["thieu"]
    assert [(t["ma"], t["lsx_id"], t["step_key"]) for t in thieu] == [("thieu_bo_phan", b, key)]
    assert thieu[0]["chu"].startswith("LSX-GB-2")
    assert _trang_thai(bai["id"], [a, b]) == (TT_NHAP, [TT_NHAP] * 2)


def test_lenh_ket_thuc_o_in_thi_khong_san_sang(client):
    ids = _nen()
    a, b = _du(ids, 1, buoc=("GB-CTP", "GB-IN")), _du(ids, 2)
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b]))
    _ok(client.put(f"{API}/{bai['id']}", headers=h, json={
        "so_con": [{"lsx_id": i, "so_con_tren_to": 8} for i in (a, b)]}))
    r = _tt(client, h, bai["id"])
    assert r.status_code == 409, r.text
    assert any(t["chu"] == "LSX-GB-1 chưa có công đoạn sau In để tách hàng" and t["lsx_id"] == a
               for t in r.json()["detail"]["thieu"]), r.text


def test_giay_khac_nhau_va_con_vuot_toi_da_van_san_sang(client):
    ids = _nen()
    a, b = _du(ids, 1), _du(ids, 2, qc={"giay_id": 2, "dai_thanh_pham": 900,
                                        "rong_thanh_pham": 900})
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b]))
    _ok(client.put(f"{API}/{bai['id']}", headers=h, json={
        "giay_id": 1, "kho_in_dai": 790, "kho_in_rong": 545,
        "so_con": [{"lsx_id": i, "so_con_tren_to": 99} for i in (a, b)]}))
    assert _ok(_tt(client, h, bai["id"]))["trang_thai"] == TT_SAN_SANG


def test_doi_thang_lenh_con_thi_409(client):
    ids, h, (a, _b), bai = _bai_du(client)
    r = client.post(f"/api/lsx/{a}/trang-thai", headers=h, json={"trang_thai": "san_sang"})
    assert r.status_code == 409 and r.json()["detail"] == f"Lệnh nằm trong {bai['ma']}, bấm ở bài"


# --- lệnh trong bài không bao giờ Chờ bổ sung ------------------------------------

def test_chi_mot_cho_trong_code_dua_lenh_ve_cho_bo_sung():
    goc = Path(__file__).resolve().parents[1] / "app" / "services"
    cho = [p.name for p in goc.rglob("*.py")
           for _ in re.findall(r"trang_thai = TT_CHO_BO_SUNG", p.read_text(encoding="utf-8"))]
    assert cho == ["lsx_service.py"]


def test_luu_lenh_con_khi_bai_nhap_khong_nhay_cho_bo_sung(client):
    """Review Focus 5: bộ phận và khuôn của bước làm chung là việc của bài."""
    ids, h, (a, b), bai = _bai_du(client, bo_phan=False)
    db = SessionLocal()
    try:
        cd = db.get(CongDoan, ids["GB-CTP"])
        cd.requires_tooling, cd.tooling_types = True, ["khuon_be"]
        db.commit()
    finally:
        db.close()
    r = client.put(f"/api/lsx/{a}", headers=h, json={"so_luong_dat": 1200})
    assert r.status_code == 200, r.text
    assert r.json()["trang_thai"] == TT_NHAP
    thieu = r.json()["thieu"]
    assert "thieu_khuon" not in thieu and "thieu_giay" not in thieu
    r = _routing(client, h, a, lambda rows: rows)
    assert r.status_code == 200, r.text
    assert _trang_thai(bai["id"], [a, b]) == (TT_NHAP, [TT_NHAP] * 2)


def test_bai_san_sang_ma_phat_sinh_thieu_thi_ca_bai_ve_nhap(client):
    ids, h, (a, b), bai = _bai_du(client)
    _ok(_tt(client, h, bai["id"]))
    r = _routing(client, h, a, lambda rows: [
        {**x, "department_id": None} if x["cong_doan_id"] == ids["GB-DAN"] else x for x in rows])
    assert r.status_code == 200, r.text
    assert _trang_thai(bai["id"], [a, b]) == (TT_NHAP, [TT_NHAP] * 2)


def test_go_bo_phan_o_buoc_chung_thi_ca_bai_ve_nhap(client):
    ids, h, lsx_ids, bai = _bai_du(client)
    _ok(_tt(client, h, bai["id"]))
    sd = _ok(client.get(f"{API}/{bai['id']}/so-do", headers=h))
    _ok(client.put(f"{API}/{bai['id']}/buoc/{sd['gop'][0]['step_key']}", headers=h,
                   json={"department_id": None}))
    assert _trang_thai(bai["id"], lsx_ids) == (TT_NHAP, [TT_NHAP] * 2)


def test_buoc_chung_can_khuon_thi_bai_doi_khuon(client):
    ids, h, lsx_ids, bai = _bai_du(client)
    db = SessionLocal()
    try:
        cd = db.get(CongDoan, ids["GB-CTP"])
        cd.requires_tooling, cd.tooling_types = True, ["khuon_be"]
        khuon = KhuonBe(ma="KB-TT-1", ten="Khuôn", loai="khuon_be")
        db.add(khuon)
        db.commit()
        khuon_id = khuon.id
    finally:
        db.close()
    thieu = _tt(client, h, bai["id"]).json()["detail"]["thieu"]
    assert [t["ma"] for t in thieu] == ["thieu_khuon_chung"]
    _ok(client.put(f"{API}/{bai['id']}/buoc/{thieu[0]['step_key']}", headers=h,
                   json={"khuon_be_ids": [khuon_id]}))
    _ok(_tt(client, h, bai["id"]))


# --- phát hành / thu hồi ----------------------------------------------------------

@pytest.fixture
def du_vat_tu(monkeypatch):
    """Cửa "đủ vật tư" có test riêng (`test_xep_lich_du_vat_tu.py`)."""
    monkeypatch.setattr(XepLichLenhService, "_chan_chua_du_vat_tu", lambda self, cum: None)


def _phat_hanh(client, lsx_id):
    return client.post(f"/api/xep-lich/phat-hanh/{lsx_id}",
                       headers=_login(client, "admin", "admin123"))


def test_bai_con_nhap_thi_khong_phat_hanh(client, du_vat_tu):
    ids, h, (a, b), bai = _bai_du(client)
    r = _phat_hanh(client, a)
    assert r.status_code == 409 and bai["ma"] in r.json()["detail"], r.text


def test_phat_hanh_thu_hoi_rut_san_sang_phat_hanh_lai(client, du_vat_tu):
    ids, h, (a, b, c), bai = _bai_du(client, 3)
    admin = _login(client, "admin", "admin123")
    _ok(_tt(client, h, bai["id"]))
    r = _phat_hanh(client, a)
    assert r.status_code == 200, r.text
    assert _trang_thai(bai["id"], [a, b, c]) == (TT_DA_PHAT_HANH, [TT_DA_PHAT_HANH] * 3)

    r = client.delete(f"/api/xep-lich/phat-hanh/{a}?ly_do=thiếu khổ", headers=admin)
    assert r.status_code == 200, r.text
    assert _trang_thai(bai["id"], [a, b, c]) == (TT_SAN_SANG, [TT_SAN_SANG] * 3)

    _ok(client.delete(f"{API}/{bai['id']}/lenh/{c}", headers=h))
    assert _trang_thai(bai["id"], [a, b, c]) == (TT_NHAP, [TT_NHAP] * 3)
    _ok(_tt(client, h, bai["id"]))
    r = _phat_hanh(client, b)
    assert r.status_code == 200, r.text
    assert _trang_thai(bai["id"], [a, b, c]) == (
        TT_DA_PHAT_HANH, [TT_DA_PHAT_HANH, TT_DA_PHAT_HANH, TT_NHAP])


# --- huỷ đơn (5.5) ------------------------------------------------------------------

def _huy_don(client, order_id):
    return client.post(f"/api/orders/{order_id}/cancel", headers=_login(client, "admin", "admin123"),
                       json={"reason": "khách đổi ý", "fault": "khach"})


def _con(lsx_ids) -> list[bool]:
    db = SessionLocal()
    try:
        return [db.get(Lsx, i) is not None for i in lsx_ids]
    finally:
        db.close()


def test_huy_don_go_lenh_nhap_san_sang_va_lenh_trong_bai(client):
    ids, h, (a, b), bai = _bai_du(client)
    _ok(_tt(client, h, bai["id"]))
    le, cbs = _du(ids, 3), _du(ids, 4)
    db = SessionLocal()
    try:
        db.get(Lsx, cbs).trang_thai = TT_CHO_BO_SUNG
        db.commit()
    finally:
        db.close()
    r = _huy_don(client, ids["don"])
    assert r.status_code == 200, r.text
    assert r.json()["canh_bao_huy"] == []
    assert _con([a, b, le, cbs]) == [False] * 4
    db = SessionLocal()
    try:
        assert db.get(BaiGhep, bai["id"]) is None
    finally:
        db.close()


def test_huy_don_bai_dang_giu_cho_thi_lenh_nam_lai_va_bao_nguoi_phu_trach(client):
    ids, h, (a, b), bai = _bai_du(client)
    db = SessionLocal()
    try:
        db.get(BaiGhep, bai["id"]).giu_cho_bat = True
        db.commit()
    finally:
        db.close()
    r = _huy_don(client, ids["don"])
    assert r.status_code == 200, r.text
    assert _con([a, b]) == [True, True]
    assert r.json()["canh_bao_huy"] == [
        f"{ma} còn trong {bai['ma']}. Bài đang giữ hàng: mở Kế hoạch vật tư, xem theo Lệnh, "
        f"bấm Nhả hàng ở dòng {bai['ma']} rồi rút lệnh."
        for ma in ("LSX-GB-1", "LSX-GB-2")]
    # Bấm dòng báo ở chuông là mở thẳng bài đang vướng.
    chuong = client.get("/api/module-notifications/chuong", headers=h).json()["dong"]
    dich = [d["dich"] for d in chuong if "còn trong" in d["cau"]]
    assert dich and all(d["kenh"] == "san_xuat" and d["params"] == {"openBaiGhepId": bai["id"]} for d in dich)
    db = SessionLocal()
    try:
        assert db.get(BaiGhep, bai["id"]).giu_cho_bat is True
        tb = db.scalars(select(Notification).where(Notification.user_id == ids["lam"])).all()
        assert any("đã huỷ" in x.tieu_de and bai["ma"] in x.tieu_de for x in tb), [x.tieu_de for x in tb]
    finally:
        db.close()


def test_huy_don_giu_lenh_da_phat_hanh_va_lenh_khong_go_duoc(client):
    ids = _nen()
    ph, ket, le = _du(ids, 1), _du(ids, 2), _du(ids, 3)
    db = SessionLocal()
    try:
        db.get(Lsx, ph).trang_thai = TT_DA_PHAT_HANH
        yc = StockRequest(ma="DNX-TT-1", loai=REQ_XUAT, trang_thai=REQ_APPROVED,
                          bo_phan_id=ids["phong"], nguoi_tao_id=ids["lam"])
        yc.lines.append(StockRequestLine(
            hang_loai="vat_tu", hang_id=1, dvt="kg", sl_de_nghi=1, lsx_id=ket))
        db.add(yc)
        db.commit()
    finally:
        db.close()
    r = _huy_don(client, ids["don"])
    assert r.status_code == 200, r.text
    assert _con([ph, ket, le]) == [True, True, False]
    assert r.json()["canh_bao_huy"] == [
        "LSX-GB-1 đã phát hành, giữ nguyên.",
        "LSX-GB-2 đã có yêu cầu xuất kho DNX-TT-1 còn hiệu lực. Huỷ yêu cầu đó rồi xoá lệnh."]
    db = SessionLocal()
    try:
        assert db.get(Order, ids["don"]).status == "cancelled"
    finally:
        db.close()


# --- migration 0533 ------------------------------------------------------------------

def test_migration_go_ket_bai_cu_chay_hai_lan_cung_ket_qua(client):
    ids = _nen()
    lsx = [_du(ids, i, ai="lam2") for i in range(1, 9)]
    db = SessionLocal()
    try:
        def bai(ma, tt, cap, *, giu=False, lsx_tt=(TT_SAN_SANG, TT_CHO_BO_SUNG)):
            from app.models.bai_ghep import BaiGhepThanhVien

            bg = BaiGhep(ma=ma, ten=ma, trang_thai=tt, giu_cho_bat=giu,
                         nguoi_phu_trach_id=ids["lam"])
            for i, t in zip(cap, lsx_tt):
                bg.thanh_viens.append(BaiGhepThanhVien(lsx_id=i, so_con_tren_to=2))
                db.get(Lsx, i).trang_thai = t
            db.add(bg)
            db.flush()
            return bg.id

        thuong = bai("GB-M1", TT_SAN_SANG, lsx[0:2])
        giu = bai("GB-M2", TT_SAN_SANG, lsx[2:4], giu=True)
        ket_giu = bai("GB-M3", TT_DA_LAP_KE_HOACH, lsx[4:5], giu=True,
                      lsx_tt=(TT_DA_LAP_KE_HOACH,))
        phat = bai("GB-M4", TT_DA_PHAT_HANH, lsx[5:6], lsx_tt=(TT_DA_PHAT_HANH,))
        nhap = bai("GB-M5", TT_NHAP, lsx[6:7], lsx_tt=(TT_CHO_BO_SUNG,))
        ket = bai("GB-M6", TT_DA_LAP_KE_HOACH, lsx[7:8], lsx_tt=(TT_DA_LAP_KE_HOACH,))
        db.commit()
    finally:
        db.close()

    def anh():
        db = SessionLocal()
        try:
            return {bid: (db.get(BaiGhep, bid).trang_thai,
                          [(x.trang_thai, x.nguoi_phu_trach_id) for x in (db.get(Lsx, i) for i in cap)])
                    for bid, cap in ((thuong, lsx[0:2]), (giu, lsx[2:4]), (ket_giu, lsx[4:5]),
                                     (phat, lsx[5:6]), (nhap, lsx[6:7]), (ket, lsx[7:8]))}
        finally:
            db.close()

    anh_sau = []
    for _ in range(2):
        db = SessionLocal()
        try:
            db_migrations._migrate_bai_ghep_go_ket(db)
            db.commit()
        finally:
            db.close()
        anh_sau.append(anh())
    assert anh_sau[0] == anh_sau[1]
    l, l2 = ids["lam"], ids["lam2"]
    assert anh_sau[0] == {
        thuong: (TT_NHAP, [(TT_NHAP, l), (TT_NHAP, l)]),
        giu: (TT_SAN_SANG, [(TT_SAN_SANG, l2), (TT_CHO_BO_SUNG, l2)]),
        ket_giu: (TT_SAN_SANG, [(TT_SAN_SANG, l2)]),
        phat: (TT_DA_PHAT_HANH, [(TT_DA_PHAT_HANH, l2)]),
        nhap: (TT_NHAP, [(TT_NHAP, l)]),
        ket: (TT_NHAP, [(TT_NHAP, l)]),
    }
    assert any(m == "0533_bai_ghep_go_ket" for m, _f in db_migrations.MIGRATIONS)


# --- thiếu của bước đã làm chung không tính cho lệnh con ------------------------

def test_buoc_cat_cuon_da_gop_thi_lenh_con_khong_thieu_manh_xa(client):
    ids = _nen()
    db = SessionLocal()
    try:
        cd = CongDoan(ma="GB-CAT", ten="Cắt cuộn", nhom="prepress",
                      don_vi_vao="to_nguyen", don_vi_ra="to")
        db.add(cd)
        db.commit()
        ids["GB-CAT"] = cd.id
    finally:
        db.close()
    buoc = ("GB-CAT",) + BUOC_HOP[1:]
    a, b, le = (_du(ids, i, buoc=buoc) for i in (1, 2, 3))
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b]))
    bai = _ok(client.put(f"{API}/{bai['id']}", headers=h, json={
        "so_con": [{"lsx_id": i, "so_con_tren_to": 8} for i in (a, b)]}))
    assert "thieu_manh_xa" not in [t["ma"] for t in bai["thieu"]], bai["thieu"]
    _ok(_tt(client, h, bai["id"]))
    r = client.put(f"/api/lsx/{le}", headers=h, json={"so_luong_dat": 1200})
    assert "thieu_manh_xa" in r.json()["thieu"], r.text


# --- hai người phát hành / thu hồi cùng lúc -------------------------------------

def _chen_luc_khoa(monkeypatch, viec):
    """Giả lập người khác ghi xong trong lúc đang chờ khoá cụm."""
    goc = XepLichLenhService._khoa_cum

    def khoa(self, lsx_ids, bai_ghep_ids):
        viec(self.db)
        self.db.commit()
        goc(self, lsx_ids, bai_ghep_ids)

    monkeypatch.setattr(XepLichLenhService, "_khoa_cum", khoa)


def test_cho_khoa_xong_thay_da_phat_hanh_thi_khong_phat_hanh_lan_hai(client, du_vat_tu, monkeypatch):
    ids, h, (a, b), bai = _bai_du(client)
    _ok(_tt(client, h, bai["id"]))

    def nguoi_khac(db):
        for i in (a, b):
            db.get(Lsx, i).trang_thai = TT_DA_PHAT_HANH

    _chen_luc_khoa(monkeypatch, nguoi_khac)
    r = _phat_hanh(client, a)
    assert r.status_code == 409 and "đã phát hành" in r.json()["detail"], r.text


def test_cho_khoa_xong_thay_cum_da_doi_thi_409(client, du_vat_tu, monkeypatch):
    ids, h, (a, b, c), bai = _bai_du(client, 3)
    _ok(_tt(client, h, bai["id"]))

    def nguoi_khac(db):
        db.execute(delete(BaiGhepThanhVien).where(BaiGhepThanhVien.lsx_id == c))

    _chen_luc_khoa(monkeypatch, nguoi_khac)
    r = _phat_hanh(client, a)
    assert r.status_code == 409 and "vừa được người khác sửa" in r.json()["detail"], r.text


def test_cho_khoa_xong_thay_da_thu_hoi_thi_409(client, du_vat_tu, monkeypatch):
    ids, h, (a, b), bai = _bai_du(client)
    _ok(_tt(client, h, bai["id"]))
    _ok(_phat_hanh(client, a))

    def nguoi_khac(db):
        for i in (a, b):
            db.get(Lsx, i).trang_thai = TT_SAN_SANG

    _chen_luc_khoa(monkeypatch, nguoi_khac)
    r = client.delete(f"/api/xep-lich/phat-hanh/{a}?ly_do=thiếu khổ",
                      headers=_login(client, "admin", "admin123"))
    assert r.status_code == 409 and "vừa được người khác sửa" in r.json()["detail"], r.text


# --- huỷ đơn: nói đúng lý do ----------------------------------------------------

def test_huy_don_khong_xoa_duoc_thi_noi_ly_do_va_noi_da_rut_khoi_bai(client, monkeypatch):
    ids, h, (a, b), bai = _bai_du(client)
    le = _du(ids, 3)

    def hong(self, *, lsx_id, actor):
        raise LsxConflict("Lệnh đã lập kế hoạch — gỡ kế hoạch trước khi xoá")

    monkeypatch.setattr(LsxService, "xoa", hong)
    r = _huy_don(client, ids["don"])
    assert r.status_code == 200, r.text
    cb = {x.split()[0]: x for x in r.json()["canh_bao_huy"]}
    assert cb["LSX-GB-3"] == (
        "LSX-GB-3 chưa xoá được. Lệnh đã lập kế hoạch. Gỡ kế hoạch trước khi xoá."), cb
    da_rut = [x for x in cb.values() if "đã rút khỏi" in x]
    assert da_rut and all(bai["ma"] in x and "Gỡ kế hoạch" in x and "—" not in x
                          for x in da_rut), cb


def test_huy_don_neu_lenh_da_lap_va_da_phat_hanh_khong_neu_lenh_da_dong(client):
    ids, h, (a, b), bai = _bai_du(client)
    dong = _du(ids, 3)
    db = SessionLocal()
    try:
        db.get(Lsx, a).trang_thai = TT_DA_LAP_KE_HOACH
        db.get(Lsx, b).trang_thai = TT_DA_PHAT_HANH
        db.get(BaiGhep, bai["id"]).trang_thai = TT_DA_LAP_KE_HOACH
        db.get(Lsx, dong).trang_thai = TT_DA_DONG
        db.commit()
    finally:
        db.close()
    r = _huy_don(client, ids["don"])
    assert r.status_code == 200, r.text
    cau = ["LSX-GB-1 đã lập kế hoạch, giữ nguyên.", "LSX-GB-2 đã phát hành, giữ nguyên."]
    assert r.json()["canh_bao_huy"] == cau
    assert _trang_thai(bai["id"], [a, b, dong])[1] == [
        TT_DA_LAP_KE_HOACH, TT_DA_PHAT_HANH, TT_DA_DONG]
    db = SessionLocal()
    try:
        ghi = db.scalars(select(AuditLog.detail).where(
            AuditLog.action == "cancel_order", AuditLog.target == f"order:{ids['don']}")).all()
        assert all(any(c in x for x in ghi) for c in cau), ghi
    finally:
        db.close()

# --- Trang bài: số liệu để sửa bước chung -----------------------------------------

def test_so_do_tra_bo_phan_va_loai_khuon_cua_buoc_chung(client):
    ids, h, _lsx_ids, bai = _bai_du(client)
    db = SessionLocal()
    try:
        khoi = Department(name="Khối sản xuất ghép bài", code="KSX-GB", la_san_xuat=True)
        db.add(khoi)
        db.flush()
        db.get(Department, ids["phong"]).parent_id = khoi.id
        cd = db.get(CongDoan, ids["GB-IN"])
        cd.department_ids = [ids["phong"]]
        cd.requires_tooling, cd.tooling_types = True, ["khuon_be"]
        db.commit()
    finally:
        db.close()
    sd = _ok(client.get(f"{API}/{bai['id']}/so-do", headers=h))
    buoc = next(g for g in sd["gop"] if g["cong_doan_id"] == ids["GB-IN"])
    assert [b["id"] for b in buoc["bo_phan_chon"]] == [ids["phong"]]
    assert buoc["bo_phan_chon"][0]["ten"] == "Phòng ghép bài"
    assert buoc["requires_tooling"] is True and buoc["tooling_types"] == ["khuon_be"]


def test_chi_tiet_bai_noi_dang_giu_cho(client):
    _ids, h, _lsx_ids, bai = _bai_du(client)
    assert bai["giu_cho_bat"] is False
    db = SessionLocal()
    try:
        db.get(BaiGhep, bai["id"]).giu_cho_bat = True
        db.commit()
    finally:
        db.close()
    assert _ok(client.get(f"{API}/{bai['id']}", headers=h))["giu_cho_bat"] is True


def test_sua_buoc_chung_bang_moc_cu_thi_bao_tai_lai(client):
    ids, h, _lsx_ids, bai = _bai_du(client)
    sd = _ok(client.get(f"{API}/{bai['id']}/so-do", headers=h))
    key = next(g["step_key"] for g in sd["gop"] if g["cong_doan_id"] == ids["GB-IN"])
    url = f"{API}/{bai['id']}/buoc/{key}"
    moi = _ok(client.put(url, headers=h, json={"ghi_chu": "một", "updated_at": bai["updated_at"]}))
    r = client.put(url, headers=h, json={"ghi_chu": "hai", "updated_at": bai["updated_at"]})
    assert r.status_code == 409 and "tải lại" in r.json()["detail"]
    _ok(client.put(url, headers=h, json={"ghi_chu": "hai", "updated_at": moi["updated_at"]}))
