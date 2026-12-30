"""Ghép bài ngay trong Lệnh sản xuất: ghép, rút, tan bài (spec 2026-12-23 mục 6.1, 6.7, 8)."""
from __future__ import annotations

import pytest
from datetime import date

from sqlalchemy import select

from app.db import SessionLocal
from app.models.audit import AuditLog
from app.models.bai_ghep import BaiGhep, BaiGhepThanhVien
from app.models.bai_ghep_cong_doan import BaiGhepCongDoan, BaiGhepCongDoanMap
from app.models.cong_doan import CongDoan
from app.models.module_notification import ModuleNotification
from app.models.user import User
from app.models.lsx import (
    TT_CHO_BO_SUNG, TT_DA_PHAT_HANH, TT_NHAP, TT_SAN_SANG, Lsx, LsxCongDoan, LsxCongDoanPhuThuoc,
)
from app.models.stock_request import REQ_APPROVED, REQ_CANCELLED, REQ_XUAT, StockRequest, StockRequestLine
from app.models.thue_gia_cong import KIEU_TRON_GOI, TgcViec
from app.realtime import hub
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.bai_ghep_2_repo import BaiGhep2Repository
from app.repositories.document_sequence_repo import DocumentSequenceRepository
from app.repositories.rbac_repo import DepartmentRepository
from app.services import lsx_nhat_ky
from app.services.bai_ghep_service import BaiGhepConflict
from app.services.ghep_bai.ghep import GhepBaiService
from app.services.sequence_service import SequenceService
from tests.test_duong_nong import _login
from tests.test_giao_don_lam_lenh import SX_GIAO, SX_LAM, _nguoi
from tests.test_giao_lenh import _don

API = "/api/lsx/bai-ghep"


def _nen():
    db = SessionLocal()
    try:
        d = DepartmentRepository(db)
        phong = d.create(name="Phòng ghép bài")
        khac = d.create(name="Phòng khác ghép bài")
        ids = {
            "giao": _nguoi(db, "gb_giao", phong.id, SX_GIAO),
            "lam": _nguoi(db, "gb_lam", phong.id, SX_LAM),
            "lam2": _nguoi(db, "gb_lam2", phong.id, SX_LAM),
            "ngoai": _nguoi(db, "gb_ngoai", khac.id, SX_LAM),
            "phong": phong.id,
        }
        for ma, ten, nhom, vao, ra in (
            ("GB-CTP", "Ghi kẽm", "prepress", "bai_in", "bai_in"),
            ("GB-IN", "In offset", "print", "to", "to"),
            ("GB-CAN", "Cán màng", "finishing", "to", "to"),
            ("GB-BE", "Bế", "finishing", "to", "cai"),
            ("GB-DAN", "Dán hộp", "finishing", "cai", "cai"),
        ):
            cd = CongDoan(ma=ma, ten=ten, nhom=nhom, don_vi_vao=vao, don_vi_ra=ra)
            db.add(cd)
            db.flush()
            ids[ma] = cd.id
        don, dong = _don(db, "DH-GB-1", so_dong=8)
        ids["don"], ids["dong"] = don, dong
        db.commit()
        return ids
    finally:
        db.close()


BUOC_HOP = ("GB-CTP", "GB-IN", "GB-CAN", "GB-BE", "GB-DAN")


def _lsx(ids, i: int, *, ai="lam", trang_thai=TT_NHAP, buoc=BUOC_HOP, qc=None, **cot) -> int:
    """Lệnh có routing thật; `i` chọn dòng đơn."""
    db = SessionLocal()
    try:
        lsx = Lsx(
            ma=f"LSX-GB-{i}", ten=f"Hộp {i}", order_id=ids["don"], order_line_id=ids["dong"][i - 1],
            so_luong_dat=1000, don_vi_tinh="cái", so_con=8, trang_thai=trang_thai,
            nguoi_phu_trach_id=ids[ai] if ai else None,
            quy_cach_json={"quy_cach_in": "mot_mat", "giay_id": 1, "kho_in_dai": 790,
                           "kho_in_rong": 545, **(qc or {})},
            **cot,
        )
        for n, ma in enumerate(buoc):
            cd = db.get(CongDoan, ids[ma])
            lsx.cong_doans.append(LsxCongDoan(
                thu_tu=n, cong_doan_id=cd.id, ten=cd.ten, nhom=cd.nhom,
                don_vi_vao=cd.don_vi_vao, don_vi_ra=cd.don_vi_ra,
                loai_buoc="may" if ma == "GB-IN" else "to",
            ))
        db.add(lsx)
        db.commit()
        return lsx.id
    finally:
        db.close()


