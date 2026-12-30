"""Hộp Từ chối nói đúng theo loại: bị từ chối ở bước kết thúc thì có gửi duyệt lại được không."""
from __future__ import annotations

from types import SimpleNamespace

from app.services.duyet import dang_ky
from tests.duyet.test_bao_gia_don_mua import (  # noqa: F401  (admin, sep là fixture)
    _bg, _dat_luong, _so_do, _tr, _viec, admin, sep,
)


def test_viec_bao_gia_mang_co_gui_lai_duoc(client, admin, sep):
    uid, h = sep
    _dat_luong(client, admin, "bao_gia", _so_do(uid))
    q = _bg(client, admin)
    _tr(client, admin, q, "pending_approval")
    viec = client.get(f"/api/duyet/tasks/{_viec(client, h)}", headers=h).json()
    assert viec["level"]["returnTo"] == "end" and viec["canResubmit"] is True


def test_don_nhan_su_va_bao_gia_thuong_mai_tu_choi_la_het(client):
    for khoa in ("nghi_phep", "tang_ca", "tam_ung", "di_muon"):
        assert dang_ky.lay(khoa).gui_lai_duoc(None) is False, khoa
    for khoa in ("don_mua_hang", "phieu_giao_hang"):
        assert dang_ky.lay(khoa).gui_lai_duoc(None) is True, khoa
    bao_gia = dang_ky.lay("bao_gia")
    assert bao_gia.gui_lai_duoc(SimpleNamespace(loai="in_an")) is True
    assert bao_gia.gui_lai_duoc(SimpleNamespace(loai="thuong_mai")) is False
