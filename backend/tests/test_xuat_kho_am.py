"""Xuất kho âm (Sao Việt Nhật) — docs/superpowers/plans/2026-12-11-xuat-kho-am.md.

Kho chưa nhập tồn vẫn xuất được giấy và vật tư. Phần xuất quá tồn là DÒNG phiếu xuất đã ghi sổ mà
`lot_id` trống; hàng về sau tự gắn lô vào. Cờ `xuat_kho_am` tắt thì mọi thứ y như cũ.
"""
from __future__ import annotations

from datetime import date

import pytest

from app.config import get_settings
from app.db import SessionLocal
from app.models.stock_lot import StockLot
from app.models.stock_request import StockRequest, StockRequestLine
from app.models.stock_voucher import StockVoucher, StockVoucherLine
from app.models.vat_lieu_kho import VatTuInAn
from app.models.vat_tu_giu_cho import VatTuGiuCho
from app.phan_he import tat
from app.repositories.stock_voucher_repo import StockVoucherRepository
from app.services.danh_muc_tham_chieu import tham_chieu
from tests.test_kho_de_nghi import _admin, _approved_request, _login, _mk_material, _nhap, _setup
from tests.test_kho_khong_n_cong_1 import _so_cau
from tests.test_kho_lo_giay import _de_nghi, _don_vi, _dong, _giay
from tests.test_kho_lo_giay import _nhap as _nhap_giay
from tests.test_kho_nhap_tay import _nguoi, _them


# --- Cờ bật ------------------------------------------------------------------

def test_co_xuat_kho_am_mac_dinh_tat(monkeypatch):
    monkeypatch.setattr(get_settings(), "phan_he_bat", "")
    monkeypatch.setattr(get_settings(), "xuat_kho_am", False)
    assert tat("xuat_kho_am") is True


def test_co_xuat_kho_am_bat_bang_env_rieng(monkeypatch):
    monkeypatch.setattr(get_settings(), "phan_he_bat", "")
    monkeypatch.setattr(get_settings(), "xuat_kho_am", True)
    assert tat("xuat_kho_am") is False


# --- Đồ nghề ----------------------------------------------------------------

@pytest.fixture
def bat_am(monkeypatch):
    monkeypatch.setattr(get_settings(), "xuat_kho_am", True)


@pytest.fixture
def tat_am(monkeypatch):
    monkeypatch.setattr(get_settings(), "phan_he_bat", "")
    monkeypatch.setattr(get_settings(), "xuat_kho_am", False)


def _lap(client, kho_id, req, lines, *, mong=201):
    """Lập phiếu cho dòng đầu của yêu cầu; mỗi phần tử `lines` là phần thêm của một dòng phiếu."""
    r = client.post("/api/kho/phieu", headers=_login(client, "t_thukho"), json={
        "request_id": req["id"], "kho_id": kho_id,
        "lines": [{"request_line_id": req["lines"][0]["id"], **ln} for ln in lines],
    })
    assert r.status_code == mong, r.text
    return r.json()


def _ghi_so(client, vid, *, cho_am=False):
    return client.post(f"/api/kho/phieu/{vid}/ghi-so", headers=_login(client, "t_thukho"),
                       params={"cho_am": "true"} if cho_am else {})


def _lo_cua(mat):
    with SessionLocal() as db:
        return [(lo.id, float(lo.sl_con_lai)) for lo in db.query(StockLot).filter(
            StockLot.hang_loai == mat[0], StockLot.hang_id == mat[1]).order_by(StockLot.id)]


def _dong_phieu(vid):
    """`[(lot_id, so_luong, sl_goc)]` đọc thẳng DB — API gộp các dòng lô lẻ thành một."""
    with SessionLocal() as db:
        return [(ln.lot_id, float(ln.so_luong), float(ln.sl_goc)) for ln in db.query(StockVoucherLine)
                .filter(StockVoucherLine.voucher_id == vid).order_by(StockVoucherLine.id)]


def _yc(client, kho_id, mat, qty):
    return _approved_request(client, kho_id=kho_id, loai="XUAT", mat_id=mat, qty=qty)


def _xuat_am(client, kho_id, mat, qty) -> int:
    """Xuất `qty` không chọn lô, đồng ý xuất âm. Trả id phiếu đã ghi sổ."""
    v = _lap(client, kho_id, _yc(client, kho_id, mat, qty), [{"so_luong": qty}])
    r = _ghi_so(client, v["id"], cho_am=True)
    assert r.status_code == 200, r.text
    return v["id"]


# --- Lập phiếu và ghi sổ xuất âm ---------------------------------------------

def test_kho_30_xuat_100_hoi_truoc_roi_moi_am(client, bat_am):
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=30, gia=10_000)
    ((lot_id, _),) = _lo_cua(mat)
    req = _yc(client, kho_id, mat, 100)
    v = _lap(client, kho_id, req, [{"so_luong": 100, "lot_id": lot_id}])

    r = _ghi_so(client, v["id"])
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == "Vật tư GY-KHO-1: kho thiếu 70 tờ, xuất sẽ âm."
    # Câu hỏi không để lại gì trong DB.
    assert _lo_cua(mat) == [(lot_id, 30.0)]
    assert _dong_phieu(v["id"]) == [(lot_id, 100.0, 100.0)]
    with SessionLocal() as db:
        assert db.get(StockVoucher, v["id"]).trang_thai == "draft"
        assert float(db.get(StockRequestLine, req["lines"][0]["id"]).sl_da_ung) == 0

    r = _ghi_so(client, v["id"], cho_am=True)
    assert r.status_code == 200, r.text
    assert r.json()["trang_thai"] == "posted"
    assert _dong_phieu(v["id"]) == [(lot_id, 30.0, 30.0), (None, 70.0, 70.0)]
    assert _lo_cua(mat) == [(lot_id, 0.0)]
    with SessionLocal() as db:
        assert db.get(StockRequest, req["id"]).trang_thai == "done"


