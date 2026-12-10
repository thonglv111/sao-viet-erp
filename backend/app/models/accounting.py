"""Operational accounting models for purchase payments.

The ERP keeps the business document and payment trail; legal journals and
financial statements remain in MISA per the project's hybrid-accounting scope.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
    text,
)
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from ..db import Base


VOUCHER_CASH = "cash"
VOUCHER_BANK_TRANSFER = "bank_transfer"
PAYMENT_VOUCHER_TYPES = (VOUCHER_CASH, VOUCHER_BANK_TRANSFER)

PAYMENT_STAGE_ADVANCE = "advance"
PAYMENT_STAGE_PARTIAL = "partial"
PAYMENT_STAGE_FINAL = "final"
PAYMENT_STAGE_OTHER = "other"
PAYMENT_STAGES = (
    PAYMENT_STAGE_ADVANCE,
    PAYMENT_STAGE_PARTIAL,
    PAYMENT_STAGE_FINAL,
    PAYMENT_STAGE_OTHER,
)

PAYMENT_VOUCHER_WAITING = "waiting_payment"
PAYMENT_VOUCHER_PAID = "paid"
PAYMENT_VOUCHER_CANCELLED = "cancelled"
PAYMENT_VOUCHER_STATUSES = (
    PAYMENT_VOUCHER_WAITING,
    PAYMENT_VOUCHER_PAID,
    PAYMENT_VOUCHER_CANCELLED,
)

VOUCHER_SOURCE_PURCHASE = "purchase_request"
VOUCHER_SOURCE_INTERNAL = "internal_expense"
VOUCHER_SOURCE_CUSTOMER_REFUND = "customer_refund"
VOUCHER_SOURCE_OTHER = "other"
# Phiếu chi lập TỪ MỘT PHIẾU TẠM ỨNG LƯƠNG đã duyệt (chủ chốt 18/08/2026). Một phiếu tạm ứng
# ⇄ một phiếu chi. Áp cho CẢ `tam_ung` lẫn `luong_dot_1` — cùng là tiền ra khỏi két.
VOUCHER_SOURCE_SALARY_ADVANCE = "salary_advance"
# Phiếu chi lập TỪ MỘT LẦN GIA CÔNG NGOÀI đã chốt (26/09/2026). Một lần ⇄ một phiếu chi còn sống.
# CHỈ ghi tiền ra: không `supplier_id`, loại khỏi báo cáo 331 (chủ: "không dính 331").
VOUCHER_SOURCE_GIA_CONG = "gia_cong_ngoai"
# Phiếu chi CHIẾT KHẤU / KÊ GIÁ trả khách (20/10/2026): lập từ hàng chờ khi hóa đơn bán hết nợ, gắn
# hóa đơn qua `phieu_chi_ck_ke`. KHÔNG đặt `order_id` / `customer_id` trên đầu phiếu — hai cột đó
# kéo phiếu vào quỹ tiền của đơn và sổ 131 (tiền trả lại khách), còn khoản này là chi phí.
VOUCHER_SOURCE_CHI_CK = "chi_chiet_khau"
VOUCHER_SOURCE_CHI_KE = "chi_ke_gia"
# Phiếu chi CƯỚC GIAO HÀNG dịch vụ (08/11/2026, chỉ In Hà Phương — phân hệ `giao_hang_hp`): lập từ
# hàng chờ, gắn từng lần giao qua `phieu_chi_cuoc_giao`. Không phải mục cố định: kế toán chọn mục như
# phiếu lập tay (Sao Việt Nhật không có nguồn này nên danh mục mục thu chi y nguyên).
VOUCHER_SOURCE_CUOC_GIAO = "cuoc_giao_hang"
VOUCHER_SOURCES = (
    VOUCHER_SOURCE_SALARY_ADVANCE,
    VOUCHER_SOURCE_GIA_CONG,
    VOUCHER_SOURCE_PURCHASE,
    VOUCHER_SOURCE_INTERNAL,
    VOUCHER_SOURCE_CUSTOMER_REFUND,
    VOUCHER_SOURCE_CHI_CK,
    VOUCHER_SOURCE_CHI_KE,
    VOUCHER_SOURCE_CUOC_GIAO,
    VOUCHER_SOURCE_OTHER,
)
#: Loại khoản chờ chi của một hóa đơn bán (dòng `phieu_chi_ck_ke.loai`) → nguồn phiếu chi.
LOAI_CK = "chiet_khau"
LOAI_KE = "ke_gia"
NGUON_CK_KE = {LOAI_CK: VOUCHER_SOURCE_CHI_CK, LOAI_KE: VOUCHER_SOURCE_CHI_KE}

BANK_FEE_PAYER = "payer"
BANK_FEE_BENEFICIARY = "beneficiary"
BANK_FEE_SHARED = "shared"
BANK_FEE_BEARERS = (BANK_FEE_PAYER, BANK_FEE_BENEFICIARY, BANK_FEE_SHARED)

PAYMENT_RECEIPT_WAITING = "waiting_receipt"
PAYMENT_RECEIPT_RECEIVED = "received"
PAYMENT_RECEIPT_CANCELLED = "cancelled"
PAYMENT_RECEIPT_STATUSES = (
    PAYMENT_RECEIPT_WAITING,
    PAYMENT_RECEIPT_RECEIVED,
    PAYMENT_RECEIPT_CANCELLED,
)

# --- Nguồn phiếu thu (chung 1 quyển sổ PT, 1 dãy số 01-TT) ---------------------
# purchase_refund: tiền chi mua thừa NCC/nhân viên nộp trả (đường cũ, gắn phiếu chi).
# order_deposit:   khách đặt cọc đơn bán (đường mới, gắn đơn hàng) — không phiếu chi.
# sales_invoice:   khách thanh toán công nợ phát sinh từ hóa đơn bán đã phát hành.
RECEIPT_SOURCE_PURCHASE = "purchase_refund"
RECEIPT_SOURCE_ORDER = "order_deposit"
RECEIPT_SOURCE_SALES_INVOICE = "sales_invoice"
RECEIPT_SOURCE_OTHER = "other"
RECEIPT_SOURCES = (
    RECEIPT_SOURCE_PURCHASE,
    RECEIPT_SOURCE_ORDER,
    RECEIPT_SOURCE_SALES_INVOICE,
    RECEIPT_SOURCE_OTHER,
)

SALES_INVOICE_ISSUED = "issued"
SALES_INVOICE_CANCELLED = "cancelled"
# Bị thay thế bằng chứng từ khác (04/12/2026): thôi sinh nợ ở trạng thái hiện tại, còn sinh nợ ở mốc
# ngày trước `het_hieu_luc_tu`.
SALES_INVOICE_REPLACED = "replaced"
SALES_INVOICE_STATUSES = (SALES_INVOICE_ISSUED, SALES_INVOICE_CANCELLED, SALES_INVOICE_REPLACED)
# MỘT hằng duy nhất "chứng từ bán sinh công nợ": chỉ `issued`. Mọi chỗ lọc để cộng nợ hay trả tiền về
# quỹ đơn dùng `== TRANG_THAI_SINH_NO` / `!= TRANG_THAI_SINH_NO`, không so với `cancelled`.
TRANG_THAI_SINH_NO = SALES_INVOICE_ISSUED

# Loại chứng từ bán.
LOAI_CT_GOC = "goc"
LOAI_CT_THAY_THE = "thay_the"
LOAI_CT_DIEU_CHINH = "dieu_chinh"
LOAI_CHUNG_TU_BAN = (LOAI_CT_GOC, LOAI_CT_THAY_THE, LOAI_CT_DIEU_CHINH)

# Kiểu dòng chứng từ bán.
DONG_CT_HANG = "hang"
DONG_CT_KHAC = "khac"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CompanyBankAccount(Base):
    __tablename__ = "company_bank_accounts"
    __table_args__ = (
        UniqueConstraint("bank_name", "account_number", name="uq_company_bank_account"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_holder: Mapped[str] = mapped_column(String(255), nullable=False)
    account_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    bank_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    bank_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="VND")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    use_for_receipts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    use_for_payments: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class SupplierBankAccount(Base):
    __tablename__ = "supplier_bank_accounts"
    __table_args__ = (
        UniqueConstraint(
            "supplier_id", "bank_name", "account_number", name="uq_supplier_bank_account"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    supplier_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_holder: Mapped[str] = mapped_column(String(255), nullable=False)
    account_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    bank_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    bank_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="VND")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    supplier = relationship("Supplier", back_populates="bank_accounts")


class PaymentVoucher(Base):
    __tablename__ = "payment_vouchers"
    __table_args__ = (
        # Chống chi HAI LẦN cho một phiếu tạm ứng ở tầng DB (hai request song song lách được service),
        # nhưng CHỈ tính phiếu chi còn hiệu lực — phiếu đã huỷ phải nhường chỗ cho phiếu lập lại
        # (bản rà B5, 07/09/2026). Postgres lẫn SQLite đều hiểu partial index.
        Index("uq_payment_voucher_salary_advance", "salary_advance_id", unique=True,
              postgresql_where=text("status <> 'cancelled'"),
              sqlite_where=text("status <> 'cancelled'")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    # Số IN trên mẫu 02-TT (PC00445): thứ tự LẬP phiếu, KHÔNG phải thứ tự ngày chứng từ
    # (voucher_date sửa được sau khi đã cấp số). Phiếu hủy vẫn giữ số. Dùng chung một bộ
    # đếm cho tiền mặt lẫn UNC — cùng quyển phiếu chi.
    doc_no: Mapped[str | None] = mapped_column(String(16), nullable=True, unique=True, index=True)
    source_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default=VOUCHER_SOURCE_PURCHASE, index=True
    )
    purchase_request_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("purchase_requests.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    # Phiếu này trả cho ĐỢT GIAO nào (chủ chốt 06/08/2026).
    #   NULL  = phiếu ĐẶT CỌC / ứng trước — chi khi hàng chưa về nên chưa có đợt nào để gắn.
    #   có id = phiếu THANH TOÁN cho đúng một đợt giao.
    # Soft ref (không FK) có chủ ý: xoá đợt giao đã bị chặn ở tầng service khi đợt còn phiếu chi,
    # nên FK RESTRICT chỉ thêm một chỗ vỡ ở DB mà không thêm an toàn nào.
    delivery_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # Phiếu TẠM ỨNG LƯƠNG nguồn (chủ chốt 18/08/2026). Chỉ có giá trị khi
    # `source_type = salary_advance`. RESTRICT: còn phiếu chi thì không xoá được phiếu tạm ứng.
    # Một phiếu tạm ứng chỉ được lập ĐÚNG MỘT phiếu chi CÒN HIỆU LỰC ⇒ UNIQUE RIÊNG PHẦN
    # (`uq_payment_voucher_salary_advance` ở `__table_args__`, mg 0271): phiếu chi đã HUỶ không giữ
    # chỗ nữa — huỷ phiếu chi thì phiếu tạm ứng về "đã duyệt" và kế toán lập lại phiếu chi mới.
    salary_advance_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("salary_advances.id", ondelete="RESTRICT"),
        nullable=True, index=True,
    )
    # Phiếu chi THUÊ GIA CÔNG (`source_type = gia_cong_ngoai`) nối phiếu nhận qua bảng
    # `tgc_phieu_chi_nhan` (một phiếu chi trả gộp nhiều phiếu nhận) — không có cột nối ở đây.
    supplier_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Mục thu chi (11/10/2026, mg 0395). Phiếu lập tay bắt buộc chọn; phiếu sinh từ nghiệp vụ để
    # trống — mục của nó là mục cố định suy từ `source_type` (`models.muc_thu_chi.MUC_CO_DINH`).
    muc_thu_chi_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("muc_thu_chi.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    # Khách nhận tiền — chỉ phiếu TRẢ LẠI TIỀN CHO KHÁCH (`source_type = customer_refund`, 12/10/2026,
    # lập từ ngăn Công nợ phải thu hoặc "Trả lại cọc" trên đơn đã huỷ). Tiền này vào Công nợ phải
    # thu của khách đó (`bao_cao_cong_no._chung_tu_phai_thu`).
    customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    # Đơn bán đã huỷ mà phiếu này trả lại cọc (mg 0397). Trống = trả lại tiền chung của khách. Cọc
    # còn lại của đơn = Σ phiếu thu cọc − Σ phiếu chi còn hiệu lực trỏ đơn này.
    order_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    voucher_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    payment_stage: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=PAYMENT_VOUCHER_WAITING, index=True
    )
    voucher_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    planned_payment_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="VND")
    exchange_rate: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False, default=1)
    content: Mapped[str] = mapped_column(String(500), nullable=False)
    invoice_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    contract_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    company_bank_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("company_bank_accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    supplier_bank_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("supplier_bank_accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    cash_recipient_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cash_recipient_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    cash_recipient_identity: Mapped[str | None] = mapped_column(String(64), nullable=True)
    bank_fee_bearer: Mapped[str | None] = mapped_column(String(16), nullable=True)
    bank_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Định khoản in trên mẫu ("Nợ: 242, 1331" / "Có: 1111") — nhập tay, hệ thống chưa
    # có danh mục tài khoản kế toán.
    debit_account: Mapped[str | None] = mapped_column(String(64), nullable=True)
    credit_account: Mapped[str | None] = mapped_column(String(64), nullable=True)

    source_code_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    supplier_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    supplier_tax_code_snapshot: Mapped[str | None] = mapped_column(String(20), nullable=True)
    supplier_address_snapshot: Mapped[str | None] = mapped_column(String(500), nullable=True)
    company_account_holder_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    company_account_number_snapshot: Mapped[str | None] = mapped_column(String(64), nullable=True)
    company_bank_name_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    company_bank_branch_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    beneficiary_account_holder_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    beneficiary_account_number_snapshot: Mapped[str | None] = mapped_column(String(64), nullable=True)
    beneficiary_bank_name_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    beneficiary_bank_branch_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    paid_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    purchase_request = relationship("PurchaseRequest", back_populates="payment_vouchers")
    supplier = relationship("Supplier")
    muc_thu_chi = relationship("MucThuChi")
    customer = relationship("Customer")
    order = relationship("Order")
    company_bank_account = relationship("CompanyBankAccount")
    supplier_bank_account = relationship("SupplierBankAccount")
    receipts: Mapped[list["PaymentReceipt"]] = relationship(
        "PaymentReceipt", back_populates="payment_voucher", order_by="PaymentReceipt.id"
    )
    # Phân bổ tiền của phiếu vào từng đơn mua / đợt giao (17/10/2026). Phiếu lẻ có đúng một dòng
    # (hook `_dong_phan_bo_mac_dinh` tự dựng); phiếu GỘP để trống nguồn trên đầu phiếu, chỉ có dòng.
    lines: Mapped[list["PaymentVoucherLine"]] = relationship(
        "PaymentVoucherLine",
        back_populates="voucher",
        order_by="PaymentVoucherLine.id",
        cascade="all, delete-orphan",
    )
    attachments: Mapped[list["PaymentVoucherAttachment"]] = relationship(
        "PaymentVoucherAttachment",
        back_populates="payment_voucher",
        order_by="PaymentVoucherAttachment.id",
        cascade="all, delete-orphan",
    )
    # Dòng chi CK / kê theo hóa đơn bán (20/10/2026) — chỉ phiếu nguồn `chi_chiet_khau`/`chi_ke_gia`.
    dong_ck_ke: Mapped[list["PhieuChiCkKe"]] = relationship(
        "PhieuChiCkKe",
        back_populates="voucher",
        order_by="PhieuChiCkKe.id",
        cascade="all, delete-orphan",
    )


class PhieuChiCkKe(Base):
    """Một dòng của phiếu chi chiết khấu / kê (20/10/2026): phiếu trả bao nhiêu cho khoản `loai` của
    hóa đơn bán nào. Phiếu gộp nhiều hóa đơn cùng khách, cùng loại. Không có trạng thái riêng — huỷ
    phiếu là khoản quay lại hàng chờ, nên mọi chỗ cộng "đã chi" lọc theo trạng thái của PHIẾU."""

    __tablename__ = "phieu_chi_ck_ke"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_voucher_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payment_vouchers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sales_invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sales_invoices.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # Phần (chứng từ, đơn) mà khoản chi thuộc về (mg 0495): chứng từ gộp nhiều đơn thì CK / kê chi theo
    # từng phần. Trên DB nâng cấp cột NOT NULL chỉ ép khi mọi dòng cũ đã điền.
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    loai: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)

    voucher = relationship("PaymentVoucher", back_populates="dong_ck_ke")
    sales_invoice = relationship("SalesInvoice")


class SalesInvoice(Base):
    """Chứng từ bán (đầu chứng từ) — mốc làm phát sinh công nợ phải thu.

    Từ 04/12/2026 một chứng từ gộp được nhiều đơn của cùng một khách: dòng ở `sales_invoice_lines`,
    phần theo đơn ở `sales_invoice_parts` (máy chủ dựng lại, mọi reader công nợ đọc phần). Ký hiệu, số,
    ngày hóa đơn để trống được (bán không xuất hóa đơn). Đầu chứng từ KHÔNG còn `order_id`, lượt giao,
    chiết khấu / kê (mg 0496): đơn, lượt và CK / kê nằm ở dòng và phần. `ke_thue_tndn_pct` giữ ở đầu
    vì là % chụp từ khách lúc ghi, phần tính thuế TNDN trên kê của từng đơn từ nó."""

    __tablename__ = "sales_invoices"
    __table_args__ = (
        UniqueConstraint(
            "invoice_symbol", "invoice_number", name="uq_sales_invoice_symbol_number"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Mã nội bộ HDB00001: máy chủ cấp lúc ghi, không đổi, huỷ hay bị thay thế vẫn giữ.
    ma: Mapped[str | None] = mapped_column(String(16), nullable=True, unique=True, index=True)
    # NOT NULL trên DB trắng; trên DB nâng cấp migration 0493 chỉ ép khi không còn dòng NULL.
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # Ký hiệu, số, ngày hóa đơn để trống = bán không hóa đơn. Chuỗi rỗng lưu NULL.
    invoice_symbol: Mapped[str | None] = mapped_column(String(64), nullable=True)
    invoice_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Ngày chứng từ (bất biến): khoá kỳ và sổ theo kỳ dùng ngày này.
    ngay_chung_tu: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    # Loại chứng từ: goc / thay_the / dieu_chinh.
    loai: Mapped[str] = mapped_column(String(16), nullable=False, default=LOAI_CT_GOC, server_default=LOAI_CT_GOC)
    # Mốc tính hạn trả, tuổi nợ, ngày hoa hồng — tính MỘT lần lúc ghi, điền số/ngày hóa đơn sau không đổi.
    ngay_tinh_han: Mapped[date] = mapped_column(Date, nullable=False)
    # Chứng từ thay thế nó (gốc bị thay thế trỏ sang chứng từ mới) và ngày nó hết hiệu lực.
    thay_boi_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sales_invoices.id", ondelete="SET NULL"), nullable=True, index=True
    )
    het_hieu_luc_tu: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Ghi chú của người ghi chứng từ (migration 0494).
    ghi_chu: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Tổng chứng từ gồm VAT; máy chủ cộng từ dòng (`dung_lai_phan`).
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tien_truoc_thue: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    tien_thue: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    payment_term_days_snapshot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    customer_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    # % thuế TNDN trên kê chụp từ khách lúc ghi (None = chứng từ không có kê).
    ke_thue_tndn_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=SALES_INVOICE_ISSUED, index=True
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
    cancelled_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    customer = relationship("Customer")
    receipts: Mapped[list["PaymentReceipt"]] = relationship(
        "PaymentReceipt", back_populates="sales_invoice", order_by="PaymentReceipt.id"
    )
    lines: Mapped[list["SalesInvoiceLine"]] = relationship(
        "SalesInvoiceLine", back_populates="invoice", order_by="SalesInvoiceLine.id",
        cascade="all, delete-orphan", foreign_keys="SalesInvoiceLine.sales_invoice_id",
    )
    parts: Mapped[list["SalesInvoicePart"]] = relationship(
        "SalesInvoicePart", back_populates="invoice", order_by="SalesInvoicePart.id",
        cascade="all, delete-orphan",
    )


class SalesInvoiceLine(Base):
    """Dòng của chứng từ bán. `hang`: trỏ một dòng đơn và một lượt khách đã nhận (chuyến giao hoặc,
    đơn thương mại, lượt xuất). `khac`: khoản không trỏ hàng (cước, làm tròn…), vẫn gắn một đơn của
    khách. Số âm chỉ ở chứng từ điều chỉnh (service gác). Tiền dòng `hang` do máy chủ tính."""

    __tablename__ = "sales_invoice_lines"
    __table_args__ = (
        CheckConstraint("kind IN ('hang', 'khac')", name="ck_sales_invoice_lines_kind"),
        CheckConstraint(
            "kind <> 'hang' OR (order_line_id IS NOT NULL AND "
            "((delivery_trip_id IS NOT NULL AND luot_xuat_tm_id IS NULL) "
            "OR (delivery_trip_id IS NULL AND luot_xuat_tm_id IS NOT NULL)))",
            name="ck_sales_invoice_lines_hang_luot",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sales_invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sales_invoices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(8), nullable=False, default=DONG_CT_HANG)
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    order_line_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("order_lines.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    delivery_trip_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("delivery_trips.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    # Đơn thương mại (chỉ In Hà Phương): lượt xuất thay chuyến giao. Soft ref → luot_xuat_thuong_mai.id.
    luot_xuat_tm_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # Dòng gốc mà dòng điều chỉnh trỏ tới.
    goc_line_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sales_invoice_lines.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    dien_giai: Mapped[str | None] = mapped_column(String(500), nullable=True)
    qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    don_gia: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    vat_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    tien_truoc_thue: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    tien_thue: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    thanh_tien: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    chiet_khau: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    ke_gia: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")

    invoice: Mapped["SalesInvoice"] = relationship(
        "SalesInvoice", back_populates="lines", foreign_keys=[sales_invoice_id]
    )


class SalesInvoicePart(Base):
    """Phần của chứng từ bán theo từng đơn (04/12/2026): gom dòng theo `order_id`. Máy chủ dựng lại mỗi
    lần ghi hoặc sửa dòng (`services/hoa_don_ban/phan.py`), không ai gõ. MỌI reader công nợ, hoa hồng,
    chiết khấu/kê, báo cáo đọc bảng này — không đọc đầu chứng từ. Phiếu thu trỏ đúng một phần qua cặp
    (`sales_invoice_id`, `order_id`)."""

    __tablename__ = "sales_invoice_parts"
    __table_args__ = (
        UniqueConstraint("sales_invoice_id", "order_id", name="uq_sales_invoice_parts_invoice_order"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sales_invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sales_invoices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # Người liên hệ của đơn (công nợ theo người liên hệ), chụp từ `orders.contact_id`.
    contact_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    tien_truoc_thue: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    tien_thue: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    chiet_khau: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    ke_gia: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    ke_thue_tndn: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")

    invoice: Mapped["SalesInvoice"] = relationship("SalesInvoice", back_populates="parts")
    order = relationship("Order")


class PaymentReceipt(Base):
    """Phiếu thu đa nguồn: hoàn tiền chi mua, cọc đơn bán, thu hóa đơn hoặc thu khác.

    `source_type` quyết định khóa nguồn nào được dùng; riêng nhánh công nợ liên kết
    trực tiếp tới `SalesInvoice` để số tiền thu được truy về đúng hóa đơn phát sinh.
    """

    __tablename__ = "payment_receipts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    # Số IN trên mẫu 01-TT (PT00027) — xem ghi chú doc_no ở PaymentVoucher.
    doc_no: Mapped[str | None] = mapped_column(String(16), nullable=True, unique=True, index=True)
    # Nguồn phiếu ∈ {purchase_refund, order_deposit, sales_invoice, other}.
    source_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default=RECEIPT_SOURCE_PURCHASE, index=True
    )
    # Đường phiếu chi (purchase_refund) — nullable để đường đơn bán không cần.
    payment_voucher_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("payment_vouchers.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    # Denormalize từ phiếu chi gốc để SUM theo PMH không phải join.
    purchase_request_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("purchase_requests.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    # Đường đơn bán (order_deposit) — cọc khách nộp cho một đơn hàng.
    order_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    sales_invoice_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sales_invoices.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    # NCC hoàn tiền (`purchase_refund`, mg 0397). Phiếu lập từ ngăn Công nợ phải trả gắn thẳng NCC,
    # không cần phiếu chi gốc; phiếu cũ lập từ phiếu chi được điền ngược từ phiếu chi đó.
    supplier_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    # Mục thu chi (11/10/2026, mg 0395) — cùng luật với `PaymentVoucher.muc_thu_chi_id`.
    muc_thu_chi_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("muc_thu_chi.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    # Khách nộp tiền (mg 0416). Phiếu gộp nhiều đơn không còn một đơn/hoá đơn nào để suy ra khách,
    # nên khách nằm thẳng trên phiếu; phiếu lẻ được hook điền từ hoá đơn hoặc đơn.
    customer_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    order_no_snapshot: Mapped[str | None] = mapped_column(String(32), nullable=True)
    customer_name_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Người nộp lại tiền — mặc định suy từ phiếu chi (người phụ trách mua / người nhận TM).
    payer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    payer_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    receipt_method: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=PAYMENT_RECEIPT_WAITING, index=True
    )
    receipt_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="VND")
    exchange_rate: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False, default=1)
    content: Mapped[str] = mapped_column(String(500), nullable=False)
    company_bank_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("company_bank_accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    bank_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Định khoản in trên mẫu ("Nợ: 1111" / "Có: 131") — nhập tay.
    debit_account: Mapped[str | None] = mapped_column(String(64), nullable=True)
    credit_account: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Snapshot đường phiếu chi (purchase_refund) — nullable vì đường đơn bán không có.
    voucher_code_snapshot: Mapped[str | None] = mapped_column(String(32), nullable=True)
    purchase_code_snapshot: Mapped[str | None] = mapped_column(String(32), nullable=True)
    supplier_name_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    company_account_holder_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    company_account_number_snapshot: Mapped[str | None] = mapped_column(String(64), nullable=True)
    company_bank_name_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    company_bank_branch_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    received_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    payment_voucher = relationship("PaymentVoucher", back_populates="receipts")
    sales_invoice = relationship("SalesInvoice", back_populates="receipts")
    supplier = relationship("Supplier")
    customer = relationship("Customer")
    muc_thu_chi = relationship("MucThuChi")
    company_bank_account = relationship("CompanyBankAccount")
    # Phân bổ tiền của phiếu vào từng hoá đơn / cọc đơn (17/10/2026) — xem `PaymentReceiptLine`.
    lines: Mapped[list["PaymentReceiptLine"]] = relationship(
        "PaymentReceiptLine",
        back_populates="receipt",
        order_by="PaymentReceiptLine.id",
        cascade="all, delete-orphan",
    )
    attachments: Mapped[list["PaymentReceiptAttachment"]] = relationship(
        "PaymentReceiptAttachment",
        back_populates="payment_receipt",
        order_by="PaymentReceiptAttachment.id",
        cascade="all, delete-orphan",
    )


class PaymentVoucherLine(Base):
    """Một dòng PHÂN BỔ của phiếu chi trả đơn mua (17/10/2026, chủ: "một phiếu cho cả lượt").

    Nguồn DUY NHẤT cho câu hỏi "tiền của phiếu này trả cho đơn nào, đợt nào": mọi phép tính đã chi
    theo đơn/đợt (`purchase_money`, `phan_bo_tien_dot`, công nợ phải trả) đọc các dòng này, không
    đọc cột nguồn trên đầu phiếu nữa. `delivery_id` NULL = dòng CỌC của đơn.

    Dòng KHÔNG có trạng thái riêng — huỷ phiếu là huỷ cả mọi dòng, nên mọi chỗ đọc phải lọc theo
    trạng thái của PHIẾU (`status` dưới đây đọc thẳng từ phiếu)."""

    __tablename__ = "payment_voucher_lines"
    __table_args__ = (
        CheckConstraint(
            "(purchase_request_id IS NOT NULL AND purchase_invoice_id IS NULL) "
            "OR (purchase_request_id IS NULL AND purchase_invoice_id IS NOT NULL)",
            name="ck_payment_voucher_line_nguon",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_voucher_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payment_vouchers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Đúng MỘT trong hai (CHECK `ck_payment_voucher_line_nguon`, mg 0497): phiếu mua (cọc / đợt giao)
    # HOẶC hóa đơn mua (dòng dịch vụ — spec 2026-12-04 §5.3). Dòng trỏ hóa đơn không có `delivery_id`.
    purchase_request_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("purchase_requests.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    purchase_invoice_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("purchase_invoices.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    delivery_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)

    voucher = relationship("PaymentVoucher", back_populates="lines")
    purchase_request = relationship("PurchaseRequest", back_populates="khoan_chi")
    purchase_invoice = relationship("PurchaseInvoice")

    # Đọc qua phiếu — để các vòng tính tiền cũ (viết cho phiếu) chạy nguyên trên dòng.
    @property
    def voucher_id(self) -> int:
        return self.payment_voucher_id

    @property
    def status(self) -> str:
        return self.voucher.status

    @property
    def voucher_date(self):
        return self.voucher.voucher_date

    @property
    def paid_at(self):
        return self.voucher.paid_at

    @property
    def code(self) -> str:
        return self.voucher.code

    @property
    def doc_no(self) -> str | None:
        return self.voucher.doc_no

    @property
    def gop(self) -> bool:
        return len(self.voucher.lines) > 1

    @property
    def payment_stage(self) -> str:
        """Phiếu lẻ giữ nguyên giai đoạn đã ghi (phiếu cũ có thể là `partial`); dòng của phiếu gộp
        suy từ đợt: không đợt = cọc."""
        if not self.gop:
            return self.voucher.payment_stage
        return PAYMENT_STAGE_ADVANCE if self.delivery_id is None else PAYMENT_STAGE_FINAL

    @property
    def receipts(self) -> list:
        """Tiền NỘP LẠI hoàn phiếu chi — chỉ phiếu lẻ nhận được (phiếu gộp bị chặn ở service), nên
        quy trọn về đơn của dòng duy nhất."""
        return [] if self.gop else list(self.voucher.receipts)


class PaymentReceiptLine(Base):
    """Một dòng PHÂN BỔ của phiếu thu đơn bán (17/10/2026): tiền thu cho hoá đơn nào hoặc cọc đơn
    nào. `sales_invoice_id` NULL = dòng CỌC của `order_id`. Nguồn duy nhất cho đã thu theo hoá đơn
    và cọc đã thu theo đơn; lọc theo trạng thái của PHIẾU."""

    __tablename__ = "payment_receipt_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_receipt_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payment_receipts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sales_invoice_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sales_invoices.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)

    receipt = relationship("PaymentReceipt", back_populates="lines")
    order = relationship("Order")
    sales_invoice = relationship("SalesInvoice")

    # Mặt phiếu của dòng — vòng lặp "từng lần thu" cũ đọc dòng như đọc phiếu, tiền là của DÒNG.
    @property
    def receipt_id(self) -> int:
        return self.payment_receipt_id

    @property
    def code(self) -> str:
        return self.receipt.code

    @property
    def doc_no(self) -> str | None:
        return self.receipt.doc_no

    @property
    def status(self) -> str:
        return self.receipt.status

    @property
    def receipt_date(self):
        return self.receipt.receipt_date

    @property
    def receipt_method(self) -> str:
        return self.receipt.receipt_method

    @property
    def payer_name(self) -> str:
        return self.receipt.payer_name

    @property
    def bank_reference(self) -> str | None:
        return self.receipt.bank_reference

    @property
    def created_by_user_id(self) -> int | None:
        return self.receipt.created_by_user_id

    @property
    def order_no_snapshot(self) -> str | None:
        return self.order.order_no if self.order is not None else self.receipt.order_no_snapshot

    @property
    def la_coc(self) -> bool:
        return self.sales_invoice_id is None

    @property
    def gop(self) -> bool:
        return len(self.receipt.lines) > 1


def _dong_chi_mac_dinh(v: "PaymentVoucher") -> None:
    if v.source_type != VOUCHER_SOURCE_PURCHASE or v.purchase_request_id is None:
        return
    if len(v.lines) > 1:
        return
    if v.lines:
        l = v.lines[0]
        l.purchase_request_id = v.purchase_request_id
        l.delivery_id = v.delivery_id
        l.amount_vnd = int(v.amount_vnd)
    else:
        v.lines.append(PaymentVoucherLine(
            purchase_request_id=v.purchase_request_id, delivery_id=v.delivery_id,
            amount_vnd=int(v.amount_vnd),
        ))


def _dong_thu_mac_dinh(session, p: "PaymentReceipt") -> None:
    from .order import Order

    if p.sales_invoice_id is not None:
        hd = session.get(SalesInvoice, p.sales_invoice_id)
        if hd is None:
            return
        hd_id, khach = hd.id, hd.customer_id
        # Đơn của dòng thu: chứng từ MỘT phần thì suy được; nhiều phần thì người lập phải chọn đơn
        # (dòng đã mang `order_id` hợp lệ). Không đoán (§11.3 của spec 04/12/2026).
        don_phan = [int(x.order_id) for x in hd.parts]
        don_id = None
        if len(p.lines) == 1 and p.lines[0].order_id in don_phan:
            don_id = int(p.lines[0].order_id)
        elif len(don_phan) == 1:
            don_id = don_phan[0]
        elif len(p.lines) <= 1:
            raise ValueError(
                "Chứng từ bán có nhiều đơn: phiếu thu phải chỉ rõ thu cho đơn nào của chứng từ.")
    elif p.source_type == RECEIPT_SOURCE_ORDER and p.order_id is not None:
        don = session.get(Order, p.order_id)
        if don is None:
            return
        don_id, hd_id, khach = don.id, None, don.customer_id
    else:
        return
    if p.customer_id is None:
        p.customer_id = khach
    if len(p.lines) > 1:
        return
    if p.lines:
        l = p.lines[0]
        l.order_id, l.sales_invoice_id, l.amount_vnd = don_id, hd_id, int(p.amount_vnd)
    else:
        p.lines.append(PaymentReceiptLine(order_id=don_id, sales_invoice_id=hd_id, amount_vnd=int(p.amount_vnd)))


@event.listens_for(Session, "before_flush")
def _dong_phan_bo_mac_dinh(session, flush_context, instances) -> None:
    """Phiếu MỘT chứng từ (mọi đường lập cũ, seed, test) tự có đúng một dòng phân bổ khớp nguồn trên
    đầu phiếu — để bảng phân bổ luôn đủ mà không phải sửa từng chỗ lập phiếu. Phiếu gộp (đầu phiếu
    không nguồn, nhiều dòng) không bị đụng."""
    for obj in list(session.new) + list(session.dirty):
        if isinstance(obj, PaymentVoucher):
            _dong_chi_mac_dinh(obj)
        elif isinstance(obj, PaymentReceipt):
            _dong_thu_mac_dinh(session, obj)


@event.listens_for(Session, "before_flush")
def _chuan_so_chung_tu_ban(session, flush_context, instances) -> None:
    """Ký hiệu / số hóa đơn bán để trống thì lưu NULL, không lưu chuỗi rỗng: unique (ký hiệu, số) coi
    hai chuỗi rỗng là trùng nhau, còn hai NULL thì không. Mọi cột khác do code ghi tự điền."""
    for obj in list(session.new) + list(session.dirty):
        if isinstance(obj, SalesInvoice):
            obj.invoice_symbol = (obj.invoice_symbol or "").strip() or None
            obj.invoice_number = (obj.invoice_number or "").strip() or None


class PaymentVoucherAttachment(Base):
    """Chứng từ scan đính kèm Phiếu chi/UNC (hóa đơn/biên nhận/UNC ngân hàng).
    Bytes nằm trong kho file `ke-toan/<voucher_id>/` (app/storage.py), đọc lại qua
    /api/files — cần đăng nhập + quyền `ke_toan`; DB chỉ lưu metadata + path. Cho
    đính THÊM cả khi phiếu đã `paid` (hóa đơn về sau khi đi mua); chỉ chặn `cancelled`."""

    __tablename__ = "payment_voucher_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_voucher_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payment_vouchers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_url: Mapped[str] = mapped_column(String(500), nullable=False)
    file_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    uploaded_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    payment_voucher = relationship("PaymentVoucher", back_populates="attachments")


class PaymentReceiptAttachment(Base):
    """Ảnh minh chứng đã thu đính kèm Phiếu thu (biên nhận/UNC báo có).
    Bytes nằm trong kho file `ke-toan-thu/<receipt_id>/`, đọc lại qua /api/files (cần
    quyền `ke_toan`); DB chỉ lưu metadata + path (mirror payment_voucher_attachments).
    Cho đính THÊM cả khi đã `received`; chỉ chặn `cancelled`."""

    __tablename__ = "payment_receipt_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_receipt_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payment_receipts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_url: Mapped[str] = mapped_column(String(500), nullable=False)
    file_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    uploaded_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    payment_receipt = relationship("PaymentReceipt", back_populates="attachments")
