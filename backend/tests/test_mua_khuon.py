"""Yêu cầu mua khuôn từ lệnh (Task 9, kế hoạch bốn loại khuôn, 12/12/2026).

Người lập lệnh chọn khuôn cần làm mới rồi bấm "Yêu cầu mua khuôn": một giao dịch đẻ mã khuôn, gắn vào bước,
lập MỘT yêu cầu mua Cho lệnh SX. Lệnh Chờ khuôn tới khi khuôn về kho. Huỷ yêu cầu giữa chừng thì khuôn
ngừng dùng và lệnh không kẹt Chờ khuôn.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.db import SessionLocal
from app.models.cong_doan import CongDoan
from app.models.khuon_be import KhuonBe
from app.models.lsx import TT_CHO_BO_SUNG, TT_DA_PHAT_HANH, TT_SAN_SANG, Lsx, LsxCongDoan
from app.models.notification import Notification
from app.models.purchase import DepartmentPurchaseRequest, DepartmentPurchaseRequestLine, Supplier
from app.models.stock_lot import StockLot
from app.models.stock_request import StockRequest
from tests.test_kho_de_nghi import _login, _setup
from tests.test_ke_hoach_vat_tu import _admin_token
from tests.test_lsx_service import (  # noqa: F401 — fixture + hàm dựng lệnh dùng lại
    _don_da_chuyen_sx,
    _gan_dao_cho_buoc_can,
    _ptg_2_san_pham,
    admin,
    customer,
    db,
    lsx_svc,
    orders,
)
from tests.test_purchases_api import _h_duyet, _request_payload, _vai_dung_mot_man

NGAY_CAN = (date.today() + timedelta(days=20)).isoformat()


def _h():
    return {"Authorization": f"Bearer {_admin_token()}"}


def _lenh_hai_buoc(db, orders, lsx_svc, admin, customer):
    """Một lệnh có HAI bước cần khuôn (bế/FIM ở bước 0, ép kim ở bước 1), hết mọi thiếu khác."""
    ptg = _ptg_2_san_pham(db)
    d = _don_da_chuyen_sx(db, orders, admin, customer, ptg)
    ids = [r["order_line_id"] for r in lsx_svc.preview(d.id)["lines"]]
    hop = lsx_svc.tao(order_id=d.id, order_line_ids=ids, actor=admin)[0]
    _gan_dao_cho_buoc_can(db, hop)
    hop = lsx_svc.get(hop.id)
    buocs = sorted(hop.cong_doans, key=lambda c: c.thu_tu)
    assert len(buocs) >= 2
    for i, b in enumerate(buocs):
        cd = db.get(CongDoan, b.cong_doan_id)
        cd.requires_tooling = i < 2
        cd.tooling_types = (["khuon_be", "fim"], ["khuon_ep"])[i] if i < 2 else []
        b.dat_khuons([])
    buocs[0].khuon_du_kien = [{"nguon": "lam_moi", "khuon_be_id": None, "loai": "khuon_be",
                               "dai_cm": 30, "rong_cm": 20},
                              {"nguon": "lam_moi", "khuon_be_id": None, "loai": "fim",
                               "dai_cm": None, "rong_cm": None}]
    buocs[1].khuon_du_kien = [{"nguon": "lam_moi", "khuon_be_id": None, "loai": "khuon_ep",
                               "dai_cm": None, "rong_cm": None}]
    db.commit()
    hop = lsx_svc.get(hop.id)
    hop.nguoi_phu_trach_id = admin.id
    db.commit()
    assert lsx_svc.thieu_cua(hop) == ["thieu_khuon"], lsx_svc.thieu_cua(hop)
    return lsx_svc.get(hop.id), [b.id for b in sorted(hop.cong_doans, key=lambda c: c.thu_tu)][:2]


def _ncc_khuon(ten="NCC làm khuôn", lam_khuon=True) -> int:
    with SessionLocal() as s:
        sp = Supplier(name=ten, status="active", lam_khuon=lam_khuon)
        s.add(sp)
        s.commit()
        return sp.id


def _body(buoc_ids, *, du_kien=True):
    b0, b1 = buoc_ids
    return {"ngay_can": NGAY_CAN, "ghi_chu": "Khuôn cho hộp",
            "khuons": [
                {"buoc_id": b0, "loai": "khuon_be", "ten": "Bế hộp bánh", "dai_cm": 30, "rong_cm": 20,
                 "du_kien_thu_tu": 0 if du_kien else None},
                {"buoc_id": b0, "loai": "fim", "ten": "FIM hộp bánh", "du_kien_thu_tu": 1 if du_kien else None},
                {"buoc_id": b1, "loai": "khuon_ep", "ten": "Ép logo", "du_kien_thu_tu": 0 if du_kien else None},
            ]}


def _yeu_cau(client, lsx_id, body, *, headers=None, mong=201):
    r = client.post(f"/api/lsx/{lsx_id}/khuon/yeu-cau-mua", json=body, headers=headers or _h())
    assert r.status_code == mong, r.text
    return r.json()


def _dem():
    with SessionLocal() as s:
        return (s.query(KhuonBe).count(), s.query(DepartmentPurchaseRequest).count())


def test_yeu_cau_ba_khuon_sinh_ma_gan_buoc_va_lenh_cho_khuon(client, db, orders, lsx_svc, admin, customer):
    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    _ncc_khuon()
    ra = _yeu_cau(client, lsx.id, _body(buocs))
    assert ra["ma"].startswith("YCMH-") and len(ra["khuons"]) == 3

    with SessionLocal() as s:
        ks = [s.get(KhuonBe, k["id"]) for k in ra["khuons"]]
        assert {k.loai for k in ks} == {"khuon_be", "fim", "khuon_ep"}
        assert all(k.khach_hang_id == customer.id and k.nguoi_phu_trach_id == admin.id
                   and k.lam_moi_lsx_id == lsx.id for k in ks)
        b0, b1 = (s.get(LsxCongDoan, i) for i in buocs)
        assert sorted(b0.khuon_ids) == sorted(k.id for k in ks if k.loai != "khuon_ep")
        assert b1.khuon_ids == [k.id for k in ks if k.loai == "khuon_ep"]
        assert [x["khuon_be_id"] for x in b0.khuon_du_kien] == b0.khuon_ids
        yc = s.query(DepartmentPurchaseRequest).filter_by(code=ra["ma"]).one()
        assert yc.loai_mua == "cho_lsx"
        assert [(ln.hang_loai, float(ln.quantity), ln.unit) for ln in yc.lines] == [("khuon", 1.0, "cái")] * 3
        assert sorted((n.hang_id, n.buoc_id) for n in yc.nguon_lenh) == sorted(
            (k.id, buocs[1] if k.loai == "khuon_ep" else buocs[0]) for k in ks)
        lenh = s.get(Lsx, lsx.id)
        assert lenh.trang_thai == TT_CHO_BO_SUNG
    chi_tiet = client.get(f"/api/lsx/{lsx.id}", headers=_h()).json()
    assert chi_tiet["cho_khuon"] is True and "cho_khuon" in chi_tiet["thieu"]
    assert sorted(chi_tiet["thieu_buoc"]["cho_khuon"]) == sorted(buocs)
    ds = client.get("/api/lsx", params={"order_id": lsx.order_id}, headers=_h()).json()["items"]
    assert [x["cho_khuon"] for x in ds if x["id"] == lsx.id] == [True]


def _lap_don_mua(client, ma_yc, ncc_id):
    """Đơn mua một nhà làm khuôn cho mọi dòng khuôn của yêu cầu, tới đợt giao đủ ba khuôn."""
    with SessionLocal() as s:
        yc = s.query(DepartmentPurchaseRequest).filter_by(code=ma_yc).one()
        dong = [(ln.id, ln.item_name, ln.hang_id) for ln in yc.lines]
        yc_id = yc.id
    p = _request_payload(ncc_id)
    p["source_request_ids"] = [yc_id]
    p["lines"] = [{"item_name": ten, "unit": "cái", "quantity": 1, "expected_unit_price": 1_500_000,
                   "hang_loai": "khuon", "hang_id": hid, "department_request_line_id": lid}
                  for lid, ten, hid in dong]
    r = client.post("/api/purchase-requests", json=p, headers=_h())
    assert r.status_code == 201, r.text
    pr = r.json()
    for buoc, h in (("submit", _h()), ("approve", _h_duyet()), ("mark-purchased", _h())):
        rr = client.post(f"/api/purchase-requests/{pr['id']}/{buoc}", headers=h)
        assert rr.status_code == 200, rr.text
    return pr


def _giao(client, pr, so_dong=3):
    r = client.post(f"/api/purchase-requests/{pr['id']}/deliveries", headers=_h(), json={
        "delivery_date": date.today().isoformat(),
        "lines": [{"purchase_request_line_id": ln["id"], "quantity": 1} for ln in pr["lines"][:so_dong]]})
    assert r.status_code == 200, r.text
    return r.json()["deliveries"][-1]


def _ghi_so_dong(client, kho_id, dot_id, thu_tu_dong: list[int]):
    """Thủ kho lập phiếu nhập cho vài dòng của yêu cầu nhập của đợt rồi ghi sổ."""
    with SessionLocal() as s:
        req = s.query(StockRequest).filter(StockRequest.purchase_delivery_id == dot_id).one()
        dong = [ln.id for ln in sorted(req.lines, key=lambda x: x.id)]
        rid = req.id
    kho = _login(client, "t_thukho")
    r = client.post("/api/kho/phieu", headers=kho, json={
        "request_id": rid, "kho_id": kho_id,
        "lines": [{"request_line_id": dong[i], "so_luong": 1, "vi_tri": f"Kệ K{i}"} for i in thu_tu_dong]})
    assert r.status_code == 201, r.text
    r2 = client.post(f"/api/kho/phieu/{r.json()['id']}/ghi-so", headers=kho)
    assert r2.status_code == 200, r2.text


def test_luong_tron_den_khi_khuon_ve_kho_lenh_san_sang_va_co_thong_bao(
        client, db, orders, lsx_svc, admin, customer):
    kho_id, _ = _setup(client)
    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    ncc = _ncc_khuon()
    ra = _yeu_cau(client, lsx.id, _body(buocs))
    pr = _lap_don_mua(client, ra["ma"], ncc)
    dot = _giao(client, pr)
    with SessionLocal() as s:
        req = s.query(StockRequest).filter(StockRequest.purchase_delivery_id == dot["id"]).one()
        assert len(req.lines) == 3 and {ln.hang_loai for ln in req.lines} == {"khuon"}

    _ghi_so_dong(client, kho_id, dot["id"], [0, 1])
    with SessionLocal() as s:
        assert s.get(Lsx, lsx.id).trang_thai == TT_CHO_BO_SUNG, "còn một khuôn chưa về"
    _ghi_so_dong(client, kho_id, dot["id"], [2])
    with SessionLocal() as s:
        assert s.get(Lsx, lsx.id).trang_thai == TT_SAN_SANG
        assert s.query(StockLot).filter(StockLot.hang_loai == "khuon").count() == 3
        tb = [n.tieu_de for n in s.query(Notification).filter(Notification.user_id == admin.id).all()]
    assert f"Khuôn của lệnh {lsx.ma} đã về kho." in tb
    assert f"Lệnh {lsx.ma} đã đủ khuôn, sẵn sàng." in tb


def test_nguoi_khong_co_quyen_tao_yeu_cau_mua_bi_403_khong_sinh_ma_khuon(client, db, orders, lsx_svc, admin, customer):
    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    _ncc_khuon()
    h = {"Authorization": "Bearer " + _vai_dung_mot_man("san_xuat", "lenh-khong-mua",
                                                          can_read=True, can_update=True)}
    truoc = _dem()
    _yeu_cau(client, lsx.id, _body(buocs), headers=h, mong=403)
    assert _dem() == truoc


def test_loi_giua_chung_khong_de_khuon_mo_coi(client, db, orders, lsx_svc, admin, customer):
    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)   # chưa có nhà làm khuôn nào
    truoc = _dem()
    r = _yeu_cau(client, lsx.id, _body(buocs), mong=400)
    assert "Nhà làm khuôn" in r["detail"]
    assert _dem() == truoc
    with SessionLocal() as s:
        assert [b.khuon_ids for b in map(lambda i: s.get(LsxCongDoan, i), buocs)] == [[], []]
        assert all(x["khuon_be_id"] is None for x in s.get(LsxCongDoan, buocs[0]).khuon_du_kien)


def test_bam_hai_lan_khong_sinh_hai_yeu_cau(client, db, orders, lsx_svc, admin, customer):
    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    _ncc_khuon()
    _yeu_cau(client, lsx.id, _body(buocs))
    sau_lan_1 = _dem()
    _yeu_cau(client, lsx.id, _body(buocs), mong=409)
    _yeu_cau(client, lsx.id, _body(buocs, du_kien=False), mong=409)
    assert _dem() == sau_lan_1


def test_lenh_da_phat_hanh_bi_chan(client, db, orders, lsx_svc, admin, customer):
    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    _ncc_khuon()
    with SessionLocal() as s:
        s.get(Lsx, lsx.id).trang_thai = TT_DA_PHAT_HANH
        s.commit()
    truoc = _dem()
    _yeu_cau(client, lsx.id, _body(buocs), mong=409)
    assert _dem() == truoc


def test_don_mua_khuon_phai_la_nha_lam_khuon(client, db, orders, lsx_svc, admin, customer):
    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    _ncc_khuon()
    ra = _yeu_cau(client, lsx.id, _body(buocs))
    nha_khac = _ncc_khuon("NCC giấy", lam_khuon=False)
    with SessionLocal() as s:
        yc = s.query(DepartmentPurchaseRequest).filter_by(code=ra["ma"]).one()
        dong = [(ln.id, ln.item_name, ln.hang_id) for ln in yc.lines]
        yc_id = yc.id
    p = _request_payload(nha_khac)
    p["source_request_ids"] = [yc_id]
    p["lines"] = [{"item_name": dong[0][1], "unit": "cái", "quantity": 1, "expected_unit_price": 1_000_000,
                   "hang_loai": "khuon", "hang_id": dong[0][2], "department_request_line_id": dong[0][0]}]
    r = client.post("/api/purchase-requests", json=p, headers=_h())
    assert r.status_code in (400, 422) and "không làm khuôn" in r.json()["detail"], r.text
    p["lines"][0]["expected_unit_price"] = 0
    p["supplier_id"] = _ncc_khuon("NCC khuôn 2")
    r = client.post("/api/purchase-requests", json=p, headers=_h())
    assert r.status_code == 422 and "expected_unit_price" in r.text, r.text


def test_danh_sach_ncc_loc_theo_nha_lam_khuon(client):
    a, b = _ncc_khuon("NCC L1"), _ncc_khuon("NCC L2", lam_khuon=False)
    ids = lambda q: {x["id"] for x in client.get("/api/suppliers", params=q, headers=_h()).json()["items"]}  # noqa: E731
    assert a in ids({"lam_khuon": "true"}) and b not in ids({"lam_khuon": "true"})
    assert b in ids({"lam_khuon": "false"}) and a not in ids({"lam_khuon": "false"})
    assert {a, b} <= ids({})
    r = client.post("/api/suppliers", headers=_h(), json={
        "name": "NCC mới làm khuôn", "tax_code": "0101", "phone": "0901234567", "email": "a@b.vn",
        "address": "HN", "contact_name": "An", "supplier_group": "khac", "lam_khuon": True})
    assert r.status_code in (200, 201), r.text
    assert r.json()["lam_khuon"] is True


# --- Điều dễ sai 5: huỷ yêu cầu mua giữa chừng ---------------------------------------------------

def _khuon_cua(buoc_id):
    with SessionLocal() as s:
        return list(s.get(LsxCongDoan, buoc_id).khuon_ids)


def test_huy_ca_yeu_cau_khuon_ngung_dung_lenh_het_cho_khuon_va_yeu_cau_lai_duoc(
        client, db, orders, lsx_svc, admin, customer):
    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    _ncc_khuon()
    ra = _yeu_cau(client, lsx.id, _body(buocs))
    with SessionLocal() as s:
        yc_id = s.query(DepartmentPurchaseRequest).filter_by(code=ra["ma"]).one().id
    r = client.post(f"/api/department-purchase-requests/{yc_id}/cancel", json={"reason": "Làm nhầm"}, headers=_h())
    assert r.status_code == 200, r.text

    assert _khuon_cua(buocs[0]) == [] and _khuon_cua(buocs[1]) == []
    with SessionLocal() as s:
        assert all(s.get(KhuonBe, k["id"]).active is False for k in ra["khuons"])
        assert s.get(Lsx, lsx.id).trang_thai == TT_CHO_BO_SUNG
        assert all(x["khuon_be_id"] is None for x in s.get(LsxCongDoan, buocs[0]).khuon_du_kien)
    ct = client.get(f"/api/lsx/{lsx.id}", headers=_h()).json()
    assert ct["cho_khuon"] is False and "thieu_khuon" in ct["thieu"] and "cho_khuon" not in ct["thieu"]
    _yeu_cau(client, lsx.id, _body(buocs))      # yêu cầu lại được


def test_huy_mot_dong_chi_ngung_dung_khuon_cua_dong_do(client, db, orders, lsx_svc, admin, customer):
    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    _ncc_khuon()
    ra = _yeu_cau(client, lsx.id, _body(buocs))
    ep = next(k for k in ra["khuons"] if k["loai"] == "khuon_ep")
    with SessionLocal() as s:
        yc = s.query(DepartmentPurchaseRequest).filter_by(code=ra["ma"]).one()
        dong_ep = next(ln for ln in yc.lines if ln.hang_id == ep["id"])
        yc_id, dong_id = yc.id, dong_ep.id
    r = client.post(f"/api/department-purchase-requests/{yc_id}/lines/{dong_id}/cancel",
                    json={"reason": "Không cần ép nữa"}, headers=_h())
    assert r.status_code == 200, r.text
    assert _khuon_cua(buocs[1]) == [] and len(_khuon_cua(buocs[0])) == 2
    with SessionLocal() as s:
        assert s.get(KhuonBe, ep["id"]).active is False
        assert s.get(Lsx, lsx.id).trang_thai == TT_CHO_BO_SUNG
    ct = client.get(f"/api/lsx/{lsx.id}", headers=_h()).json()
    # Còn hai khuôn bế/FIM đang chờ ⇒ vẫn Chờ khuôn, và bước ép kim thiếu khuôn.
    assert ct["thieu_buoc"]["cho_khuon"] == [buocs[0]] and ct["thieu_buoc"]["thieu_khuon"] == [buocs[1]]


def test_don_mua_bi_huy_thi_lenh_van_cho_khuon(client, db, orders, lsx_svc, admin, customer):
    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    ncc = _ncc_khuon()
    ra = _yeu_cau(client, lsx.id, _body(buocs))
    pr = _lap_don_mua(client, ra["ma"], ncc)
    r = client.post(f"/api/purchase-requests/{pr['id']}/cancel", json={"reason": "Đổi nhà"}, headers=_h())
    assert r.status_code == 200, r.text
    ct = client.get(f"/api/lsx/{lsx.id}", headers=_h()).json()
    assert ct["cho_khuon"] is True, "yêu cầu mua quay về chờ mua, khuôn vẫn chưa về kho"
    assert len(_khuon_cua(buocs[0])) == 2


def test_xoa_lenh_dang_cho_khuon_khong_xoa_khuon_va_yeu_cau(client, db, orders, lsx_svc, admin, customer):
    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    _ncc_khuon()
    ra = _yeu_cau(client, lsx.id, _body(buocs))
    r = client.delete(f"/api/lsx/{lsx.id}", headers=_h())
    assert r.status_code in (200, 204), r.text
    with SessionLocal() as s:
        assert s.query(KhuonBe).filter(KhuonBe.id.in_([k["id"] for k in ra["khuons"]])).count() == 3
        yc = s.query(DepartmentPurchaseRequest).filter_by(code=ra["ma"]).one()
        assert len(yc.lines) == 3 and yc.status != "cancelled"


def test_bo_khuon_dang_cho_mua_khoi_buoc_bi_chan(client, db, orders, lsx_svc, admin, customer):
    from app.services.lsx_service import LsxValidationError

    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    _ncc_khuon()
    ra = _yeu_cau(client, lsx.id, _body(buocs))
    ep = next(k for k in ra["khuons"] if k["loai"] == "khuon_ep")
    db.expire_all()
    buoc = db.get(LsxCongDoan, buocs[1])
    with pytest.raises(LsxValidationError) as e:
        lsx_svc._ap_khuons(buoc, {"khuon_be_ids": []}, db.get(CongDoan, buoc.cong_doan_id), doi_cong_doan=False)
    assert str(e.value) == f"{ep['ma']} đang có yêu cầu mua {ra['ma']}, huỷ yêu cầu đó trước."
    assert len(_khuon_cua(buocs[1])) == 1


@pytest.mark.parametrize("duong", ["/api/lsx/{id}/khuon-moi"])
def test_route_khuon_moi_da_go(client, db, orders, lsx_svc, admin, customer, duong):
    lsx, _ = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    r = client.post(duong.format(id=lsx.id), json={"ten": "x", "loai": "khuon_be"}, headers=_h())
    assert r.status_code in (404, 405)


def test_muc_dich_mac_dinh_la_mua_khuon_cho_lenh(client, db, orders, lsx_svc, admin, customer):
    lsx, buocs = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    _ncc_khuon()
    body = _body(buocs)
    body.pop("ghi_chu", None)
    ra = _yeu_cau(client, lsx.id, body)
    with SessionLocal() as s:
        yc = s.query(DepartmentPurchaseRequest).filter_by(code=ra["ma"]).one()
        assert yc.content == f"Mua khuôn cho lệnh {lsx.ma}"