def test_ma_chua_nhap_bao_gio_xuat_duoc(client, bat_am):
    kho_id, mat = _setup(client)
    v = _lap(client, kho_id, _yc(client, kho_id, mat, 40), [{"so_luong": 40}])
    assert _ghi_so(client, v["id"]).status_code == 409
    assert _ghi_so(client, v["id"], cho_am=True).status_code == 200
    assert _dong_phieu(v["id"]) == [(None, 40.0, 40.0)]


def test_dong_khong_lo_lay_lo_dang_co_truoc_roi_moi_am(client, bat_am):
    """Nháp lập lúc kho trống, tới lúc ghi sổ hàng đã về: lấy lô, chỉ phần còn thiếu mới âm."""
    kho_id, mat = _setup(client)
    v = _lap(client, kho_id, _yc(client, kho_id, mat, 100), [{"so_luong": 100}])
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=100, gia=10_000)
    ((lot_id, _),) = _lo_cua(mat)
    # Hàng về đủ thì không còn gì phải hỏi. (Lượt nhập ở trên không bù vì phiếu này còn nháp.)
    r = _ghi_so(client, v["id"])
    assert r.status_code == 200, r.text
    assert _dong_phieu(v["id"]) == [(lot_id, 100.0, 100.0)]
    assert _lo_cua(mat) == [(lot_id, 0.0)]


def test_nhap_cu_ton_da_giam_thi_hoi_khong_am_ngam_khong_ket_phieu(client, bat_am):
    """Điều dễ sai 1: lúc lập còn 100, lúc ghi sổ còn 30."""
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=100, gia=10_000)
    ((lot_id, _),) = _lo_cua(mat)
    cu = _lap(client, kho_id, _yc(client, kho_id, mat, 100), [{"so_luong": 100, "lot_id": lot_id}])
    chen = _lap(client, kho_id, _yc(client, kho_id, mat, 70), [{"so_luong": 70, "lot_id": lot_id}])
    assert _ghi_so(client, chen["id"]).status_code == 200

    r = _ghi_so(client, cu["id"])
    assert r.status_code == 409 and "kho thiếu 70 tờ" in r.json()["detail"]
    assert _lo_cua(mat) == [(lot_id, 30.0)]
    assert _ghi_so(client, cu["id"], cho_am=True).status_code == 200
    assert _dong_phieu(cu["id"]) == [(lot_id, 30.0, 30.0), (None, 70.0, 70.0)]


def test_hai_dong_cung_mot_lo_chi_tru_dung_so_lo_co(client, bat_am):
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=50, gia=10_000)
    ((lot_id, _),) = _lo_cua(mat)
    v = _lap(client, kho_id, _yc(client, kho_id, mat, 80),
             [{"so_luong": 40, "lot_id": lot_id}, {"so_luong": 40, "lot_id": lot_id}])
    assert _ghi_so(client, v["id"], cho_am=True).status_code == 200
    assert _lo_cua(mat) == [(lot_id, 0.0)]
    assert _dong_phieu(v["id"]) == [(lot_id, 40.0, 40.0), (lot_id, 10.0, 10.0), (None, 30.0, 30.0)]


def test_thanh_pham_van_chan_nhu_cu(client, bat_am, monkeypatch):
    # Chỉ bỏ luật "thành phẩm chỉ ra từ Kho thành phẩm" để thử đúng cửa xuất âm.
    monkeypatch.setattr("app.services.kho_thanh_pham.id_kho_thanh_pham", lambda db: None)
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=5, gia=10_000)
    ((lot_id, _),) = _lo_cua(mat)
    req = _yc(client, kho_id, mat, 10)
    with SessionLocal() as db:
        db.get(VatTuInAn, mat[1]).la_thanh_pham = True
        db.commit()
    v = _lap(client, kho_id, req, [{"so_luong": 10, "lot_id": lot_id}])
    loi = _ghi_so(client, v["id"], cho_am=True)
    assert loi.status_code == 400 and "chỉ còn 5 — không đủ để xuất" in loi.json()["detail"]
    khong_lo = _lap(client, kho_id, req, [{"so_luong": 10}], mong=400)
    assert "Phiếu xuất phải chọn lô" in khong_lo["detail"]


def test_dieu_chuyen_van_phai_chon_lo(client, bat_am):
    kho_id, mat = _setup(client)
    req = _yc(client, kho_id, mat, 10)
    with SessionLocal() as db:
        db.get(StockRequest, req["id"]).dieu_chuyen = True
        db.commit()
    loi = _lap(client, kho_id, req, [{"so_luong": 10}], mong=400)
    assert "Phiếu xuất phải chọn lô" in loi["detail"]


def test_co_tat_thi_y_nhu_cu(client, tat_am):
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=5, gia=10_000)
    ((lot_id, _),) = _lo_cua(mat)
    req = _yc(client, kho_id, mat, 10)
    loi = _lap(client, kho_id, req, [{"so_luong": 10}], mong=400)
    assert loi["detail"] == "Phiếu xuất phải chọn lô — giá vốn tính đích danh theo lô."
    v = _lap(client, kho_id, req, [{"so_luong": 10, "lot_id": lot_id}])
    r = _ghi_so(client, v["id"], cho_am=True)      # gửi cờ cũng không qua
    assert r.status_code == 400
    assert r.json()["detail"] == "Vật tư GY-KHO-1 chỉ còn 5 — không đủ để xuất. Kho không cho xuất âm."


