"""Gói D2: luồng ban đầu dựng đúng bằng cách đang duyệt, chứng từ đang chờ được mở lượt."""
from __future__ import annotations

import json

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal
from app.models.duyet import DuyetLuong, DuyetLuongBan, DuyetLuot, DuyetViec
from app.models.module_notification import ModuleNotification
from app.models.purchase import PR_PENDING, PurchaseRequest
from app.models.quotation import Quote, STATUS_PENDING_APPROVAL
from app.models.role import RolePermission
from app.models.user import User
from app.repositories.quotation_repo import QuotationRepository
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.security import hash_password
from app.services.duyet import dang_ky, luong_ban_dau, may
from app.services.rbac_service import AuthorizationService
from app.services.purchase_service import PurchaseService
from app.services.quotation_service import QuotationService
from tests.duyet.test_bao_gia_don_mua import _bg, _don
from tests.test_quotation_approval import _h, _token

BAN = {"sao_viet_nhat": ("", ""), "ha_phuong": ("thuong_mai", "duyet_don_mua")}


@pytest.fixture
def admin(client):
    return _h(_token(client))


def _ban(monkeypatch, ten: str) -> None:
    bat, tat = BAN[ten]
    monkeypatch.setattr(settings, "phan_he_bat", bat)
    monkeypatch.setattr(settings, "phan_he_tat", tat)


def _dung(**kw) -> list[str]:
    with SessionLocal() as db:
        xong = luong_ban_dau.dung_luong(db, **kw)
        db.commit()
        return xong


def _to_chuc() -> dict[str, int]:
    """Cây Khối > Tổ, thêm phòng Khác; vai duyệt đủ ba phạm vi, mỗi vai một người ở từng phòng."""
    with SessionLocal() as db:
        phong_kho, vai_kho, nguoi_kho = DepartmentRepository(db), RoleRepository(db), UserRepository(db)
        khoi = phong_kho.create(name="Khối X")
        to = phong_kho.create(name="Tổ X")
        to.parent_id = khoi.id
        khac = phong_kho.create(name="Phòng Khác")
        db.commit()
        phong = {"khoi": khoi.id, "to": to.id, "khac": khac.id}
        nguoi = {}
        for pham_vi in ("all", "department", "own"):
            vai = vai_kho.create(name=f"Duyệt {pham_vi}", department_id=khoi.id)
            vai_kho.set_permission(role_id=vai.id, module_key="bao_gia", can_read=True, scope=pham_vi,
                                   can_approve_exception=True)
            vai_kho.set_permission(role_id=vai.id, module_key="ke_toan", can_read=True, scope=pham_vi,
                                   can_approve=True)
            for ten, ma_phong in phong.items():
                u = nguoi_kho.create(username=f"{pham_vi}_{ten}", name=f"{pham_vi}_{ten}",
                                     password_hash=hash_password("matkhau123"))
                nguoi_kho.set_assignment(u, department_id=ma_phong, role_id=vai.id, is_active=True)
                nguoi[f"{pham_vi}_{ten}"] = u.id
        db.commit()
        return nguoi


def _cho(model, ma: int, chu: int) -> None:
    """Chứng từ đang chờ duyệt như trước khi có bộ máy: chỉ đổi trạng thái, không có lượt."""
    with SessionLocal() as db:
        obj = db.get(model, ma)
        if model is Quote:
            obj.status, obj.salesperson_id, obj.customer_id, obj.created_by = STATUS_PENDING_APPROVAL, chu, None, chu
        else:
            obj.status, obj.created_by_user_id = PR_PENDING, chu
        db.commit()


def _duyet_cu(model, ma: int) -> set[int]:
    """Ai bấm được nút duyệt cũ: đúng ô quyền của route, rồi đúng phép kiểm phạm vi của service."""
    with SessionLocal() as db:
        authz = AuthorizationService(RoleRepository(db))
        obj, ra = db.get(model, ma), set()
        for u in db.scalars(select(User).where(User.is_active.is_(True))):
            if model is Quote:
                if authz.can(u, "bao_gia", "approve_exception") and QuotationRepository(db).can_access(
                        quote=obj, scope=authz.scope_for(u, "bao_gia"), actor=u):
                    ra.add(u.id)
            elif authz.can(u, "ke_toan", "approve"):
                svc = PurchaseService.__new__(PurchaseService)
                svc.authz, svc.users = authz, UserRepository(db)
                if svc._co_duoc_xem(obj, u):
                    ra.add(u.id)
        return ra


