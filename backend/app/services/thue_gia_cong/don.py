"""ĐẶT NHÀ GIA CÔNG (spec 2026-11-13 §4.2, làm gọn 24/12/2026).

Mỗi việc một đơn, đặt là đặt luôn, không còn đơn nháp: hẹn về, đơn giá, huỷ đặt đều riêng từng việc.
Việc chỉ nằm trong tối đa MỘT dòng đơn sống. Đơn cũ nhiều dòng vẫn chạy: huỷ đặt chỉ huỷ dòng của
việc, hết dòng thì huỷ đơn. Đơn nháp cũ không tính là đã đặt; đặt lại thì gỡ việc khỏi đơn nháp."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from ...models.thue_gia_cong import KIEU_TRON_GOI, TgcDon, TgcDonDong
from ...repositories.audit_repo import AuditLogRepository
from ...repositories.document_sequence_repo import DocumentSequenceRepository
from ...repositories.don_vi_do_repo import DonViDoRepository
from ...repositories.thue_gia_cong_repo import ThueGiaCongRepository
from ..sequence_service import SequenceService
from . import TgcXungDot, chot, kiem_version, nhan_dv_chang, so_lieu, so_vi, thong_tin_lenh

_EPS = 1e-9


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uid(user) -> int | None:
    return getattr(user, "id", None)


def _tien(v) -> str:
    return f"{so_vi(round(float(v or 0)))}đ"


def _ngay(d) -> str:
    return f"{d:%d/%m/%Y}" if d else "chưa hẹn"


# --- Kiểm tra chung ----------------------------------------------------------------------
def _nha(repo: ThueGiaCongRepository, nha_cung_cap_id: int):
    s = repo.nha_gia_cong(nha_cung_cap_id)
    if s is None:
        raise ValueError("Nhà gia công này đã bị bỏ khỏi danh sách — chọn nhà khác, hoặc gõ lại tên ở ô "
                         "Nhà gia công để thêm lại.")
    return s


def _so_dong(x: dict) -> tuple[int, float, float]:
    try:
        viec_id = int(x["viec_id"])
        sl_dat = float(x["sl_dat"])
        don_gia = float(x.get("don_gia") or 0)
    except (KeyError, TypeError, ValueError):
        raise ValueError("Thiếu việc, số đặt hoặc đơn giá.")
    if sl_dat <= 0:
        raise ValueError("Số đặt phải lớn hơn 0.")
    if don_gia < 0:
        raise ValueError("Đơn giá không được âm.")
    return viec_id, sl_dat, don_gia


def _nhan_viec(repo: ThueGiaCongRepository, viec_id: int):
    """Khoá việc; đã đặt nhà khác ⇒ xung đột (người khác vừa đặt). Còn nằm trong đơn NHÁP cũ thì gỡ."""
    v = repo.khoa_viec(viec_id)
    if v is None:
        raise ValueError("Việc gia công không còn — tải lại danh sách.")
    dang = repo.dong_song_cua_nhieu_viec([viec_id]).get(viec_id)
    if dang is not None:
        dd, don = dang
        if don.dat_luc is not None:
            raise TgcXungDot(f"Việc \"{v.ten_viec}\" đã đặt {don.nha_cung_cap_ten} ({don.ma}) — tải lại "
                             "danh sách.")
        dd.huy_luc = _now()
        repo.db.flush()
        if not repo.dong_cua_don(don.id):
            don.huy_luc, don.ly_do_huy = dd.huy_luc, "Việc trong đơn nháp đã đặt lại"
        don.version += 1
        repo.db.flush()
    return v


def _bao_nhu_cau_doi() -> None:
    """Cờ cấp giấy đổi thì nhu cầu giấy của lệnh đổi theo (Kế hoạch vật tư nạp lại)."""
    from .tron_goi import _bao_nhu_cau_doi as bao

    bao()


def _doi_cap_giay(v, cap: bool | None) -> bool:
    """Chọn "xưởng cấp giấy / nhà gia công tự lo" của việc TRỌN GÓI lúc đặt. Trả True khi có đổi."""
    if cap is None or v.kieu != KIEU_TRON_GOI or bool(v.xuong_cap_giay) == bool(cap):
        return False
    v.xuong_cap_giay = bool(cap)
    v.version = int(v.version or 0) + 1
    return True


# --- Đặt / sửa / huỷ đặt ------------------------------------------------------------------
def tao(db: Session, *, user, nha_cung_cap_id: int, ngay_dat: date, ngay_hen_ve: date | None = None,
        ghi_chu: str | None = None, dong: list[dict], sau: list | None = None) -> TgcDon:
    """Đặt MỘT đơn. Màn gọi mỗi việc một đơn (`thao_tac.dat_nha`)."""
    repo = ThueGiaCongRepository(db)
    nha = _nha(repo, nha_cung_cap_id)
    if not dong:
        raise ValueError("Chọn ít nhất một việc để đặt nhà gia công.")
    if ngay_hen_ve and ngay_hen_ve < ngay_dat:
        raise ValueError("Ngày hẹn về không được trước ngày đặt.")
    cap = [_so_dong(x) for x in dong]
    if len({c[0] for c in cap}) != len(cap):
        raise ValueError("Một việc chỉ được đặt một lần.")
    theo_id = {vid: _nhan_viec(repo, vid) for vid, _, _ in sorted(cap)}
    uid, luc = _uid(user), _now()
    don = TgcDon(
        ma=SequenceService(DocumentSequenceRepository(db)).generate_code("tgc_don"),
        nha_cung_cap_id=nha.id, nha_cung_cap_ten=nha.ten, ngay_dat=ngay_dat, ngay_hen_ve=ngay_hen_ve,
        ghi_chu=(ghi_chu or "").strip() or None, created_by=uid, dat_luc=luc, dat_boi_id=uid,
    )
    db.add(don)
    db.flush()
    for i, (vid, sl_dat, don_gia) in enumerate(cap):
        db.add(TgcDonDong(don_id=don.id, viec_id=vid, sl_dat=sl_dat, don_gia=don_gia,
                          don_vi=theo_id[vid].don_vi, thu_tu=i))
    db.flush()
    gui = {int(x["viec_id"]): x.get("xuong_cap_giay") for x in dong}
    doi_giay = [v for vid, v in theo_id.items() if _doi_cap_giay(v, gui.get(vid))]
    nk = _ten_nhat_ky(db, theo_id.values())
    ten_dv = DonViDoRepository(db).ten_theo_ma()
    cau = "; ".join(
        f"{nk[vid]} {_tien(gia)}/{nhan_dv_chang(ten_dv, theo_id[vid].don_vi or '')}".rstrip("/")
        + (", xưởng cấp giấy" if theo_id[vid].kieu == KIEU_TRON_GOI and theo_id[vid].xuong_cap_giay else "")
        for vid, _, gia in cap)
    AuditLogRepository(db).create(
        actor_user_id=uid, action="tgc_don_dat", target=f"tgc_don:{don.id}",
        detail=f"Đặt {nha.ten} ({don.ma}): {cau}. Hẹn về {_ngay(ngay_hen_ve)}"[:500], commit=False)
    chot(db, sau, *([_bao_nhu_cau_doi] if doi_giay else []))
    return don


def sua_viec(db: Session, *, user, don_dong_id: int, expected_version: int | None, don_gia: float,
             ngay_hen_ve: date | None, sau: list | None = None) -> TgcDon:
    """Sửa đơn giá, hẹn về của một việc đã đặt. Giá là giá CỦA VIỆC: áp cho cả các lần nhận chưa có
    phiếu chi; lần đã trả tiền giữ giá cũ."""
    repo = ThueGiaCongRepository(db)
    dd = repo.dong_don(don_dong_id)
    don = repo.khoa_don(dd.don_id) if dd is not None else None
    if don is None or don.huy_luc is not None or dd.huy_luc is not None:
        raise ValueError("Việc này không còn đặt nhà gia công — tải lại danh sách.")
    kiem_version(don, expected_version, "Việc gia công")
    if dd.hoan_tat_luc is not None and not repo.phieu_nhan_cho_tra_cua_dong([dd.id]):
        raise ValueError("Việc đã xong, không còn tiền chờ trả — không sửa được nữa.")
    if don_gia < 0:
        raise ValueError("Đơn giá không được âm.")
    if ngay_hen_ve and ngay_hen_ve < don.ngay_dat:
        raise ValueError("Ngày hẹn về không được trước ngày đặt.")
    ten = _ten_nhat_ky(db, [repo.viec(dd.viec_id)]).get(dd.viec_id, "")
    thay: list[str] = []
    if ngay_hen_ve != don.ngay_hen_ve:
        thay.append(f"hẹn về {_ngay(don.ngay_hen_ve)} → {_ngay(ngay_hen_ve)}")
        don.ngay_hen_ve = ngay_hen_ve
    if abs(float(dd.don_gia or 0) - don_gia) > _EPS:
        thay.append(f"đơn giá {_tien(dd.don_gia)} → {_tien(don_gia)}")
        dd.don_gia = don_gia
        nhan = repo.nhan_dong_song([dd.id])
        da_tra = repo.phieu_chi_song_cua_phieu_nhan({x.phieu_id for x in nhan})
        for x in nhan:
            if x.phieu_id not in da_tra:
                x.don_gia = don_gia
    if thay:
        don.version += 1
        AuditLogRepository(db).create(actor_user_id=_uid(user), action="tgc_don_sua", target=f"tgc_don:{don.id}",
                                      detail=f"Sửa {ten} ở {don.nha_cung_cap_ten}: {'; '.join(thay)}"[:500],
                                      commit=False)
    chot(db, sau)
    return don


def huy_viec(db: Session, *, user, don_dong_id: int, expected_version: int | None, ly_do: str,
             sau: list | None = None) -> TgcDon:
    """Huỷ đặt: việc về Chưa đặt. Còn lần mang đi / nhận về thì chặn — huỷ các lần đó trước."""
    repo = ThueGiaCongRepository(db)
    dd = repo.dong_don(don_dong_id)
    don = repo.khoa_don(dd.don_id) if dd is not None else None
    if don is None or don.huy_luc is not None or dd.huy_luc is not None:
        raise ValueError("Việc này không còn đặt nhà gia công — tải lại danh sách.")
    kiem_version(don, expected_version, "Việc gia công")
    ly_do = (ly_do or "").strip()
    if len(ly_do) < 3:
        raise ValueError("Ghi lý do huỷ (ít nhất 3 ký tự).")
    s = so_lieu.cua_dong(db, [dd])[dd.id]
    if s["co_giao"] or s["co_nhan"] or dd.hoan_tat_luc is not None:
        raise ValueError("Việc đã mang hàng đi hoặc đã nhận về — huỷ các lần đó trước rồi mới huỷ đặt.")
    ten = _ten_nhat_ky(db, [repo.viec(dd.viec_id)]).get(dd.viec_id, "")
    luc, uid = _now(), _uid(user)
    dd.huy_luc = luc
    db.flush()
    if not repo.dong_cua_don(don.id):
        don.huy_luc, don.huy_boi_id, don.ly_do_huy = luc, uid, ly_do[:500]
    don.version += 1
    AuditLogRepository(db).create(
        actor_user_id=uid, action="tgc_don_huy", target=f"tgc_don:{don.id}",
        detail=f"Huỷ đặt {ten} ở {don.nha_cung_cap_ten} ({don.ma}). Lý do: {ly_do}"[:500], commit=False)
    chot(db, sau)
    return don


def _ten_nhat_ky(db: Session, viecs) -> dict[int, str]:
    """Tên việc kèm mã lệnh (hoặc bài ghép) cho câu nhật ký — hai lệnh cùng thuê "Gia công trọn gói"
    thì người đọc vẫn biết dòng nào."""
    viecs = [v for v in viecs if v is not None]
    repo = ThueGiaCongRepository(db)
    lenh = thong_tin_lenh.cua_viec(db, viecs)
    out = {}
    for v in viecs:
        if v.bai_ghep_id:
            bg = repo.bai_ghep(v.bai_ghep_id)
            kem = bg.ma if bg else None
        else:
            kem = ", ".join(l["lsx_ma"] for l in lenh.get(v.id, []) if l.get("lsx_ma")) or None
        out[v.id] = f"{v.ten_viec} ({kem})" if kem else v.ten_viec
    return out


def goi_y_don_gia(db: Session, nha_cung_cap_id: int, ten_viec: str) -> float | None:
    return ThueGiaCongRepository(db).don_gia_lan_truoc(nha_cung_cap_id, ten_viec)