def _doc(model, id_):
    db = SessionLocal()
    try:
        return db.get(model, id_)
    finally:
        db.close()


def _ghep(client, h, lsx_ids, **them):
    return client.post(f"{API}/ghep", headers=h, json={"lsx_ids": lsx_ids, **them})


def _ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def _trang_thai(*lsx_ids):
    return [_doc(Lsx, i).trang_thai for i in lsx_ids]


def test_hai_lenh_le_tao_bai_so_con_trong_giong_thi_dien(client):
    ids = _nen()
    a = _lsx(ids, 1, trang_thai=TT_SAN_SANG)
    b = _lsx(ids, 2, trang_thai=TT_CHO_BO_SUNG)
    h = _login(client, "gb_lam")

    bai = _ok(_ghep(client, h, [a, b]))
    assert bai["trang_thai"] == TT_NHAP
    assert bai["nguoi_phu_trach_id"] == ids["lam"]
    assert [(t["lsx_id"], t["so_con_tren_to"]) for t in bai["thanh_vien"]] == [(a, 0), (b, 0)]
    assert (bai["giay_id"], bai["kho_in_dai"], bai["kho_in_rong"]) == (1, 790, 545)
    assert _trang_thai(a, b) == [TT_NHAP, TT_NHAP]
    assert _ok(client.get(f"{API}/{bai['id']}", headers=h))["ma"] == bai["ma"]


def test_khac_giay_khac_kho_thi_de_trong_va_van_ghep(client):
    ids = _nen()
    a = _lsx(ids, 1)
    b = _lsx(ids, 2, qc={"giay_id": 2, "kho_in_rong": 500})
    bai = _ok(_ghep(client, _login(client, "gb_lam"), [a, b]))
    assert (bai["giay_id"], bai["kho_in_dai"], bai["kho_in_rong"]) == (None, None, None)


def test_them_vao_bai_va_khong_cho_hai_bai(client):
    ids = _nen()
    a, b, c, d, e = (_lsx(ids, i) for i in range(1, 6))
    h = _login(client, "gb_lam")
    bai1 = _ok(_ghep(client, h, [a, b]))
    bai2 = _ok(_ghep(client, h, [c, d]))

    for r in (_ghep(client, h, [a, c, e]), _ghep(client, h, [c], bai_ghep_id=bai1["id"])):
        assert r.status_code == 409 and "đã nằm trong" in r.json()["detail"], r.text

    them = _ok(_ghep(client, h, [e], bai_ghep_id=bai1["id"]))
    assert [t["lsx_id"] for t in them["thanh_vien"]] == [a, b, e]
    assert bai2["id"] != bai1["id"]


def test_mot_lenh_le_khong_thanh_bai(client):
    ids = _nen()
    a = _lsx(ids, 1)
    r = _ghep(client, _login(client, "gb_lam"), [a, a])
    assert r.status_code == 400 and "ít nhất 2" in r.json()["detail"], r.text


def test_khac_nguoi_phu_trach_thi_phai_chon(client):
    ids = _nen()
    a = _lsx(ids, 1, ai="lam")
    b = _lsx(ids, 2, ai="lam2")
    h = _login(client, "gb_giao")

    r = _ghep(client, h, [a, b])
    assert r.status_code == 409, r.text
    chon = {x["id"] for x in r.json()["detail"]["can_chon_nguoi"]}
    assert {ids["lam"], ids["lam2"]} <= chon
    db = SessionLocal()
    try:
        assert db.scalar(select(BaiGhep.id)) is None, "hỏi người thì chưa tạo gì"
    finally:
        db.close()

    bai = _ok(_ghep(client, h, [a, b], nguoi_phu_trach_id=ids["lam2"]))
    assert bai["nguoi_phu_trach_id"] == ids["lam2"]
    assert [_doc(Lsx, i).nguoi_phu_trach_id for i in (a, b)] == [ids["lam2"]] * 2
    assert _doc(Lsx, a).nguoi_giao_id == ids["giao"]


