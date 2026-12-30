"""Nhắc trước ở màn Quy trình duyệt: bước nào đang không ra người duyệt, thiếu gì, khai ở đâu.

Dùng đúng hàm tìm người lúc gửi (`ToChuc.nguoi_cua_buoc`), thử lần lượt từng đơn vị đang có người. Chỉ nhắc,
không chặn lưu hay bật. Không tính người theo ô của phiếu (phải có phiếu mới biết) và không xét điều kiện rẽ
nhánh, nên bước chỉ dành cho một số đơn vị vẫn được thử với mọi đơn vị.
"""
from __future__ import annotations

from collections.abc import Mapping

from sqlalchemy.orm import Session

from ...repositories.duyet_repo import DuyetRepository
from . import so_do
from .chung import bay_gio, loai_cua
from .dang_ky import BanGhiDuyet
from .nguon import ToChuc

_KE = 3


def _ke(ten: list[str]) -> str:
    if len(ten) <= _KE:
        return ", ".join(ten)
    return f"{', '.join(ten[:_KE])} và {len(ten) - _KE} đơn vị nữa"


def _cau(nguon: Mapping, don_vi: list[str], vai: dict[str, str], phong: dict[int, str]) -> str | None:
    """Một nguồn không ra ai ở các đơn vị `don_vi`: thiếu gì và khai ở đâu."""
    kind = nguon["kind"]
    them = vai.get(str(nguon.get("alsoRole") or ""))
    if kind == "role":
        ten = vai.get(str(nguon["role"]))
        if ten is None:  # vai đã bị xóa: lỗi của sơ đồ, màn đã báo riêng
            return None
        dau = f"{_ke(don_vi)} chưa có người giữ vai {ten}" if nguon.get("scope") else f"Vai {ten} chưa có người"
        return f"{dau}. Gán ở màn Phòng ban, tab Nhân sự."
    if kind not in ("head", "headChain", "unitHead"):
        return None
    if kind == "unitHead":
        ten_don_vi = phong.get(int(nguon["unitId"])) if str(nguon["unitId"]).isdigit() else None
        if ten_don_vi is None:
            return None
        don_vi = [ten_don_vi]
    if them:
        return f"Trưởng đơn vị của {_ke(don_vi)} chưa giữ vai {them}. Gán ở màn Phòng ban, tab Nhân sự."
    return f"{_ke(don_vi)} chưa có trưởng đơn vị. Khai ở màn Phòng ban."


def thieu_nguoi(db: Session, khoa: str, dinh_nghia: Mapping | None) -> list[dict]:
    """Số câu đọc không đổi theo số bước: tổ chức đọc một lần cho cả sơ đồ."""
    loai, repo = loai_cua(khoa), DuyetRepository(db)
    truong = so_do.bang_truong(loai.cac_truong())
    to_chuc = ToChuc(repo, bay_gio())
    cay = repo.cay_phong()
    ten_phong = {i: t for i, t, _c, _h in cay}
    vai = {str(i): ten for i, ten, _p in repo.cac_vai()}
    co_nguoi = {phong for _i, _t, _v, phong, bat in repo.nguoi_dung() if bat}
    don_vi = [i for i, *_ in cay if i in co_nguoi] or [None]
    ra = []
    nodes = (dinh_nghia or {}).get("nodes")
    for nut in (nodes if isinstance(nodes, list) else [])[:so_do.GIOI_HAN["nodes"]]:
        if not isinstance(nut, Mapping) or nut.get("kind") != "step" or not isinstance(nut.get("who"), list):
            continue
        try:
            who = [so_do.chuan_hoa_nguon(s, truong, "who") for s in nut["who"][:so_do.GIOI_HAN["sources"]]]
        except so_do.LoiSoDo:  # bước đang dựng dở
            continue
        if not who or any(s["kind"] == "field" for s in who):
            continue
        thieu = [p for p in don_vi if not to_chuc.nguoi_cua_buoc(
            {"who": who}, BanGhiDuyet(gia_tri={}, so=None, nguoi_lap_id=0, dung_ten_id=None, phong_id=p,
                                      doi_tac=None, so_tien=None), 0)]
        if not thieu:
            continue
        ten = [ten_phong[p] for p in thieu if p in ten_phong] or ["Đơn vị của người gửi"]
        cau = list(dict.fromkeys(c for s in who if (c := _cau(s, ten, vai, ten_phong))))
        if not cau:
            continue
        bo = nut.get("whenEmpty") == "skip"
        if bo:
            cau.append("Bước này sẽ được bỏ qua.")
        ra.append({"node": str(nut.get("id") or ""), "title": str(nut.get("title") or ""), "skip": bo,
                   "message": " ".join(cau)})
    return ra
