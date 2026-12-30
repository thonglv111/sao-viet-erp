"""Nút "Làm" chỉ hiện khi người giữ việc đủ quyền lập chứng từ của khâu: mở ra rồi mới báo 403 là sai."""
from __future__ import annotations


import pytest
from types import SimpleNamespace

from app.db import SessionLocal
from app.models.order import Order
from app.models.quotation import Quote
from app.models.phan_viec import CACH_AI_RANH, CACH_MOT_NGUOI, VIEC_DA_GIAO, VIEC_XONG
from app.models.purchase import PR_REJECTED, DepartmentPurchaseRequest, PurchaseRequest
from app.models.role import RolePermission
from app.models.stock_request import REQ_APPROVED, StockRequest, StockRequestLine
from app.models.user import User
from app.repositories.rbac_repo import RoleRepository
from app.services.phan_viec import cau_hinh, xem
from app.services.phan_viec.khau import KHAU
from app.security import hash_password
from app.services.rbac_service import AuthorizationService
from tests.giao_hang_fixtures import giao_het
from tests.test_payables_api import _headers, _needed_date, _supplier
from tests.phan_viec.test_may_viec import _bao_gia, _don, _mot, _nguoi, _nhan, _sales_order, _sua
from tests.test_hoa_don_mua_api import _dot_1000
from tests.test_payables_api import _da_mua


def _cap(vai_id: int, module: str, **o) -> None:
    with SessionLocal() as db:
        db.add(RolePermission(role_id=vai_id, module_key=module, scope="all", **o))
        db.commit()


def _lam_duoc(viec_id: int, nguoi: int) -> bool:
    with SessionLocal() as db:
        the = xem.mot_viec(db, db.get(User, nguoi), AuthorizationService(RoleRepository(db)), viec_id)
    return the["actions"]["create"]


@pytest.mark.parametrize("quyen,duoc", [({}, False), ({"can_read": True}, False), ({"can_create": True}, True)])
def test_lap_don_ban_can_quyen_lap_don(client, quyen, duoc):
    ai, vai = _nguoi("sale")
    _nhan("don_hang_ban", vai, CACH_MOT_NGUOI, ai)
    if quyen:
        _cap(vai, "don_hang_ban", **quyen)
    viec = _mot("lap_don_ban", _bao_gia("BG-Q-1"))
    assert viec.nguoi_id == ai

    assert _lam_duoc(viec.id, ai) is duoc


def test_lap_don_ban_phai_thay_duoc_chinh_bao_gia_do(client):
    """Cửa `POST /api/orders` đọc phạm vi Đơn hàng bán trên báo giá: ngoài phạm vi là "Không tìm thấy báo giá"."""
    ai, vai = _nguoi("sale")
    _nhan("don_hang_ban", vai, CACH_MOT_NGUOI, ai)
    with SessionLocal() as db:
        db.add(RolePermission(role_id=vai, module_key="don_hang_ban", scope="own", can_read=True, can_create=True))
        db.commit()
    bid = _bao_gia("BG-Q-2")
    viec = _mot("lap_don_ban", bid)

    assert _the_cua(viec.id, ai)["missing"] == ["Xem báo giá này ở Đơn hàng bán"] and not _lam_duoc(viec.id, ai)
    _sua(Quote, bid, salesperson_id=ai)
    assert _the_cua(viec.id, ai)["missing"] == [] and _lam_duoc(viec.id, ai)


def _nguon_hoa_don() -> int:
    don, _ = _sales_order(total=1_000_000, suffix="Q-HD")
    with SessionLocal() as db:
        dong = db.get(Order, don).lines[0].id
    giao_het(don, {dong: 100})
    return don


def _nguon_phieu_kho() -> int:
    with SessionLocal() as db:
        yc = StockRequest(ma="YC-Q-1", loai="XUAT", trang_thai=REQ_APPROVED, nguoi_tao_id=1)
        yc.lines.append(StockRequestLine(hang_loai="vat_tu", hang_id=1, dvt="kg", sl_de_nghi=10, sl_duyet=8))
        db.add(yc)
        db.commit()
        return yc.id


def _nguon_phieu_thu() -> int:
    don, _ = _sales_order(total=1_000_000, suffix="Q-PT")
    _sua(Order, don, deposit_pct=30)
    return don


