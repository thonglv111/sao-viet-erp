"""Repository — Công đoạn (danh mục). CRUD + list/filter + find_by_ma."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ..models.cong_doan import (
    CongDoan, CongDoanKhoan, CongDoanKhoanPhatSinh, CongDoanMay, CongDoanTo, CongDoanVatTu,
    la_cong_doan_he_thong,
)
from ..models.don_vi_do import DonViDo
from ..models.may_thiet_bi import MayThietBi
from ..models.vat_lieu_kho import VatTuInAn
from .catalog_base import CatalogRepo

ASSIGNABLE = (
    # `he_so_ngoai_dong` · `cong_thuc_san_luong` · `don_vi_san_luong` GỠ 18/09/2026 (mg `0324`).
    "ten", "ten_hien_thi", "don_vi_vao", "don_vi_ra",
    "kieu_bu_hao", "bac_bu_hao", "so_to_bu_hao", "nhom", "nhom_may_cho_phep", "department_ids", "khoan_ghi_theo",
    "allowed_defect_pct", "allowed_defect_abs",
    "che_do_tinh", "pricing_basis", "setup_cost", "setup_time", "nang_suat",
    "run_rate", "rate_tiers", "size_tiers", "first_unit_floor", "min_charge", "requires_tooling",
    "tooling_types", "spoilage_pct", "inline_flag", "ghi_chu", "active", "cong_thuc_gia",
)


def id_cong_doan_he_thong(db, ma: str) -> int | None:
    """id của công đoạn HỆ THỐNG theo mã (CGC, TGI, TS, mã bồi) — máy tự chèn bước chuẩn bị giấy
    gọi nhiều lần trong một lần lập lệnh, nên nhớ trong `db.info` theo phiên. Mã thường ⇒ None:
    hàm này không phải đường tra công đoạn chung."""
    if not la_cong_doan_he_thong(ma):
        return None
    nho = db.info.setdefault("id_cong_doan_he_thong", {})
    if ma not in nho:
        # Một lượt lập/lưu lệnh hỏi tới 7 mã khác nhau ⇒ nạp cả bộ mã hệ thống bằng một câu.
        from ..models.cong_doan import CD_HE_THONG

        tim = dict(db.execute(
            select(CongDoan.ma, CongDoan.id).where(CongDoan.ma.in_(list(CD_HE_THONG)))
        ).all())
        for m in CD_HE_THONG:
            nho.setdefault(m, tim.get(m))
        nho.setdefault(ma, tim.get(ma))
    return nho[ma]


class CongDoanRepository(CatalogRepo):
    model = CongDoan
    fields = ASSIGNABLE
    commit_on_write = False   # `CongDoanService` chốt sau khi ghi nhật ký — xem `catalog_base`
    # Mã KHAI TAY (service không tự cấp), nhưng quy ước đánh số là `CD-####` — khai `ma_prefix`
    # để `GET /api/cong-doan/ma-goi-y` gợi được mã kế tiếp. Trước 15/08/2026 frontend tự đoán
    # tiền tố này bằng cách dò chuỗi trong URL (`danh-muc/maGoiY.ts`).
    ma_prefix = "CD-"

    def _base_select(self):
        """Nạp kèm vật tư · máy · tổ — bảng công đoạn vẽ luôn các dòng con, để lazy là N+1
        truy vấn cho mỗi trang."""
        return select(CongDoan).options(
            selectinload(CongDoan.vat_tus),
            selectinload(CongDoan.may_lam_duoc),
            selectinload(CongDoan.may_khai),
            selectinload(CongDoan.to_phu_trach),
            selectinload(CongDoan.khoan).selectinload(CongDoanKhoan.viec_phat_sinh),
        )

    def extra_conds(self, *, nhom: str | None = None, to_id: int | None = None,
                    can_khuon: bool | None = None, **_) -> list:
        """Giai đoạn · tổ phụ trách (một công đoạn nhiều tổ ⇒ `IN` bảng nối) · cần khuôn."""
        conds = []
        if nhom:
            conds.append(CongDoan.nhom == nhom)
        if to_id:
            conds.append(CongDoan.id.in_(
                select(CongDoanTo.cong_doan_id).where(CongDoanTo.department_id == to_id)))
        if can_khuon is not None:
            conds.append(CongDoan.requires_tooling.is_(can_khuon))
        return conds

    def dem_theo_to(self, **kw) -> list[dict]:
        """Số công đoạn theo TỪNG tổ phụ trách (đếm qua bảng nối), kèm tên tổ — cho thanh lọc."""
        from ..models.department import Department

        stmt = (select(CongDoanTo.department_id, func.count(func.distinct(CongDoan.id)))
                .join(CongDoan, CongDoan.id == CongDoanTo.cong_doan_id)
                .group_by(CongDoanTo.department_id))
        for c in self._dieu_kien(**kw):
            stmt = stmt.where(c)
        so = {int(i): int(n) for i, n in self.db.execute(stmt)}
        ten = {int(i): t for i, t in self.db.execute(
            select(Department.id, Department.name).where(Department.id.in_(list(so))))} if so else {}
        return [{"value": str(i), "nhan": ten.get(i), "so": n} for i, n in so.items()]

    def get(self, cd_id: int) -> CongDoan | None:
        return self.db.execute(
            self._base_select().where(CongDoan.id == cd_id)
        ).scalar_one_or_none()

    # GỠ 06/09/2026: `don_vi_tram(mas)`. Ô đơn vị của công đoạn nay là menu ĐÓNG 5 chặng dòng giấy
    # nên `_validate` đối chiếu thẳng với `TRAM_DONG_GIAY` trong code — không phải hỏi danh mục
    # Đơn vị nữa, và cột `don_vi_do.tram_dong_giay` nó đọc cũng đã thành cột chết.

    # ⚠️ `department_ids_dang_dung()` + `phong_ban_tat_ca()` GỠ 07/10/2026: chỉ phục vụ đường kèm nút
    #    CHA "(không còn là tổ)" vào ô chọn tổ — đường ấy đã gỡ, ô chọn nay CHỈ có nút lá.

    def phong_ban_tos(self):
        """TỔ sản xuất = nút LÁ trong nhánh Khối Sản xuất (ĐỊNH NGHĨA CHUNG `to_san_xuat()`)."""
        from .rbac_repo import DepartmentRepository

        return DepartmentRepository(self.db).to_san_xuat()

    # ⚠️ `piece_rates()` + `piece_rates_active()` GỠ 18/09/2026 (mg `0320`): công đoạn thôi khai
    #    đầu việc nên không còn chỗ nào tra `piece_rates` từ màn này.

    def buoc_lenh_thieu_bo_phan(self, cong_doan_id: int) -> list:
        """Bước nội bộ (Máy/Tổ) của lệnh CHƯA lập kế hoạch, gắn công đoạn này mà chưa có bộ phận
        nhận — thường do lệnh bung lúc công đoạn chưa tick nhóm nào."""
        from ..models.lsx import LB_MAY, LB_TO, TRANG_THAI_SUA_DUOC, Lsx, LsxCongDoan

        return list(self.db.execute(
            select(LsxCongDoan).join(Lsx, Lsx.id == LsxCongDoan.lsx_id).where(
                LsxCongDoan.cong_doan_id == cong_doan_id,
                LsxCongDoan.department_id.is_(None),
                LsxCongDoan.loai_buoc.in_((LB_MAY, LB_TO)),
                Lsx.trang_thai.in_(TRANG_THAI_SUA_DUOC),
            )).scalars())

    def mays(self, ids: set[int]) -> dict[int, MayThietBi]:
        """Máy theo id — service dùng để chặn id không tồn tại / máy đã thanh lý (`may_id` là
        soft-ref nên không có FK gác hộ)."""
        if not ids:
            return {}
        rows = self.db.execute(select(MayThietBi).where(MayThietBi.id.in_(ids))).scalars()
        return {r.id: r for r in rows}

    def vat_tus(self, ids: set[int]) -> dict[int, VatTuInAn]:
        """Vật tư theo id — service dùng để chặn id không tồn tại / đã ngừng dùng, và để chụp
        mã·tên·đơn vị vào dòng trả về."""
        if not ids:
            return {}
        rows = self.db.execute(select(VatTuInAn).where(VatTuInAn.id.in_(ids))).scalars()
        return {r.id: r for r in rows}

    def don_vi_theo_ma(self, mas: set[str]) -> dict[str, DonViDo]:
        if not mas:
            return {}
        rows = self.db.execute(select(DonViDo).where(DonViDo.ma.in_(mas))).scalars()
        return {r.ma: r for r in rows}

    def dem_theo_nhom(self, **kw) -> dict[str, int]:
        """Số công đoạn của TỪNG giai đoạn — số hiện trên thanh lọc. Không áp điều kiện `nhom`
        (giá trị nào cũng phải có số của nó), nhưng CÓ áp mọi bộ lọc khác (tìm, đang dùng, kỳ, tổ,
        cần khuôn)."""
        stmt = select(CongDoan.nhom, func.count()).group_by(CongDoan.nhom)
        for c in self._dieu_kien(**kw):
            stmt = stmt.where(c)
        # Nhóm khuyết gom vào khoá rỗng "" (xem `may_thiet_bi_repo.dem_theo_loai`).
        return {(str(nhom).strip() if nhom is not None else ""): int(n)
                for nhom, n in self.db.execute(stmt)}

    def _sau_gan(self, cd: CongDoan, data: dict) -> None:
        if data.get("vat_tus") is not None:     # vắng = giữ nguyên (tab Vật tư gỡ 12/12/2026)
            self._replace_vat_tu(cd, data["vat_tus"])
        if data.get("may_lam_duoc") is not None:
            self._ghi_may(cd, data["may_lam_duoc"])
        if "khoan" in data:
            self._replace_khoan(cd, data.get("khoan"))

    def _replace_khoan(self, cd: CongDoan, raw: dict | None) -> None:
        """Thay aggregate Khoán nhưng giữ id các dòng phát sinh mà client gửi ngược lên."""
        if not raw:
            cd.khoan = None
            return
        k = cd.khoan
        if k is None:
            k = CongDoanKhoan()
            cd.khoan = k
        k.unit = raw["unit"]
        k.unit_price = raw["unit_price"]
        k.cong_thuc_khoan = raw.get("cong_thuc_khoan")
        k.gia_theo_to = raw.get("gia_theo_to") or None
        k.gia_co_dinh = float(raw.get("gia_co_dinh") or 0)
        k.tuy_chon = raw.get("tuy_chon") or None
        k.bac_gia = raw.get("bac_gia") or None
        cu = {v.id: v for v in k.viec_phat_sinh if v.id is not None}
        moi: list[CongDoanKhoanPhatSinh] = []
        for i, dong in enumerate(raw.get("viec_phat_sinh") or []):
            vid = dong.get("id")
            v = cu.get(int(vid)) if vid else None
            if v is None:
                v = CongDoanKhoanPhatSinh()
            v.ten = dong["ten"]
            v.don_gia = dong["don_gia"]
            v.don_vi = dong["don_vi"]
            v.gia_theo_to = dong.get("gia_theo_to") or None
            v.cong_thuc = dong.get("cong_thuc") or None
            v.thu_tu = i
            moi.append(v)
        k.viec_phat_sinh = moi

    def _ghi_may(self, cd: CongDoan, rows: list[dict]) -> None:
        """Ghi công thức theo máy — UPSERT theo `may_id`, KHÔNG xoá dòng nào (spec máy thuộc tổ §4.3).

        Máy của công đoạn nay đi theo tổ đã tick; dòng của máy ra khỏi phạm vi tổ NẰM IM giữ công
        thức để tick lại là có ngay. Form chỉ gửi dòng đang hiệu lực, nên thay trọn như trước là
        xoá mất số của dòng nằm im. Dòng gửi lên cho máy ngoài phạm vi tổ thì bỏ qua — form không
        bày dòng đó, ghi vào là sửa thứ không ai nhìn thấy.
        """
        from .may_to_repo import MayToRepository

        tick = set(cd.department_ids)
        to = MayToRepository(self.db).to_cua_may(int(r["may_id"]) for r in rows) if tick else {}
        cu = {r.may_id: r for r in cd.may_khai}
        i = 0
        for r in rows:
            mid = int(r["may_id"])
            if tick and not tick & set(to.get(mid, [])):
                continue
            dong = cu.get(mid)
            if dong is None:
                dong = CongDoanMay(may_id=mid)
                cd.may_khai.append(dong)
                cu[mid] = dong
            # Bỏ tốc độ máy (08/11/2026): form và Excel thôi gửi `cong_thuc_gio` — vắng khoá thì
            # giữ câu cũ trong DB, không ghi null.
            if "cong_thuc_gio" in r:
                dong.cong_thuc_gio = r.get("cong_thuc_gio")
            dong.cong_thuc_gia = r.get("cong_thuc_gia")
            dong.thu_tu = i
            i += 1
        # Dòng không gửi lên (nằm im) xếp sau, giữ thứ tự cũ.
        gui = {int(r["may_id"]) for r in rows}
        for dong in sorted((d for d in cd.may_khai if d.may_id not in gui), key=lambda d: d.thu_tu):
            dong.thu_tu = i
            i += 1
        # `may_lam_duoc` là quan hệ chỉ-đọc dựng trên bảng này — nạp lại sau khi ghi, không thì ảnh
        # chụp nhật ký "sau" đọc bản cũ trong cùng phiên.
        if cd.id is not None:
            self.db.flush()
            self.db.expire(cd, ["may_lam_duoc"])

    def _replace_vat_tu(self, cd: CongDoan, rows: list[dict]) -> None:
        """Thay TRỌN danh sách vật tư của công đoạn.

        BẮT BUỘC `flush()` giữa xoá và thêm: trong MỘT flush, SQLAlchemy phát INSERT trước DELETE
        cho cùng một bảng, nên lưu lại đúng một vật tư cũ là đụng `uq_cong_doan_vat_tu` → 500
        (`duplicate key (cong_doan_id, vat_tu_id)`). Xoá bay đi trước rồi mới chèn thì cả hai
        đường — sửa công thức của dòng cũ và bỏ/thêm dòng — đều chạy."""
        if cd.vat_tus:
            cd.vat_tus.clear()
            if cd.id is not None:          # công đoạn mới chưa có id thì chưa có gì để xoá
                self.db.flush()
        for i, r in enumerate(rows):
            r = dict(r)
            r.pop("id", None)          # khoá chỉ-đọc của schema Row, client có thể gửi ngược lên
            cd.vat_tus.append(CongDoanVatTu(vat_tu_id=int(r["vat_tu_id"]), thu_tu=i))
