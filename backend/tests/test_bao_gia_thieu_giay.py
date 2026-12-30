"""Báo giá in ấn có sản phẩm chưa có tiền giấy: nhắc trên báo giá và bắt phải duyệt, không chặn lập.

Luật "có giấy" là của engine tính giá (giấy cấp sản phẩm phải ra đơn giá hoặc công thức).
"""
from __future__ import annotations

import copy
from datetime import date, timedelta

import pytest

from app.db import SessionLocal
from app.models.phieu_tinh_gia import PhieuThanhPhan, PhieuTinhGia
from app.models.quotation import Quote
from app.models.vat_lieu_kho import GiayNguyen
from app.services.duyet.loai.bao_gia import BaoGia
from tests.che_do_cu import che_do_ha_phuong  # noqa: F401
from tests.khach_phieu_fixtures import khach_mac_dinh
from tests.test_quotation_approval import _h, _token

KHOA = "thieu_giay"


def _giay(ma: str, *, don_gia: float = 1000, cong_thuc: str | None = None) -> int:
    with SessionLocal() as db:
        g = GiayNguyen(ma=ma, ten=f"Giấy {ma}", don_gia=don_gia, cong_thuc_gia=cong_thuc)
        db.add(g)
        db.commit()
        return g.id


def _phieu(*san_pham: dict) -> int:
    """Mỗi phần tử: ten, giay_id, song_id. Giá vốn mỗi sản phẩm 1.000.000."""
    with SessionLocal() as db:
        n = db.query(PhieuTinhGia).count() + 1
        p = PhieuTinhGia(customer_id=khach_mac_dinh(db), ma=f"PTG-TG-{n:04d}", ten_san_pham="SP", so_luong=1000,
                         tong_gia_von=1_000_000 * len(san_pham), gia_von_don=0, ktv="KTV")
        db.add(p)
        db.flush()
        for i, sp in enumerate(san_pham):
            db.add(PhieuThanhPhan(phieu_id=p.id, thu_tu=i, so_luong=1000, gia_von_tp=1_000_000,
                                  loai_thanh_phan="to_roi", **sp))
        db.commit()
        return p.id


def _lap(client, h, phieu_id: int) -> dict:
    r = client.post("/api/quotations", headers=h, json={"phieu_tinh_gia_id": phieu_id})
    assert r.status_code == 201, r.text
    return client.get(f"/api/quotations/{r.json()['id']}", headers=h).json()


def _doc(client, h, q) -> dict:
    return client.get(f"/api/quotations/{q['id']}", headers=h).json()


def _ly_do(d: dict) -> list[str]:
    return [e["label"] for e in d["exceptions"] if e["key"] == KHOA]


def _gia_tri(q) -> dict:
    with SessionLocal() as db:
        return BaoGia().doc(db, db.get(Quote, q["id"])).gia_tri


def _chuyen(client, h, q, to: str):
    return client.post(f"/api/quotations/{q['id']}/transition", json={"to_status": to}, headers=h)


def _bo_giay(phieu_id: int) -> None:
    with SessionLocal() as db:
        for tp in db.query(PhieuThanhPhan).filter_by(phieu_id=phieu_id):
            tp.giay_id = None
        db.commit()


def test_thieu_giay_neu_dung_ten_san_pham_va_bat_duyet(client):
    h = _h(_token(client))
    q = _lap(client, h, _phieu({"ten": "Hộp A", "giay_id": _giay("G1")}, {"ten": "Hộp B"}, {"ten": "Hộp C"}))
    assert _ly_do(q) == ["Giá vốn chưa có tiền giấy: Hộp B, Hộp C"]
    assert q["exception_required"] is True and q["exception_status"] == "pending"
    assert _chuyen(client, h, q, "sent").status_code == 422
    assert _gia_tri(q)["thieu_giay"] is True and _gia_tri(q)["dac_thu"] is True


def test_du_giay_thi_khong_co_ly_do(client):
    h = _h(_token(client))
    q = _lap(client, h, _phieu({"ten": "Hộp A", "giay_id": _giay("G1")}))
    assert _ly_do(q) == [] and q["exception_required"] is False
    assert _gia_tri(q)["thieu_giay"] is False


