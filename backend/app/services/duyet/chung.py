"""Vài thứ nhỏ các dịch vụ của `/api/duyet` dùng chung."""
from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone

from ...repositories.duyet_repo import DuyetRepository
from . import dang_ky
from .dang_ky import LoaiDuyet, LoiDuyet


GIO_VN = timezone(timedelta(hours=7))


def xem_duoc(db, user, loai: LoaiDuyet, ids: list[int]) -> set[int]:
    """Chứng từ nào người này được thấy: đã gửi hay đã giữ việc duyệt của nó, hoặc vốn đọc được chứng từ."""
    if not ids:
        return set()
    lien_quan = DuyetRepository(db).lien_quan_trong(user.id, loai.khoa, ids)
    con = [i for i in ids if i not in lien_quan]
    return lien_quan | (loai.xem_duoc_nhieu(db, user, con) if con else set())


def bay_gio() -> datetime:
    return datetime.now(timezone.utc)


def utc(luc: datetime | None) -> datetime | None:
    return luc if luc is None or luc.tzinfo else luc.replace(tzinfo=timezone.utc)  # SQLite bỏ múi giờ


def iso(luc: datetime | None) -> str | None:
    return None if luc is None else utc(luc).isoformat()


def ma_so(chu, code: str = "NOT_FOUND", cau: str = "Không tìm thấy.") -> int:
    try:
        return int(chu)
    except (TypeError, ValueError):
        raise LoiDuyet(code, cau, 404) from None


def bang_ten(bat: dict) -> dict[tuple[str, str], str]:
    """`{(loại, đầu mã): tên}` của một phiếu, đầu mã cụ thể đứng trước đầu mã rỗng: cho câu SQL tính đúng
    như `ten_cua`."""
    return {(k, p): t for k, v in bat.items() for p, t in (*v.ten_theo_tien_to, ("", v.ten_don or v.ten))}


def loai_dang_bat() -> dict[str, LoaiDuyet]:
    return {x.khoa: x for x in dang_ky.tat_ca() if x.dang_bat()}


def loai_cua(khoa: str) -> LoaiDuyet:
    loai = dang_ky.lay(khoa)
    if not loai.dang_bat():
        raise LoiDuyet("TYPE_NOT_FOUND", "Loại chứng từ này đang tắt.", 404)
    return loai


def dong_con_tro(*phan) -> str:
    return base64.urlsafe_b64encode(json.dumps(phan).encode()).decode()


def mo_con_tro(chu: str | None) -> tuple[datetime, int] | None:
    """Con trỏ hỏng thì đọc lại từ đầu."""
    if not chu:
        return None
    try:
        luc, ma = json.loads(base64.urlsafe_b64decode(chu.encode()))
        return datetime.fromisoformat(luc), int(ma)
    except (ValueError, TypeError):
        return None