def test_nguoi_khong_co_o_giao_chi_chon_trong_nguoi_dang_phu_trach(client):
    ids = _nen()
    a = _lsx(ids, 1, ai="lam")
    b = _lsx(ids, 2, ai=None)
    db = SessionLocal()
    try:
        from app.models.role import SCOPE_ALL

        _nguoi(db, "gb_rong", ids["phong"], {**SX_LAM, "scope": SCOPE_ALL})
        db.commit()
    finally:
        db.close()
    h = _login(client, "gb_rong")
    assert _ghep(client, h, [a, b]).status_code == 409
    r = _ghep(client, h, [a, b], nguoi_phu_trach_id=ids["lam2"])
    assert r.status_code == 400, r.text
    bai = _ok(_ghep(client, h, [a, b], nguoi_phu_trach_id=ids["lam"]))
    assert bai["nguoi_phu_trach_id"] == ids["lam"]


def _yeu_cau_xuat(ids, *, lsx_id=None, bai_ghep_id=None, trang_thai=REQ_APPROVED, ma="DNX-GB-1"):
    db = SessionLocal()
    try:
        yc = StockRequest(ma=ma, loai=REQ_XUAT, nguoi_tao_id=ids["lam"], trang_thai=trang_thai)
        yc.lines.append(StockRequestLine(
            hang_loai="vat_tu", hang_id=1, dvt="kg", sl_de_nghi=1, sl_duyet=1,
            lsx_id=lsx_id, bai_ghep_id=bai_ghep_id))
        db.add(yc)
        db.commit()
    finally:
        db.close()


def _sua(model, id_, **cot):
    db = SessionLocal()
    try:
        x = db.get(model, id_)
        for k, v in cot.items():
            setattr(x, k, v)
        db.commit()
    finally:
        db.close()


@pytest.mark.parametrize("ca,cum", [
    ("phat_hanh", "đã lập kế hoạch hoặc phát hành"),
    ("nhieu_to", "nhiều tờ"),
    ("sach", "gấp tay"),
    ("giu_cho", "giữ hàng"),
    ("tron_goi", "trọn gói"),
    ("yeu_cau_kho", "DNX-GB-1"),
])
def test_tung_ca_khong_ghep_duoc_bao_dung_ma_lenh(client, ca, cum):
    ids = _nen()
    a = _lsx(ids, 1)
    b = _lsx(ids, 2)
    if ca == "phat_hanh":
        _sua(Lsx, b, trang_thai=TT_DA_PHAT_HANH)
    elif ca == "nhieu_to":
        _sua(Lsx, b, quy_cach_json={"trang_moi_tay": 1, "so_trang": 200, "quy_cach_in": "mot_mat"})
    elif ca == "sach":
        _sua(Lsx, b, quy_cach_json={"trang_moi_tay": 16, "so_trang": 160, "quy_cach_in": "ab"})
    elif ca == "giu_cho":
        _sua(Lsx, b, giu_cho_bat=True)
    elif ca == "tron_goi":
        db = SessionLocal()
        try:
            db.add(TgcViec(lsx_id=b, kieu=KIEU_TRON_GOI, ten_viec="Gia công trọn gói"))
            db.commit()
        finally:
            db.close()
        _sua(Lsx, b, trang_thai=TT_DA_PHAT_HANH)
    else:
        _yeu_cau_xuat(ids, lsx_id=b)

    r = _ghep(client, _login(client, "gb_lam"), [a, b])
    assert r.status_code in (400, 409), r.text
    chi_tiet = r.json()["detail"]
    assert "LSX-GB-2" in chi_tiet and cum in chi_tiet, chi_tiet
    assert _doc(Lsx, a).trang_thai == TT_NHAP