@pytest.mark.parametrize("don_gia, cong_thuc, thieu", [
    (0, None, True),               # chọn giấy nhưng danh mục chưa có giá lẫn công thức: engine không tính
    (0, "to_nguyen * 500", False),  # chỉ có công thức: engine vẫn tính
    (1000, None, False),
])
def test_theo_dung_luat_giay_cua_engine(client, don_gia, cong_thuc, thieu):
    h = _h(_token(client))
    q = _lap(client, h, _phieu({"ten": "Hộp", "giay_id": _giay("G1", don_gia=don_gia, cong_thuc=cong_thuc)}))
    assert bool(_ly_do(q)) is thieu


def test_chi_co_giay_song_van_la_thieu_giay(client):
    h = _h(_token(client))
    q = _lap(client, h, _phieu({"ten": "Thùng", "song_id": _giay("S1")}))
    assert _ly_do(q) == ["Giá vốn chưa có tiền giấy: Thùng"]


def _than(giay_id: int | None) -> dict:
    return {"customer_id": None, "ten_san_pham": "SP", "so_luong": 1000,
            "thanh_phans": [{"ten": "Hộp A", "so_luong": 1000, "dai_thanh_pham": 20, "rong_thanh_pham": 10,
                             "kho_nguyen_dai": 790, "kho_nguyen_rong": 1090, "giay_id": giay_id,
                             "phi_giao_hang": 500000}]}


def _phieu_api(client, h, giay_id: int | None) -> dict:
    with SessionLocal() as db:
        kh = khach_mac_dinh(db)
        db.commit()
    r = client.post("/api/phieu-tinh-gia", headers=h, json=_than(giay_id) | {"customer_id": kh})
    assert r.status_code == 201, r.text
    return r.json()


def _luu_phieu(client, h, phieu: dict, giay_id: int | None) -> None:
    """Lưu lại phiếu qua API thật: đổi giấy của sản phẩm, máy tính lại và đồng bộ báo giá nháp."""
    than = _than(giay_id) | {"customer_id": phieu["customer_id"]}
    than["thanh_phans"][0]["id"] = phieu["thanh_phans"][0]["id"]
    r = client.put(f"/api/phieu-tinh-gia/{phieu['id']}", headers=h, json=than)
    assert r.status_code == 200, r.text


def test_luu_phieu_co_giay_thi_bao_gia_nhap_tu_het_ly_do(client):
    h = _h(_token(client))
    gid = _giay("G1")
    p = _phieu_api(client, h, None)
    q = _lap(client, h, p["id"])
    assert _ly_do(q)
    _luu_phieu(client, h, p, gid)
    d = _doc(client, h, q)
    assert _ly_do(d) == [] and d["exception_required"] is False
    _luu_phieu(client, h, p, None)
    assert _ly_do(_doc(client, h, q))


@pytest.mark.parametrize("luc_lap, sau_do, con_ly_do", [(None, "co", True), ("co", None, False)])
def test_cho_duyet_thi_ly_do_theo_so_da_chup_khong_theo_phieu(client, luc_lap, sau_do, con_ly_do):
    h = _h(_token(client))
    gid = _giay("G1")
    p = _phieu_api(client, h, gid if luc_lap else None)
    q = _lap(client, h, p["id"])
    assert _chuyen(client, h, q, "pending_approval").status_code == 200
    _luu_phieu(client, h, p, gid if sau_do else None)
    assert bool(_ly_do(_doc(client, h, q))) is con_ly_do
    assert _gia_tri(q)["thieu_giay"] is con_ly_do


def test_gia_giay_khai_sau_ma_phieu_chua_luu_lai_thi_van_thieu(client):
    """Giá vốn của phiếu tính lúc giấy chưa có giá: khai giá sau đó không làm giá vốn đủ lên."""
    h = _h(_token(client))
    gid = _giay("G0", don_gia=0)
    p = _phieu_api(client, h, gid)
    with SessionLocal() as db:
        db.get(GiayNguyen, gid).don_gia = 5000
        db.commit()
    assert _ly_do(_lap(client, h, p["id"]))


def _tra_loi(client, h, q, quyet: str) -> None:
    assert _chuyen(client, h, q, "pending_approval").status_code == 200
    r = client.post(f"/api/quotations/{q['id']}/approval", headers=h, json={"decision": quyet, "note": "y kien"})
    assert r.status_code == 200, r.text


