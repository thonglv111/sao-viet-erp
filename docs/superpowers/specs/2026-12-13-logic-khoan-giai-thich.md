# Logic khoán khối sản xuất — giải thích lại từ code (13/12/2026)

Tài liệu chỉ đọc, không đổi code. Mọi số ở mục 4 chạy thật trên app thử SQLite riêng (cổng 8053/5197,
dữ liệu tự nạp, không đụng Postgres dev) và khớp tính tay. Ảnh ở thư mục `2026-12-13-logic-khoan-anh/`.

## Tóm tắt một đoạn

Tiền khoán ngày nay chỉ đi **một đường**: tab **Khoán** của Công đoạn khai giá và công thức → thợ bấm
**Ghi sản lượng** ở Việc của tổ, máy **chụp** giá, công thức, tuỳ chọn, bậc vào lần ghi → lúc mở màn
Lương, `KhoanKyService.tinh` chạy công thức cho từng lần ghi, chia tiền cho người được tick theo **lương
bù lỗ** (code gọi `luong_ca_may`), cộng ngày dừng máy, trích tổ trưởng, tính tăng ca khoán → bảng lương
so **lương khoán** với **lương bù lỗ theo công**, ăn bên lớn, rồi cộng tăng ca khoán và "Cộng thêm".
Bảng `piece_rates` (danh mục "Công việc khoán") và `don_vi_nang_suat` không còn tham gia tính tiền.

## 1. Luồng dữ liệu

```
Danh mục → Công đoạn → tab Khoán (cong_doan_khoan + cong_doan_khoan_phat_sinh)
   Đơn vị tính khoán | Giá cố định chung + Đơn giá chung | Bậc giá theo số màu
   Giá theo tổ (hoặc giá tổ × bậc) | Tuỳ chọn khi ghi | Việc phát sinh | Công thức khoán
        │  (giá CỦA TỔ làm việc, chọn bậc theo số kẽm của lệnh + tick)
        ▼
Việc của tổ → hộp Ghi sản lượng (san_xuat_batch + san_xuat_batch_nguoi + _phat_sinh)
   Số lượng làm được, người làm lần này, mặt in (lệnh AB), tuỳ chọn, việc phát sinh
   → CHỤP: don_gia, gia_co_dinh, cong_thuc, tuy_chon, bac vào lần ghi
   (danh mục đổi sau đó thì lần ghi hiện băng "Danh mục đã đổi", chỉ đổi khi bấm Cập nhật theo danh mục)
Việc của tổ → Báo dừng máy (khoan_dung_may): ngày, lý do, người hưởng
        │
        ▼
Lương → Cấu hình lương → Cơ chế lương (theo tổ): Chỉ tiêu ngày, Tổ trưởng ăn chia / ăn thưởng
Hồ sơ lương từng người: lương vị trí, trách nhiệm, phụ cấp, Cách trả lương (Lương khoán / Công nhật)
        │
        ▼
KhoanKyService.tinh(năm, tháng)   — services/khoan_ky.py, tính lại MỖI LẦN mở màn, không lưu kết quả
   tiền lần ghi = công thức(ảnh chụp) + Σ việc phát sinh       (hoặc số kế toán gõ đè)
   × luật ngày (tổ in: CN/lễ = 0; tổ khác: CN trùng lễ ×2)
   chia người tick theo lương bù lỗ → trích tổ trưởng → + dừng máy → + dòng tay
   tăng ca khoán = 50% phần quỹ ngày của tổ vượt chỉ tiêu ngày
        │
        ├──► Lương → Khoán theo tổ (xem, gõ đè tiền lần ghi, dòng tay, Cộng thêm)
        └──► Lương → Bảng lương tháng: cột Khoán, Tăng ca khoán, Cộng thêm khoán; ngăn soi từng dòng
             PayrollService._compute: max(lương khoán, bù lỗ theo công) + tăng ca khoán + cộng thêm
```

## 2. Từng màn làm gì

### 2.1 Danh mục → Công đoạn → tab Khoán

