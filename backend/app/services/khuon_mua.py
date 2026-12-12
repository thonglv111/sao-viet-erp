"""Mua khuôn từ lệnh sản xuất (Task 9, kế hoạch bốn loại khuôn, 12/12/2026).

Người lập lệnh chỉ chọn khuôn cần làm mới rồi bấm "Yêu cầu mua khuôn": không gõ nhà cung cấp, không gõ
giá. Việc còn lại là của người mua khuôn (đặt nhà làm khuôn) và thủ kho (nhập kho).

Một yêu cầu = một giao dịch: mã khuôn, khuôn gắn vào bước lệnh, dòng yêu cầu mua cùng sống hoặc cùng
chết. Lệnh biết đang chờ khuôn nhờ dòng yêu cầu mua khuôn chưa huỷ và chưa có lô kho, không nhờ
"tình trạng khuôn" nào.
"""
from __future__ import annotations

from sqlalchemy import select

from ..models.khuon_be import LOAI_KHUON, KhuonBe
from ..models.lsx import (
    TRANG_THAI_SUA_DUOC,
    TT_CHO_BO_SUNG,
    TT_SAN_SANG,
    Lsx,
    LsxCongDoan,
    LsxCongDoanKhuon,
)
from ..models.order import Order
from ..models.purchase import (
    DPR_CANCELLED,
    DepartmentPurchaseRequest,
    DepartmentPurchaseRequestLine,
)
from ..models.stock_lot import StockLot
from ..realtime import hub
from ..repositories.khuon_be_repo import KhuonBeRepository
from ..repositories.notification_repo import NotificationRepository
from .lsx_service import LsxConflict, LsxValidationError

HANG_KHUON = "khuon"
DON_VI_DONG = "cái"   # đơn vị hiện trên dòng yêu cầu mua; kho đếm "cai" cứng, xem `vat_lieu_kho_service`


def _so(v, nhan: str) -> float | None:
    if v in (None, ""):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise LsxValidationError(f"{nhan} phải là số.") from None
    if not 0 < x < 1_000_000:
        raise LsxValidationError(f"{nhan} (cm) phải lớn hơn 0.")
    return x


# --- đọc ----------------------------------------------------------------------------------------


def dang_cho(db, khuon_ids) -> set[int]:
    """Khuôn có dòng yêu cầu mua chưa huỷ và chưa từng có lô kho (chưa về kho)."""
    ids = {int(i) for i in khuon_ids if i}
    if not ids:
        return set()
    co_yeu_cau = set(db.execute(
        select(DepartmentPurchaseRequestLine.hang_id)
        .join(DepartmentPurchaseRequest,
              DepartmentPurchaseRequest.id == DepartmentPurchaseRequestLine.department_request_id)
        .where(DepartmentPurchaseRequestLine.hang_loai == HANG_KHUON,
               DepartmentPurchaseRequestLine.hang_id.in_(ids),
               DepartmentPurchaseRequestLine.cancelled_at.is_(None),
               DepartmentPurchaseRequest.status != DPR_CANCELLED)
    ).scalars())
    if not co_yeu_cau:
        return set()
    da_co_lo = set(db.execute(
        select(StockLot.hang_id).where(StockLot.hang_loai == HANG_KHUON,
                                       StockLot.hang_id.in_(co_yeu_cau))
    ).scalars())
    return co_yeu_cau - da_co_lo


def ma_yeu_cau_dang_mo(db, khuon_id: int) -> str | None:
    """Mã yêu cầu mua còn sống của khuôn (để câu chặn nói đúng tên), None nếu không có."""
    return db.execute(
        select(DepartmentPurchaseRequest.code)
        .join(DepartmentPurchaseRequestLine,
              DepartmentPurchaseRequestLine.department_request_id == DepartmentPurchaseRequest.id)
        .where(DepartmentPurchaseRequestLine.hang_loai == HANG_KHUON,
               DepartmentPurchaseRequestLine.hang_id == int(khuon_id),
               DepartmentPurchaseRequestLine.cancelled_at.is_(None),
               DepartmentPurchaseRequest.status != DPR_CANCELLED)
        .order_by(DepartmentPurchaseRequest.id.desc()).limit(1)
    ).scalar_one_or_none()


