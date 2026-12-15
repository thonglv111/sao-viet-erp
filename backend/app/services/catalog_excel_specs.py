"""Hợp đồng workbook Excel của các màn Cấu hình danh mục đang hoạt động.

Cơ chế nằm ở `services/catalog_excel.py`; file này chỉ KHAI: sheet nào, cột nào, kiểu gì, dịch mã
bằng resolver nào, và field nào cố ý KHÔNG đi qua Excel (`loai_tru`, kèm lý do ngay tại chỗ).

⚠️ THÊM CỘT CẤU HÌNH MỚI LÀ PHẢI GHÉ QUA ĐÂY. `tests/test_import_excel.py::test_guard_*` đối chiếu
`repo.fields` của từng màn với tập field Excel + `loai_tru` — quên khai một cột (nhất là một ô công
thức mới) thì test ĐỎ, không lặng lẽ rơi khỏi file xuất.

⚠️ NHÃN CỘT LÀ HỢP ĐỒNG VỚI NGƯỜI DÙNG. Đổi `nhan` = file họ đang giữ mất cột đó (nhập vào sẽ "giữ
nguyên giá trị cũ" chứ không báo lỗi). Muốn đổi thì thêm nhãn cũ vào `nhan_cu`, đừng thay thẳng.

KHÔNG có ở đây, cố ý: nhật ký sửa đổi, phiên bản giá giấy, lịch sử công thức (`<field>_truoc` /
`<field>_sua_luc`), id nội bộ, `created_at`/`updated_at`, ảnh, và trạng thái vận hành tức thời
(máy đang chạy / đang bảo trì). Chúng là LỊCH SỬ và DẪN XUẤT — nhập ngược vào là ghi đè sự thật.
"""
from __future__ import annotations

import re
from typing import Any, Callable

from sqlalchemy import select

from ..models.customer import Customer
from ..models.department import Department
from ..models.don_vi_do import TRAM_NHAN, TRAM_NHAN_NGAN
from ..models.may_thiet_bi import MayThietBi
from ..models.vat_lieu_kho import LOAI_GIAY, NHAN_LOAI_GIAY
from ..models.xe import MucKhoanKm
from ..repositories.cong_doan_repo import CongDoanRepository
from ..repositories.don_vi_do_repo import DonViDoRepository
from ..repositories.kho_hang_repo import KhoHangRepository
from ..models.khuon_be import NHAN_LOAI_KHUON
from ..models.user import User
from ..repositories.khuon_be_repo import KhuonBeRepository
from ..repositories.may_thiet_bi_repo import MayThietBiRepository
from ..repositories.xe_repo import XeRepository
from ..repositories.vat_lieu_kho_repo import (
    _GiayRepo, _HangThuongMaiRepo, _ThanhPhamRepo, _VatTuRepo,
)
from .catalog_excel import NHAN_TRANG_THAI, CatalogExcelSpec, Cot, NguCanh, SheetCon, quy_dvt

# ======================================================================================
# Resolver dùng chung — dịch MÃ NGHIỆP VỤ ↔ id
# ======================================================================================
#
# Vì sao mọi FK đều đi qua mã chứ không id: file Excel là thứ NGƯỜI khai gõ. Số id chỉ có nghĩa
# trong DB của đúng một môi trường — copy file từ máy này sang máy kia là id trỏ nhầm bản ghi mà
# không có gì báo. Phòng ban và khách hàng dùng MÃ HỆ THỐNG (`PB003`, `KH012`) kèm một cột tên
# `chi_doc` để đối chiếu bằng mắt.


class _Tra:
    """Bảng tra hai chiều `mã ↔ id` cho một bảng danh mục, nạp MỘT lần cho cả lượt xuất/nhập.

    Nạp cả bảng chứ không tra từng ô: một lần xuất Công đoạn có ~30 dòng × 3 cột FK, tra lẻ là
    ~90 round-trip cho ba bảng vài chục dòng.
    """

    def __init__(self, model, cot_ma: str, nhan: str, *, cot_ten: str | None = None,
                 man: str | None = None) -> None:
        self.model, self.cot_ma, self.nhan, self.cot_ten = model, cot_ma, nhan, cot_ten
        #: Tên MÀN phải khai xong trước — ghép vào câu lỗi để người nhập biết đi đâu, thay vì chỉ
        #: biết "không tìm thấy" rồi ngồi đoán. Thứ tự nhập giữa các màn là ràng buộc thật.
        self.man = man
        self.khoa = f"tra:{model.__tablename__}:{cot_ma}"

    def _map(self, ctx: NguCanh) -> tuple[dict[str, int], dict[int, str], dict[int, str]]:
        def dung():
            cols = [self.model.id, getattr(self.model, self.cot_ma)]
            if self.cot_ten:
                cols.append(getattr(self.model, self.cot_ten))
            theo_ma: dict[str, int] = {}
            ma_theo_id: dict[int, str] = {}
            ten_theo_id: dict[int, str] = {}
            for hang in ctx.db.execute(select(*cols)).all():
                i, ma = hang[0], hang[1]
                if ma:
                    theo_ma.setdefault(str(ma).strip().lower(), i)
                    ma_theo_id[i] = str(ma)
                if self.cot_ten and hang[2]:
                    ten_theo_id[i] = str(hang[2])
                    # Nhận CẢ TÊN khi nhập: file đời cũ của Công đoạn ghi tên tổ,
                    # và người khai quen gõ tên hơn mã. Mã thắng khi trùng nhau.
                    theo_ma.setdefault(str(hang[2]).strip().lower(), i)
            return theo_ma, ma_theo_id, ten_theo_id

        return ctx.nho(self.khoa, dung)

    def doc(self, gt: Any, ctx: NguCanh) -> int | None:
        if gt in (None, ""):
            return None
        theo_ma, _, _ = self._map(ctx)
        khoa = str(gt).strip().lower()
        if khoa not in theo_ma:
            them = f' Khai xong màn "{self.man}" rồi nhập lại màn này.' if self.man else ""
            raise ValueError(f'Không tìm thấy {self.nhan} "{gt}".{them}')
        return theo_ma[khoa]

    def ghi(self, gt: Any, ctx: NguCanh) -> str | None:
        if not gt:
            return None
        _, ma_theo_id, _ = self._map(ctx)
        return ma_theo_id.get(int(gt))

    def ghi_ten(self, gt: Any, ctx: NguCanh) -> str | None:
        if not gt:
            return None
        _, _, ten_theo_id = self._map(ctx)
        return ten_theo_id.get(int(gt))


TRA_TO = _Tra(Department, "code", "tổ/phòng ban", cot_ten="name", man="Phòng ban")
TRA_KHACH = _Tra(Customer, "code", "khách hàng", cot_ten="name", man="Khách hàng")
# Người: CHỈ tra theo tên đăng nhập, họ tên trùng nhau được.
TRA_NGUOI = _Tra(User, "username", "tài khoản")
# ⚠️ `TRA_DAU_VIEC` GỠ 18/09/2026 (mg `0320`): chỉ sheet "Đầu việc định mức" của Công đoạn tra
#    theo mã công việc khoán, mà sheet đó đã bay cùng bảng `cong_doan_dau_viec`.
TRA_MAY = _Tra(MayThietBi, "ma", "mã máy", cot_ten="ten", man="Thiết bị & Máy móc")
# Mức không có cột mã — khoá nghiệp vụ LÀ TÊN ("Xe 2 tấn"), nên tra hai chiều theo `ten`.
TRA_MUC_KM = _Tra(MucKhoanKm, "ten", "mức khoán km",
                  man="Cấu hình lương › Khoán km giao hàng")


