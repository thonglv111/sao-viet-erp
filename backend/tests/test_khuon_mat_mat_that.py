"""Nghi mặt giả (spec 2026-12-09-cham-cong-nghi-mat-gia-design.md).

Luật nhãn chạy ở CI (không OpenCV). Phần chạy mô hình ResNet-50 thật chỉ chạy khi máy có OpenCV.
"""
from __future__ import annotations

import importlib.util

import pytest

from app import phan_he
from app.config import get_settings
from app.khuon_mat import chay, may_chu, mo_hinh, so_khop, xu_ly
from app.models.attendance import (
    MAT_DUNG, MAT_KHONG_CHAC, MAT_KHONG_DUNG, MAT_KHONG_RO, MAT_NGHI_GIA, AttendanceLog,
)
from app.repositories.attendance_repo import AttendanceRepository
from app.repositories.loc_don_nhan_su import LocDon
from app.services import don_anh_cham_cong
from tests.test_khuon_mat_so_khop import (  # noqa: F401
    GOC, Doc, _cac_mau, _luot, _mau, _nv, _xem, truc, vec,
)
from tests.test_khuon_mat_so_khop import db, kho  # noqa: F401

GIA = 0.01
THAT = 0.95


@pytest.fixture(autouse=True)
def _bat_nhan(monkeypatch):
    """Nhãn mặc định tắt (chỉ staging bật); test luật nhãn thì bật lên."""
    monkeypatch.setattr(get_settings(), "khuon_mat_nhan_gia", True)


class Cham:
    """Bộ chấm mặt thật giả: điểm theo byte của ảnh, ghi lại đã được gọi cho ảnh nào."""

    def __init__(self, diem: dict[bytes, float | None]):
        self.diem = diem
        self.da_cham: list[bytes] = []

    def __call__(self, jpeg: bytes) -> float | None:
        self.da_cham.append(jpeg)
        return self.diem.get(jpeg)


# --- luật nhãn ---------------------------------------------------------------------------------


@pytest.mark.parametrize("goc", [MAT_DUNG, MAT_KHONG_CHAC])
def test_diem_thap_thanh_nghi_mat_gia(goc):
    kl = so_khop.xet_mat_that(so_khop.KetLuan(goc, 0.8, lam_mau=True), GIA)
    assert (kl.ket_qua, kl.diem, kl.lam_mau) == (MAT_NGHI_GIA, 0.8, False)


def test_khong_dung_mat_ma_anh_gia_thi_van_la_nghi_mat_gia_va_giu_nguoi_giong():
    """Cùng một kiểu gian lận (giơ ảnh in, màn hình) chỉ ra một nhãn (chốt 10/12/2026)."""
    kl = so_khop.xet_mat_that(so_khop.KetLuan(MAT_KHONG_DUNG, 0.1, giong=7), GIA)
    assert (kl.ket_qua, kl.diem, kl.giong, kl.lam_mau) == (MAT_NGHI_GIA, 0.1, 7, False)


def test_khong_dung_mat_ma_anh_that_thi_giu_nguyen():
    goc = so_khop.KetLuan(MAT_KHONG_DUNG, 0.1, giong=7)
    assert so_khop.xet_mat_that(goc, THAT) is goc


@pytest.mark.parametrize("diem, giong, khong_giong", [
    (0.1, None, True),                      # khác hẳn mẫu của mình
    (so_khop.NGUONG_KHAC, None, False),     # lưng chừng thì không nói gì
    (0.9, None, False),
    (0.3, 7, True),                         # giống người khác
    (None, None, False),                    # chưa có mẫu để so
])
def test_khong_giong_mau(diem, giong, khong_giong):
    assert so_khop.khong_giong_mau(diem, giong) is khong_giong


@pytest.mark.parametrize("diem", [None, so_khop.NGUONG_MAT_GIA, THAT])
def test_khong_co_diem_hoac_du_diem_thi_giu_nguyen(diem):
    goc = so_khop.KetLuan(MAT_DUNG, 0.9)
    assert so_khop.xet_mat_that(goc, diem) is goc