@pytest.mark.parametrize("khau,loai,module,tao_nguon", [
    ("lap_hoa_don_ban", "hoa_don_ban", "hoa_don_ban", _nguon_hoa_don),
    ("lap_phieu_kho", "phieu_kho", "kho", _nguon_phieu_kho),
    ("lap_phieu_thu", "phieu_thu", "phieu_thu", _nguon_phieu_thu),
])
@pytest.mark.parametrize("quyen,duoc", [
    ({"can_create": True}, False),  # màn lập đọc dữ liệu của chính phân hệ: thiếu quyền xem là 403
    ({"can_read": True, "can_create": True}, True),
])
def test_lap_chung_tu_can_quyen_xem_va_lap(client, khau, loai, module, tao_nguon, quyen, duoc):
    ai, vai = _nguoi("kt3")
    _cap(vai, module, **quyen)
    if khau == "lap_phieu_thu":  # thu cọc còn phải xem được chính đơn đó
        _cap(vai, "don_hang_ban", can_read=True)
    _nhan(loai, vai, CACH_MOT_NGUOI, ai)

    assert _lam_duoc(_mot(khau, tao_nguon()).id, ai) is duoc


def _the_cua(viec_id: int, nguoi: int) -> dict:
    with SessionLocal() as db:
        return xem.mot_viec(db, db.get(User, nguoi), AuthorizationService(RoleRepository(db)), viec_id)["item"]


def test_thu_coc_doi_xem_duoc_chinh_don_do(client):
    """Cửa thu cọc đọc phạm vi Đơn hàng bán: không thấy đơn thì bấm Lập phiếu thu báo "Không tìm thấy"."""
    ai, vai = _nguoi("thu")
    _nhan("phieu_thu", vai, CACH_MOT_NGUOI, ai)
    _cap(vai, "phieu_thu", can_read=True, can_create=True)
    don, _ = _sales_order(total=1_000_000, suffix="Q-COC")
    _sua(Order, don, deposit_pct=30)
    viec = _mot("lap_phieu_thu", don)

    assert _the_cua(viec.id, ai)["missing"] == ["Xem ở Đơn hàng bán"] and not _lam_duoc(viec.id, ai)
    with SessionLocal() as db:
        db.add(RolePermission(role_id=vai, module_key="don_hang_ban", scope="own", can_read=True))
        db.commit()
    assert _the_cua(viec.id, ai)["missing"] == ["Xem đơn này ở Đơn hàng bán"]
    with SessionLocal() as db:
        db.query(RolePermission).filter_by(role_id=vai, module_key="don_hang_ban").update({"scope": "all"})
        db.commit()
    assert _the_cua(viec.id, ai)["missing"] == [] and _lam_duoc(viec.id, ai)


def test_vai_nhan_phieu_thu_khong_xem_duoc_don_thi_canh_bao(client):
    _ai, vai = _nguoi("thu")
    _nhan("phieu_thu", vai, CACH_AI_RANH)
    _cap(vai, "phieu_thu", can_read=True, can_create=True)

    def canh_bao() -> list[str]:
        with SessionLocal() as db:
            return next(m for m in cau_hinh.nguoi_nhan(db)["modules"] if m["type"] == "phieu_thu")["warnings"]

    assert "cannotSeeOrder" in canh_bao()
    _cap(vai, "don_hang_ban", can_read=True)
    assert "cannotSeeOrder" not in canh_bao()


def test_the_viec_thu_tien_noi_con_thu_coc_hay_thu_hoa_don(client):
    ai, vai = _nguoi("thu")
    _nhan("phieu_thu", vai, CACH_MOT_NGUOI, ai)
    don, _ = _sales_order(total=1_000_000, suffix="Q-TOM")
    _sua(Order, don, deposit_pct=30)
    viec = _mot("lap_phieu_thu", don)
    assert _the_cua(viec.id, ai)["summary"]["depositOnly"] is False  # không xem được tiền thì không nói gì
    _cap(vai, "phieu_thu", can_read=True)
    tom = _the_cua(viec.id, ai)["summary"]
    assert (tom["amount"], tom["depositOnly"]) == (300_000, True)


