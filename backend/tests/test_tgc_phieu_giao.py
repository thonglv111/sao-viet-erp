"""Mang đi (phiếu giao gia công, `/viec/mang-di`): bán thành phẩm lấy theo bàn giao tổ bước trước, dải đầu lệnh gõ
số, vật tư xưởng cấp thành đề nghị xuất kho, giấy trọn gói chọn khổ, huỷ trả bàn giao về chờ."""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy.orm import object_session

from app.models.kho_hang import KhoHang
from app.models.lsx import LB_THUE_NGOAI, LsxCongDoan, LsxCongDoanVatTu
from app.models.san_xuat import SanXuatCongViec
from app.models.san_xuat_san_luong import BG_DE_XUAT, BG_XAC_NHAN, SanXuatBanGiao
from app.models.stock_lot import LOT_AVAILABLE, StockLot
from app.models.stock_request import REQ_CANCELLED, REQ_XUAT, StockRequest
from app.models.thue_gia_cong import TgcDonDong, TgcPhieuGiao, TgcPhieuGiaoDong, TgcViec
from app.models.vat_lieu_kho import VatTuInAn
from app.services.lsx_service import LsxConflict
from app.services.stock_request_service import StockRequestService
from app.services.thue_gia_cong import don as don_svc
from app.services.thue_gia_cong import phieu_giao as pg_svc
from app.services.thue_gia_cong.tron_goi import dat as dat_tron_goi
from tests.gia_cong_fixtures import cv_ten, dung_lenh_gia_cong, giao_sang, lenh_chua_phat, ncc
from tests.lenh_sx_fixtures import admin, customer, orders, lsx_svc, sess  # noqa: F401

ADMIN = {"username": "admin", "password": "admin123"}
_BUOC = [
    ("In", "may", None, 1660, "to"),
    ("Cán màng", "thue_ngoai", None, 1660, "to"),
    ("Bế", "may", None, 1650, "cai"),
]
_BUOC_DAU = [
    ("Cán màng", "thue_ngoai", None, 1660, "to"),
    ("Bế", "may", None, 1650, "cai"),
]


def _h(client) -> dict[str, str]:
    r = client.post("/api/auth/login", json=ADMIN)
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _viec(sess, lsx_id) -> TgcViec:
    return sess.query(TgcViec).filter_by(lsx_id=lsx_id).one()


def _don(sess, admin, viec, *, sl=1660):
    return don_svc.tao(sess, user=admin, nha_cung_cap_id=ncc(sess, "NCC phiếu giao").id,
                       ngay_dat=date.today(), dong=[{"viec_id": viec.id, "sl_dat": sl, "don_gia": 600}])


def _lenh_va_don(sess, orders, lsx_svc, admin, customer, buoc=_BUOC):
    a = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=buoc)
    return a, _don(sess, admin, _viec(sess, a))


def _viec_cua(d) -> int:
    return object_session(d).query(TgcDonDong).filter_by(don_id=d.id, huy_luc=None).one().viec_id


def _moi(client, h, d) -> dict:
    r = client.get("/api/thue-gia-cong/viec/mang-di/moi", headers=h, params={"viec_id": _viec_cua(d)})
    assert r.status_code == 200, r.text
    (v,) = r.json()["viec"]
    return v


def _lap(client, h, d, dong: dict):
    vid = _viec_cua(d)
    pb = client.get(f"/api/thue-gia-cong/viec/{vid}", headers=h).json()["phien_ban"]
    return client.post("/api/thue-gia-cong/viec/mang-di", headers=h,
                       json={"viec": [{"viec_id": vid, "phien_ban": pb, **dong}]})


def _pg(sess, d) -> TgcPhieuGiao:
    sess.expire_all()
    return sess.query(TgcPhieuGiao).filter_by(don_id=d.id).order_by(TgcPhieuGiao.id.desc()).first()


def _dong_pg(sess, pg) -> list[TgcPhieuGiaoDong]:
    return sess.query(TgcPhieuGiaoDong).filter_by(phieu_id=pg.id).order_by(TgcPhieuGiaoDong.id).all()