Ảnh: `01-tab-khoan-dan.png` (công đoạn không chia bậc), `02-tab-khoan-bai-in-bac-gia.png` (Bài in chia bậc,
ảnh lấy từ tài liệu Cấu hình). Bản Hà Phương tắt khoán nên không có tab này. File:
`frontend/src/pages/danh-muc/fields/KhoanCongDoan.tsx`, model `CongDoanKhoan` (`backend/app/models/cong_doan.py`).

Sáu khối, từ trên xuống:

| Khối | Ô | Nghĩa trong engine |
| --- | --- | --- |
| Đơn giá | Đơn vị tính khoán (bắt buộc), Giá cố định chung, Đơn giá chung (bắt buộc) | Đơn vị chỉ là NHÃN chụp vào lần ghi, không quy đổi gì. Hai giá chung dùng khi bảng Giá theo tổ để trống. Có bậc thì khối này chỉ còn ô đơn vị |
| Bậc giá theo số màu | Tên bậc, Từ màu, Đến màu, Chỉ khi có pha, Chỉ khi tick, rồi Cố định + Đơn giá cho từng tổ | Số màu = số kẽm một tay của lệnh (như Tính giá). Dò từ trên xuống, bậc khớp đầu tiên MÀ TỔ CÓ GIÁ thắng. Không khớp bậc nào thì thiếu giá |
| Giá theo tổ | Mỗi tổ phụ trách một dòng Giá cố định + Đơn giá | Để trống hết thì mọi tổ ăn giá chung. Điền một tổ thì tổ còn trống là THIẾU GIÁ (không lấy giá chung đoán) |
| Tuỳ chọn khi ghi | Tên hiện cho thợ, Tick ô / Gõ số, Gợi ý | Mỗi dòng thành một chip của công thức (mã tự sinh từ tên). Tick = 1, không tick = 0 |
| Việc phát sinh | Tên, Đơn giá, Đơn vị, Cách tính giá, giá từng tổ | Tiền = số lượng × đơn giá (hoặc × kết quả "Cách tính giá", vd `0.5 * gia_co_dinh`). Không cộng sản lượng |
| Công thức khoán | Ô công thức kéo thả chip | Kết quả LÀ tiền của lần ghi. Trống ⇒ 0 đ. Máy không tự nhân đơn giá |

Chip dùng được trong Công thức khoán (`bien_cong_thuc._RIENG_KHOAN` + toàn bộ chip quy cách lệnh):
`sl_ghi` (số thợ ghi), `gia_co_dinh`, `don_gia_khoan` (giá của tổ/bậc đã chụp), `so_lan_chay` (số lần ghi
cùng lệnh cùng công đoạn tới cuối kỳ, tối thiểu 1), `so_lan_thu_viec`, `chay_tiep`, `trung_khuon`,
`khuon_moi`, `tien_gio`, `tu_tro`, `gia_gom_uv`, các tuỳ chọn khi ghi, và mọi chip quy cách (`so_con`,
`so_mau`, `dai_in`…). Năm chip `so_lan_chay`, `so_lan_thu_viec`, `chay_tiep`, `trung_khuon`, `khuon_moi`
máy tự dò lúc tính lương, thợ không tick.

### 2.2 Việc của tổ → hộp Ghi sản lượng

Ảnh: `05-hop-ghi-san-luong.png`, `06-mo-lan-ghi.png` (lấy từ tài liệu Việc của tổ). File:
`frontend/src/pages/ThsxExecPanels.tsx` (`BatchForm`), máy chủ `services/san_xuat/san_luong.py`,
`viec_khoan.py`, `nguoi_ghi.py`.

- **Số lượng làm được**: một ô, gửi `tong = tot = số đó`, `hong = 0`. Hàng lỗi do KCS ghi. Không có ô giờ:
  kết thúc = lúc bấm, bắt đầu = lần ghi trước (chip `tien_gio` đọc khoảng này).
- **Người làm lần này**: tick sẵn mọi người của tổ đi làm hôm đó, thêm được người tổ khác. Đây là ẢNH CHỤP
  ai ăn tiền lần ghi (`san_xuat_batch_nguoi`). Bắt buộc ít nhất một người.