def lenh_cho_khuon(db, lsx_ids) -> set[int]:
    """Trong các lệnh `lsx_ids`: lệnh nào có bước mang khuôn đang chờ về kho."""
    ids = {int(i) for i in lsx_ids if i}
    if not ids:
        return set()
    cap = db.execute(
        select(LsxCongDoan.lsx_id, LsxCongDoanKhuon.khuon_be_id)
        .join(LsxCongDoanKhuon, LsxCongDoanKhuon.buoc_id == LsxCongDoan.id)
        .where(LsxCongDoan.lsx_id.in_(ids))
    ).all()
    cho = dang_cho(db, {k for _, k in cap})
    return {lid for lid, k in cap if k in cho}


# --- tạo yêu cầu --------------------------------------------------------------------------------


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


def _chuan_hoa(lsx: Lsx, khuons) -> list[dict]:
    if not khuons:
        raise LsxValidationError("Chọn ít nhất một khuôn cần làm.")
    buocs = {b.id: b for b in lsx.cong_doans}
    ra: list[dict] = []
    thay: set[tuple] = set()
    for i, k in enumerate(khuons, 1):
        get = k.get if isinstance(k, dict) else (lambda key, d=None, _k=k: getattr(_k, key, d))
        buoc = buocs.get(get("buoc_id"))
        if buoc is None:
            raise LsxValidationError(f"Dòng {i}: bước không thuộc lệnh này.")
        loai = (get("loai") or "").strip()
        if loai not in LOAI_KHUON:
            raise LsxValidationError(f"Dòng {i}: loại khuôn không hợp lệ.")
        ten = (get("ten") or "").strip()
        if not ten:
            raise LsxValidationError(f"Dòng {i}: tên khuôn không được trống.")
        thu_tu = get("du_kien_thu_tu")
        du_kien = list(buoc.khuon_du_kien or [])
        if thu_tu is not None:
            if not 0 <= int(thu_tu) < len(du_kien):
                raise LsxValidationError(f"Dòng {i}: không có khuôn dự kiến thứ {thu_tu} ở bước này.")
            if du_kien[int(thu_tu)].get("khuon_be_id"):
                raise LsxConflict(f"Dòng {i}: khuôn dự kiến này đã có yêu cầu mua rồi.")
            thu_tu = int(thu_tu)
        khoa = (buoc.id, loai, ten.lower(), thu_tu)
        if khoa in thay:
            raise LsxValidationError(f"Dòng {i}: trùng với một dòng khác trong cùng yêu cầu.")
        thay.add(khoa)
        ra.append({"buoc": buoc, "loai": loai, "ten": ten, "thu_tu": thu_tu,
                   "dai_cm": _so(get("dai_cm"), "Dài"), "rong_cm": _so(get("rong_cm"), "Rộng")})
    return ra


def _chan_trung(db, lsx: Lsx, dong: list[dict]) -> None:
    """Bấm hai lần: khuôn cùng bước, cùng loại, cùng tên mà lệnh đã làm và còn chờ về kho thì không
    sinh yêu cầu thứ hai."""
    moi = {(d["buoc"].id, d["loai"], d["ten"].lower()) for d in dong}
    ids = {i for b in lsx.cong_doans for i in b.khuon_ids}
    cho = dang_cho(db, ids)
    if not cho:
        return
    for b in lsx.cong_doans:
        for kid in b.khuon_ids:
            if kid not in cho:
                continue
            k = db.get(KhuonBe, kid)
            if k is not None and k.lam_moi_lsx_id == lsx.id and (b.id, k.loai, (k.ten or "").lower()) in moi:
                raise LsxConflict(
                    f"{k.ma} đang có yêu cầu mua {ma_yeu_cau_dang_mo(db, kid) or ''}".rstrip()
                    + ", không yêu cầu thêm lần nữa.")


