"""Hộp thư: một danh sách cho việc duyệt và tin chuông, và NGUỒN DUY NHẤT của mọi con số (`dem`).

Luật gộp (bám `rows.ts` của qt-mold):
  * tin "có việc chờ bạn" (`duyet_viec_moi`, `duyet_nhac_han`) nằm trong dòng việc đó, không đứng riêng và không
    đếm hai lần; việc quyết xong thì tin đó thôi tính là chưa đọc;
  * tin giống nhau trong cùng một ngày là một dòng, kèm số lần.

Tin không mang số tiền (câu dựng từ bảng nhãn). Tiền chỉ có ở dòng việc: đang hoặc đã giữ việc thì xem được
tổng tiền chứng từ đó, cùng luật với `/api/duyet/tasks`.
"""
from __future__ import annotations

import base64
import json
from datetime import date, datetime, timedelta
from types import SimpleNamespace

from sqlalchemy.orm import Session

from ..models.user import User
from ..realtime import hub
from ..repositories import nap_truoc
from ..repositories.duyet_repo import DuyetRepository
from ..repositories.hop_thu_repo import HopThuRepository, Moc
from ..repositories.notification_repo import NotificationRepository
from ..repositories.tim_khong_dau import bo_dau
from . import chuong_thong_bao as chuong
from .duyet import dang_ky, thong_bao
from .duyet.chung import GIO_VN, bang_ten, bay_gio, iso, loai_dang_bat, utc
from .duyet.dang_ky import LoaiDuyet, LoiDuyet
from .duyet.luot_chay import canh_bao_truoc_duyet
from .phan_viec import xem as phan_viec
from .thong_bao_man import KENH_VIEC, dieu_kien_cua
from .tin_mo_duoc import LocDich

#: Giá trị lọc của nhãn "Việc được giao".
LOC_VIEC = "viec_duoc_giao"
SO_DONG = 30
TAB = ("all", "todo", "unread", "done")


def dem(db: Session, authz, user, *, now: datetime | None = None) -> dict:
    """`total` = số cạnh Hộp thư và trên chuông, bằng đúng `unread` = số ở tab "Chưa đọc": dòng tin chưa đọc
    cộng việc chờ còn tin chưa đọc. Việc chờ đã đọc không tính ở đây, nó có số riêng (`pending`) ở Công việc.
    `unreadTasks` là mã các việc đó, để trình duyệt trừ đúng khi một quyết định đang chờ gửi.
    `mine` và `unclaimed` là hai phần còn lại của số "Công việc" (cùng `pending`), đi kèm ở đây để thanh bên
    không phải hỏi thêm một lượt. `coDuyet`: người này có đơn để xem ở Công việc, không có thì mục đó ẩn."""
    bat = loai_dang_bat()
    ten, repo = bang_ten(bat), HopThuRepository(db)
    cho, tre = DuyetRepository(db).dem_viec_cho(user.id, list(bat), bay_gio())
    tin = repo.so_tin_chua_doc(user.id, dieu_kien_cua(db, authz, user), ten)
    tin += repo.so_cu_chua_doc(user.id, chuong._tu(now))
    viec = repo.viec_chua_doc(user.id, ten)
    chua_doc = tin + len(viec)
    giao = phan_viec.dem(db, user)
    return {"total": chua_doc, "unread": chua_doc, "unreadTasks": [str(i) for i in viec],
            "pending": cho, "overdue": tre, "mine": giao["assigned"], "unclaimed": giao["queue"],
            "coDuyet": repo.co_gi_o_duyet(user.id, list(bat))}


def _mo_con_tro(chu: str | None) -> Moc | None:
    """Con trỏ hỏng thì đọc lại từ đầu."""
    if not chu:
        return None
    try:
        luc, hang, ma = json.loads(base64.urlsafe_b64decode(chu.encode()))
        return Moc(utc(datetime.fromisoformat(luc)), int(hang), int(ma))
    except (ValueError, TypeError):
        return None


def _dong_con_tro(luc: datetime, hang: int, ma: int) -> str:
    return base64.urlsafe_b64encode(json.dumps([luc.isoformat(), hang, ma]).encode()).decode()


def _ngay(luc: datetime) -> str:
    return luc.astimezone(GIO_VN).date().isoformat()


