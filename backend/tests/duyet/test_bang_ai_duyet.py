"""Cột "Ai duyệt" của bảng Luồng duyệt: đủ tên để nói ai duyệt, đọc theo lô."""
from __future__ import annotations

from sqlalchemy import event, select

from app.db import SessionLocal, engine
from app.models.role import Role
from app.models.user import User
from app.services.duyet import cau_hinh, dang_ky
from tests.duyet.luong_nhan_su import QUYEN, dat_luong


def _dem() -> tuple[int, dict]:
    n, ra = [], {}

    def ghi(*_a):
        n.append(1)

    with SessionLocal() as db:
        event.listen(engine, "before_cursor_execute", ghi)
        try:
            ra = {d["type"]: d for d in cau_hinh.danh_sach_loai(db)}
        finally:
            event.remove(engine, "before_cursor_execute", ghi)
    return len(n), ra


def test_tra_ten_theo_lo_so_cau_khong_tang_theo_so_loai(client):
    with SessionLocal() as db:
        vai = db.scalars(select(Role).order_by(Role.id)).all()
        admin = db.scalars(select(User).where(User.username == "admin")).one()
        nguon = [{"kind": "role", "role": str(vai[0].id)}, {"kind": "role", "role": "999999"},
                 {"kind": "user", "userIds": [str(admin.id)]}]
        ten_vai, ma_vai, ma_admin, ten_admin = vai[0].name, str(vai[0].id), str(admin.id), admin.name
        khoa = [k for k in QUYEN if dang_ky.lay(k).dang_bat()]
        dat_luong(db, khoa[0], nguon)
        db.commit()
    it, ra = _dem()
    tom = ra[khoa[0]]["flow"]["summary"]
    assert [b["title"] for b in tom["chain"]] == ["Duyệt"] and len(tom["chain"][0]["who"]) == 3
    assert tom["names"]["roles"][ma_vai]["name"].startswith(ten_vai) and "999999" not in tom["names"]["roles"]
    assert tom["names"]["users"] == {ma_admin: ten_admin}

    with SessionLocal() as db:
        for i, k in enumerate(khoa[1:], start=1):
            dat_luong(db, k, [{"kind": "role", "role": str(db.scalars(select(Role.id).order_by(Role.id)).all()[i % 3])},
                              {"kind": "user", "userIds": [ma_admin]}])
        db.commit()
    assert len(khoa) > 3 and _dem()[0] == it
