# Máy chấm công — chặn chấm công hộ (04/12/2026)

> **Đợt 2 (05/12/2026) thay một phần bản này** — xem mục "Đợt 2" ở cuối. Luật 3, 5, 6, API đăng ký/công tắc và phần giao diện dòng máy + công tắc bên dưới là của đợt 1, đã bị thay.

## Vấn đề

`AttendanceService.check()` chỉ kiểm tài khoản đăng nhập + toạ độ trình duyệt gửi lên nằm trong bán kính. Người vắng đưa mật khẩu cho đồng nghiệp đang ở xưởng, đồng nghiệp đăng nhập trên máy mình (trình duyệt khác, tab ẩn danh…) là chấm hộ được.

## Mục tiêu

Lượt chấm GPS chỉ nhận từ **máy chấm công** của chính nhân viên — một trình duyệt trên một máy đã được duyệt. Mọi việc khác (đăng nhập, các màn khác, xem công, gửi đơn) trên laptop/PC không đổi.

Chủ dự án đã chấp nhận các giới hạn: người rành máy chép cookie sang máy khác vẫn qua; đưa hẳn điện thoại cho người khác vẫn qua; xoá dữ liệu trình duyệt / đổi máy phải xin duyệt lại. Giả GPS để sau, không thuộc việc này. Không chụp ảnh mặt.

## Luật

1. Mỗi máy chấm = một mã ngẫu nhiên 32 byte máy chủ cấp, đặt trong cookie `cham_cong_may` (HttpOnly, Secure khi production, SameSite=Lax, path `/api/attendance`, max_age 400 ngày). DB chỉ lưu SHA-256. Mỗi lần chấm thành công máy chủ đặt lại cookie (gia hạn 400 ngày). Đăng xuất, đổi mật khẩu không xoá cookie này.
2. Một mã máy gắn đúng **một** nhân viên. Mỗi nhân viên có tối đa **một máy đang dùng** và **một máy chờ duyệt**.
3. Máy mới không tự được dùng: nhân viên bấm đăng ký → `cho_duyet` → người có ô **Duyệt máy chấm công** (`cham_cong:approve_devices`, ô chi tiết riêng, phạm vi lấy từ dòng Chấm công: Phòng mình/Tất cả) duyệt → `dang_dung`. Duyệt máy mới thì máy đang dùng cũ của người đó tự chuyển `thu_hoi`.
4. Đăng ký từ trình duyệt mà cookie đang là máy (`cho_duyet`/`dang_dung`) của **người khác** ⇒ từ chối ngay (409): "Máy này đang là máy chấm công của <tên>. Mỗi máy chỉ chấm cho một người." Không tạo yêu cầu.
5. Đăng ký khi mình đã có một máy `cho_duyet` khác ⇒ yêu cầu cũ chuyển `huy`, tạo yêu cầu mới. Trình duyệt này đã là máy `cho_duyet`/`dang_dung` của chính mình ⇒ trả lại bản ghi đó, không tạo trùng. Máy `tu_choi`/`thu_hoi`/`huy` đăng ký lại được: cấp mã mới, bản ghi mới.
6. Công tắc toàn công ty **"Chỉ chấm trên máy đã duyệt"**, mặc định TẮT.
   - Tắt: chấm như cũ; nếu cookie khớp máy đang dùng của chính người đó thì vẫn ghi `device_id` và cập nhật lần dùng cuối.
   - Bật: `check` và `preview` chỉ nhận khi cookie khớp máy `dang_dung` của chính nhân viên; không khớp thì chặn với lời giải thích theo trạng thái (chưa đăng ký / đang chờ duyệt / bị từ chối kèm lý do / máy này không phải máy chấm của bạn — máy chấm của bạn là "<tên máy>").
   - Đổi công tắc: ô **Điểm chấm công** (`manage_locations`) + phạm vi cả công ty, qua `_ghi_cau_hinh_chung("update", "Bắt buộc máy chấm công", "manage_locations")`.
7. Người không có điện thoại: HCNS chấm tay như hiện nay (không đổi).
8. Tên máy đọc từ User-Agent phía máy chủ, dạng "Chrome trên Android", "Safari trên iPhone", "Edge trên Windows", "Cốc Cốc trên Windows", "Zalo trên Android"; không nhận ra thì "Trình duyệt không rõ". Không nối bằng dấu "·".

## Dữ liệu

