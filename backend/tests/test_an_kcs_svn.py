"""Ẩn KCS ở Sao Việt Nhật (`docs/superpowers/plans/2026-12-23-an-kcs-sao-viet-nhat.md`, máy chủ).

Cấu hình đúng của SVN: `kcs` TẮT, KHÔNG bật Sản xuất tại xưởng. Thành phẩm sang kho bằng nút Gửi nhập kho ở bước
cuối, bấm trong Việc của tổ, gác bằng ô Thực hiện lệnh của tổ.
"""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.config import settings
from app.models.department import Department
from app.models.lsx import TT_DA_PHAT_HANH, Lsx
from app.models.order import Order
from app.models.san_xuat import BUOC_THUE_NGOAI, CV_DANG_CHAY, CV_HOAN_THANH
from app.models.stock_request import StockRequest
from app.models.user import User
from app.realtime import hub
from app.routers import san_xuat as router_sx
from app.services import don_hang_san_xuat as dhsx
from app.services import thue_gia_cong
from app.services.lenh_sx import boi_canh
from app.services.quyen_to import SCOPE_OWN
from app.services.rbac_service import AuthorizationService
from app.repositories.rbac_repo import RoleRepository
from app.services.san_xuat import board, dau_vao, dong_lenh, kho, san_luong, thuc_thi
from tests.quyen_to_fixtures import cap_quyen_to
from tests.test_ghep_bai_chia_san_luong import IN, _bai, _chung, _ghi, _rieng
from tests.test_san_xuat_kcs import (  # noqa: F401
    _batch,
    _cv_kcs,
    _ghi_tot,
    admin,
    customer,
    db,
    lsx_svc,
    orders,
)
from tests.test_san_xuat_nhap_kho_tp import _huy_boi_kho, _nhan
from tests.test_san_xuat_thuc_thi import _cvs, _emp


def _cau_hinh_svn(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "giao_hang,tai_san,kcs")
    monkeypatch.setattr(settings, "phan_he_bat", "")


@pytest.fixture
def svn(monkeypatch):
    _cau_hinh_svn(monkeypatch)


def _nguoi(db, ten, to, *, viec=("run_order",), scope=None) -> User:
    u = User(username=ten, name=ten, password_hash="x", department_id=to.id)
    db.add(u)
    db.flush()
    cap_quyen_to(db, u, to, viec=viec, **({"scope": scope} if scope else {}))
    db.commit()
    return u


def _gui(db, cv, user) -> dict:
    return kho.tao_yeu_cau_nhap_kho_xuong(db, user=user, cong_viec_id=cv.id)


def _so_yeu_cau(db, cv) -> int:
    return db.query(StockRequest).filter_by(san_xuat_cong_viec_id=cv.id).count()


def _chi_tiet(db, user, cv) -> dict:
    authz = AuthorizationService(RoleRepository(db))
    return board.chi_tiet_cong_viec(db, user, authz, cong_viec_id=cv.id)


def test_gui_mot_phan_ghi_them_gui_tiep(db, orders, lsx_svc, admin, customer, svn):
    to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    tho = _nguoi(db, "to_truong_gui", to)
    b = _ghi_tot(db, cv, 90)
    assert _chi_tiet(db, tho, cv)["nhap_kho"] == {"con_gui": 90, "da_gui": 0, "da_nhan": 0}

    r = router_sx.gui_nhap_kho(cv.id, db, tho)
    assert r["so_luong"] == 90 and r["cong_viec_id"] == cv.id
    assert _chi_tiet(db, tho, cv)["nhap_kho"] == {"con_gui": 0, "da_gui": 90, "da_nhan": 0}
    with pytest.raises(HTTPException) as e:          # bấm hai lần: chỉ một yêu cầu
        router_sx.gui_nhap_kho(cv.id, db, tho)
    assert e.value.status_code == 409
    assert _so_yeu_cau(db, cv) == 1

    db.refresh(b)
    with pytest.raises(ValueError, match="Đã gửi nhập kho"):
        san_luong.sua_so_me(db, user=admin, batch_id=b.id, tot=70, expected_version=b.version)

    _ghi_tot(db, cv, 40)
    assert router_sx.gui_nhap_kho(cv.id, db, tho)["so_luong"] == 40


