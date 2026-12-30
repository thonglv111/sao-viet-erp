"""Ẩn phần "Trưởng phòng chia" (mặc định): mọi việc chờ là hàng "Ai rảnh thì nhận" của vai, không việc nào kẹt
ở chỗ không ai thấy. Công tắc bật lại thì đường cũ còn chạy, kể cả với dữ liệu sinh lúc đang ẩn."""
from __future__ import annotations

import pytest

from app.config import settings
from app.db import SessionLocal
from app.models.phan_viec import CACH_CHIA, CACH_MOT_NGUOI, VIEC_CHO, VIEC_DA_GIAO
from app.models.user import User
from tests.phan_viec.test_api_phan_viec import _ban, _get, _post
from tests.phan_viec.test_may_viec import _bao_gia, _mot, _sua
from tests.phan_viec.test_tin_phan_viec import _tin


@pytest.fixture(autouse=True)
def an_chia(bat_chia_viec, monkeypatch):
    monkeypatch.setattr(settings, "phan_he_bat", "")


def _viec_moi(so: str):
    return _mot("lap_don_ban", _bao_gia(so))


def _hang(client, ai: int, vai: int) -> list[int]:
    ra = _get(client, ai, "/table", view="unit", unitId=str(vai))
    return [r["item"]["id"] for r in ra["rows"]]


def _tabs(client, ai: int) -> list[tuple]:
    return [(u["id"], u["role"], u["open"]) for u in _get(client, ai, "/tabs")["units"]]


def test_cau_hinh_truong_phong_chia_da_luu_thanh_hang_ai_ranh(client):
    n = _ban(CACH_CHIA)
    v = _viec_moi("BG-AN-1")
    assert (v.trang_thai, v.hang_cho, v.han_luc) == (VIEC_CHO, "nhan", None)
    assert _tabs(client, n["a"]) == _tabs(client, n["b"]) == [(n["vai"], "pool", 1)]
    assert _tabs(client, n["truong"]) == [] and _tabs(client, n["ngoai"]) == []
    assert _hang(client, n["a"], n["vai"]) == _hang(client, n["b"], n["vai"]) == [v.id]
    assert _get(client, n["a"], "/count") == {"assigned": 0, "queue": 1}
    assert _get(client, n["truong"], "/count") == {"assigned": 0, "queue": 0}
    ct = _get(client, n["a"], f"/items/{v.id}")
    assert ct["item"]["queue"] == "pool"
    assert ct["actions"] == {"create": False, "giveBack": False, "dispatch": False, "selfAssign": False,
                             "split": False, "claim": True, "takeBack": False}
    assert _get(client, n["a"], "/table", view="unit", unitId=str(n["vai"]))["people"] is None


def test_dong_cu_con_ghi_hang_chia_van_nhan_duoc(client):
    n = _ban()
    v = _viec_moi("BG-AN-2")
    _sua(type(v), v.id, hang_cho=CACH_CHIA)  # sinh từ lúc công tắc còn bật
    assert _hang(client, n["a"], n["vai"]) == [v.id]
    assert _get(client, n["a"], "/count") == {"assigned": 0, "queue": 1}
    _post(client, n["a"], f"/items/{v.id}/claim")
    assert _mot("lap_don_ban", v.nguon_id).nguoi_id == n["a"]


def test_a_nhan_b_khong_con_thay_a_tra_lai_b_nhan(client):
    n = _ban()
    v = _viec_moi("BG-AN-3")
    _post(client, n["a"], f"/items/{v.id}/claim")
    assert _hang(client, n["b"], n["vai"]) == []
    assert _tabs(client, n["b"]) == [(n["vai"], "pool", 0)]
    _post(client, n["b"], f"/items/{v.id}/claim", ma=409)
    _post(client, n["a"], f"/items/{v.id}/return", {"reason": "Đang kẹt đơn khác"})
    assert _hang(client, n["b"], n["vai"]) == [v.id]
    # Tin trả lại đi tới người trong vai, không tới trưởng phòng.
    assert [t for t, ai in _tin() if ai == n["b"] and t == "phan_viec_tra"] == ["phan_viec_tra"]
    assert [t for t, ai in _tin() if ai == n["truong"]] == []
    _post(client, n["b"], f"/items/{v.id}/claim")
    assert _mot("lap_don_ban", v.nguon_id).nguoi_id == n["b"]


@pytest.mark.parametrize("doi", ["khoa", "doi_vai"])
def test_nguoi_nghi_hay_doi_vai_thi_viec_ve_hang_chung(client, doi):
    n = _ban()
    v = _viec_moi(f"BG-AN-{doi}")
    _post(client, n["a"], f"/items/{v.id}/claim")
    if doi == "khoa":
        _sua(User, n["a"], is_active=False)
    else:
        with SessionLocal() as db:
            vai_khac = db.get(User, n["ngoai"]).role_id
        _sua(User, n["a"], role_id=vai_khac)
    v2 = _mot("lap_don_ban", v.nguon_id)
    assert (v2.trang_thai, v2.hang_cho, v2.nguoi_id) == (VIEC_CHO, "nhan", None)
    assert _hang(client, n["b"], n["vai"]) == [v.id]
    assert [t for t, ai in _tin() if ai == n["b"] and t == "phan_viec_ve_hang"] == ["phan_viec_ve_hang"]
    assert [t for t, ai in _tin() if ai == n["truong"]] == []