Bảng mới `attendance_devices`:
`id`, `employee_id` (FK employees, CASCADE, index), `token_hash` (String 64, unique), `ten_may` (String 120), `user_agent` (String 400, null), `trang_thai` (String 12: `cho_duyet`/`dang_dung`/`tu_choi`/`thu_hoi`/`huy`, index), `requested_at`, `decided_by` (user id, null), `decided_at` (null), `decision_note` (String 500, null — lý do từ chối/thu hồi), `revoked_by`, `revoked_at` (null), `last_used_at` (null), `created_at`.

Bảng mới `attendance_settings` (một dòng, id nhỏ nhất): `id`, `bat_buoc_may_cham` (Boolean, default false), `updated_by` (null), `updated_at`.

`attendance_logs.device_id` (Integer, FK `attendance_devices.id` ON DELETE SET NULL, nullable).

Migration trong `backend/app/db_migrations.py` (số kế tiếp còn trống lúc commit), cập nhật `docs/DB_SCHEMA.md`.

## API (prefix `/api/attendance`)

- `GET /me/status` (đã có) thêm trường `may_cham`:
  `{ trang_thai_may_nay: "chua_dang_ky"|"cho_duyet"|"dang_dung"|"tu_choi"|"thu_hoi"|"cua_nguoi_khac", may_nay: DeviceOut|null, may_dang_dung: DeviceOut|null, bat_buoc: bool }`. `can_check`/`check_block_reason` đã tính luôn luật số 6.
- `POST /me/device/register` (SelfWriter) → `DeviceOut`, đặt cookie. Đẩy SSE cho người duyệt.
- `POST /me/device/cancel` (SelfWriter) → huỷ yêu cầu `cho_duyet` của chính mình.
- `GET /devices?trang_thai=cho_duyet|dang_dung|all&q=&page=&size=` (`cham_cong:approve_devices`, lọc theo phạm vi) → `{items, total, page, size, dem_theo_tab: {cho_duyet, dang_dung, all}}`. Mỗi dòng: id, employee_id, ten_nhan_vien, ma_nhan_vien, phong_ban, ten_may, trang_thai, requested_at, decided_by_name, decided_at, decision_note, last_used_at, may_dang_dung_cu (tên máy đang dùng hiện tại của người đó nếu có — để người duyệt biết đây là đổi máy).
- `POST /devices/{id}/approve` · `POST /devices/{id}/reject {note bắt buộc}` · `POST /devices/{id}/revoke {note?}` (`cham_cong:approve_devices`, trong phạm vi). Đẩy SSE cho nhân viên + người duyệt.
- `GET /device-settings` (`cham_cong:approve_devices` HOẶC `manage_locations`) → `{bat_buoc}`; `PUT /device-settings {bat_buoc}` (luật 6).
- `POST /check`, `POST /me/preview`: đọc cookie, áp luật 6, ghi `device_id`, gia hạn cookie khi chấm thành công.
- `GET /notify-summary` (đã có) thêm `may_cham_cho_duyet` (đếm trong phạm vi, 0 nếu không có ô `approve_devices`).

SSE theo khuôn `_notify_adjust_pending` / `_notify_adjust_decision`: `{"type": "device_pending_changed"}` cho nhóm nhân sự; `{"type": "device_decision", "decision": "approved"|"rejected"|"revoked"}` cho `emp.user_id`.

Nhật ký (`audit_registry.py`): `register_attendance_device` "Đăng ký máy chấm công", `approve_attendance_device` "Duyệt máy chấm công", `reject_attendance_device` "Từ chối máy chấm công", `revoke_attendance_device` "Thu hồi máy chấm công", `cancel_attendance_device` "Huỷ đăng ký máy chấm công", `update_attendance_device_settings` "Đổi luật bắt buộc máy chấm công".

## Giao diện (màn Nhân sự & Lương > Chấm công)

### Tab "Chấm công của tôi" (`me`) — dòng Máy chấm công

Một dòng gọn ngay trên nút Vào/Ra, chỉ một câu trạng thái + tối đa một nút:

| Trạng thái | Câu | Nút |
| --- | --- | --- |
| `dang_dung` | Máy chấm công: Chrome trên Android | — |
| `chua_dang_ky`, chưa có máy nào | Máy này chưa là máy chấm công của bạn. | Đăng ký máy này |
| `chua_dang_ky`, đã có máy khác | Máy chấm công của bạn là Safari trên iPhone. Muốn chấm trên máy này thì xin đổi máy. | Xin đổi sang máy này |
| `cho_duyet` | Đang chờ duyệt máy này (gửi 08:12). | Huỷ yêu cầu |
| `tu_choi` | Máy này bị từ chối: <lý do>. | Đăng ký lại |
| `thu_hoi` | Máy này đã bị thu hồi. | Đăng ký lại |
| `cua_nguoi_khac` | Máy này đang là máy chấm công của người khác. | — |

