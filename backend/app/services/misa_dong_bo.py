"""Nhập / xuất qua lại với MISA — năm file chắc chắn (docs/spec-dong-bo-misa.md, 30/11/2026).

Khuôn file nằm ở `services/misa_excel.py`; ở đây là nghiệp vụ.

Chủ dự án chốt 30/11/2026 ("Miễn, giữ nguyên MISA"): dòng nhập từ MISA ĐI THẲNG, không qua rào của
form nhập tay (NCC bắt email, người liên hệ, nhóm, điện thoại 10 số, MST không trùng, tên không
trùng; khách bắt MST 10/13 số). Dữ liệu giữ nguyên văn, kể cả dấu cách đầu mã: MISA coi " CT-247" và
"CT-247" là hai đối tượng. Form vẫn giữ rào cũ khi tạo / sửa tay.

Luật chung của mọi lượt nhập:
  • Mã là khoá, so ĐÚNG NGUYÊN VĂN. Có mã trong phần mềm ⇒ sửa, chưa có ⇒ tạo mới mang đúng mã đó.
  • Cả file là MỘT giao dịch. Còn một dòng lỗi thì không ghi gì. Xem trước chạy y lượt thật rồi
    rollback, nên con số xem trước là số thật.
  • Dòng không đổi gì thì không đụng, không đẻ nhật ký.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session

from ..models.cong_no_so_du import CongNoSoDu
from ..models.customer import STATUS_ACTIVE, STATUS_INACTIVE, Customer
from ..models.purchase import SUPPLIER_ACTIVE, SUPPLIER_INACTIVE, Supplier
from ..models.vat_lieu_kho import GiayNguyen, VatTuInAn
from ..repositories.audit_repo import AuditLogRepository
from ..repositories.don_vi_do_repo import DonViDoRepository
from ..repositories.misa_repo import MisaRepository
from . import misa_excel as mx
from .don_vi_tu_them import TuThemDonVi
from .nhat_ky_danh_muc import ACTION_SUA, ACTION_TAO

PHAN_HE_THU = "phai_thu"
PHAN_HE_TRA = "phai_tra"

NHAN_MA_KHACH, NHAN_TEN_KHACH = "Mã khách hàng", "Tên khách hàng"
NHAN_MA_NCC, NHAN_TEN_NCC = "Mã nhà cung cấp", "Tên nhà cung cấp"

#: Nhãn nhật ký cho lượt nhập số dư (đăng ký ở `audit_registry.py`).
ACTION_NHAP_SO_DU = "nhap_so_du_misa"
#: Nhóm cho mặt hàng chưa từng có lô nào trong kho — MISA không có, phần mềm thì có.
NHOM_CHUA_VAO_KHO = "Chưa vào kho"


@dataclass
class DongBao:
    dong: int
    ly_do: str


@dataclass
class KetQua:
    tong_dong: int = 0
    tao_moi: int = 0
    cap_nhat: int = 0
    khong_doi: int = 0
    da_ghi: bool = False
    loi: list[DongBao] = field(default_factory=list)
    canh_bao: list[DongBao] = field(default_factory=list)
    # Riêng số dư công nợ.
    ngay: date | None = None
    tong_no: int = 0
    tong_co: int = 0
    thay_cu: int = 0

    @property
    def hop_le(self) -> bool:
        return not self.loi


def _chot(repo: MisaRepository, kq: KetQua, ghi: bool) -> KetQua:
    if ghi:
        repo.commit()
        kq.da_ghi = True
    else:
        repo.rollback()
    return kq


def _trung_ma(dong: list, kq: KetQua) -> set[str]:
    """Mã nằm ở nhiều dòng ⇒ lỗi từng dòng. Trả tập mã bị trùng."""
    cho: dict[str, list[int]] = {}
    for d in dong:
        cho.setdefault(d.ma, []).append(d.dong)
    trung = {m for m, ds in cho.items() if len(ds) > 1}
    for m in trung:
        for so in cho[m]:
            kq.loi.append(DongBao(so, f'Mã "{m}" nằm ở nhiều dòng ({", ".join(map(str, cho[m]))}).'))
    return trung


#: (thuộc tính dòng file, cột model, nhãn, độ dài tối đa)
_COT_DOI_TUONG = (
    ("ten", "name", "Tên", 255),
    ("dia_chi", "address", "Địa chỉ", 500),
    ("mst", "tax_code", "Mã số thuế", 20),
    ("dien_thoai", "phone", "Điện thoại", 100),
    ("nhom", "nhom_misa", "Nhóm KH, NCC", 255),
    ("chi_nhanh", "chi_nhanh_misa", "Chi nhánh", 255),
)


def _gia_tri_doi_tuong(d: mx.DongDoiTuong, kq: KetQua) -> dict | None:
    hong = len(kq.loi)
    if len(d.ma) > 50:
        kq.loi.append(DongBao(d.dong, f"Mã dài quá 50 ký tự ({len(d.ma)})."))
    if not d.ten.strip():
        kq.loi.append(DongBao(d.dong, "Chưa có tên."))
    gia: dict = {}
    for thuoc, cot, nhan, tran in _COT_DOI_TUONG:
        v = getattr(d, thuoc)
        if len(v) > tran:
            kq.loi.append(DongBao(d.dong, f"{nhan} dài quá {tran} ký tự ({len(v)})."))
        gia[cot] = v or None
    return None if len(kq.loi) > hong else gia


# ═══════════════════════════════════════════════════════════════════════════════════
# khách hàng
# ═══════════════════════════════════════════════════════════════════════════════════
def nhap_khach(db: Session, du_lieu: bytes, *, actor, id_trong_pham_vi: set[int] | None,
               ghi: bool) -> KetQua:
    """`id_trong_pham_vi=None` ⇒ người nhập thấy mọi khách. Khác None ⇒ mã trỏ vào khách ngoài
    phạm vi là lỗi (cùng câu với mã của người khác, không lộ ai đang giữ)."""
    dong = mx.doc_danh_sach(du_lieu, nhan_ma=NHAN_MA_KHACH, nhan_ten=NHAN_TEN_KHACH)
    repo, audit = MisaRepository(db), AuditLogRepository(db)
    kq = KetQua(tong_dong=len(dong))
    trung = _trung_ma(dong, kq)
    co = repo.khach_theo_ma()
    ke_hoach: list[tuple[mx.DongDoiTuong, Customer | None, dict]] = []
    for d in dong:
        if d.ma in trung:
            continue
        gia = _gia_tri_doi_tuong(d, kq)
        if gia is None:
            continue
        kh = co.get(d.ma)
        if kh is not None and id_trong_pham_vi is not None and kh.id not in id_trong_pham_vi:
            kq.loi.append(DongBao(d.dong, f'Mã "{d.ma}" đã có và không thuộc phạm vi bạn phụ trách.'))
            continue
        if d.ngung:
            gia["status"] = STATUS_INACTIVE
        elif kh is not None and kh.status == STATUS_INACTIVE:
            gia["status"] = STATUS_ACTIVE
        ke_hoach.append((d, kh, gia))
    if kq.loi:
        return kq

    try:
        for d, kh, gia in ke_hoach:
            if kh is None:
                kh = Customer(code=d.ma, credit_limit=0, **gia)
                repo.them(kh)
                kq.tao_moi += 1
                audit.create(actor_user_id=actor.id, action="create_customer",
                             target=f"customer:{kh.id}", detail=f"{kh.code} {kh.name} (nhập từ MISA)",
                             commit=False)
                continue
            doi = _ap_thay_doi(kh, gia)
            if not doi:
                kq.khong_doi += 1
                continue
            kq.cap_nhat += 1
            repo.flush()
            audit.create(actor_user_id=actor.id, action="update_customer",
                         target=f"customer:{kh.id}",
                         detail=f"{kh.code} {kh.name} (nhập từ MISA: {', '.join(doi)})", commit=False)
    except Exception:
        repo.rollback()
        raise
    return _chot(repo, kq, ghi)


_NHAN_COT = {"name": "tên", "address": "địa chỉ", "tax_code": "MST", "phone": "điện thoại",
             "nhom_misa": "nhóm", "chi_nhanh_misa": "chi nhánh", "status": "ngừng theo dõi"}


def _ap_thay_doi(obj, gia: dict) -> list[str]:
    doi = []
    for cot, v in gia.items():
        if (getattr(obj, cot) or None) != v:
            setattr(obj, cot, v)
            doi.append(_NHAN_COT.get(cot, cot))
    return doi


def xuat_khach(khach: list[Customer]) -> bytes:
    return mx.xuat_danh_sach(
        tieu_de="DANH SÁCH KHÁCH HÀNG", ten_sheet="Khach_hang",
        nhan_ma=NHAN_MA_KHACH, nhan_ten=NHAN_TEN_KHACH,
        dong=[_dong_doi_tuong(k, k.status == STATUS_INACTIVE)
              for k in sorted(khach, key=lambda k: k.code)],
    )


def _dong_doi_tuong(o, ngung: bool) -> dict:
    return {"ma": o.code or "", "ten": o.name, "dia_chi": o.address, "nhom": o.nhom_misa,
            "mst": o.tax_code, "dien_thoai": o.phone, "ngung": ngung, "chi_nhanh": o.chi_nhanh_misa}


# ═══════════════════════════════════════════════════════════════════════════════════
# nhà cung cấp
# ═══════════════════════════════════════════════════════════════════════════════════
def nhap_ncc(db: Session, du_lieu: bytes, *, actor, ghi: bool) -> KetQua:
    dong = mx.doc_danh_sach(du_lieu, nhan_ma=NHAN_MA_NCC, nhan_ten=NHAN_TEN_NCC)
    repo, audit = MisaRepository(db), AuditLogRepository(db)
    kq = KetQua(tong_dong=len(dong))
    trung = _trung_ma(dong, kq)
    co = repo.ncc_theo_ma()
    ke_hoach: list[tuple[mx.DongDoiTuong, Supplier | None, dict]] = []
    for d in dong:
        if d.ma in trung:
            continue
        gia = _gia_tri_doi_tuong(d, kq)
        if gia is None:
            continue
        gia["status"] = SUPPLIER_INACTIVE if d.ngung else SUPPLIER_ACTIVE
        ke_hoach.append((d, co.get(d.ma), gia))
    if kq.loi:
        return kq

    try:
        for d, ncc, gia in ke_hoach:
            if ncc is None:
                ncc = Supplier(code=d.ma, credit_limit=0, **gia)
                repo.them(ncc)
                kq.tao_moi += 1
                audit.create(actor_user_id=actor.id, action="create_supplier",
                             target=f"supplier:{ncc.id}", detail=f"{ncc.name} (nhập từ MISA)",
                             commit=False)
                continue
            doi = _ap_thay_doi(ncc, gia)
            if not doi:
                kq.khong_doi += 1
                continue
            kq.cap_nhat += 1
            repo.flush()
            audit.create(actor_user_id=actor.id, action="update_supplier",
                         target=f"supplier:{ncc.id}",
                         detail=f"{ncc.name} (nhập từ MISA: {', '.join(doi)})", commit=False)
    except Exception:
        repo.rollback()
        raise
    return _chot(repo, kq, ghi)


def xuat_ncc(db: Session) -> bytes:
    return mx.xuat_danh_sach(
        tieu_de="DANH SÁCH NHÀ CUNG CẤP", ten_sheet="Nha_cung_cap",
        nhan_ma=NHAN_MA_NCC, nhan_ten=NHAN_TEN_NCC,
        dong=[_dong_doi_tuong(s, s.status == SUPPLIER_INACTIVE) for s in MisaRepository(db).tat_ca_ncc()],
    )


# ═══════════════════════════════════════════════════════════════════════════════════
# danh mục vật tư
# ═══════════════════════════════════════════════════════════════════════════════════
_LOAI_SANG_KIND = {mx.LOAI_HANG_GIAY.lower(): "giay", mx.LOAI_HANG_VAT_TU.lower(): "vat_tu"}


def _khoa_ma(ma: str) -> str:
    return str(ma or "").strip().upper()


def _khoa_dvt(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").strip().lower()


def nhap_vat_tu(db: Session, du_lieu: bytes, *, actor, ghi: bool) -> KetQua:
    """Nhóm kho trong file chỉ để đọc — mặt hàng vào kho nào là do phiếu nhập, không do danh mục.
    Cùng một mã ở hai nhóm kho là MỘT mặt hàng (file MISA có 6 mã như vậy)."""
    dong = mx.doc_vat_tu(du_lieu)
    repo, audit = MisaRepository(db), AuditLogRepository(db)
    kq = KetQua()

    # Gộp mã lặp giữa các nhóm kho; lệch tên / ĐVT / loại thì không biết bên nào đúng ⇒ lỗi.
    # Khoá mã là chữ HOA đã bỏ khoảng trắng: `abc` và `ABC` là MỘT mã (cùng luật các màn danh mục).
    gop: dict[str, mx.DongVatTu] = {}
    for d in dong:
        dau = gop.get(_khoa_ma(d.ma))
        if dau is None:
            gop[_khoa_ma(d.ma)] = d
            continue
        for thuoc, nhan in (("ten", "tên"), ("dvt", "ĐVT"), ("loai", "loại hàng")):
            if getattr(d, thuoc) != getattr(dau, thuoc) and getattr(d, thuoc) and getattr(dau, thuoc):
                kq.loi.append(DongBao(d.dong, f'Mã "{d.ma}" lặp ở dòng {dau.dong} nhưng khác {nhan}.'))
        if d.loai and not dau.loai:
            dau.loai = d.loai
    kq.tong_dong = len(gop)

    giay = {_khoa_ma(k): v for k, v in repo.giay_theo_ma().items()}
    vat_tu = {_khoa_ma(k): v for k, v in repo.vat_tu_theo_ma().items()}
    dv = TuThemDonVi(db, actor_id=getattr(actor, "id", None), nguon="nhập từ MISA")
    thieu_loai: list[int] = []
    dvt_la: dict[str, list[int]] = {}
    dvt_hieu: dict[str, tuple[str, str, list[int]]] = {}
    ke_hoach: list[tuple[mx.DongVatTu, str, object | None, str | None]] = []
    for d in gop.values():
        if len(d.ma) > 50:
            kq.loi.append(DongBao(d.dong, f"Mã dài quá 50 ký tự ({len(d.ma)})."))
            continue
        if not d.ten.strip():
            kq.loi.append(DongBao(d.dong, "Chưa có tên hàng."))
            continue
        if len(d.dvt) > 50:
            kq.loi.append(DongBao(d.dong, f"ĐVT dài quá 50 ký tự ({len(d.dvt)})."))
            continue
        if len(d.ten) > 150:
            kq.loi.append(DongBao(d.dong, f"Tên hàng dài quá 150 ký tự ({len(d.ten)})."))
            continue
        kind_file = _LOAI_SANG_KIND.get(d.loai.lower()) if d.loai else None
        if d.loai and kind_file is None:
            kq.loi.append(DongBao(d.dong, f'Loại hàng "{d.loai}" không hợp lệ — ghi "{mx.LOAI_HANG_GIAY}" '
                                          f'hoặc "{mx.LOAI_HANG_VAT_TU}".'))
            continue
        khoa = _khoa_ma(d.ma)
        vt = vat_tu.get(khoa)
        if khoa in giay and vt is not None:
            kq.loi.append(DongBao(d.dong, (
                f'Mã "{d.ma}" đang có ở cả Giấy ("{giay[khoa].ten}") lẫn '
                f'{"Thành phẩm" if vt.la_thanh_pham else "Hàng thương mại" if vt.la_hang_thuong_mai else "Vật tư khác"} '
                f'("{vt.ten}") — dữ liệu cũ trùng mã, sửa một bên trước khi nhập.')))
            continue
        if vt is not None and (vt.la_thanh_pham or vt.la_hang_thuong_mai):
            noi = "thành phẩm" if vt.la_thanh_pham else "hàng thương mại"
            kq.loi.append(DongBao(d.dong, f'Mã "{d.ma}" đang là mã của một {noi}.'))
            continue
        obj, kind = (giay[khoa], "giay") if khoa in giay else ((vt, "vat_tu") if vt is not None else (None, None))
        if obj is None:
            if kind_file is None:
                thieu_loai.append(d.dong)
                continue
            kind = kind_file
        elif kind_file is not None and kind_file != kind:
            dang = mx.LOAI_HANG_GIAY if kind == "giay" else mx.LOAI_HANG_VAT_TU
            kq.loi.append(DongBao(d.dong, f'Mã "{d.ma}" đang ở danh mục {dang}, file ghi "{d.loai}". '
                                          "Phần mềm không chuyển mặt hàng giữa hai danh mục."))
            continue
        dvt = None
        if d.dvt.strip():
            khop = dv.khop(d.dvt)
            if khop.loai == "nhieu":
                kq.loi.append(DongBao(d.dong, dv.cau_loi_nhieu(d.dvt, khop)))
                continue
            dvt = khop.ma
            if khop.loai == "bo_dau":
                dvt_hieu.setdefault(_khoa_dvt(d.dvt), (d.dvt.strip(), khop.ten or "", []))[2].append(d.dong)
            elif dvt is None:
                dvt_la.setdefault(_khoa_dvt(d.dvt), []).append(d)
        ke_hoach.append((d, kind, obj, dvt))

    # ĐVT chưa có trong danh mục ⇒ TỰ THÊM đơn vị mới lúc ghi (`don_vi_tu_them`). Gom theo ĐVT để báo
    # một dòng cho mỗi đơn vị, không nhắc từng mã. Tên đang trùng ở hai đơn vị thì không thêm được.
    for ds in sorted(dvt_la.values(), key=lambda x: x[0].dong):
        ten_dvt = ds[0].dvt.strip()
        ma = dv.ma_se_them(ten_dvt)
        if ma is None:
            kq.canh_bao.append(DongBao(ds[0].dong, (
                f'ĐVT "{ten_dvt}" ({len(ds)} mã) đang trùng tên ở hai đơn vị trong danh mục Đơn vị & quy '
                "đổi nên không biết gắn đơn vị nào — ô ĐVT của phần mềm để trống, chữ MISA vẫn giữ.")))
            continue
        kq.canh_bao.append(DongBao(ds[0].dong, (
            f'ĐVT "{ten_dvt}" ({len(ds)} mã) chưa có trong danh mục Đơn vị & quy đổi — '
            f'{"đã thêm" if ghi else "sẽ thêm"} đơn vị mới mã "{ma}".')))

    for chu_goc, ten_dv, ds_dong in sorted(dvt_hieu.values(), key=lambda x: min(x[2])):
        kq.canh_bao.append(DongBao(min(ds_dong), f'ĐVT "{chu_goc}" hiểu là "{ten_dv}" ({len(ds_dong)} dòng).'))

    if thieu_loai:
        dau = ", ".join(map(str, thieu_loai[:10])) + (" …" if len(thieu_loai) > 10 else "")
        kq.loi.append(DongBao(thieu_loai[0], (
            f"{len(thieu_loai)} mã chưa có trong phần mềm mà chưa ghi Loại hàng (dòng {dau}). "
            f'Thêm cột "{mx.NHAN_LOAI_HANG}" sau cột ĐVT, ghi "{mx.LOAI_HANG_GIAY}" hoặc '
            f'"{mx.LOAI_HANG_VAT_TU}" — MISA không phân biệt giấy với vật tư khác.')))
    if kq.loi:
        kq.loi.sort(key=lambda b: b.dong)
        return kq

    try:
        for d, kind, obj, dvt in ke_hoach:
            if dvt is None and d.dvt.strip():
                dvt = dv.dam_bao(d.dvt)
            dvt_misa = d.dvt if d.dvt.strip() else None
            if obj is None:
                obj = (GiayNguyen(ma=d.ma, ten=d.ten, don_vi_gia=dvt, dvt_misa=dvt_misa) if kind == "giay" else
                       VatTuInAn(ma=d.ma, ten=d.ten, don_vi_gia=dvt, dvt_misa=dvt_misa,
                                 la_thanh_pham=False, la_hang_thuong_mai=False))
                repo.them(obj)
                kq.tao_moi += 1
                audit.create(actor_user_id=actor.id, action=ACTION_TAO, target=f"{kind}:{obj.id}",
                             detail=f"{obj.ten} (nhập từ MISA)", commit=False)
                continue
            doi = []
            if obj.ten != d.ten:
                doi.append(f"Tên: {obj.ten} → {d.ten}")
                obj.ten = d.ten
            if dvt is not None and obj.don_vi_gia != dvt:
                doi.append(f"Đơn vị: {obj.don_vi_gia or '(trống)'} → {dvt}")
                obj.don_vi_gia = dvt
            if obj.dvt_misa != dvt_misa:
                doi.append(f"ĐVT MISA: {obj.dvt_misa or '(trống)'} → {dvt_misa or '(trống)'}")
                obj.dvt_misa = dvt_misa
            if not doi:
                kq.khong_doi += 1
                continue
            kq.cap_nhat += 1
            repo.flush()
            audit.create(actor_user_id=actor.id, action=ACTION_SUA, target=f"{kind}:{obj.id}",
                         detail=" · ".join(doi) + " (nhập từ MISA)", commit=False)
    except Exception:
        repo.rollback()
        raise
    return _chot(repo, kq, ghi)


def xuat_vat_tu(db: Session, *, tu_ngay: date, den_ngay: date) -> bytes:
    """Nhóm theo kho từng có lô nhập tới `den_ngay` — một mặt hàng ở hai kho thì hiện ở cả hai nhóm,
    đúng như file MISA. Mặt hàng chưa từng vào kho nào đứng ở nhóm "Chưa vào kho" cuối file."""
    repo = MisaRepository(db)
    ten_dvt = DonViDoRepository(db).ten_theo_ma()

    def _dvt(o) -> str | None:
        """ĐVT ghi ra file: chữ MISA cũ nếu nó vẫn đúng đơn vị đang dùng (hoặc chưa gắn đơn vị), để
        "Bộ" không thành "bộ"; người dùng đã đổi đơn vị trong phần mềm thì lấy tên đơn vị mới."""
        ten = ten_dvt.get(o.don_vi_gia or "", o.don_vi_gia)
        if o.dvt_misa and (not o.don_vi_gia or _khoa_dvt(o.dvt_misa) == _khoa_dvt(ten or "")):
            return o.dvt_misa
        return ten

    hang: dict[tuple[str, int], dict] = {}
    for g in repo.giay_dang_dung():
        hang[("giay", g.id)] = {"ma": g.ma, "ten": g.ten, "dvt": _dvt(g), "loai": mx.LOAI_HANG_GIAY}
    for v in repo.vat_tu_khac_dang_dung():
        hang[("vat_tu", v.id)] = {"ma": v.ma, "ten": v.ten, "dvt": _dvt(v), "loai": mx.LOAI_HANG_VAT_TU}
    theo_kho: dict[str, list[dict]] = {}
    da_vao: set[tuple[str, int]] = set()
    for ten_kho, loai, hid in repo.kho_cua_hang(den_ngay):
        h = hang.get((loai, hid))
        if h is not None:
            theo_kho.setdefault(ten_kho, []).append(h)
            da_vao.add((loai, hid))
    nhom = [(k, sorted(ds, key=lambda h: h["ma"])) for k, ds in sorted(theo_kho.items())]
    con = sorted((h for k, h in hang.items() if k not in da_vao), key=lambda h: h["ma"])
    if con:
        nhom.append((NHOM_CHUA_VAO_KHO, con))
    return mx.xuat_vat_tu(tu_ngay=tu_ngay, den_ngay=den_ngay, nhom=nhom)


# ═══════════════════════════════════════════════════════════════════════════════════
# số dư công nợ (file "Tổng hợp công nợ phải thu / phải trả")
# ═══════════════════════════════════════════════════════════════════════════════════
def nhap_so_du(db: Session, du_lieu: bytes, *, phan_he: str, actor, ghi: bool) -> KetQua:
    """Lấy "Số dư cuối kỳ" tại "đến ngày" của file. THAY TOÀN BỘ số dư cũ của phân hệ: mỗi file là
    ảnh chụp trọn một ngày, trộn hai ảnh là cộng đôi. Dòng dư 0 / 0 không ghi."""
    thu = phan_he == PHAN_HE_THU
    den, dong = mx.doc_tong_hop(du_lieu, nhan_ma=NHAN_MA_KHACH if thu else NHAN_MA_NCC,
                                tk="131" if thu else "331")
    repo, audit = MisaRepository(db), AuditLogRepository(db)
    kq = KetQua(tong_dong=len(dong), ngay=den)
    trung = _trung_ma(dong, kq)
    doi_tuong = repo.khach_theo_ma() if thu else repo.ncc_theo_ma()
    ten_dt = "khách hàng" if thu else "nhà cung cấp"
    co_du: list[mx.DongSoDu] = []
    for d in dong:
        if d.ma in trung:
            continue
        if d.du_no == 0 and d.du_co == 0:
            kq.khong_doi += 1
            continue
        if len(d.ma) > 50 or not d.ten.strip() or len(d.ten) > 255:
            kq.loi.append(DongBao(d.dong, f'Mã "{d.ma}": mã quá 50 ký tự, hoặc tên trống / quá 255 ký tự.'))
            continue
        if d.ma not in doi_tuong:
            # File Tổng hợp của MISA có cả đối tượng không nằm trong file Danh sách (file thật 30/11/2026:
            # 8 khách, 6 NCC). Mã và tên có sẵn trên dòng ⇒ tạo theo đúng mã đó, không bỏ rơi số dư.
            kq.canh_bao.append(DongBao(d.dong, f'Chưa có {ten_dt} mã "{d.ma}" — sẽ tạo mới tên "{d.ten}".'))
        co_du.append(d)
        kq.tong_no += d.du_no
        kq.tong_co += d.du_co
    if kq.loi:
        return kq

    try:
        moi: list[CongNoSoDu] = []
        for d in co_du:
            o = doi_tuong.get(d.ma)
            if o is None:
                o = Customer(code=d.ma, name=d.ten, credit_limit=0) if thu else Supplier(
                    code=d.ma, name=d.ten, credit_limit=0, status=SUPPLIER_ACTIVE)
                repo.them(o)
                doi_tuong[d.ma] = o
                audit.create(actor_user_id=actor.id, action="create_customer" if thu else "create_supplier",
                             target=f"{'customer' if thu else 'supplier'}:{o.id}",
                             detail=f"{d.ma} {d.ten} (tạo từ file số dư MISA)", commit=False)
            moi.append(CongNoSoDu(phan_he=phan_he, doi_tuong_id=o.id, ngay=den, du_no=d.du_no,
                                  du_co=d.du_co, nguoi_nhap_id=actor.id))
        kq.thay_cu = repo.thay_so_du(phan_he, moi)
        kq.tao_moi = len(moi)
        audit.create(
            actor_user_id=actor.id, action=ACTION_NHAP_SO_DU, target=f"cong_no_so_du:{phan_he}",
            detail=(f"{'Phải thu' if thu else 'Phải trả'} ngày {den:%d/%m/%Y}: {len(moi)} đối tượng, "
                    f"dư Nợ {kq.tong_no:,} dư Có {kq.tong_co:,} (thay {kq.thay_cu} dòng cũ)").replace(",", "."),
            commit=False,
        )
    except Exception:
        repo.rollback()
        raise
    return _chot(repo, kq, ghi)
