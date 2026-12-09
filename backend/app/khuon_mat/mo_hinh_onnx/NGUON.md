# Mô hình khuôn mặt

Lấy ngày 08/12/2026 từ kho chính thức OpenCV Zoo (<https://github.com/opencv/opencv_zoo>, nhánh `main`). SHA-256 đã đối chiếu với `oid` trong con trỏ Git LFS của kho.

| Tệp | Đường trong kho | Giấy phép | SHA-256 |
| --- | --- | --- | --- |
| `face_detection_yunet_2023mar_int8.onnx` (100.416 byte) | `models/face_detection_yunet/` | MIT (`LICENSE-yunet`) | `321aa5a6afabf7ecc46a3d06bfab2b579dc96eb5c3be7edd365fa04502ad9294` |
| `face_recognition_sface_2021dec_int8.onnx` (9.896.933 byte) | `models/face_recognition_sface/` | Apache 2.0 (`LICENSE-sface`) | `2b0e941e6f16cc048c20aee0c8e31f569118f65d702914540f7bfdc14048d78a` |

## Mô hình chống giả (chấm điểm mặt thật)

ResNet-50 hai lớp, bản "general scenarios" `full_resnet50.pth` của <https://github.com/Xianhua-He/cvpr2024-face-anti-spoofing-challenge> (đội thắng CVPR 2024 Face Anti-Spoofing Challenge). Tải ngày 10/12/2026 từ Google Drive theo link trong README của kho: <https://drive.google.com/file/d/1VpWN8CXdVVLTwyTPABeFXmr3UnnenjYe/view>. Thay hai mô hình MiniFASNet dùng từ 09/12 (spec `docs/superpowers/specs/2026-12-09-cham-cong-nghi-mat-gia-design.md`).

| Tệp | Dung lượng | SHA-256 |
| --- | --- | --- |
| `full_resnet50.pth` (trọng số gốc, không đưa vào repo) | 282.562.427 byte | `9d1a67810978f19564b0a6147f6d879bf6f2808a92d408a65f1aaf272422206d` |
| `chong_gia_resnet50.onnx` | 93.966.758 byte | `453d90af27472c6841bddccab3c9c4059ed041d1f694cc39baa622cabebc26fe` |

Cách đổi (`doi_onnx_chong_gia.py`, PyTorch 2.14.1 CPU): nạp bằng `torch.load(..., weights_only=True)` vào `torchvision.models.resnet50(num_classes=2)` (khớp đủ mọi lớp), xuất ONNX opset 12, đầu vào 1×3×224×224. `cv2.dnn` 4.12 cho kết quả khớp PyTorch.

Đầu vào: cả khung ảnh (không cắt mặt) thu về 224×224, RGB, chia 255 rồi chuẩn hoá ImageNet. Đầu ra: lớp 0 là mặt thật, lớp 1 là giả.

Giấy phép: mã của kho là MIT (`LICENSE-chong-gia`). Kho không ghi giấy phép riêng cho trọng số, và dữ liệu huấn luyện (tác giả nói khoảng 30 triệu ảnh, gồm cả bộ công khai) không được công bố, nên **quyền dùng thương mại của trọng số chưa chắc chắn**.

Đổi mô hình nhận mặt thì mọi vector đã lưu ở `employee_khuon_mat` hết dùng được: để rỗng `vector` cho tiến trình tính lại từ ảnh mẫu, và đo lại các ngưỡng ở `so_khop.py`.