- Công tắc tắt: nút Vào/Ra chạy như cũ dù máy chưa duyệt; dòng trạng thái vẫn hiện để nhân viên đăng ký sớm.
- Công tắc bật và máy không hợp lệ: nút Vào/Ra khoá, lý do lấy từ `check_block_reason`.
- Bấm Đăng ký/Xin đổi: nút chuyển "Đang gửi…", khoá; thành công thì dòng sang `cho_duyet` + toast "Đã gửi yêu cầu duyệt máy"; lỗi (409, mạng) thì toast lỗi, nút mở lại. Huỷ yêu cầu hỏi xác nhận một lần.
- Kết quả duyệt về qua SSE: dòng tự đổi + toast "Máy chấm công đã được duyệt" / "bị từ chối: <lý do>" / "đã bị thu hồi", không F5.
- Điện thoại: dòng xuống hàng, nút rộng hết bề ngang, chạm ≥ 44 px.

### Tab mới "Máy chấm công" (ô `cham_cong:approve_devices`, đứng sau tab "Yêu cầu chỉnh công")

- Đầu tab: dòng chữ "Chỉ chấm trên máy đã duyệt: Đang tắt/Đang bật". Ai có ô Điểm chấm công phạm vi cả công ty thì có công tắc ngay đó; bật cần hộp xác nhận "Từ lúc bật, người chưa có máy được duyệt sẽ không chấm được. Còn N máy đang chờ duyệt." Người khác chỉ thấy chữ.
- Hai tab con kiểu chip có số: Chờ duyệt (N) | Đang dùng (N) | Tất cả. Ô tìm theo tên/mã nhân viên. Chân bảng `PhanTrangDayDu`, phân trang + lọc ở máy chủ.
- Cột: Nhân viên (tên, mã ở dòng dưới), Phòng ban, Máy, Trạng thái (chip màu `--tt-*`), Gửi lúc, Đang dùng trước đó (chỉ khi là đổi máy), Lần chấm cuối, thao tác.
- Thao tác: Chờ duyệt ⇒ Duyệt, Từ chối (ô lý do bắt buộc). Đang dùng ⇒ Thu hồi (ô lý do tuỳ chọn, xác nhận). Chọn nhiều dòng chờ duyệt ⇒ "Duyệt N máy".
- Trạng thái: đang tải (khung xương bảng), trống ("Không có máy nào chờ duyệt."), lỗi (dòng lỗi + nút Thử lại).
- SSE `device_pending_changed` ⇒ tab tự tải lại, badge số chờ duyệt trên tab tự nhảy.
- Điện thoại: bảng cuộn ngang, cột Nhân viên ghim trái; nút thao tác không chỉ hiện khi hover.

### Tab "Điểm chấm công"

Không đổi (công tắc đặt ở tab Máy chấm công để người duyệt thấy ngay số máy còn chờ).

## Giả định đã tự chốt

- Tab Máy chấm công có ô quyền riêng `cham_cong:approve_devices` (cột `role_permissions.can_approve_devices`, nhãn "Duyệt máy chấm công", đặt ngay sau "Duyệt yêu cầu chỉnh công"), theo luật một ô = một tab. Ban đầu dùng chung ô `approve` của yêu cầu chỉnh công; chủ dự án chốt tách ngày 04/12/2026. Phạm vi vẫn lấy từ dòng Chấm công như các ô chi tiết khác. Migration 0499 bật ô mới cho mọi vai đang có `can_approve` ở dòng Chấm công nên không ai mất quyền; tab Yêu cầu chỉnh công giữ nguyên ô `approve`.
- SSE `device_pending_changed` vẫn gửi theo nhóm xem màn nhân sự (hub chỉ lọc theo màn, không theo ô); ai không có ô duyệt máy nhận tín hiệu thì gọi lại API và nhận 403/số 0, không lộ dữ liệu.
- Người duyệt được duyệt máy của chính mình (HCNS cũng cần máy); có nhật ký.
- Không giới hạn số lần xin đổi máy.

## Tài liệu

Cuốn `docs/huong-dan-cau-hinh/cau-hinh-he-thong.tex`, chương Nhân sự, phần Chấm công: thêm đoạn Máy chấm công (đăng ký, duyệt, công tắc bắt buộc, khi nào mở).

