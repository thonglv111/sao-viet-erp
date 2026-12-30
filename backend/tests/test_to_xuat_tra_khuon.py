"""Tổ yêu cầu xuất và trả khuôn (Task 11, kế hoạch bốn loại khuôn, 12/12/2026).

Khuôn đã nhập kho thì ra bàn bằng yêu cầu XUẤT của tổ, về lại bằng yêu cầu NHẬP. Khuôn chưa từng nhập
kho vẫn đi đường cũ (tích Đã nhận, Đã trả). Cột riêng `stock_requests.khuon_cong_viec_id`.
"""
from __future__ import annotations

import pytest

from app.db import SessionLocal
from app.models.khuon_be import KhuonBe
from app.models.stock_lot import StockLot
from app.models.stock_request import REQ_REJECTED, StockRequest
from app.services.khuon_kho import dang_o_kho, dang_o_to
from app.services.san_xuat import thuc_thi
from tests.test_kho_de_nghi import _admin, _login, _setup
from tests.test_kho_khuon import _kho, _lo_khuon
from tests.test_san_xuat_thuc_thi import (  # noqa: F401  (fixture dùng lại qua tên)
    _emp,
    _mot_cv,
    admin,
    customer,
    db,
    lsx_svc,
    orders,
)


def _khuon_moi(ma: str, loai: str = "khuon_be") -> int:
    with SessionLocal() as s:
        k = KhuonBe(ma=ma, ten=f"Khuôn {ma}", loai=loai, dai_cm=10, rong_cm=20)
        s.add(k)
        s.commit()
        return k.id


def _anh(k_id: int, ma: str, loai: str = "khuon_be") -> dict:
    return {"id": k_id, "ma": ma, "ten": f"Khuôn {ma}", "loai": loai, "dai_cm": 10.0, "rong_cm": 20.0}


def _viec(db, orders, lsx_svc, admin, customer, ma_to: str, khuons: list[dict]):
    to, cv = _mot_cv(db, orders, lsx_svc, admin, customer, ma=ma_to)
    cv.khuon_json = khuons
    db.commit()
    thuc_thi.phan_cong(db, user=admin, cong_viec_id=cv.id, employee_id=_emp(db, to, f"NV-{ma_to}").id)
    return cv


def _xin_xuat(client, cv_id: int, *, mong=201):
    r = client.post(f"/api/san-xuat/work-items/{cv_id}/khuon/yeu-cau-xuat", headers=_admin(client))
    assert r.status_code == mong, r.text
    return r.json()


def _req_cua(cv_id: int, loai: str | None = None) -> list[StockRequest]:
    with SessionLocal() as s:
        q = s.query(StockRequest).filter(StockRequest.khuon_cong_viec_id == cv_id)
        if loai:
            q = q.filter(StockRequest.loai == loai)
        rows = q.order_by(StockRequest.id).all()
        for r in rows:
            r.lines  # nạp dòng
        s.expunge_all()
        return rows


def _phieu(client, kho_id: int, req_id: int, *, lot_id: int | None = None, vi_tri: str | None = None, mong=201):
    with SessionLocal() as s:
        req = s.get(StockRequest, req_id)
        dongs = []
        for ln in req.lines:
            d = {"request_line_id": ln.id, "so_luong": 1}
            if lot_id:
                d["lot_id"] = lot_id
            if vi_tri:
                d["vi_tri"] = vi_tri
            dongs.append(d)
    r = client.post("/api/kho/phieu", headers=_login(client, "t_thukho"),
                    json={"request_id": req_id, "kho_id": kho_id, "lines": dongs})
    assert r.status_code == mong, r.text
    return r.json()


def _ghi_so(client, vid: int, *, mong=200):
    r = client.post(f"/api/kho/phieu/{vid}/ghi-so", headers=_login(client, "t_thukho"))
    assert r.status_code == mong, r.text
    return r


def _lot_id(k: int) -> int:
    with SessionLocal() as s:
        return s.query(StockLot).filter(StockLot.hang_loai == "khuon", StockLot.hang_id == k).order_by(StockLot.id).first().id


