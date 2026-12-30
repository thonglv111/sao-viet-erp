"""Chứng từ đang chờ duyệt mà chưa mở được lượt: không ai thấy việc của nó ở đâu.

Tab Lượt chạy liệt kê kèm lý do và cho mở lại (`may.mo_luot_ton_dong`).
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..nhat_ky_thao_tac import ghi_thao_tac
from ...repositories.duyet_repo import DuyetRepository
from . import dang_ky, may
from .chung import bay_gio, iso
from .dang_ky import LoaiDuyet, LoiDuyet
from .nguon import ToChuc


def _vi_sao(repo: DuyetRepository, to_chuc: ToChuc, khai: LoaiDuyet, obj, bg) -> str:
    """Câu báo đúng như lúc gửi: dựng thử đường duyệt, không ghi gì."""
    dang_chay = repo.luong_dang_chay(khai.khoa)
    if not dang_chay:
        return f"Chưa bật duyệt. Quản trị bật ở Quy trình duyệt, loại “{khai.ten}”."
    loi: list[dict] = []
    try:
        chu = bg.dung_ten_id or bg.nguoi_lap_id
        buoc, _duong, _ban = may.lap_ke_hoach(repo, to_chuc, khai, bg, chu, None, dang_chay[1], bao=loi)
    except LoiDuyet as e:
        return e.message
    if loi:
        return " ".join(dict.fromkeys(x["message"] for x in loi))
    if not buoc:
        cau = f"Luồng không có bước duyệt nào cho đơn này. Quản trị thêm bước ở Quy trình duyệt, loại “{khai.ten}”."
        if type(khai).tu_di_tiep is not LoaiDuyet.tu_di_tiep:
            cau += " Bấm Mở lại thì chứng từ về nháp."
        return cau
    return "Đã đủ người duyệt, bấm Mở lại."


def danh_sach(db: Session) -> list[dict]:
    repo = DuyetRepository(db)
    to_chuc = ToChuc(repo, bay_gio())
    ra = []
    for khai in dang_ky.tat_ca():
        if not khai.dang_bat():
            continue
        for ma, nguoi_lap in khai.cho_san(db):
            obj = khai.doc_dong(db, ma)
            if obj is None:
                continue
            bg = khai.doc(db, obj)
            gui = nguoi_lap or bg.dung_ten_id
            ra.append({
                "type": khai.khoa, "typeTitle": khai.ten_cua(bg.so), "id": ma, "number": bg.so,
                "submitterName": to_chuc.ten(gui) if gui and gui > 0 else bg.doi_tac,
                "sentAt": iso(getattr(obj, "submitted_at", None) or getattr(obj, "created_at", None)),
                "reason": _vi_sao(repo, to_chuc, khai, obj, bg),
            })
    return ra


def mo_lai(db: Session, *, loai: str | None, ma: int | None, actor=None) -> dict:
    """Mở lại một chứng từ (`loai` + `ma`) hay tất cả. Trả số đã rời danh sách và phần còn lại."""
    if (loai is None) != (ma is None):
        raise LoiDuyet("NOT_ALLOWED", "Mở lại một đơn thì cần cả loại và mã.")
    truoc = len(danh_sach(db))
    may.mo_luot_ton_dong(db, chi_loai=loai, chi_ma=ma, bao_tin=True)
    con = danh_sach(db)
    ghi_thao_tac(db, actor, "duyet_mo_lai_luot", f"duyet_luot:{ma or ''}",
                 f"Mở lại {truoc - len(con)} đơn đang chờ mà chưa có lượt duyệt", commit=True)
    return {"opened": truoc - len(con), "items": con}
