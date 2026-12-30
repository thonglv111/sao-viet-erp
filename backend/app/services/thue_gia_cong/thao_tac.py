"""Bốn thao tác của màn Thuê gia công (spec 2026-12-24): Đặt nhà, Mang đi, Nhận về, Huỷ lần cuối.

Mỗi thao tác nhận MỘT hay NHIỀU việc và là MỘT giao dịch: một việc lỗi thì không việc nào được ghi.
Báo kho, báo tổ chỉ chạy sau commit. `phien_ban` = version của đơn khi việc đã đặt, của việc khi chưa."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from ...models.thue_gia_cong import KIEU_TRON_GOI
from ...repositories.don_vi_do_repo import DonViDoRepository, nhan_don_vi
from ...repositories.loc_danh_sach import hom_nay_vn
from ...repositories.san_xuat_san_luong_repo import SanXuatSanLuongRepository
from ...repositories.thue_gia_cong_repo import ThueGiaCongRepository
from . import danh_sach_viec as ds
from . import don as don_svc
from . import hoan_tat as ht_svc
from . import nhan_dv_chang, kiem_version, so_lieu, so_ngoai, so_vi, thong_tin_lenh
from . import phieu_giao as pg_svc
from . import phieu_nhan as pn_svc

_EPS = 1e-9
MAX_VIEC = 50
LAN_DAT, LAN_DI, LAN_NHAN, LAN_XONG, LAN_TRA = "dat", "di", "nhan", "xong", "tra"


@contextmanager
def _mot_giao_dich(db: Session):
    """Gộp nhiều bước ghi: lỗi thì bỏ hết, xong thì commit một lần rồi mới chạy phần báo."""
    sau: list = []
    try:
        yield sau
        db.commit()
    except Exception:
        db.rollback()
        raise
    for f in sau:
        f()


def _kiem_ds(viec: list[dict]) -> list[dict]:
    if not viec:
        raise ValueError("Chưa chọn việc nào.")
    if len(viec) > MAX_VIEC:
        raise ValueError(f"Một lượt tối đa {MAX_VIEC} việc.")
    if len({int(x["viec_id"]) for x in viec}) != len(viec):
        raise ValueError("Một việc chỉ được chọn một lần trong cùng lượt.")
    return viec


def _da_dat(db: Session, viec_ids, *, mot_nha: bool = True) -> dict[int, tuple]:
    """`{viec_id: (dòng đơn, đơn)}` của các việc đã đặt nhà; thiếu việc nào thì báo việc đó."""
    repo = ThueGiaCongRepository(db)
    song = {vid: c for vid, c in repo.dong_song_cua_nhieu_viec(viec_ids).items() if c[1].dat_luc is not None}
    viecs = repo.nhieu_viec(viec_ids)
    for vid in viec_ids:
        if vid not in viecs:
            raise ValueError("Việc gia công không còn — tải lại danh sách.")
        if vid not in song:
            raise ValueError(f"“{viecs[vid].ten_viec}” chưa đặt nhà gia công.")
    if mot_nha and len({don.nha_cung_cap_id for _, don in song.values()}) > 1:
        raise ValueError("Chọn các việc cùng một nhà gia công.")
    return song


def _lsx_ids(db: Session, viec_ids) -> list[int]:
    viecs = ThueGiaCongRepository(db).nhieu_viec(viec_ids).values()
    return sorted({l["lsx_id"] for ds_l in thong_tin_lenh.cua_viec(db, viecs).values() for l in ds_l})


def _ket_qua(db: Session, viec_ids, ban_giao: list | None = None, canh_bao: list | None = None) -> dict:
    return {"viec_ids": list(viec_ids), "lsx_ids": _lsx_ids(db, viec_ids),
            "ban_giao": [r for ds_r in ban_giao or [] for r in ds_r], "canh_bao": canh_bao or []}


# --- Đặt nhà --------------------------------------------------------------------------------
def dat_nha(db: Session, *, user, nha_cung_cap_id: int, ngay_hen_ve: date | None, viec: list[dict]) -> dict:
    """`viec` = `[{viec_id, phien_ban, don_gia, xuong_cap_giay?, sl_dat?}]`. Mỗi việc một đơn, số đặt
    là số cần của việc; việc không có số cần (trọn gói chưa có số) thì phải gửi `sl_dat`."""
    repo = ThueGiaCongRepository(db)
    hom_nay = hom_nay_vn()
    if ngay_hen_ve and ngay_hen_ve < hom_nay:
        raise ValueError("Ngày hẹn về đã qua — chọn từ hôm nay trở đi.")
    with _mot_giao_dich(db) as sau:
        for x in sorted(_kiem_ds(viec), key=lambda x: int(x["viec_id"])):
            v = repo.khoa_viec(int(x["viec_id"]))
            if v is None:
                raise ValueError("Việc gia công không còn — tải lại danh sách.")
            kiem_version(v, x.get("phien_ban"), f"Việc “{v.ten_viec}”")
            sl_dat = float(v.sl_can) if v.sl_can else x.get("sl_dat")
            if not sl_dat:
                raise ValueError(f"Nhập số lượng thuê làm cho “{v.ten_viec}”.")
            don_svc.tao(db, user=user, nha_cung_cap_id=nha_cung_cap_id, ngay_dat=hom_nay, ngay_hen_ve=ngay_hen_ve,
                        dong=[{"viec_id": v.id, "sl_dat": sl_dat, "don_gia": x.get("don_gia") or 0,
                               "xuong_cap_giay": x.get("xuong_cap_giay")}], sau=sau)
    return _ket_qua(db, [int(x["viec_id"]) for x in viec])


# --- Mang đi --------------------------------------------------------------------------------
def mang_di_moi(db: Session, viec_ids: list[int], *, kho_xem: set[int] | None) -> dict:
    song = _da_dat(db, viec_ids)
    out = []
    for vid in viec_ids:
        dd, don = song[vid]
        moi = pg_svc.du_lieu_moi(db, don.id, kho_xem=kho_xem)
        dong = next((d for d in moi["dong"] if d["don_dong_id"] == dd.id), None)
        if dong is None:
            raise ValueError("Có việc đã xong — tải lại danh sách.")
        out.append({**dong, "phien_ban": don.version, "ngay_hen_ve": don.ngay_hen_ve})
    don = song[viec_ids[0]][1]
    return {"nha_ten": don.nha_cung_cap_ten, "xem_ton": kho_xem is None or bool(kho_xem), "viec": out}


def mang_di(db: Session, *, user, viec: list[dict]) -> dict:
    """`viec` = `[{viec_id, phien_ban, giao_ban_thanh_pham, sl_go?, vat_tu:[…], giay?}]`."""
    ids = [int(x["viec_id"]) for x in _kiem_ds(viec)]
    ban_giao: list[list] = []
    with _mot_giao_dich(db) as sau:
        song = _da_dat(db, ids)
        da_ghi: set[int] = set()        # đơn cũ nhiều việc: lần ghi đầu đã tăng version của đơn
        for x in viec:
            dd, don = song[int(x["viec_id"])]
            _, kq = pg_svc.lap(db, user=user, don_id=don.id, sau=sau,
                               expected_version=None if don.id in da_ghi else x.get("phien_ban"),
                               dong=[{**x, "don_dong_id": dd.id}])
            da_ghi.add(don.id)
            ban_giao.append(kq)
    return _ket_qua(db, ids, ban_giao)


# --- Nhận về --------------------------------------------------------------------------------
def _trang_thai_du(db: Session, viec_id: int, dd, them: float = 0.0) -> bool:
    """Nhận thêm `them` thì việc tự xong?"""
    repo = ThueGiaCongRepository(db)
    v = repo.viec(viec_id)
    cvs = repo.cong_viec_cua_viec(viec_id)
    s = so_lieu.cua_dong(db, [dd], {v.id: v})[dd.id]
    cho, het = 0.0, True
    if v.kieu != KIEU_TRON_GOI and cvs:
        cho = sum(float(b.so_luong) for b in repo.ban_giao_cho_nhan(cvs[0].id))
        truoc = SanXuatSanLuongRepository(db).cong_viec_chang_truoc(cvs[0])
        # Không có tổ trước thì nhà gia công nhận hàng gõ tay: đủ khi đã mang đi đủ số đặt.
        het = ds.buoc_truoc_het_hang(db, truoc)
    return ds.du_hang(tron_goi=v.kieu == KIEU_TRON_GOI, sl_dat=float(dd.sl_dat), s=s, cho=cho, truoc_het=het,
                      them=them)


def nhan_ve_moi(db: Session, viec_ids: list[int], *, user, co_quyen_module: bool) -> dict:
    song = _da_dat(db, viec_ids)
    ngoai = so_ngoai.cua_dong(db, [dd.id for dd, _ in song.values()])
    out = []
    for vid in viec_ids:
        dd, don = song[vid]
        moi = pn_svc.du_lieu_moi(db, don.id, user=user, co_quyen_module=co_quyen_module)
        dong = next((d for d in moi["dong"] if d["don_dong_id"] == dd.id), None)
        if dong is None:
            if dd.hoan_tat_luc is not None:
                raise ValueError("Có việc đã xong — tải lại danh sách.")
            raise PermissionError(pn_svc.THIEU_QUYEN)
        con = dong["con_ngoai"]
        if con is None:                 # trọn gói: phần còn lại tới số đặt
            con = max(dong["sl_dat"] - dong["da_dat"] - dong["da_hong"], 0.0)
        out.append({**dong, "phien_ban": don.version, "ngay_hen_ve": don.ngay_hen_ve, "con_lai": con,
                    "het_la_xong": _trang_thai_du(db, vid, dd, con),
                    "vat_tu_ngoai": [m for m in ngoai.get(dd.id, {}).get("vat_tu", []) if m["con_ngoai"] > _EPS]})
    don = song[viec_ids[0]][1]
    return {"nha_ten": don.nha_cung_cap_ten, "viec": out}


def _gac_ket_thuc(db: Session, *, user, co_quyen_module: bool, don, dd) -> None:
    """Kết thúc việc mà không nhận thêm hàng: vẫn theo quyền nhận về."""
    if co_quyen_module:
        return
    moi = pn_svc.du_lieu_moi(db, don.id, user=user, co_quyen_module=False)
    if all(d["don_dong_id"] != dd.id for d in moi["dong"]):
        raise PermissionError(pn_svc.THIEU_QUYEN)


def nhan_ve(db: Session, *, user, co_quyen_module: bool, viec: list[dict]) -> dict:
    """`viec` = `[{viec_id, phien_ban, sl_dat, sl_hong, noi_ve, dich_cong_viec_id?, ngay_khach_nhan?,
    khong_ve_nua: bool|None, tra_ve: [...]}]`. Đủ số thì việc tự xong; chưa đủ phải chọn còn về tiếp
    (`khong_ve_nua=False`) hay kết thúc ở đây (`True`)."""
    ids = [int(x["viec_id"]) for x in _kiem_ds(viec)]
    repo = ThueGiaCongRepository(db)
    ten_dv = DonViDoRepository(db).ten_theo_ma()
    ban_giao: list[list] = []
    canh_bao: list[str] = []
    luc = datetime.now(timezone.utc)
    with _mot_giao_dich(db) as sau:
        song = _da_dat(db, ids)
        da_ghi: set[int] = set()
        for x in viec:
            vid = int(x["viec_id"])
            dd, don = song[vid]
            v = repo.viec(vid)
            bo = x.get("khong_ve_nua")
            pb = None if don.id in da_ghi else x.get("phien_ban")
            so = float(x.get("sl_dat") or 0) + float(x.get("sl_hong") or 0)
            if so > _EPS:
                _, kq, cb = pn_svc.lap(db, user=user, co_quyen_module=co_quyen_module, don_id=don.id,
                                       expected_version=pb, dong=[{**x, "don_dong_id": dd.id}], luc=luc, sau=sau)
                ban_giao.append(kq)
                canh_bao.extend(cb)
                pb = None
            elif not bo:
                raise ValueError(f"“{v.ten_viec}”: gõ số đạt hoặc số hỏng.")
            else:
                _gac_ket_thuc(db, user=user, co_quyen_module=co_quyen_module, don=don, dd=dd)
                s = so_lieu.cua_dong(db, [dd], {v.id: v})[dd.id]
                if not (s["co_nhan"] if v.kieu == KIEU_TRON_GOI else s["co_giao"]):
                    raise ValueError(f"“{v.ten_viec}” chưa có hàng đi hay về — không làm nữa thì huỷ đặt.")
            xong = _trang_thai_du(db, vid, dd)
            if not xong and bo is None:
                s = so_lieu.cua_dong(db, [dd], {v.id: v})[dd.id]
                con = (float(dd.sl_dat) - s["dat"] - s["hong"]) if v.kieu == KIEU_TRON_GOI else s["con_ngoai"]
                dv = nhan_dv_chang(ten_dv, s["don_vi_nhan"] or "")
                raise ValueError(
                    f"“{v.ten_viec}” còn {so_vi(con)} {dv} chưa về — chọn Còn về tiếp hoặc Không về nữa.".replace("  ", " ")
                    if con > _EPS else
                    f"“{v.ten_viec}” đã về hết nhưng tổ trước chưa xong — chọn Còn mang đi tiếp hoặc Xong việc này.")
            if xong or bo:
                ht_svc.hoan_tat(db, user=user, don_dong_id=dd.id, expected_version=pb, tra_ve=x.get("tra_ve"),
                                luc=luc, sau=sau)
            elif any(float(t.get("so_luong") or 0) > _EPS for t in x.get("tra_ve") or []):
                raise ValueError("Vật tư dư chỉ trả về kho ở lần nhận cuối.")
            da_ghi.add(don.id)
    return _ket_qua(db, ids, ban_giao, canh_bao)


# --- Sửa giá, hẹn về ---------------------------------------------------------------------------
def sua(db: Session, *, user, viec_id: int, phien_ban: int | None, don_gia: float, ngay_hen_ve: date | None) -> dict:
    dd, _ = _da_dat(db, [viec_id])[viec_id]
    with _mot_giao_dich(db) as sau:
        don_svc.sua_viec(db, user=user, don_dong_id=dd.id, expected_version=phien_ban, don_gia=don_gia,
                         ngay_hen_ve=ngay_hen_ve, sau=sau)
    return _ket_qua(db, [viec_id])


# --- Các lần ghi, huỷ lần cuối --------------------------------------------------------------------
def _luc(t: datetime) -> datetime:
    return t if t.tzinfo is not None else t.replace(tzinfo=timezone.utc)


def _cac_lan(db: Session, dd, don) -> list[dict]:
    """Các lần ghi CÒN HIỆU LỰC của một việc đã đặt, cũ trước. Lần nhận làm việc tự xong mang cờ
    `ket_thuc` (cùng một mốc giờ); việc kết thúc riêng là một lần `xong`."""
    repo = ThueGiaCongRepository(db)
    lan = [{"loai": LAN_DAT, "luc": _luc(don.dat_luc), "ma": don.ma, "nguoi_id": don.dat_boi_id, "ref": don}]
    pgs = {p.id: p for p in repo.phieu_giao_cua_don(don.id) if p.huy_luc is None}
    for pid, ds_x in repo.dong_phieu_giao(pgs).items():
        cua = [x for x in ds_x if x.don_dong_id == dd.id]
        if cua:
            p = pgs[pid]
            lan.append({"loai": LAN_DI, "luc": _luc(p.giao_luc), "ma": p.ma, "nguoi_id": p.nguoi_giao_id, "ref": p,
                        "dong": cua, "chung": len({x.don_dong_id for x in ds_x}) > 1})
    pns = {p.id: p for p in repo.phieu_nhan_cua_don(don.id) if p.huy_luc is None}
    gop = False
    for pid, ds_x in repo.dong_phieu_nhan(pns).items():
        cua = [x for x in ds_x if x.don_dong_id == dd.id]
        if cua:
            p = pns[pid]
            kt = dd.hoan_tat_luc is not None and _luc(p.nhan_luc) == _luc(dd.hoan_tat_luc)
            gop = gop or kt
            lan.append({"loai": LAN_NHAN, "luc": _luc(p.nhan_luc), "ma": p.ma, "nguoi_id": p.nguoi_nhan_id, "ref": p,
                        "dong": cua, "ket_thuc": kt, "chung": len(ds_x) > 1})
    if dd.hoan_tat_luc is not None and not gop:
        lan.append({"loai": LAN_XONG, "luc": _luc(dd.hoan_tat_luc), "ma": None, "nguoi_id": dd.hoan_tat_boi_id,
                    "ref": dd, "ket_thuc": True})
    thu_tu = (LAN_DAT, LAN_DI, LAN_NHAN, LAN_XONG)
    lan.sort(key=lambda x: (x["luc"], thu_tu.index(x["loai"])))
    return lan


def _ly_do_khoa(db: Session, dd, lan: dict) -> str | None:
    """Vì sao chưa huỷ được lần này — None là huỷ được."""
    if lan["loai"] == LAN_DI:
        return pg_svc.ly_do_khong_huy(db, lan["ref"])
    if lan["loai"] == LAN_NHAN:
        mo = frozenset({dd.id}) if lan["ket_thuc"] else frozenset()
        return ((ht_svc.ly_do_khong_mo_lai(db, dd) if mo else None)
                or pn_svc.ly_do_khong_huy(db, lan["ref"], se_mo_lai=mo))
    if lan["loai"] == LAN_XONG:
        return ht_svc.ly_do_khong_mo_lai(db, dd)
    return None


def huy_lan_cuoi(db: Session, *, user, viec_id: int, phien_ban: int | None, ly_do: str) -> dict:
    ly_do = (ly_do or "").strip()
    if len(ly_do) < 3:
        raise ValueError("Ghi lý do huỷ (ít nhất 3 ký tự).")
    repo = ThueGiaCongRepository(db)
    with _mot_giao_dich(db) as sau:
        dd, don = _da_dat(db, [viec_id])[viec_id]
        don = repo.khoa_don(don.id)
        kiem_version(don, phien_ban, "Việc gia công")
        lan = _cac_lan(db, dd, don)[-1]
        chan = _ly_do_khoa(db, dd, lan)
        if chan:
            raise ValueError(chan)
        if lan["loai"] == LAN_DAT:
            don_svc.huy_viec(db, user=user, don_dong_id=dd.id, expected_version=None, ly_do=ly_do, sau=sau)
        elif lan["loai"] == LAN_DI:
            pg_svc.huy(db, user=user, phieu_id=lan["ref"].id, expected_version=None, ly_do=ly_do, sau=sau)
        else:
            if lan["ket_thuc"]:
                ht_svc.mo_lai(db, user=user, don_dong_id=dd.id, expected_version=None, sau=sau)
            if lan["loai"] == LAN_NHAN:
                pn_svc.huy(db, user=user, phieu_id=lan["ref"].id, expected_version=None, ly_do=ly_do, sau=sau)
    return {**_ket_qua(db, [viec_id]), "loai": lan["loai"]}


def chi_tiet(db: Session, viec_id: int) -> dict:
    """Ngăn chi tiết: dòng của danh sách + các lần ghi (mới trước) + lý do chưa huỷ được lần cuối."""
    repo = ThueGiaCongRepository(db)
    d = ds.mot(db, viec_id)
    if d["don_dong_id"] is None:
        return {**d, "lan_ghi": [], "huy_loai": None, "ly_do_khong_huy": None}
    dd, don = _da_dat(db, [viec_id])[viec_id]
    lan = _cac_lan(db, dd, don)
    cuoi = lan[-1]
    khoa = _ly_do_khoa(db, dd, cuoi)
    ten_dv = DonViDoRepository(db).ten_theo_ma()
    ten_hang = {(m["hang_loai"], m["hang_id"], m["kho_rong"], m["kho_dai"]): m
                for m in so_ngoai.cua_dong(db, [dd.id])[dd.id]["vat_tu"]}
    dich = repo.ten_cong_viec({x.dich_cong_viec_id for l in lan if l["loai"] == LAN_NHAN for x in l["dong"]})
    chi = repo.phieu_chi_cua_phieu_nhan([l["ref"].id for l in lan if l["loai"] == LAN_NHAN])
    lan += [{"loai": LAN_TRA, "luc": _luc(c.created_at), "ma": c.code, "nguoi_id": c.created_by_user_id, "so_tien": tien}
            for c, tien in chi]
    ten = repo.user_names({l["nguoi_id"] for l in lan})
    out = []
    for l in lan:
        r = {"loai": l["loai"], "luc": l["luc"], "ma": l["ma"], "nguoi_ten": ten.get(l["nguoi_id"]),
             "la_cuoi": l is cuoi, "ket_thuc": bool(l.get("ket_thuc")), "hang": [], "hut": None}
        if l["loai"] == LAN_DAT:
            r["nha_ten"] = don.nha_cung_cap_ten
        elif l["loai"] == LAN_DI:
            for x in l["dong"]:
                m = ten_hang.get((x.hang_loai, int(x.hang_id or 0), int(x.kho_rong or 0), int(x.kho_dai or 0)))
                r["hang"].append({"ten": m["ten"] if m else None, "kho": m.get("kho") if m else None,
                                  "so_luong": float(x.so_luong), "don_vi_ten": (nhan_don_vi if m else nhan_dv_chang)(ten_dv, x.don_vi or "")})
        elif l["loai"] == LAN_NHAN:
            x = l["dong"][0]
            r.update(dat=float(x.sl_dat), hong=float(x.sl_hong), noi_ve=x.noi_ve,
                     dich_ten=dich.get(x.dich_cong_viec_id), ngay_khach_nhan=x.ngay_khach_nhan)
        elif l["loai"] == LAN_TRA:
            r["so_tien"] = float(l["so_tien"])
        if r["ket_thuc"]:
            r["hut"] = d["hut"]
        out.append(r)
    out.sort(key=lambda r: r["luc"], reverse=True)
    return {**d, "lan_ghi": out, "huy_loai": cuoi["loai"], "ly_do_khong_huy": khoa}
