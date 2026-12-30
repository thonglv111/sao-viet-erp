"""Công nợ DỊCH VỤ của Hóa đơn mua (04/12/2026, Task 6).

Spec: docs/superpowers/specs/2026-12-04-hoa-don-ban-mua-design.md §5.3, §11.6.

Luật canh ở đây:
1. Dòng dịch vụ của hóa đơn mua sinh nợ từ CHÍNH hóa đơn, hạn = ngày hóa đơn + điều khoản NCC.
2. Phiếu chi trỏ được hóa đơn dịch vụ (đúng một trong hai: phiếu mua hoặc hóa đơn); còn nợ của hóa đơn
   trừ theo phiếu trỏ vào, trần phiếu chi = còn nợ của hóa đơn.
3. Số dư 331 = nợ hàng + nợ dịch vụ − đã trả, KHÔNG cộng trả trước hai lần.
4. Hạn mức NCC gồm nợ dịch vụ.
5. "Đợt còn nợ chưa ghi hóa đơn" nghĩa là còn SỐ LƯỢNG chưa có dòng hóa đơn.
6. Sổ 331: đợt hàng một dòng (số hóa đơn ghép), dịch vụ mỗi hóa đơn một dòng.
7. Khoá kỳ phải trả chặn phiếu chi dịch vụ và hóa đơn mua có dịch vụ.
"""
from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.models.accounting import PaymentVoucherLine
from tests.test_bao_cao_cong_no import _ngay
from tests.test_hoa_don_mua_api import URL, _dot_1000, _hang, _tao
from tests.test_khoa_ky_cong_no_chan_chung_tu import _bi_chan, _khoa
from tests.test_payables_api import (
    _cong_no,
    _cong_no_ncc,
    _da_mua,
    _dong_dau_tien,
    _don,
    _ghi_dot,
    _headers,
    _hom_nay,
    _phieu_chi,
    _sua_ncc,
    _supplier,
)


def _dv(client, h, ncc_id: int, so: str, tien: int, *, lui: int = 0, expect: int = 201) -> dict:
    """Hóa đơn mua chỉ có MỘT dòng dịch vụ `tien` (không VAT), ghi cách hôm nay `lui` ngày."""
    return _tao(
        client, h, ncc_id,
        [{"kind": "dich_vu", "dien_giai": "Cước vận chuyển", "qty": 1, "don_gia": tien, "vat_pct": 0}],
        so=so, ngay=_hom_nay() - timedelta(days=lui), truoc=tien, tong=tien, expect=expect,
    )


def _chi_gop(client, h, dong: list[dict], *, expect: int = 201, ngay=None) -> dict:
    r = client.post("/api/accounting/payment-vouchers/gop", headers=h, json={
        "lines": dong, "voucher_type": "cash",
        "voucher_date": (ngay or _hom_nay()).isoformat(),
        "content": "Trả tiền dịch vụ", "cash_recipient_name": "Nguyễn Lan",
    })
    assert r.status_code == expect, r.text
    return r.json()


def _chi_le(client, h, hd_id: int, tien: int, *, expect: int = 201) -> dict:
    r = client.post("/api/accounting/payment-vouchers", headers=h, json={
        "purchase_invoice_id": hd_id, "voucher_type": "cash", "payment_stage": "final",
        "voucher_date": _hom_nay().isoformat(), "amount": tien, "currency": "VND", "exchange_rate": 1,
        "content": "Trả tiền dịch vụ", "cash_recipient_name": "Nguyễn Lan",
    })
    assert r.status_code == expect, r.text
    return r.json()


def _khoan_dv(chi_tiet: dict) -> list[dict]:
    return [x for x in chi_tiet["items"] if x.get("loai") == "dich_vu"]


def _muc_ncc(cong_no: dict, ncc_id: int) -> dict:
    return next(x for x in cong_no["items"] if x["supplier_id"] == ncc_id)


