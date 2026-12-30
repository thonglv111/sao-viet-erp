"""Máy chạy luồng duyệt: chụp đường đi lúc gửi, tạo việc, đếm quyết định và đẩy lượt duyệt đi tiếp.

Theo qt-mold `server/approval/{service,state}.ts`. Không hàm nào tự commit: người gọi commit, lỗi thì rollback.
Thứ tự khóa luôn là dòng chứng từ rồi tới dòng lượt duyệt.
"""
from __future__ import annotations

import copy
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy.orm import Session

from ..nhat_ky_thao_tac import ghi_thao_tac
from ...models.duyet import DuyetLuot, DuyetViec
from ...models.user import User
from ...phan_he import DUYET_DON_MUA, phan_he_tat
from ...repositories.duyet_repo import VIEC_MO, DuyetRepository
from . import dang_ky, so_do, thong_bao, thay_doi
from .dang_ky import BanGhiDuyet, LoaiDuyet, LoiDuyet
from .nguon import ToChuc

#: Việc làm một người được tính trong nhóm; hỏi ý kiến và người thêm sau treo vào một trong các việc này.
THANH_VIEN = ("original", "with", "transfer", "escalate")
_LO_QUET = 500
logger = logging.getLogger(__name__)


def _bay_gio() -> datetime:
    return datetime.now(timezone.utc)


# --- Đếm quyết định ----------------------------------------------------------------------------------

def _quyet_cua(nguoi: int, viec: list[DuyetViec]) -> str:
    """Việc của một người, cùng những người được thêm sau họ, đi tới đâu."""
    rieng = [v for v in viec if v.nguoi_id == nguoi and v.kieu in THANH_VIEN and v.trang_thai != "transferred"]
    if not rieng:
        return "none"
    hien = rieng[-1]
    while hien.trang_thai == "approved" and hien.id is not None:
        sau = [v for v in viec if v.cha_id == hien.id and v.kieu == "after"
               and v.trang_thai not in ("notNeeded", "cancelled", "transferred")]
        if not sau:
            break
        hien = sau[-1]
    if hien.trang_thai in ("approved", "rejected"):
        return hien.trang_thai
    return "none" if hien.trang_thai in ("notNeeded", "cancelled") else "pending"


def _ket_cua_nhom(buoc: dict, quyet: list[str]) -> str:
    tong, dong_y, tu_choi = len(quyet), quyet.count("approved"), quyet.count("rejected")
    if buoc["mode"] == "one":  # ai quyết trước thì theo người đó, duyệt hay từ chối
        if dong_y:
            return "passed"
        return "rejected" if tu_choi else "open"
    if buoc["mode"] == "quorum":
        can = min(buoc.get("quorum") or 1, tong)
        if dong_y >= can:
            return "passed"
        return "rejected" if tu_choi > tong - can else "open"
    if tu_choi:
        return "rejected"
    return "passed" if dong_y == tong else "open"


# --- Một lượt đang xử lý -----------------------------------------------------------------------------

class _Chay:
    def __init__(self, db: Session, loai: LoaiDuyet, luot: DuyetLuot, obj, to_chuc: ToChuc,
                 viec: list[DuyetViec], nguoi: User | None = None) -> None:
        self.db, self.loai, self.luot, self.obj, self.to_chuc = db, loai, luot, obj, to_chuc
        self.anh = copy.deepcopy(luot.anh_chup)
        self.viec = viec
        self.luc = to_chuc.luc
        self.nguoi = nguoi
        self.y_kien: str | None = None
        self.chuyen: str | None = None  # duyet, tu_choi, tra_ve
        self.gom = False  # lúc gửi: việc mới gom lại chèn một lần
        self.moi: list[DuyetViec] = []  # việc vừa tới tay người, để báo

    @property
    def buoc(self) -> list[dict]:
        return self.anh["levels"]

    @property
    def chu(self) -> int:
        return self.anh["chu"]


def _viec_o(c: _Chay, b: dict) -> list[DuyetViec]:
    return [v for v in c.viec if v.buoc == b["index"] and v.lan == b["pass"]]


def _doi_trang_thai(c: _Chay, cac_viec: list[DuyetViec], trang_thai: str) -> None:
    for v in cac_viec:
        v.trang_thai, v.quyet_luc = trang_thai, c.luc


def _dong_viec(c: _Chay, trang_thai: str, b: dict | None = None) -> None:
    ds = c.viec if b is None else _viec_o(c, b)
    _doi_trang_thai(c, [v for v in ds if v.trang_thai in VIEC_MO], trang_thai)


def _mo_buoc(b: dict) -> None:
    b["status"], b["approved"] = "active", []
    b["pass"] += 1


def _thay_thanh_vien(b: dict, cu: int, moi: int) -> None:
    if cu not in b["members"]:
        return
    vi_tri = b["members"].index(cu)
    if moi in b["members"]:
        del b["members"][vi_tri]
    else:
        b["members"][vi_tri] = moi


def _utc(luc: datetime) -> datetime:
    return luc if luc.tzinfo else luc.replace(tzinfo=timezone.utc)  # SQLite bỏ múi giờ


def _han(c: _Chay, gio: int | None) -> datetime | None:
    return None if gio is None else c.luc + timedelta(hours=gio)


def _da_duyet_truoc(c: _Chay, b: dict) -> set[int]:
    """Chỉ bước đứng trước trên chính đường của nó: hai nhánh song song là hai ý kiến riêng."""
    truoc = so_do.to_tien(c.buoc, b["index"])
    return {u for x in c.buoc if x["index"] in truoc and x["status"] in so_do.DA_QUA for u in x["approved"]}


def _them_viec(c: _Chay, b: dict, nguoi_id: int, kieu: str, trang_thai: str = "pending", **them) -> DuyetViec:
    cho = trang_thai == "pending"
    v = DuyetViec(
        luot_id=c.luot.id, loai=c.luot.loai, ban_ghi_id=c.luot.ban_ghi_id, buoc=b["index"], lan=b["pass"],
        nguoi_id=nguoi_id, kieu=kieu, trang_thai=trang_thai, tao_luc=c.luc,
        quyet_luc=c.luc if trang_thai == "approved" else None,
        han_luc=_han(c, b["dueAfterHours"]) if cho else None,
        nhac_luc=_han(c, b["remindAfterHours"]) if cho else None, **them)
    if not c.gom:
        c.db.add(v)
    c.viec.append(v)
    if cho:
        c.moi.append(v)
    return v


def _tao_viec(c: _Chay, b: dict, nguoi_ids: list[int], kieu: str, *, da_co: list[DuyetViec],
              cha_id: int | None = None, nguoi_them_id: int | None = None, xep_hang: bool = False,
              uy_quyen_tu_id: int | None = None) -> list[DuyetViec]:
    """Tạo việc ở một bước: áp ủy quyền, người đã duyệt ở bước trước thì tự qua."""
    thanh_vien = kieu in THANH_VIEN
    giu = {v.nguoi_id for v in da_co if v.kieu in THANH_VIEN and v.trang_thai != "transferred"}
    truoc = _da_duyet_truoc(c, b)
    ra = []
    for nguoi_id in nguoi_ids:
        tu = uy_quyen_tu_id
        nhan = None if tu else c.to_chuc.nguoi_nhan_uy_quyen(c.luot.loai, nguoi_id, c.chu)
        if nhan:
            tu = nguoi_id
            if thanh_vien:
                _thay_thanh_vien(b, nguoi_id, nhan)
            nguoi_id = nhan
        if thanh_vien:
            if nguoi_id in giu:
                continue
            giu.add(nguoi_id)
        tu_qua = thanh_vien and nguoi_id in truoc
        ra.append(_them_viec(
            c, b, nguoi_id, kieu,
            "approved" if tu_qua else ("queued" if xep_hang else "pending"),
            tu_dong="previousLevel" if tu_qua else None,
            cha_id=cha_id, nguoi_them_id=nguoi_them_id, uy_quyen_tu_id=tu))
    return ra


