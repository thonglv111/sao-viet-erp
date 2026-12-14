"""Người liên hệ có mã, ngừng dùng, được trỏ từ chứng từ (docs/design-ha-phuong-30-11-2026.md phần 2).

- Mã do máy cấp `<mã khách>-LHnn`, không trùng, chỉ đọc.
- Xoá người đã có chứng từ ⇒ chỉ ngừng dùng; người chưa có chứng từ xoá hẳn được.
- Phiếu tính giá → báo giá → đơn giữ `contact_id`; sửa tên người liên hệ không đổi bản chụp chứng từ cũ.
"""
from __future__ import annotations

from app.db import SessionLocal
from app.models.customer import Customer, CustomerContact
from app.models.order import Order
from tests.test_khach_hang_o_ptg import _admin, _chon_khach, _h, _khach, _phieu


def _them(client, t, cid, ten, **them) -> dict:
    r = client.post(f"/api/customers/{cid}/contacts", headers=_h(t), json={"name": ten, **them})
    assert r.status_code == 201, r.text
    return r.json()


def _ds(client, t, cid) -> list[dict]:
    return client.get(f"/api/customers/{cid}/contacts", headers=_h(t)).json()["items"]


def test_ma_cap_dung_dang_va_khong_trung(client):
    t = _admin(client)
    cid = _khach()
    ma_kh = SessionLocal().get(Customer, cid).code
    a = _them(client, t, cid, "Đỗ Văn Hùng")
    b = _them(client, t, cid, "Vũ Thị Mai")
    assert a["code"].startswith(f"{ma_kh}-LH") and b["code"].startswith(f"{ma_kh}-LH")
    assert a["code"] != b["code"]
    assert int(b["code"].rsplit("-LH", 1)[1]) == int(a["code"].rsplit("-LH", 1)[1]) + 1
    assert a["active"] is True
    # Xoá hẳn người cuối rồi thêm: không trùng mã còn sống.
    assert client.delete(f"/api/customers/{cid}/contacts/{b['id']}", headers=_h(t)).status_code == 204
    c = _them(client, t, cid, "Người mới")
    assert c["code"] != a["code"]
    ma = [x["code"] for x in _ds(client, t, cid) if x["code"]]
    assert len(ma) == len(set(ma))


def test_xoa_nguoi_chua_co_chung_tu_thi_xoa_han(client):
    t = _admin(client)
    cid = _khach()
    a = _them(client, t, cid, "Chưa dùng")
    assert client.delete(f"/api/customers/{cid}/contacts/{a['id']}", headers=_h(t)).status_code == 204
    assert a["id"] not in {x["id"] for x in _ds(client, t, cid)}


