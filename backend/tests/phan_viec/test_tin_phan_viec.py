"""Gói I, bước I5: tin chuông của việc và lượt quét."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db import SessionLocal
from app.models.module_notification import ModuleNotification
from app.models.order import Order
from app.models.phan_viec import CACH_AI_RANH, CACH_CHIA, VIEC_CHO, VIEC_XONG, PhanViec
from app.models.quotation import Quote
from app.models.user import User
from app.realtime import hub
from app.repositories.rbac_repo import DepartmentRepository
from app.services import chuong_thong_bao
from app.services.phan_viec import may, thong_bao
from tests.phan_viec.test_api_phan_viec import _ban, _bao_gia, _h
from tests.phan_viec.test_may_viec import _lam, _mot, _nguoi, _nhan, _sua
from tests.test_sales_invoices_api import _sales_order


def _tin() -> list[tuple[str, int]]:
    """`(loại tin, người nhận)` theo thứ tự ghi, chỉ tin của việc."""
    with SessionLocal() as db:
        return [(t.event_type, t.recipient_user_id) for t in db.scalars(
            select(ModuleNotification).where(ModuleNotification.channel == "phan_viec")
            .order_by(ModuleNotification.id))]


def _tin_moi(truoc: int) -> set[tuple[str, int]]:
    return set(_tin()[truoc:])


def _quet(sau: timedelta = timedelta()) -> None:
    with SessionLocal() as db:
        thong_bao.quet_han(db, datetime.now(timezone.utc) + sau)


def test_hang_cho_chia_bao_nguoi_chia_va_cau_chuong_mo_dung_viec(client, monkeypatch):
    day = []
    monkeypatch.setattr(hub, "gui", lambda su_kien, **kw: day.append((su_kien, kw)))
    n = _ban()
    bid = _bao_gia("BG-TB-1")
    v = _mot("lap_don_ban", bid)
    assert _tin() == [("phan_viec_cho_chia", n["truong"])]
    assert ({"type": "thong_bao_man", "kenh": "phan_viec"}, {"nguoi": [n["truong"]]}) in day
    with SessionLocal() as db:
        ma = db.scalar(select(ModuleNotification.source_code).where(ModuleNotification.channel == "phan_viec"))
    assert chuong_thong_bao.cau_cua("phan_viec", "phan_viec_cho_chia", ma) == (
        "Có việc chờ chia: Lập đơn hàng bán BG-TB-1")
    dich = chuong_thong_bao._dich("phan_viec", ma, {}, "phan_viec_cho_chia")
    assert dich.params == {"workItem": v.id}


def test_ai_ranh_thi_nhan_bao_ca_vai(client):
    n = _ban(CACH_AI_RANH)
    _bao_gia("BG-TB-2")
    assert set(_tin()) == {("phan_viec_cho_nhan", n["a"]), ("phan_viec_cho_nhan", n["b"])}


def test_giao_tra_chia_lai_thu_lai_va_khong_tu_bao_minh(client):
    n = _ban()
    bid = _bao_gia("BG-TB-3")
    v = _mot("lap_don_ban", bid)
    truong, a, b = n["truong"], n["a"], n["b"]

    moc = len(_tin())
    _lam(may.chia, v.id, truong, a)
    assert _tin_moi(moc) == {("phan_viec_giao", a)}

    moc = len(_tin())
    _lam(may.tra_lai, v.id, a, "Thiếu bản vẽ")
    assert _tin_moi(moc) == {("phan_viec_tra", truong)}
    with SessionLocal() as db:
        ma = db.scalars(select(ModuleNotification.source_code)
                        .where(ModuleNotification.event_type == "phan_viec_tra")).one()
    assert "Thiếu bản vẽ" in chuong_thong_bao.cau_cua("phan_viec", "phan_viec_tra", ma)

    _lam(may.chia, v.id, truong, a)
    moc = len(_tin())
    _lam(may.chia, v.id, truong, b)
    assert _tin_moi(moc) == {("phan_viec_giao", b), ("phan_viec_chia_lai", a)}

    moc = len(_tin())
    _lam(may.thu_lai, v.id, truong)
    assert _tin_moi(moc) == {("phan_viec_thu_lai", b)}

    moc = len(_tin())
    _lam(may.tu_lam, v.id, truong)
    assert _tin()[moc:] == []


def test_nguon_huy_thi_bao_nguoi_dang_giu(client):
    n = _ban()
    bid = _bao_gia("BG-TB-4")
    _lam(may.chia, _mot("lap_don_ban", bid).id, n["truong"], n["a"])
    moc = len(_tin())
    _sua(Quote, bid, status="cancelled")
    assert _tin()[moc:] == [("phan_viec_huy", n["a"])]


def test_lap_lenh_khong_rung_luc_sinh_quet_moi_bao_viec_con_mo(client):
    n = _ban()
    _nhan("lenh_san_xuat", n["vai"])
    don, _ = _sales_order(suffix="TB-L")
    _sua(Order, don, san_xuat_released_at=datetime.now(timezone.utc))
    assert _mot("lap_lenh_sx", don).trang_thai == VIEC_CHO
    moc = len(_tin())
    assert moc == 0
    _quet()
    assert _tin() == []  # còn trong lúc hệ thống tự lập lệnh
    _quet(timedelta(minutes=3))
    _quet(timedelta(minutes=4))
    assert _tin() == [("phan_viec_cho_chia", n["truong"])]


def test_qua_han_nhac_mot_lan_roi_bao_len_tren(client):
    n = _ban()
    tren, _ = _nguoi("gd", vai_ten="Giám đốc", phong="Ban giám đốc")
    with SessionLocal() as db:
        phong = DepartmentRepository(db)
        cha = phong.get_by_name("Ban giám đốc")
        cha.head_user_id = tren
        phong.get_by_name("Phòng nhận việc").parent_id = cha.id
        db.commit()
    bid = _bao_gia("BG-TB-5")
    v = _mot("lap_don_ban", bid)
    now = datetime.now(timezone.utc)
    _sua(PhanViec, v.id, han_luc=now - timedelta(hours=1), bao_tiep_luc=now + timedelta(hours=1))
    moc = len(_tin())
    _quet()
    _quet()
    assert _tin()[moc:] == [("phan_viec_qua_han_chia", n["truong"])]
    moc = len(_tin())
    _quet(timedelta(hours=2))
    _quet(timedelta(hours=3))
    assert _tin()[moc:] == [("phan_viec_bao_tren", tren)]

    _lam(may.chia, v.id, n["truong"], n["a"])
    _sua(PhanViec, v.id, han_luc=now - timedelta(hours=1), bao_tiep_luc=now - timedelta(minutes=1))
    moc = len(_tin())
    _quet()
    assert _tin()[moc:] == [("phan_viec_qua_han", n["a"]), ("phan_viec_bao_tren", n["truong"])]


def test_quet_dua_viec_cua_nguoi_nghi_ve_hang_va_do_lai(client, monkeypatch):
    from app.services.phan_viec import nghe

    n = _ban()
    bid = _bao_gia("BG-TB-6")
    v = _mot("lap_don_ban", bid)
    _lam(may.chia, v.id, n["truong"], n["a"])
    with SessionLocal() as db:  # khoá tài khoản bằng câu lệnh thẳng, không qua lần lưu nào đo được
        db.connection().exec_driver_sql(f"UPDATE users SET is_active = 0 WHERE id = {n['a']}")
        db.commit()
    goi = []
    monkeypatch.setattr(nghe, "quet_do_lai", lambda db, **kw: goi.append(1) or 0)
    moc = len(_tin())
    _quet()
    assert (_mot("lap_don_ban", bid).trang_thai, goi) == (VIEC_CHO, [1])
    assert _tin()[moc:] == [("phan_viec_ve_hang", n["truong"])]
    ma = _ma("phan_viec_ve_hang")
    assert chuong_thong_bao.cau_cua("phan_viec", "phan_viec_ve_hang", ma).startswith(
        "Việc quay về hàng chờ: Lập đơn hàng bán BG-TB-6 của ")
    assert chuong_thong_bao._dich("phan_viec", ma, {}, "phan_viec_ve_hang").params == {"workItem": v.id}


def _ma(loai: str) -> str:
    with SessionLocal() as db:
        return db.scalars(select(ModuleNotification.source_code)
                          .where(ModuleNotification.event_type == loai)).one()


def test_nguoi_nghi_giu_nhieu_viec_thi_nguoi_chia_nhan_mot_tin_gop(client):
    n = _ban()
    for so in ("BG-TB-7", "BG-TB-8"):
        v = _mot("lap_don_ban", _bao_gia(so))
        _lam(may.chia, v.id, n["truong"], n["a"])
    with SessionLocal() as db:
        db.connection().exec_driver_sql(f"UPDATE users SET is_active = 0 WHERE id = {n['a']}")
        db.commit()
    moc = len(_tin())
    _quet()
    assert _tin()[moc:] == [("phan_viec_ve_hang", n["truong"])]
    cau = chuong_thong_bao.cau_cua("phan_viec", "phan_viec_ve_hang", _ma("phan_viec_ve_hang"))
    assert cau.startswith("Việc quay về hàng chờ: 2 việc của ")


def test_viec_o_hang_ai_ranh_quay_ve_thi_bao_ca_vai_va_nguoi_chia(client):
    n = _ban(CACH_AI_RANH)
    v = _mot("lap_don_ban", _bao_gia("BG-TB-9"))
    _lam(may.nhan, v.id, n["a"])
    with SessionLocal() as db:
        db.connection().exec_driver_sql(f"UPDATE users SET is_active = 0 WHERE id = {n['a']}")
        db.commit()
    moc = len(_tin())
    _quet()
    assert _tin_moi(moc) == {("phan_viec_ve_hang", n["b"]), ("phan_viec_ve_hang", n["truong"])}


def test_xong_ngay_trong_cung_lan_luu_thi_khong_co_viec_va_khong_tin(client):
    _ban()
    with SessionLocal() as db:
        bg = Quote(quote_number="BG-TB-7", status="accepted")
        db.add(bg)
        db.flush()
        bg.status = "converted_to_order"
        db.commit()
    assert _tin() == []


def test_ly_do_tra_lai_dai_con_du_trong_viec_va_lich_su_qua_han_muc_thi_tu_choi(client):
    n = _ban()
    bid = _bao_gia("BG-TB-10")
    v = _mot("lap_don_ban", bid)
    _lam(may.chia, v.id, n["truong"], n["a"])
    ly_do = "Thiếu bản vẽ khuôn, khách chưa gửi màu. " * 12
    assert client.post(f"/api/phan-viec/items/{v.id}/return", json={"reason": "x" * 501}, headers=_h(n["a"])).status_code == 422
    assert client.post(f"/api/phan-viec/items/{v.id}/return", json={"reason": ly_do}, headers=_h(n["a"])).status_code == 200
    kq = client.get(f"/api/phan-viec/items/{v.id}", headers=_h(n["truong"])).json()
    assert kq["item"]["note"] == ly_do.strip()
    assert [h["detail"] for h in kq["history"] if h["code"] == "phan_viec_tra_lai"] == ["Lý do: " + ly_do.strip()]
