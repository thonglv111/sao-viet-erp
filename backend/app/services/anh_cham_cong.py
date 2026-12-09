"""Ảnh khuôn mặt đi kèm lượt chấm công (spec 2026-12-08-cham-cong-khuon-mat-design).

Luật số một: ảnh KHÔNG BAO GIỜ chặn hay làm hỏng một lượt chấm. Mọi hàm ở đây nuốt lỗi của mình và
trả "không có", để người gọi vẫn ghi lượt.
"""
from __future__ import annotations

import base64
import logging
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import Session

from ..models.role import SCOPE_ALL
from ..repositories.employee_repo import EmployeeRepository
from ..storage import get_storage, make_key, url_from_key
from . import hang_doi
from .rbac_service import ACTION_VIEW_FACE, AuthorizationService

log = logging.getLogger(__name__)

#: Điện thoại gửi ảnh tối đa 640×640, ước 60 KB; quá mức này coi như không gửi.
KICH_THUOC_TOI_DA = 300 * 1024
#: Chờ kho tệp tối đa bấy nhiêu giây rồi bỏ ảnh, ghi lượt.
CHO_KHO_GIAY = 2.0
THU_MUC_ANH = "cham-cong-anh"
THU_MUC_MAU = "cham-cong-mau"

# Luồng riêng để ĐẶT ĐƯỢC HẠN CHỜ cho lời ghi kho tệp (boto3 tự chờ tới hàng chục giây). Kho treo thì
# các luồng này kẹt, lời ghi sau xếp hàng, hết hạn chờ bị huỷ — lượt chấm vẫn chỉ chậm thêm 2 giây.
_luong = ThreadPoolExecutor(max_workers=16, thread_name_prefix="anh-cham-cong")


def giai_ma(chuoi: str | None) -> bytes | None:
    """Base64 (không tiền tố `data:`) → byte JPEG. Sai base64, quá `KICH_THUOC_TOI_DA` hoặc không phải JPEG ⇒ None."""
    if not chuoi or len(chuoi) > (KICH_THUOC_TOI_DA + 2) // 3 * 4:
        return None
    try:
        du_lieu = base64.b64decode(chuoi, validate=True)
    except ValueError:
        return None
    if len(du_lieu) > KICH_THUOC_TOI_DA or not du_lieu.startswith(b"\xff\xd8\xff"):
        return None
    return du_lieu


def luu_anh(employee_id: int, du_lieu: bytes) -> str | None:
    """Ghi ảnh một lượt chấm, trả `/api/files/cham-cong-anh/<employee_id>/<tên>.jpg`.

    Chờ kho tệp tối đa `CHO_KHO_GIAY`; lỗi hoặc quá hạn trả None. Lời ghi quá hạn mà vẫn xong về sau
    thành tệp không ai trỏ tới, bộ dọn tệp mồ côi lo."""
    try:
        khoa, _ = make_key(THU_MUC_ANH, employee_id, "mat.jpg")
        viec = _luong.submit(get_storage().save, khoa, du_lieu, "image/jpeg")
        try:
            viec.result(timeout=CHO_KHO_GIAY)
        finally:
            viec.cancel()  # còn xếp hàng thì bỏ luôn; đã chạy / đã xong thì vô hại
    except Exception:  # noqa: BLE001 — kho tệp hỏng không được làm hỏng lượt chấm
        log.warning("Không lưu được ảnh chấm công của nhân viên %s", employee_id, exc_info=True)
        return None
    return url_from_key(khoa)


def gui_so_mat(db: Session, log_id: int) -> bool:
    """Gửi việc so mặt cho một lượt, trong savepoint: hàng đợi lỗi (vd chưa cài PGMQ) thì chỉ mất
    việc này, giao dịch ghi lượt vẫn commit được. Không tự commit."""
    try:
        with db.begin_nested():
            hang_doi.gui(db, hang_doi.HANG_KHUON_MAT, {"log_id": log_id})
    except Exception:  # noqa: BLE001
        log.exception("Không gửi được việc so mặt cho lượt chấm %s", log_id)
        return False
    return True


def duoc_xem_anh(db: Session, authz: AuthorizationService, user, employee_id: int) -> bool:
    """Ảnh của nhân viên `employee_id`: chính họ, hoặc người có `cham_cong:view_face` mà nhân viên đó
    nằm trong phạm vi dòng Chấm công."""
    employees = EmployeeRepository(db)
    cua_toi = employees.get_by_user_id(user.id)
    if cua_toi is not None and cua_toi.id == employee_id:
        return True
    if not authz.can(user, "cham_cong", ACTION_VIEW_FACE):
        return False
    pham_vi = authz.scope_for(user, "cham_cong") or "own"
    if pham_vi == SCOPE_ALL:
        return True
    return any(e.id == employee_id for e in employees.list_scoped_all(scope=pham_vi, actor=user))