def test_nguoi_luon_nhan_khong_con_giu_vai_thi_ca_vai_thay(client):
    n = _ban()
    _doi_nguoi_nhan(CACH_MOT_NGUOI, n["a"])
    dau = _viec_moi("BG-AN-5")
    assert (dau.trang_thai, dau.nguoi_id) == (VIEC_DA_GIAO, n["a"])
    assert _tabs(client, n["b"]) == []  # có người giữ thì vai không cần tab
    _post(client, n["a"], f"/items/{dau.id}/return", {"reason": "Nghỉ phép"})
    assert _hang(client, n["b"], n["vai"]) == [dau.id]
    with SessionLocal() as db:
        vai_khac = db.get(User, n["ngoai"]).role_id
    _sua(User, n["a"], role_id=vai_khac)
    sau = _viec_moi("BG-AN-6")
    assert (sau.trang_thai, sau.hang_cho) == (VIEC_CHO, "nhan")
    assert set(_hang(client, n["b"], n["vai"])) == {dau.id, sau.id}


def _doi_nguoi_nhan(cach: str, nguoi_id: int | None) -> None:
    from sqlalchemy import select

    from app.models.phan_viec import PhanViecNhan

    with SessionLocal() as db:
        dong = db.scalar(select(PhanViecNhan).where(PhanViecNhan.loai_chung_tu == "don_hang_ban"))
        dong.cach, dong.nguoi_id = cach, nguoi_id
        db.commit()


def test_may_chu_tu_choi_moi_thao_tac_chia(client):
    n = _ban()
    v = _viec_moi("BG-AN-7")
    for duong, than in (("/items/dispatch", {"itemIds": [v.id], "userId": n["a"]}),
                        ("/items/selfAssign", {"itemIds": [v.id]}),
                        (f"/items/{v.id}/takeBack", {}),
                        (f"/items/{v.id}/split", {"lineIds": [1]}),
                        (f"/items/{v.id}/giveLine", {"lineId": 1, "userId": n["a"]})):
        r = client.post("/api/phan-viec" + duong, json=than,
                        headers={"Authorization": _bearer(n["truong"])})
        assert r.status_code in (403, 404), (duong, r.text)
    assert _mot("lap_don_ban", v.nguon_id).trang_thai == VIEC_CHO


def _bearer(ai: int) -> str:
    from app.security import create_access_token

    return f"Bearer {create_access_token(str(ai))}"


def test_khong_luu_duoc_cach_truong_phong_chia(client):
    from tests.test_payables_api import _headers

    _ban()
    quan_tri = _headers(client)
    ds = client.get("/api/phan-viec/receivers", headers=quan_tri).json()
    mot = next(m for m in ds["modules"] if m["type"] == "don_hang_ban")
    assert mot["receiver"]["mode"] == "pool" and "noHead" not in mot["warnings"]
    than = {"changes": [{"type": "don_hang_ban", "roleId": mot["receiver"]["roleId"], "mode": "dispatch",
                         "assigneeId": None, "version": mot["version"]}]}
    r = client.put("/api/phan-viec/receivers", headers=quan_tri, json=than)
    assert r.status_code == 422, r.text


def test_bat_lai_cong_tac_thi_duong_chia_con_chay(client, monkeypatch):
    n = _ban()
    v = _viec_moi("BG-AN-8")  # sinh lúc đang ẩn
    monkeypatch.setattr(settings, "phan_he_bat", "chia_viec")
    assert _get(client, n["truong"], "/count") == {"assigned": 0, "queue": 1}
    _post(client, n["truong"], "/items/dispatch", {"itemIds": [v.id], "userId": n["a"]})
    _post(client, n["truong"], f"/items/{v.id}/takeBack")
    assert _mot("lap_don_ban", v.nguon_id).hang_cho == "chia"


def test_nhan_viec_day_tin_lam_moi_toi_ca_vai(client, monkeypatch):
    """Không đẩy thì dòng việc nằm lại màn người khác tới lượt đọc lại mỗi phút."""
    from app.realtime import hub

    n = _ban()
    v = _viec_moi("BG-AN-9")
    da_gui: list = []
    monkeypatch.setattr(hub, "gui", lambda su_kien, **kw: da_gui.append((su_kien["type"], set(kw.get("nguoi") or ()))))
    _post(client, n["a"], f"/items/{v.id}/claim")
    assert any(loai == "duyet" and {n["a"], n["b"]} <= ai and n["truong"] not in ai for loai, ai in da_gui), da_gui


def test_bao_gia_thieu_ten_chup_thi_lay_ten_khach_tu_danh_muc(client):
    """Người trong vai nhận chung chọn việc theo khách và hàng, ô khách không được trống."""
    from app.models.customer import Customer
    from app.models.quotation import Quote

    n = _ban()
    v = _viec_moi("BG-AN-10")
    with SessionLocal() as db:
        khach = Customer(code="KH-AN-10", name="Công ty Bao Bì Sen")
        db.add(khach)
        db.flush()
        bg = db.get(Quote, v.nguon_id)
        bg.customer_id, bg.customer_name_snapshot = khach.id, None
        db.commit()
    assert _get(client, n["a"], "/table", view="unit", unitId=str(n["vai"]))["rows"][0]["item"]["summary"]["party"] == "Công ty Bao Bì Sen"
