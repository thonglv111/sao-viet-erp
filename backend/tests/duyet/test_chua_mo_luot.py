"""Đơn đang chờ mà chưa có người duyệt: liệt kê kèm lý do, mở lại, tự thử mở khi sửa luồng hay đổi trưởng."""
from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models.department import Department
from app.models.duyet import DuyetLuot
from app.services.duyet import luong_ban_dau, may
from tests.duyet.test_luong_ban_dau_nhan_su import _bo_luong_va_quyen_duyet, _don_cho, _to_chuc
from tests.test_quotation_approval import _h


@pytest.fixture
def luong_don_nhan_su() -> bool:
    return False


def _dang_nhap(client, ten: str, mk: str = "matkhau123") -> dict:
    r = client.post("/api/auth/login", json={"username": ten, "password": mk})
    assert r.status_code == 200, r.text
    return _h(r.json()["access_token"])


@pytest.fixture
def quan_tri(client):
    return _dang_nhap(client, "admin", "admin123")


def _ket(co_truong: bool = False) -> tuple[dict, int, int]:
    """Hai đơn nghỉ của thợ in và thợ bế không ai duyệt được (không trưởng, không vai có ô duyệt)."""
    _bo_luong_va_quyen_duyet()
    nguoi = _to_chuc(co_vai=False)
    a, b = _don_cho("nghi_phep", nguoi["tho_in"]), _don_cho("nghi_phep", nguoi["tho_be"])
    with SessionLocal() as db:
        luong_ban_dau.dung_luong_don_nhan_su(db)
        if not co_truong:
            for p in db.query(Department):
                p.head_user_id = None
        db.commit()
    return nguoi, a, b


def _so_luot() -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(DuyetLuot))


def _gan_truong(ten_phong: str, user_id: int) -> None:
    with SessionLocal() as db:
        db.scalars(select(Department).where(Department.name == ten_phong)).one().head_user_id = user_id
        db.commit()


def test_danh_sach_noi_vi_sao(client, quan_tri):
    _nguoi, a, b = _ket()
    ds = client.get("/api/duyet/unopened", headers=quan_tri).json()
    assert [(x["type"], x["id"]) for x in ds] == [("nghi_phep", a), ("nghi_phep", b)]
    assert ds[0]["typeTitle"] == "Nghỉ phép" and ds[0]["number"] and ds[0]["submitterName"] == "tho_in"
    assert ds[0]["sentAt"] and "Quy trình duyệt, loại “Nghỉ phép”" in ds[0]["reason"]


def test_chi_nguoi_sua_quy_trinh_moi_mo_lai(client):
    _nguoi, a, _b = _ket()
    nv = _dang_nhap(client, "e2_tho_in")
    assert client.get("/api/duyet/unopened", headers=nv).status_code == 403
    assert client.post("/api/duyet/unopened/open", json={}, headers=nv).status_code == 403
    assert _so_luot() == 0


def test_mo_lai_mot_don_roi_tat_ca_khong_sinh_hai_luot(client, quan_tri):
    nguoi, a, b = _ket()
    r = client.post("/api/duyet/unopened/open", json={}, headers=quan_tri).json()
    assert r["opened"] == 0 and len(r["items"]) == 2  # chưa có ai duyệt thì vẫn còn đó
    _gan_truong("Tổ In E2", nguoi["totruong"])
    _gan_truong("Tổ Bế E2", nguoi["totruong_be"])
    ds = client.get("/api/duyet/unopened", headers=quan_tri).json()
    assert ds[0]["reason"] == "Đã đủ người duyệt, bấm Mở lại."
    r = client.post("/api/duyet/unopened/open", json={"type": "nghi_phep", "id": a}, headers=quan_tri).json()
    assert r["opened"] == 1 and [x["id"] for x in r["items"]] == [b] and _so_luot() == 1
    assert client.post("/api/duyet/unopened/open", json={"type": "nghi_phep", "id": a},
                       headers=quan_tri).json()["opened"] == 0
    assert client.post("/api/duyet/unopened/open", json={}, headers=quan_tri).json()["opened"] == 1
    assert client.post("/api/duyet/unopened/open", json={}, headers=quan_tri).json()["opened"] == 0
    assert _so_luot() == 2
    viec = client.get(f"/api/duyet/documents/nghi_phep/{a}/summary", headers=_dang_nhap(client, "e2_totruong")).json()
    assert viec["taskId"]


def test_luu_luong_moi_thi_tu_mo(client, quan_tri):
    nguoi, _a, _b = _ket()
    f = client.get("/api/duyet/types/nghi_phep/flow", headers=quan_tri).json()
    graph = f["graph"]
    for n in graph["nodes"]:
        if n["kind"] == "step":
            n["who"] = [{"kind": "user", "userIds": [str(nguoi["giamdoc"])]}]
    r = client.put("/api/duyet/types/nghi_phep/flow", headers=quan_tri,
                   json={"definition": graph, "expectedVersion": f["version"]})
    assert r.status_code == 200, r.text
    assert client.get("/api/duyet/unopened", headers=quan_tri).json() == [] and _so_luot() == 2


def test_doi_truong_don_vi_thi_tu_mo(client, quan_tri):
    nguoi, _a, b = _ket()
    with SessionLocal() as db:
        to_in = db.scalars(select(Department).where(Department.name == "Tổ In E2")).one()
        than = {"name": to_in.name, "head_user_id": nguoi["totruong"], "parent_id": to_in.parent_id,
                "level_id": to_in.level_id}
        ma = to_in.id
    r = client.put(f"/api/departments/{ma}", json=than, headers=quan_tri)
    assert r.status_code == 200, r.text
    assert [x["id"] for x in client.get("/api/duyet/unopened", headers=quan_tri).json()] == [b]
    assert _so_luot() == 1
