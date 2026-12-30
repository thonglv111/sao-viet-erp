"""Màn Quy trình duyệt: luồng của từng loại chứng từ, trường rẽ nhánh, thử một phiếu, nhật ký.

Hình dạng trả về theo `frontend/src/api/duyet.ts`. Không hàm nào tự commit.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from datetime import date, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...models.duyet import DuyetLuong, DuyetLuongBan, DuyetNhatKyLuong
from ...models.user import User
from ...repositories.audit_repo import AuditLogRepository
from ...repositories.duyet_repo import DuyetRepository
from . import so_do, so_sanh
from .che import truong_ra
from .chung import GIO_VN, bay_gio, dong_con_tro, iso, loai_cua, loai_dang_bat, ma_so, utc, xem_duoc
from .dang_ky import BanGhiDuyet, LoaiDuyet, LoiDuyet, gia_tri_du
from .nguon import ToChuc

SO_DO_TRONG = {"schema": 2, "nodes": [{"id": "start", "kind": "start", "next": "end"}, {"id": "end", "kind": "end"}]}


def _buoc(do_: Mapping) -> list[dict]:
    return [n for n in do_["nodes"] if n["kind"] == "step"]


def _khong_co_ban() -> LoiDuyet:
    return LoiDuyet("VERSION_NOT_FOUND", "Không có bản này.", 404)


def _vai(repo: DuyetRepository, to_chuc: ToChuc) -> dict[str, dict]:
    """Mọi vai: tên, phòng của vai, người đang giữ. `emptyUnits`: phòng có vai cùng tên mà chưa ai giữ."""
    vai = {str(i): {"name": ten, "unit": phong, "people": to_chuc.giu_vai(str(i))} for i, ten, phong in repo.cac_vai()}
    for v in vai.values():
        v["people"] = [u for u in v["people"] if to_chuc.con_lam(u)]
    trong: dict[str, list[str]] = {}
    for v in vai.values():
        if not v["people"]:
            trong.setdefault(v["name"], []).append(v["unit"])
    for v in vai.values():
        v["total"] = len(v["people"])
        v["emptyUnits"] = sorted(trong.get(v["name"], [])) if v["total"] else []
    return vai


def _co_that(do_: Mapping, to_chuc: ToChuc, ma_phong) -> dict:
    """Phần sơ đồ nhắc tới mà không còn: người chỉ đích danh đã nghỉ hay bị khóa, đơn vị đang có."""
    nguoi = {u for n in do_["nodes"] for s in n.get("who", []) for u in s.get("userIds", [])}
    return {"goneUsers": {u for u in nguoi if not (u.isdigit() and to_chuc.con_lam(int(u)))},
            "units": {str(i) for i in ma_phong}}


def _ten_cho_bang(who: list[dict], loai: LoaiDuyet, to_chuc: ToChuc, vai: dict[str, dict],
                  ten_phong: dict[int, str]) -> dict:
    """Tên mà cột "Ai duyệt" cần, lấy từ những gì đã đọc theo lô cho cả bảng. Mã không có trong này là vai,
    người hay đơn vị không còn."""
    ma_vai = {str(s[k]) for s in who for k in ("role", "alsoRole") if s.get(k)}
    trung = Counter(v["name"] for v in vai.values())
    nguoi = {str(i) for s in who for i in s.get("userIds", [])}
    phong = {str(s["unitId"]) for s in who if s.get("unitId")}
    o = {s["field"] for s in who if s.get("field")}
    return {
        # Nhiều phòng đặt vai trùng tên thì kèm tên phòng, như trên thẻ bước.
        "roles": {i: {"name": f"{v['name']} ({v['unit']})" if trung[v["name"]] > 1 else v["name"], "total": v["total"]}
                  for i in sorted(ma_vai) if (v := vai.get(i))},
        "users": {i: to_chuc.ten(int(i)) for i in sorted(nguoi) if i.isdigit() and to_chuc.con_lam(int(i))},
        "units": {i: ten_phong[int(i)] for i in sorted(phong) if i.isdigit() and int(i) in ten_phong},
        "fields": [{"name": t.ten, "title": t.nhan} for t in loai.cac_truong() if t.ten in o] if o else [],
    }


def _tom_tat_luong(do_: Mapping, loai: LoaiDuyet) -> dict:
    theo_ma = {n["id"]: n for n in do_["nodes"]}
    re = next((n for n in do_["nodes"] if n["kind"] in ("condition", "parallel")), None)
    ra = {"kind": "none", "chain": [], "field": None, "fieldTitle": None, "branches": 0}
    if re:
        ra["kind"], ra["branches"] = "branched", len(re["branches"])
        truong = re.get("rule", {}).get("field")
        ra["field"] = truong
        ra["fieldTitle"] = next((t.nhan for t in loai.cac_truong() if t.ten == truong), None)
        return ra
    ma = theo_ma["start"]["next"]
    while theo_ma[ma]["kind"] == "step":
        ra["kind"] = "chain"
        ra["chain"].append({"title": theo_ma[ma]["title"], "who": theo_ma[ma].get("who", [])})
        ma = theo_ma[ma]["next"]
    return ra


TEN_PHAN_HE = {"ban_hang": "Bán hàng", "mua_hang": "Mua hàng", "nhan_su": "Nhân sự"}


def danh_sach_loai(db: Session) -> list[dict]:
    """Số câu đọc không đổi theo số loại: một câu lấy mọi luồng, tổ chức đọc một lần."""
    repo = DuyetRepository(db)
    luong = repo.cac_luong()
    to_chuc = ToChuc(repo, bay_gio())
    vai = _vai(repo, to_chuc) if luong else {}
    ten_phong = {i: t for i, t, _c, _h in repo.cay_phong()} if luong else {}
    ra = []
    for loai in sorted(loai_dang_bat().values(), key=lambda x: (x.phan_he, x.ten)):
        dong = {"type": loai.khoa, "title": loai.ten, "subsystem": TEN_PHAN_HE.get(loai.phan_he, loai.phan_he), "flow": None,
                "onEnd": {"short": loai.ket_tu_choi[0], "sentence": loai.ket_tu_choi[1]}}
        co, ban = luong.get(loai.khoa, (None, None))
        if ban is not None:
            loi = so_do.kiem_so_do(ban.so_do, loai.cac_truong(), vai, _co_that(ban.so_do, to_chuc, ten_phong))
            tom = _tom_tat_luong(ban.so_do, loai)
            tom["names"] = _ten_cho_bang([s for b in tom["chain"] for s in b["who"]], loai, to_chuc, vai, ten_phong)
            dong["flow"] = {
                "active": co.bat, "version": ban.so_ban, "steps": len(_buoc(ban.so_do)),
                "summary": tom,
                "issues": {"errors": sum(x["level"] == "error" for x in loi),
                           "warnings": sum(x["level"] == "warning" for x in loi)},
                "savedAt": iso(ban.luu_luc),
            }
        ra.append(dong)
    return ra


def _tham_chieu(do_: Mapping, loai: LoaiDuyet, to_chuc: ToChuc, ten_phong: dict[int, str]) -> dict:
    """Tên người và phòng mà sơ đồ nhắc tới, để màn hiện tên mà không cần quyền Phòng ban."""
    nguoi: set[str] = set()
    phong: set[str] = set()
    kieu = {t.ten: t.ref for t in loai.cac_truong()}

    def gia_tri(truong: str, v) -> None:
        dich = {"user": nguoi, "unit": phong}.get(kieu.get(truong))
        if dich is not None:
            dich.update(str(x) for x in (v if isinstance(v, list) else [v]) if x is not None)

    for n in do_["nodes"]:
        for s in n.get("who", []):
            nguoi.update(s.get("userIds", []))
            phong.update(str(s[k]) for k in ("unitId", "stopAt") if s.get(k))
        for b in n.get("branches", []):
            for dk in b.get("when", []):
                gia_tri(dk["field"], dk.get("value"))
    chi_dich = {u for n in do_["nodes"] for s in n.get("who", []) for u in s.get("userIds", [])}
    return {
        "goneUsers": sorted(_co_that(do_, to_chuc, ())["goneUsers"] & chi_dich),
        "users": {i: ten for i in sorted(nguoi) if i.isdigit() and (ten := to_chuc.ten(int(i)))},
        "units": {i: ten_phong[int(i)] for i in sorted(phong) if i.isdigit() and int(i) in ten_phong},
    }


def _refs(repo: DuyetRepository, do_: Mapping, loai: LoaiDuyet) -> dict:
    return _tham_chieu(do_, loai, ToChuc(repo, bay_gio()), {i: t for i, t, _c, _h in repo.cay_phong()})


def luong(db: Session, khoa: str) -> dict:
    loai, repo = loai_cua(khoa), DuyetRepository(db)
    co, ban = repo.cac_luong().get(khoa, (None, None))
    if ban is None:
        return {"flowId": None, "version": 0, "active": False, "graph": SO_DO_TRONG, "issues": [],
                "refs": {"users": {}, "units": {}, "goneUsers": []}}
    to_chuc = ToChuc(repo, bay_gio())
    vai = _vai(repo, to_chuc)
    co_that = _co_that(ban.so_do, to_chuc, (i for i, *_ in repo.cay_phong()))
    return {"flowId": str(co.id), "version": ban.so_ban, "active": co.bat, "graph": ban.so_do,
            "issues": so_do.kiem_so_do(ban.so_do, loai.cac_truong(), vai, co_that),
            "refs": _refs(repo, ban.so_do, loai)}


def _chuan_hoa(dinh_nghia, loai: LoaiDuyet) -> dict:
    try:
        return so_do.chuan_hoa(dinh_nghia, loai.cac_truong())
    except so_do.LoiSoDo as e:
        raise LoiDuyet("FLOW_INVALID", str(e), issues=[
            {"code": "shape", "level": "error", "message": str(e), "params": {"field": e.field}}]) from e


def _trung_luc() -> LoiDuyet:
    return LoiDuyet("FLOW_CONFLICT", "Người khác vừa lưu luồng này. Tải lại trang rồi sửa tiếp.", 409)


def luu_luong(db: Session, khoa: str, *, actor: User, dinh_nghia, bat: bool | None, phien_ban: int) -> dict:
    loai, repo = loai_cua(khoa), DuyetRepository(db)
    co = repo.khoa_luong(khoa)
    if (co.ban_hien_tai if co else 0) != phien_ban:
        raise _trung_luc()
    moi = None
    if dinh_nghia is not None:
        moi = _chuan_hoa(dinh_nghia, loai)
        to_chuc = ToChuc(repo, bay_gio())
        loi = so_do.kiem_so_do(moi, loai.cac_truong(), _vai(repo, to_chuc),
                               _co_that(moi, to_chuc, (i for i, *_ in repo.cay_phong())))
        if not so_do.luu_duoc(loi):
            raise LoiDuyet("FLOW_INVALID", "Luồng còn lỗi nên chưa lưu được.", issues=loi)
    nhat_ky = AuditLogRepository(db)
    luc = bay_gio()  # một lần lưu một mốc giờ: tab Nhật ký xếp theo giờ rồi mới theo loại dòng
    try:
        if co is None:
            co = repo.them(DuyetLuong(loai=khoa, bat=True if bat is None else bat, ban_hien_tai=0))
            moi = moi or SO_DO_TRONG
        elif bat is not None and bat != co.bat:
            co.bat = bat
            repo.them(DuyetNhatKyLuong(luong_id=co.id, viec="bat", gia_tri="1" if bat else "0", nguoi_id=actor.id,
                                     luc=luc))
            nhat_ky.create(actor_user_id=actor.id, action="duyet_luong_bat", target=f"duyet_luong:{co.id}",
                           detail=f"{loai.ten}: {'bật' if bat else 'tắt'} duyệt", commit=False)
        if moi is not None:
            co.ban_hien_tai += 1
            repo.them(DuyetLuongBan(luong_id=co.id, so_ban=co.ban_hien_tai, so_do=moi, nguoi_luu_id=actor.id,
                                   luu_luc=luc))
            nhat_ky.create(actor_user_id=actor.id, action="duyet_luong_sua", target=f"duyet_luong:{co.id}",
                           detail=f"{loai.ten}: bản {co.ban_hien_tai}", commit=False)
        db.flush()
    except IntegrityError as e:  # hai người cùng tạo luồng đầu tiên
        raise _trung_luc() from e
    return {"version": co.ban_hien_tai, "flowId": str(co.id)}


def truong(khoa: str) -> list[dict]:
    return truong_ra(loai_cua(khoa))


def lua_chon(db: Session, khoa: str, ten: str, tim: str, ids: str | None) -> list[dict]:
    t = next((t for t in loai_cua(khoa).cac_truong() if t.ten == ten and t.danh_muc), None)
    if t is None:
        raise LoiDuyet("FIELD_NOT_FOUND", "Trường này không chọn từ danh mục.", 404)
    ds = t.danh_muc(db, tim.strip(), [x for x in (ids or "").split(",") if x] or None)
    return [{"id": str(i), "name": nhan} for i, nhan in ds[:20]]


def nguoi_giu_vai(db: Session, khoa: str) -> dict:
    loai_cua(khoa)
    repo = DuyetRepository(db)
    to_chuc = ToChuc(repo, bay_gio())
    uy_quyen = {u.tu_nguoi_id: u for u in repo.uy_quyen_con_hieu_luc(to_chuc.luc)
                if u.cac_loai is None or khoa in u.cac_loai}

    def nguoi(uid: int) -> dict:
        ra = {"id": str(uid), "name": to_chuc.ten(uid)}
        if u := uy_quyen.get(uid):
            ra["delegate"] = {"id": str(u.den_nguoi_id), "name": to_chuc.ten(u.den_nguoi_id),
                              "until": iso(u.ket_thuc)}
        return ra

    return {i: {**v, "people": [nguoi(u) for u in v["people"]]} for i, v in _vai(repo, to_chuc).items()}


def tim_nguoi(db: Session, tim: str) -> list[dict]:
    return [{"id": str(i), "name": ten, "unit": phong}
            for i, ten, phong in DuyetRepository(db).tim_nguoi(tim.strip(), 20)]


def cac_phong(db: Session) -> list[dict]:
    """Mọi phòng theo thứ tự cây."""
    repo = DuyetRepository(db)
    to_chuc = ToChuc(repo, bay_gio())
    dong = repo.cay_phong()
    co = {i for i, _t, _c, _h in dong}
    con: dict[int | None, list] = {}
    for i, ten, cha, truong_ in dong:
        con.setdefault(cha if cha in co else None, []).append((i, ten, truong_))
    ra: list[dict] = []

    def di(cha: int | None, sau: int) -> None:
        for i, ten, truong_ in con.get(cha, []):
            ra.append({"id": str(i), "name": ten, "depth": sau,
                       "headName": to_chuc.ten(truong_) if truong_ else None})
            di(i, sau + 1)

    di(None, 0)
    return ra


def _cac_ban(repo: DuyetRepository, khoa: str) -> tuple[DuyetLuong | None, list[DuyetLuongBan]]:
    loai_cua(khoa)
    co = repo.cac_luong().get(khoa, (None, None))[0]
    return co, repo.lich_su_ban(co.id) if co else []


def phien_ban(db: Session, khoa: str) -> list[dict]:
    repo = DuyetRepository(db)
    _co, ds = _cac_ban(repo, khoa)
    to_chuc = ToChuc(repo, bay_gio())
    return [{"version": b.so_ban, "savedAt": iso(b.luu_luc), "savedByName": to_chuc.ten(b.nguoi_luu_id),
             "steps": len(_buoc(b.so_do))} for b in ds]


def mot_phien_ban(db: Session, khoa: str, so: int) -> dict:
    loai, repo = loai_cua(khoa), DuyetRepository(db)
    _co, ds = _cac_ban(repo, khoa)
    i = next((i for i, b in enumerate(ds) if b.so_ban == so), None)
    if i is None:
        raise _khong_co_ban()
    b = ds[i]
    return {"version": b.so_ban, "graph": b.so_do, "savedByName": ToChuc(repo, bay_gio()).ten(b.nguoi_luu_id),
            "savedAt": iso(b.luu_luc), "usedFrom": iso(b.luu_luc), "usedTo": iso(ds[i - 1].luu_luc) if i else None,
            "refs": _refs(repo, b.so_do, loai)}


#: `kinds` của nhật ký → loại dòng. SVN chưa ghi nhật ký tham số nên `parameters` không có dòng nào.
_LOAI_DONG = {"flow": "flowVersion", "active": "flowActive", "parameters": "parameters"}


def nhat_ky(db: Session, khoa: str, con_tro: str | None, limit: int, *, nguoi_id: str | None = None,
            tu: date | None = None, den: date | None = None, cac_loai: str | None = None) -> dict:
    """Lọc theo người làm, ngày giờ Việt Nam (tính cả hai đầu) và loại dòng, rồi mới cắt trang."""
    chon = [k for k in (cac_loai or "").split(",") if k]
    if any(k not in _LOAI_DONG for k in chon):
        raise LoiDuyet("INVALID_KINDS", "Loại dòng nhật ký không hợp lệ.", 400)
    repo = DuyetRepository(db)
    co, ds = _cac_ban(repo, khoa)
    to_chuc = ToChuc(repo, bay_gio())

    def nguoi(uid: int | None) -> dict | None:
        return None if uid is None else {"id": str(uid), "name": to_chuc.ten(uid)}

    # Cùng giờ (một lần lưu) thì bản mới đứng trên dòng bật, tắt.
    dong = [(b.luu_luc, 1, b.id, {
        "id": f"v{b.so_ban}", "kind": "flowVersion", "at": iso(b.luu_luc), "actor": nguoi(b.nguoi_luu_id),
        "version": b.so_ban, "current": b.so_ban == co.ban_hien_tai, "steps": len(_buoc(b.so_do)),
        **({"first": True} if b.so_ban == 1 else {}),
    }) for b in ds]
    dong += [(k.luc, 0, k.id, {
        "id": f"a{k.id}", "kind": "flowActive", "at": iso(k.luc), "actor": nguoi(k.nguoi_id),
        "active": k.gia_tri == "1",
    }) for k in (repo.nhat_ky(co.id) if co else [])]
    ra = [x[3] for x in sorted(dong, key=lambda x: (x[0], x[1], x[2]), reverse=True)]
    if chon:
        ra = [x for x in ra if x["kind"] in {_LOAI_DONG[k] for k in chon}]
    if nguoi_id:
        ra = [x for x in ra if x["actor"] and x["actor"]["id"] == nguoi_id]
    if tu or den:
        def ngay(x: dict) -> date:
            return utc(datetime.fromisoformat(x["at"])).astimezone(GIO_VN).date()

        ra = [x for x in ra if (not tu or ngay(x) >= tu) and (not den or ngay(x) <= den)]
    bat_dau = next((i + 1 for i, x in enumerate(ra) if x["id"] == con_tro), 0)
    limit = max(1, min(limit, 100))
    trang = ra[bat_dau:bat_dau + limit]
    # Chỉ so các bản có trên trang, mỗi dòng kể tối đa ba thay đổi, còn lại đếm ở `more`.
    theo_so = {b.so_ban: b.so_do for b in ds}
    for x in trang:
        so = x.get("version")
        if so and so - 1 in theo_so:
            doi = so_sanh.so_sanh(theo_so[so - 1], theo_so[so])
            x["changes"], x["more"] = doi[:3], max(len(doi) - 3, 0)
    return {"data": trang, "meta": {"nextCursor": trang[-1]["id"] if bat_dau + limit < len(ra) else None}}


def phieu_mau(db: Session, khoa: str, user: User, limit: int) -> list[dict]:
    loai = loai_cua(khoa)
    an = loai.truong_an(db, user)
    # Lấy dư rồi mới lọc theo quyền xem, để người xem được ít loại chứng từ vẫn có đủ phiếu mẫu.
    mau = loai.mau_thu(db, 50)
    duoc = xem_duoc(db, user, loai, [int(m["id"]) for m in mau])
    chon = [m for m in mau if int(m["id"]) in duoc][:max(1, min(limit, 20))]
    return [_kem_gia_tri(db, loai, user, m, an) for m in chon]


def _kem_gia_tri(db: Session, loai, user: User, mau: dict, an: set[str]) -> dict:
    """Loại có giá trị tính nặng thì `mau_thu` để trống, chỉ đọc cho đúng những dòng được trả."""
    if "values" not in mau:
        obj = loai.doc_dong(db, int(mau["id"]))
        an = loai.truong_an_cua(db, user, obj)
        mau = {**mau, "values": loai.doc(db, obj).gia_tri}
    return {**mau, "values": {k: v for k, v in mau["values"].items() if k not in an}}


def trang_thai(khoa: str) -> dict:
    return loai_cua(khoa).trang_thai()


def goi_y(db: Session, khoa: str) -> list[dict]:
    loai, repo = loai_cua(khoa), DuyetRepository(db)
    ra: list[dict] = [{"id": "one"}, {"id": "two"}]
    so = [t for t in loai.cac_truong() if t.kieu in ("decimal", "integer")]
    if so:
        t = next((t for t in so if t.ten == loai.truong_tien), so[0])
        ra.append({"id": "ranges", "field": t.ten, "bound": 20_000_000 if t.tien else 10})
    bat = loai_dang_bat()
    co = [{"type": k, "title": bat[k].ten} for k, (_l, ban) in repo.cac_luong().items()
          if k != khoa and k in bat and ban is not None and _buoc(ban.so_do)]
    if co:
        ra.append({"id": "copy", "types": co})
    return ra


def _quay_lai(duong: dict, buoc: list[dict], tai: str) -> dict | None:
    """Từ chối ở bước `tai` thì về đâu và những bước nào chạy lại."""
    at = next((i for i, b in enumerate(buoc) if b["node"] == tai), None)
    if at is None:
        return None
    nut = duong["steps"][at]["node"]
    muc = [{"index": b["index"], "status": "skipped" if b["status"] == "skipped" else "passed", "after": b["after"]}
           for b in buoc]

    def con_chay(ds) -> list[str]:
        return [buoc[i]["node"] for i in sorted(ds) if buoc[i]["status"] != "skipped"]

    kieu, dich, tu = nut["returnTo"], nut["returnTo"], []
    if kieu not in ("end", "choose"):
        chon = duong["steps"][at].get("returnIndex")
        if kieu == "step" and chon is not None:
            tu = [chon] if muc[chon]["status"] == "passed" else so_do.gan_nhat_da_qua(muc, chon)
        elif kieu == "previous":
            tu = so_do.gan_nhat_da_qua(muc, at)
        dich = buoc[tu[0]]["node"] if tu else "submitter"
    if tu:
        lai = con_chay(so_do.hau_due(muc, tu))
    elif dich == "submitter":
        lai = con_chay(range(len(buoc)) if nut["resubmit"] == "restart" else so_do.hau_due(muc, [at]))
    else:
        lai = []
    ra = {"target": dich, "resubmit": nut["resubmit"], "reset": lai}
    if dich == "choose":
        ra["candidates"] = con_chay(so_do.to_tien(muc, at))
    return ra


def thu(db: Session, khoa: str, user: User, *, dinh_nghia, gia_tri: dict, ban_ghi_id: str | None,
        tu_choi_o: str | None) -> dict:
    """"Thử với một phiếu": đường đi và người duyệt, không ghi gì."""
    loai, repo = loai_cua(khoa), DuyetRepository(db)
    if dinh_nghia is not None:
        do_ = _chuan_hoa(dinh_nghia, loai)
    else:
        ban = repo.cac_luong().get(khoa, (None, None))[1]
        do_ = ban.so_do if ban else SO_DO_TRONG
    bg = obj = None
    if ban_ghi_id:
        ma = ma_so(ban_ghi_id, "DOCUMENT_NOT_FOUND", "Không tìm thấy chứng từ.")
        obj = loai.doc_dong(db, ma) if ma in xem_duoc(db, user, loai, [ma]) else None
        bg = None if obj is None else loai.doc(db, obj)
        if bg is None:
            raise LoiDuyet("DOCUMENT_NOT_FOUND", "Không tìm thấy chứng từ.", 404)
    nhap = {**(bg.gia_tri if bg else {}), **gia_tri}
    # Đơn vị gốc: trường đơn vị người gọi nhập thử, không thì của chứng từ, không thì của chính mình.
    phong = next((nhap[t.ten] for t in loai.cac_truong() if t.ref == "unit" and gia_tri.get(t.ten)), None)
    phong = int(phong) if str(phong or "").isdigit() else (bg.phong_id if bg else user.department_id)
    chu = (bg.dung_ten_id or bg.nguoi_lap_id) if bg else user.id
    bg = BanGhiDuyet(gia_tri=nhap, so=bg.so if bg else None, nguoi_lap_id=chu, dung_ten_id=None,
                     phong_id=phong, doi_tac=None, so_tien=None)
    bg = gia_tri_du(bg, chu)
    nhap = bg.gia_tri
    to_chuc = ToChuc(repo, bay_gio())
    duong = so_do.duong_di(do_, nhap, to_chuc.trong_phong)

    def nguoi(uid: int) -> dict:
        return {"id": str(uid), "name": to_chuc.ten(uid)}

    buoc, members = [], []
    for i, e in enumerate(duong["steps"]):
        nut = e["node"]
        ds = to_chuc.nguoi_cua_buoc(nut, bg, chu)
        trang = "waiting" if ds else ("error" if nut["whenEmpty"] == "error" else "skipped")
        buoc.append({"index": i, "node": nut["id"], "title": nut["title"], "after": list(e["after"]),
                     "status": trang, **({} if ds else {"reason": "empty"})})
        cac = []
        for u in ds:
            nhan = to_chuc.nguoi_nhan_uy_quyen(khoa, u, chu)
            cac.append({**nguoi(u), **({"delegate": nguoi(nhan)} if nhan else {})})
        members.append(cac)
    an = loai.truong_an(db, user) if obj is None else loai.truong_an_cua(db, user, obj)
    duong_ve = duong["route"]
    refused = duong.get("refused")
    return {
        "submitter": nguoi(chu),
        "route": {**duong_ve, "values": {k: v for k, v in duong_ve["values"].items() if k not in an}},
        "refused": {"node": refused["node"], "message": refused.get("message") or
                    "Quy trình không cho gửi chứng từ này."} if refused else None,
        "steps": [{**b, "members": m} for b, m in zip(buoc, members)],
        "rejected": _quay_lai(duong, buoc, tu_choi_o) if tu_choi_o else None,
    }
