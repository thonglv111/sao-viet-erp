"""Lệnh tự sinh (spec 2026-12-23 ghép bài trong Lệnh sản xuất, mục 5.1): đơn xuống sản xuất thì mỗi
dòng có một lệnh Nháp, chưa giao. Sinh lệnh hỏng không được làm hỏng phiếu thu."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select

from app.db import SessionLocal
from app.models.accounting import PaymentReceipt
from app.models.customer import Customer
from app.models.lsx import TT_NHAP, Lsx
from app.models.order import SOURCE_THUONG_MAI, STATUS_ORDERED, Order, OrderLine
from app.models.quotation import QuoteItem
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.document_sequence_repo import DocumentSequenceRepository
from app.repositories.lsx_repo import LsxRepository
from app.services.lsx_service import LsxService, LsxValidationError
from app.services.sequence_service import SequenceService
from tests.test_orders_api import _accepted_quote
from tests.test_sales_invoices_api import _headers


def _svc(db) -> LsxService:
    return LsxService(db, LsxRepository(db), AuditLogRepository(db),
                      SequenceService(DocumentSequenceRepository(db)))


def _don_cho_coc(client, ha, *, po: str) -> dict:
    """Đơn từ báo giá HAI dòng, đã chốt, còn thiếu cọc 50%."""
    db = SessionLocal()
    try:
        c = Customer(code=f"KH-{po}", name=f"KH {po}")
        db.add(c)
        db.commit()
        bg = _accepted_quote(db, c)
        db.add(QuoteItem(
            quote_version_id=bg.current_version_id, line_no=2, product_type="tr", product_name="SP hai",
            quantity=500, unit="cái", selling_price=200_000, discount_amount=0, unit_price=400,
            vat_percent=8, vat_amount=16_000, final_amount=216_000, total_cost_snapshot=100_000,
            margin_percent=20,
        ))
        db.commit()
        quote_id = bg.id
    finally:
        db.close()
    r = client.post("/api/orders", json={"source_type": "bao_gia", "quotation_id": quote_id,
                                         "deposit_pct": 50}, headers=ha)
    assert r.status_code == 201, r.text
    d = r.json()
    u = client.put(f"/api/orders/{d['id']}", json={
        "customer_po_no": po, "delivery_committed_date": date.today().isoformat()}, headers=ha)
    assert u.status_code == 200, u.text
    r = client.post(f"/api/orders/{d['id']}/confirm", headers=ha)
    assert r.status_code == 200, r.text
    return r.json()


def _thu(client, ha, don: dict, tien: int):
    r = client.post(f"/api/orders/{don['id']}/deposit-receipts", headers=ha,
                    json={"receipt_method": "cash", "amount": tien, "payer_name": "Khách"})
    assert r.status_code == 200, r.text
    return r.json()


def _lenh(order_id: int) -> list[Lsx]:
    db = SessionLocal()
    try:
        return list(db.execute(select(Lsx).where(Lsx.order_id == order_id)
                               .order_by(Lsx.order_line_id)).scalars())
    finally:
        db.close()


def test_thu_du_coc_thi_moi_dong_co_mot_lenh_chua_giao(client):
    ha = _headers(client)
    don = _don_cho_coc(client, ha, po="PO-TS-1")
    assert _lenh(don["id"]) == []
    _thu(client, ha, don, int(don["deposit_required"]))
    lenh = _lenh(don["id"])
    assert len(lenh) == 2
    assert [(x.trang_thai, x.nguoi_phu_trach_id, x.giao_luc) for x in lenh] == [(TT_NHAP, None, None)] * 2
    assert all(x.created_by for x in lenh)

    db = SessionLocal()
    try:
        # Gọi lại (bấm chuyển SX lần nữa, phiếu thu thứ hai cùng lúc) không đẻ thêm.
        for _ in range(2):
            s2 = SessionLocal()
            try:
                assert _svc(s2).tu_sinh_cho_don(don["id"], actor=_admin(s2)) == {"da_tao": [], "hong": []}
            finally:
                s2.close()
    finally:
        db.close()
    assert len(_lenh(don["id"])) == 2


def _admin(db):
    from app.repositories.user_repo import UserRepository

    return UserRepository(db).get_by_username("admin")


def test_mot_dong_hong_thi_phieu_thu_van_ghi_va_dong_kia_co_lenh(client, monkeypatch):
    ha = _headers(client)
    don = _don_cho_coc(client, ha, po="PO-TS-2")
    db = SessionLocal()
    try:
        dong_hong = db.execute(select(OrderLine.id).where(OrderLine.order_id == don["id"])
                               .order_by(OrderLine.id)).scalars().first()
    finally:
        db.close()
    goc = LsxService._dung_lenh

    def _hong(self, order, line, **kw):
        if line.id == dong_hong:
            goc(self, order, line, **kw)          # đã ghi nửa chừng rồi mới gãy
            raise LsxValidationError("dữ liệu dòng hỏng")
        return goc(self, order, line, **kw)

    monkeypatch.setattr(LsxService, "_dung_lenh", _hong)
    _thu(client, ha, don, int(don["deposit_required"]))

    lenh = _lenh(don["id"])
    assert len(lenh) == 1 and lenh[0].order_line_id != dong_hong
    db = SessionLocal()
    try:
        assert db.execute(select(PaymentReceipt.id).where(PaymentReceipt.order_id == don["id"])).first()
        assert db.get(Order, don["id"]).san_xuat_released_at is not None
        # Gỡ lỗi rồi chạy lại: chỉ dòng còn thiếu được bù.
        monkeypatch.setattr(LsxService, "_dung_lenh", goc)
        kq = _svc(db).tu_sinh_cho_don(don["id"], actor=_admin(db))
        assert len(kq["da_tao"]) == 1 and kq["hong"] == []
    finally:
        db.close()


def test_don_da_giao_kieu_cu_thi_lenh_theo_nguoi_do(client):
    _headers(client)
    db = SessionLocal()
    try:
        admin = _admin(db)
        don = Order(order_no="DH-TS-CU", status=STATUS_ORDERED, nguoi_lam_lenh_id=admin.id,
                    san_xuat_released_at=datetime(2026, 12, 23, tzinfo=timezone.utc))
        don.lines.append(OrderLine(description="Hộp", qty=10))
        db.add(don)
        db.commit()
        kq = _svc(db).tu_sinh_cho_don(don.id, actor=admin)
        assert len(kq["da_tao"]) == 1
        lsx = db.execute(select(Lsx).where(Lsx.order_id == don.id)).scalar_one()
        assert lsx.nguoi_phu_trach_id == admin.id and lsx.giao_luc is not None
    finally:
        db.close()


def test_don_thuong_mai_va_don_chua_xuong_khong_co_lenh(client):
    _headers(client)
    db = SessionLocal()
    try:
        ids = []
        for so, kw in (("DH-TS-TM", {"source_type": SOURCE_THUONG_MAI,
                                     "san_xuat_released_at": datetime(2026, 12, 23, tzinfo=timezone.utc)}),
                       ("DH-TS-CHUA", {})):
            don = Order(order_no=so, status=STATUS_ORDERED, **kw)
            don.lines.append(OrderLine(description="Hộp", qty=10))
            db.add(don)
            db.commit()
            ids.append(don.id)
        for i in ids:
            assert _svc(db).tu_sinh_cho_don(i, actor=_admin(db)) == {"da_tao": [], "hong": []}
        assert db.execute(select(Lsx.id).where(Lsx.order_id.in_(ids))).first() is None
    finally:
        db.close()
