"""Tin chuông của việc và lượt quét (bản gốc `server/assignment/notify.ts`, mục The sweep).

Tin ghi CÙNG giao dịch với lần việc đổi chỗ; SSE đẩy sau khi giao dịch ngoài cùng commit. Nội dung chỉ có tên
khâu, số chứng từ nguồn và lý do trả lại. `source_code` của tin mang đuôi `#<id việc>` để bấm vào mở đúng việc.
"""
from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from types import SimpleNamespace

from sqlalchemy.orm import Session

from ...models.phan_viec import CACH_CHIA, VIEC_CHO, VIEC_DA_GIAO, VIEC_HUY, PhanViec
from ...phan_he import chia_viec_bat
from ...realtime import hub
from ...repositories.audit_repo import AuditLogRepository
from ...repositories.module_notification_repo import ModuleNotificationRepository
from ...repositories.phan_viec_repo import PhanViecRepository
from ..thong_bao_man import KENH_VIEC, bao_nhieu, sau_commit
from .khau import KHAU, khau_theo_khoa

log = logging.getLogger(__name__)

CHO_CHIA = "phan_viec_cho_chia"
CHO_NHAN = "phan_viec_cho_nhan"
GIAO = "phan_viec_giao"
TRA = "phan_viec_tra"
CHIA_LAI = "phan_viec_chia_lai"
THU_LAI = "phan_viec_thu_lai"
HUY = "phan_viec_huy"
VE_HANG = "phan_viec_ve_hang"
HAN_CHIA = "phan_viec_qua_han_chia"
HAN_LAM = "phan_viec_qua_han"
LEN_TREN = "phan_viec_bao_tren"

#: Cờ trên phiên: đang đo lại hàng loạt vì đổi cấu hình, không rung chuông cho từng việc.
IM = "phan_viec_im"

_DANG_MO = (VIEC_CHO, VIEC_DA_GIAO)
#: Khâu phần mềm thường tự làm xong ngay sau khi sinh (đơn đủ cọc là tự lập lệnh): việc còn mở sau ngần này
#: mới báo "việc mới", do lượt quét gửi.
_DOI_TU_LAM = timedelta(minutes=2)
_BO_QUA_SAU = timedelta(days=1)


@contextmanager
def im_lang(db: Session) -> Iterator[None]:
    """Đổi cấu hình đụng hàng loạt việc cũ: số trên menu vẫn nhảy, chuông không rung từng cái."""
    truoc = db.info.get(IM, False)
    db.info[IM] = True
    try:
        yield
    finally:
        db.info[IM] = truoc


def _cat(chu: str, duoi: str = "") -> str:
    cho = 64 - len(duoi)
    return (chu if len(chu) <= cho else chu[:cho - 1] + "…") + duoi


def ma_tin(v: PhanViec, ly_do: str | None = None) -> str:
    chu = f"{khau_theo_khoa(v.khau).ten} {v.nguon_so}"
    if ly_do:
        chu += f", lý do: {ly_do}"
    return _cat(chu, f"#{v.id}")


def _tin_ve_hang(repo: PhanViecRepository, ve: list[tuple[PhanViec, int]]) -> list[tuple[str, set[int], str]]:
    """Việc của người nghỉ quay về hàng: mỗi người nhận một tin cho mỗi người vừa nghỉ, nhiều việc thì gộp.
    Hàng ai rảnh thì nhận báo cả vai lẫn người chia (như `enqueue` của bản gốc)."""
    gom: dict[tuple[int, int], list[PhanViec]] = {}
    for v, cu in ve:
        _, ai = _nguoi_cho(repo, v)
        if chia_viec_bat() and v.hang_cho != CACH_CHIA and v.vai_id is not None:
            ai = ai | repo.nguoi_chia(v.vai_id)
        for nguoi in ai - {None, cu}:
            gom.setdefault((nguoi, cu), []).append(v)
    ten = repo.ten_nguoi([cu for _, cu in gom])
    ds = []
    for (nguoi, cu), viec in sorted(gom.items(), key=lambda x: x[0]):
        ai_nghi = ten.get(cu, "người đã xóa")
        if len(viec) == 1:
            v = viec[0]
            ma = _cat(f"{khau_theo_khoa(v.khau).ten} {v.nguon_so} của {ai_nghi}", f"#{v.id}")
        else:
            ma = _cat(f"{len(viec)} việc của {ai_nghi}")
        ds.append((VE_HANG, {nguoi}, ma))
    return ds


