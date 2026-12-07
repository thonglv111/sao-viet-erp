"""Kiểm số khách nhận mới khi kho sửa giảm phiếu xuất đã ghi sổ (07/12/2026).

Dùng chung cho lượt giao của đơn sản xuất (`delivery_service.giam_so_khach_nhan`) và lượt xuất của đơn
thương mại (`thuong_mai.luot_xuat.giam_so_da_xuat`). Chỉ ĐỌC — người gọi kiểm xong hết mới ghi.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ...repositories.hoa_don_ban_repo import HoaDonBanRepository
from ..dinh_dang import so_vn


class LoiSuaSoXuat(Exception):
    pass


def so_khach_nhan_moi(db: Session, *, order_id: int, kind: str, luot_id: int,
                      order_line_ids: list[int], so_moi: float) -> int:
    """Số khách nhận mới (số nguyên theo đơn vị dòng đơn) của một lượt. Chặn số lẻ và chặn hạ xuống
    dưới số đã ghi hóa đơn gốc / thay thế còn hiệu lực của cặp (dòng đơn, lượt)."""
    nguyen = int(round(so_moi))
    if abs(so_moi - nguyen) > 1e-6:
        raise LoiSuaSoXuat(
            f"Số khách nhận phải là số nguyên theo đơn vị của đơn hàng, không sửa thành {so_moi:g} được.")
    da_ghi = HoaDonBanRepository(db).da_ghi_theo_cap(order_id)
    for lid in order_line_ids:
        da = int(da_ghi.get((lid, kind, luot_id), {}).get("qty", 0))
        if da > nguyen:
            raise LoiSuaSoXuat(
                f"Lần xuất này đã ghi hóa đơn {so_vn(da)}, không giảm còn {so_vn(nguyen)} được. "
                "Sửa, thay thế hoặc huỷ hóa đơn ở Hóa đơn bán trước.")
    return nguyen
