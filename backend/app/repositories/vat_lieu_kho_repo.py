"""Repository — Danh mục Giấy & Vật tư (giấy / vật tư in ấn / thành phẩm). CRUD generic."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..models.customer import Customer
from ..models.don_vi_do import DonViDo
from ..models.khuon_be import KhuonBe
from ..models.order import Order
from ..models.vat_lieu_kho import NHAN_LOAI_GIAY, GiayGiaVersion, GiayNguyen, VatTuChip, VatTuInAn
from .catalog_base import CatalogRepo

# Các trường "ảnh chụp" của 1 phiên bản giá giấy (khớp cột GiayGiaVersion + GiayNguyen).
VERSION_SNAPSHOT = ("kho_dai", "kho_rong", "gsm", "caliper_micron", "tho",
                    "don_vi_gia", "don_gia", "gia_thi_truong")


# Cả ba tắt `commit_on_write`: `VatLieuKhoService` chốt SAU khi đã ghi nhật ký, để audit nổ thì
# bản ghi cũng không lọt vào DB (xem `services/catalog_base`).
class _GiayRepo(CatalogRepo):
    model = GiayNguyen
    fields = ("ten", "gsm", "loai", "caliper_micron",
              "tho", "don_vi_gia", "don_gia", "gia_thi_truong", "kho_tinh_gia", "ghi_chu",
              "active", "cong_thuc_gia", "don_vi_them")
    commit_on_write = False
    bang_nhan_cot = {"don_vi_gia": (DonViDo.ma, DonViDo.ten)}
    nhan_cot = {"loai": NHAN_LOAI_GIAY}

    def extra_conds(self, *, don_vi_gia: str | None = None, loai: str | None = None, **_) -> list:
        """Lọc theo ĐƠN VỊ GIÁ và LOẠI Giấy/Sóng (thanh lọc của màn Giấy)."""
        conds = [GiayNguyen.don_vi_gia == don_vi_gia] if don_vi_gia else []
        if loai:
            conds.append(GiayNguyen.loai == loai)
        return conds


class _VatTuRepo(CatalogRepo):
    model = VatTuInAn
    fields = ("ten", "don_vi_gia", "don_gia", "ghi_chu", "active", "cong_thuc_gia",
              "cong_thuc_dinh_muc", "don_vi_them", "ty_le_them")
    commit_on_write = False

    def _base_select(self):
        return super()._base_select().options(selectinload(VatTuInAn.chips))

    def _sau_gan(self, obj, data) -> None:
        if "chips" in data:
            self._replace_chips(obj, data["chips"] or [])

    def _replace_chips(self, obj, chips: list[dict]) -> None:
        """Thay TRỌN danh sách chip. `flush()` giữa xoá và chèn: UNIQUE (vat_tu_id, ma)."""
        if obj.chips:
            obj.chips.clear()
            if obj.id is not None:
                self.db.flush()
        for i, c in enumerate(chips):
            obj.chips.append(VatTuChip(ma=c["ma"], ten=c["ten"], don_vi=c.get("don_vi"), thu_tu=i))

    # THÀNH PHẨM ĐI MÀN RIÊNG (mg 0204 · docs/prd-thanh-pham.md §3). Dòng có `customer_id` là
    # thành phẩm của một khách — nó thuộc màn "Thành phẩm", không phải màn này.
    #
    # Không lọc ở đây thì nó hiện ở CẢ HAI màn, và mực/kẽm/hoá chất chìm nghỉm giữa thành phẩm.
    bang_nhan_cot = {"don_vi_gia": (DonViDo.ma, DonViDo.ten)}

    def extra_conds(self, *, don_vi_gia: str | None = None, **kw) -> list:
        conds = [*super().extra_conds(**kw), VatTuInAn.la_thanh_pham.is_(False),
                 VatTuInAn.la_hang_thuong_mai.is_(False)]
        if don_vi_gia:
            conds.append(VatTuInAn.don_vi_gia == don_vi_gia)
        return conds


    # ⚠️ KHÔNG ghi đè `get()` ở đây. Đã thử và VỠ 19/08/2026: kho tra mặt hàng `hang_loai="vat_tu"`
    # đi qua đúng repo này, và thành phẩm VỚI KHO là "vat_tu" (xem `_mat_hang_row`). Chặn ở đây là
    # chặn luôn kho — 14 test đỏ với câu "Không tìm thấy mặt hàng." ngay ở bước lập yêu cầu xuất.
    #
    # Chốt chặn tra-chéo giữa hai MÀN nằm ở `MotDanhMucVatLieu` — lớp CHỈ màn danh mục đi qua.
    # `extra_conds` ở trên thì an toàn: nó chỉ vào `list()`, mà kho không liệt kê theo màn.


class _ThanhPhamRepo(CatalogRepo):
    """CÙNG bảng `vat_tu_in_an` với `_VatTuRepo`, lọc NGƯỢC lại (docs/prd-thanh-pham.md §3).

    Chung bảng vì kho chỉ trỏ được vào `hang_loai` nó biết ("giay" | "vat_tu"); bảng riêng là
    kéo theo giá trị thứ ba, mà cột đó nằm trong stock_lots · stock_vouchers · stock_requests ·
    purchase — toàn code bên kho, trong khi kho chẳng cần biết gì về thành phẩm.

    `ten` SỬA ĐƯỢC (nới 19/08/2026): tên là mô tả khách đặt, gõ sai chính tả thì phải sửa được —
    mà tên cũng là khoá dedup, nên sửa tên chính là cách gộp hai dòng lỡ đẻ trùng.
    `ma` thì KHÔNG: mã đã nằm trong lô tồn và phiếu đã ghi sổ.
    """

    model = VatTuInAn
    # `customer_id` GỠ khỏi đây (mg 0228): thành phẩm không còn thuộc về khách. `la_thanh_pham`
    # cũng KHÔNG nằm trong danh sách — nó là công tắc màn, do service đặt, không cho form sửa.
    fields = ("ten", "don_vi_gia", "ghi_chu", "active")
    commit_on_write = False

    bang_nhan_cot = {"customer_id": (Customer.id, Customer.name)}

    def extra_conds(self, *, khach_hang_id: int | None = None, **kw) -> list:
        """Thành phẩm + lọc theo KHÁCH đặt lần đầu (vết nguồn gốc `customer_id`, mg 0228)."""
        conds = [*super().extra_conds(**kw), VatTuInAn.la_thanh_pham.is_(True)]
        if khach_hang_id:
            conds.append(VatTuInAn.customer_id == khach_hang_id)
        return conds

    def _sau_gan(self, obj, data: dict) -> None:
        """Dòng đi qua repo NÀY thì LÀ thành phẩm — đóng dấu luôn, đừng chờ ai truyền vào.

        `_gan` chỉ chép cột có trong `fields`, nên cờ do NƠI GỌI đặt sẽ bị nuốt không một tiếng
        động. Đóng dấu ở đây là cách duy nhất không ai quên được.

        `_VatTuRepo` KHÔNG có hàm đối xứng đóng dấu `False`, cố ý: cột đã mặc định `false` nên
        dòng mới vốn đã đúng, còn dòng cũ thì `_dung_man` chặn không cho sửa chéo màn. Viết thêm
        cho "đối xứng" là dựng một dòng không test nào với tới được.
        """
        super()._sau_gan(obj, data)
        obj.la_thanh_pham = True

    def update(self, obj, data: dict):
        # `CatalogRepo.update` ghi `ma` nếu payload có — `fields` không chặn được nó. Gỡ ra
        # trước khi xuống nền: mã đã đi vào lô tồn và phiếu, đổi là mất dấu.
        return super().update(obj, {k: v for k, v in data.items() if k != "ma"})


class _HangThuongMaiRepo(CatalogRepo):
    """Hàng thương mại (chỉ In Hà Phương): CÙNG bảng `vat_tu_in_an`, lọc theo `la_hang_thuong_mai`.

    `la_hang_thuong_mai` không nằm trong `fields` — repo này tự đóng dấu, cùng lẽ `_ThanhPhamRepo`."""

    model = VatTuInAn
    fields = ("ten", "don_vi_gia", "don_vi_them", "gia_ban_theo_dvt", "ghi_chu", "active")
    commit_on_write = False
    bang_nhan_cot = {"don_vi_gia": (DonViDo.ma, DonViDo.ten)}

    def extra_conds(self, *, don_vi_gia: str | None = None, **kw) -> list:
        conds = [*super().extra_conds(**kw), VatTuInAn.la_hang_thuong_mai.is_(True)]
        if don_vi_gia:
            conds.append(VatTuInAn.don_vi_gia == don_vi_gia)
        return conds

    def _sau_gan(self, obj, data: dict) -> None:
        super()._sau_gan(obj, data)
        obj.la_hang_thuong_mai = True


class _KhuonRepo(CatalogRepo):
    """Khuôn dưới góc nhìn của KHO (tra mặt hàng `hang_loai="khuon"`). Danh mục khuôn khai ở màn Khuôn,
    repo này chỉ để kho `get` / `by_ids` / `find_by_ma` như hai danh mục kia."""

    model = KhuonBe
    fields = ("ten", "ghi_chu", "active")
    commit_on_write = False


_REPOS = {
    "khuon": _KhuonRepo,
    "giay": _GiayRepo,
    "vat_tu": _VatTuRepo,
    "thanh_pham": _ThanhPhamRepo,
    "hang_thuong_mai": _HangThuongMaiRepo,
}


class VatLieuKhoRepository:
    """Ba danh mục một cửa — nơi gọi truyền `kind` thay vì cầm ba repo riêng.

    KHÔNG kế thừa `CatalogRepo`: nền đó buộc MỘT model cho cả lớp, còn ở đây model đổi theo
    TỪNG lời gọi (router `_make_crud` sinh CRUD cho các đường `/giay`,
    `/vat-tu-in-an`, `/thanh-pham`). Nên lớp này giữ nguyên chữ ký có `kind` và ủy quyền xuống ba repo con —
    phần thân CRUD vẫn dùng chung một bản ở `catalog_base`, không chép lại lần thứ ba.
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self._con: dict[str, CatalogRepo] = {k: cls(db) for k, cls in _REPOS.items()}

    def _r(self, kind: str) -> CatalogRepo:
        if kind not in self._con:
            raise ValueError(f"loại danh mục không hợp lệ: {kind}")
        return self._con[kind]

    def get(self, kind: str, item_id: int):
        return self._r(kind).get(item_id)

    def by_ids(self, kind: str, ids) -> list:
        """Nạp NHIỀU bản ghi trong 1 query — kho serialize cả trang nên tra lẻ là N+1."""
        model = self._r(kind).model
        ids = [int(i) for i in set(ids or []) if i]
        if not ids:
            return []
        return list(self.db.execute(select(model).where(model.id.in_(ids))).scalars())

    def thanh_pham_cua_khach(self, customer_ids) -> list:
        """Thành phẩm của NHIỀU khách trong một câu, id tăng dần."""
        ids = [int(i) for i in set(customer_ids or []) if i]
        if not ids:
            return []
        model = self._r("vat_tu").model
        return list(self.db.execute(
            select(model).where(model.la_thanh_pham.is_(True), model.customer_id.in_(ids))
            .order_by(model.id)
        ).scalars())

    def find_by_ma(self, kind: str, ma: str):
        return self._r(kind).find_by_ma(ma)

    def tim_ma_moi_noi(self, ma: str) -> list[tuple[str, object]]:
        """Mọi dòng Giấy / Vật tư khác / Thành phẩm / Hàng thương mại đang giữ mã `ma`.

        Giấy (`giay_nguyen`) và vật tư (`vat_tu_in_an`) là HAI bảng, mỗi bảng unique riêng, nhưng
        kho, mua hàng và tính giá hiện mã mà không hiện loại ⇒ cùng một mã ở hai bảng là nhầm hàng.
        Vì vậy tra CẢ HAI bảng, không phân biệt hoa thường, bỏ khoảng trắng đầu cuối. Trả
        `[(loại, dòng)]`; `loại` theo `VatLieuKhoService.HANG_NHAN` (thành phẩm / hàng thương mại là
        màn riêng trên bảng vật tư)."""
        ra: list[tuple[str, object]] = []
        g = self._r("giay").find_by_ma(ma)
        if g is not None:
            ra.append(("giay", g))
        v = self._r("vat_tu").find_by_ma(ma)
        if v is not None:
            loai = ("thanh_pham" if getattr(v, "la_thanh_pham", False)
                    else "hang_thuong_mai" if getattr(v, "la_hang_thuong_mai", False) else "vat_tu")
            ra.append((loai, v))
        return ra

    def la_thanh_pham_ids(self, ids) -> set[int]:
        """Trong các id `vat_tu_in_an`, những id là thành phẩm — một câu cho cả nhóm."""
        ids = {int(i) for i in ids or [] if i is not None}
        if not ids:
            return set()
        return {int(i) for i in self.db.execute(
            select(VatTuInAn.id).where(VatTuInAn.id.in_(ids), VatTuInAn.la_thanh_pham.is_(True))).scalars()}

    def la_hang_thuong_mai_ids(self, ids) -> set[int]:
        """Trong các id `vat_tu_in_an`, những id là hàng thương mại — một câu cho cả nhóm."""
        ids = {int(i) for i in ids or [] if i is not None}
        if not ids:
            return set()
        return {int(i) for i in self.db.execute(
            select(VatTuInAn.id).where(VatTuInAn.id.in_(ids), VatTuInAn.la_hang_thuong_mai.is_(True))).scalars()}

    def noi_dung_don_vi(self, hang_loai: str, hang_id: int) -> dict:
        """Chỗ đang DÙNG đơn vị của một mã — để chặn bỏ đơn vị ở danh mục (spec 2026-10-10 §2.5).

        Trả số thô, service tự quy đơn vị về gốc: `ton` = {đơn vị gốc: tổng còn lại của lô},
        `yeu_cau_kho` = {đơn vị gốc: số yêu cầu kho chưa xong}, `bang_gia` / `don_mua` / `yeu_cau_mua`
        = danh sách ĐVT các dòng (bảng giá NCC, đơn mua chưa về hết, yêu cầu mua chưa xong)."""
        from ..models.purchase import (
            DPR_CANCELLED, DPR_DONE, PR_CANCELLED, PR_RECEIVED, PR_REJECTED,
            DepartmentPurchaseRequest, DepartmentPurchaseRequestLine, PurchaseRequest,
            PurchaseRequestLine, SupplierItem,
        )
        from ..models.stock_lot import StockLot
        from ..models.stock_request import REQ_CANCELLED, REQ_DONE, REQ_REJECTED, StockRequest, StockRequestLine

        hid = int(hang_id)
        ton = {g or "": float(sl or 0) for g, sl in self.db.execute(
            select(StockLot.don_vi_goc, func.sum(StockLot.sl_con_lai))
            .where(StockLot.hang_loai == hang_loai, StockLot.hang_id == hid, StockLot.sl_con_lai > 0)
            .group_by(StockLot.don_vi_goc))}
        yck = {g or "": int(n) for g, n in self.db.execute(
            select(StockRequestLine.don_vi_goc, func.count(func.distinct(StockRequest.id)))
            .join(StockRequest, StockRequest.id == StockRequestLine.request_id)
            .where(StockRequestLine.hang_loai == hang_loai, StockRequestLine.hang_id == hid,
                   StockRequest.trang_thai.notin_((REQ_DONE, REQ_CANCELLED, REQ_REJECTED)))
            .group_by(StockRequestLine.don_vi_goc))}
        bang_gia = list(self.db.execute(
            select(SupplierItem.unit).where(SupplierItem.hang_loai == hang_loai,
                                            SupplierItem.hang_id == hid)).scalars())
        don_mua = list(self.db.execute(
            select(PurchaseRequestLine.unit)
            .join(PurchaseRequest, PurchaseRequest.id == PurchaseRequestLine.purchase_request_id)
            .where(PurchaseRequestLine.hang_loai == hang_loai, PurchaseRequestLine.hang_id == hid,
                   PurchaseRequest.status.notin_((PR_RECEIVED, PR_CANCELLED, PR_REJECTED)))).scalars())
        yeu_cau_mua = list(self.db.execute(
            select(DepartmentPurchaseRequestLine.unit)
            .join(DepartmentPurchaseRequest,
                  DepartmentPurchaseRequest.id == DepartmentPurchaseRequestLine.department_request_id)
            .where(DepartmentPurchaseRequestLine.hang_loai == hang_loai,
                   DepartmentPurchaseRequestLine.hang_id == hid,
                   DepartmentPurchaseRequest.status.notin_((DPR_DONE, DPR_CANCELLED)))).scalars())
        return {"ton": ton, "yeu_cau_kho": yck, "bang_gia": bang_gia, "don_mua": don_mua,
                "yeu_cau_mua": yeu_cau_mua}

    def ton_theo_goc_nhieu(self, hang_loai: str, hang_ids) -> dict[int, dict[str, float]]:
        """Tồn CỘNG MỌI KHO của nhiều mã, tách theo đơn vị gốc của lô: `{hang_id: {goc: sl}}` — MỘT
        truy vấn cho cả trang danh mục (cột Tồn của Hàng thương mại). Mã không còn lô nào thì vắng mặt."""
        from ..models.stock_lot import StockLot

        ids = sorted({int(i) for i in hang_ids if i})
        if not ids:
            return {}
        ra: dict[int, dict[str, float]] = {}
        for hid, goc, sl in self.db.execute(
                select(StockLot.hang_id, StockLot.don_vi_goc, func.sum(StockLot.sl_con_lai))
                .where(StockLot.hang_loai == hang_loai, StockLot.hang_id.in_(ids), StockLot.sl_con_lai > 0)
                .group_by(StockLot.hang_id, StockLot.don_vi_goc)):
            ra.setdefault(int(hid), {})[goc or ""] = float(sl or 0)
        return ra

    def gia_nhap_cuoi_nhieu(self, hang_loai: str, hang_ids) -> dict[int, dict[str, tuple]]:
        """Lô nhập MỚI NHẤT có giá của nhiều mã, mỗi đơn vị gốc một lô: `{hang_id: {goc: (ngày nhập,
        id lô, đơn giá)}}` — một truy vấn cho cả trang (cột Giá nhập gần nhất, 09/11/2026). Lô đã xuất
        hết vẫn tính: đây là giá mua lần cuối, không phải giá của hàng còn trong kho. Lô giá 0 (chưa
        nhập giá) bỏ qua, không thì một phiếu thiếu giá đè mất giá thật lần trước."""
        from ..models.stock_lot import StockLot

        ids = sorted({int(i) for i in hang_ids if i})
        if not ids:
            return {}
        thu_tu = func.row_number().over(
            partition_by=(StockLot.hang_id, StockLot.don_vi_goc),
            order_by=(StockLot.ngay_nhap.desc(), StockLot.id.desc()),
        ).label("thu_tu")
        con = (select(StockLot.hang_id, StockLot.don_vi_goc, StockLot.ngay_nhap, StockLot.id,
                      StockLot.don_gia_nhap, thu_tu)
               .where(StockLot.hang_loai == hang_loai, StockLot.hang_id.in_(ids), StockLot.don_gia_nhap > 0)
               .subquery())
        ra: dict[int, dict[str, tuple]] = {}
        for hid, goc, ngay, lo_id, gia in self.db.execute(
                select(con.c.hang_id, con.c.don_vi_goc, con.c.ngay_nhap, con.c.id, con.c.don_gia_nhap)
                .where(con.c.thu_tu == 1)):
            ra.setdefault(int(hid), {})[goc or ""] = (ngay, int(lo_id), float(gia or 0))
        return ra

    def ton_theo_kho(self, hang_loai: str, hang_id: int) -> list[tuple[int, str, str, str, float]]:
        """Tồn của MỘT mã tách theo kho và đơn vị gốc của lô: `[(kho_id, mã kho, tên kho, gốc, sl)]`,
        xếp theo mã kho (tab Tồn theo kho của Hàng thương mại). Kho không còn lô nào thì vắng."""
        from ..models.kho_hang import KhoHang
        from ..models.stock_lot import StockLot

        return [(int(k), m, t, g or "", float(sl or 0)) for k, m, t, g, sl in self.db.execute(
            select(KhoHang.id, KhoHang.ma, KhoHang.ten, StockLot.don_vi_goc, func.sum(StockLot.sl_con_lai))
            .join(KhoHang, KhoHang.id == StockLot.kho_id)
            .where(StockLot.hang_loai == hang_loai, StockLot.hang_id == int(hang_id), StockLot.sl_con_lai > 0)
            .group_by(KhoHang.id, KhoHang.ma, KhoHang.ten, StockLot.don_vi_goc)
            .order_by(KhoHang.ma))]

    def nguon_goc_thanh_pham(
        self, customer_ids, order_ids,
    ) -> tuple[dict[int, tuple[str, str]], dict[int, str]]:
        """`{customer_id: (mã, tên)}` + `{order_id: số đơn}` — mỗi bảng MỘT truy vấn cho cả trang.

        Soft-ref (không FK): khách/đơn đã mất thì đơn giản là vắng khỏi dict, nơi gọi để `None`.
        """
        kh_ids = sorted({int(i) for i in customer_ids if i})
        don_ids = sorted({int(i) for i in order_ids if i})
        khach = {
            r.id: (r.code, r.name)
            for r in self.db.execute(
                select(Customer.id, Customer.code, Customer.name).where(Customer.id.in_(kh_ids))
            )
        } if kh_ids else {}
        don = dict(
            self.db.execute(select(Order.id, Order.order_no).where(Order.id.in_(don_ids))).all()
        ) if don_ids else {}
        return khach, don

    def list(self, kind: str, **kw):
        """Danh sách một trang — `kw` là mọi bộ lọc của màn (ô tìm, đang dùng, kỳ, đơn vị giá…)."""
        return self._r(kind).list(**kw)

    def dem_theo_cot(self, kind: str, cot, **kw) -> list[dict]:
        return self._r(kind).dem_theo_cot(cot, **kw)

    def create(self, kind: str, data: dict):
        return self._r(kind).create(data)

    def update(self, obj, kind: str, data: dict):
        return self._r(kind).update(obj, data)

    def set_anh(self, obj, url: str | None):
        """Ghi RIÊNG `anh_url` (ảnh minh hoạ) — không đụng ma/tên nên không qua `update`/validate."""
        obj.anh_url = url
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def delete(self, obj) -> None:
        """Chỉ `flush()` — nơi gọi chốt bằng `chot_giao_dich()` sau khi đã ghi nhật ký."""
        self.db.delete(obj)
        self.db.flush()

    def chot_giao_dich(self) -> None:
        """Chốt giao dịch cho `VatLieuKhoService` — nó làm chủ giao dịch của ba danh mục này.

        Có mặt để service KHÔNG phải với tay vào `repo.db` mà commit (trước 15/08/2026
        `add_giay_version` gọi thẳng `self.repo.db.commit()`).
        """
        self.db.commit()

    # -- Phiên bản giá giấy (lịch sử) --
    def has_versions(self, giay_id: int) -> bool:
        return self.db.execute(
            select(GiayGiaVersion.id).where(GiayGiaVersion.giay_id == giay_id).limit(1)
        ).first() is not None

    def list_versions(self, giay_id: int):
        return list(self.db.execute(
            select(GiayGiaVersion).where(GiayGiaVersion.giay_id == giay_id)
            .order_by(GiayGiaVersion.version_no.desc())
        ).scalars())

    def create_version(self, giay_id: int, fields: dict, *, ngay_hieu_luc=None,
                       ghi_chu: str | None = None, created_by: int | None = None):
        # Bỏ cờ hiện hành ở các version cũ.
        for v in self.db.execute(
            select(GiayGiaVersion).where(
                GiayGiaVersion.giay_id == giay_id, GiayGiaVersion.is_current.is_(True))
        ).scalars():
            v.is_current = False
        next_no = (self.db.execute(
            select(func.max(GiayGiaVersion.version_no)).where(GiayGiaVersion.giay_id == giay_id)
        ).scalar() or 0) + 1
        obj = GiayGiaVersion(giay_id=giay_id, version_no=next_no, is_current=True,
                             ngay_hieu_luc=ngay_hieu_luc, ghi_chu=ghi_chu, created_by=created_by)
        for k in VERSION_SNAPSHOT:
            if k in fields and fields[k] is not None:
                setattr(obj, k, fields[k])
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj
