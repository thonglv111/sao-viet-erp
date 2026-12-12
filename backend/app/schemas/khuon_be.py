"""Pydantic schemas — Danh mục Khuôn bế."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from .loc_danh_muc import DemDieuKien


class KhuonBeIn(BaseModel):
    ma: str | None = Field(default=None, max_length=30)  # tạo mới: bỏ trống → backend tự sinh KB-####
    ten: str = Field(min_length=1, max_length=200)
    #: Khách đặt con dao + loại dao (mg 0205) — hai chiều lọc của ô chọn khuôn ở bước lệnh.
    khach_hang_id: int | None = None
    loai: str | None = None
    dai_cm: float | None = None
    rong_cm: float | None = None
    #: Chọn từ danh sách tài khoản (`GET /api/khuon-be/nguoi-phu-trach`), không gõ tên.
    nguoi_phu_trach_id: int | None = None
    ghi_chu: str | None = None
    active: bool = True


class KhuonBeRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ma: str
    ten: str
    khach_hang_id: int | None = None
    #: Tên khách — server ghép sẵn để màn khỏi phải tra danh mục Khách hàng cho từng dòng.
    khach_hang_ten: str | None = None
    loai: str | None = None
    dai_cm: float | None = None
    rong_cm: float | None = None
    nguoi_phu_trach_id: int | None = None
    nguoi_phu_trach_ten: str | None = None
    ghi_chu: str | None = None
    active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class NguoiPhuTrachRow(BaseModel):
    id: int
    ten: str


class KhuonBeListOut(BaseModel):
    items: list[KhuonBeRow]
    total: int
    page: int
    size: int
    # Số khuôn theo LOẠI — nuôi số trên chip lọc (màn chỉ cầm 20 dòng, không tự đếm được).
    facets: dict[str, int] = {}
    # Giá trị + số đếm của từng điều kiện lọc (thanh lọc chung) — xem `schemas/loc_danh_muc`.
    dem: DemDieuKien = {}