def tao_yeu_cau(svc, lsx: Lsx, data: dict, actor, thu_mua) -> dict:
    """Lập MỘT yêu cầu mua loại Cho lệnh SX cho các khuôn cần làm mới. Trả `{ma, id, khuons}`.

    `svc` là `LsxService`, `thu_mua` là `PurchaseService` (nó giữ luật tạo yêu cầu mua: quyền, nhà làm
    khuôn, ngày cần). Quyền lập yêu cầu mua kiểm TRƯỚC khi đẻ mã khuôn đầu tiên.
    """
    from .purchase_service import PurchaseForbidden

    db = svc.db
    if not thu_mua.can_create_department_request(actor):
        raise PurchaseForbidden("Bạn không có quyền lập yêu cầu mua hàng.")
    if lsx.trang_thai not in TRANG_THAI_SUA_DUOC:
        raise LsxConflict("Lệnh đã lập kế hoạch hay phát hành — không thêm khuôn mới được nữa.")
    if not data.get("ngay_can"):
        raise LsxValidationError("Chọn ngày cần khuôn.")
    dong = _chuan_hoa(lsx, data.get("khuons"))
    _chan_trung(db, lsx, dong)

    try:
        tao: list[tuple[dict, KhuonBe]] = []
        for d in dong:
            tao.append((d, tao_khuon(db, lsx, ten=d["ten"], loai=d["loai"], dai_cm=d["dai_cm"],
                                     rong_cm=d["rong_cm"], actor=actor)))
        # Gắn vào bước (giữ thứ tự: khuôn sẵn có trước, khuôn mới nối sau) và ghi mã vào dòng dự kiến.
        for buoc in {d["buoc"].id: d["buoc"] for d, _ in tao}.values():
            moi = [k.id for d, k in tao if d["buoc"].id == buoc.id]
            buoc.dat_khuons([*buoc.khuon_ids, *moi])
            du_kien = [dict(x) for x in (buoc.khuon_du_kien or [])]
            for d, k in tao:
                if d["buoc"].id == buoc.id and d["thu_tu"] is not None:
                    du_kien[d["thu_tu"]]["khuon_be_id"] = k.id
            buoc.khuon_du_kien = du_kien or None
        db.flush()

        lines, nguon = [], []
        for d, k in tao:
            kich = ""
            if d["dai_cm"] and d["rong_cm"]:
                kich = f" {d['dai_cm']:g}×{d['rong_cm']:g} cm"
            lines.append({"item_name": f"{k.ma} {k.ten}{kich}", "unit": DON_VI_DONG, "quantity": 1,
                          "hang_loai": HANG_KHUON, "hang_id": k.id,
                          "note": f"Khuôn làm mới cho lệnh {lsx.ma}"})
            nguon.append({"hang_loai": HANG_KHUON, "hang_id": k.id, "lsx_id": lsx.id,
                          "buoc_id": d["buoc"].id, "so_luong": 1})
        yc = thu_mua.create_department_request(
            source_type="san_xuat", related_document_type="lsx", related_document_code=lsx.ma,
            content=((data.get("ghi_chu") or "").strip()
                     or f"Mua khuôn cho lệnh {lsx.ma}"),
            needed_date=data["ngay_can"], lines=lines, nguon_lenh=nguon, actor=actor,
        )
    except Exception:
        db.rollback()
        raise

    db.refresh(lsx)
    svc.tinh_lai_trang_thai(lsx)
    svc.repo.commit()
    return {"id": yc["id"], "ma": yc["code"],
            "khuons": [{"id": k.id, "ma": k.ma, "ten": k.ten, "loai": k.loai} for _, k in tao]}


# --- huỷ và nhập kho ----------------------------------------------------------------------------


def _lsx_svc(db):
    from ..repositories.audit_repo import AuditLogRepository
    from ..repositories.document_sequence_repo import DocumentSequenceRepository
    from ..repositories.lsx_repo import LsxRepository
    from .lsx_service import LsxService
    from .sequence_service import SequenceService

    return LsxService(db, LsxRepository(db), AuditLogRepository(db),
                      SequenceService(DocumentSequenceRepository(db)))


