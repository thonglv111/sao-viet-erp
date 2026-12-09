"""Làm một việc so mặt: lấy khỏi hàng đợi, đọc ảnh, so, ghi vào lượt chấm, xoá việc.

Ba loại trục trặc, ba cách xử:
- Kho tệp chết (đọc hay ghi): không kết luận gì, để việc tự hiện lại, thử mãi.
- Ảnh không dùng được (không thấy mặt…): đó là kết quả, ghi "không rõ mặt".
- Lỗi khác: để việc hiện lại; tới lần thứ 4 thì cất vào kho lưu, lượt ghi "loi" (không ra nhãn).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import phan_he
from ..models.attendance import (
    MAT_CHO, MAT_KHONG_RO, MAT_LOI, MAU_TU_DONG, AttendanceLog, EmployeeKhuonMat,
)
from ..services import anh_cham_cong, hang_doi
from ..storage import StorageFileNotFound, get_storage, key_from_url, make_key, url_from_key
from . import so_khop

log = logging.getLogger(__name__)

HANG = hang_doi.HANG_KHUON_MAT
SO_LAN_TOI_DA = 4
CHO_QUA_LAU = timedelta(hours=1)


class LoiKho(Exception):
    """Kho tệp không trả lời. Khác hẳn "ảnh không có mặt"."""


def xu_ly_mot_viec(db: Session, doc_mat, cham_mat_that=None) -> bool:
    """Có việc thì làm và trả True. Trả False khi hàng trống hoặc kho tệp đang chết, để người gọi
    nghỉ một nhịp. `cham_mat_that(jpeg)` trả điểm mặt thật hay None; không đưa thì không chấm."""
    viec = hang_doi.lay(db, HANG)
    if viec is None:
        return False
    log_id = viec.noi_dung.get("log_id")
    try:
        _so_mot_luot(db, log_id, doc_mat, cham_mat_that)
        db.commit()  # kết quả vào lượt TRƯỚC, rồi mới xoá việc
    except LoiKho:
        db.rollback()
        log.warning("Kho tệp không trả lời, lượt %s so sau", log_id, exc_info=True)
        return False
    except Exception:  # noqa: BLE001 — một ảnh hỏng không được làm chết tiến trình
        db.rollback()
        log.exception("So mặt lượt %s lỗi, lần %s", log_id, viec.so_lan)
        if viec.so_lan >= SO_LAN_TOI_DA:
            _ghi(db, AttendanceLog.id == log_id, AttendanceLog.anh_url.is_not(None), mat_ket_qua=MAT_LOI)
            db.commit()
            hang_doi.cat_di(db, HANG, viec.id)
        return True
    hang_doi.xong(db, HANG, viec.id)
    return True


def gui_lai_luot_ket(db: Session) -> int:
    """Lượt còn chờ quá 1 giờ (lúc chấm gửi việc lỗi) thì gửi lại. So trùng không hại gì."""
    moc = datetime.now(timezone.utc) - CHO_QUA_LAU
    cac_id = db.scalars(
        select(AttendanceLog.id)
        .where(AttendanceLog.mat_ket_qua == MAT_CHO, AttendanceLog.checked_at < moc,
               AttendanceLog.anh_url.is_not(None))
        .order_by(AttendanceLog.checked_at)
    ).all()
    so_gui = sum(anh_cham_cong.gui_so_mat(db, log_id) for log_id in cac_id)
    db.commit()
    return so_gui


def _so_mot_luot(db: Session, log_id: int, doc_mat, cham_mat_that=None) -> None:
    luot = db.get(AttendanceLog, log_id)
    if luot is None or not luot.anh_url:
        return
    emp, anh_url, da_bo = luot.employee_id, luot.anh_url, luot.bo_luc is not None
    # Chỉ ghi khi lượt còn và vẫn đúng ảnh vừa so (ảnh có thể bị dọn trong lúc đang so).
    con_nguyen = (AttendanceLog.id == log_id, AttendanceLog.anh_url == anh_url)

    jpeg = _doc_tep(anh_url)
    if jpeg is None:
        _ghi(db, *con_nguyen, mat_ket_qua=MAT_LOI)
        return
    so = so_anh(db, emp, jpeg, doc_mat)
    if so.ket_luan is None:
        _ghi(db, *con_nguyen, mat_ket_qua=MAT_KHONG_RO, mat_diem=None, mat_giong_employee_id=None,
             mat_that_diem=None)
        return
    # Điểm mặt thật chỉ chấm ở đây (lời so lúc chụp không đợi nó) và luôn ghi lại; nó chỉ thành nhãn cho
    # nhân sự khi phân hệ `nhan_mat_gia` bật.
    mat_that = None if cham_mat_that is None else cham_mat_that(jpeg)
    kl = so.ket_luan
    if not phan_he.tat(phan_he.NHAN_MAT_GIA):
        kl = so_khop.xet_mat_that(kl, mat_that)
    so_dong = _ghi(db, *con_nguyen, mat_ket_qua=kl.ket_qua, mat_diem=kl.diem, mat_giong_employee_id=kl.giong,
                   mat_that_diem=mat_that)
    # Đã có dòng mẫu (kể cả mẫu nhân sự chọn mà không thấy mặt) thì không bao giờ ghi đè.
    if so_dong and kl.lam_mau and not so.co_dong_mau and not da_bo:
        _tao_mau(db, emp, log_id, jpeg, so.vector)


@dataclass
class KetQuaSo:
    ket_luan: so_khop.KetLuan | None = None   # None = ảnh không dùng được
    vector: list[float] | None = None
    co_dong_mau: bool = False                 # người này đã có dòng ảnh mẫu
    co_vector_mau: bool = False               # và đọc được mặt trong ảnh mẫu đó


def so_anh(db: Session, employee_id: int, jpeg: bytes, doc_mat) -> KetQuaSo:
    """So một ảnh của `employee_id` với mẫu của họ và của người khác. Luật chung cho vòng hàng đợi và
    lời so ngay lúc chụp. Chỉ ghi một thứ: vector còn thiếu của ảnh mẫu (người gọi commit)."""
    doc = doc_mat(jpeg)
    vector = doc.vector
    if vector is None:
        return KetQuaSo()
    vector = [float(x) for x in vector]

    mau = _mau_cua(db, employee_id)
    vector_mau = None if mau is None else _vector_cua_mau(db, mau, doc_mat)
    nguoi_khac = {
        employee_id: so_khop.mo_goi(du_lieu)
        for employee_id, du_lieu in db.execute(
            select(EmployeeKhuonMat.employee_id, EmployeeKhuonMat.vector)
            .where(EmployeeKhuonMat.employee_id != employee_id, EmployeeKhuonMat.vector.is_not(None)))
    }
    return KetQuaSo(so_khop.ket_luan(vector, vector_mau, nguoi_khac), vector,
                    co_dong_mau=mau is not None, co_vector_mau=vector_mau is not None)


def _mau_cua(db: Session, employee_id: int) -> EmployeeKhuonMat | None:
    return db.scalars(select(EmployeeKhuonMat).where(EmployeeKhuonMat.employee_id == employee_id)).first()


def _vector_cua_mau(db: Session, mau: EmployeeKhuonMat, doc_mat) -> list[float] | None:
    """Nhân sự vừa đổi ảnh mẫu thì `vector` rỗng: tính tại đây. Ảnh mẫu không thấy mặt ⇒ None."""
    if mau.vector is not None:
        return so_khop.mo_goi(mau.vector)
    jpeg = _doc_tep(mau.anh_url)
    vector = None if jpeg is None else doc_mat(jpeg).vector
    if vector is None:
        return None
    vector = [float(x) for x in vector]
    db.execute(
        update(EmployeeKhuonMat)
        # Nhân sự đổi ảnh lần nữa trong lúc đang tính thì thôi, không gắn vector cũ vào ảnh mới.
        .where(EmployeeKhuonMat.id == mau.id, EmployeeKhuonMat.anh_url == mau.anh_url)
        # Giữ `updated_at`: đó là lúc đổi ảnh mẫu, không phải lúc máy tính xong.
        .values(vector=so_khop.dong_goi(vector), updated_at=EmployeeKhuonMat.updated_at)
        .execution_options(synchronize_session=False)
    )
    return vector


def _tao_mau(db: Session, employee_id: int, log_id: int, jpeg: bytes, vector: list[float]) -> None:
    """Chép ảnh sang thư mục mẫu: ảnh lượt bị dọn theo hạn không làm mất mẫu.

    Tiến trình khác vừa tạo mẫu cho người này thì đụng khoá duy nhất `employee_id`: bỏ bản chép,
    để việc hiện lại và so với mẫu đã có."""
    khoa, _ = make_key(anh_cham_cong.THU_MUC_MAU, employee_id, "mau.jpg")
    try:
        get_storage().save(khoa, jpeg, "image/jpeg")
    except Exception as exc:  # noqa: BLE001
        raise LoiKho(khoa) from exc
    try:
        db.add(EmployeeKhuonMat(employee_id=employee_id, anh_url=url_from_key(khoa), nguon=MAU_TU_DONG,
                                log_id=log_id, vector=so_khop.dong_goi(vector)))
        db.flush()
    except Exception:
        get_storage().delete(khoa)
        raise


def _doc_tep(anh_url: str) -> bytes | None:
    """Byte của tệp; None khi tệp không còn. Kho không trả lời thì ném `LoiKho`."""
    khoa = key_from_url(anh_url)
    if khoa is None:
        return None
    try:
        luong, _, _ = get_storage().open_stream(khoa)
        try:
            return b"".join(luong)
        finally:
            luong.close()
    except StorageFileNotFound:
        return None
    except Exception as exc:  # noqa: BLE001
        raise LoiKho(khoa) from exc


def _ghi(db: Session, *dieu_kien, **gia_tri) -> int:
    return db.execute(
        update(AttendanceLog).where(*dieu_kien).values(**gia_tri)
        .execution_options(synchronize_session=False)
    ).rowcount
