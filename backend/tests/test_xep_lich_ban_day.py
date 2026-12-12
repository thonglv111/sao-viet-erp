"""Bàn Xếp lịch làm lại (12/12/2026): lưới Chờ đẩy / Đã đẩy, chip lọc đếm ở máy chủ, đẩy theo cụm.

Lệnh không vật tư dựng thẳng bằng ORM (đơn + dòng đơn + lệnh); lệnh có giấy dùng các hàm dựng của
`test_giu_cho_vat_tu.py`. Mã lệnh bắt đầu bằng `BD-` và mọi lần đọc bàn lọc `tim="BD-"` để không lẫn
dữ liệu khác của DB test.
"""
from __future__ import annotations

import ast
import inspect as _inspect
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from tests.test_giu_cho_vat_tu import HOM_NAY, _giay, _giay_hang, _lenh as _lenh_giay, _ton

from app.db import SessionLocal
from app.models.customer import Customer
from app.models.lsx import TT_DA_PHAT_HANH, TT_NHAP, TT_SAN_SANG, Lsx
from app.models.order import Order, OrderLine
from app.models.san_xuat import SanXuatCongViec, SanXuatGoiPhatHanh
from app.models.vat_tu_giu_cho import VatTuGiuCho
from app.services.gio_xuong import gio_xuong
from tests.test_xep_lich_du_vat_tu import _dung_giu_cho, _hd

GOC = "/api/xep-lich"


def _hom_nay() -> date:
    return gio_xuong().date()


@pytest.fixture
def mt(client):
    s = SessionLocal()
    c = Customer(code="KH-BD", name="Khách bàn đẩy")
    s.add(c)
    s.commit()
    try:
        yield client, _hd(client), s, c
    finally:
        s.close()


def _lenh(s, ma: str, *, tt=TT_SAN_SANG, han: date | None = None, gap=False, nhom=None,
          don: int | None = None) -> Lsx:
    """Lệnh không khai vật tư ⇒ `khong_can`, đẩy được."""
    if don is None:
        o = Order(order_no=f"DH-{ma}")
        s.add(o)
        s.flush()
        don = o.id
    ol = OrderLine(order_id=don, description=ma, qty=1, nhom=nhom)
    s.add(ol)
    s.flush()
    l = Lsx(ma=ma, ten=f"Sản phẩm {ma}", order_id=don, order_line_id=ol.id, trang_thai=tt,
            so_luong_dat=1000, han_giao_khach=han, is_rush=gap)
    s.add(l)
    s.commit()
    return l


