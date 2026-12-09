"""Tự xoá ảnh chấm công theo hạn (spec 2026-12-08-cham-cong-khuon-mat-design, "Lưu và xoá ảnh").

Hạn tính từ giờ chấm: ảnh đúng mặt (và `khong_chac`, `cho`, `loi`) 45 ngày; ảnh `khong_dung`,
`khong_ro` và ảnh của lượt đã bỏ 12 tháng. Ảnh mẫu cùng vector xoá khi nhân viên nghỉ việc. Chỉ đụng
ảnh: kết quả so mặt và công của lượt giữ nguyên. Cờ `khuon_mat` tắt vẫn dọn ảnh đã có.

`Storage.delete` NUỐT mọi lỗi, nên "đã xoá" chỉ tin khi hỏi lại `ton_tai` thấy không còn (kho sập thì
`ton_tai` ném lỗi). Chưa chắc thì giữ `anh_url` để hôm sau xoá tiếp.

Bản sao lưu còn giữ tệp đã xoá thêm `BACKUP_GIU_NGAY` ngày (`deploy/backup/khoi-phuc.md`).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.orm import Session

from ..models.attendance import (
    MAT_KHONG_DUNG, MAT_KHONG_RO, MAT_NGHI_GIA, AttendanceLog, EmployeeKhuonMat,
)
from ..models.employee import STATUS_RESIGNED, Employee
from ..repositories.loc_danh_sach import VN_TZ
from ..storage import Storage, key_from_url
from .anh_cham_cong import THU_MUC_ANH
from .anh_nho import CO_CHO_PHEP, khoa_anh_nho

log = logging.getLogger(__name__)

GIU_NGAN = timedelta(days=45)
GIU_DAI = timedelta(days=365)
KET_QUA_GIU_DAI = (MAT_KHONG_DUNG, MAT_NGHI_GIA, MAT_KHONG_RO)
#: Số ảnh XOÁ ĐƯỢC tối đa một lượt. Ảnh lỗi không tính vào đây, nên không chiếm mất suất của ảnh sau.
TRAN_MOI_LUOT = 500
#: Đọc, xoá tệp, ghi DB theo từng lô nhỏ — không giữ giao dịch trong lúc chờ kho tệp.
LO = 50


def don_anh_cham_cong(db: Session, store: Storage, bay_gio: datetime) -> dict:
    """Một lượt dọn. `bay_gio` là giờ UTC có múi. Trả số ảnh lượt, ảnh mẫu đã xoá và số ảnh lỗi."""
    dem = {"anh_luot": 0, "anh_mau": 0, "loi": 0}
    _don(db, store, dem, "anh_mau", _lo_anh_mau(bay_gio), _bo_dong_mau)
    _don(db, store, dem, "anh_luot", _lo_anh_luot(bay_gio),
         _bo_duong_dan_luot)
    if any(dem.values()):
        log.info("don anh cham cong: xoa %d anh luot, %d anh mau; loi %d",
                 dem["anh_luot"], dem["anh_mau"], dem["loi"])
    return dem


def _lo_anh_luot(bay_gio: datetime):
    het_han = or_(
        AttendanceLog.checked_at < bay_gio - GIU_DAI,
        and_(
            AttendanceLog.checked_at < bay_gio - GIU_NGAN,
            AttendanceLog.bo_luc.is_(None),
            or_(AttendanceLog.mat_ket_qua.is_(None),
                AttendanceLog.mat_ket_qua.not_in(KET_QUA_GIU_DAI)),
        ),
    )
    return lambda sau_id: (
        select(AttendanceLog.id, AttendanceLog.anh_url)
        .where(AttendanceLog.id > sau_id, AttendanceLog.anh_url.is_not(None), het_han)
        .order_by(AttendanceLog.id)
    )


def _lo_anh_mau(bay_gio: datetime):
    # Cùng luật cắt đăng nhập (`auth_service.authenticate`): trạng thái đã nghỉ, hoặc đã tới
    # `resign_date`. Tuyển lại thì trạng thái về đang làm và `resign_date` được xoá.
    hom_nay = bay_gio.astimezone(VN_TZ).date()
    nghi_viec = or_(Employee.status == STATUS_RESIGNED, Employee.resign_date <= hom_nay)
    return lambda sau_id: (
        select(EmployeeKhuonMat.id, EmployeeKhuonMat.anh_url)
        .join(Employee, Employee.id == EmployeeKhuonMat.employee_id)
        .where(EmployeeKhuonMat.id > sau_id, nghi_viec)
        .order_by(EmployeeKhuonMat.id)
    )


def _don(db: Session, store: Storage, dem: dict, loai: str, cau_lay, ghi_db) -> None:
    """Đi một vòng theo id tăng dần: mỗi dòng thử đúng một lần trong lượt."""
    sau_id = 0
    while (con_suat := TRAN_MOI_LUOT - dem["anh_luot"] - dem["anh_mau"]) > 0:
        lo = db.execute(cau_lay(sau_id).limit(min(LO, con_suat))).all()
        db.rollback()  # chỉ đọc; nhả giao dịch trước khi đi gọi kho tệp (có thể lâu)
        if not lo:
            return
        sau_id = lo[-1].id
        xong = [(d.id, d.anh_url) for d in lo if _xoa_tep(store, d.anh_url)]
        dem["loi"] += len(lo) - len(xong)
        if not xong:
            if not _kho_tra_loi(store):
                log.warning("don anh cham cong: kho tep khong tra loi, dung luot")
                return
            continue
        try:
            ghi_db(db, xong)
            db.commit()
        except Exception:  # noqa: BLE001 — lô này hôm sau làm lại, lô sau vẫn chạy
            db.rollback()
            log.exception("don anh cham cong: khong ghi duoc mot lo")
            dem["loi"] += len(xong)
            continue
        dem[loai] += len(xong)


def _xoa_tep(store: Storage, anh_url: str) -> bool:
    """True khi ảnh gốc và mọi cỡ thu nhỏ chắc chắn không còn (vốn đã mất cũng tính)."""
    khoa = key_from_url(anh_url)
    if khoa is None:
        log.warning("don anh cham cong: duong dan la %s", anh_url)
        return False
    try:
        # Ảnh gốc xoá SAU: cỡ thu nhỏ còn kẹt thì gốc còn đó, không ai sinh lại từ gốc đã mất.
        for k in (*(khoa_anh_nho(khoa, w) for w in CO_CHO_PHEP), khoa):
            store.delete(k)
            if store.ton_tai(k):
                log.warning("don anh cham cong: chua xoa duoc %s", k)
                return False
    except Exception:  # noqa: BLE001
        log.warning("don anh cham cong: kho tep loi khi xoa %s", khoa, exc_info=True)
        return False
    return True


def _kho_tra_loi(store: Storage) -> bool:
    """Cả lô không xoá được: hỏi thử kho còn sống không, để khỏi chờ hết giờ cho từng ảnh."""
    try:
        store.ton_tai(f"{THU_MUC_ANH}/_tham-do")
    except Exception:  # noqa: BLE001
        return False
    return True


def _bo_duong_dan_luot(db: Session, cac_cap: list[tuple[int, str]]) -> None:
    for log_id, anh_url in cac_cap:
        db.execute(
            update(AttendanceLog)
            .where(AttendanceLog.id == log_id, AttendanceLog.anh_url == anh_url)
            .values(anh_url=None)
            .execution_options(synchronize_session=False)
        )


def _bo_dong_mau(db: Session, cac_cap: list[tuple[int, str]]) -> None:
    for mau_id, anh_url in cac_cap:
        # Nhân sự vừa đổi ảnh khác thì dòng giữ nguyên, lượt sau dọn ảnh mới.
        db.execute(
            delete(EmployeeKhuonMat)
            .where(EmployeeKhuonMat.id == mau_id, EmployeeKhuonMat.anh_url == anh_url)
            .execution_options(synchronize_session=False)
        )
