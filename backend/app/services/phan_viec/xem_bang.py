"""Bảng "Việc của tôi" và "Việc phòng": lọc, sắp, chia trang ở máy chủ, theo `mine-table.tsx` và
`unit-table.tsx` của qt-mold. Ở Việc phòng, các phần đã tách của cùng một chứng từ đứng chung một dòng nên
`total` và số trên tab đếm theo dòng.

Bảng đang mở: đọc hết việc của kiểu xem rồi lọc trong Python (tìm không dấu trên tên bên, tên hàng, số chứng
từ); chỉ thẻ của trang đang xem mới dựng đầy đủ. Bảng Đã xong theo giờ xong thì lọc và cắt trang trong câu truy
vấn; chỉ khi tìm chữ, lọc trễ hay sắp theo cột khác mới đọc hết lịch sử.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy.orm import Session

from ...models.phan_viec import VIEC_CHO, PhanViec
from ...models.user import User
from ...phan_he import chia_viec_bat
from ...repositories.audit_repo import AuditLogRepository
from ...repositories.phan_viec_repo import PhanViecRepository
from ...van_ban import bo_dau
from ..rbac_service import AuthorizationService
from . import xem
from .khau import khau_theo_khoa
from .may import LoiPhanViec

CACH_XEM_BANG = ("mine", "done", "unit", "unitDone")
CAC_COT_SAP = ("work", "goods", "source", "due", "assignee")

#: Ngày ghi trên chính chứng từ nguồn cũng là hạn của khâu, khi khâu làm đúng việc ngày đó nói tới.
_HAN_NGUON = {
    "lap_lenh_sx": "don_hang_ban",
    "lap_phieu_giao": "don_hang_ban",
    "dat_mua": "yeu_cau_mua_hang",
    "nhan_hang": "don_mua_hang",
    "lap_phieu_kho": "yeu_cau_kho",
}

_GIO_VN = timezone(timedelta(hours=7))
_XA = datetime.max.replace(tzinfo=timezone.utc)


def _utc(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _cuoi_ngay(ngay: date) -> datetime:
    return datetime.combine(ngay, time(23, 59, 59), tzinfo=_GIO_VN)


def _han_cua(repo: PhanViecRepository, ds: list[PhanViec]) -> dict[int, datetime]:
    """`{id việc: hạn}`, lấy hạn sớm hơn giữa hạn của khâu và ngày ghi trên chứng từ nguồn."""
    ngay: dict[str, dict[int, date]] = {}
    for loai in set(_HAN_NGUON.values()):
        ids = sorted({v.nguon_id for v in ds if _HAN_NGUON.get(v.khau) == loai and v.loai_nguon == loai})
        if ids:
            ngay[loai] = repo.ngay_nguon(loai, ids)
    ra = {}
    for v in ds:
        moc = [_utc(v.han_luc)] if v.han_luc else []
        d = ngay.get(_HAN_NGUON.get(v.khau, ""), {}).get(v.nguon_id)
        if d is not None and v.loai_nguon == _HAN_NGUON.get(v.khau):
            moc.append(_cuoi_ngay(d))
        if moc:
            ra[v.id] = min(moc)
    return ra


def _the_bang(db: Session, user: User, authz: AuthorizationService, ds: list[PhanViec],
              han: dict[int, datetime]) -> dict[int, dict]:
    """Thẻ việc như `xem._the`, thêm `due`, `late`, người vừa trả lại và quyền lập chứng từ đích."""
    the = {t["id"]: t for t in xem._the(db, user, authz, ds)}
    tra = [v for v in ds if v.trang_thai in xem._MO and v.ghi_chu]
    ai: dict[int, dict] = {}
    if tra:
        lich_su = AuditLogRepository(db).list_by_targets(
            [f"phan_viec:{v.id}" for v in tra], actions=["phan_viec_tra_lai"])
        for v in tra:
            dong = lich_su.get(f"phan_viec:{v.id}") or []
            if dong:
                x = max(dong, key=lambda a: a.id)
                if x.actor_user_id is not None:
                    ai[v.id] = {"id": x.actor_user_id, "name": x.actor_name_luc_do or ""}
    luc = datetime.now(timezone.utc)
    for v in ds:
        t = the[v.id]
        h = han.get(v.id)
        t["due"] = h.isoformat() if h else None
        t["late"] = v.trang_thai in xem._MO and h is not None and h <= luc
        t["returnedBy"] = ai.get(v.id)
        t["canMake"] = not t["missing"]
    return the


def _gom(ds: list[PhanViec], gop: bool) -> dict[str, list[PhanViec]]:
    """Mỗi dòng của bảng: một việc, hay các phần đã tách của cùng chứng từ và khâu."""
    ra: dict[str, list[PhanViec]] = {}
    for v in ds:
        khoa = f"{v.loai_nguon}:{v.nguon_id}:{v.khau}" if gop and v.dong_ids else str(v.id)
        ra.setdefault(khoa, []).append(v)
    return ra


def _cho_bang(db: Session, user: User, cach_xem: str, vai: int | None):
    repo = PhanViecRepository(db)
    cho = xem.cho_dung(repo, user)
    if cach_xem not in CACH_XEM_BANG:
        raise LoiPhanViec("khong_duoc", "Không có kiểu xem này.")
    if cach_xem in ("unit", "unitDone") and (vai is None or vai not in (cho.chia | cho.nhan)):
        raise LoiPhanViec("khong_duoc", "Bạn không xem được việc của vai này.")
    return repo, cho


def tabs(db: Session, user: User) -> dict:
    """Số trên tab "Việc của tôi" và từng tab "Việc phòng": đúng số dòng của bảng đang mở."""
    repo = PhanViecRepository(db)
    cho = xem.cho_dung(repo, user)
    khau = xem._cac_khau()
    cua_toi = repo.viec_cua_xem(khau=khau, cach_xem="mine", user_id=user.id, vai=None)
    cac_vai = sorted(cho.chia | cho.nhan)
    ten = repo.ten_vai(cac_vai) if cac_vai else {}
    donvi = []
    for i in cac_vai:
        ds = repo.viec_cua_xem(khau=khau, cach_xem="unit", user_id=user.id, vai=i)
        donvi.append({
            "id": i, "title": ten.get(i, ""), "role": "dispatch" if i in cho.chia else "pool",
            "open": len(_gom(ds, chia_viec_bat())), "queued": sum(1 for v in ds if v.trang_thai == VIEC_CHO),
        })
    return {"mine": len(cua_toi), "units": donvi}


def _loc_va_sap(repo: PhanViecRepository, cua: dict, mo: bool, kim: list[str], khaus: list[str], qua_han: bool,
                nguoi: int | None, sap: str | None, giam: bool):
    """Đọc hết việc của kiểu xem, gom dòng, lọc và sắp. Trả `(khâu có việc, hạn, dòng)`."""
    ds = repo.viec_cua_xem(**cua)
    loai_viec = list({v.khau for v in ds})
    han = _han_cua(repo, ds)
    nhom = _gom(ds, cua["cach_xem"] == "unit" and chia_viec_bat())
    luc = datetime.now(timezone.utc)

    ben: dict[tuple[str, int], str] = {}
    hang: dict[tuple[str, int], list[tuple[int, str]]] = {}
    if kim or sap in ("work", "goods"):
        for loai in {v.loai_nguon for v in ds}:
            b, h = repo.ben_va_hang(loai, sorted({v.nguon_id for v in ds if v.loai_nguon == loai}))
            ben.update({(loai, i): t for i, t in b.items()})
            hang.update({(loai, i): t for i, t in h.items()})
    ten_nguoi = repo.ten_nguoi(sorted({v.nguoi_id for v in ds if v.nguoi_id is not None})) if sap == "assignee" else {}

    def mon(v: PhanViec) -> list[str]:
        return [t for d, t in hang.get((v.loai_nguon, v.nguon_id), []) if not v.dong_ids or d in v.dong_ids]

    def khop(v: PhanViec) -> bool:
        if khaus and v.khau not in khaus:
            return False
        if qua_han and not (v.id in han and han[v.id] <= luc):
            return False
        if kim:
            chu = bo_dau(" ".join([khau_theo_khoa(v.khau).ten, ben.get((v.loai_nguon, v.nguon_id), ""),
                                   v.nguon_so or "", *mon(v)]))
            return all(t in chu for t in kim)
        return True

    loc = {k: v for k, v in nhom.items()
           if any(khop(x) for x in v) and (nguoi is None or any(x.nguoi_id == nguoi for x in v))}

    def moc(v: PhanViec) -> datetime:
        return han.get(v.id, _XA)

    def dai_dien(phan: list[PhanViec]) -> PhanViec:
        return next((v for v in phan if v.trang_thai == VIEC_CHO), min(phan, key=moc))

    dong = [(k, dai_dien(v), v) for k, v in loc.items()]
    if sap in CAC_COT_SAP:
        def khoa_sap(x):
            v = x[1]
            if sap == "work":
                return (bo_dau(khau_theo_khoa(v.khau).ten), bo_dau(ben.get((v.loai_nguon, v.nguon_id), "")), v.id)
            if sap == "goods":
                return (bo_dau(next(iter(mon(v)), "")), v.id)
            if sap == "source":
                return (v.nguon_so or "", v.id)
            if sap == "assignee":
                return (bo_dau(ten_nguoi.get(v.nguoi_id, "")), v.id)
            return (moc(v), v.id) if mo else (_utc(v.xong_luc or v.sua_luc), v.id)

        dong.sort(key=khoa_sap, reverse=giam)
    elif not mo:  # đã xong: mới xong trước
        dong.sort(key=lambda x: (_utc(x[1].xong_luc or x[1].sua_luc), x[1].id), reverse=True)
    elif cua["cach_xem"] == "mine":
        dong.sort(key=lambda x: (moc(x[1]), _utc(x[1].den_luc), x[1].id))
    else:  # trễ trước, rồi việc chưa ai nhận, rồi hạn gần
        dong.sort(key=lambda x: (not (moc(x[1]) <= luc), x[1].trang_thai != VIEC_CHO, moc(x[1]),
                                 _utc(x[1].den_luc), x[1].id))
    return loai_viec, han, dong


def trang(db: Session, user: User, authz: AuthorizationService, *, cach_xem: str, vai: int | None,
          tim: str, khaus: list[str], qua_han: bool, nguoi: int | None, sap: str | None, giam: bool,
          page: int, page_size: int) -> dict:
    repo, cho = _cho_bang(db, user, cach_xem, vai)
    mo = cach_xem in ("mine", "unit")
    page_size = max(1, min(page_size, 100))
    page = max(1, page)
    bo_qua = (page - 1) * page_size
    kim = bo_dau(tim).split() if tim.strip() else []
    cua = {"khau": xem._cac_khau(), "cach_xem": cach_xem, "user_id": user.id, "vai": vai}
    # Bảng Đã xong theo giờ xong (mặc định, hay bấm cột "Xong lúc") không cần đọc hết lịch sử.
    if not mo and not kim and not qua_han and sap in (None, "", "due"):
        ds, tong = repo.trang_viec_xong(**cua, chi_khau=khaus, nguoi=nguoi, moi_truoc=giam or not sap,
                                        bo_qua=bo_qua, lay=page_size)
        loai_viec = repo.khau_cua_xem(**cua)
        han = _han_cua(repo, ds)
        phan = [(str(v.id), v, [v]) for v in ds]
    else:
        loai_viec, han, dong = _loc_va_sap(repo, cua, mo, kim, khaus, qua_han, nguoi, sap, giam)
        tong = len(dong)
        phan = dong[bo_qua:bo_qua + page_size]
    the = _the_bang(db, user, authz, [v for _k, _d, ps in phan for v in ps], han)

    nguoi_ra = None
    if cach_xem == "unit" and vai in cho.chia:
        nguoi_ra = xem.nguoi_de_chia(db, user, vai)["people"]
    return {
        "rows": [{"key": k, "item": the[d.id], "pieces": [the[v.id] for v in ps]} for k, d, ps in phan],
        "total": tong, "page": page, "pageSize": page_size,
        "kinds": [{"step": k, "title": khau_theo_khoa(k).ten}
                  for k in sorted(loai_viec, key=lambda k: khau_theo_khoa(k).ten)],
        "people": nguoi_ra,
    }


def cac_dong(db: Session, user: User, viec_id: int) -> list[dict]:
    """Từng món của việc và của các phần đã tách cùng chứng từ, còn phải làm: ai đang giữ món nào."""
    repo = PhanViecRepository(db)
    cho = xem.cho_dung(repo, user)
    v = xem.viec_thay_duoc(repo, cho, viec_id)
    k = khau_theo_khoa(v.khau)
    anh_em = [x for x in repo.viec_cua_nguon_doc(v.loai_nguon, v.nguon_id)
              if x.khau == v.khau and x.trang_thai in xem._MO]
    do = k.do_con_lai(db, [v.nguon_id])[v.nguon_id]
    _ben, hang = repo.ben_va_hang(v.loai_nguon, [v.nguon_id])
    ten_mon = dict(hang.get(v.nguon_id, []))
    ten = repo.ten_nguoi(sorted({x.nguoi_id for x in anh_em if x.nguoi_id is not None}))
    ra = []
    for x in anh_em:
        cua = x.dong_ids or list(do.dong)
        con = [d for d in cua if do.dong.get(d, 0) > 0]
        for d in con:
            ra.append({
                "lineId": d, "name": ten_mon.get(d, ""), "left": float(do.dong[d]), "uom": do.dvt.get(d),
                "pieceId": x.id, "alone": len(con) == 1, "status": xem.TRANG_THAI[x.trang_thai],
                "assignee": None if x.nguoi_id is None else {"id": x.nguoi_id, "name": ten.get(x.nguoi_id, "")},
            })
    thu_tu = {d: i for i, (d, _t) in enumerate(hang.get(v.nguon_id, []))}
    return sorted(ra, key=lambda x: thu_tu.get(x["lineId"], 0))
