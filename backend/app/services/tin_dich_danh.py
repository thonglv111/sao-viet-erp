"""Tin bật nổi gửi đích danh thì nằm lại ở Hộp thư (27/12).

SSE chỉ tới người đang mở phần mềm. Mỗi hàm ở đây ghi dòng cho đúng những người đã nhận tin nổi, đi
đường có sẵn (`thong_bao_man.bao`, bảng `notifications` cũ khi câu do nơi phát soạn). Gọi SAU khi
nghiệp vụ đã commit. Câu không bao giờ chứa số tiền. Việc đã có dòng khác (quy trình duyệt, "bàn
giao tới tổ", "KCS báo lỗi") thì không ghi thêm. Bảng đối chiếu từng sự kiện:
`.tham-khao-qt-mold/anh-cua-minh/hop-thu-tin-noi.md`.
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from sqlalchemy import and_, delete, or_
from sqlalchemy.orm import Session

from ..models.notification import Notification
from ..models.order import Order
from ..models.user import User
from ..realtime import hub
from ..repositories.notification_repo import NotificationRepository
from ..repositories.rbac_repo import RoleRepository
from .rbac_service import AuthorizationService
from .thong_bao_man import DUOI_CHI_CHAM, bao, kenh_to

#: Dòng "đang tới đâu" của một yêu cầu kho: mỗi người mỗi yêu cầu giữ một dòng mới nhất.
KHO_TIEN_DO = "kho_tien_do"


def _kem_ly_do(db: Session, *, user_id: int, kenh: str, loai: str, ma: str, tieu_de: str, ly_do: str,
               actor_id: int | None, link_loai: str, link_id: int | None = None) -> None:
    """Tin có lý do người làm gõ: dòng đọc được (tiêu đề + lý do) nằm ở bảng `notifications`, vì
    `module_notifications` không có chỗ chứa chữ. Dòng bên module chỉ để chấm đỏ mục menu."""
    bao(db, kenh=kenh, loai=loai, actor_id=actor_id, nguoi_nhan=user_id, ma=f"{ma}{DUOI_CHI_CHAM}",
        commit=False)
    NotificationRepository(db).add(user_id=user_id, loai=loai, tieu_de=tieu_de[:200],
                                   noi_dung=f"Lý do: {ly_do}"[:500], link_loai=link_loai, link_id=link_id)
    hub.publish(user_id, {"type": "notification_new"})


def ngay_cong(db: Session, user_id: int | None, loai: str, ngay: date, *, actor_id: int | None,
              ly_do: str | None = None) -> None:
    if user_id is None:
        return
    ma = f"{ngay:%d/%m/%Y}"
    if ly_do and ly_do.strip():  # thu hồi: máy chủ bắt ghi lý do
        _kem_ly_do(db, user_id=user_id, kenh="cham_cong", loai=loai, ma=ma,
                   tieu_de=f"Công ngày {ma} của bạn đã bị thu hồi", ly_do=ly_do.strip(), actor_id=actor_id,
                   link_loai="cong_ngay", link_id=ngay.year * 100 + ngay.month)
    else:
        bao(db, kenh="cham_cong", loai=loai, actor_id=actor_id, nguoi_nhan=user_id, ma=ma)


def may_bi_thu_hoi(db: Session, user_id: int | None, *, actor_id: int | None,
                   ly_do: str | None = None) -> None:
    if user_id is None:
        return
    if ly_do and ly_do.strip():
        _kem_ly_do(db, user_id=user_id, kenh="cham_cong", loai="may_cham_cong_thu_hoi", ma="",
                   tieu_de="Máy chấm công của bạn đã bị thu hồi", ly_do=ly_do.strip(), actor_id=actor_id,
                   link_loai="may_cham_cong")
    else:
        bao(db, kenh="cham_cong", loai="may_cham_cong_thu_hoi", actor_id=actor_id, nguoi_nhan=user_id)


def phieu_luong(db: Session, loai: str, user_ids: Iterable[int], *, nam: int, thang: int) -> None:
    """`actor_id` để trống: người công bố cũng phải thấy phiếu của chính mình."""
    bao(db, kenh="luong", loai=loai, actor_id=None, nguoi_nhan=user_ids, ma=f"{thang:02d}/{nam}")


def hen_chuyen_toi(db: Session, user_id: int, so: int, *, actor_id: int | None) -> None:
    bao(db, kenh="khach_hang", loai="cham_soc_chuyen_toi", actor_id=actor_id, nguoi_nhan=user_id, ma=str(so))


def bao_hong_lai(db: Session, user_ids: Iterable[int], ma_phieu: str) -> None:
    bao(db, kenh="ky_thuat_may", loai="bao_hong_lai", actor_id=None, nguoi_nhan=user_ids, ma=ma_phieu)


def bao_hong_ket_qua(db: Session, user_id: int, ma: str, *, da_lap_phieu: bool,
                     actor_id: int | None, ly_do: str | None = None) -> None:
    if not da_lap_phieu and ly_do and ly_do.strip():
        _kem_ly_do(db, user_id=user_id, kenh="ky_thuat_may", loai="bao_hong_tu_choi", ma=ma,
                   tieu_de=f"Báo hỏng {ma} không lập phiếu", ly_do=ly_do.strip(), actor_id=actor_id,
                   link_loai="bao_hong")
        return
    bao(db, kenh="ky_thuat_may", loai="bao_hong_tiep_nhan" if da_lap_phieu else "bao_hong_tu_choi",
        actor_id=actor_id, nguoi_nhan=user_id, ma=ma)


def giao_viec(db: Session, *, user_id: int | None, department_id: int | None, lsx_ma: str | None,
              actor_id: int | None) -> None:
    if user_id is not None and department_id:
        bao(db, kenh=kenh_to(department_id), loai="viec_duoc_giao", actor_id=actor_id,
            nguoi_nhan=user_id, ma=lsx_ma)


def ban_giao(db: Session, res: dict, *, actor_id: int | None) -> None:
    """Hai tin chưa có dòng nào: bên nhận đã xác nhận (tổ giao) và hàng sẵn sàng mang đi gia công
    (người lập phiếu giao). Lần giao mới hay vừa sửa đã có "bàn giao hàng tới tổ" ở bàn tổ nhận."""
    nguoi = res.get("notify_user_ids") or []
    if res.get("su_kien") == "xac_nhan" and res.get("nguon_department_id"):
        bao(db, kenh=kenh_to(res["nguon_department_id"]), loai="ban_giao_xac_nhan", actor_id=actor_id,
            nguoi_nhan=nguoi, ma=res.get("lsx_ma"))
    elif res.get("su_kien") == "san_sang_giao":
        bao(db, kenh="thue_gia_cong", loai="ban_giao_gia_cong", actor_id=actor_id, nguoi_nhan=nguoi,
            ma=res.get("lsx_ma"))


def kcs_dat(db: Session, res: dict, *, actor_id: int | None) -> None:
    """Kết quả kiểm không có lỗi. Có lỗi thì bàn tổ đã có dòng "KCS báo lỗi"."""
    so_loi = res.get("so_loi_cua_to", res.get("so_loi")) or 0
    if so_loi == 0 and res.get("department_id"):
        bao(db, kenh=kenh_to(res["department_id"]), loai="kcs_ket_qua", actor_id=actor_id,
            nguoi_nhan=res.get("notify_user_ids") or [], ma=res.get("lsx_ma"))


def lenh_dong(db: Session, res: dict, *, actor_id: int | None) -> None:
    """Lệnh đóng / mở lại phát rộng cho mọi màn bày lệnh; chỉ giữ một dòng cho người phụ trách đơn, khi
    người đó nhận được tin nổi (Xem Lệnh sản xuất hay Đơn hàng bán, như màn hình đang lọc) và không
    phải người bấm."""
    don = db.get(Order, res.get("order_id") or 0)
    uid = getattr(don, "sale_user_id", None)
    if not uid or uid == actor_id:
        return
    nguoi = db.get(User, uid)
    quyen = AuthorizationService(RoleRepository(db))
    if nguoi is None or not (quyen.can(nguoi, "san_xuat", "read") or quyen.can(nguoi, "don_hang_ban", "read")):
        return
    ma = ", ".join(res.get("lenh_ma") or []) or "sản xuất"
    mo_lai = res.get("kieu") == "mo_lai"
    phu = f"Đơn {don.order_no}"
    if not mo_lai and res.get("da_dat") is not None:
        so = _so(res["da_dat"])
        if res.get("muc_tieu") is not None:
            so += f"/{_so(res['muc_tieu'])}"
        phu += f" đạt {so} {res.get('don_vi') or ''}".rstrip()
    NotificationRepository(db).add(
        user_id=uid, loai="lenh_mo_lai" if mo_lai else "lenh_dong",
        tieu_de=f"Lệnh {ma} {'đã được mở lại' if mo_lai else 'đã đóng'}"[:200], noi_dung=phu[:500],
        link_loai="don_hang", link_id=don.id)
    hub.publish(uid, {"type": "notification_new"})


def _so(x: float) -> str:
    """Số lượng viết kiểu Việt: 3.000 · 12,5."""
    return f"{x:,.3f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",").replace(" ", ".")


def may_hu_to_khac(db: Session, department_ids: Iterable[int], ma: str | None) -> None:
    """Một dòng cho mỗi tổ đang chạy việc trên máy (cả người xem bàn tổ, đúng nơi tin nổi đã tới)."""
    for to in sorted({t for t in department_ids if t}):
        bao(db, kenh=kenh_to(to), loai="may_hu_to_khac", actor_id=None, ma=ma)


def bo_tien_do(db: Session, *, user_id: int, request_id: int, ma: str) -> None:
    """Bỏ dòng "đang tới đâu" của yêu cầu: dòng mới hơn về cùng yêu cầu sắp thay nó. Không commit.

    Dòng của yêu cầu kho trỏ tới chính yêu cầu; dòng của đề nghị thuộc phiếu giao trỏ tới phiếu, nên
    nhận ra nó bằng mã đề nghị ở cuối dòng phụ (một phiếu có thể có nhiều đề nghị)."""
    db.execute(delete(Notification).where(
        Notification.user_id == user_id, Notification.loai == KHO_TIEN_DO,
        or_(and_(Notification.link_loai == "kho_mine", Notification.link_id == request_id),
            and_(Notification.link_loai == "phieu_giao_hang", Notification.noi_dung.like(f"% {ma}")))))


def kho_tien_do(db: Session, *, user_id: int, request_id: int, ma: str, cau: str,
                phu: str | None = None, phieu_giao_id: int | None = None) -> None:
    """`phieu_giao_id`: đề nghị thuộc phiếu giao hàng ⇒ bấm dòng mở phiếu đó (`phu` kết bằng mã)."""
    bo_tien_do(db, user_id=user_id, request_id=request_id, ma=ma)
    NotificationRepository(db).add(
        user_id=user_id, loai=KHO_TIEN_DO, tieu_de=cau, noi_dung=phu or ma,
        link_loai="phieu_giao_hang" if phieu_giao_id else "kho_mine", link_id=phieu_giao_id or request_id)
    hub.publish(user_id, {"type": "notification_new"})


def giao_hang(db: Session, user_id: int, tieu_de: str, noi_dung: str | None = None, *,
              link_loai: str, link_id: int | None) -> None:
    """Tin giao hàng: tiêu đề nói chuyện gì xảy ra, dòng phụ nói phần còn lại. Câu của tin nổi có dạng
    "việc đã xảy ra — nên làm gì" thì tự tách ở dấu gạch."""
    if noi_dung is None:
        tieu_de, _, duoi = tieu_de.partition(" — ")
        noi_dung = (duoi[:1].upper() + duoi[1:]) or None
    NotificationRepository(db).add(user_id=user_id, loai="giao_hang", tieu_de=tieu_de.rstrip(".")[:200],
                                   noi_dung=noi_dung[:500] if noi_dung else None,
                                   link_loai=link_loai, link_id=link_id)
    hub.publish(user_id, {"type": "notification_new"})
