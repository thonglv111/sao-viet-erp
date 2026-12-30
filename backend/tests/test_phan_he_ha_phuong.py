"""Phân hệ CHỈ In Hà Phương có (`thuong_mai`, `giao_hang_hp`) — mặc định tắt, bật bằng `PHAN_HE_BAT`."""
from __future__ import annotations

from app.config import settings
from app.phan_he import module_bi_tat, phan_he_tat, tat


def test_mac_dinh_sao_viet_nhat_khong_thay(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "")
    assert tat("thuong_mai") and tat("giao_hang_hp")
    # Ba cờ 18/11/2026 (CK đơn thương mại đi theo `thuong_mai`): sắp giấy, chuyển kho thành phẩm, số từng người.
    assert tat("sap_xep_giay") and tat("chuyen_kho_tp") and tat("san_luong_tung_nguoi")
    assert module_bi_tat("hang_thuong_mai") and module_bi_tat("xe_giao_hang")
    assert not tat("giao_hang") and not module_bi_tat("dm_vat_tu")


def test_ha_phuong_khai_thi_bat(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "luong,giao_hang")
    monkeypatch.setattr(settings, "phan_he_bat",
                        "thuong_mai, giao_hang_hp, sap_xep_giay, chuyen_kho_tp, san_luong_tung_nguoi,"
                        " chep_hang_khach_khac, loc_theo_lien_he, dieu_chuyen_hai_buoc, app_dien_thoai, chu_bat")
    # In Hà Phương không bật ảnh khuôn mặt (spec 08/12/2026), nhãn mặt giả và xuất kho âm nên chúng vẫn nằm trong tập tắt.
    # `san_xuat_tai_xuong` cũng chưa bật ở đây (bật riêng khi xưởng chuyển sang một người nhập).
    assert phan_he_tat() == frozenset({"luong", "giao_hang", "khuon_mat", "nhan_mat_gia", "xuat_kho_am", "chia_viec",
                                       "san_xuat_tai_xuong"})
    assert not module_bi_tat("hang_thuong_mai") and not module_bi_tat("xe_giao_hang")


def test_bat_mot_phan_he(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")
    assert not tat("thuong_mai") and tat("giao_hang_hp")
