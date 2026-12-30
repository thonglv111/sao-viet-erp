"""Bảng Công việc › Duyệt: ba chế độ, chia trang và sắp ở máy chủ, không ai thấy của ai."""
from test_hop_thu import _gui, _luong, w  # noqa: F401
from test_may import LOAI


def _bang(w, h, **tham_so) -> dict:
    r = w.c.get("/api/hop-thu/duyet", headers=h, params=tham_so)
    assert r.status_code == 200, r.text
    return r.json()


def test_ba_che_do_chia_trang_sap_va_tim(w):
    _luong(w, w.a)
    for i in (1, 2, 3):
        _gui(w, i)

    trang = _bang(w, w.h_a, size=2, sort="number", dir="asc")
    assert [d["number"] for d in trang["items"]] == ["CT1", "CT2"]
    assert (trang["total"], trang["page"], trang["counts"]["waiting"]) == (3, 1, 3)
    assert [d["number"] for d in _bang(w, w.h_a, size=2, page=2, sort="number", dir="asc")["items"]] == ["CT3"]
    assert [d["number"] for d in _bang(w, w.h_a, q="ct2")["items"]] == ["CT2"]
    assert _bang(w, w.h_a, loai="khong_co")["total"] == 0
    assert _bang(w, w.h_a, loai=LOAI)["total"] == 3

    dau = _bang(w, w.h_a, sort="number", dir="asc")["items"][0]
    w.c.post(f"/api/duyet/tasks/{dau['taskId']}/approve", headers=w.h_a, json={})
    [xong] = _bang(w, w.h_a, view="handled")["items"]
    assert (xong["number"], xong["status"]) == ("CT1", "approved")
    assert _bang(w, w.h_a, view="handled", status="rejected")["total"] == 0

    gui = _bang(w, w.h_lap, view="sent")
    assert (gui["total"], gui["counts"]["sent"]) == (3, 2)
    assert _bang(w, w.h_lap, view="sent", status="approved")["total"] == 1


def test_khong_ai_thay_cua_ai(w):
    _luong(w, w.a)
    _gui(w, 1)
    for che_do in ("waiting", "sent", "handled"):
        assert _bang(w, w.h_b, view=che_do)["total"] == 0
    [luot] = _bang(w, w.h_lap, view="sent")["items"]
    duong = f"/api/hop-thu/duyet/luot/{luot['runId']}"
    assert w.c.get(duong, headers=w.h_lap).json()["number"] == "CT1"
    assert w.c.get(duong, headers=w.h_b).status_code == 404
