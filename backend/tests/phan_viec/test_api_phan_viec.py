"""API `/api/phan-viec`: ai thấy gì, ai làm được gì, tiền cho ai, cấu hình và lượt quét lại."""
from __future__ import annotations

from datetime import date

import pytest

from sqlalchemy import select

from app.db import SessionLocal
from app.models.accounting import PaymentReceipt
from app.models.audit import AuditLog
from app.models.order import STATUS_DRAFT, Order
from app.models.phan_viec import CACH_AI_RANH, CACH_CHIA, VIEC_CHO, VIEC_HUY, VIEC_XONG
from app.models.quotation import Quote
from app.models.role import RolePermission
from app.models.stock_request import REQ_APPROVED, StockRequest, StockRequestLine
from app.repositories.rbac_repo import RoleRepository, DepartmentRepository
from app.security import create_access_token
from app.services.phan_viec import khau as khau_mod
from tests.phan_viec.test_may_viec import _bao_gia, _co_hang, _dem_sql, _mot, _nguoi, _nhan, _sua, _viec
from tests.test_payables_api import _don, _headers, _phieu_chi, _supplier
from tests.test_sales_invoices_api import _sales_order

GOC = "/api/phan-viec"


def _h(user_id: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(str(user_id))}"}


def _quyen(vai_id: int, module: str, **o) -> None:
    with SessionLocal() as db:
        db.add(RolePermission(role_id=vai_id, module_key=module, scope="all", **o))
        db.commit()


def _ban(cach: str = CACH_CHIA) -> dict:
    """Vai kinh doanh có hai người, một trưởng phòng ở vai khác, một người ngoài cuộc."""
    truong, _ = _nguoi("truong", vai_ten="Trưởng")
    a, vai = _nguoi("a")
    b, _ = _nguoi("b")
    ngoai, _ = _nguoi("ngoai", vai_ten="Vai khác", phong="Phòng khác")
    with SessionLocal() as db:
        DepartmentRepository(db).get_by_name("Phòng nhận việc").head_user_id = truong
        db.commit()
    _nhan("don_hang_ban", vai, cach)
    return {"truong": truong, "a": a, "b": b, "ngoai": ngoai, "vai": vai}


def _get(client, ai: int, duong: str, ma: int = 200, **params):
    r = client.get(GOC + duong, headers=_h(ai), params=params)
    assert r.status_code == ma, r.text
    return r.json()


def _post(client, ai: int, duong: str, than: dict | None = None, ma: int = 200):
    r = client.post(GOC + duong, headers=_h(ai), json=than or {})
    assert r.status_code == ma, r.text
    return r.json()


# --- danh sách, số đếm, một việc -----------------------------------------------------------------


