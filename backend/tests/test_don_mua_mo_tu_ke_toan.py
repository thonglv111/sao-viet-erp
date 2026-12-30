"""Màn "Đơn mua hàng" của Kế toán đã gỡ (25/12/2026): đơn nay mở CHỈ XEM từ Phiếu chi và Công nợ."""
from __future__ import annotations

import pytest

from app.config import settings
from app.db import SessionLocal
from app.routers.files import _khoa_quyen
from app.services.thong_bao_man import bao
from tests.che_do_cu import dung_lai_luong
from tests.test_purchases_api import _create_purchase_request, _supplier
from tests.thong_bao_helpers import admin as _admin, dang_nhap, tao_nguoi


@pytest.fixture
def admin(client):
    return _admin(client)


def _don(client, h) -> dict:
    return _create_purchase_request(client, h, _supplier(client, h)["id"])


def _gui(client, h, d) -> None:
    r = client.post(f"/api/purchase-requests/{d['id']}/submit", headers=h)
    assert r.status_code == 200, r.text


def _nguoi(client, ten: str, *o: str):
    # Ô `ke_toan` luôn phạm vi toàn công ty (ma trận khoá); hai ô kia đọc đơn bất kể phạm vi.
    tao_nguoi(ten, {k: dict(can_read=True, scope="all" if k == "ke_toan" else "own") for k in o})
    return dang_nhap(client, ten)


def test_api_hop_don_mua_cua_ke_toan_da_go(client, admin):
    for duong in ("", "/loc-ncc", "/loc-nguoi?vai=mua"):
        assert client.get(f"/api/accounting/inbox{duong}", headers=admin).status_code == 404


@pytest.mark.parametrize("o", ["phieu_chi", "cong_no_phai_tra"])
def test_co_o_ke_toan_thi_mo_xem_duoc_don_va_khong_sua_duoc(client, admin, o):
    d = _don(client, admin)
    _gui(client, admin, d)
    h = _nguoi(client, f"kt_{o}", o)
    for duong in (f"{d['id']}", f"theo-ma/{d['code']}"):
        r = client.get(f"/api/purchase-requests/{duong}", headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["code"] == d["code"]
    assert client.get(f"/api/purchase-requests/{d['id']}/supplier-credit", headers=h).status_code in (200, 403)
    for viec, than in (("submit", None), ("approve", None), ("reject", {"reason": "x"}), ("cancel", {"reason": "x"})):
        r = client.post(f"/api/purchase-requests/{d['id']}/{viec}", json=than, headers=h)
        # Duyệt, trả lại chỉ hỏi người đang giữ việc: người khác nhận 404.
        assert r.status_code == (404 if viec in ("approve", "reject") else 403), (viec, r.status_code, r.text)


@pytest.mark.parametrize("o", ["phieu_chi", "cong_no_phai_tra"])
def test_don_nhap_khong_mo_duoc_tu_phieu_chi_va_cong_no(client, admin, o):
    d = _don(client, admin)
    h = _nguoi(client, f"nhap_{o}", o)
    assert client.get(f"/api/purchase-requests/{d['id']}", headers=h).status_code == 404
    assert client.get(f"/api/purchase-requests/theo-ma/{d['code']}", headers=h).status_code == 404


def test_khong_co_o_nao_thi_403(client, admin):
    d = _don(client, admin)
    _gui(client, admin, d)
    h = _nguoi(client, "ngoai_cuoc")
    for duong in (f"{d['id']}", f"theo-ma/{d['code']}", f"{d['id']}/supplier-credit"):
        assert client.get(f"/api/purchase-requests/{duong}", headers=h).status_code == 403


def test_ma_don_khong_co_thi_404(client, admin):
    assert client.get("/api/purchase-requests/theo-ma/DMH-KHONG-CO", headers=admin).status_code == 404


def test_ban_cai_khong_duyet_don_mua_phieu_chi_van_mo_duoc_don(client, admin, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "duyet_don_mua")
    dung_lai_luong()
    d = _don(client, admin)
    _gui(client, admin, d)
    h = _nguoi(client, "hp_chi", "phieu_chi")
    r = client.get(f"/api/purchase-requests/theo-ma/{d['code']}", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved"


@pytest.mark.parametrize("o", ["phieu_chi", "cong_no_phai_tra"])
def test_tep_dinh_kem_don_mua_mo_duoc_bang_o_ke_toan(client, o):
    with SessionLocal() as db:
        assert o in _khoa_quyen(db, ["mua-hang", "1", "hop-dong.pdf"])


def test_o_don_mua_hang_cu_cua_ke_toan_thoi_tac_dung(client, admin):
    """Dòng quyền "Đơn mua hàng" đã gỡ: chỉ còn ô đó thì không mở được đơn."""
    d = _don(client, admin)
    _gui(client, admin, d)
    h = _nguoi(client, "kt_o_cu", "ke_toan")
    for duong in (f"{d['id']}", f"theo-ma/{d['code']}"):
        assert client.get(f"/api/purchase-requests/{duong}", headers=h).status_code == 403


def test_tin_cu_kenh_ke_toan_van_mo_dung_don_va_doc_duoc(client, admin):
    """Tin ghi vào kênh `ke_toan` trước khi gỡ màn: còn đếm thì phải bấm tới đúng đơn và tắt được."""
    d = _don(client, admin)
    h = _nguoi(client, "kt_tin_cu", "ke_toan", "phieu_chi")  # vai cũ còn dòng ke_toan trong DB
    with SessionLocal() as db:
        bao(db, kenh="ke_toan", loai="purchase_delivery_created", actor_id=None, ma=d["code"])

    dong = [x for x in client.get("/api/module-notifications/chuong", headers=h).json()["dong"]
            if x["dich"]["kenh"] == "ke_toan"]
    assert [x["dich"]["params"]["focusRequestCode"] for x in dong] == [d["code"]]
    assert dong[0]["chua_xem"]
    assert client.get(f"/api/purchase-requests/theo-ma/{d['code']}", headers=h).status_code == 200

    assert client.post("/api/module-notifications/ke_toan/mark-read", headers=h).status_code == 204
    assert "ke_toan" not in client.get("/api/module-notifications/summary", headers=h).text
    sau = client.get("/api/module-notifications/chuong", headers=h).json()["dong"]
    assert not any(x["chua_xem"] for x in sau if x["dich"]["kenh"] == "ke_toan")