def _xet_buoc(c: _Chay, b: dict) -> str:
    """Một bước đã qua, đã hỏng hay còn chờ; tạo việc còn thiếu và dẹp việc không cần nữa."""
    for _ in range(100):
        viec = _viec_o(c, b)
        ket = _ket_cua_nhom(b, [_quyet_cua(u, viec) for u in b["members"]])
        if ket != "open":
            return ket
        can = b["members"]
        if b["mode"] == "sequential":
            can = [next(u for u in b["members"] if _quyet_cua(u, viec) != "approved")]
        moi = _tao_viec(c, b, [u for u in can if _quyet_cua(u, viec) == "none"], "original", da_co=viec)
        thua = [v for v in viec if v.trang_thai in VIEC_MO and v.kieu in THANH_VIEN and v.nguoi_id not in b["members"]]
        ma_thua = {v.id for v in thua if v.id is not None}
        con = [v for v in viec if v.cha_id in ma_thua and v.trang_thai in VIEC_MO]
        _doi_trang_thai(c, thua + con, "notNeeded")
        if not any(v.tu_dong for v in moi):
            return "open"
    return "open"


def _tien(c: _Chay, quyet_buoc: int | None = None, tra_ve: int | None = None) -> None:
    """Đẩy lượt duyệt đi tiếp từ chỗ các việc đang đứng."""
    if not c.buoc:
        _ket_thuc(c, "approved", "duyet")
        return
    for _ in range(500):
        if c.luot.trang_thai != "running":
            return
        doi = False
        for b in [x for x in c.buoc if x["status"] == "active"]:
            if b["status"] != "active":
                continue
            ket = _xet_buoc(c, b)
            if ket == "open":
                continue
            doi = True
            if ket == "passed":
                b["status"] = "passed"
                b["approved"] = list(dict.fromkeys(
                    v.nguoi_id for v in _viec_o(c, b) if v.trang_thai == "approved" and v.kieu != "consult"))
                _dong_viec(c, "notNeeded", b)
                continue
            _buoc_tu_choi(c, b, tra_ve if quyet_buoc == b["index"] else None)
            if c.luot.trang_thai != "running":
                return
            break
        for b in c.buoc:
            if b["status"] == "waiting" and so_do.san_sang(c.buoc, b["index"]):
                _mo_buoc(b)
                doi = True
        if not doi:
            break
    if c.luot.trang_thai == "running" and not any(b["status"] in ("active", "waiting") for b in c.buoc):
        _ket_thuc(c, "approved", "duyet")


def _ket_thuc(c: _Chay, trang_thai: str, chuyen: str) -> None:
    c.luot.trang_thai, c.luot.ket_thuc_luc, c.chuyen = trang_thai, c.luc, chuyen


def _buoc_tu_choi(c: _Chay, b: dict, chon: int | None) -> None:
    b["status"] = "rejected"

    def dung_lai() -> None:
        for x in c.buoc:
            if x["status"] == "active":
                x["status"] = "waiting"

    kieu = b["returnTo"]
    if kieu == "end":
        _dong_viec(c, "cancelled")
        dung_lai()
        _ket_thuc(c, "rejected", "tu_choi")
        return

    dich: list[int] = []
    if kieu == "previous":
        dich = so_do.gan_nhat_da_qua(c.buoc, b["index"])
    elif kieu == "step" and b.get("returnStep") is not None:
        muon = c.buoc[b["returnStep"]]
        dich = [muon["index"]] if muon["status"] in so_do.DA_QUA else so_do.gan_nhat_da_qua(c.buoc, muon["index"])
    elif kieu == "choose" and chon is not None:
        dich = [chon]
    if not dich:
        _dong_viec(c, "notNeeded")
        dung_lai()
        c.luot.buoc_tra_ve = b["index"]
        _ket_thuc(c, "returned", "tra_ve")
        return
    for i in sorted(so_do.hau_due(c.buoc, dich)):
        x = c.buoc[i]
        if x["status"] == "skipped":
            continue
        if x["status"] == "active" or x is b:
            _dong_viec(c, "notNeeded", x)
        x["status"], x["approved"] = "waiting", []


def _luu(c: _Chay) -> None:
    """Ghi lại lượt duyệt và cho loại chứng từ biết kết quả."""
    cho = [b["index"] for b in c.buoc if b["status"] == "active"] if c.luot.trang_thai == "running" else []
    c.luot.anh_chup = copy.deepcopy(c.anh)
    c.luot.buoc = cho[0] if cho else None
    c.luot.buoc_dang_cho = cho or None
    if not c.chuyen:
        return
    ham = {"duyet": c.loai.khi_duyet, "tu_choi": c.loai.khi_tu_choi, "tra_ve": c.loai.khi_tra_ve}[c.chuyen]
    ham(c.db, c.obj, nguoi=c.nguoi, y_kien=c.y_kien, nhap=dict(c.anh.get("nhap") or {}))


def _tin_cua(c: _Chay) -> list[dict]:
    """Tin chuông của một thao tác: người vừa có việc, và người gửi khi lượt có kết quả."""
    ma, nguoi_gui = thong_bao.ma_tin(c.loai, c.luot.so), c.luot.nguoi_gui_id
    ds = [thong_bao.tin(thong_bao.VIEC_MOI, v.nguoi_id, nguoi_gui, ma) for v in c.moi if v.trang_thai == "pending"]
    nguoi_quyet = c.nguoi.id if c.nguoi else None
    # Vừa gửi đã xong, hay chính người gửi bấm quyết, thì họ đang nhìn kết quả rồi.
    if c.chuyen and not c.gom and nguoi_quyet != nguoi_gui:
        ds.append(thong_bao.tin(thong_bao.KET_QUA, nguoi_gui, nguoi_quyet, ma))
    # Lập hộ: người đứng tên cũng cần biết kết quả, kể cả khi phiếu được duyệt ngay lúc gửi. Mã âm là
    # người không có tài khoản.
    chu = c.chu if c.loai.bao_dung_ten else 0
    ket = thong_bao.KET_QUA_THEO_LUOT.get(c.luot.trang_thai)
    if c.chuyen and ket and chu > 0 and chu not in (nguoi_gui, nguoi_quyet):
        ds.append(thong_bao.tin(ket, chu, nguoi_quyet, ma))
    return ds


def _lien_quan(c: _Chay) -> set[int]:
    return {v.nguoi_id for v in c.viec} | {c.luot.nguoi_gui_id}


# --- Gửi duyệt ---------------------------------------------------------------------------------------

def _buoc_cua_luot(nut: dict, index: int, after: list[int], thanh_vien: list[int], tra_ve: int | None) -> dict:
    return {
        "index": index, "node": nut["id"], "after": list(after), "title": nut["title"],
        "status": "waiting" if thanh_vien else "skipped", **({} if thanh_vien else {"skipReason": "empty"}),
        "pass": 0, "approved": [], "mode": nut["decide"], "quorum": nut.get("quorum"), "members": thanh_vien,
        "returnTo": nut["returnTo"], **({} if tra_ve is None else {"returnStep": tra_ve}),
        "resubmit": nut["resubmit"], "allowAdd": nut["allowAdd"], "allowTransfer": nut["allowTransfer"],
        "remindAfterHours": nut["remindAfterHours"], "dueAfterHours": nut["dueAfterHours"],
        "onOverdue": nut["onOverdue"], "requireComment": bool(nut.get("requireComment")),
    }


def _vuong(bao: list | None, code: str, cau: str, **o_dau) -> None:
    """Gửi thật thì ném; xem trước thì ghi lại để liệt kê."""
    if bao is None:
        raise LoiDuyet(code, cau)
    bao.append({"code": code, "message": cau, **o_dau})


def _cau_khong_nguoi(ten_loai: str, nguon: list[dict]) -> str:
    """Chỗ phải sửa khi không ai duyệt được: luồng của loại đơn, và trưởng đơn vị nếu bước dựa vào đó."""
    cau = f"Quản trị khai người duyệt ở Quy trình duyệt, loại “{ten_loai}”"
    if any(n["kind"] in ("head", "headChain") for n in nguon):
        cau += ", hoặc khai trưởng đơn vị ở màn Phòng ban"
    return cau + "."


