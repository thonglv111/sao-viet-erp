"""Nhận hàng về kho mà đơn vị dòng đơn không có trong danh mục: câu báo phải chỉ đúng chỗ sửa.

Thành phẩm vừa đẻ trong chính lần ghi này bị hoàn tác theo, nên bảo người dùng mở nó ở Cấu hình
danh mục ▸ Thành phẩm là chỉ vào một món không tồn tại."""
from __future__ import annotations

import pytest

from app.config import get_settings
from app.db import SessionLocal
from app.models.user import User
from app.services.san_xuat.kho import _he_so_cho_nhap
from app.services.thanh_pham_khai_bao import _khai_moi


def test_mon_vua_de_chua_co_don_vi_thi_bao_them_don_vi_vao_danh_muc(client):
    with SessionLocal() as db:
        tp = _khai_moi(db, customer_id=None, ten="Thẻ nhân viên", dvt="thẻ")
        with pytest.raises(ValueError) as e:
            _he_so_cho_nhap(db, None, tp, "to")
        assert str(e.value) == (
            "Đơn vị «thẻ» của dòng đơn «Thẻ nhân viên» chưa có trong danh mục nên chưa nhập kho được. "
            "Thêm đơn vị «thẻ» ở Cấu hình danh mục ▸ Đơn vị & quy đổi rồi làm lại."
        )


def test_mon_da_co_san_chua_khai_don_vi_thi_bao_khai_o_thanh_pham(client):
    with SessionLocal() as db:
        _khai_moi(db, customer_id=None, ten="Thẻ cũ", dvt="thẻ")
        db.commit()
    with SessionLocal() as db:
        from app.models.vat_lieu_kho import VatTuInAn

        tp = db.query(VatTuInAn).filter(VatTuInAn.ten == "Thẻ cũ").one()
        with pytest.raises(ValueError, match="khai ở Cấu hình danh mục ▸ Thành phẩm rồi gửi lại"):
            _he_so_cho_nhap(db, None, tp, "to")


def test_nguoi_khong_them_duoc_don_vi_thi_bao_nho_nguoi_quan_ly_danh_muc(client):
    """Chỉ người có ô Thao tác Đơn vị & quy đổi mới được chỉ tới màn ấy; người khác bị chỉ tới đó là
    đi vào ngõ cụt (bấm Nhận về ở Thuê gia công là vai Kế hoạch SX)."""
    with SessionLocal() as db:
        tp = _khai_moi(db, customer_id=None, ten="Thẻ nhân viên", dvt="thẻ")
        khong_quyen = User(id=999999, username="khong_quyen", name="Không quyền", role_id=None)
        with pytest.raises(ValueError) as e:
            _he_so_cho_nhap(db, None, tp, "to", user=khong_quyen)
        assert str(e.value) == (
            "Đơn vị «thẻ» của dòng đơn «Thẻ nhân viên» chưa có trong danh mục nên chưa nhập kho được. "
            "Nhờ người quản lý danh mục thêm đơn vị «thẻ» rồi làm lại."
        )
        admin = db.query(User).filter(User.username == get_settings().seed_admin_username).one()
        with pytest.raises(ValueError, match="ở Cấu hình danh mục ▸ Đơn vị & quy đổi rồi làm lại"):
            _he_so_cho_nhap(db, None, tp, "to", user=admin)