def _huy(client, h, d, ly_do):
    vid = _viec_cua(d)
    pb = client.get(f"/api/thue-gia-cong/viec/{vid}", headers=h).json()["phien_ban"]
    return client.post(f"/api/thue-gia-cong/viec/{vid}/huy-lan-cuoi", headers=h, json={"phien_ban": pb, "ly_do": ly_do})


def _vat_tu_buoc_thue(sess, lsx_id, *, tu_lo: bool, so_luong=5.0) -> LsxCongDoanVatTu:
    m = VatTuInAn(ma=f"VT-PG-{lsx_id}-{int(tu_lo)}", ten="Màng BOPP bóng", don_vi_gia="kg", active=True)
    sess.add(m)
    sess.flush()
    buoc = sess.query(LsxCongDoan).filter_by(lsx_id=lsx_id, loai_buoc=LB_THUE_NGOAI).one()
    vt = LsxCongDoanVatTu(lsx_cong_doan_id=buoc.id, hang_loai="vat_tu", vat_tu_id=m.id,
                          vat_tu_ma_snapshot=m.ma, vat_tu_ten_snapshot=m.ten, don_vi_snapshot="kg",
                          so_luong=so_luong, ncc_tu_lo=tu_lo)
    sess.add(vt)
    sess.commit()
    return vt


def _giao_in_sang_can(sess, admin, a, sl=1600) -> dict:
    return giao_sang(sess, admin, cv_ten(sess, a, "In"), cv_ten(sess, a, "Cán màng"), sl)


def test_dien_san_ban_thanh_pham_theo_ban_giao(client, sess, orders, lsx_svc, admin, customer):
    a, d = _lenh_va_don(sess, orders, lsx_svc, admin, customer)
    _giao_in_sang_can(sess, admin, a, 1600)
    h = _h(client)
    dong = _moi(client, h, d)
    btp = dong["ban_thanh_pham"]
    assert [b["so_luong"] for b in btp["ban_giao"]] == [1600] and not btp["go_tay"]
    r = _lap(client, h, d, {"giao_ban_thanh_pham": True})
    assert r.status_code == 200, r.text
    pg = _pg(sess, d)
    assert pg.ma.startswith("GG")
    assert [(x.loai, float(x.so_luong), bool(x.ban_giao_id)) for x in _dong_pg(sess, pg)] == [("ban_thanh_pham", 1600, True)]
    assert sess.query(SanXuatBanGiao).filter_by(dich_cong_viec_id=cv_ten(sess, a, "Cán màng").id).one().trang_thai \
        == BG_XAC_NHAN
    v = client.get(f"/api/thue-gia-cong/viec/{_viec_cua(d)}", headers=h).json()
    assert (v["tinh_trang"], v["nut"], v["con_ngoai"]) == ("ngoai", "nhan", 1600)
    assert [(x["loai"], x["ma"]) for x in v["lan_ghi"]] == [("di", pg.ma), ("dat", d.ma)]


def test_khong_go_tay_khi_co_ban_giao(client, sess, orders, lsx_svc, admin, customer):
    a, d = _lenh_va_don(sess, orders, lsx_svc, admin, customer)
    _giao_in_sang_can(sess, admin, a, 1600)
    h = _h(client)
    dong = _moi(client, h, d)
    r = _lap(client, h, d, {"giao_ban_thanh_pham": True, "sl_go": 2000})
    assert r.status_code == 400 and "không gõ tay" in r.json()["detail"]


def test_cho_buoc_truoc_chua_giao_duoc(client, sess, orders, lsx_svc, admin, customer):
    a, d = _lenh_va_don(sess, orders, lsx_svc, admin, customer)
    h = _h(client)
    dong = _moi(client, h, d)
    assert dong["ban_thanh_pham"]["cho_buoc_truoc"] is True
    r = _lap(client, h, d, {"giao_ban_thanh_pham": True, "sl_go": 100})
    assert r.status_code == 400 and "chưa bàn giao" in r.json()["detail"]


def test_dai_dau_lenh_go_so(client, sess, orders, lsx_svc, admin, customer):
    a, d = _lenh_va_don(sess, orders, lsx_svc, admin, customer, buoc=_BUOC_DAU)
    h = _h(client)
    dong = _moi(client, h, d)
    assert dong["ban_thanh_pham"]["go_tay"] is True
    r = _lap(client, h, d, {"giao_ban_thanh_pham": True})
    assert r.status_code == 400 and "Nhập số" in r.json()["detail"]
    r = _lap(client, h, d, {"giao_ban_thanh_pham": True, "sl_go": 1660})
    assert r.status_code == 200, r.text
    assert [(float(x.so_luong), x.ban_giao_id) for x in _dong_pg(sess, _pg(sess, d))] == [(1660, None)]