def _lap_duong(to_chuc: ToChuc, ban_ghi: BanGhiDuyet, chu: int, luong: dict, truoc: DuyetLuot | None,
               tiep_tu: int | None, bao: list | None, ten_loai: str) -> tuple[list[dict], dict]:
    """Đường của một chứng từ và người duyệt từng bước. `tiep_tu`: giữ các bước đã qua của vòng trước."""
    ban_ghi = dang_ky.gia_tri_du(ban_ghi, chu)
    duong = so_do.duong_di(luong, ban_ghi.gia_tri, to_chuc.trong_phong)
    tu_choi = duong.get("refused")
    if tu_choi:
        _vuong(bao, "APPROVAL_REFUSED", tu_choi.get("message") or "Quy trình không cho gửi chứng từ này.",
               node=tu_choi["node"])
    giu: dict[int, dict] = {}
    lam_lai = None
    if tiep_tu is not None:
        cu = truoc.anh_chup["levels"]
        ma_tra = cu[tiep_tu]["node"]
        vi_tri = next((i for i, e in enumerate(duong["steps"]) if e["node"]["id"] == ma_tra), None)
        if vi_tri is None:
            lam_lai = "pathChanged"
        else:
            sau = so_do.hau_due([{"index": i, "after": e["after"]} for i, e in enumerate(duong["steps"])], [vi_tri])
            theo_nut = {b["node"]: b for b in cu}
            for i, e in enumerate(duong["steps"]):
                b = theo_nut.get(e["node"]["id"])
                if i not in sau and b and b["status"] in (*so_do.DA_QUA, "skipped"):
                    giu[i] = b
    buoc: list[dict] = []
    for i, e in enumerate(duong["steps"]):
        nut, tra_ve = e["node"], e.get("returnIndex")
        if i in giu:
            b = {**copy.deepcopy(giu[i]), "index": i, "after": list(e["after"])}
            b["status"] = "skipped" if b["status"] == "skipped" else "carried"
            if tra_ve is not None:
                b["returnStep"] = tra_ve
            buoc.append(b)
            continue
        thanh_vien = to_chuc.nguoi_cua_buoc(nut, ban_ghi, chu)
        if not thanh_vien and nut["whenEmpty"] == "error":
            _vuong(bao, "APPROVERS_NOT_FOUND", f"Bước “{nut['title']}” không tìm được người duyệt. "
                   + _cau_khong_nguoi(ten_loai, nut["who"]), level=i, node=nut["id"])
        buoc.append(_buoc_cua_luot(nut, i, e["after"], thanh_vien, tra_ve))
    for nhom in duong["parallels"]:
        trong = buoc[nhom["from"]:nhom["to"]]
        if trong and nhom["whenAllEmpty"] == "error" and all(b.get("skipReason") == "empty" for b in trong):
            _vuong(bao, "APPROVERS_NOT_FOUND", "Không nhánh song song nào tìm được người duyệt. "
                   + _cau_khong_nguoi(ten_loai, [n for e in duong["steps"][nhom["from"]:nhom["to"]] for n in e["node"]["who"]]),
                   node=nhom.get("node"))
    return buoc, {**duong["route"], **({"restartReason": lam_lai} if lam_lai else {})}


def _tiep_tu(x: DuyetLuot | None) -> int | None:
    """Bước gửi lại thì đi tiếp từ đó, khi bước đã trả chọn "duyệt tiếp"."""
    if not x or x.trang_thai != "returned" or x.buoc_tra_ve is None:
        return None
    return x.buoc_tra_ve if x.anh_chup["levels"][x.buoc_tra_ve]["resubmit"] == "resume" else None


def lap_ke_hoach(repo: DuyetRepository, to_chuc: ToChuc, loai: LoaiDuyet, ban_ghi: BanGhiDuyet, chu: int,
                 truoc: DuyetLuot | None, ban, *, ban_cu: dict | None = None,
                 bao: list | None = None) -> tuple[list[dict], dict, object]:
    """Các bước, đường đã đi và bản luồng dùng. Gửi duyệt và xem trước cùng gọi hàm này.

    Vòng "duyệt tiếp" giữ bản luồng của vòng trước. `bao` là danh sách thì chỗ vướng được ghi vào đó.
    """
    tu = _tiep_tu(truoc)
    dung = None
    if tu is not None and truoc.luong_ban_id:
        dung = (ban_cu if ban_cu is not None else repo.cac_ban([truoc.luong_ban_id])).get(truoc.luong_ban_id)
    if dung is None:
        tu, dung = None, ban
    buoc, duong = _lap_duong(to_chuc, ban_ghi, chu, dung.so_do, truoc, tu, bao, loai.ten)
    return buoc, duong, dung


def _anh_chup_dong(db: Session, loai: LoaiDuyet, obj, ban_ghi: BanGhiDuyet) -> dict:
    return {"header": so_do.gia_tri_json(ban_ghi.gia_tri),
            "lines": [so_do.gia_tri_json(d) for d in loai.dong(db, obj)]}


def _lap_ho(c: _Chay, actor_id: int) -> None:
    """Người lập hộ có tên ở bước đầu thì bước đó coi như đã duyệt; bước sau vẫn chờ."""
    dau = [b for b in c.buoc if b["status"] == "waiting" and so_do.san_sang(c.buoc, b["index"])]
    for b in dau:
        if actor_id in b["members"]:
            _mo_buoc(b)
            _them_viec(c, b, actor_id, "original", "approved", tu_dong="onBehalf")
            b["status"], b["approved"] = "passed", [actor_id]
            c.nguoi = c.db.get(User, actor_id)


def _gui(db: Session, loai: LoaiDuyet, objs: dict, ban_ghi: dict[int, BanGhiDuyet], *, actor: User,
         tu_qua_buoc_dau: bool, loi_nhan: str | None, ton_dong: bool = False,
         bao_tin: bool = True) -> dict[int, DuyetLuot | None]:
    """`ton_dong`: chứng từ đã chờ duyệt từ trước, chỉ mở lượt (không kiểm, không đổi trạng thái).
    `bao_tin`: tắt thì không chuông (mở bù lúc khởi động)."""
    repo = DuyetRepository(db)
    ids = list(objs)
    truoc = repo.luot_moi_nhat(loai.khoa, ids)
    if any(x.trang_thai == "running" for x in truoc.values()):
        raise LoiDuyet("DANG_CHO_DUYET", "Chứng từ đang chờ duyệt.", 409)
    dang_chay = repo.luong_dang_chay(loai.khoa)
    if not ton_dong:
        for i in ids:
            loai.kiem(db, objs[i], luc_duyet=False, nhap={})
        for i in ids:
            loai.khi_gui(db, objs[i], nguoi=actor)
    if not dang_chay:
        for i in ids:
            loai.khi_duyet(db, objs[i], nguoi=None, y_kien=None, nhap={})
        db.flush()
        loai.sau_quyet(db)
        return dict.fromkeys(ids)
    luong, ban = dang_chay
    to_chuc = ToChuc(repo, _bay_gio())
    ban_cu = repo.cac_ban([x.luong_ban_id for x in truoc.values() if _tiep_tu(x) is not None and x.luong_ban_id])
    moi: list[DuyetLuot] = []
    for i in ids:
        bg, cu = ban_ghi[i], truoc.get(i)
        chu = bg.dung_ten_id or actor.id
        buoc, duong, dung = lap_ke_hoach(repo, to_chuc, loai, bg, chu, cu, ban, ban_cu=ban_cu)
        anh = {"chu": chu, "levels": buoc, "flow": {"version": dung.so_ban}}
        if loi_nhan and loi_nhan.strip():
            anh["message"] = loi_nhan.strip()[:500]
        if cu and (tra := cu.anh_chup.get("returned")):
            anh["changes"] = thay_doi.thay_doi(tra["snapshot"], _anh_chup_dong(db, loai, objs[i], bg))
        moi.append(dict(
            loai=loai.khoa, ban_ghi_id=i, vong=cu.vong + 1 if cu else 1, so=bg.so, luong_id=luong.id,
            luong_ban_id=dung.id, ten_luong=loai.ten, anh_chup=anh, duong_di=duong, trang_thai="running",
            nguoi_gui_id=actor.id, gui_luc=to_chuc.luc))
    ra: dict[int, DuyetLuot | None] = {}
    viec_moi: list[DuyetViec] = []
    tin: list[dict] = []
    nguoi: set[int] = set()
    moi_luot = repo.them_luot(moi)
    with db.no_autoflush:
        for luot in moi_luot:
            c = _Chay(db, loai, luot, objs[luot.ban_ghi_id], to_chuc, [])
            c.gom = True
            if tu_qua_buoc_dau:
                _lap_ho(c, actor.id)
            _tien(c)
            _luu(c)
            ra[luot.ban_ghi_id] = None if luot.trang_thai == "approved" else luot
            viec_moi += c.viec
            tin += _tin_cua(c)
            nguoi |= _lien_quan(c)
    repo.them_viec(viec_moi)
    if bao_tin:
        thong_bao.ghi(db, tin)
        thong_bao.day(db, loai.khoa, ids, nguoi)
    db.flush()
    loai.sau_quyet(db)
    return ra


