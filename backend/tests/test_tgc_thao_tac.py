"""Một vòng việc thuê gia công trên màn một danh sách (spec 2026-12-24): mang đi, nhận về, tự xong, tính
hụt, còn mang đi tiếp, huỷ lần cuối, làm nhiều việc một lượt là một giao dịch."""
from __future__ import annotations

from datetime import timedelta

import pytest

from app.models.san_xuat import CV_DANG_CHAY, CV_HOAN_THANH, CV_PHAT_HANH
from app.models.stock_request import REQ_NHAP, StockRequest, StockRequestLine
from app.models.thue_gia_cong import TgcDonDong, TgcPhieuGiao, TgcPhieuNhan, TgcViec
from app.repositories.loc_danh_sach import hom_nay_vn
from app.services.stock_request_service import StockRequestService
from app.services.thue_gia_cong import danh_sach_viec as ds
from app.services.thue_gia_cong import thao_tac as tt
from app.services.thue_gia_cong import trang_thai_lenh
from app.services.thue_gia_cong.tron_goi import dat as dat_tron_goi
from tests.gia_cong_fixtures import cv_ten, dung_lenh_gia_cong, ghi_me, giao_sang, lenh_chua_phat, ncc
from tests.thong_bao_helpers import dang_nhap, tao_nguoi
from tests.lenh_sx_fixtures import admin, customer, orders, lsx_svc, sess  # noqa: F401
from tests.test_tgc_phieu_chi import _chi, _h
from tests.test_tgc_phieu_giao import _vat_tu_buoc_thue

_BUOC = [
    ("In", "may", None, 1660, "to"),
    ("Cán màng", "thue_ngoai", None, 1660, "to"),
    ("Bế", "may", None, 1650, "cai"),
]


def _pb(sess, vid):
    sess.expire_all()
    return ds.mot(sess, vid)["phien_ban"]


def _dat(sess, admin, vid, nha):
    tt.dat_nha(sess, user=admin, nha_cung_cap_id=nha.id, ngay_hen_ve=None,
               viec=[{"viec_id": vid, "phien_ban": _pb(sess, vid), "don_gia": 600}])


def _mang(sess, admin, *vids, **them):
    return tt.mang_di(sess, user=admin, viec=[
        {"viec_id": v, "phien_ban": _pb(sess, v), "giao_ban_thanh_pham": True, **them} for v in vids])


def _nhan(sess, admin, vid, dat, hong=0, **them):
    return tt.nhan_ve(sess, user=admin, co_quyen_module=True, viec=[
        {"viec_id": vid, "phien_ban": _pb(sess, vid), "sl_dat": dat, "sl_hong": hong, "noi_ve": "xuong", **them}])


def _huy(sess, admin, vid):
    return tt.huy_lan_cuoi(sess, user=admin, viec_id=vid, phien_ban=_pb(sess, vid), ly_do="Ghi nhầm")["loai"]


def _tt(sess, vid):
    sess.expire_all()
    d = ds.mot(sess, vid)
    return d["tinh_trang"], d["nut"]


@pytest.fixture
def viec(sess, orders, lsx_svc, admin, customer):
    """In (xưởng) → Cán màng (ngoài) → Bế. Đã đặt nhà, tổ In giao sang 1.660 tờ và xong bước."""
    a = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    vid = sess.query(TgcViec).filter_by(lsx_id=a).one().id
    _dat(sess, admin, vid, ncc(sess, "Cán màng Minh Phát"))
    giao_sang(sess, admin, cv_ten(sess, a, "In"), cv_ten(sess, a, "Cán màng"), 1660)
    cv_ten(sess, a, "In").trang_thai = CV_HOAN_THANH
    sess.commit()
    return a, vid


def test_mot_vong_nhan_du_thi_tu_xong(sess, admin, viec):
    a, vid = viec
    assert _tt(sess, vid) == ("di", "di")
    kq = _mang(sess, admin, vid)
    assert kq["lsx_ids"] == [a] and len(kq["ban_giao"]) == 1      # báo tổ In: hàng đã được nhận
    assert _tt(sess, vid) == ("ngoai", "nhan")
    (m,) = tt.nhan_ve_moi(sess, [vid], user=admin, co_quyen_module=True)["viec"]
    assert (m["con_lai"], m["het_la_xong"]) == (1660, True)
    (t,) = trang_thai_lenh.cua_lenh(sess, a)                        # tên nhà là ô riêng, không lặp trong nhãn
    assert (t["nhan"], t["nha_cung_cap_ten"]) == ("Đang ở ngoài 1.660/1.660 tờ in", "Cán màng Minh Phát")
    kq = _nhan(sess, admin, vid, 1650, 10)                          # hỏng 10, không thiếu tờ nào
    assert len(kq["ban_giao"]) == 1
    assert _tt(sess, vid) == ("tra", "tra")
    d = ds.mot(sess, vid)
    assert (d["dat"], d["hong"], d["hut"], d["tien_cong"], len(d["phieu_nhan_cho_tra"])) == (1650, 10, 0, 990000, 1)
    assert cv_ten(sess, a, "Cán màng").trang_thai == CV_HOAN_THANH


