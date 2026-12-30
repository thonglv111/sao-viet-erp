"""Hai phiếu của CÙNG một yêu cầu kho ghi sổ cùng lúc (26/12/2026): mọi đường ghi `sl_da_ung` phải KHOÁ
yêu cầu rồi đọc SỐ MỚI, không thì mất một lần cộng và vượt trần mà không ai chặn.

Cùng cách dựng với `test_kho_khoa_lo`: nạp yêu cầu vào phiên làm việc (số cũ), cho phiên KHÁC đổi số rồi
mới ghi. Khoá thật kiểm bằng câu SQL biên dịch cho Postgres.
"""
from __future__ import annotations

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError

from app.db import SessionLocal
from app.models.stock_lot import StockLot
from app.models.stock_request import StockRequest, StockRequestLine
from app.repositories.stock_lot_repo import StockLotRepository
from app.repositories.stock_request_repo import StockRequestRepository
from app.services.stock_voucher_service import StockVoucherError, StockVoucherService

from tests.test_dieu_chuyen_hai_buoc import _chuan_bi, _chuyen, bat_co  # noqa: F401
from tests.test_kho_de_nghi import _approved_request, _login, _setup
from tests.test_kho_khoa_lo import _nguoi, _phieu_xuat_5_tu_lo_10, get_service
from tests.test_kho_nhap_tay import _file, _ghi_dong, _giay, _gui, _moc, _vat_tu
from tests.test_xuat_kho_am import tat_am  # noqa: F401


def test_cau_khoa_yeu_cau_la_for_update_theo_thu_tu_id():
    cau = str(StockRequestRepository.cau_khoa([3, 1]).compile(dialect=postgresql.dialect()))
    assert cau.rstrip().endswith("FOR UPDATE")
    assert "ORDER BY stock_requests.id" in cau


def _phien_khac_ung(line_id: int, da_ung: float) -> None:
    with SessionLocal() as khac:
        khac.get(StockRequestLine, line_id).sl_da_ung = da_ung
        khac.commit()


def _da_ung(line_id: int) -> float:
    with SessionLocal() as db:
        return float(db.get(StockRequestLine, line_id).sl_da_ung)


def _nap_san(db, request_id: int) -> StockRequest:
    """Giữ tham chiếu: yêu cầu và dòng nằm sẵn trong phiên với số CŨ."""
    req = db.get(StockRequest, request_id)
    assert [float(ln.sl_da_ung) for ln in req.lines]
    return req


def _phieu_nhap(client, *, yeu_cau: float, phieu: float):
    kho_id, mat = _setup(client)
    req = _approved_request(client, kho_id=kho_id, loai="NHAP", mat_id=mat, qty=yeu_cau, gia=1_000)
    line_id = req["lines"][0]["id"]
    r = client.post("/api/kho/phieu", headers=_login(client, "t_thukho"), json={
        "request_id": req["id"], "kho_id": kho_id,
        "lines": [{"request_line_id": line_id, "so_luong": phieu, "ly_do": "Giao đợt sau"}]})
    assert r.status_code == 201, r.text
    return req["id"], line_id, r.json()["id"]


def test_ghi_so_cong_tiep_vao_so_da_ung_moi(client, tat_am):
    req_id, line_id, vid = _phieu_nhap(client, yeu_cau=10, phieu=4)
    with SessionLocal() as db:
        cu = _nap_san(db, req_id)
        _phien_khac_ung(line_id, 5)
        get_service(db).post(vid, _nguoi(db))
        assert cu.id == req_id
    assert _da_ung(line_id) == 9


def test_ghi_so_vuot_tran_sau_khi_cho_thi_chan(client, tat_am):
    req_id, line_id, vid = _phieu_nhap(client, yeu_cau=10, phieu=10)
    with SessionLocal() as db:
        cu = _nap_san(db, req_id)
        _phien_khac_ung(line_id, 10)
        with pytest.raises(StockVoucherError, match="Ứng vượt số đã duyệt"):
            get_service(db).post(vid, _nguoi(db))
        assert cu.id == req_id
    assert _da_ung(line_id) == 10


def test_dieu_chinh_xuat_tru_tu_so_da_ung_moi(client, tat_am):
    _mat, _lot, vid = _phieu_xuat_5_tu_lo_10(client)
    r = client.post(f"/api/kho/phieu/{vid}/ghi-so", headers=_login(client, "t_thukho"))
    assert r.status_code == 200, r.text
    dong = r.json()["lines"][0]
    req_id, line_id = r.json()["request_id"], dong["request_line_id"]
    with SessionLocal() as db:
        cu = _nap_san(db, req_id)
        _phien_khac_ung(line_id, 12)
        get_service(db).dieu_chinh_xuat(vid, {dong["id"]: 3}, _nguoi(db))
        assert cu.id == req_id
    assert _da_ung(line_id) == 10