def liet_ke(db: Session, authz, user, *, tab: str = "all", loai: str | None = None, tre: bool = False,
            tim: str = "", con_tro: str | None = None, limit: int = SO_DONG, now: datetime | None = None) -> dict:
    tab = tab if tab in TAB else "all"
    limit = max(1, min(limit, 100))
    bat, luc = loai_dang_bat(), now or bay_gio()
    ten, repo = bang_ten(bat), HopThuRepository(db)
    moc, tu_khoa = _mo_con_tro(con_tro), bo_dau(tim or "").split()
    chua_doc = tab == "unread"

    # (giờ, hạng nguồn, mã, dữ liệu): mỗi nguồn đọc dư một dòng để biết còn trang sau.
    ung_vien: list[tuple[datetime, int, int, object]] = []
    da_xong = tab == "done"
    # "Việc được giao" không phải loại chứng từ: chỉ còn tin về việc.
    ve_viec = loai == LOC_VIEC
    viec = repo.viec(user.id, ten, da_xong=da_xong, loai=[k for k in bat if loai in (None, "", k)],
                     tre_luc=luc if tre else None, chi_chua_doc=chua_doc, tu_khoa=tu_khoa, moc=moc,
                     limit=limit + 1)
    ung_vien += [(utc(v.quyet_luc if da_xong else v.tao_luc), 0, v.id, (v, x)) for v, x in viec]
    # Lọc theo loại chứng từ hay quá hạn là lọc việc duyệt: tin không có hai thứ đó.
    if tab in ("all", "unread") and (not loai or ve_viec) and not tre:
        tu_tin = [(tu, [k for k, cau in chuong.NHAN_LOAI.items() if tu in bo_dau(cau.replace("{ma}", ""))])
                  for tu in tu_khoa]
        ung_vien += [(utc(d.luc), 1, d.ma, d) for d in repo.tin(
            user.id, dieu_kien_cua(db, authz, user), ten, chi_chua_doc=chua_doc, tu_khoa=tu_tin, moc=moc,
            limit=limit + 1, kenh=KENH_VIEC if ve_viec else None)]
        ung_vien += [] if ve_viec else [(utc(d.luc), 2, d.ma, d) for d in repo.cu(
            user.id, chuong._tu(now), chi_chua_doc=chua_doc, tu_khoa=tu_khoa, moc=moc, limit=limit + 1)]

    ung_vien.sort(key=lambda u: u[2], reverse=True)
    ung_vien.sort(key=lambda u: u[1])
    ung_vien.sort(key=lambda u: u[0], reverse=True)
    trang = ung_vien[:limit]

    cac_viec = [d for _l, h, _m, d in trang if h == 0]
    theo: dict[str, set[int]] = {}
    for _v, x in cac_viec:
        theo.setdefault(x.loai, set()).add(x.ban_ghi_id)
    ban_ghi = {(k, i): bg for k, ids in theo.items() for i, bg in bat[k].doc_nhieu(db, sorted(ids)).items()}
    khoa_viec = {v.id: f"{bat[x.loai].ten_cua(x.so)} {x.so or ''}".strip()[:64] for v, x in cac_viec}
    tin_kem: dict[str, list[tuple[int, bool]]] = {}
    for i, ma, chua in repo.tin_cua_cac_viec(user.id, list(set(khoa_viec.values()))):
        tin_kem.setdefault(ma, []).append((i, chua))

    moi = [{"channel": d.channel, "source_code": d.source_code} for _l, h, _m, d in trang if h == 1]
    tra_id = chuong._tra_id(db, moi)
    nguoi = repo.ten_nguoi({x.nguoi_gui_id for _v, x in cac_viec}
                           | {d.nguoi_lam for _l, h, _m, d in trang if h == 1 and d.nguoi_lam})

    items, loc = [], LocDich(db, authz, user)
    for gio, hang, _ma, d in trang:
        chung = {"at": iso(gio), "day": _ngay(gio)}
        if hang == 0:
            v, x = d
            items.append(chung | _dong_viec(v, x, bat, ban_ghi, nguoi, tin_kem.get(khoa_viec[v.id], []), luc))
        elif hang == 1:
            dich = loc(chuong._dich(d.channel, d.source_code, tra_id, d.event_type))
            items.append(chung | _dong_tin(
                "moi", d, title=chuong.cau_cua(d.channel, d.event_type, d.source_code),
                sub=nguoi.get(d.nguoi_lam), channel=d.channel, event=d.event_type,
                target={"kenh": dich.kenh, "params": dich.params}))
        else:
            dich = loc(chuong.dich_cu(d.link_loai, d.link_id))
            items.append(chung | _dong_tin(
                "cu", d, title=d.tieu_de, sub=d.noi_dung, channel=dich.kenh, event=None,
                target={"kenh": dich.kenh, "params": dich.params}))
    cuoi = trang[-1] if len(ung_vien) > limit else None
    return {"items": items, "nextCursor": _dong_con_tro(*cuoi[:3]) if cuoi else None,
            "types": [{"type": k, "title": v.ten} for k, v in bat.items()]
            + [{"type": LOC_VIEC, "title": "Việc được giao"}]}