# --- tiến trình so mặt -------------------------------------------------------------------------


def test_giong_mau_nhung_mat_gia_thi_gan_nhan_va_luu_diem(db, kho):
    a = _nv(db)
    _mau(db, kho, a, b"ma", GOC)
    luot = _luot(db, kho, a, b"x")
    cham = Cham({b"x": GIA})
    xu_ly.xu_ly_mot_viec(db, Doc({b"x": GOC}), cham)
    dong = _xem(db, luot)
    assert (dong.mat_ket_qua, dong.mat_that_diem) == (MAT_NGHI_GIA, pytest.approx(GIA))
    assert dong.mat_diem == pytest.approx(1.0)
    assert cham.da_cham == [b"x"]


def test_mat_that_thi_van_dung_va_van_luu_diem(db, kho):
    a = _nv(db)
    _mau(db, kho, a, b"ma", GOC)
    luot = _luot(db, kho, a, b"x")
    xu_ly.xu_ly_mot_viec(db, Doc({b"x": GOC}), Cham({b"x": THAT}))
    dong = _xem(db, luot)
    assert (dong.mat_ket_qua, dong.mat_that_diem) == (MAT_DUNG, pytest.approx(THAT))


def test_khac_mat_va_anh_gia_thi_gan_nghi_mat_gia_va_giu_diem_giong(db, kho):
    a = _nv(db)
    _mau(db, kho, a, b"ma", GOC)
    luot = _luot(db, kho, a, b"x")
    xu_ly.xu_ly_mot_viec(db, Doc({b"x": truc(1)}), Cham({b"x": GIA}))
    dong = _xem(db, luot)
    assert dong.mat_ket_qua == MAT_NGHI_GIA
    assert so_khop.khong_giong_mau(dong.mat_diem, dong.mat_giong_employee_id)


def test_luot_dau_mat_gia_khong_thanh_anh_mau(db, kho):
    luot = _luot(db, kho, _nv(db), b"x")
    xu_ly.xu_ly_mot_viec(db, Doc({b"x": GOC}), Cham({b"x": GIA}))
    assert _xem(db, luot).mat_ket_qua == MAT_NGHI_GIA
    assert _cac_mau(db) == []


def test_khong_ro_mat_thi_khong_cham(db, kho):
    luot = _luot(db, kho, _nv(db), b"x")
    cham = Cham({b"x": GIA})
    xu_ly.xu_ly_mot_viec(db, Doc({b"x": None}), cham)
    dong = _xem(db, luot)
    assert (dong.mat_ket_qua, dong.mat_that_diem) == (MAT_KHONG_RO, None)
    assert cham.da_cham == []


def test_mo_hinh_chong_gia_hong_thi_so_nhu_cu(db, kho):
    a = _nv(db)
    _mau(db, kho, a, b"ma", GOC)
    luot = _luot(db, kho, a, b"x")
    xu_ly.xu_ly_mot_viec(db, Doc({b"x": GOC}), Cham({}))
    dong = _xem(db, luot)
    assert (dong.mat_ket_qua, dong.mat_that_diem) == (MAT_DUNG, None)


def test_phan_he_tat_thi_chi_ghi_diem(db, kho, monkeypatch):
    monkeypatch.setattr(get_settings(), "khuon_mat_nhan_gia", False)
    monkeypatch.setattr(get_settings(), "phan_he_bat", "")
    a = _nv(db)
    _mau(db, kho, a, b"ma", GOC)
    luot = _luot(db, kho, a, b"x")
    xu_ly.xu_ly_mot_viec(db, Doc({b"x": GOC}), Cham({b"x": GIA}))
    dong = _xem(db, luot)
    assert (dong.mat_ket_qua, dong.mat_that_diem) == (MAT_DUNG, pytest.approx(GIA))


