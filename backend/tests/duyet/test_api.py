"""API `/api/duyet`: hình dạng trả về, quyền, việc của người khác, tiền bị giấu."""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, event, select

from app.db import SessionLocal, engine
from app.models.audit import AuditLog
from app.models.duyet import DuyetLuong, DuyetLuongBan, DuyetLuot, DuyetViec
from app.models.role import SCOPE_ALL
from app.models.user import User
from app.services.duyet import dang_ky, luot_chay, may
from app.services.duyet.chung import GIO_VN
from app.services.duyet.dang_ky import CotDong, TruongDuyet
from tests.thong_bao_helpers import dang_nhap, phong_id, tao_nguoi

from test_may import LOAI, LoaiThu

PHONG = "Phòng duyệt API"


class LoaiApi(LoaiThu):
    truong = (
        TruongDuyet("tong", "Tổng tiền", "decimal", tien=True),
        TruongDuyet("phong", "Phòng", "string", ref="unit"),
        TruongDuyet("phu_trach", "Người phụ trách", "string", ref="user"),
        TruongDuyet("khach", "Khách hàng", "string", danh_muc=lambda db, tim, ids: [
            (i, t) for i, t in ((1, "Công ty An"), (2, "Công ty Bình"))
            if (str(i) in ids if ids else tim.lower() in t.lower())]),
    )
    an: set = frozenset()

    def truong_an(self, db, user):
        return set(self.an)

    cam: set = frozenset()
    hang: dict = {}
    cot_dong = (CotDong("ten", "Tên hàng", "string"), CotDong("so_luong", "Số lượng", "decimal"),
                CotDong("don_gia", "Đơn giá", "decimal", tien=True))

    def doc(self, db, o):
        bg = super().doc(db, o)
        bg.gia_tri["khach"] = getattr(o, "khach", None)
        return bg

    def dong(self, db, obj):
        return self.hang.get(obj.id, [])

    def lap_duoc(self, db, user):
        return user.name != "api_la"


    def xem_duoc(self, db, user, obj):
        return user.name not in ("api_la", "api_xem") and obj.id not in self.cam

    def mau_thu(self, db, limit):
        return [{"id": "1", "number": "CT1", "createdAt": None, "createdByName": "A", "values": {"tong": 10, "phong": None}}]

    def trang_thai(self):
        return {"states": [{"key": "cho", "label": "Chờ duyệt", "tone": "warning"}], "moves": []}


@pytest.fixture
def w(client):
    loai = dang_ky.dang_ky(LoaiApi())
    x = SimpleNamespace(loai=loai, c=client)
    cau_hinh = {"quy_trinh_duyet": dict(can_read=True, can_update=True, scope=SCOPE_ALL)}
    for ten, quyen in [("qt", cau_hinh), ("xem", {"quy_trinh_duyet": dict(can_read=True, scope=SCOPE_ALL)}),
                       ("lap", {}), ("a", {}), ("b", {}), ("la", {})]:
        setattr(x, ten, tao_nguoi(f"api_{ten}", quyen, phong=PHONG))
        setattr(x, f"h_{ten}", dang_nhap(client, f"api_{ten}"))
    x.phong = phong_id(PHONG)
    yield x
    dang_ky.bo_dang_ky(LOAI)


def _so_do(*nguoi_, **kw):
    nodes = [{"id": "start", "kind": "start", "next": "s0"}]
    for i, u in enumerate(nguoi_):
        nodes.append({"id": f"s{i}", "kind": "step", "title": f"Bước {i + 1}",
                      "next": f"s{i + 1}" if i + 1 < len(nguoi_) else "end",
                      "who": [{"kind": "user", "userIds": [str(u)]}], **kw})
    return {"schema": 2, "nodes": [*nodes, {"id": "end", "kind": "end"}]}


def _goi(w, method, path, h, ma=200, **kw):
    r = w.c.request(method, f"/api/duyet{path}", headers=h, **kw)
    assert r.status_code == ma, f"{method} {path}: {r.status_code} {r.text}"
    return r.json() if r.content else None


def _luu(w, so_do, version=0, **kw):
    return _goi(w, "PUT", f"/types/{LOAI}/flow", w.h_qt, json={"definition": so_do, "expectedVersion": version, **kw})


