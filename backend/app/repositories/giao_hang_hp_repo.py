"""Truy vấn của giao hàng kiểu In Hà Phương (docs/design-giao-hang-ha-phuong.md)."""
from __future__ import annotations

from collections.abc import Iterable
from types import SimpleNamespace

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models.accounting import PAYMENT_VOUCHER_CANCELLED, PaymentVoucher
from ..models.customer import Customer
from ..models.delivery import DeliveryRequest
from ..models.department import Department
from ..models.giao_hang_hp import DonViVanChuyen, PT_DICH_VU, PhieuChiCuocGiao, PhuongThucGiaoHp, XeGiaoHang
from ..models.order import Order
from ..models.phieu_giao_hang import PGH_DA_GUI_KHO, PhieuGiaoHang, PhieuGiaoHangDong
from ..models.stock_request import REQ_CANCELLED, REQ_REJECTED, StockRequest
from ..models.thuong_mai import LuotXuatThuongMai
from ..models.user import User
from .catalog_base import CatalogRepo


class XeGiaoHangRepository(CatalogRepo):
    model = XeGiaoHang
    fields = ("ten", "nguoi_phu_trach_id", "ghi_chu", "active")
    commit_on_write = False   # service chốt sau khi đã ghi nhật ký — xem `catalog_base`
    # Không `ma_prefix`: mã xe LÀ BIỂN SỐ, người khai gõ tay.


class GiaoHangHpRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # -- người và đơn vị ------------------------------------------------------------------

    def dept_ids_giao_hang(self) -> set[int]:
        """Phòng/tổ TỰ bật cờ giao hàng — cùng luật `DepartmentRepository.dept_ids_giao_hang`."""
        return set(self.db.execute(
            select(Department.id).where(Department.la_giao_hang.is_(True))).scalars().all())

    def nguoi_giao(self) -> list[tuple[User, str | None]]:
        """Tài khoản đang hoạt động thuộc bộ phận giao hàng, kèm tên bộ phận."""
        ids = self.dept_ids_giao_hang()
        if not ids:
            return []
        return list(self.db.execute(
            select(User, Department.name).join(Department, Department.id == User.department_id)
            .where(User.department_id.in_(sorted(ids)), User.is_active.is_(True))
            .order_by(User.name, User.username)).all())

    def la_nguoi_giao(self, user_id: int) -> bool:
        u = self.db.get(User, int(user_id))
        return bool(u is not None and u.is_active and u.department_id in self.dept_ids_giao_hang())

    def xe_theo_nguoi(self, user_ids: Iterable[int]) -> dict[int, int]:
        """`{user_id: xe_id}` — xe đang dùng mà người đó phụ trách (lấy xe tạo trước nếu nhiều)."""
        ids = sorted({int(u) for u in user_ids if u is not None})
        if not ids:
            return {}
        ra: dict[int, int] = {}
        for uid, xid in self.db.execute(
                select(XeGiaoHang.nguoi_phu_trach_id, XeGiaoHang.id)
                .where(XeGiaoHang.nguoi_phu_trach_id.in_(ids), XeGiaoHang.active.is_(True))
                .order_by(XeGiaoHang.id)).all():
            ra.setdefault(int(uid), int(xid))
        return ra

    # -- đơn vị vận chuyển (bảng riêng, 13/11/2026) ---------------------------------------

    def don_vi_van_chuyen(self, *, ca_da_bo: bool = False) -> list[DonViVanChuyen]:
        q = select(DonViVanChuyen)
        if not ca_da_bo:
            q = q.where(DonViVanChuyen.active.is_(True))
        return list(self.db.execute(q.order_by(func.lower(DonViVanChuyen.ten))).scalars().all())

    def get_dvvc(self, dvvc_id: int) -> DonViVanChuyen | None:
        return self.db.get(DonViVanChuyen, int(dvvc_id))

    def tim_dvvc_theo_ten(self, ten: str) -> DonViVanChuyen | None:
        return self.db.execute(select(DonViVanChuyen).where(
            func.lower(DonViVanChuyen.ten) == ten.strip().lower()).order_by(DonViVanChuyen.id)).scalars().first()

    def them_dvvc(self, ten: str) -> DonViVanChuyen:
        row = DonViVanChuyen(ten=ten.strip(), active=True)
        self.db.add(row)
        self.db.flush()
        return row

    def dvvc_da_dung(self, dvvc_id: int) -> bool:
        return self.db.execute(select(PhuongThucGiaoHp.id).where(
            PhuongThucGiaoHp.don_vi_vc_id == int(dvvc_id)).limit(1)).first() is not None

    def xoa_dvvc(self, row: DonViVanChuyen) -> None:
        self.db.delete(row)

    def get_xe(self, xe_id: int) -> XeGiaoHang | None:
        return self.db.get(XeGiaoHang, int(xe_id))

    def ten_nguoi(self, user_ids: Iterable[int | None]) -> dict[int, str]:
        ids = sorted({int(u) for u in user_ids if u is not None})
        if not ids:
            return {}
        return {u.id: (u.name or u.username) for u in self.db.execute(
            select(User).where(User.id.in_(ids))).scalars().all()}

    def xe_theo_ids(self, ids: Iterable[int | None]) -> dict[int, XeGiaoHang]:
        ids = sorted({int(i) for i in ids if i is not None})
        if not ids:
            return {}
        return {x.id: x for x in self.db.execute(
            select(XeGiaoHang).where(XeGiaoHang.id.in_(ids))).scalars().all()}

    def dvvc_theo_ids(self, ids: Iterable[int | None]) -> dict[int, DonViVanChuyen]:
        ids = sorted({int(i) for i in ids if i is not None})
        if not ids:
            return {}
        return {d.id: d for d in self.db.execute(
            select(DonViVanChuyen).where(DonViVanChuyen.id.in_(ids))).scalars().all()}

    # -- phương thức giao -----------------------------------------------------------------

    def them(self, **cot) -> PhuongThucGiaoHp:
        row = PhuongThucGiaoHp(**cot)
        self.db.add(row)
        self.db.flush()
        return row

    def cua_don(self, order_id: int) -> list:
        """Mọi lần giao của đơn: dòng ghi theo đơn (trước khi có phiếu) và dòng của phiếu đã gửi kho."""
        rieng = list(self.db.execute(
            select(PhuongThucGiaoHp).where(PhuongThucGiaoHp.order_id == int(order_id))).scalars().all())
        return sorted(rieng + self._qua_phieu([int(order_id)]), key=lambda r: r.id)

    def moi_nhat_theo_don(self, order_ids: Iterable[int]) -> dict:
        """Lần xuất GẦN NHẤT của từng đơn (cột "Giao hàng" ở danh sách Đơn hàng bán)."""
        ids = sorted({int(i) for i in order_ids})
        if not ids:
            return {}
        rows = list(self.db.execute(
            select(PhuongThucGiaoHp).where(PhuongThucGiaoHp.order_id.in_(ids))).scalars().all())
        return {r.order_id: r for r in sorted(rows + self._qua_phieu(ids), key=lambda r: r.id)}

    @staticmethod
    def ban_hien(row: PhuongThucGiaoHp, **them):
        """Bản chỉ để đọc của một dòng cách giao, gắn thêm thông tin của đơn hay phiếu."""
        cot = {c.key: getattr(row, c.key) for c in PhuongThucGiaoHp.__table__.columns}
        return SimpleNamespace(**{**cot, **them})

    def _qua_phieu(self, order_ids: list[int]) -> list:
        """Dòng cách giao của phiếu đã gửi kho, tách ra mỗi (phiếu, đơn) một dòng."""
        hang = self.db.execute(
            select(PhuongThucGiaoHp, PhieuGiaoHangDong.order_id, PhieuGiaoHang.ma, PhieuGiaoHang.id)
            .join(PhieuGiaoHang, PhieuGiaoHang.id == PhuongThucGiaoHp.phieu_giao_hang_id)
            .join(PhieuGiaoHangDong, PhieuGiaoHangDong.phieu_id == PhieuGiaoHang.id)
            .where(PhieuGiaoHang.trang_thai == PGH_DA_GUI_KHO, PhieuGiaoHangDong.order_id.in_(order_ids),
                   # Dòng dữ liệu cũ đã mang đơn của nó, đọc ở nhánh theo đơn.
                   PhuongThucGiaoHp.order_id.is_(None))
            .distinct()).all()
        if not hang:
            return []
        phieu_ids = sorted({h[3] for h in hang})
        yc = {(p, o): i for i, p, o in self.db.execute(select(
            DeliveryRequest.id, DeliveryRequest.phieu_giao_hang_id, DeliveryRequest.order_id)
            .where(DeliveryRequest.phieu_giao_hang_id.in_(phieu_ids))).all()}
        luot = {(p, o): i for i, p, o in self.db.execute(select(
            LuotXuatThuongMai.id, LuotXuatThuongMai.phieu_giao_hang_id, LuotXuatThuongMai.order_id)
            .where(LuotXuatThuongMai.phieu_giao_hang_id.in_(phieu_ids))).all()}
        return [self.ban_hien(pt, order_id=oid, ma_lan_xuat=ma, delivery_request_id=yc.get((pid, oid)),
                              luot_xuat_tm_id=luot.get((pid, oid))) for pt, oid, ma, pid in hang]

    # -- cách giao của phiếu giao hàng ------------------------------------------------------

    def cua_phieu(self, phieu_id: int) -> PhuongThucGiaoHp | None:
        return self.db.execute(select(PhuongThucGiaoHp).where(
            PhuongThucGiaoHp.phieu_giao_hang_id == int(phieu_id),
            PhuongThucGiaoHp.order_id.is_(None)).order_by(PhuongThucGiaoHp.id)).scalars().first()

    def theo_phieu(self, phieu_ids: Iterable[int]) -> dict[int, PhuongThucGiaoHp]:
        """Cách giao để HIỆN trên phiếu: dòng của cả phiếu; phiếu dựng từ lần xuất cũ thì lấy dòng cũ
        (còn mang đơn) mà migration đã gắn số phiếu."""
        ids = sorted({int(i) for i in phieu_ids})
        if not ids:
            return {}
        rows = self.db.execute(select(PhuongThucGiaoHp).where(PhuongThucGiaoHp.phieu_giao_hang_id.in_(ids))
                               .order_by(PhuongThucGiaoHp.order_id.is_(None), PhuongThucGiaoHp.id)).scalars()
        return {r.phieu_giao_hang_id: r for r in rows}  # dòng cả phiếu đứng sau nên thắng

    def xoa(self, row: PhuongThucGiaoHp) -> None:
        self.db.delete(row)
        self.db.flush()

    def ma_va_khach_cua_phieu(self, phieu_id: int) -> tuple[str, str | None]:
        return tuple(self.db.execute(
            select(PhieuGiaoHang.ma, Customer.name)
            .outerjoin(Customer, Customer.id == PhieuGiaoHang.customer_id)
            .where(PhieuGiaoHang.id == int(phieu_id))).one())

    def get(self, pt_id: int) -> PhuongThucGiaoHp | None:
        return self.db.get(PhuongThucGiaoHp, int(pt_id))

    # -- cước chờ chi ---------------------------------------------------------------------

    def da_chi_theo_pt(self, pt_ids: Iterable[int] | None = None) -> dict[int, int]:
        """`{phương thức id: Σ tiền đã chi}` — chỉ phiếu chi còn hiệu lực."""
        q = (select(PhieuChiCuocGiao.phuong_thuc_giao_hp_id, func.sum(PhieuChiCuocGiao.amount_vnd))
             .join(PaymentVoucher, PaymentVoucher.id == PhieuChiCuocGiao.payment_voucher_id)
             .where(PaymentVoucher.status != PAYMENT_VOUCHER_CANCELLED)
             .group_by(PhieuChiCuocGiao.phuong_thuc_giao_hp_id))
        if pt_ids is not None:
            ids = sorted({int(i) for i in pt_ids})
            if not ids:
                return {}
            q = q.where(PhieuChiCuocGiao.phuong_thuc_giao_hp_id.in_(ids))
        return {int(k): int(v or 0) for k, v in self.db.execute(q).all()}

    def dich_vu_co_cuoc(self) -> list[tuple]:
        """Lần giao dịch vụ có tiền cước > 0, cũ trước: `(dòng cách giao, đơn hoặc None, phiếu hoặc None)`.
        Cước của phiếu chỉ chờ chi khi phiếu đã gửi kho và còn đề nghị xuất chưa bị huỷ, từ chối."""
        dk = (PhuongThucGiaoHp.loai == PT_DICH_VU, PhuongThucGiaoHp.tien_cuoc > 0)
        theo_don = [(pt, o, None) for pt, o in self.db.execute(
            select(PhuongThucGiaoHp, Order).join(Order, Order.id == PhuongThucGiaoHp.order_id).where(*dk)).all()]
        con_song = select(StockRequest.phieu_giao_hang_id).where(
            StockRequest.phieu_giao_hang_id.is_not(None), StockRequest.loai == "XUAT",
            StockRequest.trang_thai.notin_((REQ_CANCELLED, REQ_REJECTED)))
        theo_phieu = [(pt, None, p) for pt, p in self.db.execute(
            select(PhuongThucGiaoHp, PhieuGiaoHang)
            .join(PhieuGiaoHang, PhieuGiaoHang.id == PhuongThucGiaoHp.phieu_giao_hang_id)
            .where(*dk, PhuongThucGiaoHp.order_id.is_(None), PhieuGiaoHang.trang_thai == PGH_DA_GUI_KHO,
                   PhieuGiaoHang.id.in_(con_song))).all()]
        return sorted(theo_don + theo_phieu, key=lambda h: h[0].id)

    def so_don_cua_phieu(self, phieu_ids: Iterable[int]) -> dict[int, list[tuple[int, str]]]:
        """`{phiếu: [(id đơn, số đơn)]}` theo thứ tự dòng trên phiếu."""
        ids = sorted({int(i) for i in phieu_ids})
        ra: dict[int, list[tuple[int, str]]] = {}
        if ids:
            for pid, oid, so in self.db.execute(
                    select(PhieuGiaoHangDong.phieu_id, Order.id, Order.order_no)
                    .join(Order, Order.id == PhieuGiaoHangDong.order_id)
                    .where(PhieuGiaoHangDong.phieu_id.in_(ids))
                    .order_by(PhieuGiaoHangDong.phieu_id, PhieuGiaoHangDong.thu_tu)).all():
                if (oid, so) not in ra.setdefault(pid, []):
                    ra[pid].append((oid, so))
        return ra

    def yeu_cau_giao_theo_yc_kho(self, ids: Iterable[int | None]) -> dict[int, int]:
        """`{yêu cầu kho: yêu cầu giao}` của đơn sản xuất, đi qua chuyến mà yêu cầu kho trỏ tới."""
        from ..models.delivery import DeliveryTrip
        from ..models.stock_request import StockRequest

        ids = sorted({int(i) for i in ids if i})
        if not ids:
            return {}
        return dict(self.db.execute(
            select(StockRequest.id, DeliveryTrip.request_id)
            .join(DeliveryTrip, DeliveryTrip.id == StockRequest.delivery_trip_id)
            .where(StockRequest.id.in_(ids))).tuples().all())

    def lan_xuat_da_huy(self, rows: Iterable[PhuongThucGiaoHp]) -> set[int]:
        """Id cách giao mà lần xuất của nó đã HUỶ hẳn (yêu cầu kho huỷ/từ chối, lượt thương mại huỷ)."""
        from ..models.stock_request import REQ_CANCELLED, REQ_REJECTED, StockRequest
        from ..models.thuong_mai import LXTM_HUY, LuotXuatThuongMai

        rows = list(rows)
        yc_ids = sorted({r.stock_request_id for r in rows if r.stock_request_id})
        lx_ids = sorted({r.luot_xuat_tm_id for r in rows if r.luot_xuat_tm_id})
        yc_huy = set(self.db.execute(select(StockRequest.id).where(
            StockRequest.id.in_(yc_ids), StockRequest.trang_thai.in_((REQ_CANCELLED, REQ_REJECTED))
        )).scalars().all()) if yc_ids else set()
        lx_huy = set(self.db.execute(select(LuotXuatThuongMai.id).where(
            LuotXuatThuongMai.id.in_(lx_ids), LuotXuatThuongMai.trang_thai == LXTM_HUY
        )).scalars().all()) if lx_ids else set()
        return {r.id for r in rows if r.stock_request_id in yc_huy or r.luot_xuat_tm_id in lx_huy}

    def them_dong_chi(self, voucher: PaymentVoucher, pt_id: int, amount: int) -> None:
        self.db.add(PhieuChiCuocGiao(voucher=voucher, phuong_thuc_giao_hp_id=int(pt_id),
                                     amount_vnd=int(amount)))
