"""Tổ yêu cầu xuất và trả khuôn (12/12/2026).

Khuôn là mặt hàng của kho nên khuôn đã nhập kho thì ra khỏi kho bằng yêu cầu XUẤT của tổ và về lại
bằng yêu cầu NHẬP. Hai loại yêu cầu này đi cột riêng `stock_requests.khuon_cong_viec_id` (không dùng
`vat_tu_tra_cong_viec_id` hay `san_xuat_cong_viec_id`: hai cột đó đang đếm vật tư và thành phẩm).

Khuôn chưa từng nhập kho (khuôn cũ khai tay) vẫn đi đường cũ: tổ tích "Đã nhận" và "Đã trả".
Quyền theo quyền Kho của tổ, giống xin vật tư.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models.khuon_be import KhuonBe
from ...models.lsx import Lsx
from ...models.san_xuat import SanXuatCongViec
from ...models.stock_request import (
    REQ_CANCELLED, REQ_DONE, REQ_NHAP, REQ_REJECTED, REQ_XUAT, StockRequest,
)
from ...models.stock_voucher import VOUCHER_POSTED, StockVoucher, StockVoucherLine
from ...repositories.audit_repo import AuditLogRepository
from ..khuon_kho import HANG_KHUON, dang_o_kho, dang_o_to
from ..quyen_to import VIEC_KHO
from ..stock_request_service import StockRequestError
from .khuon import ds_khuon, ma_khuon
from .thuc_thi import _gate

DONG = (REQ_CANCELLED, REQ_REJECTED, REQ_DONE)


class KhuonXuatTraError(Exception):
    """Lỗi NGHIỆP VỤ (400)."""


def _dong_yeu_cau(db: Session, cv_id: int, loai: str) -> StockRequest | None:
    """Yêu cầu khuôn của việc còn mở (chưa xong, chưa từ chối, chưa huỷ), mới nhất."""
    return db.execute(
        select(StockRequest)
        .where(StockRequest.khuon_cong_viec_id == cv_id, StockRequest.loai == loai,
               StockRequest.trang_thai.notin_(DONG))
        .order_by(StockRequest.id.desc())
    ).scalars().first()


def yeu_cau_dang_mo(db: Session, cv) -> dict | None:
    """`{ma, loai, trang_thai}` của yêu cầu xuất / trả khuôn đang mở của việc, hoặc None."""
    for loai in (REQ_XUAT, REQ_NHAP):
        r = _dong_yeu_cau(db, cv.id, loai)
        if r is not None:
            return {"ma": r.ma, "loai": r.loai, "trang_thai": r.trang_thai}
    return None


def dang_o_chu(db: Session, ds: list[dict]) -> list[dict]:
    """Thêm `dang_o` cho từng khuôn: "Kho khuôn A1" / tên tổ / trống (chưa từng nhập kho)."""
    ids = [int(k["id"]) for k in ds if k.get("id")]
    kho = dang_o_kho(db, ids)
    to = dang_o_to(db, ids)
    ra = []
    for k in ds:
        kid = int(k["id"]) if k.get("id") else 0
        o = kho.get(kid)
        if o is not None:
            chu = " ".join(x for x in (o["kho_ten"], o["vi_tri"]) if x)
        else:
            chu = to.get(kid, "")
        ra.append({**k, "dang_o": chu, "trong_kho": o is not None})
    return ra


def khuon_con_trong_kho(db: Session, cv) -> list[dict]:
    """Các khuôn của việc đang nằm trong một kho: `[{id, ma, kho_id, kho_ten, vi_tri}]`."""
    ds = ds_khuon(cv)
    kho = dang_o_kho(db, [k.get("id") for k in ds])
    return [{"id": int(k["id"]), "ma": k.get("ma") or "", **kho[int(k["id"])]}
            for k in ds if k.get("id") and int(k["id"]) in kho]


def chan_nhan_khi_con_trong_kho(db: Session, cv) -> None:
    """Cửa của nút "Đã nhận khuôn": còn khuôn nằm trong kho thì phải xin xuất trước."""
    for k in khuon_con_trong_kho(db, cv):
        o = " ".join(x for x in (k["kho_ten"], k["vi_tri"]) if x)
        raise ValueError(f"{k['ma']} đang ở {o}, bấm Yêu cầu xuất khuôn.")


def _nguoi_khac(db: Session, cv) -> str | None:
    """Câu báo khuôn của việc đang ở tổ KHÁC, nếu có."""
    ds = ds_khuon(cv)
    to = dang_o_to(db, [k.get("id") for k in ds])
    kho = dang_o_kho(db, [k.get("id") for k in ds])
    cua_to_nay = None
    if cv.department_id:
        from ...models.department import Department

        d = db.get(Department, cv.department_id)
        cua_to_nay = d.name if d is not None else None
    for k in ds:
        kid = int(k["id"]) if k.get("id") else 0
        if kid in kho or kid not in to:
            continue
        if to[kid] != cua_to_nay:
            return f"{k.get('ma') or kid} đang ở {to[kid]}."
    return None


def _dich_vu(db: Session):
    from .vat_tu_de_nghi import _hang_service, _req_service

    return _req_service(db, _hang_service(db))


def yeu_cau_xuat(db: Session, *, user, cong_viec_id: int, req_svc=None) -> list[dict]:
    """Gom các khuôn của việc đang còn trong kho thành yêu cầu XUẤT, mỗi kho một yêu cầu. Commit bên
    trong; báo kho SAU commit. Trả `[{id, ma, trang_thai}]`."""
    cv = db.get(SanXuatCongViec, cong_viec_id)
    if cv is None:
        raise ValueError("Không tìm thấy công việc.")
    db.execute(select(SanXuatCongViec.id).where(SanXuatCongViec.id == cong_viec_id).with_for_update())
    _gate(db, user, cv, VIEC_KHO)
    if not ds_khuon(cv):
        raise KhuonXuatTraError("Bước này không dùng khuôn.")
    if cv.khuon_nhan_luc is not None:
        raise KhuonXuatTraError("Khuôn của việc này đã nhận rồi.")
    mo = _dong_yeu_cau(db, cv.id, REQ_XUAT)
    if mo is not None:
        raise KhuonXuatTraError(f"Đã có yêu cầu xuất khuôn {mo.ma} đang chờ kho.")
    khac = _nguoi_khac(db, cv)
    if khac:
        raise KhuonXuatTraError(khac)
    con = khuon_con_trong_kho(db, cv)
    if not con:
        raise KhuonXuatTraError("Không còn khuôn nào của việc này nằm trong kho.")
    lsx = db.get(Lsx, cv.lsx_id) if cv.lsx_id else None
    ghi = (f"Xuất khuôn cho lệnh {lsx.ma} công đoạn «{cv.ten_cong_doan}»" if lsx is not None
           else f"Xuất khuôn cho công đoạn «{cv.ten_cong_doan}»")
    req_svc = req_svc or _dich_vu(db)
    theo_kho: dict[int, list[dict]] = {}
    for k in con:
        theo_kho.setdefault(k["kho_id"], []).append(k)
    ra: list[StockRequest] = []
    try:
        for kho_id, ks in theo_kho.items():
            lines = [{"hang_loai": HANG_KHUON, "hang_id": k["id"], "dvt": "cai", "sl_de_nghi": 1,
                      "kho_rong": 0, "kho_dai": 0} for k in ks]
            ra.append(req_svc.create(
                user=user, loai=REQ_XUAT, lines=lines, commit=False, kho_id=kho_id,
                bo_phan_id=cv.department_id or user.department_id,
                khuon_cong_viec_id=cv.id, ghi_chu=ghi[:1000]))
    except StockRequestError as e:
        db.rollback()
        raise KhuonXuatTraError(str(e)) from None
    for r in ra:
        AuditLogRepository(db).create(
            actor_user_id=getattr(user, "id", None), action="san_xuat_xuat_khuon",
            target=f"san_xuat_cong_viec:{cv.id}", detail=f"{r.ma} {ma_khuon(cv)}".strip(), commit=False)
    db.commit()
    for r in ra:
        req_svc.thong_bao_yeu_cau_moi(r)
    _bao_doi(cv)
    return [{"id": r.id, "ma": r.ma, "trang_thai": r.trang_thai} for r in ra]


def _bao_doi(cv) -> None:
    from .vat_tu_de_nghi import _bao_de_nghi_doi

    _bao_de_nghi_doi(cv)


def sau_ghi_so_xuat(db: Session, req: StockRequest, actor_id: int | None) -> int | None:
    """Gọi trong giao dịch kho ghi sổ phiếu XUẤT của yêu cầu khuôn: kho đã xuất hết khuôn của việc
    thì tự ghi đã nhận khuôn. Trả id việc vừa tự nhận (để báo tổ sau commit), hoặc None. KHÔNG commit."""
    if req.loai != REQ_XUAT or not req.khuon_cong_viec_id:
        return None
    cv = db.get(SanXuatCongViec, int(req.khuon_cong_viec_id))
    if cv is None or cv.khuon_nhan_luc is not None:
        return None
    ds = ds_khuon(cv)
    if not ds or dang_o_kho(db, [k.get("id") for k in ds]):
        return None
    from .thuc_thi import _moc

    cv.khuon_nhan_luc = _moc()
    cv.khuon_nhan_by_id = actor_id
    cv.version += 1
    AuditLogRepository(db).create(
        actor_user_id=actor_id, action="san_xuat_nhan_khuon",
        target=f"san_xuat_cong_viec:{cv.id}", detail=f"{ma_khuon(cv)} (kho đã xuất)".strip(), commit=False)
    return cv.id


def bao_sau_commit(db: Session, cv_id: int | None) -> None:
    if not cv_id:
        return
    cv = db.get(SanXuatCongViec, cv_id)
    if cv is not None:
        _bao_doi(cv)


def tra(db: Session, *, user, cong_viec_id: int, req_svc=None) -> dict:
    """Trả khuôn của việc. Khuôn từng xuất từ kho thì sinh yêu cầu NHẬP về đúng kho đã xuất, đơn giá
    bằng lô đã xuất, gợi ý vị trí cũ ở ghi chú dòng. Khuôn chưa từng nhập kho chỉ ghi đã trả. Trả một
    lần. KHÔNG chặn lệnh đã đóng. Trả `{yeu_cau: [{id, ma, trang_thai}]}`."""
    cv = db.get(SanXuatCongViec, cong_viec_id)
    if cv is None:
        raise ValueError("Không tìm thấy công việc.")
    db.execute(select(SanXuatCongViec.id).where(SanXuatCongViec.id == cong_viec_id).with_for_update())
    ds = ds_khuon(cv)
    if not ds:
        raise KhuonXuatTraError("Bước này không dùng khuôn.")
    if cv.khuon_tra_luc is not None:
        raise KhuonXuatTraError("Khuôn của việc này đã trả rồi.")
    da_xuat = _da_xuat_tu_kho(db, cv.id, [int(k["id"]) for k in ds if k.get("id")])
    if da_xuat:
        _gate(db, user, cv, VIEC_KHO)
    else:
        _gate(db, user, cv)
    if da_xuat and not cv.khuon_nhan_luc:
        raise KhuonXuatTraError("Khuôn chưa nhận về bàn nên chưa trả được.")
    kho_nay = dang_o_kho(db, list(da_xuat))
    can_tra = {kid: v for kid, v in da_xuat.items() if kid not in kho_nay}
    req_svc = req_svc or (_dich_vu(db) if can_tra else None)
    ra: list[StockRequest] = []
    if can_tra:
        theo_kho: dict[int, list[tuple[int, dict]]] = {}
        for kid, v in can_tra.items():
            theo_kho.setdefault(v["kho_id"], []).append((kid, v))
        lsx = db.get(Lsx, cv.lsx_id) if cv.lsx_id else None
        ghi = (f"Trả khuôn từ lệnh {lsx.ma} công đoạn «{cv.ten_cong_doan}»" if lsx is not None
               else f"Trả khuôn từ công đoạn «{cv.ten_cong_doan}»")
        try:
            for kho_id, ks in theo_kho.items():
                lines = []
                for kid, v in ks:
                    ln = {"hang_loai": HANG_KHUON, "hang_id": kid, "dvt": "cai", "sl_de_nghi": 1,
                          "kho_rong": 0, "kho_dai": 0, "don_gia": int(v["don_gia"] or 0)}
                    if v.get("vi_tri"):
                        ln["ghi_chu"] = f"Vị trí cũ {v['vi_tri']}"
                    lines.append(ln)
                ra.append(req_svc.create(
                    user=user, loai=REQ_NHAP, lines=lines, commit=False, kho_id=kho_id,
                    bo_phan_id=cv.department_id or user.department_id,
                    khuon_cong_viec_id=cv.id, ghi_chu=ghi[:1000]))
        except StockRequestError as e:
            db.rollback()
            raise KhuonXuatTraError(str(e)) from None
    from .thuc_thi import _moc

    cv.khuon_tra_luc = _moc()
    cv.version += 1
    AuditLogRepository(db).create(
        actor_user_id=getattr(user, "id", None), action="san_xuat_tra_khuon",
        target=f"san_xuat_cong_viec:{cv.id}",
        detail=" ".join(x for x in (ma_khuon(cv), *(r.ma for r in ra)) if x), commit=False)
    db.commit()
    for r in ra:
        req_svc.thong_bao_yeu_cau_moi(r)
    return {"yeu_cau": [{"id": r.id, "ma": r.ma, "trang_thai": r.trang_thai} for r in ra]}


def _da_xuat_tu_kho(db: Session, cv_id: int, khuon_ids: list[int]) -> dict[int, dict]:
    """`{khuon_id: {kho_id, don_gia, vi_tri}}` của khuôn kho ĐÃ XUẤT cho việc này (phiếu xuất đã ghi
    sổ của yêu cầu có `khuon_cong_viec_id` = việc), lần xuất mới nhất."""
    if not khuon_ids:
        return {}
    rows = db.execute(
        select(StockVoucherLine.hang_id, StockVoucher.kho_id, StockVoucherLine.don_gia,
               StockVoucherLine.lot_id)
        .join(StockVoucher, StockVoucher.id == StockVoucherLine.voucher_id)
        .join(StockRequest, StockRequest.id == StockVoucher.request_id)
        .where(StockRequest.khuon_cong_viec_id == cv_id, StockRequest.loai == REQ_XUAT,
               StockVoucher.trang_thai == VOUCHER_POSTED, StockVoucher.loai == REQ_XUAT,
               StockVoucherLine.hang_loai == HANG_KHUON, StockVoucherLine.hang_id.in_(khuon_ids))
        .order_by(StockVoucher.id)
    ).all()
    from ...models.stock_lot import StockLot

    ra: dict[int, dict] = {}
    for hid, kho_id, don_gia, lot_id in rows:
        lot = db.get(StockLot, lot_id) if lot_id else None
        # Dòng phiếu xuất không ghi giá; giá vốn của khuôn nằm ở lô đã xuất.
        gia = don_gia or (lot.don_gia_nhap if lot is not None else 0) or 0
        ra[int(hid)] = {"kho_id": int(kho_id), "don_gia": gia,
                        "vi_tri": (lot.vi_tri if lot is not None else None)}
    return ra


def lam_giau(db: Session, cv, item: dict) -> dict:
    """Thêm vào thẻ việc: mỗi khuôn có `dang_o`, `khuon_yeu_cau` = yêu cầu xuất / trả đang mở, và
    `khuon_tra_can_kho` = khuôn đã xuất từ kho nên trả đòi quyền Kho (cùng phép hỏi với `tra`)."""
    if not item.get("khuons"):
        return item
    ids = [int(k["id"]) for k in item["khuons"] if k.get("id")]
    return {**item, "khuons": dang_o_chu(db, item["khuons"]), "khuon_yeu_cau": yeu_cau_dang_mo(db, cv),
            "khuon_tra_can_kho": bool(_da_xuat_tu_kho(db, cv.id, ids))}


def khuon_cua_lenh_ma(db: Session, khuon_id: int) -> str:
    k = db.get(KhuonBe, khuon_id)
    return k.ma if k is not None else str(khuon_id)
