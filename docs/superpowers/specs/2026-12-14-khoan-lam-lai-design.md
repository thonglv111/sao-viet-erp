# Làm lại tab Khoán và năm chỗ hở của khoán khối Sản xuất (14/12/2026)

Spec thiết kế, chưa code. Nguồn: [đối chiếu sổ T08](2026-12-13-khoan-doi-chieu-so-t08.md), [bản giải thích logic khoán](2026-12-13-logic-khoan-giai-thich.md), mockup ở `docs/mockups/tab-khoan-cong-thuc/` (phương án B ghép bảng chip của A).

## Điều phối đã chốt

Chủ chốt phương án B của mockup, ghép thêm bảng chip chia nhóm có giải thích của A, và đưa năm chỗ hở vào cùng đợt. Thứ tự làm: A (tab Khoán), rồi chỗ hở 5, 4, 1, 2, 3.

A. Tab Khoán
- Tuỳ chọn tick khai được hai giá trị: tick thì bằng bao nhiêu, không tick thì bằng bao nhiêu.
- Tuỳ chọn gõ số khai được bảng bậc nhỏ (Từ, Đến, Ra) để chip ra thẳng số.
- Chip hệ thống dạng 0/1 (Mực UV, Tự trở…) khai được giá trị riêng cho từng công đoạn.
- Bảng chip chia 4 nhóm, có ô tìm, mỗi chip một dòng giải thích.
- Ô thử chạy thật công thức, kèm giá trị từng chip.
- Công thức cũ chạy y nguyên: mặc định tick là 1/0, không có bảng bậc thì ra đúng số gõ. Không migrate làm đổi tiền lần ghi cũ, vì lần ghi đã chụp công thức và tuỳ chọn.

B. Năm chỗ hở
1. Kíp chia tỷ lệ cố định: tổ khai danh sách kíp, mỗi kíp là tập người kèm tỷ lệ từng người, tổng 100%. Lần ghi có tập người tick đúng bằng một kíp thì chia theo tỷ lệ kíp. Không khớp kíp nào thì chia theo lương ca máy như nay. Máy 7 vắng người làm tập người không khớp, quay về lương ca máy (giả định, ghi rõ). Tỷ lệ chụp vào lần ghi như giá.
2. Bù lỗ cố định theo tháng: hồ sơ lương có tuỳ chọn "bù lỗ cố định" kèm mức tiền. Bật thì kỳ lương lấy max(lương khoán, mức cố định) thay cho bù lỗ theo công. Tăng ca khoán và "Cộng thêm" cộng sau như nay. Tiền nên gác quyền ở router.
3. Việc không gắn lệnh (giấy cắt MĐ): ghi sản lượng cho bỏ trống lệnh, gõ tên khách ngoài và các số chip lệnh cần (dài, rộng, định lượng). Tiền vẫn tính bằng công thức khoán của công đoạn, chip lệnh lấy từ số gõ tay. Lần ghi vào khoán kỳ như thường, không đụng lệnh, kho, tiến độ.
4. Giá theo khách: loại tuỳ chọn khai sẵn mới "theo khách của lệnh", gồm bảng (khách, giá trị) kèm giá trị mặc định cho khách ngoài bảng. Chip ra số (ví dụ Đại Thắng Lợi 300, khách khác 150).
5. Cờ "không trả": lần ghi có cờ không trả kèm lý do chọn từ danh sách (Không thấy lệnh, Dư số lượng, Thiếu NPL, Khác có ô ghi). Sản lượng vẫn tính cho lệnh, tiền khoán ra 0. Người có quyền sửa khoán (kế toán) bật ở màn Khoán theo tổ, có nhật ký, tên người bật do máy chủ gán.

## Đối chiếu với code: chỗ khớp và chỗ vướng

Khớp nguyên văn thiết kế: công thức đã chụp vào lần ghi (`san_xuat_batch.cong_thuc_khoan_snapshot`, `tuy_chon_khoan`) nên đổi tab không đổi tiền lần cũ; ô tiền và nhật ký kế toán đã có khuôn (`KhoanSuaTayService._ghi`, `audit_registry.py`).

Vướng, thiết kế cần chỉnh nhẹ hoặc cần chủ xác nhận:

