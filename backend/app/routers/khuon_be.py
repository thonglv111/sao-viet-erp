"""Khuôn router — CRUD danh mục Khuôn (bế đứt, bế nổi, ép kim, FIM).

Thân CRUD sinh từ `routers/catalog_base.make_catalog_router`. Dependency INLINE.
MODULE quyền RIÊNG = "khuon_be" (tích quyền độc lập trong ma trận).
Chỉ khai báo (mã / tên / khách / loại / kích thước / người phụ trách / ghi chú).
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_permission
from ..models.user import User
from ..repositories.audit_repo import AuditLogRepository
from ..repositories.khuon_be_repo import KhuonBeRepository
from ..schemas.khuon_be import KhuonBeIn, KhuonBeListOut, KhuonBeRow, NguoiPhuTrachRow
from ..services.khuon_be_service import KhuonBeService
from ..services.catalog_excel_specs import KHUON_BE
from .catalog_base import make_catalog_router

router = APIRouter(prefix="/api/khuon-be", tags=["khuon-be"])
MODULE = "khuon_be"


def get_service(db: Annotated[Session, Depends(get_db)]) -> KhuonBeService:
    return KhuonBeService(KhuonBeRepository(db), AuditLogRepository(db))


Service = Annotated[KhuonBeService, Depends(get_service)]


# Route tĩnh: PHẢI khai trước factory (nếu không `/{item_id}` nuốt mất).
@router.get("/nguoi-phu-trach", response_model=list[NguoiPhuTrachRow])
def nguoi_phu_trach(
    svc: Service, _: Annotated[User, Depends(require_permission(MODULE, "read"))],
) -> list[dict]:
    """Tài khoản đang hoạt động cho ô chọn Phụ trách của màn Khuôn."""
    return svc.nguoi_phu_trach_chon_duoc()


make_catalog_router(
    router, ten="khuon_be", ServiceDep=Service, module=MODULE,
    InModel=KhuonBeIn, RowModel=KhuonBeRow, ListModel=KhuonBeListOut,
    excel_spec=KHUON_BE,
    # Chip lọc của màn Khuôn theo LOẠI. Khách và Phụ trách là điều kiện lọc (`loc_them`),
    # ghép VÀ với chip và ô tìm. Mọi việc lọc đều ở máy chủ: bảng chỉ cầm 20 dòng.
    loc="loai",
    loc_them={"khach_hang_id": int, "nguoi_phu_trach_id": int},
    facets=lambda svc, kw: svc.dem_theo_loai(**kw),
    # Thanh lọc chung (06/10/2026): kỳ Ngày tạo; điều kiện lọc có số đếm.
    co_ky=True,
    dem_them={"khach_hang_id": "khach_hang_id", "nguoi_phu_trach_id": "nguoi_phu_trach_id"},
    ma_goi_y=True,      # repo khai `ma_prefix = "KB-"`
)