def _gui(w, id_=1, tong=10):
    w.loai.them(id_, lap=w.lap, tong=tong, phong=w.phong)
    db = SessionLocal()
    try:
        may.gui_duyet(db, LOAI, id_, actor=db.get(User, w.lap))
        db.commit()
    finally:
        db.close()


def _viec(w, h) -> str:
    return _goi(w, "GET", "/tasks?view=pending", h)["items"][0]["taskId"]


# --- Cấu hình ----------------------------------------------------------------------------------------------

def test_quyen_cau_hinh(w):
    for path in ["/types", "/runs", "/runs/counts", "/unitOptions", f"/suggestions?type={LOAI}",
                 f"/types/{LOAI}/flow", f"/types/{LOAI}/fields"]:
        _goi(w, "GET", path, w.h_la, 403)
        _goi(w, "GET", path, w.h_xem)
    _goi(w, "PUT", f"/types/{LOAI}/flow", w.h_xem, 403, json={"expectedVersion": 0})
    for method, path in [("GET", "/admin/delegations"), ("GET", "/admin/lockedApprovers"),
                         ("GET", f"/admin/replaceApprover/preview?fromUserId={w.a}")]:
        _goi(w, method, path, w.h_xem, 403)


def test_mot_lan_luu_mot_moc_gio(w):
    """Vừa ra bản mới vừa tắt Cần duyệt trong một lần lưu: hai dòng cùng giờ, bản mới đứng trên."""
    _luu(w, _so_do(w.a))
    _luu(w, _so_do(w.a, w.b), 1, active=False)
    hai = _goi(w, "GET", f"/types/{LOAI}/log?limit=30", w.h_qt)["data"][:2]
    assert [d["kind"] for d in hai] == ["flowVersion", "flowActive"] and hai[0]["at"] == hai[1]["at"]


def test_luu_luong_phien_ban_va_nhat_ky(w):
    dong = next(d for d in _goi(w, "GET", "/types", w.h_qt) if d["type"] == LOAI)
    assert (dong["title"], dong["flow"]) == ("Chứng từ thử", None)
    trong = _goi(w, "GET", f"/types/{LOAI}/flow", w.h_qt)
    assert (trong["flowId"], trong["version"], trong["active"]) == (None, 0, False)
    assert [n["kind"] for n in trong["graph"]["nodes"]] == ["start", "end"]

    assert _luu(w, _so_do(w.a))["version"] == 1
    loi = _goi(w, "PUT", f"/types/{LOAI}/flow", w.h_qt, 409, json={"definition": _so_do(w.b), "expectedVersion": 0})
    assert loi["detail"]["code"] == "FLOW_CONFLICT"
    hong = _so_do(w.a)
    hong["nodes"][1]["who"] = []
    loi = _goi(w, "PUT", f"/types/{LOAI}/flow", w.h_qt, 400, json={"definition": hong, "expectedVersion": 1})
    assert loi["detail"]["code"] == "FLOW_INVALID" and loi["detail"]["issues"]
    _goi(w, "PUT", f"/types/{LOAI}/flow", w.h_qt, json={"active": False, "expectedVersion": 1})
    luong = _goi(w, "GET", f"/types/{LOAI}/flow", w.h_qt)
    assert (luong["version"], luong["active"], luong["refs"]["users"]) == (1, False, {str(w.a): "api_a"})
    assert luong["issues"] == [] and luong["flowId"]
    assert _luu(w, _so_do(w.a, w.b), 1, active=True)["version"] == 2

    dong = next(d for d in _goi(w, "GET", "/types", w.h_qt) if d["type"] == LOAI)["flow"]
    assert (dong["active"], dong["version"], dong["steps"]) == (True, 2, 2)
    tom = dong["summary"]
    assert (tom["kind"], [b["title"] for b in tom["chain"]], tom["branches"]) == ("chain", ["Bước 1", "Bước 2"], 0)
    assert set(tom["names"]["users"]) == {u for b in tom["chain"] for s in b["who"] for u in s["userIds"]}
    assert dong["issues"] == {"errors": 0, "warnings": 0} and dong["savedAt"]
    ds = _goi(w, "GET", f"/types/{LOAI}/flowVersions", w.h_qt)
    assert [(v["version"], v["steps"], v["savedByName"]) for v in ds] == [(2, 2, "api_qt"), (1, 1, "api_qt")]
    ban = _goi(w, "GET", f"/types/{LOAI}/flowVersions/1", w.h_qt)
    assert ban["usedTo"] == ds[0]["savedAt"] and len(ban["graph"]["nodes"]) == 3
    _goi(w, "GET", f"/types/{LOAI}/flowVersions/9", w.h_qt, 404)
    nk = _goi(w, "GET", f"/types/{LOAI}/log?limit=30", w.h_qt)
    assert [(d["kind"], d.get("version"), d.get("active")) for d in nk["data"]] == [
        ("flowVersion", 2, None), ("flowActive", None, True), ("flowActive", None, False), ("flowVersion", 1, None)]
    assert nk["data"][0]["current"] and nk["data"][-1]["first"] and nk["meta"]["nextCursor"] is None
    mot = _goi(w, "GET", f"/types/{LOAI}/log?limit=3", w.h_qt)
    hai = _goi(w, "GET", f"/types/{LOAI}/log?limit=3&cursor={mot['meta']['nextCursor']}", w.h_qt)
    assert [d["id"] for d in mot["data"] + hai["data"]] == [d["id"] for d in nk["data"]]

    def loc(q):
        return [d["id"] for d in _goi(w, "GET", f"/types/{LOAI}/log?{q}", w.h_qt)["data"]]

    tat_ca = [d["id"] for d in nk["data"]]
    ban, tat = [i for i in tat_ca if i[0] == "v"], [i for i in tat_ca if i[0] == "a"]
    assert loc("kinds=flow") == ban and loc("kinds=active") == tat and loc("kinds=flow,active") == tat_ca
    assert loc("kinds=parameters") == []
    assert loc(f"actorId={w.qt}") == tat_ca and loc(f"actorId={w.a}") == []
    nay = datetime.now(GIO_VN).date()
    assert loc(f"from={nay}&to={nay}") == tat_ca
    assert loc(f"from={nay + timedelta(days=1)}") == [] and loc(f"to={nay - timedelta(days=1)}") == []
    trang = _goi(w, "GET", f"/types/{LOAI}/log?kinds=flow&limit=1", w.h_qt)
    assert trang["data"][0]["changes"] is not None  # bản 2 vẫn so với bản 1 khi đã lọc
    sau = _goi(w, "GET", f"/types/{LOAI}/log?kinds=flow&limit=1&cursor={trang['meta']['nextCursor']}", w.h_qt)
    assert [d["id"] for d in sau["data"]] == ban[1:] and sau["meta"]["nextCursor"] is None
    _goi(w, "GET", f"/types/{LOAI}/log?kinds=sai", w.h_qt, 400)
    with SessionLocal() as db:
        assert {"duyet_luong_sua", "duyet_luong_bat"} <= set(db.scalars(select(AuditLog.action)))


