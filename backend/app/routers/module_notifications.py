"""Chấm đỏ thanh bên: MỘT tóm tắt cho mọi màn + đánh dấu đã xem khi mở màn."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import CurrentUser, get_authorization_service, get_module_notification_repository
from ..repositories.module_notification_repo import ModuleNotificationRepository
from ..schemas.chuong_thong_bao import ChuongOut
from ..schemas.module_notification import ModuleNotificationSummaryOut
from ..services import chuong_thong_bao
from ..services.rbac_service import AuthorizationService
from ..services.thong_bao_man import kenh_hop_le, trang_thai

router = APIRouter(prefix="/api/module-notifications", tags=["module-notifications"])
Repo = Annotated[ModuleNotificationRepository, Depends(get_module_notification_repository)]
Authz = Annotated[AuthorizationService, Depends(get_authorization_service)]
Db = Annotated[Session, Depends(get_db)]


@router.get("/summary", response_model=ModuleNotificationSummaryOut)
def summary(db: Db, authz: Authz, user: CurrentUser) -> ModuleNotificationSummaryOut:
    return ModuleNotificationSummaryOut(kenh=trang_thai(db, authz, user))


@router.get("/chuong", response_model=ChuongOut)
def chuong(db: Db, authz: Authz, user: CurrentUser) -> ChuongOut:
    """Quả chuông thanh đầu: số chưa xem gộp mọi kênh + các dòng gần nhất người gọi được thấy."""
    return chuong_thong_bao.liet_ke(db, authz, user)


@router.get("/chuong/dem")
def chuong_dem(db: Db, authz: Authz, user: CurrentUser) -> dict[str, int]:
    """Chỉ số trên chuông (nhẹ hơn danh sách) — gọi mỗi khi SSE báo có dòng mới."""
    return {"chua_xem": chuong_thong_bao.dem(db, authz, user)}


@router.post("/chuong/danh-dau-het", status_code=status.HTTP_204_NO_CONTENT)
def chuong_danh_dau_het(db: Db, authz: Authz, user: CurrentUser) -> Response:
    chuong_thong_bao.danh_dau_het(db, authz, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{channel}/mark-read", status_code=status.HTTP_204_NO_CONTENT)
def mark_read(channel: str, repo: Repo, user: CurrentUser) -> Response:
    # Không đòi quyền màn: chỉ dời mốc "đã xem" của CHÍNH người gọi — người không có quyền màn
    # vẫn phải dọn được chấm của việc gửi đích danh cho họ (vd thợ bị đổi ca).
    if not kenh_hop_le(channel):
        raise HTTPException(status_code=404, detail="Không tìm thấy kênh thông báo.")
    repo.mark_read(user_id=user.id, channel=channel)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