def _nguoi_cho(repo: PhanViecRepository, v: PhanViec) -> tuple[str, set[int]]:
    """Tin "việc tới" theo chỗ việc đang nằm: người được giao, người chia, hoặc cả vai."""
    if v.trang_thai == VIEC_DA_GIAO:
        return GIAO, {v.nguoi_id}
    if v.vai_id is None:
        return CHO_CHIA, set()
    if chia_viec_bat() and v.hang_cho == CACH_CHIA:
        return CHO_CHIA, repo.nguoi_chia(v.vai_id)
    return CHO_NHAN, repo.nguoi_cua_vai(v.vai_id)


def _ghi(db: Session, ds: list[tuple[str, set[int], str]], actor_id: int | None) -> None:
    """`(loại tin, người nhận, mã)`. Người tự làm thì không nhận tin của chính mình."""
    bao_nhieu(db, kenh=KENH_VIEC, dong=[
        {"loai": loai, "nguoi_nhan": ai, "actor_id": actor_id, "ma": ma}
        for loai, nguoi, ma in ds for ai in sorted(nguoi - {None, actor_id})])


def _bao_man_doi(db: Session, vet: list) -> None:
    """Việc đổi chỗ (kể cả "Nhận", vốn không sinh tin) thì bảng đang mở của người liên quan đọc lại ngay.
    Sự kiện `duyet` chỉ làm mới, không rung chuông, không toast."""
    repo = PhanViecRepository(db)
    ai: set[int | None] = set()
    theo_vai: dict[int, set[int]] = {}
    for v, _hanh_dong, cu, _ly_do, _neu in vet:
        ai |= {v.nguoi_id, cu}
        if v.vai_id is not None:
            if v.vai_id not in theo_vai:
                chia = repo.nguoi_chia(v.vai_id) if chia_viec_bat() else set()
                theo_vai[v.vai_id] = repo.nguoi_cua_vai(v.vai_id) | chia
            ai |= theo_vai[v.vai_id]
    if nguoi := sorted(ai - {None}):
        sau_commit(db, lambda: hub.gui({"type": "duyet"}, nguoi=nguoi))


def theo_vet(db: Session, vet: list, actor_id: int | None) -> None:
    """Tin của những lần việc đổi chỗ vừa ghi lịch sử: `vet` là `(việc, hành động, người cũ, lý do, người
    nêu trong dòng lịch sử)`."""
    _bao_man_doi(db, vet)
    if db.info.get(IM):
        return
    repo, ds, ve = PhanViecRepository(db), [], []
    for v, hanh_dong, cu, ly_do, neu in vet:
        if hanh_dong == VE_HANG:  # người nêu là người không còn nhận được việc
            if v.trang_thai == VIEC_CHO and neu:
                ve.append((v, neu[0]))
            continue
        if hanh_dong in ("phan_viec_tach", "phan_viec_nhan", "phan_viec_xong"):
            continue
        if hanh_dong == "phan_viec_huy":
            trong = repo.nguoi_chia if chia_viec_bat() else repo.nguoi_cua_vai
            ai = {v.nguoi_id} if v.nguoi_id is not None else trong(v.vai_id) if v.vai_id else set()
            ds.append((HUY, ai, ma_tin(v)))
            continue
        if cu is not None and cu != v.nguoi_id:
            ds.append((CHIA_LAI if v.trang_thai == VIEC_DA_GIAO else THU_LAI, {cu}, ma_tin(v)))
        if hanh_dong == "phan_viec_thu_lai":
            continue
        if v.trang_thai not in _DANG_MO:  # sinh rồi xong ngay thì không rung chuông
            continue
        if hanh_dong == "phan_viec_sinh" and khau_theo_khoa(v.khau).bao_sau:
            continue
        loai, ai = _nguoi_cho(repo, v)
        if hanh_dong == "phan_viec_tra_lai":
            ds.append((TRA, ai, ma_tin(v, ly_do)))
        else:
            ds.append((loai, ai, ma_tin(v)))
    _ghi(db, ds + _tin_ve_hang(repo, ve), actor_id)


# --- lượt quét -------------------------------------------------------------------------------------