def test_truong_danh_muc_vai_phong_nguoi(w):
    with SessionLocal() as db:  # chỉ loại thử có luồng, để gợi ý "chép từ loại khác" không lẫn vào
        db.execute(delete(DuyetLuongBan))
        db.execute(delete(DuyetLuong))
        db.commit()
    truong = {t["name"]: t for t in _goi(w, "GET", f"/types/{LOAI}/fields", w.h_qt)}
    assert truong["tong"] == {"name": "tong", "title": "Tổng tiền", "kind": "decimal", "money": True}
    assert truong["phong"] == {"name": "phong", "title": "Phòng", "kind": "string", "ref": "unit"}
    assert truong["khach"] == {"name": "khach", "title": "Khách hàng", "kind": "danh_muc", "ref": "danh_muc"}
    assert truong["nguoi_lap"] == {"name": "nguoi_lap", "title": "Người lập", "kind": "string", "ref": "user"}
    assert truong["phong_id"] == {"name": "phong_id", "title": "Phòng của đơn", "kind": "string", "ref": "unit"}
    assert _goi(w, "GET", f"/types/{LOAI}/options/khach?search=bình", w.h_qt) == [{"id": "2", "name": "Công ty Bình"}]
    assert _goi(w, "GET", f"/types/{LOAI}/options/khach?ids=1", w.h_qt) == [{"id": "1", "name": "Công ty An"}]
    _goi(w, "GET", f"/types/{LOAI}/options/tong", w.h_qt, 404)

    with SessionLocal() as db:
        vai_a = str(db.get(User, w.a).role_id)
    vai = _goi(w, "GET", f"/types/{LOAI}/roleHolders", w.h_qt)
    assert vai[vai_a] == {"name": "Vai api_a", "unit": PHONG, "total": 1, "emptyUnits": [],
                          "people": [{"id": str(w.a), "name": "api_a"}]}
    assert _goi(w, "GET", "/userOptions?search=api_b", w.h_la) == [{"id": str(w.b), "name": "api_b", "unit": PHONG}]
    phong = next(p for p in _goi(w, "GET", "/unitOptions", w.h_xem) if p["name"] == PHONG)
    assert phong == {"id": str(w.phong), "name": PHONG, "depth": 0, "headName": None}
    assert _goi(w, "GET", f"/types/{LOAI}/states", w.h_qt)["states"][0]["key"] == "cho"
    assert [s["id"] for s in _goi(w, "GET", f"/suggestions?type={LOAI}", w.h_qt)] == ["one", "two", "ranges"]
    w.loai.them(1, lap=w.lap)
    mau = _goi(w, "GET", f"/types/{LOAI}/sampleDocuments?limit=5", w.h_qt)
    assert mau[0]["values"] == {"tong": 10, "phong": None}
    w.loai.an = {"tong"}
    assert _goi(w, "GET", f"/types/{LOAI}/sampleDocuments", w.h_qt)[0]["values"] == {"phong": None}
    _goi(w, "GET", "/types/khong_co/flow", w.h_qt, 404)