def test_lan_phan_lenh_khac_giu_thi_hoi_roi_qua(client, bat_am):
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=100, gia=10_000)
    ((lot_id, _),) = _lo_cua(mat)
    with SessionLocal() as db:
        db.add(VatTuGiuCho(hang_loai=mat[0], hang_id=mat[1], don_vi_goc="to", lsx_id=999,
                           so_luong=80, nguon="kho"))
        db.commit()
    v = _lap(client, kho_id, _yc(client, kho_id, mat, 30),
             [{"so_luong": 30, "lot_id": lot_id, "ly_do": None}])
    r = _ghi_so(client, v["id"])
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == "Vật tư GY-KHO-1: lấn 10 tờ lệnh khác đang giữ."
    assert _lo_cua(mat) == [(lot_id, 100.0)]
    assert _ghi_so(client, v["id"], cho_am=True).status_code == 200
    assert _lo_cua(mat) == [(lot_id, 70.0)]


def test_giay_thieu_kho_phai_ghi_kho_moi_xuat_qua_ton(client, bat_am):
    kho_id, _ = _setup(client)
    _don_vi()
    g = _giay()
    r = _de_nghi(client, kho_id, "XUAT", [_dong(g, dvt="kg", sl=50)])
    assert r.status_code == 201, r.text
    req = r.json()
    loi = _lap(client, kho_id, req, [{"so_luong": 50}], mong=400)
    assert loi["detail"] == "Giấy C-300 chưa có khổ, ghi khổ rồi mới xuất quá tồn được."
    v = _lap(client, kho_id, req, [{"so_luong": 50, "kho_rong": 1000}])
    r = _ghi_so(client, v["id"])
    assert r.status_code == 409
    assert r.json()["detail"] == "Giấy C-300, khổ 1000 mm: kho thiếu 50 kg, xuất sẽ âm."
    assert _ghi_so(client, v["id"], cho_am=True).status_code == 200
    with SessionLocal() as db:
        (ln,) = db.query(StockVoucherLine).filter(StockVoucherLine.voucher_id == v["id"]).all()
        assert (ln.lot_id, ln.don_vi_goc, ln.kho_rong, ln.kho_dai) == (None, "kg", 1000, 0)


def test_giay_ghi_kho_hai_canh_luc_xuat_thi_dem_theo_to_nen_hang_ve_bu_duoc(client, bat_am):
    """Yêu cầu theo kg, chưa có khổ; người kho ghi khổ tờ trên phiếu. Phần âm phải đếm cùng đơn vị với
    hàng nhập về (tờ), không thì không bao giờ được bù."""
    kho_id, _ = _setup(client)
    _don_vi()
    g = _giay()
    req = _de_nghi(client, kho_id, "XUAT", [_dong(g, dvt="kg", sl=30)]).json()
    v = _lap(client, kho_id, req, [{"so_luong": 30, "kho_rong": 700, "kho_dai": 1000}])
    r = _ghi_so(client, v["id"], cho_am=True)
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        (ln,) = db.query(StockVoucherLine).filter(StockVoucherLine.voucher_id == v["id"]).all()
        assert (ln.don_vi_goc, float(ln.so_luong)) == ("to", 30.0)
        sl_to = float(ln.sl_goc)
    assert sl_to == pytest.approx(30 / (0.7 * 1.0 * 0.3), abs=1e-3)

    _nhap_giay(client, kho_id, _dong(g, dvt="kg", sl=100, kr=700, kd=1000, gia=20_000))
    ((lot_id, con),) = _lo_cua(("giay", g))
    assert _dong_phieu(v["id"]) == [(lot_id, 30.0, sl_to)]
    assert _con_am(kho_id) == 0


def test_tach_dong_khong_lam_doi_tong_so_luong():
    """Điều dễ sai 2 (phần làm tròn): phần sau = tổng − phần trước; không phần nào về 0."""
    from app.services.stock_voucher_service import chia_so_luong

    assert chia_so_luong(100, 100, 60) == (60.0, 40.0)
    a, b = chia_so_luong(1, 500, 333.3333)          # 1 ram = 500 tờ
    assert (a, b) == (0.67, 0.33) and round(a + b, 2) == 1
    assert chia_so_luong(0.5, 250, 0.1) == (0.01, 0.49)
    assert chia_so_luong(0.5, 250, 249.9) == (0.49, 0.01)
    assert chia_so_luong(0.01, 5, 2) is None        # dòng gốc ≤ 0,01 thì không tách


# --- Hàng về tự bù, điều chỉnh xuất, trả vật tư thừa -------------------------

def _dieu_chinh(client, vid, so_moi):
    dong_dau = client.get(f"/api/kho/phieu/{vid}", headers=_login(client, "t_thukho")).json()["lines"][0]
    r = client.post(f"/api/kho/phieu/{vid}/dieu-chinh-xuat", headers=_login(client, "t_thukho"),
                    json={"lines": [{"line_id": dong_dau["id"], "so_luong_moi": so_moi}], "ly_do": "xuất nhầm"})
    assert r.status_code == 200, r.text