def test_huy_dieu_chuyen_lui_tu_so_da_ung_moi(client, bat_co):
    kho_id, den, mat = _chuan_bi(client)
    dc = _chuyen(client, _login(client, "t_thukho"), kho_id, den, mat).json()
    with SessionLocal() as db:
        dest = db.get(StockRequest, dc["yeu_cau_id"])
        src = db.get(StockRequest, get_service(db).vouchers.get(dest.xuat_voucher_id).request_id)
        line_id, src_id = src.lines[0].id, src.id
    assert _da_ung(line_id) == 40
    with SessionLocal() as db:
        cu = _nap_san(db, src_id)
        _phien_khac_ung(line_id, 50)
        get_service(db).huy_dieu_chuyen(dc["yeu_cau_id"], "Chuyển nhầm", _nguoi(db))
        assert cu.id == src_id
    assert _da_ung(line_id) == 10


def _ghi_lai_thu_tu(monkeypatch) -> list[tuple[str, list[int]]]:
    goi: list[tuple[str, list[int]]] = []
    for lop, ten in ((StockRequestRepository, "yeu_cau"), (StockLotRepository, "lo")):
        that = lop.khoa_nhieu

        def ghi(self, ids, _that=that, _ten=ten):
            ids = list(ids)
            goi.append((_ten, sorted({int(i) for i in ids if i})))
            return _that(self, ids)

        monkeypatch.setattr(lop, "khoa_nhieu", ghi)
    return goi


def test_ghi_so_khoa_yeu_cau_truoc_lo(client, tat_am, monkeypatch):
    _mat, lot_id, vid = _phieu_xuat_5_tu_lo_10(client)
    goi = _ghi_lai_thu_tu(monkeypatch)
    r = client.post(f"/api/kho/phieu/{vid}/ghi-so", headers=_login(client, "t_thukho"))
    assert r.status_code == 200, r.text
    assert [t for t, _ in goi][:2] == ["yeu_cau", "lo"]


def test_dieu_chuyen_chi_khoa_lo_kho_nguon_mot_dot(client, bat_co, monkeypatch):
    """Kho đích chỉ TẠO lô mới nên hai phiếu chuyển ngược chiều không giữ chéo lô của nhau."""
    kho_id, den, mat = _chuan_bi(client)
    with SessionLocal() as db:
        nguon = {lo.id for lo in db.query(StockLot).filter(StockLot.kho_id == kho_id)}
    goi = _ghi_lai_thu_tu(monkeypatch)
    r = _chuyen(client, _login(client, "t_thukho"), kho_id, den, mat)
    assert r.status_code == 201, r.text
    assert {i for t, ids in goi if t == "lo" for i in ids} <= nguon


def test_nhap_tay_nhieu_dong_khoa_lo_mot_dot(client, monkeypatch):
    kho_id, h = _moc(client)
    _giay()
    _vat_tu(ma="KEO")
    wb = _file(client, kho_id, h)
    ws = wb["Tồn kho"]
    _ghi_dong(ws, 2, **{"Mã hàng": "COUCHE150", "Khổ rộng": 790, "Khổ dài": 1090, "ĐVT": "tờ",
                        "Số lượng": 100, "Đơn giá": 3000})
    _ghi_dong(ws, 3, **{"Mã hàng": "KEO", "ĐVT": "kg", "Số lượng": 18, "Đơn giá": 185000})
    assert _gui(client, kho_id, h, wb, "commit").json()["da_ghi"]
    with SessionLocal() as db:
        lo = {x.id for x in db.query(StockLot)}
    wb = _file(client, kho_id, h, "xuat-excel")
    ws = wb["Tồn kho"]
    for r in (2, 3):
        _ghi_dong(ws, r, **{"Số lượng": 5})
    goi = _ghi_lai_thu_tu(monkeypatch)
    assert _gui(client, kho_id, h, wb, "commit").json()["da_ghi"]
    assert [ids for t, ids in goi if t == "lo"][0] == sorted(lo)


class _LoiPostgres(Exception):
    def __init__(self, pgcode: str):
        super().__init__(pgcode)
        self.pgcode = pgcode


@pytest.mark.parametrize("pgcode", ["40P01", "40001"])
def test_postgres_huy_mot_ben_thi_bao_bam_lai(client, tat_am, monkeypatch, pgcode):
    _mat, _lot, vid = _phieu_xuat_5_tu_lo_10(client)
    tk = _login(client, "t_thukho")

    def post(*a, **k):
        raise OperationalError("UPDATE stock_lot", {}, _LoiPostgres(pgcode))

    monkeypatch.setattr(StockVoucherService, "post", post)
    r = client.post(f"/api/kho/phieu/{vid}/ghi-so", headers=tk)
    assert r.status_code == 423, r.text
    assert r.json()["detail"] == "Có người đang ghi cùng lúc nên thao tác vừa rồi chưa được lưu. Bấm lại."


def test_loi_csdl_khac_van_la_500(client, tat_am, monkeypatch):
    _mat, _lot, vid = _phieu_xuat_5_tu_lo_10(client)
    tk = _login(client, "t_thukho")

    def post(*a, **k):
        raise OperationalError("SELECT 1", {}, _LoiPostgres("08006"))

    monkeypatch.setattr(StockVoucherService, "post", post)
    with pytest.raises(OperationalError):
        client.post(f"/api/kho/phieu/{vid}/ghi-so", headers=tk)
