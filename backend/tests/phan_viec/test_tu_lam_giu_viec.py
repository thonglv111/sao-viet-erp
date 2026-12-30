"""Người chia việc không giữ vai nhận mà bấm "Tự làm" thì vẫn giữ việc. Lượt quét mỗi phút và chỗ xử lý
người đổi vai, bị khóa dùng chung một luật."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.db import SessionLocal
from app.models.phan_viec import CACH_AI_RANH, CACH_MOT_NGUOI, VIEC_CHO, VIEC_DA_GIAO
from app.models.quotation import Quote
from app.models.user import User
from app.repositories.rbac_repo import DepartmentRepository, RoleRepository
from app.services.rbac_service import AuthorizationService
from app.services.phan_viec import may, thong_bao, xem
from tests.phan_viec.test_may_viec import _bao_gia, _dem_sql, _lam, _mot, _nguoi, _nhan, _sua


def _truong_phong(phong: str, truong: int) -> None:
    with SessionLocal() as db:
        DepartmentRepository(db).get_by_name(phong).head_user_id = truong
        db.commit()


def _to(hau_to: str = "") -> tuple[int, int, int, int]:
    """Một phòng có trưởng (vai Trưởng, KHÔNG giữ vai nhận) và một người giữ vai nhận.
    `(trưởng, vai trưởng, người, vai nhận)`."""
    phong = f"Phòng nhận việc{hau_to}"
    truong, vai_truong = _nguoi(f"truong{hau_to}", vai_ten=f"Trưởng{hau_to}", phong=phong)
    a, vai = _nguoi(f"a{hau_to}", vai_ten=f"Vai nhận việc{hau_to}", phong=phong)
    _truong_phong(phong, truong)
    return truong, vai_truong, a, vai


def _tu_lam(so: str, truong: int) -> int:
    """Sinh việc từ một báo giá rồi trưởng phòng tự làm. Trả id báo giá."""
    nguon = _bao_gia(so)
    _lam(may.tu_lam, _mot("lap_don_ban", nguon).id, truong)
    return nguon


def _quet() -> None:
    for phut in (1, 2):
        with SessionLocal() as db:
            thong_bao.quet_han(db, datetime.now(timezone.utc) + timedelta(minutes=phut))


def _ai_giu(nguon: int) -> tuple[str, int | None]:
    v = _mot("lap_don_ban", nguon)
    return v.trang_thai, v.nguoi_id


def test_nguoi_chia_tu_lam_thi_giu_viec(client):
    truong, _, _, vai = _to()
    _, vai_khac = _nguoi("khac", vai_ten="Vai khác", phong="Phòng khác")
    _nhan("don_hang_ban", vai)
    nguon = _tu_lam("BG-TL-1", truong)

    _quet()
    assert _ai_giu(nguon) == (VIEC_DA_GIAO, truong)
    _sua(Quote, nguon, decision_seen_at=datetime.now(timezone.utc))  # đồng bộ chứng từ
    assert _ai_giu(nguon) == (VIEC_DA_GIAO, truong)
    _sua(User, truong, name="Tên mới")
    _sua(User, truong, role_id=vai_khac)  # đổi vai nhưng vẫn là trưởng phòng, vẫn là người chia
    _quet()
    assert _ai_giu(nguon) == (VIEC_DA_GIAO, truong)


@pytest.mark.parametrize("mat", ["thoi_lam_truong", "bi_khoa"])
def test_thoi_la_nguoi_chia_hay_bi_khoa_thi_viec_ve_hang(client, mat):
    truong, _, a, vai = _to()
    _nhan("don_hang_ban", vai)
    nguon = _tu_lam("BG-TL-2", truong)

    if mat == "bi_khoa":
        _sua(User, truong, is_active=False)
    else:
        _truong_phong("Phòng nhận việc", a)
    _quet()
    assert _ai_giu(nguon) == (VIEC_CHO, None)


def test_duoc_chia_thuong_ma_doi_vai_thi_ve_hang(client):
    truong, vai_truong, a, vai = _to()
    _nguoi("b")  # còn người giữ vai, trưởng phòng vẫn là người chia
    _nhan("don_hang_ban", vai)
    nguon = _bao_gia("BG-TL-3")
    _lam(may.chia, _mot("lap_don_ban", nguon).id, truong, a)

    _sua(User, a, role_id=vai_truong)
    assert _ai_giu(nguon) == (VIEC_CHO, None)


def test_luot_quet_dung_chung_luat_va_khong_doc_tung_nguoi(client):
    truong, _, _, vai = _to()
    _nhan("don_hang_ban", vai)
    _tu_lam("BG-TL-4", truong)
    cac_truong = [truong]

    def dem() -> int:
        with SessionLocal() as db, _dem_sql() as cau:
            assert may.nguoi_khong_con_giu_duoc(db, 500) == []
        return len(cau)

    mot = dem()
    for i in (2, 3):
        t, _, _, v = _to(str(i))
        _nhan_them(v, t, f"BG-TL-4{i}")
        cac_truong.append(t)
    assert dem() == mot, "số câu đọc tăng theo số người đang giữ việc"

    _sua(User, cac_truong[1], is_active=False)  # chỗ nghe đã đưa việc về hàng, lượt quét không còn gì
    with SessionLocal() as db:
        assert may.nguoi_khong_con_giu_duoc(db, 500) == []


def _nhan_them(vai: int, truong: int, so: str) -> None:
    """Đổi người nhận đơn bán sang vai của tổ khác rồi cho trưởng tổ đó tự làm một việc."""
    from sqlalchemy import update

    from app.models.phan_viec import PhanViecNhan
    from app.services.phan_viec import nghe

    with SessionLocal() as db:
        db.execute(update(PhanViecNhan).values(vai_id=vai))
        db.commit()
    nghe.xoa_nho()
    _tu_lam(so, truong)


# --- người giao: chính người giữ là tự nhận, để trống chỉ còn nghĩa máy giao -------------------


def _giao_boi(nguon: int) -> int | None:
    return _mot("lap_don_ban", nguon).nguoi_giao_id


def _dong_roi_mo_lai(nguon: int) -> None:
    _sua(Quote, nguon, status="converted_to_order")
    _sua(Quote, nguon, status="accepted")


def test_tu_lam_va_tu_chia_cho_minh_thi_nguoi_giao_la_chinh_minh_ke_ca_sau_mo_lai(client):
    truong, _, _, vai = _to()
    _nhan("don_hang_ban", vai)
    nguon = _tu_lam("BG-TL-5", truong)
    with SessionLocal() as db:
        the = xem.mot_viec(db, db.get(User, truong), AuthorizationService(RoleRepository(db)),
                           _mot("lap_don_ban", nguon).id)
    assert the["item"]["assignedBy"]["id"] == truong == the["item"]["assignee"]["id"]
    _dong_roi_mo_lai(nguon)
    assert (_ai_giu(nguon), _giao_boi(nguon)) == ((VIEC_DA_GIAO, truong), truong)

    chinh, _ = _nguoi("chinh")  # vừa giữ vai nhận vừa là trưởng phòng
    _truong_phong("Phòng nhận việc", chinh)
    khac = _bao_gia("BG-TL-6")
    _lam(may.chia, _mot("lap_don_ban", khac).id, chinh, chinh)
    assert _giao_boi(khac) == chinh


def test_duoc_giao_thi_mo_lai_van_la_nguoi_giao_cu(client):
    truong, _, a, vai = _to()
    _nhan("don_hang_ban", vai)
    nguon = _bao_gia("BG-TL-7")
    _lam(may.chia, _mot("lap_don_ban", nguon).id, truong, a)
    _dong_roi_mo_lai(nguon)
    assert (_ai_giu(nguon), _giao_boi(nguon)) == ((VIEC_DA_GIAO, a), truong)


def test_may_giao_thang_cho_truong_phong_ma_mat_vai_thi_ve_hang(client):
    _, vai_truong, a, vai = _to()
    _nguoi("b")
    _truong_phong("Phòng nhận việc", a)  # a vừa giữ vai nhận vừa là trưởng phòng
    _nhan("don_hang_ban", vai, CACH_MOT_NGUOI, a)
    nguon = _bao_gia("BG-TL-8")
    assert (_ai_giu(nguon), _giao_boi(nguon)) == ((VIEC_DA_GIAO, a), None)

    _sua(User, a, role_id=vai_truong)
    assert _ai_giu(nguon) == (VIEC_CHO, None)


def test_nhan_o_hang_chung_roi_mat_vai_thi_ve_hang_neu_khong_phai_nguoi_chia(client):
    _, vai_truong, a, vai = _to()
    _nguoi("b")
    _nhan("don_hang_ban", vai, CACH_AI_RANH)
    nguon = _bao_gia("BG-TL-9")
    _lam(may.nhan, _mot("lap_don_ban", nguon).id, a)
    assert _giao_boi(nguon) == a

    _sua(User, a, role_id=vai_truong)
    assert _ai_giu(nguon) == (VIEC_CHO, None)
