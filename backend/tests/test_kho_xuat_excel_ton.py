"""Xuất Excel tồn kho theo lô (`GET /api/kho/phieu/lo/export.xlsx`).

Route từng import `app.models.material` (bảng đã gỡ ở mg 0171) nên gọi ra 500. Lô nay trỏ mặt hàng bằng cặp
(hang_loai, hang_id); tiền chỉ ra khi người xuất có ô Xem giá thành của kho đó.
"""
from __future__ import annotations

from datetime import date
from io import BytesIO

from openpyxl import load_workbook

from app.db import SessionLocal
from app.models.role import SCOPE_ALL
from app.models.khuon_be import KhuonBe
from app.models.stock_lot import StockLot
from tests.test_kho_de_nghi import _login, _mk_user, _setup

URL = "/api/kho/phieu/lo/export.xlsx"


def _lo_co_gia(kho_id: int, ma: str = "KB-XL01", gia: float = 1_500_000) -> None:
    with SessionLocal() as db:
        k = KhuonBe(ma=ma, ten=f"Khuôn {ma}", loai="khuon_be")
        db.add(k)
        db.commit()
        db.add(StockLot(ma_lo=f"LOT-{ma}", hang_loai="khuon", hang_id=k.id, kho_id=kho_id, vi_tri="Kệ A2",
                        ngay_nhap=date(2026, 12, 1), don_gia_nhap=gia, sl_ban_dau=1.0, sl_con_lai=1.0))
        db.commit()


def _dong(content: bytes) -> list[tuple]:
    ws = load_workbook(BytesIO(content)).active
    return [r for r in ws.iter_rows(min_row=2, values_only=True)]


def test_xuat_excel_ton_tra_200_va_file_mo_duoc(client):
    kho, _ = _setup(client)
    _lo_co_gia(kho)
    _mk_user("t_xuat_co_gia", "Kho xuất thử 3", {
        "can_read": True, "scope": SCOPE_ALL, "can_export": True, "can_view_stock": True, "can_view_cost": True})
    r = client.get(URL, headers=_login(client, "t_xuat_co_gia"))
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    dong = [d for d in _dong(r.content) if d[2] == "KB-XL01"]
    assert len(dong) == 1
    d = dong[0]
    assert d[3] == "Khuôn KB-XL01" and d[4] == "Khuôn" and d[6] == "LOT-KB-XL01" and d[9] == "Kệ A2"
    assert d[13] == 1_500_000 and d[14] == 1_500_000


def test_xuat_excel_khong_co_o_xem_gia_thi_de_trong_tien(client):
    kho, _ = _setup(client)
    _lo_co_gia(kho, "KB-XL02")
    _mk_user("t_xuat_khong_gia", "Kho xuất thử", {
        "can_read": True, "scope": SCOPE_ALL, "can_export": True, "can_view_stock": True, "can_view_cost": False})
    r = client.get(URL, headers=_login(client, "t_xuat_khong_gia"))
    assert r.status_code == 200, r.text
    d = [x for x in _dong(r.content) if x[2] == "KB-XL02"][0]
    assert d[13] is None and d[14] is None
    assert d[12] == 1


def test_xuat_excel_khong_xem_ton_thi_403(client):
    _setup(client)
    _mk_user("t_xuat_khong_ton", "Kho xuất thử 2", {"can_read": True, "scope": SCOPE_ALL, "can_export": True})
    r = client.get(URL, headers=_login(client, "t_xuat_khong_ton"))
    assert r.status_code == 403
