"""Ghim chế độ báo giá CŨ (Hà Phương: `thuong_mai` bật ⇒ báo giá thường gửi khách thẳng từ Nháp).

Từ 15/12/2026 bản Sao Việt Nhật bắt MỌI báo giá phải trình duyệt (`phan_he.bao_gia_phai_duyet`). Các test
về gửi khách, khách chốt, tạo phiên bản, PDF… không nhằm kiểm luật duyệt nên ghim chế độ cũ cho gọn; luật
duyệt mới do `test_bao_gia_phai_duyet_het.py` kiểm ở cả hai chế độ."""
import pytest

from app.config import settings


@pytest.fixture
def che_do_ha_phuong(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")
