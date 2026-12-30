"""Guard: mỗi route làm đổi dữ liệu phải được khai rõ là có ghi Nhật ký hoạt động hay cố ý bỏ qua.

Đánh dấu tường minh ở `tests/route_nhat_ky.py`, không đoán theo tên hàm hay quét mã."""
from __future__ import annotations

from fastapi.routing import APIRoute

from app.main import app

from .route_nhat_ky import BO_QUA, CO_GHI


def _route_ghi() -> set[str]:
    return {
        f"{m} {r.path}"
        for r in app.routes if isinstance(r, APIRoute)
        for m in r.methods if m in ("POST", "PUT", "PATCH", "DELETE")
    }


def test_route_moi_phai_khai_nhat_ky():
    thieu = sorted(_route_ghi() - CO_GHI - set(BO_QUA))
    assert not thieu, (
        "Route ghi dữ liệu chưa khai ở tests/route_nhat_ky.py. Ghi một dòng nhật ký rồi thêm vào CO_GHI, "
        "hoặc thêm vào BO_QUA kèm lý do:\n" + "\n".join(thieu)
    )


def test_danh_sach_khong_giu_route_da_go():
    du = sorted((CO_GHI | set(BO_QUA)) - _route_ghi())
    assert not du, "Route không còn trong app, gỡ khỏi tests/route_nhat_ky.py:\n" + "\n".join(du)


def test_bo_qua_co_ly_do_va_khong_trung():
    assert all(ly_do.strip() for ly_do in BO_QUA.values())
    assert not (CO_GHI & set(BO_QUA))
