"""Mã nội bộ của chứng từ bán (`HDB00001`) và hóa đơn mua (`HDM00001`), cột `ma` — 10/12/2026.

Luật: máy chủ cấp lúc ghi, đánh liên tục, mọi chứng từ đều có (có số hay không, gốc, thay thế,
điều chỉnh); sửa hay huỷ không đổi mã; tìm được theo mã; dòng cũ được đánh bù bằng mg 0510.
"""
from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (nạp mọi model vào metadata)
from app.db import Base
from app.db_migrations import _migrate_ma_hoa_don
from tests.giao_hang_fixtures import giao_het
from tests.helpers_hoa_don_ban import ghi_chung_tu
from tests.test_hoa_don_ban_api import _admin, _don, _khach
from tests.test_hoa_don_ban_thay_the_dieu_chinh import _thay_the
from tests.test_hoa_don_mua_api import URL, _dot_1000, _hang, _headers, _tao


def test_ma_hoa_don_ban_cap_lan_luot_thay_the_co_ma_rieng_huy_giu_ma(client):
    h = _admin(client)
    kh = _khach("MA")
    a, (la,) = _don(kh, "MAA", [(10, 1000, 10)])
    b, (lb,) = _don(kh, "MAB", [(4, 2000, 8)])
    ta, tb = giao_het(a), giao_het(b)

    co_so = ghi_chung_tu(client, h, kh, [(a, la, ta, None)], so="0000901").json()
    khong_so = ghi_chung_tu(client, h, kh, [(b, lb, tb, None)]).json()
    assert [co_so["ma"], khong_so["ma"]] == ["HDB00001", "HDB00002"]

    # Điền số sau không đổi mã.
    sua = client.patch(f"/api/hoa-don-ban/{khong_so['id']}", headers=h,
                       json={"invoice_symbol": "1C26TSV", "invoice_number": "0000902"})
    assert sua.status_code == 200, sua.text
    assert sua.json()["ma"] == "HDB00002"

    # Thay thế: chứng từ mới có mã riêng, gốc giữ mã; ngăn chi tiết trỏ nhau bằng mã.
    moi = _thay_the(client, h, [co_so["id"]], [(a, la, ta, 10)])
    assert moi.status_code == 201, moi.text
    moi = moi.json()
    assert moi["ma"] == "HDB00003"
    assert [x["ma"] for x in moi["thay_cho"]] == ["HDB00001"]
    goc = client.get(f"/api/hoa-don-ban/{co_so['id']}", headers=h).json()
    assert goc["ma"] == "HDB00001" and goc["thay_boi"]["ma"] == "HDB00003"

    huy = client.post(f"/api/hoa-don-ban/{khong_so['id']}/huy", headers=h, json={"reason": "Nhầm"})
    assert huy.status_code == 200, huy.text
    assert huy.json()["ma"] == "HDB00002"
    assert "HDB00002" in huy.json()["lich_su"][0]["detail"] + huy.json()["lich_su"][-1]["detail"]

    # Tìm theo mã, không phân biệt hoa thường.
    ds = client.get("/api/hoa-don-ban/", params={"q": "hdb00003"}, headers=h).json()
    assert [x["ma"] for x in ds["items"]] == ["HDB00003"]
    # Công nợ phải thu và hàng chờ thu mang mã theo.
    cho = client.get("/api/accounting/don-hang-cho-thu", headers=h)
    assert cho.status_code == 200, cho.text
    assert "HDB00003" in [x["hoa_don_ma"] for x in cho.json()["hoa_don"]]


def test_ma_hoa_don_mua_cap_lan_luot_huy_giu_ma_tim_duoc(client):
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC Ma HD")
    mot = _tao(client, headers, ncc["id"], [_hang(dl, 400)], so="MA-1")
    hai = _tao(client, headers, ncc["id"], [_hang(dl, 600)], so="MA-2")
    assert [mot["ma"], hai["ma"]] == ["HDM00001", "HDM00002"]

    huy = client.post(f"{URL}/{mot['id']}/huy", json={"reason": "Nhầm"}, headers=headers)
    assert huy.status_code == 200, huy.text
    assert huy.json()["ma"] == "HDM00001"
    # Số đã cấp không dùng lại.
    ba = _tao(client, headers, ncc["id"], [_hang(dl, 400)], so="MA-1")
    assert ba["ma"] == "HDM00003"

    ds = client.get(URL, params={"q": "hdm00002"}, headers=headers).json()
    assert [x["ma"] for x in ds["items"]] == ["HDM00002"]


def test_migration_0510_danh_ma_dong_cu_va_noi_tiep():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with engine.begin() as cn:
        # Dựng lại đúng dạng DB cũ: hai bảng chưa có cột `ma`.
        for bang in ("sales_invoices", "purchase_invoices"):
            cn.execute(text(f"DROP INDEX IF EXISTS ix_{bang}_ma"))
            cn.execute(text(f"DROP TABLE {bang}"))
            cn.execute(text(f"CREATE TABLE {bang} (id INTEGER PRIMARY KEY, invoice_number VARCHAR(64))"))
        for i in (3, 7, 9):
            cn.execute(text("INSERT INTO sales_invoices (id) VALUES (:i)"), {"i": i})
        cn.execute(text("INSERT INTO purchase_invoices (id, invoice_number) VALUES (5, 'X')"))

    with Session(engine) as db:
        _migrate_ma_hoa_don(db)
        _migrate_ma_hoa_don(db)  # chạy lại không đổi gì

        assert db.execute(text("SELECT id, ma FROM sales_invoices ORDER BY id")).all() == [
            (3, "HDB00001"), (7, "HDB00002"), (9, "HDB00003")]
        assert db.execute(text("SELECT ma FROM purchase_invoices")).scalars().all() == ["HDM00001"]

        from app.repositories.document_sequence_repo import DocumentSequenceRepository
        from app.services.sequence_service import SequenceService

        seq = SequenceService(DocumentSequenceRepository(db))
        assert seq.generate_flat_code("sales_invoice") == "HDB00004"
        assert seq.generate_flat_code("purchase_invoice") == "HDM00002"