def _dong_viec(v, x, bat, ban_ghi, nguoi, tin: list[tuple[int, bool]], luc: datetime) -> dict:
    loai = bat[x.loai]
    ban = ban_ghi.get((x.loai, x.ban_ghi_id))
    ten_so = f"{loai.ten_cua(x.so)} {x.so or ''}".strip()
    cho = v.trang_thai == "pending"
    if cho:
        ten_so += " chờ bạn cho ý kiến" if v.kieu == "consult" else " chờ bạn duyệt"
    nguoi_gui = nguoi.get(x.nguoi_gui_id)
    doi_tac = getattr(ban, "doi_tac", None)
    so_tien = getattr(ban, "so_tien", None)
    return {
        "key": f"task:{v.id}", "kind": "task", "title": ten_so,
        "sub": doi_tac or (f"{nguoi_gui} gửi duyệt" if nguoi_gui else None),
        "unread": any(c for _i, c in tin), "noticeIds": [f"moi:{i}" for i, _c in tin], "count": 1,
        "amount": None if so_tien is None else float(so_tien),
        "dueAt": iso(v.han_luc), "overdue": cho and v.han_luc is not None and utc(v.han_luc) < luc,
        "taskId": str(v.id), "taskKind": v.kieu, "status": v.trang_thai, "type": x.loai, "typeTitle": loai.ten_cua(x.so),
        "returnTo": x.anh_chup["levels"][v.buoc]["returnTo"],
        "recordId": str(x.ban_ghi_id), "number": x.so, "party": doi_tac, "submitter": nguoi_gui,
        "note": getattr(ban, "mo_ta", None),
    }


def _dong_tin(nguon: str, d, *, title: str, sub: str | None, channel: str | None, event: str | None,
              target: dict) -> dict:
    return {
        "key": f"notice:{nguon}:{d.ma}", "kind": "notice", "title": title, "sub": sub,
        "unread": bool(d.chua_doc), "noticeIds": [f"{nguon}:{i}" for i in str(d.cac_ma).split(",")],
        "count": int(d.so_lan), "amount": None, "dueAt": None, "overdue": False,
        "channel": channel, "event": event, "target": target,
    }


# --- Đánh dấu đã đọc -------------------------------------------------------------------------------------

def _bao_chinh_minh(user_id: int) -> None:
    """Các cửa sổ khác của chính người này nạp lại số."""
    hub.gui({"type": "thong_bao_man", "kenh": "duyet"}, nguoi=[user_id])


def chua_doc(db: Session, authz, user, ids: list[str]) -> None:
    """Đánh dấu chưa đọc, kể cả tin cũ hơn mốc đã xem của kênh. Một mã không phải của mình thì không đổi gì."""
    theo: dict[str, list[int]] = {"moi": [], "cu": []}
    for chu in ids[:1000]:
        nguon, _, ma = chu.partition(":")
        if nguon not in theo or not ma.isdigit():
            raise KhongCoTin(chu)
        theo[nguon].append(int(ma))
    repo = HopThuRepository(db)
    moi, cu = sorted(set(theo["moi"])), sorted(set(theo["cu"]))
    if moi and len(repo.thay_duoc(user.id, moi, dieu_kien_cua(db, authz, user))) < len(moi):
        raise KhongCoTin()
    if cu and len(repo.cu_cua_toi(user.id, cu)) < len(cu):
        raise KhongCoTin()
    if moi:
        repo.chua_doc_tin(user.id, moi)
    if cu:
        repo.chua_doc_cu(user.id, cu)
    db.commit()
    # Chỉ đọc lại số. `thong_bao_man` kênh duyệt làm trình duyệt hiểu số tăng là có tin mới và bật lời nhắc.
    hub.gui({"type": "duyet"}, nguoi=[user.id])


