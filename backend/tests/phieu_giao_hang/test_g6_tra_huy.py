"""G6 bước 3 Phiếu giao hàng: số còn trả được trên phiếu, câu chặn nêu đúng hóa đơn, bấm hai lần chỉ một đề
nghị, hủy và khách trả đẩy tin ngay."""
from __future__ import annotations

from app.db import SessionLocal
from app.models.stock_request import StockRequest
from app.realtime import hub

from tests.test_hoa_don_ban_api import ghi_chung_tu
from tests.phieu_giao_hang.test_g3_kho import (  # noqa: F401 — `h` là fixture
    GOC, _chuyen, _don, _ghi_so, _gui, _hai_don, _khach, _nhap_tra, _tra, _xem, _xuat, h,
)


def _dong(client, h, p: dict, order_id: int) -> dict:
    (d,) = [x for x in _xem(client, h, p)["dong"] if x["order_id"] == order_id]
    return d


def _so_de_nghi_nhap(p: dict) -> int:
    with SessionLocal() as db:
        return db.query(StockRequest).filter(
            StockRequest.phieu_giao_hang_id == p["id"], StockRequest.loai == "NHAP").count()


def test_so_con_tra_duoc_theo_tung_don(client, h):
    _kh, (a, _la), (b, _lb), p = _hai_don(client, h)
    assert [d["con_tra"] for d in p["dong"]] == [0, 0]  # kho chưa xuất thì chưa trả được
    _xuat(client, h, p, (a, 10))
    assert (_dong(client, h, p, a)["con_tra"], _dong(client, h, p, b)["con_tra"]) == (10, 0)
    assert _tra(client, h, p, a, 3).status_code == 200
    d = _dong(client, h, p, a)
    assert (d["con_tra"], d["cho_tra"]) == (7, 3)
    assert _ghi_so(client, h, _nhap_tra(client, h, p, a, 3)).status_code == 200
    d = _dong(client, h, p, a)
    assert (d["con_tra"], d["cho_tra"], d["so_giao"]) == (7, 0, 7)


def test_chan_tra_phan_da_ghi_hoa_don_noi_ro_hoa_don_nao(client, h):
    kh, (a, la), _b, p = _hai_don(client, h)
    _xuat(client, h, p, (a, 10))
    r = ghi_chung_tu(client, h, kh, [(a, la, _chuyen(p, a).id, 6)], so="0009100")
    assert r.status_code == 201, r.text
    (ma,) = [c["ma"] for c in _xem(client, h, p)["tong_quan"]["hoa_don"]["chung_tu"]]
    r = _tra(client, h, p, a, 5)
    assert r.status_code == 400, r.text
    cau = r.json()["detail"]
    assert ma in cau and "Hóa đơn bán" in cau and "Hop A" in cau, cau
    assert _so_de_nghi_nhap(p) == 0
    assert _tra(client, h, p, a, 4).status_code == 200  # phần chưa ghi vẫn trả được


def test_hai_nguoi_bam_cung_luc_chi_ra_mot_de_nghi(client, h):
    _kh, (a, _la), _b, p = _hai_don(client, h)
    _xuat(client, h, p, (a, 10))
    truoc = _xem(client, h, p)
    than = {"ban": truoc["ban_sua"], "dong": [{"dong_id": _dong(client, h, p, a)["id"], "so_luong": 2}]}
    assert client.post(f"{GOC}/{p['id']}/tra-hang", headers=h, json=than).status_code == 200
    assert client.post(f"{GOC}/{p['id']}/tra-hang", headers=h, json=than).status_code == 409
    assert _so_de_nghi_nhap(p) == 1


def test_huy_va_khach_tra_day_tin_cho_man_dang_mo(client, h, monkeypatch):
    tin: list[tuple[str, list[str]]] = []
    goc = hub.gui

    def ghi(event, *, quyen=None, **k):
        tin.append((event.get("type"), list(quyen or [])))
        return goc(event, quyen=quyen, **k)

    monkeypatch.setattr(hub, "gui", ghi)
    kh = _khach()
    a, (la,) = _don(kh)
    nhap = client.post(GOC, headers=h, json={
        "customer_id": kh, "ngay_giao": "2099-01-01",
        "dong": [{"order_id": a, "order_line_id": la, "so_luong": 2}]}).json()
    tin.clear()
    r = client.post(f"{GOC}/{nhap['id']}/huy", headers=h, json={"ban": nhap["ban_sua"], "ly_do": "Lap nham"})
    assert r.status_code == 200, r.text
    assert any(t == "giao_hang_changed" and "phieu_giao_hang" in q for t, q in tin), tin

    p = _gui(client, h, kh, (a, la, 4))
    _xuat(client, h, p, (a, 4))
    tin.clear()
    assert _tra(client, h, p, a, 1).status_code == 200
    assert any(t == "giao_hang_changed" and "phieu_giao_hang" in q for t, q in tin), tin
