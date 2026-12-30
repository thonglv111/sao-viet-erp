"""Hàng chờ "đã giao chưa ghi chứng từ" (04/12/2026).

Chứng từ bán do người ghi tay, máy không tự sinh. Để khoản đã giao không bị quên, máy bày các lượt
khách đã nhận còn phần chưa ghi, của mọi đơn đã chốt, theo khách. Ghi đủ thì lượt rụng khỏi danh sách
(không còn dòng nào có số lượng còn lại).

Nguồn "đã giao": `delivery_trip_lines` của chuyến `thanh_cong` / `giao_thieu` và
`luot_xuat_thuong_mai_dong` của lượt `da_xuat` — qua `gia_tri_theo_dong_luot`. Không dùng
`order_repo._da_giao_dong` (không đếm lượt thương mại).
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from ...repositories.hoa_don_ban_repo import HoaDonBanRepository
from ..hoa_don_theo_giao import gia_tri_luot_giao
from .gia_tri_luot import KIND_TM, KIND_TRIP, doc_dong_don, gia_tri_theo_dong_luot, la_don_thuong_mai
from .tien_dong import qty_con, tien_dong_hang

LOAI_THONG_BAO = "luot_khach_nhan"


def bao_luot_khach_nhan(db: Session, *, actor_id: int | None, order_id: int | None, ma: str | None = None) -> None:
    """Một lượt vừa thành "khách đã nhận" ⇒ chấm không số ở mục Hóa đơn bán + đẩy SSE. Dòng thông báo đi
    chung giao dịch đang mở, SSE chỉ bắn khi giao dịch đó commit. Nuốt lỗi: việc phụ này không được
    làm hỏng nghiệp vụ giao hàng."""
    if not order_id:
        return
    try:
        from ..thong_bao_man import bao

        bao(db, kenh="hoa_don_ban", loai=LOAI_THONG_BAO, actor_id=actor_id, ma=ma, commit=False)
    except Exception:
        pass


def _luot_cua_don(db: Session, order) -> list:
    if la_don_thuong_mai(db, order.id):
        from ..thuong_mai.hoa_don import luot_xuat_nhu_luot_giao

        return luot_xuat_nhu_luot_giao(db, order)
    from ...repositories.delivery_repo import DeliveryRepository

    return DeliveryRepository(db).luot_khach_da_nhan_cua_don(order.id)


def ma_luot_cua_don(repo: HoaDonBanRepository, order) -> dict[tuple[str, int], str]:
    """`{(kind_luot, luot_id): mã}` của các lượt khách đã nhận của một đơn — CÙNG cách dựng mã với
    `luot_chua_ghi_cua_don` (số phiếu giao của chuyến, hoặc mã lượt xuất thương mại)."""
    db = repo.db
    kind = KIND_TM if la_don_thuong_mai(db, order.id) else KIND_TRIP
    return {(kind, int(r["trip_id"])): (r.get("ma") or f"#{r['trip_id']}")
            for r in gia_tri_luot_giao(order, _luot_cua_don(db, order))}


def luot_chua_ghi_cua_don(repo: HoaDonBanRepository, order) -> list[dict]:
    """Lượt khách đã nhận của một đơn còn phần chưa ghi, kèm dòng gợi ý (số lượng, tiền còn lại)."""
    db = repo.db
    ket_qua = gia_tri_theo_dong_luot(db, order.id)
    if not ket_qua:
        return []
    da_ghi = repo.da_ghi_theo_cap(order.id)
    from ..phieu_giao_hang.kho import tra_cho_kho

    cho_tra = tra_cho_kho(db, order.id)
    thong_tin = {r["trip_id"]: r for r in gia_tri_luot_giao(order, _luot_cua_don(db, order))}
    mo_ta = {ln.id: ln.description for ln in order.lines}
    ra: dict[tuple[str, int], dict] = {}
    for (lid, kind, luot_id), gt in sorted(ket_qua.items(), key=lambda kv: (kv[0][2], kv[0][0])):
        da = da_ghi.get((lid, kind, luot_id))
        con = qty_con(gt, da) - cho_tra.get((lid, kind, luot_id), (0, []))[0]
        if con <= 0:
            continue
        t = tien_dong_hang(gt, da, con)
        tt = thong_tin.get(luot_id) or {}
        nhom = ra.setdefault((kind, luot_id), {
            "order_id": order.id, "order_code": order.order_no, "kind_luot": kind, "luot_id": luot_id,
            "ma": tt.get("ma") or f"#{luot_id}", "ngay_giao": tt.get("ngay_giao"),
            "gia_tri": int(tt.get("gia_tri") or 0), "gia_tri_con": 0, "dong": [],
        })
        nhom["gia_tri_con"] += t.thanh_tien
        nhom["dong"].append({
            "order_id": order.id, "order_code": order.order_no, "order_line_id": lid,
            "mo_ta_hang": mo_ta.get(lid), "kind_luot": kind, "luot_id": luot_id,
            "qty_giao": gt.qty_giao, "qty_da_ghi": int((da or {}).get("qty", 0)), "qty_con": con,
            "don_gia": t.don_gia, "vat_pct": t.vat_pct, "tien_truoc_thue": t.tien_truoc_thue,
            "tien_thue": t.tien_thue, "thanh_tien": t.thanh_tien, "chiet_khau": t.chiet_khau,
            "ke_gia": t.ke_gia,
        })
    return list(ra.values())


def luot_chua_ghi(repo: HoaDonBanRepository, customer_id: int) -> list[dict]:
    """Mọi lượt chưa ghi hết của khách, mọi đơn đã chốt, theo thứ tự đơn rồi lượt."""
    ra: list[dict] = []
    for don in repo.don_chot_cua_khach(customer_id):
        ra.extend(luot_chua_ghi_cua_don(repo, don))
    return ra


def hang_cho(repo: HoaDonBanRepository) -> list[dict]:
    """Theo khách: số lượt, số đơn và giá trị còn chưa ghi. Chỉ duyệt đơn đã chốt CÓ lượt khách nhận."""
    co_luot = set(_don_co_luot_nhan(repo.db))
    if not co_luot:
        return []
    theo_khach: dict[int, dict] = {}
    for don in repo.don_chot_co_luot():
        if don.id not in co_luot:
            continue
        luot = luot_chua_ghi_cua_don(repo, don)
        if not luot:
            continue
        g = theo_khach.setdefault(int(don.customer_id), {
            "customer_id": int(don.customer_id), "so_luot": 0, "don": set(), "gia_tri_con": 0,
            "ngay_som": None,
        })
        g["so_luot"] += len(luot)
        g["don"].add(don.id)
        g["gia_tri_con"] += sum(l["gia_tri_con"] for l in luot)
        # Ngày nhận lấy từ chính các lượt đã dựng ở trên: không thêm truy vấn theo khách hay theo lượt.
        ngay = [l["ngay_giao"] for l in luot if l.get("ngay_giao") is not None]
        if ngay:
            som = min(ngay, key=str)
            g["ngay_som"] = som if g["ngay_som"] is None or str(som) < str(g["ngay_som"]) else g["ngay_som"]
    ten = repo.ten_khach(theo_khach)
    return sorted((
        {"customer_id": g["customer_id"], "customer_name": ten.get(g["customer_id"], ""),
         "so_luot": g["so_luot"], "so_don": len(g["don"]), "gia_tri_con": g["gia_tri_con"],
         "ngay_giao_som_nhat": g["ngay_som"]}
        for g in theo_khach.values()
    ), key=lambda r: r["customer_name"])


def _don_co_luot_nhan(db: Session) -> list[int]:
    ra = {int(r[0]) for r in db.execute(text(
        "SELECT DISTINCT r.order_id FROM delivery_requests r JOIN delivery_trips t ON t.request_id = r.id "
        "WHERE t.trang_thai IN ('thanh_cong', 'giao_thieu')"
    )).all()}
    ra |= {int(r[0]) for r in db.execute(text(
        "SELECT DISTINCT order_id FROM luot_xuat_thuong_mai WHERE trang_thai = 'da_xuat'"
    )).all()}
    return sorted(ra)


__all__ = ["bao_luot_khach_nhan", "doc_dong_don", "hang_cho", "luot_chua_ghi", "luot_chua_ghi_cua_don",
           "ma_luot_cua_don"]
