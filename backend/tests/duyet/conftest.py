"""Ca của bộ máy duyệt tự dựng luồng: không dựng sẵn luồng đơn nhân sự."""
import pytest


@pytest.fixture
def luong_don_nhan_su() -> bool:
    return False
