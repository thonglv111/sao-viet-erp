# Khuôn mặt đợt 2 — kế hoạch

Spec gốc: `docs/superpowers/specs/2026-12-08-cham-cong-khuon-mat-design.md`. Chủ dự án duyệt 08/12/2026.

**Mục tiêu:** (1) hồ sơ nhân viên có tab Khuôn mặt, đổi và gỡ được; (2) màn chụp báo ngay có mặt, rõ mặt, đúng người, cả chấm vào lẫn chấm ra; (3) tiến trình so mặt được 1 CPU.

## Luật chung

- Mặt không bao giờ chặn chấm công. Nút Chụp và nút Chấm công không chờ kết quả nào. Không có gì tự chụp.
- Màn chụp không bao giờ hiện hay nhận về tên người khác.
- Cờ `khuon_mat` tắt: API trả 404, tab không có, màn chụp không gọi.
- Không tài liệu PDF. Chữ tiếng Việt dễ hiểu; không chữ đậm, không dấu "·" nối mẩu tin, không viền một cạnh, không hồng nhạt; màu trạng thái lấy từ `--tt-*`.
- Làm thẳng ở `D:\jobs\SVN`, nhánh `dev`. Không commit, không đụng file của phần khác, không bật Docker, không gọi `python` trần trong `backend/` nối vào Postgres dev. Test nhắm file; `npx tsc --noEmit`.
- `frontend/src/api/client.ts` đã có sẵn hợp đồng (`AnhMauKhuonMat`, `KetQuaSoMat`, `api.attendance.soMat`, `goKhuonMat`). Không ai sửa file này.

## Phần A — máy chủ

File: `backend/app/khuon_mat/*`, `backend/app/routers/attendance.py`, `schemas/attendance.py`, `services/attendance_service.py`, `repositories`, `config.py`, `docker-compose.yml` (chỉ service `khuon-mat` và một biến ở `backend`), test.

**A1. So ngay trong tiến trình `khuon-mat`.** Thêm `app/khuon_mat/may_chu.py`: HTTP nội bộ bằng thư viện chuẩn (`ThreadingHTTPServer`, `0.0.0.0:8001`, không mở ra ngoài), chạy ở luồng phụ cạnh vòng hàng đợi trong `chay.py`.
- `POST /so?employee_id=<int>`, thân là byte JPEG, tối đa 300 KB (quá: 413, đọc theo `Content-Length`). Trả `{"ket_qua": ...}`.
- Cùng luật với `xu_ly`: tách một hàm dùng chung, không chép logic. Chỉ ĐỌC database: không tạo mẫu, không ghi lượt. Ngoại lệ duy nhất được phép là `_vector_cua_mau` đang có.
- Ánh xạ: ảnh không dùng được → `khong_ro`; chưa có dòng mẫu và `lam_mau` → `chua_co_mau`; `dung` → `dung`; `khong_dung` mà có mẫu của mình → `chua_khop`; còn lại (không chắc; chưa có mẫu mà giống người khác; mẫu nhân sự chọn không đọc được mặt) → `null`.
- Mô hình OpenCV không an toàn đa luồng: một khoá quanh `doc_mat`. Lời gọi trực tiếp được làm trước việc hàng đợi. Quá 8 lời gọi đang chờ thì trả 503 ngay. Bể kết nối chỉ 2+1.
- Nhớ 500 kết quả `doc_mat` gần nhất theo sha256 của JPEG, để việc hàng đợi của chính ảnh đó khỏi tính lại.
- Máy chủ HTTP chết không được kéo chết vòng hàng đợi, và ngược lại. SIGTERM thì đóng cả hai.

**A2. `POST /api/attendance/me/so-mat`** thân `{anh: base64}`; cùng quyền với `/check` (`SelfWriter`), `_CO_KHUON_MAT`. Nhân viên lấy từ tài khoản đăng nhập. Không lưu ảnh, không ghi gì.
- Gọi `settings.khuon_mat_url` (rỗng = trả `null`) bằng httpx, hạn 1,2 giây. Tối đa 4 lời gọi cùng lúc mỗi worker, `acquire(blocking=False)`, hết chỗ → `null`. Lỗi, quá hạn, 503, ảnh hỏng, tài khoản không gắn nhân viên → `{"ket_qua": null}` mã 200.
- TRẢ kết nối database về bể trước khi chờ httpx.
- Thân JSON quá to phải bị chặn bằng `max_length` ở schema.

**A3. Hồ sơ.** `GET /api/attendance/khuon-mat/{id}` thêm `nguon`, `nguoi_doi` (tên tài khoản đổi, chỉ khi `nguon="nhan_su"`). `DELETE` cùng đường: quyền `view_face` + phạm vi; chưa có mẫu → 404; xoá dòng, commit, rồi mới xoá tệp; ghi nhật ký hệ thống kiểu `lam_anh_mau` (nhãn ở `audit_registry.py`). Trả 204.

**A4. Compose.** `cpus: 0.5` → `1.0` và sửa câu chú thích; `expose: ["8001"]`; biến `KHUON_MAT_URL: http://khuon-mat:8001` cho `backend`.

**Test:** ánh xạ đủ 5 nhánh; không ghi dòng nào; JSON không chứa id hay tên người khác; cờ tắt 404; hết chỗ/quá hạn/sai → null 200; GET trả `nguon`; DELETE xoá dòng và tệp, ngoài phạm vi bị chặn, thiếu quyền 403, có nhật ký; sau khi gỡ, việc so kế tiếp tự đăng ký lại. Chạy được ở CI không có cv2.

