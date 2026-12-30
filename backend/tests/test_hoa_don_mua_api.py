"""Hóa đơn mua (04/12/2026) — chứng từ riêng, dòng trỏ dòng đợt giao, quyết định hạn trả.

Spec: docs/superpowers/specs/2026-12-04-hoa-don-ban-mua-design.md §5, §11.6.

Luật canh ở đây:
1. Hóa đơn KHÔNG đổi tiền đợt giao / công nợ hàng: nợ vẫn sinh từ đợt.
2. Tiền dòng hàng do MÁY chia (dồn lẻ về dòng cuối), người ghi không gõ.
3. Tổng số lượng ghi hoá đơn của một dòng đợt không vượt số nhận.
4. Ba số gõ chỉ để đối chiếu: lệch là cảnh báo, không chặn.
5. Hoá đơn sớm nhất còn hiệu lực quyết hạn đợt; huỷ thì hạn lùi về ngày nhận.
6. Trùng (NCC, ký hiệu, số) bị chặn khi còn hiệu lực; huỷ thì ghi lại được.
"""
from __future__ import annotations

from datetime import timedelta

import pytest

from tests.test_payables_api import (
    _cong_no_ncc,
    _da_mua,
    _dong_dau_tien,
    _don,
    _ghi_dot,
    _headers,
    _hom_nay,
    _sua_ncc,
    _supplier,
    _token_vai,
)

URL = "/api/hoa-don-mua"


def _dot_1000(client, headers, ten: str, *, credit_days: int | None = None, ngay=None):
    """NCC + phiếu 1000 tờ × 2.200đ đã nhận ĐỦ trong một đợt. Trả (ncc, dòng đợt id, đợt id, phiếu)."""
    ncc = _supplier(client, headers, name=ten)
    if credit_days is not None:
        _sua_ncc(client, headers, ncc, credit_limit=1_000_000, credit_days=credit_days)
    don = _don(client, headers, ncc["id"])
    _da_mua(client, headers, don["id"])
    sau = _ghi_dot(
        client, headers, don["id"],
        lines=[{"purchase_request_line_id": _dong_dau_tien(don), "quantity": 1000}],
        ngay=ngay,
    )
    dot = sau["deliveries"][0]
    return ncc, dot["lines"][0]["id"], dot["id"], sau


def _tao(client, headers, ncc_id: int, dong: list[dict], *, so="HD-1", ky="aa/26e", ngay=None,
         truoc=2_000_000, thue=0, tong=2_000_000, expect=201):
    r = client.post(URL, json={
        "supplier_id": ncc_id, "invoice_symbol": ky, "invoice_number": so,
        "invoice_date": (ngay or _hom_nay()).isoformat(),
        "tien_truoc_thue_go": truoc, "tien_thue_go": thue, "tong_go": tong,
        "lines": dong,
    }, headers=headers)
    assert r.status_code == expect, r.text
    return r.json()


def _so_go(tong: int = 0) -> dict:
    """Ba số gõ theo tờ hóa đơn (bắt buộc khi ghi mới)."""
    return {"tien_truoc_thue_go": tong, "tien_thue_go": 0, "tong_go": tong}


def _hang(dl_id: int, qty: float) -> dict:
    return {"kind": "hang", "purchase_delivery_line_id": dl_id, "qty": qty}


def test_ghi_hoa_don_hang_tien_do_may_chia_va_khop_so_go(client):
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD Khop")
    hd = _tao(client, headers, ncc["id"], [_hang(dl, 1000)], truoc=2_200_000, tong=2_200_000)
    assert hd["status"] == "issued"
    assert hd["lines"][0]["thanh_tien"] == 2_200_000
    assert hd["doi_chieu"]["tong_dong"] == 2_200_000
    assert hd["lech"] is False
    assert hd["invoice_symbol"] == "AA/26E"
    assert hd["created_by_name"]  # server gán từ tài khoản


