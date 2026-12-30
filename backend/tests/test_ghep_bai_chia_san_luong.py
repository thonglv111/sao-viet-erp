"""Chia sản lượng bước làm chung cho từng lệnh (spec 2026-12-23 mục 6.5). Đi từ phát hành tới bước
cuối từng lệnh cho cả ba dòng của bảng."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from itertools import count
from pathlib import Path

import pytest

from app import db_migrations
from app.config import settings
from app.models.stock_request import StockRequest
from app.models.thue_gia_cong import NOI_VE_XUONG, TgcPhieuGiaoDong, TgcViec
from app.models.user import User
from app.repositories.rbac_repo import RoleRepository
from app.repositories.san_xuat_san_luong_repo import SanXuatSanLuongRepository
from app.schemas.san_xuat import WorkItemChiTietOut
from app.services.rbac_service import AuthorizationService
from app.services.san_xuat import kho, snapshot
from app.services.thue_gia_cong import don as don_svc
from app.services.thue_gia_cong import phieu_giao as pg_svc
from app.services.thue_gia_cong import phieu_nhan as pn_svc
from tests.gia_cong_fixtures import giao_sang, ncc
from app.models.bai_ghep import BaiGhep, BaiGhepThanhVien
from app.models.bai_ghep_cong_doan import BaiGhepCongDoan, BaiGhepCongDoanMap
from app.models.lsx import TT_DA_PHAT_HANH, Lsx, LsxCongDoan, LsxCongDoanPhuThuoc
from app.models.san_xuat import (
    CV_DANG_CHAY, CV_HOAN_THANH, CV_PHAT_HANH, SanXuatCongViec, SanXuatPhuThuoc,
)
from app.models.san_xuat_san_luong import SanXuatBanGiao, SanXuatBatch, SanXuatKetQuaNhanh
from app.services.san_xuat import board, dau_vao, quyen_xuong, release, san_luong, thuc_thi
from tests.san_xuat_me_fixtures import tao_me
from tests.test_duong_nong import _login
from tests.test_san_xuat_board import _to_moi
from tests.test_san_xuat_thuc_thi import admin, customer, db, lsx_svc, orders  # noqa: F401
from tests.test_xep_lich_service import _don_da_chuyen_sx, _ptg_2_in

_dem = count(1)
_T0 = datetime(2026, 8, 19, 8, 0, tzinfo=timezone.utc)
CON = (8, 12, 12)


def _bai(db, orders, lsx_svc, admin, customer, *, buoc, chung, con=CON, khuon=None, ngoai=()):
    """Bài ghép đã phát hành. `buoc` = `(tên, đơn vị vào, đơn vị ra)`, giống nhau ở mọi lệnh;
    `chung` = chỉ số bước làm chung. Trả `(bài, [lsx_id])`."""
    i = next(_dem)
    to = _to_moi(db, f"Tổ chia {i}", f"TO-CHIA-{i}")
    lsxs = []
    while len(lsxs) < len(con):
        d = _don_da_chuyen_sx(db, orders, admin, customer, _ptg_2_in(db))
        ids = [x["order_line_id"] for x in lsx_svc.preview(d.id)["lines"]]
        lsxs += lsx_svc.tao(order_id=d.id, order_line_ids=ids, actor=admin)
    lsxs = lsxs[:len(con)]
    for lsx in lsxs:
        for cd in db.query(LsxCongDoan).filter(LsxCongDoan.lsx_id == lsx.id).all():
            db.delete(cd)
    db.flush()
    buocs: dict[int, list[LsxCongDoan]] = {}
    for lsx in lsxs:
        buocs[lsx.id] = [
            LsxCongDoan(lsx_id=lsx.id, thu_tu=k, ten=ten, nhom="print" if k == 0 else "finishing",
                        loai_buoc="thue_ngoai" if k in ngoai else "may",
                        department_id=None if k in ngoai else to.id, so_luong_vao=20000, so_luong_ra=20000,
                        don_vi_vao=vao, don_vi_ra=ra)
            for k, (ten, vao, ra) in enumerate(buoc)]
        db.add_all(buocs[lsx.id])
    db.flush()
    for ds in buocs.values():
        for x, y in zip(ds, ds[1:]):
            db.add(LsxCongDoanPhuThuoc(buoc_truoc_id=x.id, buoc_sau_id=y.id))
    bg = BaiGhep(ma=f"GB-CHIA-{i}", ten="Bài chia")
    db.add(bg)
    db.flush()
    for lsx, c in zip(lsxs, con):
        db.add(BaiGhepThanhVien(bai_ghep_id=bg.id, lsx_id=lsx.id, so_con_tren_to=c))
    for k in chung:
        ten, vao, ra = buoc[k]
        cd = BaiGhepCongDoan(bai_ghep_id=bg.id, thu_tu=k, ten=ten,
                             nhom="print" if k == 0 else "finishing",
                             loai_buoc="thue_ngoai" if k in ngoai else "may",
                             department_id=None if k in ngoai else to.id,
                             so_luong_vao=20000, so_luong_ra=20000,
                             don_vi_vao=vao, don_vi_ra=ra)
        db.add(cd)
        db.flush()
        if khuon:
            cd.dat_khuons([khuon])
        for lsx in lsxs:
            db.add(BaiGhepCongDoanMap(bai_ghep_cong_doan_id=cd.id, lsx_id=lsx.id,
                                      lsx_step_key=buocs[lsx.id][k].step_key))
    db.commit()
    ids = [lsx.id for lsx in lsxs]
    release.phat_hanh(db, lsx_ids=set(ids), bai_ghep_ids={bg.id}, actor=admin)
    for lsx in lsxs:
        lsx.trang_thai = TT_DA_PHAT_HANH
    db.commit()
    return bg, ids


def _chung(db, bg, ten):
    cv = db.query(SanXuatCongViec).filter_by(bai_ghep_id=bg.id, ten_cong_doan=ten).one()
    cv.trang_thai = CV_DANG_CHAY
    db.commit()
    return cv


def _rieng(db, lsx_id, ten):
    return db.query(SanXuatCongViec).filter_by(lsx_id=lsx_id, ten_cong_doan=ten).one()


def _ghi(db, admin, cv, tot):
    return tao_me(db, user=admin, cong_viec_id=cv.id, bat_dau=_T0, ket_thuc=_T0 + timedelta(hours=1),
                  tong=tot, tot=tot)


def _nhan(db, lsx_ids, ten) -> list[float]:
    """Số đã giao sang bước `ten` của từng lệnh."""
    return [sum(float(b.so_luong) for b in db.query(SanXuatBanGiao).filter_by(
        dich_cong_viec_id=_rieng(db, i, ten).id)) for i in lsx_ids]


def _tran(db, lsx_ids, ten) -> list[float]:
    return [dau_vao.tran_ghi(db, _rieng(db, i, ten))["toi_da"] for i in lsx_ids]


def _ke_hoach_vao(db, lsx_ids, ten) -> list[float]:
    return [float(_rieng(db, i, ten).so_luong_vao) for i in lsx_ids]


IN = ("In", "to", "to")


def test_to_sang_con_moi_lenh_nhan_to_nhan_con(db, orders, lsx_svc, admin, customer):
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Bế", "cai", "cai")], chung=[0])
    cv = _chung(db, bg, "In")
    assert _ke_hoach_vao(db, ids, "Bế") == [20000 * c for c in CON]
    _ghi(db, admin, cv, 100)
    assert _nhan(db, ids, "Bế") == [800, 1200, 1200]
    assert _tran(db, ids, "Bế") == [800, 1200, 1200]


def test_to_sang_to_nhan_nguyen_to_va_buoc_doi_o_xa_dung_con_cua_bai(db, orders, lsx_svc, admin, customer):
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Cán", "to", "to"), ("Bồi", "to", "to"), ("Bế", "to", "cai")], chung=[0])
    for ten in ("Cán", "Bồi", "Bế"):
        assert _ke_hoach_vao(db, ids, ten) == [20000] * 3, ten
    assert [float(_rieng(db, i, "Bế").he_so_quy_doi) for i in ids] == list(CON)
    assert [_rieng(db, i, "Bế").quy_cach_json["so_con"] for i in ids] == list(CON)
    _ghi(db, admin, _chung(db, bg, "In"), 100)
    assert _nhan(db, ids, "Cán") == [100] * 3
    assert _tran(db, ids, "Cán") == [100] * 3


def test_ngan_viec_diem_toa_tra_lan_giao_tu_chia_va_ma_lenh_noi_nhan(db, orders, lsx_svc, admin, customer):
    """Ngăn Việc của tổ cần biết lần ghi đã đi theo lần giao nào, và nơi nhận là lệnh nào."""
    bg, ids = _bai(db, orders, lsx_svc, admin, customer, buoc=[IN, ("Cán", "to", "to")], chung=[0])
    cv = _chung(db, bg, "In")
    _ghi(db, admin, cv, 100)
    ct = WorkItemChiTietOut.model_validate(board.chi_tiet_cong_viec(
        db, admin, AuthorizationService(RoleRepository(db)), cong_viec_id=cv.id)).model_dump()
    (me,) = ct["san_luong"]["batches"]
    assert sorted(me["ban_giao_toa"]) == sorted(b["id"] for b in ct["ban_giao_di"])
    assert len(me["ban_giao_toa"]) == 3
    ma = {db.get(Lsx, i).ma for i in ids}
    assert {c["lsx_ma"] for c in ct["ban_giao_chang_sau"]} == ma


def test_con_sang_con_chia_theo_ty_le(db, orders, lsx_svc, admin, customer):
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[("Bế", "to", "cai"), ("Dán", "cai", "cai")], chung=[0])
    assert _ke_hoach_vao(db, ids, "Dán") == [5000, 7500, 7500]
    be = _chung(db, bg, "Bế")
    _ghi(db, admin, be, 8000)
    assert _nhan(db, ids, "Dán") == [2000, 3000, 3000]
    assert _tran(db, ids, "Dán") == [2000, 3000, 3000]


@pytest.mark.parametrize("ra,vao", [("con", "con"), ("con", "cai"), ("cai", "con")])
def test_be_ra_con_cung_chia_theo_ty_le(db, orders, lsx_svc, admin, customer, ra, vao):
    """Bế khai đơn vị ra là "con" (không phải "thành phẩm") thì vẫn chia, không giao cả mẻ cho từng lệnh."""
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[("Bế", "to", ra), ("Dán", vao, "cai")], chung=[0])
    assert _ke_hoach_vao(db, ids, "Dán") == [5000, 7500, 7500]
    me = _ghi(db, admin, _chung(db, bg, "Bế"), 8000)["batch_id"]
    assert _nhan(db, ids, "Dán") == [2000, 3000, 3000]
    assert _tran(db, ids, "Dán") == [2000, 3000, 3000]
    san_luong.sua_so_me(db, user=admin, batch_id=me, tot=7680, ly_do="đếm lại")
    assert _nhan(db, ids, "Dán") == [1920, 2880, 2880]


def test_giao_di_va_ket_qua_chia_noi_ro_ma_lenh(db, orders, lsx_svc, admin, customer):
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[("Bế", "to", "con"), ("Dán", "con", "cai")], chung=[0])
    ma = [db.get(Lsx, i).ma for i in ids]
    cv = _chung(db, bg, "Bế")
    assert [k["lsx_ma"] for k in _ghi(db, admin, cv, 8000)["ket_qua_lsx"]] == ma
    di = board.chi_tiet_cong_viec(db, admin, None, cong_viec_id=cv.id, chi_xem=True)["ban_giao_di"]
    assert {b["dich_lsx_ma"]: b["so_luong"] for b in di} == dict(zip(ma, [2000, 3000, 3000]))


@pytest.mark.parametrize("vao", ["to", "con"])
def test_o_da_giao_di_dem_so_lam_ra_khong_cong_tung_lenh(db, orders, lsx_svc, admin, customer, vao):
    """In 100 tờ, mỗi lệnh nhận đủ 100 tờ (hay số con của mình): đã giao đi vẫn là 100 tờ, không phải 300."""
    bg, _ids = _bai(db, orders, lsx_svc, admin, customer, buoc=[IN, ("Bế", vao, "con")], chung=[0])
    cv = _chung(db, bg, "In")
    _ghi(db, admin, cv, 100)
    sl = board.chi_tiet_cong_viec(db, admin, None, cong_viec_id=cv.id, chi_xem=True)["san_luong"]
    assert (sl["tong_tot"], sl["da_giao"]) == (100, 100)


def test_khoan_cua_lenh_trong_bai_lay_so_con_cua_bai(db, orders, lsx_svc, admin, customer):
    """Lệnh trong bài tính khoán theo số con của nó TRÊN TỜ BÀI, không theo bình bài riêng; lệnh lẻ giữ số
    của lệnh. Lúc ghi (chọn bậc) và lúc tính lương phải ra cùng một số."""
    from app.repositories.khoan_ky_repo import KhoanKyRepository
    from app.services.bien_cong_thuc import quy_cach_bien
    from app.services.san_xuat.viec_khoan import quy_cach_cua_viec

    bg, ids = _bai(db, orders, lsx_svc, admin, customer, buoc=[IN, ("Bế", "to", "con")], chung=[0])
    for i in ids:
        db.get(Lsx, i).so_con = 36
    db.commit()
    assert [quy_cach_cua_viec(db, _rieng(db, i, "Bế"))["so_con"] for i in ids] == list(CON)
    luong = KhoanKyRepository(db).lenh_cho_quy_cach(set(ids))
    assert [quy_cach_bien(luong[i])["so_con"] for i in ids] == list(CON)

    db.query(BaiGhepThanhVien).filter_by(lsx_id=ids[0]).delete()
    db.commit()
    assert quy_cach_bien(KhoanKyRepository(db).lenh_cho_quy_cach({ids[0]})[ids[0]])["so_con"] == 36


def test_con_tren_to_dang_hien_la_so_con_cua_bai(db, orders, lsx_svc, admin, customer):
    """Con / tờ ở thẻ quy cách mọi bước riêng và ở Hồ sơ lệnh bằng đúng số tính khoán; lệnh lẻ giữ số của lệnh."""
    from app.repositories.bai_ghep_repo import so_con_cua_lenh
    from app.services.lenh_sx import ho_so

    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Bế", "to", "con"), ("Dán", "con", "cai")], chung=[0])
    for i in ids:
        db.get(Lsx, i).so_con = 36
    db.commit()
    for ten in ("Bế", "Dán"):
        assert [_rieng(db, i, ten).quy_cach_json["so_con"] for i in ids] == list(CON), ten
    for i, con in zip(ids, CON):
        ra = ho_so.ho_so(db, i, sale_ids=None, chi_khoi={"thong_so"})
        assert (ra["thong_so"]["so_con"], ho_so._cua_ban_to(db, i)[0]["so_con"]) == (con, con)

    db.query(BaiGhepThanhVien).filter_by(lsx_id=ids[0]).delete()
    db.commit()
    assert so_con_cua_lenh(db, ids[0]) == 36
    assert ho_so.ho_so(db, ids[0], sale_ids=None, chi_khoi={"thong_so"})["thong_so"]["so_con"] == 36


def test_chi_diem_tach_moi_bao_chia_sang_cac_lenh(db, orders, lsx_svc, admin, customer):
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Cán", "to", "to"), ("Bế", "to", "con")], chung=[0, 1])
    chia = {ten: board.chi_tiet_cong_viec(db, admin, None, cong_viec_id=_chung(db, bg, ten).id,
                                          chi_xem=True)["chia_sang_lenh"] for ten in ("In", "Cán")}
    assert chia == {"In": False, "Cán": True}
    assert board.chi_tiet_cong_viec(db, admin, None, cong_viec_id=_rieng(db, ids[0], "Bế").id,
                                    chi_xem=True)["chia_sang_lenh"] is False


def test_the_quy_cach_viec_chung_mang_giay_cua_bai(db, orders, lsx_svc, admin, customer):
    from app.models.vat_lieu_kho import GiayNguyen
    from app.services.san_xuat.snapshot import _SoPhatHanh

    bg, _ids = _bai(db, orders, lsx_svc, admin, customer, buoc=[IN, ("Bế", "to", "con")], chung=[0])
    g = GiayNguyen(ma="G-THE-BAI", ten="Ivory 350", loai="giay", gsm=350, don_gia=1, kho_dai=1090, kho_rong=790)
    db.add(g)
    db.flush()
    bg.giay_id = g.id
    db.commit()
    the = _SoPhatHanh(db).the(bai_ghep_id=bg.id)
    assert (the["giay"], the["dinh_luong"], the["kho_nguyen"]) == ("Ivory 350", 350, "1090 × 790")


def _bang_lenh(db, admin, cv):
    return WorkItemChiTietOut.model_validate(board.chi_tiet_cong_viec(
        db, admin, AuthorizationService(RoleRepository(db)), cong_viec_id=cv.id)).model_dump()["lenh_trong_bai"]


def test_bang_cac_lenh_trong_bai_can_da_in_con_thieu(db, orders, lsx_svc, admin, customer):
    bg, ids = _bai(db, orders, lsx_svc, admin, customer, con=(1, 2),
                   buoc=[("Tề", "to", "to"), IN, ("Cán", "to", "to")], chung=[0, 1])
    for i, can in zip(ids, (1000, 6000)):
        db.get(Lsx, i).so_luong_dat = can
    db.commit()
    te, in_ = _chung(db, bg, "Tề"), _chung(db, bg, "In")
    truoc = _bang_lenh(db, admin, te)
    assert [(d["con"], d["can"], d["da_in"], d["con_thieu"]) for d in truoc] == [(1, 1000, None, None),
                                                                              (2, 6000, None, None)]
    _ghi(db, admin, te, 1500)
    db.add(SanXuatBanGiao(nguon_cong_viec_id=te.id, dich_cong_viec_id=in_.id, so_luong=1500, don_vi="to",
                          cung_to=False, trang_thai="confirmed", de_xuat_luc=_T0, xac_nhan_luc=_T0))
    db.commit()
    batch = _ghi(db, admin, in_, 1500)
    so = lambda: {d["lsx_id"]: (d["da_in"], d["con_thieu"]) for d in _bang_lenh(db, admin, in_)}
    assert so() == {ids[0]: (1500, -500), ids[1]: (3000, 3000)}
    db.get(SanXuatBatch, batch["batch_id"]).tot = 1000
    db.commit()
    assert so() == {ids[0]: (1000, 0), ids[1]: (2000, 4000)}
    assert _bang_lenh(db, admin, _rieng(db, ids[0], "Cán")) is None


def test_bang_cac_lenh_trong_bai_khong_truy_van_theo_tung_lenh(db, orders, lsx_svc, admin, customer):
    from tests.test_lenh_sx_boi_canh import _dem_sql

    dem = []
    for con in ((1, 2), (1, 2, 3, 4)):
        bg, _ids = _bai(db, orders, lsx_svc, admin, customer, con=con, buoc=[IN, ("Cán", "to", "to")], chung=[0])
        cv = _chung(db, bg, "In")
        repo = SanXuatSanLuongRepository(db)
        _ = (cv.don_vi_ra, cv.goi_id, cv.bai_ghep_id, cv.bai_ghep_cong_doan_id)
        kq: list = []
        dem.append(_dem_sql(db, lambda: kq.extend(board._lenh_trong_bai(db, repo, cv))))
        assert len(kq) == len(con)
    assert dem[0] == dem[1]


def test_buoc_rieng_cua_lenh_trong_bai_mang_giay_cua_bai(db, orders, lsx_svc, admin, customer):
    """Lệnh khai giấy khác vẫn chạy trên tờ của bài — bước sau in không được ghi giấy của lệnh."""
    from app.models.vat_lieu_kho import GiayNguyen
    from app.services.san_xuat.snapshot import _SoPhatHanh

    bg, ids = _bai(db, orders, lsx_svc, admin, customer, buoc=[IN, ("Bế", "to", "con")], chung=[0])
    g = GiayNguyen(ma="G-RIENG-BAI", ten="Couche 300", loai="giay", gsm=300, don_gia=1, kho_dai=1090, kho_rong=790)
    db.add(g)
    db.flush()
    bg.giay_id = g.id
    lsx = db.get(Lsx, ids[0])
    lsx.quy_cach_json = {**(lsx.quy_cach_json or {}), "giay_ten": "Ivory 350"}
    db.commit()
    so = _SoPhatHanh(db)
    the = so.the(lsx_id=ids[0])
    assert (the["giay"], the["dinh_luong"], the["kho_nguyen"]) == ("Couche 300", 300, "1090 × 790")
    assert the["so_con"] == CON[0]


def test_ke_hoach_bo_phan_dong_cua_bai_du_san_pham_giay_han(db, orders, lsx_svc, admin, customer):
    """Dòng của bài: Sản phẩm là các mã lệnh, Giấy của bài, hạn gần nhất; tìm mã lệnh ra dòng của bài; số câu
    SQL không tăng theo số bài."""
    from app.models.vat_lieu_kho import GiayNguyen
    from app.services.ke_hoach_bo_phan import KeHoachBoPhanService
    from tests.test_lenh_sx_boi_canh import _dem_sql

    g = GiayNguyen(ma="G-KHBP", ten="Ivory 350", loai="giay", gsm=350, don_gia=1)
    db.add(g)
    db.flush()
    to = _to_moi(db, "Bộ phận bài", "BP-BAI")

    def them():
        bg, ids = _bai(db, orders, lsx_svc, admin, customer, buoc=[IN, ("Bế", "to", "con")], chung=[0])
        bg.giay_id = g.id
        for i, ngay in zip(ids, (20, 5, 12)):
            db.get(Lsx, i).han_giao_khach = date(2027, 1, ngay)
        _chung(db, bg, "In").bo_phan_id = to.id
        db.commit()
        return bg, ids

    bg, ids = them()
    svc = KeHoachBoPhanService(db, user=admin, xem={to.id})
    svc._gac = lambda bp, **k: bp
    bang = lambda **k: svc.trang_viec(to.id, trang_thai="tat_ca", **k)["items"]
    (v,) = bang()
    ma = [db.get(Lsx, i).ma for i in ids]
    assert v["bai_ghep_ma"] == bg.ma and v["lsx_ten"].split() == sorted(ma)
    assert (v["giay"], v["dinh_luong"], v["han_giao"]) == (["Ivory 350"], 350, "2027-01-05")
    assert [x["id"] for x in bang(tim=ma[1])] == [v["id"]]

    db.expire_all()
    mot = _dem_sql(db, bang)
    them(), them()
    db.expire_all()
    assert len(bang()) == 3
    db.expire_all()
    ba = _dem_sql(db, bang)
    assert ba <= mot + 2, (mot, ba)


def test_to_sang_con_ke_hoach_vao_theo_con_cua_lenh(db, orders, lsx_svc, admin, customer):
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Dán", "con", "cai")], chung=[0])
    assert _ke_hoach_vao(db, ids, "Dán") == [20000 * c for c in CON]
    _ghi(db, admin, _chung(db, bg, "In"), 100)
    assert _nhan(db, ids, "Dán") == [800, 1200, 1200]


def test_chia_le_cong_lai_dung_va_sua_huy_me_van_khop(db, orders, lsx_svc, admin, customer):
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[("Bế", "to", "cai"), ("Dán", "cai", "cai")], chung=[0])
    me = _ghi(db, admin, _chung(db, bg, "Bế"), 8001)["batch_id"]
    assert _nhan(db, ids, "Dán") == [2000, 3001, 3000]

    san_luong.sua_so_me(db, user=admin, batch_id=me, tot=7999, ly_do="đếm lại")
    assert _nhan(db, ids, "Dán") == [2000, 3000, 2999]
    kq = db.query(SanXuatKetQuaNhanh).filter_by(batch_id=me).order_by(SanXuatKetQuaNhanh.lsx_id).all()
    assert [float(x.so_luong) for x in kq] == [2000, 3000, 2999]

    san_luong.sua_so_me(db, user=admin, batch_id=me, tot=0, ly_do="ghi nhầm")
    assert _nhan(db, ids, "Dán") == [0, 0, 0]
    assert db.query(SanXuatKetQuaNhanh).filter_by(batch_id=me).count() == 0

    san_luong.sua_so_me(db, user=admin, batch_id=me, tot=8000, ly_do="ghi lại")
    assert _nhan(db, ids, "Dán") == [2000, 3000, 3000]


def test_sua_me_bi_chan_khi_buoc_sau_da_ghi_nhieu_hon(db, orders, lsx_svc, admin, customer):
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[("Bế", "to", "cai"), ("Dán", "cai", "cai")], chung=[0])
    me = _ghi(db, admin, _chung(db, bg, "Bế"), 8000)["batch_id"]
    dan = _rieng(db, ids[0], "Dán")
    dan.trang_thai = CV_DANG_CHAY
    db.commit()
    _ghi(db, admin, dan, 1500)
    try:
        san_luong.sua_so_me(db, user=admin, batch_id=me, tot=4000, ly_do="đếm lại")
    except ValueError as e:
        assert "Dán" in str(e)
    else:
        raise AssertionError("phải chặn")
    assert float(db.get(SanXuatBatch, me).tot) == 8000
    assert _nhan(db, ids, "Dán") == [2000, 3000, 3000]


def test_goi_cu_khong_co_he_so_chia_giu_so_nhu_truoc():
    cu = [SanXuatPhuThuoc(id=i, ty_le_ghep=c, don_vi_nguon=a, don_vi_dich=b)
          for i, c, a, b in ((1, 8, "cai", "cai"), (2, 12, "to", "cai"))]
    assert san_luong.chia_theo_nhanh(100, cu) == {1: 100, 2: 1200}
    moi = [SanXuatPhuThuoc(id=i, ty_le_ghep=c, he_so_chia=c / 32) for i, c in ((1, 8), (2, 12), (3, 12))]
    assert san_luong.chia_theo_nhanh(8001, moi) == {1: 2000, 2: 3001, 3: 3000}


def test_migration_them_cot_he_so_chia_chay_hai_lan(db):
    for _ in range(2):
        db_migrations._migrate_phu_thuoc_he_so_chia(db)
    assert any(m == "0534_phu_thuoc_he_so_chia" for m, _f in db_migrations.MIGRATIONS)


def test_loi_kcs_cua_viec_chung_tinh_cho_cac_lenh_trong_bai(db, orders, lsx_svc, admin, customer):
    from app.models.san_xuat_kcs import SanXuatKcsBatch, SanXuatKcsLoi
    from app.services.san_xuat import xuong

    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Bế", "to", "cai")], chung=[0])
    cv = _chung(db, bg, "In")
    kcs = SanXuatKcsBatch(cong_viec_id=cv.id, bat_dau=_T0, ket_thuc=_T0, so_luong_nhan=10,
                          so_luong_dat=8, don_vi="to")
    db.add(kcs)
    db.flush()
    db.add(SanXuatKcsLoi(kcs_batch_id=kcs.id, so_luong=2))
    db.commit()
    assert xuong._lenh_co_loi_chua_xem(db, ids + [999999]) == set(ids)


def test_ho_so_buoc_chung_bay_so_ke_hoach_cua_bai(db, orders, lsx_svc, admin, customer):
    from app.services.lenh_sx import ho_so

    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Bế", "to", "cai")], chung=[0])
    cd = db.query(BaiGhepCongDoan).filter_by(bai_ghep_id=bg.id).one()
    cd.so_luong_vao, cd.so_luong_ra = 1030, 1000
    db.commit()
    _ghi(db, admin, _chung(db, bg, "In"), 400)
    ra = ho_so.ho_so(db, ids[0], sale_ids=None, chi_khoi={"routing"})
    chung, rieng = ra["routing"]["nodes"]
    assert (chung["so_luong_vao"], chung["so_luong_ra"], chung["lam_ra"]) == (1030, 1000, 400)
    assert chung["la_buoc_ghep"] and not rieng["la_buoc_ghep"]
    assert rieng["so_luong_ra"] == 20000


def test_vat_tu_cap_rieng_cho_lenh_trong_bai_khong_tru_vao_bai():
    from app.services.ke_hoach_vat_tu_service import chu_the_da_cap

    giay, muc, mang = ("giay", 1, 65, 86, "to"), ("vat_tu", 2, 0, 0, "kg"), ("vat_tu", 3, 0, 0, "m2")
    bai = {7: 3}
    can = {(giay, None, 3), (muc, None, 3), (mang, 7, None), (mang, None, 3)}
    assert chu_the_da_cap(giay, 7, None, bai, can) == (None, 3)      # giấy: luôn quy về bài
    assert chu_the_da_cap(muc, 7, None, bai, can) == (None, 3)       # lệnh không cần, bài cần
    assert chu_the_da_cap(mang, 7, None, bai, can) == (7, None)      # lệnh còn nhu cầu riêng
    assert chu_the_da_cap(("vat_tu", 9, 0, 0, "kg"), 7, None, bai, can) == (7, None)
    assert chu_the_da_cap(muc, 8, None, bai, can) == (8, None)       # lệnh ngoài bài


def test_khuon_cua_buoc_chung_xin_xuat_duoc(db, orders, lsx_svc, admin, customer):
    from app.models.khuon_be import KhuonBe
    from app.services.san_xuat import khuon_xuat_tra
    from app.services.san_xuat.khuon import ds_khuon

    k = KhuonBe(ma="KB-CHUNG", ten="Khuôn bài", loai="khuon_be")
    db.add(k)
    db.flush()
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Bế", "to", "cai")], chung=[0], khuon=k.id)
    cv = _chung(db, bg, "In")
    assert [x["ma"] for x in ds_khuon(cv)] == ["KB-CHUNG"]
    khuon_xuat_tra.tra(db, user=admin, cong_viec_id=cv.id)
    db.refresh(cv)
    assert cv.khuon_tra_luc is not None


def test_bo_so_mau_dung_chung_voi_giao_dien():
    mau = json.loads((Path(__file__).resolve().parents[2] / "frontend" / "src" / "pages"
                      / "thue-gia-cong" / "chiaTheoNhanh.mau.json").read_text(encoding="utf-8"))
    for m in mau:
        canhs = [SanXuatPhuThuoc(id=k, ty_le_ghep=1, he_so_chia=x) for k, x in enumerate(m["he_so"])]
        phan = san_luong.chia_theo_nhanh(m["tot"], canhs)
        assert [phan[c.id] for c in canhs] == m["phan"], m


def _giao_gia_cong(db, admin, bg, lsx_id, ten):
    """Đơn thuê ngoài cho bước riêng `ten` của một lệnh rồi mang hết bàn giao đang chờ đi."""
    v = db.query(TgcViec).filter_by(lsx_id=lsx_id).one()
    d = don_svc.tao(db, user=admin, nha_cung_cap_id=ncc(db, "Nhà phủ riêng").id, ngay_dat=date.today(),
                    dong=[{"viec_id": v.id, "sl_dat": 800, "don_gia": 500}])
    (dd,) = don_svc.ThueGiaCongRepository(db).dong_cua_don(d.id)
    db.refresh(d)
    pg, _ = pg_svc.lap(db, user=admin, don_id=d.id, expected_version=d.version,
                       dong=[{"don_dong_id": dd.id, "giao_ban_thanh_pham": True}])
    return pg


def test_sua_me_da_giao_gia_cong_giu_nguyen_ban_giao(db, orders, lsx_svc, admin, customer):
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Phủ", "to", "to"), ("Bế", "to", "cai")], chung=[0], ngoai={1})
    me = _ghi(db, admin, _chung(db, bg, "In"), 100)["batch_id"]
    dich = _rieng(db, ids[0], "Phủ")
    pg = _giao_gia_cong(db, admin, bg, ids[0], "Phủ")
    goc = db.query(SanXuatBanGiao).filter_by(dich_cong_viec_id=dich.id).one()
    goc_id, goc_version = goc.id, goc.version
    assert db.query(TgcPhieuGiaoDong).filter_by(phieu_id=pg.id).one().ban_giao_id == goc_id

    san_luong.sua_so_me(db, user=admin, batch_id=me, tot=120, ly_do="đếm lại")
    moi = db.query(SanXuatBanGiao).filter_by(dich_cong_viec_id=dich.id).one()
    assert (moi.id, float(moi.so_luong)) == (goc_id, 120) and moi.version > goc_version
    assert db.query(TgcPhieuGiaoDong).filter_by(phieu_id=pg.id).one().ban_giao_id == goc_id
    assert {x.ban_giao_id for x in db.query(SanXuatKetQuaNhanh).filter_by(batch_id=me)} >= {goc_id}

    san_luong.sua_so_me(db, user=admin, batch_id=me, tot=100, ly_do="đếm lại")
    assert float(db.get(SanXuatBanGiao, goc_id).so_luong) == 100

    for so in (99, 0):
        with pytest.raises(ValueError, match=pg.ma):
            san_luong.sua_so_me(db, user=admin, batch_id=me, tot=so, ly_do="đếm lại")
    assert float(db.get(SanXuatBanGiao, goc_id).so_luong) == 100


def test_hai_ma_cung_tram_to_thi_giao_nguyen_to(db, orders, lsx_svc, admin, customer, monkeypatch):
    goc = snapshot.ban_do_tram
    monkeypatch.setattr(snapshot, "ban_do_tram", lambda s=None: {**goc(s), "to_chay": "to"})
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Cán", "to_chay", "to_chay"), ("Bế", "to_chay", "cai")], chung=[0])
    canh = db.query(SanXuatPhuThuoc).filter(SanXuatPhuThuoc.don_vi_dich == "to_chay").all()
    assert [float(c.he_so_chia) for c in canh] == [1, 1, 1]
    assert _ke_hoach_vao(db, ids, "Cán") == [20000] * 3
    assert [float(_rieng(db, i, "Bế").he_so_quy_doi) for i in ids] == list(CON)


def test_thue_ngoai_buoc_chung_nhan_ve_chia_dung(db, orders, lsx_svc, admin, customer):
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[("Bế", "to", "cai"), ("Phủ", "cai", "cai"), ("Dán", "cai", "cai")],
                   chung=[0, 1], ngoai={1})
    be = _chung(db, bg, "Bế")
    phu = _chung(db, bg, "Phủ")
    v = db.query(TgcViec).filter_by(bai_ghep_id=bg.id).one()
    d = don_svc.tao(db, user=admin, nha_cung_cap_id=ncc(db, "Nhà phủ chung").id, ngay_dat=date.today(),
                    dong=[{"viec_id": v.id, "sl_dat": 8001, "don_gia": 500}])
    giao_sang(db, admin, be, phu, 8001)
    db.refresh(d)
    (dd,) = don_svc.ThueGiaCongRepository(db).dong_cua_don(d.id)
    pg_svc.lap(db, user=admin, don_id=d.id, expected_version=d.version,
               dong=[{"don_dong_id": dd.id, "giao_ban_thanh_pham": True}])
    nhan = User(username="nhan_chia", name="Nhận", password_hash="x", role_id=admin.role_id, is_active=True)
    db.add(nhan)
    db.commit()

    def nhan_ve(so):
        db.refresh(d)
        return pn_svc.lap(db, user=nhan, co_quyen_module=True, don_id=d.id, expected_version=d.version,
                          dong=[{"don_dong_id": dd.id, "sl_dat": so, "sl_hong": 0,
                                 "noi_ve": NOI_VE_XUONG}])[0]

    pn = nhan_ve(8000)
    assert _nhan(db, ids, "Dán") == [2000, 3000, 3000]
    pn_svc.huy(db, user=admin, phieu_id=pn.id, expected_version=pn.version, ly_do="Gõ nhầm số")
    assert _nhan(db, ids, "Dán") == [0, 0, 0]
    nhan_ve(7999)
    assert _nhan(db, ids, "Dán") == [2000, 3000, 2999]


@pytest.mark.parametrize("o_xuong", [True, False])
def test_in_chung_chua_ghi_so_thi_buoc_rieng_chi_chay_duoc_o_xuong(
        db, orders, lsx_svc, admin, customer, monkeypatch, o_xuong):
    """Sản xuất tại xưởng (In Hà Phương) nhập số sau từ tờ giấy: In chung Kết thúc mà chưa có số thì bước
    riêng của lệnh trong bài vẫn Bắt đầu và ghi được, như lệnh lẻ. Bản không bật cờ vẫn đòi bàn giao."""
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Cán", "to", "to"), ("Bế", "to", "cai")], chung=[0])
    _chung(db, bg, "In").trang_thai = CV_HOAN_THANH
    can = _rieng(db, ids[0], "Cán")
    can.trang_thai = CV_PHAT_HANH
    db.commit()
    if not o_xuong:
        with pytest.raises(ValueError):
            thuc_thi.bat_dau(db, user=admin, cong_viec_id=can.id)
        return
    monkeypatch.setattr(settings, "phan_he_bat", "san_xuat_tai_xuong")
    monkeypatch.setattr(quyen_xuong, "gate", lambda *a, **k: None)
    monkeypatch.setattr(quyen_xuong, "co_quyen", lambda *a, **k: True)
    thuc_thi.bat_dau(db, user=admin, cong_viec_id=can.id)
    db.refresh(can)
    assert can.trang_thai == CV_DANG_CHAY
    _ghi(db, admin, can, 100)


def test_to_sang_to_di_toi_buoc_cuoi_roi_nhap_kho_tung_lenh(db, orders, lsx_svc, admin, customer, monkeypatch):
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Cán", "to", "to"), ("Bồi", "to", "to"), ("Bế", "to", "cai")], chung=[0])
    _ghi(db, admin, _chung(db, bg, "In"), 100)
    for i, c in zip(ids, CON):
        for ten in ("Cán", "Bồi", "Bế"):
            cv = _rieng(db, i, ten)
            cv.trang_thai = CV_DANG_CHAY
            db.commit()
            toi_da = 100 * c if ten == "Bế" else 100
            assert dau_vao.tran_ghi(db, cv)["toi_da"] == toi_da, ten
            _ghi(db, admin, cv, toi_da)

    monkeypatch.setattr(settings, "phan_he_tat", "kcs")
    monkeypatch.setattr(settings, "phan_he_bat", "san_xuat_tai_xuong")
    monkeypatch.setattr(kho.quyen_xuong, "gate", lambda *a, **k: None)
    for i, c in zip(ids, CON):
        cuoi = _rieng(db, i, "Bế")
        assert cuoi.la_kcs_cuoi
        r = kho.tao_yeu_cau_nhap_kho_xuong(db, user=admin, cong_viec_id=cuoi.id)
        assert r["so_luong"] == 100 * c
        req = db.get(StockRequest, r["request_id"])
        assert req.san_xuat_cong_viec_id == cuoi.id and [ln.lsx_id for ln in req.lines] == [i]


def test_bang_chia_xem_truoc_qua_api_khop_so_se_ghi(client, db, orders, lsx_svc, admin, customer, monkeypatch):
    """Bảng xem trước xếp theo mã lệnh, đơn vị lẻ phải theo thứ tự CẠNH (`thu`) như lúc ghi."""
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[("Bế", "to", "cai"), ("Phủ", "cai", "cai"), ("Dán", "cai", "cai")],
                   chung=[0, 1], ngoai={1})
    for i, ma in zip(ids, ("LSX-C", "LSX-B", "LSX-A")):
        db.get(Lsx, i).ma = ma
    db.commit()
    be, phu = _chung(db, bg, "Bế"), _chung(db, bg, "Phủ")
    v = db.query(TgcViec).filter_by(bai_ghep_id=bg.id).one()
    d = don_svc.tao(db, user=admin, nha_cung_cap_id=ncc(db, "Nhà phủ API").id, ngay_dat=date.today(),
                    dong=[{"viec_id": v.id, "sl_dat": 8001, "don_gia": 500}])
    giao_sang(db, admin, be, phu, 8001)
    db.refresh(d)
    (dd,) = don_svc.ThueGiaCongRepository(db).dong_cua_don(d.id)
    pg_svc.lap(db, user=admin, don_id=d.id, expected_version=d.version,
               dong=[{"don_dong_id": dd.id, "giao_ban_thanh_pham": True}])
    # Cửa quyền có test riêng; ở đây soi đúng thứ lược đồ API trả ra.
    monkeypatch.setattr(AuthorizationService, "can", lambda *a, **k: True)
    h = _login(client, "admin", "admin123")
    r = client.get(f"/api/thue-gia-cong/viec/nhan-ve/moi?viec_id={v.id}", headers=h)
    assert r.status_code == 200, r.text
    bang = r.json()["viec"][0]["chia_theo_lenh"]
    assert [x["lsx_ma"] for x in bang] == ["LSX-A", "LSX-B", "LSX-C"]
    xem = san_luong.chia_theo_nhanh(8001, [SanXuatPhuThuoc(id=x["thu"], he_so_chia=x["he_so_nhan"])
                                           for x in bang])
    xem_theo_lenh = [xem[x["thu"]] for x in sorted(bang, key=lambda x: ids.index(x["lsx_id"]))]

    nhan = User(username="nhan_api", name="Nhận", password_hash="x", role_id=admin.role_id, is_active=True)
    db.add(nhan)
    db.commit()
    db.refresh(d)
    pn_svc.lap(db, user=nhan, co_quyen_module=True, don_id=d.id, expected_version=d.version,
               dong=[{"don_dong_id": dd.id, "sl_dat": 8001, "sl_hong": 0, "noi_ve": NOI_VE_XUONG}])
    assert xem_theo_lenh == _nhan(db, ids, "Dán") == [2000, 3001, 3000]
