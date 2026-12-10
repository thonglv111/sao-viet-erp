"""Kết luận từ các vector khuôn mặt. Thuần Python: không OpenCV, không numpy, chạy được ở CI.

Độ giống là cosine giữa hai vector 128 số của SFace. Mọi ngưỡng nằm ở đây.
"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass

from ..models.attendance import MAT_DUNG, MAT_KHONG_CHAC, MAT_KHONG_DUNG, MAT_NGHI_GIA

#: Từ mức này với mẫu của mình là đúng người.
NGUONG_DUNG = 0.40
#: Dưới mức này là khác hẳn. Ở giữa hai ngưỡng: không chắc, không gắn nhãn.
NGUONG_KHAC = 0.25
#: Muốn nói "giống người khác" thì phải đạt mức này với mẫu của người đó…
NGUONG_NGUOI_KHAC = 0.45
#: …và hơn điểm với mẫu của chính mình ít nhất chừng này.
CACH_BIET = 0.10
#: Điểm mặt thật (ResNet-50, 0–1) dưới mức này, tức mô hình chắc từ 90% trở lên là ảnh in, màn hình, thì
#: nghi mặt giả (chủ dự án chốt 10/12/2026). Đo cùng ngày: 5 selfie người thật của công ty đều từ 0,999;
#: trên ảnh công khai đã lọc nhãn, ngưỡng quanh mức này bắt 91–93% ảnh giả và nghi oan khoảng 6% ảnh thật.
#: CHƯA đo trên ảnh giả chụp tại công ty: xem phân bố `attendance_logs.mat_that_diem` rồi chỉnh ở đây.
NGUONG_MAT_GIA = 0.10

SO_CHIEU = 128
_DINH_DANG = f"<{SO_CHIEU}f"


@dataclass(frozen=True)
class KetLuan:
    ket_qua: str
    #: Độ giống với mẫu của chính mình; None khi chưa có mẫu.
    diem: float | None
    #: Nhân viên mà mặt trong ảnh giống, khi không đúng người.
    giong: int | None = None
    lam_mau: bool = False


def dong_goi(vector) -> bytes:
    """128 số float32 little-endian, đúng cột `employee_khuon_mat.vector`."""
    return struct.pack(_DINH_DANG, *(float(x) for x in vector))


def mo_goi(du_lieu: bytes) -> list[float]:
    return list(struct.unpack(_DINH_DANG, du_lieu))


def do_giong(a, b) -> float:
    dai = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    if dai == 0:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / dai


def _dat(diem: float, nguong: float) -> bool:
    # 0,50 − 0,40 trong số thực máy ra 0,09999999999999998: bù sai số để đúng ngưỡng vẫn là đạt.
    return diem >= nguong - 1e-6


def ket_luan(vector: list[float], mau_cua_minh: list[float] | None,
             mau_nguoi_khac: dict[int, list[float]]) -> KetLuan:
    diem = None if mau_cua_minh is None else do_giong(vector, mau_cua_minh)
    giong, diem_giong = None, -1.0
    for employee_id, mau in mau_nguoi_khac.items():
        d = do_giong(vector, mau)
        if d > diem_giong:
            giong, diem_giong = employee_id, d

    if _dat(diem_giong, NGUONG_NGUOI_KHAC) and (diem is None or _dat(diem_giong - diem, CACH_BIET)):
        return KetLuan(MAT_KHONG_DUNG, diem, giong=giong)
    if diem is None:
        return KetLuan(MAT_DUNG, None, lam_mau=True)
    if _dat(diem, NGUONG_DUNG):
        return KetLuan(MAT_DUNG, diem)
    if _dat(diem, NGUONG_KHAC):
        return KetLuan(MAT_KHONG_CHAC, diem)
    return KetLuan(MAT_KHONG_DUNG, diem)


def xet_mat_that(kl: KetLuan, mat_that: float | None) -> KetLuan:
    """Nhãn cuối của lượt: điểm mặt thật thấp thì là nghi mặt giả, kể cả khi mặt cũng không khớp (chốt
    10/12/2026: cùng một kiểu giơ ảnh in, màn hình chỉ ra một nhãn), và không bao giờ được lấy làm ảnh
    mẫu. Giữ điểm giống và người giống để màn báo thêm "không giống ảnh đăng ký". Chỉ gọi khi phân hệ
    `nhan_mat_gia` bật."""
    if mat_that is None or mat_that >= NGUONG_MAT_GIA:
        return kl
    return KetLuan(MAT_NGHI_GIA, kl.diem, giong=kl.giong)


def khong_giong_mau(diem: float | None, giong: int | None) -> bool:
    """Mặt trong ảnh không phải người trong ảnh đăng ký: giống người khác, hoặc khác hẳn mẫu của mình."""
    return giong is not None or (diem is not None and not _dat(diem, NGUONG_KHAC))
