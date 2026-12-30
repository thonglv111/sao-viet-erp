"""Truy vấn của lượt xuất đơn thương mại — chỉ In Hà Phương (docs/design-hang-thuong-mai-ha-phuong.md)."""
from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models.accounting import SALES_INVOICE_ISSUED, SalesInvoice, SalesInvoiceLine
from ..models.stock_lot import StockLot
from ..models.stock_voucher import VOUCHER_POSTED, VOUCHER_XUAT, StockVoucher, StockVoucherLine
from ..models.thuong_mai import LXTM_DA_XUAT, LXTM_HUY, LuotXuatThuongMai, LuotXuatThuongMaiDong


class ThuongMaiRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def luot_cua_don(self, order_id: int, *, chi_da_xuat: bool = False) -> list[LuotXuatThuongMai]:
        q = self.db.query(LuotXuatThuongMai).filter(LuotXuatThuongMai.order_id == order_id)
        if chi_da_xuat:
            q = q.filter(LuotXuatThuongMai.trang_thai == LXTM_DA_XUAT).order_by(
                LuotXuatThuongMai.xuat_luc, LuotXuatThuongMai.id)
        else:
            q = q.order_by(LuotXuatThuongMai.id)
        return q.all()

    def dem_luot(self, order_id: int) -> int:
        return int(self.db.query(func.count(LuotXuatThuongMai.id))
                   .filter(LuotXuatThuongMai.order_id == order_id).scalar() or 0)

    def da_dung_theo_dong(self, order_id: int) -> dict[int, int]:
        return self.da_dung_theo_dong_nhieu_don([order_id])

    def da_dung_theo_dong_nhieu_don(self, order_ids) -> dict[int, int]:
        """SL đã xuất hoặc đang chờ xuất của từng dòng đơn (lượt huỷ không tính). Lượt đã xuất tính SL
        THỰC xuất, lượt chờ tính SL đã xin."""
        rows = (
            self.db.query(LuotXuatThuongMaiDong.order_line_id, LuotXuatThuongMai.trang_thai,
                          LuotXuatThuongMaiDong.qty, LuotXuatThuongMaiDong.qty_thuc)
            .join(LuotXuatThuongMai, LuotXuatThuongMai.id == LuotXuatThuongMaiDong.luot_id)
            .filter(LuotXuatThuongMai.order_id.in_(list(order_ids)), LuotXuatThuongMai.trang_thai != LXTM_HUY)
            .all()
        )
        ra: dict[int, int] = {}
        for ol_id, tt, qty, thuc in rows:
            so = (thuc or 0) if tt == LXTM_DA_XUAT else (qty or 0)
            ra[ol_id] = ra.get(ol_id, 0) + int(so)
        return ra

    def da_xuat_theo_dong(self, order_ids: list[int]) -> dict[int, int]:
        """SL THỰC đã xuất của từng dòng đơn (chỉ lượt `da_xuat`) — "đã giao" của đơn thương mại."""
        if not order_ids:
            return {}
        rows = (
            self.db.query(LuotXuatThuongMaiDong.order_line_id,
                          func.coalesce(func.sum(LuotXuatThuongMaiDong.qty_thuc), 0))
            .join(LuotXuatThuongMai, LuotXuatThuongMai.id == LuotXuatThuongMaiDong.luot_id)
            .filter(LuotXuatThuongMai.order_id.in_(order_ids), LuotXuatThuongMai.trang_thai == LXTM_DA_XUAT)
            .group_by(LuotXuatThuongMaiDong.order_line_id)
            .all()
        )
        return {int(a): int(b or 0) for a, b in rows}

    def gia_von_theo_dong_yeu_cau(self, request_id: int) -> dict[int, int]:
        """{dòng yêu cầu: Σ (SL gốc xuất × đơn giá nhập của lô)} qua các phiếu XUẤT đã ghi sổ."""
        rows = (
            self.db.query(StockVoucherLine.request_line_id,
                          func.sum(StockVoucherLine.sl_goc * func.coalesce(StockLot.don_gia_nhap, 0)))
            .join(StockVoucher, StockVoucher.id == StockVoucherLine.voucher_id)
            .join(StockLot, StockLot.id == StockVoucherLine.lot_id)
            .filter(StockVoucher.request_id == request_id, StockVoucher.loai == VOUCHER_XUAT,
                    StockVoucher.trang_thai == VOUCHER_POSTED)
            .group_by(StockVoucherLine.request_line_id)
            .all()
        )
        return {int(a): int(round(float(b or 0))) for a, b in rows}

    def tong_gia_von_dong_don(self, order_line_id: int) -> int | None:
        tong = (self.db.query(func.sum(LuotXuatThuongMaiDong.gia_von))
                .join(LuotXuatThuongMai, LuotXuatThuongMai.id == LuotXuatThuongMaiDong.luot_id)
                .filter(LuotXuatThuongMaiDong.order_line_id == order_line_id,
                        LuotXuatThuongMai.trang_thai == LXTM_DA_XUAT).scalar())
        return int(tong) if tong is not None else None

    def hoa_don_da_ghi_theo_luot(self, order_id: int) -> dict[int, int]:
        """{lượt xuất: Σ tiền hoá đơn còn hiệu lực đã ghi theo lượt đó}."""
        rows = (
            self.db.query(SalesInvoiceLine.luot_xuat_tm_id, func.sum(SalesInvoiceLine.thanh_tien))
            .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.sales_invoice_id)
            .filter(SalesInvoiceLine.order_id == order_id, SalesInvoice.status == SALES_INVOICE_ISSUED,
                    SalesInvoiceLine.luot_xuat_tm_id.isnot(None))
            .group_by(SalesInvoiceLine.luot_xuat_tm_id)
            .all()
        )
        return {int(a): int(b or 0) for a, b in rows}

    # --- Dự kiến Xuất hàng + Thanh toán của đơn nháp (14/11/2026) ---
    def du_kien(self, order_id: int):
        from ..models.thuong_mai import DuKienDonThuongMai

        return self.db.query(DuKienDonThuongMai).filter(DuKienDonThuongMai.order_id == order_id).first()

    def them_du_kien(self, order_id: int):
        from ..models.thuong_mai import DuKienDonThuongMai

        dk = DuKienDonThuongMai(order_id=order_id)
        self.db.add(dk)
        return dk

    def ten_du_kien(self, dk) -> dict:
        """Tên hiện cho người xem của các ô id trong một dòng dự kiến."""
        from ..models.accounting import CompanyBankAccount
        from ..models.giao_hang_hp import DonViVanChuyen, XeGiaoHang
        from ..models.kho_hang import KhoHang
        from ..models.user import User

        def lay(model, i):
            return self.db.get(model, i) if i else None

        kho, ng, xe, dv, tk = (lay(KhoHang, dk.kho_id), lay(User, dk.nguoi_giao_id), lay(XeGiaoHang, dk.xe_id),
                               lay(DonViVanChuyen, dk.don_vi_vc_id), lay(CompanyBankAccount, dk.company_bank_account_id))
        return {"kho_ten": kho.ten if kho else None, "nguoi_giao_ten": ng.name if ng else None,
                "xe_ten": f"{xe.ma} {xe.ten}" if xe else None, "don_vi_vc_ten": dv.ten if dv else None,
                "tai_khoan_ten": f"{tk.account_number} {tk.bank_name}" if tk else None}

    # ---- Nhập / xuất Excel dòng đơn thương mại (16/11/2026) ----
    def hang_thuong_mai_theo_ma(self, mas: list[str]) -> dict:
        """Mặt hàng thương mại theo mã (so không phân biệt hoa thường), khoá = mã viết thường."""
        from ..models.vat_lieu_kho import VatTuInAn

        ds = [m.strip().lower() for m in mas if m and m.strip()]
        if not ds:
            return {}
        rows = (self.db.query(VatTuInAn)
                .filter(VatTuInAn.la_hang_thuong_mai.is_(True), func.lower(VatTuInAn.ma).in_(ds)).all())
        return {(h.ma or "").strip().lower(): h for h in rows}

    def hang_theo_id(self, ids: list[int]) -> dict:
        from ..models.vat_lieu_kho import VatTuInAn

        if not ids:
            return {}
        return {h.id: h for h in self.db.query(VatTuInAn).filter(VatTuInAn.id.in_(ids)).all()}

    def don_vi_ma_ten(self) -> list[tuple[str, str]]:
        """(mã, tên) của mọi đơn vị trong danh mục Đơn vị."""
        from ..models.don_vi_do import DonViDo

        return [(m or "", t or "") for m, t in self.db.query(DonViDo.ma, DonViDo.ten).all()]

    def hang_thuong_mai_dang_ban(self) -> list:
        """Mọi mặt hàng thương mại còn bán, theo mã (trang Danh mục hàng của file mẫu Excel)."""
        from ..models.vat_lieu_kho import VatTuInAn

        return (self.db.query(VatTuInAn)
                .filter(VatTuInAn.la_hang_thuong_mai.is_(True), VatTuInAn.active.is_(True))
                .order_by(VatTuInAn.ma).all())
