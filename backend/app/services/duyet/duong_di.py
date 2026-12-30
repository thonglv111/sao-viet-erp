"""Đường đi của chứng từ, trước và sau khi gửi (theo `server/process/path.ts` của qt-mold).

Bước và người duyệt của bản xem trước lấy từ `may.lap_ke_hoach`, đúng hàm Gửi duyệt chạy, nên thấy sao đi vậy.
Trường tiền người xem không được thấy thì bỏ ở cả mốc, giá trị so, tên nhánh và giá trị đã đọc.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from sqlalchemy.orm import Session

from ...models.user import User
from ...repositories.duyet_repo import DuyetRepository
from ..phan_viec import xem as viec_sau_duyet
from . import dang_ky, luot_chay, may, so_do, thay_doi
from .che import che_duong, che_so_do, cot_ra, truong_ra
from .chung import bay_gio, iso, ma_so, xem_duoc
from .dang_ky import BanGhiDuyet, LoaiDuyet, LoiDuyet
from .nguon import ToChuc


def _khong_thay() -> LoiDuyet:
    return LoiDuyet("DOCUMENT_NOT_FOUND", "Không tìm thấy chứng từ.", 404)


def _truong_doc(do_: Mapping) -> list[str]:
    """Trường đầu phiếu mà đường đi phụ thuộc: đổi một trong số này thì màn hỏi lại đường."""
    ra: list[str] = []
    for n in do_["nodes"]:
        ra += [s["field"] for s in n.get("who", []) if s.get("kind") == "field"]
        if n["kind"] == "condition":
            if n["rule"]["kind"] == "ranges":
                ra.append(n["rule"]["field"])
            ra += [dk["field"] for b in n["branches"] for dk in b.get("when", [])]
    return list(dict.fromkeys(ra))


# --- Xem trước ---------------------------------------------------------------------------------------

def _qua_khi_lap_ho(buoc: list, nguoi_id: int) -> set[int]:
    """Các bước coi như đã duyệt khi người khai hộ có tên: bước đầu (`may._lap_ho`), và bước sau mà một mình họ
    quyết được vì đã duyệt ở bước trước."""
    qua: set[int] = set()
    for b in buoc:
        if b["status"] != "waiting" or nguoi_id not in b["members"]:
            continue
        truoc = so_do.to_tien(buoc, b["index"])
        if not all(t in qua or buoc[t]["status"] == "skipped" for t in truoc):
            continue
        mot_minh = ["approved" if u == nguoi_id else "none" for u in b["members"]]
        if not truoc & qua or may._ket_cua_nhom(b, mot_minh) == "passed":
            qua.add(b["index"])
    return qua


def _ban_ghi(db: Session, user: User, loai: LoaiDuyet, ban_ghi_id: str | None,
             gia_tri: Mapping, an: set[str], ho: int | None = None) -> tuple[int | None, BanGhiDuyet]:
    ten = {t.ten for t in loai.cac_truong()}
    go = {k: v for k, v in gia_tri.items() if k in ten and k not in an}
    if suy_ra := getattr(loai, "suy_ra", None):
        go.update({k: v for k, v in suy_ra(db, gia_tri).items() if k not in an})
    if ban_ghi_id is None:
        if ho is not None:
            lap = getattr(loai, "ban_ghi_ho", None)
            bg = lap(db, user, ho, go) if lap else None
            if bg is None:
                raise _khong_thay()
            return None, bg
        if not loai.lap_duoc(db, user):
            raise _khong_thay()
        return None, BanGhiDuyet(gia_tri=go, so=None, nguoi_lap_id=user.id, dung_ten_id=None,
                                 phong_id=user.department_id, doi_tac=None, so_tien=None)
    ma = ma_so(ban_ghi_id, "DOCUMENT_NOT_FOUND", _khong_thay().message)
    obj = loai.doc_dong(db, ma)
    if obj is None or ma not in xem_duoc(db, user, loai, [ma]):
        raise _khong_thay()
    bg = loai.doc(db, obj)
    return ma, replace(bg, gia_tri={**bg.gia_tri, **go})


def xem_truoc(db: Session, user: User, khoa: str, ban_ghi_id: str | None, gia_tri: Mapping,
              ho: int | None = None) -> dict:
    """"Gửi đi sẽ qua ai". Không ghi gì; chỗ Gửi duyệt sẽ từ chối thì liệt kê ở `problems`."""
    loai, repo = dang_ky.lay(khoa), DuyetRepository(db)
    an = loai.truong_an(db, user)
    ma, bg = _ban_ghi(db, user, loai, ban_ghi_id, gia_tri, an, ho)
    if ma is not None:
        an = loai.truong_an_cua(db, user, loai.doc_dong(db, ma))
    to_chuc = ToChuc(repo, bay_gio())
    phong = {i: (t, truong) for i, t, _c, truong in repo.cay_phong()}

    def nguoi(uid: int) -> dict:
        p = to_chuc.phong_cua(uid)
        return {"id": str(uid), "name": to_chuc.ten(uid),
                "unit": {"id": str(p), "title": phong[p][0], "head": phong[p][1] == uid} if p in phong else None}

    ra = {"submitter": nguoi(user.id), "approval": None, "blocked": False, "problems": [], "downstream": [],
          "fields": [], "fieldInfo": truong_ra(loai, an)}
    dang_chay = repo.luong_dang_chay(loai.khoa) if loai.dang_bat() else None
    if not dang_chay:
        return ra
    luong, ban = dang_chay
    chu = bg.dung_ten_id or user.id
    truoc = repo.luot_moi_nhat(loai.khoa, [ma]).get(ma) if ma is not None else None
    loi: list[dict] = []
    buoc, duong, dung = may.lap_ke_hoach(repo, to_chuc, loai, bg, chu, truoc, ban, bao=loi)
    nut = {n["id"]: n for n in dung.so_do["nodes"]}
    if ho is not None and ma is None:
        for i in _qua_khi_lap_ho(buoc, user.id):
            buoc[i] = {**buoc[i], "status": "skipped", "skipReason": "onBehalf"}

    def thanh_vien(uid: int) -> dict:
        u = to_chuc.uy_quyen_cua(loai.khoa, uid, chu)
        return {**nguoi(uid), "delegate": {**nguoi(u.den_nguoi_id), "until": iso(u.ket_thuc)} if u else None}

    buocs = []
    for b in buoc:
        sai = next((x for x in loi if x.get("level") == b["index"]), None)
        buocs.append({
            "index": b["index"], "node": b["node"], "title": nut[b["node"]]["title"], "after": b["after"],
            "status": "error" if sai else "skipped" if b["status"] == "skipped" else "waiting",
            "reason": b.get("skipReason"),
            "error": {"code": sai["code"], "message": sai["message"], "unit":
                      {"id": str(bg.phong_id), "title": phong[bg.phong_id][0]}
                      if bg.phong_id in phong and phong[bg.phong_id][1] is None else None} if sai else None,
            "groups": [{"mode": b["mode"], "quorum": b.get("quorum"),
                        "members": [thanh_vien(u) for u in b["members"]]}],
            "dueAfterHours": b["dueAfterHours"], "returnTo": b["returnTo"], "resubmit": b["resubmit"],
        })
    problems = [{"code": x["code"], "message": x["message"], "node": x.get("node")} for x in loi]
    return {**ra, "blocked": bool(problems), "problems": problems, "fields": _truong_doc(dung.so_do), "approval": {
        "flow": {"id": str(luong.id), "title": loai.ten, "version": dung.so_ban, "versionId": str(dung.id)},
        "target": "review" if any(b["status"] == "waiting" for b in buoc) else "approved",
        "steps": buocs,
        "graph": che_so_do(db, loai, dung.so_do, an, {i: t for i, (t, _h) in phong.items()}, to_chuc.ten,
                           che_duong(duong, an)),
        "route": che_duong(duong, an),
    }}


# --- Đường đã đi -------------------------------------------------------------------------------------

def duong_chung_tu(db: Session, user: User, khoa: str, chu: str) -> dict:
    """Mọi vòng kèm sơ đồ, lời nhắn, chỗ bị trả và phần đã sửa. Ai xem được tiến trình thì xem được đường đi."""
    vong = luot_chay.tien_trinh(db, user, khoa, chu)  # gác quyền ở đây, người ngoài nhận 404
    repo, loai = DuyetRepository(db), dang_ky.lay(khoa)
    an = loai.truong_an_cua(db, user, loai.doc_dong(db, int(chu)))
    theo_ma = {str(x.id): x for x in repo.cac_luot_cua(khoa, int(chu))}
    ban = repo.cac_ban([x.luong_ban_id for x in theo_ma.values() if x.luong_ban_id])
    ten_phong = {i: t for i, t, _c, _h in repo.cay_phong()}
    to_chuc = ToChuc(repo, bay_gio())
    rounds = []
    for r in vong:
        x = theo_ma[r["runId"]]
        tra = x.anh_chup.get("returned")
        b = ban.get(x.luong_ban_id)
        doi = thay_doi.che(x.anh_chup.get("changes"), an, loai.cot_tien_dong)
        rounds.append({
            **r,
            "message": x.anh_chup.get("message"),
            "returned": {"reason": tra["reason"], "lineIds": tra["lineIds"], "at": tra["at"],
                         "by": {"id": str(tra["byId"]), "name": to_chuc.ten(tra["byId"])}} if tra else None,
            "changes": doi,
            "graph": che_so_do(db, loai, b.so_do if b else None, an, ten_phong, to_chuc.ten,
                               che_duong(x.duong_di, an), (doi or {}).get("fields", [])),
            "route": che_duong(x.duong_di, an),
        })
    return {"rounds": rounds, **viec_sau_duyet.tren_duong(db, khoa, int(chu)),  # `work`, `pending`, `next`
            "fieldInfo": truong_ra(loai, an), "lineFieldInfo": cot_ra(loai, an)}
