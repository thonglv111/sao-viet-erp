"""Truy vấn của Phiếu giao hàng."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models.customer import Customer
from ..models.delivery import LG_DANG_CHUAN_BI, DeliveryRequest, DeliveryTrip
from ..models.duyet import DuyetLuot
from ..models.kho_hang import KhoHang
from ..models.phieu_giao_hang import (
    PGH_BI_TRA_LAI, PGH_CHO_DUYET, PGH_NHAP, PhieuGiaoHang, PhieuGiaoHangDong,
)
from ..models.stock_request import REQ_CANCELLED, REQ_DONE, REQ_REJECTED, StockRequest, StockRequestLine
from ..models.vat_lieu_kho import VatTuInAn
from ..models.thuong_mai import (
    LXTM_CHO_XUAT, LuotXuatThuongMai, LuotXuatThuongMaiDong,
)
from ..models.stock_lot import StockLot
from ..models.stock_voucher import VOUCHER_POSTED, StockVoucher, StockVoucherLine
from .document_sequence_repo import DocumentSequenceRepository


class PhieuGiaoHangRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, phieu_id: int, *, khoa: bool = False) -> PhieuGiaoHang | None:
        q = select(PhieuGiaoHang).where(PhieuGiaoHang.id == phieu_id)
        if khoa:
            q = q.with_for_update().execution_options(populate_existing=True)
        return self.db.execute(q).scalar_one_or_none()

    def theo_ids(self, ids, *, khoa: bool = False) -> dict[int, PhieuGiaoHang]:
        """`{id: phiếu kèm dòng}`; `khoa` là khóa dòng theo thứ tự id để hai người không khóa chéo nhau."""
        q = (select(PhieuGiaoHang).options(selectinload(PhieuGiaoHang.dong))
             .where(PhieuGiaoHang.id.in_(list(ids))).order_by(PhieuGiaoHang.id))
        if khoa:
            q = q.with_for_update().execution_options(populate_existing=True)
        return {p.id: p for p in self.db.execute(q).scalars()}

    def cho_duyet_chua_co_luot(self, loai: str) -> list[tuple[int, int | None]]:
        dang_chay = select(DuyetLuot.ban_ghi_id).where(DuyetLuot.loai == loai, DuyetLuot.trang_thai == "running")
        q = (select(PhieuGiaoHang.id, PhieuGiaoHang.nguoi_xac_nhan_id)
             .where(PhieuGiaoHang.trang_thai == PGH_CHO_DUYET, PhieuGiaoHang.id.not_in(dang_chay))
             .order_by(PhieuGiaoHang.id))
        return [(i, u) for i, u in self.db.execute(q)]

    def khoa_khach(self, customer_id: int | None) -> None:
        """Hai người xác nhận phiếu của cùng khách xếp hàng ở đây, người sau kiểm số khi người trước
        đã chốt."""
        if customer_id:
            self.db.execute(select(Customer.id).where(Customer.id == customer_id).with_for_update())

    def khoa_kho(self, kho_id: int | None) -> None:
        """Hai khách lấy cùng mặt hàng trong một kho cũng phải xếp hàng. Thứ tự khóa luôn là
        khách → phiếu → kho, không thì hai lượt gửi khóa chéo nhau."""
        if kho_id:
            self.db.execute(select(KhoHang.id).where(KhoHang.id == kho_id).with_for_update())

    def ten_khach(self, ids) -> dict[int, str]:
        ids = {int(i) for i in ids if i is not None}
        if not ids:
            return {}
        return dict(self.db.execute(select(Customer.id, Customer.name).where(Customer.id.in_(ids))).all())

    def khach_theo_id(self, ids) -> dict[int, Customer]:
        ids = {int(i) for i in ids if i is not None}
        if not ids:
            return {}
        return {k.id: k for k in self.db.execute(select(Customer).where(Customer.id.in_(ids))).scalars()}

    def ma_mat_hang(self, ids) -> dict[int, str]:
        ids = {int(i) for i in ids if i is not None}
        if not ids:
            return {}
        return dict(self.db.execute(select(VatTuInAn.id, VatTuInAn.ma).where(VatTuInAn.id.in_(ids))).all())

    def kho_thuong_mai(self) -> list[tuple[int, str]]:
        cau = (select(KhoHang.id, KhoHang.ten)
               .where(KhoHang.la_kho_thuong_mai.is_(True), KhoHang.active.is_(True)).order_by(KhoHang.ten))
        return [(i, ten) for i, ten in self.db.execute(cau).all()]

    def cap_ma(self) -> str:
        return DocumentSequenceRepository(self.db).cap_ma(
            "phieu_giao_hang", date.today().year, PhieuGiaoHang.ma, "PGH")

    def dong_cho_duyet(self) -> list[tuple[int, int, int, int | None]]:
        """`[(order_id, dòng đơn đầu cụm, số, kho_id)]` của mọi phiếu đang chờ duyệt — phần đang giữ hàng."""
        return [tuple(r) for r in self.db.execute(
            select(PhieuGiaoHangDong.order_id, PhieuGiaoHangDong.order_line_id,
                   PhieuGiaoHangDong.so_luong, PhieuGiaoHang.kho_id)
            .join(PhieuGiaoHang, PhieuGiaoHang.id == PhieuGiaoHangDong.phieu_id)
            .where(PhieuGiaoHang.trang_thai == PGH_CHO_DUYET)).all()]

    def _ma_cua_don(self, order_id: int, *dieu_kien) -> list[str]:
        return list(self.db.execute(
            select(PhieuGiaoHang.ma).join(PhieuGiaoHangDong)
            .where(PhieuGiaoHangDong.order_id == order_id, *dieu_kien)
            .distinct().order_by(PhieuGiaoHang.ma)).scalars())

    def ma_phieu_cua_don(self, order_id: int) -> list[str]:
        """Mọi phiếu (kể cả đã hủy) có dòng trỏ vào đơn."""
        return self._ma_cua_don(order_id)

    def ma_phieu_chua_gui_cua_don(self, order_id: int) -> list[str]:
        return self._ma_cua_don(
            order_id, PhieuGiaoHang.trang_thai.in_((PGH_NHAP, PGH_CHO_DUYET, PGH_BI_TRA_LAI)))

    def yeu_cau_xuat_con_song(self, phieu_id: int) -> list[StockRequest]:
        return list(self.db.execute(
            select(StockRequest).where(
                StockRequest.phieu_giao_hang_id == phieu_id, StockRequest.loai == "XUAT",
                StockRequest.trang_thai.notin_([REQ_CANCELLED, REQ_REJECTED]))
            .order_by(StockRequest.id)).scalars())

    def phieu_cua_de_nghi(self, request_id: int) -> tuple[int, int | None] | None:
        """`(id phiếu, id khách)` của một đề nghị kho, đọc không nạp đề nghị."""
        r = self.db.execute(
            select(PhieuGiaoHang.id, PhieuGiaoHang.customer_id)
            .join(StockRequest, StockRequest.phieu_giao_hang_id == PhieuGiaoHang.id)
            .where(StockRequest.id == request_id)).first()
        return (r[0], r[1]) if r else None

    def phieu_dang_cho_nhap(self, order_id: int) -> list[PhieuGiaoHang]:
        """Phiếu có dòng của đơn `order_id` đang nằm trong đề nghị nhập lại mà kho chưa xong."""
        q = (select(StockRequest.phieu_giao_hang_id)
             .join(StockRequestLine, StockRequestLine.request_id == StockRequest.id)
             .join(PhieuGiaoHangDong, PhieuGiaoHangDong.id == StockRequestLine.phieu_giao_hang_dong_id)
             .where(PhieuGiaoHangDong.order_id == order_id, StockRequest.loai == "NHAP",
                    StockRequest.trang_thai.notin_((REQ_DONE, REQ_CANCELLED, REQ_REJECTED))))
        return list(self.db.execute(
            select(PhieuGiaoHang).where(PhieuGiaoHang.id.in_(q)).order_by(PhieuGiaoHang.id)).scalars())

    def de_nghi_cua_phieu(self, phieu_id: int) -> list[StockRequest]:
        """Mọi đề nghị kho của phiếu (xuất và nhập trả), kể cả đã hủy: phần đã xuất vẫn là đã xuất."""
        return list(self.db.execute(
            select(StockRequest).where(
                StockRequest.phieu_giao_hang_id == phieu_id, StockRequest.trang_thai != REQ_REJECTED)
            .options(selectinload(StockRequest.lines)).order_by(StockRequest.id)).scalars())

    def lo_da_xuat(self, dong_ids) -> dict[int, list[tuple[StockLot, float, float]]]:
        """`{dòng đề nghị: [(lô, số theo ĐVT dòng, số gốc)]}` từ các phiếu XUẤT đã ghi sổ, theo thứ tự ghi."""
        ra: dict[int, list[tuple[StockLot, float, float]]] = {}
        for ln, lo in self.db.execute(
            select(StockVoucherLine, StockLot)
            .join(StockVoucher, StockVoucher.id == StockVoucherLine.voucher_id)
            .join(StockLot, StockLot.id == StockVoucherLine.lot_id)
            .where(StockVoucherLine.request_line_id.in_(list(dong_ids)),
                   StockVoucher.trang_thai == VOUCHER_POSTED)
            .order_by(StockVoucher.id, StockVoucherLine.id)
        ).all():
            ra.setdefault(ln.request_line_id, []).append(
                (lo, float(ln.so_luong or 0), float(ln.sl_goc or ln.so_luong or 0)))
        return ra

    def ma_phieu_dang_cho_kho_cua_don(self, order_id: int) -> list[str]:
        """Phiếu đã gửi kho mà phần của đơn này còn chờ xuất."""
        sx = (select(PhieuGiaoHang.ma)
              .join(DeliveryTrip, DeliveryTrip.phieu_giao_hang_id == PhieuGiaoHang.id)
              .join(DeliveryRequest, DeliveryRequest.id == DeliveryTrip.request_id)
              .where(DeliveryRequest.order_id == order_id, DeliveryTrip.trang_thai == LG_DANG_CHUAN_BI))
        tm = (select(PhieuGiaoHang.ma)
              .join(LuotXuatThuongMai, LuotXuatThuongMai.phieu_giao_hang_id == PhieuGiaoHang.id)
              .where(LuotXuatThuongMai.order_id == order_id, LuotXuatThuongMai.trang_thai == LXTM_CHO_XUAT))
        return sorted({*self.db.execute(sx).scalars(), *self.db.execute(tm).scalars()})

    def tm_dong_cho_xuat(self, kho_id: int, hang_ids) -> list[StockRequestLine]:
        """Dòng đề nghị kho của các lượt thương mại đang chờ xuất ở một kho."""
        return list(self.db.execute(
            select(StockRequestLine)
            .join(LuotXuatThuongMaiDong, LuotXuatThuongMaiDong.stock_request_line_id == StockRequestLine.id)
            .join(LuotXuatThuongMai, LuotXuatThuongMai.id == LuotXuatThuongMaiDong.luot_id)
            .where(LuotXuatThuongMai.kho_id == kho_id, LuotXuatThuongMai.trang_thai == LXTM_CHO_XUAT,
                   StockRequestLine.hang_id.in_(list(hang_ids)))).scalars())

    def luot_thuong_mai(self, phieu_id: int) -> list[LuotXuatThuongMai]:
        return list(self.db.execute(
            select(LuotXuatThuongMai).where(LuotXuatThuongMai.phieu_giao_hang_id == phieu_id)).scalars())
