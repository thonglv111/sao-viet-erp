"""Bài ghép chạy được ở cả hai bản cài (spec 2026-12-23 mục 10): Sao Việt Nhật để mặc định, và In Hà Phương tắt
KCS, lương, khoán, bật Sản xuất tại xưởng và ghi sản lượng từng người. Các màn chỉ ĐỌC (Theo dõi sản xuất, tiến độ
đơn, Hồ sơ lệnh, Việc của tổ, màn xưởng) phải nói cùng một con số cho bước làm chung."""
from __future__ import annotations

import json

import pytest

from app.config import settings
from app.models.lsx import Lsx
from app.models.order import Order
from app.models.san_xuat import CV_DANG_CHAY
from app.models.san_xuat_san_luong import SanXuatBatchNguoi, SanXuatKetQuaNhanh
from app.repositories.rbac_repo import RoleRepository
from app.services.lenh_sx import ho_so, theo_doi, theo_doi_don
from app.services.rbac_service import AuthorizationService
from app.services.san_xuat import ban_giao, board, san_luong, xuong
from app.models.department import Department
from tests.test_ghep_bai_chia_san_luong import IN, _bai, _chung, _nhan, _rieng, _tran
from tests.test_san_xuat_thuc_thi import _emp, admin, customer, db, lsx_svc, orders  # noqa: F401

HP_TAT = "kcs,luong,khoan,hoa_hong,giao_hang,thue_gia_cong"
HP_BAT = "san_xuat_tai_xuong,san_luong_tung_nguoi"


@pytest.fixture(params=["sao_viet_nhat", "ha_phuong"])
def ban_cai(request, monkeypatch):
    hp = request.param == "ha_phuong"
    monkeypatch.setattr(settings, "phan_he_tat", HP_TAT if hp else "")
    monkeypatch.setattr(settings, "phan_he_bat", HP_BAT if hp else "")
    monkeypatch.setattr(AuthorizationService, "can", lambda *a, **k: True)
    return request.param


def test_ghi_va_sua_so_buoc_chung_o_hai_ban_cai(db, orders, lsx_svc, admin, customer, ban_cai):
    hp = ban_cai == "ha_phuong"
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Bế", "to", "cai"), ("Dán", "cai", "cai")], chung=[0, 1])
    be = _chung(db, bg, "Bế")
    to = db.get(Department, be.department_id)
    a, b = _emp(db, to, "BC-A", ten="Nguyễn Văn An"), _emp(db, to, "BC-B", ten="Trần Thị Bình")
    db.commit()

    def nguoi(x, y):
        return {"so_luong_nguoi": {a.id: x, b.id: y}, "hong_nguoi": {a.id: 0, b.id: 0}} if hp else {}

    in_ = _chung(db, bg, "In")
    be.he_so_quy_doi = 32          # một tờ của bài ra 8 + 12 + 12 con
    db.commit()
    giao = san_luong.tao_batch(db, user=admin, cong_viec_id=in_.id, tong=250, tot=250, **nguoi(150, 100))["ban_giao"]
    if not hp:                     # Sao Việt Nhật: tổ sau bấm nhận; màn xưởng Hà Phương tự nhận
        ban_giao.xac_nhan(db, user=admin, ban_giao_id=giao["ban_giao_id"])
    me = san_luong.tao_batch(db, user=admin, cong_viec_id=be.id, tong=8000, tot=8000,
                             **nguoi(5000, 3000))["batch_id"]
    assert _nhan(db, ids, "Dán") == [2000, 3000, 3000] == _tran(db, ids, "Dán")

    # Sửa một lần ghi đã chia: phần của mọi lệnh đổi theo, số từng người vẫn cộng ra số tổng.
    san_luong.sua_so_me(db, user=admin, batch_id=me, tot=7200, ly_do="đếm lại",
                        **({**nguoi(4000, 3200), "hong": 0} if hp else {}))
    assert _nhan(db, ids, "Dán") == [1800, 2700, 2700] == _tran(db, ids, "Dán")
    kq = db.query(SanXuatKetQuaNhanh).filter_by(batch_id=me).all()
    assert sum(float(k.so_luong) for k in kq) == 7200
    if hp:
        dong = db.query(SanXuatBatchNguoi).filter_by(batch_id=me).all()
        assert {d.employee_id: float(d.so_luong) for d in dong} == {a.id: 4000, b.id: 3200}

    dan = _rieng(db, ids[0], "Dán")
    dan.trang_thai = CV_DANG_CHAY
    db.commit()
    san_luong.tao_batch(db, user=admin, cong_viec_id=dan.id, tong=1800, tot=1800, **nguoi(1800, 0))
    with pytest.raises(ValueError, match="Dán"):
        san_luong.sua_so_me(db, user=admin, batch_id=me, tot=4000, ly_do="giảm quá",
                            **({**nguoi(4000, 0), "hong": 0} if hp else {}))


