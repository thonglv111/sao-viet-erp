"""Chấm đỏ thanh bên = "có bản ghi mới kể từ lần mở màn trước" (chủ chốt 29/09/2026).

MỘT điểm ghi (`bao`) cho mọi module + MỘT lượt hỏi (`trang_thai`) cho cả thanh bên — thay ~15 lượt
đếm riêng (có lượt duyệt cả kho/lệnh bằng Python). Kênh = khoá module RBAC của màn; tổ SX dùng
`to_sx_<id>`. Bảng kênh: docs/superpowers/plans/2026-09-29-cham-do-ban-ghi-moi.md.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable

from sqlalchemy import event
from sqlalchemy.orm import Session

from ..models.role import SCOPE_ALL, SCOPE_DEPARTMENT
from ..phan_he import SAN_XUAT_TAI_XUONG, tat
from ..realtime import hub
from ..repositories.module_notification_repo import DieuKienKenh, ModuleNotificationRepository
from ..repositories.org_scope import dept_subtree_ids

# Kênh tĩnh → các ô quyền (ngoài Xem) mà một dòng phát rộng của kênh có thể đòi. Ô của MÀN KHÁC
# ghi dạng `khoá:việc` (đơn chờ cọc báo người có Phiếu thu → Tạo, 13/10/2026).
KENH: dict[str, tuple[str, ...]] = {
    "thu_mua": (),
    "ke_toan": (),
    # Không ô duyệt nào phát rộng: người duyệt đơn được báo đích danh (`bao_nguoi_giu_viec`).
    "luong": (),
    "nghi_phep": (),
    "tang_ca": (),
    "cham_cong": (),
    "bao_gia": (),
    "don_hang_ban": ("phieu_thu:create",),
    # Đơn mới vào hàng chờ chỉ báo người có ô Giao đơn (08/11/2026).
    "san_xuat": ("reassign",),
    "xep_lich": (),
    "kho": (),
    # Hàng việc tiền của đơn bán (17/10/2026): chấm cho người LẬP được phiếu — "Đơn hàng chờ thu"
    # ở Phiếu thu, "Chờ trả lại khách" ở Phiếu chi.
    "phieu_chi": ("create",),
    "phieu_thu": ("create",),
    # Hàng chờ "đã giao chưa ghi chứng từ" (04/12/2026): chấm không số, thấy bản ghi là đã xem.
    "hoa_don_ban": (),
    # Hàng chờ "Đã nhận chưa có hóa đơn" của Hóa đơn mua (04/12/2026): cũng chấm không số.
    "hoa_don_mua": (),
    "ky_thuat_may": (),
    "phieu_bao_tri": (),
    "khach_hang": (),
    "thue_gia_cong": (),
}
TIEN_TO_TO = "to_sx_"


def kenh_to(department_id: int) -> str:
    return f"{TIEN_TO_TO}{int(department_id)}"


# Tin của quy trình duyệt luôn đích danh nên không gắn ô quyền của màn nào (không nằm trong KENH).
KENH_DUYET = "duyet"
# Tin phân việc, cũng đích danh.
KENH_VIEC = "phan_viec"
# Đuôi `source_code` của dòng chỉ để bật chấm đỏ menu: chuông và Hộp thư không hiện.
DUOI_CHI_CHAM = "#cham"


def _chay_sau_commit(session: Session) -> None:
    # Nhả điểm lưu (savepoint) cũng gọi `after_commit`: lúc đó dữ liệu chưa thật sự lên.
    if session.in_nested_transaction():
        return
    cho = session.info.get("sau_commit", [])
    while cho:
        cho.pop(0)()


def _bo_cho_commit(session: Session) -> None:
    session.info.get("sau_commit", []).clear()


def sau_commit(db: Session, ham: Callable[[], None]) -> None:
    """Chạy `ham` sau khi giao dịch NGOÀI CÙNG commit; rollback thì bỏ."""
    cho = db.info.get("sau_commit")
    if cho is None:
        cho = db.info["sau_commit"] = []
        event.listen(db, "after_commit", _chay_sau_commit)
        event.listen(db, "after_rollback", _bo_cho_commit)
    cho.append(ham)


def bao_nhieu(db: Session, *, kenh: str, dong: list[dict]) -> None:
    """Nhiều tin đích danh trong một câu chèn, đi chung giao dịch đang mở. Mỗi phần tử: `loai`,
    `nguoi_nhan`, `actor_id`, `ma`."""
    if not dong:
        return
    if not kenh_hop_le(kenh):
        raise ValueError(f"Kênh thông báo không hợp lệ: {kenh!r}")
    ModuleNotificationRepository(db).create_nhieu([
        {"channel": kenh, "event_type": d["loai"], "actor_user_id": d["actor_id"],
         "recipient_user_id": d["nguoi_nhan"], "source_code": d["ma"]}
        for d in dong
    ])
    nguoi = sorted({d["nguoi_nhan"] for d in dong})
    sau_commit(db, lambda: hub.gui({"type": "thong_bao_man", "kenh": kenh}, nguoi=nguoi))


def kenh_hop_le(kenh: str) -> bool:
    from .quyen_ke_hoach import la_khoa_ke_hoach

    if kenh in KENH or kenh in (KENH_DUYET, KENH_VIEC):
        return True
    if la_khoa_ke_hoach(kenh):  # mục Kế hoạch của một bộ phận (08/11/2026)
        return True
    return kenh.startswith(TIEN_TO_TO) and kenh[len(TIEN_TO_TO):].isdigit()


def bao(
    db: Session,
    *,
    kenh: str,
    loai: str,
    actor_id: int | None,
    nguoi_nhan: int | Iterable[int] | None = None,
    quyen: str | None = None,
    phong_id: int | None = None,
    ma: str | None = None,
    chi_mot_lan: bool = False,
    commit: bool = True,
) -> int:
    """Ghi thông báo + đẩy SSE `thong_bao_man`. Trả số dòng đã ghi.

    `nguoi_nhan` None = phát rộng theo quyền; một id hoặc danh sách = đích danh (danh sách rỗng ⇒
    không ai, không ghi gì). `commit=True`: gọi SAU khi nghiệp vụ đã commit. `commit=False`: dòng đi
    chung giao dịch đang mở, SSE chỉ bắn khi giao dịch đó commit (bắn trước là báo một việc còn có
    thể rollback)."""
    if not kenh_hop_le(kenh):
        raise ValueError(f"Kênh thông báo không hợp lệ: {kenh!r}")
    if quyen is not None and quyen not in KENH.get(kenh, ()):
        raise ValueError(f"Kênh {kenh!r} không khai ô quyền {quyen!r}")
    repo = ModuleNotificationRepository(db)
    if chi_mot_lan and repo.da_co(kenh=kenh, loai=loai, ma=ma):
        return 0
    if nguoi_nhan is None:
        ds: list[int | None] = [None]
    elif isinstance(nguoi_nhan, int):
        ds = [nguoi_nhan]
    else:
        ds = sorted({int(u) for u in nguoi_nhan if u is not None})
        if not ds:
            return 0
    for uid in ds:
        repo.create(
            channel=kenh, event_type=loai, actor_user_id=actor_id, recipient_user_id=uid,
            source_code=ma, required_action=quyen, department_id=phong_id, commit=False,
        )

    su_kien = {"type": "thong_bao_man", "kenh": kenh}

    def _day() -> None:
        if ds == [None]:
            if kenh.startswith(TIEN_TO_TO):
                hub.gui(su_kien, to=[int(kenh[len(TIEN_TO_TO):])])
            else:
                hub.gui(su_kien, quyen=[kenh])
        else:
            hub.gui(su_kien, nguoi=[u for u in ds if u is not None])

    if commit:
        db.commit()
        _day()
    else:
        sau_commit(db, _day)
    return len(ds)


def bao_nguoi_giu_viec(
    db: Session, *, kenh: str, o_mo_man: str, loai_tin: str, loai_duyet: str, ban_ghi_ids: list[int],
    actor_id: int | None, ma: Callable[[list[int]], str],
) -> None:
    """Chấm đỏ màn nghiệp vụ khi có đơn chờ duyệt: chỉ người ĐANG GIỮ VIỆC mà mở được tab đơn chờ
    (Xem màn + ô `o_mo_man`). Người giữ việc không có ô đó duyệt ở Công việc và Hộp thư, ở đó đã có số.
    `ma` dựng mã tin từ các đơn mà người nhận đang giữ."""
    from ..repositories.duyet_repo import DuyetRepository
    from ..repositories.rbac_repo import RoleRepository
    from ..repositories.user_repo import UserRepository
    from .rbac_service import AuthorizationService

    theo_nguoi: dict[int, list[int]] = {}
    for ban_ghi, (ds, _) in DuyetRepository(db).dang_giu(loai_duyet, ban_ghi_ids).items():
        for uid in ds:
            theo_nguoi.setdefault(uid, []).append(ban_ghi)
    authz, users = AuthorizationService(RoleRepository(db)), UserRepository(db)
    for uid, don in theo_nguoi.items():
        u = users.get_by_id(uid)
        if u is not None and authz.can(u, kenh, "read") and authz.can(u, kenh, o_mo_man):
            bao(db, kenh=kenh, loai=loai_tin, actor_id=actor_id, nguoi_nhan=uid, ma=ma(sorted(don)))


def dieu_kien_cua(db: Session, authz, user) -> list[DieuKienKenh]:
    """Luật "người này được thấy dòng phát rộng nào" — MỘT nguồn cho chấm đỏ thanh bên và quả chuông."""
    from .quyen_to import VIEC_XEM, quyen_to_cua

    cay: tuple[int, ...] | None = None

    def _cay() -> tuple[int, ...]:
        nonlocal cay
        if cay is None:
            cay = tuple(dept_subtree_ids(db, user.department_id)) if user.department_id else ()
        return cay

    authz.nap_ca_ma_tran(user)  # 15 kênh × can/scope_for: một câu thay vì mỗi kênh một câu
    dk: list[DieuKienKenh] = []
    for kenh, cac_quyen in KENH.items():
        if not authz.can(user, kenh, "read"):
            continue
        pv = authz.scope_for(user, kenh) or "own"
        phong = None if pv == SCOPE_ALL else (_cay() if pv == SCOPE_DEPARTMENT else ())
        for q in (None, *cac_quyen):
            if q is None or authz.can(user, *(q.split(":", 1) if ":" in q else (kenh, q))):
                dk.append(DieuKienKenh(kenh=kenh, quyen=q, phong_ids=phong))
    # Bật Sản xuất tại xưởng thì không còn màn Việc của tổ: chấm ở kênh tổ dẫn tới màn đã ẩn nên không trả.
    if user.role_id is not None and tat(SAN_XUAT_TAI_XUONG):
        qt = quyen_to_cua(db, user)
        for to_id in sorted(qt.tron[VIEC_XEM] | qt.rieng[VIEC_XEM]):
            dk.append(DieuKienKenh(kenh=kenh_to(to_id), quyen=None, phong_ids=None))
    from .quyen_ke_hoach import bo_phan_duoc, khoa_ke_hoach

    for bp in sorted(bo_phan_duoc(authz, user)):
        dk.append(DieuKienKenh(kenh=khoa_ke_hoach(bp), quyen=None, phong_ids=None))
    return dk


def trang_thai(db: Session, authz, user) -> dict[str, dict]:
    """Tóm tắt chấm đỏ của người gọi: `{kenh: {"id","loai","ma"}}` — chỉ kênh đang có bản ghi mới."""
    return ModuleNotificationRepository(db).moi_nhat(user.id, dieu_kien_cua(db, authz, user))
