"""Câu đọc cho việc dựng luồng duyệt ban đầu và mở lượt cho chứng từ đang chờ. Chạy trong migration nên
chỉ đọc đích danh cột, không đọc cả đối tượng."""
from __future__ import annotations

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from ..models.duyet import DuyetLuong, DuyetLuot
from ..models.role import RolePermission


def co_bang_duyet(db: Session, cot: str | None = None) -> bool:
    """Đọc trước lệnh ghi đầu tiên: bảng duyệt, bảng quyền (và cột ô duyệt) đã có chưa."""
    nhin = inspect(db.connection())
    bang = set(nhin.get_table_names())
    if not {"duyet_luong", "duyet_luong_ban", "role_permissions"} <= bang:
        return False
    return cot is None or cot in {c["name"] for c in nhin.get_columns("role_permissions")}


def vai_co_o(db: Session, module: str, cot: str) -> list[tuple[int, str]]:
    """`(vai, phạm vi của dòng quyền)` của các vai đang được tích ô `cot` ở màn `module`."""
    bang = RolePermission.__table__
    cau = select(bang.c.role_id, bang.c.scope).where(bang.c.module_key == module, bang.c[cot].is_(True))
    return [(r, s) for r, s in db.execute(cau.order_by(bang.c.role_id))]


def pham_vi_rong_nhat(db: Session, role_id: int, modules: tuple[str, ...]) -> str:
    """Phạm vi rộng nhất vai này có trên các màn đọc được chứng từ; không có màn nào thì "own"."""
    bang = RolePermission.__table__
    co = set(db.scalars(select(bang.c.scope).where(
        bang.c.role_id == role_id, bang.c.module_key.in_(modules), bang.c.can_read.is_(True))))
    return "all" if "all" in co else "department" if "department" in co else "own"


def da_co_luong(db: Session, loai: str) -> int | None:
    bang = DuyetLuong.__table__
    return db.scalar(select(bang.c.id).where(bang.c.loai == loai))


def chua_co_luot_chay(db: Session, model, loai: str, trang_thai: str) -> list[tuple[int, int | None]]:
    """`(mã, người lập)` của chứng từ đang ở `trang_thai` mà không có lượt nào đang chạy."""
    nguoi = model.created_by if hasattr(model, "created_by") else model.created_by_user_id
    dang_chay = select(DuyetLuot.ban_ghi_id).where(DuyetLuot.loai == loai, DuyetLuot.trang_thai == "running")
    cau = select(model.id, nguoi).where(model.status == trang_thai, model.id.not_in(dang_chay))
    return [(i, u) for i, u in db.execute(cau.order_by(model.id))]