def test_hang_cho_chia_cua_truong_phong_va_viec_cua_toi(client):
    n = _ban()
    bid = _bao_gia("BG-API-1")
    v = _mot("lap_don_ban", bid)
    assert _get(client, n["truong"], "/count") == {"assigned": 0, "queue": 1}
    assert _get(client, n["a"], "/count") == {"assigned": 0, "queue": 0}
    hang = _get(client, n["truong"], "/items", view="queue")
    assert [x["id"] for x in hang["items"]] == [v.id]
    assert hang["units"] == [{"id": n["vai"], "title": "Vai nhận việc", "role": "dispatch"}]
    x = hang["items"][0]
    assert (x["status"], x["queue"], x["source"]["number"], x["target"]["type"]) == (
        "queued", "dispatch", "BG-API-1", "don_hang_ban")

    ra = _get(client, n["truong"], f"/units/{n['vai']}/candidates")
    assert {(p["name"], p["open"]) for p in ra["people"]} == {("A", 0), ("B", 0)}
    _post(client, n["truong"], "/items/dispatch", {"itemIds": [v.id], "userId": n["a"]})
    assert _get(client, n["a"], "/count") == {"assigned": 1, "queue": 0}
    cua_a = _get(client, n["a"], "/items", view="mine")["items"]
    assert [(y["id"], y["assignee"]["name"]) for y in cua_a] == [(v.id, "A")]
    phong = _get(client, n["truong"], "/items", view="unit", unitId=str(n["vai"]))["items"]
    assert [y["id"] for y in phong] == [v.id]

    _quyen(n["vai"], "don_hang_ban", can_create=True)
    ct = _get(client, n["a"], f"/items/{v.id}")
    assert ct["actions"] == {"create": True, "giveBack": True, "dispatch": False, "selfAssign": False,
                             "split": False, "claim": False, "takeBack": False}
    assert ct["sourceStatus"] == "accepted"
    assert [h["action"] for h in ct["history"]] == ["Sinh việc", "Giao việc"]
    assert ct["history"][1]["detail"] == "Giao cho A" and ct["history"][1]["by"]["name"] == "Truong"

    _post(client, n["a"], f"/items/{v.id}/return", {"reason": "  "}, ma=422)
    _post(client, n["a"], f"/items/{v.id}/return", {"reason": "bận"})
    assert _get(client, n["truong"], "/items", view="queue")["items"][0]["note"] == "bận"
    _post(client, n["truong"], "/items/selfAssign", {"itemIds": [v.id]})
    _post(client, n["truong"], f"/items/{v.id}/takeBack")
    assert _mot("lap_don_ban", bid).trang_thai == VIEC_CHO
    _sua(Quote, bid, status="converted_to_order")
    assert _get(client, n["truong"], "/items", view="queue")["items"] == []


def test_nguoi_ngoai_cuoc_nhan_404_o_moi_duong(client):
    n = _ban()
    v = _mot("lap_don_ban", _bao_gia("BG-API-2"))
    _post(client, n["truong"], "/items/dispatch", {"itemIds": [v.id], "userId": n["a"]})
    for ai in (n["ngoai"], n["b"]):  # cùng vai mà hàng chờ chia thì cũng không thấy
        _get(client, ai, f"/items/{v.id}", ma=404)
        _post(client, ai, f"/items/{v.id}/claim", ma=404)
        _post(client, ai, f"/items/{v.id}/return", {"reason": "x"}, ma=404)
        _post(client, ai, f"/items/{v.id}/takeBack", ma=404)
        _post(client, ai, f"/items/{v.id}/split", {"lineIds": ["1"]}, ma=404)
        _post(client, ai, "/items/selfAssign", {"itemIds": [v.id]}, ma=404)
        _post(client, ai, "/items/dispatch", {"itemIds": [v.id], "userId": ai}, ma=404)
        _get(client, ai, f"/units/{n['vai']}/candidates", ma=403)
        _get(client, ai, "/items", ma=403, view="unit", unitId=str(n["vai"]))
    _get(client, n["a"], "/items/999999", ma=404)
    _post(client, n["a"], f"/items/{v.id}/takeBack", ma=403)  # thấy việc nhưng không phải người chia


def test_hang_ai_ranh_nguoi_sau_biet_ai_da_nhan(client):
    n = _ban(CACH_AI_RANH)
    v = _mot("lap_don_ban", _bao_gia("BG-API-3"))
    assert _get(client, n["b"], "/count") == {"assigned": 0, "queue": 1}
    assert _get(client, n["b"], "/items", view="queue")["units"][0]["role"] == "pool"
    assert _get(client, n["a"], f"/items/{v.id}")["actions"]["claim"] is True
    _post(client, n["a"], f"/items/{v.id}/claim")
    loi = _post(client, n["b"], f"/items/{v.id}/claim", ma=409)["detail"]
    assert loi["code"] == "ITEM_TAKEN" and "A đã nhận" in loi["message"]


