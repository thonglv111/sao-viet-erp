"""Truy vấn của Hộp thư: một danh sách gộp việc duyệt, dòng chuông và bảng `notifications` cũ.

Mỗi nguồn đọc một câu, đã lọc, đã gộp và đã cắt trang ở DB; dịch vụ chỉ trộn các trang đó theo giờ. Số câu
không tăng theo số dòng.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import String, and_, case, cast, exists, false, func, literal, or_, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.sql.functions import FunctionElement

from ..models.duyet import DuyetLuot, DuyetViec
from ..models.module_notification import ModuleNotification, ModuleNotificationRead, ThongBaoDaDoc
from ..models.notification import Notification
from ..models.purchase import PurchaseRequest
from ..models.user import User
from .module_notification_repo import DieuKienKenh, ModuleNotificationRepository
from .notification_repo import NotificationRepository
from .tim_khong_dau import bo_dau, bo_dau_sql

N, R, C = ModuleNotification, ModuleNotificationRead, Notification
KENH_DUYET = "duyet"
#: Tin nói "có việc chờ bạn": thuộc về dòng việc, không bao giờ đứng riêng.
TIN_CUA_VIEC = ("duyet_viec_moi", "duyet_nhac_han")
DA_XU_LY = ("approved", "rejected", "transferred", "agreed", "disagreed")


class _NgayVN(FunctionElement):
    """Ngày theo giờ Việt Nam của một mốc giờ, dạng `YYYY-MM-DD`."""

    type = String()
    inherit_cache = True
    name = "ngay_vn"


@compiles(_NgayVN)
def _ngay_vn_sqlite(element, compiler, **kw):
    return f"date({compiler.process(element.clauses, **kw)}, '+7 hours')"


@compiles(_NgayVN, "postgresql")
def _ngay_vn_pg(element, compiler, **kw):
    return f"to_char({compiler.process(element.clauses, **kw)} AT TIME ZONE 'Asia/Ho_Chi_Minh', 'YYYY-MM-DD')"


@dataclass(frozen=True)
class Moc:
    """Con trỏ trang: dòng cuối đã trả. Thứ tự chung là giờ giảm dần, rồi `hang` tăng, rồi mã giảm."""

    luc: datetime
    hang: int
    ma: int


def _sau(cot_luc, cot_ma, hang: int, moc: Moc | None):
    if moc is None:
        return None
    if hang > moc.hang:
        return cot_luc <= moc.luc
    if hang < moc.hang:
        return cot_luc < moc.luc
    return or_(cot_luc < moc.luc, and_(cot_luc == moc.luc, cot_ma < moc.ma))


def khoa_tin_cua_viec(ten_loai: dict[tuple[str, str], str], cot_loai=DuyetViec.loai):
    """Biểu thức SQL dựng `source_code` của tin từ một việc: "tên loại + số", cắt 64 ký tự (khớp `ma_tin`)."""
    ten = case(*[(and_(cot_loai == k, DuyetLuot.so.like(f"{p}%")) if p else cot_loai == k, v)
                 for (k, p), v in ten_loai.items()], else_="")
    return func.substr(func.trim(ten.concat(literal(" ")).concat(func.coalesce(DuyetLuot.so, ""))), 1, 64)


def _khop(cot, tu: str):
    kim = tu.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return bo_dau_sql(cot).like(f"%{kim}%", escape="\\")


class HopThuRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # --- Việc duyệt ------------------------------------------------------------------------------

    def _co_tin_chua_doc(self, user_id: int, ten_loai: dict[tuple[str, str], str]):
        """Việc đang xét còn tin "chờ bạn duyệt" chưa đọc."""
        return exists(
            select(N.id)
            .outerjoin(R, and_(R.user_id == user_id, R.channel == N.channel))
            .where(N.channel == KENH_DUYET, N.recipient_user_id == user_id, N.event_type.in_(TIN_CUA_VIEC),
                   N.source_code == khoa_tin_cua_viec(ten_loai),
                   ModuleNotificationRepository.chua_doc(user_id))
            .correlate(DuyetViec, DuyetLuot))

    def _cau_viec(self, user_id: int, ten_loai: dict[tuple[str, str], str], *, da_xong: bool, loai: list[str],
                  tre_luc: datetime | None, tu_khoa: list[str]):
        cau = (select(DuyetViec, DuyetLuot).join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id)
               .where(DuyetViec.nguoi_id == user_id, DuyetViec.loai.in_(loai)))
        if da_xong:
            cau = cau.where(DuyetViec.trang_thai.in_(DA_XU_LY), DuyetViec.tu_dong.is_(None))
        else:
            cau = cau.where(DuyetViec.trang_thai == "pending")
        if tre_luc is not None:
            cau = cau.where(DuyetViec.han_luc < tre_luc)
        return self._tim_luot(cau, DuyetViec.loai, ten_loai, tu_khoa)

    def _tim_luot(self, cau, cot_loai, ten_loai: dict[tuple[str, str], str], tu_khoa: list[str]):
        """Mỗi từ phải khớp số chứng từ, tên loại hoặc tên người gửi."""
        for tu in tu_khoa:
            loai_khop = [and_(cot_loai == k, DuyetLuot.so.like(f"{p}%")) if p else cot_loai == k
                         for (k, p), v in ten_loai.items() if tu in bo_dau(v)]
            cau = cau.where(or_(
                _khop(DuyetLuot.so, tu), *loai_khop,
                DuyetLuot.nguoi_gui_id.in_(select(User.id).where(_khop(User.name, tu)))))
        return cau

    def viec(self, user_id: int, ten_loai: dict[tuple[str, str], str], *, da_xong: bool, loai: list[str],
             tre_luc: datetime | None, chi_chua_doc: bool, tu_khoa: list[str], moc: Moc | None,
             limit: int) -> list[tuple[DuyetViec, DuyetLuot]]:
        if not loai:
            return []
        cot = DuyetViec.quyet_luc if da_xong else DuyetViec.tao_luc
        cau = self._cau_viec(user_id, ten_loai, da_xong=da_xong, loai=loai, tre_luc=tre_luc, tu_khoa=tu_khoa)
        if chi_chua_doc:
            cau = cau.where(self._co_tin_chua_doc(user_id, ten_loai))
        dk = _sau(cot, DuyetViec.id, 0, moc)
        if dk is not None:
            cau = cau.where(dk)
        return [tuple(d) for d in self.db.execute(cau.order_by(cot.desc(), DuyetViec.id.desc()).limit(limit))]

    # --- Bảng Công việc › Duyệt: chia trang theo số, sắp theo cột --------------------------------

    def viec_trang(self, user_id: int, ten_loai: dict[tuple[str, str], str], *, da_xong: bool, loai: list[str],
                   tre_luc: datetime | None, tu_khoa: list[str], tinh_trang: str, sap: str, giam: bool,
                   bo_qua: int, limit: int) -> tuple[list[tuple[DuyetViec, DuyetLuot]], int]:
        if not loai:
            return [], 0
        cau = self._cau_viec(user_id, ten_loai, da_xong=da_xong, loai=loai, tre_luc=tre_luc, tu_khoa=tu_khoa)
        if tinh_trang:
            cau = cau.where(DuyetViec.trang_thai == tinh_trang)
        cot = DuyetViec.quyet_luc if da_xong else DuyetViec.tao_luc
        dong, tong = self._cat_trang(cau, cot, DuyetViec.id, sap, giam, bo_qua, limit)
        return [tuple(d) for d in dong], tong

    def luot_trang(self, user_id: int, ten_loai: dict[tuple[str, str], str], *, loai: list[str], tu_khoa: list[str],
                   tinh_trang: str, sap: str, giam: bool, bo_qua: int, limit: int) -> tuple[list[DuyetLuot], int]:
        """Lượt do người này gửi."""
        if not loai:
            return [], 0
        cau = select(DuyetLuot).where(DuyetLuot.nguoi_gui_id == user_id, DuyetLuot.loai.in_(loai))
        cau = self._tim_luot(cau, DuyetLuot.loai, ten_loai, tu_khoa)
        if tinh_trang:
            cau = cau.where(DuyetLuot.trang_thai == tinh_trang)
        dong, tong = self._cat_trang(cau, DuyetLuot.gui_luc, DuyetLuot.id, sap, giam, bo_qua, limit)
        return [d[0] for d in dong], tong

    def so_luot_dang_chay(self, user_id: int, loai: list[str]) -> int:
        if not loai:
            return 0
        return int(self.db.scalar(select(func.count()).select_from(DuyetLuot).where(
            DuyetLuot.nguoi_gui_id == user_id, DuyetLuot.loai.in_(loai), DuyetLuot.trang_thai == "running")) or 0)

    def co_gi_o_duyet(self, user_id: int, loai: list[str]) -> bool:
        """Người này có dòng nào ở ba tab Duyệt không: đơn chờ mình, mình đã quyết hay mình đã gửi. Việc đã hủy,
        chưa tới lượt hay tự qua không hiện ở tab nào nên không tính."""
        viec = select(DuyetViec.id).where(
            DuyetViec.nguoi_id == user_id, DuyetViec.loai.in_(loai),
            or_(DuyetViec.trang_thai == "pending",
                and_(DuyetViec.trang_thai.in_(DA_XU_LY), DuyetViec.tu_dong.is_(None))))
        luot = select(DuyetLuot.id).where(DuyetLuot.nguoi_gui_id == user_id, DuyetLuot.loai.in_(loai))
        return bool(self.db.scalar(select(or_(viec.exists(), luot.exists()))))

    def luot_toi_gui(self, user_id: int, luot_id: int) -> DuyetLuot | None:
        return self.db.scalar(select(DuyetLuot).where(DuyetLuot.id == luot_id, DuyetLuot.nguoi_gui_id == user_id))

    def _cat_trang(self, cau, cot_gio, ma, sap: str, giam: bool, bo_qua: int, limit: int) -> tuple[list, int]:
        tong = int(self.db.scalar(select(func.count()).select_from(cau.order_by(None).subquery())) or 0)
        cot = {"number": DuyetLuot.so,
               "sender": select(User.name).where(User.id == DuyetLuot.nguoi_gui_id).scalar_subquery(),
               }.get(sap, cot_gio)
        xep = (cot.desc(), ma.desc()) if giam else (cot.asc(), ma.asc())
        return list(self.db.execute(cau.order_by(*xep).offset(bo_qua).limit(limit))), tong

    def viec_chua_doc(self, user_id: int, ten_loai: dict[tuple[str, str], str]) -> list[int]:
        """Việc đang chờ người này mà còn tin chưa đọc."""
        if not ten_loai:
            return []
        return list(self.db.scalars(
            select(DuyetViec.id).join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id)
            .where(DuyetViec.nguoi_id == user_id, DuyetViec.trang_thai == "pending",
                   DuyetViec.loai.in_([k for k, _p in ten_loai]), self._co_tin_chua_doc(user_id, ten_loai))
            .order_by(DuyetViec.id)))

    def tin_cua_cac_viec(self, user_id: int, khoa: list[str]) -> list[tuple[int, str, bool]]:
        """Tin đi kèm các việc trên trang: `(mã tin, source_code, còn chưa đọc)`."""
        if not khoa:
            return []
        return [(i, ma, bool(chua)) for i, ma, chua in self.db.execute(
            select(N.id, N.source_code, ModuleNotificationRepository.chua_doc(user_id))
            .outerjoin(R, and_(R.user_id == user_id, R.channel == N.channel))
            .where(N.channel == KENH_DUYET, N.recipient_user_id == user_id, N.event_type.in_(TIN_CUA_VIEC),
                   N.source_code.in_(khoa)))]

    def tin_cua_viec_da_quyet(self, user_id: int, ten_loai: dict[tuple[str, str], str], ids: list[int]) -> set[int]:
        """Trong các mã tin này, tin của một việc người này đã quyết xong (không còn gì để đọc)."""
        if not ids or not ten_loai:
            return set()

        def cua(*dk):
            return (select(khoa_tin_cua_viec(ten_loai)).select_from(DuyetViec)
                    .join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id)
                    .where(DuyetViec.nguoi_id == user_id, *dk))

        return set(self.db.scalars(
            select(N.id).where(N.id.in_(ids), N.channel == KENH_DUYET, N.event_type.in_(TIN_CUA_VIEC),
                               N.recipient_user_id == user_id, N.source_code.in_(cua()),
                               N.source_code.not_in(cua(DuyetViec.trang_thai == "pending")))))

    def viec_theo_ma_tin(self, user_id: int, ten_loai: dict[tuple[str, str], str], mas: list[str]) -> dict[str, int]:
        """`source_code` của tin → việc của người này mà tin nói tới: đang chờ trước, rồi mới nhất."""
        if not ten_loai or not mas:
            return {}
        khoa = khoa_tin_cua_viec(ten_loai)
        ra: dict[str, int] = {}
        for ma, ma_viec in self.db.execute(
                select(khoa, DuyetViec.id).select_from(DuyetViec).join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id)
                .where(DuyetViec.nguoi_id == user_id, khoa.in_(mas))
                .order_by((DuyetViec.trang_thai == "pending").desc(), DuyetViec.id.desc())):
            ra.setdefault(ma, ma_viec)
        return ra

    # --- Tin kết quả -----------------------------------------------------------------------------

    def luot_cua_tin(self, nguoi_nhan_id: int, ma: str, ten_loai: dict[tuple[str, str], str]) -> list[DuyetLuot]:
        """Các lượt đã xong mà tin mang mã `ma` có thể nói tới, mới nhất trước: lượt người nhận tự gửi, hay
        lượt người khác lập hộ họ. Mã chứng từ là của một bản ghi nên số lượt rất ít."""
        if not ten_loai:
            return []
        luot = self.db.scalars(
            select(DuyetLuot).where(DuyetLuot.ket_thuc_luc.is_not(None),
                                    khoa_tin_cua_viec(ten_loai, DuyetLuot.loai) == ma)
            .order_by(DuyetLuot.ket_thuc_luc.desc(), DuyetLuot.id.desc()).limit(50))
        return [x for x in luot if nguoi_nhan_id in (x.nguoi_gui_id, x.anh_chup.get("chu"))][:10]

    def tin_cua_toi(self, user_id: int, tin_id: int) -> ModuleNotification | None:
        return self.db.scalar(select(N).where(N.id == tin_id, N.recipient_user_id == user_id,
                                              N.channel == KENH_DUYET))

    def tin_thay_duoc(self, user_id: int, tin_id: int, dieu_kien: list[DieuKienKenh]) -> ModuleNotification | None:
        """Một tin bất kỳ kênh, miễn người này được thấy nó trong danh sách."""
        return self.db.scalar(select(N).where(
            N.id == tin_id, ModuleNotificationRepository._dieu_kien_thay(user_id, dieu_kien)))

    # --- Dòng chuông -----------------------------------------------------------------------------

    def _loc_tin(self, user_id: int, dieu_kien: list[DieuKienKenh], ten_loai: dict[tuple[str, str], str]):
        """Dòng chuông người này được thấy, trừ tin đã nằm trong một dòng việc của họ."""
        # "#cham": dòng chỉ để bật chấm đỏ menu, sự việc đã có tin duyệt (`services/tin_don_nhan_su`).
        dk = [ModuleNotificationRepository._dieu_kien_thay(user_id, dieu_kien),
              func.coalesce(N.source_code, "").not_like("%#cham")]
        if ten_loai:
            cua_viec = (select(khoa_tin_cua_viec(ten_loai)).select_from(DuyetViec)
                        .join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id)
                        .where(DuyetViec.nguoi_id == user_id))
            dk.append(~and_(N.channel == KENH_DUYET, N.event_type.in_(TIN_CUA_VIEC),
                            N.recipient_user_id == user_id, func.coalesce(N.source_code, "").in_(cua_viec)))
        return dk

    def _nhom_tin(self, user_id: int, dieu_kien: list[DieuKienKenh], ten_loai: dict[tuple[str, str], str]):
        """Tin giống nhau trong cùng ngày là một dòng."""
        ngay = _NgayVN(N.created_at)
        chua = func.sum(case((ModuleNotificationRepository.chua_doc(user_id), 1), else_=0))
        cau = (select(func.max(N.id).label("ma"), func.max(N.created_at).label("luc"), N.channel, N.event_type,
                      N.source_code, func.count().label("so_lan"), chua.label("chua_doc"),
                      func.max(N.actor_user_id).label("nguoi_lam"),
                      func.aggregate_strings(cast(N.id, String), ",").label("cac_ma"))
               .outerjoin(R, and_(R.user_id == user_id, R.channel == N.channel))
               .where(*self._loc_tin(user_id, dieu_kien, ten_loai))
               .group_by(ngay, N.channel, N.event_type, N.source_code))
        return cau, chua

    def tin(self, user_id: int, dieu_kien: list[DieuKienKenh], ten_loai: dict[tuple[str, str], str], *, chi_chua_doc: bool,
            tu_khoa: list[tuple[str, list[str]]], moc: Moc | None, limit: int, kenh: str | None = None) -> list:
        """`tu_khoa`: mỗi từ kèm các loại tin có câu chữ chứa từ đó (dịch vụ tính từ bảng nhãn)."""
        cau, chua = self._nhom_tin(user_id, dieu_kien, ten_loai)
        if kenh:
            cau = cau.where(N.channel == kenh)
        for tu, loai_tin in tu_khoa:
            cau = cau.where(or_(_khop(N.source_code, tu), N.event_type.in_(loai_tin)))
        if chi_chua_doc:
            cau = cau.having(chua > 0)
        dk = _sau(func.max(N.created_at), func.max(N.id), 1, moc)
        if dk is not None:
            cau = cau.having(dk)
        return list(self.db.execute(cau.order_by(func.max(N.created_at).desc(), func.max(N.id).desc())
                                    .limit(limit)))

    def so_tin_chua_doc(self, user_id: int, dieu_kien: list[DieuKienKenh], ten_loai: dict[tuple[str, str], str]) -> int:
        cau, chua = self._nhom_tin(user_id, dieu_kien, ten_loai)
        return int(self.db.scalar(select(func.count()).select_from(cau.having(chua > 0).subquery())) or 0)

    # --- Bảng cũ ---------------------------------------------------------------------------------

    def _nhom_cu(self, user_id: int, tu: datetime):
        chua = func.sum(case((C.read_at.is_(None), 1), else_=0))
        cau = (select(func.max(C.id).label("ma"), func.max(C.created_at).label("luc"), C.tieu_de, C.noi_dung,
                      C.link_loai, C.link_id, func.count().label("so_lan"), chua.label("chua_doc"),
                      func.aggregate_strings(cast(C.id, String), ",").label("cac_ma"))
               .where(*NotificationRepository._loc_chuong(user_id, tu))
               .group_by(_NgayVN(C.created_at), C.loai, C.tieu_de, C.noi_dung, C.link_loai, C.link_id))
        return cau, chua

    def cu(self, user_id: int, tu: datetime, *, chi_chua_doc: bool, tu_khoa: list[str], moc: Moc | None,
           limit: int) -> list:
        cau, chua = self._nhom_cu(user_id, tu)
        for k in tu_khoa:
            cau = cau.where(or_(_khop(C.tieu_de, k), _khop(func.coalesce(C.noi_dung, ""), k)))
        if chi_chua_doc:
            cau = cau.having(chua > 0)
        dk = _sau(func.max(C.created_at), func.max(C.id), 2, moc)
        if dk is not None:
            cau = cau.having(dk)
        return list(self.db.execute(cau.order_by(func.max(C.created_at).desc(), func.max(C.id).desc())
                                    .limit(limit)))

    def so_cu_chua_doc(self, user_id: int, tu: datetime) -> int:
        cau, chua = self._nhom_cu(user_id, tu)
        return int(self.db.scalar(select(func.count()).select_from(cau.having(chua > 0).subquery())) or 0)

    def id_don_mua(self, ma: set[str]) -> dict[str, int]:
        """Mã đơn mua sang id, để tin chuông mở thẳng ngăn đơn."""
        return dict(self.db.execute(
            select(PurchaseRequest.code, PurchaseRequest.id).where(PurchaseRequest.code.in_(ma))).all())

    def ten_nguoi(self, ids: set[int]) -> dict[int, str]:
        if not ids:
            return {}
        return {i: (n or u) for i, n, u in self.db.execute(
            select(User.id, User.name, User.username).where(User.id.in_(ids)))}

    # --- Đánh dấu đã đọc -------------------------------------------------------------------------

    def doc_tin(self, user_id: int, dieu_kien: list[DieuKienKenh], *, ids: list[int] | None = None,
                ngay: str | None = None) -> None:
        """Đọc riêng các dòng chuông theo mã hoặc theo ngày; chỉ dòng người này được thấy. Một câu chèn, đọc lại mã đã đọc thì thôi."""
        loc = N.id.in_(ids) if ids is not None else (_NgayVN(N.created_at) == ngay if ngay else false())
        chon = (select(literal(user_id), N.id)
                .outerjoin(R, and_(R.user_id == user_id, R.channel == N.channel))
                .where(loc, ModuleNotificationRepository._dieu_kien_thay(user_id, dieu_kien),
                       ModuleNotificationRepository.chua_doc(user_id)))
        # Hai cửa sổ cùng bấm đọc: câu sau không thấy dòng câu trước đang ghi, nên để DB bỏ qua mã trùng.
        chen = postgresql.insert if self.db.get_bind().dialect.name == "postgresql" else sqlite.insert
        self.db.execute(chen(ThongBaoDaDoc).from_select(["user_id", "thong_bao_id"], chon)
                        .on_conflict_do_update(index_elements=["user_id", "thong_bao_id"],
                                               set_={"chua_doc": False}))

    def chua_doc_tin(self, user_id: int, ids: list[int]) -> None:
        """Đánh dấu chưa đọc với riêng người này. Tin đã xóa vẫn ẩn."""
        chen = postgresql.insert if self.db.get_bind().dialect.name == "postgresql" else sqlite.insert
        cau = chen(ThongBaoDaDoc).values([{"user_id": user_id, "thong_bao_id": i, "chua_doc": True} for i in ids])
        self.db.execute(cau.on_conflict_do_update(index_elements=["user_id", "thong_bao_id"],
                                                  set_={"chua_doc": True}))

    def bo_chua_doc(self, user_id: int) -> None:
        """"Đọc hết" gỡ cả những dòng tự đánh dấu chưa đọc."""
        self.db.query(ThongBaoDaDoc).filter(ThongBaoDaDoc.user_id == user_id, ThongBaoDaDoc.chua_doc).update(
            {ThongBaoDaDoc.chua_doc: False}, synchronize_session=False)

    def chua_doc_cu(self, user_id: int, ids: list[int]) -> None:
        self.db.query(C).filter(C.user_id == user_id, C.id.in_(ids), C.da_xoa.is_(False)).update(
            {C.read_at: None}, synchronize_session=False)

    # --- Xóa (ẩn với riêng người bấm) --------------------------------------------------------------

    def thay_duoc(self, user_id: int, ids: list[int], dieu_kien: list[DieuKienKenh]) -> set[int]:
        """Mã tin chuông người này được thấy, kể cả tin họ đã xóa (xóa lại lần nữa không phải lỗi)."""
        return set(self.db.scalars(select(N.id).where(
            N.id.in_(ids), ModuleNotificationRepository._dieu_kien_thay(user_id, dieu_kien, ke_ca_da_xoa=True))))

    def tin_viec_dang_cho(self, user_id: int, ids: list[int], ten_loai: dict[tuple[str, str], str]) -> set[int]:
        """Trong các mã này, tin nào thuộc một việc duyệt người này còn phải làm."""
        if not ten_loai:
            return set()
        cua_viec = (select(khoa_tin_cua_viec(ten_loai)).select_from(DuyetViec)
                    .join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id)
                    .where(DuyetViec.nguoi_id == user_id, DuyetViec.trang_thai == "pending"))
        return set(self.db.scalars(select(N.id).where(
            N.id.in_(ids), N.channel == KENH_DUYET, N.event_type.in_(TIN_CUA_VIEC),
            N.recipient_user_id == user_id, func.coalesce(N.source_code, "").in_(cua_viec))))

    def xoa_tin(self, user_id: int, ids: list[int]) -> None:
        chen = postgresql.insert if self.db.get_bind().dialect.name == "postgresql" else sqlite.insert
        cau = chen(ThongBaoDaDoc).values([{"user_id": user_id, "thong_bao_id": i, "da_xoa": True} for i in ids])
        self.db.execute(cau.on_conflict_do_update(index_elements=["user_id", "thong_bao_id"], set_={"da_xoa": True, "chua_doc": False}))

    def cu_cua_toi(self, user_id: int, ids: list[int]) -> set[int]:
        return set(self.db.scalars(select(C.id).where(C.id.in_(ids), C.user_id == user_id)))

    def xoa_cu(self, user_id: int, ids: list[int]) -> None:
        self.db.query(C).filter(C.user_id == user_id, C.id.in_(ids)).update(
            {C.da_xoa: True}, synchronize_session=False)

    def doc_cu(self, user_id: int, luc: datetime, *, ids: list[int] | None = None,
               ngay: str | None = None) -> None:
        loc = C.id.in_(ids) if ids is not None else (_NgayVN(C.created_at) == ngay if ngay else false())
        self.db.query(C).filter(C.user_id == user_id, C.read_at.is_(None), loc).update(
            {C.read_at: luc}, synchronize_session=False)
