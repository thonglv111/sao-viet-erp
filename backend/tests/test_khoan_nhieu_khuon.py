"""Tiền lên khuôn khi một bước dùng nhiều khuôn (Task 7, kế hoạch bốn loại khuôn).

Hai chip máy dò từ khuôn của bước lệnh (không ai tick):
- Trùng khuôn: lần ghi liền trước trên cùng máy dùng CÙNG BỘ khuôn.
- Khuôn mới: lần ghi đầu tiên từng dùng ít nhất một khuôn do lệnh LÀM MỚI (`lam_moi_lsx_id`).
Khuôn khai tay (không có `lam_moi_lsx_id`) chạy lần đầu thì cả hai chip bằng 0 (giá khuôn cũ).
"""
from __future__ import annotations

import itertools
from datetime import date

import pytest

from app.models.khuon_be import KhuonBe
from app.models.lsx import Lsx, LsxCongDoan
from app.services.khoan_ky import KhoanKyService
from tests.conftest import phien_da_seed
from tests.test_khoan_dot_2_tinh import CT_BE_KHUON, NGAY, _Nen2, _muc
from tests.test_khoan_ky import NAM, THANG

_dem = itertools.count(1)


@pytest.fixture()
def nen():
    gen = phien_da_seed()
    db = next(gen)
    try:
        yield _Nen2(db)
    finally:
        db.rollback()
        gen.close()


def _khuon(nen, ma, *, lam_moi_lsx_id=None, loai="khuon_be"):
    k = KhuonBe(ma=ma, ten=f"Khuôn {ma}", loai=loai, lam_moi_lsx_id=lam_moi_lsx_id)
    nen.db.add(k)
    nen.db.flush()
    return k


def _lenh(nen):
    i = next(_dem)
    l = Lsx(ma=f"LSX-NK-{i}", ten="Hộp", order_id=1, order_line_id=1, so_luong_dat=1000)
    nen.db.add(l)
    nen.db.flush()
    return l


def _viec(nen, to, may_id, khuons, lenh=None):
    """Công việc của một bước lệnh gán `khuons` (list KhuonBe; rỗng = bước không khuôn)."""
    lenh = lenh or _lenh(nen)
    buoc = LsxCongDoan(lsx_id=lenh.id, ten="Bế")
    nen.db.add(buoc)
    nen.db.flush()
    buoc.dat_khuons([k.id for k in khuons])
    nen.db.flush()
    cv = nen.cv(to)
    cv.may_id, cv.lsx_cong_doan_id = may_id, buoc.id
    nen.db.flush()
    return cv


def _tien(nen, nguoi):
    kq = KhoanKyService(nen.db).tinh(NAM, THANG, _muc((nguoi, 10_000_000)))
    return [d["tien_lan_ghi"] for d in kq["theo_nguoi"][nguoi.id] if d["loai"] == "lan_ghi"]


def _dung(nen, ten="Tổ bế"):
    to = nen.to(ten)
    e = nen.nv(to, "E")
    k = nen.khoan2(CT_BE_KHUON, gia_co_dinh=50_000, don_gia=10)
    return to, e, k


def _quy_cach_rong(monkeypatch):
    monkeypatch.setattr(KhoanKyService, "_quy_cach", lambda self, cv, lenh, bai: {})


def test_buoc_ba_khuon_moi_chi_ghi_tien_mot_lan(nen, monkeypatch):
    _quy_cach_rong(monkeypatch)
    to, e, k = _dung(nen)
    l = _lenh(nen)
    ks = [_khuon(nen, f"KB-3-{i}", lam_moi_lsx_id=l.id) for i in range(3)]
    cv = _viec(nen, to, 901, ks, lenh=l)
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv, gio=(8, 9))
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv, gio=(10, 11))
    # Lần 1: khuôn mới ⇒ 80.000 một lần (không ×3) + 1000 × 10. Lần 2: cả bộ trùng lần trước ⇒ 0.
    assert _tien(nen, e) == [90_000, 10_000]


def test_ca_bo_giong_lan_truoc_la_trung_khuon_giong_mot_phan_thi_khong(nen, monkeypatch):
    _quy_cach_rong(monkeypatch)
    to, e, k = _dung(nen)
    a, b, c = (_khuon(nen, f"KB-P-{x}") for x in "abc")
    cv1 = _viec(nen, to, 902, [a, b])
    cv2 = _viec(nen, to, 902, [b, a])          # cùng bộ, khác thứ tự ⇒ vẫn là cùng bộ
    cv3 = _viec(nen, to, 902, [a, b, c])       # thêm một khuôn ⇒ không trùng
    cv4 = _viec(nen, to, 902, [a, b, c])       # cùng bộ với lần liền trước ⇒ trùng
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv1, gio=(8, 9))
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv2, gio=(9, 10))
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv3, gio=(10, 11))
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv4, gio=(11, 12))
    # Khuôn khai tay (chưa làm mới qua lệnh): không có Khuôn mới ⇒ lên khuôn thường 50.000.
    assert _tien(nen, e) == [60_000, 10_000, 60_000, 10_000]