def sau_huy(db, khuon_ids) -> list[int]:
    """Gọi sau khi huỷ yêu cầu mua / một dòng của nó. Khuôn chưa về kho và hết yêu cầu mua sống thì
    ngừng dùng, gỡ khỏi bước lệnh (dòng dự kiến mở lại để yêu cầu lại được), lệnh tính lại trạng thái:
    không còn Chờ khuôn, chuyển sang thiếu khuôn. Trả id khuôn đã ngừng dùng. Chốt giao dịch."""
    svc = _lsx_svc(db)
    ids = {int(i) for i in khuon_ids if i}
    if not ids:
        return []
    cho = dang_cho(db, ids)
    da_co_lo = set(db.execute(
        select(StockLot.hang_id).where(StockLot.hang_loai == HANG_KHUON, StockLot.hang_id.in_(ids))
    ).scalars())
    bo = sorted(ids - cho - da_co_lo)
    lenhs: dict[int, Lsx] = {}
    for kid in bo:
        k = db.get(KhuonBe, kid)
        if k is not None:
            k.active = False
    if bo:
        # Một lượt cho mọi khuôn bỏ: phiên không tự flush, gỡ từng khuôn một sẽ không thấy dòng vừa thêm lại.
        buocs = db.execute(
            select(LsxCongDoan).join(LsxCongDoanKhuon, LsxCongDoanKhuon.buoc_id == LsxCongDoan.id)
            .where(LsxCongDoanKhuon.khuon_be_id.in_(bo))).scalars().unique().all()
        for b in buocs:
            b.dat_khuons([i for i in b.khuon_ids if i not in bo])
            if b.khuon_du_kien:
                b.khuon_du_kien = [
                    ({**x, "khuon_be_id": None} if x.get("khuon_be_id") in bo else dict(x))
                    for x in b.khuon_du_kien]
            lenhs[b.lsx_id] = db.get(Lsx, b.lsx_id)
    db.flush()
    for lsx in lenhs.values():
        db.refresh(lsx)
        svc.tinh_lai_trang_thai(lsx)
    svc.repo.commit()
    return bo


def sau_nhap_kho(db, khuon_ids) -> None:
    """Gọi sau khi ghi sổ phiếu nhập. Lệnh Chờ bổ sung mà hết thiếu ⇒ Sẵn sàng (lệnh Nháp để nguyên).
    Báo tức thì cho người phụ trách lệnh (trống thì người tạo)."""
    ids = {int(i) for i in khuon_ids if i}
    if not ids:
        return
    lsx_ids = {lid for (lid,) in db.execute(
        select(LsxCongDoan.lsx_id).join(LsxCongDoanKhuon, LsxCongDoanKhuon.buoc_id == LsxCongDoan.id)
        .where(LsxCongDoanKhuon.khuon_be_id.in_(ids))).all()}
    if not lsx_ids:
        return
    svc = _lsx_svc(db)
    thong_bao: list[tuple[int, str]] = []
    for lid in sorted(lsx_ids):
        lsx = db.get(Lsx, lid)
        if lsx is None:
            continue
        truoc = lsx.trang_thai
        if truoc == TT_CHO_BO_SUNG:
            svc.tinh_lai_trang_thai(lsx, len_san_sang=True)
        nguoi = lsx.nguoi_phu_trach_id or lsx.created_by
        if not nguoi:
            continue
        thong_bao.append((nguoi, f"Khuôn của lệnh {lsx.ma} đã về kho."))
        if truoc == TT_CHO_BO_SUNG and lsx.trang_thai == TT_SAN_SANG:
            thong_bao.append((nguoi, f"Lệnh {lsx.ma} đã đủ khuôn, sẵn sàng."))
    svc.repo.commit()
    repo = NotificationRepository(db)
    for nguoi, noi_dung in thong_bao:
        repo.add(user_id=nguoi, loai="khuon_ve_kho", tieu_de=noi_dung)
        hub.publish(nguoi, {"type": "notification_new"})
        hub.publish(nguoi, {"type": "lsx_khuon_ve_kho", "message": noi_dung})


__all__ = ["dang_cho", "lenh_cho_khuon", "ma_yeu_cau_dang_mo", "sau_huy", "sau_nhap_kho",
           "tao_khuon", "tao_yeu_cau"]
