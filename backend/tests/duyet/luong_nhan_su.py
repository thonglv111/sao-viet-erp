"""Luồng duyệt đơn nhân sự cho test: một bước, gồm các vai đang có ô duyệt của màn đó.

Vai phạm vi Tất cả được tự duyệt đơn của mình; vai phạm vi phòng chỉ duyệt đơn thuộc phòng mình (và
phòng con), không tự duyệt. Đúng hành vi của trước khi có luồng cấu hình. Gọi lại được (ghi bản mới),
dùng khi test tạo thêm vai sau lúc khởi động.
"""
from __future__ import annotations

from sqlalchemy import select

from app.db import SessionLocal
from app.models.duyet import DuyetLuong, DuyetLuongBan
from app.models.role import RolePermission
from app.models.user import User
from app.services.duyet import dang_ky, may
from app.services.duyet.so_do import chuan_hoa
from app.services.duyet.loai import _don_nhan_su, cap_nhat_ho_so, tam_ung  # noqa: F401 — nạp là đăng ký

QUYEN = {
    "nghi_phep": ("nghi_phep", "can_approve"), "huy_nghi_phep": ("nghi_phep", "can_approve"),
    "tang_ca": ("tang_ca", "can_approve"), "huy_tang_ca": ("tang_ca", "can_approve"),
    "di_muon": ("cham_cong", "can_approve_late_early"),
    "chinh_cong": ("cham_cong", "can_approve"), "may_cham_cong": ("cham_cong", "can_approve_devices"),
    "tam_ung": ("luong", "can_approve"), "cap_nhat_ho_so": ("nhan_su", "can_approve"),
}


def nguon_theo_quyen(db, module: str, cot: str) -> list[dict]:
    dong = db.scalars(select(RolePermission).where(
        RolePermission.module_key == module, getattr(RolePermission, cot).is_(True))
        .order_by(RolePermission.role_id))
    return [{"kind": "role", "role": str(p.role_id),
             **({"allowSelf": True} if p.scope == "all" else {"scope": "unit"})} for p in dong]


def dat_luong(db, khoa: str, nguon: list[dict], **buoc) -> None:
    luong = db.scalars(select(DuyetLuong).where(DuyetLuong.loai == khoa)).first()
    if luong is None:
        luong = DuyetLuong(loai=khoa, bat=True, ban_hien_tai=0)
        db.add(luong)
        db.flush()
    luong.ban_hien_tai += 1
    so_do = {"schema": 2, "nodes": [
        {"id": "start", "kind": "start", "next": "s1"},
        {"id": "s1", "kind": "step", "next": "end", "title": "Duyệt", "who": nguon, "returnTo": "end", **buoc},
        {"id": "end", "kind": "end"}]}
    db.add(DuyetLuongBan(luong_id=luong.id, so_ban=luong.ban_hien_tai,
                         so_do=chuan_hoa(so_do, dang_ky.lay(khoa).cac_truong())))


def dung_luong_nhan_su() -> None:
    db = SessionLocal()
    try:
        for khoa, (module, cot) in QUYEN.items():
            if nguon := nguon_theo_quyen(db, module, cot):
                dat_luong(db, khoa, nguon)
        db.commit()
    finally:
        db.close()


def gui_don(khoa: str, ban_ghi_id: int, *, username: str = "admin") -> None:
    """Đơn ghi thẳng vào bảng (test dựng tay) vẫn phải qua cửa gửi duyệt như đơn tạo từ màn."""
    db = SessionLocal()
    try:
        actor = db.scalars(select(User).where(User.username == username)).one()
        may.gui_duyet(db, khoa, ban_ghi_id, actor=actor)
        db.commit()
    finally:
        db.close()
