"""Hộp thư duyệt, một việc, tiến trình của chứng từ, màn Lượt chạy, ủy quyền và thay người duyệt.

Hình dạng trả về theo qt-mold (`components/approval/model.ts`, `runs-model.ts`) và `frontend/src/api/duyet.ts`.
Danh sách đọc theo lô: số câu SQL không tăng theo số dòng.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy.orm import Session

from ...models.duyet import DuyetLuot, DuyetUyQuyen, DuyetViec
from ...models.user import User
from ...repositories.audit_repo import AuditLogRepository
from ..nhat_ky_thao_tac import ghi_thao_tac
from ...repositories.duyet_repo import VIEC_MO, DuyetRepository
from ...repositories.rbac_repo import RoleRepository
from ...schemas.chuong_thong_bao import ChuongDich
from ..rbac_service import AuthorizationService
from ..tin_mo_duoc import LocDich
from . import may, so_do
from .che import che_duong, che_so_do
from .chung import (GIO_VN, bay_gio, dong_con_tro, iso, loai_cua, loai_dang_bat, ma_so, mo_con_tro, utc,
                    xem_duoc)
from .dang_ky import BanGhiDuyet, LoaiDuyet, LoiDuyet
from .nguon import ToChuc

THANH_VIEN = may.THANH_VIEN


def _khong_thay_viec() -> LoiDuyet:
    return LoiDuyet("TASK_NOT_FOUND", "Không có việc này trong danh sách của bạn.", 404)


def _khong_thay_chung_tu() -> LoiDuyet:
    return LoiDuyet("DOCUMENT_NOT_FOUND", "Không tìm thấy chứng từ.", 404)


def _nguoi(to_chuc: ToChuc) -> Callable[[int | None], dict | None]:
    return lambda uid: None if uid is None else {"id": str(uid), "name": to_chuc.ten(uid)}


def _ban_ghi(db: Session, loai: dict[str, LoaiDuyet], luot: list[DuyetLuot]) -> dict[tuple[str, int], BanGhiDuyet]:
    """Một lần đọc cho mỗi loại chứng từ có trên trang."""
    theo: dict[str, set[int]] = {}
    for x in luot:
        theo.setdefault(x.loai, set()).add(x.ban_ghi_id)
    return {(k, i): bg for k, ids in theo.items() if k in loai
            for i, bg in loai[k].doc_nhieu(db, sorted(ids)).items()}


def _duong_nguoi(luot: DuyetLuot, nguoi) -> list[dict]:
    """Người gửi rồi từng bước, mỗi bước người đầu tiên: cột "Đi qua ai"."""
    ra = [{"status": "done", "who": nguoi(luot.nguoi_gui_id), "more": 0}]
    for b in luot.anh_chup["levels"]:
        if b["status"] == "skipped":
            continue
        trang = {"passed": "done", "carried": "done", "active": "current", "rejected": "rejected"}.get(
            b["status"], "later")
        ra.append({"status": trang, "who": nguoi(b["members"][0]) if b["members"] else None,
                   "more": max(len(b["members"]) - 1, 0)})
    return ra


def _cho_buoc(luot: DuyetLuot) -> list[dict]:
    return [{"index": i, "title": luot.anh_chup["levels"][i]["title"]} for i in luot.buoc_dang_cho or []]


def _so_tien(bg: BanGhiDuyet | None):
    return None if bg is None or bg.so_tien is None else float(bg.so_tien)


# --- Hộp thư -----------------------------------------------------------------------------------------

def dem(db: Session, user: User) -> dict:
    cho, tre = DuyetRepository(db).dem_viec_cho(user.id, list(loai_dang_bat()), bay_gio())
    return {"pending": cho, "overdue": tre}


def hop_thu(db: Session, user: User, *, view: str, loai: str | None, tre: bool, tim: str, limit: int,
            con_tro: str | None) -> dict:
    repo, bat, luc = DuyetRepository(db), loai_dang_bat(), bay_gio()
    khoa = [k for k in bat if loai in (None, "", k)]
    limit = max(1, min(limit, 100))
    sau = mo_con_tro(con_tro)
    to_chuc = ToChuc(repo, luc)
    nguoi = _nguoi(to_chuc)
    if view == "submitted":
        ds = repo.trang_luot(loai=khoa, nguoi_gui=user.id, tim=tim.strip(), sau=sau, limit=limit + 1)
        trang = ds[:limit]
        items = dong_luot_gui(db, bat, user, trang, nguoi)
        moc = (trang[-1].gui_luc, trang[-1].id) if len(ds) > limit else None
    else:
        da_xong = view == "handled"
        ds = repo.trang_viec(user.id, da_xong=da_xong, loai=khoa, tre_luc=luc if tre else None, tim=tim.strip(),
                             sau=sau, limit=limit + 1)
        trang = ds[:limit]
        items = dong_viec_cua(db, bat, trang, nguoi, luc)
        moc = None
        if len(ds) > limit:
            v = trang[-1][0]
            moc = (v.quyet_luc if da_xong else v.tao_luc, v.id)
    return {"items": items, "nextCursor": dong_con_tro(moc[0].isoformat(), moc[1]) if moc else None}


def dong_luot_gui(db: Session, bat: dict, user: User, trang: list, nguoi) -> list[dict]:
    """Dòng "tôi đã gửi": dùng cho danh sách con trỏ và bảng Công việc."""
    bg = _ban_ghi(db, bat, trang)
    an = {k: bat[k].truong_an(db, user) for k in {x.loai for x in trang}}
    return [{
        "runId": str(x.id), "type": x.loai, "typeTitle": bat[x.loai].ten_cua(x.so), "recordId": str(x.ban_ghi_id),
        "number": x.so, "round": x.vong, "flowTitle": x.ten_luong, "status": x.trang_thai,
        "level": _cho_buoc(x)[0] if x.buoc_dang_cho else None, "active": _cho_buoc(x),
        "submittedAt": iso(x.gui_luc), "endedAt": iso(x.ket_thuc_luc), "waiting": x.trang_thai == "running",
        "party": getattr(bg.get((x.loai, x.ban_ghi_id)), "doi_tac", None),
        "note": getattr(bg.get((x.loai, x.ban_ghi_id)), "mo_ta", None),
        "amount": None if bat[x.loai].truong_tien in an[x.loai] else _so_tien(bg.get((x.loai, x.ban_ghi_id))),
        "steps": _duong_nguoi(x, nguoi),
    } for x in trang]


def dong_viec_cua(db: Session, bat: dict, trang: list, nguoi, luc) -> list[dict]:
    """Dòng việc của một người (chờ tôi, đã xử lý)."""
    bg = _ban_ghi(db, bat, [x for _v, x in trang])
    items = []
    for v, x in trang:
        b = x.anh_chup["levels"][v.buoc]
        ban = bg.get((x.loai, x.ban_ghi_id))
        items.append({
            "taskId": str(v.id), "kind": v.kieu, "status": v.trang_thai, "type": v.loai,
            "typeTitle": bat[v.loai].ten_cua(x.so), "recordId": str(v.ban_ghi_id), "number": x.so, "round": x.vong,
            "runStatus": x.trang_thai,
            "level": {"index": b["index"], "title": b["title"], "returnTo": b["returnTo"]},
            "submitter": nguoi(x.nguoi_gui_id), "delegatedFrom": nguoi(v.uy_quyen_tu_id),
            "addedBy": nguoi(v.nguoi_them_id), "comment": v.y_kien,
            # Đang hoặc đã giữ việc thì xem được tổng tiền của chứng từ đó (thiết kế đã chốt).
            "party": getattr(ban, "doi_tac", None), "amount": _so_tien(ban), "note": getattr(ban, "mo_ta", None),
            "dueAt": iso(v.han_luc),
            "overdue": v.trang_thai == "pending" and v.han_luc is not None and utc(v.han_luc) < luc,
            "createdAt": iso(v.tao_luc), "decidedAt": iso(v.quyet_luc), "steps": _duong_nguoi(x, nguoi),
        })
    return items


def nguoi_theo_ma(repo: DuyetRepository, luc):
    """Hàm tra tên người (đọc một lần cho cả trang)."""
    return _nguoi(ToChuc(repo, luc))


def _viec_cua_toi(repo: DuyetRepository, user: User, chu: str) -> DuyetViec:
    v = repo.viec(ma_so(chu, "TASK_NOT_FOUND", _khong_thay_viec().message))
    if v is None or v.nguoi_id != user.id:
        raise _khong_thay_viec()
    return v


def _tu_choi_la_dung(repo: DuyetRepository, x: DuyetLuot, b: dict, v: DuyetViec) -> bool:
    """Người giữ việc này từ chối ngay lúc này thì bước có ngã ngũ là bị từ chối không. Bước "cần N người đồng ý"
    còn đủ người khác thì chưa, hộp Từ chối phải nói đúng như vậy."""
    viec = [t for t in repo.viec_cua_luot(x.id) if t.buoc == b["index"] and t.lan == b["pass"]]
    theo_ma = {t.id: t for t in viec}
    while v.nguoi_id not in b["members"] and v.cha_id in theo_ma:
        v = theo_ma[v.cha_id]
    quyet = ["rejected" if u == v.nguoi_id else may._quyet_cua(u, viec) for u in b["members"]]
    return may._ket_cua_nhom(b, quyet) == "rejected"


def _duyet_la_xong(repo: DuyetRepository, x: DuyetLuot, b: dict, v: DuyetViec) -> bool:
    """Người giữ việc này đồng ý ngay lúc này thì chứng từ có duyệt xong không (không còn bước nào chờ)."""
    if any(o is not b and o["status"] in ("waiting", "active") for o in x.anh_chup["levels"]):
        return False
    viec = [t for t in repo.viec_cua_luot(x.id) if t.buoc == b["index"] and t.lan == b["pass"]]
    theo_ma = {t.id: t for t in viec}
    while v.nguoi_id not in b["members"] and v.cha_id in theo_ma:
        v = theo_ma[v.cha_id]
    quyet = ["approved" if u == v.nguoi_id else may._quyet_cua(u, viec) for u in b["members"]]
    return may._ket_cua_nhom(b, quyet) == "passed"


def canh_bao_truoc_duyet(repo: DuyetRepository, loai, db: Session, obj, x: DuyetLuot, v: DuyetViec,
                         user: User) -> str | None:
    """Điều sẽ chặn người này ngay khi bấm Duyệt: chỉ hỏi khi lần đồng ý của họ làm chứng từ xong."""
    b = x.anh_chup["levels"][v.buoc]
    return loai.canh_bao_duyet(db, obj, user) if _duyet_la_xong(repo, x, b, v) else None


def duoc_xem_chung_tu(db: Session, user: User, khoa: str, ma: int) -> bool:
    """Người đã giữ việc, người gửi, hoặc người vốn xem được: cửa đọc một chứng từ mở từ Hộp thư, Công việc."""
    loai = loai_cua(khoa)
    return loai.doc_dong(db, ma) is not None and ma in xem_duoc(db, user, loai, [ma])


def _o_nhap(loai, db: Session, obj, da_nhap: dict) -> list[dict]:
    """Ô người duyệt nhập thêm. Người ở bước sau thấy đúng số người trước đã nhập."""
    return [{**o, "value": da_nhap[o["key"]]} if o["key"] in da_nhap else o for o in loai.o_nhap(db, obj)]


def mot_viec(db: Session, user: User, chu: str) -> dict:
    repo = DuyetRepository(db)
    v = _viec_cua_toi(repo, user, chu)
    loai, x = loai_cua(v.loai), repo.luot(v.luot_id)
    obj = loai.doc_dong(db, v.ban_ghi_id)
    if obj is None:
        raise _khong_thay_viec()
    cac = x.anh_chup["levels"]
    b = cac[v.buoc]
    nguoi = _nguoi(ToChuc(repo, bay_gio()))
    cho = (x.trang_thai == "running" and b["status"] == "active" and b["pass"] == v.lan
           and v.trang_thai == "pending")
    hoi, thanh_vien = v.kieu == "consult", v.kieu in THANH_VIEN
    them = cho and b["allowAdd"] and not hoi
    ve = []
    if cho and b["returnTo"] == "choose":
        truoc = so_do.to_tien(cac, v.buoc)
        ve = [{"index": o["index"], "title": o["title"]} for o in cac
              if o["index"] in truoc and o["status"] in so_do.DA_QUA]
    return {
        "taskId": str(v.id), "runId": str(x.id), "type": v.loai, "typeTitle": loai.ten_cua(x.so), "round": x.vong,
        "submitter": nguoi(x.nguoi_gui_id), "submittedAt": iso(x.gui_luc),
        "delegatedFrom": nguoi(v.uy_quyen_tu_id), "addedBy": nguoi(v.nguoi_them_id), "decidedAt": iso(v.quyet_luc),
        "recordId": str(v.ban_ghi_id), "number": x.so, "kind": v.kieu, "status": v.trang_thai, "comment": v.y_kien,
        "dueAt": iso(v.han_luc),
        "level": {"index": b["index"], "title": b["title"], "returnTo": b["returnTo"], "allowAdd": b["allowAdd"],
                  "allowTransfer": b["allowTransfer"], "requireComment": b["requireComment"],
                  "quorum": b.get("quorum"), "rejectEnds": not cho or _tu_choi_la_dung(repo, x, b, v)},
        "actions": {
            "approve": cho and not hoi, "reject": cho and not hoi, "answer": cho and hoi, "consult": them,
            "addAfter": them, "addWith": them and thanh_vien,
            "transfer": cho and b["allowTransfer"] and thanh_vien,
        },
        "returnTargets": ve, "canResubmit": loai.gui_lai_duoc(obj), "document": None, "fields": [],
        "summary": loai.tom_tat(db, obj, user),
        "approveWarning": canh_bao_truoc_duyet(repo, loai, db, obj, x, v, user) if cho and not hoi else None,
        "inputs": _o_nhap(loai, db, obj, x.anh_chup.get("nhap") or {}) if cho and not hoi else [],
    }


def lam_viec(db: Session, user: User, chu: str, hanh_dong: str, *, y_kien: str | None, ly_do: str | None,
             tra_ve: int | None, nguoi: list[str], dong_y: bool | None, nhap: dict | None,
             dong: list[str] | None) -> dict:
    v = ma_so(chu, "TASK_NOT_FOUND", _khong_thay_viec().message)
    ids = [ma_so(u, "USER_NOT_FOUND", "Không tìm thấy người này.") for u in nguoi]
    if hanh_dong in ("addAfter", "transfer") and not ids:
        raise LoiDuyet("USER_NOT_FOUND", "Chọn người.")
    if hanh_dong == "approve":
        x = may.quyet(db, v, actor=user, duyet=True, y_kien=y_kien, nhap=nhap)
    elif hanh_dong == "reject":
        x = may.quyet(db, v, actor=user, duyet=False, y_kien=ly_do or y_kien, tra_ve=tra_ve, nhap=nhap,
                      line_ids=dong)
    elif hanh_dong == "consult":
        x = may.hoi_y_kien(db, v, actor=user, user_ids=ids, y_kien=y_kien)
    elif hanh_dong == "answer":
        if dong_y is None:
            raise LoiDuyet("NOT_ALLOWED", "Chọn Đồng ý hoặc Không đồng ý.")
        x = may.tra_loi(db, v, actor=user, dong_y=dong_y, y_kien=y_kien)
    elif hanh_dong == "addAfter":
        x = may.them_sau(db, v, actor=user, user_id=ids[0])
    elif hanh_dong == "addWith":
        x = may.them_cung(db, v, actor=user, user_ids=ids)
    elif hanh_dong == "transfer":
        x = may.chuyen(db, v, actor=user, user_id=ids[0], ly_do=ly_do or y_kien or "")
    else:
        raise LoiDuyet("NOT_FOUND", "Không có thao tác này.", 404)
    return {"status": x.trang_thai}


def lam_nhieu(db: Session, user: User, chu: list[str], *, duyet: bool, y_kien: str | None) -> dict:
    ids = [int(c) for c in chu if str(c).isdigit()]
    xong, hong = may.quyet_nhieu(db, ids, actor=user, duyet=duyet, y_kien=y_kien)
    failed = [{"taskId": str(i), "message": m} for i, m in hong]
    failed += [{"taskId": str(c), "message": _khong_thay_viec().message} for c in chu if not str(c).isdigit()]
    return {"done": [str(i) for i in xong], "failed": failed}


# --- Chứng từ ----------------------------------------------------------------------------------------

def _chung_tu(db: Session, user: User, khoa: str, chu: str) -> tuple[LoaiDuyet, int]:
    """Người đã giữ việc, người gửi, hoặc người vốn xem được chứng từ."""
    loai = loai_cua(khoa)
    ma = ma_so(chu, "DOCUMENT_NOT_FOUND", _khong_thay_chung_tu().message)
    if loai.doc_dong(db, ma) is None or ma not in xem_duoc(db, user, loai, [ma]):
        raise _khong_thay_chung_tu()
    return loai, ma


def _rut_duoc(luot: DuyetLuot | None, viec: list[DuyetViec], user: User) -> bool:
    return bool(luot and luot.trang_thai == "running" and luot.nguoi_gui_id == user.id and not any(
        v.trang_thai in ("approved", "rejected") and v.tu_dong != "onBehalf" for v in viec))


def rut_duoc_nhieu(db: Session, user: User, khoa: str, ban_ghi_ids: list[int]) -> set[int]:
    """Chứng từ người này rút được, cho danh sách: hai câu truy vấn cho cả trang."""
    repo = DuyetRepository(db)
    luot = repo.luot_moi_nhat(khoa, ban_ghi_ids)
    theo: dict[int, list[DuyetViec]] = {}
    for v in repo.viec_cua_cac_luot([x.id for x in luot.values()]):
        theo.setdefault(v.luot_id, []).append(v)
    return {i for i, x in luot.items() if _rut_duoc(x, theo.get(x.id, []), user)}


def tom_tat_chung_tu(db: Session, user: User, khoa: str, chu: str) -> dict:
    _loai, ma = _chung_tu(db, user, khoa, chu)
    repo = DuyetRepository(db)
    ds = repo.cac_luot_cua(khoa, ma)
    if not ds:
        return {"hasRuns": False, "taskId": None, "canWithdraw": False}
    viec = repo.viec_cua_luot(ds[0].id)
    cua_toi = next((v.id for v in viec if v.nguoi_id == user.id and v.trang_thai == "pending"), None)
    return {"hasRuns": True, "taskId": None if cua_toi is None else str(cua_toi),
            "canWithdraw": _rut_duoc(ds[0], viec, user)}


def _ket_nhom(b: dict) -> str:
    return {"passed": "passed", "carried": "passed", "rejected": "rejected", "skipped": "skipped"}.get(
        b["status"], "open")


def tien_trinh(db: Session, user: User, khoa: str, chu: str) -> list[dict]:
    """Mọi vòng gửi duyệt, mới nhất trước. Mỗi bước có đúng một nhóm người duyệt."""
    _loai, ma = _chung_tu(db, user, khoa, chu)
    repo = DuyetRepository(db)
    ds = repo.cac_luot_cua(khoa, ma)
    viec = repo.viec_cua_cac_luot([x.id for x in ds]) if ds else []
    nguoi = _nguoi(ToChuc(repo, bay_gio()))
    ra = []
    for x in ds:
        buoc = []
        for b in x.anh_chup["levels"]:
            buoc.append({
                "index": b["index"], "key": b["node"], "node": b["node"], "after": b["after"], "title": b["title"],
                "status": b["status"], "skipReason": b.get("skipReason"), "pass": b["pass"],
                "groups": [{"index": 0, "title": None, "mode": b["mode"], "quorum": b.get("quorum"),
                            "status": _ket_nhom(b), "members": [nguoi(u) for u in b["members"]]}],
                "tasks": [{
                    "taskId": str(v.id), "pass": v.lan, "assignee": nguoi(v.nguoi_id), "kind": v.kieu,
                    "parentId": None if v.cha_id is None else str(v.cha_id), "addedBy": nguoi(v.nguoi_them_id),
                    "delegatedFrom": nguoi(v.uy_quyen_tu_id), "status": v.trang_thai, "auto": v.tu_dong,
                    "comment": v.y_kien, "dueAt": iso(v.han_luc), "decidedAt": iso(v.quyet_luc),
                    "createdAt": iso(v.tao_luc),
                } for v in viec if v.luot_id == x.id and v.buoc == b["index"]],
            })
        dang = x.buoc_dang_cho or []
        ra.append({
            "runId": str(x.id), "round": x.vong, "flowTitle": x.ten_luong, "flowVersion": x.anh_chup["flow"]["version"],
            "status": x.trang_thai, "submitter": nguoi(x.nguoi_gui_id), "submittedAt": iso(x.gui_luc),
            "endedAt": iso(x.ket_thuc_luc), "currentLevel": x.buoc, "active": dang, "levels": buoc,
        })
    return ra


def rut_lai(db: Session, user: User, khoa: str, chu: str) -> None:
    _loai, ma = _chung_tu(db, user, khoa, chu)
    may.rut_lai(db, khoa, ma, actor=user)
    # Hai loại này không tự ghi khi người gửi rút từ Hộp thư; các loại khác ghi trong `khi_rut`.
    if khoa == "bao_gia":
        ghi_thao_tac(db, user, "transition_draft", f"quote:{ma}", "Người gửi rút đề nghị duyệt")
    elif khoa == "don_mua_hang":
        ghi_thao_tac(db, user, "withdraw_purchase_request", f"purchase_request:{ma}", "Người gửi rút đề nghị duyệt")


# --- Màn Lượt chạy -----------------------------------------------------------------------------------

_QUET_KET = 1000
_LO = 200
_CHO_LAU = timedelta(days=3)


def _trung_binh(repo: DuyetRepository, loai: str, luc: datetime) -> timedelta | None:
    cac = [utc(q) - utc(t) for t, q in repo.thoi_gian_quyet(loai, luc - timedelta(days=30))]
    cac = [c for c in cac if c >= timedelta(0)]
    return sum(cac, timedelta(0)) / len(cac) if cac else None


def _ket(x: DuyetLuot, viec: list[DuyetViec], to_chuc: ToChuc, trung_binh: Callable[[str], timedelta | None]) -> dict | None:
    """Vì sao một lượt đang chạy đứng im: không còn ai, người bị khóa, quá hạn, chờ quá lâu."""
    for i in x.buoc_dang_cho or []:
        o_day = [v for v in viec if v.buoc == i and v.trang_thai in VIEC_MO]
        tu = min((utc(v.tao_luc) for v in o_day), default=None)
        goc = {"level": i, "title": x.anh_chup["levels"][i]["title"], "since": iso(tu)}
        if not o_day:
            return {"code": "nobody", **goc}
        mat = [None if to_chuc.con_lam(v.nguoi_id) and to_chuc.co_phong(v.nguoi_id)
               else "noUnit" if to_chuc.con_lam(v.nguoi_id) else "locked" for v in o_day]
        if all(mat):  # không còn ai nhận được: tài khoản khóa, hoặc không còn ở phòng nào
            return {"code": "locked" if set(mat) == {"locked"} else "noUnit", **goc}
        if any(v.qua_han_xu_ly_luc and v.han_luc for v in o_day):
            return {"code": "overdue", **goc}
        if not any(v.han_luc for v in o_day):
            tb = trung_binh(x.loai)
            if tb is not None and to_chuc.luc - tu > max(_CHO_LAU, tb * 3):
                return {"code": "longWait", **goc}
    return None


def _dong_luot_chay(x: DuyetLuot, viec: list[DuyetViec], to_chuc: ToChuc, bat: dict, ket: dict | None) -> dict:
    nguoi = _nguoi(to_chuc)
    mo = viec if x.trang_thai == "running" else []
    tre = [utc(v.han_luc) for v in mo if v.han_luc and utc(v.han_luc) < to_chuc.luc]
    cho = [utc(v.tao_luc) for v in mo]
    return {
        "id": str(x.id), "type": x.loai, "typeTitle": bat[x.loai].ten_cua(x.so), "recordId": str(x.ban_ghi_id), "number": x.so,
        "status": x.trang_thai, "submitter": nguoi(x.nguoi_gui_id), "submittedAt": iso(x.gui_luc),
        "endedAt": iso(x.ket_thuc_luc),
        "active": [{**b, "members": [to_chuc.ten(u) for u in x.anh_chup["levels"][b["index"]]["members"]], "people": [{
            "id": str(v.nguoi_id), "name": to_chuc.ten(v.nguoi_id),
            "delegatedFrom": to_chuc.ten(v.uy_quyen_tu_id) if v.uy_quyen_tu_id else None,
        } for v in mo if v.buoc == b["index"]]} for b in _cho_buoc(x)],
        "waitingSince": iso(min(cho, default=None)), "overdueSince": iso(min(tre, default=None)), "stuck": ket,
    }


class _Xet:
    """Đọc một lần: tổ chức, việc đang mở, thời gian quyết trung bình từng loại."""

    def __init__(self, repo: DuyetRepository, luot: list[DuyetLuot]) -> None:
        self.repo, self.to_chuc = repo, ToChuc(repo, bay_gio())
        self.viec: dict[int, list[DuyetViec]] = {}
        self._tb: dict[str, timedelta | None] = {}
        self.them(luot)

    def them(self, luot: list[DuyetLuot]) -> None:
        self.viec.update(self.repo.viec_mo_cua([x.id for x in luot if x.trang_thai == "running"]))

    def trung_binh(self, loai: str) -> timedelta | None:
        if loai not in self._tb:
            self._tb[loai] = _trung_binh(self.repo, loai, self.to_chuc.luc)
        return self._tb[loai]

    def ket(self, x: DuyetLuot) -> dict | None:
        if x.trang_thai != "running":
            return None
        return _ket(x, self.viec.get(x.id, []), self.to_chuc, self.trung_binh)


def _loc_xem_duoc(db: Session, user: User, bat: dict, luot: list[DuyetLuot]) -> list[DuyetLuot]:
    theo: dict[str, list[int]] = {}
    for x in luot:
        theo.setdefault(x.loai, []).append(x.ban_ghi_id)
    duoc = {(k, i) for k, ids in theo.items() for i in xem_duoc(db, user, bat[k], ids)}
    return [x for x in luot if (x.loai, x.ban_ghi_id) in duoc]


def luot_chay(db: Session, user: User, *, view: str, loai: str | None, tim: str, con_tro: str | None, limit: int,
              tu: date | None, den: date | None) -> dict:
    """Chỉ lượt của chứng từ người xem đọc được; đọc theo lô cho tới khi đủ một trang."""
    repo, bat = DuyetRepository(db), loai_dang_bat()
    khoa = [k for k in bat if loai in (None, "", k)]
    limit = max(1, min(limit, 100))
    ket_xe = view == "stuck"
    gui_tu = datetime.combine(tu, time.min, GIO_VN).astimezone(timezone.utc) if tu else None
    gui_truoc = (datetime.combine(den + timedelta(days=1), time.min, GIO_VN).astimezone(timezone.utc)
                 if den else None)
    sau = mo_con_tro(con_tro)
    xet = _Xet(repo, [])
    ds: list[DuyetLuot] = []
    da_quet, het = 0, False
    while len(ds) <= limit and da_quet < _QUET_KET:
        lo = repo.trang_luot(loai=khoa, dang_chay={"waiting": True, "stuck": True, "done": False}.get(view),
                             tim=tim.strip(), sau=sau, limit=_LO, gui_tu=gui_tu, gui_truoc=gui_truoc)
        da_quet += len(lo)
        xet.them(lo)
        ds += _loc_xem_duoc(db, user, bat, [x for x in lo if xet.ket(x)] if ket_xe else lo)
        if len(lo) < _LO:
            het = True
            break
        sau = (lo[-1].gui_luc, lo[-1].id)
    trang = ds[:limit]
    # Đủ trang thì đi tiếp từ dòng cuối đã trả; chạm trần quét thì từ dòng cuối đã soi.
    moc = (trang[-1].gui_luc, trang[-1].id) if len(ds) > limit else (None if het else sau)
    return {"items": [_dong_luot_chay(x, xet.viec.get(x.id, []), xet.to_chuc, bat, xet.ket(x)) for x in trang],
            "nextCursor": dong_con_tro(moc[0].isoformat(), moc[1]) if moc else None}


def dem_luot_chay(db: Session, user: User) -> dict:
    """Số trên tab và dòng gợi ý: chỉ lượt người xem đọc được, cùng luật với bảng. Chạm trần quét thì là "ít nhất"."""
    repo, bat = DuyetRepository(db), loai_dang_bat()
    ds = repo.trang_luot(loai=list(bat), dang_chay=True, limit=_QUET_KET)
    thay = [x for i in range(0, len(ds), _LO) for x in _loc_xem_duoc(db, user, bat, ds[i:i + _LO])]
    xet = _Xet(repo, thay)
    nhom: dict[tuple[str, str, str, str], int] = {}
    ket = [(x, k) for x in thay if (k := xet.ket(x))]
    for x, k in ket:
        khoa = (x.loai, k["code"], x.anh_chup["levels"][k["level"]]["node"], k["title"])
        nhom[khoa] = nhom.get(khoa, 0) + 1
    hint = None
    if nhom and (dau := max(nhom, key=nhom.get)) and nhom[dau] > 1:
        hint = {"type": dau[0], "code": dau[1], "node": dau[2], "title": dau[3], "count": nhom[dau], "of": len(ket)}
    cham_tran = len(ds) >= _QUET_KET
    return {"waiting": len(thay), "waitingCapped": cham_tran, "stuck": len(ket), "stuckCapped": cham_tran, "hint": hint}


#: Màn của chứng từ → kênh của luật "ai mở được" (`tin_mo_duoc`); màn không liệt kê thì trùng tên, đổi "-" thành "_".
_KENH_CUA_MAN = {"bao-gia-thuong-mai": "bao_gia", "mua-hang": "thu_mua"}


def _dich_mo(db: Session, user: User, loai: LoaiDuyet, obj) -> dict | None:
    """Đích "Mở chứng từ" của người đang xem; không mở được thì None."""
    mo = loai.tom_tat(db, obj, user).get("open")
    if not mo:
        return None
    nav = mo["nav"]
    dich = LocDich(db, AuthorizationService(RoleRepository(db)), user)(
        ChuongDich(kenh=_KENH_CUA_MAN.get(nav, nav.replace("-", "_")), params=mo.get("params") or {}))
    return None if dich.kenh is None else {"nav": nav, "params": dich.params}


def chi_tiet_luot(db: Session, user: User, chu: str) -> dict:
    repo, bat = DuyetRepository(db), loai_dang_bat()
    khong = LoiDuyet("RUN_NOT_FOUND", "Không tìm thấy lượt chạy.", 404)
    x = repo.luot(ma_so(chu, "RUN_NOT_FOUND", khong.message))
    if x is None or x.loai not in bat or not _loc_xem_duoc(db, user, bat, [x]):
        raise khong
    loai = bat[x.loai]
    xet = _Xet(repo, [x])
    to_chuc = xet.to_chuc
    tat_ca = [v for v in repo.viec_cua_luot(x.id) if v.kieu != "consult" and v.trang_thai != "transferred"]
    obj = loai.doc_dong(db, x.ban_ghi_id)
    an = loai.truong_an_cua(db, user, obj)
    tien = None
    if loai.truong_tien and loai.truong_tien not in an:
        bg = loai.doc_nhieu(db, [x.ban_ghi_id]).get(x.ban_ghi_id)
        if bg and bg.so_tien is not None:
            ten = next((t.nhan for t in loai.truong if t.ten == loai.truong_tien), loai.truong_tien)
            tien = {"field": loai.truong_tien, "title": ten, "value": float(bg.so_tien)}
    ban = repo.cac_ban([x.luong_ban_id]).get(x.luong_ban_id) if x.luong_ban_id else None
    duong = x.duong_di
    return {
        "run": _dong_luot_chay(x, xet.viec.get(x.id, []), to_chuc, bat, xet.ket(x)),
        "flow": {"id": None if x.luong_id is None else str(x.luong_id), "title": x.ten_luong,
                 "version": x.anh_chup["flow"]["version"]},
        "graph": che_so_do(db, loai, ban.so_do if ban else None, an, {i: t for i, t, _c, _h in repo.cay_phong()},
                           to_chuc.ten, che_duong(duong, an)),
        "route": che_duong(duong, an),
        "levels": [{
            "index": b["index"], "node": b["node"], "after": b["after"], "title": b["title"], "status": b["status"],
            "skipReason": b.get("skipReason"), "returnTo": b["returnTo"], "returnStep": b.get("returnStep"),
            "resubmit": b["resubmit"],
            "people": [{
                "id": str(v.nguoi_id), "name": to_chuc.ten(v.nguoi_id), "status": v.trang_thai,
                "decidedAt": iso(v.quyet_luc), "dueAt": iso(v.han_luc), "createdAt": iso(v.tao_luc),
                "delegatedFrom": to_chuc.ten(v.uy_quyen_tu_id) if v.uy_quyen_tu_id else None,
            } for v in tat_ca if v.buoc == b["index"] and v.lan == b["pass"]],
        } for b in x.anh_chup["levels"]],
        "amount": tien,
        "open": None if obj is None else _dich_mo(db, user, loai, obj),
    }


# --- Ủy quyền ----------------------------------------------------------------------------------------

def uy_quyen(db: Session, *, user_id: int | None, ca_da_het: bool) -> list[dict]:
    repo, luc = DuyetRepository(db), bay_gio()
    to_chuc = ToChuc(repo, luc)

    def trang(u: DuyetUyQuyen) -> str:
        if u.huy_luc:
            return "cancelled"
        if utc(u.ket_thuc) <= luc:
            return "ended"
        return "active" if utc(u.bat_dau) <= luc else "scheduled"

    return [{
        "id": str(u.id), "fromUserId": str(u.tu_nguoi_id), "fromName": to_chuc.ten(u.tu_nguoi_id),
        "toUserId": str(u.den_nguoi_id), "toName": to_chuc.ten(u.den_nguoi_id), "startsAt": iso(u.bat_dau),
        "endsAt": iso(u.ket_thuc), "types": u.cac_loai, "moveExisting": u.chuyen_viec_cu, "state": trang(u),
    } for u in repo.cac_uy_quyen(user_id=user_id, ca_da_het=ca_da_het, luc=luc)]


def _sai(cau: str, code: str = "DELEGATION_INVALID") -> LoiDuyet:
    return LoiDuyet(code, cau)


def tao_uy_quyen(db: Session, *, actor: User, tu: str, den: str, bat_dau: datetime, ket_thuc: datetime,
                 loai: list[str] | None, chuyen_viec_cu: bool) -> None:
    """Commit rồi mới cho chạy ngay nếu đã tới giờ: việc chuyển sang người nhận tự commit từng việc."""
    repo, luc = DuyetRepository(db), bay_gio()
    to_chuc = ToChuc(repo, luc)
    tu_id, den_id = ma_so(tu, "USER_NOT_FOUND"), ma_so(den, "USER_NOT_FOUND")
    bat_dau, ket_thuc = (x if x.tzinfo else x.replace(tzinfo=timezone(timedelta(hours=7)))
                         for x in (bat_dau, ket_thuc))
    if tu_id == den_id:
        raise _sai("Người ủy quyền và người duyệt thay phải khác nhau.")
    if ket_thuc <= bat_dau or ket_thuc <= luc:
        raise _sai("Ngày kết thúc phải sau ngày bắt đầu và còn ở phía trước.")
    for k in loai or []:
        loai_cua(k)
    if not to_chuc.con_lam(tu_id) or not to_chuc.con_lam(den_id):
        raise _sai("Người được chọn không còn hoạt động.", "USER_NOT_FOUND")
    bat_dau, ket_thuc = bat_dau.astimezone(timezone.utc), ket_thuc.astimezone(timezone.utc)
    if repo.uy_quyen_chong(tu_id, bat_dau, ket_thuc):
        raise _sai("Người này đã có một ủy quyền trùng khoảng thời gian.", "DELEGATION_OVERLAP")
    u = repo.them(DuyetUyQuyen(tu_nguoi_id=tu_id, den_nguoi_id=den_id, bat_dau=bat_dau, ket_thuc=ket_thuc,
                               cac_loai=loai or None, chuyen_viec_cu=chuyen_viec_cu, nguoi_tao_id=actor.id))
    AuditLogRepository(db).create(
        actor_user_id=actor.id, action="duyet_uy_quyen_tao", target=f"duyet_uy_quyen:{u.id}",
        detail=f"{to_chuc.ten(tu_id)} ủy quyền cho {to_chuc.ten(den_id)}", commit=False)
    db.commit()
    may.chay_uy_quyen(db, bay_gio())


def huy_uy_quyen(db: Session, *, actor: User, chu: str, moi_nguoi: bool) -> None:
    khong = LoiDuyet("DELEGATION_NOT_FOUND", "Không tìm thấy ủy quyền này.", 404)
    u = DuyetRepository(db).uy_quyen(ma_so(chu, "DELEGATION_NOT_FOUND", khong.message))
    if u is None or u.huy_luc is not None or not (moi_nguoi or u.tu_nguoi_id == actor.id):
        raise khong
    u.huy_luc = bay_gio()
    AuditLogRepository(db).create(actor_user_id=actor.id, action="duyet_uy_quyen_huy",
                               target=f"duyet_uy_quyen:{u.id}", commit=False)


# --- Thay người duyệt ---------------------------------------------------------------------------------

def _thay_trong(do_: dict, tu: str, den: str | None) -> tuple[dict, list[dict]]:
    """Sơ đồ đã thay người, và các bước bị đụng."""
    cham, nodes = [], []
    for n in do_["nodes"]:
        if n["kind"] == "step" and any(tu in s.get("userIds", []) for s in n["who"]):
            cham.append({"node": n["id"], "title": n["title"]})
            who = []
            for s in n["who"]:
                if tu in s.get("userIds", []):
                    con = [u for u in s["userIds"] if u != tu]
                    s = {**s, "userIds": con + [den] if den and den not in con else con}
                who.append(s)
            n = {**n, "who": who}
        nodes.append(n)
    return {**do_, "nodes": nodes}, cham


def xem_truoc_thay(db: Session, tu: str) -> dict:
    repo, bat = DuyetRepository(db), loai_dang_bat()
    uid = ma_so(tu, "USER_NOT_FOUND")
    buoc = [{"type": k, **b} for k, (_l, ban) in repo.cac_luong().items() if ban is not None and k in bat
            for b in _thay_trong(ban.so_do, str(uid), None)[1]]
    viec = [v for v in repo.viec_cho_cua_nguoi([uid]) if v.kieu in THANH_VIEN]
    cung_loai = sorted({b["type"] for b in buoc} | {v.loai for v in viec})
    to_chuc = ToChuc(repo, bay_gio())
    cung = repo.nguoi_dang_giu_viec(cung_loai, THANH_VIEN, uid, 20) if cung_loai else []
    return {"steps": buoc, "tasks": len(viec), "taskTypes": sorted({v.loai for v in viec}),
            "peers": [{"id": str(i), "name": to_chuc.ten(i)} for i in cung if to_chuc.con_lam(i)]}


def thay_nguoi(db: Session, *, actor: User, tu: str, den: str, ca_viec_dang_cho: bool) -> dict:
    """Mọi luồng đang dùng ra bản mới; việc đang chờ (nếu chọn) chuyển từng việc, hỏng việc nào giữ việc đó."""
    from .cau_hinh import luu_luong

    repo, bat = DuyetRepository(db), loai_dang_bat()
    tu_id, den_id = ma_so(tu, "USER_NOT_FOUND"), ma_so(den, "USER_NOT_FOUND")
    if tu_id == den_id:
        raise _sai("Chọn hai người khác nhau.")
    if not ToChuc(repo, bay_gio()).con_lam(den_id):
        raise _sai("Người thay không còn hoạt động.", "USER_NOT_FOUND")
    luong = so_buoc = 0
    for k, (co, ban) in list(repo.cac_luong().items()):
        if ban is None or k not in bat:
            continue
        moi, cham = _thay_trong(ban.so_do, str(tu_id), str(den_id))
        if cham:
            try:
                luu_luong(db, k, actor=actor, dinh_nghia=moi, bat=None, phien_ban=co.ban_hien_tai)
            except LoiDuyet as e:
                raise LoiDuyet(e.code, f"Chưa thay được người: luồng của “{bat[k].ten}” đang có lỗi. "
                                       "Mở loại này sửa lỗi rồi thử lại.", e.http, issues=e.issues) from e
            luong, so_buoc = luong + 1, so_buoc + len(cham)
    AuditLogRepository(db).create(actor_user_id=actor.id, action="duyet_thay_nguoi", target=f"user:{tu_id}",
                               detail=f"thay bằng tài khoản {den_id} ở {so_buoc} bước", commit=False)
    db.commit()
    chuyen = giu = 0
    if ca_viec_dang_cho:
        for i in [v.id for v in repo.viec_cho_cua_nguoi([tu_id]) if v.kieu in THANH_VIEN]:
            try:
                ok = may.thay_nguoi(db, i, den_id, actor=actor, ly_do="Thay người duyệt")
                db.commit()
            except LoiDuyet:
                db.rollback()
                ok = False
            chuyen, giu = chuyen + ok, giu + (not ok)
    return {"flows": luong, "steps": so_buoc, "moved": chuyen, "kept": giu}


def nguoi_duyet_bi_khoa(db: Session) -> list[dict]:
    repo, bat = DuyetRepository(db), loai_dang_bat()
    khoa = repo.nguoi_bi_khoa()
    trong_luong = {u for k, (_l, ban) in repo.cac_luong().items() if ban is not None and k in bat
                   for n in ban.so_do["nodes"] for s in n.get("who", []) for u in s.get("userIds", [])}
    co_viec = {v.nguoi_id for v in repo.viec_cho_cua_nguoi([i for i, _t in khoa])} if khoa else set()
    return [{"userId": str(i), "name": ten} for i, ten in khoa if str(i) in trong_luong or i in co_viec]