def test_bu_hao_khong_chan_so_nhan(sess, admin, viec):
    """Bước cán khai vào 1.992 ra 1.660 (bù hao): mang đi 1.660 thì nhận về được tới đúng 1.660 (chủ chốt 24/12/2026)."""
    a, vid = viec
    cv = cv_ten(sess, a, "Cán màng")
    cv.so_luong_vao, cv.so_luong_ra = 1992, 1660
    sess.commit()
    _mang(sess, admin, vid)
    d = ds.mot(sess, vid)
    assert d["da_mang_di"] == d["con_ngoai"] == 1660
    with pytest.raises(ValueError, match="chỉ còn 1.660"):
        _nhan(sess, admin, vid, 1661)
    _nhan(sess, admin, vid, 1650, khong_ve_nua=True)
    assert ds.mot(sess, vid)["hut"] == 10


def test_bu_hao_mang_du_so_dat_ma_to_truoc_con_lam(sess, admin, viec):
    """Cần 1.992 tờ vào mới ra 1.660. Tổ In còn đang làm, mới giao 1.660 tờ: nhận hết vẫn phải hỏi, không tự đóng."""
    a, vid = viec
    cv = cv_ten(sess, a, "Cán màng")
    cv.so_luong_vao, cv.so_luong_ra = 1992, 1660
    cv_ten(sess, a, "In").trang_thai = CV_DANG_CHAY
    sess.commit()
    _mang(sess, admin, vid)
    with pytest.raises(ValueError, match="tổ trước chưa xong"):
        _nhan(sess, admin, vid, 1660)


@pytest.mark.parametrize("so, he_so, ra", [
    (1000, 4, 4000), (300, 0.333333, 100), (300, 0.666667, 200), (30000, 0.666667, 20000), (301, 0.5, 151),
])
def test_quy_doi_theo_he_so_buoc(so, he_so, ra):
    """Hệ số lưu sáu số lẻ (1/3, 2/3) không được làm lệch một đơn vị; lẻ thật thì làm tròn lên."""
    from app.services.thue_gia_cong import so_lieu

    assert so_lieu.quy_doi_len(so, he_so) == ra


def test_he_so_nhieu_buoc_nhan_dan_va_du_lieu_thieu_he_so():
    from types import SimpleNamespace as B
    from app.services.thue_gia_cong import so_lieu

    can = B(id=1, step_key="can", don_vi_vao="to", don_vi_ra="to", he_so_quy_doi=1, so_luong_vao=1200, so_luong_ra=1100)
    be = B(id=2, step_key="be", don_vi_vao="to", don_vi_ra="cai", he_so_quy_doi=4, so_luong_vao=1100, so_luong_ra=4000)
    be2 = B(id=3, step_key="be", don_vi_vao="to", don_vi_ra="cai", he_so_quy_doi=4, so_luong_vao=1100, so_luong_ra=4000)
    assert so_lieu.he_so_quy_doi([can, be])[0] == 4
    assert so_lieu.he_so_quy_doi([can, be, be2])[0] == 4           # một bước chia hai phân đoạn chỉ nhân một lần
    be.he_so_quy_doi = None                                        # bước cũ chưa có hệ số: theo tỷ lệ kế hoạch
    assert so_lieu.he_so_quy_doi([be])[0] == pytest.approx(4000 / 1100)
    can.he_so_quy_doi = None
    assert so_lieu.he_so_quy_doi([can])[0] == 1


def test_thieu_thi_bat_chon(sess, admin, viec):
    a, vid = viec
    _mang(sess, admin, vid)
    with pytest.raises(ValueError, match="còn 60 tờ in chưa về"):
        _nhan(sess, admin, vid, 1600)
    # Câu hỏi chưa trả lời thì chưa ghi gì.
    assert sess.query(TgcPhieuNhan).count() == 0 and _tt(sess, vid) == ("ngoai", "nhan")
    _nhan(sess, admin, vid, 1000, khong_ve_nua=False)
    assert _tt(sess, vid) == ("ngoai", "nhan") and ds.mot(sess, vid)["con_ngoai"] == 660
    _nhan(sess, admin, vid, 600, khong_ve_nua=True)
    d = ds.mot(sess, vid)
    assert (d["tinh_trang"], d["dat"], d["hut"]) == ("tra", 1600, 60)