@pytest.mark.parametrize("thieu, ten", [
    (("tien_truoc_thue_go",), "Tiền trước thuế"),
    (("tien_thue_go",), "Tiền thuế GTGT"),
    (("tong_go",), "Tổng thanh toán"),
    (("tien_truoc_thue_go", "tien_thue_go", "tong_go"), "Tiền trước thuế, Tiền thuế GTGT, Tổng thanh toán"),
])
@pytest.mark.parametrize("kieu", ["khong_gui", "null"])
def test_ghi_thieu_so_tren_hoa_don_thi_tu_choi_va_noi_ro_o_nao(client, thieu, ten, kieu):
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD Thieu")
    than = {
        "supplier_id": ncc["id"], "invoice_number": "T1", "invoice_date": _hom_nay().isoformat(),
        "lines": [_hang(dl, 1000)], **_so_go(2_200_000),
    }
    for cot in thieu:
        if kieu == "null":
            than[cot] = None
        else:
            del than[cot]
    r = client.post(URL, json=than, headers=headers)
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == f"Thiếu số trên hóa đơn: {ten}. Không có thì ghi 0."
    assert client.get(URL, headers=headers).json()["total"] == 0


def test_so_0_go_that_van_hop_le_va_sua_khong_gui_thi_giu_so_cu(client):
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD Khong")
    hd = _tao(client, headers, ncc["id"], [_hang(dl, 1000)], truoc=2_200_000, thue=0, tong=2_200_000)
    assert hd["tien_thue_go"] == 0
    r = client.patch(f"{URL}/{hd['id']}", json={"note": "Giữ số"}, headers=headers)
    assert r.status_code == 200, r.text
    assert (r.json()["tien_truoc_thue_go"], r.json()["tong_go"]) == (2_200_000, 2_200_000)
    r = client.patch(f"{URL}/{hd['id']}", json={"tong_go": None}, headers=headers)
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == "Thiếu số trên hóa đơn: Tổng thanh toán. Không có thì ghi 0."


def test_hoa_don_cu_luu_tong_0_van_mo_va_sua_duoc(client):
    """Hóa đơn ghi trước ngày chặn có thể mang ba số 0: không đổi, vẫn mở và sửa được."""
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD Cu")
    hd = _tao(client, headers, ncc["id"], [_hang(dl, 1000)], truoc=0, thue=0, tong=0)
    r = client.get(f"{URL}/{hd['id']}", headers=headers)
    assert r.status_code == 200 and r.json()["tong_go"] == 0 and r.json()["lech"] is True
    r = client.patch(f"{URL}/{hd['id']}", json={"note": "Đã xem"}, headers=headers)
    assert r.status_code == 200 and r.json()["tong_go"] == 0, r.text


def test_lech_so_go_chi_canh_bao_khong_chan(client):
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD Lech")
    hd = _tao(client, headers, ncc["id"], [_hang(dl, 1000)], truoc=1, tong=1)
    assert hd["lech"] is True
    assert hd["canh_bao"]
    assert hd["doi_chieu"]["lech_tong"] == 2_200_000 - 1


def test_chan_trung_so_khi_con_hieu_luc_huy_roi_ghi_lai_duoc(client):
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD Trung")
    hd = _tao(client, headers, ncc["id"], [_hang(dl, 500)])
    r = client.post(URL, json={
        "supplier_id": ncc["id"], "invoice_symbol": "AA/26E", "invoice_number": "HD-1",
        "invoice_date": _hom_nay().isoformat(), "lines": [_hang(dl, 100)], **_so_go(),
    }, headers=headers)
    assert r.status_code == 409, r.text
    # Số chỉ khác chữ hoa thường vẫn là cùng một tờ hóa đơn.
    r = client.post(URL, json={
        "supplier_id": ncc["id"], "invoice_symbol": "AA/26E", "invoice_number": "hd-1",
        "invoice_date": _hom_nay().isoformat(), "lines": [_hang(dl, 100)], **_so_go(),
    }, headers=headers)
    assert r.status_code == 409, r.text

    thieu =client.post(f"{URL}/{hd['id']}/huy", json={"reason": " "}, headers=headers)
    assert thieu.status_code == 422
    huy = client.post(f"{URL}/{hd['id']}/huy", json={"reason": "Nhập nhầm"}, headers=headers)
    assert huy.status_code == 200, huy.text
    assert huy.json()["status"] == "cancelled"
    _tao(client, headers, ncc["id"], [_hang(dl, 500)])  # số cũ ghi lại được