def phan_he_tat_cho_man(db: Session) -> list[str]:
    """Danh sách phân hệ tắt trả cho giao diện. `duyet_don_mua` không theo cờ bản cài mà theo luồng thật:
    đơn mua gửi là xong (không có bước) thì màn bỏ các nút và chữ về duyệt."""
    tat = phan_he_tat() - {DUYET_DON_MUA}
    if nhan_gui(db, "don_mua_hang") == "confirm":
        tat |= {DUYET_DON_MUA}
    return sorted(tat)


def phai_qua_duyet(db: Session, loai: str, obj) -> bool:
    """Theo luồng đang chạy, chứng từ này gửi đi có phải qua bước duyệt nào không. Luồng chặn gửi thì cũng
    là "phải": người lập bấm Trình duyệt và nhận đúng câu chặn."""
    khai, repo = dang_ky.lay(loai), DuyetRepository(db)
    dang_chay = repo.luong_dang_chay(loai) if khai.dang_bat() else None
    if not dang_chay:
        return False
    bg = khai.doc(db, obj)
    bg = dang_ky.gia_tri_du(bg, bg.dung_ten_id or 0)
    duong = so_do.duong_di(dang_chay[1].so_do, bg.gia_tri, ToChuc(repo, _bay_gio()).trong_phong)
    return bool(duong["steps"] or duong.get("refused"))


def mo_luot_ton_dong(db: Session, *, chi_loai: str | None = None, chi_ma: int | None = None,
                     tu_di_tiep: bool = True, bao_tin: bool = False) -> int:
    """Chứng từ đang chờ duyệt mà chưa có lượt thì mở lượt; chạy lại không mở thêm. Commit từng chứng từ,
    một cái hỏng không chặn cái khác. Chạy lúc khởi động (không chuông), khi lưu luồng hay đổi trưởng đơn vị,
    và khi bấm Mở lại.

    `tu_di_tiep`: cho loại đưa đi tiếp chứng từ mà luồng nay không cần duyệt."""
    mo = 0
    for khai in dang_ky.tat_ca():
        if chi_loai is not None and khai.khoa != chi_loai:
            continue
        for ma, nguoi_lap in khai.cho_san(db):
            if chi_ma is not None and ma != chi_ma:
                continue
            try:
                obj = khai.khoa_dong(db, ma)
                if not phai_qua_duyet(db, khai.khoa, obj):
                    if tu_di_tiep and khai.tu_di_tiep(db, obj):
                        db.commit()
                    continue
                bg = khai.doc(db, obj)
                actor = db.get(User, nguoi_lap or bg.dung_ten_id or 0)
                if actor is None:
                    logger.warning("Không mở được lượt duyệt %s #%s: không còn người lập.", khai.khoa, ma)
                    continue
                _gui(db, khai, {ma: obj}, {ma: bg}, actor=actor, tu_qua_buoc_dau=False, loi_nhan=None,
                     ton_dong=True, bao_tin=bao_tin)
                db.commit()
                mo += 1
            except Exception:  # noqa: BLE001 — không để một chứng từ làm ứng dụng không khởi động được
                db.rollback()
                logger.warning("Không mở được lượt duyệt %s #%s.", khai.khoa, ma, exc_info=True)
    return mo


def _khong_thay_chung_tu() -> LoiDuyet:
    return LoiDuyet("DOCUMENT_NOT_FOUND", "Không tìm thấy chứng từ.", 404)


def nhan_gui(db: Session, loai: str) -> str:
    """Chữ trên nút gửi: "confirm" (Xác nhận) khi loại này chưa có luồng bật nào có bước, gửi là xong ngay;
    còn lại "submit" (Gửi duyệt)."""
    khai = dang_ky.tim(loai)
    repo = DuyetRepository(db)
    dang_chay = repo.luong_dang_chay(loai) if khai and khai.dang_bat() else None
    co_buoc = dang_chay and any(n["kind"] == "step" for n in dang_chay[1].so_do["nodes"])
    return "submit" if co_buoc else "confirm"


def gui_duyet(db: Session, loai: str, ban_ghi_id: int, *, actor: User, tu_qua_buoc_dau: bool = False,
              loi_nhan: str | None = None) -> DuyetLuot | None:
    """Gửi một chứng từ. Trả None khi không phải qua ai: `khi_duyet` đã chạy xong."""
    khai = dang_ky.lay(loai)
    obj = khai.khoa_dong(db, ban_ghi_id)
    if obj is None:
        raise _khong_thay_chung_tu()
    if not khai.dang_bat():
        khai.khi_gui(db, obj, nguoi=actor)
        khai.khi_duyet(db, obj, nguoi=None, y_kien=None, nhap={})
        db.flush()
        khai.sau_quyet(db)
        return None
    return _gui(db, khai, {ban_ghi_id: obj}, {ban_ghi_id: khai.doc(db, obj)}, actor=actor,
                tu_qua_buoc_dau=tu_qua_buoc_dau, loi_nhan=loi_nhan)[ban_ghi_id]


def gui_nhieu(db: Session, loai: str, ids: list[int], *, actor: User, tu_qua_buoc_dau: bool = False) -> None:
    khai = dang_ky.lay(loai)
    objs = khai.khoa_nhieu(db, ids)
    if len(objs) != len(set(ids)):
        raise _khong_thay_chung_tu()
    if not khai.dang_bat():
        for obj in objs.values():
            khai.khi_gui(db, obj, nguoi=actor)
            khai.khi_duyet(db, obj, nguoi=None, y_kien=None, nhap={})
        db.flush()
        khai.sau_quyet(db)
        return
    _gui(db, khai, objs, khai.doc_xet(db, objs), actor=actor, tu_qua_buoc_dau=tu_qua_buoc_dau,
         loi_nhan=None)


# --- Mở một việc để làm ------------------------------------------------------------------------------

def _khong_thay_viec() -> LoiDuyet:
    return LoiDuyet("TASK_NOT_FOUND", "Không có việc này trong danh sách của bạn.", 404)


def _het_cho(c: _Chay, v: DuyetViec) -> LoiDuyet:
    """Người bấm sau được biết ai đã quyết trước."""
    da = [x for x in c.viec if x.buoc == v.buoc and x.trang_thai in ("approved", "rejected") and not x.tu_dong]
    ten = c.to_chuc.ten(max(da, key=lambda x: (x.quyet_luc is not None, x.quyet_luc, x.id)).nguoi_id) if da else None
    cau = f"{ten} đã quyết việc này." if ten else "Việc này đã được quyết hoặc không còn cần."
    return LoiDuyet("TASK_NOT_PENDING", cau, 409)


