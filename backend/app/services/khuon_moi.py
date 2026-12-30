"""Khuôn mới từ lệnh sản xuất (24/12/2026, docs/superpowers/specs/2026-12-24-khuon-khong-qua-mua-hang-design.md).

Người lập lệnh gõ tên, loại, kích thước rồi bấm "Khuôn mới": một giao dịch đẻ mã khuôn và gắn vào bước.
Khuôn KHÔNG đi qua Mua hàng: kỹ thuật tự làm hoặc tự đặt ngoài rồi báo kế toán lập phiếu chi. Khuôn chưa
làm xong thì tổ chưa bấm "Đã nhận khuôn" nên việc chưa bắt đầu được, lệnh không cần trạng thái chờ riêng.
"""
from __future__ import annotations

from sqlalchemy import select

from ..models.khuon_be import LOAI_KHUON, KhuonBe
from ..models.lsx import TRANG_THAI_SUA_DUOC, Lsx
from ..models.order import Order
from ..repositories.khuon_be_repo import KhuonBeRepository
from .lsx_service import LsxConflict, LsxValidationError


def tao_khuon(db, lsx: Lsx, *, ten: str, loai: str | None, dai_cm=None, rong_cm=None, actor) -> KhuonBe:
    """Đẻ một mã khuôn cho lệnh, KHÔNG commit (người gọi giữ giao dịch).

    Khách lấy từ đơn của lệnh, người phụ trách là người phụ trách LỆNH (không phải người bấm, vì có
    tạo hộ), `lam_moi_lsx_id` ghi lệnh làm ra nó để khoán biết đây là "Khuôn mới".
    """
    from ..repositories.audit_repo import AuditLogRepository

    order = db.get(Order, lsx.order_id) if lsx.order_id else None
    repo = KhuonBeRepository(db)
    k = repo.create({
        "ma": repo.next_ma(),
        "ten": ten, "loai": loai,
        "dai_cm": dai_cm, "rong_cm": rong_cm,
        "khach_hang_id": getattr(order, "customer_id", None) if order else None,
        "nguoi_phu_trach_id": lsx.nguoi_phu_trach_id,
        "lam_moi_lsx_id": lsx.id,
        "active": True,
    })
    AuditLogRepository(db).create(
        actor_user_id=getattr(actor, "id", None), action="create_khuon_be", target=f"khuon_be:{k.id}",
        detail=f"{k.ma} · {k.ten} (làm mới cho lệnh {lsx.ma})", commit=False,
    )
    return k


def them_vao_buoc(svc, lsx: Lsx, *, buoc_id: int, ten: str, loai: str, dai_cm=None, rong_cm=None,
                  actor) -> KhuonBe:
    """Tạo khuôn mới và gắn vào một bước của lệnh, trong MỘT giao dịch. `svc` là `LsxService`."""
    db = svc.db
    if lsx.trang_thai not in TRANG_THAI_SUA_DUOC:
        raise LsxConflict("Lệnh đã lập kế hoạch hay phát hành, không thêm khuôn mới được nữa.")
    buoc = next((b for b in lsx.cong_doans if b.id == buoc_id), None)
    if buoc is None:
        raise LsxValidationError("Bước không thuộc lệnh này.")
    loai = (loai or "").strip()
    if loai not in LOAI_KHUON:
        raise LsxValidationError("Loại khuôn không hợp lệ.")
    ten = (ten or "").strip()
    if not ten:
        raise LsxValidationError("Tên khuôn không được trống.")
    # Bấm hai lần: lệnh này đã làm mới một khuôn cùng tên, cùng loại ở đúng bước này.
    if buoc.khuon_ids:
        for k in db.execute(select(KhuonBe).where(
                KhuonBe.id.in_(buoc.khuon_ids), KhuonBe.lam_moi_lsx_id == lsx.id,
                KhuonBe.loai == loai)).scalars():
            if (k.ten or "").strip().lower() == ten.lower():
                raise LsxConflict(f"Bước này đã có khuôn {k.ma} cùng tên, cùng loại.")
    try:
        k = tao_khuon(db, lsx, ten=ten, loai=loai, dai_cm=dai_cm, rong_cm=rong_cm, actor=actor)
        buoc.dat_khuons([*buoc.khuon_ids, k.id])
        db.flush()
        db.refresh(lsx)
        svc.tinh_lai_trang_thai(lsx)
        svc.repo.commit()
    except Exception:
        db.rollback()
        raise
    return k


__all__ = ["tao_khuon", "them_vao_buoc"]
