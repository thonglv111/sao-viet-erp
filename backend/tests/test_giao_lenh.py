"""Giao từng LỆNH (spec 2026-12-23 ghép bài trong Lệnh sản xuất, mục 5): người phụ trách nằm ở lệnh,
NULL = Chưa giao. Chặn ở máy chủ."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from app.db import SessionLocal
from app.models.lsx import TT_DA_PHAT_HANH, TT_NHAP, Lsx
from app.models.order import STATUS_ORDERED, Order, OrderLine
from app.models.role import SCOPE_ALL, SCOPE_OWN
from app.repositories.rbac_repo import DepartmentRepository
from tests.test_duong_nong import _login
from tests.test_giao_don_lam_lenh import SX_GIAO, SX_LAM, _nguoi


def _don(db, so: str, *, so_dong: int = 1, chu: int | None = None) -> tuple[int, list[int]]:
    don = Order(order_no=so, status=STATUS_ORDERED, sale_user_id=chu,
                san_xuat_released_at=datetime(2026, 12, 23, 3, tzinfo=timezone.utc))
    don.lines.extend(OrderLine(description=f"Hộp {i}", qty=10) for i in range(so_dong))
    db.add(don)
    db.commit()
    return don.id, sorted(ln.id for ln in don.lines)


def _lenh(db, ma: str, order_id: int, line_id: int, *, phu_trach=None, tao=None,
          trang_thai: str = TT_NHAP, ten: str | None = None) -> int:
    lsx = Lsx(ma=ma, ten=ten or f"Hộp {ma}", order_id=order_id, order_line_id=line_id,
              so_luong_dat=10, don_vi_tinh="cái", trang_thai=trang_thai,
              nguoi_phu_trach_id=phu_trach, created_by=tao)
    db.add(lsx)
    db.commit()
    return lsx.id


def _nen_quyen():
    db = SessionLocal()
    try:
        phong = DepartmentRepository(db).create(name="Phòng thử giao lệnh")
        return {
            "lam": _nguoi(db, "gl_lam", phong.id, SX_LAM),
            "giao_minh": _nguoi(db, "gl_giao_minh", phong.id, {**SX_GIAO, "scope": SCOPE_OWN}),
            "tat_ca": _nguoi(db, "gl_tat_ca", phong.id, {**SX_LAM, "scope": SCOPE_ALL}),
        }
    finally:
        db.close()


def test_lenh_chua_giao_khong_thuoc_nguoi_tao(client):
    ids = _nen_quyen()
    db = SessionLocal()
    try:
        don, (d1, d2) = _don(db, "DH-GL-1", so_dong=2, chu=ids["giao_minh"])
        khac, (d3,) = _don(db, "DH-GL-2", chu=ids["lam"])
        chua = _lenh(db, "LSX-GL-1", don, d1, tao=ids["lam"])
        da_phat = _lenh(db, "LSX-GL-2", don, d2, tao=ids["lam"], trang_thai=TT_DA_PHAT_HANH)
        ngoai = _lenh(db, "LSX-GL-3", khac, d3, tao=ids["lam"])
    finally:
        db.close()

    hl = _login(client, "gl_lam")
    assert client.get(f"/api/lsx/{chua}", headers=hl).status_code == 404
    r = client.get("/api/lsx", headers=hl)
    assert r.status_code == 200 and r.json()["total"] == 0, r.text

    # Người giao (Của tôi): mở được lệnh chưa phát hành của đơn mình làm chủ, không hơn.
    hg = _login(client, "gl_giao_minh")
    assert client.get(f"/api/lsx/{chua}", headers=hg).status_code == 200
    assert client.get(f"/api/lsx/{da_phat}", headers=hg).status_code == 404
    assert client.get(f"/api/lsx/{ngoai}", headers=hg).status_code == 404

    ht = _login(client, "gl_tat_ca")
    assert client.get(f"/api/lsx/{chua}", headers=ht).status_code == 200
    assert client.get("/api/lsx", headers=ht).json()["total"] == 3


def test_sua_lenh_khong_doi_duoc_nguoi_phu_trach(client):
    """Đổi người phụ trách chỉ có một đường là POST /api/lsx/giao (cần reassign)."""
    ids = _nen_quyen()
    db = SessionLocal()
    try:
        don, dong = _don(db, "DH-GL-PUT")
        lsx = _lenh(db, "LSX-GL-PUT", don, dong[0], phu_trach=ids["lam"])
    finally:
        db.close()
    r = client.put(f"/api/lsx/{lsx}", headers=_login(client, "gl_lam"),
                   json={"ghi_chu": "đã sửa", "nguoi_phu_trach_id": ids["tat_ca"]})
    assert r.status_code == 200, r.text
    assert r.json()["ghi_chu"] == "đã sửa"
    assert r.json()["nguoi_phu_trach_id"] == ids["lam"]