def test_nhap_60_roi_80_bu_dong_am_100(client, bat_am):
    """Điều dễ sai 2: tách 60 + 40, lô sau còn 40, Σ số lượng của phiếu không đổi."""
    kho_id, mat = _setup(client)
    vid = _xuat_am(client, kho_id, mat, 100)

    _nhap(client, kho_id=kho_id, mat_id=mat, qty=60, gia=10_000)
    ((lo1, con1),) = _lo_cua(mat)
    assert con1 == 0
    assert _dong_phieu(vid) == [(lo1, 60.0, 60.0), (None, 40.0, 40.0)]

    _nhap(client, kho_id=kho_id, mat_id=mat, qty=80, gia=12_000)
    (_, (lo2, con2)) = _lo_cua(mat)
    assert con2 == 40
    assert _dong_phieu(vid) == [(lo1, 60.0, 60.0), (lo2, 40.0, 40.0)]
    assert sum(d[1] for d in _dong_phieu(vid)) == 100


def test_bu_don_vi_khac_khong_lech_tong_so_luong(client, bat_am):
    """Dòng khai 1 ram (= 500 tờ), hàng về 333 tờ: hai phần cộng lại vẫn đúng 1 ram, 500 tờ."""
    kho_id, mat = _setup(client)
    r = client.post("/api/kho/de-nghi", headers=_login(client, "t_denghi"), json={
        "loai": "XUAT", "kho_id": kho_id,
        "lines": [{"hang_loai": mat[0], "hang_id": mat[1], "dvt": "ram", "sl_de_nghi": 1}]})
    v = _lap(client, kho_id, r.json(), [{"so_luong": 1}])
    assert _ghi_so(client, v["id"], cho_am=True).status_code == 200
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=333, gia=10_000)
    d = _dong_phieu(v["id"])
    assert [x[1] for x in d] == [0.67, 0.33]
    assert [x[2] for x in d] == [333.0, 167.0]


def test_bu_phieu_cu_truoc(client, bat_am):
    kho_id, mat = _setup(client)
    dau = _xuat_am(client, kho_id, mat, 30)
    sau = _xuat_am(client, kho_id, mat, 50)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=40, gia=10_000)
    ((lo, con),) = _lo_cua(mat)
    assert con == 0
    assert _dong_phieu(dau) == [(lo, 30.0, 30.0)]
    assert _dong_phieu(sau) == [(lo, 10.0, 10.0), (None, 40.0, 40.0)]


def test_khac_kho_giay_thi_khong_bu(client, bat_am):
    kho_id, _ = _setup(client)
    _don_vi()
    g = _giay()
    req = _de_nghi(client, kho_id, "XUAT", [_dong(g, dvt="kg", sl=50, kr=1000)]).json()
    v = _lap(client, kho_id, req, [{"so_luong": 50}])
    assert _ghi_so(client, v["id"], cho_am=True).status_code == 200

    _nhap_giay(client, kho_id, _dong(g, dvt="kg", sl=80, kr=900, gia=20_000))
    assert [d[0] for d in _dong_phieu(v["id"])] == [None]
    _nhap_giay(client, kho_id, _dong(g, dvt="kg", sl=80, kr=1000, gia=20_000))
    (khac, dung) = _lo_cua(("giay", g))
    assert khac[1] == 80 and dung[1] == 30
    assert _dong_phieu(v["id"]) == [(dung[0], 50.0, 50.0)]


def test_ghi_so_hai_lan_khong_bu_hai_lan_va_khoa_dong_khi_bu(client, bat_am, monkeypatch):
    """Điều dễ sai 5. SQLite không khoá dòng được nên kiểm đúng lời gọi `khoa_dong=True` (FOR UPDATE)."""
    goi: list[bool] = []
    that = StockVoucherRepository.dong_xuat_am

    def do(self, **kw):
        goi.append(kw.get("khoa_dong", False))
        return that(self, **kw)

    monkeypatch.setattr(StockVoucherRepository, "dong_xuat_am", do)
    kho_id, mat = _setup(client)
    vid = _xuat_am(client, kho_id, mat, 100)
    nhap = _nhap(client, kho_id=kho_id, mat_id=mat, qty=60, gia=10_000)
    assert goi == [True]
    assert _ghi_so(client, nhap["id"]).status_code == 400
    assert _ghi_so(client, vid, cho_am=True).status_code == 400
    ((lo, con),) = _lo_cua(mat)
    assert con == 0
    assert _dong_phieu(vid) == [(lo, 60.0, 60.0), (None, 40.0, 40.0)]


def test_hang_da_bu_thi_khong_giu_cho_lenh_dang_cho(client, bat_am):
    """Nhập 150 khi âm 100, lệnh đang chờ 150: chỉ 50 thành giữ thật."""
    kho_id, mat = _setup(client)
    _xuat_am(client, kho_id, mat, 100)
    with SessionLocal() as db:
        db.add(VatTuGiuCho(hang_loai=mat[0], hang_id=mat[1], don_vi_goc="to", lsx_id=999,
                           so_luong=150, nguon="dang_ve"))
        db.commit()
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=150, gia=10_000)
    with SessionLocal() as db:
        theo = {}
        for r in db.query(VatTuGiuCho).filter(VatTuGiuCho.hang_id == mat[1]):
            theo[r.nguon] = theo.get(r.nguon, 0) + float(r.so_luong)
    assert theo == {"kho": 50.0, "dang_ve": 100.0}


