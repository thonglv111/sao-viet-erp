# Mô hình khuôn mặt

Lấy ngày 08/12/2026 từ kho chính thức OpenCV Zoo (<https://github.com/opencv/opencv_zoo>, nhánh `main`). SHA-256 đã đối chiếu với `oid` trong con trỏ Git LFS của kho.

| Tệp | Đường trong kho | Giấy phép | SHA-256 |
| --- | --- | --- | --- |
| `face_detection_yunet_2023mar_int8.onnx` (100.416 byte) | `models/face_detection_yunet/` | MIT (`LICENSE-yunet`) | `321aa5a6afabf7ecc46a3d06bfab2b579dc96eb5c3be7edd365fa04502ad9294` |
| `face_recognition_sface_2021dec_int8.onnx` (9.896.933 byte) | `models/face_recognition_sface/` | Apache 2.0 (`LICENSE-sface`) | `2b0e941e6f16cc048c20aee0c8e31f569118f65d702914540f7bfdc14048d78a` |

Đổi mô hình nhận mặt thì mọi vector đã lưu ở `employee_khuon_mat` hết dùng được: để rỗng `vector` cho tiến trình tính lại từ ảnh mẫu, và đo lại các ngưỡng ở `so_khop.py`.