def _khoa(db: Session, viec_id: int, nguoi: User | None, luc: datetime) -> tuple[_Chay, DuyetViec, dict]:
    """Khóa chứng từ rồi lượt duyệt, đọc lại việc dưới khóa. `nguoi` None là hệ thống."""
    repo = DuyetRepository(db)
    v = repo.viec(viec_id)
    if v is None or (nguoi is not None and v.nguoi_id != nguoi.id):
        raise _khong_thay_viec()
    khai = dang_ky.lay(v.loai)
    obj = khai.khoa_dong(db, v.ban_ghi_id)
    if obj is None:
        raise _khong_thay_viec()
    luot = repo.khoa_luot(v.luot_id)
    c = _Chay(db, khai, luot, obj, ToChuc(repo, luc), repo.viec_cua_luot(luot.id), nguoi)
    v = next(x for x in c.viec if x.id == viec_id)
    b = c.buoc[v.buoc]
    if (luot.trang_thai != "running" or v.trang_thai != "pending" or b["status"] != "active"
            or v.lan != b["pass"]):
        raise _het_cho(c, v)
    return c, v, b


def _xong_viec(c: _Chay) -> DuyetLuot:
    _luu(c)
    c.db.flush()
    thong_bao.ghi(c.db, _tin_cua(c))
    thong_bao.day(c.db, c.loai.khoa, [c.luot.ban_ghi_id], _lien_quan(c))
    c.loai.sau_quyet(c.db)
    return c.luot


def _ghi_viec(c: _Chay, v: DuyetViec, trang_thai: str, y_kien: str | None, tu_dong: str | None = None) -> None:
    v.trang_thai, v.y_kien, v.quyet_luc = trang_thai, y_kien, c.luc
    if tu_dong:
        v.tu_dong = tu_dong


def _quyet_dinh(c: _Chay, v: DuyetViec, b: dict, duyet: bool, y_kien: str | None, tra_ve: int | None = None,
                tu_dong: str | None = None) -> None:
    _ghi_viec(c, v, "approved" if duyet else "rejected", y_kien, tu_dong)
    c.y_kien = y_kien
    if duyet:
        for sau in _viec_o(c, b):
            if sau.cha_id == v.id and sau.trang_thai == "queued":
                sau.trang_thai, sau.tao_luc = "pending", c.luc
                sau.han_luc, sau.nhac_luc = _han(c, b["dueAfterHours"]), _han(c, b["remindAfterHours"])
                c.moi.append(sau)
    _tien(c, v.buoc, tra_ve)


def _nhat_ky_buoc(c: _Chay, b: dict, actor: User, action: str, them: str = "") -> None:
    """Vết cho thao tác mà hàm `khi_*` của loại chứng từ không ghi: bước giữa chừng, thêm người, chuyển."""
    cau = f"{c.loai.ten_cua(c.luot.so)} {c.luot.so or ''}. Bước {b['title']}"
    ghi_thao_tac(c.db, actor, action, f"duyet_luot:{c.luot.id}", f"{cau}. {them}" if them else cau)


def _nhat_ky_quyet(c: _Chay, b: dict, actor: User, duyet: bool, y_kien: str | None) -> None:
    """Lượt còn chạy (còn bước sau, hay trả về một bước trước) thì chưa loại nào ghi. Lượt kết thúc thì
    `khi_*` đã ghi, trừ kết cục nằm trong `khong_tu_ghi` của loại."""
    if c.luot.trang_thai == "running" or c.luot.trang_thai in c.loai.khong_tu_ghi:
        ly_do = f"Lý do: {y_kien}" if y_kien and not duyet else ""
        _nhat_ky_buoc(c, b, actor, "duyet_buoc_dong_y" if duyet else "duyet_buoc_tu_choi", ly_do)


def quyet(db: Session, viec_id: int, *, actor: User, duyet: bool, y_kien: str | None,
          tra_ve: int | None = None, nhap: dict | None = None, line_ids: list[str] | None = None) -> DuyetLuot:
    """Duyệt hoặc từ chối. `tra_ve` là bước người từ chối chọn (None là trả người lập);
    `line_ids` là các dòng người từ chối đánh dấu cần sửa."""
    c, v, b = _khoa(db, viec_id, actor, _bay_gio())
    if v.kieu == "consult":
        raise LoiDuyet("NOT_ALLOWED", "Việc hỏi ý kiến thì trả lời Đồng ý hoặc Không đồng ý.")
    y_kien = (y_kien or "").strip() or None
    if not duyet and not y_kien:
        raise LoiDuyet("REASON_REQUIRED", "Ghi lý do từ chối.")
    if duyet and b["requireComment"] and not y_kien:
        raise LoiDuyet("REASON_REQUIRED", "Bước này bắt ghi ý kiến khi duyệt.")
    if tra_ve is not None and not duyet:
        hop_le = (b["returnTo"] == "choose" and tra_ve in so_do.to_tien(c.buoc, v.buoc)
                  and c.buoc[tra_ve]["status"] in so_do.DA_QUA)
        if not hop_le:
            raise LoiDuyet("RETURN_TARGET_INVALID", "Chỉ trả về người lập hoặc một bước đã qua.")
    if nhap:
        c.anh["nhap"] = {**(c.anh.get("nhap") or {}), **nhap}
    if duyet:
        c.loai.kiem(db, c.obj, luc_duyet=True, nhap=dict(c.anh.get("nhap") or {}))
    else:
        # Chứng từ trông ra sao lúc bị trả, để vòng sau nói được đã sửa gì.
        bg = c.loai.doc(db, c.obj)
        c.anh["returned"] = {
            "byId": actor.id, "at": c.luc.isoformat(), "reason": y_kien,
            "lineIds": list(dict.fromkeys(line_ids or [])),
            "snapshot": _anh_chup_dong(db, c.loai, c.obj, bg),
        }
    _quyet_dinh(c, v, b, duyet, y_kien, tra_ve)
    _nhat_ky_quyet(c, b, actor, duyet, y_kien)
    return _xong_viec(c)


def quyet_nhieu(db: Session, viec_ids: list[int], *, actor: User, duyet: bool,
                y_kien: str | None) -> tuple[list[int], list[tuple[int, str]]]:
    """Mỗi việc một điểm lưu riêng. Loại `tat_ca_hoac_khong` thì cả lô của loại đó cùng được hoặc cùng không."""
    co = DuyetRepository(db).cac_viec(viec_ids)
    xong: list[int] = []
    hong: list[tuple[int, str]] = []
    lo: dict[str, list[int]] = {}
    for i in viec_ids:
        khai = dang_ky.tim(co[i].loai) if i in co else None
        lo.setdefault(khai.khoa if khai and khai.tat_ca_hoac_khong else f"#{i}", []).append(i)
    for khoa, nhom in lo.items():
        try:
            with db.begin_nested():
                if not khoa.startswith("#"):
                    vuong = _quyet_lo(db, dang_ky.lay(khoa), nhom, actor=actor, duyet=duyet, y_kien=y_kien)
                    if vuong:
                        hong += vuong
                        continue
                else:
                    for i in nhom:
                        quyet(db, i, actor=actor, duyet=duyet, y_kien=y_kien)
        except LoiDuyet as e:
            hong += [(i, e.message) for i in nhom]
        else:
            xong += nhom
    return xong, hong