@pytest.mark.parametrize("ket", [VIEC_XONG, VIEC_HUY])
def test_viec_da_dong_nguoi_trong_vai_nhan_mo_duoc_chi_xem(client, ket):
    """Tin "Có việc chờ nhận" còn trong Hộp thư sau khi việc đã đóng: bấm vào phải thấy ai làm, không phải
    "Không thấy việc này"."""
    n = _ban(CACH_AI_RANH)
    v = _mot("lap_don_ban", _bao_gia(f"BG-DONG-{ket}"))
    truoc = _get(client, n["b"], f"/items/{v.id}")
    _post(client, n["a"], f"/items/{v.id}/claim")
    _sua(type(v), v.id, trang_thai=ket, nguoi_xong_id=n["a"] if ket == VIEC_XONG else None)
    ct = _get(client, n["b"], f"/items/{v.id}")
    assert not any(ct["actions"].values()) and ct["lines"] == []
    assert ct["item"]["assignee"]["id"] == n["a"]
    assert ct["item"]["summary"]["amount"] == truoc["item"]["summary"]["amount"]
    _get(client, n["b"], f"/items/{v.id}/road")
    _get(client, n["ngoai"], f"/items/{v.id}", ma=404)


def test_so_canh_cong_viec_di_kem_so_hop_thu(client):
    """Thanh bên lấy ba phần của số "Công việc" từ đúng lượt hỏi số Hộp thư, khớp với `/badge`."""
    n = _ban(CACH_AI_RANH)
    v = _mot("lap_don_ban", _bao_gia("BG-API-SO"))

    def so(ai: int) -> tuple[int, int, int]:
        hop = client.get("/api/hop-thu/dem", headers=_h(ai)).json()
        badge = _get(client, ai, "/badge")
        assert (hop["mine"], hop["unclaimed"], hop["pending"]) == (badge["mine"], badge["unclaimed"], badge["approvals"])
        return hop["mine"], hop["unclaimed"], hop["pending"]

    assert so(n["b"]) == (0, 1, 0)
    _post(client, n["a"], f"/items/{v.id}/claim")
    assert (so(n["a"]), so(n["b"])) == ((1, 0, 0), (0, 0, 0))


def test_nhieu_viec_mot_viec_hong_thi_khong_viec_nao_doi(client):
    n = _ban()
    v1 = _mot("lap_don_ban", _bao_gia("BG-API-4"))
    bid2 = _bao_gia("BG-API-5")
    v2 = _mot("lap_don_ban", bid2)
    _sua(Quote, bid2, status="cancelled")
    _post(client, n["truong"], "/items/dispatch", {"itemIds": [v1.id, v2.id], "userId": n["a"]}, ma=409)
    assert _viec("lap_don_ban", v1.nguon_id)[0].trang_thai == VIEC_CHO


def test_phan_trang_loc_va_so_cau_sql_khong_tang_theo_so_dong(client):
    n = _ban()
    _nhan("phieu_thu", n["vai"])

    def them(i: int) -> None:
        _bao_gia(f"BG-API-P{i}")
        don, _ = _sales_order(total=1_000_000, suffix=f"API-{i}")
        _sua(Order, don, deposit_pct=30)

    them(0)
    with _dem_sql() as it:
        _get(client, n["truong"], "/items", view="queue", limit=50)
    for i in range(1, 6):
        them(i)
    with _dem_sql() as nhieu:
        ra = _get(client, n["truong"], "/items", view="queue", limit=50)
    assert len(ra["items"]) >= 12 and len(nhieu) == len(it), (len(it), len(nhieu))

    mot = _get(client, n["truong"], "/items", view="queue", limit=5)
    hai = _get(client, n["truong"], "/items", view="queue", limit=50, cursor=mot["nextCursor"])
    assert [x["id"] for x in mot["items"] + hai["items"]] == [x["id"] for x in ra["items"]]
    assert hai["nextCursor"] is None
    loc = _get(client, n["truong"], "/items", view="queue", step="lap_don_ban", q="API-P3")["items"]
    assert [x["source"]["number"] for x in loc] == ["BG-API-P3"]
    assert _get(client, n["truong"], "/items", view="queue", overdue=True)["items"] == []