## Phần B — màn chụp

File: `cham-cong/modals/ChupMatModal.tsx`, `modals/chup-mat.css`, `shared/chupMat.ts`, file mới trong `cham-cong/shared/`, `tabs/MyCheckInTab.tsx`, `frontend/package.json` + lock, `vite.config.ts`, `frontend/nginx.conf`, `frontend/Dockerfile`, test.

**B1. Dò mặt trên máy người dùng.** `onnxruntime-web` (bản wasm, 1 luồng, tự phục vụ, không CDN) + mô hình YuNet đã có ở `backend/app/khuon_mat/mo_hinh_onnx/`, chép sang frontend (đổi kích thước vào thành 320×320 nếu mô hình khoá 640). Chạy trong Web Worker để hình camera không giật. Nạp bằng import động khi màn Chấm công đã yên và cờ `khuon_mat` bật; không được vào gói chính. Nạp lỗi hay máy yếu (một lượt dò quá 400 ms) thì tắt dò, màn chụp như cũ.
- Khung đưa vào dò: cắt vuông giữa như `chupKhungHinh`, thu về 320. Ngưỡng y hệt `mo_hinh.py`: điểm 0.8, cạnh ngắn khung mặt 80, sáng 40, phương sai Laplacian 20 trên vùng mặt xám 112×112; mặt to nhất.
- Khoảng 4 lượt một giây, không chồng lượt; hai lượt liền giống nhau mới đổi chữ. Dừng khi đã chụp, ẩn trang, đóng màn.

**B2. Chữ**, ở đúng chỗ "Đưa mặt vào giữa khung", chiều cao giữ nguyên:

| Lúc | Chữ |
| --- | --- |
| chưa thấy mặt, chưa nạp xong | Đưa mặt vào giữa khung |
| mặt nhỏ | Lại gần hơn |
| tối | Tối quá, ra chỗ sáng hơn |
| mờ | Giữ yên máy |
| đạt | Đã rõ mặt (viền khung xanh) |

**B3. Sau khi bấm Chụp:** gọi `api.attendance.soMat`; quá 1,5 giây hay `null` thì bỏ, không hiện gì thêm. Chụp lại, đóng hoặc chụp ảnh mới thì huỷ lời gọi cũ.

| Kết quả | Chữ |
| --- | --- |
| `dung` | Đúng là bạn (xanh) |
| `chua_khop` | Chưa khớp khuôn mặt đã đăng ký |
| `khong_ro` | Chưa thấy rõ mặt, nên chụp lại |
| `chua_co_mau` | Ảnh này sẽ là khuôn mặt đăng ký của bạn |

Có kết quả thì không hiện thêm "Ảnh hơi tối, nên chụp lại". Nút Chấm công bấm được ngay.

**B4. Nginx:** tệp wasm có kiểu `application/wasm`, nén sẵn lúc build (`gzip_static`), cache dài.

**Test:** vitest cho bộ đọc kết quả YuNet, bộ chống nháy chữ, màn chụp (dò giả): từng chữ, huỷ lời gọi, quá hạn, nạp lỗi. Kèm một bài đối chiếu trên ảnh thật/tổng hợp nếu có: mô hình trong frontend ra cùng khung mặt với OpenCV.

## Phần C — tab Khuôn mặt trong hồ sơ

File: `nhan-su/EmployeeDetailPanel.tsx`, `nhan-su/shared/types`, `nhan-su/tabs/FaceTab.tsx` mới, CSS riêng, test.

- Tab "Khuôn mặt" đứng trước "Nhật ký", chỉ khi `can("cham_cong","view_face")` và cờ bật.
- Có mẫu: ảnh lớn bấm phóng to được; "Đăng ký ngày 08/12/2026, 07:58"; dòng "Tự động, từ lần chấm công đầu tiên rõ mặt" hoặc "<tên> đổi"; nút **Đổi ảnh**, **Gỡ**.
- Chưa có: "Chưa đăng ký khuôn mặt" và một câu "Lần chấm công rõ mặt kế tiếp sẽ tự đăng ký."; nút **Chọn ảnh** nếu người đó có lượt có ảnh.
- **Đổi ảnh:** hộp lưới ảnh các lượt chấm gần nhất của người đó (`api.attendance.logs`, bỏ lượt không ảnh và lượt đã bỏ), chọn một, xem ảnh đang dùng cạnh ảnh mới, bấm **Dùng ảnh này** → `lamAnhMau`; `canh_bao` thì hiện. Không có ảnh nào thì nói rõ.
- **Gỡ:** hỏi lại "Gỡ khuôn mặt của <tên>? Lần chấm công rõ mặt kế tiếp sẽ tự đăng ký lại." → `goKhuonMat`. Ảnh đã chấm giữ nguyên.
- Dùng lại `AnhCham`, hộp thoại và toast sẵn có. Đủ trạng thái đang tải, lỗi có Thử lại. Đúng ở 1440 và 375 px.

## Nghiệm thu

Điều phối bấm thử trên SQLite: hồ sơ xem/đổi/gỡ; chụp vào/ra; máy chủ so mặt tắt thì chấm vẫn được. Rồi đẩy staging, gộp Hà Phương (cờ tắt).