def test_dich_vu_sinh_no_han_theo_hoa_don(client):
    h = _headers(client)
    ncc = _supplier(client, h, name="NCC DV Sinh No")
    _sua_ncc(client, h, ncc, credit_limit=0, credit_days=30)
    hd = _dv(client, h, ncc["id"], "DV-SN-1", 1_100_000, lui=40)

    ct = _cong_no_ncc(client, h, ncc["id"])
    (k,) = _khoan_dv(ct)
    assert k["purchase_invoice_id"] == hd["id"]
    assert k["purchase_request_id"] is None
    assert k["amount"] == 1_100_000 and k["paid"] == 0 and k["con_no"] == 1_100_000
    # Hạn = ngày hóa đơn + 30 ngày ⇒ đã trễ 10 ngày.
    assert k["due_date"] == (_hom_nay() - timedelta(days=10)).isoformat()
    assert k["overdue_days"] == 10
    assert ct["total_due"] == 1_100_000 and ct["overdue_amount"] == 1_100_000

    tong = _muc_ncc(_cong_no(client, h), ncc["id"])
    assert tong["total_due"] == 1_100_000
    assert tong["overdue_amount"] == 1_100_000
    assert tong["order_count"] == 1

    # Hàng chờ chi có khoản dịch vụ này.
    cho = client.get("/api/accounting/dich-vu-cho-chi", headers=h, params={"supplier_id": ncc["id"]})
    assert cho.status_code == 200, cho.text
    assert [(x["purchase_invoice_id"], x["con_no"]) for x in cho.json()] == [(hd["id"], 1_100_000)]


def test_phieu_chi_tro_hoa_don_dich_vu_tru_con_no(client):
    h = _headers(client)
    ncc = _supplier(client, h, name="NCC DV Phieu Chi")
    _sua_ncc(client, h, ncc, credit_limit=0, credit_days=30)
    hd = _dv(client, h, ncc["id"], "DV-PC-1", 1_000_000)

    pc = _chi_le(client, h, hd["id"], 400_000)
    assert [(l["purchase_invoice_id"], l["purchase_request_id"], l["amount"]) for l in pc["lines"]] == [
        (hd["id"], None, 400_000)
    ]
    assert pc["supplier_id"] == ncc["id"]
    (k,) = _khoan_dv(_cong_no_ncc(client, h, ncc["id"]))
    assert (k["paid"], k["con_no"]) == (400_000, 600_000)

    _chi_gop(client, h, [{"purchase_invoice_id": hd["id"], "amount": 600_000}])
    ct = _cong_no_ncc(client, h, ncc["id"])
    assert _khoan_dv(ct) == [] and ct["total_due"] == 0
    assert sorted(p["amount"] for p in ct["paid"] if p.get("loai") == "dich_vu") == [400_000, 600_000]
    assert _muc_ncc(_cong_no(client, h), ncc["id"])["total_due"] == 0
    cho = client.get("/api/accounting/dich-vu-cho-chi", headers=h, params={"supplier_id": ncc["id"]})
    assert cho.json() == []


def test_tran_phieu_chi_dich_vu(client):
    h = _headers(client)
    ncc = _supplier(client, h, name="NCC DV Tran")
    hd = _dv(client, h, ncc["id"], "DV-TR-1", 500_000)

    r = client.post("/api/accounting/payment-vouchers/gop", headers=h, json={
        "lines": [{"purchase_invoice_id": hd["id"], "amount": 500_001}], "voucher_type": "cash",
        "voucher_date": _hom_nay().isoformat(), "cash_recipient_name": "Lan",
    })
    assert r.status_code == 422, r.text
    assert "vượt" in r.json()["detail"]
    _chi_gop(client, h, [{"purchase_invoice_id": hd["id"], "amount": 300_000}])
    r = client.post("/api/accounting/payment-vouchers/gop", headers=h, json={
        "lines": [{"purchase_invoice_id": hd["id"], "amount": 200_001}], "voucher_type": "cash",
        "voucher_date": _hom_nay().isoformat(), "cash_recipient_name": "Lan",
    })
    assert r.status_code == 422, r.text
    _chi_gop(client, h, [{"purchase_invoice_id": hd["id"], "amount": 200_000}])
    # Dòng vừa trỏ phiếu mua vừa trỏ hóa đơn, hoặc không trỏ gì: bị từ chối ở cổng vào.
    r = client.post("/api/accounting/payment-vouchers/gop", headers=h, json={
        "lines": [{"amount": 1}], "voucher_type": "cash", "voucher_date": _hom_nay().isoformat(),
        "cash_recipient_name": "Lan",
    })
    assert r.status_code == 422, r.text