def test_tien_chi_tra_cho_nguoi_xem_duoc_chung_tu_dich(client):
    n = _ban()
    thu, vai_thu = _nguoi("thu", vai_ten="Thu ngân", phong="Phòng thu")
    _nhan("phieu_thu", vai_thu, CACH_AI_RANH)
    don, _ = _sales_order(total=1_000_000, suffix="API-TIEN")
    _sua(Order, don, deposit_pct=30)
    v = _mot("lap_phieu_thu", don)
    tom = _get(client, thu, f"/items/{v.id}")["item"]["summary"]
    assert tom["amount"] is None and tom["left"] is None  # khâu đếm theo tiền: số còn cũng là tiền
    assert tom["party"]
    _quyen(vai_thu, "phieu_thu", can_read=True)
    tom = _get(client, thu, f"/items/{v.id}")["item"]["summary"]
    assert tom["amount"] == 300_000 and tom["left"] == 300_000


# --- cấu hình ------------------------------------------------------------------------------------


def _admin(client) -> dict[str, str]:
    return _headers(client)


def test_luu_nguoi_nhan_quet_chung_tu_do_bo_thi_huy_viec_mo(client):
    h = _admin(client)
    truong, _ = _nguoi("truong", vai_ten="Trưởng")
    a, vai = _nguoi("a")
    _, vai2 = _nguoi("c", vai_ten="Vai hai")
    bid = _bao_gia("BG-API-6")  # có trước khi ai nhận
    assert _viec("lap_don_ban", bid) == []

    def luu(role, version, ma=200, mode="dispatch"):
        r = client.put(GOC + "/receivers", headers=h, json={"changes": [
            {"type": "don_hang_ban", "roleId": role, "mode": mode, "version": version}]})
        assert r.status_code == ma, r.text
        return r.json()

    def o():
        ra = client.get(GOC + "/receivers", headers=h).json()
        return next(m for m in ra["modules"] if m["type"] == "don_hang_ban")

    assert o()["receiver"] is None and o()["version"] == 0
    luu(vai, 0, ma=422)  # vai chưa lập được đơn hàng bán
    _quyen(vai, "don_hang_ban", can_create=True)
    _quyen(vai2, "don_hang_ban", can_create=True)
    luu(vai, 0)
    assert _mot("lap_don_ban", bid).trang_thai == VIEC_CHO
    assert o()["receiver"]["roleId"] == vai and o()["version"] == 1
    assert luu(vai2, 0, ma=409)["detail"]["code"] == "STEP_CONFLICT"
    luu(vai2, 1)
    assert _mot("lap_don_ban", bid).vai_id == vai2  # việc đang chờ sang hàng của vai mới
    luu(None, 2)
    assert _mot("lap_don_ban", bid).trang_thai == VIEC_HUY
    _sua(Quote, bid, decision_seen_at=None, note="chạm lại")
    assert _mot("lap_don_ban", bid).trang_thai == VIEC_HUY  # không tự mở lại khi không còn ai nhận
    luu(vai, 0)
    assert (_mot("lap_don_ban", bid).trang_thai, _mot("lap_don_ban", bid).vai_id) == (VIEC_CHO, vai)
    with SessionLocal() as db:
        ghi = list(db.scalars(select(AuditLog).where(AuditLog.action == "phan_viec_cau_hinh_nhan")))
    assert len(ghi) == 4 and all(x.actor_user_id for x in ghi)


