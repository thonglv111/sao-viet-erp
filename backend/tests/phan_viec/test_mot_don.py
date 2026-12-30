"""Làm việc "Lập đơn hàng bán": một báo giá chỉ ra một đơn, kể cả khi hai người bấm cùng lúc hay việc đã đổi
người. Trả lại việc thì đơn nháp còn nguyên, người được chia sau làm tiếp đúng đơn đó (như qt-mold)."""
from __future__ import annotations

from sqlalchemy.dialects import postgresql

from app.db import SessionLocal
from app.models.customer import Customer
from app.models.order import Order
from app.models.user import User
from app.repositories.order_repo import OrderRepository
from app.repositories.rbac_repo import RoleRepository
from app.services.phan_viec import may, xem
from app.services.rbac_service import AuthorizationService
from tests.phan_viec.test_may_viec import _lam, _mot, _nguoi, _nhan
from tests.phan_viec.test_quyen_lap import _cap
from tests.phan_viec.test_tu_lam_giu_viec import _truong_phong
from tests.test_accounting_api import _headers as _dang_nhap
from tests.test_orders_api import _accepted_quote


def _bao_gia_that(ma_khach: str) -> int:
    with SessionLocal() as db:
        khach = Customer(code=ma_khach, name=ma_khach)
        db.add(khach)
        db.commit()
        return _accepted_quote(db, khach).id


def test_tao_don_khoa_dong_bao_gia_truoc_khi_kiem(client, monkeypatch):
    """Postgres: người thứ hai phải đợi người thứ nhất ghi xong đơn rồi mới được kiểm "đã có đơn chưa"."""
    thu_tu: list[str] = []
    khoa, kiem = OrderRepository.khoa_bao_gia, OrderRepository.active_order_for_quotation
    monkeypatch.setattr(OrderRepository, "khoa_bao_gia", lambda self, i: (thu_tu.append("khoa"), khoa(self, i))[1])
    monkeypatch.setattr(OrderRepository, "active_order_for_quotation",
                        lambda self, i: (thu_tu.append("kiem"), kiem(self, i))[1])
    bao_gia = _bao_gia_that("KH-MD-1")
    h = _dang_nhap(client)

    assert client.post("/api/orders", json={"quotation_id": bao_gia}, headers=h).status_code == 201
    assert thu_tu[:2] == ["khoa", "kiem"]
    assert client.post("/api/orders", json={"quotation_id": bao_gia}, headers=h).status_code == 409
    with SessionLocal() as db:
        assert db.query(Order).filter(Order.quotation_id == bao_gia).count() == 1


def test_cau_khoa_la_for_update():
    cau = str(OrderRepository.cau_khoa_bao_gia(1).compile(dialect=postgresql.dialect()))
    assert cau.rstrip().endswith("FOR UPDATE")


def test_tra_lai_thi_nguoi_sau_lam_tiep_dung_don_nhap(client):
    a, vai = _nguoi("a")
    b, _ = _nguoi("b")
    truong, _ = _nguoi("truong", vai_ten="Trưởng")
    _truong_phong("Phòng nhận việc", truong)
    _nhan("don_hang_ban", vai)
    _cap(vai, "don_hang_ban", can_read=True, can_create=True)
    bao_gia = _bao_gia_that("KH-MD-2")
    viec = _mot("lap_don_ban", bao_gia).id
    _lam(may.chia, viec, truong, a)
    don = client.post("/api/orders", json={"quotation_id": bao_gia}, headers=_dang_nhap(client)).json()["id"]

    _lam(may.tra_lai, viec, a, "bận việc khác")
    _lam(may.chia, viec, truong, b)

    with SessionLocal() as db:
        the = xem.mot_viec(db, db.get(User, b), AuthorizationService(RoleRepository(db)), viec)
    assert [d["id"] for d in the["item"]["summary"]["drafts"]] == [don]