- **Khối Khoán**: tên công đoạn, giá của tổ ("150.000 đ một lần ghi + 30 đ một tờ"); công thức có chip khác
  thì ẩn giá (chủ xưởng 16/11). Lệnh in AB bắt chọn **Mặt A/B** (bậc theo kẽm mặt đó). **Bậc giá** hiện bậc
  lệnh rơi vào, đổi ngay khi tick tuỳ chọn. **Tuỳ chọn lần này**, **Việc phát sinh** (gõ số).
- Bàn tổ không có thành tiền. Lần ghi mở ra thấy đơn giá, bậc, tuỳ chọn; danh mục đổi thì có băng
  "Danh mục đã đổi" + nút **Cập nhật theo danh mục**; kỳ lương đã chốt thì chặn.
- **Sửa số** đổi được số, người, tuỳ chọn; đổi tuỳ chọn làm đổi bậc thì giá lấy ô (tổ, bậc mới) ở danh mục HIỆN TẠI.
- **Báo dừng máy** (`BaoDungMayModal.tsx`): ngày, Máy hư / Hết hàng, phiếu sửa, người hưởng. Ngày đó tổ ăn
  đúng một chỉ tiêu ngày.

### 2.3 Lương → Cấu hình lương → Cơ chế lương (theo tổ)

`CoCheTab.tsx`: chọn tổ thuộc khối Sản xuất thì có hai khối **Chỉ tiêu ngày** (mốc theo ngày áp dụng, đ/ngày
của CẢ TỔ) và **Tổ trưởng** (Ăn chia / Ăn thưởng, tỷ lệ %, áp cả tổ cha trên tổng các tổ con). Người đứng đầu
tổ lấy ở Phòng ban (`head_user_id`), phải có hồ sơ nhân viên.

Hồ sơ lương từng người (Lương nhân viên): **Cách trả lương** = Lương khoán / Công nhật (`an_cong_nhat`).
Chưa chọn thì người thử việc mặc định là công nhật.

### 2.4 Lương → Khoán theo tổ

Ảnh: `03-khoan-theo-to-dan.png`, `04-khoan-theo-to-may-in.png` (có bong bóng công thức khi rê chuột).
File: `tabs/KhoanTheoToTab.tsx`, `services/khoan_theo_to.py`, route `GET /api/luong/khoan-theo-to`.

Chọn tháng + tổ. Thứ tự khối: **Quỹ tổ** = Sản lượng + Dừng máy + Dòng tay + Tăng ca → dải chip tổ trưởng →
**Chia cho người** (Sản lượng, Dừng máy, Tổ trưởng chia, Ở tổ khác, Lương khoán, Phân bổ lương bù lỗ, Chênh
lệch, Lương chính, Cộng thêm, Ghi chú) → dòng đối chiếu quỹ → **Sổ sản lượng** (gộp theo ngày, mỗi lần ghi
một dòng: lệnh, khách, giấy, công đoạn, tuỳ chọn, việc phát sinh, số lượng, tiền, người tham gia kèm %) →
**Hỏng máy, dừng máy** → **Người của tổ làm ở tổ khác**. Cột lương bù lỗ, lương chính trống cho tới khi tạo
Bảng lương tháng.

Kế toán sửa tay đúng ba chỗ (`services/khoan_sua_tay.py`): gõ đè **Tiền** một lần ghi (xoá trắng = về số máy),
**dòng tay** cuối sổ (vào quỹ, trích tổ trưởng, không sinh tăng ca), cột **Cộng thêm** (± thẳng vào lương,
ngoài phép so). Kỳ đã chốt / đã chi thì khoá.

### 2.5 Lương → Bảng lương tháng

Cột Khoán, Tăng ca khoán, Cộng thêm khoán. Bấm số khoán mở ngăn soi `SoiKhoanKy.tsx`
(`GET /api/luong/lines/{id}/khoan-ky`): từng lần ghi, % chia, tổ trưởng, dừng máy, tăng ca khoán.
Trước khi chốt, máy gom cảnh báo "thiếu giá / công thức lỗi / chưa tick người / chưa có lương" (`_canh_bao_khoan`).

## 3. Luật tính

