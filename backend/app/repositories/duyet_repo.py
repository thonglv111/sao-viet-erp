"""Mọi câu truy vấn của bộ máy duyệt."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import and_, case, func, insert, or_, select
from sqlalchemy.orm import Session

from ..models.department import Department
from ..models.duyet import DuyetLuong, DuyetLuongBan, DuyetLuot, DuyetNhatKyLuong, DuyetUyQuyen, DuyetViec
from ..models.role import Role
from ..models.user import User
from .nap_truoc import cat, nho
from .tim_khong_dau import bo_dau, bo_dau_sql

#: Việc còn là của ai đó phải làm.
VIEC_MO = ("pending", "waiting", "queued")


def _khop(cot, tim: str):
    """`cot` chứa `tim`, không kể dấu và hoa thường; `%` và `_` người gõ là chữ thường, không phải ký tự đại diện."""
    kim = bo_dau(tim).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return bo_dau_sql(cot).like(f"%{kim}%", escape="\\")


class DuyetRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # --- Tổ chức ---------------------------------------------------------------------------------

    def phong_ban(self) -> list[tuple[int, int | None, int | None]]:
        return list(self.db.execute(select(Department.id, Department.parent_id, Department.head_user_id)).all())

    def nguoi_dung(self) -> list[tuple[int, str, int | None, int | None, bool]]:
        return list(self.db.execute(
            select(User.id, User.name, User.role_id, User.department_id, User.is_active)).all())

    def uy_quyen_con_hieu_luc(self, luc: datetime) -> list[DuyetUyQuyen]:
        return list(self.db.scalars(
            select(DuyetUyQuyen)
            .where(DuyetUyQuyen.huy_luc.is_(None), DuyetUyQuyen.bat_dau <= luc, DuyetUyQuyen.ket_thuc > luc)
            .order_by(DuyetUyQuyen.tao_luc, DuyetUyQuyen.id)))

    # --- Luồng -----------------------------------------------------------------------------------

    def luong_dang_chay(self, loai: str) -> tuple[DuyetLuong, DuyetLuongBan] | None:
        dong = self.db.execute(
            select(DuyetLuong, DuyetLuongBan)
            .join(DuyetLuongBan, (DuyetLuongBan.luong_id == DuyetLuong.id)
                  & (DuyetLuongBan.so_ban == DuyetLuong.ban_hien_tai))
            .where(DuyetLuong.loai == loai, DuyetLuong.bat.is_(True))).first()
        return (dong[0], dong[1]) if dong else None

    def cac_ban(self, ids: Iterable[int]) -> dict[int, DuyetLuongBan]:
        ids = list(set(ids))
        if not ids:
            return {}
        return {b.id: b for b in self.db.scalars(select(DuyetLuongBan).where(DuyetLuongBan.id.in_(ids)))}

    # --- Lượt ------------------------------------------------------------------------------------

    def luot_moi_nhat(self, loai: str, ids: list[int]) -> dict[int, DuyetLuot]:
        ra: dict[int, DuyetLuot] = {}
        for luot in self.db.scalars(
                select(DuyetLuot).where(DuyetLuot.loai == loai, DuyetLuot.ban_ghi_id.in_(ids))
                .order_by(DuyetLuot.vong)):
            ra[luot.ban_ghi_id] = luot
        return ra

    def them_luot(self, dong: list[dict]) -> list[DuyetLuot]:
        """Chèn cả lô bằng một câu (ORM trên SQLite chèn từng dòng), rồi nạp lại theo thứ tự."""
        if not dong:
            return []
        ids = list(self.db.scalars(insert(DuyetLuot.__table__).returning(DuyetLuot.__table__.c.id), dong))
        return list(self.db.scalars(select(DuyetLuot).where(DuyetLuot.id.in_(ids)).order_by(DuyetLuot.id)))

    def them_viec(self, viec: list[DuyetViec]) -> None:
        """Chèn cả lô việc mới của một lần gửi; không cần đọc id lại."""
        cot = [c.key for c in DuyetViec.__table__.columns if c.key != "id"]
        if viec:
            self.db.execute(insert(DuyetViec.__table__), [{k: getattr(v, k) for k in cot} for v in viec])

    def khoa_luot(self, luot_id: int) -> DuyetLuot | None:
        return self.db.scalars(
            select(DuyetLuot).where(DuyetLuot.id == luot_id).with_for_update()
            .execution_options(populate_existing=True)).first()

    def khoa_cac_luot(self, luot_ids: list[int]) -> dict[int, DuyetLuot]:
        return {x.id: x for x in self.db.scalars(
            select(DuyetLuot).where(DuyetLuot.id.in_(luot_ids)).order_by(DuyetLuot.id).with_for_update()
            .execution_options(populate_existing=True))}

    # --- Việc ------------------------------------------------------------------------------------

    def viec(self, viec_id: int) -> DuyetViec | None:
        return self.db.get(DuyetViec, viec_id, populate_existing=True)

    def cac_viec(self, viec_ids: list[int]) -> dict[int, DuyetViec]:
        return {v.id: v for v in self.db.scalars(select(DuyetViec).where(DuyetViec.id.in_(viec_ids)))}

    def viec_cua_luot(self, luot_id: int) -> list[DuyetViec]:
        return nho(self.db, ("viec_luot", luot_id), lambda: list(self.db.scalars(
            select(DuyetViec).where(DuyetViec.luot_id == luot_id).order_by(DuyetViec.id)
            .execution_options(populate_existing=True))))

    def nap_luot(self, luot_ids: list[int]) -> None:
        """Lượt và việc của lượt cho cả lô, trong `nap_truoc.chi_doc`."""
        luot = list(self.db.scalars(select(DuyetLuot).where(DuyetLuot.id.in_(luot_ids))))
        cat(self.db, ("giu_luot",), luot)  # identity map giữ yếu: không giữ tham chiếu là `db.get` hỏi lại
        theo: dict[int, list[DuyetViec]] = {i: [] for i in luot_ids}
        for v in self.viec_cua_cac_luot(luot_ids):
            theo[v.luot_id].append(v)
        for i, ds in theo.items():
            cat(self.db, ("viec_luot", i), sorted(ds, key=lambda v: v.id))

    def viec_dang_cho_cua(self, loai: str, ban_ghi_ids: list[int], user_id: int) -> dict[int, int]:
        return {ban_ghi: viec for ban_ghi, viec in self.db.execute(
            select(DuyetViec.ban_ghi_id, DuyetViec.id).where(
                DuyetViec.loai == loai, DuyetViec.ban_ghi_id.in_(ban_ghi_ids),
                DuyetViec.nguoi_id == user_id, DuyetViec.trang_thai == "pending")
            .order_by(DuyetViec.id))}

    def dang_giu(self, loai: str, ids: list[int]) -> dict[int, tuple[list[int], datetime]]:
        """Chứng từ → (người đang giữ việc chờ, lúc gửi lượt đó). Đã kể người được ủy quyền, vì việc ủy
        quyền đứng tên họ. Một câu cho cả lô."""
        ra: dict[int, tuple[list[int], datetime]] = {}
        for ban_ghi, nguoi, luc in self.db.execute(
                select(DuyetViec.ban_ghi_id, DuyetViec.nguoi_id, DuyetLuot.gui_luc)
                .join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id)
                .where(DuyetViec.loai == loai, DuyetViec.ban_ghi_id.in_(ids), DuyetViec.trang_thai == "pending")
                .order_by(DuyetViec.id)):
            ds = ra.setdefault(ban_ghi, ([], luc))[0]
            if nguoi not in ds:
                ds.append(nguoi)
        return ra

    def viec_cho_cua_nguoi(self, user_ids: Iterable[int]) -> list[DuyetViec]:
        return list(self.db.scalars(
            select(DuyetViec).where(DuyetViec.nguoi_id.in_(list(user_ids)), DuyetViec.trang_thai == "pending")
            .order_by(DuyetViec.id)))

    def viec_cho_cua_nguoi_bi_khoa(self, limit: int) -> list[DuyetViec]:
        return list(self.db.scalars(
            select(DuyetViec).join(User, User.id == DuyetViec.nguoi_id)
            .where(DuyetViec.trang_thai == "pending", User.is_active.is_(False))
            .order_by(DuyetViec.id).limit(limit)))

    def viec_toi_gio_nhac(self, luc: datetime, limit: int) -> list[DuyetViec]:
        return list(self.db.scalars(
            select(DuyetViec).where(DuyetViec.trang_thai == "pending", DuyetViec.nhac_luc <= luc,
                                    DuyetViec.da_nhac_luc.is_(None))
            .order_by(DuyetViec.nhac_luc).limit(limit)))

    def viec_qua_han(self, luc: datetime, limit: int) -> list[DuyetViec]:
        return list(self.db.scalars(
            select(DuyetViec).where(DuyetViec.trang_thai == "pending", DuyetViec.han_luc <= luc,
                                    DuyetViec.qua_han_xu_ly_luc.is_(None))
            .order_by(DuyetViec.han_luc).limit(limit)))

    def danh_dau_uy_quyen(self, uy_quyen_id: int, luc: datetime) -> None:
        self.db.get(DuyetUyQuyen, uy_quyen_id).da_bat_dau_luc = luc

    def uy_quyen_toi_gio_bat_dau(self, luc: datetime, limit: int) -> list[DuyetUyQuyen]:
        return list(self.db.scalars(
            select(DuyetUyQuyen).where(DuyetUyQuyen.da_bat_dau_luc.is_(None), DuyetUyQuyen.huy_luc.is_(None),
                                       DuyetUyQuyen.bat_dau <= luc, DuyetUyQuyen.ket_thuc > luc)
            .order_by(DuyetUyQuyen.id).limit(limit)))

    # --- Cấu hình ---------------------------------------------------------------------------------

    def cac_luong(self) -> dict[str, tuple[DuyetLuong, DuyetLuongBan | None]]:
        dong = self.db.execute(
            select(DuyetLuong, DuyetLuongBan)
            .outerjoin(DuyetLuongBan, (DuyetLuongBan.luong_id == DuyetLuong.id)
                       & (DuyetLuongBan.so_ban == DuyetLuong.ban_hien_tai)))
        return {luong.loai: (luong, ban) for luong, ban in dong}

    def khoa_luong(self, loai: str) -> DuyetLuong | None:
        return self.db.scalars(
            select(DuyetLuong).where(DuyetLuong.loai == loai).with_for_update()
            .execution_options(populate_existing=True)).first()

    def them(self, dong):
        self.db.add(dong)
        self.db.flush()
        return dong

    def lich_su_ban(self, luong_id: int) -> list[DuyetLuongBan]:
        return list(self.db.scalars(
            select(DuyetLuongBan).where(DuyetLuongBan.luong_id == luong_id)
            .order_by(DuyetLuongBan.so_ban.desc()).limit(500)))

    def nhat_ky(self, luong_id: int) -> list[DuyetNhatKyLuong]:
        return list(self.db.scalars(
            select(DuyetNhatKyLuong).where(DuyetNhatKyLuong.luong_id == luong_id)
            .order_by(DuyetNhatKyLuong.id.desc()).limit(500)))

    def cac_vai(self) -> list[tuple[int, str, str]]:
        return list(self.db.execute(
            select(Role.id, Role.name, Department.name)
            .join(Department, Department.id == Role.department_id).order_by(Role.id)).all())

    def cay_phong(self) -> list[tuple[int, str, int | None, int | None]]:
        return list(self.db.execute(
            select(Department.id, Department.name, Department.parent_id, Department.head_user_id)
            .order_by(Department.name)).all())

    def tim_nguoi(self, tim: str, limit: int) -> list[tuple[int, str, str | None]]:
        cau = (select(User.id, User.name, Department.name)
               .outerjoin(Department, Department.id == User.department_id)
               .where(User.is_active.is_(True)).order_by(User.name, User.id).limit(limit))
        if tim:
            cau = cau.where(_khop(User.name, tim))
        return list(self.db.execute(cau).all())

    # --- Hộp thư và lượt chạy ----------------------------------------------------------------------

    def dem_viec_cho(self, user_id: int, loai: list[str], luc: datetime) -> tuple[int, int]:
        tong, tre = self.db.execute(
            select(func.count(), func.count(case((DuyetViec.han_luc < luc, 1))))
            .select_from(DuyetViec)
            .where(DuyetViec.nguoi_id == user_id, DuyetViec.trang_thai == "pending",
                   DuyetViec.loai.in_(loai))).one()
        return int(tong), int(tre)

    def trang_viec(self, user_id: int, *, da_xong: bool, loai: list[str], tre_luc: datetime | None,
                   tim: str, sau: tuple[datetime, int] | None, limit: int) -> list[tuple[DuyetViec, DuyetLuot]]:
        moc = DuyetViec.quyet_luc if da_xong else DuyetViec.tao_luc
        cau = (select(DuyetViec, DuyetLuot).join(DuyetLuot, DuyetLuot.id == DuyetViec.luot_id)
               .where(DuyetViec.nguoi_id == user_id, DuyetViec.loai.in_(loai)))
        if da_xong:
            cau = cau.where(DuyetViec.trang_thai.in_(
                ("approved", "rejected", "transferred", "agreed", "disagreed")), DuyetViec.tu_dong.is_(None))
        else:
            cau = cau.where(DuyetViec.trang_thai == "pending")
        if tre_luc:
            cau = cau.where(DuyetViec.han_luc < tre_luc)
        return list(self.db.execute(self._loc_luot(cau, moc, DuyetViec.id, tim, sau, limit)).all())

    def trang_luot(self, *, loai: list[str], nguoi_gui: int | None = None, dang_chay: bool | None = None,
                   tim: str = "", sau: tuple[datetime, int] | None = None, limit: int = 50,
                   gui_tu: datetime | None = None, gui_truoc: datetime | None = None) -> list[DuyetLuot]:
        cau = select(DuyetLuot).where(DuyetLuot.loai.in_(loai))
        if gui_tu is not None:
            cau = cau.where(DuyetLuot.gui_luc >= gui_tu)
        if gui_truoc is not None:
            cau = cau.where(DuyetLuot.gui_luc < gui_truoc)
        if nguoi_gui is not None:
            cau = cau.where(DuyetLuot.nguoi_gui_id == nguoi_gui)
        if dang_chay is not None:
            cau = cau.where((DuyetLuot.trang_thai == "running") if dang_chay else (DuyetLuot.trang_thai != "running"))
        return list(self.db.scalars(self._loc_luot(cau, DuyetLuot.gui_luc, DuyetLuot.id, tim, sau, limit)))

    @staticmethod
    def _loc_luot(cau, moc, ma, tim: str, sau, limit: int):
        if tim:
            gui = select(User.id).where(_khop(User.name, tim))
            cau = cau.where(or_(_khop(DuyetLuot.so, tim), DuyetLuot.nguoi_gui_id.in_(gui)))
        if sau:
            cau = cau.where(or_(moc < sau[0], and_(moc == sau[0], ma < sau[1])))
        return cau.order_by(moc.desc(), ma.desc()).limit(limit)

    def viec_mo_cua(self, luot_ids: list[int]) -> dict[int, list[DuyetViec]]:
        ra: dict[int, list[DuyetViec]] = {}
        if luot_ids:
            for v in self.db.scalars(select(DuyetViec).where(
                    DuyetViec.luot_id.in_(luot_ids), DuyetViec.trang_thai.in_(VIEC_MO),
                    DuyetViec.kieu != "consult").order_by(DuyetViec.id)):
                ra.setdefault(v.luot_id, []).append(v)
        return ra

    def thoi_gian_quyet(self, loai: str, tu: datetime) -> list[tuple[datetime, datetime]]:
        return list(self.db.execute(
            select(DuyetViec.tao_luc, DuyetViec.quyet_luc)
            .where(DuyetViec.loai == loai, DuyetViec.kieu != "consult", DuyetViec.quyet_luc >= tu)
            .order_by(DuyetViec.quyet_luc.desc()).limit(2000)).all())

    def luot(self, luot_id: int) -> DuyetLuot | None:
        return self.db.get(DuyetLuot, luot_id)

    def cac_luot_cua(self, loai: str, ban_ghi_id: int) -> list[DuyetLuot]:
        return list(self.db.scalars(
            select(DuyetLuot).where(DuyetLuot.loai == loai, DuyetLuot.ban_ghi_id == ban_ghi_id)
            .order_by(DuyetLuot.vong.desc())))

    def viec_cua_cac_luot(self, luot_ids: list[int]) -> list[DuyetViec]:
        return list(self.db.scalars(
            select(DuyetViec).where(DuyetViec.luot_id.in_(luot_ids)).order_by(DuyetViec.id)))

    def lien_quan_trong(self, user_id: int, loai: str, ban_ghi_ids: list[int]) -> set[int]:
        """Chứng từ người này đã gửi duyệt hoặc đã giữ một việc."""
        viec = select(DuyetViec.ban_ghi_id).where(
            DuyetViec.loai == loai, DuyetViec.ban_ghi_id.in_(ban_ghi_ids), DuyetViec.nguoi_id == user_id)
        luot = select(DuyetLuot.ban_ghi_id).where(
            DuyetLuot.loai == loai, DuyetLuot.ban_ghi_id.in_(ban_ghi_ids), DuyetLuot.nguoi_gui_id == user_id)
        return set(self.db.scalars(viec.union(luot)))

    def da_giu_viec(self, user_id: int, loai: str, ban_ghi_id: int) -> bool:
        """Đang hoặc đã giữ một việc trên chứng từ này (người chỉ gửi không tính)."""
        return self.db.scalar(select(DuyetViec.id).where(
            DuyetViec.loai == loai, DuyetViec.ban_ghi_id == ban_ghi_id,
            DuyetViec.nguoi_id == user_id).limit(1)) is not None

    def co_lien_quan(self, user_id: int, loai: str) -> bool:
        """Đã gửi duyệt hoặc đã giữ việc ở ít nhất một chứng từ loại này."""
        viec = select(DuyetViec.id).where(DuyetViec.loai == loai, DuyetViec.nguoi_id == user_id).limit(1)
        luot = select(DuyetLuot.id).where(DuyetLuot.loai == loai, DuyetLuot.nguoi_gui_id == user_id).limit(1)
        return self.db.scalar(viec) is not None or self.db.scalar(luot) is not None

    def dang_giu_viec_cua(self, loai: str, ban_ghi_id: int, user_id: int, kieu: tuple[str, ...]) -> bool:
        """Người này có đang giữ một việc chờ của đúng chứng từ này không."""
        return self.db.scalar(
            select(DuyetViec.id)
            .where(DuyetViec.loai == loai, DuyetViec.ban_ghi_id == ban_ghi_id, DuyetViec.nguoi_id == user_id,
                   DuyetViec.kieu.in_(kieu), DuyetViec.trang_thai == "pending")
            .limit(1)) is not None

    def nguoi_dang_giu_viec(self, loai: list[str], kieu: tuple[str, ...], tru: int, limit: int) -> list[int]:
        """Người đang có việc chờ ở các loại này, nhiều việc xếp trước."""
        return list(self.db.scalars(
            select(DuyetViec.nguoi_id)
            .where(DuyetViec.loai.in_(loai), DuyetViec.kieu.in_(kieu), DuyetViec.trang_thai == "pending",
                   DuyetViec.nguoi_id != tru)
            .group_by(DuyetViec.nguoi_id).order_by(func.count().desc(), DuyetViec.nguoi_id).limit(limit)))

    # --- Ủy quyền ----------------------------------------------------------------------------------

    def cac_uy_quyen(self, *, user_id: int | None, ca_da_het: bool, luc: datetime) -> list[DuyetUyQuyen]:
        cau = select(DuyetUyQuyen).order_by(DuyetUyQuyen.bat_dau.desc(), DuyetUyQuyen.id.desc()).limit(200)
        if user_id is not None:
            cau = cau.where(or_(DuyetUyQuyen.tu_nguoi_id == user_id, DuyetUyQuyen.den_nguoi_id == user_id))
        if not ca_da_het:
            cau = cau.where(DuyetUyQuyen.huy_luc.is_(None), DuyetUyQuyen.ket_thuc > luc)
        return list(self.db.scalars(cau))

    def uy_quyen(self, uy_quyen_id: int) -> DuyetUyQuyen | None:
        return self.db.get(DuyetUyQuyen, uy_quyen_id)

    def uy_quyen_chong(self, tu: int, bat_dau: datetime, ket_thuc: datetime) -> bool:
        return self.db.scalar(select(DuyetUyQuyen.id).where(
            DuyetUyQuyen.tu_nguoi_id == tu, DuyetUyQuyen.huy_luc.is_(None),
            DuyetUyQuyen.bat_dau < ket_thuc, DuyetUyQuyen.ket_thuc > bat_dau).limit(1)) is not None

    def nguoi_bi_khoa(self) -> list[tuple[int, str]]:
        return list(self.db.execute(
            select(User.id, User.name).where(User.is_active.is_(False)).order_by(User.name)).all())
