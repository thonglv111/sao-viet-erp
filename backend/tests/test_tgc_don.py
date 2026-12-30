"""Đặt nhà gia công (spec 2026-12-24): đặt nhiều việc một lượt, không đặt một việc hai lần, sửa giá
và hẹn về, huỷ đặt, gợi ý đơn giá."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.models.audit import AuditLog
from app.models.thue_gia_cong import TgcDon, TgcViec
from app.services.thue_gia_cong import TgcXungDot
from app.services.thue_gia_cong import don as don_svc
from tests.gia_cong_fixtures import dung_lenh_gia_cong, ncc
from tests.lenh_sx_fixtures import admin, customer, orders, lsx_svc, sess  # noqa: F401

ADMIN = {"username": "admin", "password": "admin123"}
_BUOC = [
    ("In", "may", None, 1660, "to"),
    ("Cán màng", "thue_ngoai", None, 1660, "to"),
    ("Bế", "may", None, 1650, "cai"),
]


def _h(client) -> dict[str, str]:
    r = client.post("/api/auth/login", json=ADMIN)
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _viec(sess, lsx_id) -> TgcViec:
    return sess.query(TgcViec).filter_by(lsx_id=lsx_id).one()


def _hai_lenh(sess, orders, lsx_svc, admin, customer):
    a = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    b = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    return a, b


def _dat(client, h, nha_id, viecs, **them):
    return client.post("/api/thue-gia-cong/viec/dat-nha", headers=h, json={
        "nha_cung_cap_id": nha_id, **them,
        "viec": [{"viec_id": v.id, "phien_ban": v.version, "don_gia": 600} for v in viecs]})


def _xem(client, h, viec_id) -> dict:
    return client.get(f"/api/thue-gia-cong/viec/{viec_id}", headers=h).json()


def test_dat_hai_viec_mot_luot(client, sess, orders, lsx_svc, admin, customer):
    a, b = _hai_lenh(sess, orders, lsx_svc, admin, customer)
    va, vb = _viec(sess, a), _viec(sess, b)
    nha = ncc(sess, "Cán màng Minh Phát")
    sess.commit()
    h = _h(client)
    hen = date.today() + timedelta(days=3)
    r = _dat(client, h, nha.id, [va, vb], ngay_hen_ve=hen.isoformat())
    assert r.status_code == 200, r.text
    assert r.json()["viec_ids"] == [va.id, vb.id]
    da, db_ = _xem(client, h, va.id), _xem(client, h, vb.id)
    # Mỗi việc một đơn riêng: hẹn về, giá, huỷ đặt của việc này không dính việc kia.
    assert da["don_id"] != db_["don_id"] and da["ma_don"].startswith("GC")
    for d in (da, db_):
        assert (d["tinh_trang"], d["nha_ten"], d["ngay_hen_ve"], d["don_gia"], d["so_luong"]) == (
            "di", "Cán màng Minh Phát", hen.isoformat(), 600, 1660)
        assert [x["loai"] for x in d["lan_ghi"]] == ["dat"] and d["huy_loai"] == "dat"


def test_mot_viec_loi_thi_khong_viec_nao_duoc_dat(client, sess, orders, lsx_svc, admin, customer):
    a, b = _hai_lenh(sess, orders, lsx_svc, admin, customer)
    va, vb = _viec(sess, a), _viec(sess, b)
    nha = ncc(sess, "NCC cả lượt")
    sess.commit()
    h = _h(client)
    assert _dat(client, h, nha.id, [vb]).status_code == 200
    r = _dat(client, h, nha.id, [va, vb])
    assert r.status_code == 409 and "đã đặt NCC cả lượt" in r.json()["detail"]
    assert _xem(client, h, va.id)["tinh_trang"] == "dat"


def test_khong_dat_viec_hai_lan(sess, orders, lsx_svc, admin, customer):
    a = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    v = _viec(sess, a)
    nha = ncc(sess, "NCC hai lần")
    don_svc.tao(sess, user=admin, nha_cung_cap_id=nha.id, ngay_dat=date.today(),
                dong=[{"viec_id": v.id, "sl_dat": 1660, "don_gia": 600}])
    with pytest.raises(TgcXungDot, match="đã đặt NCC hai lần"):
        don_svc.tao(sess, user=admin, nha_cung_cap_id=nha.id, ngay_dat=date.today(),
                    dong=[{"viec_id": v.id, "sl_dat": 1660, "don_gia": 600}])


def test_dat_bi_chan(client, sess, orders, lsx_svc, admin, customer):
    a = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    v = _viec(sess, a)
    bo, nha = ncc(sess, "Bế Tân Tiến", nhan=False), ncc(sess, "NCC chặn")
    sess.commit()
    h = _h(client)
    r = _dat(client, h, bo.id, [v])
    assert r.status_code == 400 and "bỏ khỏi danh sách" in r.json()["detail"]
    r = _dat(client, h, nha.id, [v], ngay_hen_ve=(date.today() - timedelta(days=3)).isoformat())
    assert r.status_code == 400 and "hẹn về đã qua" in r.json()["detail"]
    v.sl_can = None
    sess.commit()
    r = _dat(client, h, nha.id, [v])
    assert r.status_code == 400 and "Nhập số lượng" in r.json()["detail"]


def test_sua_gia_hen_ve_ghi_nhat_ky(client, sess, orders, lsx_svc, admin, customer):
    a = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    v = _viec(sess, a)
    nha = ncc(sess, "NCC sửa giá")
    sess.commit()
    h = _h(client)
    _dat(client, h, nha.id, [v])
    d = _xem(client, h, v.id)
    hen = date.today() + timedelta(days=5)
    body = {"phien_ban": d["phien_ban"], "don_gia": 650, "ngay_hen_ve": hen.isoformat()}
    r = client.post(f"/api/thue-gia-cong/viec/{v.id}/sua", headers=h, json=body)
    assert r.status_code == 200, r.text
    m = _xem(client, h, v.id)
    assert (m["don_gia"], m["ngay_hen_ve"]) == (650, hen.isoformat())
    nk = sess.query(AuditLog).filter_by(action="tgc_don_sua", target=f"tgc_don:{d['don_id']}").one()
    assert "600đ → 650đ" in nk.detail and "hẹn về chưa hẹn" in nk.detail
    # Người khác vừa sửa: phiên bản cũ bị từ chối.
    assert client.post(f"/api/thue-gia-cong/viec/{v.id}/sua", headers=h, json=body).status_code == 409


def test_huy_dat_tra_viec_ve_chua_dat(client, sess, orders, lsx_svc, admin, customer):
    a = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    v = _viec(sess, a)
    nha = ncc(sess, "NCC huỷ")
    sess.commit()
    h = _h(client)
    _dat(client, h, nha.id, [v])
    d = _xem(client, h, v.id)
    r = client.post(f"/api/thue-gia-cong/viec/{v.id}/huy-lan-cuoi", headers=h,
                    json={"phien_ban": d["phien_ban"], "ly_do": "Nhà gia công báo bận"})
    assert r.status_code == 200, r.text
    don = sess.get(TgcDon, d["don_id"])
    assert don.huy_luc is not None and don.ly_do_huy == "Nhà gia công báo bận"
    m = _xem(client, h, v.id)
    assert (m["tinh_trang"], m["nha_ten"], m["lan_ghi"]) == ("dat", None, [])
    assert _dat(client, h, nha.id, [v]).status_code == 200


def test_don_cu_nhieu_viec_huy_dat_tung_viec(client, sess, orders, lsx_svc, admin, customer):
    """Đơn lập trước 24/12/2026 gom nhiều việc: huỷ đặt chỉ gỡ việc đó, hết việc mới huỷ đơn."""
    a, b = _hai_lenh(sess, orders, lsx_svc, admin, customer)
    va, vb = _viec(sess, a), _viec(sess, b)
    don = don_svc.tao(sess, user=admin, nha_cung_cap_id=ncc(sess, "NCC đơn cũ").id, ngay_dat=date.today(),
                      dong=[{"viec_id": x.id, "sl_dat": 1660, "don_gia": 600} for x in (va, vb)])
    h = _h(client)
    for v, con_song in ((va, True), (vb, False)):
        r = client.post(f"/api/thue-gia-cong/viec/{v.id}/huy-lan-cuoi", headers=h,
                        json={"phien_ban": _xem(client, h, v.id)["phien_ban"], "ly_do": "Không làm nữa"})
        assert r.status_code == 200, r.text
        sess.refresh(don)
        assert (don.huy_luc is None) is con_song


def test_goi_y_don_gia_lan_truoc(client, sess, orders, lsx_svc, admin, customer):
    a, b = _hai_lenh(sess, orders, lsx_svc, admin, customer)
    nha = ncc(sess, "NCC gợi ý")
    assert don_svc.goi_y_don_gia(sess, nha.id, "Cán màng") is None
    don_svc.tao(sess, user=admin, nha_cung_cap_id=nha.id, ngay_dat=date.today() - timedelta(days=5),
                dong=[{"viec_id": _viec(sess, a).id, "sl_dat": 1660, "don_gia": 550}])
    don_svc.tao(sess, user=admin, nha_cung_cap_id=nha.id, ngay_dat=date.today(),
                dong=[{"viec_id": _viec(sess, b).id, "sl_dat": 1660, "don_gia": 620}])
    r = client.get("/api/thue-gia-cong/goi-y-don-gia", headers=_h(client),
                   params={"nha_cung_cap_id": nha.id, "ten_viec": "cán màng"})
    assert r.status_code == 200 and r.json() == {"don_gia": 620}
    assert don_svc.goi_y_don_gia(sess, ncc(sess, "NCC chưa từng").id, "Cán màng") is None


def test_trang_thai_buoc_lenh_da_dat(client, sess, orders, lsx_svc, admin, customer):
    a = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    hen = date.today() + timedelta(days=4)
    d = don_svc.tao(sess, user=admin, nha_cung_cap_id=ncc(sess, "NCC hẹn về").id, ngay_dat=date.today(),
                    ngay_hen_ve=hen, dong=[{"viec_id": _viec(sess, a).id, "sl_dat": 1660, "don_gia": 600}])
    (t,) = client.get(f"/api/thue-gia-cong/lenh/{a}", headers=_h(client)).json()
    assert t["trang_thai"] == "da_dat" and t["nhan"] == f"Đã đặt hẹn về {hen:%d/%m}"
    assert sess.query(AuditLog).filter_by(action="tgc_don_dat", target=f"tgc_don:{d.id}").count() == 1
