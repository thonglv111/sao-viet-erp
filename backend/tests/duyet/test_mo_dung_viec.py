"""Chuông mở đúng việc trong Hộp thư: nhắc hạn không làm một việc hiện hai lần, việc đã quyết vẫn mở được."""
from app.db import SessionLocal
from app.models.user import User
from app.repositories.rbac_repo import RoleRepository
from app.models.module_notification import ModuleNotification
from test_hop_thu import _dem, _gui, _gui_len, _luong, _tin, _xem, w  # noqa: F401
from test_may import LOAI


def _chuong(w, h) -> dict:
    r = w.c.get("/api/module-notifications/chuong", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _cho_xem(user_id: int, module: str) -> None:
    """Tin chỉ kèm đích mở khi người đọc Xem được màn đó."""
    db = SessionLocal()
    try:
        RoleRepository(db).set_permission(role_id=db.get(User, user_id).role_id, module_key=module,
                                          can_read=True, scope="all")
        db.commit()
    finally:
        db.close()


def test_nhac_han_gop_vao_mot_dong_va_dan_toi_dung_viec(w):
    _luong(w, w.a)
    _gui(w, 1)
    [v] = _xem(w, w.h_a)["items"]
    _tin(w.a, loai="duyet_nhac_han", ma="Chứng từ thử CT1")
    [dong] = _chuong(w, w.h_a)["dong"]
    assert dong["dich"]["params"] == {"viec": v["taskId"]}
    assert dong["chua_xem"] and len(dong["ma_tin"]) == 2

    _gui_len(w, w.h_a, "/da-doc", {"ids": dong["ma_tin"]})
    assert [d["chua_xem"] for d in _chuong(w, w.h_a)["dong"]] == [False]
    assert _xem(w, w.h_a)["items"][0]["unread"] is False
    # Đọc rồi việc vẫn chờ (số của nó ở Công việc), Hộp thư và chuông đều về 0.
    assert _chuong(w, w.h_a)["chua_xem"] == _dem(w, w.h_a)["total"] == 0
    assert _dem(w, w.h_a)["pending"] == 1


def test_mo_thang_mot_viec_ke_ca_da_quyet_va_chi_cua_minh(w):
    _luong(w, w.a)
    _gui(w, 1)
    [v] = _xem(w, w.h_a)["items"]
    duong = f"/api/hop-thu/dong?viec={v['taskId']}"
    assert w.c.get(duong, headers=w.h_a).json()["status"] == "pending"
    assert w.c.get(duong, headers=w.h_b).status_code == 404
    assert w.c.post(f"/api/duyet/tasks/{v['taskId']}/approve", headers=w.h_a, json={}).status_code == 200
    r = w.c.get(duong, headers=w.h_a)
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["key"]) == ("approved", v["key"])


def test_tin_ket_qua_mo_dung_tin(w):
    ma = _tin(w.a, loai="duyet_ket_qua_duyet", ma="Chứng từ thử CT9")
    [dong] = _chuong(w, w.h_a)["dong"]
    assert dong["dich"]["params"] == {"tin": f"moi:{ma}"}
    r = w.c.get(f"/api/hop-thu/dong?tin=moi:{ma}", headers=w.h_a)
    assert r.status_code == 200, r.text
    assert (r.json()["kind"], r.json()["noticeIds"]) == ("notice", [f"moi:{ma}"])
    assert w.c.get(f"/api/hop-thu/dong?tin=moi:{ma}", headers=w.h_b).status_code == 404


def test_tin_ket_qua_luu_bang_ma_cu_van_doc_va_mo_duoc(w):
    """Tin ghi trước khi tách ba mã (được duyệt, trả lại, từ chối) mang mã chung `duyet_ket_qua`."""
    _luong(w, w.a)
    _gui(w, 1)
    [v] = _xem(w, w.h_a)["items"]
    assert w.c.post(f"/api/duyet/tasks/{v['taskId']}/approve", headers=w.h_a, json={}).status_code == 200
    [tin] = _xem(w, w.h_lap)["items"]
    ma = int(tin["noticeIds"][0].split(":")[1])
    db = SessionLocal()
    try:
        db.get(ModuleNotification, ma).event_type = "duyet_ket_qua"
        db.commit()
    finally:
        db.close()

    [dong] = _chuong(w, w.h_lap)["dong"]
    assert dong["cau"] == "Đã có kết quả duyệt: Chứng từ thử CT1"
    assert dong["dich"]["params"] == {"tin": f"moi:{ma}"}
    assert w.c.get(f"/api/hop-thu/dong?tin=moi:{ma}", headers=w.h_lap).json()["event"] == "duyet_ket_qua"
    ct = w.c.get(f"/api/hop-thu/tin/{ma}/chung-tu", headers=w.h_lap)
    assert ct.status_code == 200, ct.text
    assert (ct.json()["type"], ct.json()["recordId"]) == (LOAI, "1")


def test_chuong_gop_tin_giong_nhau_nhu_hop_thu(w):
    _cho_xem(w.a, "kho")
    for _ in range(3):
        _tin(w.a, loai="kho_moi", kenh="kho")
    _tin(w.a, loai="duyet_ket_qua_tra", ma="Chứng từ thử CT5")

    chuong, hop = _chuong(w, w.h_a), _xem(w, w.h_a)["items"]
    assert sorted((d["cau"], d["so_lan"], d["chua_xem"]) for d in chuong["dong"]) == sorted(
        (d["title"], d["count"], d["unread"]) for d in hop)
    assert [d["so_lan"] for d in chuong["dong"] if d["dich"]["kenh"] == "kho"] == [3]
    assert chuong["chua_xem"] == _dem(w, w.h_a)["total"] == 2

    [kho] = [d for d in chuong["dong"] if d["dich"]["kenh"] == "kho"]
    _gui_len(w, w.h_a, "/da-doc", {"ids": kho["ma_tin"]})
    assert _chuong(w, w.h_a)["chua_xem"] == _dem(w, w.h_a)["total"] == 1


def test_loc_viec_duoc_giao_chi_con_tin_ve_viec(w):
    _tin(w.a, loai="phan_viec_giao", kenh="phan_viec", ma="Lập báo giá TG-1#7")
    _tin(w.a, loai="kho_moi", kenh="kho")

    loc = _xem(w, w.h_a, loai="viec_duoc_giao")
    [dong] = loc["items"]
    assert dong["channel"] == "phan_viec" and dong["target"]["params"] == {"workItem": 7}
    assert {"type": "viec_duoc_giao", "title": "Việc được giao"} in loc["types"]
    assert _dem(w, w.h_a)["pending"] == 0  # tin về việc không vào số "Cần duyệt"


def test_tin_mua_hang_noi_ro_viec_va_mo_dung_chung_tu(w):
    _cho_xem(w.a, "thu_mua")
    _tin(w.a, loai="department_purchase_request_created", kenh="thu_mua", ma="YCMH-1")
    _tin(w.a, loai="purchase_delivery_created", kenh="ke_toan", ma="DMH-2")

    ds = {d["title"]: d["target"]["params"] for d in _xem(w, w.h_a)["items"]}
    assert ds == {"Yêu cầu mua hàng YCMH-1 mới từ phòng ban": {"focusRequestCode": "YCMH-1"},
                  "Đơn mua hàng DMH-2 có đợt giao mới": {"focusRequestCode": "DMH-2"}}