def test_vat_tu_xuong_cap_thanh_de_nghi_xuat(client, sess, orders, lsx_svc, admin, customer):
    a, d = _lenh_va_don(sess, orders, lsx_svc, admin, customer, buoc=_BUOC_DAU)
    vt = _vat_tu_buoc_thue(sess, a, tu_lo=False, so_luong=5)
    h = _h(client)
    dong = _moi(client, h, d)
    (v,) = dong["vat_tu"]
    assert v["lsx_cong_doan_vat_tu_id"] == vt.id and v["dinh_muc"] == 5 and v["goi_y"] == 5
    # Vượt định mức không chặn — bù hao người giao quyết.
    r = _lap(client, h, d, {"vat_tu": [{"lsx_cong_doan_vat_tu_id": vt.id, "so_luong": 6}]})
    assert r.status_code == 200, r.text
    req = sess.query(StockRequest).filter_by(tgc_phieu_giao_id=_pg(sess, d).id).one()
    assert req.loai == REQ_XUAT
    assert [(float(l.sl_de_nghi), l.lsx_id) for l in req.lines] == [(6.0, a)]
    (v,) = _moi(client, h, d)["vat_tu"]
    assert v["da_giao"] == 6 and v["goi_y"] == 0


def test_vat_tu_kem_ton_kho_va_gac_quyen(client, sess, orders, lsx_svc, admin, customer):
    """Hộp giao hàng hiện tồn của từng vật tư xưởng cấp (cùng đơn vị gốc với dòng đề nghị xuất), chỉ
    cộng các kho người xem được; không xem được kho nào thì số không rời máy chủ."""
    a, d = _lenh_va_don(sess, orders, lsx_svc, admin, customer, buoc=_BUOC_DAU)
    vt = _vat_tu_buoc_thue(sess, a, tu_lo=False, so_luong=5)
    kho = sess.query(KhoHang).first()
    if kho is None:
        kho = KhoHang(ma="K-PG", ten="Kho test phiếu giao")
        sess.add(kho)
        sess.flush()
    for i, sl in enumerate((3.0, 4.5)):
        sess.add(StockLot(hang_loai="vat_tu", hang_id=int(vt.vat_tu_id), kho_id=kho.id, ma_lo=f"LO-PG-{i}",
                          sl_ban_dau=sl, sl_con_lai=sl, ngay_nhap=date.today(), trang_thai=LOT_AVAILABLE,
                          don_vi_goc="kg", kho_rong=0, kho_dai=0))
    sess.commit()
    r = client.get("/api/thue-gia-cong/viec/mang-di/moi", headers=_h(client), params={"viec_id": _viec_cua(d)}).json()
    # Qua API: số tồn tuỳ dòng quyền kho của vai admin trong DB test — chỉ kiểm trường có mặt.
    assert "xem_ton" in r and "ton" in r["viec"][0]["vat_tu"][0]
    assert pg_svc.du_lieu_moi(sess, d.id, kho_xem={kho.id})["dong"][0]["vat_tu"][0]["ton"] == 7.5
    assert pg_svc.du_lieu_moi(sess, d.id, kho_xem={kho.id + 999})["dong"][0]["vat_tu"][0]["ton"] == 0
    kin = pg_svc.du_lieu_moi(sess, d.id, kho_xem=set())
    assert kin["xem_ton"] is False and kin["dong"][0]["vat_tu"][0]["ton"] is None


def test_vat_tu_tu_lo_khong_co_dong(client, sess, orders, lsx_svc, admin, customer):
    a, d = _lenh_va_don(sess, orders, lsx_svc, admin, customer, buoc=_BUOC_DAU)
    vt = _vat_tu_buoc_thue(sess, a, tu_lo=True)
    h = _h(client)
    dong = _moi(client, h, d)
    assert dong["vat_tu"] == []
    r = _lap(client, h, d, {"vat_tu": [{"lsx_cong_doan_vat_tu_id": vt.id, "so_luong": 1}]})
    assert r.status_code == 400 and "tự lo" in r.json()["detail"]