def test_khong_ve_nua_so_khong_la_ket_thuc(sess, admin, viec):
    """Còn 60 tờ nhà gia công báo mất: không nhận thêm gì, chỉ kết thúc và tính hụt."""
    _a, vid = viec
    with pytest.raises(ValueError, match="chưa có hàng đi hay về"):
        _nhan(sess, admin, vid, 0, khong_ve_nua=True)
    _mang(sess, admin, vid)
    _nhan(sess, admin, vid, 1600, khong_ve_nua=False)
    with pytest.raises(ValueError, match="gõ số đạt"):
        _nhan(sess, admin, vid, 0)
    _nhan(sess, admin, vid, 0, khong_ve_nua=True)
    assert sess.query(TgcPhieuNhan).count() == 1 and ds.mot(sess, vid)["hut"] == 60
    # Lần kết thúc là một lần ghi riêng, huỷ riêng.
    c = tt.chi_tiet(sess, vid)
    assert [x["loai"] for x in c["lan_ghi"]] == ["xong", "nhan", "di", "dat"] and c["huy_loai"] == "xong"
    assert _huy(sess, admin, vid) == "xong" and _tt(sess, vid) == ("ngoai", "nhan")


def test_to_truoc_chua_xong_thi_hoi_con_mang_di_tiep(sess, orders, lsx_svc, admin, customer):
    a = dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC)
    vid = sess.query(TgcViec).filter_by(lsx_id=a).one().id
    _dat(sess, admin, vid, ncc(sess, "Nhà hai đợt"))
    in_, can = cv_ten(sess, a, "In"), cv_ten(sess, a, "Cán màng")
    giao_sang(sess, admin, in_, can, 1000)
    _mang(sess, admin, vid)
    # Tổ In giao thêm khi đợt đầu còn ở ngoài: vừa nhận về được vừa mang đi tiếp được.
    giao_sang(sess, admin, in_, can, 300)
    d = ds.mot(sess, vid)
    assert (d["tinh_trang"], d["nut"], d["nut_phu"]) == ("ngoai", "nhan", "di")
    assert vid in {x["viec_id"] for x in ds.danh_sach(sess, tinh_trang="di", size=200)["items"]}
    _mang(sess, admin, vid)
    with pytest.raises(ValueError, match="tổ trước chưa xong"):
        _nhan(sess, admin, vid, 1300)
    _nhan(sess, admin, vid, 1300, khong_ve_nua=False)
    d = ds.mot(sess, vid)
    assert (d["tinh_trang"], d["nut"], d["ket_thuc_duoc"]) == ("di", None, True) and d["cho"].startswith("Chờ ")
    # Tổ In kết thúc bước mà không giao thêm: chỉ còn việc kết thúc.
    cv_ten(sess, a, "In").trang_thai = CV_HOAN_THANH
    sess.commit()
    assert _tt(sess, vid) == ("di", "ket_thuc")
    _nhan(sess, admin, vid, 0, khong_ve_nua=True)
    assert _tt(sess, vid) == ("tra", "tra")


def test_huy_tung_lan_nguoc_ve_chua_dat(sess, admin, viec):
    a, vid = viec
    _mang(sess, admin, vid)
    _nhan(sess, admin, vid, 1660)
    c = tt.chi_tiet(sess, vid)
    assert [(x["loai"], x["ket_thuc"], x["la_cuoi"]) for x in c["lan_ghi"]] == [
        ("nhan", True, True), ("di", False, False), ("dat", False, False)]
    assert c["ly_do_khong_huy"] is None
    # Lần nhận làm việc tự xong: huỷ một lần là lùi cả hai.
    assert _huy(sess, admin, vid) == "nhan" and _tt(sess, vid) == ("ngoai", "nhan")
    assert cv_ten(sess, a, "Cán màng").trang_thai == CV_PHAT_HANH
    assert _huy(sess, admin, vid) == "di" and _tt(sess, vid) == ("di", "di")
    assert _huy(sess, admin, vid) == "dat" and _tt(sess, vid) == ("dat", "dat")


def test_huy_bi_khoa_khi_to_sau_da_lam(sess, admin, viec):
    a, vid = viec
    _mang(sess, admin, vid)
    _nhan(sess, admin, vid, 1660)
    ghi_me(sess, cv_ten(sess, a, "Bế"), 300)
    sess.commit()
    assert "đã ghi sản lượng" in tt.chi_tiet(sess, vid)["ly_do_khong_huy"]
    with pytest.raises(ValueError, match="đã ghi sản lượng"):
        _huy(sess, admin, vid)
    assert _tt(sess, vid) == ("tra", "tra")       # không lùi nửa chừng


