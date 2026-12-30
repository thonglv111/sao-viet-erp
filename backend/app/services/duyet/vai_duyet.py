"""Vai này đang là nguồn duyệt ở bước nào của bản luồng đang chạy (khối chỉ đọc ở trang vai)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ...repositories.duyet_repo import DuyetRepository
from .chung import bay_gio, loai_dang_bat
from .nguon import ToChuc


def vai_dang_duyet(db: Session, vai_id: int) -> dict:
    """`dong`: (loại chứng từ, tên bước) có nguồn là vai này, hoặc trưởng của một đơn vị chỉ đích danh đang
    giữ vai này. Trưởng đơn vị CỦA NGƯỜI GỬI thì tùy chứng từ, không quy được về vai: chỉ báo là có."""
    repo = DuyetRepository(db)
    to_chuc = ToChuc(repo, bay_gio())
    giu = set(to_chuc.giu_vai(str(vai_id)))
    luong = repo.cac_luong()
    dong: list[dict] = []
    co_truong_nguoi_gui = False
    for khoa, loai in loai_dang_bat().items():
        co, ban = luong.get(khoa, (None, None))
        if ban is None or not co.bat:
            continue
        for nut in ban.so_do["nodes"]:
            if nut["kind"] != "step":
                continue
            la_nguon = False
            for s in nut.get("who", []):
                if s["kind"] in ("head", "headChain"):
                    co_truong_nguoi_gui = True
                if str(vai_id) in (str(s.get("role")), str(s.get("alsoRole"))):
                    la_nguon = True
                elif s["kind"] == "unitHead" and not s.get("alsoRole"):
                    truong = to_chuc._truong(int(s["unitId"]))
                    la_nguon = la_nguon or truong in giu
            if la_nguon:
                dong.append({"loai": khoa, "tenLoai": loai.ten, "buoc": nut["title"]})
    return {"dong": dong, "coTruongNguoiGui": co_truong_nguoi_gui}