def _duyet_moi(khoa: str, ma: int) -> set[int]:
    with SessionLocal() as db:
        return set(db.scalars(select(DuyetViec.nguoi_id).join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id).where(
            DuyetLuot.loai == khoa, DuyetLuot.ban_ghi_id == ma, DuyetViec.trang_thai == "pending")))


def _mo() -> None:
    with SessionLocal() as db:
        may.mo_luot_ton_dong(db)


@pytest.mark.parametrize("chu", ["own_to", "own_khoi", "department_khac"])
def test_nguoi_duyet_truoc_va_sau_bang_nhau(client, admin, monkeypatch, chu):
    nguoi = _to_chuc()
    for ban in BAN:
        _ban(monkeypatch, ban)
        _dung(ghi_de=True)
        _ban(monkeypatch, "sao_viet_nhat")  # sau khi dựng, cờ không còn được đọc
        q = _bg(client, admin)
        _cho(Quote, q["id"], nguoi[chu])
        if ban == "sao_viet_nhat":
            d = _don(client, admin)
            _cho(PurchaseRequest, d["id"], nguoi[chu])
            _mo()
            cu, moi = _duyet_cu(PurchaseRequest, d["id"]), _duyet_moi("don_mua_hang", d["id"])
            # Phạm vi phòng của đơn mua chỉ tính đúng phòng lập đơn, không tính phòng cấp trên.
            assert cu == moi
            cung = {"own_to": "department_to", "own_khoi": "department_khoi", "department_khac": "department_khac"}[chu]
            phong = {nguoi[f"department_{p}"] for p in ("to", "khoi", "khac")}
            assert moi & phong == {nguoi[cung]}  # phòng cha (của own_to) và phòng con (của own_khoi) không vào
        else:
            # Hà Phương: chỉ báo giá đặc thù mới phải duyệt, ép đặc thù bằng giá trị.
            with SessionLocal() as db:
                from app.models.quotation import QuoteVersion

                v = db.get(QuoteVersion, db.get(Quote, q["id"]).current_version_id)
                v.subtotal_amount = v.final_amount = 2_000_000_000
                db.commit()
            _mo()
        assert _duyet_moi("bao_gia", q["id"]) == _duyet_cu(Quote, q["id"])
        assert _duyet_cu(Quote, q["id"]), "ca thử phải có người duyệt"


@pytest.mark.parametrize("chu, pham_vi, duoc", [
    # Phiếu của Tổ: department_to cùng phòng, department_khoi phòng cha.
    ("own_to", "ownUnit", {"to"}), ("own_to", "unit", {"to", "khoi"}), ("own_to", None, {"to", "khoi", "khac"}),
    # Phiếu của Khối: department_khoi cùng phòng, department_to phòng con.
    ("own_khoi", "ownUnit", {"khoi"}), ("own_khoi", "unit", {"khoi"}), ("own_khoi", None, {"to", "khoi", "khac"}),
])
def test_thu_voi_chung_tu_tinh_dung_pham_vi_phong(client, admin, chu, pham_vi, duoc):
    nguoi = _to_chuc()
    d = _don(client, admin)
    _cho(PurchaseRequest, d["id"], nguoi[chu])
    with SessionLocal() as db:
        vai = str(db.get(User, nguoi["department_to"]).role_id)
        phong = db.get(User, nguoi[chu]).department_id
    nguon = {"kind": "role", "role": vai, **({"scope": pham_vi} if pham_vi else {})}
    so_do = luong_ban_dau.so_do_mot_buoc([nguon])
    mong = {str(nguoi[f"department_{p}"]) for p in duoc}
    # Thử với chứng từ đang có, rồi thử bằng ô "Phòng của đơn".
    for than in ({"documentId": str(d["id"])}, {"values": {"phong_id": str(phong)}}):
        r = client.post("/api/duyet/types/don_mua_hang/resolve", headers=admin, json={"definition": so_do, **than})
        assert r.status_code == 200, r.text
        assert {m["id"] for m in r.json()["steps"][0]["members"]} == mong, than
    # Người giữ vai không lọc theo phạm vi.
    r = client.get("/api/duyet/types/don_mua_hang/roleHolders", headers=admin)
    assert r.json()[vai]["total"] == 3


def test_pham_vi_phong_la_thi_so_do_bi_tu_choi(client, admin):
    so_do = luong_ban_dau.so_do_mot_buoc([{"kind": "role", "role": "1", "scope": "phong"}])
    r = client.post("/api/duyet/types/don_mua_hang/resolve", headers=admin, json={"definition": so_do})
    assert r.status_code in (400, 422) and "scope" in r.text, r.text


