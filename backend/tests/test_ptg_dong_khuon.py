"""Phiếu tính giá: một bước có NHIỀU dòng khuôn (có sẵn + làm mới) — 12/12/2026.

Máy chủ chốt: phí khuôn của bước = tổng các dòng làm mới; dòng có sẵn luôn 0đ.
"""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.db_migrations import MIGRATIONS, _migrate_ptg_dong_khuon
from app.models.cong_doan import CongDoan
from app.models.customer import Customer
from app.models.khuon_be import KhuonBe
from app.models.phieu_tinh_gia import PhieuThanhPhamKhuon, PhieuThanhPhan
from app.models.vat_lieu_kho import GiayNguyen, VatTuInAn
from app.services.san_pham_tai_ban_service import (
    cau_hinh_tu_thanh_phan, lay_chi_tiet, lay_chi_tiet_khach_khac,
)


@pytest.fixture
def h(client, seed_credentials) -> dict[str, str]:
    r = client.post("/api/auth/login", json=seed_credentials)
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _nen() -> dict:
    """Giấy + công đoạn ép kim cần hai loại khuôn + hai khách, mỗi khách một khuôn."""
    with SessionLocal() as db:
        giay = GiayNguyen(don_vi_them=["to"], ma="G-KH-1", ten="Couche khuôn", gsm=150,
                          kho_dai=1090, kho_rong=790, don_vi_gia="to", don_gia=2000)
        cd = CongDoan(ma="CD-EP-KH", ten="Ép kim test", nhom="finishing", kieu_bu_hao="khong",
                      requires_tooling=True, tooling_types=["khuon_ep", "khuon_be_noi"])
        a = Customer(code="KH-KHUON-A", name="Khách A")
        b = Customer(code="KH-KHUON-B", name="Khách B")
        db.add_all([giay, cd, a, b])
        db.flush()
        ka = KhuonBe(ma="KB-A1", ten="Khuôn ép logo A", loai="khuon_ep", khach_hang_id=a.id,
                     dai_cm=5.1, rong_cm=9.3)
        kb = KhuonBe(ma="KB-B1", ten="Khuôn của B", loai="khuon_ep", khach_hang_id=b.id)
        ngung = KhuonBe(ma="KB-A2", ten="Khuôn A đã ngừng", loai="khuon_ep", khach_hang_id=a.id,
                        active=False)
        db.add_all([ka, kb, ngung])
        db.flush()
        ids = {"giay": giay.id, "cd": cd.id, "a": a.id, "b": b.id, "ka": ka.id, "kb": kb.id}
        db.commit()
    return ids


def _phieu(n: dict, *, khuons=None, customer: str | None = "a", **buoc) -> dict:
    b = {"ten": "Ép kim", "cong_doan_id": n["cd"], **buoc}
    if khuons is not None:
        b["khuons"] = khuons
    body = {
        "ten_san_pham": "Hộp ép kim", "so_luong": 1000,
        "thanh_phans": [{"ten": "Tờ hộp", "giay_id": n["giay"], "so_con": 2, "thanh_phams": [b]}],
    }
    if customer:
        body["customer_id"] = n[customer]
    return body