def test_so_du_331_khong_tinh_hai_lan(client):
    """Điểm dễ vỡ 5: số dư 331 = nợ hàng + nợ dịch vụ − đã trả (cọc + chi dịch vụ), mỗi phiếu chi chỉ
    trừ MỘT lần; hai màn (sổ 331 và Công nợ phải trả) cho cùng một số."""
    h = _headers(client)
    ncc = _supplier(client, h, name="NCC DV So Du")
    don = _don(client, h, ncc["id"], coc=500_000)
    _da_mua(client, h, don["id"])
    _ghi_dot(client, h, don["id"], lines=[{"purchase_request_line_id": _dong_dau_tien(don), "quantity": 1000}])
    hang = 2_200_000
    _phieu_chi(client, h, don["id"], 300_000)  # cọc: trả trước của đơn
    hd = _dv(client, h, ncc["id"], "DV-SD-1", 1_000_000)
    _chi_gop(client, h, [{"purchase_invoice_id": hd["id"], "amount": 500_000}])

    mong_doi = hang + 1_000_000 - 300_000 - 500_000
    bc = client.get("/api/accounting/reports/payables", headers=h,
                    params={"tu_ngay": _ngay(5), "den_ngay": _ngay(0)})
    assert bc.status_code == 200, bc.text
    dong = next(x for x in bc.json()["items"] if x["doi_tuong_id"] == ncc["id"])
    assert (dong["cuoi_co"], dong["cuoi_no"]) == (mong_doi, 0)
    assert dong["ps_co"] == hang + 1_000_000 and dong["ps_no"] == 800_000
    assert _cong_no_ncc(client, h, ncc["id"])["total_due"] == mong_doi
    assert _muc_ncc(_cong_no(client, h), ncc["id"])["total_due"] == mong_doi

    # Tab "Đợt còn nợ" của sổ: cộng các khoản (hàng + dịch vụ) ra đúng số dư.
    kn = client.get("/api/accounting/reports/payables/khoan-con-no", headers=h, params={
        "tu_ngay": _ngay(5), "den_ngay": _ngay(0), "doi_tuong_id": ncc["id"]})
    assert kn.status_code == 200, kn.text
    assert kn.json()["tong"] == mong_doi
    assert any(x["so_ct"] == "DV-SD-1" or "DV-SD-1" in x["so_ct"] for x in kn.json()["items"])


def test_han_muc_ncc_gom_dich_vu(client):
    h = _headers(client)
    ncc = _supplier(client, h, name="NCC DV Han Muc")
    _sua_ncc(client, h, ncc, credit_limit=3_000_000, credit_days=30)
    don = _don(client, h, ncc["id"])
    _da_mua(client, h, don["id"])
    _ghi_dot(client, h, don["id"], lines=[{"purchase_request_line_id": _dong_dau_tien(don), "quantity": 1000}])
    tin = client.get(f"/api/purchase-requests/{don['id']}/supplier-credit", headers=h).json()
    assert (tin["no_hien_tai"], tin["vuot_han_muc"]) == (2_200_000, False)

    hd = _dv(client, h, ncc["id"], "DV-HM-1", 1_100_000)
    tin = client.get(f"/api/purchase-requests/{don['id']}/supplier-credit", headers=h).json()
    assert (tin["no_hien_tai"], tin["vuot_han_muc"], tin["vuot_bao_nhieu"]) == (3_300_000, True, 300_000)

    _chi_gop(client, h, [{"purchase_invoice_id": hd["id"], "amount": 1_100_000}])
    tin = client.get(f"/api/purchase-requests/{don['id']}/supplier-credit", headers=h).json()
    assert (tin["no_hien_tai"], tin["vuot_han_muc"]) == (2_200_000, False)
    # Màn công nợ cùng một con số hạn mức.
    assert _muc_ncc(_cong_no(client, h), ncc["id"])["vuot_han_muc"] is False


def test_thieu_hoa_don_theo_so_luong(client):
    h = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, h, "NCC DV Thieu HD")

    def loc() -> set[int]:
        r = client.get("/api/accounting/payables", headers=h, params={"thieu_hoa_don": "true"})
        assert r.status_code == 200, r.text
        return {x["supplier_id"] for x in r.json()["items"]}

    assert ncc["id"] in loc()
    h1 = _tao(client, h, ncc["id"], [_hang(dl, 400)], so="TH-1")
    assert ncc["id"] in loc(), "còn 600 chưa có dòng hóa đơn ⇒ vẫn thiếu"
    h2 = _tao(client, h, ncc["id"], [_hang(dl, 600)], so="TH-2")
    assert ncc["id"] not in loc()
    r = client.post(f"{URL}/{h2['id']}/huy", json={"reason": "Nhập nhầm"}, headers=h)
    assert r.status_code == 200, r.text
    assert ncc["id"] in loc(), "hủy hóa đơn trả lại phần chưa ghi"
    assert h1["id"] != h2["id"]


