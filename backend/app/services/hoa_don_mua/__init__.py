"""Hóa đơn mua (04/12/2026): bản ghi hoá đơn của nhà cung cấp, trỏ DÒNG đợt giao của nhiều phiếu mua.

Chỉ xuất khẩu phần ĐỌC (`doc.py`). Phần ghi nằm ở `ghi.py`, import trực tiếp
(`from .hoa_don_mua.ghi import HoaDonMuaService`) vì nó cần `purchase_service` — kéo vào đây sẽ
tạo vòng import với chính `purchase_service`.
"""
from .doc import (  # noqa: F401
    HoaDonNhe,
    da_ghi_theo_dong_dot,
    dong_dot_co_hoa_don,
    dot_thieu_hoa_don,
    hoa_don_cua_dot,
    ma_hoa_don_ghep,
    ngay_hoa_don_som_cua_dot,
    phieu_co_dong_hoa_don,
    so_hoa_don_ghep,
)