def test_dieu_chinh_giam_phan_am_truoc(client, bat_am):
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=30, gia=10_000)
    ((lo, _),) = _lo_cua(mat)
    vid = _xuat_am(client, kho_id, mat, 100)
    assert _dong_phieu(vid) == [(lo, 30.0, 30.0), (None, 70.0, 70.0)]
    _dieu_chinh(client, vid, 50)
    assert _dong_phieu(vid) == [(lo, 30.0, 30.0), (None, 20.0, 20.0)]
    assert _lo_cua(mat) == [(lo, 0.0)]


def test_dieu_chinh_tra_lo_thi_phieu_khac_dang_am_duoc_bu(client, bat_am):
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=30, gia=10_000)
    ((lo, _),) = _lo_cua(mat)
    a = _lap(client, kho_id, _yc(client, kho_id, mat, 30), [{"so_luong": 30, "lot_id": lo}])
    assert _ghi_so(client, a["id"]).status_code == 200
    b = _xuat_am(client, kho_id, mat, 20)
    _dieu_chinh(client, a["id"], 5)
    assert _dong_phieu(b) == [(lo, 20.0, 20.0)]
    assert _dong_phieu(a["id"]) == [(lo, 5.0, 5.0)]
    assert _lo_cua(mat) == [(lo, 5.0)]


def test_bu_xong_phieu_xuat_co_dung_gia_lo(client, bat_am):
    kho_id, mat = _setup(client)
    vid = _xuat_am(client, kho_id, mat, 100)
    kt = _login(client, "t_ketoan")
    assert client.get(f"/api/kho/phieu/{vid}", headers=kt).json()["gia_von"] == 0
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=60, gia=10_000)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=40, gia=12_000)
    assert client.get(f"/api/kho/phieu/{vid}", headers=kt).json()["gia_von"] == 1_080_000


@pytest.mark.parametrize("co_bat,gia", [(True, 5000), (False, 0)])
def test_tra_vat_tu_thua_cua_phan_chua_co_gia(monkeypatch, co_bat, gia):
    """Phần xuất âm chưa có giá ⇒ cờ bật thì lấy giá lô nhập gần nhất; tắt thì 0 như cũ."""
    from types import SimpleNamespace

    from app.services.san_xuat.vat_tu_nhap_lai import _chuan_dong

    monkeypatch.setattr(get_settings(), "phan_he_bat", "")
    monkeypatch.setattr(get_settings(), "xuat_kho_am", co_bat)
    hang = SimpleNamespace(get=lambda loai, hid: SimpleNamespace(ten="Keo"))
    kh = SimpleNamespace(goc_cua_dvt=lambda *a: "kg", ve_don_vi_goc=lambda l, h, dvt, so, goc=None: (so, None))
    kho_gia = SimpleNamespace(gia_nhap_cuoi_nhieu=lambda loai, ids: {7: {"kg": (None, 1, 5000.0)}})
    d = _chuan_dong(kh, hang, {"hang_loai": "vat_tu", "hang_id": 7, "dvt": "kg", "so_luong": 3}, {},
                    kho_gia=kho_gia)
    assert d["don_gia"] == gia


# --- Đếm kho, khoá sổ, báo cáo, lịch sử ---------------------------------------

def _kiem_kho(client, kho_id):
    """Người đếm kho trên màn Tồn kho."""
    _nguoi("kiemkho", kho_id)
    return _login(client, "kiemkho")


def _tong_lo(mat) -> float:
    return sum(con for _, con in _lo_cua(mat))


def _con_am(kho_id) -> float:
    with SessionLocal() as db:
        return sum(float(ln.sl_goc) for ln in StockVoucherRepository(db).dong_xuat_am(kho_id=kho_id))


def _doi_ngay(vid, ngay: date) -> None:
    with SessionLocal() as db:
        db.get(StockVoucher, vid).ngay = ngay
        db.commit()


def _phieu_nhap_cuoi() -> int:
    with SessionLocal() as db:
        return db.query(StockVoucher.id).filter(StockVoucher.loai == "NHAP").order_by(
            StockVoucher.id.desc()).first()[0]


def test_dem_kho_500_khi_dang_am_100_thi_ton_dung_500(client, bat_am):
    kho_id, mat = _setup(client)
    _xuat_am(client, kho_id, mat, 100)
    h = _kiem_kho(client, kho_id)

    r = _them(client, kho_id, h, ma="GY-KHO-1", dvt="tờ", so_luong=500, don_gia=12_000)
    assert r.status_code == 200 and r.json()["da_ghi"], r.text
    assert _tong_lo(mat) == 500
    assert _con_am(kho_id) == 0


def test_nhap_khac_kho_voi_dong_dang_am_thi_nhac(client, bat_am):
    kho_id, _ = _setup(client)
    _don_vi()
    g = _giay()
    req = _de_nghi(client, kho_id, "XUAT", [_dong(g, dvt="kg", sl=50, kr=1000)]).json()
    v = _lap(client, kho_id, req, [{"so_luong": 50}])
    assert _ghi_so(client, v["id"], cho_am=True).status_code == 200
    h = _kiem_kho(client, kho_id)

    sai = _them(client, kho_id, h, ma="C-300", dvt="kg", so_luong=80, don_gia=20_000, kho_rong=900,
                xem_truoc=True).json()
    assert [c["noi_dung"] for c in sai["canh_bao"]] == [
        "C-300 còn âm 50 kg ở khổ 1000 mm. Dòng này khác khổ nên không bù vào số âm đó."]

    dung = _them(client, kho_id, h, ma="C-300", dvt="kg", so_luong=80, don_gia=20_000, kho_rong=1000,
                 xem_truoc=True).json()
    assert dung["hop_le"] and dung["canh_bao"] == []