def test_luu_khau_co_so_ban_va_nguoi_khong_co_quyen_bi_chan(client, monkeypatch):
    monkeypatch.setattr(khau_mod, "module_bi_tat", lambda m: m == "phieu_giao_hang")
    h = _admin(client)
    a, vai = _nguoi("a")
    _get(client, a, "/steps", ma=403)
    _get(client, a, "/receivers", ma=403)
    steps = client.get(GOC + "/steps", headers=h).json()["steps"]
    assert "lap_don_ban" in {s["id"] for s in steps} and "lap_phieu_giao" not in {s["id"] for s in steps}
    _nhan("don_hang_ban", vai)

    def luu(version, ma=200, **than):
        r = client.put(GOC + "/steps/lap_don_ban", headers=h, json={"expectedVersion": version, **than})
        assert r.status_code == ma, r.text

    luu(0, enabled=False, dispatchDueHours=4, workDueHours=8)
    bid = _bao_gia("BG-API-7")
    assert _viec("lap_don_ban", bid) == []
    luu(0, ma=409, enabled=True)
    luu(1, enabled=True, dispatchDueHours=4, workDueHours=8)
    v = _mot("lap_don_ban", bid)
    assert v.han_luc is not None and v.khau_ban_id
    client.put(GOC + "/steps/lap_phieu_giao", headers=h, json={"expectedVersion": 0, "enabled": True})
    r = client.put(GOC + "/steps/lap_phieu_giao", headers=h, json={"expectedVersion": 0, "enabled": True})
    assert r.status_code == 404  # phân hệ đang tắt thì không có khâu này


def test_duong_di_bao_gia_co_viec_sau_duyet(client):
    from app.services.phan_viec import xem
    from app.models.user import User

    n = _ban()
    _nhan("lenh_san_xuat", n["vai"])
    bid = _bao_gia("BG-API-8")
    with SessionLocal() as db:
        ra = xem.tren_duong(db, "bao_gia", bid)
    assert [(w["status"], w["unit"]["title"]) for w in ra["work"]] == [("queued", "Vai nhận việc")]
    assert ra["pending"] == []
    assert [x["type"] for x in ra["next"]] == ["don_hang_ban"]
    with SessionLocal() as db:
        cho = xem.tren_duong(db, "bao_gia", bid + 1000)
    assert cho["work"] == [] and [p["title"] for p in cho["pending"]] == ["Lập đơn hàng bán"]
    assert cho["pending"][0]["unit"]["id"] == n["vai"]
    r = client.get(f"/api/duyet/documents/bao_gia/{bid}/road", headers=_admin(client))
    assert r.status_code == 200 and [w["id"] for w in r.json()["work"]] == [_mot("lap_don_ban", bid).id]


def test_chia_theo_mon_moi_viec_giu_dung_mon_cua_no(client):
    from app.models.order import OrderLine

    n = _ban()
    _nhan("phieu_giao_hang", n["vai"])
    don, _ = _sales_order(suffix="API-TM")
    with SessionLocal() as db:
        mau = db.get(Order, don).lines[0]
        db.add(OrderLine(**{c.name: getattr(mau, c.name) for c in OrderLine.__table__.columns if c.name != "id"}))
        db.commit()
    _co_hang(don)
    v = _mot("lap_phieu_giao", don)
    mon = _get(client, n["truong"], f"/items/{v.id}")
    assert mon["actions"]["split"] is True and [x["position"] for x in mon["lines"]] == [1, 2]
    d1, d2 = (x["id"] for x in mon["lines"])
    _post(client, n["truong"], f"/items/{v.id}/split", {"lineIds": [d1, d2]}, ma=422)
    moi = _post(client, n["truong"], f"/items/{v.id}/split", {"lineIds": [d2]})["id"]
    for viec_id, dong, con in ((v.id, d1, mon["lines"][0]["left"]), (moi, d2, mon["lines"][1]["left"])):
        ct = _get(client, n["truong"], f"/items/{viec_id}")
        assert [x["id"] for x in ct["lines"]] == [dong]
        assert ct["item"]["summary"]["left"] == con and ct["item"]["summary"]["goodsCount"] == 1


# --- tóm tắt đủ, việc của một chứng từ ------------------------------------------------------------


def _tom(client, ai: int, viec_id: int) -> dict:
    return _get(client, ai, f"/items/{viec_id}")["item"]["summary"]