**Một lần ghi.** `tiền = eval(công thức ảnh chụp, ngữ cảnh)` + `Σ số lượng × đơn giá việc phát sinh`. Ngữ cảnh:
`sl_ghi = sl_ra = tot`, `sl_vao = tong` (hộp ghi gửi `tong = tot` nên ba số bằng nhau), `gia_co_dinh`,
`don_gia_khoan` = giá đã chụp của tổ/bậc, tuỳ chọn = giá trị đã chụp (thiếu = 0), chip máy dò, chip quy
cách lệnh. Lần ghi bị chặn (vào "thiếu giá", tiền 0, kế toán vẫn gõ đè được) khi: cấu hình Khoán đã gỡ,
không tick người, có người chưa có lương, tổ thiếu giá / không khớp bậc, công thức có `tien_gio` mà không có
giờ, công thức lỗi. Tiền âm vẫn giữ nhưng có cảnh báo.

**Luật ngày** (ngày giờ xưởng của giờ bắt đầu): tổ có cờ "Tổ in" thì sản lượng ngày CN / lễ = 0 (ngày đó ăn
công ở bảng lương); tổ khác ngày CN trùng lễ ×2.

**Chia cho người.** Tiền lần ghi chia cho người được tick theo tỷ lệ `luong_ca_may` = (vị trí + trách nhiệm) ×
(hệ số thử việc nếu đang thử việc) + phụ cấp tháng (ô Phụ cấp khác + khoản thu ở hồ sơ). UI gọi số này là
**Lương bù lỗ**. Mức lấy ở hồ sơ lương hiệu lực NGÀY CUỐI kỳ. Người ăn công nhật vẫn chiếm phần trong tỷ lệ
nhưng phần đó không trả, không dồn ai.

**Tổ trưởng.** Mốc hiệu lực ngày cuối kỳ. Quỹ = tiền sản lượng (đã áp luật ngày, chưa gồm tăng ca, dừng máy)
của tổ và mọi tổ con. Ăn chia: mọi phần × (1 − %), tổ trưởng nhận % × quỹ, dù không được tick lần nào. Ăn
thưởng: tổ trưởng nhận % × quỹ, không ai bị trừ.

**Dừng máy.** Mỗi ngày báo = đúng một chỉ tiêu ngày của tổ, chia người tổ trưởng tick theo lương bù lỗ. Không
vào quỹ so chỉ tiêu, không vào quỹ tổ trưởng. Tổ chưa khai chỉ tiêu thì không tính, có cảnh báo.

**Tăng ca khoán.** Mỗi (tổ, ngày): quỹ ngày = tổng tiền gốc các lần ghi (trước ×2 CN-lễ, trước trích tổ
trưởng). Vượt chỉ tiêu ngày thì 50% phần vượt chia theo phần của từng người hôm đó. Chỉ tiêu là của CẢ TỔ,
tổ không khai thì lấy của tổ cha gần nhất.

**Bảng lương** (`payroll_service._compute`, người thuộc khối Sản xuất, không ăn công nhật):
vế thời gian = (vị trí + trách nhiệm + phụ cấp) ÷ công chuẩn × công đi làm (không đếm công lễ nghỉ; tổ in
không đếm công gốc CN/lễ); vế khoán = tiền khoán (gồm tổ trưởng, dừng máy) + khoán km. Lấy bên lớn; tăng ca
khoán và Cộng thêm cộng SAU phép so. Khối SX không có tiền giờ tăng ca chấm công.

## 4. Ví dụ số (chạy thật trên app thử, tháng 12/2026)

Hồ sơ: Tuấn 6,6tr + 3,3tr + phụ cấp 6,6tr = **16,5tr**; Huy **14,5tr** (tổ Máy in 2 màu, cờ Tổ in, chỉ tiêu
1.250.000). Quí 8tr (tổ trưởng, ăn chia 5%), Trang 6,5tr, Thảo 6,5tr (tổ Dán - nhóm 1, chỉ tiêu 600.000).

**Bài in**, tổ Máy 2 màu: giá cố định 150.000, đơn giá 30 đ/tờ, tuỳ chọn Mực UV, việc phát sinh Thay kẽm
100.000 đ/bản. Công thức: `(gia_co_dinh × (1 − chay_tiep) + max(0, sl_ghi − 3000 × (1 − chay_tiep)) × don_gia_khoan) × (1 + muc_uv)`.