def test_cap_nhat_theo_phieu_co_giay_thi_phien_ban_moi_het_ly_do(client):
    h = _h(_token(client))
    gid = _giay("G1")
    p = _phieu_api(client, h, None)
    q = _lap(client, h, p["id"])
    _tra_loi(client, h, q, "approved")
    _luu_phieu(client, h, p, gid)
    assert _ly_do(_doc(client, h, q))
    r = client.post(f"/api/quotations/resync-from-ptg/{p['id']}", headers=h)
    assert r.status_code == 200, r.text
    d = _doc(client, h, q)
    assert d["status"] == "draft" and _ly_do(d) == []


def test_phien_ban_moi_chep_tu_ban_cu_giu_co(client):
    h = _h(_token(client))
    q = _lap(client, h, _phieu({"ten": "Hộp A"}))
    _tra_loi(client, h, q, "rejected")
    r = client.post(f"/api/quotations/{q['id']}/requote", headers=h, json={"change_reason": "giá mới"})
    assert r.status_code == 201, r.text
    d = _doc(client, h, q)
    assert d["status"] == "draft" and _ly_do(d) == ["Giá vốn chưa có tiền giấy: Hộp A"]


def test_migration_dien_co_cho_nhap_va_cho_duyet_con_khop(client):
    from app.db_migrations import MIGRATIONS
    from app.models.quotation import QuoteItem, QuoteVersion

    h = _h(_token(client))
    bg = {ten: _lap(client, h, _phieu({"ten": ten})) for ten in ("nhap", "cho", "lech", "gui", "du")}
    with SessionLocal() as db:
        du = db.get(Quote, bg["du"]["id"])
        gid = _giay("G9")
        db.query(PhieuThanhPhan).filter_by(phieu_id=du.phieu_tinh_gia_id).one().giay_id = gid
        for ten, trang_thai in (("cho", "pending_approval"), ("lech", "pending_approval"), ("gui", "sent")):
            db.get(Quote, bg[ten]["id"]).status = trang_thai
        lech = db.get(Quote, bg["lech"]["id"])
        db.query(PhieuThanhPhan).filter_by(phieu_id=lech.phieu_tinh_gia_id).one().gia_von_tp = 2_000_000
        db.query(QuoteItem).update({QuoteItem.thieu_giay: False})
        db.commit()
    chay = dict(MIGRATIONS)["0550_bao_gia_co_thieu_giay"]
    for _ in range(2):
        with SessionLocal() as db:
            chay(db)
    with SessionLocal() as db:
        co = {ten: db.get(QuoteVersion, db.get(Quote, q["id"]).current_version_id).items[0].thieu_giay
              for ten, q in bg.items()}
    assert co == {"nhap": True, "cho": True, "lech": False, "gui": False, "du": False}


def test_nguoi_khong_xem_gia_von_van_thay_ly_do(client):
    from app.routers import quotations

    h = _h(_token(client))
    q = _lap(client, h, _phieu({"ten": "Hộp A"}))
    with SessionLocal() as db:
        from app.repositories.audit_repo import AuditLogRepository
        from app.repositories.customer_repo import CustomerRepository
        from app.repositories.quotation_repo import QuotationRepository
        from app.services.quotation_service import QuotationService

        svc = QuotationService(QuotationRepository(db), AuditLogRepository(db), customers=CustomerRepository(db))
        ra = quotations._gate_fields(svc, db.get(Quote, q["id"]), False)
    assert [e["key"] for e in ra["exceptions"]] == [KHOA] and ra["markup_pct"] is None


def test_bao_gia_da_gui_truoc_do_khong_bi_keo_lai(client, che_do_ha_phuong):
    """Báo giá đã qua Nháp mà không hề duyệt vì thiếu giấy: giữ trạng thái và quyền in."""
    h = _h(_token(client))
    pid = _phieu({"ten": "Hộp A", "giay_id": _giay("G1")})
    q = _lap(client, h, pid)
    assert _chuyen(client, h, q, "sent").status_code == 200
    _bo_giay(pid)
    for trang_thai, han in (("sent", 30), ("accepted", 30), ("expired", -1)):
        with SessionLocal() as db:
            bg = db.get(Quote, q["id"])
            bg.status, bg.valid_until = trang_thai, date.today() + timedelta(days=han)
            db.commit()
        d = _doc(client, h, q)
        assert d["status"] == trang_thai and _ly_do(d) == [] and d["exception_required"] is False
        # Hết hạn: in được hay không theo luật cũ (luồng không bắt duyệt thì được).
        assert d["duoc_in"] is True, trang_thai