def test_dem_kho_theo_kg_khi_dang_am_so_to_le(client, bat_am):
    """30 kg giấy 700 × 1000 là 142,857… tờ; đếm lại 100 kg phải ghi được."""
    kho_id, _ = _setup(client)
    _don_vi()
    g = _giay()
    req = _de_nghi(client, kho_id, "XUAT", [_dong(g, dvt="kg", sl=30, kr=700, kd=1000)]).json()
    v = _lap(client, kho_id, req, [{"so_luong": 30}])
    assert _ghi_so(client, v["id"], cho_am=True).status_code == 200
    h = _kiem_kho(client, kho_id)

    r = _them(client, kho_id, h, ma="C-300", dvt="kg", so_luong=100, don_gia=20_000,
              kho_rong=700, kho_dai=1000)
    assert r.status_code == 200 and r.json()["da_ghi"], r.text
    assert _con_am(kho_id) == 0
    assert _tong_lo(("giay", g)) == pytest.approx(100 / 0.21, abs=1e-3)


def test_dem_giam_khi_ton_la_so_to_le(client, bat_am):
    kho_id, _ = _setup(client)
    _don_vi()
    g = _giay()
    h = _kiem_kho(client, kho_id)
    kho_to = {"ma": "C-300", "dvt": "kg", "kho_rong": 700, "kho_dai": 1000}
    assert _them(client, kho_id, h, so_luong=100, don_gia=20_000, **kho_to).json()["da_ghi"]

    # 476,1905 - 238,0952 = 238,0953 tờ: làm tròn 2 số lẻ thì lên 238,10.
    r = _them(client, kho_id, h, so_luong=50, **kho_to)
    assert r.status_code == 200 and r.json()["da_ghi"], r.text
    assert _tong_lo(("giay", g)) == pytest.approx(50 / 0.21, abs=1e-3)


def test_dem_ra_0_khi_dang_am_phai_ghi_don_gia(client, bat_am):
    kho_id, mat = _setup(client)
    vid = _xuat_am(client, kho_id, mat, 100)
    h = _kiem_kho(client, kho_id)

    r = _them(client, kho_id, h, ma="GY-KHO-1", dvt="tờ", so_luong=0)
    assert not r.json()["da_ghi"], r.text
    assert r.json()["loi"][0]["ly_do"] == "Mã chưa nhập lần nào nên phải ghi đơn giá."

    r = _them(client, kho_id, h, ma="GY-KHO-1", dvt="tờ", so_luong=0, don_gia=12_000)
    assert r.json()["da_ghi"], r.text
    assert _tong_lo(mat) == 0 and _con_am(kho_id) == 0
    ((lot_id, _),) = _lo_cua(mat)
    assert _dong_phieu(vid) == [(lot_id, 100.0, 100.0)]


def test_dong_dang_am_khong_xoa_duoc(client, bat_am):
    kho_id, mat = _setup(client)
    _xuat_am(client, kho_id, mat, 100)
    h = _kiem_kho(client, kho_id)

    r = client.post(f"/api/kho/ton/{kho_id}/hang/xoa", headers=h, json={"dong": [
        {"hang_loai": mat[0], "hang_id": mat[1], "don_vi_goc": "to"}]})
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == "GY-KHO-1 đang xuất âm, nhập tồn đúng số rồi mới xoá được."
    assert _con_am(kho_id) == 100


def test_con_am_thi_khong_khoa_so_nhap_bu_roi_khoa_duoc(client, bat_am):
    kho_id, mat = _setup(client)
    vid = _xuat_am(client, kho_id, mat, 100)
    _doi_ngay(vid, date(2026, 11, 10))
    admin = _admin(client)
    ky = {"kho_id": kho_id, "tu_ngay": "2026-11-01", "den_ngay": "2026-11-30", "hanh_dong": "khoa"}

    r = client.post("/api/kho/khoa-so", headers=admin, json=ky)
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == "Còn 1 mã đang xuất âm: GY-KHO-1. Nhập bù hoặc đếm kho rồi khoá sổ."
    r = client.post("/api/kho/bao-cao/tinh-gia-ky", headers=admin,
                    json={"kho_id": kho_id, "tu": "2026-11-01", "den": "2026-11-30"})
    assert r.status_code == 400 and "đang xuất âm" in r.json()["detail"], r.text

    _nhap(client, kho_id=kho_id, mat_id=mat, qty=100, gia=10_000)
    r = client.post("/api/kho/khoa-so", headers=admin, json=ky)
    assert r.status_code == 201, r.text


def _nxt(client, kho_id, tu, den):
    r = client.get("/api/kho/bao-cao/nxt", headers=_admin(client),
                   params={"kho_id": kho_id, "tu": tu, "den": den})
    assert r.status_code == 200, r.text
    (dong,) = r.json()["items"]
    return dong


def test_am_keo_qua_thang_don_gia_binh_quan_khong_phinh(client, bat_am):
    kho_id, mat = _setup(client)
    vid = _xuat_am(client, kho_id, mat, 100)
    _doi_ngay(vid, date(2026, 11, 10))
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=150, gia=10_000)
    _doi_ngay(_phieu_nhap_cuoi(), date(2026, 12, 5))

    t11 = _nxt(client, kho_id, "2026-11-01", "2026-11-30")
    assert (t11["cuoi_sl"], t11["cuoi_gt"], t11["xuat_gt"], t11["don_gia_bq"]) == (-100, 0, 0, None)
    t12 = _nxt(client, kho_id, "2026-12-01", "2026-12-31")
    assert t12["dau_sl"] == -100 and t12["dau_gt"] == 0
    assert (t12["don_gia_bq"], t12["cuoi_sl"], t12["cuoi_gt"]) == (10_000, 50, 500_000)
    assert t12["xuat_gt"] == 1_000_000
    # Đoạn "kẽ hở" trước kỳ cũng theo cùng luật.
    t1 = _nxt(client, kho_id, "2027-01-01", "2027-01-31")
    assert (t1["dau_sl"], t1["dau_gt"], t1["don_gia_bq"]) == (50, 500_000, 10_000)