| Ngày | Lần ghi | Tính | Tiền |
| --- | --- | --- | --- |
| 01/12 | bài A 8.000 tờ | 150.000 + (8.000 − 3.000) × 30 | 300.000 |
| 01/12 | bài A chạy tiếp 2.000 tờ (máy tự dò `chay_tiep = 1`) | 0 + 2.000 × 30 | 60.000 |
| 02/12 | bài B 5.000 tờ, tick Mực UV | (150.000 + 2.000 × 30) × 2 | 420.000 |
| 03/12 | bài C 2.500 tờ + 1 bản thay kẽm | 150.000 + 0 + 100.000 | 250.000 |
| 04/12 | Báo dừng máy (máy hư) | 1 chỉ tiêu ngày | 1.250.000 |

Sản lượng 1.030.000 chia 16,5 : 14,5 ⇒ Tuấn 53,2% = 548.226, Huy 481.774. Dừng máy ⇒ Tuấn 665.323, Huy
584.677. Lương khoán: Tuấn **1.213.548**, Huy **1.066.452**. Không ngày nào vượt 1.250.000 ⇒ tăng ca khoán 0.

**Dán hộp**, tổ Dán - nhóm 1: tiền canh 50.000 (giá cố định), 25 đ/con, tuỳ chọn Không canh, phát sinh Dán lại
hàng lỗi 15 đ/con. Công thức: `(1 − khong_canh) × gia_co_dinh ÷ max(1, so_lan_chay − so_lan_thu_viec) + sl_ghi × don_gia_khoan`.

| Ngày | Lần ghi | Tính | Tiền |
| --- | --- | --- | --- |
| 01/12 | lệnh L1 lần 1, 12.000 con (Trang, Thảo) | 50.000 ÷ 3 + 12.000 × 25 | 316.667 |
| 02/12 | L1 lần 2, 15.000 con | 16.667 + 375.000 | 391.667 |
| 03/12 | L1 lần 3, 8.000 con + 400 con dán lại (Quí, Trang) | 16.667 + 200.000 + 6.000 | 222.667 |
| 03/12 | L2 6.000 con, tick Không canh | 0 + 150.000 | 150.000 |

Quỹ 1.081.000; tổ trưởng 5% = 54.050. Trang: (316.667 + 391.667) × ½ + 222.667 × 6,5/14,5 + 150.000 × ½ =
528.983, × 95% = **502.534**. Quí: 222.667 × 8/14,5 × 95% = 116.708 + 54.050 = **170.758**. Thảo **407.708**.
Cả ba khớp màn Khoán theo tổ (ảnh 03).

**Sang bảng lương** (minh hoạ, không chạy): Tuấn đi 24 công, công chuẩn 26 ⇒ bù lỗ theo công = 16,5tr ÷ 26 ×
24 = 15.230.769. Tháng thật có hàng chục lần ghi; nếu lương khoán thấp hơn số này thì Tuấn ăn 15.230.769
(cột Khoán vẫn hiện tiền khoán, `luong_cong` là phần bù thêm), cao hơn thì ăn khoán. Tăng ca khoán cộng sau.

## 5. `piece_rates` và `don_vi_nang_suat` — hiện trạng

- `cong_doan_dau_viec` (đầu việc + năng suất + `don_vi_nang_suat`) **đã gỡ 18/09/2026** (mg 0320, 0321), cùng
  `lsx_cong_doan.don_vi_nang_suat`. Ghi nhớ cũ "hai đơn vị khoán tách rời" nói về bảng này, nay không còn
  trong code. Thứ còn lại tương ứng: **Đơn vị tính khoán** (`cong_doan_khoan.unit`, nhãn tiền) và đơn vị của
  CHẶNG (`san_xuat_batch.don_vi`, số thợ ghi). Hai đơn vị này vẫn độc lập, máy không quy đổi giữa chúng.
- `piece_rates` (danh mục "Công việc khoán") còn bảng nhưng không còn mục menu, không đăng ký danh mục, không
  vào tính tiền: lần ghi mới luôn `piece_rate_id = NULL`; `PieceWorkService` ở `deps.py` dựng rỗng nên
  `khoan_map` luôn `{}`. Chỉ còn để đọc lần ghi cũ (băng "Danh mục đã đổi"). Seed demo (`seed_luong_ban_sx`)
  vẫn nạp `piece_rates`, không nạp `cong_doan_khoan`.
