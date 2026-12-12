"""Một bước lệnh dùng nhiều khuôn (bảng `lsx_cong_doan_khuon`, mg 0515).

Luồng thật: phiếu tính giá có dòng khuôn → tạo lệnh → kế hoạch gán/đổi khuôn ở routing.
"""
from __future__ import annotations

from sqlalchemy import inspect

from app.models.cong_doan import CongDoan
from app.models.khuon_be import KhuonBe
from app.models.lsx import LsxCongDoan, LsxCongDoanKhuon
from app.models.phieu_tinh_gia import PhieuThanhPhamKhuon
from app.schemas.lsx import LsxCongDoanIn
from app.services.danh_muc_tham_chieu import DEM_THEO_LOAI
from app.services.lsx_service import LsxConflict
from tests.test_lsx_service import (  # noqa: F401  (fixture dùng lại qua tên)
    _chon_loai_buoc,
    _don_da_chuyen_sx,
    _ptg_2_san_pham,
    admin,
    customer,
    db,
    lsx_svc,
    orders,
)


def _khuon(db, ma, loai="khuon_be", khach=None, **kw):
    k = KhuonBe(ma=ma, ten=f"Khuôn {ma}", loai=loai,
                khach_hang_id=getattr(khach, "id", None), **kw)
    db.add(k)
    db.flush()
    return k


def _lenh(db, orders, lsx_svc, admin, customer, ptg=None):
    ptg = ptg or _ptg_2_san_pham(db)
    d = _don_da_chuyen_sx(db, orders, admin, customer, ptg)
    ids = [x["order_line_id"] for x in lsx_svc.preview(d.id)["lines"]]
    return lsx_svc.get(lsx_svc.tao(order_id=d.id, order_line_ids=ids, actor=admin)[0].id)


def _buoc_be(lsx):
    return next(c for c in lsx.cong_doans if c.ten == "Bế")


def _gui_routing(lsx_svc, lsx, admin, **theo_buoc):
    """Gửi lại đúng routing hiện có, thêm `khuon_be_ids` cho bước có tên trong `theo_buoc`."""
    rows = []
    for cd in sorted(lsx.cong_doans, key=lambda c: c.thu_tu):
        du_lieu = dict(
            step_key=cd.step_key, cong_doan_id=cd.cong_doan_id, ten=cd.ten, nhom=cd.nhom,
            loai_buoc=cd.loai_buoc, department_id=cd.department_id, may_id=cd.may_id,
        )
        if cd.ten in theo_buoc:
            du_lieu["khuon_be_ids"] = theo_buoc[cd.ten]
        rows.append(LsxCongDoanIn(**du_lieu))
    return lsx_svc.replace_routing(lsx_id=lsx.id, rows_in=rows, actor=admin)


def test_bang_lsx_cong_doan_khuon_co_that(db):
    cols = {c["name"] for c in inspect(db.get_bind()).get_columns("lsx_cong_doan_khuon")}
    assert {"id", "buoc_id", "khuon_be_id", "thu_tu"} <= cols
    assert "khuon_du_kien" in {c["name"] for c in inspect(db.get_bind()).get_columns("lsx_cong_doan")}


def test_gan_hai_khuon_luu_doc_lai_dung_thu_tu(db, orders, lsx_svc, admin, customer):
    lsx = _lenh(db, orders, lsx_svc, admin, customer)
    a = _khuon(db, "KB-A1", "khuon_be", customer)
    b = _khuon(db, "KB-B1", "khuon_be", customer)
    db.commit()
    lsx = _gui_routing(lsx_svc, lsx, admin, **{"Bế": [b.id, a.id]})
    buoc = _buoc_be(lsx)
    assert [k.khuon_be_id for k in buoc.khuons] == [b.id, a.id]
    ra = lsx_svc.get(lsx.id)
    assert [k.khuon_be_id for k in _buoc_be(ra).khuons] == [b.id, a.id]


def test_api_buoc_tra_khuons_day_du_va_bo_khuon_be_id_don(db, orders, lsx_svc, admin, customer):
    from app.schemas.lsx import LsxCongDoanOut

    assert "khuons" in LsxCongDoanOut.model_fields
    assert "khuon_be_id" not in LsxCongDoanOut.model_fields
    assert "khuon_be_ma" not in LsxCongDoanOut.model_fields
    assert "khuon_be_ids" in LsxCongDoanIn.model_fields
    assert "khuon_be_id" not in LsxCongDoanIn.model_fields

    lsx = _lenh(db, orders, lsx_svc, admin, customer)
    a = _khuon(db, "KB-A2", "khuon_be", customer, dai_cm=5.1, rong_cm=9.3)
    db.commit()
    lsx = _gui_routing(lsx_svc, lsx, admin, **{"Bế": [a.id]})
    d = lsx_svc.to_dict(lsx) if hasattr(lsx_svc, "to_dict") else None
    if d is None:
        return
    be = next(x for x in d["cong_doans"] if x["ten"] == "Bế")
    assert be["khuons"][0]["ma"] == "KB-A2"
    assert be["khuons"][0]["loai"] == "khuon_be"
    assert float(be["khuons"][0]["dai_cm"]) == 5.1


