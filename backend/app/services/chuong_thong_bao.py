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
from ..repositories.hop_thu_repo import TIN_CUA_VIEC, HopThuRepository
from ..repositories.module_notification_repo import ModuleNotificationRepository
from ..repositories.notification_repo import NotificationRepository
from ..schemas.chuong_thong_bao import ChuongDich, ChuongDong, ChuongOut
from .duyet.chung import bang_ten, loai_dang_bat, utc
from .tin_mo_duoc import LocDich
from .thong_bao_man import KENH_VIEC, dieu_kien_cua

SO_DONG = 30
SO_NGAY = 14

# loại sự kiện → câu. `{ma}` chỉ điền khi `ma` là mã chứng từ đọc được; loại có `ma` là số nội bộ
# (đơn nghỉ phép, tăng ca…) hoặc câu ghép sẵn thì không dùng `{ma}`.
NHAN_LOAI: dict[str, str] = {
    "bao_gia_cho_duyet": "Gửi duyệt báo giá {ma}",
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
    "giao_lsx": "Lệnh sản xuất {ma} được giao cho bạn",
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
    "department_purchase_request_created": "Yêu cầu mua hàng {ma} mới từ phòng ban",
    "purchase_decision": "Đơn mua hàng {ma} đã có kết quả duyệt",
    "purchase_delivery_created": "Đơn mua hàng {ma} có đợt giao mới",
    "purchase_delivery_updated": "Đợt giao của đơn mua hàng {ma} đã được sửa",
    "purchase_delivery_deleted": "Đợt giao của đơn mua hàng {ma} đã bị xóa",
    "payment_voucher_created": "Kế toán đã lập phiếu chi cho đơn mua {ma}",
    "payment_voucher_cancelled": "Kế toán đã hủy phiếu chi của đơn mua {ma}",
    "ban_giao_den": "Lệnh {ma} bàn giao hàng tới tổ",
    "kcs_bao_loi": "KCS báo lỗi ở lệnh {ma} về tổ",
    # Tin nổi đích danh được giữ lại (`services/tin_dich_danh`).
    "attendance_day_revoked": "Công ngày {ma} của bạn đã bị thu hồi",
    "attendance_day_restored": "Công ngày {ma} của bạn đã được khôi phục",
    "may_cham_cong_thu_hoi": "Máy chấm công của bạn đã bị thu hồi",
    "phieu_luong_cong_bo": "Phiếu lương {ma} đã công bố",
    "phieu_luong_thu_hoi": "Phiếu lương {ma} đã được thu hồi để sửa",
    "cham_soc_chuyen_toi": "Bạn nhận {ma} hẹn chăm sóc do điều chuyển khách",
    "bao_hong_lai": "Tổ báo thêm về máy đang có phiếu {ma}",
    "bao_hong_tiep_nhan": "Báo hỏng {ma} đã được lập phiếu",
    "bao_hong_tu_choi": "Báo hỏng {ma} không lập phiếu",
    "viec_duoc_giao": "Bạn được giao việc ở lệnh {ma}",
    "ban_giao_xac_nhan": "Tổ nhận đã xác nhận bàn giao của lệnh {ma}",
    "ban_giao_gia_cong": "Lệnh {ma} đã có hàng, mang đi gia công được",
    "kcs_ket_qua": "KCS đã kiểm đạt ở lệnh {ma}",
    "may_hu_to_khac": "Máy tổ đang chạy việc vừa bị tổ khác báo hư, phiếu {ma}",
    # Quy trình duyệt: `ma` là "tên loại + mã chứng từ".
    "duyet_viec_moi": "Chờ bạn duyệt: {ma}",
    "duyet_nhac_han": "Nhắc hạn duyệt: {ma}",
    "duyet_ket_qua": "Đã có kết quả duyệt: {ma}",
    "duyet_ket_qua_duyet": "{ma} đã được duyệt",
    "duyet_ket_qua_tra": "{ma} bị trả lại",
    "duyet_ket_qua_tu_choi": "{ma} bị từ chối",
    "duyet_uy_quyen": "Bạn được ủy quyền duyệt thay",
    "duyet_thieu_nguoi": "Chưa có người duyệt {ma}, khai ở Quy trình duyệt",
    # Phân việc: `ma` là "tên khâu + số chứng từ nguồn", đuôi `#<id việc>`.
    "phan_viec_cho_chia": "Có việc chờ chia: {ma}",
    "phan_viec_cho_nhan": "Có việc chờ nhận: {ma}",
    "phan_viec_giao": "Bạn được giao việc: {ma}",
    "phan_viec_tra": "Việc bị trả lại: {ma}",
    "phan_viec_chia_lai": "Việc đã chuyển cho người khác: {ma}",
    "phan_viec_thu_lai": "Việc được thu lại: {ma}",
    "phan_viec_ve_hang": "Việc quay về hàng chờ: {ma}",
    "phan_viec_huy": "Việc đã hủy: {ma}",
    "phan_viec_qua_han_chia": "Việc quá hạn chia: {ma}",
    "phan_viec_qua_han": "Việc quá hạn: {ma}",
    "phan_viec_bao_tren": "Việc quá hạn lâu chưa xong: {ma}",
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
    "duyet": "Duyệt",
    "phan_viec": "Công việc",
    "thue_gia_cong": "Thuê gia công",
}