def test_nxt_con_am_cuoi_ky_gia_tri_cuoi_bang_0(client, bat_am, monkeypatch):
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=30, gia=10_000)
    _doi_ngay(_phieu_nhap_cuoi(), date(2026, 11, 5))
    ((lot_id, _),) = _lo_cua(mat)
    v = _lap(client, kho_id, _yc(client, kho_id, mat, 100), [{"so_luong": 100, "lot_id": lot_id}])
    assert _ghi_so(client, v["id"], cho_am=True).status_code == 200
    _doi_ngay(v["id"], date(2026, 11, 10))

    d = _nxt(client, kho_id, "2026-11-01", "2026-11-30")
    assert (d["cuoi_sl"], d["cuoi_gt"], d["xuat_gt"], d["don_gia_bq"]) == (-70, 0, 300_000, 10_000)
    # Cờ tắt: đúng phép tính cũ.
    monkeypatch.setattr(get_settings(), "xuat_kho_am", False)
    d = _nxt(client, kho_id, "2026-11-01", "2026-11-30")
    assert (d["cuoi_sl"], d["cuoi_gt"], d["xuat_gt"], d["don_gia_bq"]) == (-70, -700_000, 1_000_000, 10_000)


def test_lich_su_mat_hang_ton_sau_ra_so_am(client, bat_am):
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=30, gia=10_000)
    ((lot_id, _),) = _lo_cua(mat)
    v = _lap(client, kho_id, _yc(client, kho_id, mat, 100), [{"so_luong": 100, "lot_id": lot_id}])
    assert _ghi_so(client, v["id"], cho_am=True).status_code == 200
    h = _login(client, "t_ketoan")
    url = f"/api/kho/phieu/mat-hang/{mat[0]}/{mat[1]}/lich-su-trang"

    r = client.get(url, headers=h, params={"kho_id": kho_id, "tab": "nhap_xuat", "goc": "to"})
    assert r.status_code == 200, r.text
    trang = r.json()
    assert trang["on_hand"] == -70
    assert trang["dem"]["nhap_xuat"] == 3
    dong = trang["nhap_xuat"]
    assert dong[0]["ton_sau"] == -70
    am = [d for d in dong if d["chua_gia_goc"]]
    assert [(d["viec"], d["so_luong"], d["gia_tri"]) for d in am] == [("xuat", 70, None)]
    # Màn ghi "Chưa có giá" cho dòng này, khác "Chưa có giá gốc" của thành phẩm.
    assert [d["so_luong"] for d in dong if d["xuat_am"]] == [70]
    # Hết lịch sử, tồn lùi về 0.
    assert sorted(d["ton_sau"] for d in dong)[-1] == 30

    r = client.get(f"/api/kho/phieu/mat-hang/{mat[0]}/{mat[1]}/lich-su", headers=h,
                   params={"kho_id": kho_id, "goc": "to"})
    assert r.json()["on_hand"] == -70
    assert sorted((x["lot_id"] is None, x["so_luong"], x["chua_gia_goc"]) for x in r.json()["xuat"]) == [
        (False, 30, False), (True, 70, True)]


def test_phieu_xuat_am_ghi_ro_chua_co_gia_cho_toi_khi_bu(client, bat_am):
    kho_id, mat = _setup(client)
    vid = _xuat_am(client, kho_id, mat, 100)
    h = _login(client, "t_ketoan")
    (dong,) = client.get(f"/api/kho/phieu/{vid}", headers=h).json()["lines"]
    assert dong["xuat_am"] is True and dong["chua_gia_goc"] is True

    _nhap(client, kho_id=kho_id, mat_id=mat, qty=100, gia=10_000)
    (dong,) = client.get(f"/api/kho/phieu/{vid}", headers=h).json()["lines"]
    assert dong["xuat_am"] is False and dong["chua_gia_goc"] is False
    assert dong["thanh_tien"] == 1_000_000


def test_dong_am_mot_phan_ghi_so_am_va_gia_chi_tinh_phan_co_lo(client, bat_am):
    """Kho 4, xuất 10: phiếu nói âm 6, đơn giá là giá lô (không chia cho cả 10)."""
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=4, gia=2_000)
    ((lot_id, _),) = _lo_cua(mat)
    v = _lap(client, kho_id, _yc(client, kho_id, mat, 10), [{"so_luong": 10, "lot_id": lot_id}])
    assert _ghi_so(client, v["id"], cho_am=True).status_code == 200
    h = _login(client, "t_ketoan")
    phieu = client.get(f"/api/kho/phieu/{v['id']}", headers=h).json()
    (dong,) = phieu["lines"]
    assert (dong["so_luong"], dong["sl_xuat_am"]) == (10, 6)
    assert (dong["don_gia"], dong["thanh_tien"], phieu["gia_von"]) == (2_000, 8_000, 8_000)

    _nhap(client, kho_id=kho_id, mat_id=mat, qty=6, gia=3_000)
    (dong,) = client.get(f"/api/kho/phieu/{v['id']}", headers=h).json()["lines"]
    assert (dong["sl_xuat_am"], dong["xuat_am"]) == (0, False)
    assert dong["thanh_tien"] == 26_000


