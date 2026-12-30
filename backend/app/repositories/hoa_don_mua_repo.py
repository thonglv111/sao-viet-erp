"""Truy vấn Hóa đơn mua — tầng DUY NHẤT chạm DB của module (routers → services → repositories).

Nhắc lại hai luật của module:
  · Chỉ hoá đơn CÒN HIỆU LỰC (`issued`) chiếm số lượng của dòng đợt giao; hoá đơn huỷ coi như không có.
  · Danh sách lọc, đếm, phân trang ở MÁY CHỦ (một lượt SQL cho trang, vài lượt đếm cho `facets`).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..models.muc_thu_chi import MucThuChi
from ..models.purchase import (
    PI_CANCELLED,
    PI_ISSUED,
    PIL_HANG,
    PurchaseAttachment,
    PurchaseDelivery,
    PurchaseDeliveryLine,
    PurchaseInvoice,
    PurchaseInvoiceLine,
    PurchaseRequest,
    PurchaseRequestLine,
    Supplier,
)
from ..models.user import User

#: Dung sai khi so tổng dòng với số gõ theo hoá đơn (làm tròn từng dòng lệch 1đ không phải "lệch").
DUNG_SAI_LECH = 1

MOC_HOA_DON = "hoa_don"   # lọc kỳ theo ngày hoá đơn
MOC_GHI = "ghi"           # lọc kỳ theo ngày ghi vào phần mềm


@dataclass
class BoLoc:
    tu_ngay: date | None = None
    den_ngay: date | None = None
    moc: str = MOC_HOA_DON
    q: str | None = None
    supplier_id: int | None = None
    lech: bool | None = None
    trang_thai: str | None = None


@dataclass
class TrangHoaDon:
    rows: list = field(default_factory=list)   # [(PurchaseInvoice, tong_dong dict)]
    total: int = 0


def _dau_ngay(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=timezone.utc)


class HoaDonMuaRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # --- đọc một hoá đơn ------------------------------------------------------------------------

    def get(self, hoa_don_id: int) -> PurchaseInvoice | None:
        return self.db.execute(
            select(PurchaseInvoice)
            .where(PurchaseInvoice.id == hoa_don_id)
            .options(selectinload(PurchaseInvoice.lines), selectinload(PurchaseInvoice.attachments))
        ).scalar_one_or_none()

    def get_khoa(self, hoa_don_id: int) -> PurchaseInvoice | None:
        """Như `get` nhưng khoá hàng (Postgres) — sửa / huỷ chạy tuần tự, không ghi chồng số lượng."""
        return self.db.execute(
            select(PurchaseInvoice)
            .where(PurchaseInvoice.id == hoa_don_id)
            .options(selectinload(PurchaseInvoice.lines), selectinload(PurchaseInvoice.attachments))
            .with_for_update()
        ).scalar_one_or_none()

    def tim_trung(
        self, supplier_id: int, invoice_symbol: str, invoice_number: str, *, bo_qua_id: int | None = None
    ) -> PurchaseInvoice | None:
        cau = select(PurchaseInvoice).where(
            PurchaseInvoice.supplier_id == supplier_id,
            PurchaseInvoice.invoice_symbol == invoice_symbol,
            # Số hóa đơn so không phân biệt hoa thường: "hd-01" và "HD-01" cùng NCC là một tờ.
            func.upper(PurchaseInvoice.invoice_number) == invoice_number.upper(),
            PurchaseInvoice.status == PI_ISSUED,
        )
        if bo_qua_id is not None:
            cau = cau.where(PurchaseInvoice.id != bo_qua_id)
        return self.db.execute(cau.limit(1)).scalar_one_or_none()

    def get_supplier(self, supplier_id: int) -> Supplier | None:
        return self.db.get(Supplier, supplier_id)

    def muc_thu_chi_ton_tai(self, muc_id: int) -> bool:
        return self.db.get(MucThuChi, muc_id) is not None

    def them(self, hoa_don: PurchaseInvoice) -> PurchaseInvoice:
        self.db.add(hoa_don)
        self.db.flush()
        return hoa_don

    def luu(self, hoa_don: PurchaseInvoice) -> PurchaseInvoice:
        self.db.commit()
        self.db.refresh(hoa_don)
        return hoa_don

    # --- dòng đợt giao ----------------------------------------------------------------------------

    def dong_dot(self, delivery_line_ids) -> dict[int, PurchaseDeliveryLine]:
        ids = [int(i) for i in delivery_line_ids]
        if not ids:
            return {}
        rows = self.db.execute(
            select(PurchaseDeliveryLine)
            .where(PurchaseDeliveryLine.id.in_(ids))
            .options(selectinload(PurchaseDeliveryLine.delivery))
        ).scalars().all()
        return {r.id: r for r in rows}

    def phieu_mua(self, request_ids) -> dict[int, PurchaseRequest]:
        """Phiếu mua kèm dòng đặt + các đợt (đủ để chạy `phan_bo_du_dot`)."""
        ids = {int(i) for i in request_ids}
        if not ids:
            return {}
        rows = self.db.execute(
            select(PurchaseRequest)
            .where(PurchaseRequest.id.in_(ids))
            .options(
                selectinload(PurchaseRequest.lines),
                selectinload(PurchaseRequest.deliveries).selectinload(PurchaseDelivery.lines),
                selectinload(PurchaseRequest.supplier),
            )
        ).scalars().all()
        return {r.id: r for r in rows}

    def phieu_cua_ncc_co_dot(self, supplier_id: int, *, request_id: int | None = None) -> list[PurchaseRequest]:
        """Mọi phiếu mua của nhà cung cấp đã có ít nhất một đợt giao."""
        cau = (
            select(PurchaseRequest.id)
            .where(
                PurchaseRequest.supplier_id == supplier_id,
                PurchaseRequest.id.in_(select(PurchaseDelivery.purchase_request_id)),
            )
            .order_by(PurchaseRequest.id)
        )
        if request_id is not None:
            cau = cau.where(PurchaseRequest.id == request_id)
        ids = list(self.db.scalars(cau))
        theo_id = self.phieu_mua(ids)
        return [theo_id[i] for i in ids if i in theo_id]

    def phieu_co_dong_dot_chua_ghi_het(self, delivery_ids=None) -> list[PurchaseRequest]:
        """Phiếu mua có ít nhất một dòng đợt giao còn số nhận lớn hơn tổng số đã ghi trên hoá đơn còn
        hiệu lực — LỌC SƠ BỘ bằng một câu SQL cho hàng chờ; con số chính xác do
        `HoaDonMuaService.dong_chua_ghi_cua_phieu` tính (cùng định nghĩa với `dot_thieu_hoa_don`)."""
        da_ghi = (
            select(
                PurchaseInvoiceLine.purchase_delivery_line_id.label("lid"),
                func.sum(PurchaseInvoiceLine.qty).label("q"),
            )
            .join(PurchaseInvoice, PurchaseInvoice.id == PurchaseInvoiceLine.purchase_invoice_id)
            .where(PurchaseInvoiceLine.kind == PIL_HANG, PurchaseInvoice.status == PI_ISSUED)
            .group_by(PurchaseInvoiceLine.purchase_delivery_line_id)
            .subquery()
        )
        ids = list(self.db.scalars(
            select(PurchaseDelivery.purchase_request_id)
            .join(PurchaseDeliveryLine, PurchaseDeliveryLine.delivery_id == PurchaseDelivery.id)
            .outerjoin(da_ghi, da_ghi.c.lid == PurchaseDeliveryLine.id)
            .where(PurchaseDeliveryLine.quantity > func.coalesce(da_ghi.c.q, 0),
                   *([] if delivery_ids is None else [PurchaseDelivery.id.in_(delivery_ids)]))
            .distinct()
            .order_by(PurchaseDelivery.purchase_request_id)
        ))
        theo_id = self.phieu_mua(ids)
        return [theo_id[i] for i in ids if i in theo_id]

    def cac_dot(self, delivery_ids) -> list[PurchaseDelivery]:
        """Các đợt giao kèm phiếu mua + nhà cung cấp (để chốt lại hạn trả)."""
        ids = [int(i) for i in delivery_ids]
        if not ids:
            return []
        return list(self.db.execute(
            select(PurchaseDelivery)
            .where(PurchaseDelivery.id.in_(ids))
            .options(selectinload(PurchaseDelivery.request).selectinload(PurchaseRequest.supplier))
        ).scalars().all())

    def ten_ncc(self, supplier_ids) -> dict[int, tuple[str | None, str]]:
        """`{id NCC: (mã, tên)}`."""
        ids = {int(i) for i in supplier_ids if i}
        if not ids:
            return {}
        return {
            int(i): (c, n)
            for i, c, n in self.db.execute(
                select(Supplier.id, Supplier.code, Supplier.name).where(Supplier.id.in_(ids))
            ).all()
        }

    # --- tên người ------------------------------------------------------------------------------

    def ten_nguoi(self, user_ids) -> dict[int, str]:
        ids = {int(i) for i in user_ids if i}
        if not ids:
            return {}
        return {
            int(i): n for i, n in self.db.execute(select(User.id, User.name).where(User.id.in_(ids))).all()
        }

    # --- danh sách --------------------------------------------------------------------------------

    @staticmethod
    def _tong_dong():
        """Subquery cộng dòng của mỗi hoá đơn: tổng trước thuế, thuế, thành tiền, số dòng."""
        return (
            select(
                PurchaseInvoiceLine.purchase_invoice_id.label("hid"),
                func.coalesce(func.sum(PurchaseInvoiceLine.tien_truoc_thue), 0).label("truoc_thue"),
                func.coalesce(func.sum(PurchaseInvoiceLine.tien_thue), 0).label("thue"),
                func.coalesce(func.sum(PurchaseInvoiceLine.thanh_tien), 0).label("tong"),
                func.sum(case((PurchaseInvoiceLine.kind == PIL_HANG, 1), else_=0)).label("so_hang"),
                func.sum(case((PurchaseInvoiceLine.kind != PIL_HANG, 1), else_=0)).label("so_dich_vu"),
            )
            .group_by(PurchaseInvoiceLine.purchase_invoice_id)
            .subquery()
        )

    def _dieu_kien(self, loc: BoLoc, tong, *, bo_qua: frozenset[str] = frozenset()) -> list:
        dk = []
        cot_ngay = PurchaseInvoice.invoice_date if loc.moc == MOC_HOA_DON else None
        if loc.tu_ngay is not None:
            dk.append(
                cot_ngay >= loc.tu_ngay if cot_ngay is not None
                else PurchaseInvoice.created_at >= _dau_ngay(loc.tu_ngay)
            )
        if loc.den_ngay is not None:
            dk.append(
                cot_ngay <= loc.den_ngay if cot_ngay is not None
                else PurchaseInvoice.created_at < _dau_ngay(loc.den_ngay + timedelta(days=1))
            )
        if loc.q:
            mau = f"%{loc.q.strip().lower()}%"
            dk.append(or_(
                func.lower(func.coalesce(PurchaseInvoice.ma, "")).like(mau),
                func.lower(PurchaseInvoice.invoice_number).like(mau),
                func.lower(PurchaseInvoice.invoice_symbol).like(mau),
                func.lower(func.coalesce(PurchaseInvoice.note, "")).like(mau),
                func.lower(Supplier.name).like(mau),
                func.lower(func.coalesce(Supplier.code, "")).like(mau),
            ))
        if loc.supplier_id is not None and "supplier" not in bo_qua:
            dk.append(PurchaseInvoice.supplier_id == loc.supplier_id)
        if loc.trang_thai and "trang_thai" not in bo_qua:
            dk.append(PurchaseInvoice.status == loc.trang_thai)
        if loc.lech is not None and "lech" not in bo_qua:
            dk.append(self._lech(tong) if loc.lech else ~self._lech(tong))
        return dk

    @staticmethod
    def _lech(tong):
        tl = DUNG_SAI_LECH
        return or_(
            func.abs(func.coalesce(tong.c.truoc_thue, 0) - PurchaseInvoice.tien_truoc_thue_go) > tl,
            func.abs(func.coalesce(tong.c.thue, 0) - PurchaseInvoice.tien_thue_go) > tl,
            func.abs(func.coalesce(tong.c.tong, 0) - PurchaseInvoice.tong_go) > tl,
        )

    def _co_so(self, tong) -> Select:
        return (
            select(PurchaseInvoice)
            .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
            .outerjoin(tong, tong.c.hid == PurchaseInvoice.id)
        )

    def danh_sach(self, loc: BoLoc, *, page: int, size: int) -> TrangHoaDon:
        tong = self._tong_dong()
        dk = self._dieu_kien(loc, tong)
        dem = select(func.count()).select_from(
            self._co_so(tong).where(*dk).with_only_columns(PurchaseInvoice.id).subquery()
        )
        total = int(self.db.scalar(dem) or 0)
        cau = (
            select(
                PurchaseInvoice,
                func.coalesce(tong.c.truoc_thue, 0), func.coalesce(tong.c.thue, 0),
                func.coalesce(tong.c.tong, 0), func.coalesce(tong.c.so_hang, 0),
                func.coalesce(tong.c.so_dich_vu, 0),
            )
            .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
            .outerjoin(tong, tong.c.hid == PurchaseInvoice.id)
            .where(*dk)
            .order_by(PurchaseInvoice.invoice_date.desc(), PurchaseInvoice.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        rows = [
            (hd, {"truoc_thue": int(a), "thue": int(b), "tong": int(c), "so_hang": int(d), "so_dich_vu": int(e)})
            for hd, a, b, c, d, e in self.db.execute(cau).all()
        ]
        return TrangHoaDon(rows=rows, total=total)

    def tong_tien_hieu_luc(self, loc: BoLoc) -> int:
        """Một truy vấn SUM: tổng thanh toán theo hóa đơn (`tong_go`) của MỌI hóa đơn còn hiệu lực khớp bộ
        lọc, không theo trang. Bộ lọc đang chọn trạng thái Hủy thì không có dòng nào, tổng là 0."""
        tong = self._tong_dong()
        return int(self.db.scalar(
            select(func.coalesce(func.sum(PurchaseInvoice.tong_go), 0))
            .select_from(PurchaseInvoice)
            .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
            .outerjoin(tong, tong.c.hid == PurchaseInvoice.id)
            .where(*self._dieu_kien(loc, tong), PurchaseInvoice.status == PI_ISSUED)
        ) or 0)

    def facets(self, loc: BoLoc) -> dict:
        """Đếm theo trạng thái, theo khớp/lệch, theo nhà cung cấp — mỗi nhóm đếm với MỌI bộ lọc khác
        trừ chính nó, để ô lọc luôn bày được lựa chọn còn lại."""
        tong = self._tong_dong()

        def dem_nhom(bo_qua: str, cot, *, them=()):
            return self.db.execute(
                select(cot, func.count())
                .select_from(PurchaseInvoice)
                .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
                .outerjoin(tong, tong.c.hid == PurchaseInvoice.id)
                .where(*self._dieu_kien(loc, tong, bo_qua=frozenset({bo_qua})), *them)
                .group_by(cot)
            ).all()

        trang_thai = {PI_ISSUED: 0, PI_CANCELLED: 0}
        for ma, so in dem_nhom("trang_thai", PurchaseInvoice.status):
            trang_thai[ma] = int(so)
        lech_cot = case((self._lech(tong), 1), else_=0)
        lech = {"lech": 0, "khop": 0}
        for co, so in dem_nhom("lech", lech_cot):
            lech["lech" if co else "khop"] = int(so)
        ncc = self.db.execute(
            select(Supplier.id, Supplier.name, func.count())
            .select_from(PurchaseInvoice)
            .join(Supplier, Supplier.id == PurchaseInvoice.supplier_id)
            .outerjoin(tong, tong.c.hid == PurchaseInvoice.id)
            .where(*self._dieu_kien(loc, tong, bo_qua=frozenset({"supplier"})))
            .group_by(Supplier.id, Supplier.name)
            .order_by(Supplier.name)
        ).all()
        return {
            "trang_thai": trang_thai,
            "lech": lech,
            "nha_cung_cap": [{"id": int(i), "ten": n, "so": int(c)} for i, n, c in ncc],
        }

    def phieu_cua_hoa_don(self, hoa_don_ids) -> dict[int, list[tuple[int, str]]]:
        """`{id hoá đơn: [(id phiếu mua, mã phiếu)]}` của các dòng hàng — cột "Phiếu mua" của danh sách."""
        ids = [int(i) for i in hoa_don_ids]
        if not ids:
            return {}
        rows = self.db.execute(
            select(PurchaseInvoiceLine.purchase_invoice_id, PurchaseRequest.id, PurchaseRequest.code)
            .join(PurchaseRequest, PurchaseRequest.id == PurchaseInvoiceLine.purchase_request_id)
            .where(PurchaseInvoiceLine.purchase_invoice_id.in_(ids), PurchaseInvoiceLine.kind == PIL_HANG)
            .distinct()
            .order_by(PurchaseRequest.code)
        ).all()
        ra: dict[int, list[tuple[int, str]]] = {}
        for hid, pid, ma in rows:
            ra.setdefault(int(hid), []).append((int(pid), ma))
        return ra

    # --- nhật ký / đính kèm -----------------------------------------------------------------------

    def them_dinh_kem(self, file: PurchaseAttachment) -> PurchaseAttachment:
        self.db.add(file)
        self.db.flush()
        return file

    def dong_dat(self, request_line_ids) -> dict[int, PurchaseRequestLine]:
        ids = [int(i) for i in request_line_ids]
        if not ids:
            return {}
        return {
            r.id: r
            for r in self.db.execute(
                select(PurchaseRequestLine).where(PurchaseRequestLine.id.in_(ids))
            ).scalars()
        }

    def dem_dong_hieu_luc_tro_vao(self, delivery_line_ids) -> int:
        ids = [int(i) for i in delivery_line_ids]
        if not ids:
            return 0
        return int(self.db.scalar(
            select(func.count(PurchaseInvoiceLine.id))
            .join(PurchaseInvoice, PurchaseInvoice.id == PurchaseInvoiceLine.purchase_invoice_id)
            .where(
                and_(
                    PurchaseInvoiceLine.purchase_delivery_line_id.in_(ids),
                    PurchaseInvoice.status == PI_ISSUED,
                )
            )
        ) or 0)