def doc(db: Session, authz, user, ids: list[str]) -> None:
    theo: dict[str, list[int]] = {"moi": [], "cu": []}
    for chu in ids[:1000]:
        nguon, _, ma = chu.partition(":")
        if nguon in theo and ma.isdigit():
            theo[nguon].append(int(ma))
    repo = HopThuRepository(db)
    if theo["moi"]:
        repo.doc_tin(user.id, dieu_kien_cua(db, authz, user), ids=theo["moi"])
    if theo["cu"]:
        repo.doc_cu(user.id, bay_gio(), ids=theo["cu"])
    db.commit()
    _bao_chinh_minh(user.id)


class KhongCoTin(LookupError):
    """Có mã không phải tin của người gọi."""


class ViecDangCho(ValueError):
    """Tin của một việc còn chờ người gọi quyết."""


def xoa(db: Session, authz, user, ids: list[str]) -> None:
    """Ẩn tin với riêng người gọi: tin kênh nhiều người cùng đọc nên không xóa dòng. Một mã sai thì không xóa gì."""
    theo: dict[str, list[int]] = {"moi": [], "cu": []}
    for chu in ids[:1000]:
        nguon, _, ma = chu.partition(":")
        if nguon not in theo or not ma.isdigit():
            raise KhongCoTin(chu)
        theo[nguon].append(int(ma))
    repo = HopThuRepository(db)
    moi, cu = sorted(set(theo["moi"])), sorted(set(theo["cu"]))
    if moi and len(repo.thay_duoc(user.id, moi, dieu_kien_cua(db, authz, user))) < len(moi):
        raise KhongCoTin()
    if cu and len(repo.cu_cua_toi(user.id, cu)) < len(cu):
        raise KhongCoTin()
    if moi and repo.tin_viec_dang_cho(user.id, moi, bang_ten(loai_dang_bat())):
        raise ViecDangCho()
    if moi:
        repo.xoa_tin(user.id, moi)
    if cu:
        repo.xoa_cu(user.id, cu)
    db.commit()
    _bao_chinh_minh(user.id)


def doc_ngay(db: Session, authz, user, ngay: date) -> None:
    repo = HopThuRepository(db)
    repo.doc_tin(user.id, dieu_kien_cua(db, authz, user), ngay=ngay.isoformat())
    repo.doc_cu(user.id, bay_gio(), ngay=ngay.isoformat())
    db.commit()
    _bao_chinh_minh(user.id)


def doc_het(db: Session, authz, user) -> None:
    chuong.danh_dau_het(db, authz, user)
    NotificationRepository(db).mark_all_read(user.id)
    _bao_chinh_minh(user.id)


# --- Phụ cho màn đọc -------------------------------------------------------------------------------------

def _viec_dang_giu(db: Session, user, chu: str):
    """Việc của CHÍNH người này cùng chứng từ của nó, hoặc None."""
    repo = DuyetRepository(db)
    v = repo.viec(int(chu)) if chu.isdigit() else None
    loai = loai_dang_bat().get(v.loai) if v is not None and v.nguoi_id == user.id else None
    obj = loai.doc_dong(db, v.ban_ghi_id) if loai else None
    return None if obj is None else (repo, v, loai, obj)


def dong_hang(db: Session, user, chu: str) -> list[dict] | None:
    """Dòng hàng để tick "dòng cần sửa" khi trả lại: chỉ mã và tên, không kèm cột nào khác."""
    tim = _viec_dang_giu(db, user, chu)
    if tim is None:
        return None
    _repo, _v, loai, obj = tim
    return [{"id": str(d["id"]), "ten": str(d.get("ten") or "")} for d in loai.dong(db, obj)]


def ket_qua_viec(db: Session, user, ma_viec: str) -> dict | None:
    """Việc của chính mình đã đi tới đâu: ai quyết bước đó, duyệt hay trả, lúc nào. Người bấm sau cần
    biết điều này; trình duyệt cũng hỏi nó trước khi gửi lại một lần duyệt chưa có câu trả lời."""
    repo = DuyetRepository(db)
    v = repo.viec(int(ma_viec)) if ma_viec.isdigit() else None
    if v is None or v.nguoi_id != user.id:
        return None
    da = [x for x in repo.viec_cua_luot(v.luot_id)
          if x.buoc == v.buoc and x.trang_thai in ("approved", "rejected") and not x.tu_dong]
    cuoi = max(da, key=lambda x: (x.quyet_luc is not None, x.quyet_luc, x.id)) if da else None
    nguoi = db.get(User, cuoi.nguoi_id) if cuoi else None
    return {
        "status": v.trang_thai,
        "action": cuoi.trang_thai if cuoi else None,
        "by": (nguoi.name or nguoi.username) if nguoi else None,
        "byMe": bool(cuoi and cuoi.nguoi_id == user.id),
        "at": iso(cuoi.quyet_luc) if cuoi and cuoi.quyet_luc else None,
    }


