"""Các test phân việc viết cho đủ đường (kể cả trưởng phòng chia), nên bật `chia_viec`; đường ẩn (mặc định
của máy chủ) kiểm ở `test_an_chia.py`."""
import pytest

from app.config import settings


@pytest.fixture(autouse=True)
def bat_chia_viec(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_bat", "chia_viec")
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang")  # bản cài dùng Phiếu giao hàng