def test_chi_nguoi_thuc_hien_lenh_cua_to_moi_gui(db, orders, lsx_svc, admin, customer, svn):
    to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    _ghi_tot(db, cv, 50)
    xem = _nguoi(db, "chi_xem", to, viec=())
    with pytest.raises(HTTPException) as e:
        router_sx.gui_nhap_kho(cv.id, db, xem)
    assert e.value.status_code == 403

    cua_toi = _nguoi(db, "cua_toi", to, scope=SCOPE_OWN)
    ho_so = _emp(db, to, "NV-AN-KCS", user_id=cua_toi.id)
    db.commit()
    with pytest.raises(PermissionError):             # việc chưa giao cho mình
        _gui(db, cv, cua_toi)
    assert _so_yeu_cau(db, cv) == 0
    thuc_thi.phan_cong(db, user=admin, cong_viec_id=cv.id, employee_id=ho_so.id)
    assert _gui(db, cv, cua_toi)["so_luong"] == 50


def test_buoc_giua_va_buoc_thue_ngoai_khong_gui(db, orders, lsx_svc, admin, customer, svn):
    to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=False)
    _ghi_tot(db, cv, 50)
    tho = _nguoi(db, "tho_buoc_giua", to)
    assert _chi_tiet(db, tho, cv)["nhap_kho"] is None
    with pytest.raises(HTTPException) as e:
        router_sx.gui_nhap_kho(cv.id, db, tho)
    assert e.value.status_code == 400
    cv.la_kcs_cuoi = True
    cv.loai_buoc = BUOC_THUE_NGOAI
    db.commit()
    with pytest.raises(ValueError, match="thuê gia công"):
        _gui(db, cv, tho)


def test_kcs_bat_thi_404_va_khong_co_khoi_nhap_kho(db, orders, lsx_svc, admin, customer, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "")
    to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    _ghi_tot(db, cv, 50)
    tho = _nguoi(db, "tho_kcs_bat", to)
    assert _chi_tiet(db, tho, cv)["nhap_kho"] is None
    with pytest.raises(HTTPException) as e:
        router_sx.gui_nhap_kho(cv.id, db, tho)
    assert e.value.status_code == 404
    assert _so_yeu_cau(db, cv) == 0


def test_kho_nhan_va_huy_doi_so_o_to(db, orders, lsx_svc, admin, customer, svn, monkeypatch):
    to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    _ghi_tot(db, cv, 100)
    r = _gui(db, cv, admin)
    tin: list[tuple[dict, dict]] = []
    monkeypatch.setattr(hub, "gui", lambda su_kien, **kw: tin.append((su_kien, kw)))
    _nhan(db, admin, r["request_id"], 30)
    # Router phiếu kho / yêu cầu kho gọi hàm này sau commit.
    kho.phat_su_kien_kho(db.get(StockRequest, r["request_id"]), bao_nguoi_tao=True)
    cua_to = [s for s, _ in tin if s["type"] == "san_xuat_cong_viec_changed"]
    assert cua_to, "kho nhận thì Việc của tổ phải tự đổi số"
    assert _chi_tiet(db, admin, cv)["nhap_kho"] == {"con_gui": 0, "da_gui": 100, "da_nhan": 30}
    tin.clear()
    _huy_boi_kho(db, r["request_id"])
    kho.phat_su_kien_kho(db.get(StockRequest, r["request_id"]), bao_nguoi_tao=True)
    assert [s for s, _ in tin if s["type"] == "san_xuat_cong_viec_changed"]
    assert _chi_tiet(db, admin, cv)["nhap_kho"] == {"con_gui": 70, "da_gui": 30, "da_nhan": 30}


def test_lenh_cu_co_so_kcs_da_gui_mot_phan_chi_gui_phan_con_lai(db, orders, lsx_svc, admin, customer, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "")
    to, cv, res = _batch(db, orders, lsx_svc, admin, customer, dat=60, khong_dat=10, tot=100, cuoi=True)
    kho.tao_yeu_cau_nhap_kho_cong_doan(db, user=res["nguoi_kcs"], cong_viec_id=cv.id)   # KCS đã gửi 60
    _cau_hinh_svn(monkeypatch)
    assert _chi_tiet(db, admin, cv)["nhap_kho"] == {"con_gui": 30, "da_gui": 60, "da_nhan": 0}
    assert _gui(db, cv, admin)["so_luong"] == 30        # Tốt 100 − lỗi cũ 10 − đã gửi 60


