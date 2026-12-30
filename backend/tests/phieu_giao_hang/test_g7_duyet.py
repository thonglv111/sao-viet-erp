"""Phiếu giao hàng đi qua Quy trình duyệt: mặc định gửi thẳng kho, bật luồng thì duyệt xong mới gửi."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import event

from app.db import SessionLocal
from app.models.phieu_giao_hang import PhieuGiaoHang
from app.services.duyet import dang_ky

from tests.duyet.test_bao_gia_don_mua import _dat_luong, _luot, _so_do, _viec
from tests.giao_hang_fixtures import giao_het
from tests.helpers_hoa_don_ban import ghi_theo_payload_cu
from tests.test_sales_invoices_api import _invoice_payload
from tests.thong_bao_helpers import dang_nhap, tao_nguoi
from tests.phieu_giao_hang.test_g2_lap_xac_nhan import (  # noqa: F401 — `h` là fixture
    GOC, _de_nghi, _dem_yc_giao, _don, _khach, _lap, _xac_nhan, h,
)

LOAI = "phieu_giao_hang"


@pytest.fixture
def sep(client):
    uid = tao_nguoi("sep_pgh", {})
    return uid, dang_nhap(client, "sep_pgh")


def _bat(client, h, uid, **kw):
    _dat_luong(client, h, LOAI, _so_do(uid, **kw), 0)


def _xem(client, h, p):
    return client.get(f"{GOC}/{p['id']}", headers=h).json()


def _phieu(client, h, so: int = 10, ton: float | None = None):
    kh = _khach()
    a, (la,) = _don(kh, ton=ton)
    return kh, a, la, _lap(client, h, kh, (a, la, so))


def _quyet(client, h, viec="approve", **body):
    return client.post(f"/api/duyet/tasks/{_viec(client, h)}/{viec}", json=body, headers=h)


def test_khai_du_cho_man_va_mac_dinh_gui_thang_kho(client, h):
    loai = dang_ky.lay(LOAI)
    assert loai.trang_thai()["states"] and loai.cot_tien_dong == ("don_gia", "thanh_tien")
    truong = {t["name"] for t in client.get(f"/api/duyet/types/{LOAI}/fields", headers=h).json()}
    assert {"tong", "phong_id", "khach_no_qua_han", "so_don"} <= truong
    ten = {t["type"] for t in client.get("/api/duyet/types", headers=h).json()}
    assert LOAI in ten
    _kh, _a, _la, p = _phieu(client, h)
    assert p["nhan_gui"] == "confirm"
    r = _xac_nhan(client, h, p)
    assert r.status_code == 200, r.text
    assert r.json()["trang_thai"] == "da_gui_kho" and len(_de_nghi(p["id"])) == 1
    assert not _luot(LOAI, p["id"])


def test_bat_luong_thi_cho_duyet_giu_hang_duyet_xong_moi_gui_kho(client, h, sep):
    uid, hs = sep
    _bat(client, h, uid)
    kh, a, la, p = _phieu(client, h, 60, ton=100)
    assert p["nhan_gui"] == "submit"
    r = _xac_nhan(client, h, p)
    assert r.status_code == 200, r.text
    ra = r.json()
    assert (ra["trang_thai"], ra["trang_thai_hien"]) == ("cho_duyet", "cho_duyet")
    assert not _de_nghi(p["id"]) and _dem_yc_giao() == 0
    # Đang giữ hàng: phiếu thứ hai lấy quá phần còn lại bị chặn ngay lúc gửi.
    p2 = _lap(client, h, kh, (a, la, 50))
    r = _xac_nhan(client, h, p2)
    assert r.status_code == 400 and "40" in r.json()["detail"], r.text
    assert _xem(client, h, p2)["trang_thai"] == "nhap"
    # Chờ duyệt thì không sửa, không hủy thẳng.
    r = client.post(f"{GOC}/{p['id']}/huy", headers=h, json={"ban": ra["ban_sua"], "ly_do": "x"})
    assert r.status_code == 400 and "duyệt" in r.json()["detail"], r.text

    tom = client.get(f"/api/duyet/tasks/{_viec(client, hs)}", headers=hs).json()["summary"]
    assert tom["number"] == p["ma"] and tom["rows"] and tom["open"]["params"] == {"openPhieuGiaoId": p["id"]}
    assert _quyet(client, hs).status_code == 200
    ra = _xem(client, h, p)
    assert ra["trang_thai"] == "da_gui_kho", ra
    (yc,) = _de_nghi(p["id"])
    me = client.get("/api/auth/me", headers=h).json()["id"]
    # Người đứng tên đề nghị kho là người gửi phiếu, không phải người duyệt.
    assert yc.nguoi_tao_id == me


def test_duyet_sau_ngay_giao_thi_van_gui_kho_voi_ngay_hom_nay(client, h, sep):
    uid, hs = sep
    _bat(client, h, uid)
    _kh, _a, _la, p = _phieu(client, h)
    assert _xac_nhan(client, h, p).status_code == 200
    qua = date.today() - timedelta(days=2)
    with SessionLocal() as db:
        db.get(PhieuGiaoHang, p["id"]).ngay_giao = qua
        db.commit()
    r = _quyet(client, hs)
    assert r.status_code == 200, r.text
    (yc,) = _de_nghi(p["id"])
    assert yc.ngay_can.date() == date.today() if hasattr(yc.ngay_can, "date") else yc.ngay_can == date.today()
    assert _xem(client, h, p)["ngay_giao"] == qua.isoformat()


def test_tu_choi_thi_bi_tra_lai_sua_roi_gui_lai_rut_thi_ve_nhap(client, h, sep):
    uid, hs = sep
    _bat(client, h, uid)
    kh, a, la, p = _phieu(client, h)
    assert _xac_nhan(client, h, p).status_code == 200
    assert _quyet(client, hs, "reject", reason="thiếu xe").status_code == 200
    ra = _xem(client, h, p)
    assert ra["trang_thai"] == "bi_tra_lai" and not _de_nghi(p["id"])
    r = _xac_nhan(client, h, ra)
    assert r.status_code == 200 and r.json()["trang_thai"] == "cho_duyet", r.text
    assert [x.trang_thai for x in _luot(LOAI, p["id"])][-1] == "running"
    r = client.post(f"/api/duyet/documents/{LOAI}/{p['id']}/withdraw", headers=h, json={})
    assert r.status_code == 200, r.text
    ra = _xem(client, h, p)
    assert ra["trang_thai"] == "nhap"
    assert client.post(f"{GOC}/{p['id']}/huy", headers=h, json={"ban": ra["ban_sua"], "ly_do": "x"}).status_code == 200


def test_bat_luong_khi_phieu_dang_cho_kho_thi_phieu_do_di_tiep(client, h, sep):
    uid, _hs = sep
    _kh, _a, _la, p = _phieu(client, h)
    assert _xac_nhan(client, h, p).status_code == 200
    _bat(client, h, uid)
    assert _xem(client, h, p)["trang_thai_hien"] == "cho_kho" and not _luot(LOAI, p["id"])


def test_re_nhanh_theo_tam_tinh(client, h, sep):
    uid, _hs = sep
    _bat(client, h, uid, dieu_kien={"field": "tong", "op": "gt", "value": "20000"})
    _kh, _a, _la, nho = _phieu(client, h, 10)
    r = _xac_nhan(client, h, nho)
    assert r.status_code == 200 and r.json()["trang_thai"] == "da_gui_kho", r.text
    _kh, _a, _la, to = _phieu(client, h, 30)
    r = _xac_nhan(client, h, to)
    assert r.status_code == 200 and r.json()["trang_thai"] == "cho_duyet", r.text


def test_doc_ca_lo_khong_tang_so_cau_theo_so_phieu(client, h):
    ids = [_phieu(client, h)[3]["id"] for _ in range(4)]
    loai = dang_ky.lay(LOAI)

    def so_cau(ham) -> int:
        cau: list[str] = []

        def nghe(*a):
            cau.append(a[2])

        with SessionLocal() as db:
            event.listen(db.get_bind(), "before_cursor_execute", nghe)
            try:
                ham(db)
            finally:
                event.remove(db.get_bind(), "before_cursor_execute", nghe)
        return len(cau)

    for ham in (loai.doc_nhieu, loai.doc_dong_nhieu, loai.khoa_nhieu):
        assert so_cau(lambda db: ham(db, ids)) == so_cau(lambda db: ham(db, ids[:1])), ham.__name__


def test_khach_co_hoa_don_qua_han_thi_o_dieu_kien_bat(client, h):
    from app.models.accounting import SalesInvoice

    kh = _khach()
    a, (la,) = _don(kh)
    b, (lb,) = _don(kh)
    giao_het(a, {la: 10})
    r = ghi_theo_payload_cu(client, h, _invoice_payload(a, number="PGH-QH", amount=5_000))
    assert r.status_code == 201, r.text
    p = _lap(client, h, kh, (b, lb, 10))
    loai = dang_ky.lay(LOAI)

    def o_qua_han() -> bool:
        with SessionLocal() as db:
            return loai.doc(db, loai.doc_dong(db, p["id"])).gia_tri["khach_no_qua_han"]

    assert o_qua_han() is False  # hóa đơn chưa có hạn
    with SessionLocal() as db:
        db.query(SalesInvoice).update({"due_date": date.today() - timedelta(days=1)})
        db.commit()
    assert o_qua_han() is True


def test_nguoi_giu_viec_khong_co_o_xem_doc_duoc_dung_phieu_va_thay_gia_ban(client, h, sep):
    uid, hs = sep
    _bat(client, h, uid)
    _kh, _a, _la, p = _phieu(client, h)
    _kh2, _a2, _la2, khac = _phieu(client, h)
    # Chưa giữ việc nào thì vẫn bị chặn.
    assert client.get(f"{GOC}/{p['id']}", headers=hs).status_code == 403
    assert _xac_nhan(client, h, p).status_code == 200
    ct = client.get(f"{GOC}/{p['id']}", headers=hs)
    assert ct.status_code == 200, ct.text
    ct = ct.json()
    assert ct["tam_tinh"] > 0 and ct["dong"][0]["don_gia"] > 0
    # Giá bán của phiếu, không phải tiền hóa đơn và tiền thu.
    assert "thu" not in ct["tong_quan"] and "tien_da_ghi" not in ct["tong_quan"]["hoa_don"]
    for duong in ("so-kho", "nhat-ky"):
        assert client.get(f"{GOC}/{p['id']}/{duong}", headers=hs).status_code == 200
    # Chỉ đúng phiếu được giao, không mở danh sách, không mở ghi.
    assert client.get(f"{GOC}/{khac['id']}", headers=hs).status_code == 403
    assert client.get(GOC, headers=hs).status_code == 403
    assert client.post(f"{GOC}/{p['id']}/huy", json={"ban": ct["ban_sua"], "ly_do": "x"},
                       headers=hs).status_code == 403
