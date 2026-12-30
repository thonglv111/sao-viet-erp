"""Một sự việc duyệt chỉ một tin: gửi và quyết từng loại chứng từ bằng API thật, rồi đọc chuông hai phía.

Đơn nhân sự vẫn ghi dòng kiểu cũ để bật chấm đỏ trên menu; chuông và Hộp thư không được hiện nó.
"""
from __future__ import annotations

from datetime import date

import pytest

from tests.duyet.luong_nhan_su import dung_luong_nhan_su
from app.models.role import SCOPE_ALL, SCOPE_OWN
from tests.duyet import test_bao_gia_don_mua as bg
from tests.thong_bao_helpers import admin, dang_nhap, tao_ho_so, tao_nguoi, tom_tat

THU_HAI = date(2027, 3, 1).isoformat()


@pytest.fixture
def luong_don_nhan_su() -> bool:
    return True


def _chuong(client, h) -> list[dict]:
    return client.get("/api/module-notifications/chuong", headers=h).json()["dong"]


def _hop(client, h) -> list[dict]:
    return client.get("/api/hop-thu", headers=h).json()["items"]


def _gui(client, h, duong: str, than: dict) -> int:
    r = client.post(duong, json=than, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


LOAI = {
    "nghi_phep": ("nghi_phep", "/api/leaves", "can_approve"),
    "tang_ca": ("tang_ca", "/api/overtime", "can_approve"),
    "di_muon": ("cham_cong", "/api/late-early", "can_approve_late_early"),
}


@pytest.mark.parametrize("khoa", list(LOAI))
def test_don_nhan_su_moi_ben_mot_tin(client, khoa):
    module, goc, quyen = LOAI[khoa]
    ha = admin(client)
    loai_nghi = client.post("/api/leaves/types", json={"name": "Việc riêng", "is_paid": False,
                                                      "annual_quota": 0}, headers=ha).json()["id"]
    nv = tao_nguoi("nv_xin", {module: dict(can_read=True, can_create=True, scope=SCOPE_OWN),
                             "tu_phuc_vu": dict(can_read=True, can_create=True, scope=SCOPE_OWN)})
    tao_ho_so(client, ha, ten="Người Xin", phong="Phòng thử chấm", user_id=nv)
    tao_nguoi("nguoi_duyet", {module: {"can_read": True, quyen: True, "scope": SCOPE_ALL}})
    dung_luong_nhan_su()
    hx, hd = dang_nhap(client, "nv_xin"), dang_nhap(client, "nguoi_duyet")

    if khoa == "nghi_phep":
        don = _gui(client, hx, goc, {"leave_type_id": loai_nghi, "start_date": THU_HAI, "end_date": THU_HAI})
    else:
        don = _gui(client, hx, f"{goc}/me", {"work_date": THU_HAI, "from_minute": 1080, "to_minute": 1110,
                                             "reason": "gấp"})

    assert len(_chuong(client, hd)) == 1, _chuong(client, hd)
    [viec] = _hop(client, hd)
    assert viec["kind"] == "task"
    assert tom_tat(client, hd)[module]["loai"].endswith("_moi")  # chấm đỏ menu vẫn bật

    assert client.post(f"{goc}/{don}/approve", json={}, headers=hd).status_code == 200
    [ket_qua] = _chuong(client, hx)
    assert ket_qua["dich"]["kenh"] == "duyet", ket_qua
    assert [d["channel"] for d in _hop(client, hx)] == ["duyet"]
    assert tom_tat(client, hx)[module]["loai"].endswith("_quyet_dinh")


@pytest.mark.parametrize("khoa", ["nghi_phep", "tang_ca"])
def test_xin_huy_moi_ben_mot_tin(client, khoa):
    module, goc, _quyen = LOAI[khoa]
    ha = admin(client)
    loai_nghi = client.post("/api/leaves/types", json={"name": "Việc riêng", "is_paid": False,
                                                      "annual_quota": 0}, headers=ha).json()["id"]
    nv = tao_nguoi("nv_xin", {module: dict(can_read=True, can_create=True, can_cancel=True, scope=SCOPE_OWN),
                             "tu_phuc_vu": dict(can_read=True, can_create=True, scope=SCOPE_OWN)})
    tao_ho_so(client, ha, ten="Người Xin", phong="Phòng thử chấm", user_id=nv)
    tao_nguoi("nguoi_duyet", {module: dict(can_read=True, can_approve=True, scope=SCOPE_ALL)})
    dung_luong_nhan_su()
    hx, hd = dang_nhap(client, "nv_xin"), dang_nhap(client, "nguoi_duyet")
    than = ({"leave_type_id": loai_nghi, "start_date": THU_HAI, "end_date": THU_HAI} if khoa == "nghi_phep"
            else {"work_date": THU_HAI, "from_minute": 1080, "to_minute": 1110, "reason": "gấp"})
    don = _gui(client, hx, goc if khoa == "nghi_phep" else f"{goc}/me", than)
    assert client.post(f"{goc}/{don}/approve", json={}, headers=hd).status_code == 200

    r = client.post(f"{goc}/{don}/xin-huy", json={"ly_do": "đổi lịch"}, headers=hx)
    assert r.status_code == 200, r.text
    [moi] = [d for d in _chuong(client, hd) if d["chua_xem"]]
    assert moi["dich"]["kenh"] == "duyet", moi

    truoc = len(_chuong(client, hx))
    yc = client.get(f"{goc}/me", headers=hx).json()["items"][0]["yeu_cau_huy"]["id"]
    r = client.post(f"{goc}/xin-huy/{yc}/quyet", json={"dong_y": True}, headers=hd)
    assert r.status_code == 200, r.text
    sau = _chuong(client, hx)
    assert len(sau) == truoc + 1 and all(d["dich"]["kenh"] == "duyet" for d in sau), sau


@pytest.mark.parametrize("khoa", ["bao_gia", "don_mua_hang"])
def test_chung_tu_moi_ben_mot_tin(client, khoa):
    """Báo giá, đơn mua: trình rồi duyệt, người duyệt một tin chờ, người lập một tin kết quả."""
    h_lap = bg._h(bg._token(client))
    bg._nguoi_duyet_token()
    uid = tao_nguoi("sep_mot_tin", {"bao_gia": dict(can_read=True, can_approve=True, scope=SCOPE_ALL),
                                    "thu_mua": dict(can_read=True, can_approve=True, scope=SCOPE_ALL)})
    hd = dang_nhap(client, "sep_mot_tin")
    bg._dat_luong(client, h_lap, khoa, bg._so_do(uid))
    x = bg._bg(client, h_lap) if khoa == "bao_gia" else bg._don(client, h_lap)
    co_san = {d["khoa"] for d in _chuong(client, hd)}  # đơn mua: tin yêu cầu của phòng ban, việc khác
    if khoa == "bao_gia":
        assert bg._tr(client, h_lap, x, "pending_approval").status_code == 200
    else:
        assert bg._dm(client, h_lap, x, "submit").status_code == 200
    moi = [d for d in _chuong(client, hd) if d["khoa"] not in co_san]
    assert [d["dich"]["kenh"] for d in moi] == ["duyet"], moi
    truoc = len(_chuong(client, h_lap))

    r = client.post(f"/api/duyet/tasks/{bg._viec(client, hd)}/approve", json={"note": "ok"}, headers=hd)
    assert r.status_code == 200, r.text
    sau = _chuong(client, h_lap)
    assert len(sau) == truoc + 1 and sau[0]["dich"]["kenh"] == "duyet", sau
