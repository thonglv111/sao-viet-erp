"""DANH SÁCH VIỆC thuê gia công (spec 2026-12-24): mỗi việc một dòng, mỗi dòng một việc kế tiếp.

Tình trạng DẪN XUẤT từ chứng từ, không lưu:
  · `dat`   chưa đặt nhà (kể cả đang ở đơn nháp cũ)
  · `di`    đã đặt, không có gì ở ngoài mà việc chưa xong: chờ mang đi
  · `ngoai` nhà gia công đang giữ hàng (trọn gói nhà tự lo giấy: đặt xong là vào đây)
  · `tra`   việc xong, còn lần nhận có số đạt chưa có phiếu chi
  · `xong`  việc xong, không còn gì phải trả
Việc chưa xong lúc nào cũng ít nên đọc hết rồi đếm; việc xong dồn lại theo năm nên đếm, cắt trang ở SQL."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ...models.san_xuat import CV_HOAN_THANH
from ...models.thue_gia_cong import KIEU_TRON_GOI
from ...repositories.loc_danh_sach import hom_nay_vn
from ...repositories.san_xuat_san_luong_repo import SanXuatSanLuongRepository
from ...repositories.thue_gia_cong_repo import ThueGiaCongRepository
from . import so_lieu, thong_tin_lenh
from .viec import co_buoc_truoc

TT_DAT, TT_DI, TT_NGOAI, TT_TRA, TT_XONG = "dat", "di", "ngoai", "tra", "xong"
TINH_TRANG = (TT_DAT, TT_DI, TT_NGOAI, TT_TRA, TT_XONG)
SONG = "song"                       # mọi việc chưa Xong
NHAN = {TT_DAT: "Chưa đặt", TT_DI: "Chờ mang đi", TT_NGOAI: "Đang ở ngoài", TT_TRA: "Chờ trả tiền",
        TT_XONG: "Xong"}
NUT_DAT, NUT_DI, NUT_NHAN, NUT_KET_THUC, NUT_TRA = "dat", "di", "nhan", "ket_thuc", "tra"
_EPS = 1e-9


def buoc_truoc_het_hang(db: Session, truoc: list) -> bool:
    """Các bước trước đã xong và không còn hàng tốt nào chưa giao sang."""
    sx = SanXuatSanLuongRepository(db)
    return bool(truoc) and all(
        c.trang_thai == CV_HOAN_THANH and sx.tong_tot(c.id) - sx.tong_da_giao(c.id) <= _EPS for c in truoc)


def du_hang(*, tron_goi: bool, sl_dat: float, s: dict, cho: float, truoc_het: bool, them: float = 0.0) -> bool:
    """Nhận thêm `them` là đủ, việc tự xong? Trọn gói: đạt cộng hỏng tới số đặt. Một phần: hết hàng ở
    ngoài, không còn lần giao chờ mang đi, và tổ trước đã hết hàng hoặc đã mang đi đủ số vào kế hoạch
    (`giao_ke_hoach`, có tính bù hao: mang đúng số đặt chưa phải là đủ)."""
    if tron_goi:
        return s["dat"] + s["hong"] + them >= sl_dat - _EPS
    return (bool(s["co_giao"]) and s["con_ngoai"] - them <= _EPS and cho <= _EPS
            and (truoc_het or s["giao_ke_hoach"] >= sl_dat - _EPS))


def _ten_cho(truoc: list, ten_to: dict[int, str]) -> str:
    if not truoc:
        return "Chờ bước trước"
    ten = list(dict.fromkeys(
        ten_to.get(c.department_id) or c.ten_cong_doan or "bước trước" for c in truoc if c.trang_thai != CV_HOAN_THANH
    )) or list(dict.fromkeys(ten_to.get(c.department_id) or c.ten_cong_doan or "bước trước" for c in truoc))
    return "Chờ " + " và ".join(ten[:2])


def dong(db: Session, viecs) -> list[dict]:
    """Dữ liệu một dòng cho từng việc, giữ thứ tự đưa vào."""
    viecs = list(viecs)
    if not viecs:
        return []
    repo = ThueGiaCongRepository(db)
    ids = [v.id for v in viecs]
    song = {vid: c for vid, c in repo.dong_song_cua_nhieu_viec(ids).items() if c[1].dat_luc is not None}
    sl = so_lieu.cua_dong(db, [dd for dd, _ in song.values()], {v.id: v for v in viecs})
    cvs = repo.cong_viec_cua_nhieu_viec(ids)
    mo = {vid for vid in ids if vid not in song or song[vid][0].hoan_tat_luc is None}
    dau = {vid: cvs[vid][0] for vid in mo if cvs.get(vid)}
    bg = repo.ban_giao_cho_nhan_nhieu([c.id for c in dau.values()])
    truoc = SanXuatSanLuongRepository(db).cong_viec_chang_truoc_nhieu(dau.values())
    ten_to = repo.ten_to({c.department_id for ds in truoc.values() for c in ds})
    vt = repo.vat_tu_xuong_cap({c.lsx_cong_doan_id for vid in mo for c in cvs.get(vid, []) if c.lsx_cong_doan_id})
    cho_tra = repo.phieu_nhan_cho_tra_cua_dong([dd.id for dd, _ in song.values() if dd.hoan_tat_luc is not None])
    lenh = thong_tin_lenh.cua_viec(db, viecs)
    ma_bg = {v.bai_ghep_id: (b.ma if (b := repo.bai_ghep(v.bai_ghep_id)) else None)
             for v in viecs if v.bai_ghep_id}
    hom_nay = hom_nay_vn()
    out: list[dict] = []
    for v in viecs:
        dd, don = song.get(v.id, (None, None))
        s = sl.get(dd.id) if dd is not None else None
        cv = dau.get(v.id)
        ds_truoc = truoc.get(cv.id, []) if cv is not None else []
        cho_di = sum(float(b.so_luong) for b in bg.get(cv.id, [])) if cv is not None else 0.0
        tron_goi = v.kieu == KIEU_TRON_GOI
        xuong_cap = (tron_goi and bool(v.xuong_cap_giay)) or any(
            vt.get(c.lsx_cong_doan_id or 0) for c in cvs.get(v.id, []))
        cho = None
        nut = nut_phu = None
        ket_thuc_duoc = False
        phieu_tra: list[int] = []
        if dd is None:
            tt, nut = TT_DAT, NUT_DAT
        elif dd.hoan_tat_luc is not None:
            phieu_tra = cho_tra.get(dd.id, [])
            tt, nut = (TT_TRA, NUT_TRA) if phieu_tra else (TT_XONG, None)
        elif tron_goi:
            if xuong_cap and not s["co_giao"]:
                tt, nut = TT_DI, NUT_DI
            else:
                tt, nut = TT_NGOAI, NUT_NHAN
        else:
            co_truoc = bool(ds_truoc) or co_buoc_truoc(repo, cv)
            di_duoc = cho_di > _EPS or (cv is not None and not co_truoc)
            if s["con_ngoai"] > _EPS:
                tt, nut = TT_NGOAI, NUT_NHAN
                nut_phu = NUT_DI if cho_di > _EPS else None
            else:
                tt = TT_DI
                ket_thuc_duoc = bool(s["co_giao"])
                if di_duoc:
                    nut = NUT_DI
                elif ket_thuc_duoc and buoc_truoc_het_hang(db, ds_truoc):
                    nut = NUT_KET_THUC
                else:
                    cho = _ten_cho(ds_truoc, ten_to)
        ds_lenh = lenh.get(v.id, [])
        out.append({
            "viec_id": v.id, "phien_ban": don.version if don is not None else v.version,
            "don_id": don.id if don else None, "don_dong_id": dd.id if dd else None, "ma_don": don.ma if don else None,
            "kieu": v.kieu, "ten_viec": v.ten_viec, "so_buoc": len({c.step_key or c.id for c in cvs.get(v.id, [])}),
            "lsx_id": v.lsx_id, "bai_ghep_id": v.bai_ghep_id, "bai_ghep_ma": ma_bg.get(v.bai_ghep_id), "lenh": ds_lenh,
            "so_luong": float(dd.sl_dat) if dd is not None else (float(v.sl_can) if v.sl_can is not None else None),
            "don_vi": v.don_vi, "xuong_cap_giay": bool(v.xuong_cap_giay), "xuong_cap": xuong_cap,
            "nha_id": don.nha_cung_cap_id if don else None, "nha_ten": don.nha_cung_cap_ten if don else None,
            "ngay_dat": don.ngay_dat if don else None, "ngay_hen_ve": don.ngay_hen_ve if don else None,
            "qua_hen": bool(don is not None and don.ngay_hen_ve and don.ngay_hen_ve < hom_nay
                            and tt in (TT_DI, TT_NGOAI)),
            "don_gia": float(dd.don_gia or 0) if dd is not None else None,
            "tien_cong": s["tam_tinh"] if s else 0.0,
            "dat": s["dat"] if s else 0.0, "hong": s["hong"] if s else 0.0,
            "hut": float(dd.hao_hut) if dd is not None and dd.hao_hut is not None else None,
            "da_mang_di": so_lieu.quy_doi_len(s["giao_quy_doi"], 1) if s else 0.0, "con_ngoai": s["con_ngoai"] if s else 0.0,
            "co_nhan": bool(s and s["co_nhan"]),
            "tinh_trang": tt, "nhan": NHAN[tt], "nut": nut, "nut_phu": nut_phu, "cho": cho,
            "ket_thuc_duoc": ket_thuc_duoc, "phieu_nhan_cho_tra": phieu_tra,
            "xong_luc": dd.hoan_tat_luc if dd is not None else None,
        })
    return out


def _thu_tu(d: dict) -> tuple:
    """Theo thứ tự các chặng; trong một chặng thì hẹn về gần trước, rồi hạn giao gần trước."""
    han = [l["han_giao"] for l in d["lenh"] if l["han_giao"]]
    return (TINH_TRANG.index(d["tinh_trang"]), d["ngay_hen_ve"].isoformat() if d["ngay_hen_ve"] else "9999",
            min(han).isoformat() if han else "9999", d["viec_id"])


def _thuoc(d: dict, loc: str) -> bool:
    if loc == SONG:
        return d["tinh_trang"] != TT_XONG
    # Hàng đang ở ngoài mà tổ trước vừa giao thêm đợt: người đi giao lọc "Chờ mang đi" vẫn phải thấy.
    return d["tinh_trang"] == loc or (loc == TT_DI and d["nut_phu"] == NUT_DI)


def danh_sach(db: Session, *, tinh_trang: str = SONG, q: str | None = None,
              tu_ngay=None, den_ngay=None, page: int = 1, size: int = 25) -> dict:
    """Kỳ chỉ lọc việc Xong (theo ngày xong); việc chưa xong lúc nào cũng phải thấy hết."""
    repo = ThueGiaCongRepository(db)
    q = (q or "").strip()
    loc = {"q": q, "tu_ngay": tu_ngay, "den_ngay": den_ngay}
    size = max(1, min(int(size or 25), 200))
    page = max(1, int(page or 1))
    rows = sorted(dong(db, repo.viec_theo_nhom("chua_xong", q=q)), key=_thu_tu)
    facets = {k: sum(1 for d in rows if _thuoc(d, k)) for k in (SONG, TT_DAT, TT_DI, TT_NGOAI, TT_TRA)}
    facets[TT_XONG] = repo.dem_viec_xong(**loc)
    if tinh_trang == TT_XONG:
        items = dong(db, repo.viec_theo_nhom("xong", **loc, limit=size, offset=(page - 1) * size))
        tong = facets[TT_XONG]
    else:
        rows = [d for d in rows if _thuoc(d, tinh_trang)]
        items, tong = rows[(page - 1) * size: page * size], len(rows)
    return {"items": items, "total": tong, "page": page, "size": size, "facets": facets}


def mot(db: Session, viec_id: int) -> dict:
    v = ThueGiaCongRepository(db).viec(viec_id)
    if v is None:
        raise ValueError("Việc gia công không còn — tải lại danh sách.")
    return dong(db, [v])[0]