def mot_dong(db: Session, authz, user, *, viec: str | None = None, tin: str | None = None) -> dict | None:
    """Đúng một dòng Hộp thư, cho đường mở thẳng từ chuông, thông báo nổi hay đường dẫn: việc đã quyết hay
    nằm ở trang sau vẫn mở được. Chỉ việc và tin của chính người gọi."""
    bat = loai_dang_bat()
    ten, repo = bang_ten(bat), HopThuRepository(db)
    if viec:
        duyet = DuyetRepository(db)
        v = duyet.viec(int(viec)) if viec.isdigit() else None
        x = duyet.luot(v.luot_id) if v is not None and v.nguoi_id == user.id else None
        if x is None or x.loai not in bat:
            return None
        ban_ghi = {(x.loai, i): bg for i, bg in bat[x.loai].doc_nhieu(db, [x.ban_ghi_id]).items()}
        khoa = f"{bat[x.loai].ten_cua(x.so)} {x.so or ''}".strip()[:64]
        gio = utc(v.tao_luc if v.trang_thai == "pending" else v.quyet_luc or v.tao_luc)
        return {"at": iso(gio), "day": _ngay(gio)} | _dong_viec(
            v, x, bat, ban_ghi, repo.ten_nguoi({x.nguoi_gui_id}),
            [(i, c) for i, _ma, c in repo.tin_cua_cac_viec(user.id, [khoa])], bay_gio())
    nguon, _, ma = (tin or "").partition(":")
    n = (repo.tin_thay_duoc(user.id, int(ma), chuong.dieu_kien_cua(db, authz, user))
         if nguon == "moi" and ma.isdigit() else None)
    if n is None:
        return None
    tra_id = chuong._tra_id(db, [{"channel": n.channel, "source_code": n.source_code}])
    dich = LocDich(db, authz, user)(chuong._dich(n.channel, n.source_code, tra_id, n.event_type))
    gio = utc(n.created_at)
    d = SimpleNamespace(ma=n.id, cac_ma=str(n.id), so_lan=1, chua_doc=True)
    nguoi = repo.ten_nguoi({n.actor_user_id}) if n.actor_user_id else {}
    return {"at": iso(gio), "day": _ngay(gio)} | _dong_tin(
        "moi", d, title=chuong.cau_cua(n.channel, n.event_type, n.source_code),
        sub=nguoi.get(n.actor_user_id), channel=n.channel, event=n.event_type,
        target={"kenh": dich.kenh, "params": dich.params})


def chung_tu_cua_tin(db: Session, user, tin_id: int) -> dict | None:
    """Tin kết quả chỉ ghi "tên loại + mã"; lượt nó nói tới là lượt của chính người nhận, xong gần nhất trước
    lúc ghi tin và đúng loại kết quả của tin (gửi lại rồi có kết quả khác thì tin cũ vẫn chỉ đúng vòng cũ)."""
    repo = HopThuRepository(db)
    tin = repo.tin_cua_toi(user.id, tin_id)
    if tin is None or tin.event_type not in thong_bao.TIN_KET_QUA or not tin.source_code:
        return None
    han = utc(tin.created_at) + timedelta(seconds=5)
    luot = next((x for x in repo.luot_cua_tin(user.id, tin.source_code, bang_ten(loai_dang_bat()))
                 if utc(x.ket_thuc_luc) <= han
                 and tin.event_type in (thong_bao.KET_QUA, thong_bao.KET_QUA_THEO_LUOT.get(x.trang_thai))), None)
    return _chung_tu(db, user, luot) if luot else None


def chung_tu_luot_toi_gui(db: Session, user, chu: str) -> dict | None:
    """Dòng "Tôi đã gửi" ở Công việc: chứng từ của một lượt do chính mình gửi."""
    if not chu.isdigit():
        return None
    luot = HopThuRepository(db).luot_toi_gui(user.id, int(chu))
    return _chung_tu(db, user, luot) if luot else None


