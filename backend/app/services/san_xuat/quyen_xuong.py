"""Quyền module "Sản xuất tại xưởng" (15/12/2026, chỉ In Hà Phương, phân hệ `san_xuat_tai_xuong`).

Khi cờ BẬT, việc ở xưởng không gác theo dòng quyền theo tổ (`quyen_to`) nữa mà theo MỘT module `san_xuat_xuong`
trong ma trận vai (quản đốc, kế toán do người quản trị tick, không cứng theo tên vai). Dùng lại bốn cột
`role_permissions` có sẵn, đổi nhãn ở ma trận:

    read            Xem
    update          Điều hành: Bắt đầu, Tạm dừng, Kết thúc, nhận/trả khuôn, đổi máy
    record_output   Ghi sản lượng (kèm giao sang bước sau, sửa số lần ghi)
    request         Xin vật tư (cấp, bổ sung, trả kho)
    manage_status   Đã xem lỗi KCS

Cổng của việc: `thuc_thi._gate` (service) và `deps.require_quyen_to` (router, cổng thô). Các cửa dùng chung hỏi
`quyen_to` (trả khuôn, ảnh sản xuất, người nhận thông báo) cũng ra kết quả theo module này. Cờ tắt thì
không có gì ở đây chạy và Sao Việt Nhật gác theo tổ như cũ.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ...models.user import User
from ...phan_he import SAN_XUAT_TAI_XUONG, tat
from ...repositories.rbac_repo import RoleRepository
from ..quyen_to import VIEC_KHO, VIEC_THUC_HIEN, VIEC_XAC_NHAN
from ..rbac_service import AuthorizationService

MODULE = "san_xuat_xuong"

DIEU_HANH = "update"
GHI_SAN_LUONG = "record_output"
XIN_VAT_TU = "request"
XEM_LOI_KCS = "manage_status"
XEM = "read"

_THONG_BAO_THIEU = {
    DIEU_HANH: "Bạn không có quyền Điều hành ở Sản xuất tại xưởng (Bắt đầu, Tạm dừng, Kết thúc)",
    GHI_SAN_LUONG: "Bạn không có quyền Ghi sản lượng ở Sản xuất tại xưởng",
    XIN_VAT_TU: "Bạn không có quyền Xin vật tư ở Sản xuất tại xưởng",
    XEM_LOI_KCS: "Bạn không có quyền đánh dấu đã xem lỗi KCS ở Sản xuất tại xưởng",
    XEM: "Bạn không có quyền xem Sản xuất tại xưởng",
}

# Việc của quyền theo tổ → hành động của module. Router cũ gác thô bằng tên việc theo tổ nên cần bảng này.
TU_VIEC_TO = {
    VIEC_THUC_HIEN: DIEU_HANH,
    VIEC_XAC_NHAN: GHI_SAN_LUONG,
    VIEC_KHO: XIN_VAT_TU,
    "read": XEM,
}


def dang_bat() -> bool:
    return not tat(SAN_XUAT_TAI_XUONG)


def _authz(db: Session) -> AuthorizationService:
    return AuthorizationService(RoleRepository(db))


def _user(db: Session, user) -> User | None:
    if isinstance(user, User):
        return user
    uid = getattr(user, "id", None)
    return db.get(User, uid) if uid is not None else None


def co_quyen(db: Session, user, hanh_dong: str) -> bool:
    u = _user(db, user)
    if u is None or not dang_bat():
        return False
    a = _authz(db)
    # Khai từng ô bằng chữ (không qua hằng) để guard `test_o_quyen_chet_tu_sinh` thấy service có hỏi.
    if hanh_dong == DIEU_HANH:
        return a.can(u, "san_xuat_xuong", "update")
    if hanh_dong == GHI_SAN_LUONG:
        return a.can(u, "san_xuat_xuong", "record_output")
    if hanh_dong == XIN_VAT_TU:
        return a.can(u, "san_xuat_xuong", "request")
    if hanh_dong == XEM_LOI_KCS:
        return a.can(u, "san_xuat_xuong", "manage_status")
    return a.can(u, "san_xuat_xuong", "read")


def gate(db: Session, user, hanh_dong: str) -> None:
    """PermissionError nếu người này không có ô `hanh_dong` của module."""
    if not co_quyen(db, user, hanh_dong):
        raise PermissionError(_THONG_BAO_THIEU[hanh_dong])


def quyen_tren_viec(db: Session, user) -> dict[str, bool]:
    """Cùng hình dạng `quyen_to.quyen_tren_viec` để giao diện dùng lại `chiTiet.quyen`, thêm `xem_loi_kcs`."""
    return {
        "run_order": co_quyen(db, user, DIEU_HANH),
        "confirm_output": co_quyen(db, user, GHI_SAN_LUONG),
        "warehouse": co_quyen(db, user, XIN_VAT_TU),
        "xem_loi_kcs": co_quyen(db, user, XEM_LOI_KCS),
    }


_COT = {DIEU_HANH: "can_update", GHI_SAN_LUONG: "can_record_output", XIN_VAT_TU: "can_request", XEM: "can_read"}


def nguoi_lam_duoc(db: Session, viec_to: str) -> list[int]:
    """Tài khoản làm được `viec_to` (tên việc của quyền theo tổ) khi cờ bật; màn xưởng không chia theo tổ."""
    return RoleRepository(db).user_ids_co_o(MODULE, _COT[TU_VIEC_TO[viec_to]])


def nguoi_nhan_ghi(db: Session) -> list[int]:
    """Tài khoản có ô Ghi sản lượng: người nhận thông báo bàn giao khi cờ bật (thay 'người Xác nhận của tổ')."""
    return RoleRepository(db).user_ids_co_o(MODULE, "can_record_output")