def test_it_nhat_mot_khuon_lam_moi_chay_lan_dau_la_khuon_moi(nen, monkeypatch):
    _quy_cach_rong(monkeypatch)
    to, e, k = _dung(nen)
    l = _lenh(nen)
    cu = _khuon(nen, "KB-CU")                              # khai tay
    moi = _khuon(nen, "KB-MOI", lam_moi_lsx_id=l.id)       # lệnh này làm mới
    cv = _viec(nen, to, 903, [cu, moi], lenh=l)
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv, gio=(8, 9))
    assert _tien(nen, e) == [90_000]


def test_khuon_khai_tay_chay_lan_dau_ca_hai_chip_bang_0_gia_khuon_cu(nen, monkeypatch):
    _quy_cach_rong(monkeypatch)
    to, e, k = _dung(nen)
    cu = _khuon(nen, "KB-TAY")
    cv = _viec(nen, to, 904, [cu])
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv, gio=(8, 9))
    # Không trùng, không mới ⇒ gia_co_dinh 50.000 (giá khuôn cũ) + 10.000.
    assert _tien(nen, e) == [60_000]


def test_buoc_khong_khuon_ca_hai_chip_bang_0(nen, monkeypatch):
    _quy_cach_rong(monkeypatch)
    to, e, k = _dung(nen)
    cv = _viec(nen, to, 905, [])
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv, gio=(8, 9))
    assert _tien(nen, e) == [60_000]


def test_khuon_moi_chi_la_lan_ghi_dau_tien_cua_khuon(nen, monkeypatch):
    """Lệnh khác chạy lại cùng khuôn đã làm mới ⇒ khuôn không còn mới."""
    _quy_cach_rong(monkeypatch)
    to, e, k = _dung(nen)
    l = _lenh(nen)
    moi = _khuon(nen, "KB-LAN-DAU", lam_moi_lsx_id=l.id)
    cv1 = _viec(nen, to, 906, [moi], lenh=l)
    cu = _khuon(nen, "KB-DEM")
    cv_giua = _viec(nen, to, 906, [cu])
    cv2 = _viec(nen, to, 906, [moi])
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv1, gio=(8, 9))
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv_giua, gio=(9, 10))
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv2, gio=(10, 11))
    assert _tien(nen, e) == [90_000, 60_000, 60_000]


# Điều dễ sai 3: lần ghi đã tính "Khuôn mới" trước khi nâng cấp phải còn nguyên sau migration.
def test_migration_0516_khuon_da_co_lan_ghi_giu_khuon_moi(nen, monkeypatch):
    from app.db_migrations import _migrate_khuon_lam_moi_tu_lan_ghi

    _quy_cach_rong(monkeypatch)
    to, e, k = _dung(nen)
    cu_chay = _khuon(nen, "KB-DA-CHAY")        # khai tay, ĐÃ có lần ghi trước nâng cấp
    cu_chua = _khuon(nen, "KB-CHUA-CHAY")      # khai tay, chưa chạy lần nào
    cv = _viec(nen, to, 907, [cu_chay])
    nen.ghi2(to, k, NGAY, 1000, [e], cv=cv, gio=(8, 9))
    nen.db.flush()
    # Trước migration: khuôn khai tay ⇒ chip 0 ⇒ giá khuôn cũ. (Hành vi sau nâng cấp của khuôn
    # chưa từng chạy.) Sổ cũ đã tính Khuôn mới cho lần ghi này, nên migration phải khôi phục.
    assert _tien(nen, e) == [60_000]

    nen.db.commit()   # migration thật chạy trên dữ liệu đã commit (inspector SQLite làm rơi giao dịch dở)
    _migrate_khuon_lam_moi_tu_lan_ghi(nen.db)
    _migrate_khuon_lam_moi_tu_lan_ghi(nen.db)   # idempotent
    nen.db.refresh(cu_chay)
    nen.db.refresh(cu_chua)
    assert cu_chay.lam_moi_lsx_id == nen.db.get(LsxCongDoan, cv.lsx_cong_doan_id).lsx_id
    assert cu_chua.lam_moi_lsx_id is None
    assert _tien(nen, e) == [90_000]            # Khuôn mới như trước nâng cấp, tổng tiền kỳ không đổi


def test_migration_0516_khong_de_len_khuon_da_co_lenh_lam_moi(nen):
    from app.db_migrations import _migrate_khuon_lam_moi_tu_lan_ghi

    l = _lenh(nen)
    k = _khuon(nen, "KB-GIU", lam_moi_lsx_id=l.id)
    nen.db.commit()
    _migrate_khuon_lam_moi_tu_lan_ghi(nen.db)
    nen.db.refresh(k)
    assert k.lam_moi_lsx_id == l.id


_ = date
