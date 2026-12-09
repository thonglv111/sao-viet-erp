# Nhật ký chấm công theo ngày, thu hồi cả ngày — kế hoạch

Chủ dự án duyệt 08/12/2026. Hai than phiền: lượt vào và lượt ra của một người bị tách hai dòng; thu hồi thì phải coi như hôm đó không chấm công.

## Luật chung

- Nhật ký: một người một ngày công là MỘT dòng. Ngày công ghép như Bảng công (`_gan_ngay_cong`): RA rạng sáng của ca đêm thuộc ngày vào ca.
- Thu hồi: mọi lượt đang có của ngày công đó hết hiệu lực (kể cả lượt chấm bù), ngày đó thành không chấm công. Lượt chấm SAU lúc thu hồi vẫn tính bình thường. Có Khôi phục.
- Chữ người dùng thấy: "Thu hồi", "Đã thu hồi", "Khôi phục"; không còn "Bỏ lượt chấm", "Đã bỏ". "Ảnh mẫu" đổi thành "Ảnh đăng ký" (khớp tab Khuôn mặt trong hồ sơ).
- Cột `bo_*` và khoá lọc `da_bo` giữ tên trong code. Ô quyền vẫn là `view_face`.
- `frontend/src/api/client.ts` đã có sẵn hợp đồng: `NgayChamCong`, `AttendanceLog.ngay_cong/is_manual`, `nhatKyNgay`, `thuHoiNgay`, `khoiPhucNgay`, sự kiện `attendance_day_revoked/restored`. `boLuot` và `attendance_log_voided` đã gỡ. Không ai sửa file này.
- Làm thẳng ở `D:\jobs\SVN` nhánh `dev`; chỉ sửa file phần mình; không commit, không bật Docker, không nối Postgres dev; test nhắm file.
- Không tài liệu PDF.

## Phần A — máy chủ

**A1. Cột `attendance_logs.ngay_cong` (DATE, không rỗng, index `(ngay_cong, employee_id)`)**, migration 0507 kèm `docs/DB_SCHEMA.md`. Nhật ký phân trang theo cột này ở SQL.
- Backfill bằng SQL thuần: ngày VN của `checked_at`; RA mà lượt liền trước của cùng người là VÀO cách không quá 16 giờ thì lấy ngày của lượt VÀO đó. Chạy được trên Postgres và SQLite.
- Model có `default` lấy ngày VN của `checked_at`, để không đường nào ghi ra rỗng.
- Sau mỗi lượt ghi mới (chấm thường, chấm bù, duyệt yêu cầu, xác nhận tăng ca), xoá lượt, thu hồi, khôi phục: tính lại cột này cho các lượt của người đó quanh lượt vừa đổi bằng `_gan_ngay_cong`, chỉ ghi dòng lệch. Chấm công đầu ca là đường nóng: thêm tối đa một câu đọc, không ghi khi không lệch.
- Cột chỉ dùng cho Nhật ký. Bảng công, lương vẫn tính như cũ.

**A2. `GET /api/attendance/nhat-ky-ngay`** — quyền và tham số y `/logs` (`view_log`, phạm vi, `q`, `tu_ngay`, `den_ngay`, `moc`, `employee_id`, `phong`, `diem`, `nhan`, `page`, `size`). Kỳ mốc `cham` so với `ngay_cong`.
- Một dòng khi có ít nhất một lượt khớp; trả ĐỦ lượt của ngày (cũ → mới). Sắp `ngay` giảm, rồi lượt mới nhất của dòng giảm, rồi `employee_id`. `total`, `facets` (`tat_ca`, `khong_dung`, `khong_ro`, `khong_anh`, `da_bo`) đếm theo dòng.
- Gác ảnh và kết quả so mặt y `_log_out`. `thu_hoi.nguoi` là tên tài khoản. Số câu SQL không tăng theo số dòng.
- `AttendanceLogOut` thêm `ngay_cong`, `is_manual`. `/logs` giữ nguyên.

**A3. `POST /api/attendance/ngay-cong/thu-hoi`** `{employee_id, ngay, ly_do}` và **`/khoi-phuc`** `{employee_id, ngay}` — cờ khuôn mặt + `view_face` + phạm vi; kỳ đã chốt thì chặn; trả `NgayChamCong` mới.
- Thu hồi: lý do bắt buộc (1–300 ký tự); các lượt của ngày công tính bằng `_gan_ngay_cong`; một câu UPDATE, không còn lượt nào hiệu lực thì 400. Khôi phục: mọi lượt đang thu hồi của ngày; không có thì 400.
- Nhật ký hệ thống (`thu_hoi_ngay_cong`, `khoi_phuc_ngay_cong`, nhãn ở `audit_registry.py`; nhãn `bo_luot_cham` giữ cho dòng cũ). SSE cho chính người đó: `attendance_day_revoked {code: dd/mm/yyyy, note}`, `attendance_day_restored {code}`.
- Gỡ `POST /logs/{id}/bo`, `bo_luot`, schema và test của nó; chuyển các bài test còn nghĩa sang thu hồi.

