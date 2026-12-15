"""Danh mục Giấy & Vật tư — service CRUD (chủng loại giấy / giấy / vật tư in ấn).

Đây là DANH MỤC GỐC của mặt hàng: Kho và Nhà cung cấp đều trỏ về đây, không ai giữ sổ hàng riêng
nữa. Hai hệ quả nằm ở file này:

* **Đơn vị tính lấy từ `don_vi_do`**, không phải enum cứng — mỗi mặt hàng chọn một ĐƠN VỊ GỐC, và
  tồn kho cộng dồn theo đơn vị đó.
* **`tim_mat_hang` / `don_vi_cua_mat_hang`** là hai cửa duy nhất Kho + NCC dùng để chọn hàng và
  chọn đơn vị. Danh sách đơn vị TỰ THÍCH NGHI theo món (giấy có khổ → thấy tờ/ram; hoá chất không
  khổ → chỉ thấy kg/g/tấn) nhờ cạnh động bị loại khi thiếu biến.
"""
from __future__ import annotations

from decimal import Decimal

from ..models.vat_lieu_kho import HANG_LOAI, THO, VatTuInAn
from ..repositories.audit_repo import AuditLogRepository
from ..repositories.don_vi_do_repo import DonViDoRepository, nhan_don_vi
from ..repositories.purchase_repo import SupplierRepository
from ..repositories.vat_lieu_kho_repo import VERSION_SNAPSHOT, VatLieuKhoRepository
from . import nhat_ky_danh_muc as nk
from .kho_giay import (
    DON_VI_M2, DON_VI_TO_KHO, GIAY_DON_VI_BAT_BUOC, SONG_DON_VI_BAT_BUOC, GocMatHang, don_vi_khai,
    don_vi_khai_day_du, la_kho_to, la_ma_to_giay, to_tu_kg, to_tu_m2, ty_le_cua,
)
from .bien_cong_thuc import LOAI_GIAY, LOAI_QUY_DOI, LOAI_VAT_TU, ma_chip_hop_le, ma_tu_ten_chip
from .catalog_base import (
    CatalogDuplicate, CatalogError, CatalogNotFound, CatalogValidationError, ma_ban_sao,
)
from .quy_doi_service import canh_quy_cach, don_vi_dung_duoc, don_vi_map
from .thanh_phan_engine import kiem_cong_thuc

# Nhãn nhóm hiện trên picker — người chọn phải phân biệt được hai nguồn khi tên gần giống nhau.
# Tên khác `HANG_LOAI` (tuple mã hợp lệ, ở models) để không ai nhầm "danh sách mã" với "bảng nhãn".
# `thanh_pham` là MÀN danh mục thứ ba, KHÔNG phải `hang_loai` thứ ba — nó chung bảng
# `vat_tu_in_an` và với kho vẫn là "vat_tu" (xem `_mat_hang_row`, docs/prd-thanh-pham.md §3).
HANG_NHAN = {"khuon": "Khuôn", "giay": "Giấy", "vat_tu": "Vật tư khác", "thanh_pham": "Thành phẩm",
             "hang_thuong_mai": "Hàng thương mại"}

# Ô công thức của từng màn: (cột, NHÃN đúng như trên màn khai, loại ô để tra tập biến hợp lệ).
# Nhãn phải trùng chữ ở `rebuildCatalogConfigs.tsx` — câu lỗi hiện thẳng cho người đang gõ, gọi
# tên khác thì họ không biết đang nói ô nào.
_O_CONG_THUC: dict[str, tuple[tuple[str, str, str], ...]] = {
    "giay": (("cong_thuc_gia", "Công thức tính giá", LOAI_GIAY),),
    "vat_tu": (
        ("cong_thuc_gia", "Công thức tính giá", LOAI_VAT_TU),
        ("cong_thuc_dinh_muc", "Công thức định mức", LOAI_QUY_DOI),
    ),
}

_MAX_CHIP = 12


def _chuan_chips(chips_in: list) -> list[dict]:
    """Chuẩn hoá chip vào: giữ `ma` đã có, sinh `ma` cho dòng mới, chặn trùng/không hợp lệ."""
    if len(chips_in) > _MAX_CHIP:
        raise VatLieuKhoValidationError(f"Tối đa {_MAX_CHIP} chip cho một vật tư.")
    ra: list[dict] = []
    da_dung: set[str] = set()
    for c in chips_in:
        c = c if isinstance(c, dict) else c.model_dump()
        ten = (c.get("ten") or "").strip()
        if not ten:
            raise VatLieuKhoValidationError("Chip chưa có tên.")
        ma = (c.get("ma") or "").strip() or ma_tu_ten_chip(ten)
        if not ma_chip_hop_le(ma):
            raise VatLieuKhoValidationError(
                f"Chip '{ten}': mã biến '{ma}' trùng biến có sẵn của hệ thống hoặc không hợp lệ — đổi tên chip.")
        if ma in da_dung:
            raise VatLieuKhoValidationError(f"Hai chip cùng mã biến '{ma}' — đổi tên một trong hai.")
        da_dung.add(ma)
        ra.append({"ma": ma, "ten": ten, "don_vi": (c.get("don_vi") or "").strip() or None})
    return ra


class VatLieuKhoError(CatalogError):
    pass


class VatLieuKhoValidationError(VatLieuKhoError, CatalogValidationError):
    pass


class VatLieuKhoDuplicate(VatLieuKhoError, CatalogDuplicate):
    pass


class VatLieuKhoNotFound(VatLieuKhoError, CatalogNotFound):
    pass


def _chuan_ma_khai(ma) -> str:
    """Mã như người dùng khai, đã bỏ khoảng trắng đầu cuối (repo ghi hoa; lúc tra hoa thường không phân biệt)."""
    return str(ma or "").strip()


def _khoa_ma(ma) -> str:
    return _chuan_ma_khai(ma).upper()


def _f(v) -> float:
    return float(v) if isinstance(v, Decimal) else float(v or 0)


