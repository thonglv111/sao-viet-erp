"""Tổ thấy và nhận nhiều khuôn của một bước (Task 6, kế hoạch bốn loại khuôn).

`khuon_json` của việc trước đây là một dict (một khuôn), nay là list. Việc đã phát hành TRƯỚC khi
nâng cấp vẫn mang dict cũ: hiện, nhận, bắt đầu, trả đều phải còn chạy.
"""
from __future__ import annotations

import pytest

from app.models.khuon_be import KhuonBe
from app.models.san_xuat import CV_DANG_CHAY, SanXuatCongViec
from app.services.san_xuat import board, release, thuc_thi
from app.services.san_xuat.khuon import ds_khuon
from tests.test_san_xuat_release import _hai_lsx_san_sang, _steps
from tests.test_san_xuat_thuc_thi import (  # noqa: F401  (fixture dùng lại qua tên)
    _emp,
    _mot_cv,
    admin,
    customer,
    db,
    lsx_svc,
    orders,
)

DAO_CU = {"id": 1, "ma": "KB-0001", "ten": "Dao bế hộp A", "loai": "khuon_be"}


def _cv_voi(db, orders, lsx_svc, admin, customer, khuon_json, ma):
    to, cv = _mot_cv(db, orders, lsx_svc, admin, customer, ma=ma)
    cv.khuon_json = khuon_json
    db.commit()
    thuc_thi.phan_cong(db, user=admin, cong_viec_id=cv.id, employee_id=_emp(db, to, f"NV-{ma}").id)
    return cv


def _hai_khuon():
    return [
        {"id": 1, "ma": "KB-0001", "ten": "Dao bế hộp A", "loai": "khuon_be",
         "dai_cm": 10.0, "rong_cm": 20.0},
        {"id": 2, "ma": "KE-0002", "ten": "Khuôn ép kim logo", "loai": "khuon_ep",
         "dai_cm": 5.1, "rong_cm": 9.3},
    ]


def test_ds_khuon_doc_ca_list_moi_va_dict_cu():
    cv = type("CV", (), {})()
    cv.khuon_json = None
    assert ds_khuon(cv) == []
    cv.khuon_json = {}
    assert ds_khuon(cv) == []
    cv.khuon_json = DAO_CU
    assert [k["ma"] for k in ds_khuon(cv)] == ["KB-0001"]
    cv.khuon_json = _hai_khuon()
    assert [k["ma"] for k in ds_khuon(cv)] == ["KB-0001", "KE-0002"]


def test_phat_hanh_buoc_hai_khuon_anh_chup_co_hai(db, orders, lsx_svc, admin, customer):
    a, _b = _hai_lsx_san_sang(db, orders, lsx_svc, admin, customer)
    k1 = KhuonBe(ma="KB-0101", ten="Khuôn bế A", loai="khuon_be", dai_cm=10, rong_cm=20)
    k2 = KhuonBe(ma="KE-0102", ten="Khuôn ép B", loai="khuon_ep", dai_cm=5.1, rong_cm=9.3)
    db.add_all([k1, k2])
    db.flush()
    buoc = _steps(db, a.id)[0]
    buoc.dat_khuons([k1.id, k2.id])
    db.flush()

    goi = release.phat_hanh(db, lsx_ids={a.id}, actor=admin)
    db.commit()
    cv = db.query(SanXuatCongViec).filter_by(goi_id=goi.id, step_key=buoc.step_key).one()
    assert isinstance(cv.khuon_json, list)
    assert [k["ma"] for k in cv.khuon_json] == ["KB-0101", "KE-0102"]
    assert set(cv.khuon_json[0]) == {"id", "ma", "ten", "loai", "dai_cm", "rong_cm"}
    # Chưa ai nhận: cột nhận trống, đúng thứ sẽ chặn nút Bắt đầu.
    assert cv.khuon_nhan_luc is None and cv.khuon_tra_luc is None


def test_api_viec_tra_khuons_la_list_day_du(db, orders, lsx_svc, admin, customer):
    cv = _cv_voi(db, orders, lsx_svc, admin, customer, _hai_khuon(), "TO-NK-API")
    d = board._item_dict(cv, {}, {}, {}, {})
    assert [k["ma"] for k in d["khuons"]] == ["KB-0001", "KE-0002"]
    assert "khuon" not in d


def test_mot_lan_nhan_mo_cong_bat_dau_cho_ca_bo(db, orders, lsx_svc, admin, customer):
    cv = _cv_voi(db, orders, lsx_svc, admin, customer, _hai_khuon(), "TO-NK-NHAN")
    thuc_thi.nhan_khuon(db, user=admin, cong_viec_id=cv.id)
    assert cv.khuon_nhan_luc is not None and cv.khuon_nhan_by_id == admin.id
    res = thuc_thi.bat_dau(db, user=admin, cong_viec_id=cv.id)
    assert res["trang_thai"] == CV_DANG_CHAY


def test_cau_chan_liet_ke_ma_cac_khuon(db, orders, lsx_svc, admin, customer):
    cv = _cv_voi(db, orders, lsx_svc, admin, customer, _hai_khuon(), "TO-NK-CHAN")
    with pytest.raises(ValueError) as e:
        thuc_thi.bat_dau(db, user=admin, cong_viec_id=cv.id)
    assert "KB-0001" in str(e.value) and "KE-0002" in str(e.value)


def test_nhan_lan_hai_bi_tu_choi(db, orders, lsx_svc, admin, customer):
    cv = _cv_voi(db, orders, lsx_svc, admin, customer, _hai_khuon(), "TO-NK-HAI")
    thuc_thi.nhan_khuon(db, user=admin, cong_viec_id=cv.id)
    with pytest.raises(ValueError, match="đã được xác nhận"):
        thuc_thi.nhan_khuon(db, user=admin, cong_viec_id=cv.id)


# Điều dễ sai 2: việc đã phát hành với khuon_json dạng dict cũ.
def test_viec_cu_khuon_json_dict_hien_nhan_bat_dau_tra_deu_duoc(
    db, orders, lsx_svc, admin, customer,
):
    cv = _cv_voi(db, orders, lsx_svc, admin, customer, dict(DAO_CU), "TO-NK-CU")
    assert [k["ma"] for k in ds_khuon(cv)] == ["KB-0001"]
    with pytest.raises(ValueError, match="KB-0001"):
        thuc_thi.bat_dau(db, user=admin, cong_viec_id=cv.id)   # chưa nhận ⇒ chặn, nêu mã
    thuc_thi.nhan_khuon(db, user=admin, cong_viec_id=cv.id)
    assert thuc_thi.bat_dau(db, user=admin, cong_viec_id=cv.id)["trang_thai"] == CV_DANG_CHAY
    thuc_thi.tra_khuon(db, user=admin, cong_viec_id=cv.id)
    assert cv.khuon_tra_luc is not None


def test_viec_cu_dict_api_van_ra_khuons(db, orders, lsx_svc, admin, customer):
    cv = _cv_voi(db, orders, lsx_svc, admin, customer, dict(DAO_CU), "TO-NK-CU2")
    d = board._item_dict(cv, {}, {}, {}, {})
    assert [k["ma"] for k in d["khuons"]] == ["KB-0001"]
