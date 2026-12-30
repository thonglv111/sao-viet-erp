"""Khai khâu (bật, hạn) và vai nhận việc. Lưu xong thì quét lại chứng từ còn dở. Không commit."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ...models.phan_viec import (
    CACH_AI_RANH, CACH_CHIA, CACH_MOT_NGUOI, PhanViecKhau, PhanViecKhauBan, PhanViecNhan,
)
from ...models.user import User
from ...phan_he import chia_viec_bat
from ...repositories.audit_repo import AuditLogRepository
from ...repositories.phan_viec_repo import PhanViecRepository
from . import may, nghe
from .khau import Khau, khau_dang_dung

CACH = {"dispatch": CACH_CHIA, "pool": CACH_AI_RANH, "direct": CACH_MOT_NGUOI}
_CACH_RA = {v: k for k, v in CACH.items()}


class LoiCauHinh(Exception):
    """`ma`: khong_thay, da_doi, khong_hop_le, nguoi_khong_hop_le."""

    def __init__(self, ma: str, thong_diep: str) -> None:
        super().__init__(thong_diep)
        self.ma = ma


def _da_doi() -> LoiCauHinh:
    return LoiCauHinh("da_doi", "Người khác vừa lưu cấu hình này. Tải lại rồi sửa tiếp.")


def _theo_dich() -> dict[str, Khau]:
    """Mỗi loại chứng từ phải lập đúng một khâu."""
    return {k.loai_dich: k for k in khau_dang_dung()}


def cac_khau(db: Session) -> dict:
    da_sua = PhanViecRepository(db).cac_khau_da_sua()
    ra = []
    for k in khau_dang_dung():
        dong, nd = da_sua.get(k.khoa, (None, {}))
        ra.append({
            "id": k.khoa, "title": k.ten, "source": k.loai_nguon, "target": k.loai_dich, "module": k.module_dich,
            "when": k.khi, "splitLines": k.tach_dong, "enabled": dong.bat if dong else True,
            "dispatchDueHours": nd.get("han_chia_gio"), "workDueHours": nd.get("han_lam_gio"),
            "version": dong.so_ban if dong else 0,
        })
    return {"steps": ra}


def luu_khau(db: Session, actor: User, khoa: str, *, bat: bool, han_chia: int | None, han_lam: int | None,
             ban: int) -> dict:
    k = next((x for x in khau_dang_dung() if x.khoa == khoa), None)
    if k is None:
        raise LoiCauHinh("khong_thay", "Không có khâu này.")
    repo = PhanViecRepository(db)
    dong = repo.khau_de_sua(khoa)
    if (dong.so_ban if dong else 0) != ban:
        raise _da_doi()
    if dong is None:
        dong = repo.luu(PhanViecKhau(khau=khoa, so_ban=0))
    dong.bat, dong.han_chia_gio, dong.han_lam_gio = bat, han_chia, han_lam
    dong.so_ban, dong.nguoi_sua_id = ban + 1, actor.id
    repo.luu(PhanViecKhauBan(khau_id=dong.id, so_ban=dong.so_ban, nguoi_luu_id=actor.id,
                             noi_dung={"han_chia_gio": han_chia, "han_lam_gio": han_lam}))
    AuditLogRepository(db).create(
        actor_user_id=actor.id, action="phan_viec_cau_hinh_khau", target=f"phan_viec_cau_hinh:{khoa}",
        detail=f"{k.ten}: {'bật' if bat else 'tắt'}, hạn chia {han_chia or 'không'} giờ, "
               f"hạn làm {han_lam or 'không'} giờ",
        commit=False)
    so, sot = nghe.quet(db, [k.loai_nguon]) if bat else (0, False)
    return {"version": dong.so_ban, "swept": so, "truncated": sot}


def _vai_du_o(repo: PhanViecRepository) -> dict[str, set[int]]:
    """`{loại chứng từ: các vai đủ ô để làm}`."""
    return {loai: set.intersection(*(repo.vai_co_o(*(o.split(":") if ":" in o else (k.module_dich, o)))
                                     for o in k.quyen_vai))
            for loai, k in _theo_dich().items()}


def nguoi_nhan(db: Session) -> dict:
    """Ai nhận từng loại chứng từ phải lập, chỗ đang hỏng, và danh sách vai để chọn."""
    repo = PhanViecRepository(db)
    nhan = repo.nhan()
    vai, nguoi = repo.vai_va_nguoi()
    du_o = _vai_du_o(repo)
    ten_vai = {i: ten for i, ten, _p in vai}
    ten_nguoi = {i: ten for i, ten, _v in nguoi}
    cua_vai: dict[int, list[dict]] = {}
    for i, ten, v in nguoi:
        cua_vai.setdefault(v, []).append({"id": i, "name": ten})
    truong = repo.nguoi_chia_nhieu(sorted({n.vai_id for n in nhan.values()}), lui=False) if nhan else {}
    modules = []
    for loai, k in _theo_dich().items():
        n = nhan.get(loai)
        canh_bao: list[str] = []
        if n is not None:
            giu = {p["id"] for p in cua_vai.get(n.vai_id, [])}
            if not giu:
                canh_bao.append("noHolder")
            elif chia_viec_bat() and n.cach == CACH_CHIA and not truong.get(n.vai_id):
                canh_bao.append("noHead")
            if n.cach == CACH_MOT_NGUOI and n.nguoi_id not in giu:
                canh_bao.append("assigneeGone")
            if n.vai_id not in du_o[loai]:
                canh_bao.append(k.canh_bao_vai)
            if k.vai_can_xem and any(n.vai_id not in repo.vai_co_o(m, "read") for m in k.vai_can_xem()):
                canh_bao.append(k.canh_bao_xem)
        modules.append({
            "type": loai, "source": k.loai_nguon, "title": k.ten, "module": k.module_dich,
            "version": n.so_ban if n else 0,
            "receiver": None if n is None else {
                "roleId": n.vai_id, "roleTitle": ten_vai.get(n.vai_id, ""), "mode": _CACH_RA[n.cach if chia_viec_bat() or n.cach != CACH_CHIA else CACH_AI_RANH],
                "assignee": None if n.nguoi_id is None else
                {"id": n.nguoi_id, "name": ten_nguoi.get(n.nguoi_id, "")},
            },
            "warnings": canh_bao,
        })
    dich = {k.module_dich for k in _theo_dich().values()}
    return {
        "modules": modules,
        "roles": [{"id": i, "title": ten, "department": phong, "people": cua_vai.get(i, []),
                   "mayCreate": sorted(t for t in _theo_dich() if i in du_o[t])}
                  for i, ten, phong in vai] if dich else [],
    }


def luu_nguoi_nhan(db: Session, actor: User, thay_doi: list[dict]) -> dict:
    """Mọi thay đổi một lượt, hỏng một cái thì không cái nào. `vai` rỗng là bỏ người nhận."""
    repo, nhat_ky = PhanViecRepository(db), AuditLogRepository(db)
    theo_dich = _theo_dich()
    vai, nguoi = repo.vai_va_nguoi()
    ten_vai = {i: ten for i, ten, _p in vai}
    du_o = _vai_du_o(repo)
    da_luu: list[str] = []
    for c in thay_doi:
        loai, vai_id, cach, nguoi_id = c["type"], c["role_id"], c["mode"], c["assignee_id"]
        k = theo_dich.get(loai)
        if k is None:
            raise LoiCauHinh("khong_thay", "Không có khâu nào lập loại chứng từ này.")
        dong = repo.nhan_de_sua(loai)
        if (dong.so_ban if dong else 0) != c["version"]:
            raise _da_doi()
        cu = ten_vai.get(dong.vai_id, "") if dong else None
        if vai_id is not None and cach == "dispatch" and not chia_viec_bat():
            raise LoiCauHinh("khong_hop_le", "Phần trưởng phòng chia việc đang tắt, chọn cách nhận khác.")
        if vai_id is None:
            if dong is None:
                continue
            repo.xoa(dong)
        else:
            if vai_id not in ten_vai:
                raise LoiCauHinh("khong_hop_le", "Không có vai này.")
            if vai_id not in du_o[loai]:
                raise LoiCauHinh("khong_hop_le", f"Vai {ten_vai[vai_id]} chưa lập được chứng từ của khâu "
                                                 f"{k.ten}. Bật quyền lập cho vai trước.")
            if cach == "direct" and not any(i == nguoi_id and v == vai_id for i, _t, v in nguoi):
                raise LoiCauHinh("nguoi_khong_hop_le", "Chọn một người đang giữ vai.")
            if dong is None:
                dong = PhanViecNhan(loai_chung_tu=loai, so_ban=0)
            dong.vai_id, dong.cach, dong.so_ban = vai_id, CACH[cach], c["version"] + 1
            dong.nguoi_id = nguoi_id if cach == "direct" else None
            dong.nguoi_sua_id = actor.id
            repo.luu(dong)
        moi = ten_vai.get(vai_id) if vai_id is not None else None
        nhat_ky.create(actor_user_id=actor.id, action="phan_viec_cau_hinh_nhan", target=f"phan_viec_cau_hinh:{loai}",
                       detail=f"{k.ten}: {cu or 'chưa ai'} sang {moi or 'không ai nhận'}", commit=False)
        da_luu.append(loai)
    for loai in da_luu:
        may.doi_nguoi_nhan(db, loai, actor.id)
    so, sot = nghe.quet(db, [theo_dich[x].loai_nguon for x in da_luu]) if da_luu else (0, False)
    return {"saved": da_luu, "swept": so, "truncated": sot}