def test_mo_luot_khong_gui_chuong_va_chay_lai_khong_mo_them(client, admin):
    nguoi = _to_chuc()
    q, d = _bg(client, admin), _don(client, admin)
    _cho(Quote, q["id"], nguoi["own_to"])
    _cho(PurchaseRequest, d["id"], nguoi["own_to"])
    _dung(ghi_de=True)

    def dem():
        with SessionLocal() as db:
            return (db.scalar(select(func.count()).select_from(ModuleNotification)),
                    db.scalar(select(func.count()).select_from(DuyetLuot)))

    chuong, luot = dem()
    _mo()
    assert dem() == (chuong, luot + 2)
    _mo()
    assert dem() == (chuong, luot + 2)


def test_chay_lai_khong_ghi_de_luong_da_sua(client, admin):
    def ban(loai):
        with SessionLocal() as db:
            return db.scalar(select(DuyetLuong.ban_hien_tai).where(DuyetLuong.loai == loai))

    assert _dung() == []  # migration đã dựng khi khởi tạo DB
    truoc = ban("bao_gia")
    _dung(ghi_de=True)
    assert ban("bao_gia") == truoc + 1
    assert _dung() == [] and ban("bao_gia") == truoc + 1


def test_chua_co_vai_thi_la_truong_don_vi(client, admin):
    with SessionLocal() as db:
        for p in db.scalars(select(RolePermission)):
            p.can_approve_exception = p.can_approve = False
        db.commit()
    _dung(ghi_de=True)
    with SessionLocal() as db:
        for loai in ("bao_gia", "don_mua_hang"):
            so_do = db.scalars(select(DuyetLuongBan.so_do).join(DuyetLuong, DuyetLuong.id == DuyetLuongBan.luong_id)
                               .where(DuyetLuong.loai == loai, DuyetLuongBan.so_ban == DuyetLuong.ban_hien_tai)).one()
            assert [n["who"] for n in so_do["nodes"] if n["kind"] == "step"] == [[luong_ban_dau.NGUON_TRUONG_DON_VI]]


@pytest.mark.parametrize("ban", list(BAN))
def test_so_do_dung_ra_hop_le_voi_man_quy_trinh(client, admin, monkeypatch, ban):
    """Sơ đồ dựng ra phải lưu lại được nguyên vẹn ở màn Quy trình duyệt."""
    _to_chuc()
    _ban(monkeypatch, ban)
    _dung(ghi_de=True)
    for loai in ("bao_gia", "don_mua_hang"):
        luong = client.get(f"/api/duyet/types/{loai}/flow", headers=admin).json()
        so_do = luong["graph"]
        r = client.put(f"/api/duyet/types/{loai}/flow", headers=admin,
                       json={"definition": so_do, "expectedVersion": luong["version"], "active": True})
        assert r.status_code == 200, r.text
        assert client.get(f"/api/duyet/types/{loai}/flow", headers=admin).json()["graph"] == so_do


@pytest.mark.parametrize("ban,ten", [
    ("sao_viet_nhat", []),
    ("ha_phuong", ["Đơn thương mại", "Dưới 1.000.000.000, không dưới vốn, trong mức khách, đủ giấy", "Còn lại"]),
])
def test_ten_nhanh_bao_gia_noi_dieu_kien(client, admin, monkeypatch, ban, ten):
    _to_chuc()
    _ban(monkeypatch, ban)
    _dung(ghi_de=True)
    so_do = client.get("/api/duyet/types/bao_gia/flow", headers=admin).json()["graph"]
    assert [b["label"] for n in so_do["nodes"] if n["kind"] == "condition" for b in n["branches"]] == ten
    if not ten:  # bản không có hàng thương mại: một bước thẳng
        assert [n["kind"] for n in so_do["nodes"]] == ["start", "step", "end"]


def test_gia_tri_cao_tinh_ca_phan_ke(client, admin, monkeypatch):
    """Mốc 1 tỷ soi số lên hoá đơn: giá bán trước VAT cộng phần kê, như cổng đặc thù."""
    q = _bg(client, admin)
    that = QuotationService.exception_eval
    monkeypatch.setattr(QuotationService, "exception_eval",
                        lambda self, quote: that(self, quote) | {"subtotal": 900_000_000, "ke_amount": 200_000_000.0})
    with SessionLocal() as db:
        assert dang_ky.lay("bao_gia").doc(db, db.get(Quote, q["id"])).gia_tri["truoc_vat"] == 1_100_000_000


_KET = {"bao_gia": (Quote, _bg), "don_mua_hang": (PurchaseRequest, _don)}