def _tung_cai(db: Session, viec_gi: str, ham: Callable[[], None]) -> None:
    """Mỗi việc một giao dịch: cái hỏng không kéo theo cái khác."""
    try:
        ham()
        db.commit()
    except Exception:  # noqa: BLE001 — lượt quét không được dừng giữa chừng
        db.rollback()
        log.exception("Lượt quét phân việc: hỏng ở %s, lượt sau thử lại", viec_gi)


def _vet_may(db: Session, v: PhanViec, hanh_dong: str, chu: str) -> None:
    AuditLogRepository(db).create_many(
        [{"actor_user_id": None, "action": hanh_dong, "target": f"phan_viec:{v.id}", "detail": chu}])


def _nhac(db: Session, viec_id: int, luc: datetime) -> None:
    repo = PhanViecRepository(db)
    v = repo.viec_khoa(viec_id)
    if v is None or v.trang_thai not in _DANG_MO or v.nhac_luc is not None or v.han_luc is None:
        return
    v.nhac_luc = luc
    cho = v.trang_thai == VIEC_CHO
    chia = cho and chia_viec_bat()
    trong = repo.nguoi_chia if chia else repo.nguoi_cua_vai
    ai = (trong(v.vai_id) if v.vai_id else set()) if cho else {v.nguoi_id}
    _ghi(db, [(HAN_CHIA if chia else HAN_LAM, ai, ma_tin(v))], None)
    _vet_may(db, v, "phan_viec_qua_han", "Quá hạn chia" if chia else "Quá hạn làm")


def _bao_tren(db: Session, viec_id: int, luc: datetime) -> None:
    repo = PhanViecRepository(db)
    v = repo.viec_khoa(viec_id)
    if v is None or v.trang_thai not in _DANG_MO or v.bao_cap_tren_luc is not None or v.bao_tiep_luc is None:
        return
    v.bao_cap_tren_luc, v.nhac_luc = luc, v.nhac_luc or luc
    cho = v.trang_thai == VIEC_CHO
    if v.vai_id is None or (cho and not chia_viec_bat()):  # không ai phải chia thì không gọi cấp trên
        ai = set()
    else:
        ai = repo.cap_tren(v.vai_id) if cho else repo.nguoi_chia(v.vai_id)
    _ghi(db, [(LEN_TREN, ai, ma_tin(v))], None)
    _vet_may(db, v, "phan_viec_bao_tren", "Quá hạn lâu, báo lên trên")


def _bao_viec_de_sau(db: Session, viec_id: int) -> None:
    repo = PhanViecRepository(db)
    v = repo.viec_khoa(viec_id)
    if v is None or v.trang_thai not in _DANG_MO:
        return
    loai, ai = _nguoi_cho(repo, v)
    ma = ma_tin(v)
    if not ModuleNotificationRepository(db).da_co(kenh=KENH_VIEC, loai=loai, ma=ma):
        _ghi(db, [(loai, ai, ma)], None)


def quet_han(db: Session, luc: datetime, gioi_han: int = 500) -> SimpleNamespace:
    """Mỗi phút: người nghỉ thì việc về hàng, đo lại chứng từ đo hỏng, báo việc để sau, nhắc hạn, báo lên
    trên. Mỗi loại tối đa `gioi_han` mỗi lượt. Tự commit, chỉ gọi trên phiên riêng của lượt quét."""
    from . import may, nghe

    repo = PhanViecRepository(db)
    for uid in may.nguoi_khong_con_giu_duoc(db, gioi_han):
        _tung_cai(db, f"người {uid}", lambda uid=uid: may.ve_hang_nguoi_roi(db, {uid}))
    _tung_cai(db, "đo lại", lambda: nghe.quet_do_lai(db))

    bao_sau = [k.khoa for k in KHAU if k.bao_sau]
    for i in repo.viec_cho_bao(bao_sau, luc - _BO_QUA_SAU, luc - _DOI_TU_LAM, gioi_han):
        _tung_cai(db, f"việc {i}", lambda i=i: _bao_viec_de_sau(db, i))

    nhac = repo.viec_qua_han(luc, gioi_han)
    for i in nhac:
        _tung_cai(db, f"việc {i}", lambda i=i: _nhac(db, i, luc))
    tren = repo.viec_toi_bao_tren(luc, gioi_han)
    for i in tren:
        _tung_cai(db, f"việc {i}", lambda i=i: _bao_tren(db, i, luc))
    return SimpleNamespace(nhac=nhac, bao_tren=tren)
