"""Data access cho chấm đỏ thanh bên — thông báo theo KÊNH (= khoá module của màn)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import and_, exists, false, func, insert, or_, select
from sqlalchemy.orm import Session

from ..models.module_notification import ModuleNotification, ModuleNotificationRead, ThongBaoDaDoc

CHANNEL_THU_MUA = "thu_mua"
CHANNEL_KE_TOAN = "ke_toan"


@dataclass(frozen=True)
class DieuKienKenh:
    """Một vế "người gọi được thấy dòng phát rộng nào" của một kênh.

    `quyen` None = dòng chỉ đòi Xem; `phong_ids` None = mọi phòng, () = chỉ dòng không gắn phòng."""
    kenh: str
    quyen: str | None
    phong_ids: tuple[int, ...] | None


class ModuleNotificationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        channel: str,
        event_type: str,
        actor_user_id: int | None,
        recipient_user_id: int | None = None,
        source_code: str | None = None,
        required_action: str | None = None,
        department_id: int | None = None,
        commit: bool = True,
    ) -> ModuleNotification:
        row = ModuleNotification(
            channel=channel,
            event_type=event_type,
            actor_user_id=actor_user_id,
            recipient_user_id=recipient_user_id,
            source_code=(source_code or "").strip() or None,
            required_action=required_action,
            department_id=department_id,
        )
        self.db.add(row)
        if commit:
            self.db.commit()
            self.db.refresh(row)
        else:
            self.db.flush()
        return row

    def create_nhieu(self, dong: list[dict]) -> None:
        """Chèn một lượt nhiều dòng (tên cột của model). Không commit: người gọi giữ giao dịch."""
        self.db.execute(insert(ModuleNotification), dong)

    def da_co(self, *, kenh: str, loai: str, ma: str | None) -> bool:
        return self.db.execute(
            select(ModuleNotification.id).where(
                ModuleNotification.channel == kenh,
                ModuleNotification.event_type == loai,
                ModuleNotification.source_code == ma,
            ).limit(1)
        ).first() is not None

    @staticmethod
    def _dieu_kien_thay(user_id: int, dieu_kien: list[DieuKienKenh], *, ke_ca_da_xoa: bool = False):
        """MỘT luật "người gọi được thấy dòng nào": đích danh cho mình, hoặc dòng phát rộng khớp
        kênh + ô quyền + phạm vi phòng; không bao giờ thấy dòng chính mình gây ra. Chấm đỏ, số trên
        chuông và danh sách chuông cùng dùng hàm này — không có luật thứ hai. Dòng người này đã xóa thì
        coi như không có."""
        N, D = ModuleNotification, ThongBaoDaDoc
        # Gom kênh cùng (quyền, phạm vi phòng) vào MỘT `channel IN (…)`: mỗi kênh một nhánh AND là
        # ~56 phép so sánh dựng lại mỗi request (~20 ms CPU, đo 30/09/2026) — endpoint này nằm trong
        # chùm badge mọi người gọi giữa ca. Nghĩa y hệt: OR các nhánh cùng điều kiện phụ = IN.
        nhom: dict[tuple, list[str]] = {}
        for d in dieu_kien:
            phong = None if d.phong_ids is None else tuple(sorted(d.phong_ids))
            nhom.setdefault((d.quyen, phong), []).append(d.kenh)
        ve = []
        for (quyen, phong), kenhs in nhom.items():
            c = [
                N.channel.in_(kenhs),
                N.required_action.is_(None) if quyen is None else N.required_action == quyen,
            ]
            if phong is not None:
                c.append(
                    or_(N.department_id.is_(None), N.department_id.in_(phong))
                    if phong else N.department_id.is_(None)
                )
            ve.append(and_(*c))
        phat_rong = and_(N.recipient_user_id.is_(None), or_(*ve)) if ve else false()
        con = () if ke_ca_da_xoa else (~exists().where(D.user_id == user_id, D.thong_bao_id == N.id, D.da_xoa),)
        return and_(
            *con,
            or_(N.actor_user_id.is_(None), N.actor_user_id != user_id),
            or_(N.recipient_user_id == user_id, phat_rong),
        )

    @staticmethod
    def chua_doc(user_id: int):
        """Dòng chưa đọc: mới hơn mốc đã xem của kênh và chưa bấm đọc riêng ở Hộp thư, HOẶC người này tự
        đánh dấu chưa đọc. Câu gọi phải nối ngoài `ModuleNotificationRead` của chính người này."""
        N, R, D = ModuleNotification, ModuleNotificationRead, ThongBaoDaDoc
        cua_toi = (D.user_id == user_id, D.thong_bao_id == N.id)
        return or_(
            exists().where(*cua_toi, D.chua_doc),
            and_(N.id > func.coalesce(R.last_read_notification_id, 0), ~exists().where(*cua_toi)),
        )

    def moi_nhat(self, user_id: int, dieu_kien: list[DieuKienKenh]) -> dict[str, dict]:
        """Mỗi kênh: dòng MỚI NHẤT người gọi chưa xem và được thấy. MỘT câu gom + (nếu có) MỘT câu
        lấy chi tiết. Dòng đích danh (`recipient_user_id` = mình) không xét quyền."""
        N, R = ModuleNotification, ModuleNotificationRead
        gom = (
            select(N.channel, func.max(N.id))
            .select_from(N)
            .outerjoin(R, and_(R.user_id == user_id, R.channel == N.channel))
            .where(
                N.id > func.coalesce(R.last_read_notification_id, 0),
                self._dieu_kien_thay(user_id, dieu_kien),
            )
            .group_by(N.channel)
        )
        ids = [i for _k, i in self.db.execute(gom).all()]
        if not ids:
            return {}
        rows = self.db.execute(
            select(N.id, N.channel, N.event_type, N.source_code).where(N.id.in_(ids))
        ).all()
        return {r.channel: {"id": r.id, "loai": r.event_type, "ma": r.source_code} for r in rows}

    def dem_chua_xem(self, user_id: int, dieu_kien: list[DieuKienKenh]) -> int:
        """Số CHUÔNG: tổng dòng chưa xem (id > mốc đã đọc của kênh) người gọi được thấy, gộp mọi
        kênh — MỘT câu đếm, không lặp từng kênh."""
        N, R = ModuleNotification, ModuleNotificationRead
        return int(self.db.execute(
            select(func.count())
            .select_from(N)
            .outerjoin(R, and_(R.user_id == user_id, R.channel == N.channel))
            .where(
                self.chua_doc(user_id),
                self._dieu_kien_thay(user_id, dieu_kien),
            )
        ).scalar_one())

    def gan_day(
        self, user_id: int, dieu_kien: list[DieuKienKenh], *, tu: datetime, gioi_han: int,
    ) -> list[dict]:
        """Các dòng gần nhất người gọi được thấy (mới nhất trước), kèm cờ `chua_xem`."""
        N, R = ModuleNotification, ModuleNotificationRead
        rows = self.db.execute(
            select(
                N.id, N.channel, N.event_type, N.source_code, N.actor_user_id, N.created_at,
                self.chua_doc(user_id).label("chua_xem"),
            )
            .select_from(N)
            .outerjoin(R, and_(R.user_id == user_id, R.channel == N.channel))
            .where(N.created_at >= tu, self._dieu_kien_thay(user_id, dieu_kien))
            .order_by(N.id.desc())
            .limit(gioi_han)
        ).all()
        return [dict(r._mapping) for r in rows]

    def kenh_chua_xem(self, user_id: int, dieu_kien: list[DieuKienKenh]) -> list[str]:
        """Các kênh đang có dòng chưa xem mà người gọi được thấy (nuôi "Đánh dấu đã xem hết")."""
        N, R = ModuleNotification, ModuleNotificationRead
        return [k for (k,) in self.db.execute(
            select(N.channel)
            .select_from(N)
            .outerjoin(R, and_(R.user_id == user_id, R.channel == N.channel))
            .where(
                self.chua_doc(user_id),
                self._dieu_kien_thay(user_id, dieu_kien),
            )
            .distinct()
        ).all()]

    def mark_read_all(self, *, user_id: int, kenhs: list[str]) -> None:
        """Dời mốc đã xem của MỌI kênh (kênh người này được thấy) lên dòng mới nhất, một lượt."""
        N, R = ModuleNotification, ModuleNotificationRead
        moi = dict(self.db.execute(
            select(N.channel, func.max(N.id)).where(N.channel.in_(kenhs)).group_by(N.channel)
        ).all()) if kenhs else {}
        co = {r.channel: r for r in self.db.execute(
            select(R).where(R.user_id == user_id, R.channel.in_(list(moi)))
        ).scalars().all()} if moi else {}
        for kenh, max_id in moi.items():
            if kenh in co:
                co[kenh].last_read_notification_id = int(max_id)
            else:
                self.db.add(R(user_id=user_id, channel=kenh, last_read_notification_id=int(max_id)))
        self.db.commit()

    def mark_read(self, *, user_id: int, channel: str) -> None:
        latest_id = self.db.execute(
            select(func.max(ModuleNotification.id)).where(ModuleNotification.channel == channel)
        ).scalar_one()
        row = self.db.execute(
            select(ModuleNotificationRead).where(
                ModuleNotificationRead.user_id == user_id,
                ModuleNotificationRead.channel == channel,
            )
        ).scalar_one_or_none()
        if row is None:
            self.db.add(ModuleNotificationRead(
                user_id=user_id, channel=channel, last_read_notification_id=int(latest_id or 0),
            ))
        else:
            row.last_read_notification_id = int(latest_id or 0)
        self.db.commit()
