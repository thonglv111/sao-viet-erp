"""Khối Vật liệu đầu vào của bài ghép: cùng cách chấm điểm với lệnh, chọn khổ lấy kho (mg 0552)."""
from __future__ import annotations

from sqlalchemy import select

from app.db import SessionLocal
from app.models.audit import AuditLog
from tests.test_ghep_bai_bu_hao import _bai
from tests.test_ghep_bai_dong_bo import _luu
from tests.test_ghep_bai_trong_lenh import API, _ok

TO_TO, TO_IN = {"rong": 790, "dai": 1090}, {"rong": 545, "dai": 790}


def _kho(bai) -> tuple[int, int]:
    d = bai["vat_lieu"]["giay"]["dang_lay"]
    return d["rong"], d["dai"]


def test_bai_chon_kho_diem_cao_nhat_va_tinh_thu_khong_ghi(client):
    _, h, _, bai = _bai(client)
    giay = bai["vat_lieu"]["giay"]
    assert _kho(bai) == (790, 1090) and giay["tot_nhat"] and not bai["giay_kho_tay"]
    assert [(p["rong"], p["dai"]) for p in giay["ds"]][-1] == (545, 790), "tờ đúng khổ in luôn có"
    thu = _ok(client.post(f"{API}/{bai['id']}/tinh-thu", headers=h, json={"giay_kho": TO_IN}))["bai"]
    assert _kho(thu) == (545, 790) and thu["so_to"]["to_nguyen_can"] == thu["so_to"]["tong_to"]
    assert _kho(_ok(client.get(f"{API}/{bai['id']}", headers=h))) == (790, 1090)


def test_chon_tay_giu_khi_doi_so_con_va_ve_tot_nhat(client):
    _, h, (a, b), bai = _bai(client)

    bai = _luu(client, h, bai["id"], giay_kho=TO_IN)
    assert _kho(bai) == (545, 790) and bai["giay_kho_tay"] and not bai["vat_lieu"]["giay"]["tot_nhat"]

    bai = _luu(client, h, bai["id"], so_con=[{"lsx_id": a, "so_con_tren_to": 2}], bu_hao=30)
    assert _kho(bai) == (545, 790) and bai["giay_kho_tay"]

    bai = _luu(client, h, bai["id"], giay_kho=None)
    assert _kho(bai) == (790, 1090) and not bai["giay_kho_tay"]
    db = SessionLocal()
    try:
        cau = [r.detail for r in db.scalars(select(AuditLog).where(
            AuditLog.target == f"bai_ghep:{bai['id']}").order_by(AuditLog.id))]
    finally:
        db.close()
    assert any("Giấy lấy kho: Tờ 790 × 1090 → Tờ 545 × 790" in c for c in cau)


def test_kho_da_chon_khong_cat_duoc_thi_ve_tot_nhat_va_kho_la_bi_tu_choi(client):
    _, h, _, bai = _bai(client)
    la = client.put(f"{API}/{bai['id']}", headers=h, json={"giay_kho": {"rong": 600, "dai": 900}})
    assert la.status_code == 400

    _luu(client, h, bai["id"], giay_kho=TO_IN)
    bai = _luu(client, h, bai["id"], kho_in_rong=700, kho_in_dai=1000)

    assert not bai["giay_kho_tay"]
    assert _kho(bai) == (790, 1090)


def test_lenh_trong_bai_khong_con_dong_giay(client):
    _, h, (a, _), bai = _bai(client)
    vl = _ok(client.get(f"/api/lsx/{a}/vat-lieu-dau-vao", headers=h))
    assert vl["giay"] is None


def test_tep_binh_cua_bai_them_xem_xoa(client):
    _, h, _, bai = _bai(client)
    url = f"{API}/{bai['id']}/dinh-kem"

    r = client.post(url, headers=h, files={"file": ("binh.png", b"\x89PNG", "image/png")})
    assert r.status_code == 201, r.text
    tep = r.json()

    assert tep["file_url"].startswith("/api/files/san-xuat/bai-ghep/")
    assert [t["ten_tep"] for t in _ok(client.get(url, headers=h))["items"]] == ["binh.png"]
    assert client.delete(f"{url}/{tep['id']}", headers=h).status_code == 204
    assert _ok(client.get(url, headers=h))["items"] == []
