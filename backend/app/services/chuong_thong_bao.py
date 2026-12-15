"""Quả chuông thông báo trên thanh đầu (dựng lại 15/12/2026).

Số trên chuông = tổng dòng CHƯA XEM của người gọi, gộp mọi kênh, đúng luật thấy của chấm đỏ thanh
bên (`thong_bao_man.dieu_kien_cua` — không có luật thứ hai). Danh sách = các dòng gần nhất người đó
được thấy; câu chữ dựng từ `event_type` qua MỘT bảng nhãn (`NHAN_LOAI`), loại chưa có nhãn thì dùng
câu chung theo kênh — không bao giờ in mã thô. Câu không chứa số tiền.

Bảng cũ `notifications` (thời chuông cũ) vẫn còn được ghi ở kho / khuôn / giao hàng nên gộp vào cùng
danh sách (tin đích danh, `read_at` NULL = chưa xem).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.order import Order
from ..models.quotation import Quote
from ..models.user import User
from ..repositories.module_notification_repo import ModuleNotificationRepository
from ..repositories.notification_repo import NotificationRepository
from ..schemas.chuong_thong_bao import ChuongDich, ChuongDong, ChuongOut
from .thong_bao_man import dieu_kien_cua

SO_DONG = 30
SO_NGAY = 14

# loại sự kiện → câu. `{ma}` chỉ điền khi `ma` là mã chứng từ đọc được; loại có `ma` là số nội bộ
# (đơn nghỉ phép, tăng ca…) hoặc câu ghép sẵn thì không dùng `{ma}`.
NHAN_LOAI: dict[str, str] = {
    "bao_gia_cho_duyet": "Trình duyệt báo giá {ma}",
    "bao_gia_quyet_dinh": "Báo giá {ma} đã có kết quả duyệt",
    "don_cho_coc": "Đơn hàng {ma} chờ ghi cọc",
    "don_du_coc": "Đơn hàng {ma} đã đủ cọc",
    "don_chuyen_sx": "Đơn hàng {ma} chuyển sang sản xuất",
    "coc_cho_thu": "Đơn {ma} đã chốt, chờ thu cọc",
    "hoa_don_cho_thu": "Hóa đơn {ma} chờ thu tiền",
    "tra_lai_khach": "Đơn {ma} có tiền chờ trả lại khách",
    "ck_ke_cho_chi": "Hóa đơn {ma} đã thu đủ, chờ chi chiết khấu hoặc kê",
    "tam_ung_moi": "Có đề nghị tạm ứng mới chờ duyệt",
    "tam_ung_quyet_dinh": "Đề nghị tạm ứng đã có kết quả duyệt",
    "nghi_phep_moi": "Có đơn nghỉ phép mới chờ duyệt",
    "nghi_phep_xin_huy": "Có yêu cầu hủy đơn nghỉ chờ duyệt",
    "nghi_phep_quyet_dinh": "Đơn nghỉ phép của bạn đã có kết quả duyệt",
    "tang_ca_moi": "Có phiếu tăng ca mới chờ duyệt",
    "tang_ca_xin_huy": "Có yêu cầu hủy phiếu tăng ca chờ duyệt",
    "tang_ca_quyet_dinh": "Phiếu tăng ca của bạn đã có kết quả duyệt",
    "di_muon_moi": "Có phiếu đi muộn hoặc về sớm mới chờ duyệt",
    "di_muon_quyet_dinh": "Phiếu đi muộn hoặc về sớm của bạn đã có kết quả duyệt",
    "doi_ca": "Ca làm việc của bạn vừa được thay đổi",
    "lenh_cho_xep": "Lệnh {ma} vào hàng chờ xếp lịch",
    "tu_day_ket": "Lệnh {ma} tới giờ hẹn mà chưa đẩy được",
    "giao_don_lam_lenh": "Đơn hàng {ma} được giao làm lệnh sản xuất",
    "tao_lsx_ho": "Có lệnh sản xuất tạo hộ cho đơn {ma}",
    "viec_moi": "Tổ có việc mới",
    "lenh_moi": "Bộ phận có việc mới chờ giao",
    "kho_yeu_cau_moi": "Có yêu cầu kho {ma} chờ lập phiếu",
    "kho_yeu_cau_phat_hanh": "Lệnh sản xuất vừa phát hành, có yêu cầu xuất vật tư chờ lập phiếu",
    "kho_phan_hoi": "Yêu cầu kho {ma} có phản hồi",
    "luot_khach_nhan": "Khách đã nhận hàng, chờ ghi hóa đơn bán",
    "hoa_don_doi": "Hóa đơn mua có thay đổi",
    "dot_da_nhan": "Đợt hàng {ma} đã nhận, chờ hóa đơn mua",
    "bao_tri_den_han": "Phiếu bảo trì {ma} đến hạn",
    "cham_soc_den_han": "Có lịch chăm sóc khách đến hạn",
    "cham_soc_duoc_giao": "Bạn được giao một việc chăm sóc khách",
    "bao_hong_moi": "Có báo hỏng máy {ma}",
}

# Loại chưa có nhãn: câu chung theo kênh, kèm tên màn.
NHAN_KENH: dict[str, str] = {
    "thu_mua": "Mua hàng",
    "ke_toan": "Kế toán",
    "luong": "Lương",
    "nghi_phep": "Nghỉ phép",
    "tang_ca": "Tăng ca",
    "cham_cong": "Chấm công",
    "bao_gia": "Báo giá",
    "don_hang_ban": "Đơn hàng bán",
    "san_xuat": "Kế hoạch sản xuất",
    "xep_lich": "Xếp lịch",
    "kho": "Kho",
    "phieu_chi": "Phiếu chi",
    "phieu_thu": "Phiếu thu",
    "hoa_don_ban": "Hóa đơn bán",
    "hoa_don_mua": "Hóa đơn mua",
    "ky_thuat_may": "Sửa chữa máy",
    "phieu_bao_tri": "Phiếu bảo trì",
    "khach_hang": "Khách hàng",
}


def _ten_man(kenh: str) -> str:
    if kenh in NHAN_KENH:
        return NHAN_KENH[kenh]
    if kenh.startswith("to_sx_"):
        return "Việc của tổ"
    if kenh.startswith("ke_hoach_bp_"):
        return "Kế hoạch của bộ phận"
    return "hệ thống"


def cau_cua(kenh: str, loai: str, ma: str | None) -> str:
    mau = NHAN_LOAI.get(loai)
    if mau is None:
        return f"Có việc mới ở {_ten_man(kenh)}"
    if "{ma}" in mau:
        return mau.format(ma=ma) if ma else mau.replace(" {ma}", "").replace("{ma} ", "")
    return mau


def _dich(kenh: str, ma: str | None, tra_id: dict[tuple[str, str], int], loai: str) -> ChuongDich:
    """Đích bấm: màn của kênh (điều hướng dựng ở FE theo kênh), thêm tham số mở thẳng chứng từ khi
    máy chủ tra được id từ mã."""
    params: dict = {}
    if ma:
        if kenh == "bao_gia" and ("quote", ma) in tra_id:
            params["openQuoteId"] = tra_id[("quote", ma)]
        elif kenh == "don_hang_ban" and ("order", ma) in tra_id:
            params["openOrderId"] = tra_id[("order", ma)]
    return ChuongDich(kenh=kenh, params=params)


def _tra_id(db: Session, dong: list[dict]) -> dict[tuple[str, str], int]:
    quotes = {d["source_code"] for d in dong if d["channel"] == "bao_gia" and d["source_code"]}
    orders = {d["source_code"] for d in dong if d["channel"] == "don_hang_ban" and d["source_code"]}
    kq: dict[tuple[str, str], int] = {}
    if quotes:
        for i, ma in db.execute(select(Quote.id, Quote.quote_number).where(Quote.quote_number.in_(quotes))).all():
            kq[("quote", ma)] = i
    if orders:
        for i, ma in db.execute(select(Order.id, Order.order_no).where(Order.order_no.in_(orders))).all():
            kq[("order", ma)] = i
    return kq


def _tu(now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)) - timedelta(days=SO_NGAY)


def dem(db: Session, authz, user, *, now: datetime | None = None) -> int:
    """Số chưa xem gộp mọi kênh (MỘT câu đếm) + tin chưa đọc của bảng cũ."""
    moi = ModuleNotificationRepository(db).dem_chua_xem(user.id, dieu_kien_cua(db, authz, user))
    return moi + NotificationRepository(db).dem_chua_doc_tu(user.id, _tu(now))


def liet_ke(db: Session, authz, user, *, now: datetime | None = None) -> ChuongOut:
    tu = _tu(now)
    repo = ModuleNotificationRepository(db)
    dk = dieu_kien_cua(db, authz, user)
    moi = repo.gan_day(user.id, dk, tu=tu, gioi_han=SO_DONG)
    cu = NotificationRepository(db).gan_day_tu(user.id, tu, SO_DONG)
    tra_id = _tra_id(db, moi)
    ten = {
        i: (n or u)
        for i, n, u in db.execute(
            select(User.id, User.name, User.username).where(
                User.id.in_({d["actor_user_id"] for d in moi if d["actor_user_id"]} or {0})
            )
        ).all()
    }
    dong: list[ChuongDong] = []
    for d in moi:
        dong.append(ChuongDong(
            khoa=f"moi:{d['id']}", nguon="moi", id=d["id"],
            cau=cau_cua(d["channel"], d["event_type"], d["source_code"]),
            nguoi_lam=ten.get(d["actor_user_id"]), luc=_co_mui(d["created_at"]),
            chua_xem=bool(d["chua_xem"]),
            dich=_dich(d["channel"], d["source_code"], tra_id, d["event_type"]),
        ))
    for n in cu:
        dich = ChuongDich()
        if n.link_loai in ("kho_inbox", "kho_mine"):
            dich = ChuongDich(
                kenh="kho", params={"khoOpenRequest": {
                    "id": n.link_id, "view": "denghi" if n.link_loai == "kho_inbox" else "yeucau"}}
            ) if n.link_id else ChuongDich(kenh="kho")
        dong.append(ChuongDong(
            khoa=f"cu:{n.id}", nguon="cu", id=n.id, cau=n.tieu_de, chi_tiet=n.noi_dung,
            luc=_co_mui(n.created_at), chua_xem=n.read_at is None, dich=dich,
        ))
    dong.sort(key=lambda x: (x.luc, x.id), reverse=True)
    return ChuongOut(chua_xem=dem(db, authz, user, now=now), dong=dong[:SO_DONG])


def _co_mui(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def danh_dau_het(db: Session, authz, user) -> None:
    """Tắt mọi kênh: dời mốc đã xem của từng kênh có dòng chưa xem + đánh dấu đọc hết bảng cũ."""
    repo = ModuleNotificationRepository(db)
    kenhs = repo.kenh_chua_xem(user.id, dieu_kien_cua(db, authz, user))
    if kenhs:
        repo.mark_read_all(user_id=user.id, kenhs=kenhs)
    NotificationRepository(db).mark_all_read(user.id)
