"""Người chỉ giữ việc duyệt (không ô quyền màn nào): đọc đúng chứng từ đó, không thấy tiền giá vốn, chỉ xem."""
from __future__ import annotations

import json

import pytest

from app.services.duyet import luong_ban_dau
from tests.duyet.test_bao_gia_don_mua import (  # noqa: F401 (fixture)
    _bg, _dat_luong, _dm, _don, _so_do, _tr, _viec, admin, sep)
from tests.test_purchases_api import _create_department_request, _request_payload
from tests.thong_bao_helpers import dang_nhap, tao_nguoi

#: Khóa JSON mang giá vốn hoặc lãi.
KHOA_VON = ("total_cost", "total_cost_snapshot", "margin_percent", "markup_pct", "lai_tren_von", "duoi_von")


def _lo(x, duong="") -> list[str]:
    """Đường tới mọi khóa giá vốn/lãi còn giá trị trong JSON."""
    if isinstance(x, dict):
        ra = [f"{duong}.{k}" for k in x if k in KHOA_VON and x[k] not in (None, 0, False)]
        return ra + [p for k, v in x.items() for p in _lo(v, f"{duong}.{k}")]
    if isinstance(x, list):
        return [p for i, v in enumerate(x) for p in _lo(v, f"{duong}[{i}]")]
    return []


def test_nguoi_giu_viec_doc_dung_bao_gia_khong_thay_von(client, admin, sep):
    uid, h = sep
    _dat_luong(client, admin, "bao_gia", _so_do(uid))
    q, khac = _bg(client, admin), _bg(client, admin)
    assert client.get(f"/api/quotations/{q['id']}", headers=h).status_code == 403
    assert _tr(client, admin, q, "pending_approval").status_code == 200
    viec = client.get("/api/duyet/tasks?view=pending", headers=h).json()["items"][0]["taskId"]
    goc = f"/api/duyet/documents/bao_gia/{q['id']}"
    for duong in (f"/api/quotations/{q['id']}", f"{goc}/road", f"{goc}/summary", f"/api/duyet/tasks/{viec}"):
        r = client.get(duong, headers=h)
        assert r.status_code == 200, (duong, r.text)
        assert _lo(r.json()) == [], duong
        assert "Lãi" not in json.dumps(r.json().get("facts", []), ensure_ascii=False)
    assert client.get("/api/quotations/enums", headers=h).status_code == 200
    # Người có quyền đọc báo giá in ấn vẫn thấy như cũ.
    assert client.get(f"/api/quotations/{q['id']}", headers=admin).json()["total_cost"] > 0
    # Chỉ đúng chứng từ đó, chỉ xem.
    assert client.get(f"/api/quotations/{khac['id']}", headers=h).status_code == 403
    assert client.get("/api/quotations", headers=h).status_code == 403
    assert client.put(f"/api/quotations/{q['id']}", headers=h, json={}).status_code == 403
    assert _tr(client, h, q, "draft").status_code == 403


def test_nguoi_giu_viec_doc_dung_don_mua_chi_xem(client, admin, sep):
    uid, h = sep
    _dat_luong(client, admin, "don_mua_hang", _so_do(uid))
    d, khac = _don(client, admin), _don(client, admin)
    assert _dm(client, admin, d, "submit").status_code == 200
    assert client.get(f"/api/purchase-requests/{d['id']}", headers=h).json()["code"] == d["code"]
    viec = client.get("/api/duyet/tasks?view=pending", headers=h).json()["items"][0]["taskId"]
    chi = json.dumps(client.get(f"/api/duyet/tasks/{viec}", headers=h).json())
    assert f'"openDonMuaId": {d["id"]}' in chi, chi
    assert client.get(f"/api/purchase-requests/{khac['id']}", headers=h).status_code == 403
    assert client.get("/api/purchase-requests", headers=h).status_code == 403
    assert _dm(client, h, d, "rut-ve-nhap").status_code == 403


def test_so_cho_toi_duyet_dem_theo_viec_dang_giu(client, admin):
    uid = tao_nguoi("duyet_it", {
        "bao_gia": {"can_read": True, "scope": "own", "can_approve_exception": False},
        "thu_mua": {"can_read": True, "scope": "own"}})
    h = dang_nhap(client, "duyet_it")

    def so():
        return (client.get("/api/quotations/pending-approval-count", headers=h).json()["count"],
                client.get("/api/purchase-requests/notify-summary", headers=h).json()["pmh_cho_toi_duyet"])

    _dat_luong(client, admin, "bao_gia", _so_do(uid))
    _dat_luong(client, admin, "don_mua_hang", _so_do(uid))
    q, d = _bg(client, admin), _don(client, admin)
    assert so() == (0, 0)
    _tr(client, admin, q, "pending_approval")
    _dm(client, admin, d, "submit")
    assert so() == (1, 1)
    # Người có ô duyệt nhưng không giữ việc nào thì không bị đếm.
    assert client.get("/api/quotations/pending-approval-count", headers=admin).json()["count"] == 0


