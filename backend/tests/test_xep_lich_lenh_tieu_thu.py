"""Bốn chỗ TIÊU THỤ lịch phải đọc được lệnh xếp ở màn 3.

Màn 3 lưu MỘT mốc cho cả lệnh và không đẻ dòng `xep_lich_cong_doan` nào. Bốn nơi dưới đây trước
giờ chỉ biết bảng lịch cũ, nên nếu không nối thì mỗi nơi hỏng một kiểu ÂM THẦM:

- giữ chỗ vật tư: lệnh bị coi là chưa qua cửa kế hoạch → nhả chỗ đã giữ;
- kế hoạch vật tư: "ngày cần" rơi về suy đoán từ hạn SX thay vì giờ bước thật;
- màn Máy: máy đang chạy hiện "rảnh" — sai theo hướng nguy hiểm nhất, người ta đẩy thêm việc vào (bài này gỡ 08/11/2026 cùng tốc độ máy: không còn khoảng chạy dự kiến để so);
- bàn tổ: thẻ việc ra TRỐNG GIỜ, tổ không xếp được thứ tự làm.

Không cái nào trong bốn cái đó làm test khác đỏ, nên phải có bộ riêng chốt lại.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.repositories.xep_lich_lenh_repo import XepLichLenhRepository
from app.services.xep_lich import XepLichLenhService
from app.services.xep_lich.moc import lsx_da_xep, moc_theo_buoc
from tests.test_xep_lich_service import (  # noqa: F401
    _hai_lsx_san_sang,
    _khai_giay_len_buoc_in,
    admin,
    customer,
    db,
    lsx_svc,
    orders,
)

MOC = datetime(2026, 9, 11, 8, 0)


@pytest.fixture
def svc3(db):
    return XepLichLenhService(db, XepLichLenhRepository(db))


@pytest.fixture
def lenh(db, orders, lsx_svc, admin, customer):
    ds = _hai_lsx_san_sang(db, orders, lsx_svc, admin, customer)
    _khai_giay_len_buoc_in(db, ds[0].id)
    db.commit()
    return ds[0]


def test_cau_moc_tra_ve_tung_buoc(db, svc3, lenh):
    svc3.dat_moc(lenh.id, MOC)
    assert lsx_da_xep(db) == {lenh.id}
    moc = moc_theo_buoc(db, [lenh.id])
    assert moc, "lệnh đã xếp mà cầu không trả mốc bước nào"
    assert all(kt >= bd for bd, kt in moc.values())


def test_lenh_chua_xep_thi_cau_im_lang(db, lenh):
    """Không có dòng ⇒ không có mốc: chỗ gọi rơi về đường cũ, không phải nhận số bịa."""
    assert lsx_da_xep(db) == set()
    assert moc_theo_buoc(db, [lenh.id]) == {}


def test_giu_cho_chi_coi_lenh_da_day_la_da_qua_cua(db, svc3, lenh, admin):
    """Từ 12/12/2026 "đã qua cửa kế hoạch" = đã ĐẨY. Đặt mốc (không còn đường hẹn) không đổi gì."""
    from app.models.vat_tu_giu_cho import NGUON_KHO, VatTuGiuCho
    from app.repositories.giu_cho_repo import GiuChoRepository

    db.add(VatTuGiuCho(hang_loai="vat_tu", hang_id=1, kho_rong=0, kho_dai=0, don_vi_goc="kg",
                       lsx_id=lenh.id, so_luong=1, nguon=NGUON_KHO))
    db.commit()
    svc3.dat_moc(lenh.id, MOC)
    assert lenh.id not in GiuChoRepository(db).chu_the_da_xep_lich()[0]
    lenh.trang_thai = "da_phat_hanh"
    db.commit()
    assert lenh.id in GiuChoRepository(db).chu_the_da_xep_lich()[0]


def test_the_viec_duoi_xuong_co_gio_du_kien(db, svc3, lenh, admin):
    """Chốt cuối: phát hành từ màn 3 xong, bàn tổ phải thấy giờ chứ không phải ô trống."""
    from app.models.san_xuat import SanXuatCongViec

    svc3.dat_moc(lenh.id, MOC)
    svc3.phat_hanh(lenh.id, actor=admin)
    cvs = db.query(SanXuatCongViec).filter(SanXuatCongViec.lsx_id == lenh.id).all()
    assert cvs, "phát hành xong mà không đẻ công việc nào"
    co_gio = [c for c in cvs if c.du_kien_bat_dau is not None]
    assert co_gio, "mọi thẻ việc đều trống giờ — cầu mốc chưa vào tới snapshot"
    assert all(c.du_kien_ket_thuc >= c.du_kien_bat_dau for c in co_gio)
