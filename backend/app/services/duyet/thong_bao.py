"""Tin chuông và SSE của quy trình duyệt.

Dòng chuông ghi CÙNG giao dịch với việc duyệt (không có hộp chờ gửi, không cần quét gửi lại tin sót); SSE chỉ
đẩy sau khi giao dịch ngoài cùng commit. Nội dung chỉ có tên loại, mã chứng từ và người làm: không bao giờ có
giá trị của trường nào, vì tin được lưu lại và không tự ẩn theo quyền.
"""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session

from ...realtime import hub
from ...repositories.hop_thu_repo import HopThuRepository
from ..thong_bao_man import KENH_DUYET, bao_nhieu, sau_commit
from .chung import bang_ten, loai_dang_bat
from .dang_ky import LoaiDuyet

VIEC_MOI = "duyet_viec_moi"
KET_QUA = "duyet_ket_qua"
NHAC_HAN = "duyet_nhac_han"
UY_QUYEN = "duyet_uy_quyen"
#: Chứng từ chờ duyệt mà không tìm được ai: tin cho người sửa được Quy trình duyệt.
THIEU_NGUOI = "duyet_thieu_nguoi"

#: Tin kết quả nói rõ được duyệt, bị trả hay bị từ chối; loại tin theo trạng thái của lượt lúc ghi.
KET_QUA_THEO_LUOT = {"approved": "duyet_ket_qua_duyet", "returned": "duyet_ket_qua_tra",
                     "rejected": "duyet_ket_qua_tu_choi"}
TIN_KET_QUA = frozenset((KET_QUA, *KET_QUA_THEO_LUOT.values()))


def ma_tin(loai: LoaiDuyet, so: str | None) -> str:
    return f"{loai.ten_cua(so)} {so or ''}".strip()[:64]


def tin(su_kien: str, nguoi_nhan: int, nguoi_lam: int | None, ma: str | None) -> dict:
    # Chuông giấu dòng do chính mình gây ra: tự giao việc cho mình thì để trống người làm.
    return {"loai": su_kien, "nguoi_nhan": nguoi_nhan, "ma": ma,
            "actor_id": None if nguoi_lam == nguoi_nhan else nguoi_lam}


def ghi(db: Session, ds: list[dict]) -> None:
    bao_nhieu(db, kenh=KENH_DUYET, dong=[_noi_ro(db, d) if d["loai"] == KET_QUA else d for d in ds])


def _noi_ro(db: Session, d: dict) -> dict:
    """Máy duyệt chỉ nói "có kết quả"; đọc lượt vừa kết thúc trong cùng giao dịch để biết kết quả nào."""
    db.flush()
    luot = HopThuRepository(db).luot_cua_tin(d["nguoi_nhan"], d["ma"], bang_ten(loai_dang_bat()))
    return d | {"loai": KET_QUA_THEO_LUOT.get(luot[0].trang_thai, KET_QUA)} if luot else d


def day(db: Session, loai: str, ban_ghi_ids: Iterable[int], nguoi_ids: Iterable[int]) -> None:
    """Báo cho người có việc và người gửi nạp lại Hộp thư, số trên menu và ngăn chứng từ."""
    su_kien = {"type": "duyet", "loai": loai, "banGhiIds": [str(i) for i in ban_ghi_ids]}
    nguoi = sorted(set(nguoi_ids))
    if nguoi:
        sau_commit(db, lambda: hub.gui(su_kien, nguoi=nguoi))
