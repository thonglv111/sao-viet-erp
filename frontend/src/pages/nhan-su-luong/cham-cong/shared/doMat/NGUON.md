# Mô hình tìm mặt trên máy người dùng

`yunet-160.onnx` sinh từ `backend/app/khuon_mat/mo_hinh_onnx/face_detection_yunet_2023mar_int8.onnx`
(YuNet của OpenCV Zoo, giấy phép MIT, xem `NGUON.md` và `LICENSE-yunet` ở đó). Chỉ đổi cỡ ảnh vào
640×640 → 160×160; trọng số giữ nguyên.

```
python doi_co_vao.py <đường dẫn bản gốc> yunet-160.onnx 160
```

Vì sao 160 chứ không 320: onnxruntime-web (wasm, 1 luồng) chạy bản int8 chậm. Đo 08/12/2026 trên i5-9300H:
cỡ 320 khoảng 180 ms một lượt, cỡ 160 khoảng 46 ms; khung mặt ở hai cỡ lệch nhau vài phần trăm. Chất
lượng (tối, mờ) vẫn chấm trên khung 320 như máy chủ.

`mau-thu/*.bgr.gz` là mặt VẼ 320×320 (BGR thô, nén gzip) cho bài đối chiếu `docMat.doiChieu.test.ts`.
