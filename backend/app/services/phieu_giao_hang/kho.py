"""Kho đổi gì trên đề nghị của phiếu thì chuyến và lượt của phiếu đổi theo.

MỘT phép tính cho mọi đường (ghi sổ, ghi sổ bù, sửa giảm, kho hủy, khách trả hàng): số khách nhận của một
dòng phiếu = đã xuất − đã nhập trả, đọc theo `phieu_giao_hang_dong_id` trên dòng đề nghị. Không suy theo
thứ tự dòng hay theo mặt hàng.

Đơn nào đủ dòng thì đơn đó chốt ngay, không chờ đơn khác trên phiếu.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session

from ...doi_tuong_nhan import MAN_BAN_HANG, MAN_GIAO_HANG, hop
from ...models.delivery import (
    LG_DA_HUY, LG_DANG_CHUAN_BI, LG_GIAO_THIEU, LG_THANH_CONG, YC_DA_HUY, DeliveryTripLine,
)
from ...models.order import SOURCE_THUONG_MAI
from ...models.phieu_giao_hang import PGH_DA_GUI_KHO, PGH_DA_HUY, PhieuGiaoHang, PhieuGiaoHangDong
from ...models.stock_request import (REQ_CANCELLED, REQ_DONE, REQ_PARTIAL, REQ_PREPARING, REQ_RECEIVED,
                                    REQ_REJECTED)
from ...models.thuong_mai import LXTM_CHO_XUAT, LXTM_HUY
from ...realtime import hub
from ...repositories.delivery_repo import DeliveryRepository
from ...repositories.employee_repo import EmployeeRepository
from ...repositories.order_repo import OrderRepository
from ...repositories.phieu_giao_hang_repo import PhieuGiaoHangRepository
from ...repositories.stock_request_repo import StockRequestRepository
from .. import tin_dich_danh
from ..delivery_service import DeliveryService
from ..hoa_don_ban.phan import KIND_TM, KIND_TRIP
from ..hoa_don_ban.sua_xuat import so_khach_nhan_moi
from ..stock_request_service import StockRequestService
from ..thanh_pham_khai_bao import cum_ban
from ..thuong_mai.luot_xuat import chot_da_xuat, tinh_so_thuc_va_gia_von

logger = logging.getLogger(__name__)

#: Chuyến đã chốt số khách nhận.
_DA_CHOT = (LG_THANH_CONG, LG_GIAO_THIEU)


@dataclass
class SoDong:
    """Số của một dòng phiếu, theo đơn vị của đơn hàng."""

    ra: float = 0.0       # đã xuất
    tra: float = 0.0      # đã nhập trả
    cho_xuat: float = 0.0  # còn chờ kho xuất
    cho_tra: float = 0.0  # khách trả, hàng chưa về kho

    @property
    def nhan(self) -> int:
        return int(round(self.ra - self.tra))


def so_kho(requests) -> dict[int, SoDong]:
    """`{id dòng phiếu: SoDong}` cộng từ mọi đề nghị của phiếu."""
    ra: dict[int, SoDong] = {}
    for req in requests:
        mo = req.trang_thai not in (REQ_DONE, REQ_CANCELLED, REQ_REJECTED)
        for rl in req.lines:
            s = ra.setdefault(rl.phieu_giao_hang_dong_id, SoDong())
            da = float(rl.sl_da_ung or 0)
            con = max(0.0, StockRequestService.con_lai(rl)) if mo else 0.0
            if req.loai == "XUAT":
                s.ra += da
                s.cho_xuat += con
            else:
                s.tra += da
                s.cho_tra += con
    return ra


def _giao(db: Session) -> DeliveryService:
    return DeliveryService(DeliveryRepository(db), OrderRepository(db), EmployeeRepository(db), None, None)


class _Phieu:
    """Chuyến và lượt của một phiếu, tra theo đơn."""

    def __init__(self, db: Session, phieu: PhieuGiaoHang) -> None:
        self.db, self.phieu = db, phieu
        self.repo = PhieuGiaoHangRepository(db)
        self.delivery = _giao(db)
        self.orders = self.delivery.orders
        self.chuyen = {}
        for t in self.delivery.deliveries.trips_cua_phieu(phieu.id):
            self.chuyen[self.delivery.deliveries.get_request(t.request_id).order_id] = t
        self.luot = {x.order_id: x for x in self.repo.luot_thuong_mai(phieu.id)}

    def lan_giao(self, order_id: int) -> tuple[str, int] | None:
        """`(loại, id)` của chuyến / lượt đã chốt số khách nhận; None nếu đơn chưa chốt."""
        t = self.chuyen.get(order_id)
        if t is not None:
            return (KIND_TRIP, t.id) if t.trang_thai in _DA_CHOT else None
        x = self.luot.get(order_id)
        if x is not None and x.trang_thai not in (LXTM_CHO_XUAT, LXTM_HUY):
            return KIND_TM, x.id
        return None

    def cum_cua(self, order_id: int) -> dict[int, list[int]]:
        return {c.dong_dau.id: [od.id for od in c.dong] for c in cum_ban(self.orders.get_by_id(order_id))}


def tra_cho_kho(db: Session, order_id: int) -> dict[tuple[int, str, int], tuple[int, list[str]]]:
    """`{(dòng đơn, "trip"|"tm", lượt): (số khách trả đang chờ kho nhập lại, [số phiếu])}`. Phần này
    chưa trừ khỏi số đã giao nhưng không được lập hóa đơn: kho nhập xong là số đã giao giảm đúng từng đó.
    Kho từ chối hay hủy đề nghị thì không còn ở đây."""
    repo = PhieuGiaoHangRepository(db)
    ra: dict[tuple[int, str, int], tuple[int, list[str]]] = {}
    for phieu in repo.phieu_dang_cho_nhap(order_id):
        p = _Phieu(db, phieu)
        lan = p.lan_giao(order_id)
        if lan is None:
            continue
        so = so_kho(repo.de_nghi_cua_phieu(phieu.id))
        cum = p.cum_cua(order_id)
        for d in phieu.dong:
            cho = int(round(so.get(d.id, SoDong()).cho_tra)) if d.order_id == order_id else 0
            if cho <= 0:
                continue
            for lid in cum.get(d.order_line_id, [d.order_line_id]):
                cu, ma = ra.get((lid,) + lan, (0, []))
                ra[(lid,) + lan] = (cu + cho, ma if phieu.ma in ma else [*ma, phieu.ma])
    return ra


def kiem_hoa_don(p: _Phieu, dong: PhieuGiaoHangDong, so_moi: float) -> None:
    """Chặn hạ số khách nhận xuống dưới số đã ghi hóa đơn (`LoiSuaSoXuat`). Đơn chưa chốt thì thôi."""
    lan = p.lan_giao(dong.order_id)
    if lan is None:
        return
    so_khach_nhan_moi(p.db, order_id=dong.order_id, kind=lan[0], luot_id=lan[1],
                      order_line_ids=p.cum_cua(dong.order_id).get(dong.order_line_id, [dong.order_line_id]),
                      so_moi=so_moi)


def dong_bo(db: Session, phieu: PhieuGiaoHang, *, actor) -> None:
    """Ghi lại chuyến / lượt của phiếu theo số kho hiện tại. Gọi lại bao nhiêu lần cũng được. Không commit."""
    db.flush()
    p = _Phieu(db, phieu)
    de_nghi = p.repo.de_nghi_cua_phieu(phieu.id)
    so = so_kho(de_nghi)
    xuat = [r for r in de_nghi if r.loai == "XUAT"]
    huy = next((r for r in reversed(xuat) if r.trang_thai == REQ_CANCELLED), None)
    ly_do = ""
    if huy is not None:
        ly_do = f"Kho hủy đề nghị xuất {huy.ma}" + (f": {huy.ly_do_huy}" if huy.ly_do_huy else "")
    theo_don: dict[int, list[PhieuGiaoHangDong]] = {}
    for d in phieu.dong:
        theo_don.setdefault(d.order_id, []).append(d)
    for order_id, dongs in theo_don.items():
        cua_don = {d.order_line_id: so.get(d.id, SoDong()) for d in dongs}
        xong = all(s.cho_xuat <= 1e-9 for s in cua_don.values())
        da_ra = any(s.ra > 1e-9 for s in cua_don.values())
        if p.orders.get_by_id(order_id).source_type == SOURCE_THUONG_MAI:
            _dong_bo_luot(p, order_id, so, xong=xong, da_ra=da_ra, xuat=xuat, actor=actor)
        else:
            _dong_bo_chuyen(p, order_id, cua_don, xong=xong, da_ra=da_ra, ly_do=ly_do, actor=actor)
    if (phieu.trang_thai == PGH_DA_GUI_KHO and huy is not None
            and not any(s.ra > 1e-9 or s.cho_xuat > 1e-9 for s in so.values())):
        phieu.trang_thai, phieu.ly_do_huy = PGH_DA_HUY, ly_do[:500]
        phieu.ban_sua += 1
    db.flush()


def _dong_bo_chuyen(p: _Phieu, order_id, cua_don, *, xong, da_ra, ly_do, actor) -> None:
    trip = p.chuyen.get(order_id)
    cho_kho = trip is not None and trip.trang_thai == LG_DANG_CHUAN_BI
    if trip is None or not (cho_kho or trip.trang_thai in _DA_CHOT) or (cho_kho and not xong):
        return
    yc = p.delivery.deliveries.get_request(trip.request_id)
    if cho_kho and not da_ra:
        p.delivery._doi_trang_thai(trip, LG_DA_HUY, actor=actor, ly_do=ly_do[:500] or None)
        yc.trang_thai, yc.ly_do_huy = YC_DA_HUY, ly_do[:500] or None
        return
    dau = {lid: head for head, ids in p.cum_cua(order_id).items() for lid in ids}
    cu = {ln.order_line_id: ln for ln in trip.lines}
    thieu = False
    for ln in yc.lines:
        s = cua_don.get(dau.get(ln.order_line_id))
        nhan = s.nhan if s else 0
        if ln.order_line_id in cu:
            cu[ln.order_line_id].qty_giao = nhan
        else:
            trip.lines.append(DeliveryTripLine(order_line_id=ln.order_line_id, qty_giao=nhan))
        thieu = thieu or nhan < int(ln.qty)
    moi = LG_GIAO_THIEU if thieu else LG_THANH_CONG
    if trip.trang_thai != moi:
        if cho_kho:
            trip.thoi_gian_ket_thuc = datetime.now(timezone.utc)
        p.delivery._doi_trang_thai(trip, moi, actor=actor, ghi_chu="Theo số kho đã xuất")
    if cho_kho:
        p.delivery._bao_luot_khach_nhan(trip, yc, actor=actor)


def _dong_bo_luot(p: _Phieu, order_id, so, *, xong, da_ra, xuat, actor) -> None:
    luot = p.luot.get(order_id)
    if luot is None or luot.trang_thai == LXTM_HUY:
        return
    cho = luot.trang_thai == LXTM_CHO_XUAT
    if cho and not xong:
        return
    if cho and not da_ra:
        luot.trang_thai = LXTM_HUY
        return
    req = next(r for r in xuat if r.id == luot.stock_request_id)
    tra = {rl.id: so[rl.phieu_giao_hang_dong_id].tra for rl in req.lines}
    (chot_da_xuat if cho else tinh_so_thuc_va_gia_von)(p.db, req, luot, tra=tra)


# --- Móc vào kho ------------------------------------------------------------------------------

def kiem_sua_giam(db: Session, req, moi_theo_dong: dict[int, float], *, actor):
    """Kho sửa giảm phiếu xuất đã ghi sổ: kiểm số đã ghi hóa đơn (chưa ghi gì), trả hàm áp gọi sau khi
    phiếu kho đã sửa, cùng giao dịch."""
    repo = PhieuGiaoHangRepository(db)
    phieu = khoa_theo_de_nghi(db, req.id)
    p = _Phieu(db, phieu)
    so = so_kho(repo.de_nghi_cua_phieu(phieu.id))
    dong = {d.id: d for d in phieu.dong}
    for rl in req.lines:
        if rl.id not in moi_theo_dong:
            continue
        s = so[rl.phieu_giao_hang_dong_id]
        kiem_hoa_don(p, dong[rl.phieu_giao_hang_dong_id],
                     s.ra - float(rl.sl_da_ung or 0) + moi_theo_dong[rl.id] - s.tra)

    def ap() -> int:
        dong_bo_hoac_chan(db, phieu, actor=actor, viec="sửa được số xuất")
        return phieu.dong[0].order_id

    return ap


def kiem_nhap_tra(db: Session, req, nhap: dict[int, float]) -> None:
    """Trước khi ghi sổ phiếu nhập khách trả: `nhap` = {dòng đề nghị: số trên phiếu kho}. Hóa đơn ghi
    trong lúc hàng chưa về thì chặn ở đây."""
    repo = PhieuGiaoHangRepository(db)
    phieu = khoa_theo_de_nghi(db, req.id)
    p = _Phieu(db, phieu)
    so = so_kho(repo.de_nghi_cua_phieu(phieu.id))
    dong = {d.id: d for d in phieu.dong}
    for rl in req.lines:
        if rl.id in nhap:
            s = so[rl.phieu_giao_hang_dong_id]
            kiem_hoa_don(p, dong[rl.phieu_giao_hang_dong_id], s.ra - s.tra - nhap[rl.id])


# --- Cùng giao dịch với sổ kho ----------------------------------------------------------------

class LoiDongBoPhieu(Exception):
    """Phiếu giao hàng không cập nhật được ⇒ kho không được ghi sổ / hủy."""


def khoa_theo_de_nghi(db: Session, request_id: int | None) -> PhieuGiaoHang | None:
    """Đề nghị của phiếu giao hàng thì khóa khách → phiếu → đề nghị, TRƯỚC khi đụng lô hay dòng đề nghị.

    Không khóa chéo: gửi kho khóa khách → phiếu → kho, hủy phiếu khóa khách → phiếu → đề nghị, cùng một
    chiều. Ghi sổ đã giữ dòng phiếu KHO trước đó, mà không đường nào giữ khách rồi mới xin dòng phiếu kho;
    lập phiếu kho chỉ khóa đúng dòng đề nghị. Đề nghị khác trả None, không khóa gì."""
    repo = PhieuGiaoHangRepository(db)
    ref = repo.phieu_cua_de_nghi(request_id) if request_id else None
    if ref is None:
        return None
    repo.khoa_khach(ref[1])
    phieu = repo.get(ref[0], khoa=True)
    StockRequestRepository(db).lock_for_update(request_id)
    return phieu


def dong_bo_hoac_chan(db: Session, phieu: PhieuGiaoHang, *, actor, viec: str) -> None:
    """`dong_bo` trong giao dịch của kho: hỏng thì rollback cả sổ kho và nói rõ (`LoiDongBoPhieu`)."""
    ma = phieu.ma
    try:
        dong_bo(db, phieu, actor=actor)
    except Exception:
        logger.exception("Không cập nhật được phiếu giao hàng %s", ma)
        db.rollback()
        raise LoiDongBoPhieu(
            f"Chưa cập nhật được phiếu giao hàng {ma} nên kho chưa {viec}. "
            "Thử lại, vẫn lỗi thì báo quản trị.") from None


def bao_doi() -> None:
    """Phiếu vừa đổi (gọi SAU commit): người lập, người có đơn trên phiếu đang mở màn thấy ngay."""
    hub.gui({"type": "giao_hang_changed"},
            quyen=hop(MAN_GIAO_HANG, MAN_BAN_HANG, ("phieu_giao_hang",)))


# Nấc tiến độ kho của đề nghị thuộc phiếu giao: trạng thái → (đề nghị XUẤT, đề nghị NHẬP hàng trả).
_NAC_KHO = {
    REQ_RECEIVED: ("kho đã tiếp nhận", "kho đã nhận yêu cầu trả"),
    REQ_PREPARING: ("kho đang soạn hàng", "kho đang nhận hàng trả"),
    REQ_PARTIAL: ("đã xuất một phần", "đã nhập trả một phần"),
    REQ_DONE: ("đã xuất đủ", "đã nhập hàng trả"),
}


def cau_tien_do(db: Session, req) -> tuple[str, str] | None:
    """(tiêu đề, dòng phụ) cho tin tiến độ kho của một đề nghị thuộc phiếu giao hàng: tiêu đề nói phiếu
    nào, việc gì. Đề nghị khác, hay nấc không có câu riêng, trả None để giữ câu của yêu cầu kho."""
    nac = _NAC_KHO.get(req.trang_thai)
    if nac is None or not req.phieu_giao_hang_id:
        return None
    phieu = PhieuGiaoHangRepository(db).get(req.phieu_giao_hang_id)
    if phieu is None:
        return None
    nhap = req.loai == "NHAP"
    return (f"Phiếu giao hàng {phieu.ma} {nac[1 if nhap else 0]}",
            f"Đề nghị {'nhập' if nhap else 'xuất'} {req.ma}")


def bao_sau_commit(db: Session, req, *, phieu_da_huy_truoc: bool = False) -> int | None:
    """Báo SAU commit; hỏng thì ghi log. Trả id người đã có dòng Hộp thư về việc này, để yêu cầu kho
    khỏi ghi thêm một dòng nữa cho chính người đó."""
    da_ghi: int | None = None
    try:
        phieu = PhieuGiaoHangRepository(db).get(req.phieu_giao_hang_id)
        if phieu is None:
            return
        if req.trang_thai == REQ_CANCELLED and not phieu_da_huy_truoc:
            # Tiêu đề mở bằng số phiếu, ngắn để danh sách Hộp thư không cắt mất; phần kho ở dòng phụ.
            if req.loai == "NHAP":
                nguoi, viec = req.nguoi_tao_id, f"Kho không nhận hàng trả của phiếu {phieu.ma}"
                phu = f"Kho hủy đề nghị nhập {req.ma}."
            elif phieu.trang_thai == PGH_DA_HUY:
                nguoi, viec = phieu.nguoi_lap_id, f"Phiếu giao hàng {phieu.ma} đã hủy"
                phu = f"Kho hủy đề nghị xuất {req.ma}."
            else:
                nguoi, viec = phieu.nguoi_lap_id, f"Phiếu giao hàng {phieu.ma} chốt số đã xuất"
                phu = f"Kho hủy phần còn lại của {req.ma}."
            if req.ly_do_huy:
                phu = f"{phu} Lý do: {req.ly_do_huy}"
            tin = f"{viec}. {phu}"
            if nguoi:
                hub.publish(int(nguoi), {"type": "giao_hang_chuyen", "viec": "kho_huy", "message": tin})
                st = sa_inspect(req, raiseerr=False)
                if st is not None and st.session is not None:
                    tin_dich_danh.bo_tien_do(st.session, user_id=int(nguoi), request_id=req.id, ma=req.ma)
                    tin_dich_danh.giao_hang(st.session, int(nguoi), viec, phu,
                                            link_loai="phieu_giao_hang", link_id=phieu.id)
                    da_ghi = int(nguoi)
        bao_doi()
        hub.gui({"type": "order_pending_changed"}, quyen=MAN_BAN_HANG)
    except Exception:
        logger.exception("Không báo được thay đổi của phiếu giao hàng từ đề nghị %s", req.id)
    return da_ghi