def test_tran_so_luong_theo_dong_dot_va_huy_nha_cho(client):
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD Tran")
    a = _tao(client, headers, ncc["id"], [_hang(dl, 600)], so="A")
    r = client.post(URL, json={
        "supplier_id": ncc["id"], "invoice_number": "B", "invoice_date": _hom_nay().isoformat(), **_so_go(),
        "lines": [_hang(dl, 600)],
    }, headers=headers)
    assert r.status_code == 422, r.text
    assert "còn ghi được 400" in r.json()["detail"]
    client.post(f"{URL}/{a['id']}/huy", json={"reason": "Sai"}, headers=headers)
    _tao(client, headers, ncc["id"], [_hang(dl, 600)], so="B")  # hoá đơn huỷ thôi chiếm chỗ


def test_mot_dong_dot_chia_hai_hoa_don_don_le_ve_dong_cuoi(client):
    """2.200.000 chia theo số lượng 333 + 667: tổng hai hoá đơn PHẢI đúng 2.200.000 (không lệch lẻ)."""
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD Chia")
    a = _tao(client, headers, ncc["id"], [_hang(dl, 333)], so="A")
    b = _tao(client, headers, ncc["id"], [_hang(dl, 667)], so="B")
    assert a["lines"][0]["thanh_tien"] + b["lines"][0]["thanh_tien"] == 2_200_000


def test_hoa_don_quyet_han_dot_va_huy_lui_ve_ngay_nhan(client):
    headers = _headers(client)
    ngay_nhan = _hom_nay() - timedelta(days=10)
    ngay_hd = _hom_nay() - timedelta(days=3)
    ncc, dl, dot_id, sau = _dot_1000(client, headers, "NCC HD Han", credit_days=30, ngay=ngay_nhan.isoformat())
    don_id = sau["id"]

    def han() -> str:
        r = client.get(f"/api/purchase-requests/{don_id}", headers=headers)
        assert r.status_code == 200, r.text
        return next(d for d in r.json()["deliveries"] if d["id"] == dot_id)["due_date"]

    assert han() == (ngay_nhan + timedelta(days=30)).isoformat()
    hd = _tao(client, headers, ncc["id"], [_hang(dl, 1000)], ngay=ngay_hd)
    assert han() == (ngay_hd + timedelta(days=30)).isoformat()
    client.post(f"{URL}/{hd['id']}/huy", json={"reason": "Nhập nhầm"}, headers=headers)
    assert han() == (ngay_nhan + timedelta(days=30)).isoformat()


def test_hoa_don_khong_doi_cong_no_hang(client):
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD No")
    truoc = _cong_no_ncc(client, headers, ncc["id"])
    _tao(client, headers, ncc["id"], [_hang(dl, 400)], so="A")
    _tao(client, headers, ncc["id"], [_hang(dl, 600)], so="B")
    sau = _cong_no_ncc(client, headers, ncc["id"])
    def tien(r: dict) -> list:
        return [(d["amount"], d["paid"], d["con_no"]) for d in r["items"]]

    assert tien(sau) == tien(truoc)
    assert sau["items"][0]["invoice_number"] == "A; B"  # hoá đơn hiện ở đợt, tiền không đổi


def test_dong_dich_vu_tinh_tien_va_bat_dien_giai(client):
    headers = _headers(client)
    ncc = _supplier(client, headers, name="NCC HD Dich Vu")
    xau = client.post(URL, json={
        "supplier_id": ncc["id"], "invoice_number": "DV1", "invoice_date": _hom_nay().isoformat(), **_so_go(),
        "lines": [{"kind": "dich_vu", "qty": 1, "don_gia": 1000}],
    }, headers=headers)
    assert xau.status_code == 422
    hd = _tao(client, headers, ncc["id"], [{
        "kind": "dich_vu", "dien_giai": "Xăng dầu tháng 11", "qty": 2, "don_gia": 500_000, "vat_pct": 10,
    }], so="DV1", truoc=1_000_000, thue=100_000, tong=1_100_000)
    dong = hd["lines"][0]
    assert (dong["tien_truoc_thue"], dong["tien_thue"], dong["thanh_tien"]) == (1_000_000, 100_000, 1_100_000)
    assert hd["lech"] is False


def test_khong_xoa_dot_va_khong_giam_so_nhan_khi_da_ghi_hoa_don(client):
    headers = _headers(client)
    ncc, dl, dot_id, sau = _dot_1000(client, headers, "NCC HD Chan")
    _tao(client, headers, ncc["id"], [_hang(dl, 1000)])
    r = client.delete(f"/api/purchase-requests/{sau['id']}/deliveries/{dot_id}", headers=headers)
    assert r.status_code in (409, 422), r.text
    assert "hóa đơn" in r.json()["detail"].lower()