def test_yeu_cau_kho_da_huy_thi_van_ghep(client):
    ids = _nen()
    a, b = _lsx(ids, 1), _lsx(ids, 2)
    _yeu_cau_xuat(ids, lsx_id=b, trang_thai=REQ_CANCELLED)
    _ok(_ghep(client, _login(client, "gb_lam"), [a, b]))


def test_hai_lenh_phu_thuoc_nhau_gop_in_sinh_vong(client):
    """In của ruột chờ Cán của bìa, mà bìa phải In trước khi Cán: gộp In là vòng."""
    ids = _nen()
    a, b = _lsx(ids, 1), _lsx(ids, 2)
    db = SessionLocal()
    try:
        def _buoc(lsx_id, cd):
            return db.scalar(select(LsxCongDoan).where(
                LsxCongDoan.lsx_id == lsx_id, LsxCongDoan.cong_doan_id == ids[cd]))

        db.add(LsxCongDoanPhuThuoc(
            buoc_truoc_id=_buoc(a, "GB-CAN").id, buoc_sau_id=_buoc(b, "GB-IN").id))
        db.commit()
    finally:
        db.close()
    r = _ghep(client, _login(client, "gb_lam"), [a, b])
    assert r.status_code in (400, 409), r.text
    chi_tiet = str(r.json()["detail"])
    assert "LSX-GB-1" in chi_tiet and "LSX-GB-2" in chi_tiet, chi_tiet
    db = SessionLocal()
    try:
        assert db.scalar(select(BaiGhep.id)) is None
    finally:
        db.close()


def _rut(client, h, bai_id, lsx_id):
    return client.delete(f"{API}/{bai_id}/lenh/{lsx_id}", headers=h)


def test_rut_mot_trong_ba_roi_rut_tiep_thi_tan(client):
    ids = _nen()
    a, b, c = (_lsx(ids, i) for i in (1, 2, 3))
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b, c]))
    ma = bai["ma"]

    r = _ok(_rut(client, h, bai["id"], c))
    assert r == {"da_tan": False, "ma_bai": ma}
    assert _trang_thai(c) == [TT_NHAP] and _doc(Lsx, c).nguoi_phu_trach_id == ids["lam"]

    r = _ok(_rut(client, h, bai["id"], b))
    assert r == {"da_tan": True, "ma_bai": ma}
    assert _doc(BaiGhep, bai["id"]) is None
    db = SessionLocal()
    try:
        assert db.scalar(select(BaiGhepThanhVien.id)) is None
        assert db.scalar(select(BaiGhepCongDoan.id)) is None
        for lsx_id in (a, b, c):
            lsx = db.get(Lsx, lsx_id)
            assert lsx.trang_thai == TT_NHAP and lsx.so_con == 8
            assert lsx.quy_cach_json["giay_id"] == 1
            assert [x.cong_doan_id for x in lsx.cong_doans] == [ids[m] for m in BUOC_HOP]
    finally:
        db.close()
    assert client.get(f"{API}/{bai['id']}", headers=h).status_code == 404
    # Rời bài rồi thì nhật ký của từng lệnh vẫn còn dấu.
    db = SessionLocal()
    try:
        dau = {i: [d["tieu_de"] for d in lsx_nhat_ky.nhat_ky(db, i)] for i in (a, b, c)}
    finally:
        db.close()
    assert f"Rút khỏi {ma}" in dau[c] and f"Rút khỏi {ma}" in dau[b]
    assert f"Ra khỏi {ma} vì bài đã tan" in dau[a]


def test_rut_lenh_khong_o_trong_bai_la_404(client):
    ids = _nen()
    a, b, c = (_lsx(ids, i) for i in (1, 2, 3))
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b]))
    assert _rut(client, h, bai["id"], c).status_code == 404