def test_phien_ban_cu_bi_tu_choi(sess, admin, viec):
    from app.services.thue_gia_cong import TgcXungDot

    _a, vid = viec
    cu = _pb(sess, vid)
    _mang(sess, admin, vid)
    with pytest.raises(TgcXungDot):
        tt.nhan_ve(sess, user=admin, co_quyen_module=True, viec=[
            {"viec_id": vid, "phien_ban": cu, "sl_dat": 1660, "sl_hong": 0, "noi_ve": "xuong"}])


def test_nhieu_viec_mot_luot(sess, orders, lsx_svc, admin, customer):
    nha, khac = ncc(sess, "Nhà chung"), ncc(sess, "Nhà khác")
    lenh = [dung_lenh_gia_cong(sess, orders, lsx_svc, admin, customer, buoc=_BUOC) for _ in range(3)]
    vids = [sess.query(TgcViec).filter_by(lsx_id=a).one().id for a in lenh]
    for vid, n in zip(vids, (nha, nha, khac)):
        _dat(sess, admin, vid, n)
    giao_sang(sess, admin, cv_ten(sess, lenh[0], "In"), cv_ten(sess, lenh[0], "Cán màng"), 1660)
    # Việc thứ hai tổ In chưa giao sang: cả lượt không được ghi.
    with pytest.raises(ValueError, match="chưa bàn giao"):
        _mang(sess, admin, vids[0], vids[1])
    assert sess.query(TgcPhieuGiao).count() == 0 and _tt(sess, vids[0]) == ("di", "di")
    giao_sang(sess, admin, cv_ten(sess, lenh[1], "In"), cv_ten(sess, lenh[1], "Cán màng"), 1660)
    with pytest.raises(ValueError, match="cùng một nhà"):
        _mang(sess, admin, vids[0], vids[2])
    assert len(_mang(sess, admin, vids[0], vids[1])["ban_giao"]) == 2
    assert [_tt(sess, v)[0] for v in vids] == ["ngoai", "ngoai", "di"]


def test_vat_tu_du_tra_kho_o_lan_nhan_cuoi(sess, admin, viec, monkeypatch):
    a, vid = viec
    vt = _vat_tu_buoc_thue(sess, a, tu_lo=False, so_luong=5)
    _mang(sess, admin, vid, vat_tu=[{"lsx_cong_doan_vat_tu_id": vt.id, "so_luong": 5}])
    # Kho chưa xuất: vẫn nhận về được, chưa có gì để trả.
    (m,) = tt.nhan_ve_moi(sess, [vid], user=admin, co_quyen_module=True)["viec"]
    assert m["vat_tu_ngoai"] == []
    req = sess.query(StockRequest).filter(StockRequest.tgc_phieu_giao_id.isnot(None)).one()
    for ln in sess.query(StockRequestLine).filter_by(request_id=req.id):
        ln.sl_da_ung = 5
    sess.commit()
    (m,) = tt.nhan_ve_moi(sess, [vid], user=admin, co_quyen_module=True)["viec"]
    (x,) = m["vat_tu_ngoai"]
    tra = [{**{k: x[k] for k in ("hang_loai", "hang_id", "kho_rong", "kho_dai")}, "so_luong": 1.5}]
    with pytest.raises(ValueError, match="lần nhận cuối"):
        _nhan(sess, admin, vid, 1000, khong_ve_nua=False, tra_ve=tra)
    _nhan(sess, admin, vid, 1660, tra_ve=tra)
    dd = sess.query(TgcDonDong).filter_by(viec_id=vid).one()
    tra_req = sess.query(StockRequest).filter_by(tgc_don_dong_id=dd.id).one()
    assert tra_req.loai == REQ_NHAP
    monkeypatch.setattr(StockRequestService, "kho_da_lap_phieu", lambda self, r: r.id == tra_req.id)
    assert "đã nhập vật tư trả về" in tt.chi_tiet(sess, vid)["ly_do_khong_huy"]


