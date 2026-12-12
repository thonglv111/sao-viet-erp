"""Purchasing models — module `thu_mua`.

MVP scope: suppliers + purchase request header/lines. A user creates one purchase
request on the UI; the backend stores it as a header row plus many line rows in a
single transaction.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base


SUPPLIER_ACTIVE = "active"
SUPPLIER_INACTIVE = "inactive"
SUPPLIER_STATUSES = (SUPPLIER_ACTIVE, SUPPLIER_INACTIVE)

PR_DRAFT = "draft"
PR_PENDING = "pending_approval"
PR_APPROVED = "approved"
PR_REJECTED = "rejected"
PR_PURCHASED = "purchased"
# Có ≥1 đợt giao nhưng tổng thực nhận chưa đủ số đặt. SUY từ `purchase_deliveries`, không ai gõ.
PR_PARTIALLY_RECEIVED = "partially_received"
PR_RECEIVED = "received"
PR_CANCELLED = "cancelled"
PURCHASE_REQUEST_STATUSES = (
    PR_DRAFT,
    PR_PENDING,
    PR_APPROVED,
    PR_REJECTED,
    PR_PURCHASED,
    PR_PARTIALLY_RECEIVED,
    PR_RECEIVED,
    PR_CANCELLED,
)

# --- ĐÁNH GIÁ SAO NHÀ CUNG CẤP (máy tự tính, KHÔNG ai chấm tay) -------------------------------
# Ba con số dưới đây là TỪ ĐIỂN CHUNG của luật tính sao: `services/danh_gia_ncc.py` đọc để tính
# bằng Python, `repositories/purchase_repo.py` đọc để dựng CASE trong SQL. Để ở models vì đây là
# hằng của nghiệp vụ mua hàng, và cả hai tầng kia đều đã import models sẵn — đặt ở services thì
# repository phải import ngược lên services, đặt ở repository thì luật nghiệp vụ nằm sai tầng.
# Sửa số ở đây là sửa CẢ HAI đường tính; test `test_danh_gia_ncc.py` canh hai đường không lệch.

#: Chỉ ba trạng thái này mới vào sổ điểm: đơn ĐÃ đặt với NCC. Trước đó (`draft`/`pending_approval`/
#: `approved`) NCC còn chưa nhận đơn — mình duyệt chậm là chuyện nội bộ, đừng ghi vào điểm của họ.
#: `rejected`/`cancelled` cũng không tính: không có hàng thì không có hẹn nào để mà lỡ.
TRANG_THAI_TINH_SAO = (PR_PURCHASED, PR_PARTIALLY_RECEIVED, PR_RECEIVED)

#: Thang sao theo SỐ NGÀY TRỄ: (trễ tối đa, số sao). Đọc từ trên xuống, khớp nấc ĐẦU TIÊN.
#: ≤0 ngày (đúng hẹn/sớm) → 5 · 1–3 → 4 · 4–7 → 3 · 8–14 → 2 · >14 → `SAO_THAP_NHAT`.
NGUONG_SAO_NCC = ((0, 5), (3, 4), (7, 3), (14, 2))
SAO_THAP_NHAT = 1

# Loại file đính kèm của mua hàng. `hop_dong` treo ở PMH (delivery_id NULL); `hoa_don` và
# `bien_ban_giao` treo ở một đợt giao cụ thể.
PURCHASE_ATTACHMENT_HOP_DONG = "hop_dong"
PURCHASE_ATTACHMENT_HOA_DON = "hoa_don"
PURCHASE_ATTACHMENT_BIEN_BAN = "bien_ban_giao"
PURCHASE_ATTACHMENT_KHAC = "khac"
PURCHASE_ATTACHMENT_KINDS = (
    PURCHASE_ATTACHMENT_HOP_DONG,
    PURCHASE_ATTACHMENT_HOA_DON,
    PURCHASE_ATTACHMENT_BIEN_BAN,
    PURCHASE_ATTACHMENT_KHAC,
)

# HOÁ ĐƠN MUA (04/12/2026): bản ghi riêng, không còn là ba ô trên đợt giao.
PI_ISSUED = "issued"
PI_CANCELLED = "cancelled"
PURCHASE_INVOICE_STATUSES = (PI_ISSUED, PI_CANCELLED)
#: Dòng hoá đơn: `hang` trỏ một dòng đợt giao, `dich_vu` không trỏ đợt giao (xăng dầu, cước, sửa chữa…).
PIL_HANG = "hang"
PIL_DICH_VU = "dich_vu"
PURCHASE_INVOICE_LINE_KINDS = (PIL_HANG, PIL_DICH_VU)

DPR_OPEN = "open"
DPR_PENDING_APPROVAL = "pending_approval"
DPR_IN_PURCHASE = "in_purchase"
DPR_DONE = "done"
DPR_CANCELLED = "cancelled"
DEPARTMENT_PURCHASE_REQUEST_STATUSES = (
    DPR_OPEN,
    DPR_PENDING_APPROVAL,
    DPR_IN_PURCHASE,
    DPR_DONE,
    DPR_CANCELLED,
)

SOURCE_KINH_DOANH = "kinh_doanh"
SOURCE_KHO = "kho"
SOURCE_SAN_XUAT = "san_xuat"
SOURCE_CONG_NGHE = "cong_nghe"
SOURCE_GIA_CONG_NGOAI = "gia_cong_ngoai"
SOURCE_KHAC = "khac"
DEPARTMENT_PURCHASE_SOURCE_TYPES = (
    SOURCE_KINH_DOANH,
    SOURCE_KHO,
    SOURCE_SAN_XUAT,
    SOURCE_CONG_NGHE,
    SOURCE_GIA_CONG_NGOAI,
    SOURCE_KHAC,
)

# LOẠI MUA của yêu cầu mua (08/10/2026) — mua vì đâu, KHÁC `source_type` (phòng ban người lập).
# Máy chủ chốt: có liên kết lệnh (`nguon_lenh`) ⇒ Cho lệnh SX; còn lại người lập chọn Theo yêu cầu
# hoặc Mua tồn. Xem docs/spec-mua-hang-ba-loai-yeu-cau.md.
LOAI_MUA_THEO_YEU_CAU = "theo_yeu_cau"
LOAI_MUA_CHO_LSX = "cho_lsx"
LOAI_MUA_TON = "mua_ton"
LOAI_MUA = (LOAI_MUA_THEO_YEU_CAU, LOAI_MUA_CHO_LSX, LOAI_MUA_TON)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # MÃ NHÀ CUNG CẤP — thêm 03/09/2026 cho báo cáo tổng hợp công nợ 331. Khách hàng có `code` từ
    # đầu, NCC thì không; mà cột đầu tiên của sổ MISA lại là "Mã nhà cung cấp", nên không có mã là
    # không đối chiếu được với sổ của kế toán (docs/prd-bao-cao-cong-no.md §❷).
    # NULLABLE có chủ ý: 100% NCC đang có đều chưa có mã, ép NOT NULL là phải bịa mã cho tất.
    # UNIQUE nhưng nhiều NULL vẫn hợp lệ (cả Postgres lẫn SQLite) — trùng mã là lỗi thật, phải nổ
    # lúc nhập chứ đừng để hai NCC cùng mã rồi báo cáo cộng nhầm vào một dòng.
    # Rộng 50 + giữ NGUYÊN mã MISA kể cả dấu cách đầu (mg 0491, 30/11/2026): MISA coi " CT-247" và
    # "CT-247" là hai nhà cung cấp khác nhau.
    code: Mapped[str | None] = mapped_column(
        String(50), nullable=True, unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    tax_code: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    # Rộng 100 (mg 0491): ô điện thoại MISA là chữ tự do.
    phone: Mapped[str | None] = mapped_column(String(100), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    contact_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    supplier_group: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    payment_terms: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # HẠN MỨC công nợ — trần số tiền được nợ NCC này. 0 = không đặt hạn mức.
    # Chỉ CẢNH BÁO MỀM (chủ chốt 06/08/2026): hiện pill đỏ ở màn Công nợ và nhắc khi duyệt PMH,
    # KHÔNG chặn ở đâu cả.
    credit_limit: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    # ĐỊNH MỨC công nợ — số NGÀY NCC cho nợ kể từ ngày hóa đơn; chưa có hóa đơn mới lùi về ngày
    # giao. 0 = trả ngay. NULL = CHƯA ĐẶT HẠN ⇒ đợt giao không bao giờ
    # vào cột "Quá hạn", nên màn Công nợ phải đẩy nó lên ĐẦU kèm badge thay vì để chìm.
    credit_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # NGÀY CHỐT CÔNG NỢ HẰNG THÁNG của NCC (1–31; 31 = cuối tháng, tháng ngắn rơi về ngày cuối).
    # NULL = tính hạn từ ngày hoá đơn từng đợt. Điều khoản trả thuộc NCC, không thuộc đơn (16/10/2026,
    # docs/prd-dieu-khoan-tra-tien-theo-ncc.md): NCC chốt công nợ một lần cho cả công ty mình, nên
    # mỗi đơn một cách tính là sổ mình lệch bảng đối chiếu của họ. Migration 0415 chuyển từ
    # `purchase_requests.debt_cutoff_day` sang đây.
    debt_cutoff_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=SUPPLIER_ACTIVE)
    # NHÀ LÀM KHUÔN (mg 0517, 12/12/2026): tick ở màn Nhà cung cấp. Dòng khuôn (bế đứt, bế nổi, ép kim, FIM)
    # chỉ mua được của nhà có cờ này và không đòi bảng giá; giấy, vật tư chỉ mua của nhà không tick.
    lam_khuon: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # Hai cột chỉ để khớp file danh sách MISA (mg 0491): "Nhóm KH, NCC" và "Chi nhánh". Tách khỏi
    # `supplier_group` (nhóm nội bộ của Thu mua) — giữ nguyên chữ MISA, không dùng vào nghiệp vụ.
    nhom_misa: Mapped[str | None] = mapped_column(String(255), nullable=True)
    chi_nhanh_misa: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Cờ "Nhận gia công" (`nhan_gia_cong`) GỠ 16/11/2026 (mg 0484): nhà gia công có danh sách riêng
    # `tgc_nha_gia_cong`, thêm bỏ ngay ở hộp Lập đơn gia công, không dính nhà cung cấp.
    # Cờ "Đơn vị vận chuyển" (`la_don_vi_van_chuyen`) GỠ 13/11/2026 (mg 0478): đơn vị vận chuyển có
    # bảng riêng `don_vi_van_chuyen`, không dính nhà cung cấp.
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    bank_accounts: Mapped[list["SupplierBankAccount"]] = relationship(
        "SupplierBankAccount",
        back_populates="supplier",
        cascade="all, delete-orphan",
        order_by="SupplierBankAccount.id",
    )
    items: Mapped[list["SupplierItem"]] = relationship(
        "SupplierItem",
        back_populates="supplier",
        cascade="all, delete-orphan",
        order_by="SupplierItem.id",
    )


class SupplierItem(Base):
    __tablename__ = "supplier_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    supplier_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("suppliers.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # MẶT HÀNG GỐC mà dòng này bán (mg 0172). NULLABLE có chủ ý: NCC còn bán thứ ngoài danh mục
    # vật tư (dịch vụ, gia công thuê ngoài) — bắt buộc gắn thì không khai nổi mấy dòng đó. Dòng
    # nào CÓ gắn mới vào được bảng so giá.
    #
    # Trước đây ghép NCC với kho bằng CHUỖI `item_name`: thu mua gõ "Couche 150" còn danh mục ghi
    # "Couché 150 79×109" là trượt, mà trượt thì im lặng — không báo lỗi, chỉ là mãi không so được giá.
    hang_loai: Mapped[str | None] = mapped_column(String(8), nullable=True)
    hang_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # KHỔ của dòng giá GIẤY (mm, cạnh ngắn trước; chỉ rộng ⇒ rộng × 0). Giấy không còn dạng bán
    # cuộn/tờ (bỏ `dang_ban` mg 0388): so giá chỉ giữa các dòng CÙNG khổ + CÙNG họ đơn vị (`unit`).
    kho_rong: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", default=0)
    kho_dai: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", default=0)
    item_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    # Đơn vị NCC BÁN theo — phải nằm trong tập đổi được của mặt hàng (nếu đã gắn), để quy giá về
    # đơn vị gốc mà so ngang giữa các NCC.
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_price: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    vat_percent: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    # BỎ `lead_time_days` (mg 0176 → gỡ 10/08/2026): số ngày NCC giao phải KHAI TAY lúc dựng danh
    # mục, mà lúc đó chưa ai biết ông ấy giao mấy ngày — số đoán lại đi bật đèn "đặt muộn" của kế
    # hoạch vật tư. Cần lại thì SUY từ lịch sử mua (ngày đặt → ngày nhận thật). Cột để nguyên
    # trong DB (không có Alembic, không drop) nhưng không còn code nào đọc/ghi.
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    supplier: Mapped[Supplier] = relationship("Supplier", back_populates="items")


class PurchaseRequest(Base):
    __tablename__ = "purchase_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=PR_DRAFT, index=True)
    supplier_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("suppliers.id", ondelete="SET NULL"), index=True, nullable=True
    )
    # DORMANT từ 07/08/2026 — gộp vào `content`. Giữ cột vì dự án không có Alembic; thôi đọc, thôi ghi.
    purpose: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Ô GỘP "Nội dung / mục đích" — thay cho cặp `purpose` + `note` (chủ chốt 07/08/2026).
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Lý do TỪ CHỐI · HUỶ · ĐÓNG ĐƠN · MỞ LẠI. Tách hẳn khỏi `content`: trước đây `cancel()` chạy
    # `row.note = reason` ⇒ GHI ĐÈ mất ghi chú của người lập. Và nối vào cuối nội dung thì không
    # lọc được "những đơn bị từ chối vì lý do gì".
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    needed_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expected_receipt_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Ngày chốt công nợ KHÔNG còn ở đơn — dời sang `suppliers.debt_cutoff_day` (mg 0415, 16/10/2026).
    # Số hợp đồng mua. Bản thân hợp đồng là ẢNH đính kèm (`purchase_attachments.kind='hop_dong'`) —
    # cố ý KHÔNG dựng danh mục hợp đồng (chủ chốt 06/08/2026, Đ3).
    contract_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Cọc DỰ KIẾN theo hợp đồng — chỉ để nhắc kế toán, TUYỆT ĐỐI không vào công thức công nợ.
    # Tiền cọc THẬT luôn là một Phiếu chi `payment_stage='advance'` đã chi (Đ2). Để số này vào công
    # thức là trừ cọc HAI LẦN khi kế toán lập cả phiếu chi cọc.
    deposit_expected: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    supplier: Mapped[Supplier | None] = relationship("Supplier")
    lines: Mapped[list["PurchaseRequestLine"]] = relationship(
        "PurchaseRequestLine",
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="PurchaseRequestLine.id",
    )
    sources: Mapped[list["PurchaseRequestSource"]] = relationship(
        "PurchaseRequestSource",
        back_populates="purchase_request",
        cascade="all, delete-orphan",
        order_by="PurchaseRequestSource.id",
    )
    payment_vouchers: Mapped[list["PaymentVoucher"]] = relationship(
        "PaymentVoucher",
        back_populates="purchase_request",
        order_by="PaymentVoucher.id",
    )
    # Dòng PHÂN BỔ phiếu chi trỏ vào đơn này (17/10/2026) — gồm cả phần của phiếu GỘP nhiều đơn, thứ
    # `payment_vouchers` (theo cột nguồn đầu phiếu) không thấy. Mọi phép tính tiền đã chi đọc ở đây.
    khoan_chi: Mapped[list["PaymentVoucherLine"]] = relationship(
        "PaymentVoucherLine",
        back_populates="purchase_request",
        order_by="PaymentVoucherLine.id",
    )
    deliveries: Mapped[list["PurchaseDelivery"]] = relationship(
        "PurchaseDelivery",
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="PurchaseDelivery.seq_no",
    )
    attachments: Mapped[list["PurchaseAttachment"]] = relationship(
        "PurchaseAttachment",
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="PurchaseAttachment.id",
    )


class PurchaseRequestLine(Base):
    __tablename__ = "purchase_request_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    purchase_request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("purchase_requests.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # Dòng của YCMH đã đẻ ra dòng này. Nối DÒNG ↔ DÒNG, khác `purchase_request_sources` (nối
    # PHIẾU ↔ YÊU CẦU). Không có nó thì chỉ biết "phiếu này đến từ yêu cầu kia", không biết dòng
    # giấy trong phiếu là dòng nào của yêu cầu ⇒ không hiện được trạng thái TỪNG SẢN PHẨM.
    #
    # KHÔNG ghép bù bằng tên hàng: thu mua sửa được tên khi lập phiếu (hệ còn chủ động gợi ý sửa
    # cho khớp danh mục NCC), và một yêu cầu có thể có hai dòng trùng tên. Ghép trượt thì im lặng
    # hiện SAI trạng thái, không báo lỗi.
    #
    # NULL = phiếu lập trước 05/08/2026, hoặc dòng thu mua tự thêm ngoài yêu cầu.
    department_request_line_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("department_purchase_request_lines.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # MẶT HÀNG GỐC của dòng (mg 0174) — kế thừa từ dòng YCMH qua `department_request_line_id`.
    # NULL = dòng mua thứ ngoài danh mục vật tư (dịch vụ, gia công) hoặc phiếu lập trước 08/08/2026.
    # Bảng cân đối CHỈ cộng "hàng đang về" cho dòng CÓ gắn — không đoán ngược từ `item_name`.
    hang_loai: Mapped[str | None] = mapped_column(String(8), nullable=True)
    hang_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Khổ MUA của dòng GIẤY (mm, cạnh ngắn × cạnh dài; cuộn: khổ rộng · 0) — "hàng đang về" chỉ bù
    # cho nhu cầu đúng mã + đúng khổ. Hàng khác 0 · 0. mg 0352.
    kho_rong: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", default=0)
    kho_dai: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", default=0)
    item_name: Mapped[str] = mapped_column(String(255), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="cái")
    quantity: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    # Số THỰC NHẬN, khai lúc bấm "Đã nhận hàng". NULL = chưa ai khai ⇒ coi như nhận đủ `quantity`,
    # nhờ vậy mọi phiếu lập trước 05/08/2026 giữ nguyên số tiền, không đơn nào tự đổi giá trị.
    # Công nợ phải trả cộng theo cột này, không theo `quantity` — NCC giao thiếu mà vẫn ghi nợ đủ
    # là kế toán chi thừa.
    received_quantity: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    expected_unit_price: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    discount_percent: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=0)
    vat_percent: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=0)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # QUY ĐỔI (mg 0521, spec 2026-12-12-quy-doi-don-vi-mua-hang): 1 ĐVT của dòng = bao nhiêu ĐVT CHÍNH của
    # vật tư khác (1 thùng = 15 kg). NULL = không cần hoặc chưa biết (thủ kho gõ số kg lúc nhập).
    quy_doi: Mapped[float | None] = mapped_column(Numeric(16, 6), nullable=True)
    # CÁCH TÍNH GIÁ: NULL = đơn giá theo ĐVT của dòng; "m2" = đơn giá là giá MỘT mét vuông của sóng đếm tờ
    # (tiền = số tờ × rộng × dài × giá m²). Chỉ sóng ĐVT tờ đủ khổ hai cạnh.
    gia_theo: Mapped[str | None] = mapped_column(String(8), nullable=True)

    request: Mapped[PurchaseRequest] = relationship("PurchaseRequest", back_populates="lines")


DOC_YCMH = "ycmh"
DOC_PMH = "pmh"
# Dòng lịch sử "bỏ một món, còn món sống" (lỗi #19): trạng thái lưu của yêu cầu không đổi, nên
# `to_status` mang nhãn riêng này thay vì một trạng thái thật — chỉ tab Lịch sử đọc nó.
LS_HUY_MOT_PHAN = "huy_mot_phan"
STATUS_DOC_TYPES = (DOC_YCMH, DOC_PMH)

# Ai làm đổi trạng thái. `may` = hệ tự suy, KHÔNG ai bấm — xem `PurchaseStatusHistory`.
CHANGE_BY_NGUOI = "nguoi"
CHANGE_BY_MAY = "may"
CHANGE_SOURCES = (CHANGE_BY_NGUOI, CHANGE_BY_MAY)


class PurchaseStatusHistory(Base):
    """LỊCH SỬ TRẠNG THÁI của yêu cầu mua hàng và phiếu mua hàng (chủ chốt 07/08/2026).

    Vì sao KHÔNG dùng `audit_logs`: cột `detail` bên đó là chữ tự do (`"PMH-x — lý do y"`). Suy
    ngược ra *"trạng thái TRƯỚC ĐÓ là gì"* từ chữ tự do là đoán, mà đoán trượt thì màn hiện sai và
    không có gì báo lỗi.

    Vì sao có cột `source`: trạng thái YCMH là số **SUY RA** từ các phiếu con
    (`_tinh_lai_trang_thai_ycmh`) — duyệt một PMH thì YCMH tự nhảy, không ai bấm gì. Không phân
    biệt người/máy thì lịch sử hiện một dòng đổi trạng thái không tên ai, người đọc tưởng mất dữ
    liệu.

    ⚠️ CHỈ ghi khi trạng thái THỰC SỰ đổi, và CHỈ ghi đổi trạng thái. Sửa nội dung/dòng hàng vẫn
    thuộc `audit_logs`. Bảng này mà thành nơi ghi mọi thứ là nó phình vô ích.
    """

    __tablename__ = "purchase_status_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # SOFT REF: `doc_id` trỏ sang `department_purchase_requests` HOẶC `purchase_requests` tuỳ
    # `doc_type` — hai bảng khác nhau nên không khai khoá ngoại được.
    doc_type: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    doc_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    # NULL = dòng ĐẦU TIÊN (lúc chứng từ ra đời).
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    # NULL = MÁY tự suy, không ai bấm.
    changed_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    source: Mapped[str] = mapped_column(String(8), nullable=False, default=CHANGE_BY_NGUOI)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False, index=True
    )


class PurchaseDelivery(Base):
    """ĐỢT GIAO — một lần NCC giao hàng cho một phiếu mua.

    Vì sao phải có bảng này (chủ chốt 06/08/2026): trước đó số thực nhận là MỘT con số cộng dồn trên
    `purchase_request_lines.received_quantity`, không ngày, không lịch sử, không hoá đơn. Hệ quả là
    công nợ chỉ biết hai trạng thái "chưa nhận gì" và "nhận cả đơn":
      - giao 1/3 đợt ⇒ đơn còn `purchased` ⇒ màn Công nợ hiện 0đ trong khi đã nợ thật (GIẤU NỢ);
      - bấm "Đã nhận hàng" sớm ⇒ ghi nợ đủ 100% khi hàng mới về 1/3 (THỪA NỢ).

    Có đợt giao thì **nợ phát sinh theo từng đợt** — hàng về tới đâu nợ tới đó.

    HOÁ ĐƠN không còn nằm ở đây (04/12/2026, mg 0500): một hoá đơn mua trỏ vào DÒNG đợt giao của
    nhiều phiếu mua qua `purchase_invoice_lines`, một dòng đợt chia được cho nhiều hoá đơn. Đợt giao
    chỉ còn hiển thị các hoá đơn đã trỏ vào nó.
    """

    __tablename__ = "purchase_deliveries"
    __table_args__ = (
        UniqueConstraint("purchase_request_id", "seq_no", name="uq_purchase_delivery_seq"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    purchase_request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("purchase_requests.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # Đợt 1, 2, 3… trong phạm vi MỘT phiếu mua. Cố ý KHÔNG cấp mã chứng từ toàn hệ: đợt giao không
    # phải chứng từ ký được, nó là sự kiện của phiếu mua.
    seq_no: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_date: Mapped[date] = mapped_column(Date, nullable=False)
    # HẠN TRẢ ĐÃ CHỐT của đợt (16/10/2026): máy tính theo điều khoản NCC lúc ghi/sửa đợt hoặc lúc
    # ghi/sửa/huỷ hoá đơn mua trỏ vào đợt (`tinh_han_dot`, gốc là ngày hoá đơn SỚM NHẤT còn hiệu lực)
    # rồi LƯU lại — sửa điều khoản NCC sau đó không kéo hạn đợt này theo.
    # NULL = lúc chốt NCC chưa khai số ngày cho nợ ⇒ `han_tra_dot` tính theo điều khoản hiện hành.
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # SỐ TIỀN của đợt, theo HOÁ ĐƠN — người khai gõ tay (chủ chốt 06/08/2026, sửa Đ4).
    #
    # Ban đầu thiết kế để máy tự tính từ đơn giá trên phiếu, cố ý không có cột này. Chủ bác bỏ:
    # thực tế NCC xuất hoá đơn với số tiền KHÔNG suy được từ đơn giá đặt (giao 500 cái nhưng hoá
    # đơn ghi 5tr — gộp cước, bù chênh, làm tròn theo hợp đồng...). Tự tính khi đó là ra một con số
    # không khớp chứng từ, mà chứng từ mới là thứ đi đối chiếu với NCC.
    #
    # NULL = chưa khai ⇒ LÙI VỀ số máy tính từ đơn giá (`phan_bo_du_dot`). Nhờ vậy đợt ghi trước
    # thay đổi này giữ nguyên giá trị, và người dùng vẫn được máy gợi ý sẵn khi mở form.
    amount: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 🔌 Chỗ neo cho Phiếu nhập kho. Đợt giao và phiếu nhập kho là CÙNG một sự kiện vật lý (hàng về
    # tới cửa) — khi build Kho ↔ Mua hàng thì nối vào đây, đừng đẻ khái niệm thứ ba. Soft ref (không
    # FK) vì module Kho có thể chưa có bảng lúc migration chạy. Đợt này luôn NULL.
    stock_voucher_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    request: Mapped[PurchaseRequest] = relationship("PurchaseRequest", back_populates="deliveries")
    lines: Mapped[list["PurchaseDeliveryLine"]] = relationship(
        "PurchaseDeliveryLine",
        back_populates="delivery",
        cascade="all, delete-orphan",
        order_by="PurchaseDeliveryLine.id",
    )
    attachments: Mapped[list["PurchaseAttachment"]] = relationship(
        "PurchaseAttachment",
        back_populates="delivery",
        cascade="all, delete-orphan",
        order_by="PurchaseAttachment.id",
    )


class PurchaseDeliveryLine(Base):
    """Dòng của một đợt giao — mặt hàng nào, đợt này nhận bao nhiêu.

    CỐ Ý KHÔNG CÓ CỘT TIỀN. Tiền của đợt = `quantity` × đơn giá/CK/VAT đã chốt ở
    `purchase_request_lines`. Mở ô tiền ở đây là đẻ nguồn sự thật thứ hai: tổng các đợt sẽ lệch với
    giá trị đơn mà không ai phát hiện cho tới lúc đối chiếu với NCC. NCC tính khác đơn giá đặt thì
    sửa đơn giá trên PMH rồi duyệt lại.
    """

    __tablename__ = "purchase_delivery_lines"
    __table_args__ = (
        UniqueConstraint("delivery_id", "purchase_request_line_id", name="uq_purchase_delivery_line"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    delivery_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("purchase_deliveries.id", ondelete="CASCADE"), index=True, nullable=False
    )
    purchase_request_line_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("purchase_request_lines.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    quantity: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    # KHỔ THỰC NHẬN của dòng giấy tờ (mm, cạnh ngắn trước). 0×0 = đúng khổ đặt. NCC giao khác khổ
    # thì hàng vào tồn theo khổ này (kho so khổ bằng nhau tuyệt đối). mg 0377.
    kho_rong: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", default=0)
    kho_dai: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", default=0)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    delivery: Mapped[PurchaseDelivery] = relationship("PurchaseDelivery", back_populates="lines")
    request_line: Mapped["PurchaseRequestLine"] = relationship("PurchaseRequestLine")


class PurchaseAttachment(Base):
    """Ảnh/file của mua hàng — hợp đồng (treo ở PMH) hoặc hoá đơn/biên bản (treo ở đợt giao).

    Bytes nằm trong kho file `mua-hang/<purchase_request_id>/` (app/storage.py), đọc lại qua
    /api/files; DB chỉ giữ metadata + path.

    ⚠️ Tiền tố `mua-hang` PHẢI có trong `_PREFIX_PERMISSION` (`routers/files.py`). Bảng đó fail-MỞ:
    tiền tố không khai thì chỉ cần đăng nhập là đọc được — tức hợp đồng NCC lộ cho toàn công ty.
    """

    __tablename__ = "purchase_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # NULL chỉ với file của HOÁ ĐƠN MUA (`purchase_invoice_id` có giá trị): hoá đơn gộp nhiều phiếu mua
    # hoặc chỉ có dòng dịch vụ thì không thuộc phiếu nào.
    purchase_request_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("purchase_requests.id", ondelete="CASCADE"), index=True, nullable=True
    )
    # NULL = file của cả phiếu mua (hợp đồng). Có giá trị = file của riêng một đợt giao.
    delivery_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("purchase_deliveries.id", ondelete="CASCADE"), index=True, nullable=True
    )
    # File scan của một HOÁ ĐƠN MUA (04/12/2026): bytes ở `hoa-don-mua/<id>/`, đọc gác bằng
    # `hoa_don_mua:read` (`routers/files.py`). File `hoa_don` cũ treo ở đợt được nối sang hoá đơn
    # chuyển dữ liệu (mg 0500) nhưng bytes vẫn ở `mua-hang/…`.
    purchase_invoice_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("purchase_invoices.id", ondelete="CASCADE"), index=True, nullable=True
    )
    kind: Mapped[str] = mapped_column(
        String(24), nullable=False, default=PURCHASE_ATTACHMENT_KHAC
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

    request: Mapped[PurchaseRequest | None] = relationship("PurchaseRequest", back_populates="attachments")
    delivery: Mapped[PurchaseDelivery | None] = relationship(
        "PurchaseDelivery", back_populates="attachments"
    )
    invoice: Mapped["PurchaseInvoice | None"] = relationship(
        "PurchaseInvoice", back_populates="attachments"
    )


class PurchaseInvoice(Base):
    """HOÁ ĐƠN MUA — bản ghi hoá đơn của nhà cung cấp, chỉ GHI NHẬN (không phát hành).

    Mục đích duy nhất là công nợ phải trả. Hàng vẫn sinh nợ từ ĐỢT GIAO (kể cả khi chưa có hoá đơn);
    hoá đơn không sinh thêm nợ cho dòng hàng, chỉ (a) cho biết hạn trả của đợt (ngày hoá đơn sớm
    nhất), (b) sinh nợ cho dòng DỊCH VỤ, (c) lưu ba con số gõ theo hoá đơn để đối chiếu với tổng các
    dòng — lệch thì cảnh báo, không chặn. Spec: docs/superpowers/specs/2026-12-04-hoa-don-ban-mua-design.md §5.
    """

    __tablename__ = "purchase_invoices"
    __table_args__ = (
        # Cặp (NCC, ký hiệu, số) duy nhất giữa các hoá đơn CÒN HIỆU LỰC: hoá đơn nhập nhầm đã huỷ
        # không giữ chỗ, ghi lại đúng số đó được.
        Index(
            "uq_purchase_invoice_supplier_symbol_number",
            "supplier_id", "invoice_symbol", "invoice_number",
            unique=True,
            postgresql_where=text("status = 'issued'"),
            sqlite_where=text("status = 'issued'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Mã nội bộ HDM00001: máy chủ cấp lúc ghi, không đổi, huỷ vẫn giữ.
    ma: Mapped[str | None] = mapped_column(String(16), nullable=True, unique=True, index=True)
    supplier_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("suppliers.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    # Ký hiệu viết hoa (VD 1C26TAA). Chuỗi rỗng = hoá đơn không ghi ký hiệu (dữ liệu cũ), không phải NULL
    # để unique của cặp (NCC, ký hiệu, số) còn tác dụng.
    invoice_symbol: Mapped[str] = mapped_column(String(64), nullable=False, default="", server_default="")
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    # BA SỐ GÕ THEO HOÁ ĐƠN — để đối chiếu với tổng dòng, không bao giờ làm tiền nợ.
    tien_truoc_thue_go: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    tien_thue_go: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    tong_go: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=PI_ISSUED, index=True)
    # Hạn trả của PHẦN DỊCH VỤ: ngày hoá đơn + điều khoản NCC (`tinh_han_tu_ngay`). Dòng hàng đi theo
    # `purchase_deliveries.due_date` của từng đợt. NULL = NCC chưa khai số ngày cho nợ.
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Mọi FK tới users đều ON DELETE CASCADE (luật mg 0327, guard `test_user_fk_cascade`).
    created_by_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    supplier: Mapped[Supplier] = relationship("Supplier")
    lines: Mapped[list["PurchaseInvoiceLine"]] = relationship(
        "PurchaseInvoiceLine",
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="PurchaseInvoiceLine.id",
    )
    attachments: Mapped[list["PurchaseAttachment"]] = relationship(
        "PurchaseAttachment",
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="PurchaseAttachment.id",
    )


class PurchaseInvoiceLine(Base):
    """Dòng hoá đơn mua: `hang` (trỏ MỘT dòng đợt giao) hoặc `dich_vu` (không trỏ đợt giao).

    Dòng hàng: số lượng do người ghi chọn, TIỀN do máy tính từ thành tiền của dòng đợt × số lượng /
    số nhận (dồn lẻ về dòng cuối) — đơn giá khoá theo phiếu mua, không ai gõ tay. Một dòng đợt chia
    được cho nhiều hoá đơn, tổng số lượng các dòng hoá đơn còn hiệu lực không vượt số nhận.
    Dòng dịch vụ: người ghi gõ diễn giải, số lượng, đơn giá, VAT; máy tính thành tiền.
    """

    __tablename__ = "purchase_invoice_lines"
    __table_args__ = (
        CheckConstraint(
            "(kind = 'hang' AND purchase_delivery_line_id IS NOT NULL) "
            "OR (kind = 'dich_vu' AND purchase_delivery_line_id IS NULL)",
            name="ck_purchase_invoice_line_kind",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    purchase_invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("purchase_invoices.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    purchase_delivery_line_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("purchase_delivery_lines.id", ondelete="RESTRICT"), index=True, nullable=True
    )
    # Phiếu mua của dòng hàng (chép từ dòng đợt để lọc / hiển thị không phải nối ba bảng). NULL với dịch vụ.
    purchase_request_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("purchase_requests.id", ondelete="SET NULL"), index=True, nullable=True
    )
    dien_giai: Mapped[str | None] = mapped_column(String(500), nullable=True)
    qty: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    don_gia: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    vat_pct: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0, server_default="0")
    tien_truoc_thue: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    tien_thue: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    thanh_tien: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    # Mục thu chi của dòng dịch vụ (không bắt buộc) — phục vụ báo cáo / xuất MISA sau này.
    muc_thu_chi_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("muc_thu_chi.id", ondelete="SET NULL"), index=True, nullable=True
    )

    invoice: Mapped[PurchaseInvoice] = relationship("PurchaseInvoice", back_populates="lines")


class DepartmentPurchaseRequest(Base):
    __tablename__ = "department_purchase_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=DPR_OPEN, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    loai_mua: Mapped[str] = mapped_column(
        String(16), nullable=False, default=LOAI_MUA_THEO_YEU_CAU,
        server_default=LOAI_MUA_THEO_YEU_CAU, index=True,
    )
    requesting_department_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("departments.id", ondelete="SET NULL"), index=True, nullable=True
    )
    requested_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    related_document_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    related_document_code: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    # DORMANT từ 07/08/2026 — gộp vào `content`. Giữ cột, thôi đọc thôi ghi.
    purpose: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    needed_date: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    requesting_department = relationship("Department")
    requested_by = relationship("User")
    lines: Mapped[list["DepartmentPurchaseRequestLine"]] = relationship(
        "DepartmentPurchaseRequestLine",
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="DepartmentPurchaseRequestLine.id",
    )
    purchase_links: Mapped[list["PurchaseRequestSource"]] = relationship(
        "PurchaseRequestSource",
        back_populates="department_request",
        order_by="PurchaseRequestSource.id",
    )
    # Lệnh/bài mà yêu cầu này mua hàng cho (mg 0325). Sửa yêu cầu KHÔNG đụng tới — form sửa chỉ
    # thay các dòng hàng, còn "mua cho lệnh nào" là sự thật lúc lập.
    nguon_lenh: Mapped[list["YeuCauMuaNguonLenh"]] = relationship(
        "YeuCauMuaNguonLenh",
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="YeuCauMuaNguonLenh.id",
    )


class DepartmentPurchaseRequestLine(Base):
    __tablename__ = "department_purchase_request_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    department_request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("department_purchase_requests.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # MẶT HÀNG GỐC của dòng (mg 0174) — nút "Đề nghị mua" ở bảng cân đối vật tư ghi thẳng vào đây,
    # nên phiếu mua sinh ra sau đó kế thừa được mà không phải đoán tên. NULL = khai tay ngoài danh mục.
    hang_loai: Mapped[str | None] = mapped_column(String(8), nullable=True)
    hang_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Khổ CẦN của dòng GIẤY (mm) — chép từ bảng cân đối, thu mua lấy làm khổ mua mặc định. mg 0352.
    kho_rong: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", default=0)
    kho_dai: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", default=0)
    item_name: Mapped[str] = mapped_column(String(255), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    expected_unit_price: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # HUỶ TỪNG MÓN (mg 0233, 24/08/2026 — chủ chốt: "phải quản tới từng món hàng, đừng quản tới
    # cấp chứng từ nữa"). Trước đó chỉ huỷ được CẢ yêu cầu, nên một dòng thừa trong yêu cầu 5 dòng
    # là bế tắc: huỷ thì mất 4 dòng đang mua, không huỷ thì Thu mua cứ thấy nó nằm đó.
    # `cancelled_at IS NULL` = dòng còn sống. Trạng thái phiếu (`department_purchase_requests.status`)
    # nay DẪN XUẤT từ các dòng CÒN SỐNG; huỷ hết dòng thì phiếu mới thành `cancelled`.
    # Dòng đã huỷ KHÔNG bị xoá — nó là vết "đã từng đề nghị rồi bỏ", và `purchase_request_lines`
    # có thể còn trỏ tới qua `department_request_line_id`.
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    request: Mapped[DepartmentPurchaseRequest] = relationship(
        "DepartmentPurchaseRequest", back_populates="lines"
    )


class YeuCauMuaNguonLenh(Base):
    """YCMH này mua MẶT HÀNG nào cho LỆNH/BÀI GHÉP nào (mg 0325, 18/09/2026).

    Sinh ra lúc bấm "Đề nghị mua" ở Kế hoạch vật tư: mỗi dòng thiếu được tick là một liên kết. Nhờ
    nó, "Ngày cần" của lệnh trên Kế hoạch vật tư là đúng NGÀY CẦN HÀNG người lập gõ trên yêu cầu —
    hệ không tự suy ngày nào nữa. Lệnh không phải mua (tồn đủ) thì không có liên kết, ngày để trống.

    Treo ở cấp YÊU CẦU chứ không ở dòng hàng: sửa yêu cầu là thay lại các dòng (delete-orphan), treo
    ở dòng thì mất liên kết mỗi lần sửa. Liên kết chỉ còn hiệu lực khi yêu cầu chưa huỷ VÀ còn dòng
    sống cùng mặt hàng — bỏ món khỏi yêu cầu là tự hết hiệu lực, không cần xoá.
    """

    __tablename__ = "yeu_cau_mua_nguon_lenh"
    __table_args__ = (
        CheckConstraint(
            "(lsx_id IS NULL) <> (bai_ghep_id IS NULL)", name="ck_ycmh_nguon_lenh_mot_chu_the"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    department_request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("department_purchase_requests.id", ondelete="CASCADE"),
        index=True, nullable=False,
    )
    hang_loai: Mapped[str] = mapped_column(String(8), nullable=False)
    hang_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # Đúng MỘT trong hai: dòng giấy của bài ghép thuộc về BÀI, không thuộc lệnh thành viên nào.
    lsx_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("lsx.id", ondelete="CASCADE"), index=True, nullable=True
    )
    bai_ghep_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("bai_ghep.id", ondelete="CASCADE"), index=True, nullable=True
    )
    # Bước đã tick lúc lập (id bước lệnh hoặc bước chung của bài) — chỉ để truy vết, không dùng để
    # khớp: ngày cần là của LỆNH, bước có thể bị sửa/xoá sau đó.
    buoc_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Khổ của ô (giấy tờ; hàng khác 0 · 0) và SỐ đề nghị cho ô này, đơn vị gốc (mg 0378). Một dòng
    # yêu cầu gộp nhiều lệnh thì đơn mua lập từ nó chia "phần đặt cho lệnh" theo đúng số này.
    # NULL = liên kết lập trước 07/10/2026 ⇒ coi bằng số cần hiện tại của ô.
    kho_rong: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", default=0)
    kho_dai: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0", default=0)
    # MÃ đơn vị gốc của ô (mg 0391) — cùng mã cùng khổ khác gốc (tờ vs kg, kg vs thùng) là hai ô.
    # Rỗng = liên kết lập trước 11/10/2026 ⇒ khớp mọi dòng cùng mã + khổ như cũ.
    don_vi_goc: Mapped[str] = mapped_column(String(16), nullable=False, server_default="", default="")
    so_luong: Mapped[float | None] = mapped_column(Numeric(14, 4), nullable=True)

    request: Mapped[DepartmentPurchaseRequest] = relationship(
        "DepartmentPurchaseRequest", back_populates="nguon_lenh"
    )


class PurchaseRequestSource(Base):
    __tablename__ = "purchase_request_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    purchase_request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("purchase_requests.id", ondelete="CASCADE"), index=True, nullable=False
    )
    department_request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("department_purchase_requests.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    source_code_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    purchase_request: Mapped[PurchaseRequest] = relationship(
        "PurchaseRequest", back_populates="sources"
    )
    department_request: Mapped[DepartmentPurchaseRequest] = relationship(
        "DepartmentPurchaseRequest", back_populates="purchase_links"
    )