def test_duyet_roi_ly_do_van_hien_va_van_la_da_duyet(client):
    h = _h(_token(client))
    q = _lap(client, h, _phieu({"ten": "Hộp A"}))
    assert _chuyen(client, h, q, "pending_approval").status_code == 200
    r = client.post(f"/api/quotations/{q['id']}/approval", headers=h, json={"decision": "approved", "note": "giấy khách đưa"})
    assert r.status_code == 200, r.text
    d = _doc(client, h, q)
    assert d["status"] == "approved" and _ly_do(d) and d["exception_status"] == "approved"
    assert d["duoc_in"] is True


def test_ban_duyet_cu_khong_noi_thieu_giay_thi_khong_bao_phu(client):
    from app.services import exception_gate

    exc = {"triggers": [{"key": KHOA, "label": "x"}], "total_gross": 1, "subtotal": 1, "cost": 1}
    cu = {"decision": "approved", "total": 10, "subtotal": 10, "cost": 1, "triggers": ["high_value"]}
    assert exception_gate.approval_status(exc, cu)["status"] == "stale"
    assert exception_gate.approval_status(exc, cu | {"triggers": [KHOA]})["status"] == "approved"


@pytest.mark.parametrize("co_giay, phai", [(True, False), (False, True)])
def test_ha_phuong_thieu_giay_thi_phai_duyet(client, che_do_ha_phuong, co_giay, phai):
    h = _h(_token(client))
    q = _lap(client, h, _phieu({"ten": "Hộp A", "giay_id": _giay("G1") if co_giay else None}))
    assert q["phai_duyet"] is phai
    assert _chuyen(client, h, q, "sent").status_code == (422 if phai else 200)


def test_truong_thieu_giay_khai_cho_quy_trinh_duyet():
    assert [(t.ten, t.kieu) for t in BaoGia.truong if t.ten == KHOA] == [(KHOA, "boolean")]


# --- Cờ theo TIỀN: chọn giấy rồi mà tiền giấy vẫn ra 0đ cũng là thiếu ---
KHO_DU = {"kho_nguyen_dai": 790, "kho_nguyen_rong": 1090}
CT_CAN = "dinh_luong * dai_nguyen * rong_nguyen * to_nguyen * don_gia_giay"


def _giay_day_du(**khai) -> int:
    with SessionLocal() as db:
        g = GiayNguyen(ma=f"T{db.query(GiayNguyen).count()}", ten="Giấy 79x109", kho_dai=1090, kho_rong=790, **khai)
        db.add(g)
        db.commit()
        return g.id


def _phieu_kho(client, h, giay_id: int, **kho) -> dict:
    with SessionLocal() as db:
        kh = khach_mac_dinh(db)
        db.commit()
    tp = {"ten": "Hộp A", "so_luong": 1000, "dai_thanh_pham": 20, "rong_thanh_pham": 10, "giay_id": giay_id,
          "phi_giao_hang": 500000} | kho
    r = client.post("/api/phieu-tinh-gia", headers=h,
                    json={"customer_id": kh, "ten_san_pham": "SP", "so_luong": 1000, "thanh_phans": [tp]})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.parametrize("khai, kho, cau", [
    (dict(don_gia=20000, don_vi_gia="kg", gsm=150), {}, "chưa nhập Dài nguyên, Rộng nguyên, tiền giấy ra 0đ"),
    (dict(don_gia=20000, don_vi_gia="kg", gsm=150, cong_thuc_gia=CT_CAN), {},
     "chưa nhập Dài nguyên, Rộng nguyên, tiền giấy ra 0đ"),
    (dict(don_gia=20000, don_vi_gia="kg"), KHO_DU, "chưa khai định lượng"),
    (dict(don_gia=1000, cong_thuc_gia="don_gia_giay * so_luong / cao_tp"), KHO_DU, "lỗi công thức giấy"),
    (dict(don_gia=0, cong_thuc_gia="don_gia_giay * to_nguyen"), KHO_DU, "giấy chưa khai đơn giá"),
    (dict(don_gia=0), KHO_DU, "giấy chưa khai đơn giá"),
    (dict(don_gia=1000, cong_thuc_gia="to_nguyen * 0"), KHO_DU, "tiền giấy tính ra 0đ"),
])
def test_chon_giay_ma_tien_giay_ra_0_thi_van_thieu_va_phieu_noi_ro_mot_cau(client, khai, kho, cau):
    h = _h(_token(client))
    p = _phieu_kho(client, h, _giay_day_du(**khai), **kho)
    canh_bao = [w for w in p["result"]["warnings"] if "giấy" in w]
    assert len(canh_bao) == 1 and cau in canh_bao[0], canh_bao
    assert p["result"]["meta"]["components"][0]["co_giay"] is False
    q = _lap(client, h, p["id"])
    assert _ly_do(q) == ["Giá vốn chưa có tiền giấy: Hộp A"] and q["exception_required"] is True


