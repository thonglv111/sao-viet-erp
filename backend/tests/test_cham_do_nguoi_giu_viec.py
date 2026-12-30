"""Chấm đỏ màn nghiệp vụ và cột "người đang duyệt" đi theo NGƯỜI ĐANG GIỮ VIỆC, không theo ô duyệt."""
from datetime import date, timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.models.role import SCOPE_ALL, SCOPE_OWN
from app.models.user import User

from .duyet.luong_nhan_su import dat_luong
from .test_quotation_approval import _h, _role_token, _seed_ptg, _token
from .thong_bao_helpers import admin, dang_nhap, tao_ho_so, tao_nguoi, tom_tat

PHONG = "Phòng giữ việc"


def _luong_theo_nguoi(khoa: str, *user_ids: int) -> None:
    db = SessionLocal()
    try:
        vai = db.scalars(select(User.role_id).where(User.id.in_(user_ids))).all()
        dat_luong(db, khoa, [{"kind": "role", "role": str(r), "allowSelf": True} for r in vai])
        db.commit()
    finally:
        db.close()


def _thu_hai_toi() -> date:
    d = date.today() + timedelta(days=7)
    return d - timedelta(days=d.weekday())


def test_cham_nghi_phep_chi_gui_nguoi_giu_viec_mo_duoc_man(client):
    ha = admin(client)
    nv = tao_nguoi("nv_giu", {"nghi_phep": dict(can_read=True, can_create=True, can_cancel=True, scope=SCOPE_OWN)},
                   phong=PHONG)
    tao_ho_so(client, ha, ten="NV giữ việc", phong=PHONG, user_id=nv)
    co_o = dict(can_read=True, can_approve=True, scope=SCOPE_ALL)
    giu_co_o = tao_nguoi("giu_co_o", {"nghi_phep": co_o}, phong=PHONG)
    giu_khong_o = tao_nguoi("giu_khong_o", {"nghi_phep": dict(can_read=True, scope=SCOPE_ALL)}, phong=PHONG)
    tao_nguoi("co_o_ngoai_luong", {"nghi_phep": co_o}, phong=PHONG)
    _luong_theo_nguoi("nghi_phep", giu_co_o, giu_khong_o)
    _luong_theo_nguoi("huy_nghi_phep", giu_co_o, giu_khong_o)
    loai = client.post("/api/leaves/types", json={"name": "Việc riêng giữ", "is_paid": False,
                                                  "annual_quota": 0}, headers=ha).json()["id"]
    hn = dang_nhap(client, "nv_giu")
    t2 = _thu_hai_toi()
    r = client.post("/api/leaves", json={"leave_type_id": loai, "start_date": t2.isoformat(),
                                         "end_date": t2.isoformat(), "reason": "việc nhà"}, headers=hn)
    assert r.status_code == 201, r.text

    assert tom_tat(client, dang_nhap(client, "giu_co_o"))["nghi_phep"]["loai"] == "nghi_phep_moi"
    khong_o = tom_tat(client, dang_nhap(client, "giu_khong_o"))
    assert "nghi_phep" not in khong_o and "duyet" in khong_o
    assert "nghi_phep" not in tom_tat(client, dang_nhap(client, "co_o_ngoai_luong"))


def test_cot_nguoi_duyet_bao_gia_theo_nguoi_giu_viec(client):
    _token(client)
    sales = _role_token("sale_giu", "NV Sales")
    giu = tao_nguoi("duyet_giu", {"bao_gia": dict(can_read=True, scope=SCOPE_ALL)}, phong=PHONG)
    tao_nguoi("o_khong_giu", {"bao_gia": dict(can_read=True, can_approve_exception=True, scope=SCOPE_ALL)},
              phong=PHONG)
    _luong_theo_nguoi("bao_gia", giu)
    q = client.post("/api/quotations", json={"phieu_tinh_gia_id": _seed_ptg(gia_von_tp=1_000_000, cua=sales)},
                    headers=_h(sales)).json()
    r = client.post(f"/api/quotations/{q['id']}/transition",
                    json={"to_status": "pending_approval"}, headers=_h(sales))
    assert r.status_code == 200, r.text

    ds = client.get("/api/quotations", headers=_h(sales)).json()["items"]
    duyet = next(x for x in ds if x["id"] == q["id"])["duyet"]
    assert duyet["nguoi"] == ["duyet_giu"]
    assert duyet["luc"]