@pytest.mark.parametrize("co_rieng, phan_he_bat, tat", [
    (False, "", True),
    (True, "", False),
    (False, "nhan_mat_gia", False),
])
def test_nhan_mat_dinh_tat_bat_bang_env_rieng_hoac_phan_he_bat(monkeypatch, co_rieng, phan_he_bat, tat):
    monkeypatch.setattr(get_settings(), "khuon_mat_nhan_gia", co_rieng)
    monkeypatch.setattr(get_settings(), "phan_he_bat", phan_he_bat)
    assert phan_he.tat(phan_he.NHAN_MAT_GIA) is tat


def test_loi_so_luc_chup_khong_cham_mat_that(db, kho, monkeypatch):
    """Người chụp không phải đợi, cũng không được biết máy nghi mặt giả kẻo chỉnh tới khi lọt."""

    def khong_duoc_goi(jpeg):
        raise AssertionError("lời so lúc chụp không được chấm mặt thật")

    monkeypatch.setattr(mo_hinh, "diem_mat_that_jpeg", khong_duoc_goi)
    a = _nv(db)
    assert may_chu.so_ngay(db, a, b"x", Doc({b"x": GOC})) == "chua_co_mau"
    _mau(db, kho, a, b"ma", GOC)
    assert may_chu.so_ngay(db, a, b"y", Doc({b"y": GOC})) == "dung"


def test_vong_hang_doi_dua_bo_cham_that_vao(monkeypatch):
    nhan = []

    class Dung:
        def is_set(self):
            return bool(nhan)

        def wait(self, giay=None):
            pass

    monkeypatch.setattr(chay.xu_ly, "gui_lai_luot_ket", lambda db: 0)
    monkeypatch.setattr(chay.xu_ly, "xu_ly_mot_viec", lambda db, doc, cham: nhan.append(cham) or True)
    chay._vong_hang_doi(Dung(), may_chu.BoDoc(lambda jpeg: None))
    assert nhan == [mo_hinh.diem_mat_that_jpeg]


# --- nhân sự lọc, đếm, giữ ảnh ------------------------------------------------------------------


def test_loc_va_dem_nhan_nghi_mat_gia(db, kho):
    a = _nv(db)
    nghi = _luot(db, kho, a, b"x", gui=False)
    _luot(db, kho, a, b"y", gui=False)
    db.get(AttendanceLog, nghi).mat_ket_qua = MAT_NGHI_GIA
    db.commit()
    repo = AttendanceRepository(db)
    dong, tong = repo.loc_logs(employee_ids=None, loc=LocDon(), q=None, limit=10, offset=0,
                               nhan=[MAT_NGHI_GIA])
    assert (tong, [d.id for d in dong]) == (1, [nghi])
    assert repo.dem_nhan_logs(employee_ids=None, loc=LocDon(), q=None)[MAT_NGHI_GIA] == 1


def test_anh_nghi_mat_gia_giu_dai():
    assert MAT_NGHI_GIA in don_anh_cham_cong.KET_QUA_GIU_DAI


# --- mô hình thật -------------------------------------------------------------------------------


@pytest.mark.skipif(importlib.util.find_spec("cv2") is None, reason="máy không có OpenCV")
def test_mo_hinh_that_cho_xac_suat():
    """Chạy ở tiến trình riêng: nạp OpenCV vào tiến trình pytest làm hỏng bài kiểm "web không cần OpenCV"."""
    import subprocess
    import sys
    from pathlib import Path

    ma = "\n".join([
        "import cv2, numpy as np",
        "from app.khuon_mat import mo_hinh",
        "assert len(mo_hinh.nap_mat_that()) == 1",
        "anh = np.random.default_rng(0).integers(0, 255, (640, 640, 3), dtype=np.uint8)",
        "d = mo_hinh.diem_mat_that_jpeg(cv2.imencode('.jpg', anh)[1].tobytes())",
        "assert d is not None and 0.0 <= d <= 1.0, d",
        "assert mo_hinh.diem_mat_that_jpeg(b'khong phai anh') is None",
    ])
    kq = subprocess.run([sys.executable, "-c", ma], cwd=Path(__file__).resolve().parents[1],
                        capture_output=True, text=True, timeout=120)
    assert kq.returncode == 0, kq.stderr
