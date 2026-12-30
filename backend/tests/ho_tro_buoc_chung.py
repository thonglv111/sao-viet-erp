"""Dựng bước chung cho test đứng ở `BaiGhepService` (tầng tính số, sơ đồ, xếp lịch).

Bài thật do `GhepBaiService` ghép và máy tự gộp cả đoạn chung. Các test này cần một bài có ĐÚNG
bước chung mình chỉ định, nên dựng bằng chính hàm tạo bước chung của máy rồi tính lại số.
"""
from __future__ import annotations

from app.models.bai_ghep_cong_doan import BaiGhepCongDoanMap
from app.services.ghep_bai.dong_bo import _tao_buoc_chung


def gop_buoc(svc, *, bai_ghep_id: int, step_keys: list[str], actor=None):
    bg = svc._get(bai_ghep_id)
    theo_key = {cd.step_key: (lsx, cd)
                for lsx in svc._lsx_map(bg).values() for cd in lsx.cong_doans}
    nhom = [theo_key[k] for k in step_keys]
    chung = _tao_buoc_chung(svc, bg, nhom)
    svc.db.flush()
    for lsx, cd in nhom:
        svc.db.add(BaiGhepCongDoanMap(
            bai_ghep_cong_doan_id=chung.id, lsx_id=lsx.id, lsx_step_key=cd.step_key))
    svc.db.flush()
    svc._dung_khau_chuan_bi_bai(bg)
    svc._sap_lai_thu_tu(bg)
    svc._tinh_lai(bg)
    svc._mark_nhap(bg)
    svc.db.commit()
    return svc._get(bg.id)
