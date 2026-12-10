"""Thay thế và điều chỉnh chứng từ bán — Task 4 của Hóa đơn bán / mua (04/12/2026).

Thay thế: một chứng từ mới trỏ một hay nhiều gốc cùng khách; gốc thành `replaced` (không bị sửa, không qua
khoá kỳ) và hết hiệu lực từ ngày chứng từ thay thế, nên báo cáo kỳ cũ in lại vẫn ra số cũ. Hạn trả lấy theo
gốc sớm nhất. Điều chỉnh: dòng dương/âm, mỗi dòng trỏ một dòng gốc; nợ của phần = gốc + điều chỉnh. Điều chỉnh
giảm số lượng thì chiết khấu/kê giảm cùng tỷ lệ: chưa chi thì hạ khoản chờ, đã chi thì phần thừa trừ vào tiền
chờ trả lại của đơn rồi cộng còn nợ (§9b), không sửa phiếu chi cũ.
"""
from __future__ import annotations

from datetime import timedelta

from app.db import SessionLocal
from app.models.accounting import PhieuChiCkKe, SalesInvoice
from app.repositories.accounting_repo import AccountingRepository
from app.services.accounting_service import _business_today as hom_nay
from app.services.accounting_service import receivable_rows
from app.services.ban_hang_cho_thu_chi import tien_cua_don
from tests.giao_hang_fixtures import giao_het
from tests.helpers_hoa_don_ban import _dong_json, ghi_chung_tu, tao_chung_tu_orm
from tests.test_bao_cao_cong_no import _bao_cao, _dong
from tests.test_chi_ck_ke import URL_PC
from tests.test_chi_ck_ke import _cho, _don as _don_ck, _phieu
from tests.test_cong_no_theo_phan import _rows, _thu
from tests.test_hoa_don_ban_api import _admin, _don, _khach


def _ngay(lui: int):
    return hom_nay() - timedelta(days=lui)


def _thay_the(client, h, goc_ids: list[int], dong: list, *, so: str | None = None,
              ngay=None, khac: list[dict] | None = None):
    body: dict = {"goc_ids": goc_ids, "lines": [_dong_json(*d) for d in dong] + list(khac or [])}
    if so:
        body["invoice_symbol"] = "1C26TTT"
        body["invoice_number"] = so
        body["invoice_date"] = (ngay or hom_nay()).isoformat()
    if ngay:
        body["ngay_chung_tu"] = ngay.isoformat()
    return client.post("/api/hoa-don-ban/thay-the", json=body, headers=h)


def _dieu_chinh(client, h, dong: list[dict], **them):
    return client.post("/api/hoa-don-ban/dieu-chinh", json={"lines": dong, **them}, headers=h)