def _cot_to(field: str = "department_id", nhan: str = "Mã tổ", nhan_ten: str = "Tên tổ",
            nhan_cu: tuple[str, ...] = ()) -> tuple[Cot, Cot]:
    """Cặp cột PHÒNG BAN: một cột mã (ghi được) + một cột tên (`chi_doc`, chỉ để đối chiếu)."""
    return (
        Cot(nhan, field, doc=TRA_TO.doc, ghi=TRA_TO.ghi, nhan_cu=nhan_cu),
        Cot(nhan_ten, field, ghi=TRA_TO.ghi_ten, chi_doc=True, rong=26),
    )


def _doc_nhieu_to(gt: Any, ctx: NguCanh) -> list[int] | None:
    """Ô "PB015, PB020" (mã hoặc tên tổ) → danh sách id tổ. Trống ⇒ None (giữ nguyên khi cập nhật).

    Thử CẢ Ô trước khi tách: file đời cũ một tổ ghi tên, mà tên tổ có thể chứa dấu phẩy.
    """
    if _tach_danh_sach(gt, ctx) == []:
        return None
    try:
        return [TRA_TO.doc(gt, ctx)]
    except ValueError:
        return [TRA_TO.doc(t, ctx) for t in _tach_danh_sach(gt, ctx)]


def _ghi_nhieu_to(ghi_mot: Callable[[Any, NguCanh], str | None]):
    """Danh sách id tổ → "a, b". Tổ đã xoá khỏi cây tổ chức thì bỏ — không có mã/tên nào để ghi."""
    def ghi(ids: Any, ctx: NguCanh) -> str | None:
        chu = [t for t in (ghi_mot(i, ctx) for i in (ids or [])) if t]
        return ", ".join(chu) or None
    return ghi


def _cot_nhieu_to(field: str = "department_ids", nhan: str = "Mã tổ", nhan_ten: str = "Tên tổ",
                  nhan_cu: tuple[str, ...] = ()) -> tuple[Cot, Cot]:
    """Như `_cot_to` nhưng cho field DANH SÁCH tổ — mỗi ô nhiều mã/tên cách nhau dấu phẩy."""
    return (
        Cot(nhan, field, doc=_doc_nhieu_to, ghi=_ghi_nhieu_to(TRA_TO.ghi), nhan_cu=nhan_cu, rong=20),
        Cot(nhan_ten, field, ghi=_ghi_nhieu_to(TRA_TO.ghi_ten), chi_doc=True, rong=32),
    )


def _tach_danh_sach(gt: Any, _ctx: NguCanh) -> list[str]:
    """Ô "a, b, c" → danh sách: cột `chi_nhap` đời cũ (nay là sheet con) và cột "ĐVT thêm" (mã/tên đơn
    vị, service quy tên về mã)."""
    return [t.strip() for t in str(gt or "").split(",") if t.strip()]


