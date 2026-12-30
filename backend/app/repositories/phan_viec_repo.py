"""Truy vấn của phân việc: chứng từ nguồn theo lô id, việc, người, và quan hệ cha con giữa các bảng.
Không chứa công thức nghiệp vụ."""
from __future__ import annotations

from collections.abc import Sequence

from datetime import date, datetime

from sqlalchemy import DateTime, and_, exists, func, literal, or_, select, update
from sqlalchemy.orm import Session, selectinload

from ..db import Base
from ..phan_he import chia_viec_bat
from ..models.accounting import (
    PAYMENT_RECEIPT_WAITING, PAYMENT_VOUCHER_WAITING, PaymentReceipt, PaymentVoucher,
)
from ..models.customer import Customer
from ..models.lsx import TT_CHO_BO_SUNG, TT_NHAP, Lsx
from ..models.department import Department
from ..models.order import STATUS_DRAFT, STATUS_ORDERED, Order, OrderLine
from ..models.phieu_giao_hang import PGH_BI_TRA_LAI, PGH_NHAP, PhieuGiaoHang, PhieuGiaoHangDong
from ..models.phan_viec import PhanViec, PhanViecDoLai, PhanViecKhau, PhanViecKhauBan, PhanViecNhan, PhanViecSo
from ..models.purchase import (
    DPR_DONE, DPR_IN_PURCHASE, DPR_OPEN, DPR_PENDING_APPROVAL, PR_APPROVED, PR_CANCELLED, PR_PARTIALLY_RECEIVED, PR_PURCHASED,
    PR_DRAFT, PR_PENDING, PR_RECEIVED, PR_REJECTED, DepartmentPurchaseRequest, DepartmentPurchaseRequestLine, PurchaseDelivery, PurchaseDeliveryLine,
    PurchaseRequest, PurchaseRequestLine, Supplier,
)
from ..models.quotation import STATUS_ACCEPTED, STATUS_CONVERTED_TO_ORDER, Quote, QuoteItem
from ..models.role import Role, RolePermission
from ..models.stock_request import REQ_DONE, REQUEST_FULFILLABLE, StockRequest, StockRequestLine
from ..models.stock_voucher import VOUCHER_DRAFT, StockVoucher
from ..models.user import User
from ..models.vat_lieu_kho import GiayNguyen, VatTuInAn

#: `loai_nguon -> (cột mã, trạng thái còn sinh được việc)`. Ra khỏi tập này là nguồn đã hủy hay bị kéo
#: về trước mốc: việc dở dang bị hủy chứ không tính là làm xong.
_NGUON = {
    "bao_gia": (Quote.id, Quote.quote_number, Quote.status, (STATUS_ACCEPTED, STATUS_CONVERTED_TO_ORDER)),
    "don_hang_ban": (Order.id, Order.order_no, Order.status, (STATUS_ORDERED,)),
    "yeu_cau_mua_hang": (DepartmentPurchaseRequest.id, DepartmentPurchaseRequest.code,
                         DepartmentPurchaseRequest.status, (DPR_OPEN, DPR_PENDING_APPROVAL, DPR_IN_PURCHASE, DPR_DONE)),
    "don_mua_hang": (PurchaseRequest.id, PurchaseRequest.code, PurchaseRequest.status,
                     (PR_APPROVED, PR_PURCHASED, PR_PARTIALLY_RECEIVED, PR_RECEIVED)),
    "yeu_cau_kho": (StockRequest.id, StockRequest.ma, StockRequest.trang_thai,
                    (*REQUEST_FULFILLABLE, REQ_DONE)),
}


#: `loai_nguon -> (cột id, cột trạng thái, trạng thái còn có thể phải làm)`: phạm vi quét lại.
_DO_DANG = {
    "bao_gia": (Quote.id, Quote.status, (STATUS_ACCEPTED,)),
    "don_hang_ban": (Order.id, Order.status, (STATUS_ORDERED,)),
    "yeu_cau_mua_hang": (DepartmentPurchaseRequest.id, DepartmentPurchaseRequest.status,
                         (DPR_OPEN, DPR_PENDING_APPROVAL, DPR_IN_PURCHASE)),
    "don_mua_hang": (PurchaseRequest.id, PurchaseRequest.status,
                     (PR_APPROVED, PR_PURCHASED, PR_PARTIALLY_RECEIVED, PR_RECEIVED)),
    "yeu_cau_kho": (StockRequest.id, StockRequest.trang_thai, tuple(REQUEST_FULFILLABLE)),
}

_XA = datetime(9999, 1, 1)


class PhanViecRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def trang_thai_bao_gia(self, ids: Sequence[int]) -> dict[int, str]:
        return {i: s for i, s in self.db.execute(
            select(Quote.id, Quote.status).where(Quote.id.in_(ids))).all()}

    def co_viec_khau(self, ids: Sequence[int], khau: str) -> bool:
        return self.db.scalar(select(PhanViec.id).where(PhanViec.id.in_(ids), PhanViec.khau == khau).limit(1)) is not None

    def don_ban(self, ids: Sequence[int]) -> list[Order]:
        return list(self.db.scalars(
            select(Order).where(Order.id.in_(ids)).options(selectinload(Order.lines))))

    def yeu_cau_mua(self, ids: Sequence[int]) -> list[DepartmentPurchaseRequest]:
        return list(self.db.scalars(
            select(DepartmentPurchaseRequest).where(DepartmentPurchaseRequest.id.in_(ids))))

    def yeu_cau_kho(self, ids: Sequence[int]) -> list[StockRequest]:
        return list(self.db.scalars(
            select(StockRequest).where(StockRequest.id.in_(ids)).options(selectinload(StockRequest.lines))))

    def nguon_con_song(self, loai: str, ids: Sequence[int]) -> dict[int, str]:
        """`{id: mã chứng từ}` của các nguồn còn sinh được việc.

        Khóa dòng nguồn (Postgres) để hai giao dịch không cùng sinh một việc. `FOR NO KEY UPDATE`: chèn
        dòng con (khóa KEY SHARE trên cha) không bị chặn, nên hai bên cùng thêm dòng không khóa chéo nhau."""
        if loai == "dot_nhan_hang":  # đợt nhận không có mã riêng, sống theo đơn mua
            return {i: f"{ma} đợt {so}" for i, ma, so in self.db.execute(
                select(PurchaseDelivery.id, PurchaseRequest.code, PurchaseDelivery.seq_no)
                .join(PurchaseRequest, PurchaseRequest.id == PurchaseDelivery.purchase_request_id)
                .where(PurchaseDelivery.id.in_(ids), PurchaseRequest.status != PR_CANCELLED)
                .order_by(PurchaseDelivery.id).with_for_update(key_share=True))}
        cot_id, cot_ma, cot_tt, song = _NGUON[loai]
        q = select(cot_id, cot_ma).where(cot_id.in_(ids), cot_tt.in_(song))
        return {i: ma for i, ma in self.db.execute(q.order_by(cot_id).with_for_update(key_share=True))}

    # --- quan hệ cha con giữa các bảng chứng từ (chỗ nghe chung) ------------------------------

    def cot_cua(self, bang: str, ids: Sequence[int], cot: Sequence[str]) -> list[tuple]:
        """`(id, cột 1, cột 2...)` của các dòng."""
        t = Base.metadata.tables[bang]
        return [tuple(r) for r in self.db.execute(select(t.c.id, *(t.c[c] for c in cot)).where(t.c.id.in_(ids)))]

    def con_cua(self, bang: str, cot: str, ids: Sequence[int]) -> list[int]:
        t = Base.metadata.tables[bang]
        return list(self.db.scalars(select(t.c.id).where(t.c[cot].in_(ids))))

    def cot_theo_dieu_kien(self, bang: str, dieu_kien, cot: Sequence[str]) -> list[tuple]:
        """Như `cot_cua` nhưng theo mệnh đề WHERE của một câu UPDATE/DELETE hàng loạt sắp chạy."""
        t = Base.metadata.tables[bang]
        q = select(t.c.id, *(t.c[c] for c in cot))
        if dieu_kien is not None:
            q = q.where(dieu_kien)
        return [tuple(r) for r in self.db.execute(q)]

    # --- việc và cấu hình ----------------------------------------------------------------------

    def co_khai_nhan(self) -> bool:
        """Có vai nhận nào được khai, hoặc còn việc đã sinh từ trước."""
        return bool(self.db.scalar(select(exists(select(PhanViecNhan.id)) | exists(select(PhanViec.id)))))

    def nhan(self) -> dict[str, PhanViecNhan]:
        return {n.loai_chung_tu: n for n in self.db.scalars(select(PhanViecNhan))}

    def khau(self) -> dict[str, tuple[bool, int | None]]:
        """`{khâu: (đang bật, id bản cấu hình mới nhất)}`; khâu chưa ai sửa thì không có."""
        return {k: (bat, ban) for k, bat, ban in self.db.execute(
            select(PhanViecKhau.khau, PhanViecKhau.bat, PhanViecKhauBan.id)
            .outerjoin(PhanViecKhauBan, (PhanViecKhauBan.khau_id == PhanViecKhau.id)
                       & (PhanViecKhauBan.so_ban == PhanViecKhau.so_ban)))}

    def noi_dung_ban(self, ban_id: int | None) -> dict:
        ban = self.db.get(PhanViecKhauBan, ban_id) if ban_id else None
        return ban.noi_dung if ban else {}

    def viec(self, viec_id: int) -> PhanViec | None:
        return self.db.get(PhanViec, viec_id)

    def viec_cua_nguon_doc(self, loai: str, nguon_id: int) -> list[PhanViec]:
        """Để đọc, không khóa."""
        return list(self.db.scalars(
            select(PhanViec).where(PhanViec.loai_nguon == loai, PhanViec.nguon_id == nguon_id)
            .order_by(PhanViec.id)))

    def viec_cua_nguon(self, loai: str, ids: Sequence[int]) -> list[PhanViec]:
        """Khóa dòng (Postgres): người đang nhận việc phải chờ máy đo xong rồi ghi theo `seq` mới."""
        return list(self.db.scalars(
            select(PhanViec).where(PhanViec.loai_nguon == loai, PhanViec.nguon_id.in_(ids))
            .order_by(PhanViec.id).with_for_update().execution_options(populate_existing=True)))

    def viec_dang_giu(self, user_ids: Sequence[int]) -> list[PhanViec]:
        return list(self.db.scalars(
            select(PhanViec).where(PhanViec.nguoi_id.in_(user_ids), PhanViec.trang_thai == "da_giao")
            .with_for_update().execution_options(populate_existing=True)))

    def them(self, viec: PhanViec) -> PhanViec:
        self.db.add(viec)
        self.db.flush()
        return viec

    def ghi_neu_con(self, viec: PhanViec, seq: int, gia_tri: dict) -> bool:
        """Ghi đè CHỈ khi việc còn đúng số `seq` người gọi đã đọc."""
        n = self.db.execute(
            update(PhanViec).where(PhanViec.id == viec.id, PhanViec.seq == seq).values(**gia_tri)
            .execution_options(synchronize_session=False)).rowcount
        self.db.expire(viec)
        return n == 1

    # --- phép đo lỗi, chờ đo lại ---------------------------------------------------------------

    def ghi_do_lai(self, loai: str, ids: Sequence[int], loi: str) -> None:
        co = {d.ban_ghi_id: d for d in self.db.scalars(
            select(PhanViecDoLai).where(PhanViecDoLai.loai == loai, PhanViecDoLai.ban_ghi_id.in_(ids)))}
        for i in ids:
            if i in co:
                co[i].loi = loi
            else:
                self.db.add(PhanViecDoLai(loai=loai, ban_ghi_id=i, loi=loi))
        self.db.flush()

    def cho_do_lai(self, gioi_han: int) -> list[PhanViecDoLai]:
        """Ít lần hỏng trước, để một chứng từ hỏng mãi không chiếm chỗ của cả lượt."""
        return list(self.db.scalars(
            select(PhanViecDoLai).order_by(PhanViecDoLai.so_lan, PhanViecDoLai.id).limit(gioi_han)
            .with_for_update(skip_locked=True)))

    def bo_do_lai(self, dong: PhanViecDoLai) -> None:
        self.db.delete(dong)
        self.db.flush()

    # --- người ---------------------------------------------------------------------------------

    def ten_nguoi(self, ids: Sequence[int]) -> dict[int, str]:
        return {i: ten or tk for i, ten, tk in self.db.execute(
            select(User.id, User.name, User.username).where(User.id.in_(ids)))}

    def nguoi(self, ids: Sequence[int]) -> dict[int, tuple[int | None, bool]]:
        """`{id: (vai, còn làm việc)}`."""
        return {i: (vai, bat) for i, vai, bat in self.db.execute(
            select(User.id, User.role_id, User.is_active).where(User.id.in_(ids)))}

    def nguoi_chia(self, vai_id: int) -> set[int]:
        return self.nguoi_chia_nhieu([vai_id])[vai_id]

    def nguoi_chia_nhieu(self, vai_ids: Sequence[int], *, lui: bool = True) -> dict[int, set[int]]:
        """Người chia việc của một vai: trưởng phòng của những người giữ vai; không có thì trưởng phòng
        cấp trên; vẫn không có thì người được sửa Quy trình duyệt (`lui=False`: để trống, cho màn cảnh báo)."""
        phong = {i: (cha, truong) for i, cha, truong in self.db.execute(
            select(Department.id, Department.parent_id, Department.head_user_id))}
        cua_vai: dict[int, set[int]] = {}
        for vai, p in self.db.execute(select(User.role_id, User.department_id)
                                      .where(User.role_id.in_(vai_ids), User.is_active.is_(True))):
            cua_vai.setdefault(vai, set()).add(p)
        truong_ids = [t for _c, t in phong.values() if t is not None]
        con_lam = set(self.db.scalars(
            select(User.id).where(User.id.in_(truong_ids), User.is_active.is_(True))))
        du_phong: set[int] | None = None
        ra: dict[int, set[int]] = {}
        for vai in vai_ids:
            o_phong, da_xet, tim = cua_vai.get(vai, set()), set(), set()
            while not tim and (o_phong := {p for p in o_phong if p in phong and p not in da_xet}):
                da_xet |= o_phong
                tim = {phong[p][1] for p in o_phong} & con_lam
                o_phong = {phong[p][0] for p in o_phong}
            if not tim and lui:
                if du_phong is None:
                    du_phong = set(self.db.scalars(
                        select(User.id).join(RolePermission, RolePermission.role_id == User.role_id)
                        .where(RolePermission.module_key == "quy_trinh_duyet", RolePermission.can_update.is_(True),
                               User.is_active.is_(True))))
                tim = du_phong
            ra[vai] = tim
        return ra

    def nguoi_cua_vai(self, vai_id: int) -> set[int]:
        return set(self.db.scalars(select(User.id).where(User.role_id == vai_id, User.is_active.is_(True))))

    def cap_tren(self, vai_id: int) -> set[int]:
        """Trưởng phòng cấp trên của những người chia việc; không có thì người được sửa Quy trình duyệt."""
        chia = self.nguoi_chia(vai_id)
        phong = {i: (cha, truong) for i, cha, truong in self.db.execute(
            select(Department.id, Department.parent_id, Department.head_user_id))}
        con_lam = set(self.db.scalars(select(User.id).where(
            User.id.in_([t for _c, t in phong.values() if t is not None]), User.is_active.is_(True))))
        da_xet: set[int] = set()
        o_phong = {cha for cha, truong in phong.values() if truong in chia}
        while o_phong := {p for p in o_phong if p in phong and p not in da_xet}:
            da_xet |= o_phong
            if tim := {phong[p][1] for p in o_phong} & con_lam - chia:
                return tim
            o_phong = {phong[p][0] for p in o_phong}
        return set(self.db.scalars(
            select(User.id).join(RolePermission, RolePermission.role_id == User.role_id)
            .where(RolePermission.module_key == "quy_trinh_duyet", RolePermission.can_update.is_(True),
                   User.is_active.is_(True))))

    # --- lượt quét -----------------------------------------------------------------------------

    def viec_khoa(self, viec_id: int) -> PhanViec | None:
        return self.db.scalar(select(PhanViec).where(PhanViec.id == viec_id).with_for_update()
                              .execution_options(populate_existing=True))

    def viec_giu_lech_vai(self) -> list[PhanViec]:
        """Việc đang giữ mà người giữ đã khóa hay khác vai nhận: chỗ CÓ THỂ phải về hàng. Còn được giữ hay
        không do `may.khong_con_giu` quyết, nên không cắt số dòng ở đây."""
        return list(self.db.scalars(
            select(PhanViec).join(User, User.id == PhanViec.nguoi_id)
            .where(PhanViec.trang_thai == "da_giao",
                   or_(User.is_active.is_(False), User.role_id.is_(None), User.role_id != PhanViec.vai_id))))

    def viec_cho_bao(self, khaus: Sequence[str], tu: datetime, den: datetime, gioi_han: int) -> list[int]:
        return list(self.db.scalars(
            select(PhanViec.id).where(PhanViec.khau.in_(khaus), PhanViec.trang_thai.in_(("cho", "da_giao")),
                                      PhanViec.den_luc > tu, PhanViec.den_luc <= den)
            .order_by(PhanViec.id).limit(gioi_han)))

    def viec_qua_han(self, luc: datetime, gioi_han: int) -> list[int]:
        return list(self.db.scalars(
            select(PhanViec.id).where(PhanViec.trang_thai.in_(("cho", "da_giao")), PhanViec.han_luc <= luc,
                                      PhanViec.nhac_luc.is_(None))
            .order_by(PhanViec.han_luc).limit(gioi_han)))

    def viec_toi_bao_tren(self, luc: datetime, gioi_han: int) -> list[int]:
        return list(self.db.scalars(
            select(PhanViec.id).where(PhanViec.trang_thai.in_(("cho", "da_giao")), PhanViec.bao_tiep_luc <= luc,
                                      PhanViec.bao_cap_tren_luc.is_(None))
            .order_by(PhanViec.bao_tiep_luc).limit(gioi_han)))

    # --- còn lại của việc ----------------------------------------------------------------------

    def ghi_so(self, so: dict[int, tuple]) -> None:
        if not so:
            return
        co = {d.viec_id: d for d in self.db.scalars(select(PhanViecSo).where(PhanViecSo.viec_id.in_(so)))}
        for i, (con, tien, da, don_vi) in so.items():
            if i in co:
                co[i].con, co[i].tien, co[i].da, co[i].don_vi = con, tien, da, don_vi
            else:
                self.db.add(PhanViecSo(viec_id=i, con=con, tien=tien, da=da, don_vi=don_vi))
        self.db.flush()

    def so_cua(self, ids: Sequence[int]) -> dict[int, PhanViecSo]:
        return {d.viec_id: d for d in self.db.scalars(select(PhanViecSo).where(PhanViecSo.viec_id.in_(ids)))}

    def nguoi_nhan_dot(self, delivery_id: int) -> tuple[int, object] | None:
        """`(người ghi đợt nhận, lúc ghi)`."""
        dong = self.db.execute(
            select(PurchaseDelivery.created_by_user_id, PurchaseDelivery.created_at)
            .where(PurchaseDelivery.id == delivery_id)).first()
        return (dong[0], dong[1]) if dong and dong[0] else None

    def ncc_cua_dot(self, delivery_id: int) -> int | None:
        return self.db.scalar(
            select(PurchaseRequest.supplier_id)
            .join(PurchaseDelivery, PurchaseDelivery.purchase_request_id == PurchaseRequest.id)
            .where(PurchaseDelivery.id == delivery_id))

    def dong_dot(self, delivery_ids: Sequence[int]) -> list[tuple[int, int, float, str]]:
        """`(id đợt, id dòng đợt, số nhận, đơn vị)`."""
        return [(d, i, float(so), dvt) for d, i, so, dvt in self.db.execute(
            select(PurchaseDeliveryLine.delivery_id, PurchaseDeliveryLine.id, PurchaseDeliveryLine.quantity,
                   PurchaseRequestLine.unit)
            .join(PurchaseRequestLine, PurchaseRequestLine.id == PurchaseDeliveryLine.purchase_request_line_id)
            .where(PurchaseDeliveryLine.delivery_id.in_(delivery_ids)))]

    def phieu_nhap(self, loai_dich: str, nguon_ids: Sequence[int]) -> dict[int, list[tuple]]:
        """`{id nguồn: [(id dòng nguồn hoặc None, id phiếu, số phiếu)]}`: phiếu đang lập dở, mới trước.

        Loại không có bước nháp (đợt nhận hàng, hóa đơn bán và mua) trả rỗng."""
        khong_dong = literal(None)
        if loai_dich == "don_hang_ban":
            q = (select(Order.quotation_id, khong_dong, Order.id, Order.order_no)
                 .where(Order.quotation_id.in_(nguon_ids), Order.status == STATUS_DRAFT).order_by(Order.id.desc()))
        elif loai_dich == "lenh_san_xuat":
            q = (select(Lsx.order_id, Lsx.order_line_id, Lsx.id, Lsx.ma)
                 .where(Lsx.order_id.in_(nguon_ids), Lsx.trang_thai.in_((TT_NHAP, TT_CHO_BO_SUNG)))
                 .order_by(Lsx.id.desc()))
        elif loai_dich == "don_mua_hang":
            d = DepartmentPurchaseRequestLine
            q = (select(d.department_request_id, d.id, PurchaseRequest.id, PurchaseRequest.code)
                 .join(PurchaseRequestLine, PurchaseRequestLine.department_request_line_id == d.id)
                 .join(PurchaseRequest, PurchaseRequest.id == PurchaseRequestLine.purchase_request_id)
                 .where(d.department_request_id.in_(nguon_ids),
                        PurchaseRequest.status.in_((PR_DRAFT, PR_REJECTED)))
                 .order_by(PurchaseRequest.id.desc()))
        elif loai_dich == "phieu_giao_hang":
            d = PhieuGiaoHangDong
            q = (select(d.order_id, khong_dong, PhieuGiaoHang.id, PhieuGiaoHang.ma)
                 .join(PhieuGiaoHang, PhieuGiaoHang.id == d.phieu_id)
                 .where(d.order_id.in_(nguon_ids), PhieuGiaoHang.trang_thai.in_((PGH_NHAP, PGH_BI_TRA_LAI)))
                 .distinct().order_by(PhieuGiaoHang.id.desc()))
        elif loai_dich == "phieu_kho":
            q = (select(StockVoucher.request_id, khong_dong, StockVoucher.id, StockVoucher.ma)
                 .where(StockVoucher.request_id.in_(nguon_ids), StockVoucher.trang_thai == VOUCHER_DRAFT)
                 .order_by(StockVoucher.id.desc()))
        elif loai_dich == "phieu_thu":
            p = PaymentReceipt
            q = (select(p.order_id, khong_dong, p.id, p.code)
                 .where(p.order_id.in_(nguon_ids), p.status == PAYMENT_RECEIPT_WAITING).order_by(p.id.desc()))
        elif loai_dich == "phieu_chi":
            p = PaymentVoucher
            q = (select(p.purchase_request_id, khong_dong, p.id, p.code)
                 .where(p.purchase_request_id.in_(nguon_ids), p.status == PAYMENT_VOUCHER_WAITING)
                 .order_by(p.id.desc()))
        else:
            return {}
        ra: dict[int, list[tuple]] = {}
        for nguon, dong, ma, so in self.db.execute(q):
            ra.setdefault(nguon, []).append((dong, ma, so))
        return ra

    # --- đọc cho màn Công việc -----------------------------------------------------------------

    def vai_dang_co_viec(self, *, chi_cho: bool = False) -> set[int]:
        tt = ("cho",) if chi_cho else ("cho", "da_giao")
        return {v for v in self.db.scalars(
            select(PhanViec.vai_id).where(PhanViec.trang_thai.in_(tt)).distinct()) if v is not None}

    def dem_viec(self, user_id: int, chia: Sequence[int], nhan: Sequence[int],
                 khau: Sequence[str]) -> tuple[int, int]:
        """`(việc đang giao cho tôi, việc chờ trong các hàng tôi làm)`."""
        hang = self._hang_cho(chia, nhan)
        cua_toi = and_(PhanViec.nguoi_id == user_id, PhanViec.trang_thai == "da_giao")
        n = {tt: so for tt, so in self.db.execute(
            select(PhanViec.trang_thai, func.count()).where(PhanViec.khau.in_(khau), or_(cua_toi, hang))
            .group_by(PhanViec.trang_thai))}
        return n.get("da_giao", 0), n.get("cho", 0)

    @staticmethod
    def _hang_cho(chia: Sequence[int], nhan: Sequence[int]):
        chung = PhanViec.vai_id.in_(nhan)
        if chia_viec_bat():  # tắt thì hàng cũ ghi "chia" cũng là hàng chung
            chung = and_(chung, PhanViec.hang_cho == "nhan")
        return and_(PhanViec.trang_thai == "cho", or_(PhanViec.vai_id.in_(chia), chung))

    def trang_viec(self, *, khau: Sequence[str], cach_xem: str, user_id: int, chia: Sequence[int],
                   nhan: Sequence[int], vai: int | None, tim: str, qua_han: datetime | None, theo_han: bool,
                   sau: tuple[datetime, int] | None, limit: int) -> list[PhanViec]:
        q = select(PhanViec).where(PhanViec.khau.in_(khau))
        if cach_xem == "mine":
            q = q.where(PhanViec.nguoi_id == user_id, PhanViec.trang_thai == "da_giao")
        elif cach_xem == "done":
            q = q.where(PhanViec.nguoi_id == user_id, PhanViec.trang_thai.in_(("xong", "huy")))
        elif cach_xem == "queue":
            q = q.where(self._hang_cho(chia, nhan))
        else:
            tt = ("cho", "da_giao") if cach_xem == "unit" else ("xong", "huy")
            q = q.where(PhanViec.trang_thai.in_(tt))
        if vai is not None:
            q = q.where(PhanViec.vai_id == vai)
        if tim:
            q = q.where(PhanViec.nguon_so.ilike(f"%{tim}%"))
        if qua_han is not None:
            q = q.where(PhanViec.han_luc <= qua_han)
        if theo_han:  # hạn gần trước; không hạn xếp cuối
            cot = func.coalesce(PhanViec.han_luc, literal(_XA, DateTime(timezone=True)))
            if sau:
                q = q.where(or_(cot > sau[0], and_(cot == sau[0], PhanViec.id > sau[1])))
            q = q.order_by(cot, PhanViec.id)
        else:  # mới tới trước
            cot = PhanViec.den_luc if cach_xem == "queue" else PhanViec.sua_luc
            if sau:
                q = q.where(or_(cot < sau[0], and_(cot == sau[0], PhanViec.id < sau[1])))
            q = q.order_by(cot.desc(), PhanViec.id.desc())
        return list(self.db.scalars(q.limit(limit)))

    def viec_mo_theo_dich(self, loai_dich: str) -> list[PhanViec]:
        return list(self.db.scalars(
            select(PhanViec).where(PhanViec.loai_dich == loai_dich, PhanViec.trang_thai.in_(("cho", "da_giao")))
            .order_by(PhanViec.id).with_for_update().execution_options(populate_existing=True)))

    def dang_mo_theo_nguoi(self, user_ids: Sequence[int]) -> dict[int, int]:
        return {i: n for i, n in self.db.execute(
            select(PhanViec.nguoi_id, func.count())
            .where(PhanViec.nguoi_id.in_(user_ids), PhanViec.trang_thai == "da_giao").group_by(PhanViec.nguoi_id))}

    def nguon_dang_do(self, loai: str, gioi_han: int) -> list[int]:
        """Id chứng từ nguồn còn có thể phải làm, mới trước."""
        if loai == "dot_nhan_hang":
            q = (select(PurchaseDelivery.id)
                 .join(PurchaseRequest, PurchaseRequest.id == PurchaseDelivery.purchase_request_id)
                 .where(PurchaseRequest.status != PR_CANCELLED).order_by(PurchaseDelivery.id.desc()))
        else:
            cot_id, cot_tt, mo = _DO_DANG[loai]
            q = select(cot_id).where(cot_tt.in_(mo)).order_by(cot_id.desc())
        return list(self.db.scalars(q.limit(gioi_han)))

    def don_cua_dot(self, delivery_id: int) -> int | None:
        return self.db.scalar(
            select(PurchaseDelivery.purchase_request_id).where(PurchaseDelivery.id == delivery_id))

    def trang_thai_nguon(self, loai: str, nguon_id: int) -> str | None:
        if loai == "dot_nhan_hang":
            return self.db.scalar(
                select(PurchaseRequest.status)
                .join(PurchaseDelivery, PurchaseDelivery.purchase_request_id == PurchaseRequest.id)
                .where(PurchaseDelivery.id == nguon_id))
        cot_id, _ma, cot_tt, _song = _NGUON[loai]
        return self.db.scalar(select(cot_tt).where(cot_id == nguon_id))

    def ben_va_hang(self, loai: str, ids: Sequence[int]) -> tuple[dict[int, str], dict[int, list[tuple[int, str]]]]:
        """`({id nguồn: bên liên quan}, {id nguồn: [(id dòng, tên món)]})`, hai câu cho cả lô."""
        if loai == "bao_gia":
            ben = (select(Quote.id, func.coalesce(func.nullif(Quote.customer_name_snapshot, ""), Customer.name))
                   .outerjoin(Customer, Customer.id == Quote.customer_id).where(Quote.id.in_(ids)))
            hang = (select(Quote.id, QuoteItem.id, QuoteItem.product_name)
                    .join(QuoteItem, QuoteItem.quote_version_id == Quote.current_version_id)
                    .where(Quote.id.in_(ids)).order_by(QuoteItem.line_no))
        elif loai == "don_hang_ban":
            ben = (select(Order.id, Customer.name).join(Customer, Customer.id == Order.customer_id)
                   .where(Order.id.in_(ids)))
            hang = (select(OrderLine.order_id, OrderLine.id, OrderLine.description)
                    .where(OrderLine.order_id.in_(ids)).order_by(OrderLine.id))
        elif loai == "yeu_cau_mua_hang":
            y, d = DepartmentPurchaseRequest, DepartmentPurchaseRequestLine
            ben = (select(y.id, Department.name).join(Department, Department.id == y.requesting_department_id)
                   .where(y.id.in_(ids)))
            hang = select(d.department_request_id, d.id, d.item_name).where(d.department_request_id.in_(ids)) \
                .order_by(d.id)
        elif loai == "don_mua_hang":
            ben = (select(PurchaseRequest.id, Supplier.name).join(Supplier, Supplier.id == PurchaseRequest.supplier_id)
                   .where(PurchaseRequest.id.in_(ids)))
            d = PurchaseRequestLine
            hang = select(d.purchase_request_id, d.id, d.item_name).where(d.purchase_request_id.in_(ids)) \
                .order_by(d.id)
        elif loai == "dot_nhan_hang":
            ben = (select(PurchaseDelivery.id, Supplier.name)
                   .join(PurchaseRequest, PurchaseRequest.id == PurchaseDelivery.purchase_request_id)
                   .join(Supplier, Supplier.id == PurchaseRequest.supplier_id).where(PurchaseDelivery.id.in_(ids)))
            d = PurchaseDeliveryLine
            hang = (select(d.delivery_id, d.id, PurchaseRequestLine.item_name)
                    .join(PurchaseRequestLine, PurchaseRequestLine.id == d.purchase_request_line_id)
                    .where(d.delivery_id.in_(ids)).order_by(d.id))
        else:  # yeu_cau_kho: tên món nằm ở danh mục
            ben = (select(StockRequest.id, Department.name).join(Department, Department.id == StockRequest.bo_phan_id)
                   .where(StockRequest.id.in_(ids)))
            d = StockRequestLine
            ten = func.coalesce(GiayNguyen.ten, VatTuInAn.ten)
            hang = (select(d.request_id, d.id, ten)
                    .outerjoin(GiayNguyen, and_(d.hang_loai == "giay", GiayNguyen.id == d.hang_id))
                    .outerjoin(VatTuInAn, and_(d.hang_loai == "vat_tu", VatTuInAn.id == d.hang_id))
                    .where(d.request_id.in_(ids)).order_by(d.id))
        ra_hang: dict[int, list[tuple[int, str]]] = {}
        for nguon, dong, ten_mon in self.db.execute(hang):
            ra_hang.setdefault(nguon, []).append((dong, ten_mon or ""))
        return {i: t for i, t in self.db.execute(ben) if t}, ra_hang

    def ten_vai(self, ids: Sequence[int]) -> dict[int, str]:
        return {i: t for i, t in self.db.execute(select(Role.id, Role.name).where(Role.id.in_(ids)))}

    def vai_va_nguoi(self) -> tuple[list[tuple[int, str, str]], list[tuple[int, str, int]]]:
        """`[(id vai, tên vai, tên phòng)]`, `[(id người, tên, id vai)]` của người đang làm."""
        vai = [tuple(r) for r in self.db.execute(
            select(Role.id, Role.name, Department.name).outerjoin(Department, Department.id == Role.department_id)
            .order_by(Department.name, Role.name))]
        nguoi = [(i, ten or tk, v) for i, ten, tk, v in self.db.execute(
            select(User.id, User.name, User.username, User.role_id)
            .where(User.is_active.is_(True), User.role_id.is_not(None)).order_by(User.name, User.id))]
        return vai, nguoi

    def vai_co_o(self, module: str, o: str) -> set[int]:
        """Các vai được tick ô `o` của module."""
        return set(self.db.scalars(select(RolePermission.role_id).where(
            RolePermission.module_key == module, getattr(RolePermission, f"can_{o}").is_(True))))

    # --- lưu cấu hình --------------------------------------------------------------------------

    def khau_de_sua(self, khoa: str) -> PhanViecKhau | None:
        return self.db.scalar(select(PhanViecKhau).where(PhanViecKhau.khau == khoa).with_for_update())

    def nhan_de_sua(self, loai_dich: str) -> PhanViecNhan | None:
        return self.db.scalar(select(PhanViecNhan).where(PhanViecNhan.loai_chung_tu == loai_dich).with_for_update())

    def cac_khau_da_sua(self) -> dict[str, tuple[PhanViecKhau, dict]]:
        q = select(PhanViecKhau, PhanViecKhauBan.noi_dung).outerjoin(
            PhanViecKhauBan, (PhanViecKhauBan.khau_id == PhanViecKhau.id)
            & (PhanViecKhauBan.so_ban == PhanViecKhau.so_ban))
        return {k.khau: (k, nd or {}) for k, nd in self.db.execute(q)}

    def luu(self, obj):
        self.db.add(obj)
        self.db.flush()
        return obj

    def xoa(self, obj) -> None:
        self.db.delete(obj)
        self.db.flush()

    # --- bảng Việc của tôi, Việc phòng ----------------------------------------------------------

    def viec_cua_xem(self, *, khau: Sequence[str], cach_xem: str, user_id: int,
                     vai: int | None) -> list[PhanViec]:
        """Mọi việc của một kiểu xem (`mine`, `done`, `unit`, `unitDone`), chưa lọc chưa cắt."""
        q = select(PhanViec).where(*self._cua_xem(khau, cach_xem, user_id, vai))
        return list(self.db.scalars(q.order_by(PhanViec.id)))

    @staticmethod
    def _cua_xem(khau: Sequence[str], cach_xem: str, user_id: int, vai: int | None) -> list:
        if cach_xem in ("mine", "done"):
            tt = ("da_giao",) if cach_xem == "mine" else ("xong", "huy")
            cua = PhanViec.nguoi_id == user_id
        else:
            # Không chia việc thì tab của vai chỉ là hàng chờ: ai nhận rồi là việc rời hàng.
            mo = ("cho", "da_giao") if chia_viec_bat() else ("cho",)
            tt = mo if cach_xem == "unit" else ("xong", "huy")
            cua = PhanViec.vai_id == vai
        return [PhanViec.khau.in_(khau), cua, PhanViec.trang_thai.in_(tt)]

    def trang_viec_xong(self, *, khau: Sequence[str], cach_xem: str, user_id: int, vai: int | None,
                        chi_khau: Sequence[str], nguoi: int | None, moi_truoc: bool, bo_qua: int,
                        lay: int) -> tuple[list[PhanViec], int]:
        """Một trang của `done`/`unitDone` theo giờ xong, lọc và cắt ngay trong câu truy vấn, kèm tổng số dòng.
        Lịch sử chỉ dài thêm nên không đọc hết lên rồi mới cắt."""
        dk = self._cua_xem(khau, cach_xem, user_id, vai)
        if chi_khau:
            dk.append(PhanViec.khau.in_(chi_khau))
        if nguoi is not None:
            dk.append(PhanViec.nguoi_id == nguoi)
        tong = self.db.scalar(select(func.count()).select_from(PhanViec).where(*dk)) or 0
        luc = func.coalesce(PhanViec.xong_luc, PhanViec.sua_luc)
        thu_tu = (luc.desc(), PhanViec.id.desc()) if moi_truoc else (luc.asc(), PhanViec.id.asc())
        q = select(PhanViec).where(*dk).order_by(*thu_tu).offset(bo_qua).limit(lay)
        return list(self.db.scalars(q)), tong

    def khau_cua_xem(self, *, khau: Sequence[str], cach_xem: str, user_id: int, vai: int | None) -> list[str]:
        """Những khâu đang có việc trong kiểu xem, cho bộ lọc "Loại việc"."""
        return list(self.db.scalars(
            select(PhanViec.khau).where(*self._cua_xem(khau, cach_xem, user_id, vai)).distinct()))

    def ngay_nguon(self, loai: str, ids: Sequence[int]) -> dict[int, date]:
        """Ngày cần ghi trên chứng từ nguồn: giao đơn bán, cần mua, hàng về, cần cấp kho."""
        cot_id, cot_ngay = {
            "don_hang_ban": (Order.id, Order.delivery_committed_date),
            "yeu_cau_mua_hang": (DepartmentPurchaseRequest.id, DepartmentPurchaseRequest.needed_date),
            "don_mua_hang": (PurchaseRequest.id, PurchaseRequest.expected_receipt_date),
            "yeu_cau_kho": (StockRequest.id, StockRequest.ngay_can),
        }[loai]
        return {i: d for i, d in self.db.execute(select(cot_id, cot_ngay).where(cot_id.in_(ids))) if d is not None}

    def truong_phong(self, ids: Sequence[int]) -> set[int]:
        """Trong `ids`, ai đang đứng tên trưởng phòng."""
        return set(self.db.scalars(select(Department.head_user_id).where(Department.head_user_id.in_(ids))))
