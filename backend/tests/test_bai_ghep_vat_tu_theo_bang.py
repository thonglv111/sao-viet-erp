"""Vật tư của bài ghép đi theo SỐ CỦA BẢNG CÔNG ĐOẠN, giấy của bài chỉ tính một lần.

Lệnh có hàng dư trong bài chạy nhiều tờ hơn số đặt của chính nó, nên vật tư MÁY tính ở bước riêng phải
theo số tờ bài giao xuống. Số đã lưu ở bước lệnh không đổi: lệnh rời bài là về đúng số của mình.
"""
from __future__ import annotations

import pytest

from app.models.lsx import LsxCongDoanVatTu
from app.models.vat_lieu_kho import VatTuInAn
from app.services.dong_giay import ban_do_tram
from app.services.san_xuat.snapshot import _SoPhatHanh, _hanh_ly, _vat_tu
from app.models.bai_ghep_cong_doan import BaiGhepCongDoanMap
from tests.test_bai_ghep_chuan_bi_giay import _chung, _gop_in, _hai_lenh, _theo
from tests.test_bai_ghep_service import bg_svc  # noqa: F401
from tests.test_ke_hoach_vat_tu import svc  # noqa: F401
from tests.test_lsx_service import admin, customer, db, lsx_svc, orders  # noqa: F401


def _bai_co_du(db, orders, lsx_svc, bg_svc, admin, customer):
    """Hộp A đặt 5.000, hộp B đặt 3.000, mỗi lệnh 1 con ⇒ bài chạy theo A, B dư."""
    a, b = _hai_lenh(db, orders, lsx_svc, admin, customer)
    mang = VatTuInAn(ma="VT-MANG", ten="Màng", don_vi_gia="kg", active=True,
                     cong_thuc_dinh_muc="sl_vao * so_con / 100")  # số con là của BÀI
    db.add(mang)
    db.flush()
    for l in (a, b):
        cd = _theo(db, lsx_svc.get(l.id), "CD-CAN-BG")
        cd.vat_tus.append(LsxCongDoanVatTu(
            hang_loai="vat_tu", vat_tu_id=mang.id, vat_tu_ma_snapshot=mang.ma, vat_tu_ten_snapshot=mang.ten,
            don_vi_snapshot="kg", so_luong=float(cd.so_luong_vao) / 100, thu_tu=1, tu_dong=True))
    db.commit()
    bg = bg_svc.tao(lsx_ids=[a.id, b.id], actor=admin)
    for tv in list(bg_svc._get(bg.id).thanh_viens):
        bg_svc.sua_thanh_vien(bai_ghep_id=bg.id, thanh_vien_id=tv.id, so_con_tren_to=1, actor=admin)
    _gop_in(db, bg_svc, lsx_svc, admin, bg, a, b)
    return bg, lsx_svc.get(a.id), lsx_svc.get(b.id)


def test_vat_tu_buoc_rieng_theo_so_cua_bang(db, orders, lsx_svc, bg_svc, svc, admin, customer):
    bg, a, b = _bai_co_du(db, orders, lsx_svc, bg_svc, admin, customer)
    bang = {n["lsx_id"]: {x["step_key"]: x["so_luong_vao"] for x in n["buoc"]}
            for n in bg_svc.so_do(bg_svc._get(bg.id))["nhanh"]}
    can_b = _theo(db, b, "CD-CAN-BG")
    assert bang[b.id][can_b.step_key] > float(can_b.so_luong_vao)          # B nhận theo số tờ bài chạy
    luu = [float(v.so_luong) for v in can_b.vat_tus]

    items = svc.vat_tu_hieu_luc(bg.id)["items"]
    mang = next(i for i in items if i["hang_ma"] == "VT-MANG")
    theo_lenh = {r["lsx_id"]: r["nhu_cau"] for r in mang["dong"]}
    assert theo_lenh[b.id] == pytest.approx(bang[b.id][can_b.step_key] / 100, abs=0.001)
    assert theo_lenh[a.id] == pytest.approx(
        bang[a.id][_theo(db, a, "CD-CAN-BG").step_key] / 100, abs=0.001)
    # Ngăn chi tiết bước hiện cùng số; bản lưu ở bước lệnh giữ nguyên.
    ct = lsx_svc.detail_dict(lsx_svc.get(b.id))
    o = next(c for c in ct["cong_doans"] if c["step_key"] == can_b.step_key)
    assert [v["so_luong"] for v in o["vat_tus"] if v["vat_tu_ma"] == "VT-MANG"] == [theo_lenh[b.id]]
    assert o["sl_vao_bai"] == bang[b.id][can_b.step_key]                     # dòng "tính trên" cùng số
    db.expire_all()
    assert [float(v.so_luong) for v in _theo(db, lsx_svc.get(b.id), "CD-CAN-BG").vat_tus] == luu


def test_giay_cua_bai_chi_tinh_mot_lan_du_lenh_con_dong_giay_rieng(db, orders, lsx_svc, bg_svc, svc,
                                                                    admin, customer):
    bg, a, b = _bai_co_du(db, orders, lsx_svc, bg_svc, admin, customer)
    # Bản lưu cũ: bài chỉ gộp In, bước tề vẫn riêng từng lệnh và còn dòng giấy của lệnh.
    chung_te = _chung(db, bg)[0]
    db.query(BaiGhepCongDoanMap).filter_by(bai_ghep_cong_doan_id=chung_te.id).delete()
    db.delete(chung_te)
    db.commit()
    assert any(v.hang_loai == "giay" for v in _theo(db, lsx_svc.get(a.id), "TGI").vat_tus)

    giay_rows = [r for i in svc.vat_tu_hieu_luc(bg.id)["items"] if i["hang_loai"] == "giay" for r in i["dong"]]
    assert [r["pham_vi"] for r in giay_rows] == ["bai_ghep"]


def test_the_viec_phat_hanh_chup_dinh_muc_theo_so_cua_bai(db, orders, lsx_svc, bg_svc, svc, admin,
                                                          customer):
    bg, a, b = _bai_co_du(db, orders, lsx_svc, bg_svc, admin, customer)
    can_b = _theo(db, b, "CD-CAN-BG")
    so = _SoPhatHanh(db)
    hanh_ly = _hanh_ly(so, can_b, lsx_id=b.id, bai_ghep_id=None, tram=ban_do_tram(db))
    mang = next(i for i in svc.vat_tu_hieu_luc(bg.id)["items"] if i["hang_ma"] == "VT-MANG")
    nhu_cau = next(r["nhu_cau"] for r in mang["dong"] if r["lsx_id"] == b.id)
    assert [v["so_luong"] for v in _vat_tu(can_b, hanh_ly["vat_tu_theo_bang"])] == [nhu_cau]
