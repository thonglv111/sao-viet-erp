"""Máy sinh việc (gói I, bước I3): đổi chứng từ nguồn là việc đổi theo, không service nào phải gọi.

Mỗi khâu một test đi từ nguồn tới trạng thái (sinh việc) đến lúc hết việc hoặc nguồn bị hủy.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event, select, update

from app.db import SessionLocal, engine
from app.models.order import STATUS_CANCELLED, STATUS_DRAFT, STATUS_ORDERED, Order
from app.models.phan_viec import (
    CACH_AI_RANH, CACH_CHIA, CACH_MOT_NGUOI, VIEC_CHO, VIEC_DA_GIAO, VIEC_HUY, VIEC_XONG,
    PhanViec, PhanViecKhau, PhanViecKhauBan, PhanViecNhan,
)
from app.models.quotation import Quote
from app.models.stock_request import REQ_APPROVED, StockRequest, StockRequestLine
from app.models.user import User
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.repositories.user_repo import UserRepository
from app.services.phan_viec import may
from app.services.phan_viec.khau import khau_theo_khoa
from tests.giao_hang_fixtures import giao_het
from tests.test_giao_hang_api import _nap_ton
from tests.helpers_hoa_don_ban import ghi_theo_payload_cu
from tests.test_hoa_don_mua_api import _dot_1000, _hang, _tao
from tests.test_payables_api import (
    _da_mua, _don, _dong_dau_tien, _ghi_dot, _headers, _needed_date, _phieu_chi, _supplier,
)
from tests.test_sales_invoices_api import _invoice_payload, _sales_order

# --- dựng người, vai nhận, đọc việc -----------------------------------------------------------


def _nguoi(ten: str, vai_ten: str = "Vai nhận việc", phong: str = "Phòng nhận việc") -> tuple[int, int]:
    """`(id người, id vai)`. Cùng tên vai thì dùng lại vai."""
    with SessionLocal() as db:
        depts, roles, users = DepartmentRepository(db), RoleRepository(db), UserRepository(db)
        p = depts.get_by_name(phong) or depts.create(name=phong)
        vai = next((r for r in roles.list_all() if r.name == vai_ten), None) or roles.create(
            name=vai_ten, department_id=p.id)
        u = users.create(username=ten, name=ten.title(), password_hash="x")
        users.set_assignment(u, department_id=p.id, role_id=vai.id, is_active=True)
        db.commit()
        return u.id, vai.id


def _nhan(loai_dich: str, vai_id: int, cach: str = CACH_CHIA, nguoi_id: int | None = None) -> None:
    with SessionLocal() as db:
        db.add(PhanViecNhan(loai_chung_tu=loai_dich, vai_id=vai_id, cach=cach, nguoi_id=nguoi_id))
        db.commit()


def _viec(khau: str, nguon_id: int | None = None) -> list[PhanViec]:
    with SessionLocal() as db:
        q = select(PhanViec).where(PhanViec.khau == khau).order_by(PhanViec.id)
        if nguon_id is not None:
            q = q.where(PhanViec.nguon_id == nguon_id)
        return list(db.scalars(q))


def _mot(khau: str, nguon_id: int) -> PhanViec:
    ds = _viec(khau, nguon_id)
    assert len(ds) == 1, ds
    return ds[0]


def _co_hang(don: int) -> None:
    """Kho thành phẩm đủ giao đơn (khâu Lập phiếu giao chỉ sinh việc khi có hàng) rồi đụng đơn để đo lại."""
    _nap_ton(don)
    _sua(Order, don, delivery_contact_name="Co hang")


def _sua(model, id: int, **cot) -> None:
    with SessionLocal() as db:
        o = db.get(model, id)
        for k, v in cot.items():
            setattr(o, k, v)
        db.commit()


def _lam(ham, *a, **kw):
    """Một thao tác của người dùng trên việc: phiên riêng, commit."""
    with SessionLocal() as db:
        ra = ham(db, *a, **kw)
        db.commit()
        return ra


# --- mười khâu --------------------------------------------------------------------------------


def test_lap_don_ban_theo_trang_thai_bao_gia_ke_ca_update_hang_loat(client):
    _, vai = _nguoi("kd")
    _nhan("don_hang_ban", vai)
    with SessionLocal() as db:
        bg = Quote(quote_number="BG-MV-1", status="sent")
        db.add(bg)
        db.commit()
        bid = bg.id
    assert _viec("lap_don_ban") == []

    _sua(Quote, bid, status="accepted")
    v = _mot("lap_don_ban", bid)
    assert (v.trang_thai, v.hang_cho, v.vai_id, v.nguon_so, v.loai_dich) == (
        VIEC_CHO, "chia", vai, "BG-MV-1", "don_hang_ban")

    with SessionLocal() as db:  # câu UPDATE hàng loạt, không qua đối tượng
        db.execute(update(Quote).where(Quote.id == bid).values(status="converted_to_order"))
        db.commit()
    v = _mot("lap_don_ban", bid)
    assert v.trang_thai == VIEC_XONG and v.xong_luc is not None

    _sua(Quote, bid, status="accepted")
    assert _mot("lap_don_ban", bid).trang_thai == VIEC_CHO
    _sua(Quote, bid, status="cancelled")
    v = _mot("lap_don_ban", bid)
    assert v.trang_thai == VIEC_HUY and v.huy_luc is not None


def test_lap_phieu_giao_va_hoa_don_ban(client):
    h = _headers(client)
    _, vai = _nguoi("gh")
    _nhan("phieu_giao_hang", vai)
    _nhan("hoa_don_ban", vai)
    don, _ = _sales_order(total=1_000_000, suffix="MV-G")
    _co_hang(don)
    assert _mot("lap_phieu_giao", don).trang_thai == VIEC_CHO
    assert _viec("lap_hoa_don_ban") == []
    with SessionLocal() as db:
        dong = db.get(Order, don).lines[0].id

    giao_het(don, {dong: 100})
    assert _mot("lap_phieu_giao", don).trang_thai == VIEC_XONG
    assert _mot("lap_hoa_don_ban", don).trang_thai == VIEC_CHO

    r = ghi_theo_payload_cu(client, h, _invoice_payload(don, number="MV-G", amount=1_000_000))
    assert r.status_code == 201, r.text
    assert _mot("lap_hoa_don_ban", don).trang_thai == VIEC_XONG


def test_dat_mua_theo_tung_mon(client):
    h = _headers(client)
    _, vai = _nguoi("tm")
    _nhan("don_mua_hang", vai)
    ncc = _supplier(client, h, name="NCC May Dat")
    _supplier(client, h, name="NCC May Kraft", item="Giấy Kraft")
    r = client.post("/api/department-purchase-requests", json={
        "source_type": "kinh_doanh", "purpose": "Mua giấy", "needed_date": _needed_date(),
        "lines": [{"item_name": "Giấy Duplex", "unit": "tờ", "quantity": 500},
                  {"item_name": "Giấy Kraft", "unit": "tờ", "quantity": 200}],
    }, headers=h)
    assert r.status_code == 201, r.text
    yc = r.json()
    assert _mot("dat_mua", yc["id"]).nguon_so == yc["code"]

    def lap(supplier, dong, ten, sl):
        r = client.post("/api/purchase-requests", json={
            "supplier_id": supplier, "source_request_ids": [yc["id"]], "purpose": "Mua giấy",
            "needed_date": _needed_date(),
            "lines": [{"item_name": ten, "unit": "tờ", "quantity": sl, "expected_unit_price": 2200,
                       "department_request_line_id": dong}],
        }, headers=h)
        assert r.status_code == 201, r.text
        return r.json()

    lap(ncc["id"], yc["lines"][0]["id"], "Giấy Duplex", 500)
    assert _mot("dat_mua", yc["id"]).trang_thai == VIEC_CHO  # còn món Kraft
    ncc2 = next(x for x in client.get("/api/suppliers", headers=h).json()["items"] if x["name"] == "NCC May Kraft")
    don2 = lap(ncc2["id"], yc["lines"][1]["id"], "Giấy Kraft", 200)
    assert _mot("dat_mua", yc["id"]).trang_thai == VIEC_CHO  # còn đơn Nháp chưa gửi
    for d in client.get("/api/purchase-requests", headers=h).json()["items"]:
        assert client.post(f"/api/purchase-requests/{d['id']}/submit", headers=h).status_code == 200
    assert _mot("dat_mua", yc["id"]).trang_thai == VIEC_XONG

    # Đơn đang chờ duyệt: rút về nháp trước rồi mới huỷ được. Vừa rút, đơn còn Nháp nên việc đã mở lại.
    r = client.post(f"/api/duyet/documents/don_mua_hang/{don2['id']}/withdraw", headers=h)
    assert r.status_code == 200, r.text
    assert _mot("dat_mua", yc["id"]).trang_thai == VIEC_CHO
    r = client.post(f"/api/purchase-requests/{don2['id']}/cancel", json={"reason": "đổi ý"}, headers=h)
    assert r.status_code == 200, r.text
    assert _mot("dat_mua", yc["id"]).trang_thai == VIEC_CHO


def test_nhan_hang(client):
    h = _headers(client)
    _, vai = _nguoi("nh")
    _nhan("dot_nhan_hang", vai)
    ncc = _supplier(client, h, name="NCC May Nhan")
    don = _don(client, h, ncc["id"])
    assert _mot("nhan_hang", don["id"]).trang_thai == VIEC_CHO
    dong = _dong_dau_tien(don)
    _da_mua(client, h, don["id"])
    _ghi_dot(client, h, don["id"], lines=[{"purchase_request_line_id": dong, "quantity": 400}])
    assert _mot("nhan_hang", don["id"]).trang_thai == VIEC_CHO
    _ghi_dot(client, h, don["id"], lines=[{"purchase_request_line_id": dong, "quantity": 600}])
    assert _mot("nhan_hang", don["id"]).trang_thai == VIEC_XONG


def test_ghi_hoa_don_mua(client):
    h = _headers(client)
    _, vai = _nguoi("kt3")
    _nhan("hoa_don_mua", vai)
    ncc, dong_dot, dot, _ = _dot_1000(client, h, "NCC May HDM")
    assert _mot("ghi_hoa_don_mua", dot).trang_thai == VIEC_CHO
    _tao(client, h, ncc["id"], [_hang(dong_dot, 1000)], so="MV")
    assert _mot("ghi_hoa_don_mua", dot).trang_thai == VIEC_XONG


def test_lap_phieu_kho_ke_ca_update_va_delete_hang_loat_tren_dong(client):
    _, vai = _nguoi("kho")
    _nhan("phieu_kho", vai)
    with SessionLocal() as db:
        yc = StockRequest(ma="YC-MV-1", loai="XUAT", trang_thai=REQ_APPROVED, nguoi_tao_id=1)
        yc.lines.append(StockRequestLine(hang_loai="vat_tu", hang_id=1, dvt="kg", sl_de_nghi=10, sl_duyet=8))
        db.add(yc)
        db.commit()
        yid = yc.id
    assert _mot("lap_phieu_kho", yid).nguon_so == "YC-MV-1"
    with SessionLocal() as db:
        db.execute(update(StockRequestLine).where(StockRequestLine.request_id == yid).values(sl_da_ung=8))
        db.commit()
    assert _mot("lap_phieu_kho", yid).trang_thai == VIEC_XONG
    with SessionLocal() as db:
        db.query(StockRequestLine).filter(StockRequestLine.request_id == yid).update({"sl_da_ung": 2})
        db.commit()
    assert _mot("lap_phieu_kho", yid).trang_thai == VIEC_CHO
    with SessionLocal() as db:
        db.query(StockRequestLine).filter(StockRequestLine.request_id == yid).delete()
        db.commit()
    assert _mot("lap_phieu_kho", yid).trang_thai == VIEC_XONG


def test_lap_phieu_thu_va_update_hang_loat_tren_don(client):
    _, vai = _nguoi("thu")
    _nhan("phieu_thu", vai)
    don, _ = _sales_order(total=1_000_000, suffix="MV-T")
    assert _viec("lap_phieu_thu") == []  # chưa cọc, chưa hóa đơn
    _sua(Order, don, deposit_pct=30)
    assert _mot("lap_phieu_thu", don).trang_thai == VIEC_CHO
    with SessionLocal() as db:
        db.execute(update(Order).where(Order.id == don).values(status=STATUS_CANCELLED))
        db.commit()
    assert _mot("lap_phieu_thu", don).trang_thai == VIEC_HUY


def test_lap_phieu_chi(client):
    h = _headers(client)
    _, vai = _nguoi("chi")
    _nhan("phieu_chi", vai)
    ncc = _supplier(client, h, name="NCC May Chi")
    don = _don(client, h, ncc["id"], coc=1_000_000)
    assert _mot("lap_phieu_chi", don["id"]).trang_thai == VIEC_CHO
    _phieu_chi(client, h, don["id"], 1_000_000)
    assert _mot("lap_phieu_chi", don["id"]).trang_thai == VIEC_XONG


# --- ai nhận, hạn, tắt ------------------------------------------------------------------------


def _bao_gia(so: str) -> int:
    with SessionLocal() as db:
        bg = Quote(quote_number=so, status="accepted")
        db.add(bg)
        db.commit()
        return bg.id


def test_luon_giao_mot_nguoi_va_nguoi_bi_khoa_thi_ve_hang(client):
    ai, vai = _nguoi("mot")
    _nhan("don_hang_ban", vai, CACH_MOT_NGUOI, ai)
    a = _bao_gia("BG-MV-A")
    v = _mot("lap_don_ban", a)
    assert (v.trang_thai, v.nguoi_id, v.hang_cho) == (VIEC_DA_GIAO, ai, None)

    _sua(User, ai, is_active=False)
    v = _mot("lap_don_ban", a)
    assert (v.trang_thai, v.nguoi_id, v.hang_cho) == (VIEC_CHO, None, "chia")
    b = _bao_gia("BG-MV-B")  # người được chỉ đã khóa: vào hàng chờ chia
    assert _mot("lap_don_ban", b).trang_thai == VIEC_CHO


def test_doi_vai_thi_viec_ve_hang_ke_ca_update_hang_loat(client):
    ai, vai = _nguoi("doi")
    _, vai_khac = _nguoi("doi2", vai_ten="Vai khác")
    _nhan("don_hang_ban", vai, CACH_MOT_NGUOI, ai)
    a = _bao_gia("BG-MV-C")
    with SessionLocal() as db:
        db.execute(update(User).where(User.id == ai).values(role_id=vai_khac))
        db.commit()
    assert _mot("lap_don_ban", a).trang_thai == VIEC_CHO


def test_han_theo_cau_hinh_khau_va_khau_tat(client):
    _, vai = _nguoi("han")
    _nhan("don_hang_ban", vai)
    with SessionLocal() as db:
        k = PhanViecKhau(khau="lap_don_ban", han_chia_gio=4, so_ban=1)
        db.add(k)
        db.flush()
        db.add(PhanViecKhauBan(khau_id=k.id, so_ban=1, noi_dung={"han_chia_gio": 4, "han_lam_gio": 8}))
        db.commit()
        kid = k.id
    a = _bao_gia("BG-MV-H")
    v = _mot("lap_don_ban", a)
    assert v.han_luc - v.den_luc == timedelta(hours=4)
    assert v.bao_tiep_luc - v.den_luc == timedelta(hours=8)

    _sua(PhanViecKhau, kid, bat=False)
    assert _viec("lap_don_ban", _bao_gia("BG-MV-H2")) == []


def test_phan_he_tat_thi_khong_sinh_viec(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "phan_he_tat", "giao_hang")
    _, vai = _nguoi("tat")
    _nhan("phieu_giao_hang", vai)
    don, _ = _sales_order(suffix="MV-TAT")
    assert _viec("lap_phieu_giao", don) == []


# --- thao tác của người -----------------------------------------------------------------------


def test_hai_nguoi_nhan_cung_luc_mot_nguoi_duoc(client):
    a, vai = _nguoi("a")
    b, _ = _nguoi("b")
    la, _ = _nguoi("la", vai_ten="Vai khác")
    _nhan("don_hang_ban", vai, CACH_AI_RANH)
    v = _mot("lap_don_ban", _bao_gia("BG-MV-N"))
    assert (v.trang_thai, v.hang_cho) == (VIEC_CHO, "nhan")
    with pytest.raises(may.LoiPhanViec) as e:
        _lam(may.nhan, v.id, la)
    assert e.value.ma == "khong_thay"
    _lam(may.nhan, v.id, a, seq=v.seq)
    with pytest.raises(may.LoiPhanViec) as e:
        _lam(may.nhan, v.id, b, seq=v.seq)
    assert e.value.ma == "da_co_nguoi_nhan"
    assert _mot("lap_don_ban", v.nguon_id).nguoi_id == a


def test_ghi_de_theo_seq_khi_hai_phien_doc_cung_mot_ban(client):
    a, vai = _nguoi("a")
    b, _ = _nguoi("b")
    _nhan("don_hang_ban", vai, CACH_AI_RANH)
    v = _mot("lap_don_ban", _bao_gia("BG-MV-S"))
    s1, s2 = SessionLocal(), SessionLocal()
    try:
        assert s1.get(PhanViec, v.id).seq == s2.get(PhanViec, v.id).seq  # cả hai đã đọc "chưa ai nhận"
        may.nhan(s1, v.id, a)
        s1.commit()
        with pytest.raises(may.LoiPhanViec) as e:
            may.nhan(s2, v.id, b)
        assert e.value.ma == "da_co_nguoi_nhan"
    finally:
        s1.close()
        s2.close()


def test_chia_tu_lam_tra_lai_thu_lai(client):
    truong, _ = _nguoi("truong", vai_ten="Trưởng")
    a, vai = _nguoi("a")
    b, _ = _nguoi("b")
    with SessionLocal() as db:
        DepartmentRepository(db).get_by_name("Phòng nhận việc").head_user_id = truong
        db.commit()
    _nhan("don_hang_ban", vai)
    v = _mot("lap_don_ban", _bao_gia("BG-MV-D"))

    with pytest.raises(may.LoiPhanViec) as e:
        _lam(may.chia, v.id, a, b)  # không phải người chia
    assert e.value.ma == "khong_duoc"
    with pytest.raises(may.LoiPhanViec) as e:
        _lam(may.chia, v.id, truong, truong)  # người nhận không giữ vai
    assert e.value.ma == "nguoi_khong_hop_le"

    _lam(may.chia, v.id, truong, a)
    assert (_mot("lap_don_ban", v.nguon_id).nguoi_id, _mot("lap_don_ban", v.nguon_id).nguoi_giao_id) == (a, truong)
    with pytest.raises(may.LoiPhanViec) as e:
        _lam(may.tra_lai, v.id, a, "  ")
    assert e.value.ma == "thieu_ly_do"
    _lam(may.tra_lai, v.id, a, "đang bận")
    w = _mot("lap_don_ban", v.nguon_id)
    assert (w.trang_thai, w.hang_cho, w.ghi_chu, w.nguoi_id) == (VIEC_CHO, "chia", "đang bận", None)

    _lam(may.tu_lam, v.id, truong)
    assert _mot("lap_don_ban", v.nguon_id).nguoi_id == truong
    _lam(may.chia, v.id, truong, b)  # chia lại việc đang có người
    assert _mot("lap_don_ban", v.nguon_id).nguoi_id == b
    _lam(may.thu_lai, v.id, truong)
    assert _mot("lap_don_ban", v.nguon_id).trang_thai == VIEC_CHO


def test_chia_theo_mon(client):
    truong, _ = _nguoi("truong", vai_ten="Trưởng")
    a, vai = _nguoi("a")
    with SessionLocal() as db:
        DepartmentRepository(db).get_by_name("Phòng nhận việc").head_user_id = truong
        db.commit()
    _nhan("phieu_kho", vai)
    with SessionLocal() as db:
        yc = StockRequest(ma="YC-MV-T", loai="XUAT", trang_thai=REQ_APPROVED, nguoi_tao_id=1)
        for i in (1, 2):
            yc.lines.append(StockRequestLine(hang_loai="vat_tu", hang_id=i, dvt="kg", sl_de_nghi=5, sl_duyet=5))
        db.add(yc)
        db.commit()
        yid, d1, d2 = yc.id, yc.lines[0].id, yc.lines[1].id
    v = _mot("lap_phieu_kho", yid)
    with pytest.raises(may.LoiPhanViec):
        _lam(may.chia_theo_mon, v.id, truong, [d1])  # khâu này không chia theo món


def test_tach_dong_moi_phan_tu_xong(client):
    truong, _ = _nguoi("truong", vai_ten="Trưởng")
    _, vai = _nguoi("a")
    with SessionLocal() as db:
        DepartmentRepository(db).get_by_name("Phòng nhận việc").head_user_id = truong
        db.commit()
    _nhan("phieu_giao_hang", vai)
    don, _ = _sales_order(suffix="MV-TD")
    with SessionLocal() as db:
        o = db.get(Order, don)
        from app.models.order import OrderLine
        mau = o.lines[0]
        cot = {c.name: getattr(mau, c.name) for c in OrderLine.__table__.columns if c.name != "id"}
        db.add(OrderLine(**cot))
        db.commit()
        d1, d2 = [ln.id for ln in db.get(Order, don).lines]
    _co_hang(don)
    v = _mot("lap_phieu_giao", don)
    moi = _lam(may.chia_theo_mon, v.id, truong, [d2])
    ds = {x.id: x for x in _viec("lap_phieu_giao", don)}
    assert (ds[v.id].dong_ids, ds[moi].dong_ids) == ([d1], [d2])
    giao_het(don, {d2: 100})
    ds = {x.id: x for x in _viec("lap_phieu_giao", don)}
    assert (ds[v.id].trang_thai, ds[moi].trang_thai) == (VIEC_CHO, VIEC_XONG)


# --- chi phí khi chưa ai khai ------------------------------------------------------------------


@contextmanager
def _dem_sql():
    cau: list[str] = []

    def ghi(_c, _cur, lenh, *_a):
        cau.append(lenh)

    event.listen(engine, "before_cursor_execute", ghi)
    try:
        yield cau
    finally:
        event.remove(engine, "before_cursor_execute", ghi)


def test_chua_khai_vai_nhan_chi_ton_mot_lan_kiem_co_nho(client):
    don, _ = _sales_order(suffix="MV-Q")
    from app.services.phan_viec import nghe

    nghe.xoa_nho()

    def luu(so: str) -> list[str]:
        with SessionLocal() as db:
            o = db.get(Order, don)
            o.delivery_address = so
            with _dem_sql() as cau:
                db.commit()
            return cau

    lan1, lan2 = luu("mot"), luu("hai")
    assert sum("phan_viec" in c for c in lan1) == 1 and len(lan1) == len(lan2) + 1
    assert not any("phan_viec" in c for c in lan2)


def test_viec_lap_phieu_thu_xong_khi_hoa_don_tron_don_da_thu_het_du_don_co_coc(client):
    h = _headers(client)
    _, vai = _nguoi("thu2")
    _nhan("phieu_thu", vai)
    don, _ = _sales_order(total=1_000_000, suffix="MV-CV")
    _sua(Order, don, deposit_pct=30)
    r = ghi_theo_payload_cu(client, h, _invoice_payload(don, number="MV-CV", amount=1_000_000))
    assert r.status_code == 201, r.text
    assert _mot("lap_phieu_thu", don).trang_thai == VIEC_CHO
    r = client.post(f"/api/accounting/sales-invoices/{r.json()['id']}/receipts", json={
        "payer_name": "Khách", "receipt_method": "cash", "receipt_date": datetime.now().date().isoformat(),
        "amount": 1_000_000, "content": "Thu tiền hoá đơn",
    }, headers=h)
    assert r.status_code == 201, r.text
    assert _mot("lap_phieu_thu", don).trang_thai == VIEC_XONG


def test_mot_phieu_chi_gop_tra_nhieu_don_thi_moi_viec_lien_quan_doi_theo(client):
    h = _headers(client)
    _, vai = _nguoi("chigop")
    _nhan("phieu_chi", vai)
    ncc = _supplier(client, h, name="NCC May Chi Gop")
    mot, hai = (_don(client, h, ncc["id"], coc=1_000_000) for _ in range(2))
    assert {_mot("lap_phieu_chi", d["id"]).trang_thai for d in (mot, hai)} == {VIEC_CHO}

    r = client.post("/api/accounting/payment-vouchers/gop", headers=h, json={
        "lines": [{"purchase_request_id": mot["id"], "amount": 1_000_000},
                  {"purchase_request_id": hai["id"], "amount": 400_000}],
        "voucher_type": "cash", "voucher_date": datetime.now().date().isoformat(), "cash_recipient_name": "Người nhận"})
    assert r.status_code == 201, r.text
    assert _mot("lap_phieu_chi", mot["id"]).trang_thai == VIEC_XONG
    assert _mot("lap_phieu_chi", hai["id"]).trang_thai == VIEC_CHO
    with SessionLocal() as db:
        assert khau_theo_khoa("lap_phieu_chi").do_con_lai(db, [hai["id"]])[hai["id"]].tien == 600_000

    huy = client.post(f"/api/accounting/payment-vouchers/{r.json()['id']}/cancel", headers=h,
                      json={"reason": "lập nhầm"})
    assert huy.status_code == 200, huy.text
    assert {_mot("lap_phieu_chi", d["id"]).trang_thai for d in (mot, hai)} == {VIEC_CHO}