class VatLieuKhoService:
    def __init__(self, repo: VatLieuKhoRepository, don_vi_repo: DonViDoRepository,
                 audit: AuditLogRepository | None = None,
                 suppliers: SupplierRepository | None = None) -> None:
        self.repo = repo
        self.don_vi = don_vi_repo
        # `audit` để None được: engine tính giá dựng service này chỉ để ĐỌC danh mục, không ghi vết.
        self.audit = audit
        self.suppliers = suppliers

    # --- đơn vị tính ---------------------------------------------------------
    def _kiem_don_vi(self, ma, nhan: str, *, dang_co=None) -> None:
        """Đơn vị phải có trong danh mục `don_vi_do`. Để TRỐNG là hợp lệ ("chưa chọn").

        Không nhận đơn vị gõ tự do: mã lạ thì mọi quy đổi về sau đều tắt lặng lẽ (đồ thị không có
        nút đó), tồn kho và giá cứ thế lệch mà không ai thấy lỗi ở đâu.

        `dang_co` = đơn vị vốn đã nằm trên bản ghi. Chặn GÁN MỚI đơn vị đã ngừng dùng, nhưng KHÔNG
        chặn khi người ta giữ nguyên nó — nếu không thì sửa mỗi cái tên của một loại giấy cũ cũng
        bị chặn chỉ vì đơn vị của nó đã ngừng từ lâu (luật đã chốt cho lương 27/07).
        """
        ma = (ma or "").strip().lower()
        if not ma or ma == (dang_co or "").strip().lower():
            return
        if ma in {d.ma.strip().lower() for d in self.don_vi.all_active()}:
            return
        # Có trong danh mục nhưng đã ngừng — nói đúng bệnh, đừng bảo "không có" làm người ta đi
        # khai lại một mã đang tồn tại rồi ăn lỗi trùng mã.
        if ma in {d.ma.strip().lower() for d in self.don_vi.all_rows()}:
            raise VatLieuKhoValidationError(
                f"{nhan} “{ma}” đã ngừng dùng — chọn đơn vị khác, hoặc bật lại ở Đơn vị & quy đổi."
            )
        raise VatLieuKhoValidationError(
            f"{nhan} “{ma}” không có trong danh mục Đơn vị & quy đổi — khai ở đó trước."
        )

    def _don_vi_ve_ma(self, data: dict) -> None:
        """Người gõ TÊN ("cái") thì hiểu, nhưng LƯU MÃ ("cai") — sửa `data` tại chỗ.

        Cột `don_vi_gia` giữ MÃ; ô trên màn là ô tìm-chọn danh mục nên nó luôn gửi mã. Đường vào
        bằng chữ là Excel nhập danh mục và các đường máy khai hộ — ở đó người ta gõ cái tên họ đọc
        thấy. Không quy về mã thì mở dòng ra là ô báo đỏ "không có trong danh mục" trong khi đơn vị
        ĐANG NẰM trong danh mục, chỉ dưới một cái mã khác.

        Chỉ đổi khi tên khớp CHÍNH XÁC và DUY NHẤT một đơn vị (`ma_theo_ten` tự bỏ tên trùng).
        Không khớp thì để nguyên cho `_kiem_don_vi` báo lỗi đúng chữ người dùng vừa gõ.
        """
        v = (data.get("don_vi_gia") or "").strip()
        if not v:
            return
        if v.lower() in {(d.ma or "").strip().lower() for d in self.don_vi.all_rows()}:
            return
        ma = self.don_vi.ma_theo_ten().get(v.lower())
        if ma:
            data["don_vi_gia"] = ma

    def _validate(self, kind: str, data: dict, *, obj=None) -> None:
        if not (data.get("ma") or "").strip():
            raise VatLieuKhoValidationError("Mã không được trống.")
        if not (data.get("ten") or "").strip():
            raise VatLieuKhoValidationError("Tên không được trống.")
        self._don_vi_ve_ma(data)
        # `thanh_pham` KHÔNG có cổng Khách hàng (21/08/2026): ô đó đã bỏ vì thành phẩm là một CÁI
        # TÊN dùng lại, không thuộc về ai. Công tắc màn nay là `la_thanh_pham`, do lớp
        # `MotDanhMucVatLieu` đặt lúc tạo — người dùng không khai. Đơn vị thì CÓ cổng, xem nhánh
        # `elif` bên dưới.
        if kind == "giay":
            if data.get("gsm") not in (None, "") and _f(data.get("gsm")) <= 0:
                raise VatLieuKhoValidationError("Định lượng phải lớn hơn 0.")
            self._chot_don_vi_giay(data, obj)
            self._kiem_don_vi(data.get("don_vi_gia"), "Đơn vị tính",
                              dang_co=getattr(obj, "don_vi_gia", None))
            if data.get("tho") not in (None, "") and data["tho"] not in THO:
                raise VatLieuKhoValidationError("Thớ không hợp lệ.")
        elif kind in ("vat_tu", "thanh_pham", "hang_thuong_mai"):
            # `thanh_pham` VÀO CHUNG nhánh này từ 08/09/2026: cùng bảng, cùng cột, cùng người đọc
            # (kho tra đơn vị bằng mã lúc nhập kho thành phẩm). Trước đây màn này không có cổng nào
            # cho đơn vị nên nhận cả chuỗi lạ, và đó là nửa sau của lỗi "cái · không có trong danh
            # mục" — nửa đầu là `thanh_pham_khai_bao` chép thẳng ĐVT của dòng đơn sang.
            self._kiem_don_vi(data.get("don_vi_gia"), "Đơn vị tính",
                              dang_co=getattr(obj, "don_vi_gia", None))
        if kind in ("giay", "vat_tu", "hang_thuong_mai"):
            self._kiem_don_vi_them(kind, data, obj)
        else:
            data.pop("don_vi_them", None)   # Thành phẩm một đơn vị (spec 2026-10-10 §4)
            data.pop("ty_le_them", None)
        if kind == "hang_thuong_mai":
            self._kiem_gia_ban_theo_dvt(data, obj)
        else:
            data.pop("gia_ban_theo_dvt", None)
        self._kiem_chip_va_cong_thuc(kind, data, obj)

    @staticmethod
    def _kiem_gia_ban_theo_dvt(data: dict, obj=None) -> None:
        """Giá bán hàng thương mại: mỗi ĐVT đã khai của mặt hàng một giá nguyên đồng ≥ 0. Bỏ giá của
        ĐVT không còn khai; ĐVT chưa gõ giá thì không có khoá (để trống, người bán gõ ở dòng đơn)."""
        if "gia_ban_theo_dvt" not in data:
            return
        dvt = {(data.get("don_vi_gia") if "don_vi_gia" in data else getattr(obj, "don_vi_gia", None)) or ""}
        them = data["don_vi_them"] if "don_vi_them" in data else getattr(obj, "don_vi_them", None)
        dvt |= {u for u in (them or [])}
        dvt = {(u or "").strip().lower() for u in dvt if u}
        ra: dict[str, int] = {}
        for k, v in (data.get("gia_ban_theo_dvt") or {}).items():
            k = (k or "").strip().lower()
            if not k or k not in dvt or v in (None, ""):
                continue
            try:
                so = int(round(float(v)))
            except (TypeError, ValueError):
                raise VatLieuKhoValidationError("Giá bán phải là số.") from None
            if so < 0:
                raise VatLieuKhoValidationError("Giá bán không được âm.")
            ra[k] = so
        data["gia_ban_theo_dvt"] = ra or None

    def _kiem_don_vi_them(self, kind: str, data: dict, obj=None) -> None:
        """Danh sách đơn vị khai (spec 2026-10-10-mat-hang-nhieu-don-vi-tinh §2 và 2026-12-15-quy-doi-don-vi-
        kieu-misa §2): chuẩn hoá `don_vi_them` về MÃ, bỏ trùng với ĐVT chính; chặn đơn vị đã đổi được qua cặp
        chung (một cặp đơn vị chỉ có một con số); kiểm `ty_le_them`; chặn BỎ đơn vị (kể cả đổi ĐVT chính) còn
        tồn kho / chứng từ chưa xong / dòng bảng giá NCC."""
        co = {(d.ma or "").strip().lower() for d in self.don_vi.all_rows()}
        theo_ten: dict | None = None

        def ma_cua(u) -> str:
            nonlocal theo_ten
            m = (u or "").strip().lower()
            if m and m not in co:
                theo_ten = theo_ten if theo_ten is not None else self.don_vi.ma_theo_ten()
                m = (theo_ten.get(m) or m).strip().lower()
            return m

        if "don_vi_them" in data:
            them = [m for m in (ma_cua(u) for u in data["don_vi_them"] or []) if m]
            cu = {(x or "").strip().lower() for x in (getattr(obj, "don_vi_them", None) or [])}
            for m in them:
                self._kiem_don_vi(m, "Đơn vị thêm", dang_co=m if m in cu else None)
            data["don_vi_them"] = them
        chinh = data["don_vi_gia"] if "don_vi_gia" in data else getattr(obj, "don_vi_gia", None)
        them = data["don_vi_them"] if "don_vi_them" in data else getattr(obj, "don_vi_them", None)
        if them and not (chinh or "").strip():
            raise VatLieuKhoValidationError("Chọn ĐVT chính trước khi thêm đơn vị.")
        khai = don_vi_khai_day_du(_Khai(chinh, them))
        if "don_vi_them" in data:
            data["don_vi_them"] = khai[1:]
        gm = self.goc_mat_hang()
        ten = self.don_vi.ten_theo_ma()
        for i, b in enumerate(khai):
            for a in khai[:i]:
                if gm.cung_nhom(a, b):
                    raise VatLieuKhoValidationError(
                        f"“{nhan_don_vi(ten, b)}” đã đổi được sang “{nhan_don_vi(ten, a)}” ở danh mục "
                        "Đơn vị và quy đổi, không khai ở đây.")
        ty_cu = ty_le_cua(obj)
        if kind == "vat_tu":
            ty_moi = self._chuan_ty_le(data, khai[1:], ma_cua, ten, ty_cu)
        else:
            # Giấy: tờ và kg đổi theo khổ + định lượng (luật 24/10), không có tỷ lệ. Hàng thương mại chưa dùng.
            data.pop("ty_le_them", None)
            ty_moi = {}
        if obj is None:
            return
        cu_khai = don_vi_khai_day_du(obj)
        dung = None
        if kind == "vat_tu":
            for u in ty_moi:
                if u in ty_cu:
                    continue
                dung = dung or self.repo.noi_dung_don_vi("vat_tu", obj.id)
                if dung["ton"].get(u, 0) > 0:
                    n = nhan_don_vi(ten, u)
                    raise VatLieuKhoValidationError(
                        f"Còn {_so(dung['ton'][u])} {n} tồn đếm riêng theo {n}, xuất hết trước khi khai tỷ lệ.")
        bo = [u for u in cu_khai if u not in khai]
        if bo:
            # Hàng thương mại nằm chung bảng Vật tư khác, kho ghi lô của nó dưới `hang_loai="vat_tu"`.
            dung = dung or self.repo.noi_dung_don_vi("vat_tu" if kind == "hang_thuong_mai" else kind, obj.id)
            for u in bo:
                con: list[str] = []
                if dung["ton"].get(u, 0) > 0:
                    con.append(f"còn {_so(dung['ton'][u])} {nhan_don_vi(ten, u)} tồn kho")
                if dung["yeu_cau_kho"].get(u):
                    con.append(f"{dung['yeu_cau_kho'][u]} yêu cầu kho chưa xong")
                for khoa, nhan in (("don_mua", "dòng đơn mua chưa về hết"),
                                   ("yeu_cau_mua", "dòng yêu cầu mua chưa xong"),
                                   ("bang_gia", "dòng bảng giá nhà cung cấp")):
                    n = sum(1 for x in dung[khoa] if gm.goc(x, cu_khai) == u)
                    if n:
                        con.append(f"{n} {nhan}")
                if con:
                    ke = con[0] if len(con) == 1 else ", ".join(con[:-1]) + " và " + con[-1]
                    raise VatLieuKhoValidationError(
                        f"Chưa bỏ được đơn vị “{nhan_don_vi(ten, u)}”: {ke}.")
        # Luật 15: đổi ĐVT chính khi bảng còn tỷ lệ. Máy không tự quy tỷ lệ sang ĐVT mới.
        chinh_cu = (getattr(obj, "don_vi_gia", None) or "").strip().lower()
        if (kind == "vat_tu" and chinh_cu and (chinh or "").strip().lower() != chinh_cu
                and ty_cu and ty_moi == ty_cu):
            raise VatLieuKhoValidationError(
                f"Tỷ lệ đang tính theo {nhan_don_vi(ten, chinh_cu)}, xoá hoặc khai lại các dòng Đơn vị "
                "chuyển đổi trước khi đổi ĐVT chính.")

    @staticmethod
    def _chuan_ty_le(data: dict, them: list[str], ma_cua, ten: dict, cu: dict[str, float]) -> dict[str, float]:
        """Chuẩn hoá `ty_le_them` của Vật tư khác (spec 2026-12-15 §2 luật 1): khoá về MÃ, số > 0 làm tròn
        6 chữ số, khoá phải có trong `don_vi_them`. Gửi `ty_le_them` thì thay trọn bảng; không gửi mà
        `don_vi_them` đổi thì chỉ bỏ khoá của đơn vị vừa bị bỏ. Ghi kết quả (hay None khi rỗng) vào `data`
        khi có gì để ghi; trả bảng hiệu lực."""
        if "ty_le_them" in data:
            ra: dict[str, float] = {}
            for k, v in (data["ty_le_them"] or {}).items():
                m = ma_cua(k)
                if not m:
                    continue
                if v in (None, ""):
                    continue
                try:
                    so = float(str(v).strip().replace(",", ".")) if isinstance(v, str) else float(v)
                except (TypeError, ValueError):
                    so = 0.0
                if not (so > 0) or so == float("inf"):
                    raise VatLieuKhoValidationError(
                        f"Tỷ lệ của “{nhan_don_vi(ten, m)}” phải là số lớn hơn 0.")
                if m not in them:
                    raise VatLieuKhoValidationError(
                        f"“{nhan_don_vi(ten, m)}” chưa có trong bảng Đơn vị chuyển đổi, thêm dòng đơn vị trước.")
                ra[m] = round(so, 6)
            data["ty_le_them"] = ra or None
            return ra
        if "don_vi_them" in data:
            ra = {k: v for k, v in cu.items() if k in them}
            if ra != cu:
                data["ty_le_them"] = ra or None
            return ra
        return dict(cu)

    # -- đơn vị thêm tự có khi MUA (spec 2026-12-12-quy-doi-don-vi-mua-hang §1) ------------------
    @staticmethod
    def _la_vat_tu_khac(obj) -> bool:
        return (isinstance(obj, VatTuInAn) and not getattr(obj, "la_thanh_pham", False)
                and not getattr(obj, "la_hang_thuong_mai", False))

    def dong_bang(self, obj, dvt, gm=None) -> str | None:
        """Mã dòng của bảng Đơn vị chuyển đổi mà `dvt` (mã hay tên, hay đơn vị đổi được sang nó qua cặp
        chung) thuộc về; không phải dòng bảng ⇒ None. Dòng không bao giờ cùng nhóm với ĐVT chính."""
        if not self._la_vat_tu_khac(obj):
            return None
        gm = gm or self.goc_mat_hang()
        m = gm.ma_cua((dvt or "").strip().lower())
        chinh = (obj.don_vi_gia or "").strip().lower()
        if not m or not chinh or m == chinh or m in gm.ho(chinh):
            return None
        for u in obj.don_vi_them or []:
            u = (u or "").strip().lower()
            if u and (m == u or m in gm.ho(u)) and not gm.cung_nhom(u, chinh):
                return u
        return None

    def la_don_vi_mat_hang(self, obj, dvt, gm=None) -> bool:
        """`dvt` là dòng của bảng Đơn vị chuyển đổi của vật tư khác (có hay chưa có tỷ lệ), không cùng nhóm
        quy đổi chung với ĐVT chính."""
        return self.dong_bang(obj, dvt, gm) is not None

    def can_ty_le(self, obj, dvt, gm=None) -> bool:
        """Dòng mua `dvt` của `obj` cần tỷ lệ gõ trên dòng đơn: nó là dòng của bảng mặt hàng mà danh mục CHƯA
        khai tỷ lệ (thùng chưa biết bao nhiêu cuộn). Đơn vị đã có tỷ lệ, đơn vị đổi được qua cặp chung
        (kg, tấn), đơn vị chưa khai: không (hai loại cuối do nơi gọi chặn hay quy qua cặp chung)."""
        u = self.dong_bang(obj, dvt, gm)
        return u is not None and u not in ty_le_cua(obj)

    def don_vi_kho_cho_mua(self, hang_loai: str, hang_id: int, dvt, *, obj=None, gm=None) -> str | None:
        """ĐVT chính (nơi kho ghi số) khi dòng mua `dvt` là dòng của bảng Đơn vị chuyển đổi (thùng của keo tính
        kg, có hay chưa có tỷ lệ), ngược lại None: dòng đó nhập kho theo đơn vị của nó hay đổi qua cặp chung."""
        if hang_loai != "vat_tu":
            return None
        obj = obj if obj is not None else self.get(hang_loai, hang_id)
        if not self.la_don_vi_mat_hang(obj, dvt, gm):
            return None
        khai = don_vi_khai(obj)
        return khai[0] if khai else None

    def don_vi_la_chua_khai(self, obj, dvt, gm=None) -> bool:
        """Dòng đơn vị `dvt` của vật tư khác KHÔNG nằm trong nhóm nào đã khai (không phải ĐVT chính, đơn vị cùng
        nhóm qua cặp chung, hay dòng của bảng Đơn vị chuyển đổi)."""
        if not self._la_vat_tu_khac(obj):
            return False
        m = (dvt or "").strip().lower()
        khai = don_vi_khai(obj)
        if not m or not khai:
            return False
        gm = gm or self.goc_mat_hang()
        return gm.goc(m, khai) is None and self.dong_bang(obj, m, gm) is None

    def ty_le_danh_muc(self, obj, dvt, gm=None) -> float | None:
        """Tỷ lệ danh mục của dòng bảng mà `dvt` thuộc về (1 thùng = ? ĐVT chính); chưa khai hay không phải dòng
        bảng thì None."""
        u = self.dong_bang(obj, dvt, gm)
        return None if u is None else ty_le_cua(obj).get(u)

    def them_don_vi_chuyen_doi(self, hang_loai: str, hang_id: int, don_vi, ty_le, *, actor=None) -> dict:
        """Thêm (hay điền tỷ lệ cho) một dòng của bảng Đơn vị chuyển đổi NGAY TỪ ĐƠN MUA (spec 2026-12-15 §2 luật
        5, §6): ghi thẳng danh mục Vật tư khác, qua đúng `_kiem_don_vi_them` như sửa ở danh mục, ghi nhật ký
        danh mục, chốt riêng. Đơn vị đã có tỷ lệ ⇒ 409, sửa ở danh mục. Trả `don_vi_cua_mat_hang` để ô ĐVT nạp
        lại danh sách. Chỉ Vật tư khác; Giấy chờ chủ dự án chốt (spec §11)."""
        if hang_loai != "vat_tu":
            raise VatLieuKhoValidationError(
                "Thêm đơn vị chuyển đổi ở đơn mua chỉ dùng cho Vật tư khác. Giấy chỉ có tờ và kg.")
        obj = self.repo.get("vat_tu", hang_id)
        if obj is None or not self._la_vat_tu_khac(obj):
            raise VatLieuKhoNotFound("Không tìm thấy vật tư.")
        m = (don_vi or "").strip().lower()
        if not m:
            raise VatLieuKhoValidationError("Chọn đơn vị cần thêm.")
        if m not in {(d.ma or "").strip().lower() for d in self.don_vi.all_rows()}:
            m = (self.don_vi.ma_theo_ten().get(m) or m).strip().lower()
        ten = self.don_vi.ten_theo_ma()
        cu = ty_le_cua(obj)
        if m in cu:
            raise VatLieuKhoDuplicate(
                f"“{nhan_don_vi(ten, m)}” đã có tỷ lệ {_so(cu[m])}, sửa ở danh mục Vật tư khác.")
        them = list(obj.don_vi_them or [])
        if m not in [(u or "").strip().lower() for u in them]:
            them.append(m)
        data = {"don_vi_them": them, "ty_le_them": {**cu, m: ty_le}}
        self._kiem_don_vi_them("vat_tu", data, obj)
        truoc = nk.anh_chup(obj)
        obj = self.repo.update(obj, "vat_tu", data)
        actor_id = actor if isinstance(actor, int) or actor is None else getattr(actor, "id", None)
        nk.ghi_sua(self.audit, actor_id=actor_id, loai="vat_tu", obj=obj, truoc=truoc, commit=False)
        self.repo.chot_giao_dich()
        return self.don_vi_cua_mat_hang("vat_tu", hang_id)

    def _chot_don_vi_giay(self, data: dict, obj=None) -> None:
        """Giấy có ĐÚNG hai đơn vị kg và tờ (chốt 24/10/2026) — không thêm, không bỏ. Bước nhận tờ xin
        kho bằng tờ, bước ra kg xin bằng kg (18/10/2026); ram / tấn vẫn nhập được vì nằm trong nhóm quy
        đổi của tờ / kg, chỉ không được khai thành đơn vị riêng của mã. Người dùng chỉ chọn ĐVT CHÍNH
        (đơn giá tính theo kg hay theo tờ, mặc định kg); đơn vị còn lại máy chủ tự điền vào
        `don_vi_them`. Gửi đơn vị nào khác ⇒ báo lỗi, không lặng lẽ đổi: đơn giá gõ theo ram mà bị đổi
        sang kg là sai tiền. Danh mục Đơn vị chưa có kg / tờ (DB trắng) thì bỏ qua, không tự tạo."""
        if data.get("ty_le_them"):
            raise VatLieuKhoValidationError(
                "Giấy chỉ có hai đơn vị tờ và kg, đổi theo khổ và định lượng của từng dòng, không khai tỷ lệ.")
        # Sóng (12/11/2026) dùng m² + tờ, ĐVT chính m²: đơn giá sóng là giá một mét vuông.
        song = (data.get("loai") or getattr(obj, "loai", None)) == "song"
        bo, mac_dinh, nhan = ((SONG_DON_VI_BAT_BUOC, DON_VI_M2, "Sóng") if song
                              else (GIAY_DON_VI_BAT_BUOC, "kg", "Giấy"))
        co = {(d.ma or "").strip().lower() for d in self.don_vi.all_rows()}
        hai = [u for u in bo if u in co]
        if not hai:
            return
        theo_ten = self.don_vi.ma_theo_ten()

        def ma(u) -> str:
            m = (u or "").strip().lower()
            return m if m in co else (theo_ten.get(m) or m).strip().lower()

        ten = self.don_vi.ten_theo_ma()
        ds = " và ".join(nhan_don_vi(ten, u) for u in bo)
        gui = bool(data.get("don_vi_gia"))
        chinh = ma(data["don_vi_gia"] if "don_vi_gia" in data else getattr(obj, "don_vi_gia", None))
        if chinh and chinh not in hai:
            if gui:
                raise VatLieuKhoValidationError(
                    f"{nhan} chỉ có hai đơn vị {ds} — ĐVT chính chọn một trong hai, "
                    f"không dùng “{nhan_don_vi(ten, chinh)}”.")
            # Đơn vị cũ của mã thuộc loại kia (vừa đổi Giấy ↔ Sóng): chọn lại theo loại mới.
            chinh = ""
        for u in data.get("don_vi_them") or []:
            if ma(u) and ma(u) not in hai:
                raise VatLieuKhoValidationError(
                    f"{nhan} chỉ có hai đơn vị {ds} — không thêm “{nhan_don_vi(ten, ma(u))}”.")
        chinh = chinh or (mac_dinh if mac_dinh in hai else hai[0])
        data["don_vi_gia"] = chinh
        data["don_vi_them"] = [u for u in hai if u != chinh]

    def _kiem_chip_va_cong_thuc(self, kind: str, data: dict, obj=None) -> None:
        """Vật tư: chuẩn hoá chip rồi kiểm công thức với tập biến = hệ thống ∪ chip của chính vật tư.
        Đổi bộ chip thì soi lại cả công thức ĐANG LƯU — xoá chip mà công thức còn dùng thì bị chặn."""
        if kind != "vat_tu":
            return self._kiem_cong_thuc(kind, data)
        if "chips" in data:
            data["chips"] = _chuan_chips(list(data["chips"] or []))
            self._kiem_don_vi_chip(data["chips"], obj)
            ma = [c["ma"] for c in data["chips"]]
        else:
            ma = [c.ma for c in (obj.chips if obj is not None else [])]
        kiem = dict(data)
        if obj is not None and "chips" in data:
            for cot, _nhan, _loai in _O_CONG_THUC["vat_tu"]:
                kiem.setdefault(cot, getattr(obj, cot, None))
        self._kiem_cong_thuc(kind, kiem, ma)

    def _kiem_don_vi_chip(self, chips: list[dict], obj=None) -> None:
        """Đơn vị của chip phải CHỌN từ danh mục Đơn vị & quy đổi (lưu MÃ), không gõ tự do.

        Chip cũ đã gõ tay ("mm") mà giữ NGUYÊN đơn vị thì cho qua (`dang_co`) — sửa mỗi cái tên chip
        không bị chặn vì đơn vị cũ; chỉ đổi/thêm đơn vị mới thì mới bị soi.
        """
        dang_co = {c.ma: (c.don_vi or "") for c in (obj.chips if obj is not None else [])}
        theo_ten = None
        ma_co: set[str] | None = None       # đọc danh mục đơn vị MỘT lần cho cả vòng chip
        for c in chips:
            dv = (c.get("don_vi") or "").strip()
            if not dv:
                c["don_vi"] = None
                continue
            if dv.lower() != dang_co.get(c["ma"], "").strip().lower():
                if ma_co is None:
                    ma_co = {(d.ma or "").strip().lower() for d in self.don_vi.all_rows()}
                if dv.lower() not in ma_co:
                    theo_ten = theo_ten if theo_ten is not None else self.don_vi.ma_theo_ten()
                    dv = theo_ten.get(dv.lower(), dv)
            c["don_vi"] = dv
            self._kiem_don_vi(dv, f"Đơn vị của chip “{c['ten']}”", dang_co=dang_co.get(c["ma"]))

    @staticmethod
    def _kiem_cong_thuc(kind: str, data: dict, chips_ma=()) -> None:
        """Công thức phải CHẠY ĐƯỢC mới cho lưu — xem `thanh_phan_engine.kiem_cong_thuc`.

        Chỉ soi ô CÓ MẶT trong `data`: sửa một phần (đổi mỗi cái tên) thì không đụng tới ô công
        thức, và cũng không bị nó chặn. Đổi lại, dòng nào đang mang câu hỏng từ trước thì lần sửa
        NÀO gửi lại ô đó cũng bị chặn cho tới khi sửa câu — đó là ý muốn, không phải tác dụng phụ.
        """
        for cot, nhan_o, loai in _O_CONG_THUC.get(kind, ()):
            if cot not in data:
                continue
            try:
                kiem_cong_thuc(data.get(cot), nhan=nhan_o, loai=loai, bien_them=chips_ma)
            except ValueError as e:
                raise VatLieuKhoValidationError(str(e)) from e

    def get(self, kind: str, item_id: int):
        obj = self.repo.get(kind, item_id)
        if obj is None:
            raise VatLieuKhoNotFound("Không tìm thấy mặt hàng.")
        return obj

    def list(self, kind: str, **kw):
        return self.repo.list(kind, **kw)

    def dem_theo_cot(self, kind: str, cot, **kw) -> list[dict]:
        """Giá trị + số dòng theo một cột của một danh mục — số trên thanh lọc."""
        return self.repo.dem_theo_cot(kind, cot, **kw)

    def create(self, kind: str, data: dict, actor_id: int | None = None):
        obj = self.tao_chua_chot(kind, data, actor_id=actor_id)
        # Repo chỉ `flush()`; chốt Ở ĐÂY để bản ghi và dòng nhật ký đi chung một giao dịch —
        # cùng luật với 7 danh mục dùng `services/catalog_base.CatalogService`.
        self.repo.chot_giao_dich()
        return obj

    def tao_chua_chot(self, kind: str, data: dict, *, actor_id: int | None = None, audit=None):
        """Tạo một mã đúng luật của `create` nhưng KHÔNG chốt giao dịch — cho nơi gọi đang gom nhiều
        việc vào một giao dịch (nhập tồn kho tự tạo mã mới, 01/12/2026: xem trước chạy thật rồi
        rollback, mã mới phải rollback theo). `audit` ghi nhật ký với `commit=False`; vắng thì dùng
        `self.audit` (đường `create`, chốt ngay sau đó)."""
        self._chan_tao_tay(kind)
        self._validate(kind, data)
        self._chan_ma_trung(data["ma"])
        obj = self.repo.create(kind, data)
        if audit is not None:
            audit.create(actor_user_id=actor_id, action=nk.ACTION_TAO, target=f"{kind}:{obj.id}",
                         detail=str(obj.ten or obj.ma), commit=False)
        else:
            nk.ghi_tao(self.audit, actor_id=actor_id, loai=kind, obj=obj)
        return obj

    def update(self, kind: str, item_id: int, data: dict, actor_id: int | None = None):
        obj = self.get(kind, item_id)
        self._validate(kind, data, obj=obj)   # `obj` để giữ được đơn vị vốn có, xem `_kiem_don_vi`
        # Chỉ kiểm khi mã THẬT SỰ đổi (so không phân biệt hoa thường): sửa tên / giá của một dòng mà
        # dữ liệu cũ đang trùng mã không bị chặn oan bởi chính cái trùng đó.
        if _khoa_ma(data["ma"]) != _khoa_ma(obj.ma):
            self._chan_ma_trung(data["ma"], bo_qua=obj)
        truoc = nk.anh_chup(obj)          # chụp TRƯỚC khi repo ghi đè lên chính object này
        obj = self.repo.update(obj, kind, data)
        nk.ghi_sua(self.audit, actor_id=actor_id, loai=kind, obj=obj, truoc=truoc)
        self.repo.chot_giao_dich()
        return obj

    def dat_active(self, kind: str, item_id: int, active: bool, actor_id: int | None = None):
        """BẬT / NGỪNG dùng — đổi ĐÚNG cờ `active`, không chạy `_validate`. Xem bản chú thích đầy
        đủ ở `services/catalog_base.CatalogService.dat_active` (ba danh mục này không kế thừa nền
        vì mọi phương thức của chúng nhận thêm `kind`)."""
        obj = self.get(kind, item_id)
        truoc = nk.anh_chup(obj)
        obj = self.repo.update(obj, kind, {"active": bool(active)})
        nk.ghi_sua(self.audit, actor_id=actor_id, loai=kind, obj=obj, truoc=truoc)
        self.repo.chot_giao_dich()
        return obj

    def cau_ma_trung(self, ma, *, bo_qua=None) -> str | None:
        """Câu báo mã đã có ở Giấy / Vật tư khác / Thành phẩm / Hàng thương mại nào; None = mã trống.

        Không phân biệt hoa thường, bỏ khoảng trắng đầu cuối, tra chéo hai bảng (xem
        `VatLieuKhoRepository.tim_ma_moi_noi`). `bo_qua` = chính dòng đang sửa."""
        for loai, dong in self.repo.tim_ma_moi_noi(_chuan_ma_khai(ma)):
            if bo_qua is not None and type(dong) is type(bo_qua) and dong.id == bo_qua.id:
                continue
            ten = (getattr(dong, "ten", None) or "").strip()
            return (f"Mã “{_chuan_ma_khai(ma)}” đang là mã của {HANG_NHAN[loai]}"
                    f"{f' “{ten}”' if ten else ''} — đổi sang mã khác.")
        return None

    def _chan_ma_trung(self, ma, *, bo_qua=None) -> None:
        cau = self.cau_ma_trung(ma, bo_qua=bo_qua)
        if cau:
            raise VatLieuKhoDuplicate(cau)

    def kiem_ma(self, kind: str, ma, item_id: int | None = None) -> str | None:
        """Hỏi trước (lúc gõ ô Mã) xem mã có trùng không; `item_id` = dòng đang sửa, được bỏ qua."""
        bo_qua = self.get(kind, item_id) if item_id else None
        return self.cau_ma_trung(ma, bo_qua=bo_qua)

    @staticmethod
    def _chan_tao_tay(kind: str) -> None:
        """Thành phẩm KHÔNG KHAI TAY được — chủ dự án 18/09/2026: "bỏ nút thêm thành phẩm đi".

        Dòng ở đây chỉ do chốt đơn / giao hàng sinh ra (`thanh_pham_khai_bao`, ghi thẳng repo nên
        không đi qua cửa này). Chặn ở MÁY CHỦ chứ không chỉ giấu nút: nhập Excel một mã chưa có
        cũng gọi `create` — dòng đó báo lỗi, các dòng sửa mã đã có vẫn chạy.

        Lịch sử: bản đầu chặn, 19/08/2026 nới cho Bán hàng khai trước món khách sắp đặt, nay chặn lại.
        """
        if kind == "thanh_pham":
            raise VatLieuKhoValidationError(
                "Không khai tay thành phẩm được — thành phẩm tự sinh khi chốt đơn hàng; "
                "ở đây chỉ sửa được dòng đã có."
            )

    @staticmethod
    def _chan_go_tay(kind: str, viec: str) -> None:
        """Thành phẩm KHÔNG XOÁ được — dòng này có thể đang có lô tồn, xoá là làm mồ côi (PRD L7).

        Ngừng dùng thì tắt `active`, đảo lại được. Xoá thì không. Tạo tay: xem `_chan_tao_tay`.
        """
        if kind == "thanh_pham":
            raise VatLieuKhoValidationError(
                f"Không {viec} thành phẩm được — nó có thể đang có tồn kho hoặc phiếu đã ghi sổ. "
                "Muốn ngừng dùng thì tắt ô Đang dùng."
            )

    def delete(self, kind: str, item_id: int, actor_id: int | None = None) -> None:
        self._chan_go_tay(kind, "xoá")
        obj = self.get(kind, item_id)
        nk.ghi_xoa(self.audit, actor_id=actor_id, loai=kind, obj=obj)
        self.repo.delete(obj)
        self.repo.chot_giao_dich()

    def clone(self, kind: str, item_id: int, actor_id: int | None = None):
        """Nhân bản một dòng: copy mọi cột nghiệp vụ, đổi mã + tên để không trùng bản gốc."""
        goc = self.get(kind, item_id)
        data = nk.anh_chup(goc)
        if kind == "vat_tu":
            data["chips"] = [{"ma": c.ma, "ten": c.ten, "don_vi": c.don_vi} for c in goc.chips]
        ma_goc = data.get("ma") or ""
        data["ten"] = f"{data.get('ten', '')} (bản sao)"
        data["ma"] = ma_ban_sao(lambda ma: self.repo.tim_ma_moi_noi(ma) or None, ma_goc)
        return self.create(kind, data, actor_id)

    def set_anh(self, kind: str, item_id: int, url: str | None):
        """Gắn/gỡ ẢNH minh hoạ cho mặt hàng GỐC (chỉ giấy / vật tư khác — chủng loại không có ảnh).

        `url` = đường `/api/files/…` đã lưu file, hoặc None để gỡ. Trả về object đã cập nhật; caller
        (router) tự xoá file cũ trên storage. Không ghi nhật ký danh mục — ảnh không phải trường giá.
        """
        if kind not in ("giay", "vat_tu", "hang_thuong_mai"):
            raise VatLieuKhoValidationError("Loại mặt hàng không nhận ảnh.")
        obj = self.get(kind, item_id)
        return self.repo.set_anh(obj, url)

    def gan_ten_don_vi(self, items) -> None:
        """Điền TÊN đơn vị cho cả trang bằng MỘT truy vấn.

        Bảng chỉ có mã (`kem`, `to`) mà mã không phải lúc nào cũng đọc được — `kem` là "bản kẽm",
        `to` là "tờ". Gán ở đây chứ không để frontend tự tra: danh sách đơn vị chỉ được nạp trong
        drawer, cột bảng không với tới. Một `dict` cho cả trang nên không đẻ N+1.
        """
        # `all_rows` chứ không `all_active`: đây chỉ để HIỆN TÊN. Mặt hàng cũ trỏ đơn vị đã ngừng
        # mà lọc ở đây thì cột ĐVT trống trơn, người dùng tưởng chưa khai.
        ten = {(d.ma or "").strip().lower(): d.ten for d in self.don_vi.all_rows()}
        for it in items:
            ma = (getattr(it, "don_vi_gia", None) or "").strip().lower()
            if ma:
                it.don_vi_ten = ten.get(ma)

    def gan_nguon_goc_thanh_pham(self, items) -> None:
        """Điền số đơn + mã/tên khách ĐẶT LẦN ĐẦU cho cả trang thành phẩm (cùng khuôn
        `gan_ten_don_vi`: mỗi bảng một truy vấn, không N+1).

        Bảng chỉ lưu id — màn hiện "DH002 · KH001 Minh Long" thì người khai mới đọc ra được món
        này từ đơn nào về. Đây là VẾT NGUỒN GỐC, không phải chủ (mg 0228).
        """
        khach, don = self.repo.nguon_goc_thanh_pham(
            (getattr(it, "customer_id", None) for it in items),
            (getattr(it, "order_id", None) for it in items),
        )
        for it in items:
            it.customer_ma, it.customer_ten = khach.get(it.customer_id or 0, (None, None))
            it.order_no = don.get(it.order_id or 0)

    def gan_ton_theo_dvt(self, items) -> None:
        """Điền tồn cộng mọi kho theo đơn vị gốc cho cả trang (cột Tồn của Hàng thương mại, 09/11/2026),
        một truy vấn. Lô cũ không ghi đơn vị gốc (`""`) thuộc ĐVT chính của mã. Số lẻ giữ nguyên, số
        tròn trả kiểu int cho JSON gọn."""
        ton = self.repo.ton_theo_goc_nhieu("vat_tu", (getattr(it, "id", None) for it in items))
        for it in items:
            gom: dict[str, float] = {}
            for goc, sl in ton.get(it.id, {}).items():
                ma = (goc or getattr(it, "don_vi_gia", None) or "").strip().lower()
                gom[ma] = gom.get(ma, 0.0) + sl
            it.ton_theo_dvt = {m: (int(s) if float(s).is_integer() else round(s, 3)) for m, s in gom.items()}

    def gan_gia_nhap_cuoi(self, items) -> None:
        """Điền giá nhập gần nhất theo đơn vị cho cả trang (Hàng thương mại, 09/11/2026), một truy vấn.
        Lô cũ không ghi đơn vị gốc thuộc ĐVT chính; hai lô cùng rơi về một đơn vị thì lấy lô mới hơn."""
        cuoi = self.repo.gia_nhap_cuoi_nhieu("vat_tu", (getattr(it, "id", None) for it in items))
        for it in items:
            chon: dict[str, tuple] = {}
            for goc, (ngay, lo_id, gia) in cuoi.get(it.id, {}).items():
                ma = (goc or getattr(it, "don_vi_gia", None) or "").strip().lower()
                if ma not in chon or (ngay, lo_id) > chon[ma][:2]:
                    chon[ma] = (ngay, lo_id, gia)
            it.gia_nhap_gan_nhat = {m: (int(g) if float(g).is_integer() else round(g, 2))
                                    for m, (_, _, g) in chon.items()}

    def ton_theo_kho(self, obj) -> list[dict]:
        """Tồn một mã theo từng kho, mỗi đơn vị một dòng (tab Tồn theo kho). Lô cũ không ghi đơn vị
        gốc thuộc ĐVT chính của mã."""
        gom: dict[tuple, dict] = {}
        for kho_id, kho_ma, kho_ten, goc, sl in self.repo.ton_theo_kho("vat_tu", obj.id):
            ma = (goc or obj.don_vi_gia or "").strip().lower()
            d = gom.setdefault((kho_id, ma), {"kho_id": kho_id, "kho_ma": kho_ma, "kho_ten": kho_ten,
                                              "don_vi": ma, "sl": 0.0})
            d["sl"] += sl
        for d in gom.values():
            d["sl"] = int(d["sl"]) if float(d["sl"]).is_integer() else round(d["sl"], 3)
        return list(gom.values())

    # --- MẶT HÀNG GỐC: cửa dùng chung cho Kho + NCC ---------------------------
    @staticmethod
    def _mat_hang_row(loai: str, obj) -> dict:
        return {
            # ⚠️ MẮT XÍCH SỐ MỘT của docs/prd-thanh-pham.md §3.
            #
            # `loai` = MÀN danh mục nào (chuyện của người khai). `hang_loai` = BẢNG nào (chuyện
            # của sổ kho). Hai không gian tên khác nhau. Thành phẩm nằm chung bảng
            # `vat_tu_in_an` nên với kho nó LÀ "vat_tu".
            #
            # Trả thẳng "thanh_pham" ra đây là đẻ ra `hang_loai` thứ ba mà `stock_lots` /
            # `stock_vouchers` / `stock_requests` không nhận — kho nhập được nhưng tra ngược ra
            # rỗng, và không có lỗi nào báo.
            "hang_loai": "vat_tu" if loai in ("thanh_pham", "hang_thuong_mai") else loai,
            "hang_id": obj.id,
            "nhom": HANG_NHAN[loai],
            "ma": obj.ma,
            "ten": obj.ten,
            "don_vi_goc": obj.don_vi_gia or None,
            # Định lượng (gsm) chỉ có ở giấy — form mua hiện ngay khi chọn, chỉ đọc (spec 2026-10-24 §6).
            "dinh_luong": getattr(obj, "gsm", None) if loai == "giay" else None,
        }

    def map_theo_cap(self, hangs) -> dict[tuple, object]:
        """`{(hang_loai, hang_id): bản ghi}` — nạp cả trang bằng 2 query (mỗi danh mục 1 lượt).

        Kho serialize danh sách đề nghị/phiếu/lô đều cần mã + tên mặt hàng; tra từng dòng là N+1.
        """
        can: dict[str, set[int]] = {}
        for h in hangs or []:
            loai, hid = tuple(h)
            if loai in HANG_LOAI and hid:
                can.setdefault(loai, set()).add(int(hid))
        ra: dict[tuple, object] = {}
        for loai, ids in can.items():
            for obj in self.repo.by_ids(loai, sorted(ids)):
                ra[(loai, obj.id)] = obj
        return ra

    def don_vi_goc_map(self, hangs) -> dict[tuple, str | None]:
        """Đơn vị gốc của nhiều mặt hàng — cho cột "ĐVT" của bảng tồn/lô."""
        return {k: (getattr(v, "don_vi_gia", None) or None)
                for k, v in self.map_theo_cap(hangs).items()}

    def tim_mat_hang(
        self, q: str | None = None, size: int = 20, *, chi_co_nha_cung_cap: bool = False,
        gom_san_xuat: bool = True, gom_thuong_mai: bool = True, gom_khuon: bool = False,
    ) -> list[dict]:
        """Tìm GỘP Giấy + Vật tư khác — nguồn duy nhất của picker mặt hàng ở Kho và NCC.

        Gộp ở tầng service chứ không bắt frontend gọi hai lần rồi tự trộn: thứ tự và giới hạn số
        dòng phải nhất quán, mà quan trọng hơn là chỉ có một chỗ định nghĩa "mặt hàng gốc là gì".
        Chỉ trả hàng `active` — hàng đã ngừng dùng mà vẫn chọn được thì siết cũng như không.
        """
        moi_ben = max(1, size)
        cap_co_ncc = (
            self.suppliers.active_hang_pairs()
            if chi_co_nha_cung_cap and self.suppliers
            else None
        )
        ra: list[dict] = []
        # `thanh_pham` PHẢI có mặt: đây là ô kho gõ để chọn mặt hàng lúc nhập kho / lập phiếu.
        # Thiếu nó thì kho KHÔNG TÌM THẤY thành phẩm để nhập kho, mà ô tìm chỉ trả về rỗng —
        # không lỗi, không thông báo, không ai biết vì sao (docs/prd-thanh-pham.md §10.3).
        from ..phan_he import THUONG_MAI, tat

        # Hàng thương mại (chỉ In Hà Phương) cũng mua, nhập, xuất qua kho như vật tư — bản cài không
        # bật phân hệ thì danh mục này rỗng, khỏi tra.
        # Quyền riêng hai nhóm hàng (13/11/2026): hàng sản xuất (giấy, vật tư, thành phẩm) và hàng thương mại
        # — router quyết người hỏi thấy nhóm nào (`gom_san_xuat` / `gom_thuong_mai`).
        cac_loai = (("giay", "vat_tu", "thanh_pham") if gom_san_xuat else ()) + (
            ("hang_thuong_mai",) if gom_thuong_mai and not tat(THUONG_MAI) else ())
        # Khuôn chỉ hiện ở ô chọn hàng của Kho (nhập, xuất, trả khuôn): ô của Yêu cầu mua và Nhà
        # cung cấp không gọi `gom_khuon`, khuôn mua qua nút "Yêu cầu mua khuôn" ở lệnh sản xuất.
        if gom_khuon:
            cac_loai += ("khuon",)
        for loai in cac_loai:
            rows, _t = self.repo.list(loai, q=q, active=True, page=1, size=moi_ben)
            # Hàng thương mại (chỉ In Hà Phương) nằm trong bảng giá NCC với tư cách "vat_tu" (13/11/2026 — so
            # theo "hang_thuong_mai" thì không bao giờ khớp, ô chọn bỏ sót). Các danh mục khác giữ phép so cũ.
            khoa = "vat_tu" if loai == "hang_thuong_mai" else loai
            ra.extend(
                self._mat_hang_row(loai, r)
                for r in rows
                if cap_co_ncc is None or (khoa, r.id) in cap_co_ncc
            )
        ra.sort(key=lambda d: (d["ma"] or "").upper())
        return ra[:size]

    def _canh_mat_hang(self, hang_loai: str, obj) -> list[dict]:
        """Cạnh quy đổi RIÊNG của mặt hàng: mỗi dòng có tỷ lệ của bảng Đơn vị chuyển đổi thành một cạnh
        `{tu_ma, den_ma: ĐVT chính, he_so}` nối vào `cap_rows` (spec 2026-12-15 §4), nên BFS của
        `quy_doi_service.don_vi_dung_duoc` trả hệ số như mọi đơn vị cùng nhóm. Chỉ vật tư khác có cạnh;
        giấy đổi tờ ↔ kg theo khổ và định lượng (`_quy_kg_ra_to`)."""
        if hang_loai != "vat_tu" or not self._la_vat_tu_khac(obj):
            return []
        ra: list[dict] = []
        for u, ty in ty_le_cua(obj).items():
            ra += canh_quy_cach(u, ty, obj.don_vi_gia)
        return ra

    def quy_ve_goc(self, hang_loai: str, hang_id: int, dvt: str, so_luong: float,
                   *, goc: str | None = None, kho_rong=0, kho_dai=0, info: dict | None = None,
                   obj=None, ty_le_dong: float | None = None) -> dict:
        """Quy `so_luong` từ đơn vị `dvt` về ĐƠN VỊ GỐC của mặt hàng.

        MỘT cửa duy nhất cho cả đề nghị (kiểm lúc khai) lẫn phiếu (chốt lúc ghi sổ) — hai nơi tự
        tính là hai nơi có thể lệch, mà lệch ở đây là lệch tồn kho.

        Trả `{sl_goc, don_vi_goc, he_so_ve_goc, dien_giai}`. Không đổi được thì raise kèm ĐÚNG lý
        do (thiếu đường quy đổi / mặt hàng chưa khai đơn vị), chứ không lặng lẽ lấy hệ số 1 —
        hệ số 1 sai thì tồn kho sai mà không ai thấy dòng lỗi nào.

        `goc`: ép đơn vị gốc của dòng (một đơn vị đã khai, vd. đơn vị gốc của lô); bỏ trống ⇒ suy từ
        `dvt` theo các nhóm đơn vị đã khai (`don_vi_goc` trong kết quả nói gốc nào). Xem
        `don_vi_cua_mat_hang`.

        `info` (kết quả `don_vi_cua_mat_hang` gộp, không `goc`) và `obj` do nơi quy đổi NHIỀU dòng một lượt nạp
        sẵn, khỏi đọc lại bảng đơn vị và danh mục cho từng dòng.

        `ty_le_dong`: tỷ lệ chép trên dòng chứng từ (dòng đơn mua, dòng yêu cầu nhập) cho đơn vị là dòng của bảng
        Đơn vị chuyển đổi: thắng tỷ lệ danh mục, và dùng được cả khi danh mục chưa khai tỷ lệ (người mua gõ
        trên dòng đơn). Kết quả có `nguon`: "goc" | "cap_chung" | "giay" | "mat_hang" | "dong".
        """
        if ty_le_dong and float(ty_le_dong) > 0 and hang_loai == "vat_tu":
            obj = obj if obj is not None else self.get(hang_loai, hang_id)
            u = self.dong_bang(obj, dvt)
            if u is not None:
                ten = self.don_vi.ten_theo_ma()
                chinh = (obj.don_vi_gia or "").strip().lower()
                ty = float(ty_le_dong)
                return {
                    "ma_don_vi": u, "sl_goc": float(so_luong) * ty, "don_vi_goc": chinh,
                    "don_vi_goc_ten": nhan_don_vi(ten, chinh), "he_so_ve_goc": ty, "nguon": "dong",
                    "dien_giai": f"1 {nhan_don_vi(ten, u)} = {_so(ty)} {nhan_don_vi(ten, chinh)}",
                }
        if hang_loai == "giay" and la_kho_to(kho_rong, kho_dai) and (goc or DON_VI_TO_KHO) == DON_VI_TO_KHO:
            ra = self._quy_kg_ra_to(hang_id, dvt, so_luong, kho_rong, kho_dai, info=info, obj=obj)
            if ra is not None:
                return ra
        return self.quy_tu_don_vi(
            info if (info is not None and not goc) else self.don_vi_cua_mat_hang(hang_loai, hang_id, goc=goc),
            dvt, so_luong)

    def _quy_kg_ra_to(self, giay_id: int, dvt: str, so_luong: float, kho_rong, kho_dai,
                      *, info: dict | None = None, obj=None) -> dict | None:
        """Giấy KHỔ HAI CẠNH khai theo họ kg (kg, tấn…) ⇒ quy ra TỜ: số tờ là gốc của giấy tờ (spec
        2026-10-24-chuan-bi-giay §5), gsm của danh mục, giữ tờ lẻ (4 số lẻ). Sóng khai theo họ m² (m², cm²)
        ⇒ quy ra tờ theo khổ, không cần định lượng (12/11/2026). ĐVT thuộc họ khác (tờ, ram) ⇒ None,
        để đường chung xử lý. Ra 0 tờ ⇒ lỗi — lô 0 tờ không có nghĩa."""
        ra = self.quy_tu_don_vi(info if info is not None else self.don_vi_cua_mat_hang("giay", giay_id),
                                dvt, so_luong)
        ho = (ra["don_vi_goc"] or "").lower()
        if ho not in ("kg", DON_VI_M2):
            return None
        obj = obj if obj is not None else self.get("giay", giay_id)
        if ho == DON_VI_M2:
            so_to = to_tu_m2(ra["sl_goc"], kho_rong, kho_dai)
        else:
            try:
                so_to = to_tu_kg(ra["sl_goc"], kho_rong, kho_dai, obj.gsm)
            except ValueError:
                raise VatLieuKhoValidationError(
                    f"“{obj.ten}” chưa khai định lượng nên không quy được kg ra tờ.") from None
        sl = f"{float(so_luong):g}".replace(".", ",")          # dấu phẩy thập phân kiểu Việt
        # Tờ được lẻ (04/12/2026): 1.000 kg ≈ 93.923,1755 tờ — chấm ngăn nghìn, phẩy thập phân.
        to_chu = (f"{so_to:,.4f}".rstrip("0").rstrip(".")
                  .replace(",", "\0").replace(".", ",").replace("\0", "."))
        if so_to <= 0:
            raise VatLieuKhoValidationError(
                f"“{obj.ten}”: {sl} {dvt} khổ {kho_rong}×{kho_dai} quy ra 0 tờ.")
        return {
            "ma_don_vi": ra["ma_don_vi"], "sl_goc": float(so_to),
            "don_vi_goc": DON_VI_TO_KHO, "don_vi_goc_ten": "tờ",
            "he_so_ve_goc": so_to / float(so_luong), "nguon": "giay",
            "dien_giai": (f"{sl} {dvt} ≈ {to_chu} tờ (khổ {kho_rong}×{kho_dai})" if ho == DON_VI_M2
                          else f"{sl} {dvt} ≈ {to_chu} tờ (khổ {kho_rong}×{kho_dai}, {obj.gsm} gsm)"),
        }

    def quy_tu_don_vi(self, ra: dict, dvt: str, so_luong: float) -> dict:
        """Phần tính của `quy_ve_goc` trên kết quả `don_vi_cua_mat_hang` đã có sẵn. Nơi chỉ cần
        hệ số để HIỂN THỊ nhiều dòng thì dùng `he_so_ve_goc` (không ném lỗi)."""
        if not ra["don_vi_goc"]:
            raise VatLieuKhoValidationError(ra["ly_do"])
        ma = (dvt or "").strip().lower()
        if not ma:
            raise VatLieuKhoValidationError(f"“{ra['ten']}”: chưa chọn đơn vị tính cho dòng này.")
        d = self._dong_don_vi(ra, ma)
        if d is None and not ra.get("ep_goc"):
            # Danh sách là MỌI nhóm đơn vị đã khai ⇒ đơn vị lạ là đơn vị CHƯA KHAI ở danh mục.
            duoc = ", ".join(x["ten"] for x in ra["ds"]) or "(chưa có đơn vị nào)"
            raise VatLieuKhoValidationError(
                f"Đơn vị “{nhan_don_vi(self.don_vi.ten_theo_ma(), dvt)}” chưa khai ở danh mục cho "
                f"“{ra['ten']}”. Đơn vị dùng được: {duoc}."
            )
        if d is None:
            duoc = ", ".join(x["ten"] for x in ra["ds"]) or "(chưa có đơn vị nào)"
            # Bày TÊN đơn vị chứ không bày mã: hai vế còn lại của câu (`don_vi_goc_ten`, `duoc`)
            # đã là tên, nên nhét mã vào giữa là bắt người đọc so "to" với "tờ". Mã không có
            # trong danh mục thì `nhan_don_vi` trả lại chính nó — vẫn thấy mình đã khai gì.
            raise VatLieuKhoValidationError(
                f"“{ra['ten']}” không đổi được từ “{nhan_don_vi(self.don_vi.ten_theo_ma(), dvt)}” "
                f"về {ra['don_vi_goc_ten']}. Đơn vị dùng được: {duoc}."
            )
        return {
            # MÃ đơn vị đúng chuẩn danh mục — `dvt` truyền vào có thể là TÊN ("cái"); nơi ghi sổ
            # phải lưu mã này, lưu nguyên chữ người gõ là giao diện (so theo mã) không nhận ra.
            "ma_don_vi": d["ma"],
            "sl_goc": float(so_luong) * float(d["he_so_ve_goc"]),
            # Mỗi dòng đơn vị mang gốc của NHÓM nó — `ds` gộp mọi nhóm đã khai.
            "don_vi_goc": d.get("goc") or ra["don_vi_goc"],
            "don_vi_goc_ten": d.get("goc_ten") or ra["don_vi_goc_ten"],
            "he_so_ve_goc": float(d["he_so_ve_goc"]),
            "dien_giai": d["dien_giai"],
            "nguon": d.get("nguon"),
        }

    @staticmethod
    def _dong_don_vi(ra: dict, dvt: str | None) -> dict | None:
        """Dòng đơn vị `dvt` trong `ra["ds"]` — nhận cả TÊN ("tờ") lẫn mã ("to"), hai phía gọi
        tên khác nhau (xem `don_vi_map`)."""
        ma = (dvt or "").strip().lower()
        if not ma:
            return None
        hop = {d["ma"].lower(): d for d in ra["ds"]}
        hop.update({(d["ten"] or "").strip().lower(): d for d in ra["ds"] if d["ten"]})
        if ma not in hop and ra.get("giay_to") and la_ma_to_giay(ma):
            # Mã chặng của dòng giấy lệnh qua cửa kho: cùng một tờ, hệ số 1.
            return hop.get(DON_VI_TO_KHO)
        return hop.get(ma)

    def he_so_ve_goc(self, ra: dict, dvt: str | None) -> float | None:
        """Hệ số `dvt` → đơn vị gốc trên kết quả `don_vi_cua_mat_hang`; không đổi được ⇒ None
        (KHÔNG lùi về 1). Bản không ném lỗi của `quy_tu_don_vi` cho chỗ chỉ HIỂN THỊ nhiều dòng —
        câu lỗi của `quy_tu_don_vi` phải tra thêm bảng tên đơn vị, mỗi dòng hỏng một lượt."""
        if not ra.get("don_vi_goc"):
            return None
        d = self._dong_don_vi(ra, dvt)
        hs = float(d["he_so_ve_goc"]) if d is not None else 0.0
        return hs if hs > 0 else None

    def don_vi_cua_mat_hang(self, hang_loai: str, hang_id: int, *, goc: str | None = None) -> dict:
        """Đơn vị gốc + MỌI đơn vị đổi được với nó — nguồn của dropdown ĐVT ở Kho / NCC.

        Giấy + vật tư khai được NHIỀU đơn vị (spec 2026-10-10): mỗi đơn vị khai (`don_vi_khai`) là gốc
        của một nhóm quy đổi, các nhóm không đổi lẫn nhau (tờ và kg). `goc` ⇒ chỉ nhóm của đơn vị đó
        (mã chặng `to_nguyen` hệ số 1 ở `_dong_don_vi`); bỏ trống ⇒ GỘP mọi nhóm đã khai, mỗi dòng
        `ds` mang `goc`/`goc_ten` của nhóm nó (một nhóm thì như cũ).
        """
        if hang_loai not in HANG_LOAI:
            raise VatLieuKhoValidationError("Loại mặt hàng không hợp lệ.")
        obj = self.get(hang_loai, hang_id)
        # `all_rows`: mặt hàng cũ có thể lấy đơn vị gốc là một đơn vị nay đã ngừng. Lọc ở đây thì
        # `quy_ve_goc` không tìm ra nút gốc và NÉM LỖI ⇒ mọi dòng phiếu kho cũ hiện cảnh báo đỏ.
        dvs = don_vi_map(self.don_vi.all_rows())
        cap_rows = list(self.don_vi.cap_rows())
        return self._don_vi_theo_goc(hang_loai, obj, goc, dvs, cap_rows)

    def don_vi_nhieu_theo_goc(self, khoa) -> dict[tuple[str, int, str | None], dict | None]:
        """`don_vi_cua_mat_hang` cho NHIỀU bộ `(hang_loai, hang_id, goc)` một lượt — bảng đơn vị,
        cặp quy đổi đọc một lần, mặt hàng nạp theo lô. Bộ nào không dựng được ⇒ None."""
        khoa = set(khoa)
        objs = self.map_theo_cap({(k[0], k[1]) for k in khoa})
        if not objs:
            return {k: None for k in khoa}
        dvs = don_vi_map(self.don_vi.all_rows())
        cap_rows = list(self.don_vi.cap_rows())
        ra: dict = {}
        for k in khoa:
            obj = objs.get((k[0], k[1]))
            try:
                ra[k] = self._don_vi_theo_goc(k[0], obj, k[2], dvs, cap_rows) if obj else None
            except VatLieuKhoError:
                ra[k] = None
        return ra

    def goc_mat_hang(self) -> GocMatHang:
        """Bộ suy đơn vị gốc dòng từ ĐVT (xem `kho_giay.GocMatHang`) — đọc bảng đơn vị một lần."""
        return GocMatHang(don_vi_map(self.don_vi.all_rows()), self.don_vi.cap_rows())

    def _don_vi_theo_goc(self, hang_loai: str, obj, goc, dvs: dict, cap_rows: list) -> dict:
        if hang_loai == "khuon":
            # Khuôn đếm theo cái, không đọc danh mục đơn vị: một dòng duy nhất, hệ số 1.
            return {"hang_loai": hang_loai, "hang_id": obj.id, "ma": obj.ma, "ten": obj.ten,
                    "don_vi_goc": "cai", "don_vi_goc_ten": "cái", "ly_do": None,
                    "ds": [{"ma": "cai", "ten": "cái", "he_so": 1.0, "he_so_ve_goc": 1.0,
                            "la_goc": True, "dien_giai": "1 cái"}]}
        g = (goc or "").strip().lower()
        if hang_loai == "giay" and la_ma_to_giay(g):
            g = DON_VI_TO_KHO
        if g:
            return {**self._don_vi_nhom(hang_loai, obj, g, dvs, cap_rows), "ep_goc": True}
        khai = don_vi_khai(obj)
        if len(khai) <= 1:
            return self._don_vi_nhom(hang_loai, obj, khai[0] if khai else None, dvs, cap_rows)
        return self._don_vi_hop(hang_loai, obj, khai, dvs, cap_rows)

    def _don_vi_nhom(self, hang_loai: str, obj, goc, dvs: dict, cap_rows: list) -> dict:
        """Một nhóm đơn vị (gốc `goc`). Giấy mang `giay_to`: mã chặng tờ của lệnh qua cửa kho là `to`."""
        ra = self._don_vi_tu(hang_loai, obj, dvs, cap_rows, goc=goc)
        return {**ra, "giay_to": True} if hang_loai == "giay" else ra

    def _don_vi_hop(self, hang_loai: str, obj, khai: list[str], dvs: dict, cap_rows: list) -> dict:
        """Gộp nhóm của MỌI đơn vị đã khai, theo thứ tự khai; mỗi dòng mang `goc`/`goc_ten` của nhóm
        nó. Đầu kết quả (`don_vi_goc`) là ĐVT chính."""
        nhom = [self._don_vi_nhom(hang_loai, obj, u, dvs, cap_rows) for u in khai]
        nhom = [n for n in nhom if n["don_vi_goc"]]
        if not nhom:
            return self._don_vi_nhom(hang_loai, obj, None, dvs, cap_rows)
        ds, thay = [], set()
        for ra in nhom:
            for d in ra["ds"]:
                if d["ma"] in thay:
                    continue
                thay.add(d["ma"])
                ds.append({**d, "goc": ra["don_vi_goc"], "goc_ten": ra["don_vi_goc_ten"]})
        return {**nhom[0], "ds": ds}

    def don_vi_nhieu_mat_hang(self, caps, *, san: dict | None = None) -> dict[tuple[str, int], dict]:
        """`don_vi_cua_mat_hang` cho NHIỀU mặt hàng một lượt: bảng đơn vị và bảng cặp quy đổi đọc
        MỘT lần, mặt hàng nạp theo lô. Gọi lẻ từng món thì mỗi món đọc lại cả hai bảng dùng chung
        (đo 27/09/2026: bảng giá 23 dòng = 23 request × ~4 câu SQL). Món không tồn tại / loại sai
        thì vắng mặt trong kết quả.

        `san`: kết quả `map_theo_cap` người gọi ĐÃ nạp cho đúng tập `caps` — truyền vào để khỏi
        đọc lại danh mục mặt hàng lần hai."""
        objs = san if san is not None else self.map_theo_cap(caps)
        if not objs:
            return {}
        dvs = don_vi_map(self.don_vi.all_rows())
        cap_rows = list(self.don_vi.cap_rows())
        return {k: self._don_vi_theo_goc(k[0], obj, None, dvs, cap_rows) for k, obj in objs.items()}

    def _don_vi_tu(self, hang_loai: str, obj, dvs: dict, cap_rows: list, *, goc: str | None = None) -> dict:
        goc = (goc or obj.don_vi_gia or "").strip()
        if not goc:
            # Chưa khai đơn vị gốc → KHÔNG đoán. UI khoá ô ĐVT và chỉ đường về danh mục.
            return {"hang_loai": hang_loai, "hang_id": obj.id, "ma": obj.ma, "ten": obj.ten,
                    "don_vi_goc": None, "don_vi_goc_ten": None, "ds": [],
                    "ly_do": f"“{obj.ten}” chưa chọn đơn vị tính — khai ở Cấu hình danh mục "
                             f"→ {HANG_NHAN[hang_loai]}."}
        canh = self._canh_mat_hang(hang_loai, obj)
        ds = don_vi_dung_duoc(goc, dvs, cap_rows + canh, None)
        # Nguồn hệ số của từng dòng: đơn vị chỉ tới được qua cạnh của mặt hàng ⇒ "mat_hang", còn lại đi cặp chung.
        chung = {d["ma"] for d in don_vi_dung_duoc(goc, dvs, cap_rows, None)} if canh else None
        ty_le = ty_le_cua(obj)
        for d in ds:
            d["nguon"] = ("goc" if d["la_goc"] else
                          "mat_hang" if chung is not None and d["ma"] not in chung else "cap_chung")
            if d["ma"] in ty_le:
                d["ty_le_danh_muc"] = ty_le[d["ma"]]
        return {
            "hang_loai": hang_loai, "hang_id": obj.id, "ma": obj.ma, "ten": obj.ten,
            "don_vi_goc": goc,
            "don_vi_goc_ten": (dvs.get(goc.lower()) or {}).get("ten") or goc,
            "ds": ds, "ly_do": None,
        }

    # -- Phiên bản giá giấy (lịch sử) --
    def _ensure_v1(self, giay) -> None:
        """Backfill v1 từ bản ghi Giấy hiện tại nếu chưa có phiên bản nào (giấy tạo trước tính năng)."""
        if not self.repo.has_versions(giay.id):
            snap = {k: getattr(giay, k, None) for k in VERSION_SNAPSHOT}
            self.repo.create_version(giay.id, snap, ghi_chu="Phiên bản đầu")

    def list_giay_versions(self, giay_id: int):
        giay = self.get("giay", giay_id)
        self._ensure_v1(giay)
        return self.repo.list_versions(giay_id)

    def add_giay_version(self, giay_id: int, data: dict, created_by: int | None = None):
        giay = self.get("giay", giay_id)
        if data.get("gsm") not in (None, "") and _f(data.get("gsm")) <= 0:
            raise VatLieuKhoValidationError("Định lượng phải lớn hơn 0.")
        self._chot_don_vi_giay(data, giay)
        self._kiem_don_vi(data.get("don_vi_gia"), "Đơn vị tính")
        self._ensure_v1(giay)
        truoc = nk.anh_chup(giay)
        v = self.repo.create_version(
            giay_id, data, ngay_hieu_luc=data.get("ngay_hieu_luc"),
            ghi_chu=data.get("ghi_chu"), created_by=created_by,
        )
        # Mirror bản ghi Giấy (hiện hành) = version mới nhất + số phiên bản.
        for k in VERSION_SNAPSHOT:
            if k in data and data[k] is not None:
                setattr(giay, k, data[k])
        # Đổi ĐVT chính kg ↔ tờ thì đơn vị còn lại đổi theo — `don_vi_them` không nằm trong ảnh chụp.
        if "don_vi_them" in data:
            giay.don_vi_them = data["don_vi_them"]
        giay.version_no = v.version_no
        self.repo.chot_giao_dich()      # trước 15/08/2026 service gọi thẳng `self.repo.db.commit()`
        # Nhập đơn giá mới là thao tác đáng soi nhất của màn Giấy → phải có trong nhật ký, và ghi
        # y như một lần sửa (Đơn giá cũ → mới) chứ không phải dòng trống "đã thêm phiên bản".
        nk.ghi_sua(self.audit, actor_id=created_by, loai="giay", obj=giay, truoc=truoc)
        return v