def test_giay_tron_goi_chon_kho(client, sess, orders, lsx_svc, admin, customer):
    lenh = lenh_chua_phat(sess, orders, lsx_svc, admin, customer)
    v = dat_tron_goi(sess, user=admin, lsx_id=lenh.id, sl_can=5000, xuong_cap_giay=True)
    d = _don(sess, admin, v, sl=5000)
    h = _h(client)
    dong = _moi(client, h, d)
    assert dong["ban_thanh_pham"] is None
    g = dong["giay"]
    assert g["giay_id"] and g["kho"], g
    assert all(k["ton"] is None for k in pg_svc.du_lieu_moi(sess, d.id, kho_xem=set())["dong"][0]["giay"]["kho"])
    kho = g["kho"][0]
    r = _lap(client, h, d, {"giay": {"kho_rong": kho["kho_rong"], "kho_dai": kho["kho_dai"], "so_luong": 500}})
    assert r.status_code == 200, r.text
    pg = _pg(sess, d)
    (x,) = _dong_pg(sess, pg)
    assert x.loai == "vat_tu" and float(x.so_luong) == 500 and x.kho_rong == kho["kho_rong"]
    req = sess.query(StockRequest).filter_by(tgc_phieu_giao_id=pg.id).one()
    assert [(l.hang_loai, int(l.hang_id), float(l.sl_de_nghi)) for l in req.lines] == [("giay", g["giay_id"], 500.0)]


def test_chon_cap_giay_luc_dat(client, sess, orders, lsx_svc, admin, customer):
    """Lệnh chỉ gắn cờ trọn gói; xưởng cấp giấy hay nhà gia công tự lo chọn ở hộp Đặt nhà. Đổi ý thì huỷ
    đặt rồi đặt lại."""
    lenh = lenh_chua_phat(sess, orders, lsx_svc, admin, customer)
    vid = dat_tron_goi(sess, user=admin, lsx_id=lenh.id, sl_can=5000, xuong_cap_giay=True).id
    h = _h(client)
    nha = ncc(sess, "NCC cấp giấy").id
    sess.commit()

    def xem():
        return client.get(f"/api/thue-gia-cong/viec/{vid}", headers=h).json()

    def dat(cap):
        r = client.post("/api/thue-gia-cong/viec/dat-nha", headers=h, json={"nha_cung_cap_id": nha, "viec": [
            {"viec_id": vid, "phien_ban": xem()["phien_ban"], "don_gia": 100, "xuong_cap_giay": cap}]})
        assert r.status_code == 200, r.text
        return xem()

    v = dat(False)
    assert (v["xuong_cap_giay"], v["tinh_trang"], v["nut"]) == (False, "ngoai", "nhan")
    r = client.post(f"/api/thue-gia-cong/viec/{vid}/huy-lan-cuoi", headers=h,
                    json={"phien_ban": v["phien_ban"], "ly_do": "Đổi ý, xưởng cấp giấy"})
    assert r.status_code == 200, r.text
    assert xem()["tinh_trang"] == "dat"
    v = dat(True)
    assert (v["xuong_cap_giay"], v["tinh_trang"], v["nut"]) == (True, "di", "di")
    moi = client.get("/api/thue-gia-cong/viec/mang-di/moi", headers=h, params={"viec_id": vid}).json()["viec"][0]
    kho = moi["giay"]["kho"][0]
    r = client.post("/api/thue-gia-cong/viec/mang-di", headers=h, json={"viec": [
        {"viec_id": vid, "phien_ban": v["phien_ban"],
         "giay": {"kho_rong": kho["kho_rong"], "kho_dai": kho["kho_dai"], "so_luong": 10}}]})
    assert r.status_code == 200, r.text
    assert xem()["tinh_trang"] == "ngoai"


