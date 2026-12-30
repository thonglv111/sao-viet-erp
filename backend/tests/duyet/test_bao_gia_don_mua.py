"""Gói D: Báo giá và Đơn mua hàng đi qua bộ máy duyệt."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest
from sqlalchemy import event, func, select

from app.db import SessionLocal, engine
from app.models.module_notification import ModuleNotification
from app.models.duyet import DuyetLuot, DuyetViec
from app.models.quotation import Quote, QuoteApproval
from app.models.purchase import PurchaseRequest
from app.models.role import SCOPE_ALL
from app.models.user import User
from app.repositories.rbac_repo import RoleRepository
from app.services.duyet import dang_ky
from app.services.quyen_loai_chung_tu import module_cua_bao_gia_id
from tests.che_do_cu import dung_lai_luong
from tests.test_payables_api import _ve_hang
from tests.test_purchases_api import _create_purchase_request, _nguoi_duyet_token, _supplier
from tests.test_quotation_approval import _h, _seed_ptg, _token
from tests.thong_bao_helpers import dang_nhap, tao_nguoi

APP = Path(__file__).resolve().parents[2] / "app"


@pytest.fixture
def admin(client):
    h = _h(_token(client))
    _nguoi_duyet_token()  # tạo sớm: lần đầu tạo sẽ dựng lại luồng ban đầu, đè luồng ca đang đặt
    return h


def _bg(client, h) -> dict:
    r = client.post("/api/quotations", json={"phieu_tinh_gia_id": _seed_ptg(gia_von_tp=1_000_000)}, headers=h)
    assert r.status_code in (200, 201), r.text
    return r.json()


def _tr(client, h, q, to, **them):
    return client.post(f"/api/quotations/{q['id']}/transition", json={"to_status": to, **them}, headers=h)


def _quyet_bg(client, h, q, quyet="approved", note="ok"):
    return client.post(f"/api/quotations/{q['id']}/approval", json={"decision": quyet, "note": note}, headers=h)


def _bg_tt(client, h, q) -> str:
    return client.get(f"/api/quotations/{q['id']}", headers=h).json()["status"]


def _don(client, h) -> dict:
    """Đơn mua nháp 2 dòng, tổng 2.600.000đ, NCC "Cong ty Giay An Phat"."""
    co = client.get("/api/suppliers?q=an phat", headers=h).json()["items"]
    ncc = co[0] if co else _supplier(client, h)
    return _create_purchase_request(client, h, ncc["id"])


def _dm(client, h, d, viec, **json):
    return client.post(f"/api/purchase-requests/{d['id']}/{viec}", json=json or None, headers=h)


def _so_do(vai_nguoi, *, tra_ve="end", bat_y_kien=False, dieu_kien=None):
    buoc = {"id": "s0", "kind": "step", "title": "Giám đốc", "next": "end", "returnTo": tra_ve,
            "who": [{"kind": "user", "userIds": [str(vai_nguoi)]}], **({"requireComment": True} if bat_y_kien else {})}
    nodes = [{"id": "start", "kind": "start", "next": "s0"}, buoc, {"id": "end", "kind": "end"}]
    if dieu_kien:
        nodes[0]["next"] = "c"
        buoc["next"] = "cj"
        nodes += [{"id": "c", "kind": "condition", "join": "cj", "rule": {"kind": "rules"}, "branches": [
            {"key": "co", "active": True, "when": [dieu_kien], "next": "s0"},
            {"key": "khong", "active": True, "next": "cj"}]},
            {"id": "cj", "kind": "join", "of": "c", "next": "end"}]
    return {"schema": 2, "nodes": nodes}


def _dat_luong(client, h, loai, so_do, version=None, **kw):
    if version is None:
        version = client.get(f"/api/duyet/types/{loai}/flow", headers=h).json()["version"]
    r = client.put(f"/api/duyet/types/{loai}/flow", headers=h,
                   json={"definition": so_do, "expectedVersion": version, "active": True, **kw})
    assert r.status_code == 200, r.text


@pytest.fixture
def sep(client):
    """Người duyệt chỉ có tên trong luồng: không ô quyền nào."""
    uid = tao_nguoi("sep_ngoai", {})
    return uid, dang_nhap(client, "sep_ngoai")


def _viec(client, h) -> str:
    return client.get("/api/duyet/tasks?view=pending", headers=h).json()["items"][0]["taskId"]


def _luot(loai, ban_ghi_id):
    with SessionLocal() as db:
        return list(db.scalars(select(DuyetLuot).where(DuyetLuot.loai == loai, DuyetLuot.ban_ghi_id == ban_ghi_id)
                               .order_by(DuyetLuot.vong)))


# --- Đăng ký ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("khoa", ["bao_gia", "don_mua_hang"])
def test_loai_khai_du_cho_man(client, admin, khoa):
    loai = dang_ky.lay(khoa)
    assert loai.trang_thai()["states"] and loai.cot_tien_dong
    truong = {t["name"] for t in client.get(f"/api/duyet/types/{khoa}/fields", headers=admin).json()}
    chung = {"tong", "phong_id", "nguoi_lap"}
    rieng = {"bao_gia": {"khach", "loai_don", "truoc_vat", "lai_tren_von", "chiet_khau", "duoi_von", "ngoai_muc",
                         "dac_thu"},
             "don_mua_hang": {"ncc", "coc", "loai_mua", "nhom_hang", "vuot_han_muc_no"}}[khoa]
    assert chung | rieng <= truong


# --- Chưa đặt luồng: như trước ------------------------------------------------------------------------

def test_luong_ban_dau_thi_nguoi_co_quyen_cu_van_duyet_bang_nut_cu(client, admin):
    dung_lai_luong()
    q = _bg(client, admin)
    assert _tr(client, admin, q, "pending_approval").json()["status"] == "pending_approval"
    assert [x.trang_thai for x in _luot("bao_gia", q["id"])] == ["running"]
    assert _quyet_bg(client, admin, q).json()["status"] == "approved"

    d = _don(client, admin)
    assert _dm(client, admin, d, "submit").json()["status"] == "pending_approval"
    assert _dm(client, admin, d, "reject", reason="giá cao").json()["status"] == "rejected"
    assert _dm(client, admin, d, "submit").json()["status"] == "pending_approval"
    assert _dm(client, admin, d, "approve").json()["status"] == "approved"


def test_luong_ban_dau_bao_gia_bat_ghi_y_kien_khi_duyet_don_mua_thi_khong(client, admin):
    """Nút duyệt cũ của báo giá bắt ghi ý kiến: duyệt ở màn Công việc, Hộp thư cũng phải vậy."""
    dung_lai_luong()
    q = _bg(client, admin)
    _tr(client, admin, q, "pending_approval")
    r = client.post(f"/api/duyet/tasks/{_viec(client, admin)}/approve", json={}, headers=admin)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "REASON_REQUIRED", r.text
    assert _bg_tt(client, admin, q) == "pending_approval"
    _quyet_bg(client, admin, q)

    d = _don(client, admin)
    _dm(client, admin, d, "submit")
    r = client.post(f"/api/duyet/tasks/{_viec(client, admin)}/approve", json={}, headers=admin)
    assert r.status_code == 200, r.text


# --- Có luồng -----------------------------------------------------------------------------------------

def test_bao_gia_di_theo_luong_nguoi_giu_viec_doc_duoc_khong_sua_duoc(client, admin, sep):
    uid, h = sep
    _dat_luong(client, admin, "bao_gia", _so_do(uid, bat_y_kien=True))
    q = _bg(client, admin)
    assert client.get(f"/api/quotations/{q['id']}", headers=h).status_code == 403
    assert _tr(client, admin, q, "pending_approval").status_code == 200
    assert [x.trang_thai for x in _luot("bao_gia", q["id"])] == ["running"]
    # Lịch sử phiên bản: bản đang dùng đi theo báo giá, không còn ghi "Nháp" lúc đang chờ.
    assert client.get(f"/api/quotations/{q['id']}", headers=admin).json()["versions"][-1]["status"] == "pending_approval"
    # Người có quyền cũ nhưng không giữ việc thì đường cũ không duyệt được.
    assert _quyet_bg(client, admin, q).status_code == 422
    assert client.get(f"/api/quotations/{q['id']}", headers=h).status_code == 200
    assert _tr(client, h, q, "cancelled", cancel_reason="x").status_code == 403
    viec = _viec(client, h)
    tom = client.get(f"/api/duyet/tasks/{viec}", headers=h).json()["summary"]
    assert tom["number"] == q["code"] and tom["amount"] > 0 and tom["rows"]
    assert tom["open"] == {"nav": "bao-gia", "params": {"openQuoteId": q["id"]}}
    assert client.post(f"/api/duyet/tasks/{viec}/approve", json={}, headers=h).status_code == 400
    assert client.post(f"/api/duyet/tasks/{viec}/approve", json={"comment": "được"}, headers=h).status_code == 200
    assert _bg_tt(client, admin, q) == "approved"
    with SessionLocal() as db:
        ban = db.scalars(select(QuoteApproval).where(QuoteApproval.quote_id == q["id"])).one()
        assert (ban.decision, ban.decided_by, ban.note) == ("approved", uid, "được")


def test_bao_gia_tu_choi_va_tra_ve(client, admin, sep):
    uid, h = sep
    _dat_luong(client, admin, "bao_gia", _so_do(uid))
    q = _bg(client, admin)
    _tr(client, admin, q, "pending_approval")
    client.post(f"/api/duyet/tasks/{_viec(client, h)}/reject", json={"reason": "thấp"}, headers=h)
    assert _bg_tt(client, admin, q) == "rejected"
    _dat_luong(client, admin, "bao_gia", _so_do(uid, tra_ve="previous"))
    q2 = _bg(client, admin)
    _tr(client, admin, q2, "pending_approval")
    client.post(f"/api/duyet/tasks/{_viec(client, h)}/reject", json={"reason": "sửa"}, headers=h)
    assert _bg_tt(client, admin, q2) == "draft"


def test_bao_gia_huy_hoac_dong_bo_lai_thi_dong_luot(client, admin, sep):
    uid, h = sep
    _dat_luong(client, admin, "bao_gia", _so_do(uid))
    q = _bg(client, admin)
    _tr(client, admin, q, "pending_approval")
    assert _tr(client, admin, q, "cancelled", cancel_reason="khách bỏ").status_code == 200
    assert [x.trang_thai for x in _luot("bao_gia", q["id"])] == ["cancelled"]
    q2 = _bg(client, admin)
    _tr(client, admin, q2, "pending_approval")
    with SessionLocal() as db:
        ptg = db.get(Quote, q2["id"]).phieu_tinh_gia_id
    r = client.post(f"/api/quotations/resync-from-ptg/{ptg}", headers=admin)
    assert r.status_code == 200, r.text
    assert [x.trang_thai for x in _luot("bao_gia", q2["id"])] == ["cancelled"]


def test_bao_gia_dieu_kien_khong_khop_thi_khong_phai_trinh(client, admin, sep):
    uid, _h_ = sep
    _dat_luong(client, admin, "bao_gia", _so_do(uid, dieu_kien={"field": "tong", "op": "gte", "value": 10**10}))
    q = _bg(client, admin)
    assert q["phai_duyet"] is False and q["duoc_in"] is True and "sent" in q["allowed_transitions"]
    assert _tr(client, admin, q, "pending_approval").status_code == 422
    assert _tr(client, admin, q, "sent").json()["status"] == "sent"


def test_don_mua_di_theo_luong_va_tat_luong_thi_duyet_ngay(client, admin, sep):
    uid, h = sep
    _dat_luong(client, admin, "don_mua_hang", _so_do(uid))
    d = _don(client, admin)
    assert _dm(client, admin, d, "submit", deposit_expected=1000).json()["status"] == "pending_approval"
    assert _dm(client, admin, d, "approve").status_code == 403
    doc = client.get(f"/api/purchase-requests/{d['id']}", headers=h)
    assert doc.status_code == 200, doc.text
    assert _dm(client, h, d, "submit").status_code == 403
    viec = _viec(client, h)
    tom = client.get(f"/api/duyet/tasks/{viec}", headers=h).json()["summary"]
    assert tom["party"] == "Cong ty Giay An Phat" and tom["amount"] == 2_600_000 and tom["rows"][0]["ten"] == "Giay Duplex 350gsm"
    client.post(f"/api/duyet/tasks/{viec}/reject", json={"reason": "đắt"}, headers=h)
    r = client.get(f"/api/purchase-requests/{d['id']}", headers=admin).json()
    assert (r["status"], r["reject_reason"]) == ("rejected", "đắt")
    _dm(client, admin, d, "submit")
    client.post(f"/api/duyet/tasks/{_viec(client, h)}/approve", json={}, headers=h)
    r = client.get(f"/api/purchase-requests/{d['id']}", headers=admin).json()
    assert (r["status"], r["approved_by_user_id"]) == ("approved", uid)
    _dat_luong(client, admin, "don_mua_hang", _so_do(uid), **{"active": False})
    d2 = _don(client, admin)
    assert _dm(client, admin, d2, "submit").json()["status"] == "approved"


def test_don_mua_huy_luc_cho_duyet_thi_dong_luot(client, admin, sep):
    uid, _h_ = sep
    _dat_luong(client, admin, "don_mua_hang", _so_do(uid))
    d = _don(client, admin)
    _dm(client, admin, d, "submit")
    assert _dm(client, admin, d, "cancel", reason="thôi").status_code == 409  # rút lại trước đã
    r = client.post(f"/api/duyet/documents/don_mua_hang/{d['id']}/withdraw", headers=admin)
    assert r.status_code < 300, r.text
    assert _dm(client, admin, d, "cancel", reason="thôi").status_code == 200
    with SessionLocal() as db:
        assert not db.scalars(select(DuyetViec).where(DuyetViec.trang_thai == "pending")).all()
        assert db.get(PurchaseRequest, d["id"]).status == "cancelled"


def test_don_mua_gui_hong_thi_khong_doi_gi(client, admin, sep):
    """Bước không tìm được người: không cho gửi, đơn và cọc giữ nguyên."""
    uid, _h_ = sep
    _dat_luong(client, admin, "don_mua_hang", _so_do(uid))
    from app.models.user import User

    with SessionLocal() as db:
        db.get(User, uid).is_active = False
        db.commit()
    d = _don(client, admin)
    assert _dm(client, admin, d, "submit", deposit_expected=500).status_code == 422
    r = client.get(f"/api/purchase-requests/{d['id']}", headers=admin).json()
    assert (r["status"], r["deposit_expected"]) == ("draft", 0)


# --- Không còn đường nào khác đổi trạng thái duyệt ----------------------------------------------------

_HAM_GHI = {"ghi_trinh_duyet", "ghi_quyet_duyet", "ghi_tra_ve_nhap", "ghi_gui_duyet", "ghi_duyet", "ghi_tra_lai",
            "ghi_rut_ve_nhap"}
_TRANG_THAI = {"STATUS_PENDING_APPROVAL", "STATUS_APPROVED", "PR_PENDING", "PR_APPROVED", "PR_REJECTED"}


def _ham(tep: Path):
    for n in ast.walk(ast.parse(tep.read_text(encoding="utf-8"))):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield n


def _ten(n) -> set[str]:
    return {x.id for x in ast.walk(n) if isinstance(x, ast.Name)}


def test_chi_loai_duyet_goi_ham_ghi_trang_thai():
    goi = {p.name for p in APP.rglob("*.py") for x in ast.walk(ast.parse(p.read_text(encoding="utf-8")))
           if isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr in _HAM_GHI
           and "loai" not in p.parent.parts}
    assert goi == set()


@pytest.mark.parametrize("tep", ["services/quotation_service.py", "services/purchase_service.py",
                                 "routers/quotations.py", "routers/purchases.py"])
def test_chi_ham_ghi_gan_trang_thai_duyet(tep):
    """Gán `status =` hay `_dat_trang_thai(.., PR_*)` sang trạng thái duyệt chỉ nằm trong các hàm ghi."""
    sai = []
    for f in _ham(APP / tep):
        for x in ast.walk(f):
            gan = isinstance(x, ast.Assign) and any(isinstance(t, ast.Attribute) and t.attr == "status"
                                                    for t in x.targets) and _ten(x.value) & _TRANG_THAI
            goi = isinstance(x, ast.Call) and getattr(x.func, "attr", "") == "_dat_trang_thai" \
                and any(_ten(a) & _TRANG_THAI for a in x.args)
            if (gan or goi) and f.name not in _HAM_GHI:
                sai.append(f"{f.name}:{x.lineno}")
    assert sai == []


def test_ten_cho_gia_tri_truoc_va_sau_khi_sua(client, admin):
    """Phần đã sửa giữa hai vòng nói bằng tên, kể cả giá trị không có trong sơ đồ."""
    from app.services.duyet.che import che_so_do

    a, b = _supplier(client, admin, "NCC cũ"), _supplier(client, admin, "NCC mới")
    sua = [{"field": "ncc", "from": str(a["id"]), "to": str(b["id"])}, {"field": "coc", "from": 0, "to": 5}]
    with SessionLocal() as db:
        ten = che_so_do(db, dang_ky.lay("don_mua_hang"), {"nodes": []}, set(), {}, lambda _i: None, sua=sua)
    assert ten["names"] == {f"ncc:{a['id']}": "NCC cũ", f"ncc:{b['id']}": "NCC mới"}


# --- Đọc theo lô, công nợ theo id, một tin, giấu lãi --------------------------------------------------

def _dem_cau(ham) -> int:
    n = []

    def dem(*_a):
        n.append(1)

    event.listen(engine, "before_cursor_execute", dem)
    try:
        ham()
    finally:
        event.remove(engine, "before_cursor_execute", dem)
    return len(n)


@pytest.mark.parametrize("khoa,tao", [("bao_gia", _bg), ("don_mua_hang", _don)])
def test_doc_nhieu_so_cau_khong_theo_so_dong(client, admin, khoa, tao):
    ids = [tao(client, admin)["id"] for _ in range(4)]
    loai = dang_ky.lay(khoa)
    with SessionLocal() as db:
        mot = _dem_cau(lambda: loai.doc_nhieu(db, ids[:1]))
    with SessionLocal() as db:
        ra = {}
        bon = _dem_cau(lambda: ra.update(loai.doc_nhieu(db, ids)))
    assert bon == mot <= 6
    with SessionLocal() as db:
        du = {i: loai.doc(db, loai.doc_dong(db, i)) for i in ids}
    cot = ("so", "doi_tac", "so_tien", "phong_id", "dung_ten_id", "nguoi_lap_id")
    assert {i: [getattr(b, c) for c in cot] for i, b in ra.items()} == \
           {i: [getattr(b, c) for c in cot] for i, b in du.items()}


@pytest.mark.parametrize("duong,tao,gui", [
    ("/api/quotations?size=100", _bg, lambda c, h, x: _tr(c, h, x, "pending_approval")),
    ("/api/purchase-requests?size=100", _don, lambda c, h, x: _dm(c, h, x, "submit")),
])
def test_danh_sach_khong_doc_luong_theo_tung_dong(client, admin, duong, tao, gui):
    dung_lai_luong()

    def them(n):
        for _ in range(n):
            assert gui(client, admin, tao(client, admin)).status_code == 200

    def doc():
        r = client.get(duong, headers=admin)
        assert r.status_code == 200, r.text

    them(5)
    doc()  # lần đầu nạp bộ đệm quyền
    nam = _dem_cau(doc)
    them(45)
    assert _dem_cau(doc) == nam


@pytest.mark.parametrize("khoa,tao", [("bao_gia", _bg), ("don_mua_hang", _don)])
def test_chung_tu_mau_de_thu_luong(client, admin, khoa, tao):
    cu, moi = tao(client, admin), tao(client, admin)
    r = client.get(f"/api/duyet/types/{khoa}/sampleDocuments?limit=5", headers=admin)
    assert r.status_code == 200, r.text
    mau = r.json()
    assert [m["id"] for m in mau[:2]] == [str(moi["id"]), str(cu["id"])]
    assert mau[0]["number"] == moi["code"] and mau[0]["createdByName"] and mau[0]["createdAt"]
    assert mau[0]["values"]["tong"] > 0


def test_vuot_han_muc_tinh_dung_mot_nha_cung_cap(client, admin):
    from app.models.purchase import Supplier
    from app.services.duyet.loai.don_mua_hang import _vuot_han_muc

    ids = []
    for ten in ("NCC Nợ Một", "NCC Nợ Một Hai"):
        d = _create_purchase_request(client, admin, _supplier(client, admin, ten)["id"])
        _dm(client, admin, d, "submit")
        _dm(client, admin, d, "approve")
        _ve_hang(client, admin, d["id"])
        ids.append(d["supplier_id"])
    with SessionLocal() as db:
        ncc = db.get(Supplier, ids[0])
        ncc.credit_limit = 2_599_999
        assert _vuot_han_muc(db, ncc) is True
        ncc.credit_limit = 2_600_000
        assert _vuot_han_muc(db, ncc) is False


@pytest.mark.parametrize("khoa,tao,gui", [
    ("bao_gia", _bg, lambda c, h, q: _tr(c, h, q, "pending_approval")),
    ("don_mua_hang", _don, lambda c, h, d: _dm(c, h, d, "submit")),
])
@pytest.mark.parametrize("quyet,than", [("approve", {}), ("reject", {"reason": "sửa lại"})])
def test_nguoi_lap_nhan_dung_mot_tin_ket_qua(client, admin, sep, khoa, tao, gui, quyet, than):
    uid, h = sep
    _dat_luong(client, admin, khoa, _so_do(uid))
    x = tao(client, admin)
    assert gui(client, admin, x).status_code == 200
    with SessionLocal() as db:
        truoc = db.scalar(select(func.count()).select_from(ModuleNotification))
    r = client.post(f"/api/duyet/tasks/{_viec(client, h)}/{quyet}", json=than, headers=h)
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        moi = db.scalars(select(ModuleNotification).order_by(ModuleNotification.id).offset(truoc)).all()
        assert [n.channel for n in moi] == ["duyet"], [(n.channel, n.event_type) for n in moi]


def test_dong_don_mua_chi_doc_danh_muc_don_vi_mot_lan(client, admin):
    ids = [_don(client, admin)["id"] for _ in range(3)]
    loai = dang_ky.lay("don_mua_hang")
    with SessionLocal() as db:
        db.info["chi_doc"] = True  # như một lượt GET (Công việc, Hộp thư)
        don = [db.get(PurchaseRequest, i) for i in ids]
        for d in don:
            assert d.lines  # nạp dòng trước, chỉ đếm phần tra đơn vị
        assert _dem_cau(lambda: [loai.dong(db, d) for d in don]) == 1


def test_bao_gia_thuong_mai_khong_co_quyen_gia_von_thi_khong_thay_lai(client, admin):
    # Người duyệt có ô Xem báo giá in ấn (thấy lãi ở in ấn), không có ô giá vốn của hàng thương mại.
    # Người KHÔNG có ô Xem nào thì từ D3 không thấy lãi (test_nguoi_giu_viec), kể cả báo giá in ấn.
    uid = tao_nguoi("sep_in", {"bao_gia": {"can_read": True, "scope": "own"}})
    h = dang_nhap(client, "sep_in")
    _dat_luong(client, admin, "bao_gia",
               _so_do(uid, dieu_kien={"field": "lai_tren_von", "op": "lt", "value": 999}))
    q = _bg(client, admin)
    _tr(client, admin, q, "pending_approval")
    viec = _viec(client, h)

    def xem():
        tom = client.get(f"/api/duyet/tasks/{viec}", headers=h).json()["summary"]
        duong = client.get(f"/api/duyet/documents/bao_gia/{q['id']}/road", headers=h).json()
        return ([f["label"] for f in tom["facts"]], {t["name"] for t in duong["fieldInfo"]},
                duong["rounds"][0]["route"]["values"])

    su_that, truong, gia_tri = xem()  # báo giá in ấn: như màn hiện nay
    assert "Lãi trên giá vốn" in su_that and "lai_tren_von" in truong and "lai_tren_von" in gia_tri
    with SessionLocal() as db:
        db.get(Quote, q["id"]).loai = "thuong_mai"
        db.commit()
    su_that, truong, gia_tri = xem()
    assert "Lãi trên giá vốn" not in su_that and "Đặc thù" not in su_that
    assert not {"lai_tren_von", "duoi_von"} & truong and "lai_tren_von" not in gia_tri
    # Cấp ô Xem giá vốn (đúng ô của báo giá này theo bản cài): thấy lại đủ.
    with SessionLocal() as db:
        vai = db.get(User, uid).role_id
        RoleRepository(db).set_permission(role_id=vai, module_key=module_cua_bao_gia_id(db, q["id"]),
                                          can_read=True, scope="own", can_view_cost=True)
    _su_that, truong, gia_tri = xem()  # tóm tắt không có dòng lãi vì báo giá thử không có giá nhập bình quân
    assert "lai_tren_von" in truong and "lai_tren_von" in gia_tri
