"""Bảng "Việc của tôi" và "Việc phòng": số trên tab khớp số dòng, lọc sắp chia trang ở máy chủ, chia từng
món, người ngoài không thấy."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import event

from app.db import SessionLocal
from app.models.order import Order, OrderLine
from app.models.phan_viec import PhanViec
from tests.phan_viec.test_api_phan_viec import _ban, _get, _post, _quyen
from tests.phan_viec.test_may_viec import _bao_gia, _co_hang, _dem_sql, _mot, _nhan, _sua
from tests.test_sales_invoices_api import _sales_order


def _tabs(client, ai: int) -> dict:
    return _get(client, ai, "/tabs")


def _bang(client, ai: int, **params) -> dict:
    return _get(client, ai, "/table", **params)


def _don_hai_mon(suffix: str) -> int:
    don, _ = _sales_order(suffix=suffix)
    with SessionLocal() as db:
        mau = db.get(Order, don).lines[0]
        db.add(OrderLine(**{c.name: getattr(mau, c.name) for c in OrderLine.__table__.columns
                            if c.name not in ("id", "qty", "description")}, qty=7, description="Hộp thứ hai"))
        db.commit()
    return don


def test_so_tren_tab_khop_so_dong_va_nguoi_ngoai_khong_thay(client):
    n = _ban()
    for so in ("BG-BV-1", "BG-BV-2"):
        _bao_gia(so)

    t = _tabs(client, n["truong"])
    assert t["mine"] == 0 and [(u["role"], u["open"], u["queued"]) for u in t["units"]] == [("dispatch", 2, 2)]
    vai = t["units"][0]["id"]
    ra = _bang(client, n["truong"], view="unit", unitId=vai)
    assert ra["total"] == 2 and len(ra["rows"]) == 2
    assert {p["name"]: p["role"] for p in ra["people"]} == {"A": "member", "B": "member"}

    viec = ra["rows"][0]["item"]["id"]
    _post(client, n["truong"], "/items/dispatch", {"itemIds": [viec], "userId": n["a"]})
    assert _tabs(client, n["a"])["mine"] == 1 == _bang(client, n["a"], view="mine")["total"]
    # người nhận trả lại: trưởng thấy ai trả và lý do, người chưa ai giữ đứng trước
    _post(client, n["a"], f"/items/{viec}/return", {"reason": "Đang bận đơn khác"})
    dau = _bang(client, n["truong"], view="unit", unitId=vai)["rows"][0]["item"]
    assert dau["note"] == "Đang bận đơn khác" and dau["returnedBy"]["id"] == n["a"]
    assert _tabs(client, n["a"])["mine"] == 0

    # chia lại cho người khác: người mới vẫn thấy ai đã trả lại
    _post(client, n["truong"], "/items/dispatch", {"itemIds": [viec], "userId": n["b"]})
    moi = _bang(client, n["b"], view="mine")["rows"][0]["item"]
    assert moi["returnedBy"]["id"] == n["a"]

    assert _tabs(client, n["ngoai"]) == {"mine": 0, "units": []}
    _get(client, n["ngoai"], "/table", ma=403, view="unit", unitId=vai)
    _get(client, n["ngoai"], f"/items/{viec}/lines", ma=404)


def test_loc_sap_chia_trang_o_may_chu_va_so_cau_sql_khong_tang(client):
    n = _ban()
    for i in range(1, 4):
        _bao_gia(f"BG-LOC-{i}")
    vai = _tabs(client, n["truong"])["units"][0]["id"]
    with _dem_sql() as it:
        _bang(client, n["truong"], view="unit", unitId=vai)
    for i in range(4, 10):
        _bao_gia(f"BG-LOC-{i}")
    with _dem_sql() as nhieu:
        ca = _bang(client, n["truong"], view="unit", unitId=vai, pageSize=100)
    assert ca["total"] == 9 and len(nhieu) == len(it), (len(it), len(nhieu))

    hai = _bang(client, n["truong"], view="unit", unitId=vai, pageSize=4, page=3)
    assert (hai["total"], len(hai["rows"])) == (9, 1)
    so = lambda ra: [r["item"]["source"]["number"] for r in ra["rows"]]
    assert so(_bang(client, n["truong"], view="unit", unitId=vai, sort="source", dir="desc"))[0] == "BG-LOC-9"
    assert so(_bang(client, n["truong"], view="unit", unitId=vai, q="loc-7")) == ["BG-LOC-7"]
    assert _bang(client, n["truong"], view="unit", unitId=vai, steps="lap_phieu_thu")["total"] == 0
    assert _bang(client, n["truong"], view="unit", unitId=vai, overdue=True)["total"] == 0
    assert ca["kinds"] == [{"step": "lap_don_ban", "title": ca["kinds"][0]["title"]}]


def test_han_lay_theo_ngay_giao_cua_don_va_tim_khong_dau_theo_hang(client):
    n = _ban()
    _nhan("phieu_giao_hang", n["vai"])
    don = _don_hai_mon("BV-HAN")
    _sua(Order, don, delivery_committed_date=date(2020, 1, 1))
    _co_hang(don)
    vai = _tabs(client, n["truong"])["units"][0]["id"]
    ra = _bang(client, n["truong"], view="unit", unitId=vai, overdue=True)
    dong = next(r for r in ra["rows"] if r["item"]["step"] == "lap_phieu_giao")
    assert dong["item"]["late"] is True and dong["item"]["due"].startswith("2020-01-01")
    assert _bang(client, n["truong"], view="unit", unitId=vai, q="hop thu hai")["total"] == 1


def test_chia_tung_mon_phan_con_lai_van_o_nguoi_cu_va_chung_mot_dong(client):
    n = _ban()
    _nhan("phieu_giao_hang", n["vai"])
    _quyen(n["vai"], "don_hang_ban", can_read=True)
    don = _don_hai_mon("BV-MON")
    _co_hang(don)
    v = _mot("lap_phieu_giao", don)
    vai = _tabs(client, n["truong"])["units"][0]["id"]
    mon = _get(client, n["truong"], f"/items/{v.id}/lines")["lines"]
    assert [(m["status"], m["alone"]) for m in mon] == [("queued", False), ("queued", False)]
    d1, d2 = (m["lineId"] for m in mon)

    _post(client, n["truong"], "/items/dispatch", {"itemIds": [v.id], "userId": n["a"]})
    _post(client, n["b"], f"/items/{v.id}/giveLine", {"lineId": d2, "userId": n["b"]}, ma=404)
    _post(client, n["truong"], f"/items/{v.id}/giveLine", {"lineId": d2, "userId": n["b"]})
    mon = {m["lineId"]: m for m in _get(client, n["truong"], f"/items/{v.id}/lines")["lines"]}
    assert (mon[d1]["assignee"]["id"], mon[d2]["assignee"]["id"]) == (n["a"], n["b"])
    assert mon[d1]["pieceId"] != mon[d2]["pieceId"] and mon[d2]["alone"] is True

    ra = _bang(client, n["truong"], view="unit", unitId=vai)
    nhom = [r for r in ra["rows"] if r["item"]["source"]["id"] == don]
    assert len(nhom) == 1 and len(nhom[0]["pieces"]) == 2
    u = _tabs(client, n["truong"])["units"][0]
    assert u["open"] == ra["total"]
    for ai in ("a", "b"):
        assert _tabs(client, n[ai])["mine"] == 1


def test_da_xong_cat_trang_trong_cau_truy_van(client):
    """Lịch sử càng dài càng phải đọc ngần ấy dòng: chỉ đúng một trang."""
    n = _ban()
    for i in range(1, 13):
        _bao_gia(f"BG-XONG-{i:02d}")
    vai = _tabs(client, n["truong"])["units"][0]["id"]
    with SessionLocal() as db:
        for i, v in enumerate(db.query(PhanViec).order_by(PhanViec.id).all()):
            v.trang_thai, v.nguoi_id = "xong", n["a"]
            v.xong_luc = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i)
        db.commit()

    doc: list[int] = []

    def dem(obj, _ctx):
        doc.append(obj.id)

    so = lambda ra: [r["item"]["source"]["number"] for r in ra["rows"]]
    event.listen(PhanViec, "load", dem)
    try:
        for ai, ts in ((n["a"], {"view": "done"}), (n["truong"], {"view": "unitDone", "unitId": vai})):
            doc.clear()
            ra = _bang(client, ai, **ts, pageSize=3, page=2)
            assert len(set(doc)) == 3, doc
            assert ra["total"] == 12 and so(ra) == ["BG-XONG-09", "BG-XONG-08", "BG-XONG-07"]
            assert [k["step"] for k in ra["kinds"]] == ["lap_don_ban"]
        doc.clear()
        xuoi = _bang(client, n["a"], view="done", pageSize=2, sort="due", dir="asc")
        assert so(xuoi) == ["BG-XONG-01", "BG-XONG-02"] and len(set(doc)) == 2
        assert _bang(client, n["a"], view="done", steps="lap_phieu_thu")["total"] == 0
        assert so(_bang(client, n["a"], view="done", q="xong-05")) == ["BG-XONG-05"]
    finally:
        event.remove(PhanViec, "load", dem)
