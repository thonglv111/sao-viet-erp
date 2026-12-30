"""Chữ màn Quy trình duyệt lấy từ khai báo của từng loại chứng từ."""
from __future__ import annotations

from app.db import SessionLocal
from app.services.duyet import cau_hinh


def test_nhom_la_chu_tieng_viet_va_moi_loai_noi_dieu_xay_ra_khi_bi_tu_choi(client):
    with SessionLocal() as db:
        ds = {d["type"]: d for d in cau_hinh.danh_sach_loai(db)}
    assert {d["subsystem"] for d in ds.values()} <= {"Bán hàng", "Mua hàng", "Nhân sự"}, ds
    ngan = {k: d["onEnd"]["short"] for k, d in ds.items()}
    assert "hủy" not in " ".join(ngan.values()).lower()
    assert ngan["don_mua_hang"] == "Trả lại để sửa"
    assert ngan["bao_gia"] == "Khóa báo giá"
    assert ngan["nghi_phep"] == "Đơn bị từ chối"
    assert ngan["huy_nghi_phep"] == "Giữ nguyên đơn"
    assert ds["don_mua_hang"]["onEnd"]["sentence"] == "đơn mua được trả lại người lập để sửa rồi gửi lại"