def test_xuat_du_tu_nhan_bat_dau_tra_nhap_lai_dung_kho(client, db, orders, lsx_svc, admin, customer):
    kho, _ = _setup(client)
    k = _khuon_moi("KB-X001")
    _lo_khuon(k, kho, "Kệ A1")
    cv = _viec(db, orders, lsx_svc, admin, customer, "TO-XT-1", [_anh(k, "KB-X001")])
    # Còn trong kho: nút Đã nhận bị chặn, bảo đi xin xuất.
    with pytest.raises(ValueError, match="KB-X001 đang ở .* bấm Yêu cầu xuất khuôn"):
        thuc_thi.nhan_khuon(db, user=admin, cong_viec_id=cv.id)

    ra = _xin_xuat(client, cv.id)
    assert len(ra["yeu_cau"]) == 1
    r_xuat = _req_cua(cv.id, "XUAT")
    assert len(r_xuat) == 1 and r_xuat[0].kho_id == kho
    # Không dùng hai cột đang đếm vật tư và thành phẩm.
    assert r_xuat[0].vat_tu_tra_cong_viec_id is None and r_xuat[0].san_xuat_cong_viec_id is None
    # Đang có yêu cầu mở: không tạo thêm.
    assert "đang chờ kho" in _xin_xuat(client, cv.id, mong=400)["detail"]

    _ghi_so(client, _phieu(client, kho, r_xuat[0].id, lot_id=_lot_id(k))["id"])
    db.expire_all()
    cv = db.get(type(cv), cv.id)
    assert cv.khuon_nhan_luc is not None               # kho xuất đủ ⇒ tự ghi đã nhận
    assert thuc_thi.bat_dau(db, user=admin, cong_viec_id=cv.id)["trang_thai"]
    with SessionLocal() as s:
        assert dang_o_kho(s, [k]) == {}

    thuc_thi.tra_khuon(db, user=admin, cong_viec_id=cv.id)
    r_nhap = _req_cua(cv.id, "NHAP")
    assert len(r_nhap) == 1 and r_nhap[0].kho_id == kho
    assert "Vị trí cũ Kệ A1" in (r_nhap[0].lines[0].ghi_chu or "")
    # Trả một lần.
    with pytest.raises(ValueError, match="đã trả rồi"):
        thuc_thi.tra_khuon(db, user=admin, cong_viec_id=cv.id)

    _ghi_so(client, _phieu(client, kho, r_nhap[0].id, vi_tri="Kệ A1")["id"])
    with SessionLocal() as s:
        assert dang_o_kho(s, [k])[k]["kho_id"] == kho


def test_khuon_o_hai_kho_hai_yeu_cau_xuat_mot_trong_hai_chua_mo_cong(client, db, orders, lsx_svc, admin, customer):
    kho, _ = _setup(client)
    kho2 = _kho("Kho khuôn phụ")
    a, b = _khuon_moi("KB-X011"), _khuon_moi("KE-X012", "khuon_ep")
    _lo_khuon(a, kho)
    _lo_khuon(b, kho2)
    cv = _viec(db, orders, lsx_svc, admin, customer, "TO-XT-2", [_anh(a, "KB-X011"), _anh(b, "KE-X012", "khuon_ep")])
    assert len(_xin_xuat(client, cv.id)["yeu_cau"]) == 2
    reqs = {r.kho_id: r for r in _req_cua(cv.id, "XUAT")}
    assert set(reqs) == {kho, kho2}

    _ghi_so(client, _phieu(client, kho, reqs[kho].id, lot_id=_lot_id(a))["id"])
    db.expire_all()
    assert db.get(type(cv), cv.id).khuon_nhan_luc is None        # còn một khuôn trong kho
    _ghi_so(client, _phieu(client, kho2, reqs[kho2].id, lot_id=_lot_id(b))["id"])
    db.expire_all()
    assert db.get(type(cv), cv.id).khuon_nhan_luc is not None


def test_kho_tu_choi_thi_yeu_cau_lai_duoc(client, db, orders, lsx_svc, admin, customer):
    kho, _ = _setup(client)
    k = _khuon_moi("KB-X021")
    _lo_khuon(k, kho)
    cv = _viec(db, orders, lsx_svc, admin, customer, "TO-XT-3", [_anh(k, "KB-X021")])
    _xin_xuat(client, cv.id)
    with SessionLocal() as s:
        s.query(StockRequest).filter(StockRequest.khuon_cong_viec_id == cv.id).one().trang_thai = REQ_REJECTED
        s.commit()
    assert len(_xin_xuat(client, cv.id)["yeu_cau"]) == 1


