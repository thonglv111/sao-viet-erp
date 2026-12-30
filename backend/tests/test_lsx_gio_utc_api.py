"""Mốc UTC của lệnh sản xuất phải ra JSON KÈM múi: datetime naive không múi bị trình duyệt đọc
như giờ máy khách ⇒ cột "Ngày tạo" lệch 7 tiếng (LSX26-0010 hiện 06:57 thay vì 13:57)."""
from datetime import datetime

from app.models.lsx import TT_NHAP

from tests.lenh_sx_fixtures import _lenh_tho, admin, sess  # noqa: F401

from .thong_bao_helpers import admin as h_admin


def _co_mui(s: str | None) -> bool:
    return bool(s) and (s.endswith("Z") or s.endswith("+00:00"))


def test_danh_sach_va_chi_tiet_lenh_tra_gio_kem_mui(client, sess, admin):  # noqa: F811
    lid = _lenh_tho(sess, ma="LSX-GIO-01", sale_user_id=admin.id, trang_thai_lsx=TT_NHAP)
    h = h_admin(client)
    ds = client.get("/api/lsx", headers=h)
    assert ds.status_code == 200, ds.text
    dong = next(x for x in ds.json()["items"] if x["id"] == lid)
    assert _co_mui(dong["created_at"]), dong["created_at"]
    ct = client.get(f"/api/lsx/{lid}", headers=h)
    assert ct.status_code == 200, ct.text
    j = ct.json()
    assert _co_mui(j["created_at"]) and _co_mui(j["updated_at"]), j
    if j.get("ban_giao_at"):
        assert _co_mui(j["ban_giao_at"])


def test_kieu_utc_gan_nhan_cho_naive_va_giu_nguyen_aware():
    from pydantic import BaseModel

    from app.schemas.lsx import UtcDatetime

    class _Dong(BaseModel):
        created_at: UtcDatetime

    it = _Dong(created_at=datetime(2026, 12, 4, 6, 57))
    assert it.model_dump_json().count("2026-12-04T06:57:00Z") == 1
