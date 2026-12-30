"""Công việc › Duyệt: cùng dữ liệu với Hộp thư, bày thành bảng chia trang ở máy chủ (`approvals-tab.tsx` của
qt-mold). Ba chế độ: chờ tôi duyệt, tôi đã gửi, đã xong. Không ai thấy việc của ai."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..repositories.duyet_repo import DuyetRepository
from ..repositories.hop_thu_repo import HopThuRepository
from ..repositories.tim_khong_dau import bo_dau
from .duyet import luot_chay
from .duyet.chung import bang_ten, bay_gio, loai_dang_bat

CHE_DO = ("waiting", "sent", "handled")
SAP = ("time", "number", "sender")


def bang(db: Session, user, *, view: str, loai: str | None, tre: bool, q: str, tinh_trang: str, sap: str,
         giam: bool, trang: int, co: int) -> dict:
    view = view if view in CHE_DO else "waiting"
    bat, repo, luc = loai_dang_bat(), HopThuRepository(db), bay_gio()
    ten = bang_ten(bat)
    khoa = [k for k in bat if loai in (None, "", k)]
    co, trang = max(1, min(co, 100)), max(1, trang)
    chung = dict(tu_khoa=bo_dau(q).split(), sap=sap if sap in SAP else "time", giam=giam,
                 bo_qua=(trang - 1) * co, limit=co)
    nguoi = luot_chay.nguoi_theo_ma(DuyetRepository(db), luc)
    if view == "sent":
        dong, tong = repo.luot_trang(user.id, ten, loai=khoa, tinh_trang=tinh_trang, **chung)
        items = luot_chay.dong_luot_gui(db, bat, user, dong, nguoi)
    else:
        da_xong = view == "handled"
        dong, tong = repo.viec_trang(user.id, ten, da_xong=da_xong, loai=khoa,
                                     tre_luc=luc if tre and not da_xong else None,
                                     tinh_trang=tinh_trang if da_xong else "", **chung)
        items = luot_chay.dong_viec_cua(db, bat, dong, nguoi, luc)
    cho, _tre = DuyetRepository(db).dem_viec_cho(user.id, list(bat), luc)
    return {"items": items, "total": tong, "page": trang, "size": co,
            "counts": {"waiting": cho, "sent": repo.so_luot_dang_chay(user.id, list(bat))},
            "types": [{"type": k, "title": v.ten} for k, v in bat.items()]}
