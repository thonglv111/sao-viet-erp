"""Tin chỉ kèm đích mở khi người đọc mở được màn đó (ô Xem của màn đích).

Một chỗ cho cả chuông lẫn Hộp thư, tin mới (`_dich`) lẫn tin cũ (`dich_cu`). Ngoại lệ: chứng từ duyệt mà
người đọc đang giữ việc hay đã gửi thì vẫn giữ đích, app mở ngăn chỉ xem của đúng chứng từ đó.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..repositories.duyet_repo import DuyetRepository
from ..schemas.chuong_thong_bao import ChuongDich

#: Kênh → các khoá quyền: Xem được một khoá là mở được màn đích.
_MAN: dict[str, tuple[str, ...]] = {
    k: (k,) for k in ("thu_mua", "luong", "nghi_phep", "tang_ca", "cham_cong", "bao_gia", "don_hang_ban",
                      "san_xuat", "xep_lich", "kho", "phieu_chi", "phieu_thu", "hoa_don_ban", "hoa_don_mua",
                      "ky_thuat_may", "phieu_bao_tri", "khach_hang", "thue_gia_cong", "giao_hang")
}
# Màn "Đơn mua hàng" của Kế toán đã gỡ: liên kết cũ mở đơn ở một trong các màn này.
_MAN["ke_toan"] = ("thu_mua", "phieu_chi", "cong_no_phai_tra")
# Màn mở từ ngăn một lượt chạy mà không kênh tin nào trỏ tới.
_MAN |= {"phieu_giao_hang": ("phieu_giao_hang",), "nhan_su": ("nhan_su",), "ho_so_cua_toi": ("self_service",)}

#: Tham số mở thẳng một chứng từ duyệt → các loại duyệt của chứng từ đó (khớp ngăn chỉ xem ở AppShell).
_CHUNG_TU: dict[str, tuple[str, ...]] = {
    "openQuoteId": ("bao_gia",),
    "openDonMuaId": ("don_mua_hang",),
    "openPhieuGiaoId": ("phieu_giao_hang",),
}


class LocDich:
    """Lọc đích của một loạt dòng cho MỘT người; câu hỏi quyền và "có liên quan không" nhớ lại."""

    def __init__(self, db: Session, authz, user) -> None:
        self.db, self.authz, self.user = db, authz, user
        self._lien_quan: dict[tuple[str, int], bool] = {}
        self._to: set[int] | None = None
        self._bo_phan: set[int] | None = None

    def __call__(self, dich: ChuongDich) -> ChuongDich:
        if dich.kenh is None or self._mo_man(dich):
            return dich
        giu = {k: v for k, v in dich.params.items()
               if k in _CHUNG_TU and any(self._co_lien_quan(loai, v) for loai in _CHUNG_TU[k])}
        return ChuongDich(kenh=dich.kenh, params=giu) if giu else ChuongDich()

    def _mo_man(self, dich: ChuongDich) -> bool:
        kenh = dich.kenh
        # Công của tôi, Phiếu lương của tôi: ô tự phục vụ, không đòi ô Xem màn quản lý.
        if dich.params.get("chamCongTab") in ("me", "my-timesheet") or dich.params.get("luongTab") == "phieu":
            return self.authz.can(self.user, "self_service", "read")
        if kenh == "duyet":  # mở ở Hộp thư; riêng tin thiếu người duyệt mở trang luồng
            return "quyTrinhLoai" not in dich.params or self.authz.can(self.user, "quy_trinh_duyet", "read")
        if kenh == "phan_viec":
            return True
        if kenh.startswith("to_sx_"):
            return int(kenh.removeprefix("to_sx_")) in self._to_xem()
        if kenh.startswith("ke_hoach_bp_"):
            return int(kenh.removeprefix("ke_hoach_bp_")) in self._bo_phan_xem()
        return any(self.authz.can(self.user, m, "read") for m in _MAN.get(kenh, ()))

    def _co_lien_quan(self, loai: str, ban_ghi_id: int) -> bool:
        khoa = (loai, ban_ghi_id)
        if khoa not in self._lien_quan:
            self._lien_quan[khoa] = bool(
                DuyetRepository(self.db).lien_quan_trong(self.user.id, loai, [ban_ghi_id]))
        return self._lien_quan[khoa]

    def _to_xem(self) -> set[int]:
        if self._to is None:
            from .quyen_to import VIEC_XEM, quyen_to_cua

            qt = quyen_to_cua(self.db, self.user)
            self._to = set(qt.tron[VIEC_XEM]) | set(qt.rieng[VIEC_XEM])
        return self._to

    def _bo_phan_xem(self) -> set[int]:
        if self._bo_phan is None:
            from .quyen_ke_hoach import bo_phan_duoc

            self._bo_phan = bo_phan_duoc(self.authz, self.user)
        return self._bo_phan