- Chip `don_gia_khoan` ở ô khác (quy đổi, giờ máy) luôn = 0 (`MAC_DINH_TANG_LENH`); chỉ ô Công thức khoán và
  Cách tính giá của việc phát sinh có số thật.

## 6. Quyền xem tiền

| Chỗ | Gác | Ghi chú |
| --- | --- | --- |
| Danh mục Công đoạn, tab Khoán | ô **Xem giá** (`dm_cong_doan:view_cost`), xoá số ở router (`_che_tien_khoan`) | Người không có ô vẫn lưu được, router giữ giá cũ. Công thức, bậc, tuỳ chọn vẫn hiện (công thức có thể chứa hằng tiền như `50000`) |
| Việc của tổ, hộp ghi và lần ghi | KHÔNG gác tiền | Thợ thấy giá của tổ mình theo ý chủ xưởng 18/09 ("phải hiển thị cả đơn giá") |
| Khoán theo tổ | `luong:view_payroll_table` + phạm vi nhân sự phải bao trọn người trên màn (thiếu ⇒ 403 hoặc ẩn tổ) | Sửa tay cần `luong:update` |
| Ngăn soi khoán dòng lương | ô xem cấu hình lương + phạm vi | |
| Chỉ tiêu ngày, tổ trưởng | xem: ô cấu hình lương; sửa: ô sửa cấu hình | |

## 7. Code và tài liệu nói khác nhau

Cập nhật 13/12/2026: năm điểm dưới đây đã sửa chữ cho khớp code ở commit `af1ddee4` (không đổi logic); tài liệu
Cấu hình có thêm mục "Lương khoán khối Sản xuất". Các điểm đáng ngờ ở mục 8 chưa đụng, chờ bàn.

1. **Ghi chú trên màn Cơ chế lương** (`CoCheTab.tsx`): "lương khoán (sản lượng + tăng ca khoán) so với lương
   thời gian (theo công + tăng ca theo giờ). Thử việc luôn ăn lương thời gian." Code: tăng ca khoán KHÔNG vào
   phép so (cộng sau), khối SX không có tiền giờ tăng ca, thử việc chỉ mặc định công nhật, HCNS chọn Lương
   khoán thì vẫn so hai lương. Ba ý sai trên chính UI.
2. **Tài liệu Cấu hình, bảng chip**: "Đơn giá khoán: đơn giá của chính đầu việc khoán đang khai" — đầu việc
   đã gỡ; thực tế là giá của tổ (hoặc ô tổ × bậc) chụp lúc ghi. Câu mô tả chip trong code
   (`bien_cong_thuc.py`, hiện ở popover chip) cũng nói "ảnh chụp lúc bước chọn đầu việc".
3. **Tài liệu Cấu hình, "SL vào / ra của công đoạn"** ghi dùng được ở công thức khoán theo đơn vị vào/ra của
   bước; ở khoán thực tế cả hai đều = số thợ ghi.
4. **Tài liệu Cấu hình thiếu hẳn** phần chia tiền: chia theo lương bù lỗ, tổ trưởng ăn chia / ăn thưởng, chỉ
   tiêu ngày, tăng ca khoán, dừng máy, luật CN/lễ, màn Khoán theo tổ và ba chỗ sửa tay. Chỉ có một câu ở hồ
   sơ lương "Lương khoán so lương theo công với tiền khoán rồi lấy bên cao hơn". Không có cuốn hướng dẫn Lương.
5. **Ghi chú code lỗi thời** (không ảnh hưởng tiền nhưng dễ dẫn sai): `san_xuat_batch.cong_thuc_khoan_snapshot`
   ghi `"" = tiền = giá cố định + SL × đơn giá` (thực tế "" = 0 đ); `piece_rate_id` ghi "BẮT BUỘC cho mẻ mới"
   (thực tế luôn NULL); docstring `piece_work.py` mô tả tầng tính tiền đã bỏ.

## 8. Điểm đáng ngờ, khó dùng

Đã kiểm trong code (và số ở mục 4 khi có ghi):