def test_cac_man_doc_cung_noi_mot_so_cho_buoc_chung(db, orders, lsx_svc, admin, customer, ban_cai):
    hp = ban_cai == "ha_phuong"
    bg, ids = _bai(db, orders, lsx_svc, admin, customer,
                   buoc=[IN, ("Bế", "to", "cai"), ("Dán", "cai", "cai")], chung=[0, 1])
    in_ = _chung(db, bg, "In")
    e = _emp(db, db.get(Department, in_.department_id), "BD-A", ten="Nguyễn Văn An")
    db.commit()
    san_luong.tao_batch(db, user=admin, cong_viec_id=in_.id, tong=250, tot=250,
                        **({"so_luong_nguoi": {e.id: 250}, "hong_nguoi": {e.id: 0}} if hp else {}))
    ma = {i: db.get(Lsx, i).ma for i in ids}

    # Hồ sơ lệnh: ba lệnh cùng thấy bước In của bài với số cả bài.
    for i in ids:
        nut = {n["ten"]: n for n in ho_so.ho_so(db, i, sale_ids=None)["routing"]["nodes"]}
        assert (nut["In"]["lam_ra"], nut["In"]["la_buoc_ghep"], nut["In"]["bai_ghep_ma"]) == (250, True, bg.ma)
        assert nut["Bế"]["la_buoc_ghep"] and not nut["Dán"]["la_buoc_ghep"]

    # Theo dõi sản xuất theo lệnh, theo máy, theo đơn.
    dong = {d["ma"]: d for d in theo_doi.theo_lenh(db, sale_ids=None)["items"]}
    assert set(ma.values()) <= set(dong)
    assert theo_doi.theo_may(db, sale_ids=None)["nhom"] is not None
    for i in ids:
        don = theo_doi_don.chi_tiet_don(db, db.get(Lsx, i).order_id, sale_ids=None)
        lenh = next(x for m in don["mon"] for x in m["lenh"] if x["id"] == i)
        assert [x["ten"] for x in lenh["buoc_ds"]] == ["In", "Bế", "Dán"]
        assert lenh["buoc_ds"][0]["lam_ra"] == 250 and not lenh["chua_giao"]

    # Việc của tổ mở việc chung; màn xưởng mở từng lệnh vẫn thấy đúng việc chung ấy.
    az = AuthorizationService(RoleRepository(db))
    ct = board.chi_tiet_cong_viec(db, admin, az, cong_viec_id=in_.id)
    assert ct["san_luong"]["batches"][0]["tot"] == 250
    if hp:
        for i in ids:
            x = xuong.chi_tiet(db, admin, i)
            assert [(k["ten"], k["cong_viec_id"]) for k in x["buoc"]][0] == ("In", in_.id)
            assert not any(t in json.dumps(x, default=str) for t in ('"don_gia"', '"thanh_tien"', '"luong"'))