def _tao(client, h, body: dict) -> dict:
    r = client.post("/api/phieu-tinh-gia", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _buoc(phieu: dict) -> dict:
    return phieu["thanh_phans"][0]["thanh_phams"][0]


def _dong_tien_khuon(phieu: dict) -> list[dict]:
    return [r for g in phieu["result"]["groups"] for r in g["rows"] if r.get("loai") == "khuon"]


def _moi(chi_phi: float, loai="khuon_ep", **them) -> dict:
    return {"nguon": "lam_moi", "loai": loai, "chi_phi": chi_phi, **them}


def test_nhieu_khuon_cong_thanh_mot_dong_tien(client, h):
    n = _nen()
    khong = _tao(client, h, _phieu(n, khuons=[]))
    p = _tao(client, h, _phieu(n, khuons=[
        _moi(166_000, dai_cm=5.1, rong_cm=9.3), _moi(258_900), _moi(258_900),
        _moi(299_900, loai="khuon_be_noi"),
    ]))
    b = _buoc(p)
    assert b["phi_khuon"] == 983_700 and b["khuon_nguon"] == "lam_moi"
    assert [k["chi_phi"] for k in b["khuons"]] == [166_000, 258_900, 258_900, 299_900]
    assert (b["khuons"][0]["dai_cm"], b["khuons"][0]["rong_cm"]) == (5.1, 9.3)
    assert round(p["tong_gia_von"] - khong["tong_gia_von"]) == 983_700
    dong = _dong_tien_khuon(p)
    assert len(dong) == 1 and dong[0]["thanh_tien"] == 983_700
    assert dong[0]["ten"].endswith("phí khuôn")        # nhiều loại ⇒ gọi chung


def test_mot_loai_thi_ten_dong_tien_goi_dung_loai(client, h):
    p = _tao(client, h, _phieu(_nen(), khuons=[_moi(100_000), _moi(50_000)]))
    assert _dong_tien_khuon(p)[0]["ten"].endswith("phí khuôn ép kim")


def test_vua_co_san_vua_lam_moi(client, h):
    n = _nen()
    p = _tao(client, h, _phieu(n, khuons=[{"nguon": "co_san", "khuon_be_id": n["ka"]}, _moi(200_000)]))
    b = _buoc(p)
    assert b["phi_khuon"] == 200_000 and b["khuon_nguon"] == "lam_moi"
    co_san = b["khuons"][0]
    # Loại và kích thước chụp từ danh mục, không tin client.
    assert (co_san["khuon_be_id"], co_san["loai"], co_san["dai_cm"], co_san["rong_cm"]) == (
        n["ka"], "khuon_ep", 5.1, 9.3)


def test_dong_co_san_luon_khong_dong_nao(client, h):
    n = _nen()
    p = _tao(client, h, _phieu(
        n, khuons=[{"nguon": "co_san", "khuon_be_id": n["ka"], "chi_phi": 500_000}],
        phi_khuon=500_000, khuon_nguon="lam_moi",
    ))
    b = _buoc(p)
    assert b["phi_khuon"] == 0 and b["khuon_nguon"] == "co_san" and b["khuons"][0]["chi_phi"] == 0
    assert _dong_tien_khuon(p) == []
    assert not any("khuôn" in w for w in p["warnings"])


def test_tick_co_san_ma_khach_chua_khai_khuon_nao(client, h):
    b = _buoc(_tao(client, h, _phieu(_nen(), khuons=[], khuon_nguon="co_san")))
    assert b["khuon_nguon"] == "co_san" and b["phi_khuon"] == 0 and b["khuons"] == []


def test_bo_het_dong_thi_het_phi(client, h):
    b = _buoc(_tao(client, h, _phieu(_nen(), khuons=[], phi_khuon=90_000, khuon_nguon="lam_moi")))
    assert b["phi_khuon"] == 0 and b["khuon_nguon"] is None


def test_client_cu_khong_gui_dong_khuon_thi_giu_nguyen(client, h):
    b = _buoc(_tao(client, h, _phieu(_nen(), phi_khuon=90_000, khuon_nguon="lam_moi")))
    assert b["phi_khuon"] == 90_000 and b["khuon_nguon"] == "lam_moi" and b["khuons"] == []


def test_dong_lam_moi_chua_co_tien_thi_nhac(client, h):
    p = _tao(client, h, _phieu(_nen(), khuons=[_moi(100_000), _moi(0)]))
    assert any("chưa nhập tiền khuôn" in w and "Ép kim" in w for w in p["warnings"])


@pytest.mark.parametrize("customer", ["a", None])
def test_khuon_khong_thuoc_khach_cua_phieu_bi_chan(client, h, customer):
    n = _nen()
    r = client.post("/api/phieu-tinh-gia", headers=h, json=_phieu(
        n, khuons=[{"nguon": "co_san", "khuon_be_id": n["kb"]}], customer=customer))
    assert r.status_code == 400, r.text
    assert "KB-B1" in r.json()["detail"]


def test_sua_phieu_cung_bi_kiem_khach(client, h):
    n = _nen()
    p = _tao(client, h, _phieu(n, khuons=[]))
    body = _phieu(n, khuons=[{"nguon": "co_san", "khuon_be_id": n["kb"]}])
    del body["customer_id"]
    r = client.put(f"/api/phieu-tinh-gia/{p['id']}", json=body, headers=h)
    assert r.status_code == 400, r.text


def test_doi_khach_thi_bo_khuon_co_san_cua_khach_cu(client, h):
    n = _nen()
    p = _tao(client, h, _phieu(n, khuons=[{"nguon": "co_san", "khuon_be_id": n["ka"]}, _moi(70_000)]))
    r = client.patch(f"/api/phieu-tinh-gia/{p['id']}/khach-hang", json={"customer_id": n["b"]}, headers=h)
    assert r.status_code == 200, r.text
    assert [k["nguon"] for k in _buoc(r.json())["khuons"]] == ["lam_moi"]


def test_khuon_cua_khach(client, h):
    n = _nen()
    r = client.get(f"/api/phieu-tinh-gia/khuon-cua-khach?customer_id={n['a']}", headers=h)
    assert r.status_code == 200, r.text
    assert r.json() == [{"id": n["ka"], "ma": "KB-A1", "ten": "Khuôn ép logo A", "loai": "khuon_ep",
                         "dai_cm": 5.1, "rong_cm": 9.3}]
    assert client.get("/api/phieu-tinh-gia/khuon-cua-khach", headers=h).json() == []


def test_nhan_ban_va_tai_ban_chep_du_dong_khuon(client, h):
    n = _nen()
    p = _tao(client, h, _phieu(n, khuons=[{"nguon": "co_san", "khuon_be_id": n["ka"]},
                                          _moi(166_000, dai_cm=5.1, rong_cm=9.3)]))
    r = client.post(f"/api/phieu-tinh-gia/{p['id']}/nhan-ban", headers=h)
    assert r.status_code == 201, r.text
    ban_sao = _buoc(r.json())
    assert [(k["nguon"], k["chi_phi"]) for k in ban_sao["khuons"]] == [("co_san", 0), ("lam_moi", 166_000)]
    assert ban_sao["phi_khuon"] == 166_000

    with SessionLocal() as db:
        tp = db.get(PhieuThanhPhan, p["thanh_phans"][0]["id"])
        cau_hinh = cau_hinh_tu_thanh_phan(tp)
    khuons = cau_hinh["thanh_phams"][0]["khuons"]
    assert [(k["nguon"], k["khuon_be_id"], k["chi_phi"]) for k in khuons] == [
        ("co_san", n["ka"], 0), ("lam_moi", None, 166_000)]
    assert khuons[1]["dai_cm"] == 5.1


def test_xoa_buoc_xoa_luon_dong_khuon(client, h):
    n = _nen()
    p = _tao(client, h, _phieu(n, khuons=[_moi(1000)]))
    assert client.delete(f"/api/phieu-tinh-gia/{p['id']}", headers=h).status_code == 200
    with SessionLocal() as db:
        assert db.query(PhieuThanhPhamKhuon).count() == 0


# --------------------------------- Phiếu cũ (điều dễ sai 1) ---------------------------------

def test_phieu_cu_mo_ra_luu_lai_tien_khong_doi(client, h):
    n = _nen()
    cu = _tao(client, h, _phieu(n, phi_khuon=734_300, khuon_nguon="lam_moi"))
    assert _buoc(cu)["khuons"] == []

    with SessionLocal() as db:
        _migrate_ptg_dong_khuon(db)

    mo = client.get(f"/api/phieu-tinh-gia/{cu['id']}", headers=h).json()
    (dong,) = _buoc(mo)["khuons"]
    assert (dong["nguon"], dong["chi_phi"], dong["dai_cm"], dong["rong_cm"], dong["loai"]) == (
        "lam_moi", 734_300, None, None, None)

    # Lưu lại đúng như màn gửi: mọi dòng khuôn đang có.
    body = _phieu(n, khuons=[{k: dong[k] for k in
                              ("nguon", "khuon_be_id", "loai", "dai_cm", "rong_cm", "chi_phi")}])
    r = client.put(f"/api/phieu-tinh-gia/{cu['id']}", json=body, headers=h)
    assert r.status_code == 200, r.text
    moi = r.json()
    assert moi["tong_gia_von"] == cu["tong_gia_von"] and moi["gia_von_don"] == cu["gia_von_don"]
    assert _buoc(moi)["phi_khuon"] == 734_300


def test_migration_chi_tao_dong_cho_buoc_co_tien_va_chay_lai_khong_nhan_doi():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as cn:
        cn.execute(text("CREATE TABLE phieu_thanh_pham (id INTEGER PRIMARY KEY, phi_khuon NUMERIC, "
                        "khuon_nguon VARCHAR(10))"))
        cn.execute(text("INSERT INTO phieu_thanh_pham VALUES (1, 734300, 'lam_moi'), "
                        "(2, 0, 'co_san'), (3, 0, NULL), (4, 5000, NULL)"))
    for _ in range(2):
        with Session(engine) as db:
            _migrate_ptg_dong_khuon(db)
    with engine.begin() as cn:
        rows = cn.execute(text(
            "SELECT phieu_thanh_pham_id, thu_tu, nguon, chi_phi FROM phieu_thanh_pham_khuon "
            "ORDER BY phieu_thanh_pham_id")).all()
    assert [(r[0], r[1], r[2], float(r[3])) for r in rows] == [
        (1, 0, "lam_moi", 734300.0), (4, 0, "lam_moi", 5000.0)]


def test_migration_da_duoc_dang_ky():
    assert ("0514_ptg_dong_khuon", _migrate_ptg_dong_khuon) in MIGRATIONS


def test_chep_hang_khach_khac_khong_keo_theo_khuon_cua_ho(client):
    """Khuôn có sẵn là của khách giữ mã; kéo sang phiếu khách khác thì lưu sẽ bị chặn."""
    n = _nen()
    with SessionLocal() as db:
        tp = VatTuInAn(ma="TP-KHUON-B", ten="Hộp của B", la_thanh_pham=True, customer_id=n["b"],
                       cau_hinh_tai_ban=[{"ten": "Tờ hộp", "thanh_phams": [{"ten": "Ép kim", "khuons": [
                           {"nguon": "co_san", "khuon_be_id": n["kb"]},
                           {"nguon": "lam_moi", "chi_phi": 5000}]}]}])
        db.add(tp)
        db.commit()
        ra = lay_chi_tiet_khach_khac(db, n["a"], tp.id, None)
        cua_ho = lay_chi_tiet(db, n["b"], tp.id)
    assert [k["nguon"] for k in ra["thanh_phans"][0]["thanh_phams"][0]["khuons"]] == ["lam_moi"]
    assert len(cua_ho["thanh_phans"][0]["thanh_phams"][0]["khuons"]) == 2