def test_huy_phieu_giao_tra_ban_giao_ve_cho(client, sess, orders, lsx_svc, admin, customer):
    a, d = _lenh_va_don(sess, orders, lsx_svc, admin, customer)
    vt = _vat_tu_buoc_thue(sess, a, tu_lo=False)
    _giao_in_sang_can(sess, admin, a, 1600)
    h = _h(client)
    dong = _moi(client, h, d)
    r = _lap(client, h, d, {"giao_ban_thanh_pham": True,
                                 "vat_tu": [{"lsx_cong_doan_vat_tu_id": vt.id, "so_luong": 5}]})
    assert r.status_code == 200, r.text
    r = _huy(client, h, d, "Giao nhầm nhà")
    assert r.status_code == 200, r.text
    sess.expire_all()
    pg = sess.query(TgcPhieuGiao).filter_by(don_id=d.id).one()
    assert pg.huy_luc is not None and pg.ly_do_huy == "Giao nhầm nhà"
    bg = sess.query(SanXuatBanGiao).filter_by(dich_cong_viec_id=cv_ten(sess, a, "Cán màng").id).one()
    assert bg.trang_thai == BG_DE_XUAT and bg.xac_nhan_luc is None
    assert sess.query(StockRequest).filter_by(tgc_phieu_giao_id=pg.id).one().trang_thai == REQ_CANCELLED
    dong = _moi(client, h, d)
    assert [b["so_luong"] for b in dong["ban_thanh_pham"]["ban_giao"]] == [1600]
    assert dong["vat_tu"][0]["da_giao"] == 0
    assert client.get(f"/api/thue-gia-cong/viec/{_viec_cua(d)}", headers=h).json()["tinh_trang"] == "di"


def test_huy_phieu_giao_kho_da_xuat_bi_chan(client, sess, orders, lsx_svc, admin, customer, monkeypatch):
    a, d = _lenh_va_don(sess, orders, lsx_svc, admin, customer, buoc=_BUOC_DAU)
    vt = _vat_tu_buoc_thue(sess, a, tu_lo=False)
    h = _h(client)
    dong = _moi(client, h, d)
    r = _lap(client, h, d, {"vat_tu": [{"lsx_cong_doan_vat_tu_id": vt.id, "so_luong": 5}]})
    assert r.status_code == 200, r.text
    monkeypatch.setattr(StockRequestService, "kho_da_lap_phieu", lambda self, req: True)
    assert "Kho đã xuất vật tư" in client.get(
        f"/api/thue-gia-cong/viec/{_viec_cua(d)}", headers=h).json()["ly_do_khong_huy"]
    r = _huy(client, h, d, "Đổi ý")
    assert r.status_code == 400 and "Kho đã xuất vật tư" in r.json()["detail"]


def test_chan_doi_y_tu_lo_sau_khi_giao(client, sess, orders, lsx_svc, admin, customer):
    """Đổi tick "Nhà gia công tự lo" sau khi đã xuất vật tư là bất khả: lệnh đã phát hành thì không sửa
    routing, còn thu hồi gói thì bị chặn vì việc đang nằm trong đơn sống. Bài này chốt cả hai cửa —
    gỡ một cửa thì dòng phiếu giao mất dấu dòng định mức."""
    from app.services.thue_gia_cong.viec import chan_thu_hoi

    a, d = _lenh_va_don(sess, orders, lsx_svc, admin, customer, buoc=_BUOC_DAU)
    vt = _vat_tu_buoc_thue(sess, a, tu_lo=False)
    h = _h(client)
    dong = _moi(client, h, d)
    assert _lap(client, h, d, {"vat_tu": [{"lsx_cong_doan_vat_tu_id": vt.id, "so_luong": 5}]}).status_code == 200
    sess.expire_all()
    with pytest.raises(LsxConflict, match="đã phát hành"):
        lsx_svc.replace_routing(lsx_id=a, rows_in=[], actor=admin)
    sess.rollback()
    goi_id = sess.query(SanXuatCongViec).filter_by(lsx_id=a, ten_cong_doan="Cán màng").one().goi_id
    assert d.ma in (chan_thu_hoi(sess, goi_id=goi_id) or "")


def test_toast_san_sang_giao(sess, orders, lsx_svc, admin, customer):
    a = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    res = _giao_in_sang_can(sess, admin, a, 1000)
    can = sess.query(SanXuatCongViec).filter_by(lsx_id=a, ten_cong_doan="Cán màng").one()
    assert res["su_kien"] == "san_sang_giao" and res["tgc_viec_id"] == can.tgc_viec_id
    assert res["lsx_ma"]