def test_phieu_bao_gia_don_giu_contact_id_va_xoa_thanh_ngung_dung(client):
    t = _admin(client)
    pid, cid = _phieu(), _khach()
    mai = _them(client, t, cid, "Vũ Thị Mai", title="Kế toán", phone="0911")
    # Chọn khách: điền liên hệ chính kèm contact_id.
    d = _chon_khach(client, t, pid, customer_id=cid).json()
    chinh = next(x for x in _ds(client, t, cid) if x["is_primary"])
    assert d["contact_id"] == chinh["id"]
    # Chọn người nhận từ danh bạ.
    d = _chon_khach(client, t, pid, contact_id=mai["id"], contact_name_snapshot="Vũ Thị Mai",
                    contact_phone_snapshot="0911", contact_title_snapshot="Kế toán").json()
    assert d["contact_id"] == mai["id"] and d["contact_name_snapshot"] == "Vũ Thị Mai"

    q = client.post("/api/quotations", json={"phieu_tinh_gia_id": pid}, headers=_h(t))
    assert q.status_code == 201, q.text
    q = q.json()
    assert q["contact_id"] == mai["id"]
    assert client.post(f"/api/quotations/{q['id']}/transition", json={"to_status": "accepted"},
                       headers=_h(t)).status_code == 200
    o = client.post("/api/orders", json={"source_type": "bao_gia", "quotation_id": q["id"]}, headers=_h(t))
    assert o.status_code == 201, o.text
    assert o.json()["contact_id"] == mai["id"]
    with SessionLocal() as db:
        assert db.get(Order, o.json()["id"]).contact_id == mai["id"]

    # Sửa tên người liên hệ: chứng từ cũ giữ bản chụp.
    r = client.put(f"/api/customers/{cid}/contacts/{mai['id']}", headers=_h(t),
                   json={"name": "Vũ Thị Mai (KT trưởng)", "title": "Kế toán trưởng", "phone": "0999"})
    assert r.status_code == 200, r.text
    assert r.json()["code"] == mai["code"]
    q2 = client.get(f"/api/quotations/{q['id']}", headers=_h(t)).json()
    assert q2["contact_name_snapshot"] == "Vũ Thị Mai" and q2["contact_phone_snapshot"] == "0911"
    p2 = client.get(f"/api/phieu-tinh-gia/{pid}", headers=_h(t)).json()
    assert p2["contact_name_snapshot"] == "Vũ Thị Mai" and p2["contact_id"] == mai["id"]

    # Xoá người đã có chứng từ ⇒ ngừng dùng, vẫn còn trong danh bạ.
    assert {x["id"]: x["co_chung_tu"] for x in _ds(client, t, cid)}[mai["id"]] is True
    assert client.delete(f"/api/customers/{cid}/contacts/{mai['id']}", headers=_h(t)).status_code == 204
    con = {x["id"]: x for x in _ds(client, t, cid)}
    assert con[mai["id"]]["active"] is False
    with SessionLocal() as db:
        assert db.get(CustomerContact, mai["id"]) is not None

    # Phiếu mới không chọn được người đã ngừng.
    pid2 = _phieu()
    _chon_khach(client, t, pid2, customer_id=cid)
    r = _chon_khach(client, t, pid2, contact_id=mai["id"], contact_name_snapshot="Vũ Thị Mai")
    assert r.status_code == 422
    # Dùng lại được.
    r = client.put(f"/api/customers/{cid}/contacts/{mai['id']}", headers=_h(t),
                   json={"name": "Vũ Thị Mai", "active": True})
    assert r.status_code == 200 and r.json()["active"] is True


def test_nguoi_cua_khach_khac_bi_tu_choi(client):
    t = _admin(client)
    pid, a, b = _phieu(), _khach(), _khach(ten="Cty Khác Test")
    nguoi_b = _them(client, t, b, "Người khách B")
    _chon_khach(client, t, pid, customer_id=a)
    r = _chon_khach(client, t, pid, contact_id=nguoi_b["id"], contact_name_snapshot="Người khách B")
    assert r.status_code == 422


def test_go_tay_ten_khac_thi_bo_contact_id(client):
    t = _admin(client)
    pid, cid = _phieu(), _khach()
    d = _chon_khach(client, t, pid, customer_id=cid).json()
    assert d["contact_id"] is not None
    d = _chon_khach(client, t, pid, contact_name_snapshot="Người gõ tay").json()
    assert d["contact_id"] is None


def test_nguoi_ngung_dung_khong_duoc_dien_mac_dinh(client):
    t = _admin(client)
    pid, cid = _phieu(), _khach()
    chinh = next(x for x in _ds(client, t, cid) if x["is_primary"])
    with SessionLocal() as db:
        c = db.get(CustomerContact, chinh["id"])
        c.active, c.is_primary = False, False
        db.commit()
    d = _chon_khach(client, t, pid, customer_id=cid).json()
    assert d["contact_id"] != chinh["id"]
    assert d["contact_name_snapshot"] != chinh["name"]