1. **Lệnh vắt kỳ trả tiền canh quá tay.** `so_lan_chay` đếm số lần ghi tới cuối kỳ ĐANG TÍNH. Lệnh dán ghi 2
   lần tháng 11 (mỗi lần 50.000 ÷ 2), 1 lần tháng 12 (50.000 ÷ 3) ⇒ tổng canh 66.667 thay vì 50.000. Kỳ trước
   đã chốt nên không tự sửa; hiện dựa vào kế toán gõ tay (ghi nhớ cũ nói "lệnh vắt kỳ: kế toán sửa tay").
2. **Tổ trưởng lồng nhau phụ thuộc thứ tự — đã thử, có thật.** Khối tổ trưởng duyệt từng mốc và nhân thẳng
   phần người `× (1 − %)` tại chỗ; mốc duyệt sau đọc số đã bị trừ. Thứ tự duyệt = thứ tự tổ có mốc tổ trưởng
   SỚM NHẤT (`repo.to_truong` xếp theo ngày áp dụng rồi theo id, dict giữ chỗ lần đầu gặp tổ), không theo cây tổ.
   Thử trên bản sao app thử: thêm tổ trưởng "Đỗ Quản Đốc" cho tổ cha Sản xuất ăn chia 10%, tổ con Dán vẫn
   Quí ăn chia 5% (script `scratchpad\rig\to_truong_long.py`, gọi đúng API màn Khoán theo tổ):

   | Mốc tạo trước | Quỹ tổ cha tính trên | Quản đốc nhận | Quí nhận (tổ trưởng) | Thợ Dán |
   | --- | --- | --- | --- | --- |
   | Dán (tổ con) | 1.030.000 + 1.081.000 × 95% = 2.056.950 | 205.695 | 54.050 | × 0,855 |
   | Sản xuất (tổ cha) | 1.030.000 + 1.081.000 = 2.111.000 | 211.100 | 1.081.000 × 90% × 5% = 48.645 | × 0,855 |

   Thợ nhận như nhau ở hai ca (Trang 452.280, Thảo 366.938, Quí phần sản lượng 105.037), tổng hai tổ trưởng
   cũng như nhau (259.745); chỉ 5.405 đ (= 5% × 10% × quỹ Dán) đổi chủ giữa quản đốc và tổ trưởng tổ con,
   tuỳ ai khai trước. Kèm hai hệ quả cùng gốc: phần tổ trưởng tổ con KHÔNG bị tổ cha trích (nằm ngoài `phan`),
   còn phần sản lượng chính tổ trưởng tổ con làm thì bị trích. Thợ tổ in (Tuấn, Huy) cũng bị trích 10% dù
   tổ in không có tổ trưởng riêng. Màn Khoán theo tổ của tổ cha hiện Quỹ tổ = 0 (tổ cha không có lần ghi)
   nhưng quản đốc vẫn nhận 205.695/211.100. Cần chủ chốt một luật: mỗi tổ trưởng lấy % trên quỹ GỐC (thợ ×
   (1 − 5% − 10%) = 0,85) hay trích nối tiếp từ trên xuống / dưới lên; chưa có test cho ca này.
3. **Tỷ lệ chia dùng mức lương NGÀY CUỐI kỳ.** Người tăng lương hay hết thử việc giữa tháng: mọi lần ghi cả
   tháng chia theo mức cuối tháng, kể cả lần ghi lúc còn thử việc. Trong khi chip `so_lan_thu_viec` lại xét
   trạng thái tại ngày ghi. Hai cách nhìn thời điểm khác nhau.
4. **Đơn vị tính khoán chỉ là nhãn.** Bắt buộc nhập nhưng không nhân, không quy đổi; `sl_ghi` luôn theo đơn vị
   chặng (tờ in, con…). Khai "m²" mà chặng đếm tờ thì công thức phải tự đổi; không có cảnh báo khi hai đơn vị lệch.
5. **Khoán tính lại mỗi lần mở màn, không lưu số.** Màn Khoán theo tổ, bảng lương, ngăn soi đều gọi lại
   `KhoanKyService.tinh` cho cả xưởng. Sửa chỉ tiêu, tổ trưởng, hồ sơ lương, giờ xưởng là số cũ đổi theo (trừ
   khi kỳ đã chốt, dòng lương đã đóng băng). Không có "ảnh chụp kỳ" để so trước/sau.
