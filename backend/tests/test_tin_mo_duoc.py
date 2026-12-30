"""Một việc kho một dòng tin; tin chỉ kèm đích mở khi người đọc mở được màn đó."""
from types import SimpleNamespace

from sqlalchemy import select

from app.db import SessionLocal
from app.models.role import SCOPE_ALL, SCOPE_OWN
from app.models.user import User
from app.repositories.module_notification_repo import ModuleNotificationRepository  # noqa: F401
from app.services.stock_request_service import StockRequestService
from app.services.thong_bao_man import bao

from .duyet.luong_nhan_su import dat_luong
from .test_quotation_approval import _h, _role_token, _seed_ptg, _token
from .thong_bao_helpers import dang_nhap, tao_nguoi, tom_tat


def _kho_xong(user_id: int, ma: str) -> None:
    db = SessionLocal()
    try:
        svc = StockRequestService(SimpleNamespace(db=db), None, None, None)
        svc._notif_nguoi_tao(SimpleNamespace(id=999_999, ma=ma, nguoi_tao_id=user_id),
                             loai="kho_hoan_tat", tieu_de="Yêu cầu đã hoàn tất")
    finally:
        db.close()


def _bao(**kw) -> None:
    db = SessionLocal()
    try:
        bao(db, actor_id=None, **kw)
    finally:
        db.close()


def _nhin(client, h):
    hop = client.get("/api/hop-thu", headers=h).json()["items"]
    chuong = client.get("/api/module-notifications/chuong", headers=h).json()
    return hop, chuong, client.get("/api/hop-thu/dem", headers=h).json()


def test_mot_lan_kho_lam_xong_la_mot_dong(client):
    co = tao_nguoi("xin_co_kho", {"kho": dict(can_read=True, scope=SCOPE_OWN)})
    khong = tao_nguoi("xin_khong_kho", {"khach_hang": dict(can_read=True, scope=SCOPE_OWN)})
    for uid, ten, mo in ((co, "xin_co_kho", True), (khong, "xin_khong_kho", False)):
        h = dang_nhap(client, ten)
        _kho_xong(uid, "YC-0001")
        hop, chuong, dem = _nhin(client, h)
        assert [(d["title"], d["sub"]) for d in hop] == [("Yêu cầu đã hoàn tất", "YC-0001")]
        assert [(d["cau"], d["chi_tiet"]) for d in chuong["dong"]] == [("Yêu cầu đã hoàn tất", "YC-0001")]
        assert (dem["total"], chuong["chua_xem"]) == (1, 1)
        # Chấm đỏ mục Kho vẫn bật cho người mở được màn đó.
        if mo:
            assert "kho" in tom_tat(client, h)
        assert (hop[0]["target"]["kenh"] == "kho") is mo
        assert (chuong["dong"][0]["dich"]["kenh"] == "kho") is mo
        if not mo:
            assert hop[0]["target"] == {"kenh": None, "params": {}}


def test_tin_dich_danh_khong_mo_duoc_man_thi_khong_co_dich(client):
    khong = tao_nguoi("khong_don", {"khach_hang": dict(can_read=True, scope=SCOPE_OWN)})
    co = tao_nguoi("co_don", {"don_hang_ban": dict(can_read=True, scope=SCOPE_OWN)})
    for uid, ten, kenh in ((khong, "khong_don", None), (co, "co_don", "don_hang_ban")):
        _bao(kenh="don_hang_ban", loai="don_cho_coc", nguoi_nhan=uid, ma="DH-1")
        hop, chuong, _ = _nhin(client, dang_nhap(client, ten))
        assert hop[0]["target"]["kenh"] == kenh
        assert chuong["dong"][0]["dich"]["kenh"] == kenh


def test_nguoi_chi_giu_viec_van_mo_duoc_chung_tu_duyet(client):
    _token(client)
    sales = _role_token("sale_mo", "NV Sales")
    giu = tao_nguoi("giu_khong_o_xem", {"khach_hang": dict(can_read=True, scope=SCOPE_ALL)})
    ngoai = tao_nguoi("ngoai_khong_o_xem", {"khach_hang": dict(can_read=True, scope=SCOPE_ALL)})
    db = SessionLocal()
    try:
        vai = db.scalar(select(User.role_id).where(User.id == giu))
        dat_luong(db, "bao_gia", [{"kind": "role", "role": str(vai)}])
        db.commit()
    finally:
        db.close()
    q = client.post("/api/quotations", json={"phieu_tinh_gia_id": _seed_ptg(gia_von_tp=1_000_000, cua=sales)},
                    headers=_h(sales)).json()
    r = client.post(f"/api/quotations/{q['id']}/transition",
                    json={"to_status": "pending_approval"}, headers=_h(sales))
    assert r.status_code == 200, r.text
    for uid, ten, dich in ((giu, "giu_khong_o_xem", {"openQuoteId": q["id"]}), (ngoai, "ngoai_khong_o_xem", None)):
        _bao(kenh="bao_gia", loai="bao_gia_quyet_dinh", nguoi_nhan=uid, ma=q["code"])
        hop, _, _ = _nhin(client, dang_nhap(client, ten))
        [tin] = [d for d in hop if d["kind"] == "notice"]
        assert tin["target"] == ({"kenh": "bao_gia", "params": dich} if dich else {"kenh": None, "params": {}})
