"""Truy vấn ĐỌC của phiếu giao hàng: danh sách, số tổng hợp để ra trạng thái, sổ kho, lượt của phiếu."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

from sqlalchemy import and_, case, exists, false, func, not_, or_, select
from sqlalchemy.orm import Session, aliased, selectinload

from ..models.accounting import DONG_CT_HANG, TRANG_THAI_SINH_NO, SalesInvoice, SalesInvoiceLine
from ..models.customer import Customer
from ..models.delivery import (
    LG_DA_HUY, LG_DA_TRA_HANG, LG_GIAO_THIEU, LG_THANH_CONG, LG_THAT_BAI, DeliveryTrip, DeliveryTripLine,
)
from ..models.kho_hang import KhoHang
from ..models.order import Order, OrderLine
from ..models.phieu_giao_hang import (
    PGH_DA_GUI_KHO, PGH_DA_HUY, PGH_NHAP, PhieuGiaoHang, PhieuGiaoHangDong,
)
from ..models.stock_request import REQ_CANCELLED, REQ_REJECTED, StockRequest, StockRequestLine, REQ_DONE
from ..models.stock_lot import StockLot
from ..models.stock_voucher import VOUCHER_POSTED, StockVoucher, StockVoucherLine
from ..models.thuong_mai import LXTM_CHO_XUAT, LXTM_DA_XUAT, LuotXuatThuongMai, LuotXuatThuongMaiDong
from ..models.user import User
from .hoa_don_ban_repo import LOAI_TINH_TRAN

#: Trạng thái hiện trên màn. Sau khi gửi kho thì tính từ số kho và hóa đơn, không lưu.
CHO_KHO = "cho_kho"
XUAT_MOT_PHAN = "xuat_mot_phan"
CHO_HOA_DON = "cho_hoa_don"
HOA_DON_MOT_PHAN = "hoa_don_mot_phan"
HOAN_THANH = "hoan_thanh"
DA_TRA_HANG = "da_tra_hang"

#: Chuyến đã chốt số khách nhận / chuyến không còn chờ gì.
_CHOT = (LG_THANH_CONG, LG_GIAO_THIEU)
_XONG = (LG_THANH_CONG, LG_GIAO_THIEU, LG_THAT_BAI, LG_DA_TRA_HANG, LG_DA_HUY)


def _cac_so():
    """Năm số của một phiếu, là biểu thức tương quan theo `PhieuGiaoHang.id`."""
    p = PhieuGiaoHang.id
    cho_xuat = or_(
        exists(select(DeliveryTrip.id).where(
            DeliveryTrip.phieu_giao_hang_id == p, DeliveryTrip.trang_thai.notin_(_XONG))),
        exists(select(LuotXuatThuongMai.id).where(
            LuotXuatThuongMai.phieu_giao_hang_id == p, LuotXuatThuongMai.trang_thai == LXTM_CHO_XUAT)))
    da_giao = (
        func.coalesce(
            select(func.sum(DeliveryTripLine.qty_giao))
            .join(DeliveryTrip, DeliveryTrip.id == DeliveryTripLine.trip_id)
            .where(DeliveryTrip.phieu_giao_hang_id == p, DeliveryTrip.trang_thai.in_(_CHOT))
            .correlate(PhieuGiaoHang).scalar_subquery(), 0)
        + func.coalesce(
            select(func.sum(LuotXuatThuongMaiDong.qty_thuc))
            .join(LuotXuatThuongMai, LuotXuatThuongMai.id == LuotXuatThuongMaiDong.luot_id)
            .where(LuotXuatThuongMai.phieu_giao_hang_id == p, LuotXuatThuongMai.trang_thai == LXTM_DA_XUAT)
            .correlate(PhieuGiaoHang).scalar_subquery(), 0))

    def dong_kho(loai, *them):
        return exists(
            select(StockRequestLine.id).join(StockRequest, StockRequest.id == StockRequestLine.request_id)
            .where(StockRequest.phieu_giao_hang_id == p, StockRequest.loai == loai, *them)
            .correlate(PhieuGiaoHang))

    da_ra = or_(da_giao > 0, dong_kho("XUAT", StockRequestLine.sl_da_ung > 0))
    # Hàng khách trả đang chờ kho nhập không còn là phần lập được hóa đơn (cùng luật `tra_cho_kho`).
    da_giao = da_giao - _cho_nhap_lai(p)
    da_ghi = func.coalesce(
        select(func.sum(SalesInvoiceLine.qty))
        .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.sales_invoice_id)
        .where(*_dong_hoa_don(p))
        .correlate(PhieuGiaoHang).scalar_subquery(), 0)
    # Kho xuất thiếu: có dòng ra ít hơn số xin. Đề nghị bị hủy mà chưa ra gì thì không tính.
    r2 = aliased(StockRequestLine)
    thieu = dong_kho(
        "XUAT", StockRequest.trang_thai != REQ_REJECTED, StockRequestLine.sl_da_ung < StockRequestLine.sl_duyet,
        or_(StockRequest.trang_thai != REQ_CANCELLED,
            exists(select(r2.id).where(r2.request_id == StockRequest.id, r2.sl_da_ung > 0))
            .correlate(StockRequest)))
    co_tra = dong_kho("NHAP", StockRequestLine.sl_da_ung > 0)
    return cho_xuat, da_ra, da_giao, da_ghi, thieu, co_tra


def _cho_nhap_lai(p):
    """Số đang chờ kho nhập lại của phiếu `p`, theo đơn vị DÒNG ĐƠN như `da_giao`: một dòng phiếu là
    một cụm bán (ruột + bìa) nên nhân với số dòng đơn của cụm (cùng cách gom của `cum_ban`)."""
    muc = func.coalesce(StockRequestLine.sl_chot_thuc_xuat, StockRequestLine.sl_duyet)
    con = case((muc > StockRequestLine.sl_da_ung, muc - StockRequestLine.sl_da_ung), else_=0)
    dau, cung = aliased(OrderLine), aliased(OrderLine)
    so_dong_cum = (
        select(func.count(cung.id))
        .select_from(dau).join(cung, cung.order_id == dau.order_id)
        .where(dau.id == PhieuGiaoHangDong.order_line_id,
               or_(cung.id == dau.id,
                   and_(func.trim(dau.nhom) != "", func.lower(func.trim(cung.nhom)) == func.lower(func.trim(dau.nhom)),
                        cung.qty == dau.qty)))
        .correlate(PhieuGiaoHangDong).scalar_subquery())
    return func.coalesce(
        select(func.sum(con * so_dong_cum))
        .select_from(StockRequestLine)
        .join(StockRequest, StockRequest.id == StockRequestLine.request_id)
        .join(PhieuGiaoHangDong, PhieuGiaoHangDong.id == StockRequestLine.phieu_giao_hang_dong_id)
        .where(StockRequest.phieu_giao_hang_id == p, StockRequest.loai == "NHAP",
               StockRequest.trang_thai.notin_((REQ_DONE, REQ_CANCELLED, REQ_REJECTED)))
        .correlate(PhieuGiaoHang).scalar_subquery(), 0)


def _dong_hoa_don(phieu) -> tuple:
    """Điều kiện: dòng hàng của hóa đơn còn hiệu lực, thuộc các lần giao của `phieu` (id hoặc cột)."""
    trip = select(DeliveryTrip.id).where(DeliveryTrip.phieu_giao_hang_id == phieu)
    luot = select(LuotXuatThuongMai.id).where(LuotXuatThuongMai.phieu_giao_hang_id == phieu)
    if not isinstance(phieu, int):
        trip, luot = trip.correlate(PhieuGiaoHang), luot.correlate(PhieuGiaoHang)
    return (SalesInvoice.status == TRANG_THAI_SINH_NO, SalesInvoice.loai.in_(LOAI_TINH_TRAN),
            SalesInvoiceLine.kind == DONG_CT_HANG,
            or_(SalesInvoiceLine.delivery_trip_id.in_(trip), SalesInvoiceLine.luot_xuat_tm_id.in_(luot)))


def _sql_trang_thai():
    """CÙNG luật với `trang_thai_hien` ở service; test so hai bên trên đủ mười trạng thái."""
    cho_xuat, da_ra, da_giao, da_ghi, _thieu, _tra = _cac_so()
    return case(
        (PhieuGiaoHang.trang_thai != PGH_DA_GUI_KHO, PhieuGiaoHang.trang_thai),
        (and_(cho_xuat, da_ra), XUAT_MOT_PHAN),
        (cho_xuat, CHO_KHO),
        (da_giao <= 0, DA_TRA_HANG),
        (da_ghi <= 0, CHO_HOA_DON),
        (da_ghi >= da_giao, HOAN_THANH),
        else_=HOA_DON_MOT_PHAN)


#: Thứ tự việc đi qua, dùng khi sắp theo cột Trạng thái.
THU_TU_TT = (PGH_NHAP, "cho_duyet", "bi_tra_lai", CHO_KHO, XUAT_MOT_PHAN, CHO_HOA_DON, HOA_DON_MOT_PHAN,
             HOAN_THANH, DA_TRA_HANG, PGH_DA_HUY)


@dataclass(frozen=True)
class LocPhieu:
    hom_nay: date
    q: str | None = None
    khach_id: int | None = None
    kho_id: int | None = None
    nguoi_lap_id: int | None = None
    tu: date | None = None
    den: date | None = None
    trang_thai: str | None = None
    da_huy: bool = False
    tab: str | None = None
    #: Cột đang sắp: "ma", "trang_thai", "ngay_giao", "tam_tinh" (tạm tính sắp ở service, không ở SQL).
    sap_xep: str | None = None
    chieu: str = "asc"
    #: Chỉ các phiếu này (đã tick để xuất Excel).
    ids: tuple[int, ...] | None = None


class PhieuGiaoHangDocRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _dieu_kien(self, loc: LocPhieu, *, nguoi_xem: int, dk_don) -> list:
        """`dk_don` = điều kiện phạm vi trên `Order` (None = thấy hết)."""
        dk: list = []
        if dk_don is not None:
            don_khuat = exists(
                select(PhieuGiaoHangDong.id).join(Order, Order.id == PhieuGiaoHangDong.order_id)
                .where(PhieuGiaoHangDong.phieu_id == PhieuGiaoHang.id,
                       not_(func.coalesce(dk_don, false())))
                .correlate(PhieuGiaoHang))
            dk.append(or_(PhieuGiaoHang.nguoi_lap_id == nguoi_xem, ~don_khuat))
        if loc.ids is not None:
            dk.append(PhieuGiaoHang.id.in_(loc.ids))
        q = (loc.q or "").strip()
        if q:
            mau = f"%{q}%"
            yeu_cau = select(StockRequest.id).where(StockRequest.phieu_giao_hang_id == PhieuGiaoHang.id)
            dk.append(or_(
                PhieuGiaoHang.ma.ilike(mau),
                # Số yêu cầu kho và số phiếu kho đã ghi của phiếu — truy ngược từ màn kho.
                exists(yeu_cau.where(StockRequest.ma.ilike(mau)).correlate(PhieuGiaoHang)),
                exists(select(StockVoucher.id).where(
                    StockVoucher.trang_thai == VOUCHER_POSTED, StockVoucher.ma.ilike(mau),
                    StockVoucher.request_id.in_(yeu_cau.correlate(PhieuGiaoHang))).correlate(PhieuGiaoHang)),
                exists(select(Customer.id).where(
                    Customer.id == PhieuGiaoHang.customer_id, Customer.name.ilike(mau))),
                exists(select(PhieuGiaoHangDong.id).join(Order, Order.id == PhieuGiaoHangDong.order_id)
                       .where(PhieuGiaoHangDong.phieu_id == PhieuGiaoHang.id, Order.order_no.ilike(mau))
                       .correlate(PhieuGiaoHang))))
        if loc.khach_id:
            dk.append(PhieuGiaoHang.customer_id == loc.khach_id)
        if loc.kho_id:
            dk.append(PhieuGiaoHang.kho_id == loc.kho_id)
        if loc.nguoi_lap_id:
            dk.append(PhieuGiaoHang.nguoi_lap_id == loc.nguoi_lap_id)
        if loc.tu:
            dk.append(PhieuGiaoHang.ngay_giao >= loc.tu)
        if loc.den:
            dk.append(PhieuGiaoHang.ngay_giao <= loc.den)
        if loc.trang_thai:
            dk.append(_sql_trang_thai() == loc.trang_thai)
        if not loc.da_huy and loc.trang_thai != PGH_DA_HUY:
            dk.append(PhieuGiaoHang.trang_thai != PGH_DA_HUY)
        if loc.tab == "hom_nay":
            dk.append(PhieuGiaoHang.ngay_giao == loc.hom_nay)
        elif loc.tab == "cho_hoa_don":
            dk.append(_sql_trang_thai() == CHO_HOA_DON)
        elif loc.tab == "nhap":
            dk.append(PhieuGiaoHang.trang_thai == PGH_NHAP)
        return dk

    def phieu_cua_don(self, order_id: int) -> list[int]:
        return list(self.db.execute(
            select(PhieuGiaoHangDong.phieu_id).where(PhieuGiaoHangDong.order_id == order_id).distinct()).scalars())

    def dem(self, loc: LocPhieu, *, nguoi_xem: int, dk_don) -> int:
        return int(self.db.scalar(
            select(func.count(PhieuGiaoHang.id))
            .where(*self._dieu_kien(loc, nguoi_xem=nguoi_xem, dk_don=dk_don))) or 0)

    def dem_tab(self, loc: LocPhieu, *, nguoi_xem: int, dk_don) -> dict[str, int]:
        return {ten: self.dem(replace(loc, tab=None if ten == "tat_ca" else ten),
                              nguoi_xem=nguoi_xem, dk_don=dk_don)
                for ten in ("tat_ca", "hom_nay", "cho_hoa_don", "nhap")}

    def tim(self, loc: LocPhieu, *, nguoi_xem: int, dk_don, bo: int = 0, lay: int | None = None) -> list:
        """Hàng `(phiếu, cho_xuat, da_ra, da_giao, da_ghi, giao_thieu, co_hang_tra)`; phiếu trong ngày
        và phiếu chờ hóa đơn đứng trên."""
        cau = (select(PhieuGiaoHang, *_cac_so())
               .where(*self._dieu_kien(loc, nguoi_xem=nguoi_xem, dk_don=dk_don))
               .order_by(*self._thu_tu(loc))
               .offset(bo))
        if lay is not None:
            cau = cau.limit(lay)
        return self.db.execute(cau).all()

    def _thu_tu(self, loc: LocPhieu) -> list:
        if loc.sap_xep == "ma":
            # Số phiếu dài thêm chữ số khi vượt 9999 nên so độ dài trước.
            cot = [func.length(PhieuGiaoHang.ma), PhieuGiaoHang.ma]
        elif loc.sap_xep == "ngay_giao":
            cot = [PhieuGiaoHang.ngay_giao]
        elif loc.sap_xep == "trang_thai":
            cot = [case(*((_sql_trang_thai() == tt, i) for i, tt in enumerate(THU_TU_TT)), else_=len(THU_TU_TT))]
        else:
            tren = case((or_(PhieuGiaoHang.ngay_giao == loc.hom_nay, _sql_trang_thai() == CHO_HOA_DON), 0),
                        else_=1)
            return [tren, PhieuGiaoHang.ngay_giao.desc(), PhieuGiaoHang.id.desc()]
        giam = loc.chieu == "desc"
        return [*(c.desc() if giam else c.asc() for c in cot), PhieuGiaoHang.id.desc()]

    def so_cua(self, phieu_id: int) -> tuple:
        """`(cho_xuat, da_ra, da_giao, da_ghi, giao_thieu, co_hang_tra)` của một phiếu."""
        return tuple(self.db.execute(select(*_cac_so()).where(PhieuGiaoHang.id == phieu_id)).one())

    def bo_loc(self, *, nguoi_xem: int, dk_don) -> dict[str, list[tuple[int, str]]]:
        """Khách, kho, người lập đang có phiếu trong phạm vi người xem (kể cả phiếu đã hủy)."""
        dk = self._dieu_kien(LocPhieu(hom_nay=date.min, da_huy=True), nguoi_xem=nguoi_xem, dk_don=dk_don)
        ra = {}
        for khoa, model, cot, noi in (
                ("khach", Customer, Customer.name, PhieuGiaoHang.customer_id),
                ("kho", KhoHang, KhoHang.ten, PhieuGiaoHang.kho_id),
                ("nguoi_lap", User, User.name, PhieuGiaoHang.nguoi_lap_id)):
            ra[khoa] = self.db.execute(
                select(model.id, cot).join(PhieuGiaoHang, noi == model.id).where(*dk)
                .distinct().order_by(cot)).all()
        return ra

    def dong_hoa_don(self, phieu_id: int) -> list:
        """`(id hóa đơn, mã, order_id, order_line_id, số lượng)` đã ghi cho các lần giao của phiếu."""
        return self.db.execute(
            select(SalesInvoice.id, SalesInvoice.ma, SalesInvoiceLine.order_id,
                   SalesInvoiceLine.order_line_id, func.coalesce(func.sum(SalesInvoiceLine.qty), 0),
                   func.coalesce(func.sum(SalesInvoiceLine.thanh_tien), 0))
            .join(SalesInvoiceLine, SalesInvoiceLine.sales_invoice_id == SalesInvoice.id)
            .where(*_dong_hoa_don(phieu_id))
            .group_by(SalesInvoice.id, SalesInvoice.ma, SalesInvoiceLine.order_id, SalesInvoiceLine.order_line_id)
            .order_by(SalesInvoice.id)).all()

    def hoa_don(self, ids) -> list:
        return list(self.db.execute(
            select(SalesInvoice).options(selectinload(SalesInvoice.parts))
            .where(SalesInvoice.id.in_(list(ids)))).scalars()) if ids else []

    # --- nạp theo lô cho một trang ------------------------------------------------------------

    def dong_va_don(self, phieu_ids) -> list:
        """`(phieu_id, order_id, order_line_id, so_luong, Order)` theo thứ tự dòng, đơn kèm dòng đơn."""
        if not phieu_ids:
            return []
        return self.db.execute(
            select(PhieuGiaoHangDong.phieu_id, PhieuGiaoHangDong.order_id, PhieuGiaoHangDong.order_line_id,
                   PhieuGiaoHangDong.so_luong, Order)
            .join(Order, Order.id == PhieuGiaoHangDong.order_id)
            .options(selectinload(Order.lines))
            .where(PhieuGiaoHangDong.phieu_id.in_(list(phieu_ids)))
            .order_by(PhieuGiaoHangDong.phieu_id, PhieuGiaoHangDong.thu_tu, PhieuGiaoHangDong.id)).all()

    def ten(self, model, cot, ids) -> dict[int, str]:
        ids = {i for i in ids if i}
        if not ids:
            return {}
        return dict(self.db.execute(select(model.id, cot).where(model.id.in_(ids))).all())

    def ten_khach(self, ids) -> dict[int, str]:
        return self.ten(Customer, Customer.name, ids)

    def ten_kho(self, ids) -> dict[int, str]:
        return self.ten(KhoHang, KhoHang.ten, ids)

    def ten_nguoi(self, ids) -> dict[int, str]:
        return self.ten(User, User.name, ids)

    # --- một phiếu ----------------------------------------------------------------------------

    def so_kho(self, phieu_id: int) -> list:
        """`(voucher, dòng phiếu kho, loại đề nghị, id dòng phiếu giao)` của các phiếu kho ĐÃ ghi sổ."""
        return self.db.execute(
            select(StockVoucher, StockVoucherLine, StockRequest.loai, StockRequestLine.phieu_giao_hang_dong_id)
            .join(StockVoucherLine, StockVoucherLine.voucher_id == StockVoucher.id)
            .join(StockRequestLine, StockRequestLine.id == StockVoucherLine.request_line_id)
            .join(StockRequest, StockRequest.id == StockRequestLine.request_id)
            .where(StockRequest.phieu_giao_hang_id == phieu_id, StockVoucher.trang_thai == VOUCHER_POSTED)
            .order_by(StockVoucher.ghi_so_luc, StockVoucher.id, StockVoucherLine.id)).all()

    def yeu_cau_kho(self, phieu_id: int) -> list[StockRequest]:
        """Mọi yêu cầu kho (xuất, khách trả) của một phiếu, cũ trước."""
        return list(self.db.execute(
            select(StockRequest).where(StockRequest.phieu_giao_hang_id == phieu_id)
            .order_by(StockRequest.id)).scalars())

    def lo_cua_hang(self, kho_ids: set[int], hang_ids: set[int]) -> list[StockLot]:
        """Mọi lô (kể cả đã hết, đang chờ KCS) của các mặt hàng ở các kho — cộng `sl_con_lai` ra tồn thật."""
        return list(self.db.execute(
            select(StockLot).where(StockLot.kho_id.in_(kho_ids), StockLot.hang_id.in_(hang_ids))).scalars())

    def phat_sinh_tu(self, kho_ids: set[int], hang_ids: set[int], tu) -> list:
        """`(voucher, dòng)` đã ghi sổ từ lúc `tu` trở đi của các mặt hàng ở các kho, theo thứ tự ghi."""
        return self.db.execute(
            select(StockVoucher, StockVoucherLine)
            .join(StockVoucherLine, StockVoucherLine.voucher_id == StockVoucher.id)
            .where(StockVoucher.trang_thai == VOUCHER_POSTED, StockVoucher.ghi_so_luc >= tu,
                   StockVoucher.kho_id.in_(kho_ids), StockVoucherLine.hang_id.in_(hang_ids))
            .order_by(StockVoucher.ghi_so_luc, StockVoucher.id, StockVoucherLine.id)).all()

    def ma_lo(self, ids) -> dict[int, str]:
        return self.ten(StockLot, StockLot.ma_lo, ids)

    def dong_de_nghi_cua_don(self, phieu_id: int, order_id: int) -> set[int]:
        """Id dòng đề nghị kho thuộc một đơn trong đề nghị chung của phiếu."""
        return set(self.db.execute(
            select(StockRequestLine.id)
            .join(PhieuGiaoHangDong, PhieuGiaoHangDong.id == StockRequestLine.phieu_giao_hang_dong_id)
            .where(PhieuGiaoHangDong.phieu_id == phieu_id, PhieuGiaoHangDong.order_id == order_id)).scalars())

    def chuyen_cua_phieu(self, phieu_id: int) -> list[DeliveryTrip]:
        return list(self.db.execute(
            select(DeliveryTrip).options(selectinload(DeliveryTrip.lines), selectinload(DeliveryTrip.request))
            .where(DeliveryTrip.phieu_giao_hang_id == phieu_id).order_by(DeliveryTrip.id)).scalars())

    def luot_cua_phieu(self, phieu_id: int) -> list[LuotXuatThuongMai]:
        return list(self.db.execute(
            select(LuotXuatThuongMai).options(selectinload(LuotXuatThuongMai.dong))
            .where(LuotXuatThuongMai.phieu_giao_hang_id == phieu_id)
            .order_by(LuotXuatThuongMai.id)).scalars())

    def phieu_theo_luot(self, khoa: list[tuple[str, int]]) -> dict[tuple[str, int], tuple[int, str]]:
        """`{("trip"|"tm", lượt): (id phiếu, mã phiếu)}`."""
        ra: dict[tuple[str, int], tuple[int, str]] = {}
        for loai, model in (("trip", DeliveryTrip), ("tm", LuotXuatThuongMai)):
            ids = [i for k, i in khoa if k == loai]
            if not ids:
                continue
            for luot_id, pid, ma in self.db.execute(
                    select(model.id, PhieuGiaoHang.id, PhieuGiaoHang.ma)
                    .join(PhieuGiaoHang, PhieuGiaoHang.id == model.phieu_giao_hang_id)
                    .where(model.id.in_(ids))).all():
                ra[(loai, luot_id)] = (pid, ma)
        return ra
