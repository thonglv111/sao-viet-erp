"""Dòng khuôn của bước trong phiếu tính giá (12/12/2026).

Một bước dùng được nhiều khuôn, mỗi dòng là khuôn CÓ SẴN (chỉ đích danh khuôn của khách, không tính
tiền) hoặc khuôn LÀM MỚI (gõ tiền từng cái). Engine vẫn chỉ đọc `phi_khuon` của bước như trước, nên
việc ở đây là máy chủ chốt `phi_khuon` + `khuon_nguon` từ các dòng, không tin số client gửi.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models.khuon_be import LOAI_KHUON
from ..models.phieu_tinh_gia import PhieuThanhPhamKhuon, PhieuTinhGia
from ..repositories.khuon_be_repo import KhuonBeRepository

CO_SAN = "co_san"
LAM_MOI = "lam_moi"


class KhuonKhongThuocKhach(ValueError):
    pass


def chot_buoc(du_lieu: dict, khuons: list[dict]) -> list[PhieuThanhPhamKhuon]:
    """Ghi `phi_khuon`, `khuon_nguon` vào `du_lieu` của bước theo các dòng khuôn; trả các dòng ORM."""
    dong: list[PhieuThanhPhamKhuon] = []
    for i, k in enumerate(khuons):
        moi = k.get("nguon") == LAM_MOI
        loai = k.get("loai")
        dong.append(PhieuThanhPhamKhuon(
            thu_tu=i,
            nguon=LAM_MOI if moi else CO_SAN,
            khuon_be_id=None if moi else k.get("khuon_be_id"),
            loai=loai if loai in LOAI_KHUON else None,
            dai_cm=k.get("dai_cm"),
            rong_cm=k.get("rong_cm"),
            chi_phi=(k.get("chi_phi") or 0) if moi else 0,
        ))
    du_lieu["phi_khuon"] = sum(float(d.chi_phi) for d in dong)
    if any(d.nguon == LAM_MOI for d in dong):
        du_lieu["khuon_nguon"] = LAM_MOI
    elif dong or du_lieu.get("khuon_nguon") == CO_SAN:
        # Tick "Có sẵn" mà khách chưa khai khuôn nào vẫn là một câu trả lời hợp lệ.
        du_lieu["khuon_nguon"] = CO_SAN
    else:
        du_lieu["khuon_nguon"] = None
    return dong


def _dong_co_san(p: PhieuTinhGia):
    for tp in p.thanh_phans:
        for buoc in tp.thanh_phams:
            for d in buoc.khuons:
                if d.nguon == CO_SAN:
                    yield buoc, d


def kiem_khuon_cua_khach(db: Session, p: PhieuTinhGia) -> None:
    """Khuôn có sẵn phải đúng là của khách trên phiếu. Đạt thì chụp loại và kích thước từ danh mục."""
    cap = list(_dong_co_san(p))
    if not cap:
        return
    theo_id = KhuonBeRepository(db).theo_ids({d.khuon_be_id for _, d in cap if d.khuon_be_id})
    for _, d in cap:
        k = theo_id.get(d.khuon_be_id)
        if k is None:
            raise KhuonKhongThuocKhach("Khuôn có sẵn không còn trong danh mục. Chọn lại khuôn.")
        if p.customer_id is None or k.khach_hang_id != p.customer_id:
            raise KhuonKhongThuocKhach(f"Khuôn {k.ma} không phải của khách trên phiếu. Chọn lại khuôn.")
        d.loai, d.dai_cm, d.rong_cm = k.loai, k.dai_cm, k.rong_cm


def bo_khuon_khach_khac(db: Session, p: PhieuTinhGia) -> None:
    """Đổi khách ở đầu phiếu: gỡ khuôn có sẵn của khách cũ (dòng có sẵn không mang tiền)."""
    cap = list(_dong_co_san(p))
    if not cap:
        return
    theo_id = KhuonBeRepository(db).theo_ids({d.khuon_be_id for _, d in cap if d.khuon_be_id})
    for buoc, d in cap:
        k = theo_id.get(d.khuon_be_id)
        if k is None or k.khach_hang_id != p.customer_id:
            buoc.khuons.remove(d)