# Tin không kèm mã (bài ghép, tin cũ): bỏ chữ "lệnh" đi thì câu cụt, nên có câu riêng.
CAU_KHONG_MA = {"ban_giao_den": "Có hàng bàn giao tới tổ", "kcs_bao_loi": "KCS báo lỗi về tổ",
                "viec_duoc_giao": "Bạn được giao việc sản xuất mới"}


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
    if kenh == KENH_VIEC and ma:
        ma = ma.rsplit("#", 1)[0]
    if mau is None:
        return f"Có việc mới ở {_ten_man(kenh)}"
    if not ma and loai in CAU_KHONG_MA:
        return CAU_KHONG_MA[loai]
    if "{ma}" in mau:
        return mau.format(ma=ma) if ma else mau.replace(" {ma}", "").replace("{ma} ", "")
    return mau


def _dich(kenh: str, ma: str | None, tra_id: dict[tuple[str, str], int], loai: str) -> ChuongDich:
    """Đích bấm: màn của kênh (điều hướng dựng ở FE theo kênh), thêm tham số mở thẳng chứng từ khi
    máy chủ tra được id từ mã."""
    params: dict = {}
    if loai == "duyet_thieu_nguoi":  # chỉ máy chấm công phát tin này; bấm vào là mở luồng của nó
        return ChuongDich(kenh=kenh, params={"quyTrinhLoai": "may_cham_cong"})
    # Tin về việc của chính người nhận: mở mục tự phục vụ, đúng kỳ của tin. `ma` là ngày hoặc kỳ.
    if loai in ("attendance_day_revoked", "attendance_day_restored", "phieu_luong_cong_bo",
                "phieu_luong_thu_hoi", "may_cham_cong_thu_hoi"):
        if loai == "may_cham_cong_thu_hoi":
            return ChuongDich(kenh=kenh, params={"chamCongTab": "me"})
        cong = kenh == "cham_cong"
        params = {"chamCongTab": "my-timesheet"} if cong else {"luongTab": "phieu"}
        phan = (ma or "").split("/")  # "dd/mm/yyyy" hoặc "mm/yyyy"
        if len(phan) >= 2:
            params["thang" if cong else "ky"] = f"{phan[-1]}-{phan[-2]}"
        return ChuongDich(kenh=kenh, params=params)
    if kenh == KENH_VIEC and ma and (duoi := ma.rsplit("#", 1)[-1]).isdigit():
        params["workItem"] = int(duoi)
    if ma:
        if kenh.startswith("to_sx_"):
            params["timMa"] = ma  # bàn tổ lọc đúng lệnh đó
        elif kenh in ("thu_mua", "ke_toan"):
            params["focusRequestCode"] = ma  # màn tự chọn tab và lọc đúng mã
            if ("don_mua", ma) in tra_id:
                params["openDonMuaId"] = tra_id[("don_mua", ma)]  # và mở luôn ngăn đơn
        elif kenh == "bao_gia" and ("quote", ma) in tra_id:
            params["openQuoteId"] = tra_id[("quote", ma)]
        elif kenh == "don_hang_ban" and ("order", ma) in tra_id:
            params["openOrderId"] = tra_id[("order", ma)]
    return ChuongDich(kenh=kenh, params=params)


def dich_cu(link_loai: str | None, link_id: int | None) -> ChuongDich:
    """Đích bấm của dòng ở bảng `notifications` cũ."""
    if link_loai in ("kho_inbox", "kho_mine"):
        view = "denghi" if link_loai == "kho_inbox" else "yeucau"
        return ChuongDich(kenh="kho", params={"khoOpenRequest": {"id": link_id, "view": view}} if link_id else {})
    if link_loai == "cong_ngay":  # `link_id` = YYYYMM
        nam, thang = divmod(link_id or 0, 100)
        params = {"chamCongTab": "my-timesheet", **({"thang": f"{nam}-{thang:02d}"} if nam else {})}
        return ChuongDich(kenh="cham_cong", params=params)
    if link_loai == "don_hang":
        return ChuongDich(kenh="don_hang_ban", params={"openOrderId": link_id} if link_id else {})
    if link_loai == "may_cham_cong":
        return ChuongDich(kenh="cham_cong", params={"chamCongTab": "me"})
    if link_loai == "bao_hong":
        return ChuongDich(kenh="ky_thuat_may")
    if link_loai == "phieu_giao_hang":
        return ChuongDich(kenh="phieu_giao_hang", params={"openPhieuGiaoId": link_id} if link_id else {})
    if link_loai == "giao_hang":
        return ChuongDich(kenh="giao_hang")
    if link_loai == "bai_ghep":
        return ChuongDich(kenh="san_xuat", params={"openBaiGhepId": link_id})
    return ChuongDich()


