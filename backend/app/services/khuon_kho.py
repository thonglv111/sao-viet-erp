"""Khuôn trong kho (12/12/2026) — đọc "khuôn đang ở đâu" và giữ luật nhập khuôn.

Khuôn là mặt hàng `hang_loai="khuon"` của kho: mỗi khuôn là MỘT cái, nhập vào là có lô tồn 1, xuất ra
tổ là lô về 0, trả lại là nhập lại. Khuôn còn tồn trong một kho thì không nhập lần nữa (nhập hai
lần là kho báo có hai cái khuôn một con dao).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.khuon_be import KhuonBe
from ..models.kho_hang import KhoHang
from ..models.stock_lot import StockLot

HANG_KHUON = "khuon"


def dang_o_kho(db: Session, khuon_ids) -> dict[int, dict]:
    """`{khuon_id: {kho_id, kho_ten, vi_tri}}` theo lô còn tồn. Khuôn không còn lô nào vắng mặt."""
    ids = sorted({int(i) for i in khuon_ids or [] if i})
    if not ids:
        return {}
    ra: dict[int, dict] = {}
    rows = db.execute(
        select(StockLot.hang_id, StockLot.kho_id, KhoHang.ten, StockLot.vi_tri)
        .join(KhoHang, KhoHang.id == StockLot.kho_id)
        .where(StockLot.hang_loai == HANG_KHUON, StockLot.hang_id.in_(ids), StockLot.sl_con_lai > 0)
        .order_by(StockLot.id))
    for khuon_id, kho_id, kho_ten, vi_tri in rows:
        ra[int(khuon_id)] = {"kho_id": int(kho_id), "kho_ten": kho_ten, "vi_tri": vi_tri or None}
    return ra


def dang_o_to(db: Session, khuon_ids) -> dict[int, str]:
    """`{khuon_id: tên tổ}` của lần xuất khuôn gần nhất cho một việc của tổ (phiếu XUẤT đã ghi sổ của
    yêu cầu có `khuon_cong_viec_id`). Khuôn đang nằm trong kho thì không ở tổ nào nên vắng mặt."""
    from ..models.department import Department
    from ..models.san_xuat import SanXuatCongViec
    from ..models.stock_request import StockRequest
    from ..models.stock_voucher import VOUCHER_POSTED, VOUCHER_XUAT, StockVoucher, StockVoucherLine

    ids = sorted({int(i) for i in khuon_ids or [] if i})
    if not ids:
        return {}
    trong_kho = dang_o_kho(db, ids)
    rows = db.execute(
        select(StockVoucherLine.hang_id, Department.name)
        .join(StockVoucher, StockVoucher.id == StockVoucherLine.voucher_id)
        .join(StockRequest, StockRequest.id == StockVoucher.request_id)
        .join(SanXuatCongViec, SanXuatCongViec.id == StockRequest.khuon_cong_viec_id)
        .join(Department, Department.id == SanXuatCongViec.department_id)
        .where(StockVoucherLine.hang_loai == HANG_KHUON, StockVoucherLine.hang_id.in_(ids),
               StockVoucher.trang_thai == VOUCHER_POSTED, StockVoucher.loai == VOUCHER_XUAT)
        .order_by(StockVoucher.id))
    ra: dict[int, str] = {}
    for hid, ten in rows:
        if int(hid) not in trong_kho:
            ra[int(hid)] = ten
    return ra


def kiem_khuon_chua_o_kho(db: Session, khuon_id: int) -> None:
    """Chặn sớm lúc lập yêu cầu nhập: khuôn còn trong kho thì không xin nhập lần nữa."""
    from .stock_request_service import StockRequestError

    co = dang_o_kho(db, [khuon_id]).get(int(khuon_id))
    if co is not None:
        k = db.get(KhuonBe, int(khuon_id))
        raise StockRequestError(f"{k.ma if k else khuon_id} đang có trong {co['kho_ten']}.")


def kiem_nhap_khuon(db: Session, khuon_id: int, so_luong: float, *, nhap_dieu_chuyen: bool = False) -> None:
    """Luật nhập khuôn: số lượng đúng 1 và khuôn chưa có trong kho. Phiếu nhập đích của điều chuyển
    không kiểm "đã có trong kho": lúc đó cái khuôn đang rời kho nguồn."""
    from .stock_voucher_service import StockVoucherError

    k = db.get(KhuonBe, int(khuon_id))
    ma = k.ma if k is not None else f"khuon#{khuon_id}"
    if abs(float(so_luong) - 1.0) > 1e-9:
        raise StockVoucherError(f"{ma}: khuôn nhập kho một cái một lần, số lượng phải là 1.")
    if nhap_dieu_chuyen:
        return
    co = dang_o_kho(db, [khuon_id]).get(int(khuon_id))
    if co is not None:
        raise StockVoucherError(f"{ma} đang có trong {co['kho_ten']}.")