**A4. Tính công sau thu hồi.** Ngày mọi lượt đã thu hồi phải giống hệt ngày không chấm: công 0, không tăng ca, ô lịch `khong_cham` (nếu là ngày làm việc đã qua), không "quên chấm ra", không đi muộn, không chặn chốt. Lượt chấm sau khi thu hồi bắt đầu lại bằng VÀO. Câu ở chi tiết ngày: "Ngày công đã bị thu hồi". Có test cho ca ngày, ca đêm, tăng ca, có lượt chấm lại, khôi phục sau khi đã chấm lại.

## Phần B — màn Nhật ký

**B1. `LogsTab`** dùng `nhatKyNgay`. Áp cho mọi người xem được Nhật ký; thiếu `view_face` hoặc cờ tắt thì cùng bảng đó, không ảnh, không nhãn.

| Nhân viên | Vào | Ra | Ghi chú |
| --- | --- | --- | --- |
| tên, mã nhỏ bên dưới | ảnh 64 px, giờ, nhãn ngay dưới giờ | như Vào | đã thu hồi + lý do, lượt thừa, ngoài phạm vi |

- Nhóm theo ngày: một hàng tiêu đề "Hôm nay, Thứ Ba 08/12/2026" / "Hôm qua, …" / "Thứ Hai 07/12/2026"; ngày không lặp lại ở dòng. Dính đầu bảng khi cuộn nếu làm được gọn.
- Vào = lượt VÀO đầu tiên còn hiệu lực, Ra = lượt RA cuối cùng còn hiệu lực; ngày bị thu hồi hết thì lấy trong các lượt đã thu hồi. Lượt khác trong ngày (tăng ca…) nằm ở Ghi chú: "Thêm 17:05 ra, 17:30 vào", có nhãn thì hiện nhãn cạnh giờ.
- Thiếu lượt: hôm nay "Chưa chấm ra"; ngày đã qua "Không chấm ra" màu vàng. Thiếu vào tương tự. Lượt chấm bù ghi "Chấm bù".
- Bỏ ô chữ viết tắt tên, bỏ cột Loại, bỏ cột Điểm chấm công. Vị trí chỉ hiện khi `within_range` sai: "Ngoài phạm vi 320 m".
- Dòng đã thu hồi KHÔNG làm mờ cả dòng: tên và ảnh rõ, giờ gạch ngang, chip xám "Đã thu hồi" và lý do ở Ghi chú.
- Chip lọc đổi "Đã bỏ" thành "Đã thu hồi". Chân bảng đơn vị "ngày công".
- Điện thoại: mỗi dòng một khối: tên ở trên, hai ảnh Vào và Ra cạnh nhau, ghi chú ở dưới; không bảng tràn ngang.

**B2. Khung xem lớn `XemNgayModal`** thay `XemAnhChamModal`: một người một ngày.
- Đầu: tên, "Thứ Ba 08/12/2026", vị trí "3 trên 17", nút đóng; mũi tên, phím ←/→, vuốt như cũ nhưng sang DÒNG kế.
- Thân: Ảnh đăng ký, rồi từng lượt của ngày (Vào 11:43, Ra 17:02…), cùng cỡ, xếp hàng; nhãn dưới từng ảnh; nút chữ "Dùng làm ảnh đăng ký" dưới từng ảnh lượt. Điện thoại: Ảnh đăng ký trên đầu, các lượt hai cột, cuộn dọc.
- Chân: trái "Xem cả tháng"; phải **Thu hồi**, hoặc **Khôi phục** khi không còn lượt nào hiệu lực; còn cả hai loại lượt thì hiện cả hai nút.
- Thu hồi mở ô lý do (gợi ý bấm nhanh "Người khác chấm hộ", "Ảnh không phải nhân viên"), câu báo hậu quả: "Ngày này sẽ tính là không chấm công." Khôi phục hỏi lại một câu.
- Làm xong thay đúng dòng đó, không tải lại cả bảng.

**B3. Nơi khác:** `AnhTheoNguoi` dùng `nhatKyNgay` và khung mới; chữ ở `MyHistoryModal`, `TimesheetTab`, `PermissionMatrix` (nhãn ô "Xem ảnh chấm công, thu hồi ngày công"), `nhanMat`, `dieu-kien-cham-cong`; toast ở `AppShell` và `suKienNhom` cho hai sự kiện mới: "✕ Công ngày 08/12/2026 đã bị thu hồi: <lý do>", "✓ Công ngày 08/12/2026 đã được khôi phục".

**Test:** gộp dòng; nhãn đúng ô; thiếu ra; lượt thừa; thu hồi/khôi phục thay dòng; thiếu quyền; lật trang bằng mũi tên. Giữ các bài chống lỗi cũ (trang không bị kéo về 1, mũi tên bấm được ngay).

## Phần C — điều phối tự làm

Hộp Xin chỉnh công và bề rộng ngăn hồ sơ nhân sự: `RequestAdjustModal.tsx`, `MyTimesheetTab.tsx` (chỉ chỗ gọi hộp), `nhan-su.css`.