6. **Công thức khoán khó viết.** Ô kéo thả bày khoảng 27 chip một lượt (quy cách giấy, khổ, số trang… lẫn chip
   khoán), công thức thật dài như ví dụ Bài in ở trên. Thợ không thấy công thức (bị ẩn), kế toán chỉ thấy khi rê
   chuột từng số. Biến thể giá (keo khác, canh khác) đang phải gộp vào một công đoạn bằng tick + công thức.
7. **Ba cách nói "không có tiền" khác nhau**: công thức trống ⇒ 0 đ im lặng (lần ghi biến khỏi sổ); thiếu giá
   ⇒ dòng 0 đ có lý do; công thức có lượng mà thiếu `don_gia_khoan` ⇒ chỉ cảnh báo, tiền = số lượng (1 tờ = 1 đ).
   Người khai dễ nhầm loại thứ nhất là "chưa ai làm".
8. **Bậc giá chỉ theo số màu + một tick.** Bậc "ô trống = tổ không chạy bậc này" rồi dò tiếp xuống bậc dưới:
   điền nhầm trống một ô là lệnh rơi sang bậc rẻ hơn mà không báo. Lệnh AB 4/4 không chọn mặt ra 8 màu, không
   khớp bậc nào (hộp ghi đã bắt chọn mặt, nhưng bài ghép chỉ có số màu gộp nên không tách mặt được).
9. **Màn Khoán theo tổ ở 1.500 px bị cắt** cột tiền từng người ở Sổ sản lượng (ảnh 04, cột cuối "159.…"); bong
   bóng công thức che các dòng dưới. Lệnh, khách, giấy chỉ có khi công việc gắn lệnh thật.
10. **Giá khoán lộ ở bàn tổ nhưng che ở danh mục.** Có chủ ý (mục 6), nhưng cùng một con số lúc là "tiền lương
    phải gác", lúc lại công khai cho thợ; cần chốt lại nếu làm lại.
11. **Tổ trưởng ăn chia trích cả lần mình không làm, và tính cả tổ con**; dừng máy và dòng tay không bị trích
    như nhau (dòng tay bị trích, dừng máy không). Đúng spec nhưng khó giải thích với thợ.

## Phụ lục: file nguồn chính

Backend: `services/khoan_ky.py` (engine kỳ), `services/san_xuat/viec_khoan.py` (chụp giá, bậc, băng danh mục
đổi), `services/san_xuat/san_luong.py` (ghi), `services/khoan_theo_to.py`, `services/khoan_sua_tay.py`,
`services/payroll_service.py` (`muc_khoan`, `_compute`, `khoan_ky`), `services/bien_cong_thuc.py` (chip),
`repositories/khoan_ky_repo.py`, `routers/cong_doan.py` (gác tiền), `routers/payroll.py` (route
`/api/luong/khoan-*`), model `cong_doan.py`, `san_xuat_san_luong.py`, `payroll.py`.
Frontend: `pages/danh-muc/fields/KhoanCongDoan.tsx`, `pages/ThsxExecPanels.tsx`, `pages/BaoDungMayModal.tsx`,
`pages/nhan-su-luong/luong/tabs/KhoanTheoToTab.tsx`, `components/SoiKhoanKy.tsx`,
`cau-hinh/tabs/CoCheTab.tsx` (+ `ChiTieuNgayEditor`, `ToTruongEditor`), `luong/tabs/KhoanGoTay.tsx`.
Tài liệu: `docs/huong-dan-cau-hinh/cau-hinh-he-thong.tex` mục `danh-muc-khoan` và phụ lục chip;
`docs/huong-dan-viec-cua-to/huong-dan-viec-cua-to-va-kcs.tex` mục Ghi sản lượng.

App thử dùng để chụp: `C:\Users\Windows10 Pro\AppData\Local\Temp\claude\s\375521147115\scratchpad\rig\rig.py`
(`serve` / `admin` / `seed`), DB `khoan.db` cùng thư mục, đã tắt.
