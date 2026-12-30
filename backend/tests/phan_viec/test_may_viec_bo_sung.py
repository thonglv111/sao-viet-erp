"""Bổ sung máy sinh việc: phép đo hỏng không làm hỏng lần lưu chứng từ, lịch sử của việc, và các câu
UPDATE/DELETE hàng loạt mà mã sản phẩm đang có."""
from __future__ import annotations

import dataclasses
import logging
from datetime import date, datetime, timezone

from sqlalchemy import delete, select, text, update

from app.db import SessionLocal
from app.models.accounting import PaymentReceipt, PaymentReceiptLine, PaymentVoucher
from app.models.audit import AuditLog
from app.models.order import STATUS_DRAFT, Order
from app.models.phan_viec import CACH_AI_RANH, VIEC_CHO, VIEC_HUY, VIEC_XONG, PhanViecDoLai
from app.models.quotation import Quote
from app.models.stock_request import REQ_APPROVED, REQ_CANCELLED, StockRequest, StockRequestLine
from app.models.stock_voucher import StockVoucher, StockVoucherLine
from app.repositories.audit_repo import AuditLogRepository
from app.services.phan_viec import may, nghe
from tests.phan_viec.test_may_viec import _bao_gia, _co_hang, _lam, _mot, _nguoi, _nhan, _sua, _viec
from tests.test_payables_api import _don, _headers, _phieu_chi, _supplier
from tests.test_sales_invoices_api import _sales_order


def _sql(cau: str, **thamso) -> None:
    """Sửa lén bằng SQL viết tay: chỗ nghe KHÔNG thấy. Câu hàng loạt chạy sau đó mà việc đổi theo thì
    đúng là chỗ nghe đã bắt được câu ấy."""
    with SessionLocal() as db:
        db.execute(text(cau), thamso)
        db.commit()


def _chay(cau) -> None:
    with SessionLocal() as db:
        db.execute(cau)
        db.commit()


# --- phép đo hỏng ------------------------------------------------------------------------------


def _khau_hong(monkeypatch) -> None:
    that = may.khau_dang_dung

    def hong(db, ids):
        db.execute(text("SELECT khong_co_cot FROM quotes"))  # lỗi từ cơ sở dữ liệu, không chỉ lỗi Python

    monkeypatch.setattr(may, "khau_dang_dung", lambda: [
        dataclasses.replace(k, do_con_lai=hong) if k.khoa == "lap_don_ban" else k for k in that()])


def test_phep_do_hong_thi_chung_tu_van_luu_va_quet_lai_sinh_viec(client, monkeypatch, caplog):
    _, vai = _nguoi("kd")
    _nhan("don_hang_ban", vai)
    with monkeypatch.context() as m:
        _khau_hong(m)
        with caplog.at_level(logging.ERROR):
            bid = _bao_gia("BG-BS-1")  # commit không ném lỗi
    with SessionLocal() as db:
        assert db.get(Quote, bid).status == "accepted"
        cho = list(db.scalars(select(PhanViecDoLai)))
    assert _viec("lap_don_ban") == []
    assert [(c.loai, c.ban_ghi_id, c.so_lan) for c in cho] == [("bao_gia", bid, 0)]
    assert "bao_gia" in caplog.text and str(bid) in caplog.text

    _lam(nghe.quet_do_lai)
    assert _mot("lap_don_ban", bid).trang_thai == VIEC_CHO
    with SessionLocal() as db:
        assert list(db.scalars(select(PhanViecDoLai))) == []


def test_quet_lai_van_hong_thi_giu_lai_va_dem_lan(client, monkeypatch):
    _, vai = _nguoi("kd")
    _nhan("don_hang_ban", vai)
    _khau_hong(monkeypatch)
    bid = _bao_gia("BG-BS-2")
    _sua(Quote, bid, decision_seen_at=datetime.now(timezone.utc))  # hỏng lần nữa cùng nguồn: vẫn một dòng chờ
    _lam(nghe.quet_do_lai)
    with SessionLocal() as db:
        assert [(c.ban_ghi_id, c.so_lan) for c in db.scalars(select(PhanViecDoLai))] == [(bid, 1)]


# --- lịch sử -----------------------------------------------------------------------------------


def _lich_su(viec_id: int) -> list[tuple[str, int | None, str]]:
    with SessionLocal() as db:
        ds = AuditLogRepository(db).list_by_target(f"phan_viec:{viec_id}")
        return [(x.action, x.actor_user_id, x.detail) for x in reversed(ds)]