def test_thu_voi_mot_phieu(w):
    kq = _goi(w, "POST", f"/types/{LOAI}/resolve", w.h_qt,
              json={"definition": _so_do(w.a, w.b, returnTo="previous"), "values": {"tong": 5}, "rejectAt": "s1"})
    assert kq["submitter"] == {"id": str(w.qt), "name": "api_qt"} and kq["refused"] is None
    assert [(s["node"], s["status"], [m["id"] for m in s["members"]]) for s in kq["steps"]] == [
        ("s0", "waiting", [str(w.a)]), ("s1", "waiting", [str(w.b)])]
    assert kq["rejected"] == {"target": "s0", "resubmit": "restart", "reset": ["s0", "s1"]}


# --- Việc, lượt chạy ---------------------------------------------------------------------------------------

def test_hop_thu_mo_viec_va_duyet(w):
    _luu(w, _so_do(w.a, w.b))
    _gui(w, 1, tong=500)
    assert _goi(w, "GET", "/tasks/count", w.h_a) == {"pending": 1, "overdue": 0}
    [v] = _goi(w, "GET", "/tasks?view=pending", w.h_a)["items"]
    assert (v["type"], v["typeTitle"], v["recordId"], v["number"], v["round"]) == (LOAI, "Chứng từ thử", "1", "CT1", 1)
    assert v["amount"] == 500 and v["submitter"] == {"id": str(w.lap), "name": "api_lap"}
    assert v["level"] == {"index": 0, "title": "Bước 1", "returnTo": "submitter"}
    assert [b["status"] for b in v["steps"]] == ["done", "current", "later"]
    assert _goi(w, "GET", "/tasks?view=pending&q=ct1", w.h_a)["items"]
    assert not _goi(w, "GET", "/tasks?view=pending&q=zzz", w.h_a)["items"]

    ct = _goi(w, "GET", f"/tasks/{v['taskId']}", w.h_a)
    assert ct["actions"]["approve"] and ct["summary"]["number"] == "CT1" and ct["inputs"] == []
    _goi(w, "GET", f"/tasks/{v['taskId']}", w.h_la, 404)
    _goi(w, "POST", f"/tasks/{v['taskId']}/approve", w.h_la, 404, json={})
    loi = _goi(w, "POST", f"/tasks/{v['taskId']}/reject", w.h_a, 400, json={})
    assert loi["detail"]["code"] == "REASON_REQUIRED"
    assert _goi(w, "POST", f"/tasks/{v['taskId']}/approve", w.h_a, json={"comment": "ok"}) == {"status": "running"}
    assert _goi(w, "GET", "/tasks?view=handled", w.h_a)["items"][0]["status"] == "approved"
    gui_ = _goi(w, "GET", "/tasks?view=submitted", w.h_lap)["items"][0]
    assert gui_["status"] == "running" and gui_["active"] == [{"index": 1, "title": "Bước 2"}]
    assert gui_["amount"] == 500
    w.loai.an = {"tong"}
    assert _goi(w, "GET", "/tasks?view=submitted", w.h_lap)["items"][0]["amount"] is None


