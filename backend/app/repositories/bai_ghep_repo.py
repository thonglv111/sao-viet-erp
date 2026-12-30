"""Repository Bài ghép — mọi truy vấn DB của module Bài ghép nằm ở đây.

"Đã ghép chưa" suy qua `bai_ghep_thanh_vien`, không cột cache.
"""
from __future__ import annotations

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session, selectinload

from ..models.bai_ghep import BaiGhep, BaiGhepThanhVien
from ..models.bai_ghep_cong_doan import BaiGhepCongDoan, BaiGhepCongDoanMap
from ..models.lsx import Lsx, LsxCongDoanVatTu
from ..models.vat_lieu_kho import HANG_GIAY

NHOM_PRINT = "print"

# Con trên tờ ĐANG DÙNG của một lệnh: lệnh nằm trong bài ghép lấy số của nó trên tờ bài, lệnh lẻ (hoặc bài
# chưa điền số) lấy số của lệnh. Khoán, thẻ quy cách và Hồ sơ lệnh đều đọc biểu thức này; câu truy vấn chỉ
# cần có `Lsx`.
SO_CON_CUA_LENH = func.coalesce(
    select(func.nullif(BaiGhepThanhVien.so_con_tren_to, 0))
    .where(BaiGhepThanhVien.lsx_id == Lsx.id).correlate(Lsx).scalar_subquery(),
    Lsx.so_con,
)


def so_con_cua_lenh(db: Session, lsx_id: int) -> int:
    return int(db.scalar(select(SO_CON_CUA_LENH).where(Lsx.id == lsx_id)) or 0)


class BaiGhepRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # --- reads ---------------------------------------------------------------

    def lenh_trong_bai(self, bai_ghep_id: int) -> list:
        """(lsx_id, ma, ten, can, con) của mọi lệnh trong bài, MỘT truy vấn. `can` là số lượng đặt — đúng
        số "cần" trên trang bài ghép; `con` không sửa được sau khi phát hành nên đọc thẳng."""
        return list(self.db.execute(
            select(Lsx.id.label("lsx_id"), Lsx.ma, Lsx.ten, Lsx.so_luong_dat.label("can"),
                   BaiGhepThanhVien.so_con_tren_to.label("con"))
            .join(Lsx, Lsx.id == BaiGhepThanhVien.lsx_id)
            .where(BaiGhepThanhVien.bai_ghep_id == bai_ghep_id)
            .order_by(Lsx.ma)
        ))

    def id_cua_lenh(self, lsx_id: int) -> int | None:
        """Bài ghép chứa lệnh này — None là lệnh không ghép."""
        return self.db.scalar(
            select(BaiGhepThanhVien.bai_ghep_id).where(BaiGhepThanhVien.lsx_id == lsx_id))

    def get(self, bai_ghep_id: int) -> BaiGhep | None:
        return self.db.execute(
            select(BaiGhep)
            .where(BaiGhep.id == bai_ghep_id)
            .options(selectinload(BaiGhep.thanh_viens))
        ).scalar_one_or_none()

    def by_ids(self, ids: list[int]) -> dict[int, BaiGhep]:
        """id → BaiGhep (kèm thành viên) — nạp lô cho bảng xếp lịch (né N+1)."""
        if not ids:
            return {}
        rows = self.db.execute(
            select(BaiGhep).where(BaiGhep.id.in_(ids)).options(selectinload(BaiGhep.thanh_viens))
        ).scalars()
        return {r.id: r for r in rows}

    def list(self) -> list[BaiGhep]:
        return list(
            self.db.execute(
                select(BaiGhep)
                .options(selectinload(BaiGhep.thanh_viens))
                .order_by(BaiGhep.created_at.desc())
            ).scalars()
        )

    def chua_lsx(self, lsx_ids: list[int] | set[int]) -> list[BaiGhep]:
        """Bài ghép có ÍT NHẤT MỘT thành viên nằm trong `lsx_ids` — bản HẸP của `list()`.

        `list()` kéo MỌI bài ghép của xưởng về rồi lọc bằng Python; đúng cho màn Kế hoạch vật tư
        (nó vẽ cả bảng) nhưng phí cho đường chỉ hỏi vài lệnh của MỘT TRANG: số bài chỉ có tăng
        theo đà sản xuất, còn trang thì vẫn 50 dòng. Lọc đẩy xuống SQL bằng `EXISTS`.
        """
        ids = [int(i) for i in (lsx_ids or []) if i]
        if not ids:
            return []
        return list(
            self.db.execute(
                select(BaiGhep)
                .where(exists(
                    select(BaiGhepThanhVien.id).where(
                        BaiGhepThanhVien.bai_ghep_id == BaiGhep.id,
                        BaiGhepThanhVien.lsx_id.in_(ids),
                    )
                ))
                .options(selectinload(BaiGhep.thanh_viens))
                .order_by(BaiGhep.created_at.desc())
            ).scalars()
        )

    def vat_tu_may_tinh(self, buoc_ids: list[int]) -> list[LsxCongDoanVatTu]:
        """Dòng vật tư MÁY tính (chưa ai gõ định mức) của nhiều bước lệnh — một câu cho cả bài."""
        if not buoc_ids:
            return []
        return list(self.db.scalars(
            select(LsxCongDoanVatTu)
            .where(LsxCongDoanVatTu.lsx_cong_doan_id.in_(buoc_ids), LsxCongDoanVatTu.hang_loai != HANG_GIAY,
                   LsxCongDoanVatTu.tu_dong.is_(True), LsxCongDoanVatTu.sua_tay.is_(False),
                   LsxCongDoanVatTu.vat_tu_id.is_not(None))
            .order_by(LsxCongDoanVatTu.id)
        ))

    def lsx_by_ids(self, lsx_ids: list[int]) -> dict[int, Lsx]:
        """id → LSX (kèm công đoạn) cho các LSX được chọn/đang là thành viên."""
        if not lsx_ids:
            return {}
        rows = self.db.execute(
            select(Lsx).where(Lsx.id.in_(lsx_ids)).options(selectinload(Lsx.cong_doans))
        ).scalars()
        return {r.id: r for r in rows}

    # --- nạp LÔ cho đường đọc nhiều bài một lượt (bảng cân đối vật tư) -------------
    # Engine bài ghép hỏi ba thứ này TỪNG BÀI, từng thành viên — đọc một bài thì không sao, nhưng
    # bảng cân đối chạy engine cho mọi bài trong xưởng nên mỗi bài đội thêm cả chục câu.

    def lsx_ids_cua_bai(self, bai_ghep_id: int) -> list[int]:
        return list(self.db.execute(
            select(BaiGhepThanhVien.lsx_id).where(BaiGhepThanhVien.bai_ghep_id == bai_ghep_id)
            .order_by(BaiGhepThanhVien.id)).scalars())

    def buoc_chung_theo_bai(self, bai_ids: list[int]) -> dict[int, list[BaiGhepCongDoan]]:
        """bai_ghep_id → các bước chung, CÙNG thứ tự với `BaiGhepService._buoc_chungs`."""
        ids = sorted({int(i) for i in bai_ids if i})
        ket: dict[int, list[BaiGhepCongDoan]] = {i: [] for i in ids}
        if not ids:
            return ket
        for c in self.db.execute(
            select(BaiGhepCongDoan)
            .where(BaiGhepCongDoan.bai_ghep_id.in_(ids))
            .order_by(BaiGhepCongDoan.thu_tu, BaiGhepCongDoan.id)
        ).scalars():
            ket[c.bai_ghep_id].append(c)
        return ket

    def gop_theo_bai(self, bai_ids: list[int]) -> dict[int, dict[int, set[str]]]:
        """bai_ghep_id → (lsx_id → step_key của lệnh đang bị bước chung đè)."""
        ids = sorted({int(i) for i in bai_ids if i})
        ket: dict[int, dict[int, set[str]]] = {i: {} for i in ids}
        if not ids:
            return ket
        for bai_id, m in self.db.execute(
            select(BaiGhepCongDoan.bai_ghep_id, BaiGhepCongDoanMap)
            .select_from(BaiGhepCongDoanMap)
            .join(BaiGhepCongDoan, BaiGhepCongDoan.id == BaiGhepCongDoanMap.bai_ghep_cong_doan_id)
            .where(BaiGhepCongDoan.bai_ghep_id.in_(ids))
        ).all():
            ket[bai_id].setdefault(m.lsx_id, set()).add(m.lsx_step_key)
        return ket

    def buoc_chung_phu_lsx(self, lsx_ids: list[int]) -> dict[str, tuple[BaiGhepCongDoan, str]]:
        """lsx_step_key → (bước chung đang ĐÈ bước đó, mã bài) — cho màn bày bước của MỘT lệnh.

        Bước bị phủ chạy theo cấu hình của bài (loại, tổ, nhà gia công), không theo cấu hình còn
        nằm nguyên ở `lsx_cong_doan`. Đọc theo map nên đúng cả trước lẫn sau phát hành.
        """
        ids = sorted({int(i) for i in lsx_ids if i})
        if not ids:
            return {}
        return {
            m.lsx_step_key: (c, ma)
            for m, c, ma in self.db.execute(
                select(BaiGhepCongDoanMap, BaiGhepCongDoan, BaiGhep.ma)
                .join(BaiGhepCongDoan, BaiGhepCongDoan.id == BaiGhepCongDoanMap.bai_ghep_cong_doan_id)
                .join(BaiGhep, BaiGhep.id == BaiGhepCongDoan.bai_ghep_id)
                .where(BaiGhepCongDoanMap.lsx_id.in_(ids))
            ).all()
        }

    def ghep_theo_lsx(self, lsx_ids: list[int]) -> dict[int, tuple[BaiGhep, BaiGhepThanhVien]]:
        """lsx_id → (bài, dòng thành viên) — bản lô của `LsxService._ghep_cua`."""
        ids = sorted({int(i) for i in lsx_ids if i})
        if not ids:
            return {}
        return {
            tv.lsx_id: (bg, tv)
            for bg, tv in self.db.execute(
                select(BaiGhep, BaiGhepThanhVien)
                .join(BaiGhepThanhVien, BaiGhepThanhVien.bai_ghep_id == BaiGhep.id)
                .where(BaiGhepThanhVien.lsx_id.in_(ids))
            ).all()
        }

    def lsx_da_ghep(self, lsx_ids: list[int]) -> set[int]:
        """Tập LSX (trong `lsx_ids`) ĐÃ thuộc một bài ghép — nguồn guard '1 LSX ≤ 1 bài'."""
        if not lsx_ids:
            return set()
        rows = self.db.execute(
            select(BaiGhepThanhVien.lsx_id).where(BaiGhepThanhVien.lsx_id.in_(lsx_ids))
        ).scalars()
        return set(rows)

    # --- writes --------------------------------------------------------------

    def add(self, bg: BaiGhep) -> BaiGhep:
        self.db.add(bg)
        self.db.flush()
        return bg

    def delete(self, bg: BaiGhep) -> None:
        self.db.delete(bg)
        self.db.flush()

    def commit(self) -> None:
        self.db.commit()