class _Khai:
    """Bộ đôi (ĐVT chính, đơn vị thêm) giả một bản ghi cho `kho_giay.don_vi_khai`."""

    def __init__(self, don_vi_gia, don_vi_them) -> None:
        self.don_vi_gia, self.don_vi_them = don_vi_gia, don_vi_them


def _so(x: float) -> str:
    """Số kiểu Việt: 3.070 / 2,5."""
    if float(x) == int(x):
        return f"{int(x):,}".replace(",", ".")
    return f"{float(x):,.2f}".rstrip("0").rstrip(".").replace(",", "§").replace(".", ",").replace("§", ".")


class MotDanhMucVatLieu:
    """MỘT trong ba danh mục của `VatLieuKhoService`, phơi ra ĐÚNG khuôn danh mục.

    `VatLieuKhoService` nhận `kind` ở MỌI phương thức (`create("giay", …)`) vì ba danh mục —
    Chủng loại giấy · Giấy · Vật tư khác — dùng chung một thân, chỉ khác model. Nền router
    (`routers/catalog_base.make_catalog_router`) thì gọi theo chữ ký chuẩn không có `kind`. Lớp
    mỏng này ghim sẵn `kind`, rẻ hơn hẳn việc nhồi vào nền một tham số chỉ ba nơi dùng.
    """

    def __init__(self, goc: VatLieuKhoService, kind: str) -> None:
        self.goc = goc
        self.kind = kind

    @property
    def audit(self):
        """Nền router (`catalog_base.make_catalog_router`) đọc `svc.audit.db` để tra lịch sử công
        thức — cùng khuôn với `CatalogService`, dù lớp này không phải subclass của nó."""
        return self.goc.audit

    def list(self, **kw):
        return self.goc.list(self.kind, **kw)

    def dem_theo_cot(self, cot, **kw) -> list[dict]:
        return self.goc.dem_theo_cot(self.kind, cot, **kw)

    def find_by_ma(self, ma: str):
        """Tra bản ghi theo mã, riêng trong `self.kind` — dùng cho import Excel UPSERT."""
        return self.goc.repo.find_by_ma(self.kind, ma)

    def _dung_man(self, item_id: int) -> None:
        """Chặn tra CHÉO id giữa hai màn dùng chung bảng `vat_tu_in_an`.

        "Vật tư khác" và "Thành phẩm" là hai MÀN trên cùng một bảng, chia nhau bằng
        `customer_id` (docs/prd-thanh-pham.md §3). `list()` đã lọc, nhưng đường tra theo id thì
        không — không chặn thì màn Vật tư sửa/xoá được thành phẩm qua đường vòng.

        ⚠️ Chặn Ở ĐÂY chứ KHÔNG ở repo. Bản đầu chặn trong `_VatTuRepo.get()` và VỠ ngay: kho tra
        mặt hàng `hang_loai="vat_tu"` đi qua đúng repo đó, mà thành phẩm với kho LÀ "vat_tu" —
        14 test đỏ với câu "Không tìm thấy mặt hàng." ở bước lập yêu cầu xuất kho. Lớp này thì
        chỉ nền CRUD của MÀN danh mục đi qua, kho không dùng.
        """
        if self.kind not in ("vat_tu", "thanh_pham", "hang_thuong_mai"):
            return
        obj = self.goc.get(self.kind, item_id)      # ném NotFound nếu không có
        # ⚠️ Phân biệt bằng `la_thanh_pham` — ĐÚNG cột mà `_VatTuRepo` / `_ThanhPhamRepo` lọc.
        #
        # Đây là cột thứ BA giữ vai này, và hai cột trước đều vỡ vì cùng một lý do: chúng SUY RA
        # câu trả lời thay vì nói thẳng.
        #   · `order_line_id` (20/08/2026) — thành phẩm KHAI TAY không có nó ⇒ khai xong không
        #     sửa được, báo "Không tìm thấy mặt hàng.";
        #   · `customer_id` (mg 0204) — đúng khi thành phẩm còn thuộc về một khách, hỏng ngay khi
        #     chủ bỏ ô Khách (21/08/2026) vì dòng mới không còn khách để suy.
        # Nay là cột cờ nói thẳng, không suy từ gì cả.
        man = ("thanh_pham" if getattr(obj, "la_thanh_pham", False)
               else "hang_thuong_mai" if getattr(obj, "la_hang_thuong_mai", False) else "vat_tu")
        if man != self.kind:
            raise VatLieuKhoNotFound("Không tìm thấy mặt hàng.")

    def get(self, item_id: int):
        self._dung_man(item_id)
        return self.goc.get(self.kind, item_id)

    def create(self, data: dict, actor_id: int | None = None):
        return self.goc.create(self.kind, data, actor_id=actor_id)

    def update(self, item_id: int, data: dict, actor_id: int | None = None):
        self._dung_man(item_id)
        return self.goc.update(self.kind, item_id, data, actor_id=actor_id)

    def dat_active(self, item_id: int, active: bool, actor_id: int | None = None):
        self._dung_man(item_id)
        return self.goc.dat_active(self.kind, item_id, active, actor_id=actor_id)

    def delete(self, item_id: int, actor_id: int | None = None) -> None:
        self._dung_man(item_id)
        self.goc.delete(self.kind, item_id, actor_id=actor_id)

    def clone(self, item_id: int, actor_id: int | None = None):
        self._dung_man(item_id)
        return self.goc.clone(self.kind, item_id, actor_id=actor_id)

    def gan_ten_don_vi(self, items) -> None:
        self.goc.gan_ten_don_vi(items)

    def gan_nguon_goc_thanh_pham(self, items) -> None:
        self.goc.gan_nguon_goc_thanh_pham(items)

    def gan_ton_theo_dvt(self, items) -> None:
        self.goc.gan_ton_theo_dvt(items)

    def gan_gia_nhap_cuoi(self, items) -> None:
        self.goc.gan_gia_nhap_cuoi(items)

    def ton_theo_kho(self, item_id: int) -> list[dict]:
        return self.goc.ton_theo_kho(self.get(item_id))
