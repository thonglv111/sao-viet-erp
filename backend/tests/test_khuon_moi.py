"""Khuôn mới từ lệnh sản xuất (24/12/2026): nút "Khuôn mới" ở bước tạo mã khuôn và gắn vào bước ngay.

Khuôn không đi qua Mua hàng: không yêu cầu mua, không đơn mua, không nhà làm khuôn, lệnh không có trạng thái
Chờ khuôn. Kỹ thuật tự đặt khuôn rồi báo kế toán lập phiếu chi.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import inspect, text

from app.db import SessionLocal, engine
from app.models.cong_doan import CongDoan
from app.models.khuon_be import KhuonBe
from app.models.lsx import TT_CHO_BO_SUNG, TT_DA_PHAT_HANH, TT_NHAP, Lsx, LsxCongDoan
from app.models.purchase import DPR_OPEN, DepartmentPurchaseRequest, DepartmentPurchaseRequestLine, Supplier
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
from tests.test_purchases_api import _request_payload, _vai_dung_mot_man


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


def _them(client, lsx_id, buoc_id, *, ten="Bế hộp bánh", loai="khuon_be", headers=None, mong=201, **them):
    r = client.post(f"/api/lsx/{lsx_id}/khuon-moi", headers=headers or _h(),
                    json={"buoc_id": buoc_id, "ten": ten, "loai": loai, **them})
    assert r.status_code == mong, r.text
    return r.json()


def _dem():
    with SessionLocal() as s:
        return s.query(KhuonBe).count(), s.query(DepartmentPurchaseRequest).count()


def _khuon_cua(buoc_id):
    with SessionLocal() as s:
        return list(s.get(LsxCongDoan, buoc_id).khuon_ids)


def test_khuon_moi_gan_buoc_ngay_va_lenh_het_thieu_khuon(client, db, orders, lsx_svc, admin, customer):
    lsx, (b0, b1) = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    _, yc_truoc = _dem()
    be = _them(client, lsx.id, b0, dai_cm=30, rong_cm=20)
    fim = _them(client, lsx.id, b0, ten="FIM hộp bánh", loai="fim")
    assert be["ma"].startswith("KB-") and (be["dai_cm"], be["rong_cm"]) == (30, 20)
    assert _khuon_cua(b0) == [be["id"], fim["id"]]
    ct = client.get(f"/api/lsx/{lsx.id}", headers=_h()).json()
    assert ct["thieu"] == ["thieu_khuon"] and ct["thieu_buoc"]["thieu_khuon"] == [b1]
    with SessionLocal() as s:
        assert s.get(Lsx, lsx.id).trang_thai == TT_CHO_BO_SUNG

    ep = _them(client, lsx.id, b1, ten="Ép logo", loai="khuon_ep")
    ct = client.get(f"/api/lsx/{lsx.id}", headers=_h()).json()
    assert ct["thieu"] == [] and ct["trang_thai"] == TT_NHAP, "gắn đủ khuôn là đủ, không chờ khuôn về kho"
    with SessionLocal() as s:
        for kid in (be["id"], fim["id"], ep["id"]):
            k = s.get(KhuonBe, kid)
            assert (k.khach_hang_id, k.nguoi_phu_trach_id, k.lam_moi_lsx_id) == (customer.id, admin.id, lsx.id)
    assert _dem()[1] == yc_truoc, "không sinh yêu cầu mua nào"


@pytest.mark.parametrize("duoc_sua,mong", [(False, 403), (True, 201)])
def test_khong_can_quyen_mua_hang_chi_can_sua_lenh(client, db, orders, lsx_svc, admin, customer, duoc_sua, mong):
    lsx, (b0, _) = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    h = {"Authorization": "Bearer " + _vai_dung_mot_man("san_xuat", "lenh-mot-man", can_read=True, can_update=duoc_sua)}
    truoc, yc = _dem()
    _them(client, lsx.id, b0, headers=h, mong=mong)
    assert _dem() == (truoc + (1 if duoc_sua else 0), yc)


def test_bam_hai_lan_khong_sinh_hai_khuon(client, db, orders, lsx_svc, admin, customer):
    lsx, (b0, _) = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    k = _them(client, lsx.id, b0)
    truoc = _dem()
    r = _them(client, lsx.id, b0, ten="  bế HỘP bánh ", mong=409)
    assert k["ma"] in r["detail"] and _dem() == truoc
    _them(client, lsx.id, b0, loai="fim")    # khác loại thì là khuôn khác


def test_du_lieu_sai_khong_de_khuon_mo_coi(client, db, orders, lsx_svc, admin, customer):
    lsx, (b0, _) = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    truoc = _dem()
    _them(client, lsx.id, b0, loai="khung_lua", mong=400)
    _them(client, lsx.id, b0, ten="   ", mong=400)
    _them(client, lsx.id, 999_999, mong=400)
    _them(client, lsx.id, b0, dai_cm=-1, mong=422)
    assert _dem() == truoc and _khuon_cua(b0) == []


def test_lenh_da_phat_hanh_bi_chan(client, db, orders, lsx_svc, admin, customer):
    lsx, (b0, _) = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    with SessionLocal() as s:
        s.get(Lsx, lsx.id).trang_thai = TT_DA_PHAT_HANH
        s.commit()
    truoc = _dem()
    _them(client, lsx.id, b0, mong=409)
    assert _dem() == truoc


def test_bo_khuon_vua_tao_khoi_buoc_duoc(client, db, orders, lsx_svc, admin, customer):
    lsx, (b0, _) = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    k = _them(client, lsx.id, b0)
    db.expire_all()
    buoc = db.get(LsxCongDoan, b0)
    lsx_svc._ap_khuons(buoc, {"khuon_be_ids": []}, db.get(CongDoan, buoc.cong_doan_id), doi_cong_doan=False)
    db.commit()
    assert _khuon_cua(b0) == []
    ds = client.get(f"/api/lsx/{lsx.id}/khuon-chon-duoc", headers=_h()).json()
    assert k["id"] in {x["id"] for x in ds}, "khuôn vẫn ở danh mục, chọn lại được"


# --- khuôn không còn ở Mua hàng ------------------------------------------------------------------

def test_duong_yeu_cau_mua_khuon_da_go(client, db, orders, lsx_svc, admin, customer):
    lsx, (b0, _) = _lenh_hai_buoc(db, orders, lsx_svc, admin, customer)
    r = client.post(f"/api/lsx/{lsx.id}/khuon/yeu-cau-mua", headers=_h(),
                    json={"ngay_can": "2027-01-10", "khuons": [{"buoc_id": b0, "loai": "khuon_be", "ten": "x"}]})
    assert r.status_code in (404, 405)


def _ycmh_cu() -> tuple[int, int, int]:
    """Yêu cầu mua khuôn lập TRƯỚC khi gỡ (bản dev Hà Phương đang có một cái)."""
    with SessionLocal() as s:
        k = KhuonBe(ma="KB-CU-1", ten="Khuôn đã yêu cầu mua", loai="khuon_be")
        s.add(k)
        s.flush()
        yc = DepartmentPurchaseRequest(
            code="YCMH-KHUON-CU", status=DPR_OPEN, source_type="san_xuat", requesting_department_id=None,
            purpose="Mua khuôn", needed_date=date.today() + timedelta(days=5))
        yc.lines.append(DepartmentPurchaseRequestLine(
            hang_loai="khuon", hang_id=k.id, item_name="KB-CU-1", unit="cái", quantity=1))
        s.add(yc)
        s.commit()
        return yc.id, yc.lines[0].id, k.id


def test_yeu_cau_mua_va_don_mua_tu_choi_khuon(client):
    yc_id, dong_id, k_id = _ycmh_cu()
    with SessionLocal() as s:
        ncc = Supplier(name="NCC bất kỳ", status="active")
        s.add(ncc)
        s.commit()
        ncc_id = ncc.id
    r = client.post("/api/department-purchase-requests", headers=_h(), json={
        "content": "Mua khuôn", "needed_date": (date.today() + timedelta(days=5)).isoformat(),
        "lines": [{"item_name": "Khuôn", "unit": "cái", "quantity": 1, "hang_loai": "khuon", "hang_id": k_id}]})
    assert r.status_code in (400, 422) and "Khuôn không đi qua Mua hàng" in r.text, r.text
    p = _request_payload(ncc_id)
    p["source_request_ids"] = [yc_id]
    p["lines"] = [{"item_name": "KB-CU-1", "unit": "cái", "quantity": 1, "expected_unit_price": 1_000_000,
                   "hang_loai": "khuon", "hang_id": k_id, "department_request_line_id": dong_id}]
    r = client.post("/api/purchase-requests", json=p, headers=_h())
    assert r.status_code in (400, 422) and "Khuôn không đi qua Mua hàng" in r.text, r.text


def test_yeu_cau_mua_khuon_cu_van_xem_va_huy_duoc(client):
    yc_id, _, k_id = _ycmh_cu()
    assert client.get("/api/department-purchase-requests", headers=_h()).status_code == 200
    r = client.post(f"/api/department-purchase-requests/{yc_id}/cancel", headers=_h(),
                    json={"reason": "Khuôn không mua qua phần mềm"})
    assert r.status_code == 200, r.text
    with SessionLocal() as s:
        assert s.get(KhuonBe, k_id).active is True, "huỷ yêu cầu cũ không đụng mã khuôn"


def test_nha_cung_cap_het_co_nha_lam_khuon(client):
    r = client.post("/api/suppliers", headers=_h(), json={
        "name": "NCC không cờ khuôn", "tax_code": "0101", "phone": "0901234567", "email": "a@b.vn",
        "address": "HN", "contact_name": "An", "supplier_group": "khac"})
    assert r.status_code in (200, 201) and "lam_khuon" not in r.json(), r.text


def test_mg_0536_go_cot_lam_khuon_chay_hai_lan():
    from app.db_migrations import _migrate_go_ncc_lam_khuon

    def cot():
        return {c["name"] for c in inspect(engine).get_columns("suppliers")}

    with SessionLocal() as s:
        s.execute(text("ALTER TABLE suppliers ADD COLUMN lam_khuon BOOLEAN NOT NULL DEFAULT FALSE"))
        s.commit()
    assert "lam_khuon" in cot()
    for _ in range(2):
        with SessionLocal() as s:
            _migrate_go_ncc_lam_khuon(s)
        assert "lam_khuon" not in cot()
