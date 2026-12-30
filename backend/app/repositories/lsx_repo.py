"""Repository Lệnh sản xuất (LSX) — mọi truy vấn DB của module Kế hoạch SX nằm ở đây.

Hàng chờ = đơn đã CHỐT + Sale đã bấm "Chuyển xuống sản xuất" (`orders.san_xuat_released_at`) và
còn dòng chưa lên lệnh. Không có cột trạng thái "đã tiếp nhận" — đơn tự rời hàng chờ khi mọi dòng
đã có LSX.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..db import nho_trong_luot_doc
from ..models.bai_ghep import BaiGhep, BaiGhepThanhVien
from ..models.customer import Customer
from ..models.lsx import (
    LOAI_MOI, TRANG_THAI_LSX, TRANG_THAI_SUA_DUOC, TT_CHO_BO_SUNG, TT_NHAP, Lsx, LsxCongDoan,
    LsxCongDoanPhuThuoc, LsxCongDoanVatTu,
)
from ..models.user import User
from ..models.order import SOURCE_THUONG_MAI, STATUS_ORDERED, Order, OrderLine
from ..models.vat_lieu_kho import LOAI_SONG, GiayNguyen
from .catalog_base import SIZE_TRAN
from .loc_danh_sach import dk_khoang_ngay
from .org_scope import chu_theo_khach
from .tim_khong_dau import like_khong_dau

# Mốc ngày của dải kỳ trên bảng lệnh (06/10/2026): (cột, là cột Date). `han_sx` (hạn SX nội bộ đã
# gỡ 08/11/2026) còn nhận cho link cũ và hiểu như hạn giao.
MOC_LENH = {
    "tao": (Lsx.created_at, False),
    "han_giao": (Lsx.han_giao_khach, True),
    "han_sx": (Lsx.han_giao_khach, True),
}
def dk_don_trong_pham_vi(owner_ids: set[int]):
    """Đơn thuộc phạm vi (14/10/2026): CHỦ ĐƠN — sale phụ trách khách, thiếu thì sale ghi trên đơn —
    nằm trong `owner_ids`. Đúng biểu thức của Đơn hàng bán (`services/lenh_sx/pham_vi.chu_don`)."""
    return chu_theo_khach(Order.customer_id, Order.sale_user_id).in_(owner_ids)


def dk_lenh_trong_pham_vi(phu_trach_ids: set[int]):
    """Lệnh thuộc phạm vi (08/11/2026) = NGƯỜI PHỤ TRÁCH lệnh nằm trong `phu_trach_ids` (Của tôi = mình,
    Cả phòng = người trong phòng mình và phòng con). Lệnh CHƯA GIAO (NULL) không thuộc phạm vi hẹp nào,
    kể cả của người tạo (23/12/2026)."""
    return Lsx.nguoi_phu_trach_id.in_(phu_trach_ids)


# --- Danh sách trộn "bài ghép + lệnh lẻ" (spec 2026-12-23 mục 5.3) --------------------------------
# Một ĐƠN VỊ = một bài (mọi lệnh trong nó) hoặc một lệnh chưa ghép. Bộ lọc trúng MỘT lệnh con thì ra cả
# bài; cắt trang ở SQL theo đơn vị.
TAB_CHO = "cho"
TAB_LENH = "lenh"


def _dk_tab(tab: str):
    """Điều kiện một LỆNH góp đơn vị của nó vào tab."""
    if tab == TAB_CHO:
        # Chưa đóng băng: chưa giao (mọi trạng thái trước lập kế hoạch) hoặc đã giao còn Nháp/Chờ bổ sung.
        return or_(
            and_(Lsx.nguoi_phu_trach_id.is_(None), Lsx.trang_thai.in_(TRANG_THAI_SUA_DUOC)),
            and_(Lsx.nguoi_phu_trach_id.is_not(None),
                 Lsx.trang_thai.in_((TT_NHAP, TT_CHO_BO_SUNG))),
        )
    return Lsx.nguoi_phu_trach_id.is_not(None)


def _co(dk):
    """HAVING: đơn vị có ÍT NHẤT một lệnh thoả `dk`."""
    return func.sum(case((dk, 1), else_=0)) > 0


_COT_BUOC_MRP = tuple(getattr(LsxCongDoan, c) for c in (
    "id", "lsx_id", "step_key", "ten", "thu_tu", "nhom", "don_vi_vao", "don_vi_ra", "cong_doan_id", "so_luong_ra",
    "loai_buoc",
))


class LsxRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # --- reads ---------------------------------------------------------------

    def co_vat_tu_buoc(self, lsx_ids: list[int], trang_thais: tuple[str, ...]) -> set[int]:
        """Lệnh (trong `lsx_ids`, đang ở một trong `trang_thais`) có ít nhất một dòng vật tư khai ở
        bước — MỘT câu cho cả trang."""
        if not lsx_ids:
            return set()
        return set(self.db.execute(
            select(LsxCongDoan.lsx_id).distinct()
            .join(LsxCongDoanVatTu, LsxCongDoanVatTu.lsx_cong_doan_id == LsxCongDoan.id)
            .join(Lsx, Lsx.id == LsxCongDoan.lsx_id)
            .where(LsxCongDoan.lsx_id.in_(lsx_ids), Lsx.trang_thai.in_(trang_thais))
        ).scalars())

    def giay_song_cac_buoc(self, lsx_id: int) -> tuple[list[str], list[str]]:
        """`(tên Giấy, tên Sóng)` khai ở các bước của lệnh, theo thứ tự bước rồi thứ tự khai, không
        lặp. Hộp bồi couche lên sóng có hai mã ở bước Cắt tờ — `giay_ten` của quy cách chỉ biết giấy
        chính. Loại tra `giay_nguyen` theo `vat_tu_id` (mg 0426); mã đã xoá cứng coi là Giấy."""
        rows = self.db.execute(
            select(LsxCongDoanVatTu.vat_tu_ten_snapshot, GiayNguyen.loai)
            .join(LsxCongDoan, LsxCongDoan.id == LsxCongDoanVatTu.lsx_cong_doan_id)
            .outerjoin(GiayNguyen, GiayNguyen.id == LsxCongDoanVatTu.vat_tu_id)
            .where(LsxCongDoan.lsx_id == lsx_id, LsxCongDoanVatTu.hang_loai == "giay")
            .order_by(LsxCongDoan.thu_tu, LsxCongDoanVatTu.thu_tu, LsxCongDoanVatTu.id)
        ).all()
        giays: list[str] = []
        songs: list[str] = []
        for ten, loai in rows:
            t = (ten or "").strip()
            ds = songs if loai == LOAI_SONG else giays
            if t and t not in ds:
                ds.append(t)
        return giays, songs

    def vat_tu_cac_buoc(self, lsx_id: int) -> dict[int, list[tuple[str, float, str]]]:
        """`{id bước: [(tên hàng, số lượng, mã đơn vị), …]}` — vật tư KHAI ở từng bước của lệnh, theo
        thứ tự khai. Phiếu công nghệ in dòng "Lấy …" dưới mỗi bước từ đây (04/11/2026). Số lượng là
        định mức đã chép vào lệnh, không qua cân đối kho."""
        rows = self.db.execute(
            select(LsxCongDoanVatTu.lsx_cong_doan_id, LsxCongDoanVatTu.vat_tu_ten_snapshot,
                   LsxCongDoanVatTu.so_luong, LsxCongDoanVatTu.don_vi_snapshot)
            .join(LsxCongDoan, LsxCongDoan.id == LsxCongDoanVatTu.lsx_cong_doan_id)
            .where(LsxCongDoan.lsx_id == lsx_id)
            .order_by(LsxCongDoanVatTu.lsx_cong_doan_id, LsxCongDoanVatTu.thu_tu, LsxCongDoanVatTu.id)
        ).all()
        ra: dict[int, list[tuple[str, float, str]]] = {}
        for buoc_id, ten, sl, dv in rows:
            if (ten or "").strip():
                ra.setdefault(buoc_id, []).append((ten.strip(), float(sl or 0), (dv or "").strip()))
        return ra

    def get(self, lsx_id: int) -> Lsx | None:
        return self.db.execute(
            select(Lsx).where(Lsx.id == lsx_id).options(
                selectinload(Lsx.cong_doans).selectinload(LsxCongDoan.vat_tus),
                selectinload(Lsx.cong_doans).selectinload(LsxCongDoan.phu_thuoc),
                selectinload(Lsx.cong_doans).selectinload(LsxCongDoan.khuons),
            )
        ).scalar_one_or_none()

    def _dieu_kien(
        self,
        *,
        order_id: int | None = None,
        customer_id: int | None = None,
        trang_thai: str | None = None,
        q: str | None = None,
        owner_ids: set[int] | None = None,   # 08/11/2026: tập NGƯỜI PHỤ TRÁCH (`dk_lenh_trong_pham_vi`)
        gia_cong: str | None = None,
        tu_ngay: date | None = None,
        den_ngay: date | None = None,
        moc: str = "tao",
        phu_trach_id: int | None = None,
    ) -> list:
        """Bộ lọc dùng CHUNG cho `list` và `dem_theo_trang_thai`, để số dòng trong bảng và số
        trên tab không bao giờ nói hai chuyện khác nhau (cùng lý do như `catalog_base._loc_q`)."""
        conds = []
        if order_id is not None:
            conds.append(Lsx.order_id == order_id)
        if customer_id is not None:
            # Khách nằm ở ĐƠN, không có trên lệnh — lọc bằng subquery thay vì join, để `list` và
            # `dem_theo_trang_thai` (một cái select Lsx, một cái group_by) dùng chung đúng một
            # điều kiện mà không ai phải tự nhớ thêm join.
            conds.append(
                Lsx.order_id.in_(select(Order.id).where(Order.customer_id == customer_id))
            )
        if trang_thai:
            # Nhận NHIỀU trạng thái ngăn bằng dấu phẩy: tab "Nháp" của màn kế hoạch gửi
            # `nhap,cho_bo_sung` (hai cái nay chung một mặt), gửi một mã lẻ vẫn chạy như cũ.
            ma_tt = [t.strip() for t in trang_thai.split(",") if t.strip()]
            conds.append(Lsx.trang_thai.in_(ma_tt))
        if q:
            like = f"%{q.strip()}%"
            # Gõ "DH017" phải ra lệnh của đơn đó: mã đơn là thứ người điều độ cầm trên tay, còn
            # mã lệnh thì họ đang đi tìm. Subquery vì `order_no` nằm ở bảng đơn.
            conds.append(or_(
                Lsx.ma.ilike(like),
                Lsx.ten.ilike(like),
                Lsx.order_id.in_(select(Order.id).where(Order.order_no.ilike(like))),
            ))
        if owner_ids is not None:
            conds.append(dk_lenh_trong_pham_vi(owner_ids))
        if phu_trach_id is not None:
            # Chip "Của tôi" (08/11/2026): lệnh mình phụ trách — vẫn trong phạm vi ở trên.
            conds.append(Lsx.nguoi_phu_trach_id == phu_trach_id)
        if gia_cong:
            # Ô lọc "Thuê gia công" (spec 2026-11-13) — chưa đặt / đã đặt / trọn gói.
            from .thue_gia_cong_repo import lsx_ids_loc_thue_gia_cong

            conds.append(Lsx.id.in_(lsx_ids_loc_thue_gia_cong(gia_cong)))
        cot, la_ngay = MOC_LENH.get(moc, MOC_LENH["tao"])
        conds += dk_khoang_ngay(cot, tu_ngay, den_ngay, cot_ngay=la_ngay)
        return conds

    def list(self, *, page: int = 1, size: int = 50, **kw) -> tuple[list[Lsx], int]:
        """`(dòng của TRANG này, TỔNG số dòng khớp lọc)` — cùng khuôn `catalog_base.list`.

        LIMIT ở đây là bắt buộc chứ không phải tối ưu cho vui: `selectinload(cong_doans)` nhân
        theo số dòng trả về, nên không cắt trang thì 100.000 lệnh kéo theo ~400.000 dòng bước —
        đo ngày 18/08/2026 thấy endpoint không trả nổi kết quả trong 300 giây.
        """
        conds = self._dieu_kien(**kw)
        base = select(Lsx).options(selectinload(Lsx.cong_doans))
        dem = select(func.count()).select_from(Lsx)
        for c in conds:
            base = base.where(c)
            dem = dem.where(c)
        total = self.db.execute(dem).scalar_one()
        page, size = max(1, page), max(1, min(size, SIZE_TRAN))
        # `id` là chốt phụ: lệnh sinh cùng một lượt có `created_at` bằng nhau, thiếu chốt phụ thì
        # thứ tự đổi giữa hai lượt gọi ⇒ dòng nhảy qua lại giữa các trang.
        base = base.order_by(Lsx.created_at.desc(), Lsx.id.desc())
        return list(self.db.execute(base.offset((page - 1) * size).limit(size)).scalars()), total

    def nguon_bo_loc(self, **kw) -> list[tuple[int, str, int | None]]:
        """`(order_id, order_no, customer_id)` của MỌI đơn đang có lệnh — nguồn cho hai ô lọc.

        Bỏ `order_id`/`customer_id` ra khỏi bộ lọc là cố ý: đang lọc đơn A mà danh sách chỉ còn
        đơn A thì không đổi sang đơn B được nữa. Các lọc còn lại (`q`, `trang_thai`, scope) vẫn
        giữ, để ô chọn không chào những đơn mà bấm vào là bảng trống.
        """
        conds = self._dieu_kien(**{**kw, "order_id": None, "customer_id": None})
        stmt = (
            select(Order.id, Order.order_no, Order.customer_id)
            .where(Order.id.in_(select(Lsx.order_id).where(*conds)))
            .order_by(Order.order_no.desc())
        )
        return [(i, no, cid) for i, no, cid in self.db.execute(stmt).all()]

    def khach_loc(self, *, owner_ids: set[int] | None) -> list[tuple[int, str, int]]:
        """`(id, tên, số lệnh)` của khách đang có lệnh TRONG phạm vi — ô "Khách hàng" của thanh lọc."""
        stmt = (
            select(Customer.id, Customer.name, func.count(Lsx.id))
            .join(Order, Order.customer_id == Customer.id)
            .join(Lsx, Lsx.order_id == Order.id)
            .where(*self._dieu_kien(owner_ids=owner_ids))
            .group_by(Customer.id, Customer.name)
            .order_by(Customer.name)
        )
        return [(int(i), t, int(n)) for i, t, n in self.db.execute(stmt).all()]

    def don_loc(self, *, owner_ids: set[int] | None) -> list[tuple[int, str, int]]:
        """`(id, mã đơn, số lệnh)` của đơn đang có lệnh TRONG phạm vi — ô "Đơn hàng", mới nhất trước."""
        stmt = (
            select(Order.id, Order.order_no, func.count(Lsx.id))
            .join(Lsx, Lsx.order_id == Order.id)
            .where(*self._dieu_kien(owner_ids=owner_ids))
            .group_by(Order.id, Order.order_no)
            .order_by(Order.order_no.desc())
        )
        return [(int(i), t, int(n)) for i, t, n in self.db.execute(stmt).all()]

    def dem_theo_trang_thai(self, **kw) -> dict[str, int]:
        """Số lệnh của TỪNG trạng thái, cùng bộ lọc nhưng BỎ `trang_thai`.

        Bỏ chính bộ lọc trạng thái là cố ý: tab đang không được chọn vẫn phải khoe số của nó
        (đúng ghi chú `facets` ở `routers/catalog_base`). Khoá `all` = tổng mọi trạng thái.
        """
        conds = self._dieu_kien(**{**kw, "trang_thai": None})
        stmt = select(Lsx.trang_thai, func.count()).group_by(Lsx.trang_thai)
        for c in conds:
            stmt = stmt.where(c)
        out = {tt: n for tt, n in self.db.execute(stmt).all()}
        out["all"] = sum(out.values())
        return out

    def cho_mrp(self, *, trang_thai: tuple[str, ...], include_ids: set[int]) -> list[Lsx]:
        """Mọi lệnh mà kế hoạch vật tư phải tính — KHÔNG cắt trang, và đó là cố ý.

        MRP cân giấy cho cả kho: cắt trang ở đây là âm thầm tính THIẾU vật tư, nên hàm này đứng
        riêng thay vì mượn `list()` (trần `SIZE_TRAN` của `list` sẽ chặt mất phần đuôi mà không
        ai hay). Cái đẩy được xuống SQL thì vẫn đẩy: lọc trạng thái chạy ở DB chứ không kéo cả
        bảng về rồi vứt bằng Python.
        """
        dk = Lsx.trang_thai.in_(trang_thai)
        if include_ids:
            # Lệnh được gọi đích danh (đang mở trên màn) phải có mặt dù trạng thái nào.
            dk = or_(dk, Lsx.id.in_(include_ids))
        return list(
            self.db.execute(
                select(Lsx)
                .options(selectinload(Lsx.cong_doans).load_only(*_COT_BUOC_MRP))
                .where(dk)
                .order_by(Lsx.created_at.desc(), Lsx.id.desc())
            ).scalars()
        )

    def theo_ids(self, ids: set[int]) -> list[Lsx]:
        """Đúng những lệnh được gọi tên — KHÔNG kèm bộ lọc trạng thái.

        `cho_mrp` luôn OR thêm `trang_thai IN TRANG_THAI_TINH` (đúng cho MRP toàn xưởng) nên nó
        KHÔNG dùng được cho đường "nhu cầu của MỘT công việc": mỗi lần mở form đề nghị cấp vật tư
        sẽ kéo về mọi lệnh còn sống. Đây là đường hẹp cho đúng ca đó.
        """
        ids = {int(i) for i in (ids or set()) if i}
        if not ids:
            return []
        # Chi tiết một việc hỏi lại cùng lệnh ở nhiều nhánh (vật tư cấp, giấy nhận từ): nhớ trong lượt GET.
        return list(nho_trong_luot_doc(self.db, ("lsx_theo_ids", frozenset(ids)), lambda: tuple(
            self.db.execute(
                select(Lsx)
                .options(selectinload(Lsx.cong_doans))
                .where(Lsx.id.in_(ids))
                .order_by(Lsx.created_at.desc(), Lsx.id.desc())
            ).scalars()
        )))

    def by_order_lines(self, order_line_ids: list[int]) -> dict[int, Lsx]:
        """order_line_id → LSX 'sản xuất mới' đã tạo (nguồn của guard chống sinh trùng)."""
        if not order_line_ids:
            return {}
        rows = self.db.execute(
            select(Lsx).where(
                Lsx.order_line_id.in_(order_line_ids), Lsx.loai == LOAI_MOI
            )
        ).scalars()
        return {r.order_line_id: r for r in rows}

    def count_by_order(self, order_ids: list[int]) -> dict[int, int]:
        """order_id → số LSX đã tạo (để biết đơn còn nợ lệnh hay không)."""
        if not order_ids:
            return {}
        rows = self.db.execute(
            select(Lsx.order_id, func.count())
            .where(Lsx.order_id.in_(order_ids))
            .group_by(Lsx.order_id)
        ).all()
        return {oid: n for oid, n in rows}

    def order_with_lines(self, order_id: int) -> Order | None:
        return self.db.execute(
            select(Order).where(Order.id == order_id).options(selectinload(Order.lines))
        ).scalar_one_or_none()

    def nguoi_lam_lenh_chon_duoc(self, *, phong_ids: list[int], ban_than_id: int) -> list[tuple]:
        """`(id, tên, tên phòng)` của người đang hoạt động có Thao tác ở Lệnh sản xuất, thuộc
        `phong_ids` — cộng chính người giao (nếu họ có Thao tác) dù không có phòng."""
        from ..models.department import Department
        from ..models.role import RolePermission
        from ..models.user import User

        stmt = (
            select(User.id, User.name, User.username, Department.name)
            .join(RolePermission, (RolePermission.role_id == User.role_id)
                  & (RolePermission.module_key == "san_xuat"))
            .outerjoin(Department, Department.id == User.department_id)
            .where(User.is_active.is_(True), RolePermission.can_create.is_(True),
                   or_(User.department_id.in_(phong_ids or [-1]), User.id == ban_than_id))
            .order_by(User.name, User.id)
        )
        return [(int(i), (n or u), p) for i, n, u, p in self.db.execute(stmt).all()]

    def order_lines(self, order_id: int) -> list[OrderLine]:
        return list(
            self.db.execute(
                select(OrderLine).where(OrderLine.order_id == order_id).order_by(OrderLine.id)
            ).scalars()
        )

    # --- danh sách trộn bài + lệnh lẻ ------------------------------------------

    def _cau_don_vi(self, *, tab: str, pham_vi: set[int] | None, loc: list):
        """`(câu GROUP BY đơn vị, cột khoá bài, cột khoá lệnh lẻ)`. `pham_vi`: tab chờ = chủ đơn,
        tab lệnh = người phụ trách; None = không khoanh."""
        tv = BaiGhepThanhVien
        khoa_bai = tv.bai_ghep_id.label("bai_id")
        khoa_le = case((tv.bai_ghep_id.is_(None), Lsx.id)).label("lsx_id")
        stmt = (
            select(khoa_bai, khoa_le)
            .select_from(Lsx)
            .join(Order, Order.id == Lsx.order_id)
            .outerjoin(tv, tv.lsx_id == Lsx.id)
            .outerjoin(BaiGhep, BaiGhep.id == tv.bai_ghep_id)
            .group_by(tv.bai_ghep_id, case((tv.bai_ghep_id.is_(None), Lsx.id)))
            .having(_co(_dk_tab(tab)))
        )
        if pham_vi is not None:
            stmt = stmt.having(_co(
                Lsx.order_id.in_(select(Order.id).where(dk_don_trong_pham_vi(pham_vi)))
                if tab == TAB_CHO else Lsx.nguoi_phu_trach_id.in_(pham_vi)))
        if loc:
            stmt = stmt.having(_co(and_(*loc)))
        return stmt

    def dk_loc_danh_sach(
        self, *, q: str | None = None, customer_id: int | None = None,
        nguoi_phu_trach_id: int | None = None, tu_ngay: date | None = None,
        den_ngay: date | None = None, moc: str = "tao", order_id: int | None = None,
        gia_cong: str | None = None,
    ) -> list:
        """Thanh lọc — áp ở mức MỘT lệnh (cùng một lệnh phải khớp hết)."""
        conds: list = []
        if q and q.strip():
            conds.append(or_(*(like_khong_dau(c, q) for c in (
                Lsx.ma, Lsx.ten, Order.order_no, BaiGhep.ma, BaiGhep.ten))))
        if customer_id is not None:
            conds.append(Order.customer_id == customer_id)
        if nguoi_phu_trach_id is not None:
            conds.append(Lsx.nguoi_phu_trach_id == nguoi_phu_trach_id)
        if order_id is not None:
            conds.append(Lsx.order_id == order_id)
        if gia_cong:
            from .thue_gia_cong_repo import lsx_ids_loc_thue_gia_cong

            conds.append(Lsx.id.in_(lsx_ids_loc_thue_gia_cong(gia_cong)))
        cot, la_ngay = MOC_LENH.get(moc, MOC_LENH["tao"])
        conds += dk_khoang_ngay(cot, tu_ngay, den_ngay, cot_ngay=la_ngay)
        return conds

    def nguon_loc_danh_sach(self, *, o: str, tab: str,
                            pham_vi: set[int] | None) -> list[tuple[int, str, int]]:
        """`(id, tên, số ĐƠN VỊ)` cho ô lọc `khach` | `nguoi` | `don` của danh sách trộn — đúng những
        đơn vị tab đang bày (bài có hai khách thì đếm cho cả hai)."""
        dv = self._cau_don_vi(tab=tab, pham_vi=pham_vi, loc=[]).subquery()
        tv = BaiGhepThanhVien
        # Bài lấy số âm để không trùng id lệnh lẻ khi đếm chung một cột.
        so = func.count(func.distinct(func.coalesce(-tv.bai_ghep_id, Lsx.id)))
        if o == "nguoi":
            cot_id, cot_ten = User.id, func.coalesce(User.name, User.username)
        elif o == "don":
            cot_id, cot_ten = Order.id, Order.order_no
        else:
            cot_id, cot_ten = Customer.id, Customer.name
        stmt = (
            select(cot_id, cot_ten, so)
            .select_from(Lsx)
            .join(Order, Order.id == Lsx.order_id)
            .outerjoin(tv, tv.lsx_id == Lsx.id)
            .join(dv, or_(dv.c.bai_id == tv.bai_ghep_id, dv.c.lsx_id == Lsx.id))
        )
        if o == "nguoi":
            stmt = stmt.join(User, User.id == Lsx.nguoi_phu_trach_id)
        elif o != "don":
            stmt = stmt.join(Customer, Customer.id == Order.customer_id)
        stmt = stmt.group_by(cot_id, cot_ten).order_by(cot_ten.desc() if o == "don" else cot_ten)
        return [(int(i), t, int(n)) for i, t, n in self.db.execute(stmt).all()]

    def trang_don_vi(
        self, *, tab: str, pham_vi: set[int] | None, loc: list, trang_thai: str | None,
        page: int, size: int,
    ) -> tuple[list[tuple[int | None, int | None]], int]:
        """`([(bai_ghep_id, None) | (None, lsx_id)], tổng đơn vị)` — trang mới nhất trước. `trang_thai`:
        tab chờ = `chua_giao`|`da_giao`, tab lệnh = mã trạng thái ngăn bằng dấu phẩy."""
        stmt = self._cau_don_vi(tab=tab, pham_vi=pham_vi, loc=loc)
        if tab == TAB_CHO and trang_thai == "chua_giao":
            stmt = stmt.having(_co(Lsx.nguoi_phu_trach_id.is_(None)))
        elif tab == TAB_CHO and trang_thai == "da_giao":
            stmt = stmt.having(_co(Lsx.nguoi_phu_trach_id.is_not(None)))
        elif tab == TAB_LENH and trang_thai:
            ma = [t.strip() for t in trang_thai.split(",") if t.strip()]
            stmt = stmt.having(_co(Lsx.trang_thai.in_(ma)))
        total = self.db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
        page, size = max(1, page), max(1, min(size, SIZE_TRAN))
        stmt = stmt.order_by(
            func.coalesce(func.max(BaiGhep.created_at), func.max(Lsx.created_at)).desc(),
            func.max(Lsx.id).desc(),
        ).offset((page - 1) * size).limit(size)
        return [(b, l) for b, l in self.db.execute(stmt).all()], total

    def dem_don_vi(self, *, tab: str, pham_vi: set[int] | None, loc: list) -> dict[str, int]:
        """Số trên chip (đơn vị), cùng thanh lọc, KHÔNG kể chip đang chọn. Một câu."""
        if tab == TAB_CHO:
            nhan = {"chua_giao": Lsx.nguoi_phu_trach_id.is_(None),
                    "da_giao": Lsx.nguoi_phu_trach_id.is_not(None)}
        else:
            nhan = {tt: Lsx.trang_thai == tt for tt in TRANG_THAI_LSX}
        stmt = self._cau_don_vi(tab=tab, pham_vi=pham_vi, loc=loc).add_columns(*[
            func.max(case((dk, 1), else_=0)).label(k) for k, dk in nhan.items()])
        sub_ = stmt.subquery()
        hang = self.db.execute(select(
            func.count(), *[func.coalesce(func.sum(sub_.c[k]), 0) for k in nhan])).one()
        dau = "tat_ca" if tab == TAB_CHO else "all"
        return {dau: int(hang[0]), **{k: int(n) for k, n in zip(nhan, hang[1:])}}

    def co_cham_cho(self, *, pham_vi: set[int] | None) -> bool:
        """Còn đơn vị Chưa giao ở Hàng chờ (không theo thanh lọc)."""
        stmt = self._cau_don_vi(tab=TAB_CHO, pham_vi=pham_vi, loc=[]).having(
            _co(Lsx.nguoi_phu_trach_id.is_(None))).limit(1)
        return self.db.execute(stmt).first() is not None

    def co_cham_lenh(self, user_id: int) -> bool:
        return self.db.execute(select(Lsx.id).where(
            Lsx.nguoi_phu_trach_id == user_id, Lsx.phu_trach_mo_luc.is_(None),
        ).limit(1)).first() is not None

    def lenh_cua_bai(self, bai_ids: list[int]) -> dict[int, list[Lsx]]:
        """`bai_ghep_id` → lệnh thành viên theo thứ tự ghép."""
        ra: dict[int, list[Lsx]] = {}
        if not bai_ids:
            return ra
        for lsx, bai_id in self.db.execute(
            select(Lsx, BaiGhepThanhVien.bai_ghep_id)
            .join(BaiGhepThanhVien, BaiGhepThanhVien.lsx_id == Lsx.id)
            .where(BaiGhepThanhVien.bai_ghep_id.in_(bai_ids))
            .order_by(BaiGhepThanhVien.id)
        ).all():
            ra.setdefault(bai_id, []).append(lsx)
        return ra

    def bai_theo_ids(self, ids: list[int]) -> list[BaiGhep]:
        if not ids:
            return []
        return list(self.db.execute(select(BaiGhep).where(BaiGhep.id.in_(ids))).scalars())

    def lenh_theo_ids_tran(self, ids: list[int]) -> list[Lsx]:
        """Như `theo_ids` nhưng không nạp công đoạn."""
        if not ids:
            return []
        return list(self.db.execute(select(Lsx).where(Lsx.id.in_(ids)).order_by(Lsx.id)).scalars())

    def bai_id_cua_lenh(self, lsx_ids: list[int]) -> dict[int, int]:
        """`lsx_id` → id bài đang chứa nó."""
        if not lsx_ids:
            return {}
        return dict(self.db.execute(
            select(BaiGhepThanhVien.lsx_id, BaiGhepThanhVien.bai_ghep_id)
            .where(BaiGhepThanhVien.lsx_id.in_(lsx_ids))
        ).all())

    def bai_cua_lenh(self, lsx_ids: list[int]) -> dict[int, str]:
        """`lsx_id` → mã bài đang chứa nó."""
        if not lsx_ids:
            return {}
        return dict(self.db.execute(
            select(BaiGhepThanhVien.lsx_id, BaiGhep.ma)
            .join(BaiGhep, BaiGhep.id == BaiGhepThanhVien.bai_ghep_id)
            .where(BaiGhepThanhVien.lsx_id.in_(lsx_ids))
        ).all())

    def lenh_cung_bai(self, lsx_id: int) -> list[Lsx]:
        """Mọi lệnh trong bài chứa `lsx_id` (kể cả nó); không ghép thì rỗng."""
        tv = BaiGhepThanhVien
        return list(self.db.execute(
            select(Lsx).join(tv, tv.lsx_id == Lsx.id)
            .where(tv.bai_ghep_id == select(tv.bai_ghep_id).where(tv.lsx_id == lsx_id).scalar_subquery())
            .order_by(tv.id)
        ).scalars())

    def don_cua_chu(self, order_ids: list[int], owner_ids: set[int]) -> set[int]:
        """Các đơn trong `order_ids` có CHỦ ĐƠN thuộc `owner_ids`."""
        if not order_ids:
            return set()
        return set(self.db.execute(select(Order.id).where(
            Order.id.in_(order_ids), dk_don_trong_pham_vi(owner_ids))).scalars())

    # --- dòng đơn chưa có lệnh ---------------------------------------------------

    def _dk_chua_co_lenh(
        self, *, owner_ids: set[int] | None, q: str | None = None, customer_id: int | None = None,
        tu_ngay: date | None = None, den_ngay: date | None = None, moc: str = "tao",
    ) -> list:
        conds = [
            Order.status == STATUS_ORDERED,
            Order.san_xuat_released_at.is_not(None),
            func.coalesce(Order.source_type, "") != SOURCE_THUONG_MAI,
            ~select(Lsx.id).where(Lsx.order_line_id == OrderLine.id, Lsx.loai == LOAI_MOI).exists(),
        ]
        if owner_ids is not None:
            conds.append(dk_don_trong_pham_vi(owner_ids))
        if q and q.strip():
            conds.append(or_(like_khong_dau(Order.order_no, q), like_khong_dau(OrderLine.description, q)))
        if customer_id is not None:
            conds.append(Order.customer_id == customer_id)
        cot, la_ngay = ((Order.delivery_committed_date, True) if moc == "han_giao"
                        else (Order.created_at, False))
        conds += dk_khoang_ngay(cot, tu_ngay, den_ngay, cot_ngay=la_ngay)
        return conds

    def dem_chua_co_lenh(self, **loc) -> int:
        return self.db.execute(
            select(func.count(OrderLine.id)).join(Order, Order.id == OrderLine.order_id)
            .where(*self._dk_chua_co_lenh(**loc))
        ).scalar_one()

    def khach_chua_co_lenh(self, *, owner_ids: set[int] | None) -> list[tuple[int, str, int]]:
        """`(id, tên, số dòng đơn)` — ô Khách hàng khi đang xem chip Chưa có lệnh."""
        return [(int(i), t, int(n)) for i, t, n in self.db.execute(
            select(Customer.id, Customer.name, func.count(OrderLine.id))
            .select_from(OrderLine)
            .join(Order, Order.id == OrderLine.order_id)
            .join(Customer, Customer.id == Order.customer_id)
            .where(*self._dk_chua_co_lenh(owner_ids=owner_ids))
            .group_by(Customer.id, Customer.name).order_by(Customer.name)
        ).all()]

    def dong_chua_co_lenh(self, *, page: int = 1, size: int = 50, **loc) -> list[tuple[int, int]]:
        """`(order_id, order_line_id)` của một trang, đơn mới xuống trước."""
        page, size = max(1, page), max(1, min(size, SIZE_TRAN))
        return [(o, l) for o, l in self.db.execute(
            select(Order.id, OrderLine.id).join(Order, Order.id == OrderLine.order_id)
            .where(*self._dk_chua_co_lenh(**loc))
            .order_by(Order.san_xuat_released_at.desc(), Order.id.desc(), OrderLine.id)
            .offset((page - 1) * size).limit(size)
        ).all()]

    def dong_don_trong_pham_vi(self, line_ids: list[int], *,
                               owner_ids: set[int] | None) -> list[tuple[int, int]]:
        """Các dòng trong `line_ids` CÒN chưa có lệnh và thuộc phạm vi — đầu vào của Tạo lệnh."""
        if not line_ids:
            return []
        return [(o, l) for o, l in self.db.execute(
            select(Order.id, OrderLine.id).join(Order, Order.id == OrderLine.order_id)
            .where(*self._dk_chua_co_lenh(owner_ids=owner_ids), OrderLine.id.in_(set(line_ids)))
            .order_by(OrderLine.id)
        ).all()]

    def lenh_chua_san_sang_cua_don(self, order_ids) -> list[Lsx]:
        """Lệnh sản xuất mới chưa Sẵn sàng của đơn còn hiệu lực — phần còn phải lo của khâu lập lệnh."""
        if not order_ids:
            return []
        return list(self.db.execute(
            select(Lsx).join(Order, Order.id == Lsx.order_id)
            .where(Lsx.order_id.in_(set(order_ids)), Lsx.loai == LOAI_MOI,
                   Lsx.trang_thai.in_((TT_NHAP, TT_CHO_BO_SUNG)), Order.status == STATUS_ORDERED)
            .order_by(Lsx.order_line_id)
        ).scalars())

    def don_kem_dong(self, order_ids: list[int]) -> list[Order]:
        if not order_ids:
            return []
        return list(self.db.execute(
            select(Order).where(Order.id.in_(order_ids)).options(selectinload(Order.lines))
        ).scalars())

    # --- writes --------------------------------------------------------------

    def add(self, lsx: Lsx) -> Lsx:
        self.db.add(lsx)
        self.db.flush()
        return lsx

    def delete(self, lsx: Lsx) -> None:
        self.db.delete(lsx)
        self.db.flush()

    def sync_cong_doans(self, lsx: Lsx, rows: list[LsxCongDoan]) -> None:
        """Đồng bộ tại chỗ để giữ PK bước cho dòng lịch và cạnh phụ thuộc."""
        keep = {r.id for r in rows if r.id is not None}
        for old in list(lsx.cong_doans):
            if old.id not in keep:
                lsx.cong_doans.remove(old)
        for i, row in enumerate(rows):
            row.thu_tu = i
            if row not in lsx.cong_doans:
                lsx.cong_doans.append(row)
        self.db.flush()

    def buoc_da_bat_dau(self, step_ids: set[int]) -> set[int]:
        """Bước lệnh có công việc ĐÃ BẮT ĐẦU ở bàn tổ (đang chạy / tạm dừng / xong)."""
        from ..models.san_xuat import CV_DANG_CHAY, CV_HOAN_THANH, CV_TAM_DUNG, SanXuatCongViec

        if not step_ids:
            return set()
        return {int(i) for i in self.db.execute(
            select(SanXuatCongViec.lsx_cong_doan_id).where(
                SanXuatCongViec.lsx_cong_doan_id.in_(step_ids),
                SanXuatCongViec.trang_thai.in_((CV_DANG_CHAY, CV_TAM_DUNG, CV_HOAN_THANH)),
            )).scalars()}

    def phu_thuoc_toi_buoc(self, step_ids: set[int]) -> list[LsxCongDoanPhuThuoc]:
        if not step_ids:
            return []
        return list(self.db.execute(
            select(LsxCongDoanPhuThuoc).where(LsxCongDoanPhuThuoc.buoc_truoc_id.in_(step_ids))
        ).scalars())

    def commit(self) -> None:
        self.db.commit()
