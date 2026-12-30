"""Luật làm chung tự động và API tính thử của trang bài ghép (28/12/2026)."""
from __future__ import annotations

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models.audit import AuditLog
from app.models.bai_ghep import BaiGhep, BaiGhepThanhVien
from app.models.bai_ghep_cong_doan import BaiGhepCongDoan, BaiGhepCongDoanMap
from app.models.lsx import LsxCongDoan
from tests.test_duong_nong import _login
from tests.test_ghep_bai_dong_bo import _bai, _lay, _luu, _sua_routing, _ten_chung
from tests.test_ghep_bai_trong_lenh import API, BUOC_HOP, _ghep, _lsx, _nen, _ok

CA_DOAN = ["Ghi kẽm", "In offset", "Cán màng", "Bế"]


def _tinh_thu(client, h, bai_id, **data):
    return client.post(f"{API}/{bai_id}/tinh-thu", headers=h, json=data)


def _anh_db() -> tuple:
    """Mọi thứ trang bài có thể ghi. Tính thử phải để nguyên từng dòng."""
    db = SessionLocal()
    try:
        cot = lambda m: sorted(  # noqa: E731
            str({c.key: getattr(r, c.key) for c in m.__table__.columns}) for r in db.scalars(select(m)))
        return (
            cot(BaiGhep), cot(BaiGhepThanhVien), cot(BaiGhepCongDoan), cot(BaiGhepCongDoanMap),
            cot(LsxCongDoan), db.scalar(select(func.count(AuditLog.id))),
        )
    finally:
        db.close()


def test_khop_het_thi_tu_dong_chung_toi_buoc_ra_con(client):
    ids, h, _l, bai = _bai(client, BUOC_HOP, BUOC_HOP)
    assert bai["tach_sau_cong_doan_id"] is None
    assert bai["tach_tu_dong"] == ids["GB-BE"]
    assert _ten_chung(bai["id"]) == CA_DOAN
    assert [(d["ten"], d["ra_con"], len(d["buoc"])) for d in bai["doan_chung"]] == [
        ("In offset", False, 2), ("Cán màng", False, 2), ("Bế", True, 2)]


def test_dung_o_buoc_ra_con_du_sau_no_con_khop(client):
    buoc = ("GB-IN", "GB-BE", "GB-DAN", "GB-DAN")
    ids, _h, _l, bai = _bai(client, buoc, buoc)
    assert [d["ten"] for d in bai["doan_chung"]] == ["In offset", "Bế", "Dán hộp"]
    assert bai["tach_tu_dong"] == ids["GB-BE"]
    assert _ten_chung(bai["id"]) == ["In offset", "Bế"]


def test_lech_ngay_sau_in_thi_chi_chung_in(client):
    ids, _h, _l, bai = _bai(client, BUOC_HOP, ("GB-CTP", "GB-IN", "GB-BE", "GB-CAN", "GB-DAN"))
    assert bai["tach_tu_dong"] == ids["GB-IN"]
    assert _ten_chung(bai["id"]) == ["Ghi kẽm", "In offset"]


def test_lech_giua_chung_thi_dung_truoc_buoc_lech(client):
    ids, _h, _l, bai = _bai(client, BUOC_HOP, ("GB-CTP", "GB-IN", "GB-CAN", "GB-DAN"))
    assert bai["tach_tu_dong"] == ids["GB-CAN"]
    assert _ten_chung(bai["id"]) == ["Ghi kẽm", "In offset", "Cán màng"]


def test_chon_tach_sau_in_thi_luu_ma_in_va_giu_nguyen(client):
    ids, h, (_a, b), bai = _bai(client, BUOC_HOP, BUOC_HOP)
    sau = _luu(client, h, bai["id"], tach_sau_cong_doan_id=ids["GB-IN"])
    assert sau["tach_sau_cong_doan_id"] == ids["GB-IN"]
    assert _ten_chung(bai["id"]) == ["Ghi kẽm", "In offset"]
    # Ghi tiếp hay đồng bộ lại sau khi đổi công đoạn lệnh đều không kéo về tự động.
    assert _luu(client, h, bai["id"], ghi_chu="x")["tach_sau_cong_doan_id"] == ids["GB-IN"]
    _sua_routing(client, h, b, lambda rows: rows)
    assert _lay(client, h, bai["id"])["tach_sau_cong_doan_id"] == ids["GB-IN"]
    assert _ten_chung(bai["id"]) == ["Ghi kẽm", "In offset"]


def _bai_cu_chi_chung_in(client, *, trang_thai="nhap", giu_cho=False):
    """Bài ghi theo luật cũ: NULL mà bản lưu chỉ chung tới In."""
    ids, h, lsx_ids, bai = _bai(client, BUOC_HOP, BUOC_HOP)
    _luu(client, h, bai["id"], tach_sau_cong_doan_id=ids["GB-IN"])
    db = SessionLocal()
    try:
        bg = db.get(BaiGhep, bai["id"])
        bg.tach_sau_cong_doan_id = None
        bg.trang_thai = trang_thai
        bg.giu_cho_bat = giu_cho
        db.commit()
    finally:
        db.close()
    return ids, h, lsx_ids, bai["id"]


def test_bai_san_sang_khong_tu_doi_buoc_ke_ca_khi_mo_lai(client):
    _ids, h, (_a, b), bai_id = _bai_cu_chi_chung_in(client, trang_thai="san_sang")
    _sua_routing(client, h, b, lambda rows: rows)
    assert _ten_chung(bai_id) == ["Ghi kẽm", "In offset"]
    db = SessionLocal()
    try:
        db.get(BaiGhep, bai_id).trang_thai = "san_sang"
        db.commit()
    finally:
        db.close()
    _ok(client.post(f"{API}/{bai_id}/trang-thai", headers=h, json={"trang_thai": "nhap"}))
    assert _ten_chung(bai_id) == ["Ghi kẽm", "In offset"]


def test_bai_nhap_cu_chi_doi_khi_co_thao_tac_ghi(client):
    _ids, h, _l, bai_id = _bai_cu_chi_chung_in(client)
    truoc = _anh_db()
    _lay(client, h, bai_id)
    thu = _ok(_tinh_thu(client, h, bai_id))
    assert [g["ten"] for g in thu["so_do"]["gop"]] == CA_DOAN, "xem trước theo luật mới"
    assert _anh_db() == truoc
    _luu(client, h, bai_id, ghi_chu="y")
    assert _ten_chung(bai_id) == CA_DOAN


def test_tinh_thu_tra_so_moi_ma_khong_ghi(client):
    ids, h, (a, b), bai = _bai(client, BUOC_HOP, BUOC_HOP)
    truoc = _anh_db()
    so_con = [{"lsx_id": a, "so_con_tren_to": 2}, {"lsx_id": b, "so_con_tren_to": 4}]
    thu = _ok(_tinh_thu(client, h, bai["id"], so_con=so_con,
                        tach_sau_cong_doan_id=ids["GB-CAN"]))
    assert [t["so_con_tren_to"] for t in thu["bai"]["thanh_vien"]] == [2, 4]
    assert thu["bai"]["so_to"]["so_to_tot"] == 500
    assert thu["bai"]["so_to"]["tong_to"] == 500 + thu["bai"]["so_to"]["hao_de_xuat"]
    assert [g["ten"] for g in thu["so_do"]["gop"]] == ["Ghi kẽm", "In offset", "Cán màng"]
    assert thu["bai"]["updated_at"] == bai["updated_at"]
    assert _anh_db() == truoc
    # Lưu đúng các ô đó thì ra đúng số đã xem.
    sau = _luu(client, h, bai["id"], so_con=so_con, tach_sau_cong_doan_id=ids["GB-CAN"])
    assert sau["so_to"]["tong_to"] == thu["bai"]["so_to"]["tong_to"]
    assert [t["du"] for t in sau["thanh_vien"]] == [t["du"] for t in thu["bai"]["thanh_vien"]]


def test_tinh_thu_chan_nguoi_ngoai_pham_vi(client):
    ids = _nen()
    a, b = _lsx(ids, 1), _lsx(ids, 2)
    bai = _ok(_ghep(client, _login(client, "gb_lam"), [a, b]))
    h = _login(client, "gb_ngoai")     # đăng nhập cũng ghi nhật ký: chụp sau đó
    truoc = _anh_db()
    assert _tinh_thu(client, h, bai["id"], ghi_chu="x").status_code == 404
    assert _anh_db() == truoc