@pytest.mark.parametrize("hanh_dong, than", [
    ("consult", {"userIds": ["B"]}), ("addAfter", {"userIds": ["B"]}), ("addWith", {"userIds": ["B"]}),
    ("transfer", {"userIds": ["B"], "reason": "bận"})])
def test_them_nguoi_va_chuyen(w, hanh_dong, than):
    _luu(w, _so_do(w.a, allowAdd=True, allowTransfer=True))
    _gui(w)
    than = {**than, "userIds": [str(w.b)]}
    _goi(w, "POST", f"/tasks/{_viec(w, w.h_a)}/{hanh_dong}", w.h_a, json=than)
    if hanh_dong == "consult":
        _goi(w, "POST", f"/tasks/{_viec(w, w.h_b)}/answer", w.h_b, json={"agree": True})
        assert _viec(w, w.h_a)


def test_duyet_nhieu_bao_tung_cai(w):
    _luu(w, _so_do(w.a))
    _gui(w, 1)
    _gui(w, 2)
    ids = [v["taskId"] for v in _goi(w, "GET", "/tasks?view=pending", w.h_a)["items"]]
    kq = _goi(w, "POST", "/tasks/bulk", w.h_a, json={"taskIds": [*ids, "999999"], "decision": "approve"})
    assert sorted(kq["done"]) == sorted(ids) and [f["taskId"] for f in kq["failed"]] == ["999999"]


def test_so_cau_sql_hop_thu_khong_tang_theo_so_dong(w):
    _luu(w, _so_do(w.a))

    def dem() -> int:
        n = [0]

        def _ghi(*_a):
            n[0] += 1

        event.listen(engine, "before_cursor_execute", _ghi)
        try:
            _goi(w, "GET", "/tasks?view=pending&limit=50", w.h_a)
        finally:
            event.remove(engine, "before_cursor_execute", _ghi)
        return n[0]

    _gui(w, 1)
    it = dem()
    for i in range(2, 9):
        _gui(w, i)
    assert dem() == it


def test_trang_cuoi_va_con_tro(w):
    _luu(w, _so_do(w.a))
    for i in (1, 2, 3):
        _gui(w, i)
    mot = _goi(w, "GET", "/tasks?view=pending&limit=2", w.h_a)
    hai = _goi(w, "GET", f"/tasks?view=pending&limit=2&cursor={mot['nextCursor']}", w.h_a)
    assert [v["number"] for v in mot["items"] + hai["items"]] == ["CT3", "CT2", "CT1"]
    assert hai["nextCursor"] is None


def test_tien_trinh_va_rut_lai(w):
    _luu(w, _so_do(w.a, w.b))
    _gui(w)
    [vong] = _goi(w, "GET", f"/documents/{LOAI}/1/progress", w.h_lap)
    assert (vong["round"], vong["status"], vong["flowVersion"], vong["currentLevel"]) == (1, "running", 1, 0)
    buoc = vong["levels"][0]
    assert buoc["groups"][0]["members"] == [{"id": str(w.a), "name": "api_a"}]
    assert buoc["tasks"][0]["status"] == "pending" and buoc["node"] == "s0"
    _goi(w, "GET", f"/documents/{LOAI}/1/progress", w.h_la, 404)
    tom = _goi(w, "GET", f"/documents/{LOAI}/1/summary", w.h_a)
    assert tom == {"hasRuns": True, "taskId": _viec(w, w.h_a), "canWithdraw": False}
    assert _goi(w, "GET", f"/documents/{LOAI}/1/summary", w.h_lap)["canWithdraw"]
    _goi(w, "POST", f"/documents/{LOAI}/1/withdraw", w.h_la, 404)
    _goi(w, "POST", f"/documents/{LOAI}/1/withdraw", w.h_lap)
    assert _goi(w, "GET", "/tasks/count", w.h_a)["pending"] == 0


