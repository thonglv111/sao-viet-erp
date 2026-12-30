from datetime import datetime

from pydantic import BaseModel


class ChuongDich(BaseModel):
    """Đích khi bấm một dòng: `nav` None = chỉ đánh dấu đã xem, không nhảy màn."""
    kenh: str | None = None
    nav: str | None = None
    params: dict = {}


class ChuongDong(BaseModel):
    khoa: str  # "moi:<id>" hoặc "cu:<id>" — duy nhất trong danh sách
    nguon: str  # "moi" = module_notifications, "cu" = bảng notifications cũ
    id: int
    cau: str
    chi_tiet: str | None = None
    nguoi_lam: str | None = None
    luc: datetime
    chua_xem: bool
    dich: ChuongDich
    so_lan: int = 1  # tin giống nhau trong ngày gộp một dòng, như Hộp thư
    ma_tin: list[str] = []  # mọi tin gộp vào dòng này; đọc dòng là đọc hết


class ChuongOut(BaseModel):
    chua_xem: int
    dong: list[ChuongDong] = []