@pytest.mark.parametrize("ca,cum", [
    ("giu_cho", "Kế hoạch vật tư"),
    ("phat_hanh", "Xếp lịch"),
    ("yeu_cau_kho", "DNX-GB-1"),
    ("thue_ngoai", "TGC-9"),
])
def test_tung_ca_chan_rut(client, ca, cum, monkeypatch):
    ids = _nen()
    a, b = _lsx(ids, 1), _lsx(ids, 2)
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b]))
    if ca == "giu_cho":
        _sua(BaiGhep, bai["id"], giu_cho_bat=True)
    elif ca == "phat_hanh":
        _sua(BaiGhep, bai["id"], trang_thai="da_phat_hanh")
    elif ca == "yeu_cau_kho":
        _yeu_cau_xuat(ids, bai_ghep_id=bai["id"])
    else:
        from app.repositories.thue_gia_cong_repo import ThueGiaCongRepository

        db = SessionLocal()
        try:
            db.add(TgcViec(bai_ghep_id=bai["id"], kieu="cong_doan", ten_viec="Bế ngoài"))
            db.commit()
        finally:
            db.close()
        monkeypatch.setattr(ThueGiaCongRepository, "dong_song_cua_viec",
                            lambda self, viec_ids: {i: "TGC-9" for i in viec_ids})
    r = _rut(client, h, bai["id"], a)
    assert r.status_code in (400, 409), r.text
    assert cum in r.json()["detail"], r.json()["detail"]
    assert _doc(BaiGhep, bai["id"]) is not None


def test_bai_co_phieu_mua_van_tan_va_nhat_ky_ghi_so_phieu(client):
    from app.models.purchase import DepartmentPurchaseRequest, YeuCauMuaNguonLenh

    ids = _nen()
    a, b = _lsx(ids, 1), _lsx(ids, 2)
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b]))
    db = SessionLocal()
    try:
        yc = DepartmentPurchaseRequest(code="YCMH-GB-7", source_type="mrp", purpose="mua giấy bài", needed_date=date(2026, 12, 30))
        db.add(yc)
        db.flush()
        db.add(YeuCauMuaNguonLenh(department_request_id=yc.id, hang_loai="giay", hang_id=1,
                                  bai_ghep_id=bai["id"]))
        db.commit()
    finally:
        db.close()
    assert _ok(_rut(client, h, bai["id"], a))["da_tan"] is True
    db = SessionLocal()
    try:
        chi_tiet = [r.detail for r in db.scalars(
            select(AuditLog).where(AuditLog.target == f"bai_ghep:{bai['id']}"))]
    finally:
        db.close()
    assert any("YCMH-GB-7" in d for d in chi_tiet), chi_tiet


def test_nguoi_ngoai_pham_vi_mot_lenh_thi_404(client):
    ids = _nen()
    a, b = _lsx(ids, 1, ai="lam"), _lsx(ids, 2, ai="lam2")
    h_lam = _login(client, "gb_lam")
    assert _ghep(client, h_lam, [a, b]).status_code == 404

    hg = _login(client, "gb_giao")
    bai = _ok(_ghep(client, hg, [a, b], nguoi_phu_trach_id=ids["lam"]))
    hn = _login(client, "gb_ngoai")
    assert client.get(f"{API}/{bai['id']}", headers=hn).status_code == 404
    assert client.get(f"{API}/{bai['id']}/so-do", headers=hn).status_code == 404
    assert client.get(f"{API}/{bai['id']}/activity", headers=hn).status_code == 404
    assert client.put(f"{API}/{bai['id']}", headers=hn, json={"ghi_chu": "x"}).status_code == 404
    assert _rut(client, hn, bai["id"], a).status_code == 404
    c = _lsx(ids, 3, ai="ngoai")
    assert _ghep(client, hn, [c], bai_ghep_id=bai["id"]).status_code == 404

    assert client.get(f"{API}/{bai['id']}", headers=h_lam).status_code == 200
    assert client.get(f"{API}/{bai['id']}/so-do", headers=h_lam).status_code == 200
    assert client.get(f"{API}/{bai['id']}/vat-tu-hieu-luc", headers=h_lam).status_code == 200
    assert client.get(f"{API}/{bai['id']}/activity", headers=h_lam).json()["items"]


