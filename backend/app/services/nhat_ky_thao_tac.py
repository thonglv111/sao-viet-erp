"""Ghi một dòng Nhật ký hoạt động cho thao tác mà service của phân hệ không giữ sẵn `audit`."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..repositories.audit_repo import AuditLogRepository
from .thong_bao_man import sau_commit


def ghi_thao_tac(db: Session, actor, action: str, target: str, detail: str = "", *,
                 commit: bool = False) -> None:
    """`commit=False` (mặc định): dòng đi CÙNG giao dịch của thao tác, người gọi tự commit và màn
    Nhật ký đang mở được báo sau commit đó. `commit=True`: thao tác đã chốt xong rồi mới ghi."""
    AuditLogRepository(db).create(
        actor_user_id=getattr(actor, "id", None), action=action, target=target, detail=detail,
        commit=False)
    sau_commit(db, AuditLogRepository.bao_co_dong_moi)
    if commit:
        db.commit()