## Đợt 2 (05/12/2026) — tự nhận máy ở lần chấm đầu, luôn bắt buộc, vân tay phần cứng

Chủ dự án chốt 05/12: bỏ nút "Đăng ký máy này", bỏ hẳn công tắc (luật luôn bật), lần chấm đầu tự nhận máy; chặn "một điện thoại nhiều trình duyệt/tab ẩn danh cho nhiều tài khoản" bằng mã máy (cookie) + vân tay phần cứng. KHÔNG dùng IP.

### Luật

A. **Luôn bắt buộc.** Không còn công tắc. Lượt chấm GPS chỉ ghi khi cookie khớp máy `dang_dung` của chính người đó — trừ trường hợp tự nhận máy đầu (luật B).

B. **Tự nhận máy đầu.** Nhân viên "không có máy đang dùng" (không có bản ghi `dang_dung`; sửa 06/12/2026: máy bị thu hồi thì như chưa có máy, chủ dự án chốt "thu hồi rồi thì lần chấm tiếp theo phải tự đăng ký như lần đầu") mà lượt chấm đi qua đủ kiểm tra giờ/ca + trong vùng + sai số ⇒ tạo máy `dang_dung` ngay (`decided_by` NULL, `decided_at` = lúc đó, `tu_nhan` suy ra từ `decided_by IS NULL AND trang_thai IN (dang_dung, thu_hoi)`), cấp cookie, ghi lượt chấm. Huỷ mọi yêu cầu `cho_duyet` cũ của người đó. Không cần ai duyệt, không đẩy SSE. Ngoại lệ: luật D.

C. **Máy khác ⇒ tự gửi yêu cầu đổi máy.** Người ĐANG có máy `dang_dung` mà chấm từ trình duyệt không phải máy đó (không cookie, cookie là máy `tu_choi`/`thu_hoi`/`huy` của mình) ⇒ lượt chấm KHÔNG ghi; tạo yêu cầu `cho_duyet` (yêu cầu `cho_duyet` cũ của người đó chuyển `huy` — mỗi người tối đa MỘT yêu cầu chờ), cấp cookie mới, trả `success=false` kèm lời "Máy chấm công của bạn là "X". Đã gửi yêu cầu đổi sang máy này, chờ duyệt.". Không có máy đang dùng (kể cả vừa bị thu hồi) thì theo luật B. Đẩy SSE `device_pending_changed` CHỈ khi người đó trước đó chưa có yêu cầu chờ nào (người mới vào hàng chờ). Việc tạo yêu cầu / tự nhận chỉ xảy ra ở đúng chỗ lượt chấm sắp được ghi (sau kiểm tra giờ, toạ độ, trong vùng, sai số) — ngoài vùng thì trả lỗi ngoài vùng như cũ, không tạo gì.

D. **Trùng vân tay ⇒ chờ duyệt.** Ở luật B, nếu `van_tay` gửi lên trùng `van_tay` của một máy `dang_dung` hoặc `cho_duyet` của NGƯỜI KHÁC ⇒ không tự nhận; tạo yêu cầu `cho_duyet` như luật C, lời: "Máy này cần người duyệt xác nhận trước khi chấm. Đã gửi yêu cầu, chờ duyệt." (không nêu tên người kia cho nhân viên). Vân tay CHỈ dùng để giữ lại chờ duyệt, KHÔNG BAO GIỜ dùng để cho phép chấm.

E. **Chặn sớm (400, như hiện nay, không tạo gì):** cookie là máy `cho_duyet`/`dang_dung` của người khác ⇒ "Máy này đang là máy chấm công của người khác. Hãy chấm công trên máy của bạn."; cookie là yêu cầu `cho_duyet` của chính mình ⇒ "Máy này đang chờ duyệt. Chờ người duyệt xong mới chấm công được."

F. **Vân tay phần cứng** (FE tính, gửi kèm `POST /check`): SHA-256 hex của chuỗi chuẩn hoá từ các trị giống nhau giữa Chrome/Firefox/Samsung Internet trên cùng máy: `min(screen.width,screen.height)`, `max(...)`, `devicePixelRatio` làm tròn 2 số lẻ, `screen.colorDepth`, `navigator.hardwareConcurrency`, `navigator.maxTouchPoints`, `Intl.DateTimeFormat().resolvedOptions().timeZone`. KHÔNG dùng `deviceMemory`, WebGL renderer, canvas, platform, UA (khác nhau giữa trình duyệt). Không tính được (thiếu `crypto.subtle`) ⇒ gửi `null`. Máy chủ lưu `attendance_devices.van_tay` (String 64, null, index); máy `dang_dung` cũ chưa có vân tay thì điền ở lượt chấm thành công kế tiếp. Không hiện vân tay hay IP ở bất kỳ màn nào.

