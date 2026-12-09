"""Đọc khuôn mặt trong một ảnh JPEG: YuNet tìm mặt, SFace đổi mặt thành 128 số.

Chỉ chỗ này dùng OpenCV và numpy, và import BÊN TRONG hàm (web và CI không cài). Mô hình lấy từ
OpenCV Zoo, xem `mo_hinh_onnx/NGUON.md`.
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

THU_MUC = Path(__file__).resolve().parent / "mo_hinh_onnx"
TEP_TIM_MAT = THU_MUC / "face_detection_yunet_2023mar_int8.onnx"
TEP_NHAN_MAT = THU_MUC / "face_recognition_sface_2021dec_int8.onnx"

KHONG_THAY_MAT = "khong_thay_mat"
MAT_NHO = "mat_nho"
MO = "mo"
TOI = "toi"

# Ngưỡng chất lượng, tính trên ảnh đã thu về `CANH_ANH_TOI_DA`. CHƯA đo trên ảnh mặt thật: chỉnh ở đây.
DIEM_TIM_MAT = 0.8   # độ chắc "đây là khuôn mặt" của YuNet
CANH_MAT_TOI_THIEU = 80  # cạnh ngắn của khung mặt, điểm ảnh
SANG_TOI_THIEU = 40      # độ sáng trung bình vùng mặt, thang 0–255
NET_TOI_THIEU = 20       # phương sai Laplacian của vùng mặt thu về 112×112

#: Ảnh khai kích thước quá mức này thì không giải nén: vài trăm KB JPEG có thể bung thành hàng trăm MB.
SO_DIEM_ANH_TOI_DA = 4_000_000
#: Ảnh gửi lên 640×640 cho người xem; so mặt chạy trên bản 320 để nhanh và ngưỡng trên giữ nguyên nghĩa.
CANH_ANH_TOI_DA = 320


@dataclass
class KetQuaDoc:
    vector: Any = None          # np.ndarray 128 số float32; None khi không dùng được ảnh
    ly_do: str | None = None    # vì sao không dùng được


@lru_cache
def nap():
    """Nạp hai mô hình một lần cho cả tiến trình."""
    import cv2

    cv2.setNumThreads(1)  # container chỉ được một CPU, nhiều luồng chỉ tranh nhau
    tim = cv2.FaceDetectorYN.create(str(TEP_TIM_MAT), "", (320, 320), DIEM_TIM_MAT, 0.3, 50)
    nhan = cv2.FaceRecognizerSF.create(str(TEP_NHAN_MAT), "")
    return tim, nhan


def doc_mat(jpeg: bytes) -> KetQuaDoc:
    """Nhiều mặt thì lấy mặt to nhất. Ảnh hỏng cũng là "không thấy mặt", không ném lỗi."""
    import cv2
    import numpy as np
    from PIL import Image

    try:
        rong, cao = Image.open(io.BytesIO(jpeg)).size  # chỉ đọc phần đầu tệp
    except Exception:  # noqa: BLE001 — tệp hỏng
        return KetQuaDoc(ly_do=KHONG_THAY_MAT)
    if rong * cao > SO_DIEM_ANH_TOI_DA:
        return KetQuaDoc(ly_do=KHONG_THAY_MAT)
    anh = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if anh is None:
        return KetQuaDoc(ly_do=KHONG_THAY_MAT)
    cao, rong = anh.shape[:2]
    if max(cao, rong) > CANH_ANH_TOI_DA:
        ti_le = CANH_ANH_TOI_DA / max(cao, rong)
        anh = cv2.resize(anh, None, fx=ti_le, fy=ti_le, interpolation=cv2.INTER_AREA)
        cao, rong = anh.shape[:2]

    tim, nhan = nap()
    tim.setInputSize((rong, cao))
    _, cac_mat = tim.detect(anh)
    if cac_mat is None or len(cac_mat) == 0:
        return KetQuaDoc(ly_do=KHONG_THAY_MAT)
    mat = max(cac_mat, key=lambda m: m[2] * m[3])
    x, y, w, h = (int(v) for v in mat[:4])
    if min(w, h) < CANH_MAT_TOI_THIEU:
        return KetQuaDoc(ly_do=MAT_NHO)
    vung = anh[max(y, 0):min(y + h, cao), max(x, 0):min(x + w, rong)]
    if vung.size == 0:
        return KetQuaDoc(ly_do=KHONG_THAY_MAT)
    xam = cv2.resize(cv2.cvtColor(vung, cv2.COLOR_BGR2GRAY), (112, 112), interpolation=cv2.INTER_AREA)
    if float(xam.mean()) < SANG_TOI_THIEU:
        return KetQuaDoc(ly_do=TOI)
    if float(cv2.Laplacian(xam, cv2.CV_64F).var()) < NET_TOI_THIEU:
        return KetQuaDoc(ly_do=MO)

    vector = nhan.feature(nhan.alignCrop(anh, mat)).flatten().astype(np.float32)
    dai = float(np.linalg.norm(vector))
    return KetQuaDoc(vector=vector / dai if dai else vector)
