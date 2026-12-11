"""Repository — Phiếu nhập/xuất kho (spec-kho-de-nghi §5)."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..models.stock_lot import StockLot
from ..models.stock_request import StockRequest
from ..models.stock_voucher import (
    VOUCHER_DRAFT,
    VOUCHER_NHAP,
    VOUCHER_POSTED,
    VOUCHER_XUAT,
    StockVoucher,
    StockVoucherAttachment,
    StockVoucherLine,
)
from ..phan_he import XUAT_KHO_AM, tat
from ..services.kho_giay import chuan_kho, co_don_vi_goc
from .loc_danh_sach import dk_khoang_ngay

#: Mốc ngày của kỳ trên danh sách phiếu kho → (cột, là cột Date).
_COT_MOC = {
    "tao": (StockVoucher.created_at, False),
    "ngay": (StockVoucher.ngay, True),
    "ghi_so": (StockVoucher.ghi_so_luc, False),
}


def _gia_von_phieu():
    """Giá vốn của phiếu dưới dạng biểu thức SQL — cùng công thức với `_serialize` của router:
    NHẬP = Σ đơn giá dòng × SL khai; XUẤT = Σ giá lô × SL gốc (bỏ phần làm tròn đơn giá bình quân,
    lệch tối đa vài đồng — đủ cho một khoảng lọc)."""
    L = StockVoucherLine
    tien = case(
        (StockVoucher.loai == VOUCHER_NHAP, func.coalesce(L.don_gia, 0) * L.so_luong),
        else_=func.coalesce(StockLot.don_gia_nhap, 0) * L.sl_goc,
    )
    return (
        select(func.coalesce(func.sum(tien), 0))
        .select_from(L)
        .outerjoin(StockLot, StockLot.id == L.lot_id)
        .where(L.voucher_id == StockVoucher.id)
        .correlate(StockVoucher)
        .scalar_subquery()
    )

_HEADER_FIELDS = ("kho_id", "ngay", "nguoi_giao_nhan", "ghi_chu",
                  # ĐIỀU CHUYỂN KHO (mig 0203) — bật cho cả phiếu xuất nguồn lẫn nhập đích.
                  "dieu_chuyen")


class StockVoucherRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, voucher_id: int) -> StockVoucher | None:
        return self.db.get(StockVoucher, voucher_id)

    def lock_for_update(self, voucher_id: int) -> None:
        """Khóa DÒNG header phiếu (SELECT … FOR UPDATE) để chặn GHI SỔ 2 LẦN song song
        (double-click / 2 request /post cùng lúc). Postgres: request thứ 2 CHỜ tới khi request đầu
        commit rồi mới đọc lại — thấy 'posted' và dừng ở guard. SQLite: FOR UPDATE là no-op nhưng
        SQLite tự khóa ghi cả DB nên vẫn tuần tự. Phải gọi TRƯỚC khi đọc trạng thái phiếu."""
        self.db.execute(
            select(StockVoucher.id).where(StockVoucher.id == voucher_id).with_for_update()
        ).first()

    def ma_by_ids(self, ids: list[int]) -> dict[int, str]:
        """Map voucher_id → mã phiếu — cho chỗ hiển thị lô THEO PHIẾU (nạp 1 lượt, tránh N+1)."""
        if not ids:
            return {}
        rows = self.db.execute(
            select(StockVoucher.id, StockVoucher.ma).where(StockVoucher.id.in_(ids))
        ).all()
        return {r.id: r.ma for r in rows}

    def luc_va_nguoi_by_ids(self, ids) -> dict[int, tuple[datetime, int | None]]:
        """Map voucher_id → (lúc ghi sổ, hoặc lúc lập nếu chưa ghi; người ghi sổ, hoặc người lập) — cho
        tab Lịch sử nhập xuất của ngăn mặt hàng xếp đúng thứ tự giờ và ghi ai làm."""
        ids = sorted({int(i) for i in ids or [] if i is not None})
        if not ids:
            return {}
        rows = self.db.execute(
            select(StockVoucher.id, StockVoucher.ghi_so_luc, StockVoucher.created_at,
                   StockVoucher.nguoi_ghi_so_id, StockVoucher.nguoi_lap_id).where(StockVoucher.id.in_(ids))
        ).all()
        return {r.id: (r.ghi_so_luc or r.created_at, r.nguoi_ghi_so_id or r.nguoi_lap_id) for r in rows}

    def dieu_chuyen_by_ids(self, ids: list[int]) -> set[int]:
        """Tập voucher_id là ĐIỀU CHUYỂN — để lịch sử mặt hàng tách 'chuyển kho' khỏi nhập/xuất
        thường (lô nhận về / dòng chuyển đi). Nạp 1 lượt như `ma_by_ids`."""
        if not ids:
            return set()
        rows = self.db.execute(
            select(StockVoucher.id).where(
                StockVoucher.id.in_(ids), StockVoucher.dieu_chuyen.is_(True)
            )
        ).all()
        return {r.id for r in rows}

    def get_by_ma(self, ma: str) -> StockVoucher | None:
        return self.db.execute(
            select(StockVoucher).where(func.upper(StockVoucher.ma) == ma.strip().upper())
        ).scalars().first()

    def get_with_lines(self, voucher_id: int) -> StockVoucher | None:
        return self.db.execute(
            select(StockVoucher)
            .options(selectinload(StockVoucher.lines))
            .where(StockVoucher.id == voucher_id)
        ).scalars().first()

    def _dieu_kien(self, *, loai: str | None = None, trang_thai: str | None = None,
                   request_id: int | None = None, kho_id: int | None = None,
                   q: str | None = None, hang_khop: list[tuple[str, int]] | None = None,
                   nhom: str | None = None, tu_ngay: date | None = None,
                   den_ngay: date | None = None, moc: str = "tao",
                   nguoi_lap: list[int] | None = None,
                   gia_tu: int | None = None, gia_den: int | None = None) -> list:
        """Điều kiện lọc CHUNG của `list` và `dem_theo_nhom` — số trên tab khớp đúng danh sách.

        `nhom`: nhóm của thanh tab màn tồn từng kho (`nhap` / `xuat` = phiếu thường, `dc` = điều
        chuyển cả hai ve). `moc` chọn cột ngày của kỳ (06/10/2026): `tao` Ngày tạo, `ngay` Ngày
        nhập/xuất (Date), `ghi_so` Ngày ghi sổ. `gia_tu/gia_den` lọc theo GIÁ VỐN phiếu — router chỉ
        chuyển xuống khi người xem có ô xem giá của màn đang gọi. `hang_khop` = các cặp mặt hàng
        khớp chữ tìm (router tra sẵn), để ô tìm bắt cả tên/mã vật tư trong phiếu."""
        conds = []
        # ẨN phiếu điều chuyển CÒN NHÁP khỏi danh sách phiếu thường: cả ve XUẤT nguồn (bút toán nội
        # bộ) LẪN ve NHẬP đích — ve nhập đích hiện qua "Phiếu điều chuyển" (mặt tiền riêng,
        # spec-phieu-dieu-chuyen §6), không lẫn vào list phiếu nhập. Đã ghi sổ thì HIỆN (đối chiếu).
        # Tab `dc` của màn tồn từng kho thì HIỆN cả phiếu chờ ghi sổ: kho đích phải thấy hàng sắp về.
        if nhom != "dc":
            conds.append(or_(
                StockVoucher.dieu_chuyen.is_(False),
                StockVoucher.trang_thai != VOUCHER_DRAFT,
            ))
        if loai:
            conds.append(StockVoucher.loai == loai)
        if nhom == "dc":
            conds.append(StockVoucher.dieu_chuyen.is_(True))
        elif nhom in ("nhap", "xuat"):
            conds.append(StockVoucher.dieu_chuyen.is_(False))
            conds.append(StockVoucher.loai == (VOUCHER_NHAP if nhom == "nhap" else VOUCHER_XUAT))
        if trang_thai:
            conds.append(StockVoucher.trang_thai == trang_thai)
        if request_id is not None:
            conds.append(StockVoucher.request_id == request_id)
        if kho_id is not None:
            conds.append(StockVoucher.kho_id == kho_id)
        if nguoi_lap:
            conds.append(StockVoucher.nguoi_lap_id.in_(nguoi_lap))
        cot, la_ngay = _COT_MOC.get(moc, _COT_MOC["tao"])
        conds += dk_khoang_ngay(cot, tu_ngay, den_ngay, cot_ngay=la_ngay)
        if gia_tu is not None or gia_den is not None:
            gia = _gia_von_phieu()
            if gia_tu is not None:
                conds.append(gia >= gia_tu)
            if gia_den is not None:
                conds.append(gia <= gia_den)
        if q and q.strip():
            like = f"%{q.strip().lower()}%"
            ve = [
                func.lower(StockVoucher.ma).like(like),
                func.lower(func.coalesce(StockVoucher.ghi_chu, "")).like(like),
                StockVoucher.request_id.in_(
                    select(StockRequest.id).where(func.lower(StockRequest.ma).like(like))),
            ]
            theo_loai: dict[str, set[int]] = {}
            for hl, hid in hang_khop or []:
                theo_loai.setdefault(hl, set()).add(int(hid))
            if theo_loai:
                ve.append(StockVoucher.id.in_(
                    select(StockVoucherLine.voucher_id).where(or_(*(
                        and_(StockVoucherLine.hang_loai == hl, StockVoucherLine.hang_id.in_(sorted(ids)))
                        for hl, ids in theo_loai.items()
                    )))
                ))
            conds.append(or_(*ve))
        return conds

    def list(self, *, page: int = 1, size: int = 50, **loc):
        conds = self._dieu_kien(**loc)
        base = select(StockVoucher).options(selectinload(StockVoucher.lines))
        count_stmt = select(func.count()).select_from(StockVoucher)
        for c in conds:
            base = base.where(c)
            count_stmt = count_stmt.where(c)
        total = self.db.execute(count_stmt).scalar_one()
        page, size = max(1, page), max(1, min(size, 200))
        base = base.order_by(StockVoucher.id.desc()).offset((page - 1) * size).limit(size)
        return list(self.db.execute(base).scalars()), total

    def dem_theo_nhom(self, **loc) -> dict[str, int]:
        """Số phiếu theo nhóm tab `nhap` / `xuat` / `dc` — cùng bộ lọc với `list`, TRỪ nhóm."""
        loc.pop("nhom", None)
        dem = {"nhap": 0, "xuat": 0, "dc": 0}
        rows = self.db.execute(
            select(StockVoucher.loai, func.count())
            .where(*self._dieu_kien(**loc), StockVoucher.dieu_chuyen.is_(False))
            .group_by(StockVoucher.loai)
        ).all()
        for loai, n in rows:
            dem["nhap" if loai == VOUCHER_NHAP else "xuat"] += int(n)
        dem["dc"] = int(self.db.execute(
            select(func.count()).select_from(StockVoucher)
            .where(*self._dieu_kien(**loc, nhom="dc"))
        ).scalar_one())
        return dem

    def nguoi_lap_loc(self, *, kho_id: int | None = None) -> list[tuple[int, int]]:
        """[(id người lập, số phiếu)] trong danh sách (cùng luật ẩn điều chuyển nháp) — giá trị
        cho điều kiện lọc "Người lập"."""
        return [(int(u), int(n)) for u, n in self.db.execute(
            select(StockVoucher.nguoi_lap_id, func.count())
            .where(*self._dieu_kien(kho_id=kho_id), StockVoucher.nguoi_lap_id.is_not(None))
            .group_by(StockVoucher.nguoi_lap_id)
        ).all()]

    def draft_ids_by_request(self, request_ids: list[int]) -> dict[int, int]:
        """Map {request_id: id phiếu ĐANG CHỜ GHI SỔ (draft) mới nhất}. Để yêu cầu biết đã có
        phiếu chờ ghi sổ chưa → đổi nút 'Lập phiếu' thành 'Xem phiếu', chống tạo trùng."""
        if not request_ids:
            return {}
        rows = self.db.execute(
            select(StockVoucher.request_id, StockVoucher.id)
            .where(
                StockVoucher.request_id.in_(request_ids),
                StockVoucher.trang_thai == VOUCHER_DRAFT,
            )
            .order_by(StockVoucher.id.desc())
        ).all()
        out: dict[int, int] = {}
        for req_id, vid in rows:
            out.setdefault(req_id, vid)  # đã sắp desc → phần tử đầu mỗi req là mới nhất
        return out

    # --- Xuất quá tồn (cờ `xuat_kho_am`) ------------------------------------
    # DÒNG XUẤT ÂM = dòng của phiếu XUẤT đã ghi sổ mà `lot_id` trống. Khoá một món:
    # `(kho_id, hang_loai, hang_id, kho_rong, kho_dai, don_vi_goc)`.

    @staticmethod
    def _dk_xuat_am(kho_id: int | None) -> list:
        L = StockVoucherLine
        conds = [L.lot_id.is_(None), StockVoucher.loai == VOUCHER_XUAT,
                 StockVoucher.trang_thai == VOUCHER_POSTED]
        if kho_id is not None:
            conds.append(StockVoucher.kho_id == kho_id)
        return conds

    def dong_xuat_am(self, *, kho_id: int | None = None, khoa: tuple | None = None,
                     den_ngay: date | None = None, khoa_dong: bool = False) -> list[StockVoucherLine]:
        """Các dòng xuất còn âm, cũ trước. `khoa_dong` ⇒ khoá dòng (FOR UPDATE) để hai phiếu nhập
        cùng lúc không bù một dòng hai lần. Cờ tắt ⇒ rỗng."""
        if tat(XUAT_KHO_AM):
            return []
        L = StockVoucherLine
        conds = self._dk_xuat_am(kho_id)
        if khoa is not None:
            k_kho, loai, hid, kr, kd, goc = khoa
            conds += [StockVoucher.kho_id == k_kho, L.hang_loai == loai, L.hang_id == hid,
                      L.kho_rong == kr, L.kho_dai == kd, L.don_vi_goc == goc]
        if den_ngay is not None:
            conds.append(StockVoucher.ngay <= den_ngay)
        stmt = (select(L).join(StockVoucher, StockVoucher.id == L.voucher_id).where(*conds)
                .order_by(StockVoucher.ngay, StockVoucher.id, L.id))
        if khoa_dong:
            stmt = stmt.with_for_update(of=L).execution_options(populate_existing=True)
        return list(self.db.execute(stmt).scalars())

    def xuat_am_theo_khoa(self, kho_id: int | None = None) -> dict[tuple, float]:
        """`{(kho_id, loai, id, rộng, dài, đơn vị gốc): Σ sl_goc còn âm}` — một câu. Cờ tắt ⇒ rỗng."""
        if tat(XUAT_KHO_AM):
            return {}
        L = StockVoucherLine
        cot = (StockVoucher.kho_id, L.hang_loai, L.hang_id, L.kho_rong, L.kho_dai, L.don_vi_goc)
        rows = self.db.execute(
            select(*cot, func.sum(L.sl_goc))
            .join(StockVoucher, StockVoucher.id == L.voucher_id)
            .where(*self._dk_xuat_am(kho_id))
            .group_by(*cot)
        ).all()
        return {(r[0], r[1], int(r[2]), int(r[3] or 0), int(r[4] or 0), r[5] or ""): float(r[6] or 0)
                for r in rows}

    def tong_xuat_am(self, hang: tuple[str, int], kho_id: int, *, goc: str | None = None,
                     kho_rong: int = 0, kho_dai: int = 0) -> float:
        """Σ còn âm của một dòng màn Tồn (giấy / vật tư: thêm đơn vị gốc + khổ). `goc=None` ⇒ mọi
        đơn vị, không khổ ⇒ mọi khổ — cùng luật lọc lô của tồn."""
        g = (goc or "").strip().lower() if goc is not None else None
        kr, kd = chuan_kho(kho_rong, kho_dai)
        return sum(
            sl for k, sl in self.xuat_am_theo_khoa(kho_id).items()
            if k[1:3] == tuple(hang) and (g is None or k[5] == g) and (not kr or k[3:5] == (kr, kd))
        )

    def them_dong_tach(self, ln: StockVoucherLine, *, so_luong: float, sl_goc: float) -> StockVoucherLine:
        """Dòng mới tách ra từ `ln` (chép mọi thứ trừ lô và số lượng). KHÔNG commit."""
        moi = StockVoucherLine(
            request_line_id=ln.request_line_id, hang_loai=ln.hang_loai, hang_id=ln.hang_id,
            so_luong=so_luong, sl_goc=sl_goc, don_gia=ln.don_gia, ghi_chu=ln.ghi_chu, vi_tri=ln.vi_tri,
            hsd=ln.hsd, lo_goc_id=ln.lo_goc_id, don_vi_goc=ln.don_vi_goc, kho_rong=ln.kho_rong,
            kho_dai=ln.kho_dai,
        )
        ln.voucher.lines.append(moi)
        return moi

    def sum_issued_for_line(self, request_line_id: int, *, exclude_voucher_id: int | None = None) -> float:
        """Tổng số lượng đã ứng vào 1 dòng yêu cầu qua các phiếu ĐÃ GHI SỔ.

        Dùng để kiểm tra chặn "ứng vượt SL duyệt" một cách độc lập với `sl_da_ung` — hai
        con số phải khớp; lệch nghĩa là có bug ghi sổ, và cách tính lại này bắt được.
        """
        from ..models.stock_voucher import VOUCHER_POSTED

        stmt = (
            select(func.coalesce(func.sum(StockVoucherLine.so_luong), 0))
            .join(StockVoucher, StockVoucher.id == StockVoucherLine.voucher_id)
            .where(
                StockVoucherLine.request_line_id == request_line_id,
                StockVoucher.trang_thai == VOUCHER_POSTED,
            )
        )
        if exclude_voucher_id is not None:
            stmt = stmt.where(StockVoucher.id != exclude_voucher_id)
        return float(self.db.execute(stmt).scalar_one() or 0)

    def _stmt_xuat(self, cols, hang: tuple[str, int], kho_id: int, *, goc: str | None,
                   kho_rong: int, kho_dai: int, dieu_chuyen: bool | None):
        """Khung câu XUẤT của 1 mặt hàng tại 1 kho: dòng phiếu XUẤT ĐÃ GHI SỔ (nối lô + dòng yêu cầu).
        Giấy: chỉ dòng xuất từ lô đúng đơn vị gốc (+ khổ khi có khổ) — cùng luật lọc lô của tồn;
        dòng xuất âm chưa có lô thì xét đơn vị gốc + khổ ghi trên chính dòng.
        `dieu_chuyen` None = cả hai; True/False = chỉ dòng của phiếu điều chuyển / chỉ xuất thường."""
        from ..models.stock_lot import StockLot
        from ..models.stock_request import StockRequestLine
        from ..models.stock_voucher import VOUCHER_POSTED, VOUCHER_XUAT

        L = StockVoucherLine
        stmt = (
            select(*cols)
            .select_from(StockVoucherLine)
            .join(StockVoucher, StockVoucher.id == StockVoucherLine.voucher_id)
            .join(StockLot, StockLot.id == StockVoucherLine.lot_id, isouter=True)
            .join(StockRequestLine, StockRequestLine.id == StockVoucherLine.request_line_id, isouter=True)
            .where(
                StockVoucherLine.hang_loai == hang[0],
                StockVoucherLine.hang_id == hang[1],
                StockVoucher.kho_id == kho_id,
                StockVoucher.loai == VOUCHER_XUAT,
                StockVoucher.trang_thai == VOUCHER_POSTED,
            )
        )
        if dieu_chuyen is not None:
            stmt = stmt.where(StockVoucher.dieu_chuyen.is_(dieu_chuyen))
        if goc is not None:
            g = (goc or "").strip().lower()
            stmt = stmt.where(or_(StockLot.don_vi_goc == g, and_(L.lot_id.is_(None), L.don_vi_goc == g)))
        kr, kd = chuan_kho(kho_rong, kho_dai)
        if kr:
            stmt = stmt.where(or_(
                and_(StockLot.kho_rong == kr, StockLot.kho_dai == kd),
                and_(L.lot_id.is_(None), L.kho_rong == kr, L.kho_dai == kd),
            ))
        return stmt

    def xuat_history(self, hang: tuple[str, int], kho_id: int, *, goc: str | None = None,
                     kho_rong: int = 0, kho_dai: int = 0, dieu_chuyen: bool | None = None,
                     offset: int = 0, limit: int | None = None) -> list[dict]:
        """Lịch sử XUẤT của 1 mặt hàng tại 1 kho — mỗi dòng phiếu XUẤT ĐÃ GHI SỔ, đích danh lô, mới
        nhất trước. `limit` = cắt trang ở DB (ngăn mặt hàng); None = cả lịch sử (Báo cáo kho).

        Giá vốn của dòng xuất = giá của lô bị trừ (`don_gia_nhap`), không phải `line.don_gia`
        (phiếu xuất không khai giá). Router ẩn giá nếu người gọi thiếu `can_view_cost`.

        `sl_de_nghi` = SL xin trên dòng yêu cầu gốc (nối qua `request_line_id` → StockRequestLine)
        — không phải tiền, luôn hiện được; None nếu dòng phiếu không nối được yêu cầu. Vị trí + HSD
        đọc ở LÔ trong cùng câu để trang lịch sử không phải nạp mọi lô chỉ để tra hai cột.
        """
        from ..models.stock_lot import StockLot
        from ..models.stock_request import StockRequestLine

        stmt = self._stmt_xuat(
            (StockVoucher.id, StockVoucher.ma, StockVoucher.ngay, StockVoucher.dieu_chuyen,
             StockVoucherLine.lot_id, StockVoucherLine.so_luong, StockVoucherLine.sl_goc,
             StockLot.ma_lo, StockLot.don_gia_nhap, StockLot.vi_tri, StockLot.hsd,
             StockRequestLine.sl_de_nghi.label("sl_de_nghi"),
             StockRequestLine.dvt.label("dvt_yeu_cau")),
            hang, kho_id, goc=goc, kho_rong=kho_rong, kho_dai=kho_dai, dieu_chuyen=dieu_chuyen,
        ).order_by(StockVoucher.ngay.desc(), StockVoucher.id.desc(), StockVoucherLine.id.desc())
        if limit is not None:
            stmt = stmt.offset(offset).limit(limit)
        return [
            {
                "voucher_id": r.id, "voucher_ma": r.ma, "ngay": r.ngay,
                "lot_id": r.lot_id, "ma_lo": r.ma_lo,
                "so_luong": float(r.so_luong), "sl_goc": float(r.sl_goc or 0),
                "don_gia": float(r.don_gia_nhap or 0),
                "sl_de_nghi": float(r.sl_de_nghi) if r.sl_de_nghi is not None else None,
                "dvt_yeu_cau": r.dvt_yeu_cau,
                "dieu_chuyen": bool(r.dieu_chuyen),
                "vi_tri": r.vi_tri, "hsd": r.hsd,
            }
            for r in self.db.execute(stmt).all()
        ]

    def dong_chuyen_kho(self, kho_id: int, *, hang: tuple[str, int] | None = None,
                        goc: str | None = None, kho_rong: int = 0, kho_dai: int = 0,
                        hang_khop: list[tuple[str, int]] | None = None,
                        tu_ngay: date | None = None, den_ngay: date | None = None,
                        offset: int = 0, limit: int | None = None) -> tuple[list[dict], int]:
        """Lịch sử CHUYỂN KHO thấy từ kho `kho_id` (kho đi HOẶC kho nhận), mới nhất trước (03/11/2026).

        Một dòng = một lần bấm Chuyển kho × một mặt hàng (giấy/vật tư thêm khổ + đơn vị gốc) × một
        VỊ TRÍ LẤY ở kho đi: lần chuyển rút 6.000 tờ ở A1 và 4.000 tờ ở A3 là hai dòng, các lô cùng
        vị trí thì cộng lại. Đọc từ phiếu XUẤT nguồn đã ghi sổ (đích danh lô ⇒ vị trí + giá vốn) nối
        yêu cầu NHẬP đích qua `xuat_voucher_id` (⇒ kho nhận). Số phiếu không lên dòng — người xem chỉ
        cần từ đâu, sang đâu, bao nhiêu, ai chuyển. `hang` = ngăn một mặt hàng; None = cả kho, khi đó
        `hang_khop` (ô tìm) thu về các mặt hàng khớp chữ. Trả `(dòng của trang, tổng số dòng)`."""
        from ..models.stock_lot import StockLot
        from ..models.stock_voucher import VOUCHER_POSTED, VOUCHER_XUAT
        from .stock_lot_repo import StockLotRepository

        L = StockVoucherLine
        # Vị trí lấy chụp trên dòng xuất từ 03/11/2026; lần chuyển trước đó không có ⇒ vị trí lô hiện tại.
        lay_o = func.coalesce(L.vi_tri, StockLot.vi_tri)
        nhom = (StockVoucher.id, StockVoucher.ghi_so_luc, StockVoucher.created_at, StockVoucher.kho_id,
                StockRequest.id, StockRequest.kho_id, StockVoucher.nguoi_lap_id,
                L.hang_loai, L.hang_id, StockLot.don_vi_goc, StockLot.kho_rong, StockLot.kho_dai,
                lay_o)
        stmt = (
            select(
                StockVoucher.id.label("xuat_id"), StockVoucher.ghi_so_luc, StockVoucher.created_at,
                StockVoucher.kho_id.label("kho_tu"), StockRequest.id.label("req_id"),
                StockRequest.kho_id.label("kho_den"), StockVoucher.nguoi_lap_id,
                L.hang_loai, L.hang_id, StockLot.don_vi_goc, StockLot.kho_rong, StockLot.kho_dai,
                lay_o.label("vi_tri"),
                func.sum(L.so_luong).label("so_luong"),
                func.sum(L.so_luong * func.coalesce(StockLot.don_gia_nhap, 0)).label("gia_tri"),
            )
            .select_from(L)
            .join(StockVoucher, StockVoucher.id == L.voucher_id)
            .join(StockLot, StockLot.id == L.lot_id)
            .join(StockRequest, and_(StockRequest.xuat_voucher_id == StockVoucher.id,
                                     StockRequest.dieu_chuyen.is_(True)))
            .where(
                StockVoucher.loai == VOUCHER_XUAT,
                StockVoucher.trang_thai == VOUCHER_POSTED,
                StockVoucher.dieu_chuyen.is_(True),
                or_(StockVoucher.kho_id == kho_id, StockRequest.kho_id == kho_id),
                *dk_khoang_ngay(StockVoucher.ngay, tu_ngay, den_ngay, cot_ngay=True),
            )
        )
        if hang is not None:
            stmt = StockLotRepository._loc_kho(
                stmt.where(L.hang_loai == hang[0], L.hang_id == hang[1]), goc, kho_rong, kho_dai)
        elif hang_khop is not None:
            theo_loai: dict[str, set[int]] = {}
            for hl, hid in hang_khop:
                theo_loai.setdefault(hl, set()).add(int(hid))
            if not theo_loai:
                return [], 0
            stmt = stmt.where(or_(*(and_(L.hang_loai == hl, L.hang_id.in_(sorted(ids)))
                                    for hl, ids in theo_loai.items())))
        stmt = stmt.group_by(*nhom)
        tong = int(self.db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0)
        stmt = stmt.order_by(StockVoucher.ghi_so_luc.desc().nulls_last(), StockVoucher.id.desc(),
                             L.hang_loai, L.hang_id, lay_o)
        if limit is not None:
            stmt = stmt.offset(offset).limit(limit)
        rows = self.db.execute(stmt).all()
        # Vị trí CẤT ở kho nhận: ô người chuyển gõ trong hộp, nằm trên dòng phiếu NHẬP đích — một giá
        # trị cho mọi lô của mặt hàng trong lần chuyển đó.
        cat: dict[tuple, str] = {}
        if rows:
            for r in self.db.execute(
                select(StockVoucher.request_id, StockVoucherLine.hang_loai, StockVoucherLine.hang_id,
                       StockVoucherLine.don_vi_goc, StockVoucherLine.kho_rong, StockVoucherLine.kho_dai,
                       func.max(StockVoucherLine.vi_tri))
                .join(StockVoucher, StockVoucher.id == StockVoucherLine.voucher_id)
                .where(StockVoucher.request_id.in_(sorted({r.req_id for r in rows})),
                       StockVoucher.loai == VOUCHER_NHAP)
                .group_by(StockVoucher.request_id, StockVoucherLine.hang_loai, StockVoucherLine.hang_id,
                          StockVoucherLine.don_vi_goc, StockVoucherLine.kho_rong, StockVoucherLine.kho_dai)
            ).all():
                if r[6]:
                    cat[tuple(r[:6])] = r[6]
        da_nhan = self._da_nhan_chuyen_kho(rows)
        return [
            {
                "key": f"{r.xuat_id}-{r.hang_loai}-{r.hang_id}-{r.don_vi_goc}-{r.kho_rong}x{r.kho_dai}-{r.vi_tri or ''}",
                "luc": r.ghi_so_luc or r.created_at,
                "kho_tu_id": r.kho_tu, "kho_den_id": r.kho_den, "nguoi_id": r.nguoi_lap_id,
                "hang_loai": r.hang_loai, "hang_id": r.hang_id, "don_vi_goc": r.don_vi_goc or "",
                "kho_rong": int(r.kho_rong or 0), "kho_dai": int(r.kho_dai or 0),
                "lay_o": r.vi_tri or None,
                "cat_o": cat.get((r.req_id, r.hang_loai, r.hang_id, r.don_vi_goc or "",
                                  int(r.kho_rong or 0), int(r.kho_dai or 0))),
                "so_luong": float(r.so_luong or 0), "gia_tri": float(r.gia_tri or 0),
                "da_nhan": da_nhan.get(i),
            }
            for i, r in enumerate(rows)
        ], tong

    def _da_nhan_chuyen_kho(self, rows) -> dict[int, float]:
        """Số kho nhận ĐÃ NHẬP của từng dòng lịch sử chuyển kho (khoá = số thứ tự dòng trong `rows`). Lần
        chuyển còn chờ nhận (hai bước, In Hà Phương) thì không có khoá. Kho nhận nhận thiếu thì phần thiếu
        trừ từ dòng cuối về đầu của cùng mặt hàng, như `nhan_dieu_chuyen` bớt từ dòng lô cuối."""
        from ..models.stock_voucher import VOUCHER_NHAP, VOUCHER_POSTED

        if not rows:
            return {}
        L = StockVoucherLine
        con: dict[tuple, float] = {}
        for req_id, hl, hid, goc, kr, kd, sl in self.db.execute(
            select(StockVoucher.request_id, L.hang_loai, L.hang_id, L.don_vi_goc, L.kho_rong, L.kho_dai,
                   func.sum(L.so_luong))
            .join(StockVoucher, StockVoucher.id == L.voucher_id)
            .where(StockVoucher.request_id.in_(sorted({r.req_id for r in rows})),
                   StockVoucher.loai == VOUCHER_NHAP, StockVoucher.trang_thai == VOUCHER_POSTED)
            .group_by(StockVoucher.request_id, L.hang_loai, L.hang_id, L.don_vi_goc, L.kho_rong, L.kho_dai)
        ).all():
            con[(req_id, hl, hid, goc or "", int(kr or 0), int(kd or 0))] = float(sl or 0)
        ra: dict[int, float] = {}
        for i, r in enumerate(rows):
            k = (r.req_id, r.hang_loai, r.hang_id, r.don_vi_goc or "", int(r.kho_rong or 0), int(r.kho_dai or 0))
            if k in con:
                ra[i] = min(float(r.so_luong or 0), con[k])
                con[k] -= ra[i]
        return ra

    def dem_xuat_theo_chieu(self, hang: tuple[str, int], kho_id: int, *, goc: str | None = None,
                            kho_rong: int = 0, kho_dai: int = 0) -> dict[bool, int]:
        """`{False: số dòng xuất thường, True: số dòng chuyển đi}` trong MỘT câu."""
        stmt = self._stmt_xuat((StockVoucher.dieu_chuyen, func.count(StockVoucherLine.id)), hang, kho_id,
                               goc=goc, kho_rong=kho_rong, kho_dai=kho_dai, dieu_chuyen=None)
        out = {False: 0, True: 0}
        for dc, n in self.db.execute(stmt.group_by(StockVoucher.dieu_chuyen)).all():
            out[bool(dc)] += int(n)
        return out

    def tong_xuat(self, hang: tuple[str, int], kho_id: int, *, tu_ngay, goc: str | None = None,
                  kho_rong: int = 0, kho_dai: int = 0) -> float:
        """Tổng SL XUẤT THƯỜNG (không tính điều chuyển) từ `tu_ngay` — đơn vị gốc của lô. Bỏ phiếu giảm
        tay ở màn Tồn kho (`nhap_tay`): sửa số sau kiểm kê không phải hàng đã dùng, cộng vào thì gợi
        ý mức tồn thổi phồng nhịp xuất."""
        from ..models.stock_request import StockRequest

        stmt = self._stmt_xuat((func.coalesce(func.sum(StockVoucherLine.so_luong), 0),), hang, kho_id,
                               goc=goc, kho_rong=kho_rong, kho_dai=kho_dai, dieu_chuyen=False)
        stmt = (stmt.join(StockRequest, StockRequest.id == StockVoucher.request_id, isouter=True)
                .where(StockRequest.nhap_tay.isnot(True)))
        return float(self.db.execute(stmt.where(StockVoucher.ngay >= tu_ngay)).scalar() or 0)

    def sl_de_nghi_by_lot(self, lots) -> dict[int, tuple[float, str | None]]:
        """Map lot_id → (`sl_de_nghi`, `dvt`) của dòng yêu cầu đã sinh ra lô NHẬP.

        `dvt` = ĐƠN VỊ người xin khai trên yêu cầu — có thể KHÁC đơn vị gốc của lô (vd xin 'tờ'
        mà lô lưu 'ram'), nên lịch sử phải ghi rõ đơn vị này cho cột "SL yêu cầu", tránh nhìn
        "40.000 (tờ)" cạnh "80 (ram)" tưởng lệch.

        Lô NHẬP có `voucher_id` (phiếu tạo lô); dòng phiếu NHẬP tạo lô là dòng có
        `voucher_id == lot.voucher_id` và `lot_id == lot.id` (ghi sổ gán lot_id về dòng).
        Từ dòng đó lấy `request_line_id` → `StockRequestLine`. Lọc theo cả (voucher_id, lot_id)
        nên chỉ bắt dòng NHẬP tạo lô, không dính dòng XUẤT trừ lô.
        """
        from ..models.stock_request import StockRequestLine

        voucher_ids = list({lot.voucher_id for lot in lots if lot.voucher_id is not None})
        lot_ids = list({lot.id for lot in lots if lot.voucher_id is not None})
        if not voucher_ids or not lot_ids:
            return {}
        stmt = (
            select(StockVoucherLine.lot_id, StockRequestLine.sl_de_nghi, StockRequestLine.dvt)
            .join(
                StockRequestLine,
                StockRequestLine.id == StockVoucherLine.request_line_id,
            )
            .where(
                StockVoucherLine.voucher_id.in_(voucher_ids),
                StockVoucherLine.lot_id.in_(lot_ids),
            )
        )
        return {
            lot_id: (float(sl), dvt)
            for lot_id, sl, dvt in self.db.execute(stmt).all()
            if lot_id is not None and sl is not None
        }

    def create(self, *, ma: str, loai: str, request_id: int, nguoi_lap_id: int,
               lines: list[dict], **header) -> StockVoucher:
        obj = StockVoucher(ma=ma, loai=loai, request_id=request_id, nguoi_lap_id=nguoi_lap_id)
        for k in _HEADER_FIELDS:
            if k in header:
                setattr(obj, k, header[k])
        for ln in lines:
            obj.lines.append(StockVoucherLine(
                request_line_id=ln["request_line_id"],
                hang_loai=ln["hang_loai"],
                hang_id=ln["hang_id"],
                lot_id=ln.get("lot_id"),
                so_luong=ln["so_luong"],
                sl_goc=ln["sl_goc"],          # số đã quy về đơn vị gốc — chốt lúc lập phiếu
                don_gia=ln.get("don_gia"),
                ghi_chu=ln.get("ghi_chu"),
                vi_tri=ln.get("vi_tri"),
                hsd=ln.get("hsd"),
                lo_goc_id=ln.get("lo_goc_id"),
                don_vi_goc=(ln.get("don_vi_goc") or "") if co_don_vi_goc(ln["hang_loai"]) else "",
                kho_rong=int(ln.get("kho_rong") or 0),
                kho_dai=int(ln.get("kho_dai") or 0),
            ))
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def save(self, obj: StockVoucher) -> StockVoucher:
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def delete(self, obj: StockVoucher) -> None:
        self.db.delete(obj)
        self.db.commit()

    # --- Đính kèm (hóa đơn/chứng từ gốc) -----------------------------------
    def list_attachments(self, voucher_id: int) -> list[StockVoucherAttachment]:
        return list(self.db.execute(
            select(StockVoucherAttachment)
            .where(StockVoucherAttachment.stock_voucher_id == voucher_id)
            .order_by(StockVoucherAttachment.id)
        ).scalars())

    def get_attachment(self, attachment_id: int) -> StockVoucherAttachment | None:
        return self.db.get(StockVoucherAttachment, attachment_id)

    def save_attachment(self, obj: StockVoucherAttachment) -> StockVoucherAttachment:
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def delete_attachment(self, obj: StockVoucherAttachment) -> None:
        self.db.delete(obj)
        self.db.commit()