def test_hai_to_xin_cung_khuon_to_sau_ghi_so_bi_chan(client, db, orders, lsx_svc, admin, customer):
    kho, _ = _setup(client)
    k = _khuon_moi("KB-X031")
    _lo_khuon(k, kho)
    cv1 = _viec(db, orders, lsx_svc, admin, customer, "TO-XT-4", [_anh(k, "KB-X031")])
    cv2 = _viec(db, orders, lsx_svc, admin, customer, "TO-XT-5", [_anh(k, "KB-X031")])
    _xin_xuat(client, cv1.id)
    _xin_xuat(client, cv2.id)                                   # khuôn còn trong kho: xin được
    p1 = _phieu(client, kho, _req_cua(cv1.id, "XUAT")[0].id, lot_id=_lot_id(k))
    p2 = _phieu(client, kho, _req_cua(cv2.id, "XUAT")[0].id, lot_id=_lot_id(k))
    _ghi_so(client, p1["id"])
    assert _ghi_so(client, p2["id"], mong=400).json()["detail"]
    with SessionLocal() as s:
        assert dang_o_to(s, [k]).get(k)                          # khuôn đang ở tổ của việc thứ nhất
    assert "đang chờ kho" in _xin_xuat(client, cv2.id, mong=400)["detail"]
    # Tổ thứ ba xin khi khuôn đang ở tổ khác: thông báo gọi tên tổ đang giữ.
    cv3 = _viec(db, orders, lsx_svc, admin, customer, "TO-XT-9", [_anh(k, "KB-X031")])
    ten_to = dang_o_to(SessionLocal(), [k])[k]
    r = _xin_xuat(client, cv3.id, mong=400)
    assert f"KB-X031 đang ở {ten_to}" in r["detail"]


def test_khuon_chua_tung_nhap_kho_di_duong_cu(client, db, orders, lsx_svc, admin, customer):
    _setup(client)
    k = _khuon_moi("KB-X041")
    cv = _viec(db, orders, lsx_svc, admin, customer, "TO-XT-6", [_anh(k, "KB-X041")])
    thuc_thi.nhan_khuon(db, user=admin, cong_viec_id=cv.id)
    assert thuc_thi.bat_dau(db, user=admin, cong_viec_id=cv.id)["trang_thai"]
    thuc_thi.tra_khuon(db, user=admin, cong_viec_id=cv.id)
    assert _req_cua(cv.id) == []                                 # không sinh yêu cầu kho nào
    db.expire_all()
    assert db.get(type(cv), cv.id).khuon_tra_luc is not None
    _xin_xuat(client, cv.id, mong=400)                          # đã nhận rồi: không xin xuất nữa


def test_thu_hoi_lenh_huy_yeu_cau_xuat_dang_mo(client, db, orders, lsx_svc, admin, customer):
    from app.services.san_xuat.vat_tu_tu_lap import huy_khi_thu_hoi

    kho, _ = _setup(client)
    k = _khuon_moi("KB-X051")
    _lo_khuon(k, kho)
    cv = _viec(db, orders, lsx_svc, admin, customer, "TO-XT-7", [_anh(k, "KB-X051")])
    _xin_xuat(client, cv.id)
    huy = huy_khi_thu_hoi(db, goi_id=cv.goi_id, actor_id=admin.id)
    db.commit()
    assert len(huy) == 1
    with SessionLocal() as s:
        assert s.query(StockRequest).filter(StockRequest.khuon_cong_viec_id == cv.id).one().trang_thai == "cancelled"


def test_api_viec_tra_dang_o_va_yeu_cau_dang_mo(client, db, orders, lsx_svc, admin, customer):
    from app.services.san_xuat import board

    kho, _ = _setup(client)
    k = _khuon_moi("KB-X061")
    _lo_khuon(k, kho, "Kệ Z9")
    cv = _viec(db, orders, lsx_svc, admin, customer, "TO-XT-8", [_anh(k, "KB-X061")])
    from app.services.san_xuat.khuon_xuat_tra import lam_giau

    item = lam_giau(db, cv, board._item_dict(cv, {}, {}, {}, {}))
    assert item["khuons"][0]["dang_o"].endswith("Kệ Z9") and item["khuon_yeu_cau"] is None
    _xin_xuat(client, cv.id)
    db.expire_all()
    item = lam_giau(db, cv, board._item_dict(cv, {}, {}, {}, {}))
    assert item["khuon_yeu_cau"]["loai"] == "XUAT"


