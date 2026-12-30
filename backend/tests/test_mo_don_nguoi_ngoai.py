"""Người không liên quan mở chi tiết một đơn: máy chủ trả 404, không vỡ 500 (bản rà ma trận 26/12)."""
from __future__ import annotations

import pytest

from app.services.duyet import dang_ky
from app.services.duyet.loai import _don_nhan_su

#: Loại đơn không có loại "huy_…" đi kèm.
KHONG_CO_LUONG_HUY = ["chinh_cong", "may_cham_cong", "cap_nhat_ho_so", "tam_ung", "di_muon"]


@pytest.mark.parametrize("khoa", KHONG_CO_LUONG_HUY)
def test_nguoi_ngoai_khong_duoc_xem_va_khong_vo(monkeypatch, khoa):
    loai = dang_ky.lay(khoa)
    monkeypatch.setattr(loai, "doc_dong", lambda db, i: object(), raising=False)
    monkeypatch.setattr(_don_nhan_su, "xem_duoc", lambda db, user, loai, ids: set())

    assert _don_nhan_su.duoc_xem(None, object(), khoa, 1) is False
