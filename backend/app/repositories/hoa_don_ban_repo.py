"""Truy vấn Hóa đơn bán (chứng từ bán) — tầng DUY NHẤT chạm DB của module hoa_don_ban.

Hai luật:
  · Chỉ dòng của chứng từ CÒN SINH NỢ (`TRANG_THAI_SINH_NO`) và loại gốc / thay thế chiếm số lượng
    của cặp (dòng đơn, lượt); chứng từ huỷ hoặc bị thay thế coi như không có.
  · Danh sách lọc, đếm, phân trang ở MÁY CHỦ; `facets` đếm với mọi bộ lọc khác trừ chính nó.
"""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..models.accounting import (
    DONG_CT_HANG,
    LOAI_CT_DIEU_CHINH,
    LOAI_CT_GOC,
    LOAI_CT_THAY_THE,
    PAYMENT_RECEIPT_CANCELLED,
    SALES_INVOICE_CANCELLED,
    SALES_INVOICE_REPLACED,
    TRANG_THAI_SINH_NO,
    PaymentReceipt,
    PaymentReceiptLine,
    SalesInvoice,
    SalesInvoiceLine,
    SalesInvoicePart,
)
from ..models.customer import Customer
from ..models.order import Order, OrderLine, STATUS_ORDERED
from ..models.user import User

MOC_CHUNG_TU = "chung_tu"   # lọc kỳ theo ngày chứng từ
MOC_HOA_DON = "hoa_don"     # lọc kỳ theo ngày hóa đơn (chứng từ không số bị loại)
MOC_GHI = "ghi"             # lọc kỳ theo ngày ghi vào phần mềm

LOAI_TINH_TRAN = (LOAI_CT_GOC, LOAI_CT_THAY_THE)


@dataclass
class BoLoc:
    tu_ngay: date | None = None
    den_ngay: date | None = None
    moc: str = MOC_CHUNG_TU
    q: str | None = None
    loai: str | None = None
    trang_thai: str | None = None
    co_so: bool | None = None
    customer_id: int | None = None
    order_id: int | None = None


@dataclass
class Trang:
    rows: list = field(default_factory=list)   # [SalesInvoice]
    total: int = 0


def _bo_qua(v) -> list[int]:
    """`bo_qua_hoa_don_id` nhận một id hoặc nhiều id (thay thế nhiều gốc cùng lúc)."""
    return [int(v)] if isinstance(v, int) else sorted({int(i) for i in v})


def _dau_ngay(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=timezone.utc)


class HoaDonBanRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # --- một chứng từ ---------------------------------------------------------------------------

    def get(self, hoa_don_id: int) -> SalesInvoice | None:
        return self.db.execute(
            select(SalesInvoice).where(SalesInvoice.id == hoa_don_id)
            .options(selectinload(SalesInvoice.lines), selectinload(SalesInvoice.parts))
        ).scalar_one_or_none()

    def get_khoa(self, hoa_don_id: int) -> SalesInvoice | None:
        """Như `get` nhưng khoá hàng (Postgres) — sửa / huỷ chạy tuần tự."""
        return self.db.execute(
            select(SalesInvoice).where(SalesInvoice.id == hoa_don_id)
            .options(selectinload(SalesInvoice.lines), selectinload(SalesInvoice.parts))
            .with_for_update()
        ).scalar_one_or_none()

    def get_khoa_nhieu(self, hoa_don_ids) -> dict[int, SalesInvoice]:
        """Nhiều chứng từ, khoá hàng theo thứ tự id (hai lệnh cùng thay thế không khoá chéo nhau)."""
        ra: dict[int, SalesInvoice] = {}
        for hid in sorted({int(i) for i in hoa_don_ids}):
            hd = self.get_khoa(hid)
            if hd is not None:
                ra[hid] = hd
        return ra

    def dong_theo_id(self, line_ids) -> dict[int, SalesInvoiceLine]:
        ids = sorted({int(i) for i in line_ids})
        if not ids:
            return {}
        return {int(l.id): l for l in self.db.execute(
            select(SalesInvoiceLine).where(SalesInvoiceLine.id.in_(ids))).scalars().all()}

    def dieu_chinh_hieu_luc_cua(self, goc_ids, *, ca_da_huy: bool = False) -> list[int]:
        """Id chứng từ ĐIỀU CHỈNH còn hiệu lực có dòng trỏ vào dòng của các chứng từ gốc `goc_ids`.
        `ca_da_huy`: lấy cả điều chỉnh đã huỷ (dòng của chúng vẫn giữ khoá ngoại tới dòng gốc)."""
        ids = sorted({int(i) for i in goc_ids})
        if not ids:
            return []
        goc = SalesInvoiceLine.__table__.alias("goc")
        cau = (
            select(SalesInvoice.id).distinct()
            .join(SalesInvoiceLine, SalesInvoiceLine.sales_invoice_id == SalesInvoice.id)
            .join(goc, goc.c.id == SalesInvoiceLine.goc_line_id)
            .where(SalesInvoice.loai == LOAI_CT_DIEU_CHINH, goc.c.sales_invoice_id.in_(ids))
        )
        if not ca_da_huy:
            cau = cau.where(SalesInvoice.status == TRANG_THAI_SINH_NO)
        return [int(i) for (i,) in self.db.execute(cau).all()]

    # --- liên kết hiển thị ở ngăn chi tiết (mỗi hàm đúng một truy vấn, không theo từng chứng từ) ---

    def dau_theo_id(self, hoa_don_id: int) -> SalesInvoice | None:
        return self.db.get(SalesInvoice, hoa_don_id)

    def thay_cho(self, hoa_don_id: int) -> list[SalesInvoice]:
        """Các chứng từ gốc đã bị chứng từ này thay (`thay_boi_id` = id)."""
        return list(self.db.execute(
            select(SalesInvoice).where(SalesInvoice.thay_boi_id == hoa_don_id)
            .order_by(SalesInvoice.ngay_chung_tu, SalesInvoice.id)
        ).scalars().all())

    def dieu_chinh_cua(self, hoa_don_id: int) -> list[SalesInvoice]:
        """Chứng từ ĐIỀU CHỈNH (mọi trạng thái) có dòng trỏ vào dòng của chứng từ này."""
        goc = SalesInvoiceLine.__table__.alias("goc")
        return list(self.db.execute(
            select(SalesInvoice).distinct()
            .join(SalesInvoiceLine, SalesInvoiceLine.sales_invoice_id == SalesInvoice.id)
            .join(goc, goc.c.id == SalesInvoiceLine.goc_line_id)
            .where(SalesInvoice.loai == LOAI_CT_DIEU_CHINH, goc.c.sales_invoice_id == hoa_don_id)
            .order_by(SalesInvoice.ngay_chung_tu, SalesInvoice.id)
        ).scalars().all())

    def goc_cua_dieu_chinh(self, hoa_don_id: int) -> list[SalesInvoice]:
        """Chứng từ gốc / thay thế mà dòng của chứng từ điều chỉnh này trỏ tới."""
        goc = SalesInvoiceLine.__table__.alias("goc")
        return list(self.db.execute(
            select(SalesInvoice).distinct()
            .join(goc, goc.c.sales_invoice_id == SalesInvoice.id)
            .join(SalesInvoiceLine, SalesInvoiceLine.goc_line_id == goc.c.id)
            .where(SalesInvoiceLine.sales_invoice_id == hoa_don_id)
            .order_by(SalesInvoice.ngay_chung_tu, SalesInvoice.id)
        ).scalars().all())

    def da_dieu_chinh_theo_dong(self, goc_line_ids, bo_dien_giai: list[str]) -> dict[int, dict[str, int]]:
        """{dòng gốc: {qty, truoc, thanh, ck, ke}} cộng các dòng điều chỉnh còn hiệu lực trỏ vào nó. Dòng
        "thu hồi CK/kê" (`bo_dien_giai`) không phải điều chỉnh hàng nên bỏ ra."""
        ids = sorted({int(i) for i in goc_line_ids})
        if not ids:
            return {}
        cau = (
            select(SalesInvoiceLine.goc_line_id, func.coalesce(func.sum(SalesInvoiceLine.qty), 0),
                   func.coalesce(func.sum(SalesInvoiceLine.tien_truoc_thue), 0),
                   func.coalesce(func.sum(SalesInvoiceLine.thanh_tien), 0),
                   func.coalesce(func.sum(SalesInvoiceLine.chiet_khau), 0),
                   func.coalesce(func.sum(SalesInvoiceLine.ke_gia), 0))
            .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.sales_invoice_id)
            .where(SalesInvoice.loai == LOAI_CT_DIEU_CHINH, SalesInvoice.status == TRANG_THAI_SINH_NO,
                   SalesInvoiceLine.goc_line_id.in_(ids))
            .group_by(SalesInvoiceLine.goc_line_id)
        )
        if bo_dien_giai:
            cau = cau.where(or_(SalesInvoiceLine.dien_giai.is_(None),
                                SalesInvoiceLine.dien_giai.not_in(bo_dien_giai)))
        return {int(g): {"qty": int(q), "truoc": int(t), "thanh": int(tt), "ck": int(c), "ke": int(k)}
                for g, q, t, tt, c, k in self.db.execute(cau).all()}

    def tim_trung(self, symbol: str, number: str, *, bo_qua_id: int | None = None) -> SalesInvoice | None:
        cau = select(SalesInvoice).where(
            SalesInvoice.invoice_symbol == symbol, SalesInvoice.invoice_number == number,
        )
        if bo_qua_id is not None:
            cau = cau.where(SalesInvoice.id != bo_qua_id)
        return self.db.execute(cau.limit(1)).scalar_one_or_none()

    def them(self, hoa_don: SalesInvoice) -> SalesInvoice:
        self.db.add(hoa_don)
        self.db.flush()
        return hoa_don

    def luu(self, hoa_don: SalesInvoice) -> SalesInvoice:
        self.db.commit()
        self.db.refresh(hoa_don)
        return hoa_don

    def rollback(self) -> None:
        self.db.rollback()

    # --- danh mục liên quan ---------------------------------------------------------------------

    def khach(self, customer_id: int) -> Customer | None:
        return self.db.get(Customer, customer_id)

    def don_theo_id(self, order_ids) -> dict[int, Order]:
        ids = sorted({int(i) for i in order_ids})
        if not ids:
            return {}
        rows = self.db.execute(
            select(Order).where(Order.id.in_(ids)).options(selectinload(Order.lines))
        ).scalars().all()
        return {o.id: o for o in rows}

    def don_chot_cua_khach(self, customer_id: int) -> list[Order]:
        return list(self.db.execute(
            select(Order).where(Order.customer_id == customer_id, Order.status == STATUS_ORDERED)
            .options(selectinload(Order.lines)).order_by(Order.id)
        ).scalars().all())

    def don_chot_co_luot(self, order_ids=None) -> list[Order]:
        """Mọi đơn đã chốt có khách (nguồn của hàng chờ theo khách); `order_ids` để chỉ lấy vài đơn."""
        q = select(Order).where(Order.status == STATUS_ORDERED, Order.customer_id.is_not(None))
        if order_ids is not None:
            q = q.where(Order.id.in_(order_ids))
        return list(self.db.execute(
            q.options(selectinload(Order.lines)).order_by(Order.customer_id, Order.id)
        ).scalars().all())

    def ten_khach(self, customer_ids) -> dict[int, str]:
        ids = {int(i) for i in customer_ids if i}
        if not ids:
            return {}
        return {int(i): n for i, n in self.db.execute(
            select(Customer.id, Customer.name).where(Customer.id.in_(ids))).all()}

    def ten_nguoi(self, user_ids) -> dict[int, str]:
        ids = {int(i) for i in user_ids if i}
        if not ids:
            return {}
        return {int(i): (n or u) for i, n, u in self.db.execute(
            select(User.id, User.name, User.username).where(User.id.in_(ids))).all()}

    def ma_don(self, order_ids) -> dict[int, str]:
        ids = {int(i) for i in order_ids}
        if not ids:
            return {}
        return {int(i): c for i, c in self.db.execute(
            select(Order.id, Order.order_no).where(Order.id.in_(ids))).all()}

    def mo_ta_dong_don(self, line_ids) -> dict[int, str]:
        ids = {int(i) for i in line_ids if i}
        if not ids:
            return {}
        return {int(i): d for i, d in self.db.execute(
            select(OrderLine.id, OrderLine.description).where(OrderLine.id.in_(ids))).all()}

    # --- số đã ghi / trần đơn ---------------------------------------------------------------------

    def _dong_dang_tinh(self):
        return (
            select(SalesInvoiceLine)
            .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.sales_invoice_id)
            .where(SalesInvoice.status == TRANG_THAI_SINH_NO)
        )

    def da_ghi_theo_cap(
        self, order_id: int, *, bo_qua_hoa_don_id: "int | Collection[int] | None" = None
    ) -> dict[tuple[int, str, int], dict[str, int]]:
        """{(dòng đơn, "trip"|"tm", lượt): {qty, truoc, thanh, ck, ke}} của dòng hàng gốc / thay thế
        còn sinh nợ."""
        cau = (
            select(SalesInvoiceLine.order_line_id, SalesInvoiceLine.delivery_trip_id,
                   SalesInvoiceLine.luot_xuat_tm_id, SalesInvoiceLine.qty,
                   SalesInvoiceLine.tien_truoc_thue, SalesInvoiceLine.thanh_tien,
                   SalesInvoiceLine.chiet_khau, SalesInvoiceLine.ke_gia)
            .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.sales_invoice_id)
            .where(SalesInvoice.status == TRANG_THAI_SINH_NO,
                   SalesInvoice.loai.in_(LOAI_TINH_TRAN),
                   SalesInvoiceLine.kind == DONG_CT_HANG, SalesInvoiceLine.order_id == order_id)
        )
        if bo_qua_hoa_don_id is not None:
            cau = cau.where(SalesInvoice.id.not_in(_bo_qua(bo_qua_hoa_don_id)))
        ra: dict[tuple[int, str, int], dict[str, int]] = {}
        for lid, trip, tm, qty, truoc, thanh, ck, ke in self.db.execute(cau).all():
            khoa = (int(lid), "trip", int(trip)) if trip else (int(lid), "tm", int(tm))
            g = ra.setdefault(khoa, {"qty": 0, "truoc": 0, "thanh": 0, "ck": 0, "ke": 0})
            g["qty"] += int(qty or 0)
            g["truoc"] += int(truoc or 0)
            g["thanh"] += int(thanh or 0)
            g["ck"] += int(ck or 0)
            g["ke"] += int(ke or 0)
        return ra

    def tong_ghi_cua_don(
        self, order_id: int, *, bo_qua_hoa_don_id: "int | Collection[int] | None" = None
    ) -> dict[str, int]:
        """{hang: Σ thành tiền dòng hàng gốc/thay thế, khac: Σ dòng khác gốc/thay thế, dieu_chinh: Σ
        mọi dòng của chứng từ điều chỉnh} — chỉ chứng từ còn sinh nợ."""
        cau = (
            select(SalesInvoice.loai, SalesInvoiceLine.kind, func.coalesce(func.sum(SalesInvoiceLine.thanh_tien), 0))
            .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.sales_invoice_id)
            .where(SalesInvoice.status == TRANG_THAI_SINH_NO, SalesInvoiceLine.order_id == order_id)
            .group_by(SalesInvoice.loai, SalesInvoiceLine.kind)
        )
        if bo_qua_hoa_don_id is not None:
            cau = cau.where(SalesInvoice.id.not_in(_bo_qua(bo_qua_hoa_don_id)))
        ra = {"hang": 0, "khac": 0, "dieu_chinh": 0}
        for loai, kind, tong in self.db.execute(cau).all():
            if loai == LOAI_CT_DIEU_CHINH:
                ra["dieu_chinh"] += int(tong)
            elif kind == DONG_CT_HANG:
                ra["hang"] += int(tong)
            else:
                ra["khac"] += int(tong)
        return ra

    def co_phieu_thu(self, hoa_don_id: int) -> bool:
        """Có phiếu thu (chưa huỷ) trỏ vào chứng từ — theo đầu phiếu hoặc dòng phân bổ."""
        dau = self.db.execute(
            select(PaymentReceipt.id).where(
                PaymentReceipt.sales_invoice_id == hoa_don_id,
                PaymentReceipt.status != PAYMENT_RECEIPT_CANCELLED).limit(1)
        ).first()
        if dau:
            return True
        dong = self.db.execute(
            select(PaymentReceiptLine.id)
            .join(PaymentReceipt, PaymentReceipt.id == PaymentReceiptLine.payment_receipt_id)
            .where(PaymentReceiptLine.sales_invoice_id == hoa_don_id,
                   PaymentReceipt.status != PAYMENT_RECEIPT_CANCELLED).limit(1)
        ).first()
        return bool(dong)

    # --- danh sách -------------------------------------------------------------------------------

    def _dieu_kien(self, loc: BoLoc, *, bo_qua: frozenset[str] = frozenset()) -> list:
        dk: list = []
        if loc.moc == MOC_GHI:
            cot_ngay = SalesInvoice.created_at
            if loc.tu_ngay:
                dk.append(cot_ngay >= _dau_ngay(loc.tu_ngay))
            if loc.den_ngay:
                from datetime import timedelta
                dk.append(cot_ngay < _dau_ngay(loc.den_ngay + timedelta(days=1)))
        else:
            cot_ngay = SalesInvoice.invoice_date if loc.moc == MOC_HOA_DON else SalesInvoice.ngay_chung_tu
            if loc.tu_ngay:
                dk.append(cot_ngay >= loc.tu_ngay)
            if loc.den_ngay:
                dk.append(cot_ngay <= loc.den_ngay)
        if loc.q and "q" not in bo_qua:
            mau = f"%{loc.q.strip().lower()}%"
            theo_don = select(SalesInvoiceLine.sales_invoice_id).join(
                Order, Order.id == SalesInvoiceLine.order_id).where(func.lower(Order.order_no).like(mau))
            dk.append(or_(
                func.lower(func.coalesce(SalesInvoice.ma, "")).like(mau),
                func.lower(func.coalesce(SalesInvoice.invoice_number, "")).like(mau),
                func.lower(func.coalesce(SalesInvoice.invoice_symbol, "")).like(mau),
                func.lower(SalesInvoice.customer_name_snapshot).like(mau),
                SalesInvoice.id.in_(theo_don),
            ))
        if loc.loai and "loai" not in bo_qua:
            dk.append(SalesInvoice.loai == loc.loai)
        if loc.trang_thai and "trang_thai" not in bo_qua:
            dk.append(SalesInvoice.status == loc.trang_thai)
        if loc.co_so is not None and "co_so" not in bo_qua:
            co = and_(SalesInvoice.invoice_number.is_not(None), SalesInvoice.invoice_number != "")
            dk.append(co if loc.co_so else ~co)
        if loc.customer_id and "khach" not in bo_qua:
            dk.append(SalesInvoice.customer_id == loc.customer_id)
        if loc.order_id and "don" not in bo_qua:
            dk.append(SalesInvoice.id.in_(
                select(SalesInvoicePart.sales_invoice_id).where(SalesInvoicePart.order_id == loc.order_id)))
        return dk

    def danh_sach(self, loc: BoLoc, *, page: int, size: int) -> Trang:
        dk = self._dieu_kien(loc)
        total = int(self.db.scalar(select(func.count()).select_from(SalesInvoice).where(*dk)) or 0)
        rows = self.db.execute(
            select(SalesInvoice).where(*dk)
            .options(selectinload(SalesInvoice.parts))
            .order_by(SalesInvoice.ngay_chung_tu.desc(), SalesInvoice.id.desc())
            .offset((page - 1) * size).limit(size)
        ).scalars().all()
        return Trang(rows=list(rows), total=total)

    def tong_tien_hieu_luc(self, loc: BoLoc) -> int:
        """Một truy vấn SUM: tổng thanh toán của MỌI chứng từ còn hiệu lực khớp bộ lọc (không theo trang).
        Bộ lọc đang chọn trạng thái khác "còn hiệu lực" thì không có dòng nào, tổng là 0."""
        return int(self.db.scalar(
            select(func.coalesce(func.sum(SalesInvoice.amount_vnd), 0))
            .where(*self._dieu_kien(loc), SalesInvoice.status == TRANG_THAI_SINH_NO)
        ) or 0)

    def facets(self, loc: BoLoc) -> dict:
        def dem(bo_qua: str, cot):
            return self.db.execute(
                select(cot, func.count()).select_from(SalesInvoice)
                .where(*self._dieu_kien(loc, bo_qua=frozenset({bo_qua}))).group_by(cot)
            ).all()

        trang_thai = {TRANG_THAI_SINH_NO: 0, SALES_INVOICE_REPLACED: 0, SALES_INVOICE_CANCELLED: 0}
        for ma, so in dem("trang_thai", SalesInvoice.status):
            trang_thai[ma] = int(so)
        loai = {LOAI_CT_GOC: 0, LOAI_CT_THAY_THE: 0, LOAI_CT_DIEU_CHINH: 0}
        for ma, so in dem("loai", SalesInvoice.loai):
            loai[ma] = int(so)
        co_so = {"co": 0, "khong": 0}
        co = and_(SalesInvoice.invoice_number.is_not(None), SalesInvoice.invoice_number != "")
        for c, so in self.db.execute(
            select(co, func.count()).select_from(SalesInvoice)
            .where(*self._dieu_kien(loc, bo_qua=frozenset({"co_so"}))).group_by(co)
        ).all():
            co_so["co" if c else "khong"] = int(so)
        khach = self.db.execute(
            select(SalesInvoice.customer_id, SalesInvoice.customer_name_snapshot, func.count())
            .where(*self._dieu_kien(loc, bo_qua=frozenset({"khach"})))
            .group_by(SalesInvoice.customer_id, SalesInvoice.customer_name_snapshot)
            .order_by(SalesInvoice.customer_name_snapshot)
        ).all()
        return {
            "trang_thai": trang_thai, "loai": loai, "co_so": co_so,
            "khach_hang": [{"id": int(i), "ten": n, "so": int(c)} for i, n, c in khach],
        }

    def don_cua_chung_tu(self, hoa_don_ids) -> dict[int, list[str]]:
        ids = [int(i) for i in hoa_don_ids]
        if not ids:
            return {}
        ra: dict[int, list[str]] = {}
        for hid, ma in self.db.execute(
            select(SalesInvoicePart.sales_invoice_id, Order.order_no)
            .join(Order, Order.id == SalesInvoicePart.order_id)
            .where(SalesInvoicePart.sales_invoice_id.in_(ids)).order_by(Order.order_no)
        ).all():
            ra.setdefault(int(hid), []).append(ma)
        return ra

    def lich_su(self, hoa_don_id: int) -> list:
        from ..models.audit import AuditLog

        return list(self.db.execute(
            select(AuditLog).where(AuditLog.target == f"sales_invoice:{hoa_don_id}")
            .order_by(AuditLog.id)
        ).scalars().all())

    def so_dong(self, hoa_don_ids) -> dict[int, int]:
        ids = [int(i) for i in hoa_don_ids]
        if not ids:
            return {}
        return {int(i): int(c) for i, c in self.db.execute(
            select(SalesInvoiceLine.sales_invoice_id, func.count())
            .where(SalesInvoiceLine.sales_invoice_id.in_(ids))
            .group_by(SalesInvoiceLine.sales_invoice_id)).all()}