1. **Chip hệ thống không nằm trong ảnh chụp tuỳ chọn.** `Mực UV`, `Tự trở`, `Giá đã gồm UV`, `Trùng khuôn`… sinh lúc tính kỳ từ quy cách lệnh (`khoan_ky._ngu_canh`, `chip_lenh`), không phải từ `tuy_chon_khoan`. Giá trị khai riêng theo công đoạn nếu chỉ đọc danh mục lúc tính kỳ thì sửa danh mục sẽ đổi tiền lần cũ, trái nguyên tắc "đã chụp". Quyết định: chụp thêm cột `san_xuat_batch.chip_he_thong_snapshot` lúc ghi; lần ghi cũ NULL nghĩa là không đè gì.
2. **Tuỳ chọn tick hai giá trị: chụp số đã giải.** Engine hiện đọc `gia_tri` của ảnh chụp thẳng làm số chip. Quyết định: lúc ghi máy chủ giải tick thành số rồi lưu vào `gia_tri` (kèm `chon` 0/1 để hiện lại ô tick). Engine `_ngu_canh` không phải đổi, lần cũ `gia_tri` 1/0 chạy y nguyên.
3. **Kíp: không có chỗ lưu tỷ lệ theo người.** `san_xuat_batch_nguoi` chỉ có `so_luong` (Hà Phương, số làm riêng). Thêm `ty_le` riêng. Engine chia theo `w = luong_ca_may` tại bốn nơi (`khoan_ky.py` quanh dòng 421, 559, 632, 720); tổ trưởng, ngày CN/lễ, tăng ca khoán đều đọc `w` nên chỉ cần thay `w` bằng tỷ lệ kíp ở chỗ dựng `w`, các luật sau giữ nguyên. Khi chia theo kíp, người chưa có lương ca máy không còn chặn lần ghi (khác nay: `chua` chặn), nhưng tăng ca khoán vẫn chia theo `w` của chính nó nên nhánh tăng ca giữ lương ca máy, nói rõ trong tài liệu.
4. **Bù lỗ cố định: tăng ca giờ chỉ dính tổ Giao hàng.** Với tổ Sản xuất `ve_thoi_gian = bu_lo_theo_cong` (`payroll_service.py` quanh 1748); thay `bu_lo_theo_cong` bằng mức cố định đủ cho tổ Sản xuất. Công thức chung giữ chỗ cho `gio_tc_du`, `tc_dem_du` của Giao hàng. Giả định cần chủ xác nhận: mức cố định KHÔNG nhân theo công đi làm (người nghỉ nửa tháng vẫn đủ mức). Nếu chủ muốn tính theo công thì thêm một dòng nhân `cong_bu_lo / cong_chuan`.
5. **Việc không gắn lệnh chạm ràng buộc `san_xuat_batch.cong_viec_id` NOT NULL.** Mọi chỗ đọc lần ghi (tính kỳ, Sản lượng, Khoán theo tổ, KCS, kho) join qua công việc để lấy tổ, lệnh, bài. Quyết định: thêm `department_id`, `cong_doan_id`, `viec_ngoai` (JSON) trên lần ghi và cho `cong_viec_id` NULL, kèm bước rà mọi truy vấn join trước khi đổi (Task 11 của plan). Phương án thay thế nhẹ hơn nhưng bẩn hơn: sinh một công việc giả "ngoài lệnh" cho mỗi (tổ, công đoạn); không chọn vì công việc giả lọt vào bảng việc của tổ. Cần chủ xác nhận hướng cho `cong_viec_id` NULL.
6. **Dòng tay của kế toán đã có** (`khoan_dong_tay`, không gắn lệnh, kế toán gõ tiền, chia theo lương ca máy). Chỗ hở 3 khác: tổ tự ghi và tiền ra bằng công thức. Hai chức năng giữ riêng, không gộp.
7. **Danh sách lý do "không trả" cố định.** Ghi nhớ của dự án thiên về danh mục động, nhưng DB trắng không seed (`SEED_DEMO=false`) nên danh mục động rỗng thì không dùng được. Quyết định: bốn lý do là hằng số hệ thống (`khong_tra.LY_DO`), ô "Khác" bắt buộc ghi chú; nếu chủ muốn thêm lý do thì làm danh mục sau.
8. **Khách của lệnh** lấy qua `lsx.order_id` rồi `orders.customer_id`; lệnh không có đơn thì chip theo khách ra giá trị mặc định. Chủ chốt 14/12: KHÔNG dò theo tên. Bảng giá theo khách khai bằng cách chọn khách trong danh mục và lưu theo `customer_id`. Việc không gắn lệnh (chỗ hở 3) cho chọn khách trong danh mục (lưu `customer_id`, chip tra bảng bình thường) hoặc gõ tên tự do khi khách chưa có (lưu `khach_ten`, chip ra giá trị mặc định, không so chuỗi).
9. **Mockup đợt trước đã giả định** tên bậc Bế, Dán là tên tạm và chip hệ thống khai giá trị theo công đoạn (nay đã chốt ở A).

