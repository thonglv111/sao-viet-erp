"""Danh sách việc Thuê gia công (spec 2026-12-24) + trạng thái chỉ đọc trên lệnh."""
from __future__ import annotations

from datetime import date, datetime, timezone

from app.models.thue_gia_cong import TgcDon, TgcDonDong, TgcViec
from app.models.san_xuat import SanXuatCongViec
from app.services.san_xuat import ban_giao
from app.services.thue_gia_cong.tron_goi import dat as dat_tron_goi
from tests.gia_cong_fixtures import dung_lenh_gia_cong, ghi_me, lenh_chua_phat, ncc
from tests.lenh_sx_fixtures import admin, customer, orders, lsx_svc, sess  # noqa: F401
from tests.test_fine_permissions_api import _user_with_role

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


def _dat(sess, viec, ma="GC26-9101"):
    """Đưa việc vào một dòng đơn SỐNG (dịch vụ đơn là đợt 3 — chèn thẳng)."""
    s = ncc(sess, f"NCC {ma}")
    don = TgcDon(ma=ma, nha_cung_cap_id=s.id, nha_cung_cap_ten=s.ten, ngay_dat=date.today(),
                 dat_luc=datetime.now(timezone.utc))
    sess.add(don)
    sess.flush()
    sess.add(TgcDonDong(don_id=don.id, viec_id=viec.id, sl_dat=1660, don_gia=600, don_vi="to"))
    sess.commit()
    return don


def _ds(client, h, **p) -> dict:
    r = client.get("/api/thue-gia-cong/viec", headers=h, params={"size": 200, **p})
    assert r.status_code == 200, r.text
    return r.json()


def _ids(r) -> set[int]:
    return {x["viec_id"] for x in r["items"]}


def test_chua_dat_va_cho_mang_di(client, sess, orders, lsx_svc, admin, customer):
    a = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    b = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    don = _dat(sess, _viec(sess, b))
    va, vb = _viec(sess, a).id, _viec(sess, b).id
    h = _h(client)
    song = _ds(client, h)
    assert {va, vb} <= _ids(song)
    assert va in _ids(_ds(client, h, tinh_trang="dat")) and vb not in _ids(_ds(client, h, tinh_trang="dat"))
    di = _ds(client, h, tinh_trang="di")
    assert vb in _ids(di) and di["facets"]["di"] == di["total"] and di["facets"]["song"] == song["total"]
    d = next(x for x in di["items"] if x["viec_id"] == vb)
    # Tổ In chưa giao sang: không có nút, nói rõ đang chờ ai.
    assert d["nut"] is None and d["cho"].startswith("Chờ Tổ GC") and d["nha_ten"] == don.nha_cung_cap_ten


def test_to_truoc_giao_sang_thi_co_nut_mang_di(client, sess, orders, lsx_svc, admin, customer):
    lsx_id = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    h = _h(client)
    v = _viec(sess, lsx_id)
    _dat(sess, v, ma="GC26-9103")
    in_ = sess.query(SanXuatCongViec).filter_by(lsx_id=lsx_id, ten_cong_doan="In").one()
    can = sess.query(SanXuatCongViec).filter_by(lsx_id=lsx_id, ten_cong_doan="Cán màng").one()
    m = ghi_me(sess, in_, 1000)
    sess.commit()
    ban_giao.de_xuat(sess, user=admin, nguon_cong_viec_id=in_.id, dich_cong_viec_id=can.id, batch_ids=[m.id])
    d = next(x for x in _ds(client, h)["items"] if x["viec_id"] == v.id)
    assert (d["tinh_trang"], d["nut"], d["cho"]) == ("di", "di", None)


def test_don_nhap_cu_van_la_chua_dat(client, sess, orders, lsx_svc, admin, customer):
    """Đơn nháp lập trước 24/12/2026: việc vẫn ở Chưa đặt, đặt lại thì gỡ khỏi đơn nháp."""
    lsx_id = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    v = _viec(sess, lsx_id)
    cu = _dat(sess, v, ma="GC26-9104")
    cu.dat_luc = None
    nha = ncc(sess, "Nhà thật")
    sess.commit()
    h = _h(client)
    d = client.get(f"/api/thue-gia-cong/viec/{v.id}", headers=h).json()
    assert (d["tinh_trang"], d["nut"], d["nha_ten"]) == ("dat", "dat", None)
    r = client.post("/api/thue-gia-cong/viec/dat-nha", headers=h, json={"nha_cung_cap_id": nha.id, "viec": [
        {"viec_id": v.id, "phien_ban": d["phien_ban"], "don_gia": 500}]})
    assert r.status_code == 200, r.text
    sess.refresh(cu)
    assert cu.huy_luc is not None
    assert client.get(f"/api/thue-gia-cong/viec/{v.id}", headers=h).json()["nha_ten"] == "Nhà thật"