def test_so_da_lam_con_lai_va_don_vi_theo_dung_mon_cua_viec(client):
    n = _ban()
    _nhan("phieu_kho", n["vai"])
    with SessionLocal() as db:
        yc = StockRequest(ma="YC-API-1", loai="XUAT", trang_thai=REQ_APPROVED, nguoi_tao_id=1)
        for dvt, duyet, ung in (("kg", 10, 4), ("tờ", 6, 0)):
            yc.lines.append(StockRequestLine(hang_loai="vat_tu", hang_id=1, dvt=dvt, sl_de_nghi=duyet,
                                             sl_duyet=duyet, sl_da_ung=ung))
        db.add(yc)
        db.commit()
        ycid, dong_kg = yc.id, yc.lines[0].id
    v = _mot("lap_phieu_kho", ycid)
    tom = _tom(client, n["truong"], v.id)
    assert (tom["done"], tom["left"], tom["uom"]) == (4, 12, None)  # lẫn hai đơn vị thì để trống
    _sua(StockRequestLine, dong_kg, sl_da_ung=10)
    tom = _tom(client, n["truong"], v.id)
    assert (tom["done"], tom["left"], tom["uom"]) == (10, 6, "tờ")


def test_viec_tach_theo_mon_dem_dung_mon_cua_no(client):
    from app.models.order import OrderLine

    n = _ban()
    _nhan("phieu_giao_hang", n["vai"])
    don, _ = _sales_order(suffix="API-DL")
    with SessionLocal() as db:
        mau = db.get(Order, don).lines[0]
        db.add(OrderLine(**{c.name: getattr(mau, c.name) for c in OrderLine.__table__.columns
                            if c.name not in ("id", "qty")}, qty=7))
        db.commit()
    _co_hang(don)
    v = _mot("lap_phieu_giao", don)
    d1, d2 = (x["id"] for x in _get(client, n["truong"], f"/items/{v.id}")["lines"])
    moi = _post(client, n["truong"], f"/items/{v.id}/split", {"lineIds": [d2]})["id"]
    with SessionLocal() as db:
        q1, dvt = db.get(OrderLine, d1).qty, db.get(OrderLine, d1).don_vi_tinh
    assert [_tom(client, n["truong"], i)[k] for i, k in ((v.id, "left"), (moi, "left"))] == [q1, 7]
    assert _tom(client, n["truong"], moi) == {**_tom(client, n["truong"], moi), "done": 0, "uom": dvt}


def test_phieu_dang_lam_do_nam_trong_tom_tat(client):
    n = _ban()
    _nhan("phieu_thu", n["vai"])
    don, _ = _sales_order(total=1_000_000, suffix="API-NHAP")
    _sua(Order, don, deposit_pct=30)
    v = _mot("lap_phieu_thu", don)
    assert _tom(client, n["truong"], v.id)["drafts"] == []
    with SessionLocal() as db:
        pt = PaymentReceipt(code="PT-DO-1", payer_name="Khách", receipt_method="cash", receipt_date=date.today(),
                            amount=1, amount_vnd=1, content="cọc", order_id=don, status="waiting_receipt")
        db.add(pt)
        db.commit()
        pid = pt.id
    assert _tom(client, n["truong"], v.id)["drafts"] == []  # chưa xem được phiếu thu thì không đưa số phiếu
    _quyen(_vai_cua(n["truong"]), "phieu_thu", can_read=True)
    assert _tom(client, n["truong"], v.id)["drafts"] == [{"type": "phieu_thu", "id": pid, "number": "PT-DO-1"}]


def _vai_cua(user_id: int) -> int:
    from app.models.user import User

    with SessionLocal() as db:
        return db.get(User, user_id).role_id