## Thiết kế từng phần

### A. Tab Khoán

Cấu trúc `cong_doan_khoan.tuy_chon` giữ là JSON, mỗi phần tử mở rộng (khoá cũ giữ nguyên):
`{ma, ten, kieu: "co_khong"|"so"|"theo_khach", goi_y, gia_co?: number (mặc định 1), gia_khong?: number (mặc định 0), bang?: [{tu, den, ra}], theo_khach?: {bang: [{customer_id, ra}], mac_dinh}}`.

- `co_khong`: thợ tick, chip = `gia_co` hoặc `gia_khong`.
- `so`: thợ gõ số. Có `bang` thì chip = `ra` của dòng có `tu <= số <= den` (`den` trống = không chặn trên); số không rơi dòng nào = 0. Không có `bang` thì chip = số gõ.
- `theo_khach`: thợ không nhập; chip tra khách của lệnh.
Cột mới `cong_doan_khoan.gia_tri_chip` JSON `{ma_chip: {co, khong}}` cho chip hệ thống 0/1; chip không khai = giá trị cũ (1/0). Danh sách chip hệ thống khai được lấy từ cờ `loai: "0/1"` ở `bien_cong_thuc.py`, không hardcode ở giao diện.
Ảnh chụp lúc ghi: `tuy_chon_khoan[].gia_tri` là số đã giải, thêm `chon`; `san_xuat_batch.chip_he_thong_snapshot` JSON `{ma_chip: số}`.
API: `GET /bien-cong-thuc` trả thêm `nhom` và `goi` cho mỗi chip; `POST /cong-doan/{id}/khoan/thu` nhận số liệu mẫu và công thức nháp, trả tiền và giá trị từng chip (dùng `safe_eval`, không ghi DB).
Giao diện: khối Tuỳ chọn khi ghi có cột giá trị khai sẵn; bảng chip chia nhóm (Từ lần ghi, Từ lệnh, Tuỳ chọn tự khai, Giá của tổ hoặc bậc), ô tìm, một dòng giải thích mỗi chip; ô thử dưới công thức. Mọi chữ tiếng Việt dễ hiểu.

### B1. Kíp
Bảng `to_kip` (`id`, `department_id`, `ten`, `thu_tu`), bảng `to_kip_nguoi` (`kip_id`, `employee_id`, `ty_le` Numeric(7,4)), ràng buộc tổng tỷ lệ mỗi kíp = 100 do service kiểm. Khớp kíp = tập `employee_id` tick đúng bằng tập người của kíp (không thừa không thiếu). Nhiều kíp cùng tập người thì lấy kíp tạo trước (không cho khai trùng tập, chặn ở service). Lúc ghi (`chuan_hoa_khi_ghi` và nơi tạo `SanXuatBatchNguoi`) ghi `ty_le` cho từng người; sửa kíp sau không đổi lần cũ. Engine: dựng `w` từ `ty_le` khi mọi người của lần ghi đều có `ty_le`.

### B2. Bù lỗ cố định
`employee_salaries.bu_lo_co_dinh` `_MONEY` NULL (NULL = theo công). `payroll_lines.bu_lo_co_dinh` Boolean chụp vào dòng lương. Quyền: ô tiền chỉ trả ra JSON khi người xem có `view_cost` của ô lương (đúng luật `permissions-and-money.md`).

### B3. Không gắn lệnh
Xem vướng 5. `viec_ngoai = {customer_id?, khach_ten?, ...chip lệnh gõ tay}`: chọn khách trong danh mục thì có `customer_id`; gõ tự do thì chỉ có `khach_ten`, không có `customer_id`; chip lệnh nhận từ đây qua `ngu_canh_lenh`. Không tạo `SanXuatBanGiao`, không trừ kho, không đẩy tiến độ lệnh.