def test_lich_su_du_moi_thao_tac_ai_lam(client):
    from app.repositories.rbac_repo import DepartmentRepository

    truong, _ = _nguoi("truong", vai_ten="Trưởng")
    a, vai = _nguoi("a")
    with SessionLocal() as db:
        DepartmentRepository(db).get_by_name("Phòng nhận việc").head_user_id = truong
        db.commit()
    _nhan("don_hang_ban", vai)
    bid = _bao_gia("BG-BS-3")
    v = _mot("lap_don_ban", bid)
    _lam(may.chia, v.id, truong, a)
    _lam(may.tra_lai, v.id, a, "đang bận")
    _lam(may.tu_lam, v.id, truong)
    _lam(may.chia, v.id, truong, a)
    _lam(may.thu_lai, v.id, truong)
    _sua(Quote, bid, status="converted_to_order")
    _sua(Quote, bid, status="accepted")
    _sua(Quote, bid, status="cancelled")
    ds = _lich_su(v.id)
    assert [(x[0], x[1]) for x in ds] == [
        ("phan_viec_sinh", None), ("phan_viec_giao", truong), ("phan_viec_tra_lai", a),
        ("phan_viec_tu_lam", truong), ("phan_viec_chia_lai", truong), ("phan_viec_thu_lai", truong),
        ("phan_viec_xong", None), ("phan_viec_mo_lai", None), ("phan_viec_huy", None)]
    assert "BG-BS-3" in ds[0][2]
    assert ds[1][2] == "Giao cho A"
    assert ds[2][2] == "Lý do: đang bận"


def test_lich_su_nhan_tach_mon_va_ve_hang(client):
    from app.models.user import User

    a, vai = _nguoi("a")
    _nguoi("b")  # còn người giữ vai thì trưởng phòng của họ mới là người chia
    truong, _ = _nguoi("truong", vai_ten="Trưởng")
    from app.repositories.rbac_repo import DepartmentRepository

    with SessionLocal() as db:
        DepartmentRepository(db).get_by_name("Phòng nhận việc").head_user_id = truong
        db.commit()
    _nhan("don_hang_ban", vai, CACH_AI_RANH)
    v = _mot("lap_don_ban", _bao_gia("BG-BS-4"))
    _lam(may.nhan, v.id, a)
    _sua(User, a, is_active=False)
    assert [(x[0], x[1]) for x in _lich_su(v.id)] == [
        ("phan_viec_sinh", None), ("phan_viec_nhan", a), ("phan_viec_ve_hang", None)]

    _nhan("phieu_giao_hang", vai)
    don, _ = _sales_order(suffix="BS-TM")
    with SessionLocal() as db:
        from app.models.order import OrderLine

        mau = db.get(Order, don).lines[0]
        db.add(OrderLine(**{c.name: getattr(mau, c.name) for c in OrderLine.__table__.columns if c.name != "id"}))
        db.commit()
        d2 = db.get(Order, don).lines[-1].id
    _co_hang(don)
    w = _mot("lap_phieu_giao", don)
    moi = _lam(may.chia_theo_mon, w.id, truong, [d2])
    assert _lich_su(w.id)[-1][:2] == ("phan_viec_tach", truong)
    assert _lich_su(moi)[-1][:2] == ("phan_viec_tach", truong)


def test_viec_tu_dong_ghi_nguoi_vua_luu_chung_tu(client):
    h = _headers(client)
    _, vai = _nguoi("tm")
    _nhan("dot_nhan_hang", vai)
    ncc = _supplier(client, h, name="NCC Bo Sung")
    don = _don(client, h, ncc["id"])  # duyệt đơn mua qua API: người làm là tài khoản đang đăng nhập
    v = _mot("nhan_hang", don["id"])
    with SessionLocal() as db:
        dong = db.scalar(select(AuditLog).where(AuditLog.target == f"phan_viec:{v.id}"))
        assert dong.action == "phan_viec_sinh" and dong.actor_user_id is not None and dong.actor_name_luc_do


# --- câu hàng loạt mã sản phẩm đang có ----------------------------------------------------------


