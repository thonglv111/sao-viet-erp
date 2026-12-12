"""Bàn Xếp lịch làm lại (12/12/2026, spec `2026-12-12-xep-lich-lam-lai-design.md`): một lưới phẳng
Chờ đẩy / Đã đẩy, chỉ lệnh ĐỦ vật tư giữ trong kho mới tick và đẩy được, đẩy theo CỤM, không hẹn giờ.

Thay `HenDayService` (bàn hẹn đẩy 08/11/2026). Tên chuyển từ file cũ: `ban`, `day_ngay`, `ngan`,
`lich_su`; mọi phần hẹn giờ và vòng nền tự đẩy đã gỡ.

Trạng thái vật tư tính cho CẢ tập Chờ đẩy (để đếm chip và lọc) qua đệm `can_doi_cache`; đệm tự xoá
khi giữ chỗ, kho, mua hay phát hành đổi. Cửa chặn ở `XepLichLenhService.phat_hanh` tính lại số MỚI.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy.orm import Session

from ...models.lsx import LB_THUE_NGOAI, TT_DA_DONG, TT_DA_PHAT_HANH
from ...repositories.xep_lich_hen_repo import DongBan, XepLichHenRepository
from ...repositories.xep_lich_lenh_repo import XepLichLenhRepository
from ..giu_cho_service import DAY_DUOC
from ..gio_xuong import gio_xuong, ve_gio_xuong, ve_utc_that
from . import sau_phat_hanh
from .du_vat_tu import danh_gia, ly_do_ngan, mon_cua_lenh
from .service import TT_XEP_DUOC, XepLichLenhError, XepLichLenhService

KHOANG_TOI_DA = 366
SAT_HAN_NGAY = 2
DAY_TOI_DA = 200
NGAY_DA_DAY_MAC_DINH = 30
TAB = ("cho_day", "da_day")
LOC = ("day_duoc", "thieu", "chua_giu", "cho_cum", "qua_han")

#: Nhật ký cũ của bàn hẹn giờ: gỡ tính năng nhưng Nhật ký cũ vẫn hiện ở tab Lịch sử của ngăn.
HANH_DONG_HEN = ("xep_lich_hen_day", "xep_lich_doi_gio_hen", "xep_lich_bo_hen",
                 "xep_lich_tu_day", "xep_lich_tu_day_ket")
_VIEC_RIENG = {"xep_lich_phat_hanh": "Đẩy xuống xưởng", "xep_lich_go_phat_hanh": "Thu hồi về chờ đẩy"}


class BanDayError(Exception):
    """Lỗi người dùng sửa được — 400."""


class BanDayNotFound(BanDayError):
    """Không có lệnh — 404."""


def _ra(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=None) if dt is not None else None


def _bo_tien_to(chi_tiet: str | None) -> str | None:
    """Nhật ký ghi "Lệnh LSX…: …" để đọc được ở Nhật ký hệ thống; trong ngăn của chính lệnh đó
    thì tiền tố thừa."""
    if not chi_tiet:
        return None
    if chi_tiet.startswith("Lệnh ") and ": " in chi_tiet:
        return chi_tiet.split(": ", 1)[1] or None
    return chi_tiet


def _viet_hoa(s: str) -> str:
    return s[:1].upper() + s[1:]


def kiem_khoang(tu: date | None, den: date | None) -> None:
    if tu is not None and den is not None:
        if den < tu:
            raise BanDayError("Ngày cuối phải sau ngày đầu.")
        if (den - tu).days > KHOANG_TOI_DA:
            raise BanDayError(f"Khoảng ngày tối đa {KHOANG_TOI_DA} ngày.")


def _vat_tu_dem(db: Session, lsx_ids: list[int]) -> dict[int, dict]:
    """`{lsx_id: danh_gia}` cho tập chờ đẩy, qua đệm (khoá theo tập id)."""
    from ..can_doi_cache import lay_hoac_tinh

    ids = sorted({int(i) for i in lsx_ids if i})
    if not ids:
        return {}
    kq = lay_hoac_tinh(lambda: {"kq": {str(i): v for i, v in danh_gia(db, ids).items()}},
                       loai="xep_lich_ban_day", lsx_ids=ids)
    return {int(k): v for k, v in kq["kq"].items()}


class BanDayService:
    def __init__(self, db: Session, audit=None) -> None:
        self.db = db
        self.audit = audit
        self.repo = XepLichHenRepository(db)
        self.lenh_repo = XepLichLenhRepository(db)

    # ------------------------------------------------------------ cụm
    def _cum(self, goc: dict[int, DongBan], vt: dict[int, dict]) -> dict[int, dict]:
        """`{lsx_id: {cum_id, cum_lsx, keo_boi}}` cho mọi lệnh chờ đẩy. Cụm = đơn vị phát hành sẵn có
        (`cum_lien_thong`); lệnh đã đẩy trong cụm bỏ qua như `phat_hanh`, lệnh Nháp (kể cả không nằm
        trên tab) vẫn tính vì nó giữ cụm lại."""
        cum_ra: dict[int, dict] = {}
        if not goc:
            return cum_ra
        cac = self.lenh_repo.cum_lien_thong(sorted(goc))
        ngoai = {i for c in cac for i in c} - set(goc)
        lenh_ngoai = self.lenh_repo.lsx_theo_ids(sorted(ngoai)) if ngoai else {}
        for c in cac:
            chua: list[dict] = []
            for i in sorted(c):
                if i in goc:
                    chua.append({"id": i, "ma": goc[i].ma, "trang_thai": goc[i].trang_thai})
                elif i in lenh_ngoai and lenh_ngoai[i].trang_thai not in (TT_DA_PHAT_HANH, TT_DA_DONG):
                    chua.append({"id": i, "ma": lenh_ngoai[i].ma,
                                 "trang_thai": lenh_ngoai[i].trang_thai})
            keo: list[dict] = []
            for m in chua:
                if m["trang_thai"] not in TT_XEP_DUOC:
                    keo.append({"id": m["id"], "ma": m["ma"], "ly_do": "còn Nháp"})
                else:
                    d = vt[m["id"]]
                    if d["tinh_trang_day"] not in DAY_DUOC:
                        keo.append({"id": m["id"], "ma": m["ma"],
                                    "ly_do": ly_do_ngan(d["tinh_trang_day"], d)})
            cum_id = min(c) if len(chua) >= 2 else None
            for m in chua:
                if m["id"] in goc:
                    cum_ra[m["id"]] = {"cum_id": cum_id, "cum_lsx": chua, "keo_boi": keo}
        return cum_ra

    @staticmethod
    def _chu_cho(i: int, keo: list[dict]) -> str | None:
        """"Chờ LSX-a, LSX-b đủ vật tư" / "LSX-c còn Nháp" — lý do lệnh đủ mà cụm chưa đi được."""
        khac = [k for k in keo if k["id"] != i]
        cho = [k["ma"] for k in khac if k["ly_do"] != "còn Nháp"]
        nhap = [k["ma"] for k in khac if k["ly_do"] == "còn Nháp"]
        phan = ([f"chờ {', '.join(cho)} đủ vật tư"] if cho else []) \
            + ([f"{', '.join(nhap)} còn Nháp"] if nhap else [])
        return _viet_hoa("; ".join(phan)) if phan else None

    # ------------------------------------------------------------ bàn
    def _khoang_day(self, day_tu: date | None, day_den: date | None, hom_nay: date):
        if day_tu is None and day_den is None:
            day_den, day_tu = hom_nay, hom_nay - timedelta(days=NGAY_DA_DAY_MAC_DINH - 1)
        day_tu = day_tu or date(2000, 1, 1)
        day_den = day_den or hom_nay
        kiem_khoang(day_tu, day_den)
        return (ve_utc_that(datetime.combine(day_tu, time.min, tzinfo=timezone.utc)),
                ve_utc_that(datetime.combine(day_den + timedelta(days=1), time.min,
                                             tzinfo=timezone.utc)))

    def ban(self, *, tab: str, tim: str | None = None, han_tu: date | None = None,
            han_den: date | None = None, day_tu: date | None = None, day_den: date | None = None,
            loc: str | None = None, trang: int = 1, moi_trang: int = 25,
            khach_id: int | None = None, gap: bool = False, hom_nay: date | None = None) -> dict:
        if tab not in TAB:
            raise BanDayError("Tab không hợp lệ.")
        if loc and loc not in LOC:
            raise BanDayError("Bộ lọc không hợp lệ.")
        kiem_khoang(han_tu, han_den)
        hom_nay = hom_nay or gio_xuong().date()
        day_a, day_b = self._khoang_day(day_tu, day_den, hom_nay)
        da_day = self.repo.dong_da_day(tim=tim, day_tu=day_a, day_den=day_b,
                                       khach_id=khach_id, gap=gap)
        tat_ca = {d.id: d for d in self.repo.dong_cho_day(cho_day=TT_XEP_DUOC)}
        chon = {d.id for d in self.repo.dong_cho_day(
            cho_day=TT_XEP_DUOC, tim=tim, han_tu=han_tu, han_den=han_den,
            khach_id=khach_id, gap=gap)}
        dem_tab = {"cho_day": len(chon), "da_day": len(da_day)}
        # Ô lọc Khách hàng: các khách có lệnh trong tab đang xem (không áp chính bộ lọc khách).
        khach_loc = [{"id": i, "ten": t} for i, t in self.repo.khach_cua_lenh(
            sorted(d.id for d in (da_day if tab == "da_day" else
                                  self.repo.dong_cho_day(cho_day=TT_XEP_DUOC, tim=tim, han_tu=han_tu,
                                                         han_den=han_den))))]
        trang = max(1, trang)
        cat = slice((trang - 1) * moi_trang, trang * moi_trang)

        if tab == "da_day":
            ds = sorted(sorted(da_day, key=lambda d: d.id, reverse=True),
                        key=lambda d: ve_gio_xuong(d.da_day_luc) or datetime.min.replace(
                            tzinfo=timezone.utc), reverse=True)
            return {"dong": self._dong_da_day(ds[cat]), "tong": len(ds), "dem_tab": dem_tab,
                    "dem_loc": {k: 0 for k in LOC}, "khach_loc": khach_loc}

        vt = _vat_tu_dem(self.db, list(tat_ca))
        cum = self._cum(tat_ca, vt)
        thong: dict[int, dict] = {}
        for i in chon:
            d, v, c = tat_ca[i], vt[i], cum.get(i, {"cum_id": None, "cum_lsx": [], "keo_boi": []})
            rieng_ok = v["tinh_trang_day"] in DAY_DUOC
            keo = c["keo_boi"]
            tick = rieng_ok and not keo
            if not rieng_ok:
                ly_do = _viet_hoa(ly_do_ngan(v["tinh_trang_day"], v) or "")
            else:
                ly_do = self._chu_cho(i, keo)
            thong[i] = {"tick": tick, "ly_do": ly_do,
                        "qua_han": d.han_giao_khach is not None and d.han_giao_khach < hom_nay,
                        "cho_cum": rieng_ok and bool(keo)}
        dem_loc = {
            "day_duoc": sum(1 for t in thong.values() if t["tick"]),
            "thieu": sum(1 for i in chon if vt[i]["tinh_trang_day"] in ("thieu", "khong_ro")),
            "chua_giu": sum(1 for i in chon if vt[i]["tinh_trang_day"] == "chua_giu"),
            "cho_cum": sum(1 for t in thong.values() if t["cho_cum"]),
            "qua_han": sum(1 for t in thong.values() if t["qua_han"]),
        }

        def khop(i: int) -> bool:
            t, tt = thong[i], vt[i]["tinh_trang_day"]
            return {None: True, "day_duoc": t["tick"], "thieu": tt in ("thieu", "khong_ro"),
                    "chua_giu": tt == "chua_giu", "cho_cum": t["cho_cum"],
                    "qua_han": t["qua_han"]}[loc or None]

        ds = sorted((tat_ca[i] for i in chon if khop(i)),
                    key=lambda d: (not d.is_rush, d.han_giao_khach is None,
                                   d.han_giao_khach or date.max, d.id))
        trang_nay = ds[cat]
        return {"dong": self._dong_cho_day(trang_nay, vt, cum, thong, hom_nay),
                "tong": len(ds), "dem_tab": dem_tab, "dem_loc": dem_loc,
                "khach_loc": khach_loc}

    def _bo_phan(self, lsx_ids: list[int]) -> dict[int, list[str]]:
        """Bộ phận sẽ nhận từng lệnh (từ routing); bước thuê ngoài ghi "Thuê ngoài"."""
        from ..quyen_to import doc_cay
        from ..san_xuat.bo_phan import bo_phan_cua

        cds = self.repo.cong_doan_nhieu(sorted(set(lsx_ids)))
        if not cds:
            return {}
        cay = doc_cay(self.db)
        ra: dict[int, list[str]] = {}
        for lid, ds in cds.items():
            ten: list[str] = []
            for c in ds:
                if c.loai_buoc == LB_THUE_NGOAI:
                    t = "Thuê ngoài"
                else:
                    bp = bo_phan_cua(cay, c.department_id)
                    t = cay.ten.get(bp) if bp else None
                if t and t not in ten:
                    ten.append(t)
            ra[lid] = ten
        return ra

    def _dong_cho_day(self, ds: list[DongBan], vt: dict, cum: dict, thong: dict,
                      hom_nay: date) -> list[dict]:
        if not ds:
            return []
        thanh_vien = {m["id"] for d in ds for m in cum.get(d.id, {}).get("cum_lsx", [])}
        lenh = self.repo.lenh_va_khach(sorted({d.id for d in ds}))
        bp = self._bo_phan(sorted({d.id for d in ds} | thanh_vien))
        ten_tv = {l.id: l.ten for l, _k in self.repo.lenh_va_khach(sorted(thanh_vien)).values()} \
            if thanh_vien else {}
        ra = []
        for d in ds:
            l, khach = lenh[d.id]
            v, c, t = vt[d.id], cum.get(d.id, {}), thong[d.id]
            han = d.han_giao_khach
            ngay = (han - hom_nay).days if han else None
            ra.append({
                "lsx_id": d.id, "ma": d.ma, "is_rush": d.is_rush, "san_pham": l.ten,
                "khach": khach, "so_luong": l.so_luong_dat, "don_vi": l.don_vi_tinh,
                "han_giao": han, "trang_thai": d.trang_thai,
                "qua_han_ngay": -ngay if ngay is not None and ngay < 0 else None,
                "con_ngay": ngay if ngay is not None and 0 <= ngay <= SAT_HAN_NGAY else None,
                "tinh_trang_day": v["tinh_trang_day"], "thieu": v["thieu"], "ve": v["ve"],
                "can_tick": t["tick"], "ly_do_khong_tick": t["ly_do"],
                "cum_id": c.get("cum_id"),
                "cum_lsx": [{**m, "ten": ten_tv.get(m["id"]), "bo_phan_nhan": bp.get(m["id"], [])}
                            for m in c.get("cum_lsx", [])],
                "keo_boi": c.get("keo_boi", []),
                "bo_phan_nhan": bp.get(d.id, []),
                "updated_at": l.updated_at,
            })
        return ra

    def _dong_da_day(self, ds: list[DongBan]) -> list[dict]:
        if not ds:
            return []
        lenh = self.repo.lenh_va_khach([d.id for d in ds])
        ra = []
        for d in ds:
            l, khach = lenh[d.id]
            ra.append({"lsx_id": d.id, "ma": d.ma, "is_rush": d.is_rush, "san_pham": l.ten,
                       "khach": khach, "so_luong": l.so_luong_dat, "don_vi": l.don_vi_tinh,
                       "han_giao": d.han_giao_khach, "trang_thai": d.trang_thai,
                       "luc_day": _ra(ve_gio_xuong(d.da_day_luc)), "updated_at": l.updated_at})
        return ra

    # ------------------------------------------------------------ ghi
    def day_ngay(self, lsx_ids: list[int], *, actor) -> dict:
        """Đẩy theo CỤM. Cụm bị cửa chặn (thiếu vật tư, còn Nháp…) nằm lại kèm lý do trong `loi`
        cho từng lệnh được chọn của cụm; cụm khác vẫn đi. Lệnh đi theo cụm của lệnh trước tính là
        đã đẩy, không báo lỗi."""
        ids = [int(x) for x in dict.fromkeys(lsx_ids) if x]
        if not ids:
            raise BanDayError("Chưa chọn lệnh nào.")
        if len(ids) > DAY_TOI_DA:
            raise BanDayError(f"Mỗi lần đẩy tối đa {DAY_TOI_DA} lệnh.")
        svc = XepLichLenhService(self.db, self.lenh_repo, self.audit)
        cum_cua: dict[int, set[int]] = {}
        for c in self.lenh_repo.cum_lien_thong(ids):
            for i in c:
                cum_cua[i] = c
        ma = {i: l.ma for i, l in self.lenh_repo.lsx_theo_ids(ids).items()}
        da_day: list[str] = []
        loi: list[dict] = []
        vat_tu = {"so_yeu_cau": 0, "bo_qua": []}
        xong: set[int] = set()
        nam_lai: set[int] = set()
        for i in ids:
            if i in xong or i in nam_lai:
                continue
            try:
                kq = svc.phat_hanh(i, actor=actor)
            except XepLichLenhError as exc:
                self.db.rollback()
                for j in [x for x in ids if x in cum_cua.get(i, {i})]:
                    nam_lai.add(j)
                    loi.append({"ma": ma.get(j, f"#{j}"), "ly_do": str(exc)})
                continue
            sau_phat_hanh.bao(self.db, kq, actor_id=actor.id)
            xong |= set(kq["cum_lsx"])
            da_day.append(kq["ma"])
            vat_tu["so_yeu_cau"] += kq["vat_tu"]["so_yeu_cau"]
            vat_tu["bo_qua"] += kq["vat_tu"]["bo_qua"]
        con = [i for i in ids if i in xong]
        ma_x = {l.id: l.ma for l in self.lenh_repo.lsx_theo_ids(con).values()}
        da_day = list(dict.fromkeys(da_day + [ma_x[i] for i in con if i in ma_x]))
        return {"da_day": da_day, "loi": loi, "vat_tu": vat_tu}

    # ------------------------------------------------------------ ngăn
    def lich_su(self, lsx_id: int) -> list[dict]:
        from ...audit_registry import tra
        from ...repositories.audit_repo import AuditLogRepository

        if not self.lenh_repo.lsx_theo_ids([lsx_id]):
            raise BanDayNotFound("Không tìm thấy lệnh sản xuất.")
        logs = AuditLogRepository(self.db).list_by_targets(
            [f"lsx:{lsx_id}"], actions=[*HANH_DONG_HEN, *_VIEC_RIENG])[f"lsx:{lsx_id}"]
        ten = self.repo.ten_nguoi(a.actor_user_id for a in logs)
        return [{
            "luc": _ra(ve_gio_xuong(a.created_at)),
            "nguoi": ten.get(a.actor_user_id) if a.actor_user_id else "Hệ thống",
            "viec": _VIEC_RIENG.get(a.action) or tra(a.action).nhan,
            "chi_tiet": None if a.action == "xep_lich_phat_hanh" else _bo_tien_to(a.detail),
        } for a in logs]

    def ngan(self, lsx_id: int, *, hom_nay: date | None = None) -> dict:
        from ..quyen_to import doc_cay
        from ..san_xuat.bo_phan import bo_phan_cua

        lenh = self.repo.lenh_va_khach([lsx_id])
        if lsx_id not in lenh:
            raise BanDayNotFound("Không tìm thấy lệnh sản xuất.")
        l, khach = lenh[lsx_id]
        hom_nay = hom_nay or gio_xuong().date()
        cho = l.trang_thai in TT_XEP_DUOC
        dau = {"lsx_id": l.id, "ma": l.ma, "is_rush": bool(l.is_rush), "san_pham": l.ten,
               "khach": khach, "so_luong": l.so_luong_dat, "don_vi": l.don_vi_tinh,
               "han_giao": l.han_giao_khach, "trang_thai": l.trang_thai,
               "luc_day": None if cho else _ra(ve_gio_xuong(self.repo.da_day_luc(lsx_id))),
               "updated_at": l.updated_at}
        vat_tu = mon_cua_lenh(self.db, lsx_id)
        cds = self.repo.cong_doan(lsx_id)
        ma_dv = {c.don_vi_ra for c in cds if c.don_vi_ra}
        ten_dv = self.lenh_repo.ten_don_vi(sorted(ma_dv)) if ma_dv else {}
        cay = doc_cay(self.db)
        cong_doan = []
        for n, c in enumerate(cds, start=1):
            if c.loai_buoc == LB_THUE_NGOAI:
                bp = "Thuê ngoài"
            else:
                bp_id = bo_phan_cua(cay, c.department_id)
                bp = cay.ten.get(bp_id) if bp_id else None
            cong_doan.append({"buoc": n, "ten": c.ten, "bo_phan": bp,
                              "so_luong": float(c.so_luong_ra or 0),
                              "don_vi": ten_dv.get(c.don_vi_ra, c.don_vi_ra) if c.don_vi_ra else None})
        return {"dau": dau, "vat_tu": vat_tu, "cong_doan": cong_doan}