def test_luot_chay(w):
    _luu(w, _so_do(w.a))
    _gui(w, 1, tong=700)
    with SessionLocal() as db:
        db.get(User, w.a).is_active = False
        db.commit()
    [r] = _goi(w, "GET", "/runs?view=stuck", w.h_qt)["items"]
    assert r["stuck"]["code"] == "locked" and r["number"] == "CT1" and r["typeTitle"] == "Chứng từ thử"
    assert r["active"][0]["people"] == [{"id": str(w.a), "name": "api_a", "delegatedFrom": None}]
    assert r["active"][0]["members"] == ["api_a"]
    assert _goi(w, "GET", "/runs?view=waiting&q=ct1", w.h_qt)["items"]
    assert not _goi(w, "GET", "/runs?view=done", w.h_qt)["items"]
    dem = _goi(w, "GET", "/runs/counts", w.h_qt)
    assert (dem["waiting"], dem["stuck"]) == (1, 1)
    ct = _goi(w, "GET", f"/runs/{r['id']}", w.h_qt)
    assert ct["amount"] == {"field": "tong", "title": "Tổng tiền", "value": 700}
    assert ct["levels"][0]["people"][0]["id"] == str(w.a) and ct["flow"]["version"] == 1 and ct["graph"]
    w.loai.an = {"tong"}
    ct = _goi(w, "GET", f"/runs/{r['id']}", w.h_qt)
    assert ct["amount"] is None and "tong" not in ct["route"]["values"]
    assert _goi(w, "GET", "/admin/lockedApprovers", w.h_qt) == [{"userId": str(w.a), "name": "api_a"}]


def test_so_dem_luot_chay_khop_bang_cua_tung_nguoi(w, monkeypatch):
    """Số Đang chờ, số Kẹt và dòng gợi ý chỉ tính lượt người đó xem được, cùng luật với bảng."""
    _luu(w, _so_do(w.a))
    for i in (1, 2, 3, 4, 5):
        _gui(w, i)
    with SessionLocal() as db:
        viec = {v.ban_ghi_id: v for v in db.scalars(select(DuyetViec))}
        viec[2].nguoi_id = viec[3].nguoi_id = w.xem  # người này chỉ xem được CT2, CT3 (đang giữ việc)
        viec[4].nguoi_id = w.b
        viec[2].han_luc = viec[2].qua_han_xu_ly_luc = datetime.now(timezone.utc) - timedelta(days=1)
        db.get(User, w.a).is_active = False  # CT1, CT5 kẹt vì người duyệt bị khóa
        db.commit()
    for h, cho, ket in ((w.h_qt, 5, 3), (w.h_xem, 2, 1)):
        dem = _goi(w, "GET", "/runs/counts", h)
        assert (dem["waiting"], dem["stuck"]) == (cho, ket)
        assert (len(_so(w, "/runs?view=waiting", h)), len(_so(w, "/runs?view=stuck", h))) == (cho, ket)
        assert dem["waitingCapped"] is False and dem["stuckCapped"] is False
    assert _goi(w, "GET", "/runs/counts", w.h_qt)["hint"]["count"] == 2
    assert _goi(w, "GET", "/runs/counts", w.h_xem)["hint"] is None
    monkeypatch.setattr(luot_chay, "_QUET_KET", 3)  # chạm trần quét: số chỉ là "ít nhất"
    dem = _goi(w, "GET", "/runs/counts", w.h_qt)
    assert (dem["waiting"], dem["waitingCapped"], dem["stuckCapped"]) == (3, True, True)


def test_uy_quyen(w):
    _luu(w, _so_do(w.a))
    _gui(w)
    nay = datetime.now(timezone.utc)
    than = {"fromUserId": str(w.b), "toUserId": str(w.b), "startsAt": nay.isoformat(),
            "endsAt": (nay + timedelta(days=2)).isoformat(), "types": None, "moveExisting": True}
    # Tự ủy quyền: người gửi luôn là mình, dù thân gọi ghi tên người khác.
    _goi(w, "POST", "/delegations", w.h_a, json=than)
    [d] = _goi(w, "GET", "/delegations", w.h_a)
    assert (d["fromName"], d["toName"], d["state"]) == ("api_a", "api_b", "active")
    assert _viec(w, w.h_b)  # việc đang chờ đã sang người nhận
    loi = _goi(w, "POST", "/delegations", w.h_a, 400, json=than)
    assert loi["detail"]["code"] == "DELEGATION_OVERLAP"
    _goi(w, "POST", f"/delegations/{d['id']}/cancel", w.h_la, 404)
    _goi(w, "POST", f"/delegations/{d['id']}/cancel", w.h_a)
    assert _goi(w, "GET", "/admin/delegations", w.h_qt) == []
    assert _goi(w, "GET", "/admin/delegations?all=true", w.h_qt)[0]["state"] == "cancelled"
    _goi(w, "POST", "/admin/delegations", w.h_qt, json={**than, "fromUserId": str(w.la), "moveExisting": False})