def _doc_so_ty_le(chu: str) -> float | None:
    """"12,5" ⇒ 12.5, "1.000" ⇒ 1000 (số kiểu Việt). Không phải số dương ⇒ None."""
    s = chu.strip().replace(" ", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return v if v > 0 and v == v and v != float("inf") else None


def doc_o_dvt_them(chu: str) -> list[tuple[str, float | None]]:
    """Ô "ĐVT thêm" → `[(chữ đơn vị, tỷ lệ hoặc None)]`. Dạng mới `thùng=15; hộp; kiện=12,5` (có `;` hoặc `=`
    thì tách bằng `;`, dấu phẩy là thập phân); dạng cũ `thùng, hộp` chỉ tên thì tách bằng dấu phẩy. Tỷ lệ
    không phải số lớn hơn 0 ⇒ `ValueError` kể rõ đơn vị."""
    s = str(chu or "").strip()
    if not s:
        return []
    phan = s.split(";") if (";" in s or "=" in s) else s.split(",")
    ra: list[tuple[str, float | None]] = []
    for p in phan:
        ten, dau, so = p.partition("=")
        ten = ten.strip()
        if not ten:
            continue
        if not dau:
            ra.append((ten, None))
            continue
        v = _doc_so_ty_le(so)
        if v is None:
            raise ValueError(f'Tỷ lệ "{so.strip()}" của đơn vị "{ten}" phải là số lớn hơn 0.')
        ra.append((ten, v))
    return ra


class _DanhSachCoTyLe(list):
    """Danh sách mã đơn vị mang theo `ty_le` của ô vừa đọc; hook `_vat_tu_truoc_khi_ghi` tách hai field."""
    ty_le: dict


def _ma_dvt(t: str, ctx: NguCanh) -> str:
    co = ctx.nho("dvt_ma", lambda: {(d.ma or "").strip().lower()
                                    for d in DonViDoRepository(ctx.db).all_rows()})
    nguoc = ctx.nho("dvt_ma_theo_ten", lambda: DonViDoRepository(ctx.db).ma_theo_ten())
    return t if t.lower() in co else nguoc.get(t.lower()) or quy_dvt(t, ctx)


def _doc_dvt_them_vat_tu(gt: Any, ctx: NguCanh) -> list[str]:
    """Ô "ĐVT thêm" của Vật tư khác: tên đơn vị kèm tỷ lệ tuỳ chọn (`thùng=15; hộp`)."""
    ra = _DanhSachCoTyLe()
    ra.ty_le = {}
    for ten, v in doc_o_dvt_them(str(gt or "")):
        ma = _ma_dvt(ten, ctx)
        ra.append(ma)
        if v is not None:
            ra.ty_le[ma] = v
    return ra


def _ghi_dvt_them_vat_tu(obj: Any, ctx: NguCanh) -> str:
    """Xuất `thùng=15; hộp`: tên đơn vị như `_ghi_dvt_them`, tỷ lệ kiểu Việt sau dấu `=`."""
    from .quy_doi_service import _so

    ty_le = getattr(obj, "ty_le_them", None) or {}
    ten = ctx.nho("dvt_ten_theo_ma", lambda: DonViDoRepository(ctx.db).ten_theo_ma())
    nguoc = ctx.nho("dvt_ma_theo_ten", lambda: DonViDoRepository(ctx.db).ma_theo_ten())
    ra = []
    for m in getattr(obj, "don_vi_them", None) or []:
        nhan = ten.get(m)
        chu = nhan if nhan and nguoc.get(nhan.strip().lower()) == m else m
        ra.append(f"{chu}={_so(ty_le[m])}" if ty_le.get(m) else chu)
    return "; ".join(ra)


def _vat_tu_truoc_khi_ghi(du_lieu: dict, _ctx: NguCanh, cu) -> dict:
    """Tách ô "ĐVT thêm" thành `don_vi_them` + `ty_le_them`. Đơn vị ghi không kèm tỷ lệ giữ tỷ lệ đang lưu
    (file đời cũ chỉ có tên); đơn vị có `=` thì thắng. Luật còn lại do `_kiem_don_vi_them` của service."""
    ds = du_lieu.get("don_vi_them")
    ty_le = getattr(ds, "ty_le", None)
    if ty_le is None:
        return du_lieu
    ds = list(ds)
    giu = {k: v for k, v in (getattr(cu, "ty_le_them", None) or {}).items() if k in ds}
    du_lieu["don_vi_them"] = ds
    du_lieu["ty_le_them"] = {**giu, **ty_le} or None
    return du_lieu


def _doc_dvt_them(gt: Any, ctx: NguCanh) -> list[str]:
    """Ô "ĐVT thêm" nhận cả nhãn lẫn mã; nhãn quy về mã ngay lúc đọc để file vừa xuất nạp lại không bị
    tính là "sửa" (so mã đang lưu với nhãn). Chữ lạ để nguyên cho service báo đúng chữ người gõ."""
    co = ctx.nho("dvt_ma", lambda: {(d.ma or "").strip().lower()
                                    for d in DonViDoRepository(ctx.db).all_rows()})
    nguoc = ctx.nho("dvt_ma_theo_ten", lambda: DonViDoRepository(ctx.db).ma_theo_ten())
    return [t if t.lower() in co else nguoc.get(t.lower()) or quy_dvt(t, ctx)
            for t in _tach_danh_sach(gt, ctx)]


def _doc_don_vi_gia(gt: Any, ctx: NguCanh) -> str:
    """Ô "Đơn vị giá" của file: chữ khớp bỏ dấu một đơn vị thì đổi ra mã, khớp nhiều đơn vị thì báo lỗi
    ô (cùng luật `TuThemDonVi.khop` với mọi đường nhập file); còn lại giữ nguyên chữ, service tra tiếp."""
    return quy_dvt(str(gt).strip(), ctx)


def _ghi_dvt_them(gt: Any, ctx: NguCanh) -> str:
    """Cột "ĐVT thêm" xuất NHÃN đơn vị ("tờ"), không phải mã thô "to" (#55, 18/10/2026). Chỉ đổi khi
    nhãn tra ngược ra đúng mã đó — nhãn trùng giữa hai đơn vị thì giữ mã, để nhập lại không lạc."""
    ten = ctx.nho("dvt_ten_theo_ma", lambda: DonViDoRepository(ctx.db).ten_theo_ma())
    nguoc = ctx.nho("dvt_ma_theo_ten", lambda: DonViDoRepository(ctx.db).ma_theo_ten())
    ra = []
    for m in gt or []:
        nhan = ten.get(m)
        ra.append(nhan if nhan and nguoc.get(nhan.strip().lower()) == m else m)
    return ", ".join(ra)


def _enum_viet(nhan_cua: dict[str, str], ten_cot: str, *, bi_danh: dict[str, str] | None = None):
    """Cặp `(doc, ghi)` cho cột MÃ enum: file xuất ra NHÃN tiếng Việt, nhập nhận cả nhãn lẫn mã gốc.

    Không phân biệt hoa/thường/dấu. Chữ lạ là lỗi kèm danh sách nhãn hợp lệ. `bi_danh` — nhãn đời
    cũ vẫn nhận.
    """
    tra = {_bo_dau(k).lower(): k for k in nhan_cua}
    tra.update({_bo_dau(v).lower(): k for k, v in nhan_cua.items()})
    tra.update({_bo_dau(k).lower(): v for k, v in (bi_danh or {}).items()})

    def doc(gt: Any, _ctx: NguCanh) -> str:
        goc = str(gt or "").strip()
        ma = tra.get(_bo_dau(goc).lower())
        if ma:
            return ma
        raise ValueError(f'{ten_cot} "{goc}" không hợp lệ — chọn: {", ".join(nhan_cua.values())}.')

    def ghi(gt: Any, _ctx: NguCanh) -> Any:
        return nhan_cua.get(gt, gt) if gt else gt

    return doc, ghi


def _bo_dau(s: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
                   if unicodedata.category(c) != "Mn")


_NHAN_NHOM = {"prepress": "Trước In", "print": "In", "finishing": "Gia công sau in",
              "other": "Dịch vụ khác"}
_NHAN_BU_HAO = {"khong": "Không bù hao", "theo_bac": "Theo bậc số lượng",
                "co_dinh": "Cộng cố định (số tờ)"}

# Chặng dòng giấy: nhãn xuất = TRAM_NHAN; nhập nhận thêm dạng ngắn ("Tờ in", "tờ nguyên").
_DOC_TRAM, _GHI_TRAM = _enum_viet(
    TRAM_NHAN, "Đơn vị", bi_danh={v: k for k, v in TRAM_NHAN_NGAN.items()})
_DOC_NHOM, _GHI_NHOM = _enum_viet(_NHAN_NHOM, "Nhóm", bi_danh={"che ban": "prepress"})
_DOC_BU_HAO, _GHI_BU_HAO = _enum_viet(_NHAN_BU_HAO, "Kiểu bù hao")
# "Khuôn bế" là chữ cũ của "Khuôn bế đứt": file xuất trước 12/12/2026 vẫn nhập được.
_BI_DANH_KHUON = {"Khuôn bế": "khuon_be"}
_DOC_LOAI_KHUON, _GHI_LOAI_KHUON = _enum_viet(NHAN_LOAI_KHUON, "Loại khuôn", bi_danh=_BI_DANH_KHUON)


def _doc_nhieu_loai_khuon(gt: Any, ctx: NguCanh) -> list[str] | None:
    """Ô "Khuôn bế đứt, Khuôn bế nổi" → danh sách mã. Trống ⇒ None (giữ nguyên khi cập nhật)."""
    manh = [m.strip() for m in str(gt or "").split(",") if m.strip()]
    return [_DOC_LOAI_KHUON(m, ctx) for m in manh] or None


def _ghi_nhieu_loai_khuon(gt: Any, ctx: NguCanh) -> str | None:
    return ", ".join(_GHI_LOAI_KHUON(m, ctx) for m in gt or []) or None


CO_ACTIVE = Cot(NHAN_TRANG_THAI, "active", kieu="bool", rong=12)
"""Cột bật/ngừng dùng. File XUẤT có CẢ dòng đã ngừng (`FALSE`) — xem `_moi_dong` để biết vì sao —
nên đổi ô này rồi nhập lại là ngừng dùng hoặc bật lại được cả hai chiều."""


# ======================================================================================
# 1 · Kho hàng
# ======================================================================================

KHO_HANG = CatalogExcelSpec(
    loai="kho_hang", tieu_de="Kho hàng", repo_cls=KhoHangRepository,
    cot=(
        Cot("Mã", "ma"),
        Cot("Tên", "ten", rong=32),
        Cot("Vị trí", "vi_tri", rong=28),
        Cot("Ghi chú", "ghi_chu", rong=32),
        CO_ACTIVE,
    ),
    # Cờ kho hàng thương mại chỉ In Hà Phương có (phân hệ `thuong_mai`, mg 0477): bày ra Excel thì bản cài
    # Sao Việt Nhật cũng thấy cột này. Đánh dấu ở form Khai báo kho.
    loai_tru=frozenset({"la_kho_thuong_mai"}),
)


# ======================================================================================
# 3 · Khuôn bế
# ======================================================================================

KHUON_BE = CatalogExcelSpec(
    loai="khuon_be", tieu_de="Khuôn & phim", repo_cls=KhuonBeRepository,
    cot=(
        Cot("Mã", "ma"),
        Cot("Tên", "ten", rong=32),
        Cot("Mã khách hàng", "khach_hang_id", doc=TRA_KHACH.doc, ghi=TRA_KHACH.ghi),
        Cot("Tên khách hàng", "khach_hang_id", ghi=TRA_KHACH.ghi_ten, chi_doc=True, rong=30),
        Cot("Loại khuôn", "loai", doc=_DOC_LOAI_KHUON, ghi=_GHI_LOAI_KHUON, nhan_cu=("Loại dao",)),
        Cot("Dài (cm)", "dai_cm", kieu="so", rong=12),
        Cot("Rộng (cm)", "rong_cm", kieu="so", rong=12),
        Cot("Phụ trách", "nguoi_phu_trach_id", doc=TRA_NGUOI.doc, ghi=TRA_NGUOI.ghi),
        Cot("Ghi chú", "ghi_chu", rong=32),
        CO_ACTIVE,
    ),
    # Máy ghi lúc lệnh làm khuôn mới (quyết định tiền "Khuôn mới"), không khai bằng file.
    loai_tru=frozenset({"lam_moi_lsx_id"}),
)


# ======================================================================================
# 7 · Đơn vị & quy đổi
# ======================================================================================


def _doc_cap(obj, ctx: NguCanh) -> list[dict]:
    """Các cặp quy đổi mà đơn vị này là VẾ TRÁI.

    Chỉ chiều đã LƯU (`tu → den`), không bày cặp ngược: `repo.find_cap` khớp hai chiều nên một cặp
    hiện ở cả hai đơn vị là mời người ta sửa hai nơi rồi hai nơi nói khác nhau.
    """
    if obj is None:
        return []
    caps = ctx.nho("don_vi:cap", lambda: ctx.svc.repo.cap_rows())
    return [{"den_ma": c.den_ma, "he_so": float(c.he_so), "ghi_chu": c.ghi_chu}
            for c in caps if c.tu_id == obj.id]


def _ap_cap(ctx: NguCanh, obj, rows: list[dict], actor_id: int | None) -> None:
    """Thay TRỌN tập cặp có vế trái là `obj` — thêm cặp mới, sửa hệ số, xoá cặp đã bỏ khỏi file."""
    svc = ctx.svc
    hien_co = {c.den_id: c for c in svc.repo.cap_rows() if c.tu_id == obj.id}
    muon: dict[int, dict] = {}
    for r in rows:
        den_ma = (r.get("den_ma") or "").strip()
        if not den_ma:
            raise ValueError("Cặp quy đổi thiếu mã đơn vị đích.")
        den = svc.repo.find_by_ma(den_ma)
        if den is None:
            raise ValueError(f'Không tìm thấy mã đơn vị "{den_ma}" (cặp quy đổi).')
        muon[den.id] = {"tu_id": obj.id, "den_id": den.id,
                        "he_so": float(r.get("he_so") or 0), "ghi_chu": r.get("ghi_chu")}

    for den_id, cu in hien_co.items():
        if den_id not in muon:
            svc.delete_cap(cu.id, actor_id=actor_id)
    for den_id, data in muon.items():
        cu = hien_co.get(den_id)
        if cu is None:
            svc.create_cap(data, actor_id=actor_id)
        elif abs(float(cu.he_so) - data["he_so"]) > 1e-9 or (cu.ghi_chu or None) != data["ghi_chu"]:
            svc.update_cap(cu.id, data, actor_id=actor_id)


DON_VI_DO = CatalogExcelSpec(
    loai="don_vi_do", tieu_de="Đơn vị đo", repo_cls=DonViDoRepository,
    cot=(
        Cot("Mã", "ma"),
        Cot("Tên", "ten", rong=28),
        Cot("Ghi chú", "ghi_chu", rong=32),
        CO_ACTIVE,
    ),
    sheets_con=(
        # Cặp quy đổi là bảng RIÊNG (`don_vi_quy_doi`), không phải field của `DonViDoIn` — nên đi
        # đường `ap_dung` thay vì `_gan_con`.
        SheetCon(
            "Các cặp quy đổi", thu_tu=False,
            cot=(
                Cot("Mã đơn vị đích", "den_ma", rong=18),
                Cot("Hệ số", "he_so", kieu="so", rong=16),
                Cot("Ghi chú", "ghi_chu", rong=32),
            ),
            doc_hien_co=_doc_cap, ap_dung=_ap_cap,
        ),
    ),
    # Không có ô nhập trên form (15/10/2026) — bày ra Excel là mời sửa thứ không ai thấy ở màn; cột vắng mặt khi nhập thì giữ nguyên giá trị cũ.
    loai_tru=frozenset({"dung_lam_toc_do", "hieu_luc_tu", "ho"}),
)


# ======================================================================================
# 8-11 · Vật liệu kho: Chủng loại giấy · Giấy · Vật tư khác · Thành phẩm
# ======================================================================================


_DOC_LOAI_ENUM, _GHI_LOAI_GIAY = _enum_viet(NHAN_LOAI_GIAY, "Loại")


def _DOC_LOAI_GIAY(gt: Any, ctx: NguCanh) -> str:
    """Ô Loại trống = Giấy (file cũ chưa có cột vẫn nhập được)."""
    return _DOC_LOAI_ENUM(gt, ctx) if str(gt or "").strip() else LOAI_GIAY


def _giay_truoc_khi_ghi(du_lieu: dict, _ctx: NguCanh, _cu) -> dict:
    """Ô Đơn giá trống = 0, như form (`routers/vat_lieu_kho._giu_gia_giay`). `GiayIn.don_gia` nhận
    None để router GIỮ giá cũ cho người bị che giá — Excel không qua bước đó, None đi thẳng xuống
    cột NOT NULL và nổ 500 (28/10/2026)."""
    if "don_gia" in du_lieu and du_lieu["don_gia"] is None:
        du_lieu["don_gia"] = 0
    return du_lieu


GIAY = CatalogExcelSpec(
    loai="giay", tieu_de="Giấy", repo_cls=_GiayRepo,
    cot=(
        Cot("Mã", "ma"),
        Cot("Tên", "ten", rong=32),
        Cot("Định lượng (gsm)", "gsm", kieu="nguyen", rong=16),
        Cot("Loại", "loai", rong=10, doc=_DOC_LOAI_GIAY, ghi=_GHI_LOAI_GIAY),
        Cot("Đơn vị giá", "don_vi_gia", rong=14, doc=_doc_don_vi_gia),
        Cot("ĐVT thêm", "don_vi_them", rong=16, doc=_doc_dvt_them, ghi=_ghi_dvt_them),
        Cot("Đơn giá", "don_gia", kieu="so", rong=16),
        Cot("Ghi chú", "ghi_chu", rong=32),
        Cot("Công thức giá", "cong_thuc_gia", rong=36),
        CO_ACTIVE,
    ),
    # Không có ô nhập trên form (15/10/2026) — bày ra Excel là mời sửa thứ không ai thấy ở màn; cột vắng mặt khi nhập thì giữ nguyên giá trị cũ.
    loai_tru=frozenset({"caliper_micron", "gia_thi_truong", "kho_tinh_gia", "tho"}),
    truoc_khi_ghi=_giay_truoc_khi_ghi,
    cot_don_vi=("Đơn vị giá", "ĐVT thêm"),
)

VAT_TU = CatalogExcelSpec(
    loai="vat_tu", tieu_de="Vật tư khác", repo_cls=_VatTuRepo,
    cot=(
        Cot("Mã", "ma"),
        Cot("Tên", "ten", rong=32),
        Cot("Đơn vị giá", "don_vi_gia", rong=14, doc=_doc_don_vi_gia),
        Cot("ĐVT thêm", "don_vi_them", rong=24, doc=_doc_dvt_them_vat_tu, ghi_dong=_ghi_dvt_them_vat_tu),
        Cot("Ghi chú", "ghi_chu", rong=32),
        CO_ACTIVE,
    ),
    # Không có ô nhập trên form (15/10/2026) — bày ra Excel là mời sửa thứ không ai thấy ở màn; cột vắng mặt khi nhập thì giữ nguyên giá trị cũ.
    # `ty_le_them` đi cùng cột "ĐVT thêm" (`thùng=15; hộp`), không có cột riêng.
    loai_tru=frozenset({"cong_thuc_gia", "cong_thuc_dinh_muc", "don_gia", "ty_le_them"}),
    truoc_khi_ghi=_vat_tu_truoc_khi_ghi,
    cot_don_vi=("Đơn vị giá", "ĐVT thêm"),
)

THANH_PHAM = CatalogExcelSpec(
    loai="thanh_pham", tieu_de="Thành phẩm", repo_cls=_ThanhPhamRepo,
    cot=(
        Cot("Mã", "ma"),
        # `ma` KHÔNG sửa được (repo gỡ khỏi payload update: mã đã nằm trong lô tồn và phiếu ghi
        # sổ) — nhưng vẫn phải có cột, vì nó là KHOÁ khớp dòng. `customer_id` cố ý vắng mặt: từ
        # mg 0228 thành phẩm không còn thuộc về khách, cột chỉ còn để tra lịch sử.
        Cot("Tên", "ten", rong=32),
        Cot("Đơn vị giá", "don_vi_gia", rong=14, doc=_doc_don_vi_gia),
        Cot("Ghi chú", "ghi_chu", rong=32),
        CO_ACTIVE,
    ),
    cot_don_vi=("Đơn vị giá",),
)


# Hàng thương mại (13/11/2026, chỉ In Hà Phương — phân hệ `thuong_mai`). Giá bán khai theo TỪNG ĐVT nên
# gói vào MỘT ô "Giá bán" dạng `hộp: 150000; cái: 15000`; ô chỉ có một con số là giá của Đơn vị giá — đủ
# cho hàng một đơn vị, mà file mẫu điền tay cũng dễ. Giá bán là tiền: người không có ô Xem giá của màn
# nhận file KHÔNG có cột này (router chọn `HANG_THUONG_MAI_KHONG_GIA`), nhập vào cũng không đụng giá.

_KHOA_DVT_GOC = ""
"""Khoá tạm cho "giá của Đơn vị giá" khi ô chỉ có con số — `_htm_truoc_khi_ghi` đổi sang mã đơn vị."""


def _so_tien(chu: str) -> int:
    so = "".join(ch for ch in chu if ch.isdigit())
    if not so:
        raise ValueError(f'Giá bán "{chu.strip()}" không phải số.')
    return int(so)


def _doc_gia_ban(gt: Any, ctx: NguCanh) -> dict[str, int]:
    """`hộp: 150000; cái: 15000` → `{mã: giá}`; ô một con số → giá của Đơn vị giá. ĐVT nhận cả mã lẫn
    tên. Dấu chấm/phẩy ngăn nghìn bỏ qua (giá là đồng nguyên)."""
    if isinstance(gt, (int, float)) and not isinstance(gt, bool):
        return {_KHOA_DVT_GOC: int(round(gt))}
    chu = str(gt).strip()
    if ":" not in chu:
        return {_KHOA_DVT_GOC: _so_tien(chu)}
    co = ctx.nho("dvt_ma", lambda: {(d.ma or "").strip().lower()
                                    for d in DonViDoRepository(ctx.db).all_rows()})
    nguoc = ctx.nho("dvt_ma_theo_ten", lambda: DonViDoRepository(ctx.db).ma_theo_ten())
    ra: dict[str, int] = {}
    for manh in chu.split(";"):
        if not manh.strip():
            continue
        if ":" not in manh:
            raise ValueError(f'Giá bán "{manh.strip()}" thiếu đơn vị — viết dạng "hộp: 150000; cái: 15000".')
        dvt, gia = manh.split(":", 1)
        dvt = dvt.strip().lower()
        ma = dvt if dvt in co else nguoc.get(dvt)
        if not ma:
            ma = quy_dvt(dvt, ctx)
            ma = ma if ma.lower() in co else None
        if not ma:
            raise ValueError(f'Đơn vị "{dvt}" ở cột Giá bán không có trong danh mục Đơn vị.')
        ra[ma.lower()] = _so_tien(gia)
    return ra


def _ghi_gia_ban(gt: Any, ctx: NguCanh) -> str | None:
    """`{mã: giá}` → `hộp: 150000; cái: 15000` (nhãn đơn vị như cột ĐVT thêm)."""
    if not gt:
        return None
    ten = ctx.nho("dvt_ten_theo_ma", lambda: DonViDoRepository(ctx.db).ten_theo_ma())
    nguoc = ctx.nho("dvt_ma_theo_ten", lambda: DonViDoRepository(ctx.db).ma_theo_ten())
    ra = []
    for m, gia in gt.items():
        nhan = ten.get(m)
        nhan = nhan if nhan and nguoc.get(nhan.strip().lower()) == m else m
        ra.append(f"{nhan}: {int(gia)}")
    return "; ".join(ra)


def _ma_dvt(gt: Any, ctx: NguCanh) -> str:
    """Tên hoặc mã đơn vị → mã viết thường (ô Đơn vị giá nhận cả tên; service đổi sau, mà giá phải khớp mã)."""
    chu = str(gt or "").strip().lower()
    co = ctx.nho("dvt_ma", lambda: {(d.ma or "").strip().lower()
                                    for d in DonViDoRepository(ctx.db).all_rows()})
    if chu in co:
        return chu
    nguoc = ctx.nho("dvt_ma_theo_ten", lambda: DonViDoRepository(ctx.db).ma_theo_ten())
    return (nguoc.get(chu) or quy_dvt(chu, ctx)).lower()


def _htm_truoc_khi_ghi(du_lieu: dict, ctx: NguCanh, cu) -> dict:
    gia = du_lieu.get("gia_ban_theo_dvt")
    if gia and _KHOA_DVT_GOC in gia:
        goc = du_lieu.get("don_vi_gia") if "don_vi_gia" in du_lieu else getattr(cu, "don_vi_gia", None)
        if not goc:
            raise ValueError("Giá bán chỉ có con số mà dòng chưa có Đơn vị giá — điền Đơn vị giá, "
                             'hoặc viết rõ dạng "cái: 15000".')
        gia = dict(gia)
        gia[_ma_dvt(goc, ctx)] = gia.pop(_KHOA_DVT_GOC)
        du_lieu = {**du_lieu, "gia_ban_theo_dvt": gia}
    if gia:
        # Form bỏ lặng giá của ĐVT mặt hàng không khai; từ file thì phải báo, không người ta tưởng đã nhập.
        goc = du_lieu.get("don_vi_gia") if "don_vi_gia" in du_lieu else getattr(cu, "don_vi_gia", None)
        them = du_lieu.get("don_vi_them") if "don_vi_them" in du_lieu else getattr(cu, "don_vi_them", None)
        khai = {_ma_dvt(u, ctx) for u in [goc, *(them or [])] if u}
        la = [k for k in gia if k not in khai]
        if la:
            ten = ctx.nho("dvt_ten_theo_ma", lambda: DonViDoRepository(ctx.db).ten_theo_ma())
            nhan = ", ".join(next((t for m, t in ten.items() if m.lower() == k), k) for k in la)
            raise ValueError(f"Giá bán có đơn vị {nhan} mà mặt hàng không khai — thêm vào Đơn vị giá "
                             "hoặc ĐVT thêm.")
    return du_lieu


_COT_HTM = (
    Cot("Mã", "ma"),
    Cot("Tên", "ten", rong=32),
    Cot("Đơn vị giá", "don_vi_gia", rong=14, doc=_doc_don_vi_gia),
    Cot("ĐVT thêm", "don_vi_them", rong=16, doc=_doc_dvt_them, ghi=_ghi_dvt_them),
)
_COT_HTM_CUOI = (
    Cot("Ghi chú", "ghi_chu", rong=32),
    CO_ACTIVE,
)

HANG_THUONG_MAI = CatalogExcelSpec(
    loai="hang_thuong_mai", tieu_de="Hàng thương mại", repo_cls=_HangThuongMaiRepo,
    cot=(*_COT_HTM,
         Cot("Giá bán", "gia_ban_theo_dvt", rong=30, doc=_doc_gia_ban, ghi=_ghi_gia_ban),
         *_COT_HTM_CUOI),
    truoc_khi_ghi=_htm_truoc_khi_ghi,
    cot_don_vi=("Đơn vị giá", "ĐVT thêm", "Giá bán"),
)

HANG_THUONG_MAI_KHONG_GIA = CatalogExcelSpec(
    loai="hang_thuong_mai", tieu_de="Hàng thương mại", repo_cls=_HangThuongMaiRepo,
    cot=(*_COT_HTM, *_COT_HTM_CUOI),
    # Người không có ô Xem giá: không xuất giá, nhập vào không đụng giá.
    loai_tru=frozenset({"gia_ban_theo_dvt"}),
    cot_don_vi=("Đơn vị giá", "ĐVT thêm"),
)


# ======================================================================================
# 12 · Công đoạn
# ======================================================================================

def _giu_bac_bu_hao(obj, _ctx: NguCanh) -> list[dict]:
    """Bậc bù hao ĐANG CÓ — gán lại khi file KHÔNG có sheet đó (22/09/2026).

    Khác hai hàm dưới: cột JSON này không bị `_sau_gan` xoá, nhưng `kieu_bu_hao` thì được
    `_mac_dinh_tu_ban_ghi` mồi lại (ô vô hướng) còn danh sách bậc thì không — thành ra payload nói
    "theo bậc" mà không kèm bậc nào, và `_kiem_bac_bu_hao` chặn đúng như nó phải chặn. Nhập một
    file chỉ sửa TÊN công đoạn mà ăn lỗi "phải khai ít nhất một bậc" là vô lý với người dùng.
    """
    return [{"sl_den": b.get("sl_den"), "gia_tri": b.get("gia_tri"), "don_vi": b.get("don_vi")}
            for b in (getattr(obj, "bac_bu_hao", None) or [])]


def _giu_may_cong_doan(obj, _ctx: NguCanh) -> list[dict]:
    """Máy của công đoạn ĐANG CÓ — ghi lại y nguyên khi sheet vắng (`_ghi_may` upsert, không xoá
    dòng nào, nên đây chỉ giữ thứ tự)."""
    return [{"may_id": m.may_id, "cong_thuc_gia": m.cong_thuc_gia}
            for m in (getattr(obj, "may_lam_duoc", None) or [])]


def _cong_doan_truoc_khi_ghi(du_lieu: dict, _ctx: NguCanh, cu) -> dict:
    """Giữ `che_do_tinh` / `pricing_basis` — hai ô KHÔNG có trên màn nhưng `_validate` bắt buộc.

    Màn hiện tại luôn ép `theo_san_luong` + `per_other` ("CHỈ TÍNH THEO CÔNG THỨC"). Ở đây chỉ điền
    khi bản ghi CHƯA có giá trị: ép cứng là lặng lẽ đổi cấu hình của những dòng khai đường khác,
    và mỗi lần nhập lại một file không sửa gì cũng thành "cập nhật".
    """
    du_lieu.setdefault("che_do_tinh", getattr(cu, "che_do_tinh", None) or "theo_san_luong")
    du_lieu.setdefault("pricing_basis", getattr(cu, "pricing_basis", None) or "per_other")
    return du_lieu


CONG_DOAN = CatalogExcelSpec(
    loai="cong_doan", tieu_de="Công đoạn", repo_cls=CongDoanRepository,
    cot=(
        Cot("Mã", "ma"),
        Cot("Tên", "ten", rong=32),
        Cot("Nhóm", "nhom", doc=_DOC_NHOM, ghi=_GHI_NHOM, rong=18),
        Cot("Đơn vị vào", "don_vi_vao", doc=_DOC_TRAM, ghi=_GHI_TRAM, rong=24),
        Cot("Đơn vị ra", "don_vi_ra", doc=_DOC_TRAM, ghi=_GHI_TRAM, rong=24),
        Cot("Công thức giá", "cong_thuc_gia", rong=36),
        Cot("Kiểu bù hao", "kieu_bu_hao", doc=_DOC_BU_HAO, ghi=_GHI_BU_HAO, rong=22),
        Cot("Số tờ bù hao", "so_to_bu_hao", kieu="nguyen", rong=16),
        # NHIỀU tổ (mg `0312`): "PB012, PB013" — tổ đầu là mặc định của bước lệnh.
        *_cot_nhieu_to(nhan="Mã tổ phụ trách", nhan_ten="Tên tổ phụ trách",
                       nhan_cu=("Tổ phụ trách",)),
        Cot("Cần dụng cụ", "requires_tooling", kieu="bool", rong=14),
        Cot("Loại khuôn", "tooling_types", doc=_doc_nhieu_loai_khuon, ghi=_ghi_nhieu_loai_khuon,
            rong=30, nhan_cu=("Loại dụng cụ",)),
        Cot("Ghi chú", "ghi_chu", rong=32),
        CO_ACTIVE,
    ),
    sheets_con=(
        # Bậc bù hao: SHEET CON chứ không nén vào một ô JSON — đây chính là thứ người ta mở
        # file Excel ra để sửa. Mỗi bậc chỉ khai MỐC TRÊN; "Đến SL" để TRỐNG = bậc vô hạn, và nó
        # phải là dòng CUỐI (`cong_doan_service._kiem_bac_bu_hao` soi lại y như khi lưu ở màn).
        SheetCon(
            "Bậc bù hao", field="bac_bu_hao",
            cot=(
                Cot("Đến SL", "sl_den", kieu="nguyen", rong=14),
                Cot("Giá trị", "gia_tri", kieu="so", rong=14),
                Cot("Đơn vị", "don_vi", rong=12),
            ),
            giu_khi_vang=_giu_bac_bu_hao,
        ),
        # Sheet "Vật tư công đoạn" GỠ 12/12/2026 cùng tab Vật tư của công đoạn: thôi có vật tư mặc định.
        # Máy của công đoạn đi theo TỔ đã tick (mg `0435`) — sheet chỉ còn là chỗ sửa công thức
        # giờ/giá theo máy. Dòng của máy ngoài phạm vi tổ bị bỏ qua khi nhập (`_ghi_may`).
        SheetCon(
            "Máy của công đoạn", field="may_lam_duoc",
            cot=(
                Cot("Mã máy", "may_id", doc=TRA_MAY.doc, ghi=TRA_MAY.ghi, rong=22),
                # "Công thức giờ chạy" GỠ 08/11/2026 (bỏ tốc độ máy): vắng cột thì câu cũ giữ nguyên.
                Cot("Công thức giá", "cong_thuc_gia", rong=36),
            ),
            giu_khi_vang=_giu_may_cong_doan,
        ),
    ),
    truoc_khi_ghi=_cong_doan_truoc_khi_ghi,
    # Hai ô này KHÔNG có trên màn: `rebuildCatalogConfigs.tsx` luôn ép `theo_san_luong`+`per_other`
    # ("CHỈ TÍNH THEO CÔNG THỨC"). Bày ra Excel là mở lại một cách tính mà UI đã bỏ.
    loai_tru=frozenset({
        "che_do_tinh", "pricing_basis", "allowed_defect_abs", "allowed_defect_pct",
        "first_unit_floor", "inline_flag", "khoan_ghi_theo", "min_charge", "nang_suat",
        "rate_tiers", "run_rate", "setup_cost", "setup_time", "size_tiers", "spoilage_pct",
        "ten_hien_thi",
        # Gỡ 22/10/2026: máy của công đoạn đi theo tổ, nhóm máy thôi lọc — cột còn, không ai đọc.
        "nhom_may_cho_phep",
    }),
)


# ======================================================================================
# 13 · Máy & thiết bị
# ======================================================================================

# `chuan_bi_khoan` thôi là khoá "biết" từ 08/11/2026 (bỏ tốc độ máy): nó đi theo sheet ẩn để
# round-trip không mất, không còn sheet "Khoản chuẩn bị" mời khai.
_KHOA_JSON_BIET = ("lich_bao_tri",)


def _doc_nhom_may(_obj, ctx: NguCanh) -> list[dict]:
    from ..repositories.may_thiet_bi_repo import NhomMayRepository

    rows = ctx.nho("nhom_may", lambda: NhomMayRepository(ctx.db).list_active())
    return [{"ten": r.ten} for r in rows]


def _ap_nhom_may(ctx: NguCanh, _obj, rows: list[dict], _actor_id: int | None) -> None:
    """THÊM nhóm máy còn thiếu. CỐ Ý không xoá nhóm vắng mặt trong file.

    Nhóm máy là mỏ neo của bình bài + tính giá (`NhomMayService.delete` chặn nhóm hệ thống và nhóm
    còn máy/công đoạn dùng). Một file Excel thiếu vài dòng không phải là ý định xoá cấu hình mà
    hai màn khác đang bám vào — muốn bỏ thì bỏ ngay tại ô Nhóm máy, nơi có câu chặn giải thích.
    """
    from ..repositories.may_thiet_bi_repo import NhomMayRepository
    from .may_thiet_bi_service import MayThietBiDuplicate, NhomMayService

    svc = NhomMayService(NhomMayRepository(ctx.db))
    dang_co = {(r.ten or "").strip().lower() for r in svc.list()}
    for r in rows:
        ten = (r.get("ten") or "").strip()
        if not ten or ten.lower() in dang_co:
            continue
        try:
            svc.create(ten)
        except MayThietBiDuplicate:
            pass          # nhóm đã có (khác hoa/thường) — không phải lỗi của người nhập
        dang_co.add(ten.lower())


def _doc_hang_muc(obj, _ctx: NguCanh) -> list[dict]:
    goi = ((getattr(obj, "fields_theo_loai", None) or {}).get("lich_bao_tri")) or []
    return [
        {"goi_id": g.get("id"), "id": hm.get("id"), "ten": hm.get("ten")}
        for g in goi if isinstance(g, dict)
        for hm in (g.get("hang_muc") or []) if isinstance(hm, dict)
    ]


def _gop_hang_muc(du_lieu: dict, rieng: dict, _ctx: NguCanh) -> None:
    """Nối sheet "Hạng mục bảo trì" vào đúng gói bảo trì (khoá: Mã gói)."""
    dong = rieng.get("Hạng mục bảo trì")
    if dong is None:
        return
    theo_goi: dict[Any, list[dict]] = {}
    for r in dong:
        theo_goi.setdefault(r.get("goi_id"), []).append(
            {"id": r.get("id"), "ten": r.get("ten")})
    tui = du_lieu.get("fields_theo_loai") or {}
    for g in tui.get("lich_bao_tri") or []:
        g["hang_muc"] = theo_goi.get(g.get("id"), [])


#: Khoá của gói bảo trì KHÔNG có ô trên form và không có cột Excel — nhập thay trọn danh sách gói
#: thì phải chép lại từ gói cũ cùng mã, không thì mất.
_KHOA_GOI_AN = ("dung_phut", "lan_cuoi")


def _may_truoc_khi_ghi(du_lieu: dict, _ctx: NguCanh, cu) -> dict:
    """Cấp mã cho gói bảo trì / hạng mục mới khai trong Excel.

    Mã gói (`hm-...`) là NEO của phiếu bảo trì (`ky_thuat_bao_tri.goi_id`): gói cũ giữ NGUYÊN mã đã
    có, chỉ dòng để trống mới được cấp mã. Bỏ trống rồi tự sinh là đúng ý người khai — họ thêm một
    gói mới, chứ không phải đổi tên gói cũ.
    """
    tui = du_lieu.get("fields_theo_loai")
    if not isinstance(tui, dict):
        return du_lieu
    cu_theo_ma = {g.get("id"): g for g in ((getattr(cu, "fields_theo_loai", None) or {})
                                           .get("lich_bao_tri") or []) if isinstance(g, dict)}
    n = 0
    for g in tui.get("lich_bao_tri") or []:
        if not isinstance(g, dict):
            continue
        goi_cu = cu_theo_ma.get(g.get("id")) or {}
        for khoa in _KHOA_GOI_AN:
            if khoa in goi_cu and khoa not in g:
                g[khoa] = goi_cu[khoa]
        if not g.get("id"):
            n += 1
            g["id"] = f"hm-x{n}-{(du_lieu.get('ma') or '').lower()}"
        for i, hm in enumerate(g.get("hang_muc") or [], start=1):
            if isinstance(hm, dict) and not hm.get("id"):
                hm["id"] = f"{g['id']}-{i}"
    return du_lieu


def _khoa_la(obj, _ctx: NguCanh) -> dict:
    """Khoá trong `fields_theo_loai` mà workbook KHÔNG diễn giải — giữ để round-trip không mất."""
    tui = getattr(obj, "fields_theo_loai", None) or {}
    return {k: v for k, v in tui.items() if k not in _KHOA_JSON_BIET}


def _gop_khoa_la(du_lieu: dict, giu: dict, _ctx: NguCanh) -> None:
    tui = du_lieu.get("fields_theo_loai")
    tui = dict(tui) if isinstance(tui, dict) else {}
    for k, v in giu.items():
        if k not in _KHOA_JSON_BIET:
            tui[k] = v
    du_lieu["fields_theo_loai"] = tui


MAY_THIET_BI = CatalogExcelSpec(
    loai="may_thiet_bi", tieu_de="Máy thiết bị", repo_cls=MayThietBiRepository,
    cot=(
        Cot("Mã", "ma"),
        Cot("Tên", "ten", rong=32),
        Cot("Loại máy", "loai_may", rong=18),
        # Tổ đứng máy (mg `0435`): NHIỀU tổ, "PB012, PB013".
        *_cot_nhieu_to(field="to_ids", nhan="Mã tổ đứng máy", nhan_ten="Tổ đứng máy"),
        Cot("Hãng sản xuất", "hang_san_xuat", rong=20),
        Cot("Model", "model", rong=18),
        Cot("Số seri", "so_seri", rong=18),
        Cot("Ghi chú", "ghi_chu", rong=32),
        # Tốc độ, đơn vị tốc độ, thời gian canh máy GỠ 08/11/2026 (bỏ tốc độ máy). Cột DB giữ;
        # file cũ còn các cột đó vẫn nhập được, cột lạ bị bỏ qua nên số trong DB nằm nguyên.
        CO_ACTIVE,
        # Cột đời cũ: cả túi JSON trong MỘT ô. Nay tách thành ba sheet đọc được; sheet con áp SAU
        # nên file mới thắng, file cũ vẫn nhập được nguyên trạng.
        Cot("Field theo loại (JSON)", "fields_theo_loai", kieu="json", chi_nhap=True),
    ),
    sheets_con=(
        SheetCon("Nhóm máy", toan_cuc=True, thu_tu=False,
                 cot=(Cot("Tên nhóm", "ten", rong=24),),
                 doc_hien_co=_doc_nhom_may, ap_dung=_ap_nhom_may),
        SheetCon(
            "Gói bảo trì", trong_json=("fields_theo_loai", "lich_bao_tri"),
            cot=(
                # GIỮ NGUYÊN mã gói khi sửa — phiếu bảo trì neo vào nó (`ky_thuat_bao_tri.goi_id`).
                # Thêm gói MỚI thì tự gõ một mã bất kỳ (để trống hệ cũng cấp, nhưng khi đó sheet
                # "Hạng mục bảo trì" không biết móc vào gói nào).
                Cot("Mã gói", "id", rong=22),
                Cot("Việc", "viec", rong=30),
                Cot("Chu kỳ số", "so", kieu="nguyen", rong=14),
                Cot("Chu kỳ đơn vị", "don_vi", rong=16),
                Cot("Ngày bắt đầu", "ngay_bat_dau", rong=16),
            ),
        ),
        SheetCon(
            "Hạng mục bảo trì", rieng=True,
            khoa_phu=(Cot("Mã gói", "goi_id", rong=22),),
            cot=(
                Cot("Mã hạng mục", "id", rong=22),
                Cot("Tên hạng mục", "ten", rong=32),
            ),
            doc_hien_co=_doc_hang_muc,
        ),
    ),
    gop_con=_gop_hang_muc,
    truoc_khi_ghi=_may_truoc_khi_ghi,
    sheet_an=_khoa_la,
    gop_an=_gop_khoa_la,
    # Không có ô nhập trên form (15/10/2026) — bày ra Excel là mời sửa thứ không ai thấy ở màn; cột vắng mặt khi nhập thì giữ nguyên giá trị cũ.
    loai_tru=frozenset({
        "duoi_thang_mau_mm", "kho_kem_dai", "kho_kem_rong", "kho_max_dai", "kho_max_rong",
        "kho_min_dai", "kho_min_rong", "le_hong_mm", "nhip_giay_mm", "vung_in_dai",
        "vung_in_rong",
        # Bỏ tốc độ máy 08/11/2026: cột DB còn, Excel thôi bày.
        "toc_do", "toc_do_min", "toc_do_max", "don_vi_toc_do", "makeready_time_default",
    }),
)


# ======================================================================================
# Xe giao hàng — biển số + tải trọng + mức khoán km
# ======================================================================================

XE = CatalogExcelSpec(
    loai="xe", tieu_de="Xe giao hàng", repo_cls=XeRepository,
    cot=(
        # Nhãn phải đúng chữ "Mã": `catalog_excel.py` tra cột khoá theo `NHAN_MA` và từ chối file
        # thiếu nó. Trên màn thì ô này hiện là "Biển số" — đây chỉ là nhãn trong file Excel.
        Cot("Mã", "ma", rong=18),
        Cot("Tên xe", "ten", rong=28),
        Cot("Tải trọng (tấn)", "tai_trong", kieu="so", rong=16),
        # Ghi TÊN mức. Có cột này từ 14/09/2026 khi mức thành BẮT BUỘC: không có thì mọi dòng nhập
        # xe mới đều bị chặn, file Excel thành vô dụng. Gán mức qua file chỉ đổi giá của ĐÚNG xe đó.
        Cot("Mức khoán km", "muc_khoan_km_id", doc=TRA_MUC_KM.doc, ghi=TRA_MUC_KM.ghi, rong=24),
        Cot("Ghi chú", "ghi_chu", rong=32),
        CO_ACTIVE,
    ),
)


# ======================================================================================
# Sổ đăng ký — router tra spec theo `ten` của màn
# ======================================================================================

SPECS: dict[str, CatalogExcelSpec] = {
    s.loai: s for s in (
        KHO_HANG, KHUON_BE,
        DON_VI_DO, GIAY, VAT_TU, THANH_PHAM, CONG_DOAN, MAY_THIET_BI, XE,
    )
}