def _yeu_cau_giay(client) -> int:
    h = _headers(client)
    _supplier(client, h, name="NCC Quyen Dat")
    r = client.post("/api/department-purchase-requests", json={
        "source_type": "kinh_doanh", "purpose": "Mua giấy", "needed_date": _needed_date(),
        "lines": [{"item_name": "Giấy Duplex", "unit": "tờ", "quantity": 500}],
    }, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_dat_mua_can_quyen_lap_don_mua_va_thay_duoc_yeu_cau(client):
    """Form đơn mua dựng từ chính yêu cầu: không thấy yêu cầu phòng khác thì mở ra trống."""
    ai, vai = _nguoi("tm2")
    _nhan("don_mua_hang", vai, CACH_MOT_NGUOI, ai)
    yc = _yeu_cau_giay(client)
    viec = _mot("dat_mua", yc)
    with SessionLocal() as db:
        db.add(RolePermission(role_id=vai, module_key="thu_mua", scope="own", can_read=True))
        db.commit()
    assert _the_cua(viec.id, ai)["missing"] == ["Thao tác ở Mua hàng", "Xem yêu cầu này ở Yêu cầu mua hàng"]

    with SessionLocal() as db:
        db.query(RolePermission).filter_by(role_id=vai, module_key="thu_mua").update({"can_create": True, "can_update": True})
        db.add(RolePermission(role_id=vai, module_key="yeu_cau_mua_hang", scope="all", can_read=True))
        db.commit()
    assert _the_cua(viec.id, ai)["missing"] == [] and _lam_duoc(viec.id, ai)


def test_dai_viec_dat_mua_co_nguoi_lap_yeu_cau(client):
    ai, vai = _nguoi("tm3")
    _nhan("don_mua_hang", vai, CACH_MOT_NGUOI, ai)
    viec = _mot("dat_mua", _yeu_cau_giay(client))
    r = client.get(f"/api/phan-viec/items/{viec.id}/road", headers=_headers(client))
    assert r.status_code == 200, r.text
    assert r.json()["source"]["made"]["kind"] == "create"


def _nguoi_dat_mua(pham_vi: str = "own") -> tuple[int, int]:
    ai, vai = _nguoi("tm4")
    _nhan("don_mua_hang", vai, CACH_MOT_NGUOI, ai)
    with SessionLocal() as db:
        db.add(RolePermission(role_id=vai, module_key="thu_mua", scope=pham_vi,
                              can_read=True, can_create=True, can_update=True))
        db.add(RolePermission(role_id=vai, module_key="yeu_cau_mua_hang", scope="all", can_read=True))
        db.commit()
    return ai, vai


def _lap_don_mua(client, yc: int) -> dict:
    h = _headers(client)
    dong = client.get(f"/api/department-purchase-requests/{yc}", headers=h).json()["lines"][0]["id"]
    ncc = client.get("/api/suppliers", headers=h).json()["items"][0]["id"]
    r = client.post("/api/purchase-requests", json={
        "supplier_id": ncc, "source_request_ids": [yc], "purpose": "Mua giấy", "needed_date": _needed_date(),
        "lines": [{"item_name": "Giấy Duplex", "unit": "tờ", "quantity": 500, "expected_unit_price": 2200,
                   "department_request_line_id": dong}],
    }, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_don_con_nhap_thi_viec_dat_mua_con_mo_va_noi_con_gui_duyet(client):
    ai, _vai = _nguoi_dat_mua("all")
    yc = _yeu_cau_giay(client)
    viec = _mot("dat_mua", yc)
    assert _the_cua(viec.id, ai)["summary"]["toSubmit"] is False

    don = _lap_don_mua(client, yc)
    the = _the_cua(viec.id, ai)
    assert (the["status"], the["summary"]["toSubmit"]) == ("assigned", True)
    assert the["summary"]["drafts"] == [{"type": "don_mua_hang", "id": don["id"], "number": don["code"]}]

    r = client.post(f"/api/purchase-requests/{don['id']}/submit", headers=_headers(client))
    assert r.status_code == 200, r.text
    assert _mot("dat_mua", yc).trang_thai == VIEC_XONG

    _sua(PurchaseRequest, don["id"], status=PR_REJECTED)  # bị từ chối: hiện lại đúng người, không sinh việc mới
    lai = _mot("dat_mua", yc)
    assert (lai.id, lai.trang_thai, lai.nguoi_id) == (viec.id, VIEC_DA_GIAO, ai)
    assert _the_cua(viec.id, ai)["summary"]["toSubmit"] is True

    r = client.post(f"/api/purchase-requests/{don['id']}/cancel", json={"reason": "đổi ý"}, headers=_headers(client))
    assert r.status_code == 200, r.text
    the = _the_cua(viec.id, ai)
    assert (the["status"], the["summary"]["toSubmit"], the["summary"]["drafts"]) == ("assigned", False, [])


def test_don_nhap_cua_nguoi_khac_ngoai_pham_vi_thi_noi_thieu(client):
    ai, _vai = _nguoi_dat_mua("own")
    yc = _yeu_cau_giay(client)
    viec = _mot("dat_mua", yc)
    _lap_don_mua(client, yc)  # admin lập, người giữ việc chỉ thấy đơn của mình
    assert _the_cua(viec.id, ai)["missing"] == ["Xem đơn này ở Mua hàng"]


@pytest.mark.parametrize("phong_yeu_cau", ["khong_phong", "co_phong"])
def test_thay_yeu_cau_dung_nhu_may_chu_yeu_cau_mua_hang(client, phong_yeu_cau):
    ai, vai = _nguoi("tm5")
    _nhan("don_mua_hang", vai, CACH_MOT_NGUOI, ai)
    with SessionLocal() as db:
        db.add(RolePermission(role_id=vai, module_key="thu_mua", scope="own",
                              can_read=True, can_create=True, can_update=True))
        db.commit()
    yc = _yeu_cau_giay(client)
    _sua(User, ai, department_id=None, password_hash=hash_password("matkhau123"))
    if phong_yeu_cau == "khong_phong":
        _sua(DepartmentPurchaseRequest, yc, requesting_department_id=None)
    with SessionLocal() as db:
        ten = db.get(User, ai).username
    token = client.post("/api/auth/login", json={"username": ten, "password": "matkhau123"}).json()["access_token"]
    may_chu = client.get(f"/api/department-purchase-requests/{yc}", headers={"Authorization": f"Bearer {token}"})

    assert (_the_cua(_mot("dat_mua", yc).id, ai)["missing"] == []) is (may_chu.status_code == 200)


def _nguoi_nhan_hang(pham_vi: str, **o) -> tuple[int, int]:
    ai, vai = _nguoi("nh5")
    _nhan("dot_nhan_hang", vai, CACH_MOT_NGUOI, ai)
    with SessionLocal() as db:
        db.add(RolePermission(role_id=vai, module_key="thu_mua", scope=pham_vi, can_read=True, **o))
        db.commit()
    return ai, vai


def _canh_bao_nhan_hang() -> list[str]:
    with SessionLocal() as db:
        return next(m for m in cau_hinh.nguoi_nhan(db)["modules"] if m["type"] == "dot_nhan_hang")["warnings"]


def test_nhan_hang_can_o_sua_va_o_ghi_dot_giao(client):
    ai, vai = _nguoi_nhan_hang("all")
    don = _don(client, _headers(client), _supplier(client, _headers(client), name="NCC Nhan Hang")["id"])
    viec = _mot("nhan_hang", don["id"])
    assert _the_cua(viec.id, ai)["missing"] == ["Thao tác và Ghi đợt giao ở Mua hàng"] and not _lam_duoc(viec.id, ai)
    assert "cannotReceive" in _canh_bao_nhan_hang()

    with SessionLocal() as db:
        db.query(RolePermission).filter_by(role_id=vai, module_key="thu_mua").update({"can_update": True})
        db.commit()
    assert _the_cua(viec.id, ai)["missing"] == ["Ghi đợt giao ở Mua hàng"] and not _lam_duoc(viec.id, ai)

    with SessionLocal() as db:
        db.add(RolePermission(role_id=vai, module_key="kho", scope="own", can_request=True))
        db.commit()
    assert _the_cua(viec.id, ai)["missing"] == [] and _lam_duoc(viec.id, ai)
    assert _canh_bao_nhan_hang() == []


def test_nhan_hang_don_ngoai_pham_vi_thi_noi_thieu(client):
    ai, vai = _nguoi_nhan_hang("own", can_update=True)
    with SessionLocal() as db:
        db.add(RolePermission(role_id=vai, module_key="kho", scope="own", can_request=True))
        db.commit()
    don = _don(client, _headers(client), _supplier(client, _headers(client), name="NCC Ngoai")["id"])  # admin lập
    assert _the_cua(_mot("nhan_hang", don["id"]).id, ai)["missing"] == ["Xem đơn này ở Mua hàng"]


def test_ghi_hoa_don_mua_thieu_o_nao_noi_dung_o_tren_ma_tran_va_giau_tien(client):
    """Ma trận quyền chỉ có hai ô Xem và Thao tác."""
    h = _headers(client)
    ai, vai = _nguoi("kt3")
    _nhan("hoa_don_mua", vai, CACH_MOT_NGUOI, ai)
    ncc, dong_dot, dot, _ = _dot_1000(client, h, "NCC Q HDM")
    viec = _mot("ghi_hoa_don_mua", dot)

    the = _the_cua(viec.id, ai)
    assert the["missing"] == ["Xem và Thao tác ở Hóa đơn mua"] and not _lam_duoc(viec.id, ai)
    assert (the["summary"]["amount"], the["summary"]["left"]) == (None, None)

    def canh_bao() -> list[str]:
        with SessionLocal() as db:
            return next(m for m in cau_hinh.nguoi_nhan(db)["modules"] if m["type"] == "hoa_don_mua")["warnings"]

    assert canh_bao() == ["cannotInvoice"]
    _cap(vai, "hoa_don_mua", can_read=True)
    assert _the_cua(viec.id, ai)["missing"] == ["Thao tác ở Hóa đơn mua"]
    with SessionLocal() as db:
        db.query(RolePermission).filter_by(role_id=vai, module_key="hoa_don_mua").update({"can_create": True})
        db.commit()
    assert canh_bao() == []
    the = _the_cua(viec.id, ai)
    assert the["missing"] == [] and _lam_duoc(viec.id, ai)
    assert (the["summary"]["amount"], the["summary"]["left"]) == (2_200_000, 1000)


def test_nhan_hang_don_chua_dat_nha_cung_cap_thi_the_noi_ro(client):
    h = _headers(client)
    ai, vai = _nguoi("nh")
    _nhan("dot_nhan_hang", vai, CACH_MOT_NGUOI, ai)
    ncc = _supplier(client, h, name="NCC Q Chua Dat")
    don = _don(client, h, ncc["id"])
    viec = _mot("nhan_hang", don["id"])

    assert _the_cua(viec.id, ai)["summary"]["toOrder"] is True
    _da_mua(client, h, don["id"])
    assert _the_cua(viec.id, ai)["summary"]["toOrder"] is False


def test_lap_phieu_chi_can_o_xem_va_thao_tac_cua_phieu_chi(client):
    ai, vai = _nguoi("chi5")
    _nhan("phieu_chi", vai, CACH_MOT_NGUOI, ai)
    h = _headers(client)
    don = _don(client, h, _supplier(client, h, name="NCC Quyen Chi")["id"], coc=1_000_000)
    viec = _mot("lap_phieu_chi", don["id"])
    assert _the_cua(viec.id, ai)["missing"] == ["Xem và Thao tác ở Phiếu chi"] and not _lam_duoc(viec.id, ai)

    _cap(vai, "phieu_chi", can_read=True, can_create=True)
    assert _the_cua(viec.id, ai)["missing"] == [] and _lam_duoc(viec.id, ai)


# Đúng tên ô người quản trị thấy trên ma trận (`PermissionMatrix.tsx`).
CAU_THIEU_HET_QUYEN = {
    "lap_don_ban": "Thao tác ở Đơn hàng bán",
    "lap_lenh_sx": "Xem ở Lệnh sản xuất",
    "lap_phieu_giao": "Xem và Thao tác ở Phiếu giao hàng",
    "lap_hoa_don_ban": "Xem và Thao tác ở Hóa đơn bán",
    "dat_mua": "Xem và Thao tác ở Mua hàng",
    "nhan_hang": "Xem, Thao tác và Ghi đợt giao ở Mua hàng",
    "ghi_hoa_don_mua": "Xem và Thao tác ở Hóa đơn mua",
    "lap_phieu_kho": "Xem và Tiếp nhận yêu cầu, lập phiếu ở Yêu cầu nhập xuất",
    "lap_phieu_thu": "Xem và Thao tác ở Phiếu thu",
    "lap_phieu_chi": "Xem và Thao tác ở Phiếu chi",
}


def test_cau_bao_thieu_quyen_cua_moi_khau_goi_dung_ten_o_tren_ma_tran(client):
    assert set(CAU_THIEU_HET_QUYEN) == {k.khoa for k in KHAU}
    ai, _ = _nguoi("trang")
    viec = [SimpleNamespace(id=i, khau=khoa, nguon_id=0, dong_ids=[], nguoi_id=ai)
            for i, khoa in enumerate(CAU_THIEU_HET_QUYEN, 1)]
    with SessionLocal() as db:
        ra = xem._thieu_quyen(db, db.get(User, ai), AuthorizationService(RoleRepository(db)), viec)
    assert {v.khau: ra[v.id][0] for v in viec} == CAU_THIEU_HET_QUYEN