def _quyet_lo(db: Session, khai: LoaiDuyet, viec_ids: list[int], *, actor: User, duyet: bool,
              y_kien: str | None) -> list[tuple[int, str]]:
    """Quyết cả lô của một loại `tat_ca_hoac_khong`, số câu SQL không tăng theo số việc. Kiểm hết trước;
    còn một việc vướng thì không ghi gì và trả `(mã việc, câu vướng)` cho MỌI việc trong lô."""
    repo = DuyetRepository(db)
    y_kien = (y_kien or "").strip() or None
    viec = repo.cac_viec(viec_ids)
    loi: dict[int, str] = {i: _khong_thay_viec().message
                           for i in viec_ids if i not in viec or viec[i].nguoi_id != actor.id}
    if not duyet and not y_kien:
        loi |= {i: "Ghi lý do từ chối." for i in viec_ids}
    hop = [i for i in viec_ids if i not in loi]
    objs = khai.khoa_nhieu(db, [viec[i].ban_ghi_id for i in hop])
    luot = repo.khoa_cac_luot([viec[i].luot_id for i in hop])
    cua_luot: dict[int, list[DuyetViec]] = {}
    for v in repo.viec_cua_cac_luot(list(luot)):
        cua_luot.setdefault(v.luot_id, []).append(v)
    to_chuc = ToChuc(repo, _bay_gio())
    chay: list[tuple[int, _Chay, DuyetViec, dict]] = []
    for i in hop:
        x, obj = luot.get(viec[i].luot_id), objs.get(viec[i].ban_ghi_id)
        if x is None or obj is None:
            loi[i] = _khong_thay_viec().message
            continue
        c = _Chay(db, khai, x, obj, to_chuc, cua_luot[x.id], actor)
        v = next(y for y in c.viec if y.id == i)
        b = c.buoc[v.buoc]
        if x.trang_thai != "running" or v.trang_thai != "pending" or b["status"] != "active" or v.lan != b["pass"]:
            loi[i] = _het_cho(c, v).message
        elif v.kieu == "consult":
            loi[i] = "Việc hỏi ý kiến thì trả lời Đồng ý hoặc Không đồng ý."
        elif duyet and b["requireComment"] and not y_kien:
            loi[i] = "Bước này bắt ghi ý kiến khi duyệt."
        else:
            chay.append((i, c, v, b))
    vuong = khai.kiem_lo(db, {c.luot.ban_ghi_id: c.obj for _, c, _, _ in chay}, duyet=duyet)
    loi |= {i: vuong[c.luot.ban_ghi_id] for i, c, _, _ in chay if c.luot.ban_ghi_id in vuong}
    if loi:
        return [(i, loi.get(i, "Chưa quyết phiếu này vì trong lô có phiếu vướng.")) for i in viec_ids]

    ban_ghi = {} if duyet else khai.doc_nhieu(db, [c.luot.ban_ghi_id for _, c, _, _ in chay])
    viec_moi: list[DuyetViec] = []
    tin: list[dict] = []
    nguoi: set[int] = set()
    with db.no_autoflush:
        for _, c, v, _b in chay:
            c.gom = True
            if not duyet:
                c.anh["returned"] = {
                    "byId": actor.id, "at": c.luc.isoformat(), "reason": y_kien, "lineIds": [],
                    "snapshot": _anh_chup_dong(db, khai, c.obj, ban_ghi[c.luot.ban_ghi_id])}
            _quyet_dinh(c, v, _b, duyet, y_kien)
            _luu(c)
            _nhat_ky_quyet(c, _b, actor, duyet, y_kien)
            viec_moi += [y for y in c.viec if y.id is None]
            tin += _tin_cua(c)
            ket = thong_bao.KET_QUA_THEO_LUOT.get(c.luot.trang_thai)
            if ket and c.luot.nguoi_gui_id != actor.id:
                # Ghi thẳng loại tin theo kết quả, khỏi đọc lại từng lượt như đường quyết lẻ.
                tin.append(thong_bao.tin(ket, c.luot.nguoi_gui_id, actor.id, thong_bao.ma_tin(khai, c.luot.so)))
            nguoi |= _lien_quan(c)
    repo.them_viec(viec_moi)
    thong_bao.ghi(db, tin)
    thong_bao.day(db, khai.khoa, [c.luot.ban_ghi_id for _, c, _, _ in chay], nguoi)
    db.flush()
    khai.sau_quyet(db)
    return []


def viec_cua(db: Session, loai: str, ban_ghi_ids: list[int], user_id: int) -> dict[int, int]:
    return DuyetRepository(db).viec_dang_cho_cua(loai, ban_ghi_ids, user_id)


def dang_cho_duyet(db: Session, loai: str, ban_ghi_id: int) -> bool:
    """Chứng từ đang có lượt chạy (quyết bằng việc trong lượt, không quyết thẳng)."""
    x = DuyetRepository(db).luot_moi_nhat(loai, [ban_ghi_id]).get(ban_ghi_id)
    return x is not None and x.trang_thai == "running"


def so_viec_cho_toi(db: Session, loai: str, user_id: int) -> int:
    """Số việc duyệt người này đang giữ ở một loại: cùng nguồn với Công việc > Duyệt."""
    return DuyetRepository(db).dem_viec_cho(user_id, [loai], _bay_gio())[0]


def co_ket_cuc(db: Session, loai: str, ids: list[int], ket_cuc: str) -> set[int]:
    """Trong `ids`, chứng từ mà lần gửi gần nhất kết thúc bằng `ket_cuc`: "returned" (trả lại) hay
    "rejected" (từ chối). Người gửi tự rút không tính là cả hai."""
    return {i for i, x in DuyetRepository(db).luot_moi_nhat(loai, ids).items() if x.trang_thai == ket_cuc}


def khong_co_luot(db: Session, loai: str, ids: list[int]) -> set[int]:
    """Trong các chứng từ đang chờ duyệt `ids`, cái nào không có lượt nào chạy: kẹt, không ai quyết được,
    người dùng phải rút về nháp. Một câu cho cả trang danh sách."""
    if not ids:
        return set()
    luot = DuyetRepository(db).luot_moi_nhat(loai, ids)
    return {i for i in ids if i not in luot or luot[i].trang_thai != "running"}


def rut_ket(db: Session, loai: str, ban_ghi_id: int, *, actor: User) -> None:
    """Rút về nháp một chứng từ chờ duyệt mà không có lượt. Người gọi đã kiểm quyền và trạng thái."""
    khai = dang_ky.lay(loai)
    obj = khai.khoa_dong(db, ban_ghi_id)
    if obj is None:
        raise _khong_thay_chung_tu()
    if dang_cho_duyet(db, loai, ban_ghi_id):
        raise LoiDuyet("NOT_ALLOWED", "Chứng từ đang chạy theo luồng duyệt.", 409)
    khai.khi_rut(db, obj, nguoi=actor)
    db.flush()


# --- Thêm người, hỏi ý kiến, chuyển ------------------------------------------------------------------

def _nguoi_duoc_them(c: _Chay, v: DuyetViec, user_ids: list[int]) -> list[int]:
    ds = list(dict.fromkeys(user_ids))
    for u in ds:
        if u == c.chu:
            raise LoiDuyet("SELF_APPROVAL", "Người đứng tên chứng từ không duyệt chứng từ của mình.")
        if u == v.nguoi_id:
            raise LoiDuyet("NOT_ALLOWED", "Bạn đang giữ việc này rồi.")
        if not c.to_chuc.con_lam(u):
            raise LoiDuyet("USER_NOT_FOUND", "Người được chọn không còn hoạt động.")
    if not ds:
        raise LoiDuyet("USER_NOT_FOUND", "Chọn người.")
    return ds


def _cam(dieu_kien: bool, cau: str = "Bước này không cho thêm người.") -> None:
    if not dieu_kien:
        raise LoiDuyet("NOT_ALLOWED", cau)


def hoi_y_kien(db: Session, viec_id: int, *, actor: User, user_ids: list[int], y_kien: str | None) -> DuyetLuot:
    """Thêm người trước tôi: họ cho ý kiến, việc của tôi chờ tới khi đủ câu trả lời."""
    c, v, b = _khoa(db, viec_id, actor, _bay_gio())
    _cam(b["allowAdd"] and v.kieu != "consult")
    ds = _nguoi_duoc_them(c, v, user_ids)
    _ghi_viec(c, v, "waiting", (y_kien or "").strip() or None)
    _tao_viec(c, b, ds, "consult", da_co=[], cha_id=v.id, nguoi_them_id=actor.id)
    _nhat_ky_buoc(c, b, actor, "duyet_hoi_y_kien", "Hỏi " + " và ".join(c.to_chuc.ten(u) for u in ds))
    return _xong_viec(c)


