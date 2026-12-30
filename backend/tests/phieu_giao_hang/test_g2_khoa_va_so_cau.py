"""Ba chỗ sửa sau G2: danh sách đơn lấy được đọc theo lô; gửi kho khóa thêm dòng kho (cả đường xuất
hàng cũ); hủy phiếu khóa đề nghị kho trước khi xem kho đã lập phiếu chưa."""
from __future__ import annotations

from datetime import date

from app.db import SessionLocal
from app.models.phieu_giao_hang import PhieuGiaoHang
from app.repositories.delivery_repo import DeliveryRepository
from app.repositories.phieu_giao_hang_repo import PhieuGiaoHangRepository
from app.repositories.stock_request_repo import StockRequestRepository

from tests.test_xuat_hang_don_ban import _xuat
from tests.test_don_hang_khong_n_cong_1 import _so_cau
from tests.test_don_thuong_mai import _hang
from tests.test_luot_xuat_thuong_mai import _don_chot, _kho, _nhap
from tests.phieu_giao_hang.test_g2_lap_xac_nhan import (  # noqa: F401 — `h` là fixture
    GOC, _de_nghi, _don, _khach, _lap, _xac_nhan, h,
)


def _them(client, h, kh: int, hid: int, dv, n: int) -> None:
    """n đơn sản xuất (3 dòng) + n đơn thương mại của một khách, kèm phiếu đã gửi và phiếu chờ duyệt."""
    for i in range(n):
        o, lids = _don(kh, ("Hop", 100, None), ("Tui", 100, None), ("Nhan", 100, None))
        assert _xac_nhan(client, h, _lap(client, h, kh, (o, lids[0], 1))).status_code == 200
        cho = _lap(client, h, kh, (o, lids[1], 1))
        with SessionLocal() as db:
            db.get(PhieuGiaoHang, cho["id"]).trang_thai = "cho_duyet"
            db.commit()
        d = client.post("/api/thuong-mai/don", headers=h, json={
            "customer_id": kh, "lines": [{"hang_id": hid, "dvt": dv, "qty": 3}]}).json()
        assert client.post(f"/api/orders/{d['id']}/confirm", headers=h).status_code == 200


def test_don_lay_duoc_so_cau_khong_tang_theo_so_don(client, h):
    hid, dv = _hang(client, h, "TM-SC", gia=5000)
    kh = _khach()
    _them(client, h, kh, hid, dv, 1)
    url = f"{GOC}/don-lay-duoc?khach_id={kh}"
    it = _so_cau(client, h, url)
    _them(client, h, _khach("sc2"), hid, dv, 1)  # khách khác: phiếu chờ duyệt nhiều lên
    _them(client, h, kh, hid, dv, 4)
    nhieu = _so_cau(client, h, url)
    ra = client.get(url, headers=h).json()
    assert ra["total"] == 10 and nhieu <= it + 2, (it, nhieu)
    sx = [d for d in ra["items"] if not d["thuong_mai"]]
    assert len(sx) == 5 and all(d["da_giao_pct"] == 0 for d in sx)


def test_don_lay_duoc_bo_don_het_hang(client, h):
    hid, dv = _hang(client, h, "TM-HH", gia=5000)
    kho = _kho(client, h, "Kho HH")
    _nhap(client, h, kho, hid, dv, 10, 3000)
    a = _don_chot(client, h, hid, dv, qty=2, kh="KH HH")
    kh, al = a["customer_id"], a["lines"][0]["id"]
    o, (l,) = _don(kh)
    assert _xac_nhan(client, h, _lap(client, h, kh, (a["id"], al, 2), kho_id=kho)).status_code == 200
    assert _xac_nhan(client, h, _lap(client, h, kh, (o, l, 100))).status_code == 200
    r = client.get(f"{GOC}/don-lay-duoc", headers=h, params={"khach_id": kh})
    assert r.json() == {"items": [], "total": 0, "trang": 1}, r.text


