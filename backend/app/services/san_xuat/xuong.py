"""Sản xuất tại xưởng (In Hà Phương) — tầng ĐỌC theo LỆNH cho người nhập hộ cả xưởng.

Màn này nhìn theo LỆNH chứ không theo tổ: một dòng một lệnh, mở ra là chuỗi công đoạn. Không dựng
thêm nguồn số nào — danh sách lấy bối cảnh từ `lenh_sx.boi_canh` (đúng cái màn "Hồ sơ lệnh" dùng),
trần ghi từ `dau_vao.tran_ghi`, chặn vật tư từ `trang_thai_vat_tu`. Thao tác (Bắt đầu, Ghi sản
lượng, Xin vật tư...) KHÔNG nằm ở đây: frontend gọi lại các endpoint `/api/san-xuat/...` sẵn có.

Lọc hai tầng như `lenh_sx.danh_sach`: SQL cắt theo `q`/kỳ, rồi một lượt nạp bối cảnh cho tập lệnh
còn sống để tính trạng thái, cắt trang. Lệnh đã giao đủ không nạp (cùng cửa A7).

Không một số tiền nào ra khỏi file này.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...models.bai_ghep_cong_doan import BaiGhepCongDoanMap
from ...models.lsx import TT_DA_DONG, Lsx
from ...models.san_xuat import SanXuatCongViec, BUOC_THUE_NGOAI, CV_DANG_CHAY, CV_HOAN_THANH, CV_PHAT_HANH, CV_TAM_DUNG
from ...models.san_xuat_kcs import SanXuatKcsBatch, SanXuatKcsLoi
from ...repositories.lenh_sx_doc_repo import LenhNhe
from ...repositories.san_xuat_repo import SanXuatRepository
from ...repositories.san_xuat_san_luong_repo import SanXuatSanLuongRepository
from ..lenh_sx import boi_canh, danh_sach as ds_lenh
from ..lenh_sx.boi_canh import BoiCanh
from . import board, dau_vao, kho, quyen_xuong, trang_thai_vat_tu
from .snapshot import the_da_chup
from ..gio_xuong import thuc_te_hien_thi

PAGE_SIZE_MAC_DINH = 25
PAGE_SIZE_TOI_DA = 100

TT_TAT_CA = "tat_ca"
TT_CHUA_BAT_DAU = "chua_bat_dau"
TT_DANG_LAM = "dang_lam"
TT_TAM_DUNG = "tam_dung"
TT_HOAN_THANH = "hoan_thanh"
TRANG_THAI = (TT_CHUA_BAT_DAU, TT_DANG_LAM, TT_TAM_DUNG, TT_HOAN_THANH)
SAP_XEP = ("gap", "han_giao", "ma")


@dataclass
class Loc:
    q: str | None = None
    trang_thai: list[str] = field(default_factory=list)
    co_viec_can_ghi: bool = False
    cho_vat_tu: bool = False
    loi_kcs_cho_xem: bool = False
    # Bỏ KCS (`kcs` tắt): lệnh còn số tốt ở bước cuối chưa gửi nhập kho.
    chua_gui_kho: bool = False
    # Điều kiện của nút Lọc (15/12/2026): khách hàng của đơn, tên công đoạn ĐANG LÀM (bước hiện tại).
    khach_hang_id: int | None = None
    buoc: str | None = None
    tu_ngay: date | None = None
    den_ngay: date | None = None
    moc: str = "tao"
    sap_xep: str = "gap"


@dataclass
class _Info:
    """Những gì chỉ tính lúc đọc mới biết về MỘT lệnh."""
    trang_thai: str = TT_HOAN_THANH
    co_viec_can_ghi: bool = False
    cho_vat_tu: bool = False
    loi_kcs_cho_xem: bool = False
    chua_gui_kho: bool = False
    vat_tu_muc: str | None = None
    buoc_ten: str | None = None
    xong: int = 0
    tong: int = 0
    ghi_chu: str | None = None


def _tong_tot(bc: BoiCanh, cv) -> float:
    return sum(float(b.tot or 0) for b in bc.batch.get(cv.id, ()))


def _loi_chua_xem(db: Session, cv_ids: list[int]) -> dict[int, int]:
    """{cong_viec_id: số lỗi KCS chưa ai bấm "Đã xem"} — một câu cho cả tập."""
    if not cv_ids:
        return {}
    # Lỗi tính cho CÔNG ĐOẠN GÂY LỖI (`cong_doan_ref_id`), không phải công đoạn được kiểm: KCS kiểm ở bước cuối
    # nhưng ghi lỗi do In offset thì chấm đỏ và mục lỗi nằm ở In offset (cùng cách `batch_quy_loi_ve`).
    gay = func.coalesce(SanXuatKcsLoi.cong_doan_ref_id, SanXuatKcsBatch.cong_viec_id)
    rows = db.execute(
        select(gay, func.count(SanXuatKcsLoi.id))
        .select_from(SanXuatKcsBatch)
        .join(SanXuatKcsLoi, SanXuatKcsLoi.kcs_batch_id == SanXuatKcsBatch.id)
        .where(gay.in_(cv_ids), SanXuatKcsLoi.phan_hoi_luc.is_(None))
        .group_by(gay)
    ).all()
    return {cid: int(n) for cid, n in rows}


def _loi_tong(db: Session, cv_ids: list[int]) -> dict[int, float]:
    """{cong_viec_id: tổng số cái lỗi KCS đã ghi cho công đoạn GÂY lỗi} — đã xem hay chưa đều tính."""
    if not cv_ids:
        return {}
    gay = func.coalesce(SanXuatKcsLoi.cong_doan_ref_id, SanXuatKcsBatch.cong_viec_id)
    rows = db.execute(
        select(gay, func.coalesce(func.sum(SanXuatKcsLoi.so_luong), 0))
        .select_from(SanXuatKcsBatch)
        .join(SanXuatKcsLoi, SanXuatKcsLoi.kcs_batch_id == SanXuatKcsBatch.id)
        .where(gay.in_(cv_ids))
        .group_by(gay)
    ).all()
    return {cid: float(n) for cid, n in rows}


def _lenh_co_loi_chua_xem(db: Session, lsx_ids) -> set[int]:
    """Các lệnh (trong `lsx_ids`) còn lỗi KCS chưa ai xem — một câu, không nạp bối cảnh lệnh."""
    lsx_ids = list(lsx_ids)
    if not lsx_ids:
        return set()
    gay = func.coalesce(SanXuatKcsLoi.cong_doan_ref_id, SanXuatKcsBatch.cong_viec_id)
    rows = db.execute(
        select(SanXuatCongViec.lsx_id).distinct()
        .select_from(SanXuatKcsBatch)
        .join(SanXuatKcsLoi, SanXuatKcsLoi.kcs_batch_id == SanXuatKcsBatch.id)
        .join(SanXuatCongViec, SanXuatCongViec.id == gay)
        .where(SanXuatCongViec.lsx_id.in_(lsx_ids), SanXuatKcsLoi.phan_hoi_luc.is_(None))
    ).scalars()
    # Việc chung của bài ghép không mang lệnh: lỗi của nó là của mọi lệnh có bước nằm trong việc ấy.
    chung = db.execute(
        select(BaiGhepCongDoanMap.lsx_id).distinct()
        .select_from(SanXuatKcsBatch)
        .join(SanXuatKcsLoi, SanXuatKcsLoi.kcs_batch_id == SanXuatKcsBatch.id)
        .join(SanXuatCongViec, SanXuatCongViec.id == gay)
        .join(BaiGhepCongDoanMap,
              BaiGhepCongDoanMap.bai_ghep_cong_doan_id == SanXuatCongViec.bai_ghep_cong_doan_id)
        .where(BaiGhepCongDoanMap.lsx_id.in_(lsx_ids), SanXuatKcsLoi.phan_hoi_luc.is_(None))
    ).scalars()
    return {int(i) for i in [*rows, *chung] if i is not None}


def _soi(db: Session, bc: BoiCanh, song: list[int]) -> dict[int, _Info]:
    cvs_cua = {i: bc.cong_viec_du(i) for i in song}
    tat_ca = [cv for cvs in cvs_cua.values() for cv in cvs]
    cho = [cv for cv in tat_ca if cv.trang_thai == CV_PHAT_HANH and cv.loai_buoc != BUOC_THUE_NGOAI]
    vt = trang_thai_vat_tu.trang_thai_vat_tu(db, cho) if cho else {}
    # `kcs` tắt (In Hà Phương): không còn lỗi KCS để chờ xem, khỏi truy vấn.
    co_kcs = not kho.kcs_dang_tat()
    loi = _loi_chua_xem(db, [cv.id for cv in tat_ca]) if co_kcs else {}
    sl = SanXuatSanLuongRepository(db)

    ra: dict[int, _Info] = {}
    for i in song:
        cvs = cvs_cua[i]
        info = _Info()
        chang = ds_lenh.chang(bc, i, ds_lenh.buoc_hien_tai(bc, i))
        info.tong = len(chang)
        info.xong = sum(1 for c in chang if c["trang_thai"] == ds_lenh.CHANG_XONG)
        tts = {c["trang_thai"] for c in chang}
        if not chang:
            info.trang_thai = TT_CHUA_BAT_DAU
        elif tts == {ds_lenh.CHANG_XONG}:
            info.trang_thai = TT_HOAN_THANH
        elif ds_lenh.CHANG_CHAY in tts:
            info.trang_thai = TT_DANG_LAM
        elif ds_lenh.CHANG_DUNG in tts:
            info.trang_thai = TT_TAM_DUNG
        else:
            info.trang_thai = TT_CHUA_BAT_DAU
        hien = ds_lenh.buoc_hien_tai(bc, i)
        if hien is not None:
            info.buoc_ten = ds_lenh._ten_chang(hien)
            info.ghi_chu = hien.ghi_chu
        if not co_kcs and bc.lenh[i].trang_thai != TT_DA_DONG:
            info.chua_gui_kho = kho.con_gui_cua_lenh(bc, i) > kho._EPS
        for cv in cvs:
            if cv.loai_buoc == BUOC_THUE_NGOAI or cv.tgc_viec_id is not None:
                continue
            if cv.trang_thai in (CV_DANG_CHAY, CV_TAM_DUNG):
                t = dau_vao.tran_ghi(db, cv, repo=sl)
                if t is None or t["toi_da"] - _tong_tot(bc, cv) > 1e-6:
                    info.co_viec_can_ghi = True
            if cv.trang_thai == CV_PHAT_HANH:
                v = vt.get(cv.id)
                if v is not None and trang_thai_vat_tu.chan_bat_dau(v["muc"]):
                    info.cho_vat_tu = True
                    info.vat_tu_muc = info.vat_tu_muc or v["muc"]
            if loi.get(cv.id):
                info.loi_kcs_cho_xem = True
        ra[i] = info
    return ra


def _dat(info: _Info, loc: Loc, *, bo_trang_thai: bool = False, bo_chip: bool = False,
         khach: dict[int, tuple[int, str]] | None = None, lsx_id: int | None = None,
         bo_khach: bool = False, bo_buoc: bool = False) -> bool:
    if not bo_trang_thai and loc.trang_thai and info.trang_thai not in loc.trang_thai:
        return False
    if not bo_chip:
        if loc.co_viec_can_ghi and not info.co_viec_can_ghi:
            return False
        if loc.cho_vat_tu and not info.cho_vat_tu:
            return False
        if loc.loi_kcs_cho_xem and not info.loi_kcs_cho_xem:
            return False
        if loc.chua_gui_kho and not info.chua_gui_kho:
            return False
    if not bo_khach and loc.khach_hang_id is not None:
        if khach is None or (khach.get(lsx_id) or (None,))[0] != loc.khach_hang_id:
            return False
    if not bo_buoc and loc.buoc and (info.buoc_ten or "") != loc.buoc:
        return False
    return True


def _khach_cua(db: Session, ids: list[int]) -> dict[int, tuple[int, str]]:
    """{lsx_id: (id khách, tên khách)} của đơn gốc — một câu cho cả tập (lọc và đếm theo khách)."""
    if not ids:
        return {}
    from ...models.customer import Customer
    from ...models.order import Order

    rows = db.execute(
        select(Lsx.id, Customer.id, Customer.name)
        .join(Order, Order.id == Lsx.order_id)
        .join(Customer, Customer.id == Order.customer_id)
        .where(Lsx.id.in_(ids))
    ).all()
    return {int(i): (int(c), n or "") for i, c, n in rows}


def _khoa(nhe: LenhNhe, sap_xep: str) -> tuple:
    ma = nhe.ma or ""
    han = nhe.han_giao_khach or ds_lenh._NGAY_XA
    if sap_xep == "ma":
        return (ma,)
    if sap_xep == "han_giao":
        return (han, ma)
    return ds_lenh._khoa_sap(nhe)


def _loc_va_sap(db: Session, loc: Loc, *, can_thong_tin: bool = True):
    """`(ids đã lọc + sắp, nhe, info, bc_song, facets)` — NGUỒN DUY NHẤT cho danh sách và lân cận.

    `can_thong_tin=False` (lân cận khi bộ lọc không đụng trạng thái/chip): bỏ nạp bối cảnh và tính
    trạng thái cho cả tập, chỉ lọc theo SQL rồi sắp — `info` và `facets` khi đó không dùng được."""
    ids = list(db.execute(ds_lenh._loc_sql(
        None, q=loc.q, khach_hang_id=None, tu_ngay=loc.tu_ngay, den_ngay=loc.den_ngay, moc=loc.moc,
    )).scalars())
    nhe, da_giao_het = ds_lenh._tach_da_giao_het(db, ids)
    song = [i for i in ids if i not in da_giao_het]
    khach = _khach_cua(db, ids)
    if not can_thong_tin:
        sap = loc.sap_xep if loc.sap_xep in SAP_XEP else "gap"
        if loc.khach_hang_id is not None:
            ids = [i for i in ids if (khach.get(i) or (None,))[0] == loc.khach_hang_id]
        return sorted(ids, key=lambda i: _khoa(nhe[i], sap)), nhe, {}, None, set(song), {}
    bc = boi_canh.nap(db, song)
    info = _soi(db, bc, song)
    # Lệnh đã giao đủ không nạp bối cảnh (cửa A7) nhưng lỗi KCS chưa xem của nó vẫn phải được đếm.
    co_loi = _lenh_co_loi_chua_xem(db, da_giao_het) if not kho.kcs_dang_tat() else set()
    for i in da_giao_het:
        info[i] = _Info(trang_thai=TT_HOAN_THANH, loi_kcs_cho_xem=i in co_loi)

    facets = {
        "tong": 0, TT_DANG_LAM: 0, TT_TAM_DUNG: 0, TT_CHUA_BAT_DAU: 0, TT_HOAN_THANH: 0,
        "co_viec_can_ghi": 0, "cho_vat_tu": 0, "loi_kcs_cho_xem": 0, "chua_gui_kho": 0,
    }
    dem_khach: dict[int, list] = {}
    dem_buoc: dict[str, int] = {}
    kw = {"khach": khach}
    for i in ids:
        f = info[i]
        # Mỗi số bỏ chiều lọc CỦA CHÍNH NÓ: chip trạng thái đếm khi áp các điều kiện khác, khách đếm khi áp
        # trạng thái... — chọn một điều kiện không làm số của điều kiện kia nhảy lung tung.
        if _dat(f, loc, bo_trang_thai=True, lsx_id=i, **kw):
            facets["tong"] += 1
            facets[f.trang_thai] += 1
        if _dat(f, loc, bo_chip=True, lsx_id=i, **kw):
            for k in ("co_viec_can_ghi", "cho_vat_tu", "loi_kcs_cho_xem", "chua_gui_kho"):
                if getattr(f, k):
                    facets[k] += 1
        if i in khach and _dat(f, loc, bo_khach=True, lsx_id=i, **kw):
            cid, ten = khach[i]
            dem_khach.setdefault(cid, [ten, 0])[1] += 1
        if f.buoc_ten and _dat(f, loc, bo_buoc=True, lsx_id=i, **kw):
            dem_buoc[f.buoc_ten] = dem_buoc.get(f.buoc_ten, 0) + 1
    gia_tri = {
        "khach": sorted(({"id": cid, "ten": t, "so": n} for cid, (t, n) in dem_khach.items()),
                        key=lambda d: (-d["so"], d["ten"])),
        "buoc": sorted(({"ten": t, "so": n} for t, n in dem_buoc.items()), key=lambda d: (-d["so"], d["ten"])),
    }
    loc_ids = [i for i in ids if _dat(info[i], loc, lsx_id=i, **kw)]
    sap = loc.sap_xep if loc.sap_xep in SAP_XEP else "gap"
    loc_ids.sort(key=lambda i: _khoa(nhe[i], sap))
    facets["_gia_tri"] = gia_tri  # type: ignore[assignment]
    return loc_ids, nhe, info, bc, set(song), facets


def _dong(bc: BoiCanh, i: int, f: _Info) -> dict:
    lsx = bc.lenh[i]
    don = bc.don.get(lsx.order_id)
    khach = bc.khach.get(don.customer_id) if don is not None and don.customer_id else None
    return {
        "lsx_id": lsx.id,
        "ma": lsx.ma,
        "san_pham": lsx.ten,
        "khach": khach.name if khach is not None else None,
        "don": don.order_no if don is not None else None,
        "so_luong": lsx.so_luong_dat,
        "don_vi": lsx.don_vi_tinh,
        "han_giao": lsx.han_giao_khach,
        "gap": bool(lsx.is_rush),
        "ngay_tao": lsx.created_at,
        # Lệnh đã xong hết không còn bước đang làm: vẫn nói "xong 5/5" thay vì để trống.
        "buoc_dang_lam": ({"ten": f.buoc_ten or "", "vi_tri": f"xong {f.xong}/{f.tong}"} if f.tong else None),
        "trang_thai": f.trang_thai,
        "vat_tu_muc": f.vat_tu_muc,
        "co_viec_can_ghi": f.co_viec_can_ghi,
        "loi_kcs_cho_xem": f.loi_kcs_cho_xem,
        "chua_gui_kho": f.chua_gui_kho,
        "ghi_chu": f.ghi_chu,
    }


def danh_sach(db: Session, user, loc: Loc, *, page: int = 1, page_size: int = PAGE_SIZE_MAC_DINH) -> dict:
    quyen_xuong.gate(db, user, quyen_xuong.XEM)
    page = max(1, page)
    page_size = max(1, min(page_size, PAGE_SIZE_TOI_DA))
    ids, _nhe, info, bc, song, facets = _loc_va_sap(db, loc)
    gia_tri = facets.pop("_gia_tri")
    dau = (page - 1) * page_size
    trang = ids[dau:dau + page_size]
    ngoai = [i for i in trang if i not in song]
    bc_trang = boi_canh.nap(db, ngoai)
    if ngoai:
        # Lệnh đã giao đủ vẫn nói "xong N/N": đếm chặng cho đúng những dòng của trang này.
        for i, f in _soi(db, bc_trang, ngoai).items():
            info[i].xong, info[i].tong, info[i].buoc_ten = f.xong, f.tong, f.buoc_ten
    return {
        "items": [_dong(bc if i in song else bc_trang, i, info[i]) for i in trang],
        "total": len(ids),
        "page": page,
        "page_size": page_size,
        "facets": facets,
        # Giá trị của điều kiện Khách hàng / Công đoạn đang làm trong nút Lọc, kèm số lệnh (tập đã lọc,
        # bỏ chính điều kiện đó).
        "khach_loc": gia_tri["khach"],
        "buoc_loc": gia_tri["buoc"],
    }


def lan_can(db: Session, user, loc: Loc, lsx_id: int) -> dict:
    """Lệnh liền trước / liền sau trong ĐÚNG tập đã lọc + sắp của danh sách (qua ranh trang)."""
    quyen_xuong.gate(db, user, quyen_xuong.XEM)
    can = bool(loc.trang_thai or loc.co_viec_can_ghi or loc.cho_vat_tu or loc.loi_kcs_cho_xem
               or loc.chua_gui_kho or loc.buoc)
    ids, *_ = _loc_va_sap(db, loc, can_thong_tin=can)
    if lsx_id not in ids:
        return {"vi_tri": None, "tong": len(ids), "truoc_id": None, "sau_id": None}
    k = ids.index(lsx_id)
    return {
        "vi_tri": k + 1,
        "tong": len(ids),
        "truoc_id": ids[k - 1] if k > 0 else None,
        "sau_id": ids[k + 1] if k + 1 < len(ids) else None,
    }


# --- Chi tiết một lệnh -----------------------------------------------------------------------
def _moc_phien(bc: BoiCanh, cv) -> tuple:
    ps = bc.phien.get(cv.id, ())
    dau = min((p.bat_dau for p in ps), default=None)
    cuoi = max((p.ket_thuc for p in ps if p.ket_thuc is not None), default=None)
    return (thuc_te_hien_thi(dau) if dau else None,
            thuc_te_hien_thi(cuoi) if cuoi and cv.trang_thai == CV_HOAN_THANH else None)


def _chung_cua_lenh(db: Session, lsx_id: int, cvs) -> dict[int, dict]:
    """`{bai_ghep_cong_doan_id: {"step_keys": [...], "bai": mã bài, "bai_id", "cung_lenh": [mã lệnh khác]}}` cho các
    việc CHUNG (`lsx_id` rỗng) của lệnh. Ba truy vấn gộp, chỉ chạy khi lệnh có việc chung."""
    ids = {c.bai_ghep_cong_doan_id for c in cvs if c.lsx_id is None and c.bai_ghep_cong_doan_id}
    if not ids:
        return {}
    from ...models.bai_ghep import BaiGhep
    from ...models.bai_ghep_cong_doan import BaiGhepCongDoan, BaiGhepCongDoanMap
    from ...models.lsx import Lsx

    maps = list(db.execute(select(BaiGhepCongDoanMap).where(
        BaiGhepCongDoanMap.bai_ghep_cong_doan_id.in_(ids))).scalars())
    bai = {bd: (bid, ma) for bd, bid, ma in db.execute(
        select(BaiGhepCongDoan.id, BaiGhep.id, BaiGhep.ma)
        .join(BaiGhep, BaiGhep.id == BaiGhepCongDoan.bai_ghep_id)
        .where(BaiGhepCongDoan.id.in_(ids))).all()}
    ma_lenh = dict(db.execute(select(Lsx.id, Lsx.ma).where(Lsx.id.in_({m.lsx_id for m in maps}))).all())
    out: dict[int, dict] = {}
    for bd in ids:
        mm = [m for m in maps if m.bai_ghep_cong_doan_id == bd]
        out[bd] = {
            "step_keys": [m.lsx_step_key for m in mm if m.lsx_id == lsx_id],
            "bai_id": bai.get(bd, (None, None))[0], "bai": bai.get(bd, (None, None))[1],
            "cung_lenh": sorted({ma_lenh[m.lsx_id] for m in mm if m.lsx_id != lsx_id and m.lsx_id in ma_lenh}),
        }
    return out


def _vi_tri(cv, thu_tu: dict[str, int], chung: dict[int, dict]) -> int:
    """Vị trí của một việc trong dải bước của lệnh: việc riêng theo `step_key`; việc chung theo bước NHỎ NHẤT của lệnh
    mà nó phủ. Không tra được thì đứng cuối."""
    if cv.lsx_id is None and cv.bai_ghep_cong_doan_id in chung:
        vt = [thu_tu[k] for k in chung[cv.bai_ghep_cong_doan_id]["step_keys"] if k in thu_tu]
        return min(vt) if vt else 10_000
    return thu_tu.get(cv.step_key, 10_000)


def _in_chung(cv, chung: dict[int, dict], da_lam: float, tran: dict | None) -> dict | None:
    """Khối "bước này chạy chung" cho màn xưởng; None với việc riêng của lệnh. `da_ghi` là Σ Tốt của CẢ bài (sản
    lượng nằm trên việc chung, ghi ở lệnh nào cũng cộng vào đây); `ke_hoach` là số kế hoạch của bài ở bước này."""
    if cv.lsx_id is not None or cv.bai_ghep_cong_doan_id not in chung:
        return None
    c = chung[cv.bai_ghep_cong_doan_id]
    ke_hoach = tran["toi_da_nhan"] if tran and tran.get("toi_da_nhan") else (
        float(cv.so_luong_ra) if cv.so_luong_ra else None)
    return {"bai_ghep_id": c["bai_id"], "bai_ghep_ma": c["bai"], "cung_lenh": c["cung_lenh"],
            "da_ghi": round(da_lam, 3), "ke_hoach": round(ke_hoach, 3) if ke_hoach else None}


def _quy_cach_cua_bai(db: Session, lsx_id: int, qc: dict | None, cvs, chung: dict[int, dict]) -> dict | None:
    """Thẻ quy cách của lệnh nằm trong bài ghép: con/tờ là số của lệnh TRONG BÀI (số riêng của lệnh không còn
    đứng trên tờ in) và số kẽm là số của bài (một bộ bản cho cả tờ), đọc từ thẻ đã chụp của việc chung."""
    from ...models.bai_ghep import BaiGhepThanhVien

    qc = dict(qc or {})
    bai_ids = {c["bai_id"] for c in chung.values() if c.get("bai_id")}
    if bai_ids:
        con = db.execute(select(BaiGhepThanhVien.so_con_tren_to).where(
            BaiGhepThanhVien.lsx_id == lsx_id, BaiGhepThanhVien.bai_ghep_id.in_(bai_ids))).scalars().first()
        if con:
            qc["so_con"] = float(con)
    for cv in cvs:
        if cv.lsx_id is None and cv.bai_ghep_cong_doan_id in chung:
            the = the_da_chup(cv.quy_cach_json) or {}
            if the.get("so_kem"):
                qc["so_kem"] = the["so_kem"]
                break
    return qc or None


def chi_tiet(db: Session, user, lsx_id: int) -> dict:
    quyen_xuong.gate(db, user, quyen_xuong.XEM)
    bc = boi_canh.nap(db, [lsx_id])
    lsx: Lsx | None = bc.lenh.get(lsx_id)
    if lsx is None:
        raise ValueError("Không tìm thấy lệnh.")
    don = bc.don.get(lsx.order_id)
    khach = bc.khach.get(don.customer_id) if don is not None and don.customer_id else None
    cvs = bc.cong_viec_du(lsx_id)

    # Thứ tự theo ROUTING (cột `thu_tu` của bước), lần chạy sau đứng sau lần chạy trước.
    # Việc CHUNG của bài ghép mang `step_key` của BÀI, không có trong routing của lệnh — tra qua bảng phủ
    # `bai_ghep_cong_doan_map` để đứng đúng chỗ bước của lệnh mà nó phủ (phủ nhiều bước thì lấy vị trí nhỏ nhất).
    thu_tu = {s.step_key: k for k, s in enumerate(SanXuatRepository(db).routing_steps(lsx_id))}
    chung = _chung_cua_lenh(db, lsx_id, cvs)
    cvs = sorted(cvs, key=lambda c: (_vi_tri(c, thu_tu, chung), c.phan_doan_so or 1, c.id))

    sl = SanXuatSanLuongRepository(db)
    co_kcs = not kho.kcs_dang_tat()
    loi = _loi_chua_xem(db, [c.id for c in cvs]) if co_kcs else {}
    tong_loi = _loi_tong(db, [c.id for c in cvs]) if co_kcs else {}
    # `kcs` tắt: bước cuối có khối Gửi nhập kho. Hai truy vấn cho cả lệnh (không N+1).
    cuoi_gui = [c for c in cvs if not co_kcs and kho._la_buoc_cuoi_tu_lam(c)]
    dong_kho = kho.dong_nhap_kho_cua_cong_viec(db, [c.id for c in cuoi_gui]) if cuoi_gui else {}
    ten_dept = {}
    from ...models.department import Department
    dept_ids = {c.department_id for c in cvs if c.department_id}
    if dept_ids:
        ten_dept = dict(db.execute(select(Department.id, Department.name)
                                   .where(Department.id.in_(dept_ids))).all())

    from ...repositories.san_xuat_kcs_repo import SanXuatKcsRepository
    ten_tk = SanXuatKcsRepository(db).ten_nguoi({c.ghi_chu_ke_hoach_by_id for c in cvs if c.ghi_chu_ke_hoach_by_id})

    def luu_y_buoc(cv) -> list[dict]:
        """Ba loại lưu ý của MỘT bước, luôn đủ ba dòng (loại không có thì noi_dung None → "không có")."""
        qc = the_da_chup(cv.quy_cach_json) or {}
        ky_thuat = (qc.get("ghi_chu_ky_thuat") or "").strip() or None
        kh = (cv.ghi_chu_ke_hoach or "").strip() or None
        return [
            {"loai": "Ghi chú kỹ thuật", "noi_dung": ky_thuat, "nguoi": None, "luc": None},
            {"loai": "Ghi chú kế hoạch", "noi_dung": kh,
             "nguoi": ten_tk.get(cv.ghi_chu_ke_hoach_by_id) if kh else None,
             "luc": thuc_te_hien_thi(cv.ghi_chu_ke_hoach_at) if kh else None},
            {"loai": "Dặn dò", "noi_dung": (cv.ghi_chu or "").strip() or None, "nguoi": None, "luc": None},
        ]

    buoc = []
    for cv in cvs:
        ngoai = cv.loai_buoc == BUOC_THUE_NGOAI or cv.tgc_viec_id is not None
        da_lam = sum(float(b.tot or 0) for b in bc.batch.get(cv.id, ()))
        hong = sum(float(b.hong or 0) for b in bc.batch.get(cv.id, ()))
        t = None if ngoai else dau_vao.tran_ghi(db, cv, repo=sl)
        tn = None if ngoai else dau_vao.tran_nhan(db, cv, repo=sl)
        bd, kt = _moc_phien(bc, cv)
        nhap_kho = None
        if cv in cuoi_gui:
            dong = dong_kho.get(cv.id, [])
            loi_kcs = sum(float(k.so_luong_khong_dat or 0) for k in bc.kcs.get(cv.id, ()))
            nhap_kho = kho.khoi_nhap_kho(db, cv, dong, tot=da_lam, loi_kcs=loi_kcs,
                                         da_dong=lsx.trang_thai == TT_DA_DONG)
        buoc.append({
            "cong_viec_id": cv.id,
            "ten": cv.ten_cong_doan,
            "to": ten_dept.get(cv.department_id) if cv.department_id else None,
            "trang_thai": cv.trang_thai,
            "da_nhan": tn["da_nhan"] if tn else None,
            # Bước đầu chuỗi: số nhận là SỐ VÀO KẾ HOẠCH (không ai giao sang), màn gọi là "Kế hoạch nhận".
            "da_nhan_la_ke_hoach": bool(tn and tn.get("dau_chuoi")),
            "da_lam": da_lam,
            "hong": hong,
            "tran_ghi": t["toi_da"] if t else None,
            "don_vi": cv.don_vi_ra,
            "don_vi_vao": cv.don_vi_vao,
            "bat_dau_luc": bd,
            "ket_thuc_luc": kt,
            "ghi_chu_buoc": cv.ghi_chu,
            "so_loi_kcs": tong_loi.get(cv.id, 0),
            "luu_y": luu_y_buoc(cv),
            "so_loi_chua_xem": loi.get(cv.id, 0),
            "la_thue_ngoai": ngoai,
            "version": cv.version,
            "nhap_kho": nhap_kho,
            "in_chung": _in_chung(cv, chung, da_lam, t),
        })

    # Vật tư: KHÔNG tự tính lại. Mỗi bước lấy nguyên khối `vat_tu_cap` mà tab Vật tư của Việc của tổ
    # đang dùng (board.vat_tu_cap_cua_viec, cùng `_vat_tu_cap` với drawer) — Kế hoạch / Đã xin / Kho đã xuất / Nhập lại / Thực dùng /
    # Tình trạng khớp từng số; màn chỉ xếp các bước cạnh nhau, không cộng gộp.
    vat_tu = []
    for cv in cvs:
        if cv.loai_buoc == BUOC_THUE_NGOAI or cv.tgc_viec_id is not None:
            continue
        cap = board.vat_tu_cap_cua_viec(db, cv, sl)
        if cap["doi_chieu"] or cap["cac_de_nghi"]:
            vat_tu.append({"cong_viec_id": cv.id, "buoc": cv.ten_cong_doan, "vat_tu_cap": cap})

    from ...models.san_xuat import SanXuatGoiPhatHanh
    from ..lenh_sx.ho_so import goi_id_hien_tai
    goi_id = goi_id_hien_tai(db, bc, lsx_id)
    goi = db.get(SanXuatGoiPhatHanh, goi_id) if goi_id is not None else None

    dau = cvs[0] if cvs else None
    quy_cach = (the_da_chup(dau.quy_cach_json) or None) if dau is not None else None
    if chung:
        quy_cach = _quy_cach_cua_bai(db, lsx_id, quy_cach, cvs, chung)
    return {
        "lsx_id": lsx.id,
        "ma": lsx.ma,
        "san_pham": lsx.ten,
        "khach": khach.name if khach is not None else None,
        "don": don.order_no if don is not None else None,
        "so_luong": lsx.so_luong_dat,
        "don_vi": lsx.don_vi_tinh,
        "han_giao": lsx.han_giao_khach,
        "gap": bool(lsx.is_rush),
        "trang_thai": _soi(db, bc, [lsx_id])[lsx_id].trang_thai,
        "buoc": buoc,
        "vat_tu": vat_tu,
        "quy_cach": quy_cach,
        "luu_y": {"ghi_chu_lenh": lsx.ghi_chu},
        "quyen": quyen_xuong.quyen_tren_viec(db, user),
        "phien_ban": goi.version_hien_tai if goi is not None else None,
    }
