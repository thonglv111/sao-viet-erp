"""Một việc của kho chỉ ra MỘT dòng ở Hộp thư cho mỗi người (27/12).

Phiếu giao hàng đi qua yêu cầu kho, nên cả hai bên đều muốn báo: người lập phiếu (dòng "Giao hàng")
và người tạo yêu cầu (dòng "Yêu cầu …"). Cùng một người thì giữ dòng của phiếu giao; hai người khác
nhau thì mỗi người một dòng."""
from __future__ import annotations

import json

import pytest

from app.db import SessionLocal
from app.models.role import SCOPE_OWN
from app.models.stock_request import StockRequest
from app.models.user import User
from app.security import create_access_token
from tests.phieu_giao_hang.test_g2_lap_xac_nhan import _don, _khach, h  # noqa: F401 — `h` là fixture
from tests.phieu_giao_hang.test_g3_kho import (
    _dong_yc, _ghi_so, _gui, _kho_huy, _lap_phieu_kho, _nhap_tra, _tra, _xuat, _yc,
)
from tests.thong_bao_helpers import tao_nguoi


def _dong_nhac(client, headers, *ma: str) -> list[str]:
    """Các dòng Hộp thư nói tới một trong các mã này."""
    r = client.get("/api/hop-thu", headers=headers)
    assert r.status_code == 200, r.text
    chu = [json.dumps(d, ensure_ascii=False) for d in r.json()["items"]]
    return [c for c in chu if any(m in c for m in ma)]


def _doi_nguoi_tao(yc_id: int) -> dict:
    """Người gửi kho khác người lập phiếu giao."""
    uid = tao_nguoi("tin_nguoi_gui_kho", {m: dict(can_read=True, scope=SCOPE_OWN)
                                          for m in ("kho", "phieu_giao_hang")})
    with SessionLocal() as db:
        db.get(StockRequest, yc_id).nguoi_tao_id = uid
        db.commit()
    return {"Authorization": f"Bearer {create_access_token(str(uid))}"}


def _huy(client, h, p: dict, cach: str, loai: str) -> None:
    if cach == "huy_de_nghi":
        _kho_huy(client, h, p, loai)
        return
    if loai == "XUAT":
        vid = _lap_phieu_kho(client, h, p, (_dong_yc(p, p["dong"][0]["order_id"]), 10, None))
    else:
        vid = _nhap_tra(client, h, p, p["dong"][0]["order_id"], 10)
    r = client.post(f"/api/kho/phieu/{vid}/huy", headers=h, json={"ly_do": "Het hang"})
    assert r.status_code == 200, r.text


def _phieu(client, h, loai: str):
    kh = _khach()
    a, (la,) = _don(kh, ton=20)
    p = _gui(client, h, kh, (a, la, 10))
    if loai == "NHAP":
        _xuat(client, h, p, (a, 10))
        assert _tra(client, h, p, a, 10).status_code == 200
    return p, a


@pytest.mark.parametrize("loai", ["XUAT", "NHAP"])
@pytest.mark.parametrize("cach", ["huy_de_nghi", "huy_phieu_nhap"])
def test_kho_huy_nguoi_lap_cung_la_nguoi_gui_chi_mot_dong(client, h, cach, loai):
    p, _ = _phieu(client, h, loai)
    ma_yc = _yc(p, loai).ma
    _huy(client, h, p, cach, loai)
    # Dòng nào nói về yêu cầu vừa hủy đều mang mã của nó (dòng phụ).
    dong = _dong_nhac(client, h, ma_yc)
    assert len(dong) == 1, dong
    assert p["ma"] in dong[0] and "Het hang" in dong[0]
    # Danh sách cắt đuôi tiêu đề: số phiếu và việc xảy ra phải đọc trọn, phần kho nằm ở dòng phụ.
    d = json.loads(dong[0])
    if loai == "NHAP":
        tieu_de, phu = f"Kho không nhận hàng trả của phiếu {p['ma']}", f"Kho hủy đề nghị nhập {ma_yc}."
    else:
        tieu_de, phu = f"Phiếu giao hàng {p['ma']} đã hủy", f"Kho hủy đề nghị xuất {ma_yc}."
    assert d["title"] == tieu_de and len(tieu_de) <= 48
    assert d["sub"].startswith(f"{phu} Lý do: ") and "Het hang" in d["sub"]


