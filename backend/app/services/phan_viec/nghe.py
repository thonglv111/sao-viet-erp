"""Một chỗ nghe chung: chứng từ đổi thì việc đổi theo, trong cùng giao dịch, không service nào phải gọi.

Lúc flush và lúc chạy câu UPDATE/DELETE hàng loạt chỉ ghi nhớ (bảng, id). Ngay trước commit mới lần
ngược ra chứng từ nguồn rồi đo lại. Chưa ai khai vai nhận thì dừng ở một lần kiểm, nhớ tạm 30 giây.

Không thấy được: câu SQL viết tay bằng `text()` và `insert()` hàng loạt vào bảng chứng từ.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from ...models.phan_viec import PhanViecNhan
from ...repositories.phan_viec_repo import PhanViecRepository
from . import may, thong_bao

_log = logging.getLogger(__name__)

#: Bảng là chứng từ nguồn của một khâu.
NGUON = {
    "quotes": "bao_gia",
    "orders": "don_hang_ban",
    "department_purchase_requests": "yeu_cau_mua_hang",
    "purchase_requests": "don_mua_hang",
    "purchase_deliveries": "dot_nhan_hang",
    "stock_requests": "yeu_cau_kho",
}

#: Bảng con đổi thì chứng từ cha phải đo lại: `bảng -> {cột: bảng cha}`.
LEN = {
    "order_lines": {"order_id": "orders"},
    "lsx": {"order_id": "orders"},
    "delivery_requests": {"order_id": "orders"},
    "delivery_request_lines": {"request_id": "delivery_requests", "order_line_id": "order_lines"},
    "delivery_trips": {"request_id": "delivery_requests"},
    "delivery_trip_lines": {"trip_id": "delivery_trips", "order_line_id": "order_lines"},
    "luot_xuat_thuong_mai": {"order_id": "orders"},
    "luot_xuat_thuong_mai_dong": {"luot_id": "luot_xuat_thuong_mai"},
    "sales_invoice_lines": {"sales_invoice_id": "sales_invoices", "order_id": "orders"},
    "sales_invoice_parts": {"sales_invoice_id": "sales_invoices", "order_id": "orders"},
    "payment_receipts": {"order_id": "orders", "sales_invoice_id": "sales_invoices",
                         "purchase_request_id": "purchase_requests"},
    "payment_receipt_lines": {"payment_receipt_id": "payment_receipts", "order_id": "orders",
                              "sales_invoice_id": "sales_invoices"},
    "payment_vouchers": {"order_id": "orders", "purchase_request_id": "purchase_requests"},
    "payment_voucher_lines": {"payment_voucher_id": "payment_vouchers", "purchase_request_id": "purchase_requests"},
    "department_purchase_request_lines": {"department_request_id": "department_purchase_requests"},
    "purchase_request_sources": {"purchase_request_id": "purchase_requests",
                                 "department_request_id": "department_purchase_requests"},
    "purchase_request_lines": {"purchase_request_id": "purchase_requests",
                               "department_request_line_id": "department_purchase_request_lines"},
    "purchase_deliveries": {"purchase_request_id": "purchase_requests"},
    "purchase_delivery_lines": {"delivery_id": "purchase_deliveries"},
    "purchase_invoice_lines": {"purchase_invoice_id": "purchase_invoices",
                               "purchase_delivery_line_id": "purchase_delivery_lines",
                               "purchase_request_id": "purchase_requests"},
    "stock_requests": {"luot_xuat_tm_id": "luot_xuat_thuong_mai", "delivery_trip_id": "delivery_trips"},
    # `lsx_id`: thành phẩm của lệnh nhập kho thì đơn của lệnh đo lại (khâu Lập phiếu giao chờ kho có hàng).
    "stock_request_lines": {"request_id": "stock_requests", "lsx_id": "lsx"},
    "phieu_giao_hang_dong": {"order_id": "orders", "phieu_id": "phieu_giao_hang"},
    "stock_vouchers": {"request_id": "stock_requests"},
    "stock_voucher_lines": {"voucher_id": "stock_vouchers", "request_line_id": "stock_request_lines"},
}

#: Đầu phiếu đổi (hủy, ghi nhận) thì dòng của nó trỏ tới nguồn nào cũng phải đo lại.
XUONG = {
    "sales_invoices": (("sales_invoice_lines", "sales_invoice_id"), ("sales_invoice_parts", "sales_invoice_id")),
    "purchase_requests": (("purchase_deliveries", "purchase_request_id"),
                          ("purchase_request_lines", "purchase_request_id"),
                          ("purchase_request_sources", "purchase_request_id")),
    "purchase_invoices": (("purchase_invoice_lines", "purchase_invoice_id"),),
    "payment_receipts": (("payment_receipt_lines", "payment_receipt_id"),),
    "payment_vouchers": (("payment_voucher_lines", "payment_voucher_id"),),
    "phieu_giao_hang": (("phieu_giao_hang_dong", "phieu_id"),),
}

_BANG = frozenset(NGUON) | frozenset(LEN) | frozenset(XUONG)
_DOI = "phan_viec_doi"        # khoá trong Session.info
_QUEN = "phan_viec_quen_nho"
_NHO_GIAY = 30.0
_nho: dict[int, tuple[float, bool]] = {}


def xoa_nho() -> None:
    """Quên câu trả lời "có ai khai nhận việc không"."""
    _nho.clear()


def _co_viec(session: Session) -> bool:
    khoa = id(session.get_bind())
    nho = _nho.get(khoa)
    if nho is None or nho[0] < time.monotonic():
        nho = (time.monotonic() + _NHO_GIAY, PhanViecRepository(session).co_khai_nhan())
        _nho[khoa] = nho
    return nho[1]


def _doi(session: Session) -> dict:
    # nut: (bảng, id) đã đổi. du: nút đã biết đủ cha. nguoi: tài khoản đổi vai hay bị khóa.
    return session.info.setdefault(_DOI, {"nut": set(), "du": set(), "nguoi": set()})


@event.listens_for(Session, "after_flush")
def _ghi_nho(session: Session, _ctx) -> None:
    for obj in (*session.new, *session.dirty, *session.deleted):
        if isinstance(obj, PhanViecNhan):
            xoa_nho()
            session.info[_QUEN] = True
            continue
        bang = getattr(obj, "__tablename__", None)
        if bang != "users" and bang not in _BANG:
            continue
        if obj in session.dirty and not session.is_modified(obj, include_collections=False):
            continue
        tt = inspect(obj)
        ma = tt.dict.get("id")
        if ma is None:
            continue
        if bang == "users":
            if obj not in session.new and any(tt.attrs[c].history.has_changes() for c in ("role_id", "is_active")):
                _doi(session)["nguoi"].add(ma)
            continue
        d = _doi(session)
        d["nut"].add((bang, ma))
        cha = LEN.get(bang, {})
        for cot, bang_cha in cha.items():  # chỉ đọc cái đã nạp, không phát sinh câu SQL
            su = tt.attrs[cot].history
            for x in (*(su.added or ()), *(su.unchanged or ()), *(su.deleted or ())):
                if x is not None:
                    d["nut"].add((bang_cha, x))
        if all(cot in tt.dict for cot in cha):
            d["du"].add((bang, ma))


@event.listens_for(Session, "do_orm_execute")
def _ghi_nho_hang_loat(tt) -> None:
    """UPDATE/DELETE hàng loạt không qua đối tượng: đọc trước id và cha của các dòng sắp đổi."""
    if not (tt.is_update or tt.is_delete) or tt.bind_mapper is None:
        return
    bang = tt.bind_mapper.local_table.name
    if bang == "phan_viec_nhan":
        xoa_nho()
        tt.session.info[_QUEN] = True
        return
    if (bang != "users" and bang not in _BANG) or not _co_viec(tt.session):
        return
    cha = LEN.get(bang, {})
    dong = PhanViecRepository(tt.session).cot_theo_dieu_kien(bang, tt.statement.whereclause, list(cha))
    d = _doi(tt.session)
    for ma, *gia_tri in dong:
        if bang == "users":
            d["nguoi"].add(ma)
            continue
        d["nut"].add((bang, ma))
        d["nut"].update((b, x) for b, x in zip(cha.values(), gia_tri) if x is not None)


def _ra_nguon(repo: PhanViecRepository, nut: set, du: set) -> dict[str, set[int]]:
    """Lần từ các dòng đã đổi ra chứng từ nguồn, gom câu SQL theo bảng."""
    da_xet: set = set()
    can = set(nut)
    while can:
        da_xet |= can
        theo_bang: dict[str, list[int]] = {}
        for bang, ma in can:
            theo_bang.setdefault(bang, []).append(ma)
        moi: set = set()
        for bang, ids in theo_bang.items():
            cha = LEN.get(bang)
            thieu = [i for i in ids if (bang, i) not in du]
            if cha and thieu:
                for _ma, *gia_tri in repo.cot_cua(bang, thieu, list(cha)):
                    moi.update((b, x) for b, x in zip(cha.values(), gia_tri) if x is not None)
            for con, cot in XUONG.get(bang, ()):
                moi.update((con, i) for i in repo.con_cua(con, cot, ids))
        can = moi - da_xet
    ra: dict[str, set[int]] = {}
    for bang, ma in da_xet:
        if bang in NGUON:
            ra.setdefault(NGUON[bang], set()).add(ma)
    return ra


@event.listens_for(Session, "before_commit")
def _truoc_commit(session: Session) -> None:
    if session.in_nested_transaction():
        return
    if session.new or session.dirty or session.deleted:
        session.flush()
    d = session.info.pop(_DOI, None)
    if not d or not (d["nut"] or d["nguoi"]) or not _co_viec(session):
        return
    repo = PhanViecRepository(session)
    nguon: dict[str, set[int]] = {}
    if not _an_toan(session, "chứng từ", [n for n in d["nut"]],
                    lambda: nguon.update(_ra_nguon(repo, d["nut"], d["du"]))):
        for bang, ma in d["nut"]:  # chưa lần ra nguồn được: giữ (bảng, id) để lượt quét lần lại
            repo.ghi_do_lai(bang, [ma], "không lần ra chứng từ nguồn")
        nguon = {}
    # Tập quan hệ đã nạp trong phiên có thể cũ (thêm dòng bằng khoá ngoại): đo trên dữ liệu vừa flush.
    session.expire_all()
    viec_phai_lam: list[tuple[str, set[int]]] = [("users", d["nguoi"])] if d["nguoi"] else []
    viec_phai_lam += sorted(nguon.items())  # cùng một thứ tự khóa ở mọi giao dịch
    for loai, ids in viec_phai_lam:
        loi: list[str] = []
        if not _an_toan(session, loai, sorted(ids), lambda: _do(session, loai, ids), loi):
            repo.ghi_do_lai(loai, sorted(ids), loi[0])


def _do(session: Session, loai: str, ids: set[int]) -> None:
    if loai == "users":
        may.ve_hang_nguoi_roi(session, ids)
    else:
        may.dong_bo(session, {loai: ids})


def _an_toan(session: Session, loai: str, ids: list, ham: Callable[[], None], loi: list[str] | None = None) -> bool:
    """Chạy trong savepoint: phần việc hỏng thì bỏ riêng nó, lần lưu chứng từ vẫn đi tiếp."""
    try:
        with session.begin_nested():
            ham()
        return True
    except Exception as e:  # noqa: BLE001 — việc là phần đi kèm, không được chặn lần lưu chứng từ
        _log.exception("Phân việc: đo lại hỏng ở %s %s, chứng từ vẫn lưu", loai, ids)
        if loi is not None:
            loi.append(f"{type(e).__name__}: {e}"[:2000])
        return False


def quet(db: Session, cac_loai: list[str], *, gioi_han: int = 2000, lo: int = 200) -> tuple[int, bool]:
    """Đo lại chứng từ còn dở (khi cấu hình đổi): mỗi loại tối đa `gioi_han` cái mới nhất, theo lô `lo`.
    Không commit. Trả `(số chứng từ đã đo, còn sót vì chạm giới hạn)`."""
    repo = PhanViecRepository(db)
    so, sot = 0, False
    with thong_bao.im_lang(db):
        for loai in sorted(set(cac_loai)):
            ids = repo.nguon_dang_do(loai, gioi_han + 1)
            sot = sot or len(ids) > gioi_han
            ids = ids[:gioi_han]
            for i in range(0, len(ids), lo):
                mot_lo = set(ids[i:i + lo])
                loi: list[str] = []
                if not _an_toan(db, loai, sorted(mot_lo), lambda: _do(db, loai, mot_lo), loi):
                    repo.ghi_do_lai(loai, sorted(mot_lo), loi[0])
                so += len(mot_lo)
    return so, sot


def quet_do_lai(db: Session, gioi_han: int = 200) -> int:
    """Đo lại những chứng từ mà lần lưu đo hỏng. Lượt quét nền gọi; không commit. Trả số dòng đã xong."""
    repo = PhanViecRepository(db)
    xong = 0
    for dong in repo.cho_do_lai(gioi_han):
        loai, ma, loi = dong.loai, dong.ban_ghi_id, []

        def lam() -> None:
            if loai == "users" or loai in NGUON.values():
                _do(db, loai, {ma})
            else:  # dòng còn để (bảng, id): lần ra nguồn rồi đo
                for nguon, ids in _ra_nguon(repo, {(loai, ma)}, set()).items():
                    _do(db, nguon, ids)

        if _an_toan(db, loai, [ma], lam, loi):
            repo.bo_do_lai(dong)
            xong += 1
        else:
            dong.so_lan += 1
            dong.loi = loi[0]
    return xong


@event.listens_for(Session, "after_commit")
def _sau_commit(session: Session) -> None:
    if session.info.pop(_QUEN, False):
        xoa_nho()


@event.listens_for(Session, "after_transaction_end")
def _het_giao_dich(session: Session, giao_dich) -> None:
    if giao_dich.parent is None:
        session.info.pop(_DOI, None)


# Bảng vừa dựng lại (test drop_all rồi create_all) thì câu trả lời cũ không còn đúng.
event.listen(PhanViecNhan.__table__, "after_create", lambda *_a, **_kw: xoa_nho())