def _chi_tiet(client, h, hd_id: int) -> dict:
    r = client.get(f"/api/hoa-don-ban/{hd_id}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_thay_the_nhieu_goc_cung_khach(client):
    h = _admin(client)
    kh = _khach("TT1")
    a, (la,) = _don(kh, "TT1A", [(10, 1000, 10)])
    b, (lb,) = _don(kh, "TT1B", [(4, 2000, 8)])
    ta, tb = giao_het(a), giao_het(b)
    g1 = ghi_chung_tu(client, h, kh, [(a, la, ta, None)], so="TT-101").json()
    g2 = ghi_chung_tu(client, h, kh, [(b, lb, tb, None)], so="TT-102").json()
    khac_khach = _khach("TT1X")
    x, (lx,) = _don(khac_khach, "TT1X", [(5, 500, 0)])
    g3 = ghi_chung_tu(client, h, khac_khach, [(x, lx, giao_het(x), None)], so="TT-103").json()

    # Gốc khác khách thì chặn.
    r = _thay_the(client, h, [g1["id"], g3["id"]], [(a, la, ta, 10)], so="TT-199")
    assert r.status_code == 422 and "cùng một khách" in r.json()["detail"]

    # Một chứng từ thay hai gốc: dòng mới dùng lại chính lượt đã ghi trên gốc (gốc không còn chiếm số lượng).
    r = _thay_the(client, h, [g1["id"], g2["id"]], [(a, la, ta, 8), (b, lb, tb, 4)], so="TT-104")
    assert r.status_code == 201, r.text
    moi = r.json()
    assert moi["loai"] == "thay_the" and moi["status"] == "issued"
    assert moi["so_don"] == 2 and moi["amount_vnd"] == 880 + 2160
    assert moi["ngay_chung_tu"] == hom_nay().isoformat()
    for g in (g1, g2):
        ct = _chi_tiet(client, h, g["id"])
        assert ct["status"] == "replaced" and ct["thay_boi_id"] == moi["id"]
        assert ct["het_hieu_luc_tu"] == hom_nay().isoformat()
        assert ct["remaining_amount"] == 0
    # Công nợ chỉ còn chứng từ thay thế; gốc không bị sửa số.
    with SessionLocal() as db:
        rows = receivable_rows(AccountingRepository(db), customer_id=kh)
        assert sorted((r["invoice_id"], r["order_id"], r["amount"]) for r in rows) == sorted(
            [(moi["id"], a, 880), (moi["id"], b, 2160)])
        assert db.get(SalesInvoice, g1["id"]).amount_vnd == 1100
    # Nhật ký: gốc ghi "bị thay thế", chứng từ mới ghi "thay thế".
    assert "replace_chung_tu_ban" in [x["action"] for x in _chi_tiet(client, h, g1["id"])["lich_su"]]
    assert [x["action"] for x in moi["lich_su"]] == ["create_chung_tu_thay_the"]
    # Còn 2 cái của đơn A chưa ghi lại thành hàng chờ ghi.
    cho = client.get("/api/hoa-don-ban/luot-chua-ghi", params={"customer_id": kh}, headers=h).json()
    assert [(g["order_id"], d["qty_con"]) for g in cho for d in g["dong"]] == [(a, 2)]
    # Gốc đã bị thay thế không thay thế lần hai, không sửa, không huỷ.
    again = _thay_the(client, h, [g1["id"]], [(a, la, ta, 2)], so="TT-105")
    assert again.status_code == 409
    assert client.post(f"/api/hoa-don-ban/{g1['id']}/huy", json={"reason": "x"}, headers=h).status_code == 409
    # Chứng từ thay thế không huỷ được (gốc sẽ mất chỗ dựa).
    assert client.post(f"/api/hoa-don-ban/{moi['id']}/huy", json={"reason": "x"}, headers=h).status_code == 409


def test_thay_the_goc_ky_khoa_bao_cao_cu_giu_so(client):
    h = _admin(client)
    kh = _khach("TT2")
    a, _ = _don(kh, "TT2A", [(10, 1_000_000, 0)])
    with SessionLocal() as db:
        goc = tao_chung_tu_orm(
            db, customer_id=kh, customer_name="Khách HDB TT2", invoice_symbol="1C26TTT",
            invoice_number="TT-201", invoice_date=_ngay(5), payment_term_days=30,
            dong=[{"order_id": a, "thanh_tien": 1_000_000}])
        goc_id = goc.id
    r = client.post("/api/accounting/khoa-so", headers=h, json={
        "phan_he": "phai_thu", "tu_ngay": _ngay(10).isoformat(), "den_ngay": _ngay(2).isoformat(),
        "hanh_dong": "khoa", "ten": "Kỳ thử thay thế"})
    assert r.status_code == 201, r.text
    # Gốc nằm trong kỳ đã khoá: không sửa, không huỷ được.
    assert client.post(f"/api/hoa-don-ban/{goc_id}/huy", json={"reason": "x"}, headers=h).status_code == 422

    khac = {"kind": "khac", "order_id": a, "dien_giai": "Hóa đơn đúng", "tien_truoc_thue": 1_200_000, "vat_pct": 0}
    r = _thay_the(client, h, [goc_id], [], so="TT-202", khac=[khac])
    assert r.status_code == 201, r.text          # gốc không qua khoá kỳ, chứng từ mới ghi ở kỳ mở
    # Chứng từ thay thế mà đặt ngày vào kỳ đã khoá thì vẫn bị chặn như mọi chứng từ mới.
    b, _ = _don(kh, "TT2B", [(10, 1_000_000, 0)])
    with SessionLocal() as db:
        goc_b = tao_chung_tu_orm(db, customer_id=kh, invoice_symbol="1C26TTT", invoice_number="TT-204",
                                 invoice_date=_ngay(8), dong=[{"order_id": b, "thanh_tien": 1_000_000}]).id
    r2 = _thay_the(client, h, [goc_b], [], so="TT-203", ngay=_ngay(4),
                   khac=[{**khac, "order_id": b}])
    assert r2.status_code == 422 and "đã khoá" in r2.json()["detail"]
    assert _chi_tiet(client, h, goc_b)["status"] == "issued"          # bị chặn thì gốc không đổi

    cu = _dong(_bao_cao(client, h, "receivables", tu=_ngay(10).isoformat(), den=_ngay(2).isoformat()),
               "Khách HDB TT2")
    moi = _dong(_bao_cao(client, h, "receivables", tu=_ngay(10).isoformat(), den=hom_nay().isoformat()),
                "Khách HDB TT2")
    # Báo cáo đến ngày trước ngày thay thế ra số cũ; sau ngày đó ra số mới (điểm dễ vỡ 3).
    # (Khách còn chứng từ gốc thứ hai 1.000.000 chưa bị thay.)
    assert cu["cuoi_no"] == 1_000_000 + 1_000_000
    assert moi["cuoi_no"] == 1_200_000 + 1_000_000


def test_dieu_chinh_bao_cao_cu_giu_so(client):
    h = _admin(client)
    kh = _khach("DC9")
    a, _ = _don(kh, "DC9A", [(10, 1_000_000, 0)])
    with SessionLocal() as db:
        goc = tao_chung_tu_orm(
            db, customer_id=kh, customer_name="Khách HDB DC9", invoice_symbol="1C26TTT",
            invoice_number="DC-901", invoice_date=_ngay(5), dong=[{"order_id": a, "thanh_tien": 1_000_000}])
        dong_goc = goc.lines[0].id
    r = _dieu_chinh(client, h, [{"goc_line_id": dong_goc, "tien_truoc_thue": -100_000}])
    assert r.status_code == 201, r.text
    # Nợ đổi do điều chỉnh tính từ NGÀY của chứng từ điều chỉnh: báo cáo đến trước ngày đó vẫn ra số cũ.
    cu = _dong(_bao_cao(client, h, "receivables", tu=_ngay(10).isoformat(), den=_ngay(2).isoformat()),
               "Khách HDB DC9")
    moi = _dong(_bao_cao(client, h, "receivables", tu=_ngay(10).isoformat(), den=hom_nay().isoformat()),
                "Khách HDB DC9")
    assert cu["cuoi_no"] == 1_000_000 and moi["cuoi_no"] == 900_000


def test_han_tra_thay_the_theo_goc(client):
    h = _admin(client)
    kh = _khach("TT3", han=30)
    a, _ = _don(kh, "TT3A", [(10, 1_000_000, 0)])
    b, _ = _don(kh, "TT3B", [(10, 1_000_000, 0)])
    with SessionLocal() as db:
        g1 = tao_chung_tu_orm(db, customer_id=kh, invoice_symbol="1C26TTT", invoice_number="TT-301",
                              invoice_date=_ngay(9), payment_term_days=30,
                              dong=[{"order_id": a, "thanh_tien": 1_000_000}])
        g2 = tao_chung_tu_orm(db, customer_id=kh, invoice_symbol="1C26TTT", invoice_number="TT-302",
                              invoice_date=_ngay(3), payment_term_days=30,
                              dong=[{"order_id": b, "thanh_tien": 1_000_000}])
        ids = [g1.id, g2.id]
    khac = [{"kind": "khac", "order_id": a, "dien_giai": "Đúng", "tien_truoc_thue": 900_000, "vat_pct": 0},
            {"kind": "khac", "order_id": b, "dien_giai": "Đúng", "tien_truoc_thue": 900_000, "vat_pct": 0}]
    r = _thay_the(client, h, ids, [], so="TT-303", khac=khac)
    assert r.status_code == 201, r.text
    moi = r.json()
    # Hạn trả, tuổi nợ và ngày hoa hồng lấy theo gốc SỚM nhất, không đổi theo ngày hóa đơn mới.
    assert moi["ngay_tinh_han"] == _ngay(9).isoformat()
    assert moi["due_date"] == (_ngay(9) + timedelta(days=30)).isoformat()
    assert moi["invoice_date"] == hom_nay().isoformat()
    # Điền số hóa đơn sau không đổi hạn.
    assert client.patch(f"/api/hoa-don-ban/{moi['id']}", json={"ghi_chu": "x"}, headers=h).json()[
        "due_date"] == moi["due_date"]


def test_tien_thu_goc_can_sang_thay_the(client):
    h = _admin(client)
    kh = _khach("TT4")
    a, (la,) = _don(kh, "TT4A", [(10, 1000, 10)])
    ta = giao_het(a)
    goc = ghi_chung_tu(client, h, kh, [(a, la, ta, None)], so="TT-401").json()
    assert _thu(client, h, goc["id"], 400).status_code == 201
    assert _rows(kh)[a]["received_amount"] == 400

    r = _thay_the(client, h, [goc["id"]], [(a, la, ta, 10)], so="TT-402")
    assert r.status_code == 201, r.text
    moi = r.json()
    # Tiền đã thu trên gốc về quỹ của đơn rồi cấn vào phần của chứng từ thay thế; phiếu thu cũ không viết lại.
    assert moi["received_amount"] == 400 and moi["deposit_offset_amount"] == 400
    assert moi["remaining_amount"] == 700
    assert moi["parts"][0]["da_thu"] == 400 and moi["parts"][0]["con_no"] == 700
    with SessionLocal() as db:
        repo = AccountingRepository(db)
        assert tien_cua_don(repo, [a]) == []
        assert [(r["invoice_id"], r["remaining_amount"]) for r in receivable_rows(repo, customer_id=kh)] == [
            (moi["id"], 700)]
    # Phiếu thu đã thu vào gốc vẫn trỏ gốc, gốc không còn nợ.
    assert _chi_tiet(client, h, goc["id"])["remaining_amount"] == 0


def test_dieu_chinh_giam_tra_lai(client):
    h = _admin(client)
    kh = _khach("DC1")
    a, (la,) = _don(kh, "DC1A", [(10, 1_000_000, 0)])
    ta = giao_het(a)
    goc = ghi_chung_tu(client, h, kh, [(a, la, ta, None)], so="DC-101", ngay_chung_tu=_ngay(3),
                       ngay_hoa_don=_ngay(3)).json()
    assert _thu(client, h, goc["id"], 1_000_000).status_code == 201
    dong_goc = goc["lines"][0]["id"]

    # Dòng phải trỏ một dòng gốc và có đúng một trong số lượng / tiền; giảm quá số đã ghi bị chặn.
    assert _dieu_chinh(client, h, [{"goc_line_id": dong_goc}]).status_code == 422
    assert _dieu_chinh(client, h, [{"goc_line_id": dong_goc, "qty": -2, "tien_truoc_thue": -5}]).status_code == 422
    assert _dieu_chinh(client, h, [{"goc_line_id": dong_goc, "qty": -11}]).status_code == 422
    assert _dieu_chinh(client, h, [{"goc_line_id": 999999, "qty": -1}]).status_code == 404

    r = _dieu_chinh(client, h, [{"goc_line_id": dong_goc, "qty": -2}], invoice_symbol="1C26TDC",
                    invoice_number="DC-102")
    assert r.status_code == 201, r.text
    dc = r.json()
    assert dc["loai"] == "dieu_chinh" and dc["status"] == "issued" and dc["amount_vnd"] == -200_000
    assert dc["lines"][0]["goc_line_id"] == dong_goc and dc["lines"][0]["qty"] == -2
    assert dc["ngay_tinh_han"] == goc["ngay_tinh_han"] == _ngay(3).isoformat()
    assert [x["action"] for x in dc["lich_su"]] == ["create_chung_tu_dieu_chinh"]
    with SessionLocal() as db:
        repo = AccountingRepository(db)
        phan = {r["order_id"]: r for r in receivable_rows(repo, customer_id=kh)}[a]
        assert phan["amount"] == 800_000 and phan["remaining_amount"] == 0
        quy = tien_cua_don(repo, [a])[0]
        # Điều chỉnh âm sau khi đã thu đủ: 200.000 thừa thành tiền chờ trả lại, không mất.
        assert quy["dang_de"] == 200_000 and quy["con_lai"] == 200_000

    # Điều chỉnh theo tiền (giảm giá): trừ thêm 100.000 trước thuế.
    r = _dieu_chinh(client, h, [{"goc_line_id": dong_goc, "tien_truoc_thue": -100_000, "dien_giai": "Giảm giá"}])
    assert r.status_code == 201, r.text
    assert r.json()["amount_vnd"] == -100_000
    with SessionLocal() as db:
        repo = AccountingRepository(db)
        assert {x["order_id"]: x for x in receivable_rows(repo, customer_id=kh)}[a]["amount"] == 700_000
        assert tien_cua_don(repo, [a])[0]["con_lai"] == 300_000
    # Gốc vẫn sinh nợ, không bị đổi trạng thái; chi tiết gốc thấy nợ đã điều chỉnh.
    ct = _chi_tiet(client, h, goc["id"])
    assert ct["status"] == "issued" and ct["remaining_amount"] == 0 and ct["amount_vnd"] == 1_000_000
    # Gốc có điều chỉnh thì không thay thế (huỷ điều chỉnh trước).
    assert _thay_the(client, h, [goc["id"]], [(a, la, ta, 8)], so="DC-103").status_code == 409


def _goc_ck_ke(client, h, suffix: str, so: str):
    oid, kh, lid = _don_ck(suffix)
    r = ghi_chung_tu(client, h, kh, [(oid, lid, giao_het(oid), None)], so=so)
    assert r.status_code == 201, r.text
    hd = r.json()
    assert (hd["amount_vnd"], hd["chiet_khau"], hd["ke_gia"]) == (16_500_000, 1_000_000, 5_000_000)
    assert _thu(client, h, hd["id"], 16_500_000).status_code == 201
    return oid, kh, hd


def test_ck_ke_giam_ty_le_chua_chi(client):
    h = _admin(client)
    oid, kh, hd = _goc_ck_ke(client, h, "T4A", "CK-401")
    assert {x["loai"]: x["con"] for x in _cho(client, h) if x["sales_invoice_id"] == hd["id"]} == {
        "chiet_khau": 1_000_000, "ke_gia": 4_000_000}

    r = _dieu_chinh(client, h, [{"goc_line_id": hd["lines"][0]["id"], "qty": -50}])
    assert r.status_code == 201, r.text
    dc = r.json()
    # Trả lại một nửa hàng: CK và kê của dòng giảm cùng tỷ lệ, tiền hàng giảm một nửa.
    assert len(dc["lines"]) == 1
    assert (dc["lines"][0]["thanh_tien"], dc["lines"][0]["chiet_khau"], dc["lines"][0]["ke_gia"]) == (
        -8_250_000, -500_000, -2_500_000)
    # Chưa chi: khoản chờ chi hạ xuống số mới (kê trả khách sau thuế TNDN 20% trên kê còn lại).
    assert {x["loai"]: x["con"] for x in _cho(client, h) if x["sales_invoice_id"] == hd["id"]} == {
        "chiet_khau": 500_000, "ke_gia": 2_000_000}


def test_ck_ke_giam_ty_le_da_chi_bu_tru(client):
    h = _admin(client)
    oid, kh, hd = _goc_ck_ke(client, h, "T4B", "CK-402")
    for loai, tien in (("chiet_khau", 1_000_000), ("ke_gia", 4_000_000)):
        r = client.post(URL_PC, headers=h, json=_phieu(
            loai, [{"sales_invoice_id": hd["id"], "amount": tien}], cash_recipient_name="Anh Nam"))
        assert r.status_code == 201, r.text
    assert [x for x in _cho(client, h) if x["sales_invoice_id"] == hd["id"]] == []

    r = _dieu_chinh(client, h, [{"goc_line_id": hd["lines"][0]["id"], "qty": -50}])
    assert r.status_code == 201, r.text
    dc = r.json()
    thu_hoi = [l for l in dc["lines"] if l["kind"] == "khac"]
    # Đã chi 1.000.000 CK và 4.000.000 kê, số mới chỉ phải chi 500.000 và 2.000.000: phần thừa 2.500.000 cộng
    # vào chứng từ điều chỉnh (nợ của phần tăng đúng bấy nhiêu).
    assert sorted(l["thanh_tien"] for l in thu_hoi) == [500_000, 2_000_000]
    assert all("Thu hồi" in (l["dien_giai"] or "") and l["goc_line_id"] for l in thu_hoi)
    assert dc["amount_vnd"] == -8_250_000 + 2_500_000
    with SessionLocal() as db:
        repo = AccountingRepository(db)
        phan = {x["order_id"]: x for x in receivable_rows(repo, customer_id=kh)}[oid]
        assert phan["amount"] == 16_500_000 - 8_250_000 + 2_500_000
        # Khách đã trả đủ 16.500.000 và đã nhận 5.000.000 CK/kê: tiền chờ trả lại = 16.500.000 − 10.750.000.
        assert tien_cua_don(repo, [oid])[0]["con_lai"] == 5_750_000
        # Không sửa phiếu chi cũ.
        assert sorted(int(d.amount_vnd) for d in db.query(PhieuChiCkKe).filter_by(
            sales_invoice_id=hd["id"]).all()) == [1_000_000, 4_000_000]
    # Không còn khoản nào chờ chi; nhật ký của gốc ghi khoản bù trừ.
    assert [x for x in _cho(client, h) if x["sales_invoice_id"] == hd["id"]] == []
    lich_su = _chi_tiet(client, h, hd["id"])["lich_su"]
    bu = [x for x in lich_su if x["action"] == "bu_tru_ck_ke_dieu_chinh"]
    assert len(bu) == 1 and "2.500.000" in bu[0]["detail"]
    # Điều chỉnh tiếp không thu hồi hai lần phần đã thu hồi: trả nốt 50 cái, số chi phải về 0, thừa thêm 500.000 + 2.000.000.
    r = _dieu_chinh(client, h, [{"goc_line_id": hd["lines"][0]["id"], "qty": -50}])
    assert r.status_code == 201, r.text
    assert sorted(l["thanh_tien"] for l in r.json()["lines"] if l["kind"] == "khac") == [500_000, 2_000_000]


def test_danh_sach_tra_con_no_that(client):
    h = _admin(client)
    kh = _khach("DS1")
    a, (la,) = _don(kh, "DS1A", [(10, 1000, 10)])
    b, (lb,) = _don(kh, "DS1B", [(4, 2000, 0)])
    ta, tb = giao_het(a), giao_het(b)
    hd = ghi_chung_tu(client, h, kh, [(a, la, ta, None)], so="DS-101").json()
    khac = ghi_chung_tu(client, h, kh, [(b, lb, tb, None)], so="DS-102").json()
    assert _thu(client, h, hd["id"], 400).status_code == 201
    huy = client.post(f"/api/hoa-don-ban/{khac['id']}/huy", json={"reason": "Nhầm"}, headers=h)
    assert huy.status_code == 200, huy.text

    ds = client.get("/api/hoa-don-ban/", params={"customer_id": kh}, headers=h).json()["items"]
    theo = {i["id"]: i for i in ds}
    assert (theo[hd["id"]]["received_amount"], theo[hd["id"]]["remaining_amount"]) == (400, 700)
    assert (theo[khac["id"]]["received_amount"], theo[khac["id"]]["remaining_amount"]) == (0, 0)
    # Chứng từ bị thay thế cũng về 0.
    moi = _thay_the(client, h, [hd["id"]], [(a, la, ta, 10)], so="DS-103").json()
    theo = {i["id"]: i for i in client.get("/api/hoa-don-ban/", params={"customer_id": kh}, headers=h).json()["items"]}
    assert theo[hd["id"]]["remaining_amount"] == 0 and theo[hd["id"]]["status"] == "replaced"
    assert (theo[moi["id"]]["received_amount"], theo[moi["id"]]["remaining_amount"]) == (400, 700)


def test_dong_co_luot_ma(client):
    h = _admin(client)
    kh = _khach("LM1")
    a, (la,) = _don(kh, "LM1A", [(10, 1000, 0)])
    ta = giao_het(a)
    cho = client.get("/api/hoa-don-ban/luot-chua-ghi", params={"customer_id": kh}, headers=h).json()
    ma = cho[0]["ma"]
    assert ma and not ma.startswith("#")
    hd = ghi_chung_tu(client, h, kh, [(a, la, ta, 4)], so="LM-101").json()
    assert [l["luot_ma"] for l in hd["lines"]] == [ma]
    assert [l["luot_ma"] for l in _chi_tiet(client, h, hd["id"])["lines"]] == [ma]
    # Dòng khác không thuộc lượt nào.
    khac = {"kind": "khac", "order_id": a, "dien_giai": "Cước", "tien_truoc_thue": 10, "vat_pct": 0}
    r = ghi_chung_tu(client, h, kh, [], so="LM-102", dong_khac=[khac])
    assert r.status_code == 201, r.text
    assert [l["luot_ma"] for l in r.json()["lines"]] == [None]


def test_chi_tiet_tra_lien_ket_thay_the(client):
    h = _admin(client)
    kh = _khach("LK1")
    a, (la,) = _don(kh, "LK1A", [(10, 1000, 0)])
    b, (lb,) = _don(kh, "LK1B", [(4, 2000, 0)])
    ta, tb = giao_het(a), giao_het(b)
    g1 = ghi_chung_tu(client, h, kh, [(a, la, ta, None)], so="LK-101").json()
    g2 = ghi_chung_tu(client, h, kh, [(b, lb, tb, None)], so="LK-102").json()
    khong_so = ghi_chung_tu(client, h, kh, [], dong_khac=[
        {"kind": "khac", "order_id": a, "dien_giai": "Cước", "tien_truoc_thue": 10, "vat_pct": 0}]).json()
    # Chưa thay thế: không liên kết nào, chứng từ không số ghi "Không số" ở chỗ cần.
    ct = _chi_tiet(client, h, g1["id"])
    assert ct["thay_boi"] is None and ct["thay_cho"] == [] and ct["dieu_chinh"] == [] and ct["dieu_chinh_cho"] == []

    moi = _thay_the(client, h, [g1["id"], g2["id"]], [(a, la, ta, 10), (b, lb, tb, 4)], so="LK-103").json()
    # Chứng từ thay thế thấy hai gốc nó thay; mỗi gốc thấy chứng từ thay mình.
    ct_moi = _chi_tiet(client, h, moi["id"])
    assert sorted((x["id"], x["so"]) for x in ct_moi["thay_cho"]) == sorted(
        [(g1["id"], "1C26TSV LK-101"), (g2["id"], "1C26TSV LK-102")])
    assert ct_moi["thay_boi"] is None
    for g in (g1, g2):
        ct = _chi_tiet(client, h, g["id"])
        assert ct["thay_boi"] == {"id": moi["id"], "ma": moi["ma"], "so": "1C26TTT LK-103",
                                  "ngay_chung_tu": hom_nay().isoformat()}
        assert ct["thay_cho"] == []
    assert _chi_tiet(client, h, khong_so["id"])["thay_boi"] is None
    # Danh sách không mang liên kết.
    ds = client.get("/api/hoa-don-ban/", params={"customer_id": kh}, headers=h).json()["items"]
    assert all(i["thay_cho"] == [] and i["thay_boi"] is None for i in ds)


def test_chi_tiet_tra_lien_ket_dieu_chinh(client):
    h = _admin(client)
    kh = _khach("LK2")
    a, (la,) = _don(kh, "LK2A", [(10, 1_000_000, 0)])
    ta = giao_het(a)
    goc = ghi_chung_tu(client, h, kh, [(a, la, ta, None)], so="LK-201").json()
    dong_goc = goc["lines"][0]["id"]
    dc1 = _dieu_chinh(client, h, [{"goc_line_id": dong_goc, "qty": -2}]).json()
    dc2 = _dieu_chinh(client, h, [{"goc_line_id": dong_goc, "tien_truoc_thue": -100_000}],
                      invoice_symbol="1C26TDC", invoice_number="LK-202").json()
    ct = _chi_tiet(client, h, goc["id"])
    assert [(x["id"], x["so"], x["status"], x["tong"]) for x in ct["dieu_chinh"]] == [
        (dc1["id"], "Không số", "issued", -200_000), (dc2["id"], "1C26TDC LK-202", "issued", -100_000)]
    assert ct["dieu_chinh_cho"] == []
    # Chứng từ điều chỉnh thấy gốc nó điều chỉnh, không có điều chỉnh con.
    ct_dc = _chi_tiet(client, h, dc2["id"])
    assert ct_dc["dieu_chinh_cho"] == [
        {"id": goc["id"], "ma": goc["ma"], "so": "1C26TSV LK-201", "ngay_chung_tu": goc["ngay_chung_tu"]}]
    assert ct_dc["dieu_chinh"] == []
    # Điều chỉnh đã huỷ vẫn nằm trong danh sách với trạng thái huỷ.
    assert client.post(f"/api/hoa-don-ban/{dc1['id']}/huy", json={"reason": "Nhầm"}, headers=h).status_code == 200
    ct = _chi_tiet(client, h, goc["id"])
    assert {x["id"]: x["status"] for x in ct["dieu_chinh"]} == {dc1["id"]: "cancelled", dc2["id"]: "issued"}