def _trang_thai_va_ket(client, h, khoa, ma) -> tuple[str, bool]:
    duong = f"/api/quotations/{ma}" if khoa == "bao_gia" else f"/api/purchase-requests/{ma}"
    r = client.get(duong, headers=h).json()
    return r["status"], ("draft" in r["allowed_transitions"]) if khoa == "bao_gia" else r["ket_duyet"]


def _rut_ve(client, h, khoa, ma):
    if khoa == "bao_gia":
        return client.post(f"/api/quotations/{ma}/transition", json={"to_status": "draft"}, headers=h)
    return client.post(f"/api/purchase-requests/{ma}/rut-ve-nhap", headers=h)


def _gui_di(client, h, khoa, ma):
    if khoa == "bao_gia":
        return client.post(f"/api/quotations/{ma}/transition", json={"to_status": "pending_approval"}, headers=h)
    return client.post(f"/api/purchase-requests/{ma}/submit", headers=h)


@pytest.mark.parametrize("ca", ["khong_ai_duyet", "khong_con_nguoi_lap"])
@pytest.mark.parametrize("khoa", ["bao_gia", "don_mua_hang"])
def test_ket_cho_duyet_khong_mo_duoc_luot_thi_rut_ve_nhap(client, admin, khoa, ca):
    """Chờ duyệt từ trước mà lúc nâng cấp không mở được lượt: người dùng rút về nháp rồi gửi lại."""
    _dung(ghi_de=True)
    model, tao = _KET[khoa]
    ma = tao(client, admin)["id"]
    with SessionLocal() as db:
        chu = db.scalar(select(User.id).where(User.username == "admin"))
    _cho(model, ma, chu)
    with SessionLocal() as db:
        if ca == "khong_con_nguoi_lap":
            obj = db.get(model, ma)
            if model is Quote:
                obj.created_by = obj.salesperson_id = obj.customer_id = None
            else:
                obj.created_by_user_id = None
        else:  # người duyệt duy nhất trong luồng đã nghỉ
            nghi = UserRepository(db).create(username="nghi_viec", name="Nghỉ", password_hash=hash_password("x"))
            nghi.is_active = False
            ban = db.scalars(select(DuyetLuongBan).join(DuyetLuong, DuyetLuong.id == DuyetLuongBan.luong_id)
                             .where(DuyetLuong.loai == khoa).order_by(DuyetLuongBan.so_ban.desc())).first()
            so_do = json.loads(json.dumps(ban.so_do))
            for nut in so_do["nodes"]:
                if nut["kind"] == "step":
                    nut["who"] = [{"kind": "user", "userIds": [str(nghi.id)]}]
            ban.so_do = so_do
        db.commit()
    _mo()
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(DuyetLuot)) == 0

    assert _trang_thai_va_ket(client, admin, khoa, ma) == ("pending_approval", True)
    assert _rut_ve(client, admin, khoa, ma).status_code == 200
    assert _trang_thai_va_ket(client, admin, khoa, ma) == ("draft", False)

    _dung(ghi_de=True)
    r = _gui_di(client, admin, khoa, ma)
    assert r.status_code == 200, r.text
    assert _trang_thai_va_ket(client, admin, khoa, ma) == ("pending_approval", False)
    assert _rut_ve(client, admin, khoa, ma).status_code == 409  # đang có lượt: quyết theo luồng


def test_ha_phuong_cho_duyet_ma_luong_moi_khong_can_duyet_thi_van_di_tiep_duoc(client, admin, monkeypatch):
    """Bản Hà Phương: chứng từ đang chờ mà luồng không có bước. Báo giá tự về nháp (không sinh giá vốn, công nợ, tin) để gửi khách; đơn mua có cọc sẽ lên hàng chờ chi nên giữ
    nguyên, người lập bấm Chốt đơn."""
    _ban(monkeypatch, "ha_phuong")
    _dung(ghi_de=True)
    with SessionLocal() as db:
        chu = db.scalar(select(User.id).where(User.username == "admin"))
    q, d = _bg(client, admin)["id"], _don(client, admin)["id"]
    _cho(Quote, q, chu)
    _cho(PurchaseRequest, d, chu)
    _mo()
    assert _trang_thai_va_ket(client, admin, "bao_gia", q) == ("draft", False)
    assert _trang_thai_va_ket(client, admin, "don_mua_hang", d) == ("pending_approval", True)
    r = client.post(f"/api/quotations/{q}/transition", json={"to_status": "sent"}, headers=admin)
    assert r.status_code == 200, r.text
    r = _gui_di(client, admin, "don_mua_hang", d)
    assert r.status_code == 200 and r.json()["status"] == "approved", r.text
