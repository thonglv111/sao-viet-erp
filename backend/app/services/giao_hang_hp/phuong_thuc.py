"""Cách giao của mỗi lần xuất hàng (docs/design-giao-hang-ha-phuong.md §3, §7, §8).

Gọi từ router của phân hệ mới, SAU khi đường xuất cũ đã lập yêu cầu kho (đơn sản xuất) hoặc lượt xuất
(đơn thương mại). Không đụng file nào của module Giao hàng cũ.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ...models.customer import Customer
from ...models.giao_hang_hp import PT_DICH_VU, PT_KHONG_GIAO, PT_LOAI, PT_NOI_BO, PhuongThucGiaoHp
from ...realtime import hub
from ...repositories.giao_hang_hp_repo import GiaoHangHpRepository
from ...repositories.notification_repo import NotificationRepository

TEN_LOAI = {
    PT_KHONG_GIAO: "Không cần giao",
    PT_NOI_BO: "Giao hàng nội bộ",
    PT_DICH_VU: "Giao hàng dịch vụ",
}


class PhuongThucLoi(ValueError):
    """Lỗi người dùng sửa được — router trả 400."""


def kiem(db: Session, pt: dict | None, *, du: bool = True) -> dict:
    """Chuẩn hoá + kiểm cách giao. Trả dict cột để ghi. Trường không thuộc cách đã chọn bị bỏ.
    `du=False` (phiếu còn nháp): được thiếu, nhưng ô nào đã chọn thì vẫn phải đúng."""
    pt = dict(pt or {})
    loai = (pt.get("loai") or "").strip()
    if loai not in PT_LOAI:
        raise PhuongThucLoi("Chọn cách giao hàng cho lần xuất này.")
    repo = GiaoHangHpRepository(db)
    ra: dict = {"loai": loai, "nguoi_giao_id": None, "xe_id": None, "don_vi_vc_id": None,
                "tien_cuoc": None, "ma_van_don": None}
    if loai == PT_NOI_BO:
        nguoi = pt.get("nguoi_giao_id")
        if not nguoi and du:
            raise PhuongThucLoi("Chọn người giao.")
        if nguoi and not repo.la_nguoi_giao(int(nguoi)):
            raise PhuongThucLoi("Người giao phải là nhân viên bộ phận giao hàng đang làm việc.")
        ra["nguoi_giao_id"] = int(nguoi) if nguoi else None
        xe_id = pt.get("xe_id")
        if xe_id:
            xe = repo.get_xe(int(xe_id))
            if xe is None or not xe.active:
                raise PhuongThucLoi("Xe đã chọn không còn dùng.")
            ra["xe_id"] = xe.id
    elif loai == PT_DICH_VU:
        dv = pt.get("don_vi_vc_id")
        if not dv and du:
            raise PhuongThucLoi("Chọn đơn vị vận chuyển.")
        if dv:
            dvvc = repo.get_dvvc(int(dv))
            if dvvc is None or not dvvc.active:
                raise PhuongThucLoi("Đơn vị vận chuyển đã chọn không còn trong danh sách.")
            ra["don_vi_vc_id"] = dvvc.id
        cuoc = pt.get("tien_cuoc")
        if cuoc is None and du:
            raise PhuongThucLoi("Gõ tiền cước.")
        if cuoc is not None and int(cuoc) < 0:
            raise PhuongThucLoi("Tiền cước không được âm.")
        ra["tien_cuoc"] = int(cuoc) if cuoc is not None else None
        ma = (pt.get("ma_van_don") or "").strip()
        ra["ma_van_don"] = ma[:64] or None
    return ra


def ghi_phieu(db: Session, phieu_id: int, *, actor, pt: dict) -> None:
    """Cách giao của CẢ phiếu giao hàng (một dòng, cước tính một lần). `loai` trống là bỏ chọn. Chưa commit."""
    repo = GiaoHangHpRepository(db)
    cu = repo.cua_phieu(phieu_id)
    if not (pt.get("loai") or "").strip():
        if cu is not None:
            repo.xoa(cu)
        return
    pt = dict(pt)
    # Người không xem được tiền nhận ô cước trống: để trống nghĩa là giữ số đã ghi của cùng đơn vị.
    if cu is not None and pt.get("tien_cuoc") is None and pt.get("don_vi_vc_id") == cu.don_vi_vc_id:
        pt["tien_cuoc"] = cu.tien_cuoc
    cot = kiem(db, pt, du=False)
    if cu is None:
        repo.them(phieu_giao_hang_id=int(phieu_id), nguoi_chon_id=getattr(actor, "id", None), **cot)
        return
    for k, v in cot.items():
        setattr(cu, k, v)
    cu.nguoi_chon_id = getattr(actor, "id", None)
    db.flush()


def bien_so_xe_cua_phieu(db: Session, phieu_id: int) -> str | None:
    """Biển số của xe đã chọn khi phiếu giao nội bộ: phiếu chép số này vào ô biển số của nó."""
    repo = GiaoHangHpRepository(db)
    row = repo.cua_phieu(phieu_id)
    xe = repo.get_xe(row.xe_id) if row is not None and row.loai == PT_NOI_BO and row.xe_id else None
    return xe.ma if xe is not None else None


def kiem_phieu(db: Session, phieu_id: int) -> None:
    """Trước khi gửi kho hay gửi duyệt: phiếu phải đủ cách giao."""
    row = GiaoHangHpRepository(db).cua_phieu(phieu_id)
    kiem(db, None if row is None else {
        k: getattr(row, k) for k in
        ("loai", "nguoi_giao_id", "xe_id", "don_vi_vc_id", "tien_cuoc", "ma_van_don")})


def can_dia_chi(db: Session, phieu_id: int) -> bool:
    """Cách giao của phiếu có đưa hàng tới nơi không."""
    row = GiaoHangHpRepository(db).cua_phieu(phieu_id)
    return row is not None and row.loai != PT_KHONG_GIAO


def cua_phieu(db: Session, phieu_id: int, *, xem_tien: bool) -> dict | None:
    """Cách giao của phiếu kèm tên để hiện."""
    repo = GiaoHangHpRepository(db)
    row = repo.theo_phieu([phieu_id]).get(phieu_id)
    return ra_dict(db, [repo.ban_hien(row)], xem_tien=xem_tien)[0] if row is not None else None


def bao_nguoi_giao_phieu(db: Session, phieu_id: int) -> None:
    """Phiếu vừa gửi kho mà giao nội bộ ⇒ báo người giao. Gọi SAU commit, nuốt lỗi."""
    try:
        repo = GiaoHangHpRepository(db)
        row = repo.cua_phieu(phieu_id)
        if row is None or row.loai != PT_NOI_BO or not row.nguoi_giao_id or row.nguoi_giao_id == row.nguoi_chon_id:
            return
        ma, khach = repo.ma_va_khach_cua_phieu(phieu_id)
        cau = f"Bạn giao phiếu {ma}" + (f" cho {khach}" if khach else "")
        xe = repo.get_xe(row.xe_id) if row.xe_id else None
        if xe is not None:
            cau += f", xe {xe.ten} ({xe.ma})"
        cau += "."
        NotificationRepository(db).add_many(
            [row.nguoi_giao_id], loai="giao_hang_hp", tieu_de="Bạn có hàng cần giao", noi_dung=cau[:500])
        hub.publish(int(row.nguoi_giao_id), {"type": "notification_new"})
        hub.publish(int(row.nguoi_giao_id), {"type": "giao_hang_chuyen", "viec": "giao_hp", "message": cau})
    except Exception:
        return


def ghi(db: Session, *, order_id: int, actor, cot: dict, stock_request_id: int | None = None,
        luot_xuat_tm_id: int | None = None, ma_lan_xuat: str | None = None) -> PhuongThucGiaoHp:
    """Ghi một dòng cách giao (chưa commit). Người chọn lấy từ tài khoản."""
    return GiaoHangHpRepository(db).them(
        order_id=int(order_id), stock_request_id=stock_request_id, luot_xuat_tm_id=luot_xuat_tm_id,
        ma_lan_xuat=(ma_lan_xuat or None), nguoi_chon_id=getattr(actor, "id", None), **cot)


def bao_nguoi_giao(db: Session, row: PhuongThucGiaoHp, order) -> None:
    """Giao nội bộ ⇒ báo NGAY người giao (toast + một dòng thông báo). Gọi SAU commit, nuốt lỗi:
    đây là thông báo, hỏng thì lần xuất vẫn đúng."""
    try:
        if row.loai != PT_NOI_BO or not row.nguoi_giao_id or row.nguoi_giao_id == row.nguoi_chon_id:
            return
        repo = GiaoHangHpRepository(db)
        xe = repo.get_xe(row.xe_id) if row.xe_id else None
        khach = db.get(Customer, order.customer_id) if order.customer_id else None
        ma = row.ma_lan_xuat or order.order_no
        cau = f"Bạn giao lần xuất {ma} của đơn {order.order_no}"
        if khach is not None:
            cau += f" cho {khach.name}"
        if xe is not None:
            cau += f", xe {xe.ten} ({xe.ma})"
        cau += "."
        NotificationRepository(db).add_many(
            [row.nguoi_giao_id], loai="giao_hang_hp", tieu_de="Bạn có hàng cần giao", noi_dung=cau[:500])
        hub.publish(int(row.nguoi_giao_id), {"type": "notification_new"})
        # Sự kiện có sẵn của người giao — giao diện hiện toast ngay, không cần sửa màn nào.
        hub.publish(int(row.nguoi_giao_id), {
            "type": "giao_hang_chuyen", "viec": "giao_hp", "order_id": order.id, "message": cau})
    except Exception:
        return


def ra_dict(db: Session, rows: list[PhuongThucGiaoHp], *, xem_tien: bool) -> list[dict]:
    """Dòng trả ra API, đã tra tên. Tiền cước xoá khi người xem không có quyền xem tiền."""
    repo = GiaoHangHpRepository(db)
    ten = repo.ten_nguoi([r.nguoi_giao_id for r in rows] + [r.nguoi_chon_id for r in rows])
    xe = repo.xe_theo_ids(r.xe_id for r in rows)
    dvvc = repo.dvvc_theo_ids(r.don_vi_vc_id for r in rows)
    yc_giao = repo.yeu_cau_giao_theo_yc_kho(r.stock_request_id for r in rows)
    ra = []
    for r in rows:
        x = xe.get(r.xe_id) if r.xe_id else None
        n = dvvc.get(r.don_vi_vc_id) if r.don_vi_vc_id else None
        ra.append({
            "id": r.id, "order_id": r.order_id, "stock_request_id": r.stock_request_id,
            "delivery_request_id": getattr(r, "delivery_request_id", None) or yc_giao.get(r.stock_request_id),
            "luot_xuat_tm_id": r.luot_xuat_tm_id, "ma_lan_xuat": r.ma_lan_xuat, "loai": r.loai,
            "nguoi_giao_id": r.nguoi_giao_id, "nguoi_giao_ten": ten.get(r.nguoi_giao_id),
            "xe_id": r.xe_id, "xe_ten": x.ten if x else None, "xe_bien_so": x.ma if x else None,
            "don_vi_vc_id": r.don_vi_vc_id, "don_vi_vc_ten": n.ten if n else None,
            "tien_cuoc": r.tien_cuoc if xem_tien else None, "ma_van_don": r.ma_van_don,
            "nguoi_chon_ten": ten.get(r.nguoi_chon_id), "created_at": r.created_at,
        })
    return ra
