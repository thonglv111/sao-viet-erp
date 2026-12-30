"""Màn Sản xuất tại xưởng: bước CHẠY CHUNG của bài ghép đứng đúng chỗ trong dải bước của lệnh."""
from types import SimpleNamespace as NS

from app.services.san_xuat.xuong import _in_chung, _vi_tri

# Routing của lệnh: CTP(0) In(1) Cán(2) Bế(3) Đóng gói(4)
THU_TU = {"ctp": 0, "in": 1, "can": 2, "be": 3, "dg": 4}


def _riêng(key):
    return NS(lsx_id=7, bai_ghep_cong_doan_id=None, step_key=key)


def _chung(bgcd, key="khoa-cua-bai"):
    return NS(lsx_id=None, bai_ghep_cong_doan_id=bgcd, step_key=key, so_luong_ra=None)


def test_viec_chung_dung_dung_cho_buoc_lenh_ma_no_phu():
    chung = {5: {"step_keys": ["in"]}}
    cvs = [_riêng("dg"), _chung(5), _riêng("ctp"), _riêng("be"), _riêng("can")]
    xep = sorted(cvs, key=lambda c: _vi_tri(c, THU_TU, chung))
    assert [c.step_key for c in xep] == ["ctp", "khoa-cua-bai", "can", "be", "dg"]


def test_mot_buoc_chung_phu_nhieu_buoc_lay_vi_tri_nho_nhat():
    chung = {5: {"step_keys": ["can", "in"]}}
    assert _vi_tri(_chung(5), THU_TU, chung) == 1


def test_khong_tra_duoc_buoc_phu_thi_dung_cuoi():
    chung = {5: {"step_keys": ["khong-co-trong-routing"]}}
    assert _vi_tri(_chung(5), THU_TU, chung) == 10_000
    assert _vi_tri(_chung(9), THU_TU, chung) == 10_000


def test_in_chung_chi_co_o_viec_chung_va_nhan_so_ca_bai():
    chung = {5: {"step_keys": ["in"], "bai_id": 3, "bai": "GB26-0003", "cung_lenh": ["LSX26-0009"]}}
    assert _in_chung(_riêng("in"), chung, 10, None) is None
    r = _in_chung(_chung(5), chung, 150, {"toi_da_nhan": 400})
    assert r == {"bai_ghep_id": 3, "bai_ghep_ma": "GB26-0003", "cung_lenh": ["LSX26-0009"],
                 "da_ghi": 150.0, "ke_hoach": 400.0}
    # Không trần thì lấy số ra kế hoạch của việc; không có nữa thì để trống.
    v = _chung(5); v.so_luong_ra = 300
    assert _in_chung(v, chung, 0, None)["ke_hoach"] == 300.0
    assert _in_chung(_chung(5), chung, 0, None)["ke_hoach"] is None