def _chung_tu(db: Session, user, luot) -> dict | None:
    loai = dang_ky.tim(luot.loai)
    if loai is None:
        return None
    obj = loai.doc_dong(db, luot.ban_ghi_id)
    duoc_xem = obj is not None and loai.xem_duoc(db, user, obj)
    tom = loai.tom_tat(db, obj, user) if duoc_xem else {}
    return {
        "type": loai.khoa, "typeTitle": loai.ten_cua(luot.so), "recordId": str(luot.ban_ghi_id), "runId": str(luot.id),
        "number": luot.so,
        "open": tom.get("open"), "facts": tom.get("facts") or [],
        "lines": [{"id": str(d["id"]), "ten": str(d.get("ten") or "")} for d in loai.dong(db, obj)]
                 if duoc_xem else [],
    }


def xem_truoc_duyet(db: Session, user, ids: list[str]) -> dict:
    """Việc nào KHÔNG duyệt nhanh được (một lượt không gửi kèm ý kiến hay ô điền) và vì sao, để nói trước khi
    bấm chứ không phải sau 5 giây. `warnings`: duyệt được, nhưng sẽ ghi một điều người bấm phải biết trước.
    `input` = vướng vì còn phải gõ (ý kiến, ô điền): màn mở hộp cho gõ. Không thì máy chủ sẽ từ chối, khóa nút."""
    with nap_truoc.chi_doc(db):
        return _xem_truoc(db, user, ids[:100])


def _xem_truoc(db: Session, user, ids: list[str]) -> dict:
    """Đọc theo lô: số câu SQL không được tăng theo số việc (`test_hop_thu_xem_truoc`)."""
    repo, bat = DuyetRepository(db), loai_dang_bat()
    cac = repo.cac_viec([int(c) for c in ids if c.isdigit()])
    giu = [(c, v) for c in ids if c.isdigit() and (v := cac.get(int(c))) is not None
           and v.nguoi_id == user.id and v.loai in bat and v.trang_thai == "pending"]
    repo.nap_luot(sorted({v.luot_id for _, v in giu}))
    dong = {}
    for khoa in {v.loai for _, v in giu}:
        dong[khoa] = bat[khoa].doc_dong_nhieu(db, sorted({v.ban_ghi_id for _, v in giu if v.loai == khoa}))
        bat[khoa].nap_truoc(db, list(dong[khoa].values()))

    vuong, canh_bao = [], []
    for chu, v in giu:
        loai, obj = bat[v.loai], dong[v.loai].get(v.ban_ghi_id)
        if obj is None:
            continue
        x = repo.luot(v.luot_id)
        b = x.anh_chup["levels"][v.buoc]
        ly_do, go_duoc = None, False
        da_nhap = x.anh_chup.get("nhap") or {}
        if v.kieu == "consult":
            ly_do = "Người ta hỏi ý kiến bạn: mở ra để trả lời."
        else:
            # Điều chặn hẳn đứng trước điều còn phải gõ: gõ xong vẫn bị từ chối thì đừng mời gõ.
            ly_do = canh_bao_truoc_duyet(repo, loai, db, obj, x, v, user)
            if not ly_do:
                try:
                    loai.kiem(db, obj, luc_duyet=True, nhap=dict(da_nhap))
                except LoiDuyet as e:
                    # Lỗi vì ô chưa điền thì để hộp điền lo.
                    if not any(i.get("required") for i in loai.o_nhap(db, obj)):
                        ly_do = e.message
            if not ly_do:
                o = [i["label"] for i in loai.o_nhap(db, obj)
                     if i.get("required") and da_nhap.get(i["key"], i.get("value")) in (None, "")]
                if o:
                    ly_do, go_duoc = "Phải điền " + ", ".join(o) + ".", True
                elif b["requireComment"]:
                    ly_do, go_duoc = "Bước này bắt ghi ý kiến.", True
        if ly_do:
            vuong.append({"taskId": chu, "number": x.so, "typeTitle": loai.ten_cua(x.so), "reason": ly_do,
                          "input": go_duoc})
        elif (nhac := getattr(loai, "canh_bao_duyet_nhanh", lambda *_: None)(db, obj, x.anh_chup.get("nhap") or {})):
            canh_bao.append({"taskId": chu, **nhac})
    return {"blocked": vuong, "warnings": canh_bao}