def test_thay_nguoi_duyet(w):
    _luu(w, _so_do(w.a))
    _gui(w)
    xem = _goi(w, "GET", f"/admin/replaceApprover/preview?fromUserId={w.a}", w.h_qt)
    assert xem == {"steps": [{"type": LOAI, "node": "s0", "title": "Bước 1"}], "tasks": 1, "taskTypes": [LOAI], "peers": []}
    kq = _goi(w, "POST", "/admin/replaceApprover", w.h_qt,
              json={"fromUserId": str(w.a), "toUserId": str(w.b), "moveOpen": True})
    assert kq == {"flows": 1, "steps": 1, "moved": 1, "kept": 0}
    assert _viec(w, w.h_b)
    assert _goi(w, "GET", f"/types/{LOAI}/flow", w.h_qt)["version"] == 2


# --- Bảy chỗ bổ sung -----------------------------------------------------------------------------------

def _so(w, path, h=None) -> list[str]:
    return [r["number"] for r in _goi(w, "GET", path, h or w.h_qt)["items"]]


def test_loc_luot_chay_theo_ngay_gui_gio_viet_nam(w):
    _luu(w, _so_do(w.a))
    _gui(w, 1)
    _gui(w, 2)
    with SessionLocal() as db:
        x = {l.so: l for l in db.scalars(select(DuyetLuot))}
        x["CT1"].gui_luc = datetime(2026, 3, 9, 16, 59, tzinfo=timezone.utc)  # 23:59 ngày 9/3 giờ Việt Nam
        x["CT2"].gui_luc = datetime(2026, 3, 9, 17, 0, tzinfo=timezone.utc)   # 00:00 ngày 10/3
        db.commit()
    assert _so(w, "/runs?view=all&from=2026-03-10") == ["CT2"]
    assert _so(w, "/runs?view=all&to=2026-03-09") == ["CT1"]
    assert _so(w, "/runs?view=waiting&from=2026-03-09&to=2026-03-10") == ["CT2", "CT1"]


def test_tim_khong_dau_va_ky_tu_dai_dien(w):
    hung = tao_nguoi("Trần Văn Hưng", {}, phong=PHONG)
    assert [u["id"] for u in _goi(w, "GET", "/userOptions?search=hung", w.h_la)] == [str(hung)]
    assert _goi(w, "GET", "/userOptions?search=%25", w.h_la) == []
    assert _goi(w, "GET", "/userOptions?search=api_%25", w.h_la) == []
    _luu(w, _so_do(w.a))
    _gui(w, 1)
    with SessionLocal() as db:
        db.get(User, w.lap).name = "Lê Thị Hường"
        db.commit()
    assert _so(w, "/runs?view=all&q=huong") == ["CT1"]
    assert _so(w, "/runs?view=all&q=%25") == []
    assert _goi(w, "GET", "/tasks?view=pending&q=thi huong", w.h_a)["items"]


def test_nhat_ky_ke_thay_doi_cua_tung_ban(w):
    _luu(w, _so_do(w.a))
    _luu(w, _so_do(w.a, w.b), 1)
    them4 = _so_do(w.a, w.b, w.a, w.b, w.a)
    _luu(w, them4, 2)
    dong = _goi(w, "GET", f"/types/{LOAI}/log?limit=2", w.h_qt)["data"]
    assert (len(dong[0]["changes"]), dong[0]["more"]) == (3, 0)
    assert [(c["op"], c["what"], c["node"]) for c in dong[1]["changes"]] == [("add", "step", "s1")]
    nk = _goi(w, "GET", f"/types/{LOAI}/log", w.h_qt)["data"]
    assert "changes" not in nk[-1]
    _luu(w, _so_do(w.a), 3)
    dau = _goi(w, "GET", f"/types/{LOAI}/log?limit=1", w.h_qt)["data"][0]
    assert (len(dau["changes"]), dau["more"]) == (3, 1)


