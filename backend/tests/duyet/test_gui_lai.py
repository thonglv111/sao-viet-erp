"""Gửi một lần duyệt hai lần, và duyệt nhiều mà một đơn đã có người quyết trước."""
from test_hop_thu import _gui, _luong, w  # noqa: F401
from test_may import LOAI


def _viec(w, h) -> list[dict]:
    r = w.c.get("/api/hop-thu/duyet", headers=h, params={"sort": "number", "dir": "asc"})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def _ket(w, h, ma) -> dict:
    r = w.c.get(f"/api/hop-thu/viec/{ma}/ket-qua", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_gui_hai_lan_chi_duyet_mot_lan(w):
    _luong(w, w.a, w.b)
    _gui(w, 1)
    [v] = _viec(w, w.h_a)
    duong = f"/api/duyet/tasks/{v['taskId']}/approve"
    assert w.c.post(duong, headers=w.h_a, json={}).status_code == 200
    lai = w.c.post(duong, headers=w.h_a, json={})
    assert lai.status_code == 409, lai.text
    ket = _ket(w, w.h_a, v["taskId"])
    assert (ket["status"], ket["byMe"], ket["action"]) == ("approved", True, "approved")
    assert ket["at"]
    # Bước sau vẫn chờ đúng một lần, không bị đẩy qua vì lần gửi lại.
    assert [d["number"] for d in _viec(w, w.h_b)] == ["CT1"]
    assert w.c.get(f"/api/hop-thu/viec/{v['taskId']}/ket-qua", headers=w.h_b).status_code == 404


def test_duyet_nhieu_hong_mot_don_van_qua(w):
    _luong(w, w.a)
    for i in (1, 2, 3):
        _gui(w, i)
    ds = _viec(w, w.h_a)
    ma = [d["taskId"] for d in ds]
    assert w.c.post(f"/api/duyet/tasks/{ma[1]}/approve", headers=w.h_a, json={}).status_code == 200

    r = w.c.post("/api/duyet/tasks/bulk", headers=w.h_a, json={"taskIds": ma, "decision": "approve"})
    assert r.status_code == 200, r.text
    ra = r.json()
    assert sorted(ra["done"]) == sorted([ma[0], ma[2]])
    assert [f["taskId"] for f in ra["failed"]] == [ma[1]]
    assert ra["failed"][0]["message"]
    assert _viec(w, w.h_a) == []
