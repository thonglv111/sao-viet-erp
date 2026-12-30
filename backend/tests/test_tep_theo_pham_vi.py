"""Tệp đính kèm lọc theo phạm vi như chính bản ghi: biết đúng địa chỉ mà bản ghi ngoài phạm vi thì không tải được."""
from __future__ import annotations

from app.db import SessionLocal
from app.models.customer import Customer, CustomerAttachment
from app.models.duyet import DuyetLuot, DuyetViec
from app.models.order import Order, OrderAttachment
from app.models.purchase import PurchaseAttachment, PurchaseRequest
from app.models.quotation import Quote, QuoteAttachment, QuoteItem, QuoteVersion
from app.models.role import SCOPE_ALL, SCOPE_OWN
from app.storage import get_storage, url_from_key

from .thong_bao_helpers import dang_nhap, tao_nguoi

_MAN = ("khach_hang", "bao_gia", "don_hang_ban")


def _quyen(pham_vi):
    return {m: dict(can_read=True, scope=pham_vi) for m in _MAN}


def _tep(key: str) -> str:
    get_storage().save(key, b"noi-dung", "application/pdf")
    return url_from_key(key)


def _dung():
    chu = tao_nguoi("sale_chu", _quyen(SCOPE_OWN))
    tao_nguoi("sale_ngoai", _quyen(SCOPE_OWN))
    tao_nguoi("truong", _quyen(SCOPE_ALL))
    with SessionLocal() as db:
        kh = Customer(code="KH-TEP", name="Khách tệp", sale_user_id=chu)
        db.add(kh)
        db.flush()
        don = Order(order_no="DH-TEP", customer_id=kh.id, sale_user_id=chu, status="draft")
        bg = Quote(quote_number="BG-TEP", customer_id=kh.id, salesperson_id=chu, status="draft")
        db.add_all([don, bg])
        db.flush()
        khoa = [f"crm/{kh.id}/aa_hop_dong.pdf", f"don-hang/{don.id}/bb_xac_nhan.pdf",
                f"bao-gia/{bg.id}/cc_mau.pdf"]
        db.add(CustomerAttachment(customer_id=kh.id, doc_kind="khac", file_name="a.pdf", file_url=_tep(khoa[0])))
        db.add(OrderAttachment(order_id=don.id, kind="consent", file_url=_tep(khoa[1]), file_name="b.pdf"))
        db.add(QuoteAttachment(quote_id=bg.id, file_name="c.pdf", file_url=_tep(khoa[2])))
        db.commit()
        return chu, bg.id, khoa


def test_ngoai_pham_vi_thi_khong_tai_duoc(client):
    _, _, khoa = _dung()
    ngoai = dang_nhap(client, "sale_ngoai")
    for k in khoa:
        assert client.get(f"/api/files/{k}", headers=ngoai).status_code == 403, k
        assert client.get(f"/api/files/{k}?w=160", headers=ngoai).status_code == 403, k
    for ten in ("sale_chu", "truong"):
        h = dang_nhap(client, ten)
        for k in khoa:
            assert client.get(f"/api/files/{k}", headers=h).status_code == 200, (ten, k)


def test_anh_dung_chung_voi_ban_sao_trong_pham_vi_van_mo_duoc(client):
    """Tạo bản sao báo giá thì ảnh minh họa vẫn trỏ thư mục của báo giá gốc."""
    _, goc, _ = _dung()
    khac = tao_nguoi("sale_nhan", _quyen(SCOPE_OWN))
    key = f"bao-gia/{goc}/dd_anh.png"
    with SessionLocal() as db:
        ban_sao = Quote(quote_number="BG-SAO", salesperson_id=khac, status="draft")
        db.add(ban_sao)
        db.flush()
        pb = QuoteVersion(quote_id=ban_sao.id, version_number=1)
        db.add(pb)
        db.flush()
        db.add(QuoteItem(quote_version_id=pb.id, line_no=1, product_type="hop", product_name="Hộp", quantity=1, anh_minh_hoa=_tep(key)))
        db.commit()
    assert client.get(f"/api/files/{key}", headers=dang_nhap(client, "sale_nhan")).status_code == 200
    assert client.get(f"/api/files/{key}", headers=dang_nhap(client, "sale_ngoai")).status_code == 403


def _giu_viec(loai: str, ban_ghi_id: int, nguoi_id: int):
    with SessionLocal() as db:
        luot = DuyetLuot(loai=loai, ban_ghi_id=ban_ghi_id, vong=nguoi_id, anh_chup={}, trang_thai="cho",
                         nguoi_gui_id=nguoi_id + 1000)
        db.add(luot)
        db.flush()
        db.add(DuyetViec(luot_id=luot.id, loai=loai, ban_ghi_id=ban_ghi_id, buoc=0, nguoi_id=nguoi_id,
                         kieu="duyet", trang_thai="cho"))
        db.commit()


def test_nguoi_giu_viec_duyet_mo_duoc_tep_cua_dung_chung_tu(client):
    """Route chi tiết báo giá và đơn mua cho người giữ việc duyệt đọc dù ngoài phạm vi hay không có ô Xem:
    tệp của chính chứng từ đó cũng phải mở được, chứng từ khác thì không."""
    _, bg_id, khoa = _dung()
    with SessionLocal() as db:
        don_mua = PurchaseRequest(code="DM-TEP", status="pending_approval")
        db.add(don_mua)
        db.flush()
        tep_mua = f"mua-hang/{don_mua.id}/ee_hop_dong.pdf"
        db.add(PurchaseAttachment(purchase_request_id=don_mua.id, file_name="d.pdf", file_url=_tep(tep_mua)))
        db.commit()
        don_mua_id = don_mua.id
    tep_bg = khoa[2]

    ngoai_pham_vi = tao_nguoi("duyet_ngoai", _quyen(SCOPE_OWN))
    khong_o = tao_nguoi("duyet_khong_o", {})
    tao_nguoi("khong_giu", {})
    for nguoi in (ngoai_pham_vi, khong_o):
        _giu_viec("bao_gia", bg_id, nguoi)
        _giu_viec("don_mua_hang", don_mua_id, nguoi)

    for ten in ("duyet_ngoai", "duyet_khong_o"):
        h = dang_nhap(client, ten)
        for k in (tep_bg, tep_mua):
            assert client.get(f"/api/files/{k}", headers=h).status_code == 200, (ten, k)
        for k in (khoa[0], khoa[1]):
            assert client.get(f"/api/files/{k}", headers=h).status_code == 403, (ten, k)
    h = dang_nhap(client, "khong_giu")
    for k in (tep_bg, tep_mua):
        assert client.get(f"/api/files/{k}", headers=h).status_code == 403, k