def test_huy_hieu_va_chip_khong_dem_loi_kcs_cu(db, orders, lsx_svc, admin, customer, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "")
    to, cv, _res = _batch(db, orders, lsx_svc, admin, customer, dat=60, khong_dat=40, cuoi=True)
    tho = _nguoi(db, "tho_dem_loi", to, viec=("run_order", "confirm_output"))

    def dem() -> tuple[int, int, set, float]:
        cho = board.cho_xac_nhan(db, tho, team_id=to.id)
        q, _ = board._pham_vi_doc(db, tho, to.id)
        ban = board.work_items(db, tho, AuthorizationService(RoleRepository(db)),
                               team_id=to.id, nhom="phang")
        dong = next(x for x in ban["cong_viec"] if x["id"] == cv.id)
        return (len(cho["kcs_loi"]), len(board._to_cho_xac_nhan(db, q.tron["confirm_output"])),
                board._cv_cho_theo_loai(db, q, to.id)["kcs"], dong["kcs_loi"])

    assert dem() == (1, 1, {cv.id}, 40)
    _cau_hinh_svn(monkeypatch)
    assert dem() == (0, 0, set(), 0)


def test_don_lam_xong_kho_nhan_du_khong_can_dong_lenh(db, orders, lsx_svc, admin, customer, svn):
    to, cv = _cv_kcs(db, orders, lsx_svc, admin, customer, cuoi=True)
    for c in _cvs(db, to):
        c.trang_thai = CV_HOAN_THANH
        if c.id != cv.id:
            c.la_kcs_cuoi = False
    for l in db.query(Lsx).filter(Lsx.order_id == db.get(Lsx, cv.lsx_id).order_id):
        l.trang_thai = TT_DA_PHAT_HANH
    db.commit()
    _ghi_tot(db, cv, 90)
    r = _gui(db, cv, admin)                               # bước đã Hoàn thành vẫn gửi được
    _nhan(db, admin, r["request_id"], 90)
    ids = sorted({c.lsx_id for c in _cvs(db, to) if c.lsx_id})
    lenh = {l.id: l for l in db.query(Lsx).filter(Lsx.id.in_(ids))}
    assert cv.lsx_id in kho.lenh_coi_nhu_dong(boi_canh.nap(db, ids), lenh, ids)
    order = db.get(Order, db.get(Lsx, cv.lsx_id).order_id)
    mon = dhsx.tom_tat_nhieu_don(db, [order])[order.id]["mon"]
    cum = [m for m in mon if any(x["id"] == cv.lsx_id for x in m["lenh"])]
    assert cum and cum[0]["o"] != dhsx.O_CHO_KHO


def test_cau_chu_may_chu_khong_nhac_kcs(db, orders, lsx_svc, admin, customer, svn):
    assert "KCS" not in thue_gia_cong.cau_chan_xuong()
    assert "KCS" not in dong_lenh.cau_chan_da_dong()
    cau = dau_vao._cau_tran({}, type("Cv", (), {"don_vi_ra": "cai"})(), {
        "nguon_ten": "In", "da_nhan": 100, "don_vi_nhan": "to", "he_so": 1, "toi_da": 90, "loi_kcs": 10})
    assert "KCS" not in cau and "Lỗi đã bắt 10" in cau


def test_bai_ghep_gui_theo_tung_lenh(db, orders, lsx_svc, admin, customer, svn):
    """In chung tờ ghép, Bế riêng từng lệnh: mỗi lệnh gửi đúng số của mình ở bước cuối riêng."""
    bg, ids = _bai(db, orders, lsx_svc, admin, customer, buoc=[IN, ("Bế", "cai", "cai")], chung=[0])
    in_chung = _chung(db, bg, "In")
    _ghi(db, admin, in_chung, 100)
    be = [_rieng(db, i, "Bế") for i in ids]
    for cv, so in zip(be, (30, 50)):
        cv.trang_thai = CV_DANG_CHAY
        db.commit()
        _ghi(db, admin, cv, so)
    tho = _nguoi(db, "to_truong_ghep", db.get(Department, be[0].department_id))
    assert _gui(db, be[0], tho)["so_luong"] == 30
    assert _chi_tiet(db, tho, be[1])["nhap_kho"] == {"con_gui": 50, "da_gui": 0, "da_nhan": 0}
    assert _gui(db, be[1], tho)["so_luong"] == 50
    assert [_so_yeu_cau(db, cv) for cv in be] == [1, 1, 0]