def test_bao_gia_va_don_thuong_mai_giu_nguoi_lien_he(client, monkeypatch):
    from app.config import settings
    from tests.test_don_thuong_mai import _hang

    monkeypatch.setattr(settings, "phan_he_bat", "thuong_mai")
    t = _admin(client)
    h = _h(t)
    cid, khac = _khach(), _khach(ten="Cty Khác TM")
    mai = _them(client, t, cid, "Vũ Thị Mai", phone="0911")
    nguoi_khac = _them(client, t, khac, "Người khách khác")
    hid, dv = _hang(client, h, "HTM-LH1", 50000)
    dong = [{"hang_id": hid, "dvt": dv, "qty": 2, "vat_pct": 0}]

    # Báo giá: vắng contact_id = liên hệ chính; chọn người khác của khách thì chụp theo người đó.
    q = client.post("/api/thuong-mai/bao-gia", headers=h, json={"customer_id": cid, "lines": dong}).json()
    assert q["contact_id"] == next(x for x in _ds(client, t, cid) if x["is_primary"])["id"]
    r = client.put(f"/api/thuong-mai/bao-gia/{q['id']}", headers=h,
                   json={"customer_id": cid, "lines": dong, "contact_id": mai["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["contact_id"] == mai["id"] and r.json()["contact_name_snapshot"] == "Vũ Thị Mai"
    r = client.put(f"/api/thuong-mai/bao-gia/{q['id']}", headers=h,
                   json={"customer_id": cid, "lines": dong, "contact_id": nguoi_khac["id"]})
    assert r.status_code == 400

    for st in ("sent", "accepted"):
        assert client.post(f"/api/quotations/{q['id']}/transition", json={"to_status": st},
                           headers=h).status_code == 200
    k = client.get(f"/api/thuong-mai/bao-gia/{q['id']}/khung-don", headers=h).json()
    assert k["contact_id"] == mai["id"]

    # Đơn: người của khách khác bị từ chối và không để lại đơn dở.
    with SessionLocal() as db:
        truoc = db.query(Order).count()
    r = client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": cid, "lines": dong, "quotation_id": q["id"], "contact_id": nguoi_khac["id"]})
    assert r.status_code == 422
    with SessionLocal() as db:
        assert db.query(Order).count() == truoc
    # Vắng contact_id: lấy người của báo giá.
    r = client.post("/api/thuong-mai/don", headers=h, json={
        "customer_id": cid, "lines": dong, "quotation_id": q["id"]})
    assert r.status_code == 201, r.text
    assert r.json()["contact_id"] == mai["id"] and r.json()["contact_name"] == "Vũ Thị Mai"
    # Đơn lập thẳng được để trống người liên hệ, sửa đơn chọn lại được.
    r = client.post("/api/thuong-mai/don", headers=h, json={"customer_id": cid, "lines": dong, "contact_id": None})
    assert r.status_code == 201 and r.json()["contact_id"] is None
    r = client.put(f"/api/thuong-mai/don/{r.json()['id']}", headers=h,
                   json={"customer_id": cid, "lines": dong, "contact_id": mai["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["contact_id"] == mai["id"]


def test_migration_cap_ma_va_gan_contact_id_theo_ten(client):
    """0490: người cũ chưa có mã được cấp theo thứ tự id; chứng từ cũ gán `contact_id` khi tên chụp khớp
    đúng một người cùng khách, trùng tên hai người thì để trống."""
    from app.db_migrations import _migrate_lien_he_ma_va_contact_id
    from app.models.quotation import Quote

    t = _admin(client)
    cid = _khach()
    with SessionLocal() as db:
        ma_kh = db.get(Customer, cid).code
        cu = [CustomerContact(customer_id=cid, name=n) for n in ("Anh Hùng", "Chị Lan", "Chị Lan")]
        db.add_all(cu)
        db.flush()
        q1 = Quote(quote_number="BG-MG-1", customer_id=cid, contact_name_snapshot=" anh hùng ", status="draft")
        q2 = Quote(quote_number="BG-MG-2", customer_id=cid, contact_name_snapshot="Chị Lan", status="draft")
        db.add_all([q1, q2])
        db.flush()
        o = Order(order_no="DH-MG-1", customer_id=cid, quotation_id=q1.id, source_type="bao_gia",
                  status="draft")
        db.add(o)
        db.commit()
        ids, qid1, qid2, oid = [c.id for c in cu], q1.id, q2.id, o.id
        _migrate_lien_he_ma_va_contact_id(db)
        _migrate_lien_he_ma_va_contact_id(db)   # chạy lại không đổi gì
        db.expire_all()
        ma = [db.get(CustomerContact, i).code for i in ids]
        assert all(m and m.startswith(f"{ma_kh}-LH") for m in ma) and len(set(ma)) == 3
        assert db.get(Quote, qid1).contact_id == ids[0]
        assert db.get(Quote, qid2).contact_id is None
        assert db.get(Order, oid).contact_id == ids[0]
    assert t

import pytest as _pytest  # noqa: E402
from tests.che_do_cu import che_do_ha_phuong  # noqa: E402,F401

pytestmark = _pytest.mark.usefixtures("che_do_ha_phuong")  # chế độ báo giá cũ, xem tests/che_do_cu.py
