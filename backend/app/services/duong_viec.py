"""Đường đi quanh MỘT việc được giao, cho ngăn việc: chứng từ nguồn do ai gửi và ai duyệt, về vai nào, ai
trả lại, lập xong thì tới đâu.

Chỉ đọc lại dữ liệu đã có (lượt duyệt, `tren_duong`, vết việc). Người gọi phải thấy được việc; chỉ đưa tên
và giờ, không đưa tiền.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models.user import User
from ..repositories.audit_repo import AuditLogRepository
from ..repositories.duyet_repo import DuyetRepository
from ..repositories.order_repo import OrderRepository
from ..repositories.phan_viec_repo import PhanViecRepository
from ..repositories.quotation_repo import QuotationRepository
from .duyet.chung import iso
from .phan_viec import cau_hinh, xem
from .phan_viec.khau import khau_theo_khoa

_LY_DO = "Lý do: "


def _nguoi_lap(db: Session, loai: str, nguon_id: int) -> tuple[int, str, object] | None:
    """Nguồn không qua duyệt: người lập ghi trên chứng từ. Đơn bán không ghi người lập nên lấy người chốt."""
    if loai == "bao_gia":
        bg = QuotationRepository(db).get_by_id(nguon_id)
        return (bg.created_by, "create", bg.created_at) if bg and bg.created_by else None
    if loai == "don_hang_ban":
        don = OrderRepository(db).get_by_id(nguon_id)
        return (don.ordered_by, "confirm", don.ordered_at) if don and don.ordered_by else None
    if loai == "yeu_cau_kho":
        yc = next(iter(PhanViecRepository(db).yeu_cau_kho([nguon_id])), None)
        return (yc.nguoi_tao_id, "create", yc.created_at) if yc else None
    if loai == "yeu_cau_mua_hang":
        yc = next(iter(PhanViecRepository(db).yeu_cau_mua([nguon_id])), None)
        return (yc.requested_by_user_id, "create", yc.created_at) if yc and yc.requested_by_user_id else None
    if loai == "dot_nhan_hang":
        ai = PhanViecRepository(db).nguoi_nhan_dot(nguon_id)
        return (ai[0], "receive", ai[1]) if ai else None
    return None


def duong(db: Session, user: User, viec_id: int) -> dict:
    repo = PhanViecRepository(db)
    v = xem.viec_thay_duoc(repo, xem.cho_dung(repo, user), viec_id)
    ten_cach = {cach: ma for ma, cach in cau_hinh.CACH.items()}
    nhan = repo.nhan()

    def cach(loai_dich: str) -> str | None:
        n = nhan.get(loai_dich)
        return None if n is None else ten_cach.get(n.cach)

    duyet_repo = DuyetRepository(db)
    luot = next((x for x in duyet_repo.cac_luot_cua(v.loai_nguon, v.nguon_id) if x.trang_thai == "approved"), None)
    nguoi_duyet: dict[int, object] = {}  # người → lúc duyệt đầu tiên, theo thứ tự duyệt
    if luot is not None:
        for t in duyet_repo.viec_cua_cac_luot([luot.id]):
            if t.trang_thai == "approved" and t.nguoi_id is not None:
                nguoi_duyet.setdefault(t.nguoi_id, t.quyet_luc)
    if luot is not None and luot.nguoi_gui_id:
        lap = (luot.nguoi_gui_id, "submit", luot.gui_luc)
    else:
        lap = _nguoi_lap(db, v.loai_nguon, v.nguon_id)

    tra = None
    for x in AuditLogRepository(db).list_by_target(f"phan_viec:{v.id}", limit=200):  # mới nhất trước
        if x.action == "phan_viec_tra_lai":
            tra = {"by": {"id": x.actor_user_id, "name": x.actor_name_luc_do or ""},
                   "reason": (x.detail or "").removeprefix(_LY_DO), "at": iso(x.created_at)}
            break

    don = OrderRepository(db).get_by_id(v.nguon_id) if v.loai_nguon == "don_hang_ban" else None
    ids = set(nguoi_duyet) | ({lap[0]} if lap else set())
    ten = repo.ten_nguoi(sorted(ids)) if ids else {}
    sau = next((n["steps"] for n in xem.tren_duong(db, v.loai_nguon, v.nguon_id)["next"]
                if n["type"] == v.loai_dich), [])
    return {
        "source": {
            "customerId": None if don is None else don.customer_id,
            "supplierId": repo.ncc_cua_dot(v.nguon_id) if v.loai_nguon == "dot_nhan_hang" else None,
            "submitter": None if luot is None or not luot.nguoi_gui_id
            else {"id": luot.nguoi_gui_id, "name": ten.get(luot.nguoi_gui_id, "")},
            "approvers": [ten.get(i, "") for i in nguoi_duyet],
            "approvals": [{"id": i, "name": ten.get(i, ""), "at": iso(luc)} for i, luc in nguoi_duyet.items()],
            "approvedAt": None if luot is None else iso(luot.ket_thuc_luc),
            "made": None if lap is None else {"id": lap[0], "name": ten.get(lap[0], ""), "kind": lap[1],
                                              "at": iso(lap[2])},
        },
        "mode": cach(v.loai_dich),
        "returned": tra,
        "next": [{"title": b["title"], "unit": b["unit"]["title"] if b["unit"] else None,
                  "mode": cach(khau_theo_khoa(b["stepId"]).loai_dich)} for b in sau],
    }
