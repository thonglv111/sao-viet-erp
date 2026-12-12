"""Danh mục Khuôn bế — service CRUD (chỉ khai báo, validate nhẹ).

Thân CRUD dùng chung ở `services/catalog_base.CatalogService`; ở đây chỉ còn luật riêng.
"""
from __future__ import annotations

from ..models.khuon_be import LOAI_KHUON
from ..repositories.khuon_be_repo import KhuonBeRepository
from .catalog_base import (
    CatalogDuplicate, CatalogError, CatalogNotFound, CatalogService, CatalogValidationError,
)


class KhuonBeError(CatalogError):
    pass


class KhuonBeValidationError(KhuonBeError, CatalogValidationError):
    pass


class KhuonBeDuplicate(KhuonBeError, CatalogDuplicate):
    pass


class KhuonBeNotFound(KhuonBeError, CatalogNotFound):
    pass


class KhuonBeService(CatalogService):
    LOAI = "khuon_be"
    E_NOT_FOUND = KhuonBeNotFound
    E_DUPLICATE = KhuonBeDuplicate
    E_VALIDATION = KhuonBeValidationError
    MSG_NOT_FOUND = "Không tìm thấy khuôn bế."
    MSG_DUPLICATE = "Mã khuôn đã tồn tại."
    MA_TU_SINH = True      # UI không cho gõ mã tay → server cấp KB-####

    def __init__(self, repo: KhuonBeRepository, audit=None) -> None:
        super().__init__(repo, audit)

    def _validate(self, data: dict, obj=None) -> None:
        if not (data.get("ten") or "").strip():
            raise KhuonBeValidationError("Tên khuôn không được trống.")
        for cot, nhan in (("dai_cm", "Dài"), ("rong_cm", "Rộng")):
            v = data.get(cot)
            if v is not None and not 0 < float(v) < 1_000_000:
                raise KhuonBeValidationError(f"{nhan} (cm) phải lớn hơn 0.")
        loai = data.get("loai")
        # Chỉ chặn GÁN MỚI: dòng cũ mang `khung_lua` (đã gỡ 01/10/2026) vẫn sửa được.
        if loai and loai not in LOAI_KHUON and loai != getattr(obj, "loai", None):
            raise KhuonBeValidationError("Loại khuôn không hợp lệ.")

    def nguoi_phu_trach_chon_duoc(self) -> list[dict]:
        return [{"id": i, "ten": ten} for i, ten in self.repo.nguoi_dang_hoat_dong()]

    def dem_theo_loai(self, **kw) -> dict[str, int]:
        """Số khuôn theo loại — số trên chip lọc của màn Khuôn (xem repo)."""
        return self.repo.dem_theo_loai(**kw)
