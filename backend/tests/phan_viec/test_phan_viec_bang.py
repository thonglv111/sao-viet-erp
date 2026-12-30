"""Bốn bảng phân việc (gói I, bước I1; cột theo qt-mold `202611212200_create_assignment` và `202612301300_work_receivers`)."""
import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.models.phan_viec import PhanViec, PhanViecKhau, PhanViecKhauBan, PhanViecNhan
from app.models.role import Role
from tests.conftest import phien_da_seed

BANG = ("phan_viec_khau", "phan_viec_khau_ban", "phan_viec_nhan", "phan_viec")


@pytest.fixture
def db():
    yield from phien_da_seed()


def _hong(db, *dong):
    db.add_all(dong)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_du_bang(db):
    assert set(BANG) <= set(inspect(db.get_bind()).get_table_names())


def test_mot_khau_mot_dong_va_moi_ban_mot_lan(db):
    khau = PhanViecKhau(khau="nhan_hang")
    db.add(khau)
    db.commit()
    # Chưa đặt hạn thì không nhắc; khâu khai rồi là đang bật.
    assert (khau.bat, khau.han_chia_gio, khau.han_lam_gio, khau.so_ban) == (True, None, None, 0)
    _hong(db, PhanViecKhau(khau="nhan_hang"))
    _hong(db, PhanViecKhauBan(khau_id=khau.id, so_ban=1, noi_dung={}),
          PhanViecKhauBan(khau_id=khau.id, so_ban=1, noi_dung={}))


def test_moi_loai_chung_tu_mot_vai_nhan(db):
    vai = db.scalars(select(Role.id).limit(2)).all()
    db.add(PhanViecNhan(loai_chung_tu="don_mua_hang", vai_id=vai[0], cach="chia"))
    db.commit()
    _hong(db, PhanViecNhan(loai_chung_tu="don_mua_hang", vai_id=vai[1], cach="nhan"))


def test_viec_moi_dang_cho_chia(db):
    viec = PhanViec(khau="nhan_hang", loai_nguon="don_mua_hang", nguon_id=7, loai_dich="dot_nhan_hang")
    db.add(viec)
    db.commit()
    assert (viec.trang_thai, viec.seq, viec.nguoi_id, viec.dong_ids) == ("cho", 0, None, None)
    assert viec.den_luc is not None