def test_bao_gia_bi_tra_lai_ghi_toi_khi_trinh_lai(client, admin, sep):
    uid, h = sep
    _dat_luong(client, admin, "bao_gia", _so_do(uid, tra_ve="submitter"))
    q = _bg(client, admin)

    def bi_tra():
        chi_tiet = client.get(f"/api/quotations/{q['id']}", headers=admin).json()
        dong = next(x for x in client.get("/api/quotations", headers=admin).json()["items"] if x["id"] == q["id"])
        return chi_tiet["bi_tra_lai"], dong["bi_tra_lai"]

    assert bi_tra() == (False, False)
    _tr(client, admin, q, "pending_approval")
    r = client.post(f"/api/duyet/tasks/{_viec(client, h)}/reject", json={"reason": "giá cao"}, headers=h)
    assert r.status_code == 200, r.text
    assert bi_tra() == (True, True)
    _tr(client, admin, q, "pending_approval")
    assert bi_tra() == (False, False)
    # Người gửi tự rút về thì là nháp thường.
    r = client.post(f"/api/duyet/documents/bao_gia/{q['id']}/withdraw", headers=admin)
    assert r.status_code == 200, r.text
    assert bi_tra() == (False, False)


@pytest.mark.parametrize("tra_ve,tu_choi", [("end", True), ("submitter", False)])
def test_don_mua_va_bao_gia_ghi_dung_tu_choi_hay_tra_lai(client, admin, sep, tra_ve, tu_choi):
    uid, h = sep
    for loai in ("don_mua_hang", "bao_gia"):
        _dat_luong(client, admin, loai, _so_do(uid, tra_ve=tra_ve))
    d, q = _don(client, admin), _bg(client, admin)

    def quyet(gui):
        assert gui().status_code == 200
        r = client.post(f"/api/duyet/tasks/{_viec(client, h)}/reject", json={"reason": "giá cao"}, headers=h)
        assert r.status_code == 200, r.text

    def doc(goc, i):
        chi_tiet = client.get(f"{goc}/{i}", headers=admin).json()
        dong = next(x for x in client.get(goc, headers=admin).json()["items"] if x["id"] == i)
        return chi_tiet["status"], chi_tiet["bi_tu_choi"], dong["bi_tu_choi"]

    quyet(lambda: _dm(client, admin, d, "submit"))
    assert doc("/api/purchase-requests", d["id"]) == ("rejected", tu_choi, tu_choi)
    quyet(lambda: _tr(client, admin, q, "pending_approval"))
    assert doc("/api/quotations", q["id"]) == ("rejected" if tu_choi else "draft", tu_choi, tu_choi)


@pytest.mark.parametrize("tra_ve,tu_choi", [("end", True), ("submitter", False)])
def test_man_yeu_cau_mua_ghi_dung_tu_choi_cua_don(client, admin, sep, tra_ve, tu_choi):
    uid, h = sep
    _dat_luong(client, admin, "don_mua_hang", _so_do(uid, tra_ve=tra_ve))
    goc = "/api/department-purchase-requests"
    goc_yc = _create_department_request(client, admin)
    goi = _request_payload(_don(client, admin)["supplier_id"])
    goi["source_request_ids"] = [goc_yc["id"]]
    goi["lines"] = [{**goi["lines"][0], "department_request_line_id": goc_yc["lines"][0]["id"]}]
    r = client.post("/api/purchase-requests", json=goi, headers=admin)
    assert r.status_code == 201, r.text
    d = r.json()
    assert _dm(client, admin, d, "submit").status_code == 200
    r = client.post(f"/api/duyet/tasks/{_viec(client, h)}/reject", json={"reason": "giá cao"}, headers=h)
    assert r.status_code == 200, r.text
    ycmh = goc_yc["id"]
    chi_tiet = client.get(f"{goc}/{ycmh}", headers=admin).json()
    dong = next(x for x in client.get(goc, headers=admin).json()["items"] if x["id"] == ycmh)
    for ra in (chi_tiet, dong):
        assert [p["bi_tu_choi"] for p in ra["purchase_requests"]] == [tu_choi]
        assert {l["fulfilment"]["bi_tu_choi"] for l in ra["lines"] if l["fulfilment"]} == {tu_choi}
