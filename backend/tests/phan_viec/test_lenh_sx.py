"""Khâu lập lệnh: việc còn mở tới khi lệnh được bấm SẴN SÀNG, người giữ là người phụ trách của lệnh.

Chốt đơn đủ cọc thì phần mềm tự sinh lệnh Nháp chưa giao, nên đo "dòng chưa có lệnh" là việc tự đóng ngay.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models.bai_ghep import BaiGhep, BaiGhepThanhVien
from app.models.lsx import Lsx
from app.models.module_notification import ModuleNotification
from app.models.order import STATUS_CANCELLED, Order, OrderLine
from app.models.phan_viec import CACH_AI_RANH, CACH_CHIA, CACH_MOT_NGUOI, VIEC_CHO, VIEC_DA_GIAO, VIEC_HUY, VIEC_XONG, PhanViecSo
from app.models.role import RolePermission
from app.models.user import User
from app.repositories.audit_repo import AuditLogRepository
from app.repositories.document_sequence_repo import DocumentSequenceRepository
from app.repositories.lsx_repo import LsxRepository
from app.repositories.rbac_repo import RoleRepository
from app.security import hash_password
from app.services.lsx_giao import LsxGiaoService
from app.services.lsx_service import LsxService
from app.services.phan_viec import cau_hinh, may, xem, xem_bang
from app.services.rbac_service import AuthorizationService
from app.services.sequence_service import SequenceService
from tests.phan_viec.test_may_viec import _lam, _mot, _nguoi, _nhan, _sua, _viec
from tests.test_sales_invoices_api import _headers, _sales_order

KHAU = "lap_lenh_sx"


def _svc(db) -> LsxService:
    return LsxService(db, LsxRepository(db), AuditLogRepository(db), SequenceService(DocumentSequenceRepository(db)))


def _ke_hoach(*ten: str) -> list[int]:
    """Người của vai nhận việc, có quyền Thao tác ở Lệnh sản xuất (nhận được lệnh ở màn Lệnh)."""
    ra = [_nguoi(t) for t in ten]
    with SessionLocal() as db:
        RoleRepository(db).set_permission(role_id=ra[0][1], module_key="san_xuat", can_read=True, can_create=True,
                                          can_update=True, can_reassign=True, scope="all")
        db.commit()
    return [ra[0][1], *(i for i, _v in ra)]


def _don(suffix: str, so_dong: int = 1) -> tuple[int, list[int]]:
    don, _ = _sales_order(suffix=suffix)
    with SessionLocal() as db:
        goc = db.scalars(select(OrderLine).where(OrderLine.order_id == don)).first()
        for i in range(1, so_dong):
            cot = {c.name: getattr(goc, c.name) for c in OrderLine.__table__.columns if c.name != "id"}
            db.add(OrderLine(**{**cot, "description": f"Món {i + 1}"}))
        db.commit()
    return don, _dong(don)


def _dong(don: int) -> list[int]:
    with SessionLocal() as db:
        return list(db.scalars(select(OrderLine.id).where(OrderLine.order_id == don).order_by(OrderLine.id)))


def _xuong_san_xuat(don: int) -> list[int]:
    """Như chốt đơn đủ cọc: đơn chuyển sản xuất rồi phần mềm tự sinh lệnh cho mọi dòng."""
    _sua(Order, don, san_xuat_released_at=datetime.now(timezone.utc))
    with SessionLocal() as db:
        admin = db.query(User).filter_by(username="admin").first()
        kq = _svc(db).tu_sinh_cho_don(don, actor=admin)
        assert not kq["hong"], kq
    with SessionLocal() as db:
        return list(db.scalars(select(Lsx.id).where(Lsx.order_id == don).order_by(Lsx.order_line_id)))


def _phu_trach(lsx_id: int) -> int | None:
    with SessionLocal() as db:
        return db.get(Lsx, lsx_id).nguoi_phu_trach_id


def _giao_o_man_lenh(nguoi: int, lsx_ids=(), bai_ids=()) -> None:
    with SessionLocal() as db:
        LsxGiaoService(_svc(db)).giao(lsx_ids=list(lsx_ids), bai_ghep_ids=list(bai_ids), nguoi_nhan_id=nguoi,
                                      actor=db.get(User, nguoi), owner_ids=None, phu_trach_ids=None)


def _dang_nhap(client, ai: int) -> dict:
    _sua(User, ai, password_hash=hash_password("matkhau123"))
    with SessionLocal() as db:
        ten = db.get(User, ai).username
    r = client.post("/api/auth/login", json={"username": ten, "password": "matkhau123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _doi_trang_thai(client, lsx_id: int, trang_thai: str, dau: dict | None = None) -> None:
    r = client.post(f"/api/lsx/{lsx_id}/trang-thai", json={"trang_thai": trang_thai}, headers=dau or _headers(client))
    assert r.status_code == 200, r.text


@pytest.fixture(autouse=True)
def _du_du_lieu(monkeypatch):
    """Đơn thử không có bài tính giá nên lệnh luôn "còn thiếu"; phần kiểm thiếu có test riêng ở lệnh sản xuất."""
    monkeypatch.setattr(LsxService, "thieu_cua", lambda self, lsx: [])


def _con_lai(viec_id: int) -> float:
    with SessionLocal() as db:
        return db.scalar(select(PhanViecSo.con).where(PhanViecSo.viec_id == viec_id))


def _admin() -> int:
    with SessionLocal() as db:
        return db.query(User).filter_by(username="admin").first().id


def test_don_tu_sinh_lenh_thi_viec_van_mo(client):
    vai, _a = _ke_hoach("kh1")
    _nhan("lenh_san_xuat", vai)
    don, _ = _don("LSX1")
    assert _viec(KHAU, don) == []  # chưa xuống sản xuất
    lenh = _xuong_san_xuat(don)
    assert len(lenh) == 1
    v = _mot(KHAU, don)
    assert (v.trang_thai, v.nguoi_id) == (VIEC_CHO, None)


def test_san_sang_la_xong_phan_minh_mo_lai_de_sua_thi_viec_hien_lai(client):
    vai, a = _ke_hoach("kh1")
    _nhan("lenh_san_xuat", vai, CACH_AI_RANH)
    don, _ = _don("LSX2", so_dong=2)
    mot, hai = _xuong_san_xuat(don)
    _lam(may.nhan, _mot(KHAU, don).id, a)

    _doi_trang_thai(client, mot, "san_sang")
    v = _mot(KHAU, don)
    assert (v.trang_thai, _con_lai(v.id)) == (VIEC_DA_GIAO, 1)
    _doi_trang_thai(client, hai, "san_sang")
    v = _mot(KHAU, don)
    assert (v.trang_thai, v.nguoi_id, v.nguoi_xong_id) == (VIEC_XONG, a, _admin())

    for _ in range(2):  # Mở lại để sửa hai lần vẫn một việc
        _doi_trang_thai(client, mot, "nhap")
        v = _mot(KHAU, don)
        assert (v.trang_thai, v.nguoi_id) == (VIEC_DA_GIAO, a)
    _sua(Lsx, mot, trang_thai="cho_bo_sung")
    assert _mot(KHAU, don).trang_thai == VIEC_DA_GIAO


def test_xep_lich_day_roi_thu_hoi_khong_mo_lai_viec(client):
    vai, a = _ke_hoach("kh1")
    _nhan("lenh_san_xuat", vai, CACH_AI_RANH)
    don, _ = _don("LSX10")
    lsx, = _xuong_san_xuat(don)
    _lam(may.nhan, _mot(KHAU, don).id, a)
    _doi_trang_thai(client, lsx, "san_sang")

    r = client.post(f"/api/xep-lich/phat-hanh/{lsx}", headers=_headers(client))
    assert r.status_code == 200, r.text
    r = client.delete(f"/api/xep-lich/phat-hanh/{lsx}?ly_do=thiếu khổ", headers=_headers(client))
    assert r.status_code == 200, r.text
    assert _mot(KHAU, don).trang_thai == VIEC_XONG


def test_mo_lai_khong_gui_tin_cho_nguoi_vua_bam(client):
    vai, a = _ke_hoach("kh1")
    _nhan("lenh_san_xuat", vai, CACH_AI_RANH)
    don, _ = _don("LSX11")
    lsx, = _xuong_san_xuat(don)
    _lam(may.nhan, _mot(KHAU, don).id, a)
    dau = _dang_nhap(client, a)
    _doi_trang_thai(client, lsx, "san_sang", dau)
    assert _mot(KHAU, don).nguoi_xong_id == a

    def tin() -> int:
        with SessionLocal() as db:
            return len(db.scalars(select(ModuleNotification.id).where(
                ModuleNotification.recipient_user_id == a, ModuleNotification.event_type.like("phan_viec%"))).all())

    truoc = tin()
    _doi_trang_thai(client, lsx, "nhap", dau)
    assert (_mot(KHAU, don).trang_thai, tin()) == (VIEC_DA_GIAO, truoc)


def test_nhan_viec_thi_lenh_co_nguoi_phu_trach_tra_lai_thi_ve_chua_giao(client):
    vai, a = _ke_hoach("kh1")
    _nhan("lenh_san_xuat", vai, CACH_AI_RANH)
    don, _ = _don("LSX3")
    lsx, = _xuong_san_xuat(don)
    v = _mot(KHAU, don)

    _lam(may.nhan, v.id, a)
    assert _phu_trach(lsx) == a
    _lam(may.tra_lai, v.id, a, "Đang kẹt việc khác")
    assert _phu_trach(lsx) is None
    assert (_mot(KHAU, don).trang_thai, _mot(KHAU, don).nguoi_id) == (VIEC_CHO, None)


def test_giao_o_man_lenh_thi_viec_sang_nguoi_do(client):
    vai, a, b = _ke_hoach("kh1", "kh2")
    _nhan("lenh_san_xuat", vai)
    don, _ = _don("LSX4")
    lsx, = _xuong_san_xuat(don)

    _giao_o_man_lenh(a, lsx_ids=[lsx])
    assert (_mot(KHAU, don).trang_thai, _mot(KHAU, don).nguoi_id) == (VIEC_DA_GIAO, a)
    _giao_o_man_lenh(b, lsx_ids=[lsx])
    assert _mot(KHAU, don).nguoi_id == b


def test_hai_lenh_giao_hai_nguoi_thi_tach_theo_dong(client):
    vai, a, b = _ke_hoach("kh1", "kh2")
    _nhan("lenh_san_xuat", vai)
    don, (d1, d2) = _don("LSX5", so_dong=2)
    mot, hai = _xuong_san_xuat(don)

    _giao_o_man_lenh(a, lsx_ids=[mot])
    giu = {v.nguoi_id: v.dong_ids for v in _viec(KHAU, don)}
    assert giu == {a: [d1], None: [d2]}
    _giao_o_man_lenh(b, lsx_ids=[hai])
    assert {v.nguoi_id: (v.dong_ids, v.trang_thai) for v in _viec(KHAU, don)} == {
        a: ([d1], VIEC_DA_GIAO), b: ([d2], VIEC_DA_GIAO)}
    _doi_trang_thai(client, mot, "san_sang")
    assert {v.nguoi_id: v.trang_thai for v in _viec(KHAU, don)} == {a: VIEC_XONG, b: VIEC_DA_GIAO}


def test_nguoi_luon_nhan_thi_lenh_tu_sinh_cung_mang_nguoi_do(client):
    vai, a = _ke_hoach("kh1")
    _nhan("lenh_san_xuat", vai, CACH_MOT_NGUOI, a)
    don, _ = _don("LSX6")
    lsx, = _xuong_san_xuat(don)
    assert _mot(KHAU, don).nguoi_id == a and _phu_trach(lsx) == a


def test_lenh_trong_bai_ghep_thi_giao_o_bai(client):
    vai, a = _ke_hoach("kh1")
    _nhan("lenh_san_xuat", vai, CACH_AI_RANH)
    don1, _ = _don("LSX7")
    don2, _ = _don("LSX8")
    mot, = _xuong_san_xuat(don1)
    hai, = _xuong_san_xuat(don2)
    with SessionLocal() as db:
        bg = BaiGhep(ma="BG-PV-1", ten="Bài hai đơn")
        db.add(bg)
        db.flush()
        db.add_all([BaiGhepThanhVien(bai_ghep_id=bg.id, lsx_id=i) for i in (mot, hai)])
        db.commit()
        bai = bg.id

    _lam(may.nhan, _mot(KHAU, don1).id, a)
    with SessionLocal() as db:
        assert db.get(BaiGhep, bai).nguoi_phu_trach_id == a
    assert (_phu_trach(mot), _phu_trach(hai)) == (a, a)
    assert _mot(KHAU, don2).nguoi_id == a


def test_huy_don_thi_viec_huy(client):
    vai, _a = _ke_hoach("kh1")
    _nhan("lenh_san_xuat", vai)
    don, _ = _don("LSX9")
    _xuong_san_xuat(don)
    _sua(Order, don, status=STATUS_CANCELLED)
    assert _mot(KHAU, don).trang_thai == VIEC_HUY


def _quyen(vai: int, **o) -> None:
    """Đặt lại đúng các ô của vai ở Lệnh sản xuất."""
    with SessionLocal() as db:
        cot = {f"can_{k}": k in o for k in ("read", "create", "update", "reassign")}
        dong = db.scalar(select(RolePermission).where(RolePermission.role_id == vai,
                                                      RolePermission.module_key == "san_xuat"))
        if dong is None:
            db.add(RolePermission(role_id=vai, module_key="san_xuat", scope="all", **cot))
        else:
            for k, v in cot.items():
                setattr(dong, k, v)
        db.commit()


def _quyen_tren_man(viec_id: int, ai: int) -> tuple[bool, bool, list[str]]:
    """`(nút làm ở ngăn, nút làm ở bảng, ô còn thiếu)`."""
    with SessionLocal() as db:
        user, authz = db.get(User, ai), AuthorizationService(RoleRepository(db))
        the = xem.mot_viec(db, user, authz, viec_id)
        bang = xem_bang.trang(db, user, authz, cach_xem="mine", vai=None, tim="", khaus=[], qua_han=False,
                              nguoi=None, sap=None, giam=False, page=1, page_size=25)
    dong = [r for r in _moi_dict(bang) if r.get("id") == viec_id and "canMake" in r]
    return the["actions"]["create"], dong[0]["canMake"], the["item"]["missing"]


def _moi_dict(x):
    if isinstance(x, dict):
        yield x
        x = list(x.values())
    if isinstance(x, list):
        for y in x:
            yield from _moi_dict(y)


def test_con_lenh_chua_san_sang_thi_doi_o_sua(client):
    ai, vai = _nguoi("kh1")
    _nhan("lenh_san_xuat", vai, CACH_AI_RANH)
    don, _ = _don("Q1")
    _xuong_san_xuat(don)
    v = _mot(KHAU, don)
    _quyen(vai, read=1)
    _lam(may.nhan, v.id, ai)

    assert _quyen_tren_man(v.id, ai) == (False, False, ["Thao tác ở Lệnh sản xuất"])
    _quyen(vai, read=1, update=1)
    assert _quyen_tren_man(v.id, ai) == (True, True, [])


def test_con_dong_chua_co_lenh_thi_doi_o_them_va_giao_lenh(client):
    ai, vai = _nguoi("kh1")
    _nhan("lenh_san_xuat", vai, CACH_AI_RANH)
    don, _ = _don("Q2")
    _sua(Order, don, san_xuat_released_at=datetime.now(timezone.utc))  # chưa sinh lệnh
    v = _mot(KHAU, don)
    _quyen(vai, read=1, update=1)
    _lam(may.nhan, v.id, ai)

    assert _quyen_tren_man(v.id, ai) == (False, False, ["Thao tác và Giao lệnh ở Lệnh sản xuất"])
    _quyen(vai, read=1, create=1, reassign=1)  # nút tạo lệnh cho dòng đơn đòi cả hai
    assert _quyen_tren_man(v.id, ai) == (True, True, [])


def test_vai_nhan_thieu_o_thi_tab_phan_viec_canh_bao(client):
    _ai, vai = _nguoi("kh1")
    _nhan("lenh_san_xuat", vai, CACH_AI_RANH)

    def canh_bao() -> list[str]:
        with SessionLocal() as db:
            return next(m for m in cau_hinh.nguoi_nhan(db)["modules"] if m["type"] == "lenh_san_xuat")["warnings"]

    _quyen(vai, read=1, create=1)
    assert "cannotDoOrder" in canh_bao()
    _quyen(vai, read=1, create=1, update=1)
    assert "cannotDoOrder" in canh_bao()  # còn dòng chưa có lệnh thì phải giao được lệnh
    _quyen(vai, read=1, create=1, update=1, reassign=1)
    assert canh_bao() == []


def test_san_sang_lenh_cua_nguoi_thu_nhat_chi_viec_nguoi_do_xong(client):
    vai, a, b = _ke_hoach("kh1", "kh2")
    _nhan("lenh_san_xuat", vai)
    don, _ = _don("Q3", so_dong=2)
    mot, hai = _xuong_san_xuat(don)
    _giao_o_man_lenh(a, lsx_ids=[mot])
    _giao_o_man_lenh(b, lsx_ids=[hai])

    _doi_trang_thai(client, mot, "san_sang")
    assert {v.nguoi_id: v.trang_thai for v in _viec(KHAU, don)} == {a: VIEC_XONG, b: VIEC_DA_GIAO}
    _doi_trang_thai(client, mot, "nhap")
    ds = _viec(KHAU, don)
    assert len(ds) == 2 and {v.nguoi_id: v.trang_thai for v in ds} == {a: VIEC_DA_GIAO, b: VIEC_DA_GIAO}


def test_tra_lai_thi_lan_dong_bo_sau_khong_gan_lai_nguoi_cu(client):
    vai, a = _ke_hoach("kh1")
    _nhan("lenh_san_xuat", vai, CACH_CHIA)
    don, _ = _don("Q4")
    lsx, = _xuong_san_xuat(don)
    v = _mot(KHAU, don)
    _giao_o_man_lenh(a, lsx_ids=[lsx])
    _lam(may.tra_lai, v.id, a, "Đang kẹt việc khác")

    _sua(Order, don, san_xuat_released_at=datetime.now(timezone.utc))  # lưu lại đơn, máy đo lại
    _sua(Lsx, lsx, is_rush=True)  # lưu lại lệnh
    assert (_phu_trach(lsx), _mot(KHAU, don).nguoi_id) == (None, None)
