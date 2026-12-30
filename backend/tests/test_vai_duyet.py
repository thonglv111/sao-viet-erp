"""Khối "Vai này đang duyệt" ở trang vai."""
from app.db import SessionLocal
from app.models.duyet import DuyetLuong, DuyetLuongBan
from app.models.department import Department
from app.models.user import User

from .thong_bao_helpers import admin, dang_nhap, tao_nguoi


def _dat_luong(loai: str, buoc: list[tuple[str, dict]], bat: bool = True) -> None:
    nodes = [{"id": "start", "kind": "start", "next": "s0"}]
    for i, (ten, nguon) in enumerate(buoc):
        nodes.append({"id": f"s{i}", "kind": "step", "title": ten, "who": [nguon],
                      "next": f"s{i + 1}" if i + 1 < len(buoc) else "end"})
    nodes.append({"id": "end", "kind": "end"})
    with SessionLocal() as db:
        co = db.query(DuyetLuong).filter_by(loai=loai).one_or_none() or DuyetLuong(loai=loai)
        co.bat, co.ban_hien_tai = bat, (co.ban_hien_tai or 0) + 1
        db.add(co)
        db.flush()
        db.add(DuyetLuongBan(luong_id=co.id, so_ban=co.ban_hien_tai, so_do={"schema": 2, "nodes": nodes}))
        db.commit()


def test_liet_ke_buoc_co_nguon_la_vai(client):
    ha = admin(client)
    uid = tao_nguoi("vd_nguoi", {}, phong="Phòng thử vai duyệt")
    tao_nguoi("vd_khong_o", {}, phong="Phòng thử vai duyệt")
    with SessionLocal() as db:
        u = db.get(User, uid)
        vai, phong = u.role_id, u.department_id
        db.get(Department, phong).head_user_id = uid
        db.commit()
    _dat_luong("don_mua_hang", [("Kế toán duyệt", {"kind": "role", "role": str(vai)}),
                                ("Trưởng phòng chỉ định", {"kind": "unitHead", "unitId": str(phong)}),
                                ("Trưởng của người gửi", {"kind": "head", "level": 1})])
    _dat_luong("bao_gia", [("Đang tắt", {"kind": "role", "role": str(vai)})], bat=False)

    r = client.get(f"/api/roles/{vai}/duyet", headers=ha)
    assert r.status_code == 200, r.text
    assert [(d["loai"], d["buoc"]) for d in r.json()["dong"]] == [
        ("don_mua_hang", "Kế toán duyệt"), ("don_mua_hang", "Trưởng phòng chỉ định")]
    assert r.json()["coTruongNguoiGui"] is True

    khac = client.get("/api/roles/999999/duyet", headers=ha).json()
    assert khac["dong"] == []
    assert client.get(f"/api/roles/{vai}/duyet", headers=dang_nhap(client, "vd_khong_o")).status_code == 403