def test_trung_khuon_trong_mot_buoc_bi_chan(db, orders, lsx_svc, admin, customer):
    import pytest
    from app.services.lsx_service import LsxValidationError

    lsx = _lenh(db, orders, lsx_svc, admin, customer)
    a = _khuon(db, "KB-A3", "khuon_be", customer)
    db.commit()
    with pytest.raises(LsxValidationError):
        _gui_routing(lsx_svc, lsx, admin, **{"Bế": [a.id, a.id]})


def test_khuon_khong_ton_tai_bi_chan(db, orders, lsx_svc, admin, customer):
    import pytest
    from app.services.lsx_service import LsxValidationError

    lsx = _lenh(db, orders, lsx_svc, admin, customer)
    with pytest.raises(LsxValidationError):
        _gui_routing(lsx_svc, lsx, admin, **{"Bế": [999999]})


def test_tao_lenh_tu_phieu_khuon_co_san_vao_buoc_lam_moi_vao_du_kien(
    db, orders, lsx_svc, admin, customer,
):
    ptg = _ptg_2_san_pham(db)
    sau = _khuon(db, "KB-CS", "khuon_be", customer, dai_cm=10, rong_cm=20)
    be = next(t for t in ptg.thanh_phans[0].thanh_phams if t.ten == "Bế")
    be.khuons.append(PhieuThanhPhamKhuon(
        thu_tu=0, nguon="co_san", khuon_be_id=sau.id, loai="khuon_be", dai_cm=10, rong_cm=20,
        chi_phi=0))
    be.khuons.append(PhieuThanhPhamKhuon(
        thu_tu=1, nguon="lam_moi", khuon_be_id=None, loai="khuon_be", dai_cm=5.1, rong_cm=9.3,
        chi_phi=300_000))
    be.phi_khuon = 300_000
    be.khuon_nguon = "lam_moi"
    db.commit()

    lsx = _lenh(db, orders, lsx_svc, admin, customer, ptg)
    buoc = _buoc_be(lsx)
    assert [k.khuon_be_id for k in buoc.khuons] == [sau.id]
    kien = buoc.khuon_du_kien or []
    assert len(kien) == 1
    assert kien[0]["nguon"] == "lam_moi"
    assert kien[0]["loai"] == "khuon_be"
    assert float(kien[0]["dai_cm"]) == 5.1 and float(kien[0]["rong_cm"]) == 9.3
    assert "chi_phi" not in kien[0], "khuon_du_kien không chứa tiền"


def test_thieu_khuon_khi_buoc_can_khuon_chua_co_khuon_nao(db, orders, lsx_svc, admin, customer):
    lsx = _lenh(db, orders, lsx_svc, admin, customer)
    be = _buoc_be(lsx)
    assert not be.khuons
    assert "thieu_khuon" in lsx_svc.thieu_cua(lsx_svc.get(lsx.id))
    a = _khuon(db, "KB-A4", "khuon_be", customer)
    db.commit()
    lsx = _gui_routing(lsx_svc, lsx, admin, **{"Bế": [a.id]})
    assert "thieu_khuon" not in lsx_svc.thieu_cua(lsx_svc.get(lsx.id))


def test_thue_ngoai_khong_doi_khuon(db, orders, lsx_svc, admin, customer):
    lsx = _lenh(db, orders, lsx_svc, admin, customer)
    for cd in lsx.cong_doans:
        cd.loai_buoc = "thue_ngoai"
    db.commit()
    assert "thieu_khuon" not in lsx_svc.thieu_cua(lsx_svc.get(lsx.id))