def test_chi_thay_luot_cua_chung_tu_minh_xem_duoc(w):
    _luu(w, _so_do(w.a))
    for i in (1, 2, 3, 4, 5):
        _gui(w, i)
    w.loai.cam = {2, 4}
    mot = _goi(w, "GET", "/runs?view=all&limit=2", w.h_qt)
    hai = _goi(w, "GET", f"/runs?view=all&limit=2&cursor={mot['nextCursor']}", w.h_qt)
    assert [r["number"] for r in mot["items"] + hai["items"]] == ["CT5", "CT3", "CT1"]
    assert len(mot["items"]) == 2 and hai["nextCursor"] is None
    assert _so(w, "/runs?view=all", w.h_xem) == []
    ids = {r["number"]: r["id"] for r in mot["items"]}
    _goi(w, "GET", f"/runs/{ids['CT5']}", w.h_qt)
    _goi(w, "GET", f"/runs/{ids['CT5']}", w.h_xem, 404)
    assert [m["id"] for m in _goi(w, "GET", f"/types/{LOAI}/sampleDocuments", w.h_qt)] == ["1"]
    assert _goi(w, "GET", f"/types/{LOAI}/sampleDocuments", w.h_xem) == []
    loi = _goi(w, "POST", f"/types/{LOAI}/resolve", w.h_qt, 404, json={"documentId": "2"})
    assert loi["detail"]["code"] == "DOCUMENT_NOT_FOUND"
    _goi(w, "POST", f"/types/{LOAI}/resolve", w.h_xem, 404, json={"documentId": "1"})
    assert _goi(w, "GET", "/runs/counts", w.h_xem)["waiting"] == 0  # số đếm chỉ tính lượt xem được, như bảng
    # Người đang giữ việc của lượt thì xem được, dù vốn không xem được chứng từ.
    w.loai.cam = {1, 2, 3, 4, 5}
    with SessionLocal() as db:
        v = db.scalars(select(DuyetViec).where(DuyetViec.ban_ghi_id == 3)).one()
        v.nguoi_id = w.xem
        db.commit()
    assert _so(w, "/runs?view=all", w.h_xem) == ["CT3"]


def test_ket_vi_khong_con_o_phong_nao_va_nguoi_goi_y_khi_thay(w):
    _luu(w, _so_do(w.a, decide="all"))
    _gui(w, 1)
    with SessionLocal() as db:
        db.get(User, w.a).department_id = None
        db.commit()
    [r] = _goi(w, "GET", "/runs?view=stuck", w.h_qt)["items"]
    assert r["stuck"]["code"] == "noUnit"
    _luu(w, _so_do(w.b), 1)
    _gui(w, 2)
    _gui(w, 3)
    xem = _goi(w, "GET", f"/admin/replaceApprover/preview?fromUserId={w.a}", w.h_qt)
    assert xem["peers"] == [{"id": str(w.b), "name": "api_b"}]


def test_goi_y_luot_ket_noi_ro_buoc(w):
    _luu(w, _so_do(w.a))
    _gui(w, 1)
    _gui(w, 2)
    with SessionLocal() as db:
        db.get(User, w.a).department_id = None
        db.commit()
    goi_y = _goi(w, "GET", "/runs/counts", w.h_qt)["hint"]
    assert (goi_y["type"], goi_y["code"], goi_y["node"], goi_y["count"], goi_y["of"]) == (LOAI, "noUnit", "s0", 2, 2)


def test_doc_dong_bat_buoc_loai_tu_viet():
    with pytest.raises(NotImplementedError):
        dang_ky.LoaiDuyet().doc_dong(None, 1)


def test_thay_nguoi_bi_chan_thi_neu_ten_loai_co_luong_loi(w):
    class LoaiHai(LoaiApi):
        khoa, ten = "thu_hai", "Phiếu thứ hai"

    dang_ky.dang_ky(LoaiHai())
    try:
        _luu(w, _so_do(w.a))
        _goi(w, "PUT", "/types/thu_hai/flow", w.h_qt, json={"definition": _so_do(w.a, w.b), "expectedVersion": 0})
        with SessionLocal() as db:
            ban = db.scalars(select(DuyetLuongBan).order_by(DuyetLuongBan.id.desc())).first()
            do_ = json.loads(json.dumps(ban.so_do))
            next(n for n in do_["nodes"] if n["id"] == "s1")["who"] = []
            ban.so_do = do_
            db.commit()
        loi = _goi(w, "POST", "/admin/replaceApprover", w.h_qt, 400,
                   json={"fromUserId": str(w.a), "toUserId": str(w.b)})
        assert loi["detail"]["code"] == "FLOW_INVALID" and "Phiếu thứ hai" in loi["detail"]["message"]
        assert _goi(w, "GET", f"/types/{LOAI}/flow", w.h_qt)["version"] == 1
    finally:
        dang_ky.bo_dang_ky("thu_hai")