def test_dong_chua_ghi_goi_y_phan_con_lai(client):
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD Con Lai")
    _tao(client, headers, ncc["id"], [_hang(dl, 400)])
    r = client.get(f"{URL}/dong-chua-ghi", params={"supplier_id": ncc["id"]}, headers=headers)
    assert r.status_code == 200, r.text
    dong = r.json()
    assert len(dong) == 1
    assert dong[0]["con_lai"] == 600
    assert dong[0]["thanh_tien_goi_y"] == 1_320_000


def test_danh_sach_loc_va_sua_thay_bo_dong(client):
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD Ds")
    hd = _tao(client, headers, ncc["id"], [_hang(dl, 500)], so="LIST-1", truoc=1, tong=1)
    r = client.get(URL, params={"supplier_id": ncc["id"], "lech": "true"}, headers=headers)
    assert r.status_code == 200, r.text
    assert [x["id"] for x in r.json()["items"]] == [hd["id"]]
    assert r.json()["total"] == 1

    sua = client.patch(f"{URL}/{hd['id']}", json={
        "tien_truoc_thue_go": 1_100_000, "tong_go": 1_100_000, "lines": [_hang(dl, 500)],
    }, headers=headers)
    assert sua.status_code == 200, sua.text
    assert sua.json()["lech"] is False  # 500 × 2.200 = 1.100.000 khớp số gõ mới


def test_danh_sach_tong_tien_chi_cong_hoa_don_con_hieu_luc_theo_bo_loc(client):
    """`tong_tien` cộng số gõ theo hóa đơn của MỌI hóa đơn còn hiệu lực khớp bộ lọc, không theo trang."""
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD Cong")
    a = _tao(client, headers, ncc["id"], [_hang(dl, 300)], so="C-A", truoc=660_000, tong=660_000)
    b = _tao(client, headers, ncc["id"], [_hang(dl, 200)], so="C-B", truoc=440_000, tong=440_000)
    c = _tao(client, headers, ncc["id"], [_hang(dl, 100)], so="C-C", truoc=220_000, tong=220_000)
    client.post(f"{URL}/{c['id']}/huy", json={"reason": "Nhập nhầm"}, headers=headers)

    # Hai hóa đơn còn hiệu lực, trang chỉ 1 dòng: tổng vẫn là của cả hai, huỷ không tính.
    r = client.get(URL, params={"supplier_id": ncc["id"], "size": 1}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 3 and len(r.json()["items"]) == 1
    assert r.json()["tong_tien"] == 660_000 + 440_000
    # Lọc theo trạng thái Hủy thì không có hóa đơn còn hiệu lực nào để cộng.
    huy = client.get(URL, params={"supplier_id": ncc["id"], "trang_thai": "cancelled"}, headers=headers)
    assert huy.json()["total"] == 1 and huy.json()["tong_tien"] == 0
    # Lọc theo số hay NCC khác thì tổng theo đúng bộ lọc.
    q = client.get(URL, params={"supplier_id": ncc["id"], "q": "C-B"}, headers=headers)
    assert q.json()["tong_tien"] == 440_000
    assert a["id"] != b["id"]


def test_file_scan_len_xuong_va_quyen(client):
    headers = _headers(client)
    ncc, dl, _, _ = _dot_1000(client, headers, "NCC HD File")
    hd = _tao(client, headers, ncc["id"], [_hang(dl, 100)])
    up = client.post(
        f"{URL}/{hd['id']}/dinh-kem", headers=headers,
        files={"file": ("hd.pdf", b"%PDF-1.4 test", "application/pdf")},
    )
    assert up.status_code == 201, up.text
    f = up.json()["files"][0]
    assert f["file_url"].startswith("/api/files/hoa-don-mua/")
    xoa = client.delete(f"{URL}/{hd['id']}/dinh-kem/{f['id']}", headers=headers)
    assert xoa.status_code == 200 and xoa.json()["files"] == []

    token = _token_vai("hdm_khong_quyen", module="khach_hang", can_read=True)
    khach = {"Authorization": f"Bearer {token}"}
    assert client.get(URL, headers=khach).status_code == 403
    assert client.get(f["file_url"], headers=khach).status_code in (401, 403, 404)
