"""Báo giá thương mại (chỉ In Hà Phương, docs/design-ha-phuong-30-11-2026.md phần 3).

Báo giá cho mặt hàng trong danh mục Hàng thương mại, không qua phiếu tính giá. Ở chung bảng `quotes` /
`quote_versions` / `quote_items` với báo giá in ấn để vòng đời (gửi khách, khách đồng ý, từ chối, huỷ),
bản in và lịch sử khách hàng dùng lại nguyên; loại báo giá là `quotes.loai = 'thuong_mai'`.

Khác báo giá in ấn:
  * giá đề xuất là giá bán khai theo ĐVT ở danh mục (`gia_ban_theo_dvt`), sửa được từng dòng;
  * không có bước duyệt đặc thù (`QuotationService.exception_eval` trả rỗng cho loại này);
  * giá vốn dòng = giá nhập bình quân của các lô gốc × số lượng quy về đơn vị gốc, chỉ người có ô
    "Xem giá vốn" của Báo giá thương mại mới thấy (router gác);
  * một báo giá ra một đơn thương mại (`ghi_len_don`).

Nghĩa các cột dòng: `unit_price` = đơn giá bán (trước CK), `selling_price` = thành tiền sau CK trước VAT,
`discount_amount` = tiền CK cả dòng, `discount_percent` = CK % (0 khi CK gõ theo số tiền) — cùng cách
`_cong_tong` cộng tổng cho báo giá in ấn.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select

from ...models.order import STATUS_CANCELLED as DON_HUY, Order
from ...models.quotation import (
    DEFAULT_TERMS_THUONG_MAI,
    LOAI_THUONG_MAI,
    STATUS_ACCEPTED,
    STATUS_CONVERTED_TO_ORDER,
    STATUS_DRAFT,
    VERSION_STATUS_DRAFT,
    Quote,
    QuoteItem,
    QuoteVersion,
)
from ...phan_he import THUONG_MAI, tat
from .don_thuong_mai import DonThuongMaiError, chuan_dong


class BaoGiaThuongMaiError(ValueError):
    """Lỗi nghiệp vụ, router trả 400."""


class BaoGiaThuongMaiNotFound(LookupError):
    pass


def la_bao_gia_thuong_mai(quote) -> bool:
    return getattr(quote, "loai", None) == LOAI_THUONG_MAI


def _gia_von_dong(db, dong: list[dict]) -> list[float]:
    """Giá vốn cả dòng = giá nhập bình quân (đ/đơn vị gốc) × số lượng dòng quy về đơn vị gốc. Mặt hàng
    chưa nhập lô nào, hoặc ĐVT không quy được về đơn vị gốc của lô ⇒ 0 (màn hiện "chưa có giá nhập")."""
    from ...repositories.don_vi_do_repo import DonViDoRepository
    from ...repositories.stock_lot_repo import StockLotRepository
    from ...repositories.vat_lieu_kho_repo import VatLieuKhoRepository
    from ..thanh_pham_khai_bao import ma_don_vi
    from ..vat_lieu_kho_service import VatLieuKhoService

    bq = StockLotRepository(db).gia_nhap_binh_quan("vat_tu", [d["hang_thuong_mai_id"] for d in dong])
    hang = VatLieuKhoService(VatLieuKhoRepository(db), DonViDoRepository(db))
    ra: list[float] = []
    for d in dong:
        goc_gia = bq.get(d["hang_thuong_mai_id"])
        if goc_gia is None:
            ra.append(0.0)
            continue
        goc, gia = goc_gia
        try:
            sl_goc = float(hang.quy_ve_goc("vat_tu", d["hang_thuong_mai_id"], ma_don_vi(db, d["don_vi_tinh"]) or "",
                                           d["qty"], goc=goc or None)["sl_goc"])
        except Exception:   # noqa: BLE001 — thiếu đường quy đổi: không đoán hệ số 1
            ra.append(0.0)
            continue
        ra.append(round(sl_goc * gia, 2))
    return ra


def _dong_bao_gia(db, version_id: int, lines: list[dict]) -> list[QuoteItem]:
    try:
        dong = chuan_dong(db, lines)
    except DonThuongMaiError as e:
        raise BaoGiaThuongMaiError(str(e).replace("Đơn thương mại", "Báo giá thương mại")
                                   .replace("Đơn phải", "Báo giá phải")
                                   .replace("ở dòng đơn", "ở dòng báo giá")) from None
    von = _gia_von_dong(db, dong)
    ra: list[QuoteItem] = []
    for i, (d, v) in enumerate(zip(dong, von), start=1):
        gia, qty, tien = d["unit_price_snapshot"], d["qty"], d["line_total"]
        vat = d["vat_pct_estimate"]
        gom_vat = tien * (100 + vat) // 100
        lai_pct = (tien - v) / v * 100 if v > 0 else 0.0
        ra.append(QuoteItem(
            quote_version_id=version_id, line_no=i, product_type="thuong_mai",
            product_name=d["description"], quantity=qty, unit=d["don_vi_tinh"],
            hang_thuong_mai_id=d["hang_thuong_mai_id"],
            unit_price=gia, selling_price=tien, discount_amount=gia * qty - tien,
            discount_percent=float(d["ck_pct"] or 0), gia_go_tay=True,
            vat_percent=vat, vat_amount=gom_vat - tien, final_amount=gom_vat,
            total_cost_snapshot=v, margin_percent=max(-999.99, min(999.99, round(lai_pct, 2))),
        ))
    return ra


class BaoGiaThuongMaiService:
    """Dựa trên `QuotationService` (mã báo giá, liên hệ mặc định của khách, cộng tổng, nhật ký)."""

    def __init__(self, qsvc) -> None:
        self.q = qsvc
        self.db = qsvc.quotations.db

    def _kiem_chung(self, customer_id: int | None, valid_until: date | None) -> None:
        from ...models.customer import Customer

        if tat(THUONG_MAI):
            raise BaoGiaThuongMaiNotFound("Bản cài này không dùng báo giá thương mại")
        if not customer_id or self.db.get(Customer, int(customer_id)) is None:
            raise BaoGiaThuongMaiError("Chọn khách hàng cho báo giá.")
        if valid_until and valid_until < date.today():
            raise BaoGiaThuongMaiError("Hạn hiệu lực không được ở quá khứ.")

    def _gan_khach(self, quote: Quote, customer_id: int, contact_id=...) -> None:
        """Khách, người phụ trách (= người phụ trách khách, thiếu thì người soạn), người liên hệ chính
        và địa chỉ giao mặc định của khách — cùng luật báo giá in ấn chép từ phiếu. `contact_id` có gửi
        (kể cả None = để trống) thì người liên hệ theo đúng người đó thay cho liên hệ chính."""
        from ...repositories.org_scope import chu_cua

        doi_khach = quote.customer_id != int(customer_id)
        quote.customer_id = int(customer_id)
        quote.salesperson_id = chu_cua(self.db, int(customer_id), quote.salesperson_id or quote.created_by)
        quote.customer_name_snapshot = self.q._customer_display_name(int(customer_id))
        if doi_khach:
            mac_dinh = self.q._customer_defaults(int(customer_id))
            quote.contact_name_snapshot = mac_dinh["contact_name"]
            quote.contact_phone_snapshot = mac_dinh["contact_phone"]
            quote.contact_title_snapshot = mac_dinh["contact_title"]
            quote.contact_email_snapshot = mac_dinh["contact_email"]
            quote.contact_id = mac_dinh["contact_id"]
            quote.delivery_address = mac_dinh["delivery_address"]
        # Gửi None mà chưa trỏ ai trong danh bạ thì GIỮ ảnh chụp: khách chưa có danh bạ, tên đang hiện
        # trên màn là liên hệ ở hồ sơ khách, xoá đi là lưu khác cái người dùng thấy.
        if contact_id is not ... and contact_id != quote.contact_id:
            self._gan_lien_he(quote, contact_id)

    def _gan_lien_he(self, quote: Quote, contact_id: int | None) -> None:
        """Chọn người liên hệ từ danh bạ khách: chụp tên, điện thoại, chức vụ, email lúc lập (sửa danh
        bạ sau này không đổi báo giá) và lưu `contact_id` để lọc theo người."""
        from ...repositories.customer_repo import CustomerRepository

        c = None
        if contact_id is not None:
            c = CustomerRepository(self.db).lien_he_cua(quote.customer_id, int(contact_id))
            if c is None:
                raise BaoGiaThuongMaiError("Người liên hệ không thuộc khách hàng này.")
            if not c.active and c.id != quote.contact_id:
                raise BaoGiaThuongMaiError(f"Người liên hệ {c.name} đã ngừng dùng.")
        quote.contact_id = c.id if c else None
        quote.contact_name_snapshot = c.name if c else None
        quote.contact_phone_snapshot = c.phone if c else None
        quote.contact_title_snapshot = c.title if c else None
        quote.contact_email_snapshot = c.email if c else None

    def tao(self, *, actor, customer_id: int, lines: list[dict], valid_until: date | None = None,
            terms_text: str | None = None, customer_note: str | None = None,
            internal_note: str | None = None, contact_id=..., delivery_address=...) -> Quote:
        self._kiem_chung(customer_id, valid_until)
        quote = Quote(
            quote_number=self.q.sequence.generate_code("quotation") if self.q.sequence else "BG26-0001",
            loai=LOAI_THUONG_MAI, status=STATUS_DRAFT, salesperson_id=actor.id, created_by=actor.id,
            valid_until=valid_until or (date.today() + timedelta(days=30)),
            terms_text=(terms_text or "").strip() or DEFAULT_TERMS_THUONG_MAI,
            customer_note=customer_note or None, internal_note=internal_note or None,
        )
        self._gan_khach(quote, customer_id, contact_id)
        if delivery_address is not ...:
            quote.delivery_address = (delivery_address or "").strip() or None
        self.db.add(quote)
        self.db.flush()
        version = QuoteVersion(quote_id=quote.id, version_number=1, status=VERSION_STATUS_DRAFT,
                               created_by=actor.id)
        self.db.add(version)
        self.db.flush()
        for it in _dong_bao_gia(self.db, version.id, lines):
            self.db.add(it)
        self.db.flush()
        self.db.refresh(version)
        self.q._cong_tong(version)
        quote.current_version_id = version.id
        self.q.audit.create(   # commit MỘT lần: báo giá + phiên bản + dòng + nhật ký
            actor_user_id=actor.id, action="create_quote", target=f"quote:{quote.id}",
            detail=f"Tạo báo giá thương mại {quote.quote_number} ({len(lines)} mặt hàng)",
        )
        return quote

    def sua(self, *, quote: Quote, actor, customer_id: int, lines: list[dict], valid_until: date | None,
            terms_text: str | None, customer_note: str | None, internal_note: str | None,
            contact_id=..., delivery_address=...) -> Quote:
        """Sửa trọn báo giá thương mại còn nháp: khách, dòng, hạn, điều khoản, ghi chú. Đã gửi khách thì
        khoá — muốn đổi giá thì huỷ và lập báo giá mới (không có phiên bản như báo giá in ấn)."""
        if not la_bao_gia_thuong_mai(quote):
            raise BaoGiaThuongMaiNotFound("Không tìm thấy báo giá thương mại")
        if quote.status != STATUS_DRAFT:
            raise BaoGiaThuongMaiError("Báo giá đã gửi khách, không sửa được nữa.")
        self._kiem_chung(customer_id, valid_until)
        self._gan_khach(quote, customer_id, contact_id)
        if delivery_address is not ...:
            quote.delivery_address = (delivery_address or "").strip() or None
        quote.valid_until = valid_until or quote.valid_until
        quote.terms_text = (terms_text or "").strip() or DEFAULT_TERMS_THUONG_MAI
        quote.customer_note = customer_note or None
        quote.internal_note = internal_note or None
        version = self.db.get(QuoteVersion, quote.current_version_id)
        moi = _dong_bao_gia(self.db, version.id, lines)
        for it in list(version.items):
            self.db.delete(it)
        self.db.flush()
        for it in moi:
            self.db.add(it)
        self.db.flush()
        self.db.refresh(version)
        self.q._cong_tong(version)
        self.q.audit.create(
            actor_user_id=actor.id, action="update_quote", target=f"quote:{quote.id}",
            detail=f"Sửa báo giá thương mại {quote.quote_number}",
        )
        return quote

    def don_song(self, quote_id: int) -> Order | None:
        return self.db.execute(
            select(Order).where(Order.quotation_id == quote_id, Order.status != DON_HUY)
            .order_by(Order.id.desc()).limit(1)
        ).scalars().first()

    def khung_don(self, quote: Quote) -> dict:
        """Dữ liệu điền sẵn trang Tạo đơn thương mại: khách + các dòng khách đồng ý (chốt một phần thì
        chỉ dòng khách lấy), giữ đúng đơn giá, CK, VAT đã báo."""
        from ..thanh_pham_khai_bao import ma_don_vi

        self.kiem_len_don(quote)
        version = self.db.get(QuoteVersion, quote.current_version_id)
        its = sorted(version.items, key=lambda x: x.line_no or 0)
        if any(i.accepted for i in its):
            its = [i for i in its if i.accepted]
        dong = []
        for it in its:
            pct = float(it.discount_percent or 0)
            dong.append({
                "hang_id": it.hang_thuong_mai_id, "dvt": ma_don_vi(self.db, it.unit) or it.unit,
                "qty": int(it.quantity), "don_gia": float(it.unit_price or 0),
                "vat_pct": int(round(float(it.vat_percent or 0))),
                "ck_pct": pct, "ck_tien": 0.0 if pct > 0 else float(it.discount_amount or 0),
            })
        nguoi = self.q.effective_contact(quote)   # đúng người màn báo giá đang hiện
        return {"contact_name": nguoi["name"], "contact_phone": nguoi["phone"],
                "quotation_id": quote.id, "quote_number": quote.quote_number,
                "customer_id": quote.customer_id, "customer_name": quote.customer_name_snapshot,
                "contact_id": quote.contact_id, "lines": dong}

    def kiem_len_don(self, quote: Quote | None) -> None:
        """Báo giá lên được đơn thương mại: đúng loại, khách đã đồng ý, còn hạn, chưa có đơn sống."""
        if quote is None or not la_bao_gia_thuong_mai(quote):
            raise BaoGiaThuongMaiNotFound("Không tìm thấy báo giá thương mại")
        if quote.status not in (STATUS_ACCEPTED, STATUS_CONVERTED_TO_ORDER):
            raise BaoGiaThuongMaiError("Báo giá chưa được khách đồng ý.")
        if quote.valid_until and quote.valid_until < date.today():
            raise BaoGiaThuongMaiError("Báo giá đã hết hạn.")
        da = self.don_song(quote.id)
        if da is not None:
            raise BaoGiaThuongMaiError(f"Báo giá {quote.quote_number} đã lên đơn {da.order_no}.")

    def ghi_len_don(self, quote: Quote, order: Order) -> None:
        """Gắn đơn vừa tạo với báo giá và chuyển báo giá sang "Đã lên đơn" (một báo giá một đơn). Gọi
        trong cùng lượt ghi của đơn, caller commit."""
        order.quotation_id = quote.id
        version = self.db.get(QuoteVersion, quote.current_version_id)
        order.quotation_version = version.version_number if version else 1
        quote.status = STATUS_CONVERTED_TO_ORDER