def _ban(client, h, **q) -> dict:
    q.setdefault("tim", "BD-")
    qs = "&".join(f"{k}={v}" for k, v in q.items() if v is not None)
    r = client.get(f"{GOC}/ban?{qs}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _ma(b: dict) -> list[str]:
    return [d["ma"] for d in b["dong"]]


def _da_day(s, l: Lsx, luc: datetime | None = None) -> None:
    l.trang_thai = TT_DA_PHAT_HANH
    g = SanXuatGoiPhatHanh(ma=f"G-{l.ma}", created_at=luc or datetime.now(timezone.utc))
    s.add(g)
    s.flush()
    s.add(SanXuatCongViec(goi_id=g.id, lsx_id=l.id, ten_cong_doan="In"))
    s.commit()


# ============================================================== xếp, lọc, chip
def test_xep_gap_truoc_roi_han_tang_dan_khong_han_cuoi(mt):
    client, h, s, _c = mt
    hn = _hom_nay()
    _lenh(s, "BD-X-KHONGHAN")
    _lenh(s, "BD-X-MUON", han=hn + timedelta(days=9))
    _lenh(s, "BD-X-SOM", han=hn + timedelta(days=1))
    _lenh(s, "BD-X-GAP", han=hn + timedelta(days=20), gap=True)
    b = _ban(client, h, tab="cho_day")
    assert _ma(b) == ["BD-X-GAP", "BD-X-SOM", "BD-X-MUON", "BD-X-KHONGHAN"]
    assert b["dem_tab"]["cho_day"] == 4


def test_ky_loc_theo_han_giao(mt):
    client, h, s, _c = mt
    hn = _hom_nay()
    _lenh(s, "BD-K-1", han=hn + timedelta(days=1))
    _lenh(s, "BD-K-2", han=hn + timedelta(days=30))
    b = _ban(client, h, tab="cho_day", han_tu=hn, han_den=hn + timedelta(days=5))
    assert _ma(b) == ["BD-K-1"] and b["dem_tab"]["cho_day"] == 1


def test_qua_han_theo_gio_xuong_va_con_ngay(mt):
    client, h, s, _c = mt
    hn = _hom_nay()
    _lenh(s, "BD-H-QUA", han=hn - timedelta(days=3))
    _lenh(s, "BD-H-SAT", han=hn + timedelta(days=2))
    _lenh(s, "BD-H-XA", han=hn + timedelta(days=10))
    d = {x["ma"]: x for x in _ban(client, h, tab="cho_day")["dong"]}
    assert d["BD-H-QUA"]["qua_han_ngay"] == 3 and d["BD-H-QUA"]["con_ngay"] is None
    assert d["BD-H-SAT"]["con_ngay"] == 2 and d["BD-H-SAT"]["qua_han_ngay"] is None
    assert d["BD-H-XA"]["con_ngay"] is None and d["BD-H-XA"]["qua_han_ngay"] is None


def test_dem_chip_khop_so_dong_khi_loc_tung_chip(mt):
    client, h, s, c = mt
    hn = _hom_nay()
    g = _giay(s)
    _ton(s, _giay_hang(g), 20)                          # đủ cho một lệnh giấy
    _lenh(s, "BD-C-KHONGCAN", han=hn - timedelta(days=1))
    du = _lenh_giay(s, c, ma="BD-C-DU", giay_id=g.id, so_to_nguyen=200)
    thieu = _lenh_giay(s, c, ma="BD-C-THIEU", giay_id=g.id, so_to_nguyen=200)
    _lenh_giay(s, c, ma="BD-C-CHUA", giay_id=g.id, so_to_nguyen=200)
    gc = _dung_giu_cho(s)
    gc.bat(lsx_id=du.id)
    gc.bat(lsx_id=thieu.id)
    b = _ban(client, h, tab="cho_day")
    dem = b["dem_loc"]
    assert dem == {"day_duoc": 2, "thieu": 1, "chua_giu": 1, "cho_cum": 0, "qua_han": 1}
    for chip, n in dem.items():
        r = _ban(client, h, tab="cho_day", loc=chip)
        assert r["tong"] == n and len(r["dong"]) == n, chip
    tt = {d["ma"]: d["tinh_trang_day"] for d in b["dong"]}
    assert tt == {"BD-C-KHONGCAN": "khong_can", "BD-C-DU": "du", "BD-C-THIEU": "thieu",
                  "BD-C-CHUA": "chua_giu"}
    mon = next(d for d in b["dong"] if d["ma"] == "BD-C-THIEU")["thieu"]
    assert mon and mon[0]["ten"] == g.ten and mon[0]["so"] > 0


def test_phan_trang_25(mt):
    client, h, s, _c = mt
    for i in range(27):
        _lenh(s, f"BD-P-{i:02d}")
    q = dict(tab="cho_day", tim="BD-P-")
    b1 = _ban(client, h, **q)
    assert len(b1["dong"]) == 25 and b1["tong"] == 27
    assert len(_ban(client, h, trang=2, **q)["dong"]) == 2


def test_tim_theo_khach(mt):
    client, h, s, c = mt
    l = _lenh(s, "BD-T-1")
    o = s.get(Order, l.order_id)
    o.customer_id = c.id
    _lenh(s, "BD-T-2")
    s.commit()
    assert _ma(_ban(client, h, tab="cho_day", tim="Khách bàn")) == ["BD-T-1"]


def test_loc_theo_khach_va_gap_o_may_chu(mt):
    client, h, s, c = mt
    l1 = _lenh(s, "BD-K-1", gap=True)
    l2 = _lenh(s, "BD-K-2")
    _lenh(s, "BD-K-3", gap=True)
    for l in (l1, l2):
        s.get(Order, l.order_id).customer_id = c.id
    s.commit()
    assert sorted(_ma(_ban(client, h, tab="cho_day", khach_id=c.id))) == ["BD-K-1", "BD-K-2"]
    assert sorted(_ma(_ban(client, h, tab="cho_day", gap="true"))) == ["BD-K-1", "BD-K-3"]
    b = _ban(client, h, tab="cho_day", khach_id=c.id, gap="true")
    assert _ma(b) == ["BD-K-1"] and b["tong"] == 1
    # Ô lọc Khách hàng liệt kê khách có lệnh trong tab, không bị thu hẹp bởi chính bộ lọc khách.
    assert {"id": c.id, "ten": c.name} in _ban(client, h, tab="cho_day", khach_id=c.id)["khach_loc"]


def test_tab_da_day_xep_moi_nhat_truoc_va_ky_theo_luc_day(mt):
    client, h, s, _c = mt
    a = _lenh(s, "BD-D-CU")
    b = _lenh(s, "BD-D-MOI")
    x = _lenh(s, "BD-D-XA")
    _da_day(s, a, datetime.now(timezone.utc) - timedelta(days=5))
    _da_day(s, b, datetime.now(timezone.utc) - timedelta(days=1))
    _da_day(s, x, datetime.now(timezone.utc) - timedelta(days=60))
    r = _ban(client, h, tab="da_day")
    assert _ma(r) == ["BD-D-MOI", "BD-D-CU"], "mặc định 30 ngày gần nhất"
    assert r["dong"][0]["luc_day"] is not None and "han_giao" in r["dong"][0]
    r2 = _ban(client, h, tab="da_day", day_tu=_hom_nay() - timedelta(days=90), day_den=_hom_nay())
    assert len(r2["dong"]) == 3
    assert r["dem_tab"]["da_day"] == 2


def test_json_khong_co_khoa_tien(mt):
    client, h, s, c = mt
    g = _giay(s)
    _lenh_giay(s, c, ma="BD-M-1", giay_id=g.id, so_to_nguyen=200)
    _da_day(s, _lenh(s, "BD-M-2"))
    for tab in ("cho_day", "da_day"):
        txt = json.dumps(_ban(client, h, tab=tab))
        for k in ("don_gia", "thanh_tien", "gia_", "tien"):
            assert f'"{k}' not in txt, k
    lid = s.query(Lsx).filter(Lsx.ma == "BD-M-1").one().id
    ngan = json.dumps(client.get(f"{GOC}/lenh/{lid}/ngan", headers=h).json())
    assert "don_gia" not in ngan and "thanh_tien" not in ngan


# ============================================================== cụm
def _cum_hai(s, ma_a: str, ma_b: str, *, tt_b=TT_SAN_SANG):
    """Hai lệnh cùng đơn, cùng nhóm thành phẩm ⇒ một cụm."""
    a = _lenh(s, ma_a, nhom="Bộ hộp")
    b = _lenh(s, ma_b, nhom="Bộ hộp", don=a.order_id, tt=tt_b)
    return a, b


def test_cum_mot_lenh_thieu_ca_cum_khong_tick_keo_boi_dung_ma(mt):
    client, h, s, c = mt
    g = _giay(s)
    thieu = _lenh_giay(s, c, ma="BD-CUM-THIEU", giay_id=g.id, so_to_nguyen=200)
    s.get(OrderLine, thieu.order_line_id).nhom = "Bộ hộp"
    s.commit()
    kia = _lenh(s, "BD-CUM-DU", nhom="Bộ hộp", don=thieu.order_id)
    _dung_giu_cho(s).bat(lsx_id=thieu.id)
    d = {x["ma"]: x for x in _ban(client, h, tab="cho_day")["dong"]}
    assert set(d) == {"BD-CUM-THIEU", "BD-CUM-DU"}
    for x in d.values():
        assert x["can_tick"] is False
        assert x["cum_id"] == min(thieu.id, kia.id)
        assert {m["ma"] for m in x["cum_lsx"]} == {"BD-CUM-THIEU", "BD-CUM-DU"}
        assert [k["ma"] for k in x["keo_boi"]] == ["BD-CUM-THIEU"]
    assert d["BD-CUM-DU"]["tinh_trang_day"] == "khong_can"
    assert d["BD-CUM-DU"]["ly_do_khong_tick"] == "Chờ BD-CUM-THIEU đủ vật tư"
    assert d["BD-CUM-THIEU"]["ly_do_khong_tick"].startswith("Còn thiếu")
    dem = _ban(client, h, tab="cho_day")["dem_loc"]
    assert dem["cho_cum"] == 1 and dem["day_duoc"] == 0
    assert _ma(_ban(client, h, tab="cho_day", loc="cho_cum")) == ["BD-CUM-DU"]


def test_cum_lenh_nhap_keo_cum_lai_va_duoc_goi_dich_danh(mt):
    """Review Focus 2: lệnh Nháp không hiện trên tab nhưng dòng phải gọi tên nó."""
    client, h, s, _c = mt
    a, b = _cum_hai(s, "BD-N-A", "BD-N-NHAP", tt_b=TT_NHAP)
    d = _ban(client, h, tab="cho_day")["dong"]
    assert _ma({"dong": d}) == ["BD-N-A"]
    x = d[0]
    assert x["can_tick"] is False
    assert {m["ma"] for m in x["cum_lsx"]} == {"BD-N-A", "BD-N-NHAP"}
    assert x["keo_boi"] == [{"id": b.id, "ma": "BD-N-NHAP", "ly_do": "còn Nháp"}]
    assert x["ly_do_khong_tick"] == "BD-N-NHAP còn Nháp"


def test_cum_thanh_vien_o_trang_khac_van_nam_trong_cum_lsx(mt):
    client, h, s, _c = mt
    for i in range(24):                                  # đẩy hai lệnh cụm sang trang 2
        _lenh(s, f"BD-PG-{i:02d}", han=_hom_nay() + timedelta(days=1))
    a, b = _cum_hai(s, "BD-PG-A", "BD-PG-B")
    r = _ban(client, h, tab="cho_day", moi_trang=25)
    tren = {x["ma"]: x for x in r["dong"]}
    assert "BD-PG-A" in tren and "BD-PG-B" not in tren, "B phải nằm ở trang 2"
    assert {m["ma"] for m in tren["BD-PG-A"]["cum_lsx"]} == {"BD-PG-A", "BD-PG-B"}
    assert tren["BD-PG-A"]["can_tick"] is True
    r2 = _ban(client, h, tab="cho_day", tim="BD-PG-A")
    assert {m["ma"] for m in r2["dong"][0]["cum_lsx"]} == {"BD-PG-A", "BD-PG-B"}, \
        "ô tìm không được làm rớt thành viên cụm"


def test_cum_du_ca_hai_thi_tick_duoc_va_day_ca_cum(mt):
    client, h, s, _c = mt
    a, b = _cum_hai(s, "BD-OK-A", "BD-OK-B")
    d = _ban(client, h, tab="cho_day")["dong"]
    assert all(x["can_tick"] for x in d) and all(x["keo_boi"] == [] for x in d)
    # Màn tick cả cụm nên gửi đủ cả hai; lệnh thứ hai đi theo cụm của lệnh trước, không báo lỗi.
    r = client.post(f"{GOC}/day-ngay", json={"lsx_ids": [a.id, b.id]}, headers=h)
    assert r.status_code == 200, r.text
    assert sorted(r.json()["da_day"]) == ["BD-OK-A", "BD-OK-B"] and r.json()["loi"] == []
    s.expire_all()
    assert s.get(Lsx, b.id).trang_thai == TT_DA_PHAT_HANH


# ============================================================== đẩy nhiều
def test_day_3_cum_1_cum_mat_giu_cho_2_di_1_nam_lai(mt):
    """Review Focus 4: cụm B vừa mất giữ chỗ giữa lúc màn đã tải."""
    client, h, s, c = mt
    g = _giay(s)
    _ton(s, _giay_hang(g), 100)
    a = _lenh_giay(s, c, ma="BD-3-A", giay_id=g.id, so_to_nguyen=200)
    b = _lenh_giay(s, c, ma="BD-3-B", giay_id=g.id, so_to_nguyen=200)
    cc = _lenh_giay(s, c, ma="BD-3-C", giay_id=g.id, so_to_nguyen=200)
    gc = _dung_giu_cho(s)
    for l in (a, b, cc):
        gc.bat(lsx_id=l.id)
    assert all(x["can_tick"] for x in _ban(client, h, tab="cho_day")["dong"])
    s.query(VatTuGiuCho).filter(VatTuGiuCho.lsx_id == b.id).delete()      # nhả thẳng DB
    s.get(Lsx, b.id).giu_cho_bat = False
    s.commit()
    r = client.post(f"{GOC}/day-ngay", json={"lsx_ids": [a.id, b.id, cc.id]}, headers=h)
    assert r.status_code == 200, r.text
    kq = r.json()
    assert sorted(kq["da_day"]) == ["BD-3-A", "BD-3-C"]
    assert [x["ma"] for x in kq["loi"]] == ["BD-3-B"] and "Chưa đẩy được" in kq["loi"][0]["ly_do"]
    s.expire_all()
    assert s.get(Lsx, b.id).trang_thai == TT_SAN_SANG
    assert s.get(Lsx, a.id).trang_thai == TT_DA_PHAT_HANH


def test_day_ngay_toi_da_200_lenh(mt):
    client, h, _s, _c = mt
    r = client.post(f"{GOC}/day-ngay", json={"lsx_ids": list(range(1, 202))}, headers=h)
    assert r.status_code == 422


def test_day_ngay_cum_bi_chan_bao_loi_tung_lenh_duoc_chon(mt):
    client, h, s, _c = mt
    a, b = _cum_hai(s, "BD-L-A", "BD-L-B")
    _lenh(s, "BD-L-NHAP", nhom="Bộ hộp", don=a.order_id, tt=TT_NHAP)
    r = client.post(f"{GOC}/day-ngay", json={"lsx_ids": [a.id, b.id]}, headers=h)
    assert r.status_code == 200
    loi = r.json()["loi"]
    assert sorted(x["ma"] for x in loi) == ["BD-L-A", "BD-L-B"] and r.json()["da_day"] == []
    assert all("Nháp" in x["ly_do"] for x in loi)


# ============================================================== ngăn và lịch sử
def test_ngan_vat_tu_tach_da_giu_kho_va_dang_ve(mt):
    client, h, s, c = mt
    g = _giay(s)
    _ton(s, _giay_hang(g), 5)
    a = _lenh_giay(s, c, ma="BD-NG-1", giay_id=g.id, so_to_nguyen=200)
    _dung_giu_cho(s).bat(lsx_id=a.id)
    r = client.get(f"{GOC}/lenh/{a.id}/ngan", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["dau"]["lsx_id"] == a.id and body["dau"]["san_pham"] == "BD-NG-1"
    (m,) = body["vat_tu"]
    assert m["can"] == pytest.approx(16.77, abs=0.05)
    assert m["da_giu_kho"] == pytest.approx(5) and m["da_giu_dang_ve"] == 0
    assert m["tinh_trang"] == "thieu"
    assert client.get(f"{GOC}/lenh/999999/ngan", headers=h).status_code == 404


def test_lich_su_moi_nhat_truoc_gom_nhat_ky_hen_cu(mt):
    from app.models.audit import AuditLog

    client, h, s, _c = mt
    l = _lenh(s, "BD-LS")
    s.add(AuditLog(actor_user_id=None, action="xep_lich_hen_day", target=f"lsx:{l.id}",
                   detail="Lệnh BD-LS: 01/12/2026 08:00"))
    s.commit()
    assert client.post(f"{GOC}/day-ngay", json={"lsx_ids": [l.id]}, headers=h).status_code == 200
    r = client.get(f"{GOC}/lenh/{l.id}/lich-su", headers=h)
    assert r.status_code == 200, r.text
    assert [x["viec"] for x in r.json()] == ["Đẩy xuống xưởng", "Hẹn đẩy"]
    assert client.get(f"{GOC}/lenh/999999/lich-su", headers=h).status_code == 404


# ============================================================== route
MOI = {"ban", "day_ngay", "lich_su", "ngan_lenh"}


def test_moi_route_moi_co_cua_quyen():
    from app.routers import xep_lich as r

    cay = ast.parse(_inspect.getsource(r))
    ham = {n.name: n for n in ast.walk(cay) if isinstance(n, ast.FunctionDef) and n.name in MOI}
    assert set(ham) == MOI
    for ten, n in ham.items():
        nguon = ast.unparse(n)
        doc = any(".get(" in ast.unparse(d) for d in n.decorator_list)
        mong = "require_permission(MODULE, 'read')" if doc else "require_permission(MODULE, 'approve')"
        assert mong in nguon, ten


def test_route_hen_da_go():
    from app.routers.xep_lich import router

    cac = {(m, r.path) for r in router.routes for m in getattr(r, "methods", ())}
    for loai in ("/api/xep-lich/hen", "/api/xep-lich/hen-theo-loc", "/api/xep-lich/hen/{lsx_id}",
                 "/api/xep-lich/lenh/{lsx_id}/lich-su-hen"):
        assert not any(p == loai for _m, p in cac), loai


def test_duong_ghi_day_ngay_day_sse():
    from app.routers import xep_lich as r

    cay = ast.parse(_inspect.getsource(r))
    (n,) = [n for n in ast.walk(cay) if isinstance(n, ast.FunctionDef) and n.name == "day_ngay"]
    assert "_phat_lich_doi(" in ast.unparse(n)
    nguon = _inspect.getsource(__import__("app.services.xep_lich.ban_day", fromlist=["x"]))
    assert "sau_phat_hanh.bao(" in nguon


def test_router_khong_goi_ham_ghi_cua_giu_cho():
    """Spec 6.8: Xếp lịch chỉ đọc giữ chỗ."""
    from app.routers import xep_lich as r

    nguon = _inspect.getsource(r)
    for ham in ("GiuChoService", ".bat(", ".bat_nhieu(", ".tat(", "nhat_them"):
        assert ham not in nguon, ham
