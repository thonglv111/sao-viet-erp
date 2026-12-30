"""Tab Trạng thái cần biết trạng thái nào là "chờ duyệt" của từng loại (để đặt link sang Luồng duyệt)."""
import app.services.duyet.loai  # noqa: F401  (đăng ký các loại)
from app.services.duyet import dang_ky


def test_loai_nao_cung_noi_ro_trang_thai_cho_duyet():
    loai = dang_ky.tat_ca()
    assert len(loai) >= 12
    loai = {x.khoa: x for x in loai}
    thieu = [k for k, x in loai.items()
             if x.trang_thai().get("cho_duyet") not in {s["key"] for s in x.trang_thai()["states"]}]
    assert thieu == []