def tra_loi(db: Session, viec_id: int, *, actor: User, dong_y: bool, y_kien: str | None) -> DuyetLuot:
    c, v, b = _khoa(db, viec_id, actor, _bay_gio())
    _cam(v.kieu == "consult", "Đây không phải việc hỏi ý kiến.")
    _ghi_viec(c, v, "agreed" if dong_y else "disagreed", (y_kien or "").strip() or None)
    _nhat_ky_buoc(c, b, actor, "duyet_tra_loi_y_kien", "Đồng ý" if dong_y else "Không đồng ý")
    _het_nguoi_duoc_hoi(c, b, v.cha_id)
    return _xong_viec(c)


def _het_nguoi_duoc_hoi(c: _Chay, b: dict, cha_id: int) -> None:
    """Không còn ai đang được hỏi thì việc của người hỏi trở lại chờ; hạn cũ đã qua thì tính hạn mới."""
    viec = _viec_o(c, b)
    if any(x.cha_id == cha_id and x.kieu == "consult" and x.trang_thai == "pending" for x in viec):
        return
    for cha in viec:
        if cha.id != cha_id or cha.trang_thai != "waiting":
            continue
        cha.trang_thai, cha.quyet_luc = "pending", None
        if cha.han_luc is not None and _utc(cha.han_luc) <= c.luc:
            cha.han_luc, cha.nhac_luc = _han(c, b["dueAfterHours"]), _han(c, b["remindAfterHours"])
            cha.da_nhac_luc = cha.qua_han_xu_ly_luc = None


def _dong_viec_hoi(c: _Chay, b: dict, v: DuyetViec, vi_sao: str) -> None:
    """Người được hỏi không trả lời được nữa: đóng việc hỏi, không tính là đồng ý hay không."""
    v.trang_thai, v.quyet_luc, v.tu_dong = "notNeeded", c.luc, vi_sao
    _het_nguoi_duoc_hoi(c, b, v.cha_id)


def them_sau(db: Session, viec_id: int, *, actor: User, user_id: int) -> DuyetLuot:
    """Một người ngay sau tôi trong cùng bước; tới lượt họ khi tôi duyệt."""
    c, v, b = _khoa(db, viec_id, actor, _bay_gio())
    _cam(b["allowAdd"] and v.kieu != "consult")
    ds = _nguoi_duoc_them(c, v, [user_id])
    _tao_viec(c, b, ds, "after", da_co=[], cha_id=v.id, nguoi_them_id=actor.id, xep_hang=True)
    _nhat_ky_buoc(c, b, actor, "duyet_them_nguoi", f"Thêm {c.to_chuc.ten(ds[0])} duyệt sau mình")
    return _xong_viec(c)


def them_cung(db: Session, viec_id: int, *, actor: User, user_ids: list[int]) -> DuyetLuot:
    """Vào cùng nhóm với tôi và quyết theo kiểu của nhóm."""
    c, v, b = _khoa(db, viec_id, actor, _bay_gio())
    _cam(b["allowAdd"] and v.kieu in THANH_VIEN)
    ds = _nguoi_duoc_them(c, v, user_ids)
    _nhat_ky_buoc(c, b, actor, "duyet_them_nguoi",
                  "Thêm " + " và ".join(c.to_chuc.ten(u) for u in ds) + " duyệt cùng")
    vi_tri = b["members"].index(v.nguoi_id) + 1
    moi = [u for u in ds if u not in b["members"]]
    b["members"][vi_tri:vi_tri] = moi
    if b["mode"] != "sequential":
        _tao_viec(c, b, moi, "with", da_co=_viec_o(c, b), nguoi_them_id=actor.id)
    _tien(c)
    return _xong_viec(c)


def _doi_viec(c: _Chay, b: dict, v: DuyetViec, moi: int, kieu: str, y_kien: str | None,
              nguoi_them_id: int | None = None, uy_quyen_tu_id: int | None = None) -> None:
    """Việc sang người khác hẳn; việc cũ ghi "Đã chuyển"."""
    _ghi_viec(c, v, "transferred", y_kien)
    viec = _viec_o(c, b)
    _doi_trang_thai(c, [x for x in viec if x.cha_id == v.id and x.trang_thai in VIEC_MO], "notNeeded")
    _thay_thanh_vien(b, v.nguoi_id, moi)
    _tao_viec(c, b, [moi], kieu, da_co=[x for x in viec if x.id != v.id], nguoi_them_id=nguoi_them_id,
              uy_quyen_tu_id=uy_quyen_tu_id)


def chuyen(db: Session, viec_id: int, *, actor: User, user_id: int, ly_do: str) -> DuyetLuot:
    ly_do = (ly_do or "").strip()
    if not ly_do:
        raise LoiDuyet("REASON_REQUIRED", "Ghi lý do chuyển.")
    c, v, b = _khoa(db, viec_id, actor, _bay_gio())
    _cam(b["allowTransfer"] and v.kieu in THANH_VIEN, "Bước này không cho chuyển việc.")
    moi = _nguoi_duoc_them(c, v, [user_id])[0]
    _doi_viec(c, b, v, moi, "transfer", ly_do, nguoi_them_id=actor.id)
    _nhat_ky_buoc(c, b, actor, "duyet_chuyen_viec", f"Chuyển cho {c.to_chuc.ten(moi)}. Lý do: {ly_do}")
    _tien(c)
    return _xong_viec(c)


def thay_nguoi(db: Session, viec_id: int, moi: int, *, actor: User, ly_do: str) -> bool:
    """Quản trị chuyển một việc đang chờ sang người khác; False khi việc đó phải ở lại."""
    c, v, b = _khoa(db, viec_id, None, _bay_gio())
    if v.kieu not in THANH_VIEN or moi == c.chu:
        return False
    _doi_viec(c, b, v, moi, "transfer", ly_do, nguoi_them_id=actor.id)
    _tien(c)
    _xong_viec(c)
    return True


# --- Rút, đóng ---------------------------------------------------------------------------------------

def _luot_dang_chay(db: Session, loai: str, ban_ghi_id: int) -> DuyetLuot | None:
    repo = DuyetRepository(db)
    luot = repo.luot_moi_nhat(loai, [ban_ghi_id]).get(ban_ghi_id)
    if not luot:
        return None
    luot = repo.khoa_luot(luot.id)
    return luot if luot.trang_thai == "running" else None


def _ket_thuc_ngoai(db: Session, luot: DuyetLuot, trang_thai: str, viec_thanh: str) -> None:
    luc = _bay_gio()
    viec = DuyetRepository(db).viec_cua_luot(luot.id)
    thong_bao.day(db, luot.loai, [luot.ban_ghi_id], {v.nguoi_id for v in viec} | {luot.nguoi_gui_id})
    for v in viec:
        if v.trang_thai in VIEC_MO:
            v.trang_thai, v.quyet_luc = viec_thanh, luc
    anh = copy.deepcopy(luot.anh_chup)
    for b in anh["levels"]:
        if b["status"] == "active":
            b["status"] = "waiting"
    luot.anh_chup = anh
    luot.trang_thai, luot.ket_thuc_luc, luot.buoc, luot.buoc_dang_cho = trang_thai, luc, None, None


def rut_lai(db: Session, loai: str, ban_ghi_id: int, *, actor: User) -> None:
    """Chỉ người gửi, và chỉ khi chưa ai quyết."""
    khai = dang_ky.lay(loai)
    obj = khai.khoa_dong(db, ban_ghi_id)
    luot = _luot_dang_chay(db, loai, ban_ghi_id) if obj is not None else None
    if luot is None:
        raise LoiDuyet("NOT_PENDING", "Chứng từ không còn chờ duyệt.", 409)
    if luot.nguoi_gui_id != actor.id:
        raise LoiDuyet("NOT_SUBMITTER", "Chỉ người gửi mới rút lại được.")
    if any(v.trang_thai in ("approved", "rejected") and v.tu_dong != "onBehalf"
           for v in DuyetRepository(db).viec_cua_luot(luot.id)):
        raise LoiDuyet("APPROVAL_DECIDED", "Đã có người quyết, không rút lại được nữa.", 409)
    _ket_thuc_ngoai(db, luot, "withdrawn", "notNeeded")
    khai.khi_rut(db, obj, nguoi=actor)
    db.flush()


