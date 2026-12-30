"""Phiếu giao hàng (docs/superpowers/specs/2026-12-24-phieu-giao-hang-design.md).

Đầu phiếu nằm TRÊN các bảng đang có: mỗi đơn trong phiếu vẫn một yêu cầu giao + một chuyến ẩn (đơn
thương mại: một lượt xuất), cả phiếu chung MỘT đề nghị xuất kho. Luật số lượng gọi lại của
`DeliveryService` và `LuotXuatService`, không chép.

Không commit: router commit rồi mới báo kho.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ...models.customer import Customer
from ...models.delivery import LG_DA_HUY, YC_DA_HUY
from ...models.kho_hang import KhoHang
from ...models.order import SOURCE_THUONG_MAI, STATUS_CANCELLED, STATUS_ORDERED, Order
from ...models.phieu_giao_hang import (
    PGH_BI_TRA_LAI, PGH_CHO_DUYET, PGH_DA_GUI_KHO, PGH_DA_HUY, PGH_NHAP, PhieuGiaoHang,
    PhieuGiaoHangDong,
)
from ...models.thuong_mai import LXTM_HUY
from ...models.user import User
from ...phan_he import GIAO_HANG_HP, tat
from ...repositories.audit_repo import AuditLogRepository
from ...repositories.loc_danh_sach import hom_nay_vn
from ...repositories.phieu_giao_hang_repo import PhieuGiaoHangRepository
from ...repositories.rbac_repo import RoleRepository
from ...repositories.stock_lot_repo import StockLotRepository, goc_cua
from ...repositories.thuong_mai_repo import ThuongMaiRepository
from ..delivery_service import DeliveryError, DeliveryService
from ..dinh_dang import so_vn
from ..giao_hang_hp import phuong_thuc as cach_giao
from ..hoa_don_ban.sua_xuat import LoiSuaSoXuat
from ..kho_thanh_pham import id_kho_thanh_pham
from ..rbac_service import AuthorizationService
from ..stock_request_service import StockRequestError
from ..thanh_pham_khai_bao import CumBan, cum_ban
from ..thuong_mai.don_thuong_mai import DonThuongMaiError, ma_dvt_cua_dong
from ..thuong_mai.luot_xuat import LuotXuatService, kho_xuat_thuong_mai
from .kho import SoDong, _Phieu, kiem_hoa_don, so_kho

_SUA_DUOC = (PGH_NHAP, PGH_BI_TRA_LAI)
_MOI_TRANG = 20
LOAI_DUYET = "phieu_giao_hang"


_CHUA_CO_HO_SO = ("Tài khoản của bạn chưa gắn hồ sơ nhân viên nên chưa xuất hàng được. "
                  "Nhờ Nhân sự gắn hồ sơ rồi bấm lại.")


class PhieuGiaoHangError(Exception):
    pass


class PhieuGiaoHangNotFound(PhieuGiaoHangError):
    pass


class PhieuGiaoHangConflict(PhieuGiaoHangError):
    """Người khác vừa đổi phiếu."""


class PhieuGiaoHangService:
    def __init__(self, db: Session, *, delivery: DeliveryService, stock_requests) -> None:
        """`delivery` phải là bản KHÔNG nối service kho: lên chuyến thì không tự gửi kho, phiếu gom mọi
        chuyến vào một đề nghị."""
        self.db = db
        self.delivery = delivery
        self.stock_requests = stock_requests
        self.repo = PhieuGiaoHangRepository(db)
        self.orders = delivery.orders

    def len_xe(self, id, *, dong_id: int, len_xe: bool, actor, scope) -> None:
        """Tick một món đã lên xe. Không đổi nội dung phiếu nên không nhảy bản sửa."""
        p = self._phieu(id, actor=actor, scope=scope, khoa=True)
        if p.trang_thai == PGH_DA_HUY:
            raise PhieuGiaoHangError("Phiếu đã hủy.")
        from .doc import CHO_HOA_DON, XUAT_MOT_PHAN, PhieuGiaoHangDocService, _so_hien

        so = PhieuGiaoHangDocService(self).repo.so_cua(p.id)
        if _so_hien(p, *so, hom_nay=hom_nay_vn())["trang_thai_hien"] not in (XUAT_MOT_PHAN, CHO_HOA_DON):
            raise PhieuGiaoHangError("Kho chưa xuất hàng của phiếu này nên chưa tick lên xe được.")
        d = next((x for x in p.dong if x.id == dong_id), None)
        if d is None:
            raise PhieuGiaoHangNotFound("Không tìm thấy dòng hàng trên phiếu")
        d.gio_len_xe = datetime.now(timezone.utc) if len_xe else None
        viec = "Đã lên xe một món" if len_xe else "Bỏ đánh dấu lên xe một món"
        self._nhat_ky(actor, "len_xe", p, f"{viec} của phiếu {p.ma}")
        self.db.flush()

    # ===================================================================== Đọc để lập phiếu
    def don_lay_duoc(self, *, actor, scope, khach_id=None, q=None, trang=1, order_id=None) -> dict:
        if order_id is not None:  # ngăn đơn bán mở phiếu mới với đúng đơn này
            don = self._don_duoc_xem(order_id, actor=actor, scope=scope)
            orders = [don] if don.status == STATUS_ORDERED else []
        else:
            orders = self.orders.da_chot_trong_pham_vi(scope=scope, actor=actor, khach_id=khach_id, q=q)
        so = self._so_giao_cua(orders)
        con = [o for o in orders if any(c_con > 0 for _dat, _da, c_con in so[o.id])]
        trang = max(1, int(trang or 1))
        cua_trang = con[(trang - 1) * _MOI_TRANG: trang * _MOI_TRANG]
        khach = self.repo.khach_theo_id(o.customer_id for o in cua_trang)
        items = []
        for o in cua_trang:
            dat = sum(d for d, _da, _con in so[o.id])
            items.append({
                "order_id": o.id, "order_no": o.order_no, "khach_id": o.customer_id,
                "khach_ten": getattr(khach.get(o.customer_id), "name", None), "po_khach": o.customer_po_no,
                "khach_ma_so_thue": getattr(khach.get(o.customer_id), "tax_code", None),
                "khach_dia_chi": getattr(khach.get(o.customer_id), "address", None),
                "dia_chi_giao": o.delivery_address, "nguoi_nhan": o.delivery_contact_name,
                "sdt_nguoi_nhan": o.delivery_contact_phone,
                "thuong_mai": o.source_type == SOURCE_THUONG_MAI,
                "ngay_dat": o.ordered_at or o.created_at, "ngay_hen": o.delivery_committed_date,
                "da_giao_pct": round(100 * sum(da for _d, da, _con in so[o.id]) / dat) if dat else 0,
            })
        return {"items": items, "total": len(con), "trang": trang}

    def _so_giao_cua(self, orders: list[Order]) -> dict[int, list[tuple[int, int, int]]]:
        """`{order_id: [(đặt, đã giao, còn phải giao)]}` theo cụm, đọc theo lô, không tính tồn."""
        sx = [o for o in orders if o.source_type != SOURCE_THUONG_MAI]
        ra = {oid: [(c.so_luong, da, con) for c, da, con in ds]
              for oid, ds in self.delivery.so_giao_nhieu(sx).items()}
        thuong_mai = [o for o in orders if o.source_type == SOURCE_THUONG_MAI]
        if not thuong_mai:
            return ra
        tm = ThuongMaiRepository(self.db)
        ids = [o.id for o in thuong_mai]
        da_dung, da_xuat = tm.da_dung_theo_dong_nhieu_don(ids), tm.da_xuat_theo_dong(ids)
        cho = self._tm_cho_duyet()
        for o in thuong_mai:
            ra[o.id] = [(int(c.dong_dau.qty or 0), da_xuat.get(c.dong_dau.id, 0),
                         max(0, int(c.dong_dau.qty or 0) - da_dung.get(c.dong_dau.id, 0) - cho.get(c.dong_dau.id, 0)))
                        for c in cum_ban(o)]
        return ra

    def _tm_cho_duyet(self) -> dict[int, int]:
        cho: dict[int, int] = {}
        for _oid, lid, so, _kho in self.repo.dong_cho_duyet():
            cho[lid] = cho.get(lid, 0) + so
        return cho

    def kho_xuat(self) -> dict:
        """Kho chọn được trên phiếu: đơn sản xuất chỉ Kho thành phẩm, đơn thương mại là các kho thương mại."""
        tp = id_kho_thanh_pham(self.db)
        kho = self.db.get(KhoHang, tp) if tp is not None else None
        return {"san_xuat": [{"id": kho.id, "ten": kho.ten}] if kho else [],
                "thuong_mai": [{"id": i, "ten": ten} for i, ten in self.repo.kho_thuong_mai()]}

    def hang_cua_don(self, *, order_ids, actor, scope, kho_id=None, xem_tien=False) -> list[dict]:
        orders = [self._don_duoc_xem(i, actor=actor, scope=scope) for i in dict.fromkeys(order_ids)]
        for o in orders:
            self._chan_don_chua_giao_duoc(o)
        hang = self._hang(orders, kho_id=kho_id)
        ma = self.repo.ma_mat_hang(h["hang_id"] for ds in hang.values() for h in ds)
        ra = []
        for o in orders:
            for h in hang[o.id]:
                dong = {k: h[k] for k in ("order_line_id", "ten", "dvt", "con_phai_giao", "giao_duoc", "ton",
                                          "ton_khoa", "ton_kha_dung", "he_so")}
                dong["ma_hang"] = ma.get(h["hang_id"])
                dong.update(order_id=o.id, order_no=o.order_no, dia_chi_giao=o.delivery_address,
                            nguoi_nhan=o.delivery_contact_name, sdt_nguoi_nhan=o.delivery_contact_phone)
                if xem_tien:
                    dong.update(_tien_form(h["cum"]))
                ra.append(dong)
        return ra

    def hang_de_giao(self, orders: list[Order]) -> dict[int, list[dict]]:
        """Số còn phải giao và giao được của từng đơn (mọi kho), cho khâu phân việc."""
        return self._hang(orders, kho_id=None)

    def _hang(self, orders: list[Order], *, kho_id) -> dict[int, list[dict]]:
        """`{order_id: [cụm]}` — đặt, đã giao, còn phải giao, giao được, tồn. Đơn sản xuất đọc đúng
        luật của màn đơn (`nguon_giao_theo_cum_nhieu`)."""
        ra: dict[int, list[dict]] = {}
        sx = [o for o in orders if o.source_type != SOURCE_THUONG_MAI]
        for oid, cac_cum in (self.delivery.nguon_giao_theo_cum_nhieu(sx) if sx else {}).items():
            ra[oid] = [{
                "cum": n["cum"], "order_line_id": n["cum"].dong_dau.id, "ten": n["cum"].ten,
                "dvt": _dvt(n["cum"]), "dat": n["dat"], "da_giao": n["da_giao"],
                "con_phai_giao": n["con_phai_giao"], "giao_duoc": n["giao_duoc"], "ton": n["ton_that"],
                # Hai dòng cùng `ton_khoa` ăn chung một số tồn (đã trừ phần các yêu cầu giao đang giữ).
                "hang_id": n["tp_id"], "ton_khoa": f"tp:{n['tp_id']}" if n["tp_id"] else None,
                "ton_kha_dung": n["con_kho"], "he_so": 1,
            } for n in cac_cum]
        for o in orders:
            if o.source_type == SOURCE_THUONG_MAI:
                ra[o.id] = self._hang_thuong_mai(o, kho_id)
        return ra

    def _hang_thuong_mai(self, order: Order, kho_id) -> list[dict]:
        tm = ThuongMaiRepository(self.db)
        da_dung, da_xuat = tm.da_dung_theo_dong(order.id), tm.da_xuat_theo_dong([order.id])
        cho = self._tm_cho_duyet()
        ra = []
        for c in cum_ban(order):
            ln = c.dong_dau
            con = max(0, int(ln.qty or 0) - da_dung.get(ln.id, 0) - cho.get(ln.id, 0))
            ton = self._ton_thuong_mai(int(ln.hang_thuong_mai_id), kho_id)
            he_so = self._he_so_goc(ln)
            duoc = int(max(0.0, ton["ton"] - ton["giu"]) / he_so + 1e-9)
            ra.append({"cum": c, "order_line_id": ln.id, "ten": c.ten, "dvt": _dvt(c),
                       "dat": int(ln.qty or 0), "da_giao": da_xuat.get(ln.id, 0),
                       "con_phai_giao": con, "giao_duoc": min(con, duoc),
                       "ton": round(ton["ton"] / he_so, 3),
                       "hang_id": int(ln.hang_thuong_mai_id), "ton_khoa": f"tm:{ln.hang_thuong_mai_id}",
                       "ton_kha_dung": max(0.0, ton["ton"] - ton["giu"]), "he_so": he_so})
        return ra

    def _he_so_goc(self, order_line) -> float:
        """Một đơn vị của dòng đơn bằng mấy đơn vị gốc của mặt hàng (tồn kho đếm theo gốc)."""
        dvt = ma_dvt_cua_dong(self.db, order_line)
        if not dvt:
            raise PhieuGiaoHangError(f"«{order_line.description}» thiếu đơn vị tính.")
        qd = self.stock_requests.hang.quy_ve_goc("vat_tu", int(order_line.hang_thuong_mai_id), dvt, 1.0)
        return float(qd["sl_goc"]) or 1.0

    def _ton_thuong_mai(self, hang_id: int, kho_id) -> dict:
        """Tồn (đơn vị gốc) của mặt hàng ở kho chọn và phần đang chờ xuất / chờ duyệt. Chưa chọn kho thì
        cộng mọi kho thương mại."""
        theo_kho = StockLotRepository(self.db).on_hand_by_kho([("vat_tu", hang_id)]).get(("vat_tu", hang_id), {})
        kho = [int(kho_id)] if kho_id else [k for k in theo_kho
                                            if getattr(self.db.get(KhoHang, k), "la_kho_thuong_mai", False)]
        giu = 0.0
        for k in kho:
            for rl in self.repo.tm_dong_cho_xuat(k, [hang_id]):
                con = float(rl.sl_de_nghi) - float(rl.sl_da_ung or 0)
                if con > 0:
                    qd = self.stock_requests.hang.quy_ve_goc(rl.hang_loai, rl.hang_id, rl.dvt, con)
                    giu += float(qd["sl_goc"])
        for _oid, lid, so, k in self.repo.dong_cho_duyet():
            if k in kho:
                ln = self.orders.get_line(lid)
                if ln is not None and ln.hang_thuong_mai_id == hang_id:
                    giu += so * self._he_so_goc(ln)
        return {"ton": sum(float(theo_kho.get(k, 0.0)) for k in kho), "giu": giu}

    # ===================================================================== Lập, sửa
    def luu(self, *, id, data: dict, ban, actor, scope) -> PhieuGiaoHang:
        """Lưu NHÁP. Chưa kiểm số còn lại hay tồn: nháp không giữ hàng, kiểm lúc xác nhận."""
        phieu = None
        if id is not None:
            phieu = self._phieu_de_ghi(id, ban=ban, actor=actor, scope=scope)
            if phieu.trang_thai not in _SUA_DUOC:
                raise PhieuGiaoHangError("Phiếu đã xác nhận hoặc đã hủy nên không sửa được.")
        khach_id = int(data["customer_id"])
        if self.db.get(Customer, khach_id) is None:
            raise PhieuGiaoHangError("Chọn khách hàng cho phiếu.")
        orders: dict[int, Order] = {}
        for d in data["dong"]:
            oid = int(d["order_id"])
            if oid not in orders:
                orders[oid] = self._don_duoc_xem(oid, actor=actor, scope=scope)
        if not orders:
            raise PhieuGiaoHangError("Phiếu chưa có mặt hàng nào.")
        self._chan_don(list(orders.values()), khach_id)
        kho_id = self._kho_cua_phieu(list(orders.values()), data.get("kho_id"))
        dong = self._gom_dong(orders, data["dong"])

        if phieu is None:
            phieu = PhieuGiaoHang(ma=self.repo.cap_ma(), nguoi_lap_id=actor.id, ban_sua=1, trang_thai=PGH_NHAP)
            self.db.add(phieu)
            viec = "lap"
        else:
            phieu.dong.clear()
            phieu.ban_sua += 1
            viec = "sua"
        phieu.customer_id, phieu.kho_id, phieu.ngay_giao = khach_id, kho_id, data["ngay_giao"]
        phieu.dia_chi = (data.get("dia_chi") or "").strip() or next(iter(orders.values())).delivery_address or ""
        for cot in ("nguoi_nhan", "sdt_nguoi_nhan", "bien_so_xe", "ghi_chu"):
            setattr(phieu, cot, (data.get(cot) or "").strip() or None)
        for tt, (oid, cum, so) in enumerate(dong):
            phieu.dong.append(PhieuGiaoHangDong(order_id=oid, order_line_id=cum.dong_dau.id,
                                                so_luong=so, thu_tu=tt))
        self.db.flush()
        pt = data.get("phuong_thuc")
        if not tat(GIAO_HANG_HP):
            self._ghi_cach_giao(phieu, pt, actor=actor)
        self._nhat_ky(actor, viec, phieu, f"{'Lập' if viec == 'lap' else 'Sửa'} phiếu {phieu.ma}")
        return phieu

    def _ghi_cach_giao(self, phieu: PhieuGiaoHang, pt: dict | None, *, actor) -> None:
        """Bản cài Hà Phương: ghi cách giao, rồi để ô biển số theo xe đã chọn."""
        so_cu = cach_giao.bien_so_xe_cua_phieu(self.db, phieu.id)
        if pt is not None:
            try:
                cach_giao.ghi_phieu(self.db, phieu.id, actor=actor, pt=pt)
            except cach_giao.PhuongThucLoi as e:
                raise PhieuGiaoHangError(str(e)) from None
        so_moi = cach_giao.bien_so_xe_cua_phieu(self.db, phieu.id)
        if so_moi:
            phieu.bien_so_xe = so_moi
        elif so_cu and phieu.bien_so_xe == so_cu:
            phieu.bien_so_xe = None

    def _chan_thieu_cach_giao(self, phieu: PhieuGiaoHang) -> None:
        """Bản cài Hà Phương: gửi kho hay gửi duyệt đều bắt đủ cách giao."""
        if tat(GIAO_HANG_HP):
            return
        try:
            cach_giao.kiem_phieu(self.db, phieu.id)
        except cach_giao.PhuongThucLoi as e:
            raise PhieuGiaoHangError(str(e)) from None

    def _chan_thieu_dia_chi(self, phieu: PhieuGiaoHang, *, thuong_mai: bool) -> None:
        """Địa chỉ lấy ở PHIẾU. Khách tự lấy hàng (không cần giao) thì không đòi; bản cài không ghi
        cách giao thì đơn sản xuất luôn đi giao."""
        can = not thuong_mai if tat(GIAO_HANG_HP) else cach_giao.can_dia_chi(self.db, phieu.id)
        if can and not (phieu.dia_chi or "").strip():
            raise PhieuGiaoHangError("Gõ địa chỉ giao trên phiếu.")

    def tu_lap_thuong_mai(self, order: Order, *, kho_id: int, actor,
                          phuong_thuc: dict | None = None) -> tuple[PhieuGiaoHang, object]:
        """Đơn thương mại đặt "xuất ngay khi chốt": lập phiếu và xác nhận luôn, trả `(phiếu, đề nghị kho)`.

        Việc của hệ sau khi người bán đã chốt đơn nên không đòi ô của Phiếu giao hàng. Tồn kiểm TRƯỚC khi
        tạo đề nghị; thiếu thì người gọi rollback, không còn phiếu hay đề nghị treo. Không commit."""
        phieu = self.luu(id=None, ban=None, actor=actor, scope="all", data={
            "customer_id": order.customer_id, "ngay_giao": hom_nay_vn(), "kho_id": kho_id,
            "dia_chi": order.delivery_address, "nguoi_nhan": order.delivery_contact_name,
            "sdt_nguoi_nhan": order.delivery_contact_phone, "phuong_thuc": phuong_thuc,
            "dong": [{"order_id": order.id, "order_line_id": c.dong_dau.id, "so_luong": int(c.dong_dau.qty or 0)}
                     for c in cum_ban(order)]})
        return self.xac_nhan(phieu.id, ban=phieu.ban_sua, actor=actor, scope="all")

    def _gom_dong(self, orders: dict[int, Order], dong: list[dict]) -> list[tuple[int, CumBan, int]]:
        """Mỗi cụm bán một dòng (ruột và bìa là một). Gửi nhiều dòng của một cụm thì số phải bằng nhau."""
        cum_cua = {oid: {ln.id: c for c in cum_ban(o) for ln in c.dong} for oid, o in orders.items()}
        gom: dict[tuple[int, int], tuple[int, CumBan, int]] = {}
        for d in dong:
            oid, lid, so = int(d["order_id"]), int(d["order_line_id"]), int(d["so_luong"])
            cum = cum_cua[oid].get(lid)
            if cum is None:
                raise PhieuGiaoHangError(f"Dòng hàng không thuộc đơn {orders[oid].order_no}.")
            if so <= 0:
                raise PhieuGiaoHangError(f"Số giao của «{cum.ten}» phải lớn hơn 0.")
            khoa = (oid, cum.dong_dau.id)
            if khoa in gom and gom[khoa][2] != so:
                raise PhieuGiaoHangError(f"Các phần của «{cum.ten}» giao cùng nhau — số lượng phải bằng nhau.")
            gom[khoa] = (oid, cum, so)
        return list(gom.values())

    def _don_duoc_xem(self, order_id: int, *, actor, scope) -> Order:
        order = self.orders.get_by_id(int(order_id))
        if order is None or not self.orders.can_access(order=order, scope=scope, actor=actor):
            raise PhieuGiaoHangNotFound("Không tìm thấy đơn hàng bán")
        return order

    @staticmethod
    def _chan_don_chua_giao_duoc(order: Order) -> None:
        if order.status == STATUS_CANCELLED:
            raise PhieuGiaoHangError(f"Đơn {order.order_no} đã hủy.")
        if order.status != STATUS_ORDERED:
            raise PhieuGiaoHangError(f"Đơn {order.order_no} chưa chốt.")

    def _chan_don(self, orders: list[Order], khach_id: int) -> None:
        for o in orders:
            self._chan_don_chua_giao_duoc(o)
            if o.customer_id != khach_id:
                raise PhieuGiaoHangError(
                    f"Đơn {o.order_no} là của khách khác. Một phiếu chỉ giao cho một khách.")
        if len({o.source_type == SOURCE_THUONG_MAI for o in orders}) > 1:
            raise PhieuGiaoHangError(
                "Đơn thương mại và đơn sản xuất xuất từ hai kho khác nhau nên không chung một phiếu.")

    def _kho_cua_phieu(self, orders: list[Order], kho_id) -> int | None:
        if orders[0].source_type == SOURCE_THUONG_MAI:
            try:
                return kho_xuat_thuong_mai(self.db, kho_id).id
            except DonThuongMaiError as e:
                raise PhieuGiaoHangError(str(e)) from None
        tp = id_kho_thanh_pham(self.db)
        if kho_id and tp is not None and int(kho_id) != tp:
            raise PhieuGiaoHangError("Đơn sản xuất xuất từ Kho thành phẩm.")
        return tp

    # ===================================================================== Xác nhận, gửi kho
    def xac_nhan(self, id, *, ban, actor, scope) -> tuple[PhieuGiaoHang, object]:
        """Trả `(phiếu, đề nghị kho)`. Loại đang bật duyệt thì phiếu sang chờ duyệt, đề nghị là None."""
        from ..duyet import may
        from ..duyet.dang_ky import LoiDuyet

        phieu = self._phieu_de_ghi(id, ban=ban, actor=actor, scope=scope)
        if phieu.trang_thai not in _SUA_DUOC:
            raise PhieuGiaoHangError("Phiếu này đã xác nhận hoặc đã hủy.")
        for d in phieu.dong:
            order = self.orders.get_by_id(d.order_id)
            if not self.orders.can_access(order=order, scope=scope, actor=actor):
                raise PhieuGiaoHangError(
                    f"Bạn không còn quyền xem đơn {order.order_no} nên không xác nhận được phiếu. "
                    "Bỏ đơn đó khỏi phiếu.")
        phieu.nguoi_xac_nhan_id = actor.id
        phieu.xac_nhan_luc = datetime.now(timezone.utc)
        phieu.ban_sua += 1
        self.db.flush()  # bộ máy duyệt khóa và đọc lại dòng phiếu
        phieu._qua_xac_nhan = True  # báo kho do router làm sau commit, loại duyệt khỏi báo nữa
        try:
            may.gui_duyet(self.db, LOAI_DUYET, phieu.id, actor=actor)
        except LoiDuyet as e:
            raise PhieuGiaoHangError(e.message) from None
        finally:
            phieu._qua_xac_nhan = False
        return phieu, phieu.__dict__.pop("_de_nghi", None)

    def kiem_gui(self, phieu: PhieuGiaoHang, *, actor) -> None:
        """Kiểm lúc gửi ĐI DUYỆT: từ đó phiếu giữ hàng nên không được xin quá số còn lại hay quá tồn.
        Gửi thẳng kho thì `gui_kho` kiểm bằng cách lập thật."""
        orders = {d.order_id: self.orders.get_by_id(d.order_id) for d in phieu.dong}
        self._chan_don(list(orders.values()), phieu.customer_id)
        phieu.kho_id = self._kho_cua_phieu(list(orders.values()), phieu.kho_id)
        self._chan_thieu_cach_giao(phieu)
        try:
            self.delivery._chan_ngay_qua_khu(phieu.ngay_giao)
        except DeliveryError as e:
            raise PhieuGiaoHangError(str(e)) from None
        thuong_mai = next(iter(orders.values())).source_type == SOURCE_THUONG_MAI
        self._chan_thieu_dia_chi(phieu, thuong_mai=thuong_mai)
        if not thuong_mai and self.delivery.employees.get_by_user_id(actor.id) is None:
            raise PhieuGiaoHangError(_CHUA_CO_HO_SO)
        self.repo.khoa_khach(phieu.customer_id)
        self.repo.khoa_kho(phieu.kho_id)
        hang = self._hang(list(orders.values()), kho_id=phieu.kho_id)
        theo_dong = {(oid, h["order_line_id"]): h for oid, ds in hang.items() for h in ds}
        can: dict[str, list] = {}
        for d in phieu.dong:
            h, no = theo_dong[(d.order_id, d.order_line_id)], orders[d.order_id].order_no
            if d.so_luong > h["con_phai_giao"]:
                raise PhieuGiaoHangError(
                    f"«{h['ten']}» của đơn {no} chỉ còn phải giao {so_vn(h['con_phai_giao'])}.")
            if h["ton_khoa"] is None:
                raise PhieuGiaoHangError(f"«{h['ten']}» của đơn {no} chưa có hàng trong kho.")
            g = can.setdefault(h["ton_khoa"], [h["ten"], 0.0, h["ton_kha_dung"], h["he_so"]])
            g[1] += d.so_luong * h["he_so"]
        for ten, sl, con, he_so in can.values():
            if sl > con + 1e-9:
                raise PhieuGiaoHangError(
                    f"Kho chỉ còn giao được {so_vn(int(max(0, con) / he_so + 1e-9))} «{ten}», "
                    f"phiếu cần {so_vn(int(sl / he_so + 0.5))}.")

    def gui_kho(self, phieu: PhieuGiaoHang, *, actor, sau_duyet: bool = False):
        """Một đề nghị xuất cho cả phiếu. Duyệt xong cũng gọi hàm này (`sau_duyet`): qua ngày giao thì không
        từ chối, ngày cần gửi kho là ngày muộn hơn giữa ngày giao và hôm nay, ngày trên phiếu giữ nguyên.

        Kiểm số bằng cách LẬP THẬT từng yêu cầu giao: đơn sau thấy phần đơn trước vừa giữ, nên hai đơn
        cùng mặt hàng không lấy quá tồn. Lỗi ở giữa thì người gọi rollback, không còn gì."""
        orders = {d.order_id: self.orders.get_by_id(d.order_id) for d in phieu.dong}
        self._chan_don(list(orders.values()), phieu.customer_id)
        phieu.kho_id = self._kho_cua_phieu(list(orders.values()), phieu.kho_id)
        if not sau_duyet:  # duyệt xong thì không xét lại: đã kiểm lúc gửi duyệt
            self._chan_thieu_cach_giao(phieu)
        self.repo.khoa_khach(phieu.customer_id)
        self.repo.khoa_kho(phieu.kho_id)
        # Rời "chờ duyệt" TRƯỚC khi đếm, không thì phiếu tự giữ hàng của chính mình.
        phieu.trang_thai = PGH_DA_GUI_KHO
        self.db.flush()
        ngay_can = max(phieu.ngay_giao, hom_nay_vn()) if sau_duyet else phieu.ngay_giao
        try:
            self.delivery._chan_ngay_qua_khu(ngay_can)
            thuong_mai = next(iter(orders.values())).source_type == SOURCE_THUONG_MAI
            if not sau_duyet:
                self._chan_thieu_dia_chi(phieu, thuong_mai=thuong_mai)
            if thuong_mai:
                lines, noi_lai = self._lap_thuong_mai(phieu, orders, actor=actor)
            else:
                lines, noi_lai = self._lap_san_xuat(phieu, orders, actor=actor, ngay_can=ngay_can)
            req = self.stock_requests.create(
                user=actor, loai="XUAT", lines=lines, kho_id=phieu.kho_id, ngay_can=ngay_can,
                ghi_chu=phieu.ghi_chu, phieu_giao_hang_id=phieu.id, commit=False)
            noi_lai(req)
        except (DeliveryError, DonThuongMaiError, StockRequestError) as e:
            raise PhieuGiaoHangError(str(e)) from None
        self.db.flush()
        return req

    def _lap_san_xuat(self, phieu, orders, *, actor, ngay_can):
        emp = self.delivery.employees.get_by_user_id(actor.id)
        if emp is None:
            raise PhieuGiaoHangError(_CHUA_CO_HO_SO)
        lines, chuyen = [], []
        for oid, order in orders.items():
            dong = [d for d in phieu.dong if d.order_id == oid]
            # Quyền xem đơn đã kiểm ở `xac_nhan`; ở đây là việc của hệ (kể cả sau khi duyệt xong).
            yc = self.delivery.tao_yeu_cau(
                order_id=oid, ngay_can_giao=ngay_can, actor=actor, scope="all",
                lines=[{"order_line_id": d.order_line_id, "qty": d.so_luong} for d in dong],
                noi_nhan=(phieu.dia_chi or "", phieu.nguoi_nhan, phieu.sdt_nguoi_nhan))["request"]
            yc.phieu_giao_hang_id = phieu.id
            trip = self.delivery.len_ke_hoach(
                request_id=yc.id, employee_id=emp.id, actor=actor,
                ghi_chu_phan_cong=f"Phiếu giao hàng {phieu.ma}", scope="all", bao=False)["trip"]
            trip.phieu_giao_hang_id = phieu.id
            dong_phieu = {d.order_line_id: d.id for d in dong}
            for ln in self.delivery.hang_can_xuat(trip):
                lines.append({**ln, "phieu_giao_hang_dong_id": dong_phieu[ln["order_line_id"]]})
            chuyen.append(trip)
        self._chan_thieu_ton_cong_lai(lines, phieu.kho_id)

        def noi_lai(req):
            for trip in chuyen:
                self.delivery._doi_trang_thai(trip, "dang_chuan_bi", actor=actor,
                                              ghi_chu=f"Yêu cầu xuất kho {req.ma}")

        return lines, noi_lai

    def _chan_thieu_ton_cong_lai(self, lines: list[dict], kho_id) -> None:
        cong: dict[tuple, dict] = {}
        for ln in lines:
            k = (ln["hang_loai"], ln["hang_id"])
            g = cong.setdefault(k, {**ln, "sl_de_nghi": 0})
            g["sl_de_nghi"] += ln["sl_de_nghi"]
        self.delivery._chan_thieu_ton(list(cong.values()), kho_id)

    def _lap_thuong_mai(self, phieu, orders, *, actor):
        kho = self.db.get(KhoHang, phieu.kho_id)
        self._chan_thieu_thuong_mai(phieu, orders, kho)
        svc = LuotXuatService(self.db, request_service=self.stock_requests)
        lines, luot = [], []
        for oid, order in orders.items():
            dong = [d for d in phieu.dong if d.order_id == oid]
            moi, req_lines = svc.tao(
                order=order, actor=actor, kho_id=kho.id, ghi_chu=phieu.ghi_chu, gui_kho=False,
                lines=[{"order_line_id": d.order_line_id, "qty": d.so_luong} for d in dong])
            moi.phieu_giao_hang_id = phieu.id
            dong_phieu = {d.order_line_id: d.id for d in dong}
            for ln in req_lines:
                lines.append({**ln, "phieu_giao_hang_dong_id": dong_phieu[ln["order_line_id"]]})
            luot.append(moi)

        def noi_lai(req):
            cua_dong = {rl.phieu_giao_hang_dong_id: rl.id for rl in req.lines}
            dong_phieu = {(d.order_id, d.order_line_id): d.id for d in phieu.dong}
            for x in luot:
                x.stock_request_id = req.id
                self.db.expire(x, ["dong"])
                for d in x.dong:
                    d.stock_request_line_id = cua_dong[dong_phieu[(x.order_id, d.order_line_id)]]

        return lines, noi_lai

    def _chan_thieu_thuong_mai(self, phieu, orders, kho) -> None:
        can: dict[int, list] = {}
        for d in phieu.dong:
            ln = self.orders.get_line(d.order_line_id)
            g = can.setdefault(int(ln.hang_thuong_mai_id), [ln.description, 0.0, self._he_so_goc(ln)])
            g[1] += d.so_luong * self._he_so_goc(ln)
        for hang_id, (ten, sl, he_so) in can.items():
            ton = self._ton_thuong_mai(hang_id, kho.id)
            con = max(0.0, ton["ton"] - ton["giu"])
            if sl > con + 1e-9:
                raise PhieuGiaoHangError(
                    f"{kho.ten} chỉ còn {con / he_so:g} «{ten}» để giao, phiếu cần {sl / he_so:g}.")

    # ===================================================================== Hủy
    def huy(self, id, *, ly_do: str, ban, actor, scope) -> PhieuGiaoHang:
        """Được khi kho chưa lập phiếu xuất. Đã ghi sổ thì dùng Khách trả hàng."""
        phieu = self._phieu_de_ghi(id, ban=ban, actor=actor, scope=scope)
        ly_do = (ly_do or "").strip()[:500]
        if phieu.trang_thai == PGH_DA_HUY:
            raise PhieuGiaoHangError("Phiếu đã hủy rồi.")
        if phieu.trang_thai == PGH_CHO_DUYET:
            raise PhieuGiaoHangError("Phiếu đang chờ duyệt. Rút lại ở tab Quy trình rồi mới hủy được.")
        if not ly_do:
            raise PhieuGiaoHangError("Phải nhập lý do hủy.")
        if any(s.ra > 1e-9 for s in so_kho(self.repo.de_nghi_cua_phieu(phieu.id)).values()):
            raise PhieuGiaoHangError("Kho đã xuất hàng cho phiếu này nên không hủy được. Dùng Khách trả hàng.")
        de_nghi = self.repo.yeu_cau_xuat_con_song(phieu.id)
        # Khóa rồi mới xem: kho đang lập phiếu xuất thì phải xong đã, hoặc đợi mình hủy xong.
        for r in de_nghi:
            self.stock_requests.requests.lock_for_update(r.id)
        if self.delivery.deliveries.yeu_cau_kho_da_co_phieu([r.id for r in de_nghi]):
            raise PhieuGiaoHangError(
                "Kho đã lập phiếu xuất cho phiếu này. Nhờ kho hủy phiếu xuất trước; hàng đã ghi sổ thì "
                "dùng Khách trả hàng.")
        phieu.trang_thai, phieu.ly_do_huy = PGH_DA_HUY, ly_do
        phieu.ban_sua += 1
        for trip in self.delivery.deliveries.trips_cua_phieu(phieu.id):
            if trip.trang_thai != LG_DA_HUY:
                try:
                    self.delivery.huy_ke_hoach(trip.id, ly_do=ly_do, actor=actor, scope=None, cua_phieu=True)
                except DeliveryError as e:
                    raise PhieuGiaoHangError(str(e)) from None
            yc = self.delivery.deliveries.get_request(trip.request_id)
            yc.trang_thai, yc.ly_do_huy = YC_DA_HUY, ly_do
        for luot in self.repo.luot_thuong_mai(phieu.id):
            luot.trang_thai = LXTM_HUY
        self._nhat_ky(actor, "huy", phieu, f"Huỷ phiếu {phieu.ma} — {ly_do}")
        self.db.flush()
        for req in de_nghi:
            self.stock_requests.cancel_by_kho(req, f"Phiếu giao hàng {phieu.ma} đã hủy: {ly_do}")
        return phieu

    # ===================================================================== Khách trả hàng
    def tra_hang(self, id, *, dong: list[dict], ban, actor, scope) -> tuple[PhieuGiaoHang, object]:
        """Gửi đề nghị NHẬP LẠI kho. Số đã giao chỉ giảm khi kho ghi sổ. Trả `(phiếu, đề nghị)`."""
        phieu = self._phieu_de_ghi(id, ban=ban, actor=actor, scope=scope)
        if phieu.trang_thai != PGH_DA_GUI_KHO:
            raise PhieuGiaoHangError("Phiếu chưa xuất hàng nên không có gì để trả.")
        xin: dict[int, int] = {}
        for d in dong:
            xin[int(d["dong_id"])] = xin.get(int(d["dong_id"]), 0) + int(d["so_luong"])
        cua_phieu = {d.id: d for d in phieu.dong}
        if not xin or set(xin) - set(cua_phieu) or any(so <= 0 for so in xin.values()):
            raise PhieuGiaoHangError("Chọn dòng hàng của phiếu và số trả lớn hơn 0.")
        de_nghi = self.repo.de_nghi_cua_phieu(phieu.id)
        so = so_kho(de_nghi)
        p = _Phieu(self.db, phieu)
        for dong_id, muon in xin.items():
            d = cua_phieu[dong_id]
            order = self.orders.get_by_id(d.order_id)
            if p.lan_giao(d.order_id) is None:
                raise PhieuGiaoHangError(
                    f"Đơn {order.order_no} chưa xuất xong. Chờ kho xuất hết hoặc nhờ kho hủy phần còn lại.")
            s = so.get(dong_id, SoDong())
            con = s.nhan - int(round(s.cho_tra))
            if muon > con:
                ten = next((c.ten for c in cum_ban(order) if c.dong_dau.id == d.order_line_id), "")
                raise PhieuGiaoHangError(f"«{ten}» của đơn {order.order_no} chỉ còn trả được {con}.")
            try:
                kiem_hoa_don(p, d, con - muon)
            except LoiSuaSoXuat as e:
                raise PhieuGiaoHangError(self._cau_chan_tra(phieu, order, d, con - muon) or str(e)) from None
        try:
            req = self.stock_requests.create(
                user=actor, loai="NHAP", lines=self._dong_nhap_tra(de_nghi, xin, so), kho_id=phieu.kho_id,
                ghi_chu=f"Khách trả hàng, phiếu giao hàng {phieu.ma}", phieu_giao_hang_id=phieu.id,
                commit=False)
        except StockRequestError as e:
            raise PhieuGiaoHangError(str(e)) from None
        phieu.ban_sua += 1
        self._nhat_ky(actor, "tra_hang", phieu, f"Khách trả hàng phiếu {phieu.ma}, đề nghị nhập {req.ma}")
        self.db.flush()
        return phieu, req

    def _cau_chan_tra(self, phieu, order, dong, con_lai: int) -> str | None:
        """Câu chặn nêu đúng hóa đơn phải điều chỉnh trước; None nếu không tìm ra hóa đơn."""
        from ...repositories.phieu_giao_hang_doc_repo import PhieuGiaoHangDocRepository

        cum = next((c for c in cum_ban(order) if c.dong_dau.id == dong.order_line_id), None)
        if cum is None:
            return None
        ids = {ln.id for ln in cum.dong}
        hd = [(ma, int(qty)) for _i, ma, oid, lid, qty, _t
              in PhieuGiaoHangDocRepository(self.db).dong_hoa_don(phieu.id) if oid == order.id and lid in ids]
        if not hd:
            return None
        ma = ", ".join(dict.fromkeys(m for m, _q in hd))
        da = sum(q for _m, q in hd) // len(ids)  # ruột và bìa ghi cùng số
        return (f"«{cum.ten}» của đơn {order.order_no} đã ghi hóa đơn {so_vn(da)} trên {ma}, trả thế này chỉ còn "
                f"{so_vn(con_lai)}. Điều chỉnh, thay thế hoặc hủy {ma} ở Hóa đơn bán trước.")

    def _dong_nhap_tra(self, de_nghi, xin: dict[int, int], so) -> list[dict]:
        """Hàng về là của lô xuất SAU CÙNG trước; mỗi dòng nhớ lô gốc để giữ giá vốn và đơn / khách."""
        xuat = {rl.phieu_giao_hang_dong_id: rl for r in de_nghi if r.loai == "XUAT" for rl in r.lines}
        lo = self.repo.lo_da_xuat([xuat[i].id for i in xin])
        ra: list[dict] = []
        for dong_id, muon in xin.items():
            rl = xuat[dong_id]
            bo = so[dong_id].tra + so[dong_id].cho_tra  # phần cuối đã nằm trong lần trả trước
            con = float(muon)
            theo_goc: dict[int, list[float]] = {}
            for lot, sl, sl_goc in reversed(lo.get(rl.id, [])):
                bot = min(bo, sl)
                bo -= bot
                lay = min(con, sl - bot)
                if lay <= 1e-9:
                    continue
                o = theo_goc.setdefault(goc_cua(lot), [0.0, 0.0])
                o[0] += lay
                o[1] += lay * float(lot.don_gia_nhap or 0) * sl_goc / sl
                con -= lay
            chung = {"hang_loai": rl.hang_loai, "hang_id": rl.hang_id, "dvt": rl.dvt,
                     "phieu_giao_hang_dong_id": dong_id}
            for goc_id, (sl, tien) in theo_goc.items():
                ra.append({**chung, "sl_de_nghi": sl, "lo_goc_id": goc_id, "don_gia": int(round(tien / sl))})
            if con > 1e-9:  # xuất quá tồn, không có lô để lần
                ra.append({**chung, "sl_de_nghi": con, "don_gia": 0})
        return ra

    # ===================================================================== Đọc một phiếu
    def chi_tiet(self, id, *, actor, scope, xem_tien: bool, gia_ban: bool = False) -> dict:
        """`gia_ban`: thấy giá bán của phiếu dù không có ô xem tiền (không kèm tiền hóa đơn, tiền thu)."""
        gia = xem_tien or gia_ban
        p = self._phieu(id, actor=actor, scope=scope)
        kho = self.db.get(KhoHang, p.kho_id) if p.kho_id else None
        lap = self.db.get(User, p.nguoi_lap_id) if p.nguoi_lap_id else None
        cum: dict[int, dict[int, CumBan]] = {}
        dong, tong = [], 0
        for d in p.dong:
            order = self.orders.get_by_id(d.order_id)
            if d.order_id not in cum:
                cum[d.order_id] = {c.dong_dau.id: c for c in cum_ban(order)}
            c = cum[d.order_id].get(d.order_line_id)
            ra = {"id": d.id, "order_id": d.order_id, "order_no": order.order_no,
                  "order_line_id": d.order_line_id, "ten": c.ten if c else "",
                  "dvt": _dvt(c) if c else None, "so_luong": d.so_luong,
                  "gio_len_xe": d.gio_len_xe}
            if gia and c:
                thanh_tien = round(_thanh_tien_cum(c) * d.so_luong / c.so_luong) if c.so_luong else 0
                ra.update(don_gia=_don_gia(c), thanh_tien=thanh_tien)
                tong += thanh_tien
            dong.append(ra)
        ra = {k: getattr(p, k) for k in (
            "id", "ma", "customer_id", "kho_id", "ngay_giao", "dia_chi", "nguoi_nhan", "sdt_nguoi_nhan",
            "bien_so_xe", "ghi_chu", "trang_thai", "ly_do_huy", "nguoi_lap_id", "ban_sua")}
        ra.update(khach_ten=self._ten_khach(p.customer_id), kho_ten=getattr(kho, "ten", None),
                  nguoi_lap_ten=getattr(lap, "name", None), dong=dong)
        if not tat(GIAO_HANG_HP):
            # Cước là tiền công ty chi: ô Xem của Phiếu chi, hoặc chính người lập phiếu đã gõ số đó.
            ra["cach_giao"] = cach_giao.cua_phieu(
                self.db, p.id, xem_tien=p.nguoi_lap_id == actor.id or AuthorizationService(
                    RoleRepository(self.db)).can(actor, "phieu_chi", "read"))
        if gia:
            ra["tam_tinh"] = tong
        from ..duyet import may

        ra["nhan_gui"] = may.nhan_gui(self.db, LOAI_DUYET)
        from .doc import PhieuGiaoHangDocService

        return PhieuGiaoHangDocService(self).them_vao_chi_tiet(ra, p, hom_nay=hom_nay_vn(), xem_tien=xem_tien)

    def _ten_khach(self, khach_id) -> str | None:
        kh = self.db.get(Customer, khach_id) if khach_id else None
        return getattr(kh, "name", None)

    def _phieu(self, id, *, actor, scope, khoa: bool = False) -> PhieuGiaoHang:
        """Người lập xem được phiếu của mình; người khác phải xem được MỌI đơn trên phiếu."""
        p = self.repo.get(id, khoa=khoa)
        if p is None:
            raise PhieuGiaoHangNotFound("Không tìm thấy phiếu giao hàng")
        if scope != "all" and p.nguoi_lap_id != actor.id:
            for oid in {d.order_id for d in p.dong}:
                if not self.orders.can_access(order=self.orders.get_by_id(oid), scope=scope, actor=actor):
                    raise PhieuGiaoHangNotFound("Không tìm thấy phiếu giao hàng")
        return p

    def _phieu_de_ghi(self, id, *, ban, actor, scope) -> PhieuGiaoHang:
        """Khóa khách rồi khóa phiếu, mới so bản."""
        p = self._phieu(id, actor=actor, scope=scope)
        self.repo.khoa_khach(p.customer_id)
        p = self._phieu(id, actor=actor, scope=scope, khoa=True)
        if ban is None or int(ban) != p.ban_sua:
            raise PhieuGiaoHangConflict("Phiếu vừa được người khác sửa. Tải lại để xem bản mới.")
        return p

    def _nhat_ky(self, actor, viec: str, phieu: PhieuGiaoHang, cau: str) -> None:
        AuditLogRepository(self.db).create(
            actor_user_id=actor.id, action=f"phieu_giao_hang_{viec}",
            target=f"phieu_giao_hang:{phieu.id}", detail=cau, commit=False)


def _dvt(cum: CumBan) -> str | None:
    d = cum.dong_dau
    return (getattr(d, "dvt_nhom", None) if len(cum.dong) > 1 else None) or getattr(d, "don_vi_tinh", None)


def _thanh_tien_cum(cum: CumBan) -> int:
    return sum(int(getattr(ln, "line_total", 0) or 0) for ln in cum.dong)


def _tien_form(cum: CumBan) -> dict:
    """Cột tiền của form lập phiếu, chép nguyên từ dòng đơn. `don_gia` là giá sau CK (để nhân ra thành
    tiền); `don_gia_goc` chỉ có khi dòng có CK, để cột Đơn giá đứng cạnh cột CK không bị hiểu trừ hai lần."""
    ln = cum.dong_dau
    ck_pct = float(ln.ck_pct) if ln.ck_pct else None
    ck_tien = int(ln.ck_tien) if ln.ck_tien else None
    return {"don_gia": _don_gia(cum), "don_gia_goc": ln.unit_price_snapshot if ck_pct or ck_tien else None,
            "vat_pct": int(ln.vat_pct_estimate or 0), "ck_pct": ck_pct, "ck_tien": ck_tien}


def _don_gia(cum: CumBan) -> int:
    return round(_thanh_tien_cum(cum) / cum.so_luong) if cum.so_luong else 0