@pytest.mark.parametrize("loai", ["XUAT", "NHAP"])
def test_kho_huy_hai_nguoi_khac_nhau_moi_nguoi_mot_dong(client, h, loai):
    p, _ = _phieu(client, h, loai)
    yc = _yc(p, loai)
    h_gui = _doi_nguoi_tao(yc.id)
    _huy(client, h, p, "huy_de_nghi", loai)
    assert len(_dong_nhac(client, h_gui, yc.ma, p["ma"])) == 1
    with SessionLocal() as db:
        assert db.query(User).filter_by(username="tin_nguoi_gui_kho").count() == 1
    # NHẬP: tin không nhận hàng trả đi tới người xin trả, người lập không có dòng nào về nó.
    cua_lap = [d for d in _dong_nhac(client, h, p["ma"], yc.ma) if "Het hang" in d]
    assert len(cua_lap) == (1 if loai == "XUAT" else 0), cua_lap


def _cau(client, headers, ma: str) -> list[tuple[str, str]]:
    return [(d["title"], d["sub"]) for d in (json.loads(c) for c in _dong_nhac(client, headers, ma))]


def test_cap_mot_phan_roi_hoan_tat_chi_con_mot_dong(client, h):
    p, a = _phieu(client, h, "XUAT")
    ma_yc = _yc(p).ma
    _xuat(client, h, p, (a, 6))
    phu = f"Đề nghị xuất {ma_yc}"
    assert _cau(client, h, ma_yc) == [(f"Phiếu giao hàng {p['ma']} đã xuất một phần", phu)]
    _xuat(client, h, p, (a, 4))
    assert _cau(client, h, ma_yc) == [(f"Phiếu giao hàng {p['ma']} đã xuất đủ", phu)]


def test_cap_mot_phan_roi_kho_huy_chi_con_mot_dong(client, h):
    p, a = _phieu(client, h, "XUAT")
    ma_yc = _yc(p).ma
    _xuat(client, h, p, (a, 6))
    _kho_huy(client, h, p)
    assert _cau(client, h, ma_yc) == [(f"Phiếu giao hàng {p['ma']} chốt số đã xuất",
                                       f"Kho hủy phần còn lại của {ma_yc}. Lý do: Het hang")]


def test_kho_nhan_hang_tra_noi_so_phieu_o_tieu_de(client, h):
    p, a = _phieu(client, h, "NHAP")
    ma_yc = _yc(p, "NHAP").ma
    _ghi_so(client, h, _nhap_tra(client, h, p, a, 10))
    assert _cau(client, h, ma_yc) == [(f"Phiếu giao hàng {p['ma']} đã nhập hàng trả", f"Đề nghị nhập {ma_yc}")]


@pytest.mark.parametrize("nguoi_nhan", ["nguoi_lap", "nguoi_gui_khac"])
def test_qua_bon_nac_chi_mot_dong_va_bam_mo_dung_phieu(client, h, nguoi_nhan):
    p, a = _phieu(client, h, "XUAT")
    yc = _yc(p)
    xem = h if nguoi_nhan == "nguoi_lap" else _doi_nguoi_tao(yc.id)
    dich = {"kenh": "phieu_giao_hang", "params": {"openPhieuGiaoId": p["id"]}}

    def kiem(viec: str) -> None:
        dong = [json.loads(c) for c in _dong_nhac(client, xem, yc.ma)]
        assert [(d["title"], d["sub"], d["target"]) for d in dong] == [
            (f"Phiếu giao hàng {p['ma']} {viec}", f"Đề nghị xuất {yc.ma}", dich)]

    for duong, viec in (("tiep-nhan", "kho đã tiếp nhận"), ("chuan-bi", "kho đang soạn hàng")):
        r = client.post(f"/api/kho/de-nghi/{yc.id}/{duong}", headers=h)
        assert r.status_code == 200, r.text
        kiem(viec)
    _xuat(client, h, p, (a, 6))
    kiem("đã xuất một phần")
    _xuat(client, h, p, (a, 4))
    kiem("đã xuất đủ")


def test_tiep_nhan_roi_kho_huy_dong_tien_do_rung(client, h):
    p, _ = _phieu(client, h, "XUAT")
    yc = _yc(p)
    assert client.post(f"/api/kho/de-nghi/{yc.id}/tiep-nhan", headers=h).status_code == 200
    _kho_huy(client, h, p)
    assert _cau(client, h, yc.ma) == [(f"Phiếu giao hàng {p['ma']} đã hủy",
                                       f"Kho hủy đề nghị xuất {yc.ma}. Lý do: Het hang")]
