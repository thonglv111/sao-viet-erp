"""Dòng đơn đã nằm trên phiếu giao hàng thì không được dựng lại (đơn thương mại còn nháp là đường
duy nhất xóa dòng đơn; đơn đã chốt không sửa, không mở lại)."""
from __future__ import annotations

from datetime import date

from app.db import SessionLocal
from app.models.order import Order
from app.models.phieu_giao_hang import PhieuGiaoHang, PhieuGiaoHangDong

from tests.test_don_thuong_mai import _hang, _khach
from tests.test_giao_hang_api import _admin


def test_dong_co_phieu_thi_khong_dung_lai_duoc(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")
    h = _admin(client)
    hid, dv = _hang(client, h, "TM-CHAN", gia=5000)
    khach = _khach(client, h, "KH chặn sửa")
    dong = [{"hang_id": hid, "dvt": dv, "qty": 4}]
    d = client.post("/api/thuong-mai/don", headers=h, json={"customer_id": khach, "lines": dong}).json()
    ol = d["lines"][0]["id"]
    with SessionLocal() as db:
        p = PhieuGiaoHang(ma="PGH9001", customer_id=khach, ngay_giao=date.today())
        p.dong.append(PhieuGiaoHangDong(order_id=d["id"], order_line_id=ol, so_luong=1))
        db.add(p)
        db.commit()

    for duong, than in ((f"/api/thuong-mai/don/{d['id']}/dong", {"lines": dong}),
                        (f"/api/thuong-mai/don/{d['id']}", {"customer_id": khach, "lines": dong})):
        r = client.put(duong, headers=h, json=than)
        assert r.status_code == 400, r.text
        assert "PGH9001" in r.json()["detail"]
    with SessionLocal() as db:
        assert [ln.id for ln in db.get(Order, d["id"]).lines] == [ol]
