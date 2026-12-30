"""Cắt kỳ theo GIỜ VN, không theo 00:00 UTC.

Vỡ thật 30/11/2026 20:34 UTC (03:34 sáng 01/12 giờ VN): chuyến về kho, lịch sử đổi ca ghi lúc đó bị
xếp sang tháng 11, tiền khoán km tháng 12 ra 0. Bộ test cũ chỉ đỏ khi chạy đúng 0h–7h sáng giờ VN
ngày đầu tháng, nên ở đây khoá thẳng mốc cắt kỳ, chạy giờ nào cũng bắt được.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from app.db import SessionLocal
from app.models.accounting import PaymentReceipt, PaymentVoucher
from app.models.user import User
from app.repositories.employee_repo import EmployeeRepository
from app.repositories.loc_danh_sach import ngay_vn
from app.services.khoan_km_service import _bien_ky
from tests.test_payables_api import _don, _headers, _phieu_chi, _supplier


def test_ky_luong_khoan_km_bat_dau_luc_0h_gio_vn():
    tu, den = _bien_ky(2026, 12)
    assert tu == datetime(2026, 11, 30, 17, 0, tzinfo=timezone.utc)
    assert den == datetime(2026, 12, 31, 17, 0, tzinfo=timezone.utc)


def test_loc_thang_lich_su_doi_ca_bat_dau_luc_0h_gio_vn():
    assert EmployeeRepository._day_start(date(2026, 12, 1)) == datetime(
        2026, 11, 30, 17, 0, tzinfo=timezone.utc)


def test_moc_utc_luc_3h_sang_vn_la_ngay_moi():
    # SQLite trả mốc không múi giờ (coi là UTC), Postgres trả mốc có múi giờ: cả hai cùng một ngày VN.
    assert ngay_vn(datetime(2026, 11, 30, 20, 34)) == date(2026, 12, 1)
    assert ngay_vn(datetime(2026, 11, 30, 20, 34, tzinfo=timezone.utc)) == date(2026, 12, 1)
    assert ngay_vn(datetime(2026, 11, 30, 16, 59, tzinfo=timezone.utc)) == date(2026, 11, 30)


def test_loc_ngay_tao_phieu_chi_va_phieu_thu_theo_gio_vn(client):
    """Phiếu lập 01:36 ngày 26/12 giờ VN (18:36 ngày 25 UTC) thuộc ngày 26, ở cả hai bảng."""
    h = _headers(client)
    pmh = _don(client, h, _supplier(client, h)["id"], coc=500_000)
    chi_id = _phieu_chi(client, h, pmh["id"], 500_000)["id"]
    luc = datetime(2026, 12, 25, 18, 36, tzinfo=timezone.utc)
    with SessionLocal() as db:
        admin = db.query(User).filter(User.username == "admin").one()
        db.get(PaymentVoucher, chi_id).created_at = luc
        thu = PaymentReceipt(
            code="PT-KY-1", payer_name="Khách", receipt_method="cash", receipt_date=date(2026, 12, 26),
            amount=1000, amount_vnd=1000, currency="VND", exchange_rate=1, content="Thu lẻ",
            created_by_user_id=admin.id, received_by_user_id=admin.id, created_at=luc,
        )
        db.add(thu)
        db.commit()
        thu_id = thu.id

    for duong, ma in (("payment-vouchers", chi_id), ("payment-receipts", thu_id)):
        for ngay, co in (("2026-12-26", True), ("2026-12-25", False)):
            r = client.get(f"/api/accounting/{duong}?moc=tao&tu_ngay={ngay}&den_ngay={ngay}", headers=h)
            assert r.status_code == 200, r.text
            assert (ma in [x["id"] for x in r.json()["items"]]) is co, (duong, ngay)
