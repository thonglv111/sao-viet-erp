"""Router Tính giá thành — POST /api/tinh-gia/binh-bai (bình bài live).

Bình bài KHÔNG trạng thái: nhận khổ → trả số con + layout để FE vẽ sơ đồ.
Tính giá vốn đầy đủ đi qua phiếu (`phieu_tinh_gia` → `compute_phieu_snapshot`, engine
`thanh_phan_engine`). RBAC MODULE = "tinh_gia_thanh".
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_authorization_service, require_any_permission
from ..models.phieu_tinh_gia import PhieuTinhGia
from ..models.user import User
from ..schemas.phieu_tinh_gia import PhieuTinhGiaCreate
from ..services.ptg_an_tien import ket_qua_khong_tien
from ..services.rbac_service import AuthorizationService
from ..services.thanh_phan_engine import binh_bai_layout, chua_theo_chieu, dien_tich_tam_mm2
from ..services.tinh_gia_service import compute_phieu_snapshot
from .phieu_tinh_gia import _build_thanh_phan

router = APIRouter(prefix="/api/tinh-gia", tags=["tinh-gia"])
MODULE = "tinh_gia_thanh"
#: /preview trả `result` đầy đủ từng dòng tức là RUỘT GIÁ: chỉ người có ô "Xem chi tiết giá vốn" nhận đủ, người
#: khai phiếu (Tạo / Sửa) mà thiếu ô đó nhận bản đã lọc hết tiền, vai chỉ Xem thì 403. /binh-bai chỉ nhận khổ
#: và trả hình học, không có số tiền, nên thêm người xem được lệnh sản xuất (cùng ô `san_xuat:read` mà
#: GET /api/lsx/{id} đòi) để xưởng thấy sơ đồ bình khổ.
_KHAI_PHIEU = ((MODULE, "view_cost"), (MODULE, "create"), (MODULE, "update"))


class BinhBaiIn(BaseModel):
    """Bình bài live — tính số con/tờ từ khổ tờ in ② + khổ thành phẩm ③ (mm)."""
    kho_in_dai: float = Field(ge=0)
    kho_in_rong: float = Field(ge=0)
    dai_thanh_pham: float = Field(ge=0)
    rong_thanh_pham: float = Field(ge=0)
    cao_thanh_pham: float = Field(default=0, ge=0)   # hộp: có cao thì bình trên tấm trải (tam_de_binh)
    chua_mm: float = Field(default=0, ge=0)   # chừa GỘP (mm) trừ mỗi chiều — dùng khi không tách chiều
    # Chừa TÁCH CHIỀU (ưu tiên hơn `chua_mm` khi gửi): dài ← nhíp giấy + đuôi; rộng ← lề hông ×2.
    chua_dai_mm: float | None = Field(default=None, ge=0)
    chua_rong_mm: float | None = Field(default=None, ge=0)
    # Hoặc gửi thẳng CHỪA THÔ của phiếu/quy cách lệnh — server tự tách chiều bằng `chua_theo_chieu`
    # (nhíp đè trên phiếu + nhíp/lề hông/đuôi của máy). Nơi gọi khỏi tự cộng: cộng tay ở màn thứ
    # hai chính là chỗ đẻ ra sơ đồ 105 con trong khi phiếu ra 99.
    chua_nhip: float | None = Field(default=None, ge=0)
    nhip_giay_mm: float | None = Field(default=None, ge=0)
    le_hong_mm: float | None = Field(default=None, ge=0)
    duoi_thang_mau_mm: float | None = Field(default=None, ge=0)


@router.post("/binh-bai")
def binh_bai(
    payload: BinhBaiIn,
    _: Annotated[User, Depends(require_any_permission(*_KHAI_PHIEU, ("san_xuat", "read")))],
) -> dict:
    """Bình bài live: trả số con + LAYOUT (cols/rows/rotated/usable) để FE vẽ sơ đồ đúng engine + hiệu suất."""
    chua_d, chua_r = payload.chua_dai_mm, payload.chua_rong_mm
    tho = {k: v for k, v in payload.model_dump().items()
           if k in ("chua_nhip", "nhip_giay_mm", "le_hong_mm", "duoi_thang_mau_mm")
           and v is not None}
    if chua_d is None and chua_r is None and tho:
        chua_d, chua_r = chua_theo_chieu(tho)
    lay = binh_bai_layout(
        kho_in_dai=payload.kho_in_dai, kho_in_rong=payload.kho_in_rong,
        dai_tp=payload.dai_thanh_pham, rong_tp=payload.rong_thanh_pham,
        cao_tp=payload.cao_thanh_pham, chua_mm=payload.chua_mm,
        chua_dai_mm=chua_d, chua_rong_mm=chua_r,
    )
    dt_tp = dien_tich_tam_mm2(payload.dai_thanh_pham, payload.rong_thanh_pham, payload.cao_thanh_pham)
    dt_in = payload.kho_in_dai * payload.kho_in_rong
    dt_trung = 0.0      # phần các tấm lồng nhau chồng lên nhau — không tính hai lần
    if lay["long_truc"] == "rong":
        dt_trung = max(lay["cols"] - 1, 0) * lay["rows"] * lay["long_mm"] * lay["piece_dai"]
    elif lay["long_truc"] == "dai":
        dt_trung = max(lay["rows"] - 1, 0) * lay["cols"] * lay["long_mm"] * lay["piece_dai"]
    hieu_suat = round((lay["con"] * dt_tp - dt_trung) / dt_in * 100, 1) if dt_in > 0 else 0.0
    return {**lay, "hieu_suat": hieu_suat}


@router.post("/preview")
def preview(
    payload: PhieuTinhGiaCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_any_permission(*_KHAI_PHIEU))],
    authz: Annotated[AuthorizationService, Depends(get_authorization_service)],
) -> dict:
    """Xem-trước LIVE: chạy ĐÚNG engine (`compute_phieu_snapshot`) trên dữ liệu phiếu CHƯA lưu →
    trả `result` đầy đủ (mỗi thành phần: con, tờ vào máy/sau in, bù hao tự, kẽm, giá vốn). KHÔNG ghi DB.

    An toàn: KHÔNG `db.add` phiếu (transient), session autoflush=False → không insert; `rollback` cuối
    dọn sạch mọi thao tác đọc/resolve. Chỉ đọc danh mục (giấy/công đoạn/vật tư/bù hao)."""
    phieu = PhieuTinhGia(ma="__preview__", so_luong=int(payload.so_luong or 0))
    for i, tp_in in enumerate(payload.thanh_phans or []):
        phieu.thanh_phans.append(_build_thanh_phan(tp_in, i))
    result = compute_phieu_snapshot(db, phieu)
    xem = authz.can(user, MODULE, "view_cost")
    db.rollback()
    return result if xem else ket_qua_khong_tien(result)