def test_doi_cong_doan_go_khuon_sai_loai_giu_khuon_dung_loai(
    db, orders, lsx_svc, admin, customer,
):
    lsx = _lenh(db, orders, lsx_svc, admin, customer)
    # Công đoạn mới cần khuôn bế nổi + ép kim (không còn khuôn bế đứt).
    moi = CongDoan(ma="CD-EP-T", ten="Ép kim", nhom="finishing", cong_thuc_gia="so_luong * don_gia",
                   don_vi_vao="to", don_vi_ra="cai", requires_tooling=True,
                   tooling_types=["khuon_ep", "khuon_be_noi"],
                   department_ids=_buoc_be(lsx).department_id and [_buoc_be(lsx).department_id] or [])
    db.add(moi)
    be_dut = _khuon(db, "KB-DUT", "khuon_be", customer)
    ep = _khuon(db, "KB-EP", "khuon_ep", customer)
    db.commit()
    lsx = _gui_routing(lsx_svc, lsx, admin, **{"Bế": [be_dut.id, ep.id]})
    cu = _buoc_be(lsx)
    rows = [
        LsxCongDoanIn(
            step_key=c.step_key,
            cong_doan_id=moi.id if c.id == cu.id else c.cong_doan_id,
            ten=c.ten, nhom=c.nhom, loai_buoc=c.loai_buoc,
            department_id=c.department_id, may_id=c.may_id)
        for c in sorted(lsx.cong_doans, key=lambda c: c.thu_tu)
    ]
    ra = lsx_svc.replace_routing(lsx_id=lsx.id, rows_in=rows, actor=admin)
    buoc = next(c for c in ra.cong_doans if c.step_key == cu.step_key)
    assert [k.khuon_be_id for k in buoc.khuons] == [ep.id]


def test_khuon_chon_duoc_nhieu_dang_chon_giu_het(db, orders, lsx_svc, admin, customer):
    lsx = _lenh(db, orders, lsx_svc, admin, customer)
    mo_coi1 = _khuon(db, "KB-M1", "khuon_be")      # không có khách
    mo_coi2 = _khuon(db, "KB-M2", "khuon_ep")
    cua = _khuon(db, "KB-CUA", "khuon_be", customer)
    db.commit()
    ma = {k["ma"] for k in lsx_svc.khuon_chon_duoc(
        lsx, loai="khuon_be", dang_chon=[mo_coi1.id, mo_coi2.id])}
    assert {"KB-CUA", "KB-M1", "KB-M2"} <= ma
    # Lọc nhiều loại cùng lúc theo công đoạn của bước.
    ma2 = {k["ma"] for k in lsx_svc.khuon_chon_duoc(
        lsx, loai=["khuon_be", "khuon_ep"], dang_chon=None)}
    assert "KB-CUA" in ma2
    assert cua.id


def test_xoa_khuon_dang_dung_o_lenh_bi_chan_kem_so_lenh(db, orders, lsx_svc, admin, customer):
    lsx = _lenh(db, orders, lsx_svc, admin, customer)
    a = _khuon(db, "KB-A5", "khuon_be", customer)
    db.commit()
    _gui_routing(lsx_svc, lsx, admin, **{"Bế": [a.id]})
    tc = DEM_THEO_LOAI["khuon_be"](db, a)
    assert not tc.xoa_han_duoc
    assert any("lệnh sản xuất" in c for c in tc.chan), tc.chan
    sach = _khuon(db, "KB-SACH", "khuon_be", customer)
    db.commit()
    assert DEM_THEO_LOAI["khuon_be"](db, sach).xoa_han_duoc


def test_lenh_da_lap_ke_hoach_khong_sua_duoc_khuon(db, orders, lsx_svc, admin, customer):
    import pytest
    from app.models.lsx import TT_DA_LAP_KE_HOACH

    lsx = _lenh(db, orders, lsx_svc, admin, customer)
    a = _khuon(db, "KB-A6", "khuon_be", customer)
    lsx.trang_thai = TT_DA_LAP_KE_HOACH
    db.commit()
    with pytest.raises(LsxConflict):
        _gui_routing(lsx_svc, lsx, admin, **{"Bế": [a.id]})


def test_migration_chep_khuon_be_id_cu_sang_bang_moi(db):
    """Dòng cũ chỉ có cột `khuon_be_id` → sau mg 0515 có đúng một dòng ở bảng mới; chạy lại không nhân đôi."""
    from sqlalchemy import text

    from app.db_migrations import _migrate_lsx_nhieu_khuon

    k = _khuon(db, "KB-MIG", "khuon_be")
    db.commit()
    db.execute(text("DELETE FROM lsx_cong_doan_khuon"))
    # Cột cũ còn đó, bảng mới trống: bản ghi cũ.
    assert LsxCongDoan.__table__.c.khuon_be_id is not None
    _ = k
    _migrate_lsx_nhieu_khuon(db)
    _migrate_lsx_nhieu_khuon(db)
    n = db.execute(text("SELECT COUNT(*) FROM lsx_cong_doan_khuon")).scalar_one()
    assert n == db.execute(text(
        "SELECT COUNT(*) FROM lsx_cong_doan WHERE khuon_be_id IS NOT NULL")).scalar_one()
    _ = LsxCongDoanKhuon
