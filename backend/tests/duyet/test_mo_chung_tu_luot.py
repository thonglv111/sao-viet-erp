"""Ngăn một lượt chạy trả đích mở chứng từ theo đúng luật của Hộp thư: mở được thì có, không thì không."""
from types import SimpleNamespace

from app.models.role import SCOPE_ALL
from tests.thong_bao_helpers import dang_nhap, tao_nguoi

from test_api import _goi, _gui, _luu, _so_do, w  # noqa: F401  (w là fixture)


def test_dich_mo_chung_tu_chi_tra_cho_nguoi_mo_duoc(w):  # noqa: F811
    w.loai.tom_tat = lambda db, obj, user: {"open": {"nav": "bao-gia", "params": {"openQuoteId": obj.id}}}
    tao_nguoi("api_coman", {"quy_trinh_duyet": dict(can_read=True, scope=SCOPE_ALL),
                            "bao_gia": dict(can_read=True, scope=SCOPE_ALL)})
    _luu(w, _so_do(w.a))
    _gui(w, 1)
    [r] = _goi(w, "GET", "/runs?view=waiting", w.h_qt)["items"]
    co = _goi(w, "GET", f"/runs/{r['id']}", dang_nhap(w.c, "api_coman"))
    assert co["open"] == {"nav": "bao-gia", "params": {"openQuoteId": 1}}
    assert _goi(w, "GET", f"/runs/{r['id']}", w.h_qt)["open"] is None


def test_chung_tu_khong_co_man_thi_khong_co_dich(w):  # noqa: F811
    _luu(w, _so_do(w.a))
    _gui(w, 1)
    [r] = _goi(w, "GET", "/runs?view=waiting", w.h_qt)["items"]
    assert _goi(w, "GET", f"/runs/{r['id']}", w.h_qt)["open"] is None
