"""Đọc việc cho màn Công việc và tab Quy trình: ai thấy gì, tóm tắt món, lịch sử. Số câu SQL không tăng
theo số dòng việc.

Ai thấy một việc: người đang giữ, người đã làm xong, người chia việc của vai, và thành viên vai ở hàng
ai rảnh thì nhận. Người khác nhận "không thấy".
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ... import audit_registry
from ...models.phan_viec import CACH_AI_RANH, CACH_MOT_NGUOI, VIEC_CHO, VIEC_DA_GIAO, VIEC_HUY, VIEC_XONG, PhanViec
from ...models.user import User
from ...phan_he import chia_viec_bat
from ...repositories.audit_repo import AuditLogRepository
from ...repositories.phan_viec_repo import PhanViecRepository
from ..rbac_service import AuthorizationService
from .khau import KHAU, Khau, khau_dang_dung, khau_theo_khoa
from .may import LoiPhanViec

TRANG_THAI = {VIEC_CHO: "queued", VIEC_DA_GIAO: "assigned", VIEC_XONG: "done", VIEC_HUY: "cancelled"}
HANG = {"chia": "dispatch", "nhan": "pool"}
_MO = (VIEC_CHO, VIEC_DA_GIAO)
CACH_XEM = ("mine", "queue", "done", "unit", "unitDone")


def _iso(d: datetime | None) -> str | None:
    """SQLite trả giờ không múi: hiểu là UTC."""
    if d is None:
        return None
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).isoformat()


@dataclass(frozen=True)
class Cho:
    """Chỗ đứng của một người: vai nào họ chia, vai nào họ nhận chung."""

    user_id: int
    vai: int | None
    chia: frozenset[int]
    nhan: frozenset[int]


def cho_dung(repo: PhanViecRepository, user: User) -> Cho:
    nhan = repo.nhan()
    if not chia_viec_bat():
        # Không ai chia. Người trong vai nhận chung thấy hàng chờ; vai "luôn giao một người" chỉ hiện khi có việc
        # rơi về hàng (người đó trả lại, nghỉ, đổi vai).
        chung = (any(n.vai_id == user.role_id and n.cach != CACH_MOT_NGUOI for n in nhan.values())
                 or user.role_id in repo.vai_dang_co_viec(chi_cho=True))
        return Cho(user.id, user.role_id, frozenset(), frozenset({user.role_id} if user.role_id and chung else ()))
    cac_vai = {n.vai_id for n in nhan.values()} | repo.vai_dang_co_viec()
    nguoi_chia = repo.nguoi_chia_nhieu(sorted(cac_vai)) if cac_vai else {}
    chia = frozenset(v for v, ds in nguoi_chia.items() if user.id in ds)
    chung = frozenset({user.role_id} if any(n.vai_id == user.role_id and n.cach == CACH_AI_RANH
                                            for n in nhan.values()) else ())
    return Cho(user.id, user.role_id, chia, chung)


def thay_duoc(cho: Cho, v: PhanViec) -> bool:
    if cho.user_id in (v.nguoi_id, v.nguoi_xong_id) or v.vai_id in cho.chia:
        return True
    if v.vai_id is None or v.vai_id != cho.vai:
        return False
    # Hàng chung: người bấm sau vẫn mở được việc để biết ai đã nhận trước, kể cả khi việc đã xong hay đã hủy
    # (tin "Có việc chờ nhận" còn trong Hộp thư). Việc đóng không còn `hang_cho` và không có nút nào.
    if cho.vai in cho.nhan or not chia_viec_bat():
        return True
    return v.trang_thai in _MO and v.hang_cho == "nhan"


def viec_thay_duoc(repo: PhanViecRepository, cho: Cho, viec_id: int) -> PhanViec:
    v = repo.viec(viec_id)
    if v is None or not thay_duoc(cho, v):
        raise LoiPhanViec("khong_thay", "Không thấy việc này.")
    return v


def _cac_khau(cho_khau: str | None = None) -> list[str]:
    ds = [k.khoa for k in khau_dang_dung()]
    return [k for k in ds if k == cho_khau] if cho_khau else ds


# --- thẻ việc ------------------------------------------------------------------------------------


#: Chữ của từng ô trên bảng Vai trò & Quyền.
#: Đúng tên ô trên ma trận phân quyền: Thêm và Sửa chung một công tắc "Thao tác".
_TEN_O = {"read": "Xem", "create": "Thao tác", "update": "Thao tác", "reassign": "Giao lệnh"}
#: Riêng Yêu cầu nhập xuất: "Thao tác" là tạo yêu cầu, lập phiếu nằm ở ô riêng.
_TEN_O_RIENG = {("kho", "create"): "Tiếp nhận yêu cầu, lập phiếu", ("kho", "request"): "Thao tác"}
#: Tên màn (đúng chữ trên thanh bên) của phân hệ phải lập chứng từ.
_TEN_MAN = {"don_hang_ban": "Đơn hàng bán", "san_xuat": "Lệnh sản xuất", "giao_hang": "Giao hàng",
            "hoa_don_ban": "Hóa đơn bán", "thu_mua": "Mua hàng", "hoa_don_mua": "Hóa đơn mua",
            "kho": "Yêu cầu nhập xuất", "phieu_giao_hang": "Phiếu giao hàng",
            "phieu_thu": "Phiếu thu", "phieu_chi": "Phiếu chi"}


def _ghep(o: list[str]) -> str:
    return o[0] if len(o) == 1 else f"{', '.join(o[:-1])} và {o[-1]}"


def _thieu_quyen(db: Session, user: User, authz: AuthorizationService,
                 ds: list[PhanViec]) -> dict[int, list[str]]:
    """Ô còn thiếu để làm từng việc. Ngăn việc và bảng cùng đọc một chỗ này."""
    them: dict[int, tuple[str, ...]] = {}
    for khoa in {v.khau for v in ds}:
        k = khau_theo_khoa(khoa)
        if k.quyen_theo_viec:
            them.update(k.quyen_theo_viec(db, [v for v in ds if v.khau == khoa]))
    ra = {}
    for v in ds:
        k = khau_theo_khoa(v.khau)
        o = [_TEN_O_RIENG.get((k.module_dich, q)) or _TEN_O.get(q, q) for q in (*k.quyen_lap, *them.get(v.id, ()))
             if not authz.can(user, k.module_dich, q)]
        o += [chu for phan_he, q, chu in k.quyen_ngoai if not authz.can(user, phan_he, q)]
        o = list(dict.fromkeys(o))  # Thêm và Sửa là một ô
        # Nhiều ô cùng một màn thì nói tên màn một lần.
        man = _TEN_MAN.get(k.module_dich, k.module_dich)
        ra[v.id] = [f"{_ghep(o)} ở {man}"] if o else []
    for khoa in {v.khau for v in ds}:
        k = khau_theo_khoa(khoa)
        if k.thieu_them:
            for i, o in k.thieu_them(db, user, authz, [v for v in ds if v.khau == khoa]).items():
                ra[i] += o
    return ra


def _the(db: Session, user: User, authz: AuthorizationService, ds: list[PhanViec]) -> list[dict]:
    repo = PhanViecRepository(db)
    if not ds:
        return []
    so = repo.so_cua([v.id for v in ds])
    ben_hang: dict[str, tuple] = {}
    for loai in sorted({v.loai_nguon for v in ds}):
        ben_hang[loai] = repo.ben_va_hang(loai, sorted({v.nguon_id for v in ds if v.loai_nguon == loai}))
    nhap = {dich: repo.phieu_nhap(dich, sorted({v.nguon_id for v in ds if v.loai_dich == dich}))
            for dich in sorted({v.loai_dich for v in ds})}
    ten = repo.ten_nguoi(sorted({i for v in ds for i in (v.nguoi_id, v.nguoi_giao_id, v.nguoi_xong_id)
                                 if i is not None}))
    thieu = _thieu_quyen(db, user, authz, ds)
    chi_coc: dict[str, set[int]] = {}
    for khoa in {v.khau for v in ds}:
        k = khau_theo_khoa(khoa)
        if k.chi_con_coc:
            chi_coc[khoa] = k.chi_con_coc(db, [v.nguon_id for v in ds if v.khau == khoa])
    cho_gui: dict[str, set[int]] = {}
    for khoa in {v.khau for v in ds}:
        k = khau_theo_khoa(khoa)
        if k.cho_gui:
            cho_gui[khoa] = k.cho_gui(db, [v.nguon_id for v in ds if v.khau == khoa])
    cho_dat: dict[str, set[int]] = {}
    for khoa in {v.khau for v in ds}:
        k = khau_theo_khoa(khoa)
        if k.cho_dat:
            cho_dat[khoa] = k.cho_dat(db, [v.nguon_id for v in ds if v.khau == khoa])
    vai = repo.ten_vai(sorted({v.vai_id for v in ds if v.vai_id is not None}))
    luc = datetime.now(timezone.utc)
    # Yêu cầu kho: nút làm phải nói nhập hay xuất.
    chieu = {y.id: y.loai.lower() for y in repo.yeu_cau_kho(
        sorted({v.nguon_id for v in ds if v.loai_nguon == "yeu_cau_kho"}))}

    def nguoi(i: int | None) -> dict | None:
        return None if i is None else {"id": i, "name": ten.get(i, "")}

    ra = []
    for v in ds:
        k = khau_theo_khoa(v.khau)
        ben, hang = ben_hang[v.loai_nguon]
        mon = [(d, t) for d, t in hang.get(v.nguon_id, []) if not v.dong_ids or d in v.dong_ids]
        dong_so = so.get(v.id)
        con = None if dong_so is None else float(dong_so.con)
        da = None if dong_so is None or dong_so.da is None else float(dong_so.da)
        # Phiếu đang lập dở: chỉ đưa cho người xem được loại chứng từ ấy; món nào của việc nấy.
        phieu: dict[int, str] = {}
        if authz.can(user, k.module_dich, "read"):
            for dong, ma, so_phieu in nhap[v.loai_dich].get(v.nguon_id, []):
                if dong is None or not v.dong_ids or dong in v.dong_ids:
                    phieu[ma] = so_phieu
        # Khâu có tiền: số còn lại cũng là tiền hoặc suy ra tiền, chỉ người xem được chứng từ đích.
        duoc_tien = k.co_tien and authz.can(user, k.module_dich, "read")
        if k.co_tien and not duoc_tien:
            con = None
        han = _iso(v.han_luc)
        ra.append({
            "id": v.id, "step": v.khau, "title": k.ten, "status": TRANG_THAI[v.trang_thai],
            "queue": HANG.get(v.hang_cho) if chia_viec_bat() or v.hang_cho is None else "pool",
            "unit": None if v.vai_id is None else {"id": v.vai_id, "title": vai.get(v.vai_id, "")},
            "assignee": nguoi(v.nguoi_id), "assignedBy": nguoi(v.nguoi_giao_id),
            "source": {"type": v.loai_nguon, "id": v.nguon_id, "number": v.nguon_so,
                       "direction": chieu.get(v.nguon_id) if v.loai_nguon == "yeu_cau_kho" else None},
            "target": {"type": v.loai_dich, "module": k.module_dich},
            "downstream": None if v.phieu_id is None else {"type": v.phieu_loai, "id": v.phieu_id},
            "lineIds": v.dong_ids, "splitLines": k.tach_dong,
            "arrivedAt": _iso(v.den_luc), "assignedAt": _iso(v.giao_luc), "updatedAt": _iso(v.sua_luc),
            "doneAt": _iso(v.xong_luc), "doneBy": nguoi(v.nguoi_xong_id), "dueAt": han,
            "missing": thieu[v.id] if v.trang_thai in _MO else [],
            "overdue": v.trang_thai in _MO and han is not None and datetime.fromisoformat(han) <= luc,
            "note": v.ghi_chu,
            "summary": {
                "party": ben.get(v.nguon_id),
                "goods": [t for _d, t in mon[:3]], "goodsCount": len(mon),
                "done": da, "left": con, "uom": None if dong_so is None else dong_so.don_vi,
                "drafts": [{"type": v.loai_dich, "id": i, "number": s} for i, s in phieu.items()],
                "amount": dong_so.tien if duoc_tien and dong_so is not None else None,
                "toSubmit": v.nguon_id in cho_gui.get(v.khau, ()),
                "toOrder": v.nguon_id in cho_dat.get(v.khau, ()),
                "depositOnly": duoc_tien and v.nguon_id in chi_coc.get(v.khau, ()),
            },
        })
    return ra


# --- danh sách, số đếm ----------------------------------------------------------------------------


def _doc_con_tro(cursor: str | None) -> tuple[datetime, int] | None:
    if not cursor:
        return None
    try:
        luc, ma = cursor.split("|")
        return datetime.fromisoformat(luc), int(ma)
    except ValueError:
        return None


def danh_sach(db: Session, user: User, authz: AuthorizationService, *, cach_xem: str, vai: int | None,
              khau: str | None, tim: str, qua_han: bool, sap: str, limit: int, cursor: str | None) -> dict:
    repo = PhanViecRepository(db)
    cho = cho_dung(repo, user)
    if cach_xem not in CACH_XEM:
        raise LoiPhanViec("khong_duoc", "Không có kiểu xem này.")
    if cach_xem in ("unit", "unitDone") and (vai is None or vai not in (cho.chia | cho.nhan)):
        raise LoiPhanViec("khong_duoc", "Bạn không xem được việc của vai này.")
    limit = max(1, min(limit, 100))
    theo_han = sap == "due"
    ds = repo.trang_viec(
        khau=_cac_khau(khau), cach_xem=cach_xem, user_id=user.id, chia=sorted(cho.chia), nhan=sorted(cho.nhan),
        vai=vai, tim=tim.strip(), qua_han=datetime.now(timezone.utc) if qua_han else None, theo_han=theo_han,
        sau=_doc_con_tro(cursor), limit=limit + 1)
    trang = ds[:limit]
    tiep = None
    if len(ds) > limit:
        cuoi = trang[-1]
        moc = (cuoi.han_luc or datetime(9999, 1, 1)) if theo_han else (
            cuoi.den_luc if cach_xem == "queue" else cuoi.sua_luc)
        tiep = f"{moc.isoformat()}|{cuoi.id}"
    cac_vai = sorted(cho.chia | cho.nhan)
    ten = repo.ten_vai(cac_vai) if cac_vai else {}
    return {
        "items": _the(db, user, authz, trang),
        "nextCursor": tiep,
        "units": [{"id": i, "title": ten.get(i, ""), "role": "dispatch" if i in cho.chia else "pool"}
                  for i in cac_vai],
    }


def dem(db: Session, user: User) -> dict:
    repo = PhanViecRepository(db)
    cho = cho_dung(repo, user)
    giao, hang = repo.dem_viec(user.id, sorted(cho.chia), sorted(cho.nhan), _cac_khau())
    return {"assigned": giao, "queue": hang}


# --- một việc -------------------------------------------------------------------------------------


def _lich_su(db: Session, viec_id: int) -> list[dict]:
    ds = AuditLogRepository(db).list_by_target(f"phan_viec:{viec_id}", limit=200)
    ra = []
    for x in reversed(ds):
        hanh_dong = audit_registry.THEO_MA.get(x.action)
        ra.append({
            "at": _iso(x.created_at), "code": x.action,
            "action": hanh_dong.nhan if hanh_dong else x.action,
            "by": None if x.actor_user_id is None else {"id": x.actor_user_id, "name": x.actor_name_luc_do or ""},
            "detail": x.detail,
        })
    return ra


def mot_viec(db: Session, user: User, authz: AuthorizationService, viec_id: int) -> dict:
    repo = PhanViecRepository(db)
    cho = cho_dung(repo, user)
    v = viec_thay_duoc(repo, cho, viec_id)
    k = khau_theo_khoa(v.khau)
    mo = v.trang_thai in _MO
    mon: list[dict] = []
    if mo:  # món còn lại, đo ngay lúc mở
        con = k.do_con_lai(db, [v.nguon_id])[v.nguon_id].dong
        _ben, hang = repo.ben_va_hang(v.loai_nguon, [v.nguon_id])
        ten = dict(hang.get(v.nguon_id, []))
        cac_dong = v.dong_ids or list(con)
        mon = [{"id": d, "position": i, "name": ten.get(d, ""), "left": float(con[d])}
               for i, d in enumerate(cac_dong, start=1) if con.get(d, 0) > 0]
    la_chia = v.vai_id in cho.chia
    cua_toi = v.trang_thai == VIEC_DA_GIAO and v.nguoi_id == user.id
    cho_nhan = v.trang_thai == VIEC_CHO
    item = _the(db, user, authz, [v])[0]
    return {
        "item": item,
        "sourceStatus": repo.trang_thai_nguon(v.loai_nguon, v.nguon_id),
        "lines": mon,
        "history": _lich_su(db, v.id),
        "actions": {
            "create": (cua_toi or (cho_nhan and la_chia))
            and not item["missing"],
            "giveBack": cua_toi,
            "dispatch": mo and la_chia,
            "selfAssign": cho_nhan and la_chia,
            "split": cho_nhan and la_chia and k.tach_dong and len(mon) > 1,
            "claim": cho_nhan and (v.hang_cho == "nhan" or not chia_viec_bat()) and v.vai_id == user.role_id,
            "takeBack": mo and la_chia and not (cho_nhan and v.hang_cho == "chia"),
        },
    }


def nguoi_de_chia(db: Session, user: User, vai_id: int) -> dict:
    """Ô "Chia cho…": người đang giữ vai, kèm số việc họ đang làm."""
    repo = PhanViecRepository(db)
    if vai_id not in cho_dung(repo, user).chia:
        raise LoiPhanViec("khong_duoc", "Chỉ người chia việc làm được thao tác này.")
    _vai, nguoi = repo.vai_va_nguoi()
    cua_vai = [(i, ten) for i, ten, v in nguoi if v == vai_id]
    ids = [i for i, _t in cua_vai]
    mo = repo.dang_mo_theo_nguoi(ids) if cua_vai else {}
    truong = repo.truong_phong(ids) if cua_vai else set()
    chia = repo.nguoi_chia(vai_id)
    return {"people": [{"id": i, "name": ten, "open": mo.get(i, 0),
                        "role": "head" if i in truong else "dispatcher" if i in chia else "member"}
                       for i, ten in cua_vai]}


def cua_chung_tu(db: Session, user: User, authz: AuthorizationService, loai: str, nguon_id: int) -> dict:
    """Việc của một chứng từ nguồn, để đặt dải việc trên phiếu. Người gọi đã gác quyền xem chứng từ."""
    dang = set(_cac_khau())
    ds = [v for v in PhanViecRepository(db).viec_cua_nguon_doc(loai, nguon_id) if v.khau in dang]
    return {"items": _the(db, user, authz, ds)}


# --- đường đi của một chứng từ ----------------------------------------------------------------------


def tren_duong(db: Session, loai: str, ban_ghi_id: int) -> dict:
    """`work`, `pending`, `next` của tab Quy trình. Người gọi đã gác quyền xem chứng từ."""
    cac_loai = {k.loai_nguon for k in KHAU}
    if loai not in cac_loai:
        return {"work": [], "pending": [], "next": []}
    repo = PhanViecRepository(db)
    dang: dict[str, Khau] = {k.khoa: k for k in khau_dang_dung()}
    ds = [v for v in repo.viec_cua_nguon_doc(loai, ban_ghi_id) if v.khau in dang]
    nhan, cau_hinh = repo.nhan(), repo.khau()

    def buoc(loai_nguon: str) -> list[Khau]:
        return [k for k in dang.values()
                if k.loai_nguon == loai_nguon and k.loai_dich in nhan and cau_hinh.get(k.khoa, (True, None))[0]]

    pending = [] if ds else buoc(loai)
    sau = [(t, buoc(t)) for t in sorted({v.loai_dich for v in ds})]
    cac_vai = {v.vai_id for v in ds if v.vai_id is not None} | {n.vai_id for n in nhan.values()}
    vai = repo.ten_vai(sorted(cac_vai)) if cac_vai else {}
    ten = repo.ten_nguoi(sorted({v.nguoi_id for v in ds if v.nguoi_id is not None})) if ds else {}

    def don_vi(i: int | None) -> dict | None:
        return None if i is None else {"id": i, "title": vai.get(i, "")}

    def buoc_ra(ks: list[Khau]) -> list[dict]:
        return [{"stepId": k.khoa, "title": k.ten, "unit": don_vi(nhan[k.loai_dich].vai_id)} for k in ks]

    return {
        "work": [{
            "id": v.id, "title": dang[v.khau].ten, "status": TRANG_THAI[v.trang_thai], "unit": don_vi(v.vai_id),
            "assignee": None if v.nguoi_id is None else {"id": v.nguoi_id, "name": ten.get(v.nguoi_id, "")},
            "dueAt": _iso(v.han_luc), "doneAt": _iso(v.xong_luc), "arrivedAt": _iso(v.den_luc),
        } for v in ds],
        "pending": buoc_ra(pending),
        "next": [{"type": t, "steps": buoc_ra(ks)} for t, ks in sau if ks],
    }