def _nguoi_dang_nhap(db, username: str, dept=None, viec=()):
    """Tài khoản đăng nhập được; có `dept` thì bật `viec` trên dòng tổ đó cho vai của họ."""
    from app.repositories.user_repo import UserRepository
    from app.security import hash_password
    from tests.quyen_to_fixtures import cap_quyen_to
    from tests.test_kho_de_nghi import PW

    u = UserRepository(db).create(username=username, name=username, password_hash=hash_password(PW))
    if dept is not None:
        cap_quyen_to(db, u, dept, viec=viec)
    db.commit()
    return u


def test_tra_khuon_nguoi_chi_co_quyen_kho_tra_duoc_nguoi_khong_co_gi_bi_chan(
        client, db, orders, lsx_svc, admin, customer):
    from app.models.department import Department

    kho, _ = _setup(client)
    k = _khuon_moi("KB-X071")
    _lo_khuon(k, kho, "Kệ B2")
    cv = _viec(db, orders, lsx_svc, admin, customer, "TO-XT-9", [_anh(k, "KB-X071")])
    to = db.get(Department, cv.department_id)
    _nguoi_dang_nhap(db, "chi-kho", to, viec=("warehouse",))
    _nguoi_dang_nhap(db, "khong-co-gi")
    _ghi_so(client, _phieu(client, kho, _xin_xuat(client, cv.id)["yeu_cau"][0]["id"], lot_id=_lot_id(k))["id"])

    from app.services.san_xuat import board
    from app.services.san_xuat.khuon_xuat_tra import lam_giau

    db.expire_all()
    # Khuôn kho đã xuất: trả đòi quyền Kho, màn phải biết để bày nút cho đúng người.
    assert lam_giau(db, db.get(type(cv), cv.id), board._item_dict(cv, {}, {}, {}, {}))["khuon_tra_can_kho"] is True

    url = f"/api/san-xuat/work-items/{cv.id}/tra-khuon"
    assert client.post(url, headers=_login(client, "khong-co-gi")).status_code == 403
    r = client.post(url, headers=_login(client, "chi-kho"))
    assert r.status_code == 200, r.text
    assert len(_req_cua(cv.id, "NHAP")) == 1


def test_tra_khuon_nhap_lai_mang_gia_von_cua_lo_da_xuat(client, db, orders, lsx_svc, admin, customer):
    """Phiếu xuất không ghi giá trên dòng, giá vốn nằm ở lô: yêu cầu NHẬP trả khuôn phải lấy từ lô,
    và lô mới sau khi nhập lại cũng mang đúng giá (tồn Kho khuôn không tụt về 0 đ)."""
    kho, _ = _setup(client)
    k = _khuon_moi("KB-G001")
    lo = _lo_khuon(k, kho, "Kệ A1")
    with SessionLocal() as s:
        s.get(StockLot, lo).don_gia_nhap = 1_500_000
        s.commit()
    cv = _viec(db, orders, lsx_svc, admin, customer, "TO-GV-1", [_anh(k, "KB-G001")])
    _xin_xuat(client, cv.id)
    r_xuat = _req_cua(cv.id, "XUAT")[0]
    _ghi_so(client, _phieu(client, kho, r_xuat.id, lot_id=lo)["id"])
    db.expire_all()
    cv = db.get(type(cv), cv.id)
    thuc_thi.bat_dau(db, user=admin, cong_viec_id=cv.id)
    thuc_thi.tra_khuon(db, user=admin, cong_viec_id=cv.id)
    r_nhap = _req_cua(cv.id, "NHAP")[0]
    assert r_nhap.lines[0].don_gia == 1_500_000
    _ghi_so(client, _phieu(client, kho, r_nhap.id, vi_tri="Kệ A1")["id"])
    with SessionLocal() as s:
        moi = (s.query(StockLot).filter(StockLot.hang_loai == "khuon", StockLot.hang_id == k,
                                        StockLot.sl_con_lai > 0).one())
        assert moi.don_gia_nhap == 1_500_000