G. Duyệt / từ chối / thu hồi, ô quyền `cham_cong:approve_devices`, phạm vi, luật "một trình duyệt chỉ của một người" giữ như đợt 1.

### Dữ liệu (đợt 2)

- `attendance_devices.van_tay` String(64) NULL, index — migration mới.
- Gỡ model + bảng `attendance_settings` (migration `DROP TABLE IF EXISTS attendance_settings`), gỡ khỏi `docs/DB_SCHEMA.md`. Nhãn nhật ký `update_attendance_device_settings` GIỮ trong `audit_registry.py` cho dòng nhật ký cũ.
- Nhãn nhật ký mới `auto_attendance_device` = "Tự nhận máy chấm công"; `register_attendance_device` đổi nhãn thành "Gửi yêu cầu đổi máy chấm công".

### API (đợt 2)

- `POST /check` body thêm `van_tay: string | null` (≤64). Phản hồi `CheckResultOut` thêm `may_cho_duyet: bool` (true khi lượt bị giữ vì luật C/D). Máy chủ đặt cookie khi cấp mã mới (tự nhận hoặc yêu cầu mới) và khi chấm thành công (gia hạn) — trả 200 để cookie không bị mất (HTTPException bỏ cookie).
- `GET /me/status` → `may_cham = { trang_thai_may_nay, may_nay, may_dang_dung }` (BỎ `bat_buoc`). `trang_thai_may_nay` ∈ `dang_dung` | `chua_co_may` (bấm sẽ tự nhận) | `can_duyet` (bấm sẽ gửi yêu cầu) | `cho_duyet` | `cua_nguoi_khac`. `can_check=false` + `check_block_reason` CHỈ với `cho_duyet` và `cua_nguoi_khac`; `chua_co_may`, `can_duyet` thì nút chấm vẫn bấm được.
- `DeviceOut` thêm `tu_nhan: bool` và `trung_voi: string | null` (tên nhân viên có máy `dang_dung`/`cho_duyet` khác cùng vân tay; chỉ tính cho dòng `cho_duyet` ở `GET /devices`, còn lại null).
- GỠ `POST /me/device/register`, `GET /device-settings`, `PUT /device-settings` (và schema `DeviceSettingsIn/Out`). Giữ `POST /me/device/cancel`.

### Giao diện (đợt 2)

Dòng máy trong thẻ Trung tâm Chấm công (không còn nút Đăng ký):

| `trang_thai_may_nay` | Câu | Nút |
| --- | --- | --- |
| `dang_dung` | Máy chấm công: Chrome trên Android | — |
| `chua_co_may` | Lần chấm đầu tiên sẽ lấy máy này làm máy chấm công của bạn. | — |
| `can_duyet`, có máy đang dùng | Máy chấm công của bạn là Safari trên iPhone. Chấm ở đây sẽ gửi yêu cầu đổi sang máy này. | — |
| `can_duyet`, không có máy đang dùng | Máy chấm công cũ của bạn đã bị thu hồi. Chấm ở đây sẽ gửi yêu cầu dùng máy này. | — |
| `can_duyet`, `may_nay.trang_thai = tu_choi` | Thêm trước câu: "Máy này từng bị từ chối: <lý do>." | — |
| `cho_duyet` | Đang chờ duyệt máy này (gửi 08:12). | Huỷ yêu cầu |
| `cua_nguoi_khac` | Máy này đang là máy chấm công của người khác. | — |

- Vòng nút ghi "MÁY CHƯA ĐƯỢC DUYỆT" chỉ ở `cho_duyet`/`cua_nguoi_khac`. `chua_co_may`/`can_duyet` nút chấm như thường; bấm mà máy chủ trả `may_cho_duyet=true` ⇒ toast/băng báo đúng lời máy chủ, tải lại `/me/status` (dòng sang `cho_duyet`).
- Tab Máy chấm công: GỠ dòng công tắc + hộp xác nhận bật. Dòng `cho_duyet` có `trung_voi` ⇒ dưới tên máy một dòng cảnh báo màu cam "Có thể cùng một điện thoại với máy chấm công của <tên>." Cột người duyệt / "Duyệt lúc" của máy `tu_nhan` ghi "Tự nhận ở lần chấm đầu".
- Điện thoại 375px và màn rộng giữ chuẩn đã nghiệm thu ở đợt 1.
