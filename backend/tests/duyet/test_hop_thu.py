"""API `/api/hop-thu`: gộp việc duyệt với tin chuông, một nguồn số, phân trang, không ai thấy của ai."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import event, true

from app.db import SessionLocal, engine
from app.models.module_notification import ModuleNotification
from app.models.notification import Notification
from app.models.user import User
from app.repositories.module_notification_repo import ModuleNotificationRepository
from app.services.duyet import dang_ky, may
from tests.thong_bao_helpers import dang_nhap, phong_id, tao_nguoi

from test_may import LOAI, LoaiThu, buoc, nguoi, thang

PHONG = "Phòng hộp thư"


@pytest.fixture
def w(client):
    loai = dang_ky.dang_ky(LoaiThu())
    x = SimpleNamespace(loai=loai, c=client)
    for ten in ("qt", "lap", "a", "b"):
        quyen = {"quy_trinh_duyet": dict(can_read=True, can_update=True, scope="all")} if ten == "qt" else {}
        setattr(x, ten, tao_nguoi(f"ht_{ten}", quyen, phong=PHONG))
        setattr(x, f"h_{ten}", dang_nhap(client, f"ht_{ten}"))
    x.phong = phong_id(PHONG)
    yield x
    dang_ky.bo_dang_ky(LOAI)


def _luong(w, *nguoi_, **kw):
    """Một bước cho mỗi người, lưu và bật qua API cấu hình."""
    cac = [buoc(f"s{i}", None, nguoi(SimpleNamespace(id=u)), **kw) for i, u in enumerate(nguoi_)]
    r = w.c.put(f"/api/duyet/types/{LOAI}/flow", headers=w.h_qt,
                json={"definition": thang(*cac), "expectedVersion": 0, "active": True})
    assert r.status_code == 200, r.text


def _gui(w, id_, tong=10):
    w.loai.them(id_, lap=w.lap, tong=tong, phong=w.phong)
    db = SessionLocal()
    try:
        may.gui_duyet(db, LOAI, id_, actor=db.get(User, w.lap))
        db.commit()
    finally:
        db.close()


def _tin(nhan, loai="nghi_phep_quyet_dinh", ma=None, kenh="duyet", luc=None) -> int:
    db = SessionLocal()
    try:
        dong = ModuleNotification(channel=kenh, event_type=loai, recipient_user_id=nhan, source_code=ma,
                                  created_at=luc or datetime.now(timezone.utc))
        db.add(dong)
        db.commit()
        return dong.id
    finally:
        db.close()


def _xem(w, h, **tham_so) -> dict:
    r = w.c.get("/api/hop-thu", headers=h, params=tham_so)
    assert r.status_code == 200, r.text
    return r.json()


def _dem(w, h) -> dict:
    """Bốn con số. Luôn đúng: số cạnh Hộp thư và trên chuông (`total`) là số ở tab Chưa đọc."""
    ra = w.c.get("/api/hop-thu/dem", headers=h).json()
    assert ra["total"] == ra["unread"]
    assert len(ra.pop("unreadTasks")) <= ra["pending"]
    ra.pop("mine"), ra.pop("unclaimed")  # phần của màn Công việc, kiểm ở tests/phan_viec
    ra.pop("coDuyet")  # kiểm riêng ở test_co_duyet_*
    return ra


def _gui_len(w, h, path, body=None, ma=204):
    r = w.c.post(f"/api/hop-thu{path}", headers=h, json=body)
    assert r.status_code == ma, f"{path}: {r.status_code} {r.text}"
    return r.json() if r.content else None


def test_tin_giong_nhau_trong_ngay_gop_mot_dong(w):
    for _ in range(3):
        _tin(w.a)
    _tin(w.a, luc=datetime.now(timezone.utc) - timedelta(days=2))
    ds = _xem(w, w.h_a)["items"]
    assert [(d["count"], d["unread"], len(d["noticeIds"])) for d in ds] == [(3, True, 3), (1, True, 1)]
    assert ds[0]["day"] != ds[1]["day"]
    assert _dem(w, w.h_a) == {"total": 2, "pending": 0, "overdue": 0, "unread": 2}

    _gui_len(w, w.h_a, "/da-doc", {"ids": ds[0]["noticeIds"]})
    assert [d["unread"] for d in _xem(w, w.h_a)["items"]] == [False, True]
    assert [d["count"] for d in _xem(w, w.h_a, tab="unread")["items"]] == [1]
    assert _dem(w, w.h_a)["total"] == 1
    _gui_len(w, w.h_a, "/da-doc-ngay", {"day": ds[1]["day"]})
    assert _dem(w, w.h_a)["total"] == 0


def test_viec_va_tin_cua_no_la_mot_dong(w):
    _luong(w, w.a)
    _gui(w, 1, tong=12345678)
    [d] = _xem(w, w.h_a)["items"]
    assert (d["kind"], d["title"], d["unread"], d["amount"]) == (
        "task", "Chứng từ thử CT1 chờ bạn duyệt", True, 12345678)
    assert d["sub"] == "ht_lap gửi duyệt" and len(d["noticeIds"]) == 1
    assert _dem(w, w.h_a) == {"total": 1, "pending": 1, "overdue": 0, "unread": 1}
    # Chuông lấy cùng con số.
    assert w.c.get("/api/module-notifications/chuong/dem", headers=w.h_a).json() == {"chua_xem": 1}

    assert w.c.get("/api/hop-thu/dem", headers=w.h_a).json()["unreadTasks"] == [d["taskId"]]

    # Đọc rồi việc vẫn chờ: số ở Công việc còn, số Hộp thư và chuông hết.
    _gui_len(w, w.h_a, "/da-doc", {"ids": d["noticeIds"]})
    assert _dem(w, w.h_a) == {"total": 0, "pending": 1, "overdue": 0, "unread": 0}
    assert w.c.get("/api/module-notifications/chuong/dem", headers=w.h_a).json() == {"chua_xem": 0}

    assert w.c.post(f"/api/duyet/tasks/{d['taskId']}/approve", headers=w.h_a, json={}).status_code == 200
    assert _xem(w, w.h_a)["items"] == []
    [xong] = _xem(w, w.h_a, tab="done")["items"]
    assert (xong["status"], xong["title"]) == ("approved", "Chứng từ thử CT1")
    assert _dem(w, w.h_a)["total"] == 0


def test_tin_cua_viec_da_quyet_khong_con_tinh_la_chua_xem(w):
    _luong(w, w.a)
    _gui(w, 1)
    [d] = _xem(w, w.h_a)["items"]
    w.c.post(f"/api/duyet/tasks/{d['taskId']}/approve", headers=w.h_a, json={})
    assert _dem(w, w.h_a)["total"] == 0
    chuong = w.c.get("/api/module-notifications/chuong", headers=w.h_a).json()
    assert chuong["chua_xem"] == 0 and [x["chua_xem"] for x in chuong["dong"]] == [False]


def test_nguoi_khac_khong_thay(w):
    _luong(w, w.a)
    _gui(w, 1)
    _tin(w.a)
    ds = _xem(w, w.h_a)["items"]
    viec = next(d for d in ds if d["kind"] == "task")
    assert _xem(w, w.h_b)["items"] == []
    assert _dem(w, w.h_b)["total"] == 0
    _gui_len(w, w.h_b, "/da-doc", {"ids": [i for d in ds for i in d["noticeIds"]]})
    _gui_len(w, w.h_b, "/da-doc-het")
    assert _dem(w, w.h_a)["total"] == 2 and all(d["unread"] for d in _xem(w, w.h_a)["items"])
    r = w.c.get(f"/api/hop-thu/viec/{viec['taskId']}/dong", headers=w.h_b)
    assert r.status_code == 404
    assert _gui_len(w, w.h_b, "/xem-truoc-duyet", {"taskIds": [viec["taskId"]]}, 200) == {"blocked": [], "warnings": []}


def test_tin_khong_mang_so_tien(w):
    _luong(w, w.a, w.b)
    _gui(w, 1, tong=987654321)
    for h in (w.h_a, w.h_b, w.h_lap):
        for d in _xem(w, h)["items"]:
            if d["kind"] == "notice":
                assert d["amount"] is None
                assert "987" not in f"{d['title']} {d['sub']}"
    assert _xem(w, w.h_b)["items"] == []


def test_phan_trang_tron_ba_nguon_khong_lap_khong_sot(w):
    _luong(w, w.a)
    goc = datetime.now(timezone.utc)
    for i in range(1, 4):
        _gui(w, i)
    for i in range(4):
        _tin(w.a, loai="duyet_ket_qua", ma=f"X{i}", luc=goc - timedelta(minutes=i))
    db = SessionLocal()
    try:
        db.add_all([Notification(user_id=w.a, loai="giao", tieu_de=f"Cũ {i}", created_at=goc - timedelta(seconds=i))
                    for i in range(3)])
        db.commit()
    finally:
        db.close()

    thay, con_tro = [], None
    while True:
        trang = _xem(w, w.h_a, limit=3, **({"cursor": con_tro} if con_tro else {}))
        thay += trang["items"]
        con_tro = trang["nextCursor"]
        if not con_tro:
            break
    assert len(thay) == 10 and len({d["key"] for d in thay}) == 10
    assert [d["at"] for d in thay] == sorted((d["at"] for d in thay), reverse=True)

    _gui_len(w, w.h_a, "/da-doc-het")
    assert _dem(w, w.h_a) == {"total": 0, "pending": 3, "overdue": 0, "unread": 0}


def test_tim_loc_loai_va_qua_han(w):
    _luong(w, w.a)
    _gui(w, 1)
    _gui(w, 2)
    _tin(w.a)
    assert [d["number"] for d in _xem(w, w.h_a, q="ct2", tab="todo")["items"]] == ["CT2"]
    assert len(_xem(w, w.h_a, q="chung tu thu")["items"]) == 2
    assert [d["kind"] for d in _xem(w, w.h_a, q="nghi phep")["items"]] == ["notice"]
    assert {d["kind"] for d in _xem(w, w.h_a, loai=LOAI)["items"]} == {"task"}
    assert _xem(w, w.h_a, loai="khong_co")["items"] == []
    assert _xem(w, w.h_a, overdue=True)["items"] == []


def test_noi_truoc_viec_khong_duyet_nhanh_duoc(w):
    _luong(w, w.a, requireComment=True)
    _gui(w, 1)
    [d] = _xem(w, w.h_a)["items"]
    [vuong] = _gui_len(w, w.h_a, "/xem-truoc-duyet", {"taskIds": [d["taskId"]]}, 200)["blocked"]
    assert (vuong["number"], vuong["reason"], vuong["input"]) == ("CT1", "Bước này bắt ghi ý kiến.", True)


def test_so_cau_sql_khong_tang_theo_so_dong(w):
    _luong(w, w.a)

    def dem_cau(duong):
        cau = []

        def ghi(*a):
            cau.append(a[2])

        event.listen(engine, "before_cursor_execute", ghi)
        try:
            assert w.c.get(duong, headers=w.h_a).status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", ghi)
        return len(cau)

    _gui(w, 1)
    _tin(w.a, loai="duyet_ket_qua", ma="X1")
    it = [dem_cau("/api/hop-thu"), dem_cau("/api/hop-thu/dem")]
    for i in range(2, 9):
        _gui(w, i)
        _tin(w.a, loai="duyet_ket_qua", ma=f"X{i}")
    assert [dem_cau("/api/hop-thu"), dem_cau("/api/hop-thu/dem")] == it


def test_doc_trung_cung_ma_khong_loi(w, monkeypatch):
    """Hai cửa sổ cùng bấm đọc: câu chèn sau vẫn thấy dòng "chưa đọc" mà câu trước vừa ghi. Giả đúng cảnh đó
    bằng cách bỏ điều kiện chưa đọc, rồi gọi hai lần cùng mã."""
    ma = _tin(w.a)
    monkeypatch.setattr(ModuleNotificationRepository, "chua_doc", staticmethod(lambda _u: true()))
    for _ in range(2):
        _gui_len(w, w.h_a, "/da-doc", {"ids": [f"moi:{ma}"]})
    _gui_len(w, w.h_a, "/da-doc-ngay", {"day": _xem(w, w.h_a)["items"][0]["day"]})


def test_so_tab_chua_doc_bang_so_dong_trong_tab(w):
    _luong(w, w.a)
    for i in (1, 2, 3):
        _gui(w, i)
    viec = _xem(w, w.h_a)["items"]
    _gui_len(w, w.h_a, "/da-doc", {"ids": viec[0]["noticeIds"]})  # một việc đã đọc
    w.c.post(f"/api/duyet/tasks/{viec[1]['taskId']}/approve", headers=w.h_a, json={})  # một việc đã quyết
    for _ in range(3):
        _tin(w.a)  # trùng trong ngày
    _tin(w.a, loai="duyet_ket_qua", ma="X1")
    db = SessionLocal()
    try:
        db.add_all([Notification(user_id=w.a, loai="giao", tieu_de="Giao việc") for _ in range(2)])
        db.add(Notification(user_id=w.a, loai="giao", tieu_de="Việc khác"))
        db.commit()
    finally:
        db.close()

    dong, con_tro = [], None
    while True:
        trang = _xem(w, w.h_a, tab="unread", limit=2, **({"cursor": con_tro} if con_tro else {}))
        dong += trang["items"]
        con_tro = trang["nextCursor"]
        if not con_tro:
            break
    assert _dem(w, w.h_a)["unread"] == len(dong) == 5
    assert sorted(d["kind"] for d in dong) == ["notice"] * 4 + ["task"]


def test_tin_ket_qua_noi_ro_va_mo_dung_vong(w):
    _luong(w, w.a)
    _gui(w, 1)
    [d] = _xem(w, w.h_a)["items"]
    r = w.c.post(f"/api/duyet/tasks/{d['taskId']}/reject", headers=w.h_a, json={"reason": "Đơn giá cao."})
    assert r.status_code == 200, r.text
    [tin] = _xem(w, w.h_lap)["items"]
    assert tin["title"] == "Chứng từ thử CT1 bị trả lại"
    ma = tin["noticeIds"][0].split(":")[1]
    ct = w.c.get(f"/api/hop-thu/tin/{ma}/chung-tu", headers=w.h_lap).json()
    assert (ct["type"], ct["recordId"], ct["number"]) == (LOAI, "1", "CT1")
    assert w.c.get(f"/api/hop-thu/tin/{ma}/chung-tu", headers=w.h_b).status_code == 404

    db = SessionLocal()
    try:
        may.gui_duyet(db, LOAI, 1, actor=db.get(User, w.lap))
        db.commit()
    finally:
        db.close()
    [d] = _xem(w, w.h_a, tab="todo")["items"]
    assert w.c.post(f"/api/duyet/tasks/{d['taskId']}/approve", headers=w.h_a, json={}).status_code == 200
    theo = {t["title"]: t["noticeIds"][0].split(":")[1] for t in _xem(w, w.h_lap)["items"]}
    assert set(theo) == {"Chứng từ thử CT1 bị trả lại", "Chứng từ thử CT1 đã được duyệt"}
    vong = [w.c.get(f"/api/hop-thu/tin/{i}/chung-tu", headers=w.h_lap).json()["runId"] for i in theo.values()]
    assert len(set(vong)) == 2


def test_khong_xoa_duoc_tin_cua_viec_con_cho(w):
    _luong(w, w.a)
    _gui(w, 1)
    d = _xem(w, w.h_a)["items"][0]
    assert d["kind"] == "task" and d["noticeIds"]
    r = w.c.post("/api/hop-thu/xoa", headers=w.h_a, json={"ids": d["noticeIds"]})
    assert r.status_code == 409, r.text
    assert _xem(w, w.h_a)["items"][0]["noticeIds"] == d["noticeIds"]


def _moc_kenh(user_id, kenh="duyet"):
    db = SessionLocal()
    try:
        ModuleNotificationRepository(db).mark_read(user_id=user_id, channel=kenh)
    finally:
        db.close()


def _chuong_so(w, h) -> int:
    return w.c.get("/api/module-notifications/chuong/dem", headers=h).json()["chua_xem"]


def test_danh_dau_chua_doc_tin_cu_hon_moc_kenh(w):
    _tin(w.a, ma="M1")
    _tin(w.a, ma="M1")  # gộp một dòng
    _moc_kenh(w.a)
    [d] = _xem(w, w.h_a)["items"]
    assert not d["unread"] and _dem(w, w.h_a)["total"] == 0

    _gui_len(w, w.h_a, "/chua-doc", {"ids": d["noticeIds"]})
    assert [x["unread"] for x in _xem(w, w.h_a)["items"]] == [True]
    assert len(_xem(w, w.h_a, tab="unread")["items"]) == 1
    assert _dem(w, w.h_a)["total"] == _dem(w, w.h_a)["unread"] == _chuong_so(w, w.h_a) == 1
    # mở màn của kênh (dời mốc) không tự đọc lại điều người này đã đánh dấu
    _moc_kenh(w.a)
    assert _dem(w, w.h_a)["unread"] == 1
    # người khác không bị ảnh hưởng, cũng không đánh dấu hộ được
    _gui_len(w, w.h_b, "/chua-doc", {"ids": d["noticeIds"]}, ma=404)
    assert _dem(w, w.h_b)["total"] == 0

    _gui_len(w, w.h_a, "/da-doc", {"ids": d["noticeIds"]})
    assert _dem(w, w.h_a)["unread"] == 0 == _chuong_so(w, w.h_a)
    _gui_len(w, w.h_a, "/chua-doc", {"ids": d["noticeIds"]})
    _gui_len(w, w.h_a, "/da-doc-het")
    assert _dem(w, w.h_a)["unread"] == 0

    # tin đã xóa không sống lại
    _gui_len(w, w.h_a, "/xoa", {"ids": d["noticeIds"]})
    _gui_len(w, w.h_a, "/chua-doc", {"ids": d["noticeIds"]})
    assert _xem(w, w.h_a)["items"] == [] and _dem(w, w.h_a)["unread"] == 0 == _chuong_so(w, w.h_a)


def test_danh_dau_chua_doc_bang_notifications_va_viec_cho_duyet(w):
    db = SessionLocal()
    try:
        db.add(Notification(user_id=w.a, loai="giao", tieu_de="Giao việc", read_at=datetime.now(timezone.utc)))
        db.commit()
    finally:
        db.close()
    [d] = _xem(w, w.h_a)["items"]
    assert not d["unread"] and d["noticeIds"][0].startswith("cu:")
    _gui_len(w, w.h_b, "/chua-doc", {"ids": d["noticeIds"]}, ma=404)
    _gui_len(w, w.h_a, "/chua-doc", {"ids": d["noticeIds"]})
    assert _xem(w, w.h_a)["items"][0]["unread"] and _dem(w, w.h_a)["unread"] == 1 == _chuong_so(w, w.h_a)
    _gui_len(w, w.h_a, "/xoa", {"ids": d["noticeIds"]})
    _gui_len(w, w.h_a, "/chua-doc", {"ids": d["noticeIds"]})
    assert _xem(w, w.h_a)["items"] == [] and _dem(w, w.h_a)["unread"] == 0

    _luong(w, w.a)
    _gui(w, 1)
    [v] = _xem(w, w.h_a)["items"]
    _gui_len(w, w.h_a, "/da-doc", {"ids": v["noticeIds"]})
    [v] = _xem(w, w.h_a)["items"]
    # việc đã đọc vẫn mang mã tin, để đánh dấu lại được
    assert not v["unread"] and v["noticeIds"]
    _gui_len(w, w.h_a, "/chua-doc", {"ids": v["noticeIds"]})
    assert _xem(w, w.h_a)["items"][0]["unread"]
    assert _dem(w, w.h_a) == {"total": 1, "pending": 1, "overdue": 0, "unread": 1}
    assert _chuong_so(w, w.h_a) == 1
    _gui_len(w, w.h_a, "/da-doc-het")
    assert _dem(w, w.h_a) == {"total": 0, "pending": 1, "overdue": 0, "unread": 0} and _chuong_so(w, w.h_a) == 0


@pytest.mark.parametrize("dich, tinh_trang_luot", [("end", "rejected"), ("submitter", "returned")])
def test_dong_viec_da_tu_choi_noi_ro_dich_tra(w, dich, tinh_trang_luot):
    """Màn phải phân biệt "Đã từ chối" với "Đã trả lại": dòng việc mang đích trả của bước."""
    _luong(w, w.a, returnTo=dich)
    _gui(w, 901)
    [dong] = _xem(w, w.h_a, tab="todo")["items"]
    r = w.c.post(f"/api/duyet/tasks/{dong['taskId']}/reject", headers=w.h_a, json={"comment": "Sai giờ"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == tinh_trang_luot
    [xong] = _xem(w, w.h_a, tab="done")["items"]
    assert (xong["status"], xong["returnTo"]) == ("rejected", dich)


def _co_duyet(w, h) -> bool:
    return w.c.get("/api/hop-thu/dem", headers=h).json()["coDuyet"]


def test_co_duyet_nguoi_la_thi_khong_nguoi_duyet_va_nguoi_gui_thi_co(w):
    assert [_co_duyet(w, h) for h in (w.h_a, w.h_b, w.h_lap)] == [False, False, False]
    _luong(w, w.a)
    _gui(w, 1)
    # Đơn đang chờ a, do lap gửi; b không dính gì.
    assert [_co_duyet(w, h) for h in (w.h_a, w.h_b, w.h_lap)] == [True, False, True]
    [d] = _xem(w, w.h_a)["items"]
    assert w.c.post(f"/api/duyet/tasks/{d['taskId']}/approve", headers=w.h_a, json={}).status_code == 200
    # Quyết rồi và đơn đã xong: cả hai còn dòng để xem.
    assert [_co_duyet(w, h) for h in (w.h_a, w.h_b, w.h_lap)] == [True, False, True]


def test_co_duyet_viec_da_huy_thi_khong_tinh(w):
    """Đơn bị rút lại trước khi a quyết: không tab nào của a còn dòng, người gửi thì còn."""
    _luong(w, w.a)
    _gui(w, 1)
    assert _co_duyet(w, w.h_a)
    r = w.c.post(f"/api/duyet/documents/{LOAI}/1/withdraw", headers=w.h_lap, json={})
    assert r.status_code == 200, r.text
    for che in ("waiting", "handled", "sent"):
        assert w.c.get("/api/hop-thu/duyet", headers=w.h_a, params={"view": che}).json()["items"] == []
    assert [_co_duyet(w, h) for h in (w.h_a, w.h_lap)] == [False, True]