def test_tron_goi_nha_tu_lo_giay(sess, orders, lsx_svc, admin, customer):
    lenh = lenh_chua_phat(sess, orders, lsx_svc, admin, customer)
    vid = dat_tron_goi(sess, user=admin, lsx_id=lenh.id, sl_can=5000, xuong_cap_giay=False).id
    _dat(sess, admin, vid, ncc(sess, "In Tân Phát"))
    assert _tt(sess, vid) == ("ngoai", "nhan")            # không có bước mang đi
    with pytest.raises(ValueError, match="còn 1.000"):
        _nhan(sess, admin, vid, 4000, noi_ve="kho")
    _nhan(sess, admin, vid, 4000, noi_ve="kho", khong_ve_nua=False)
    (m,) = tt.nhan_ve_moi(sess, [vid], user=admin, co_quyen_module=True)["viec"]
    assert (m["con_lai"], m["het_la_xong"]) == (1000, True)
    _nhan(sess, admin, vid, 1000, noi_ve="kho")
    assert _tt(sess, vid) == ("tra", "tra")


def test_tron_goi_khong_ve_nua_thi_tinh_hut_theo_so_dat(sess, orders, lsx_svc, admin, customer):
    lenh = lenh_chua_phat(sess, orders, lsx_svc, admin, customer)
    vid = dat_tron_goi(sess, user=admin, lsx_id=lenh.id, sl_can=5000, xuong_cap_giay=False).id
    _dat(sess, admin, vid, ncc(sess, "In Tân Phát"))
    _nhan(sess, admin, vid, 4900, 20, noi_ve="kho", khong_ve_nua=True)
    d = tt.chi_tiet(sess, vid)
    assert (d["tinh_trang"], d["hut"], d["lan_ghi"][0]["hut"]) == ("tra", 80, 80)


def test_sua_gia_ap_cho_lan_nhan_chua_tra_tien(client, sess, admin, viec):
    """Gõ nhầm giá, nhận xong mới thấy: sửa giá thì tiền công chờ trả đổi theo. Trả tiền xong thì việc
    sang Xong, hết sửa được."""
    _a, vid = viec
    _mang(sess, admin, vid)
    _nhan(sess, admin, vid, 1660)
    tt.sua(sess, user=admin, viec_id=vid, phien_ban=_pb(sess, vid), don_gia=500, ngay_hen_ve=None)
    d = ds.mot(sess, vid)
    assert (d["don_gia"], d["tien_cong"]) == (500, 830000)
    r = _chi(client, _h(client), d["phieu_nhan_cho_tra"], 830000)
    assert r.status_code == 201, r.text
    assert _tt(sess, vid) == ("xong", None)
    c = tt.chi_tiet(sess, vid)
    assert c["lan_ghi"][0]["loai"] == "tra" and c["lan_ghi"][0]["so_tien"] == 830000
    assert "phiếu chi" in c["ly_do_khong_huy"]
    with pytest.raises(ValueError, match="không sửa được nữa"):
        tt.sua(sess, user=admin, viec_id=vid, phien_ban=_pb(sess, vid), don_gia=1, ngay_hen_ve=None)
    xong = ds.danh_sach(sess, tinh_trang="xong")
    assert [x["viec_id"] for x in xong["items"]] == [vid] and xong["facets"]["xong"] == 1
    assert vid not in {x["viec_id"] for x in ds.danh_sach(sess, size=200)["items"]}
    assert ds.danh_sach(sess, tinh_trang="xong", tu_ngay=hom_nay_vn(), den_ngay=hom_nay_vn())["total"] == 1
    assert ds.danh_sach(sess, tinh_trang="xong", den_ngay=hom_nay_vn() - timedelta(days=1))["total"] == 0


def test_hop_nhan_ve_khong_tra_don_gia_cho_to_buoc_sau(client, sess, admin, viec):
    """Tổ trưởng của tổ bước sau mở hộp Nhận về (quyền đi theo ô Xác nhận của tổ) nhưng không có ô Xem
    Thuê gia công: máy chủ không trả đơn giá. Hộp này không hiện đơn giá, ngoại lệ 27/09 chỉ cho người xem
    được màn."""
    a, vid = viec
    _mang(sess, admin, vid)
    to_id = cv_ten(sess, a, "Bế").department_id
    tao_nguoi("to_truong_sau", {f"to_sx_{to_id}": dict(can_read=True, can_confirm_output=True, scope="all")})
    tao_nguoi("ke_hoach_tgc", {"thue_gia_cong": dict(can_read=True, can_handover=True, scope="all")})
    url = f"/api/thue-gia-cong/viec/nhan-ve/moi?viec_id={vid}"

    r = client.get(url, headers=dang_nhap(client, "to_truong_sau"))
    assert r.status_code == 200, r.text
    assert r.json()["viec"][0]["don_gia"] is None
    r = client.get(url, headers=dang_nhap(client, "ke_hoach_tgc"))
    assert r.json()["viec"][0]["don_gia"] == 600