def dong_luot(db: Session, loai: str, ban_ghi_id: int, *, ly_do: str) -> None:
    """Chứng từ bị hủy hay xóa ngoài luồng duyệt: kết thúc lượt, không gọi ngược lại loại chứng từ."""
    luot = _luot_dang_chay(db, loai, ban_ghi_id)
    if luot is None:
        return
    _ket_thuc_ngoai(db, luot, "cancelled", "cancelled")
    luot.anh_chup = {**luot.anh_chup, "closedReason": ly_do}
    db.flush()


# --- Lượt quét mỗi phút ------------------------------------------------------------------------------

def _tung_cai(db: Session, viec_gi: str, ham) -> bool:
    """Mỗi việc một giao dịch: không giữ khóa hàng trăm chứng từ, và việc hỏng không kéo theo việc khác."""
    try:
        ham()
        db.commit()
    except LoiDuyet as e:  # chuyện nghiệp vụ (kỳ đã khóa...), lặp lại mỗi phút: một dòng là đủ
        db.rollback()
        logger.info("Lượt quét duyệt: %s chưa làm được (%s), lượt sau thử lại.", viec_gi, e.message)
        return False
    except Exception:  # loại chứng từ nối với dịch vụ sẵn có: lỗi gì cũng không được dừng lượt quét
        db.rollback()
        logger.exception("Lượt quét duyệt: hỏng ở %s, lượt sau thử lại.", viec_gi)
        return False
    return True


def _chuyen_cho_nguoi_khac(db: Session, viec_id: int, luc: datetime, den: int, tu: int) -> None:
    """Ủy quyền bắt đầu: việc đang chờ của người ủy quyền sang người nhận."""
    c, v, b = _khoa(db, viec_id, None, luc)
    if v.kieu in THANH_VIEN and den != c.chu:
        _doi_viec(c, b, v, den, "transfer", None, uy_quyen_tu_id=tu)
        _tien(c)
        _xong_viec(c)


def _bat_dau_uy_quyen(db: Session, uy_quyen_id: int, tu: int, den: int, luc: datetime) -> None:
    DuyetRepository(db).danh_dau_uy_quyen(uy_quyen_id, luc)
    thong_bao.ghi(db, [thong_bao.tin(thong_bao.UY_QUYEN, den, tu, None)])


def _thay_nguoi_bi_khoa(db: Session, viec_id: int, luc: datetime) -> None:
    c, v, b = _khoa(db, viec_id, None, luc)
    if v.kieu == "consult":
        _dong_viec_hoi(c, b, v, "locked")
        _xong_viec(c)
        return
    nhan = c.to_chuc.nguoi_nhan_uy_quyen(v.loai, v.nguoi_id, c.chu)
    moi = nhan or c.to_chuc.truong_gan_nhat(v.nguoi_id, {c.chu})
    tu = v.nguoi_id if nhan else None
    if v.kieu == "after":
        # Giữ chỗ trong dây "thêm sau" để việc của người thêm vẫn chờ đúng người này.
        if moi:
            _ghi_viec(c, v, "transferred", None)
            _tao_viec(c, b, [moi], "after", da_co=[], cha_id=v.cha_id, nguoi_them_id=v.nguoi_them_id,
                      uy_quyen_tu_id=tu)
        else:
            v.trang_thai, v.quyet_luc, v.tu_dong = "notNeeded", c.luc, "locked"
    elif moi:
        _doi_viec(c, b, v, moi, "transfer", None, uy_quyen_tu_id=tu)
    else:
        return  # không ai thay: để đó, màn Lượt chạy báo kẹt
    _tien(c)
    _xong_viec(c)


def _xu_qua_han(db: Session, viec_id: int, luc: datetime) -> None:
    c, v, b = _khoa(db, viec_id, None, luc)
    v.qua_han_xu_ly_luc = luc
    cach = b["onOverdue"]
    if cach in ("approve", "reject"):
        if v.kieu == "consult":  # người chỉ được hỏi ý kiến không duyệt hay từ chối thay ai
            _dong_viec_hoi(c, b, v, "overdue")
        else:
            if cach == "approve":
                c.loai.kiem(db, c.obj, luc_duyet=True, nhap=dict(c.anh.get("nhap") or {}))
            _quyet_dinh(c, v, b, cach == "approve", None, tu_dong="overdue")
    elif cach == "escalate" and v.kieu in THANH_VIEN:
        tren = c.to_chuc.truong_gan_nhat(v.nguoi_id, {c.chu})
        if not tren:
            return
        _doi_viec(c, b, v, tren, "escalate", None)
        _tien(c)
    else:
        return
    _xong_viec(c)


def chay_uy_quyen(db: Session, luc: datetime) -> None:
    """Ủy quyền tới giờ: chuyển việc đang chờ (nếu chọn) và báo người nhận. Tự commit từng việc."""
    repo = DuyetRepository(db)
    uy_quyen = [(u.id, u.tu_nguoi_id, u.den_nguoi_id, u.cac_loai, u.chuyen_viec_cu)
                for u in repo.uy_quyen_toi_gio_bat_dau(luc, _LO_QUET)]
    for ma, tu, den, cac_loai, chuyen_cu in uy_quyen:
        ds = [v.id for v in repo.viec_cho_cua_nguoi([tu]) if cac_loai is None or v.loai in cac_loai] \
            if chuyen_cu else []
        xong = [_tung_cai(db, f"việc {i}", lambda i=i: _chuyen_cho_nguoi_khac(db, i, luc, den, tu)) for i in ds]
        if all(xong):  # còn việc chưa chuyển được thì lượt sau làm lại
            _tung_cai(db, f"ủy quyền {ma}", lambda ma=ma, tu=tu, den=den: _bat_dau_uy_quyen(db, ma, tu, den, luc))


def quet(db: Session, luc: datetime) -> SimpleNamespace:
    """Ủy quyền tới ngày, việc của tài khoản bị khóa, nhắc hạn, quá hạn.

    Hàm DUY NHẤT của máy tự commit (mỗi việc một giao dịch), nên chỉ gọi trên phiên riêng của lượt quét.
    """
    repo = DuyetRepository(db)
    ra = SimpleNamespace(nhac=[])

    chay_uy_quyen(db, luc)

    for i in [v.id for v in repo.viec_cho_cua_nguoi_bi_khoa(_LO_QUET)]:
        _tung_cai(db, f"việc {i}", lambda i=i: _thay_nguoi_bi_khoa(db, i, luc))

    def nhac(viec_id: int) -> None:
        v = repo.viec(viec_id)
        if v and v.trang_thai == "pending" and v.da_nhac_luc is None:
            v.da_nhac_luc = luc
            ra.nhac.append(v)
            luot = repo.khoa_luot(v.luot_id)
            ma = thong_bao.ma_tin(dang_ky.lay(v.loai), luot.so)
            thong_bao.ghi(db, [thong_bao.tin(thong_bao.NHAC_HAN, v.nguoi_id, luot.nguoi_gui_id, ma)])
            thong_bao.day(db, v.loai, [v.ban_ghi_id], [v.nguoi_id])

    for i in [v.id for v in repo.viec_toi_gio_nhac(luc, _LO_QUET)]:
        _tung_cai(db, f"việc {i}", lambda i=i: nhac(i))

    for i in [v.id for v in repo.viec_qua_han(luc, _LO_QUET)]:
        _tung_cai(db, f"việc {i}", lambda i=i: _xu_qua_han(db, i, luc))
    return ra