def test_update_hang_loat_bao_gia_va_don_qua_query(client):
    _, vai = _nguoi("kd")
    _nhan("don_hang_ban", vai)
    _nhan("phieu_thu", vai)
    bid = _bao_gia("BG-BS-5")
    _sql("UPDATE quotes SET status='converted_to_order' WHERE id=:i", i=bid)
    _chay(update(Quote).where(Quote.id == bid).values(decision_seen_at=datetime.now(timezone.utc)))
    assert _mot("lap_don_ban", bid).trang_thai == VIEC_XONG

    don, _ = _sales_order(total=1_000_000, suffix="BS-Q")
    _sua(Order, don, deposit_pct=30)
    assert _mot("lap_phieu_thu", don).trang_thai == VIEC_CHO
    with SessionLocal() as db:  # chốt đơn ở `order_service` dùng đúng dạng này
        db.query(Order).filter(Order.id == don).update({"status": STATUS_DRAFT}, synchronize_session=False)
        db.commit()
    assert _mot("lap_phieu_thu", don).trang_thai == VIEC_HUY


def _yeu_cau_kho(ma: str) -> tuple[int, int]:
    with SessionLocal() as db:
        yc = StockRequest(ma=ma, loai="XUAT", trang_thai=REQ_APPROVED, nguoi_tao_id=1)
        yc.lines.append(StockRequestLine(hang_loai="vat_tu", hang_id=1, dvt="kg", sl_de_nghi=10, sl_duyet=8))
        db.add(yc)
        db.commit()
        return yc.id, yc.lines[0].id


def test_update_hang_loat_yeu_cau_kho_va_delete_dong_phieu_kho(client):
    _, vai = _nguoi("kho")
    _nhan("phieu_kho", vai)
    a, _ = _yeu_cau_kho("YC-BS-1")
    _chay(update(StockRequest).where(StockRequest.id == a).values(trang_thai=REQ_CANCELLED))
    assert _mot("lap_phieu_kho", a).trang_thai == VIEC_HUY

    b, dong = _yeu_cau_kho("YC-BS-2")
    with SessionLocal() as db:
        phieu = StockVoucher(ma="PXK-BS-1", loai="XUAT", request_id=b, kho_id=1, ngay=date.today(), nguoi_lap_id=1)
        db.add(phieu)
        db.flush()
        line = StockVoucherLine(voucher_id=phieu.id, request_line_id=dong, hang_loai="vat_tu", hang_id=1,
                                so_luong=8, sl_goc=8)
        db.add(line)
        db.commit()
        lid = line.id
    _sql("UPDATE stock_request_lines SET sl_da_ung=8 WHERE id=:i", i=dong)
    assert _mot("lap_phieu_kho", b).trang_thai == VIEC_CHO
    _chay(delete(StockVoucherLine).where(StockVoucherLine.id == lid))
    assert _mot("lap_phieu_kho", b).trang_thai == VIEC_XONG


def test_update_hang_loat_phieu_chi(client):
    h = _headers(client)
    _, vai = _nguoi("chi")
    _nhan("phieu_chi", vai)
    ncc = _supplier(client, h, name="NCC Bo Sung Chi")
    don = _don(client, h, ncc["id"], coc=1_000_000)
    phieu = _phieu_chi(client, h, don["id"], 1_000_000)
    assert _mot("lap_phieu_chi", don["id"]).trang_thai == VIEC_XONG
    _sql("UPDATE payment_vouchers SET status='cancelled' WHERE id=:i", i=phieu["id"])
    _chay(update(PaymentVoucher).where(PaymentVoucher.id.in_([phieu["id"]])).values(muc_thu_chi_id=None))
    assert _mot("lap_phieu_chi", don["id"]).trang_thai == VIEC_CHO


def test_update_hang_loat_phieu_thu(client):
    _, vai = _nguoi("thu")
    _nhan("phieu_thu", vai)
    don, _ = _sales_order(total=1_000_000, suffix="BS-PT")
    _sua(Order, don, deposit_pct=30)
    with SessionLocal() as db:
        pt = PaymentReceipt(code="PT-BS-1", payer_name="Khách", receipt_method="cash", receipt_date=date.today(),
                            amount=1_000_000, amount_vnd=1_000_000, content="cọc", order_id=don, status="draft")
        pt.lines.append(PaymentReceiptLine(order_id=don, amount_vnd=1_000_000))
        db.add(pt)
        db.commit()
        pid = pt.id
    assert _mot("lap_phieu_thu", don).trang_thai == VIEC_CHO  # phiếu nháp chưa tính là đã thu
    _sql("UPDATE payment_receipts SET status='received' WHERE id=:i", i=pid)
    _chay(update(PaymentReceipt).where(PaymentReceipt.id.in_([pid])).values(muc_thu_chi_id=None))
    assert _mot("lap_phieu_thu", don).trang_thai == VIEC_XONG