def test_nhap_kho_nguyen_xong_thi_het_nhac(client):
    h = _h(_token(client))
    gid = _giay_day_du(don_gia=20000, don_vi_gia="kg", gsm=150)
    p = _phieu_kho(client, h, gid)
    q = _lap(client, h, p["id"])
    assert _ly_do(q)
    tp = p["thanh_phans"][0]
    than = {"customer_id": p["customer_id"], "ten_san_pham": "SP", "so_luong": 1000,
            "thanh_phans": [{"id": tp["id"], "ten": "Hộp A", "so_luong": 1000, "dai_thanh_pham": 20,
                             "rong_thanh_pham": 10, "giay_id": gid, "phi_giao_hang": 500000} | KHO_DU]}
    r = client.put(f"/api/phieu-tinh-gia/{p['id']}", headers=h, json=than)
    assert r.status_code == 200, r.text
    d = _doc(client, h, q)
    assert _ly_do(d) == [] and d["exception_required"] is False


def _bo_khoa_co_giay(phieu_id: int) -> None:
    """Phiếu tính từ trước: ảnh chụp kết quả chưa có `co_giay`."""
    with SessionLocal() as db:
        p = db.get(PhieuTinhGia, phieu_id)
        kq = copy.deepcopy(p.result_json)
        for c in kq["meta"]["components"]:
            c.pop("co_giay")
        for g in kq["groups"]:          # và dòng trước 03/10 chưa có `san_pham`
            for r in g["rows"]:
                r.pop("san_pham", None)
        p.result_json = kq
        db.commit()


@pytest.mark.parametrize("kho, thieu", [({}, True), (KHO_DU, False)])
def test_phieu_cu_khong_co_co_giay_thi_suy_tu_dong_tien_giay_da_luu(client, kho, thieu):
    h = _h(_token(client))
    gid = _giay_day_du(don_gia=20000, don_vi_gia="kg", gsm=150)
    p = _phieu_kho(client, h, gid, **kho)
    _bo_khoa_co_giay(p["id"])
    with SessionLocal() as db:  # danh mục đổi sau khi tính: số đã lưu mới là số đúng
        db.get(GiayNguyen, gid).gsm = None if not thieu else 150
        db.commit()
    assert bool(_ly_do(_lap(client, h, p["id"]))) is thieu


@pytest.mark.parametrize("kho, thieu", [({}, True), (KHO_DU, False)])
def test_phieu_chua_co_ket_qua_luu_thi_tinh_thu_tu_kho_va_gia(client, kho, thieu):
    h = _h(_token(client))
    gid = _giay_day_du(don_gia=20000, don_vi_gia="kg", gsm=150)
    q = _lap(client, h, _phieu({"ten": "Hộp A", "giay_id": gid} | kho))
    assert bool(_ly_do(q)) is thieu


def test_migration_0551_dien_co_theo_tien_cho_bao_gia_con_nhap(client):
    from app.db_migrations import MIGRATIONS
    from app.models.quotation import QuoteItem, QuoteVersion

    h = _h(_token(client))
    gid = _giay_day_du(don_gia=20000, don_vi_gia="kg", gsm=150)
    bg = {}
    for ten, kho in (("thieu", {}), ("du", KHO_DU), ("gui", {})):
        bg[ten] = _lap(client, h, _phieu_kho(client, h, gid, **kho)["id"])
    with SessionLocal() as db:
        db.get(Quote, bg["gui"]["id"]).status = "sent"
        db.query(QuoteItem).update({QuoteItem.thieu_giay: False})
        db.commit()
    chay = dict(MIGRATIONS)["0551_bao_gia_co_thieu_giay_theo_tien"]
    for _ in range(2):
        with SessionLocal() as db:
            chay(db)
    with SessionLocal() as db:
        co = {ten: db.get(QuoteVersion, db.get(Quote, q["id"]).current_version_id).items[0].thieu_giay
              for ten, q in bg.items()}
    assert co == {"thieu": True, "du": False, "gui": False}
