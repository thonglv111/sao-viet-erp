"""Danh sách người cho dải ghi sản lượng từng người ở màn Sản xuất tại xưởng (17/12/2026, chỉ In Hà
Phương: bật cả `san_xuat_tai_xuong` lẫn `san_luong_tung_nguoi`).

Bày sẵn (`san`) = người thuộc tổ của công đoạn và các tổ con, cộng người đã có tên ở lần ghi trước của
chính công việc này. Người khác trong khối sản xuất đi cùng danh sách với `san = False` cho nút Thêm
người. Người nghỉ xét theo NGÀY LÀM trên tờ giấy:
đã nghỉ việc / chưa vào làm thì không trả về, nghỉ khác thì trả kèm lý do và đứng nguyên chỗ. Không trả gì ngoài mã, tên, tổ."""
from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from ...repositories.employee_repo import EmployeeRepository
from ...repositories.org_scope import dept_subtree_ids
from ...repositories.rbac_repo import DepartmentRepository
from ...repositories.san_xuat_batch_nguoi_repo import SanXuatBatchNguoiRepository
from ...repositories.san_xuat_san_luong_repo import SanXuatSanLuongRepository
from ..gio_xuong import ve_gio_xuong
from ...van_ban import khoa_ten
from . import quyen_xuong
from .nguoi_ghi import ghi_tung_nguoi_o_xuong, ly_do_nghi_ngay
from .thuc_thi import _moc

# Đã ra khỏi biên chế ở ngày làm: không trả về, kể cả người từng ghi ở công việc.
_NGOAI_HAN = ("Đã nghỉ việc", "Chưa vào làm")


class KhongCo(Exception):
    """Cửa không tồn tại với bản cài này, hoặc không thấy công việc (404)."""


def _khoa_xep(x: dict) -> tuple:
    """Người của tổ trước, người tổ khác sau; trong nhóm theo tên gọi. Nghỉ hay không không đổi chỗ."""
    return (x["to_khac"], khoa_ten(x["ho_ten"]), x["ma"] or "", x["employee_id"])


def _cac_to(db: Session, department_id: int | None) -> set[int] | None:
    return set(dept_subtree_ids(db, department_id)) if department_id is not None else None


def _dong(db: Session, emps: list, to: set[int] | None, ngay: date, san: bool) -> list[dict]:
    """Hồ sơ thành dòng danh sách: bỏ người ngoài biên chế ở `ngay`, xếp đúng thứ tự."""
    ten_phong = {d.id: d.name for d in DepartmentRepository(db).list_all()}
    nghi = ly_do_nghi_ngay(db, {e.id for e in emps}, ngay)
    return sorted(
        (
            {
                "employee_id": e.id,
                "ma": e.code,
                "ho_ten": e.full_name,
                "to_ten": ten_phong.get(e.department_id),
                "san": san,
                "to_khac": to is not None and e.department_id not in to,
                "nghi": nghi[e.id],
            }
            for e in emps
            if nghi[e.id] not in _NGOAI_HAN
        ),
        key=_khoa_xep,
    )


def nguoi_bay_san(db: Session, *, department_id: int | None, cong_viec_id: int | None, ngay: date) -> list[dict]:
    """Người bày sẵn: tổ của công đoạn và tổ con, cộng người đã có tên ở lần ghi trước của công việc.
    Không gác quyền, không hỏi cờ hay trạng thái bước: phiếu công nghệ in giấy dùng lại hàm này."""
    to = _cac_to(db, department_id)
    tung_ghi = SanXuatBatchNguoiRepository(db).nguoi_tung_ghi(cong_viec_id) if cong_viec_id is not None else set()
    emps = EmployeeRepository(db).cua_phong_hoac_id(to or set(), tung_ghi)
    return _dong(db, emps, to, ngay, san=True)


def danh_sach(db: Session, user, cong_viec_id: int, ngay: date) -> dict:
    """{co_to, nguoi: [{employee_id, ma, ho_ten, to_ten, san, to_khac, nghi}]}."""
    if not ghi_tung_nguoi_o_xuong():
        raise KhongCo("Bản cài này không ghi sản lượng từng người.")
    quyen_xuong.gate(db, user, quyen_xuong.GHI_SAN_LUONG)
    cv = SanXuatSanLuongRepository(db).cong_viec(cong_viec_id)
    if cv is None:
        raise KhongCo("Không tìm thấy công việc.")
    if ngay > ve_gio_xuong(_moc()).date():
        raise ValueError("Ngày làm không được sau hôm nay.")

    san = nguoi_bay_san(db, department_id=cv.department_id, cong_viec_id=cv.id, ngay=ngay)
    to = _cac_to(db, cv.department_id)
    khoi = {d.id for d in DepartmentRepository(db).production_departments(fallback_all=False)} | (to or set())
    co_roi = {n["employee_id"] for n in san}
    khac = [e for e in EmployeeRepository(db).cua_phong_hoac_id(khoi, set()) if e.id not in co_roi]
    return {"co_to": to is not None, "nguoi": san + _dong(db, khac, to, ngay, san=False)}
