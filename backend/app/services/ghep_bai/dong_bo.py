"""Máy tự gộp bước của bài ghép (spec 2026-12-23 mục 6.2, 6.3).

Một hàm đồng bộ DUY NHẤT: `dong_bo_buoc_chung`, chạy trong các thao tác ghi (tạo, thêm, rút, đổi
"Tách sau", đổi routing lệnh con), chạy lại nhiều lần cho cùng kết quả. `phan_tich` là phần chỉ đọc
của nó — trang bài đọc để dựng cột "Làm chung" và danh sách thiếu.

Khâu chuẩn bị giấy (cắt cuộn, tề tờ) KHÔNG đi qua đây: vẫn `_dung_khau_chuan_bi_bai`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select

from ...models.bai_ghep import TT_NHAP, BaiGhep
from ...models.bai_ghep_cong_doan import (
    NGUON_SL_DINH_MUC, NGUON_SL_THU_CONG,
    BaiGhepCongDoan, BaiGhepCongDoanMap, BaiGhepCongDoanVatTu,
)
from ...models.cong_doan import CongDoan
from ...models.don_vi_do import TRAM_CAI, TRAM_CON, TRAM_TO
from ...models.lsx import LB_MAY, LB_THUE_NGOAI, Lsx, LsxCongDoan
from ..bai_ghep_graph import kiem_gop
from ..dong_giay import tram_cua

NHOM_IN = "print"


@dataclass
class KetQuaDongBo:
    #: Nguồn cột "Làm chung": bước In rồi tới các bước sau In còn khớp ở mọi lệnh. Mỗi mục kèm
    #: `buoc` (step_key các bước con) và `ra_con` (bước đổi từ tờ sang con, thường là bế).
    doan_chung: list[dict] = field(default_factory=list)
    #: Vì sao không in chung được (None = in chung được).
    loi_in: str | None = None
    #: Mã các lệnh kết thúc ngay ở In, không có công đoạn để tách hàng.
    het_o_in: list[str] = field(default_factory=list)
    #: Công đoạn mà luật tự động sẽ làm chung tới (In hoặc một bước sau In).
    tu_dong: int | None = None
    #: Các nhóm bước sẽ chạy chung; mỗi nhóm là `[(lsx, bước)]`.
    nhom: list[list[tuple[Lsx, LsxCongDoan]]] = field(default_factory=list)

    @property
    def thieu_chu(self) -> list[str]:
        """Câu chữ cho danh sách thiếu — bài còn câu nào ở đây thì không Sẵn sàng được."""
        dau = [self.loi_in] if self.loi_in else []
        return dau + [f"{ma} chưa có công đoạn sau In để tách hàng" for ma in self.het_o_in]


def _la_cuoi(lsx: Lsx, cd: LsxCongDoan) -> bool:
    return all((c.thu_tu or 0) <= (cd.thu_tu or 0) for c in lsx.cong_doans)


def khoa_khop(lsx: Lsx, cd: LsxCongDoan) -> tuple:
    """Hai bước khớp nhau khi cùng khoá này (luật 1). Chưa gắn công đoạn thì không khớp ai.

    Lệnh kết thúc ngay ở In: máy viết đơn vị ra của bước cuối thành đơn vị thành phẩm, không phải
    vì In khác nhau — so theo đơn vị vào (luật 5: bước In vẫn gộp)."""
    if not cd.cong_doan_id:
        return ("rieng", cd.step_key)
    la_in = cd.nhom == NHOM_IN
    kieu_in = (lsx.quy_cach_json or {}).get("quy_cach_in") if la_in else None
    ra = cd.don_vi_vao if la_in and _la_cuoi(lsx, cd) else cd.don_vi_ra
    return (cd.cong_doan_id, cd.don_vi_vao, ra, kieu_in)


def _mau(nhom) -> LsxCongDoan:
    """Bước lấy tên + đơn vị cho bước chung: tránh bước cuối của một lệnh (đơn vị ra là "cái")."""
    return next((cd for lsx, cd in nhom if not _la_cuoi(lsx, cd)), nhom[0][1])


def _theo_lan(lsx: Lsx, buocs: list[LsxCongDoan]) -> dict[tuple, LsxCongDoan]:
    """`(khoá khớp, lần thứ mấy) → bước` — một công đoạn chạy hai lượt là hai mục riêng."""
    dem: dict[tuple, int] = {}
    ra: dict[tuple, LsxCongDoan] = {}
    for cd in buocs:
        khoa = khoa_khop(lsx, cd)
        dem[khoa] = dem.get(khoa, 0) + 1
        ra[(khoa, dem[khoa])] = cd
    return ra


def _loi_in(cac: list[tuple[Lsx, list[LsxCongDoan], int | None]]) -> str:
    thieu = [lsx.ma for lsx, _b, i in cac if i is None]
    if thieu:
        return f"Bước In của các lệnh khác nhau: {', '.join(thieu)} chưa có bước In"
    dau = [(lsx, buocs[i]) for lsx, buocs, i in cac]
    khac = []
    if len({cd.cong_doan_id for _l, cd in dau}) > 1:
        khac.append("công đoạn")
    if len({(lsx.quy_cach_json or {}).get("quy_cach_in") for lsx, _c in dau}) > 1:
        khac.append("kiểu in")
    if len({khoa_khop(lsx, cd)[1:3] for lsx, cd in dau if cd.cong_doan_id}) > 1:
        khac.append("đơn vị")
    return f"Bước In của các lệnh khác nhau ở {', '.join(khac) or 'công đoạn'}"


def _ra_con(svc, cd: LsxCongDoan) -> bool:
    """Bước đổi từ tờ sang con — nhận theo TRẠM của đơn vị, không theo tên bước."""
    ban_do = svc._tram()
    return (tram_cua(cd.don_vi_vao, ban_do) == TRAM_TO
            and tram_cua(cd.don_vi_ra, ban_do) in (TRAM_CON, TRAM_CAI))


def _muc_doan(svc, nhom) -> dict:
    mau = _mau(nhom)
    return {"cong_doan_id": mau.cong_doan_id, "ten": mau.ten,
            "buoc": [cd.step_key for _l, cd in nhom], "ra_con": _ra_con(svc, mau)}


def _dang_chung(svc, bg: BaiGhep, doan) -> int:
    """Số bước sau In ĐANG chạy chung theo bản đã lưu (đếm liên tiếp từ đầu đoạn)."""
    co = {m.lsx_step_key for c in svc._buoc_chungs(bg) for m in c.thanh_phans}
    n = 0
    while n < len(doan) and all(cd.step_key in co for _l, cd in doan[n]):
        n += 1
    return n


def phan_tich(svc, bg: BaiGhep, lsx_map: dict[int, Lsx]) -> KetQuaDongBo:
    """Chỉ ĐỌC: bước nào chạy chung theo luật 6.2."""
    kq = KetQuaDongBo()
    lsxs = [lsx_map[tv.lsx_id] for tv in bg.thanh_viens if tv.lsx_id in lsx_map]
    if len(lsxs) < 2:
        return kq
    khau = svc._id_khau()
    cac: list[tuple[Lsx, list[LsxCongDoan], int | None]] = []
    for lsx in lsxs:
        buocs = [cd for cd in sorted(lsx.cong_doans, key=lambda c: (c.thu_tu or 0, c.id or 0))
                 if cd.cong_doan_id not in khau]
        i_in = next((i for i, cd in enumerate(buocs) if cd.nhom == NHOM_IN), None)
        cac.append((lsx, buocs, i_in))

    buocs_g, canhs_g = svc._do_thi_cua(bg)
    nhan: list[list[str]] = []

    def _nhan(nhom: list[tuple[Lsx, LsxCongDoan]]) -> bool:
        """Luật 2: nhóm nào gộp vào sinh vòng thì để riêng."""
        keys = [cd.step_key for _l, cd in nhom]
        if kiem_gop(buocs_g, canhs_g, [*nhan, keys]):
            return False
        nhan.append(keys)
        kq.nhom.append(nhom)
        return True

    # Trước In: công đoạn mọi lệnh đều có và khớp. Bước cuối của mỗi lệnh không bao giờ gộp.
    truoc = [_theo_lan(lsx, buocs[:i_in] if i_in is not None else buocs[:-1])
             for lsx, buocs, i_in in cac]
    for khoa, cd_dau in truoc[0].items():
        if all(khoa in t for t in truoc[1:]):
            _nhan([(cac[n][0], t[khoa]) for n, t in enumerate(truoc)])

    # In: các lượt liền nhau, lượt nào khớp ở mọi lệnh thì gộp.
    khoi_in: list[list[LsxCongDoan]] = []
    for _lsx, buocs, i_in in cac:
        khoi = []
        if i_in is not None:
            for cd in buocs[i_in:]:
                if cd.nhom != NHOM_IN:
                    break
                khoi.append(cd)
        khoi_in.append(khoi)
    in_cuoi: LsxCongDoan | None = None
    if all(khoi_in):
        for luot in range(min(len(k) for k in khoi_in)):
            nhom = [(cac[n][0], khoi[luot]) for n, khoi in enumerate(khoi_in)]
            if len({khoa_khop(lsx, cd) for lsx, cd in nhom}) == 1 and nhom[0][1].cong_doan_id:
                if _nhan(nhom):
                    in_cuoi = nhom[0][1]
    kq.het_o_in = [lsx.ma for n, (lsx, buocs, _i) in enumerate(cac)
                   if khoi_in[n] and khoi_in[n][-1] is buocs[-1]]
    if in_cuoi is None:
        kq.loi_in = _loi_in(cac)
        return kq
    nhom_in = next(n for n in reversed(kq.nhom) if n[0][1] is in_cuoi)
    kq.doan_chung.append(_muc_doan(svc, nhom_in))
    kq.tu_dong = in_cuoi.cong_doan_id
    # Còn lượt In nào chạy riêng (lệch số lượt hoặc lệch kiểu) thì đó đã là chỗ lệch đầu tiên.
    so_luot_in = {len(k) for k in khoi_in}
    if len(so_luot_in) != 1 or sum(n[0][1].nhom == NHOM_IN for n in kq.nhom) < so_luot_in.pop():
        return kq

    # Sau In: đi lần lượt, lệch hoặc sinh vòng ở chỗ đầu tiên là dừng.
    sau = [buocs[i_in + len(khoi_in[n]):] for n, (_l, buocs, i_in) in enumerate(cac)]
    doan: list[list[tuple[Lsx, LsxCongDoan]]] = []
    thu = list(nhan)
    j = 0
    while all(j < len(s) - 1 for s in sau):
        nhom = [(cac[n][0], s[j]) for n, s in enumerate(sau)]
        if len({khoa_khop(lsx, cd) for lsx, cd in nhom}) != 1 or not nhom[0][1].cong_doan_id:
            break
        keys = [cd.step_key for _l, cd in nhom]
        if kiem_gop(buocs_g, canhs_g, [*thu, keys]):
            break
        thu.append(keys)
        doan.append(nhom)
        kq.doan_chung.append(_muc_doan(svc, nhom))
        j += 1

    # Tự động: chung tới hết bước đầu tiên ra con; không có bước đó thì hết đoạn khớp.
    tu_dong = 0
    if not kq.doan_chung[0]["ra_con"]:
        tu_dong = next((k + 1 for k, d in enumerate(kq.doan_chung[1:]) if d["ra_con"]), len(doan))
    kq.tu_dong = kq.doan_chung[tu_dong]["cong_doan_id"]

    moc = bg.tach_sau_cong_doan_id
    toi = 0 if moc == in_cuoi.cong_doan_id else next(
        (k + 1 for k, nhom in enumerate(doan) if nhom[0][1].cong_doan_id == moc), None)
    if toi is None:
        # Bài đã Sẵn sàng, đang giữ hàng hay đã đi tiếp thì KHÔNG tự đổi bước đang chạy chung.
        dong_bang = bg.id is not None and (bg.trang_thai != TT_NHAP or bg.giu_cho_bat)
        toi = _dang_chung(svc, bg, doan) if dong_bang else tu_dong
    for nhom in doan[:toi]:
        _nhan(nhom)
    return kq


def _chep_vat_tu(svc, chung: BaiGhepCongDoan, nguon: list[LsxCongDoan]) -> None:
    """Luật 6.3: chép vật tư (không phải giấy) của các bước con, gộp theo mã. Chỉ THÊM mã chưa có —
    số người đã sửa không bị đè."""
    co = {v.vat_tu_id for v in chung.vat_tus}
    theo_ma: dict[int, list] = {}
    for cd in nguon:
        for v in cd.vat_tus:
            if v.hang_loai == "vat_tu" and v.vat_tu_id not in co:
                theo_ma.setdefault(v.vat_tu_id, []).append(v)
    thu_tu = max((v.thu_tu for v in chung.vat_tus), default=-1)
    for vat_tu_id, dong in theo_ma.items():
        thu_tu += 1
        dinh_muc = all(v.tu_dong and not v.sua_tay for v in dong)
        mau = dong[0]
        chung.vat_tus.append(BaiGhepCongDoanVatTu(
            vat_tu_id=vat_tu_id, vat_tu_ma_snapshot=mau.vat_tu_ma_snapshot,
            vat_tu_ten_snapshot=mau.vat_tu_ten_snapshot, don_vi_snapshot=mau.don_vi_snapshot,
            # Dòng định mức: số này chỉ là tạm, `_tinh_lai` tính lại theo quy cách + số tờ của bài.
            so_luong=sum(float(v.so_luong or 0) for v in dong), thu_tu=thu_tu,
            nguon_so_luong=NGUON_SL_DINH_MUC if dinh_muc else NGUON_SL_THU_CONG,
        ))


def _tao_buoc_chung(svc, bg: BaiGhep, nhom) -> BaiGhepCongDoan:
    cds = [cd for _l, cd in nhom]
    mau = _mau(nhom)
    chung = BaiGhepCongDoan(
        bai_ghep_id=bg.id, cong_doan_id=mau.cong_doan_id, ten=mau.ten, nhom=mau.nhom,
        loai_buoc=mau.loai_buoc, bat_buoc=bool(mau.bat_buoc), so_gio_ke_hoach=0,
        don_vi_vao=mau.don_vi_vao, don_vi_ra=mau.don_vi_ra, thu_tu=int(mau.thu_tu or 0),
    )
    # Máy chỉ là gợi ý; bộ phận điền khi các lệnh con cùng một bộ phận.
    if mau.loai_buoc == LB_MAY:
        chung.may_id = svc._may_cho_luot_chung(mau.cong_doan_id, cds)
    if mau.loai_buoc != LB_THUE_NGOAI and len({cd.department_id for cd in cds}) == 1:
        chung.department_id = mau.department_id
    svc.db.add(chung)
    return chung


def dong_bo_buoc_chung(svc, bg: BaiGhep, lsx_map: dict[int, Lsx], *, actor) -> KetQuaDongBo:
    """GHI lớp bước chung cho đúng `phan_tich`. KHÔNG commit, không sắp thứ tự, không tính số —
    bên gọi (`GhepBaiService._dong_bo`) làm tiếp."""
    db = svc.db
    kq = phan_tich(svc, bg, lsx_map)

    moc = bg.tach_sau_cong_doan_id
    if moc is not None and moc not in {d["cong_doan_id"] for d in kq.doan_chung}:
        bg.tach_sau_cong_doan_id = None
        ten = db.get(CongDoan, moc)
        svc.audit.create(
            actor_user_id=getattr(actor, "id", None), action="sua_bai_ghep",
            target=f"bai_ghep:{bg.id}", commit=False,
            detail=(f"{bg.ma}: công đoạn “{ten.ten if ten else moc}” không còn khớp ở mọi lệnh, "
                    "làm chung về tự động"))

    khau = svc._id_khau()
    hien = [c for c in svc._buoc_chungs(bg) if c.cong_doan_id not in khau]
    con: dict[int, set[str]] = {c.id: set() for c in hien}
    maps = list(db.execute(
        select(BaiGhepCongDoanMap).where(BaiGhepCongDoanMap.bai_ghep_cong_doan_id.in_(con))
    ).scalars()) if con else []
    for m in maps:
        con[m.bai_ghep_cong_doan_id].add(m.lsx_step_key)

    # Ghép mỗi nhóm muốn có với dòng cũ trùng nhiều bước con nhất (cùng công đoạn): giữ dòng cũ là
    # giữ bộ phận, vật tư, khuôn, ghi chú người đã khai — kể cả khi bài vừa thêm hay bớt một lệnh.
    cap = sorted(
        ((len(con[c.id] & {cd.step_key for _l, cd in nhom}), i, c)
         for i, nhom in enumerate(kq.nhom) for c in hien
         if c.cong_doan_id == nhom[0][1].cong_doan_id),
        key=lambda x: (-x[0], x[1], x[2].id),
    )
    giu: dict[int, BaiGhepCongDoan] = {}
    da_dung: set[int] = set()
    for trung, i, c in cap:
        if trung and i not in giu and c.id not in da_dung:
            giu[i] = c
            da_dung.add(c.id)

    bo = [c for c in hien if c.id not in da_dung]
    if bo:
        svc.audit.create(
            actor_user_id=getattr(actor, "id", None), action="sua_bai_ghep",
            target=f"bai_ghep:{bg.id}", commit=False,
            detail=f"{bg.ma}: bỏ bước chung {', '.join(c.ten for c in bo)}")
        for c in bo:
            db.delete(c)

    # Xoá hết map lệch rồi mới thêm: `lsx_step_key` là duy nhất trên toàn bảng.
    them: list[tuple[int, list]] = []
    for i, nhom in enumerate(kq.nhom):
        c = giu.get(i)
        if c is None:
            continue
        muon = {cd.step_key for _l, cd in nhom}
        for m in maps:
            if m.bai_ghep_cong_doan_id == c.id and m.lsx_step_key not in muon:
                db.delete(m)
    db.flush()
    for i, nhom in enumerate(kq.nhom):
        c = giu.get(i)
        if c is None:
            c = _tao_buoc_chung(svc, bg, nhom)
            db.flush()
            moi = nhom
        else:
            mau = _mau(nhom)
            c.ten, c.nhom = mau.ten, mau.nhom
            c.don_vi_vao, c.don_vi_ra = mau.don_vi_vao, mau.don_vi_ra
            moi = [(lsx, cd) for lsx, cd in nhom if cd.step_key not in con[c.id]]
        them.append((c.id, moi))
        _chep_vat_tu(svc, c, [cd for _l, cd in moi])
    for chung_id, moi in them:
        for lsx, cd in moi:
            db.add(BaiGhepCongDoanMap(
                bai_ghep_cong_doan_id=chung_id, lsx_id=lsx.id, lsx_step_key=cd.step_key))
    db.flush()
    return kq