def _tra_id(db: Session, dong: list[dict]) -> dict[tuple[str, str], int]:
    quotes = {d["source_code"] for d in dong if d["channel"] == "bao_gia" and d["source_code"]}
    orders = {d["source_code"] for d in dong if d["channel"] == "don_hang_ban" and d["source_code"]}
    don_mua = {d["source_code"] for d in dong if d["channel"] in ("thu_mua", "ke_toan") and d["source_code"]}
    kq: dict[tuple[str, str], int] = {}
    if don_mua:
        kq.update({("don_mua", ma): i for ma, i in HopThuRepository(db).id_don_mua(don_mua).items()})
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
    """Số trên chuông là số của Hộp thư (`hop_thu.dem`): không chỗ nào tự đếm riêng."""
    from . import hop_thu

    return hop_thu.dem(db, authz, user, now=now)["total"]


def liet_ke(db: Session, authz, user, *, now: datetime | None = None) -> ChuongOut:
    tu = _tu(now)
    repo = ModuleNotificationRepository(db)
    dk = dieu_kien_cua(db, authz, user)
    hop = HopThuRepository(db)
    ten_loai = bang_ten(loai_dang_bat())
    # Tin chờ duyệt của một việc: việc đó chỉ một dòng, các lần nhắc hạn gộp vào tin mới nhất.
    cua_viec = [d for d in repo.gan_day(user.id, dk, tu=tu, gioi_han=SO_DONG * 3)
                if d["channel"] == "duyet" and d["event_type"] in TIN_CUA_VIEC and d["source_code"]]
    viec = hop.viec_theo_ma_tin(user.id, ten_loai, sorted({d["source_code"] for d in cua_viec}))
    cung_viec: dict[str, list[dict]] = {}
    for d in cua_viec:
        if d["source_code"] in viec:
            cung_viec.setdefault(d["source_code"], []).append(d)
    for ds in cung_viec.values():
        ds.sort(key=lambda d: (_co_mui(d["created_at"]), d["id"]), reverse=True)
    da_quyet = hop.tin_cua_viec_da_quyet(user.id, ten_loai, [d["id"] for d in cua_viec])
    # Mọi tin còn lại gộp đúng như Hộp thư (cùng ngày, cùng việc nói tới), cùng một hàm nên cùng số.
    nhom = [n for n in hop.tin(user.id, dk, ten_loai, chi_chua_doc=False, tu_khoa=[], moc=None, limit=SO_DONG)
            if utc(n.luc) >= tu]
    cu = hop.cu(user.id, tu, chi_chua_doc=False, tu_khoa=[], moc=None, limit=SO_DONG)
    tra_id = _tra_id(db, [{"channel": n.channel, "source_code": n.source_code} for n in nhom])
    ten = hop.ten_nguoi({d["actor_user_id"] for ds in cung_viec.values() for d in ds[:1] if d["actor_user_id"]}
                        | {n.nguoi_lam for n in nhom if n.nguoi_lam})
    loc = LocDich(db, authz, user)
    dong: list[ChuongDong] = []
    for ma_nguon, cac in cung_viec.items():
        d = cac[0]
        dich = _dich(d["channel"], ma_nguon, tra_id, d["event_type"])
        dich.params = {"viec": str(viec[ma_nguon])}
        dong.append(ChuongDong(
            khoa=f"moi:{d['id']}", nguon="moi", id=d["id"], ma_tin=[f"moi:{x['id']}" for x in cac],
            cau=cau_cua(d["channel"], d["event_type"], ma_nguon),
            nguoi_lam=ten.get(d["actor_user_id"]), luc=_co_mui(d["created_at"]),
            chua_xem=any(x["chua_xem"] and x["id"] not in da_quyet for x in cac),
            dich=dich,
        ))
    for n in nhom:
        dich = loc(_dich(n.channel, n.source_code, tra_id, n.event_type))
        if n.channel == "duyet":
            if dich.kenh and n.event_type != "duyet_thieu_nguoi":  # tin này mở thẳng Quy trình duyệt
                dich.params = {"tin": f"moi:{n.ma}"}
        dong.append(ChuongDong(
            khoa=f"moi:{n.ma}", nguon="moi", id=n.ma, ma_tin=[f"moi:{i}" for i in str(n.cac_ma).split(",")],
            so_lan=n.so_lan, cau=cau_cua(n.channel, n.event_type, n.source_code),
            nguoi_lam=ten.get(n.nguoi_lam), luc=utc(n.luc), chua_xem=bool(n.chua_doc), dich=dich,
        ))
    for n in cu:
        dong.append(ChuongDong(
            khoa=f"cu:{n.ma}", nguon="cu", id=n.ma, ma_tin=[f"cu:{i}" for i in str(n.cac_ma).split(",")],
            so_lan=n.so_lan, cau=n.tieu_de, chi_tiet=n.noi_dung,
            luc=utc(n.luc), chua_xem=bool(n.chua_doc), dich=loc(dich_cu(n.link_loai, n.link_id)),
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
    HopThuRepository(db).bo_chua_doc(user.id)
    NotificationRepository(db).mark_all_read(user.id)
