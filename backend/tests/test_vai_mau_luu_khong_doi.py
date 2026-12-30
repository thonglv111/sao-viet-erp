"""Vai mẫu của bản cài mới: mở ra rồi Lưu không chạm gì thì quyền y nguyên (26/12/2026).

Đi đúng đường của màn Phòng ban (GET rồi PUT ma trận), trên bộ dữ liệu `SEED_DEMO=true` dựng cho máy mới."""
from __future__ import annotations

from app.db import SessionLocal
from app.repositories.rbac_repo import DepartmentRepository
from app.seed import seed_du_lieu


def _h(client) -> dict:
    t = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    return {"Authorization": f"Bearer {t}"}


def _co_quyen(dong: dict) -> dict:
    """Phạm vi của dòng không có ô nào bật không mang nghĩa gì."""
    bat = sorted(k for k, v in dong.items() if v is True)
    return {"o": bat, "pham_vi": dong["scope"] if bat else None}


def test_luu_khong_cham_thi_khong_doi(client):
    with SessionLocal() as db:
        seed_du_lieu(db, demo=True)
        phong = [(d.id, d.name) for d in DepartmentRepository(db).list_all()]
    h = _h(client)
    lech: list[str] = []
    for did, ten_phong in phong:
        for vai in client.get(f"/api/roles?department_id={did}", headers=h).json():
            duong = f"/api/roles/{vai['id']}/permissions"
            truoc = client.get(duong, headers=h).json()
            r = client.put(duong, headers=h, json={"permissions": truoc})
            assert r.status_code == 200, r.text
            sau = {d["module_key"]: _co_quyen(d) for d in client.get(duong, headers=h).json()}
            for d in truoc:
                k, a = d["module_key"], _co_quyen(d)
                if a != sau[k]:
                    them = sorted(set(sau[k]["o"]) - set(a["o"]))
                    mat = sorted(set(a["o"]) - set(sau[k]["o"]))
                    lech.append(f"{ten_phong} / {vai['name']} / {k}: +{them[:4]} -{mat[:4]} "
                                f"{a['pham_vi']}→{sau[k]['pham_vi']}")
    assert not lech, "\n".join(lech)