def test_so_331_ghep_so_hoa_don(client):
    h = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, h, "NCC DV Ghep So")
    _tao(client, h, ncc["id"], [_hang(dl, 400)], so="GS-A", ky="aa/26e")
    _tao(client, h, ncc["id"], [_hang(dl, 600)], so="GS-B", ky="aa/26e")
    _tao(client, h, ncc["id"], [{
        "kind": "dich_vu", "dien_giai": "Phí giao hàng", "qty": 1, "don_gia": 250_000, "vat_pct": 0}],
        so="GS-DV", truoc=250_000, tong=250_000)

    r = client.get("/api/accounting/reports/payables/so-chi-tiet", headers=h, params={
        "tu_ngay": _ngay(5), "den_ngay": _ngay(0), "doi_tuong_id": ncc["id"]})
    assert r.status_code == 200, r.text
    dong = r.json()["dong"]
    dot = [d for d in dong if d["loai"] == "dot_giao"]
    dv = [d for d in dong if d["loai"] == "dich_vu"]
    assert len(dot) == 1, "đợt hàng vẫn MỘT dòng dù có hai hóa đơn"
    assert dot[0]["so_hoa_don"] == "GS-A; GS-B"
    assert dot[0]["co"] == 2_200_000
    assert len(dv) == 1 and dv[0]["so_hoa_don"] == "GS-DV" and dv[0]["co"] == 250_000
    assert r.json()["cuoi_co"] == 2_450_000


def test_khoa_ky_chan_phieu_chi_dich_vu(client):
    h = _headers(client)
    ncc = _supplier(client, h, name="NCC DV Khoa Ky")
    hd = _dv(client, h, ncc["id"], "DV-KK-1", 400_000)
    _khoa(client, h, "phai_tra")

    _bi_chan(client.post("/api/accounting/payment-vouchers/gop", headers=h, json={
        "lines": [{"purchase_invoice_id": hd["id"], "amount": 100_000}], "voucher_type": "cash",
        "voucher_date": _hom_nay().isoformat(), "cash_recipient_name": "Lan",
    }))
    # Hóa đơn mua CÓ dịch vụ có ngày trong kỳ khoá: không ghi mới, không sửa, không huỷ.
    _bi_chan(client.post(URL, headers=h, json={
        "supplier_id": ncc["id"], "invoice_number": "DV-KK-2", "invoice_date": _hom_nay().isoformat(), "tien_truoc_thue_go": 0, "tien_thue_go": 0, "tong_go": 0,
        "lines": [{"kind": "dich_vu", "dien_giai": "Xăng", "qty": 1, "don_gia": 1000}],
    }))
    _bi_chan(client.post(f"{URL}/{hd['id']}/huy", json={"reason": "Nhầm"}, headers=h))
    # Hóa đơn chỉ có HÀNG không đổi số sổ nên không bị chặn (hóa đơn về muộn là chuyện thường).
    ncc2, dl, _, _ = _dot_1000(client, h, "NCC DV Khoa Ky Hang")
    _tao(client, h, ncc2["id"], [_hang(dl, 1000)], so="KK-HANG")


def test_cong_no_khoa_so_chup_khoan_dich_vu(client):
    """Khoá kỳ phải trả chụp snapshot có khoản dịch vụ (`ref_type = purchase_invoice`)."""
    from app.models.cong_no_khoa_so import CongNoKyChot

    h = _headers(client)
    ncc = _supplier(client, h, name="NCC DV Snapshot")
    hd = _dv(client, h, ncc["id"], "DV-SS-1", 700_000)
    _chi_gop(client, h, [{"purchase_invoice_id": hd["id"], "amount": 200_000}])
    _khoa(client, h, "phai_tra")
    db = SessionLocal()
    try:
        ct = db.query(CongNoKyChot).filter_by(phan_he="phai_tra", ref_type="purchase_invoice", ref_id=hd["id"]).one()
        assert (ct.tong_tien, ct.da_thanh_toan, ct.con_no, ct.doi_tuong_id) == (700_000, 200_000, 500_000, ncc["id"])
    finally:
        db.close()


def test_dong_phieu_chi_phai_tro_dung_mot_nguon(client):
    """CHECK ở DB: dòng phiếu chi trỏ đúng MỘT trong hai (phiếu mua hoặc hóa đơn mua)."""
    h = _headers(client)
    ncc = _supplier(client, h, name="NCC DV Check")
    hd = _dv(client, h, ncc["id"], "DV-CK-1", 100_000)
    pc = _chi_gop(client, h, [{"purchase_invoice_id": hd["id"], "amount": 100_000}])
    don = _don(client, h, ncc["id"], coc=100_000)
    for pr, inv in ((None, None), (don["id"], hd["id"])):
        db = SessionLocal()
        try:
            db.add(PaymentVoucherLine(
                payment_voucher_id=pc["id"], purchase_request_id=pr, purchase_invoice_id=inv, amount_vnd=1))
            with pytest.raises(IntegrityError):
                db.commit()
        finally:
            db.rollback()
            db.close()