def _ghi_thu_tu(monkeypatch) -> list:
    nhat_ky: list = []

    def nghe(lop, ten, nhan):
        goc = getattr(lop, ten)

        def moi(self, *a, **k):
            if nhan != "phieu" or k.get("khoa"):
                nhat_ky.append((nhan, a[0]))
            return goc(self, *a, **k)

        monkeypatch.setattr(lop, ten, moi)

    nghe(PhieuGiaoHangRepository, "khoa_khach", "khach")
    nghe(PhieuGiaoHangRepository, "get", "phieu")
    nghe(PhieuGiaoHangRepository, "khoa_kho", "kho")
    nghe(StockRequestRepository, "lock_for_update", "de_nghi")
    # Lập phiếu và ghi sổ khóa đề nghị qua `khoa_nhieu` (nhiều id một lượt): ghi từng id vào cùng nhật ký.
    khoa_nhieu = StockRequestRepository.khoa_nhieu

    def nhieu(self, ids):
        ids = list(ids)
        nhat_ky.extend(("de_nghi", i) for i in ids if i)
        return khoa_nhieu(self, ids)

    monkeypatch.setattr(StockRequestRepository, "khoa_nhieu", nhieu)
    nghe(DeliveryRepository, "yeu_cau_kho_da_co_phieu", "xem_phieu_kho")
    return nhat_ky


def _thu_tu_khoa(nhat_ky: list) -> list[str]:
    """Thứ tự khóa LẦN ĐẦU của từng loại dòng."""
    return list(dict.fromkeys(n for n, _ in nhat_ky))


def test_xac_nhan_khoa_khach_phieu_roi_kho(client, h, monkeypatch):
    kh = _khach()
    o, (l,) = _don(kh)
    p = _lap(client, h, kh, (o, l, 10))
    nhat_ky = _ghi_thu_tu(monkeypatch)
    assert _xac_nhan(client, h, p).status_code == 200
    assert _thu_tu_khoa(nhat_ky)[:3] == ["khach", "phieu", "kho"], nhat_ky
    assert ("kho", p["kho_id"]) in nhat_ky


def test_duong_xuat_hang_cu_cung_khoa_khach_roi_kho(client, h, monkeypatch):
    kh = _khach()
    o, (l,) = _don(kh)
    hid, dv = _hang(client, h, "TM-KHOA", gia=5000)
    kho = _kho(client, h, "Kho khoa")
    _nhap(client, h, kho, hid, dv, 10, 3000)
    a = _don_chot(client, h, hid, dv, qty=2, kh="KH khoa")
    nhat_ky = _ghi_thu_tu(monkeypatch)
    r = _xuat(client, h, o, l, 5)
    assert r.status_code == 201, r.text
    assert _thu_tu_khoa(nhat_ky)[:2] == ["khach", "kho"], nhat_ky

    nhat_ky.clear()
    r = client.post(f"/api/thuong-mai/don/{a['id']}/xuat", headers=h, json={
        "kho_id": kho, "ghi_so": False, "lines": [{"order_line_id": a["lines"][0]["id"], "qty": 1}]})
    assert r.status_code == 201, r.text
    assert _thu_tu_khoa(nhat_ky)[:2] == ["khach", "kho"], nhat_ky
    assert ("kho", kho) in nhat_ky


def test_huy_khoa_de_nghi_truoc_khi_xem_kho_da_lap_phieu(client, h, monkeypatch):
    kh = _khach()
    o, (l,) = _don(kh)
    p = _xac_nhan(client, h, _lap(client, h, kh, (o, l, 10))).json()
    (yc,) = _de_nghi(p["id"])
    nhat_ky = _ghi_thu_tu(monkeypatch)
    r = client.post(f"{GOC}/{p['id']}/huy", headers=h, json={"ban": p["ban_sua"], "ly_do": "Hoan"})
    assert r.status_code == 200, r.text
    assert nhat_ky.index(("de_nghi", yc.id)) < [n for n, _ in nhat_ky].index("xem_phieu_kho"), nhat_ky


def test_lap_phieu_kho_khoa_de_nghi(client, h, monkeypatch):
    """Kho lập phiếu xuất cũng khóa đề nghị, không thì khóa ở bên hủy vô tác dụng."""
    kh = _khach()
    o, (l,) = _don(kh)
    p = _xac_nhan(client, h, _lap(client, h, kh, (o, l, 10))).json()
    (yc,) = _de_nghi(p["id"])
    nhat_ky = _ghi_thu_tu(monkeypatch)
    client.post("/api/kho/phieu", headers=h, json={
        "request_id": yc.id, "kho_id": yc.kho_id, "lines": [{"request_line_id": yc.lines[0].id, "so_luong": 1}]})
    assert ("de_nghi", yc.id) in nhat_ky