def test_dong_am_ca_dong_thi_so_am_bang_so_luong(client, bat_am):
    kho_id, mat = _setup(client)
    vid = _xuat_am(client, kho_id, mat, 40)
    h = _login(client, "t_ketoan")
    (dong,) = client.get(f"/api/kho/phieu/{vid}", headers=h).json()["lines"]
    assert (dong["so_luong"], dong["sl_xuat_am"], dong["don_gia"], dong["thanh_tien"]) == (40, 40, 0, 0)


def test_ma_con_xuat_am_khong_xoa_duoc_khoi_danh_muc(client, bat_am):
    kho_id, mat = _setup(client)
    _xuat_am(client, kho_id, mat, 100)
    with SessionLocal() as db:
        chan = tham_chieu(db, "vat_tu", db.get(VatTuInAn, mat[1])).chan
    assert any("dòng phiếu kho" in c for c in chan), chan


# --- Màn Tồn kho --------------------------------------------------------------

def _ton_nhom(client, kho_id, **them):
    r = client.get("/api/kho/phieu/lo/ton-nhom", headers=_admin(client),
                   params={"kho_id": kho_id, "size": 50, **them})
    assert r.status_code == 200, r.text
    return r.json()


def test_ma_chua_tung_co_lo_van_hien_o_man_ton_kho(client, bat_am):
    kho_id, mat = _setup(client)
    _xuat_am(client, kho_id, mat, 40)

    trang = _ton_nhom(client, kho_id)
    assert trang["total"] == 1 and trang["items"] == []
    (n,) = trang["nhom"]
    assert (n["ton"], n["xuat_am"], n["tinh_trang"]) == (-40, 40, "am")
    assert (n["hang_ma"], n["hang_ten"], n["dvt"]) == ("GY-KHO-1", "Vật tư GY-KHO-1", "tờ")
    # Chưa khai ngưỡng: âm là nợ phiếu nhập, không phải cớ để mua thêm.
    assert n["can_mua"] is False
    assert trang["dem"]["am"] == 1 and trang["dem"]["can_mua"] == 0


def test_loc_ton_am(client, bat_am):
    kho_id, mat = _setup(client)
    _nhap(client, kho_id=kho_id, mat_id=_mk_material("CON-HANG"), qty=10, gia=1000)
    _nhap(client, kho_id=kho_id, mat_id=mat, qty=30, gia=10_000)
    ((lot_id, _),) = _lo_cua(mat)
    v = _lap(client, kho_id, _yc(client, kho_id, mat, 100), [{"so_luong": 100, "lot_id": lot_id}])
    assert _ghi_so(client, v["id"], cho_am=True).status_code == 200

    assert _ton_nhom(client, kho_id)["total"] == 2
    am = _ton_nhom(client, kho_id, nhom="am")
    assert am["total"] == 1 and am["dem"]["am"] == 1 and am["dem"]["all"] == 2
    (n,) = am["nhom"]
    assert (n["hang_ma"], n["ton"], n["xuat_am"]) == ("GY-KHO-1", -70, 70)
    con = next(x for x in _ton_nhom(client, kho_id)["nhom"] if x["hang_ma"] == "CON-HANG")
    assert (con["ton"], con["xuat_am"]) == (10, 0)


def test_co_tat_man_ton_kho_khong_thay_phan_am(client, bat_am, monkeypatch):
    kho_id, mat = _setup(client)
    _xuat_am(client, kho_id, mat, 40)
    monkeypatch.setattr(get_settings(), "xuat_kho_am", False)

    trang = _ton_nhom(client, kho_id)
    assert trang["total"] == 0 and trang["dem"]["am"] == 0


def test_man_ton_kho_khong_hoi_db_tung_dong_am(client, bat_am):
    kho_id, _ = _setup(client)
    h = _admin(client)
    url = f"/api/kho/phieu/lo/ton-nhom?kho_id={kho_id}&size=50"

    for i in range(2):
        _xuat_am(client, kho_id, _mk_material(f"AM-A-{i}"), 5)
    it = _so_cau(client, h, url)
    for i in range(6):
        _xuat_am(client, kho_id, _mk_material(f"AM-B-{i}"), 5)
    nhieu = _so_cau(client, h, url)
    assert nhieu <= it + 2, (it, nhieu)


# --- Form lập phiếu: máy chủ nói dòng nào được xuất quá tồn -------------------

def _goi_y(client, kho_id, mat, req_id):
    r = client.get("/api/kho/phieu/lo/goi-y", headers=_login(client, "t_thukho"), params={
        "hang_loai": mat[0], "hang_id": mat[1], "kho_id": kho_id, "so_luong": 40,
        "goc": "to", "request_id": req_id})
    assert r.status_code == 200, r.text
    return r.json()


def test_goi_y_lo_noi_dong_duoc_xuat_qua_ton(client, bat_am, monkeypatch):
    kho_id, mat = _setup(client)
    req = _yc(client, kho_id, mat, 40)
    assert _goi_y(client, kho_id, mat, req["id"]) == {"lines": [], "thieu": 40, "duoc_xuat_am": True}
    monkeypatch.setattr(get_settings(), "xuat_kho_am", False)
    assert _goi_y(client, kho_id, mat, req["id"])["duoc_xuat_am"] is False