def test_mot_lan_luu_bai(client):
    ids = _nen()
    a, b = _lsx(ids, 1), _lsx(ids, 2)
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b]))
    cu = bai["updated_at"]

    sau = _ok(client.put(f"{API}/{bai['id']}", headers=h, json={
        "giay_id": None, "kho_in_dai": 650, "kho_in_rong": 430,
        "so_con": [{"lsx_id": a, "so_con_tren_to": 4}, {"lsx_id": b, "so_con_tren_to": 6}],
        "ghi_chu": "bình tay", "updated_at": cu,
    }))
    assert (sau["giay_id"], sau["kho_in_dai"], sau["kho_in_rong"]) == (None, 650, 430)
    assert (sau["hao_hut_setup"], sau["hao_hut_chay"]) == (None, None)
    assert [t["so_con_tren_to"] for t in sau["thanh_vien"]] == [4, 6]
    assert sau["ghi_chu"] == "bình tay"

    with SessionLocal() as db:
        cau = db.query(AuditLog).filter_by(action="sua_bai_ghep").order_by(AuditLog.id.desc()).first().detail
    ma = {t["lsx_id"]: t["lsx_ma"] for t in sau["thanh_vien"]}
    assert f"Con trên tờ: {ma[a]} trống → 4, {ma[b]} trống → 6" in cau

    r = client.put(f"{API}/{bai['id']}", headers=h, json={"ghi_chu": "đè", "updated_at": cu})
    assert r.status_code == 409 and "tải lại" in r.json()["detail"], r.text

    r = client.put(f"{API}/{bai['id']}", headers=h, json={
        "nguoi_phu_trach_id": ids["lam2"]})
    assert r.status_code == 200, r.text
    assert r.json()["nguoi_phu_trach_id"] == ids["lam"], "PUT bài không đổi người phụ trách"

    r = client.put(f"{API}/{bai['id']}", headers=h, json={"so_con": [{"lsx_id": 999, "so_con_tren_to": 1}]})
    assert r.status_code == 400, r.text


def test_lenh_da_o_bai_khac_thi_409_khong_tu_them_vao_bai_do(client):
    ids = _nen()
    a, b, c = (_lsx(ids, i) for i in (1, 2, 3))
    h = _login(client, "gb_lam")
    bai = _ok(_ghep(client, h, [a, b]))

    r = _ghep(client, h, [b, c])
    assert r.status_code == 409, r.text
    assert f"LSX-GB-2 đã nằm trong {bai['ma']}" in r.json()["detail"]
    assert [t["lsx_id"] for t in _ok(client.get(f"{API}/{bai['id']}", headers=h))["thanh_vien"]] == [a, b]

    them_vao = _ok(_ghep(client, h, [b, c], bai_ghep_id=bai["id"]))
    assert [t["lsx_id"] for t in them_vao["thanh_vien"]] == [a, b, c]


@pytest.mark.parametrize("thao_tac", ["ghep", "rut", "luu", "sua_buoc"])
def test_tap_lenh_doi_sau_cua_quyen_thi_409(client, thao_tac):
    """Router gác quyền trên một tập lệnh; tới lúc khoá mà tập đã khác thì không được làm tiếp."""
    ids = _nen()
    a, b, c = (_lsx(ids, i) for i in (1, 2, 3))
    bai = _ok(_ghep(client, _login(client, "gb_lam"), [a, b]))
    db = SessionLocal()
    try:
        svc = GhepBaiService(
            db, BaiGhep2Repository(db), AuditLogRepository(db),
            SequenceService(DocumentSequenceRepository(db)))
        nguoi = db.get(User, ids["lam"])
        cu = [a]      # quyền chỉ soi lệnh a, trong khi bài đã có cả b
        goi = {
            "ghep": lambda: svc.ghep(lsx_ids=[c], bai_ghep_id=bai["id"], nguoi_phu_trach_id=None,
                                     actor=nguoi, duoc_giao=False, da_gac=cu),
            "rut": lambda: svc.rut(bai_ghep_id=bai["id"], lsx_id=a, actor=nguoi, da_gac=cu),
            "luu": lambda: svc.luu(bai_ghep_id=bai["id"], data={"ghi_chu": "x"}, actor=nguoi,
                                   da_gac=cu),
            "sua_buoc": lambda: svc.sua_buoc(bai_ghep_id=bai["id"], step_key="khong-co",
                                             data={}, actor=nguoi, da_gac=cu),
        }[thao_tac]
        with pytest.raises(BaiGhepConflict, match="tải lại danh sách"):
            goi()
    finally:
        db.close()


