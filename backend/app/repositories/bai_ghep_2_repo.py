"""Repository bài ghép của màn Lệnh sản xuất: thêm tra tên người phụ trách."""
from __future__ import annotations

from sqlalchemy import select

from ..models.user import User
from .bai_ghep_repo import BaiGhepRepository


class BaiGhep2Repository(BaiGhepRepository):
    def user_names(self, user_ids: set[int]) -> dict[int, str]:
        if not user_ids:
            return {}
        rows = self.db.execute(select(User.id, User.name).where(User.id.in_(user_ids))).all()
        return {user_id: name for user_id, name in rows}