def test_viec_cua_mot_chung_tu_chi_cho_nguoi_xem_duoc_chung_tu(client):
    n = _ban()
    bid = _bao_gia("BG-API-CT")
    don, _ = _sales_order(suffix="API-CT")
    for loai, i in (("bao_gia", bid), ("don_hang_ban", don), ("yeu_cau_kho", 999999), ("khong_co", 1)):
        _get(client, n["ngoai"], f"/documents/{loai}/{i}", ma=404)
    r = client.get(f"{GOC}/documents/bao_gia/{bid}", headers=_admin(client))
    assert r.status_code == 200
    assert [(x["step"], x["status"]) for x in r.json()["items"]] == [("lap_don_ban", "queued")]
    for loai, module in (("bao_gia", "bao_gia"), ("don_hang_ban", "don_hang_ban")):
        _quyen(_vai_cua(n["a"]), module, can_read=True)
    assert len(_get(client, n["a"], f"/documents/bao_gia/{bid}")["items"]) == 1
    assert _get(client, n["a"], f"/documents/don_hang_ban/{don}")["items"] == []


def test_vai_o_phong_chua_co_truong_thi_canh_bao_du_van_co_nguoi_chia_thay(client):
    _, vai = _nguoi("kho1", vai_ten="Thủ kho", phong="Xưởng in")
    with SessionLocal() as db:
        RoleRepository(db).set_permission(role_id=vai, module_key="kho", can_read=True, can_create=True, scope="all")
        db.commit()
    _nhan("phieu_kho", vai)
    r = client.get(f"{GOC}/receivers", headers=_admin(client))
    canh_bao = {m["type"]: m["warnings"] for m in r.json()["modules"]}
    assert canh_bao["phieu_kho"] == ["noHead"]


def test_moi_khau_dang_dung_noi_viec_sinh_ra_luc_nao(client):
    r = client.get(f"{GOC}/steps", headers=_admin(client))
    cau = {k["id"]: k.get("when", "") for k in r.json()["steps"]}
    assert cau and all(c.startswith("Khi ") for c in cau.values()), cau


def _co_so(x, so: tuple[int, ...]) -> bool:
    """Có số tiền nào trong `so` nằm ở bất cứ đâu trong JSON không (cả số trần lẫn số viết trong chuỗi)."""
    if isinstance(x, dict):
        return any(_co_so(v, so) for v in x.values())
    if isinstance(x, list):
        return any(_co_so(v, so) for v in x)
    if isinstance(x, str):
        return any(str(s) in x or f"{s:,}".replace(",", ".") in x for s in so)
    return not isinstance(x, bool) and x in so


def test_tien_cua_viec_phieu_chi_chi_tra_cho_nguoi_xem_duoc_phieu_chi(client):
    h = _headers(client)
    chi, vai = _nguoi("chi", vai_ten="Thanh toán", phong="Phòng chi")
    _nhan("phieu_chi", vai, CACH_AI_RANH)
    don = _don(client, h, _supplier(client, h, name="NCC Giau Tien")["id"], coc=1_234_000)
    v = _mot("lap_phieu_chi", don["id"])
    _phieu_chi(client, h, don["id"], 1_000_000)  # còn 234.000
    _post(client, chi, f"/items/{v.id}/claim")
    so = (234_000,)

    def cac_cho():
        return {
            "danh sach": _get(client, chi, "/items", view="mine"),
            "bang": _get(client, chi, "/table", view="mine"),
            "chi tiet": _get(client, chi, f"/items/{v.id}"),
            "dai viec": _get(client, chi, f"/items/{v.id}/road"),
        }

    truoc = cac_cho()
    assert truoc["danh sach"]["items"] and truoc["bang"]["rows"]
    assert [ten for ten, ra in truoc.items() if _co_so(ra, so)] == []

    _quyen(vai, "phieu_chi", can_read=True)
    sau = cac_cho()
    assert sau["chi tiet"]["item"]["summary"]["amount"] == 234_000
    assert sau["danh sach"]["items"][0]["summary"]["amount"] == 234_000
    assert _co_so(sau["bang"], so)
