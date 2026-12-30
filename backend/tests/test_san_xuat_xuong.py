"""Phân hệ `san_xuat_tai_xuong` (In Hà Phương): một người nhập hộ cả xưởng.

Soi tầng service, không qua HTTP:
  · cờ tắt ⇒ SVN y nguyên (người chỉ có quyền module mới không làm được gì ở tổ);
  · cờ bật ⇒ cổng quyền đọc module `san_xuat_xuong` theo 4 ô (Điều hành / Ghi sản lượng / Xin vật
    tư / Đã xem lỗi KCS), không hardcode theo tên vai;
  · phát hành thẳng thành việc sẵn sàng, KHÔNG qua khay bộ phận, kể cả bước không khai tổ;
  · Ngày làm lưu cạnh lần ghi, không được sau hôm nay;
  · bàn giao khác tổ tự xác nhận nhưng `cung_to` vẫn lưu đúng sự thật.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.config import settings
from app.models.department import Department
from app.models.lsx import LsxCongDoan
from app.models.role import SCOPE_ALL, Role
from app.models.san_xuat import CV_DANG_CHAY, CV_HOAN_THANH, SanXuatCongViec
from app.models.san_xuat_san_luong import BG_XAC_NHAN, SanXuatBatch
from app.models.user import User
from app.repositories.rbac_repo import RoleRepository
from app.services.san_xuat import ban_giao, quyen_xuong, san_luong, thuc_thi
from tests.test_san_xuat_thuc_thi import (  # noqa: F401
    _cvs,
    _phat_hanh_vao_to,
    _to_khoan,
    admin,
    customer,
    db,
    lsx_svc,
    orders,
)


@pytest.fixture
def bat_xuong(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "san_xuat_tai_xuong")


def _nguoi(db, ten: str, **cot) -> User:
    """Người có vai riêng, chỉ các ô `cot` của module `san_xuat_xuong` bật (như quản trị tích ma trận)."""
    u = User(username=ten, name=ten, password_hash="x")
    db.add(u)
    db.flush()
    phong = Department(name=f"Phòng {ten}", code=f"PH-{ten}"[:30])
    db.add(phong)
    db.flush()
    vai = Role(name=f"Vai {ten}", department_id=phong.id)
    db.add(vai)
    db.flush()
    u.role_id = vai.id
    RoleRepository(db).set_permission(
        role_id=vai.id, module_key=quyen_xuong.MODULE, scope=SCOPE_ALL, can_read=True, **cot,
    )
    db.commit()
    return u


def _mot_cv(db, orders, lsx_svc, admin, customer, *, ma="TO-XUONG"):
    to = _to_khoan(db, admin, ma=ma)
    _phat_hanh_vao_to(db, orders, lsx_svc, admin, customer, to.id)
    cv = _cvs(db, to)[0]
    cv.du_kien_bat_dau = None
    cv.du_kien_ket_thuc = None
    db.commit()
    return to, cv


# --- Cờ + cổng quyền ------------------------------------------------------------------------
def test_co_tat_thi_module_bi_tat(monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "")
    assert not quyen_xuong.dang_bat()
    monkeypatch.setattr(settings, "phan_he_bat", "san_xuat_tai_xuong")
    assert quyen_xuong.dang_bat()


def test_co_tat_quyen_module_khong_thay_quyen_to(db, orders, lsx_svc, admin, customer, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "")
    to, cv = _mot_cv(db, orders, lsx_svc, admin, customer)
    quan_doc = _nguoi(db, "quan_doc_tat", can_update=True)
    with pytest.raises(PermissionError):
        thuc_thi.bat_dau(db, user=quan_doc, cong_viec_id=cv.id)


def test_bon_o_quyen_tach_rieng(db, admin, bat_xuong):
    quan_doc = _nguoi(db, "quan_doc", can_update=True, can_request=True, can_manage_status=True)
    ke_toan = _nguoi(db, "ke_toan", can_record_output=True)
    nguoi_la = _nguoi(db, "nguoi_la")
    assert quyen_xuong.quyen_tren_viec(db, quan_doc) == {
        "run_order": True, "confirm_output": False, "warehouse": True, "xem_loi_kcs": True}
    assert quyen_xuong.quyen_tren_viec(db, ke_toan) == {
        "run_order": False, "confirm_output": True, "warehouse": False, "xem_loi_kcs": False}
    assert not any(quyen_xuong.quyen_tren_viec(db, nguoi_la).values())
    # Giám đốc của DB trắng có đủ ô nên cũng nhận; quản đốc và người lạ thì không.
    assert sorted(quyen_xuong.nguoi_nhan_ghi(db)) == sorted([admin.id, ke_toan.id])


# --- Phát hành thẳng sẵn sàng ----------------------------------------------------------------
def test_phat_hanh_thang_khong_qua_khay_bo_phan(db, orders, lsx_svc, admin, customer, bat_xuong):
    to, cv = _mot_cv(db, orders, lsx_svc, admin, customer)
    assert cv.bo_phan_id is None and cv.department_id == to.id
    assert cv.da_giao_at is None  # không có bước Giao nào để chờ


def test_buoc_khong_khai_to_van_chay_tron_luong(db, orders, lsx_svc, admin, customer, bat_xuong):
    """Quyết định 2: bước không khai tổ (`department_id` NULL) vẫn phát hành, bắt đầu, ghi, kết thúc."""
    from tests.test_san_xuat_board import _hai_lsx_san_sang
    from app.services.san_xuat import release

    a, b = _hai_lsx_san_sang(db, orders, lsx_svc, admin, customer)
    db.query(LsxCongDoan).filter(LsxCongDoan.lsx_id.in_([a.id, b.id])).update(
        {LsxCongDoan.department_id: None}, synchronize_session=False)
    db.commit()
    release.phat_hanh(db, lsx_ids={a.id, b.id}, actor=admin)
    db.commit()
    cv = (db.query(SanXuatCongViec).filter(SanXuatCongViec.lsx_id == a.id)
          .order_by(SanXuatCongViec.id).first())
    assert cv is not None and cv.department_id is None and cv.bo_phan_id is None
    cv.du_kien_bat_dau = cv.du_kien_ket_thuc = None
    db.commit()

    quan_doc = _nguoi(db, "qd_khong_to", can_update=True)
    ke_toan = _nguoi(db, "kt_khong_to", can_record_output=True)
    thuc_thi.bat_dau(db, user=quan_doc, cong_viec_id=cv.id)
    db.refresh(cv)
    assert cv.trang_thai == CV_DANG_CHAY
    san_luong.tao_batch(db, user=ke_toan, cong_viec_id=cv.id, tong=10, tot=10, hong=0, tu_giao=False)
    thuc_thi.ket_thuc(db, user=quan_doc, cong_viec_id=cv.id)
    db.refresh(cv)
    assert cv.trang_thai == CV_HOAN_THANH


# --- Cổng bắt đầu / ghi theo ô quyền ---------------------------------------------------------
def test_quan_doc_bat_dau_ke_toan_ghi_va_cheo_bi_chan(db, orders, lsx_svc, admin, customer, bat_xuong):
    to, cv = _mot_cv(db, orders, lsx_svc, admin, customer)
    quan_doc = _nguoi(db, "qd_chan", can_update=True)
    ke_toan = _nguoi(db, "kt_chan", can_record_output=True)
    with pytest.raises(PermissionError):
        thuc_thi.bat_dau(db, user=ke_toan, cong_viec_id=cv.id)       # kế toán không điều hành
    thuc_thi.bat_dau(db, user=quan_doc, cong_viec_id=cv.id)          # không cần đứng tên tổ nào
    with pytest.raises(PermissionError):
        san_luong.tao_batch(db, user=quan_doc, cong_viec_id=cv.id, tong=5, tot=5, hong=0, tu_giao=False)
    res = san_luong.tao_batch(db, user=ke_toan, cong_viec_id=cv.id, tong=5, tot=5, hong=0, tu_giao=False)
    assert res["batch_id"]


# --- Ngày làm --------------------------------------------------------------------------------
def test_ngay_lam_luu_va_chan_tuong_lai(db, orders, lsx_svc, admin, customer, bat_xuong):
    to, cv = _mot_cv(db, orders, lsx_svc, admin, customer)
    quan_doc = _nguoi(db, "qd_ngay", can_update=True)
    ke_toan = _nguoi(db, "kt_ngay", can_record_output=True)
    thuc_thi.bat_dau(db, user=quan_doc, cong_viec_id=cv.id)

    hom_qua = date.today() - timedelta(days=1)
    r = san_luong.tao_batch(db, user=ke_toan, cong_viec_id=cv.id, tong=7, tot=7, hong=0,
                            ngay_lam=hom_qua, tu_giao=False)
    assert db.get(SanXuatBatch, r["batch_id"]).ngay_lam == hom_qua

    mai = date.today() + timedelta(days=2)
    with pytest.raises(ValueError, match="Ngày làm"):
        san_luong.tao_batch(db, user=ke_toan, cong_viec_id=cv.id, tong=1, tot=1, hong=0,
                            ngay_lam=mai, tu_giao=False)

    # Không gửi ngày ⇒ lấy hôm nay (giờ xưởng), không để trống để bảng lần ghi luôn có ngày.
    r2 = san_luong.tao_batch(db, user=ke_toan, cong_viec_id=cv.id, tong=2, tot=2, hong=0, tu_giao=False)
    assert db.get(SanXuatBatch, r2["batch_id"]).ngay_lam is not None


def test_co_tat_khong_ghi_ngay_lam(db, orders, lsx_svc, admin, customer, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_tat", "")
    monkeypatch.setattr(settings, "phan_he_bat", "")
    to, cv = _mot_cv(db, orders, lsx_svc, admin, customer)
    cv.trang_thai = CV_DANG_CHAY
    db.commit()
    r = san_luong.tao_batch(db, user=admin, cong_viec_id=cv.id, tong=3, tot=3, hong=0, tu_giao=False)
    assert db.get(SanXuatBatch, r["batch_id"]).ngay_lam is None


# --- Bàn giao tự xác nhận ----------------------------------------------------------------------
def test_ban_giao_khac_to_tu_xac_nhan_nhung_cung_to_giu_su_that(db, orders, lsx_svc, admin, customer, bat_xuong):
    from tests.test_san_xuat_ban_giao import _hai_cv

    to, cv1, cv2, _lsx = _hai_cv(db, orders, lsx_svc, admin, customer, ma="TO-XUONG-BG")
    khac = Department(name="Tổ Khác Xưởng", code="TO-KHAC-X", la_san_xuat=True)
    db.add(khac)
    db.flush()
    cv2.department_id = khac.id
    db.commit()
    ke_toan = _nguoi(db, "kt_bg", can_record_output=True)
    b = san_luong.tao_batch(db, user=ke_toan, cong_viec_id=cv1.id, tong=20, tot=20, hong=0,
                            tu_giao=False)["batch_id"]
    bg = ban_giao.lap_ban_giao(db, user=ke_toan, nguon_cv=cv1, dich_cv=cv2, so_luong=20,
                               don_vi="tờ", batch_ids=[b])
    assert bg.trang_thai == BG_XAC_NHAN                      # khác tổ nhưng không chờ ai
    assert bg.cung_to is False                               # sự thật vẫn là khác tổ
    assert bg.xac_nhan_by_id is not None


def test_sua_lan_ghi_o_xuong_giu_ban_giao_da_nhan_va_khong_bao_ai(db, orders, lsx_svc, admin, customer, bat_xuong):
    from tests.test_san_xuat_ban_giao import _hai_cv

    to, cv1, cv2, _lsx = _hai_cv(db, orders, lsx_svc, admin, customer, ma="TO-XUONG-SUA")
    khac = Department(name="Tổ Khác Sửa", code="TO-KHAC-SUA", la_san_xuat=True)
    db.add(khac)
    db.flush()
    cv2.department_id = khac.id
    db.commit()
    ke_toan = _nguoi(db, "kt_sua", can_record_output=True)
    _nguoi(db, "kt_sua_2", can_record_output=True)          # người sẽ nhận nhầm toast nếu có
    b = san_luong.tao_batch(db, user=ke_toan, cong_viec_id=cv1.id, tong=20, tot=20, hong=0,
                            tu_giao=False)["batch_id"]
    bg = ban_giao.lap_ban_giao(db, user=ke_toan, nguon_cv=cv1, dich_cv=cv2, so_luong=20,
                               don_vi="tờ", batch_ids=[b])
    db.commit()

    ra = san_luong.sua_so_me(db, user=ke_toan, batch_id=b, tot=15)

    db.refresh(bg)
    assert float(bg.so_luong) == 15
    assert bg.trang_thai == BG_XAC_NHAN and bg.xac_nhan_luc is not None   # không kẹt chờ ai
    assert ra["ban_giao"]["notify_user_ids"] == []
    assert ra["ban_giao"]["su_kien"] == "sua"


# --- Migration ---------------------------------------------------------------------------------
def test_migration_0525_0526_idempotent(db):
    from app.db_migrations import (
        _migrate_san_xuat_batch_ngay_lam,
        _migrate_san_xuat_xuong_module,
    )
    from app.models.module import Module

    _migrate_san_xuat_xuong_module(db)
    _migrate_san_xuat_xuong_module(db)
    assert db.query(Module).filter_by(key="san_xuat_xuong").count() == 1
    _migrate_san_xuat_batch_ngay_lam(db)
    _migrate_san_xuat_batch_ngay_lam(db)