def test_thong_tin_lenh_va_o_tim(client, sess, orders, lsx_svc, admin, customer):
    lsx_id = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    v = _viec(sess, lsx_id)
    don = _dat(sess, v, ma="GC26-9105")
    h = _h(client)
    d = next(x for x in _ds(client, h)["items"] if x["viec_id"] == v.id)
    (l,) = d["lenh"]
    assert l["lsx_id"] == lsx_id and l["lsx_ma"] and l["khach_hang"] and l["mat_hang"]
    assert "don_hang_ma" in l and "han_giao" in l
    assert _ids(_ds(client, h, q=l["lsx_ma"])) == {v.id}
    for q in (l["khach_hang"], l["mat_hang"], l["don_hang_ma"], don.nha_cung_cap_ten, don.ma, "cán màng"):
        r = _ds(client, h, q=q)
        assert v.id in _ids(r) and r["facets"]["song"] == r["total"], q
    assert _ds(client, h, q="không có việc nào tên này")["total"] == 0


def test_phan_trang_o_may_chu(client, sess, orders, lsx_svc, admin, customer):
    for _ in range(3):
        dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    h = _h(client)
    t1, t2 = _ds(client, h, size=2), _ds(client, h, size=2, page=2)
    assert len(t1["items"]) == 2 and t1["total"] >= 3 and not _ids(t1) & _ids(t2)


def test_quyen_danh_sach(client, sess, orders, lsx_svc, admin, customer):
    tok = _user_with_role("tgc-khong-quyen", "san_xuat", can_read=True)
    r = client.get("/api/thue-gia-cong/viec", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 403
    tok2 = _user_with_role("tgc-co-quyen", "thue_gia_cong", can_read=True)
    h2 = {"Authorization": f"Bearer {tok2}"}
    assert client.get("/api/thue-gia-cong/viec", headers=h2).status_code == 200
    # Chỉ Xem: không đặt, không mang đi, không sửa, không huỷ; nhận về gác từng việc trong service.
    v = [{"viec_id": 1, "phien_ban": 1}]
    for duong, body in (("dat-nha", {"nha_cung_cap_id": 1, "viec": v}), ("mang-di", {"viec": v}),
                        ("1/sua", {"phien_ban": 1, "don_gia": 1}), ("1/huy-lan-cuoi", {"phien_ban": 1, "ly_do": "thử"})):
        assert client.post(f"/api/thue-gia-cong/viec/{duong}", headers=h2, json=body).status_code == 403, duong


def test_trang_thai_buoc_tren_lenh(client, sess, orders, lsx_svc, admin, customer):
    lsx_id = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    h = _h(client)
    (t,) = client.get(f"/api/thue-gia-cong/lenh/{lsx_id}", headers=h).json()
    assert t["trang_thai"] == "chua_dat" and t["nhan"] == "Chưa đặt" and t["step_keys"]
    don = _dat(sess, _viec(sess, lsx_id), ma="GC26-9102")
    (t,) = client.get(f"/api/thue-gia-cong/lenh/{lsx_id}", headers=h).json()
    assert t["trang_thai"] == "da_dat" and t["ma_don"] == don.ma and t["don_id"] == don.id
    assert t["nhan"].startswith("Đã đặt")


def test_tron_goi_dat_va_huy_qua_api(client, sess, orders, lsx_svc, admin, customer):
    lenh = lenh_chua_phat(sess, orders, lsx_svc, admin, customer)
    h = _h(client)
    # Màn lệnh chỉ gắn cờ: không gửi số lượng hay giấy — máy chủ lấy theo lệnh.
    r = client.post(f"/api/thue-gia-cong/lenh/{lenh.id}/tron-goi", headers=h, json={})
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["kieu"] == "tron_goi" and t["trang_thai"] == "chua_dat"
    assert t["sl_can"] == float(lenh.so_luong_dat)
    r = client.post(f"/api/thue-gia-cong/viec/{t['viec_id']}/huy-tron-goi", headers=h,
                    json={"version": t["version"], "ly_do": "Khách đổi ý"})
    assert r.status_code == 204, r.text
    assert client.get(f"/api/thue-gia-cong/lenh/{lenh.id}", headers=h).json() == []