def test_ghep_doi_nguoi_phu_trach_thi_bao_nguoi_moi(client, monkeypatch):
    ids = _nen()
    a, b = _lsx(ids, 1, ai="lam"), _lsx(ids, 2, ai="lam2")
    gui = []
    monkeypatch.setattr(hub, "gui", lambda su_kien, **kw: gui.append((su_kien, kw)))
    h = _login(client, "gb_giao")
    _ok(_ghep(client, h, [a, b], nguoi_phu_trach_id=ids["lam"]))

    bao = [(s, k) for s, k in gui if s["type"] == "lsx_giao"]
    assert len(bao) == 1 and bao[0][0]["codes"] == ["LSX-GB-2"] and bao[0][1]["nguoi"] == [ids["lam"]]
    db = SessionLocal()
    try:
        dong = db.scalars(select(ModuleNotification).where(
            ModuleNotification.event_type == "giao_lsx")).all()
        assert [(x.recipient_user_id, x.source_code) for x in dong] == [(ids["lam"], "LSX-GB-2")]
    finally:
        db.close()


def test_tu_ghep_ve_minh_thi_khong_bao(client, monkeypatch):
    ids = _nen()
    a, b = _lsx(ids, 1, ai="lam"), _lsx(ids, 2, ai=None)
    gui = []
    monkeypatch.setattr(hub, "gui", lambda su_kien, **kw: gui.append(su_kien["type"]))
    db = SessionLocal()
    try:
        from app.models.role import SCOPE_ALL

        _nguoi(db, "gb_rong", ids["phong"], {**SX_LAM, "scope": SCOPE_ALL})
        db.commit()
    finally:
        db.close()
    _ok(_ghep(client, _login(client, "gb_rong"), [a, b], nguoi_phu_trach_id=ids["lam"]))
    assert "lsx_giao" in gui, "gb_rong gán cho gb_lam thì gb_lam được báo"
    gui.clear()

    c, d = _lsx(ids, 3, ai="giao"), _lsx(ids, 4, ai="lam")
    _ok(_ghep(client, _login(client, "gb_giao"), [c, d], nguoi_phu_trach_id=ids["giao"]))
    assert "lsx_giao" not in gui, "tự nhận về mình thì không báo"


def test_tu_choi_ghep_vi_giu_hang_noi_ro_lenh_nao_va_bam_gi(client):
    ids = _nen()
    a, b = _lsx(ids, 1), _lsx(ids, 2)
    _sua(Lsx, b, giu_cho_bat=True)
    r = _ghep(client, _login(client, "gb_lam"), [a, b])
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == (
        "LSX-GB-2 đang giữ hàng nên chưa ghép được. Mở Kế hoạch vật tư, xem theo Lệnh, "
        "bấm Nhả hàng ở dòng LSX-GB-2 rồi ghép lại."
    )


def test_bang_danh_muc_doi_cua_lenh_bo_qua_buoc_lam_chung(client, monkeypatch):
    from app.routers.lsx_bai_ghep import _svc
    from app.services import lsx_service

    monkeypatch.setattr(lsx_service, "vat_tu_lech", lambda *_: {
        "them": [], "bo": [], "lech": [{"hang_loai": "vat_tu", "vat_tu_id": 1, "ten": "thử"}]})
    monkeypatch.setattr(lsx_service.LsxService, "_vat_tu_bung",
                        lambda *a, **k: ([{"hang_loai": "vat_tu", "vat_tu_id": 1}], []))
    ids = _nen()
    a, b = _lsx(ids, 1), _lsx(ids, 2)
    h = _login(client, "gb_lam")

    def buoc_bi_soi():
        with SessionLocal() as db:
            svc = _svc(db)._lsx_svc()
            return {m["step_key"] for m in svc._soi_danh_muc(svc.get(a))}

    truoc = buoc_bi_soi()
    bai = _ok(_ghep(client, h, [a, b]))
    with SessionLocal() as db:
        chung = set(db.scalars(select(BaiGhepCongDoanMap.lsx_step_key)))
    assert truoc & chung, "bài phải gộp được ít nhất một bước thì ca này mới có nghĩa"
    assert bai["id"] and not (buoc_bi_soi() & chung)
