"""Vai, người, đơn vị không còn: màn Quy trình duyệt phải nói, và máy làm đúng điều màn nói."""
from __future__ import annotations

import pytest
from sqlalchemy import delete, select

from app.db import SessionLocal
from app.models.duyet import DuyetLuot
from app.models.role import Role
from app.services.duyet import so_do
from tests.duyet.luong_nhan_su import dat_luong
from tests.duyet.test_cham_cong import _don, _gui, _ngay, nen  # noqa: F401
from tests.test_attendance_api import _dept_id, _h

CO_THAT = {"goneUsers": {"7", "8"}, "units": {"1"}}
VAI = {"1": {"total": 2, "emptyUnits": []}, "2": {"total": 0, "emptyUnits": []}}


def _kiem(who: list[dict], khi_trong: str = "error") -> list[tuple]:
    so = {"nodes": [{"id": "start", "kind": "start", "next": "b"},
                    {"id": "b", "kind": "step", "title": "Duyệt", "who": who, "whenEmpty": khi_trong,
                     "next": "end"},
                    {"id": "end", "kind": "end"}]}
    return [(x["code"], x["params"], x["message"]) for x in so_do.kiem_so_do(so, [], VAI, CO_THAT)
            if x["code"] in ("roleNobody", "roleEmpty")]


@pytest.mark.parametrize("who, params, dau", [
    ([{"kind": "role", "role": "99"}], {"roles": ["99"], "goneRoles": ["99"]}, "Vai này không còn"),
    ([{"kind": "role", "role": "2"}], {"roles": ["2"]}, "Cả công ty chưa ai giữ vai này"),
    ([{"kind": "user", "userIds": ["7", "8"]}], {"goneUsers": ["7", "8"]}, "Người được chỉ đã nghỉ hoặc bị khóa"),
    ([{"kind": "unitHead", "unitId": "5"}], {"goneUnits": ["5"]}, "Đơn vị được chọn không còn"),
    ([{"kind": "head", "level": 1, "alsoRole": "99"}], {"roles": ["99"], "goneRoles": ["99"]}, "Vai này không còn"),
])
def test_ca_buoc_khong_ra_ai(who, params, dau):
    for khi_trong, ma, duoi in (("error", "roleNobody", "chứng từ sẽ không gửi được."),
                                ("skip", "roleEmpty", "bước sẽ bị bỏ qua.")):
        assert _kiem(who, khi_trong) == [(ma, params, f"{dau}, {duoi}")]


def test_tron_nguon_thi_luu_y_rieng_va_con_nguoi_thi_im():
    assert _kiem([{"kind": "role", "role": "1"}, {"kind": "role", "role": "99"}]) == [
        ("roleEmpty", {"roles": ["99"], "goneRoles": ["99"], "partial": True},
         "Vai này không còn, bước chỉ còn người duyệt từ nguồn khác.")]
    assert _kiem([{"kind": "user", "userIds": ["7", "3"]}]) == []
    assert _kiem([{"kind": "unitHead", "unitId": "1"}]) == []


@pytest.mark.parametrize("khi_trong", ["error", "skip"])
def test_vai_da_xoa_thi_may_lam_dung_dieu_man_noi(client, nen, khi_trong):
    with SessionLocal() as db:
        vai = Role(name="Vai sẽ xóa", department_id=_dept_id("Hành chính nhân sự"))
        db.add(vai)
        db.commit()
        ma_vai = str(vai.id)
        dat_luong(db, "chinh_cong", [{"kind": "role", "role": ma_vai}], whenEmpty=khi_trong)
        db.commit()
        db.execute(delete(Role).where(Role.id == vai.id))
        db.commit()
    luong = client.get("/api/duyet/types/chinh_cong/flow", headers=_h(nen["admin"])).json()
    loi = [x for x in luong["issues"] if x["params"].get("goneRoles") == [ma_vai]]
    assert [x["code"] for x in loi] == ["roleNobody" if khi_trong == "error" else "roleEmpty"]
    bang = client.get("/api/duyet/types", headers=_h(nen["admin"])).json()
    dem = next(x for x in bang if x["type"] == "chinh_cong")["flow"]["issues"]
    assert dem["errors" if khi_trong == "error" else "warnings"] == 1
    if khi_trong == "error":
        r = client.post("/api/attendance/me/adjust-request",
                        json={"date": _ngay(), "check_type": "out", "suggested_time": "17:00", "reason": "Quên chấm"},
                        headers=_h(nen["tho"]))
        assert r.status_code == 400, r.text
    else:
        ma = _gui(client, nen, ngay=_ngay())
        assert _don(ma).status == "approved"
        with SessionLocal() as db:
            assert db.scalars(select(DuyetLuot.trang_thai).where(DuyetLuot.ban_ghi_id == ma)).one() == "approved"