### B4. Giá theo khách
Là loại `theo_khach` của tuỳ chọn ở A; chung migration, chung giao diện.

### B5. Không trả
Giao diện lồng vào Sổ sản lượng của màn Khoán theo tổ hiện có (`KhoanTheoToTab.tsx`, bảng `BangSo`): không thêm nút lên từng dòng, không thẻ số to. Bấm dòng mở ô Tiền (đã sửa tay được qua `OGo`), trong ô có lựa chọn lý do (Trả bình thường, Không thấy lệnh, Dư số lượng, Thiếu NPL, Khác); lần ghi không trả hiện chip "Không trả: lý do" ở ô Công đoạn (cùng chỗ chip `chua_tinh`) và ô Tiền ra 0 đ kèm số máy gạch ngang.
`san_xuat_batch.khong_tra` Boolean, `khong_tra_ly_do` String(24) (khoá hằng số), `khong_tra_ghi_chu` String(200), `khong_tra_boi_id` Integer, `khong_tra_luc` DateTime. Máy chủ gán người bật từ tài khoản. `KhoanKyService.tinh`: `khong_tra` thì `tien = 0` sau khi tính (để ngăn soi vẫn hiện số máy tính và câu "không trả"), lần ghi không vào quỹ tổ, không chia người, không tính tổ trưởng. Nhật ký `payroll_khoan_khong_tra`.

## Migration và schema (số tiếp theo sau `0523_xep_lich_bo_hen`)

| Mã | Việc |
| --- | --- |
| 0524_khoan_gia_tri_chip | `cong_doan_khoan.gia_tri_chip` JSON |
| 0525_batch_chip_he_thong | `san_xuat_batch.chip_he_thong_snapshot` JSON |
| 0526_batch_khong_tra | năm cột không trả trên `san_xuat_batch` |
| 0527_to_kip | bảng `to_kip`, `to_kip_nguoi`; cột `san_xuat_batch_nguoi.ty_le` |
| 0528_bu_lo_co_dinh | `employee_salaries.bu_lo_co_dinh`, `payroll_lines.bu_lo_co_dinh` |
| 0529_batch_viec_ngoai | `san_xuat_batch.viec_ngoai`, `department_id`, `cong_doan_id`; `cong_viec_id` thành NULL |

Mỗi migration viết vào `backend/app/db_migrations.py`, đọc cột bằng inspector trước lệnh ghi đầu tiên, backfill raw SQL đích danh cột, chạy lại được. Mọi bảng và cột mới phải có trong `docs/DB_SCHEMA.md` (guard `test_schema_documented` và hook pre-commit chặn nếu thiếu). `audit_registry.py` thêm nhãn: `payroll_khoan_khong_tra`, `khoan_kip_tao`, `khoan_kip_sua`, `khoan_kip_xoa`, `payroll_bu_lo_co_dinh`.

## Tài liệu PDF phải sửa cùng lượt

- `docs/huong-dan-cau-hinh/cau-hinh-he-thong.tex`, mục 4.6 "Tiền khoán của công đoạn" (nhãn `danh-muc-khoan`, dòng 1113) và nơi nhắc Khai kíp ở tổ, bù lỗ cố định ở hồ sơ lương; biên dịch lại `.pdf`, chụp lại ảnh tab Khoán.
- `docs/huong-dan-viec-cua-to/huong-dan-viec-cua-to-va-kcs.tex`, mục "Ghi sản lượng" (nhãn `ghi-san-luong`, dòng 284): ghi không gắn lệnh, tick người theo kíp.
- `docs/superpowers/specs/2026-12-13-logic-khoan-giai-thich.md` (giải thích khoán): cập nhật theo logic mới; không phải PDF nhưng mô tả logic.
- Cuốn kế toán Khoán theo tổ (nếu có mục ở `docs/` hướng dẫn nhân sự lương) nhắc cờ không trả và bù lỗ cố định; kiểm khi làm.
Nguyên tắc dự án: chưa sửa doc thì chưa báo xong.

## Ngoài phạm vi
Xe tải (khoán km), tính tiền giờ, dừng máy, chỉ tiêu ngày, và các điểm đáng ngờ mục 8 của bản giải thích (tiền canh qua hai kỳ, thứ tự trích tổ trưởng) chưa đụng.
