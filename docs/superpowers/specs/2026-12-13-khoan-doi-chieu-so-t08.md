# Đối chiếu sổ khoán T08/2026 với tab Khoán hiện tại (13/12/2026)

Tài liệu chỉ đọc, không đổi code. Mục đích: làm đầu vào để thiết kế lại tab Khoán của Công đoạn, vì chủ dự án thấy tab khó dùng và không bao hết các trường hợp.

## Nguồn và cách đọc

- `D:\BẢNG LƯƠNG T08.2026 ( 12.09).xls` (bản mới nhất, chứa đủ các sheet tổ, 77 sheet) là nguồn chính. `D:\SAN LUONG T08.2026.xls` chỉ dùng xem hai sheet gom `TH SL t8` (VLOOKUP gom ~61.800 dòng từ các sheet tổ theo mã dòng, cột Q "HT" gõ tay) và `BL CT` (bảng lương, cột Q "Lương KD/Sản lượng" đang `#REF!`). `D:\lk_2mau.xlsx` là bản chép của sheet máy 2 màu (`2`) cộng bảng thanh toán lương.
- Mở bằng Excel (chế độ chỉ đọc), lưu bản sao `.xlsx` vào thư mục tạm rồi đọc bằng Python với công thức lẫn giá trị. File gốc không bị đụng. Không chạm Postgres dev.
- Ghi chú đối chiếu từng dòng (số dòng khớp/lệch của từng tổ) lấy từ các lần kiểm 20–23/10/2026; lần này đọc lại luật tính, công thức chia người và các ô "rơi" trực tiếp từ file.

## 1. Tab Khoán hiện làm được gì

Một Công đoạn có đúng một cấu hình khoán (`cong_doan_khoan`):

- Đơn vị tính (chỉ là nhãn), giá cố định chung, đơn giá chung.
- Giá theo tổ: mỗi tổ phụ trách một cặp (giá cố định, đơn giá); bảng có dòng thì tổ vắng là thiếu giá.
- Bậc giá theo số màu: mỗi bậc có khoảng màu, "chỉ khi có pha", "chỉ khi tick một tuỳ chọn"; giá là ô (tổ, bậc). Dò từ trên xuống, bậc khớp đầu mà tổ có giá thì thắng.
- Tuỳ chọn khi ghi: tick (0/1) hoặc gõ số; mỗi tuỳ chọn là một chip trong công thức.
- Việc phát sinh: tên, đơn giá hoặc công thức ra đơn giá, đơn vị, giá theo tổ.
- Công thức khoán: một ô, ra thẳng ra tiền, trống ra 0 đ; chip gồm `sl_ghi`, `gia_co_dinh`, `don_gia_khoan`, `so_lan_chay`, `chay_tiep`, `trung_khuon`, `khuon_moi`, `tien_gio`, `tu_tro`, `gia_gom_uv`, kích thước tờ in, `so_con`, `so_mau`, `dinh_luong`…; hàm `if`, `max`, `min`, `ceil`, `floor`, `round`, `abs`.
- Chia người ở phía engine (`khoan_ky.py`), không nằm ở tab: theo lương bù lỗ của người được tick từng lần ghi, trích tổ trưởng, chỉ tiêu ngày và tăng ca khoán, dừng máy.

Ngoài tab: xe tải có luật riêng ở lượt xe (bậc km theo chặng), tiền giờ chỉ có chip `tien_gio` (÷26÷8, không ×1,5, không phụ cấp), kế toán sửa tay đúng ba chỗ ở màn Khoán theo tổ.

## 2. Bảng theo tổ

Cột "Nhóm": 1 = tab khai gọn; 2 = khai được nhưng vất vả; 3 = không khai được hoặc phải nhờ kế toán sửa tay. Một tổ có thể nằm ở nhiều nhóm, mỗi luật con ghi riêng.

### In (5 sheet máy: `2`, `4`, `5`, `6 Mitsu`, `7`)

| Luật sổ | Nhóm | Cách khai hoặc vướng gì |
| --- | --- | --- |
| Tiền một lần ghi = giá bài + (SL − 3.000) × tờ rớt, chỉ phần vượt 3.000 | 1 | `gia_co_dinh + max(0, sl_ghi - 3000) * don_gia_khoan` |
| Giá bài và tờ rớt đổi theo số màu: A 1–2 màu, B 3–4 màu, C 4 màu có pha, F 5, G 6, H 7 (máy 6, 7); giá riêng từng máy | 1 | Bậc giá theo số màu + giá tổ × bậc (đã có) |
| Pantone riêng, UV riêng (máy 2 màu có bảng B, C, D); mực UV nhân 2, UV cán metaline nhân 3 | 2 | Cần tick `muc_uv`, `metaline`, chip `gia_gom_uv` và công thức bọc ngoài `* if(metaline > 0, 3, if(muc_uv > 0, if(gia_gom_uv > 0, 1, 2), 1))` |
| Tự trở: SL đếm hai lần | 2 | Chip `tu_tro`: `sl_ghi * (1 + tu_tro)` |
| Thay một kẽm giữa lệnh để chạy tiếp: cộng 100.000 vào bài | 2 | Việc phát sinh hoặc ô giá phụ; sổ cộng thẳng vào đơn giá |
| Xuống bài do lỗi máy hoặc bộ phận khác: 50% bài (187.500 trên giá 375.000); lỗi thợ in: 0 | 2 | Việc phát sinh có công thức `0.5 * gia_co_dinh`; "lỗi thợ in = 0" là không ghi |
| Máy hư hoặc hết hàng do công ty: một ngày chỉ tiêu (1.250.000 / 1.403.846 / 1.800.000 / 1.923.077 theo máy) | 1 | Dừng máy ăn chỉ tiêu ngày của tổ (đã có) |
| Bài ghép nối tiếp / chạy tiếp tính lên bài một lần, còn lại chỉ thay kẽm | 3 → chủ đã chốt | Chủ chốt 22/10: ăn đủ giá bài, sổ ghi sai; máy tính đủ |
| Cột ghi chú "10% tổng bài in" (bậc C) và con số 5,128… ở cột K của máy 6, 7 | 3 | Không rõ nghĩa, không ô tiền nào đọc; cần hỏi |
| Chia kíp: tỷ lệ theo lương ca máy (máy 2, 4, 5 có công thức `F213 = Q207*H213 + Q206*P213 + …`, mỗi quỹ chia theo tập người) | 1 | Đúng cách phần mềm làm: mỗi lần ghi chia cho người được tick theo lương bù lỗ |
| Máy 7 chia cố định 0,5 / 0,29 / 0,21 kể cả ngày người vắng | 3 | Tỷ lệ cố định theo tập người |
| Thợ in ăn công nhật, sheet in chỉ để đối chiếu; "lấy bên cao hơn" không có công thức chạy | 3 | Cách trả thật ngoài sổ; ô chọn do người |
| Thử việc (Linh, Đạt, Tuấn…) kíp 80/20 rồi 65/35 | 3 | Hệ số theo tình trạng thử việc, không có chỗ khai |

### Cán màng (`canmang`, 315 dòng)

| Luật sổ | Nhóm | Cách khai |
| --- | --- | --- |
| MB, MT, CV: tờ × R × D (cm) ÷ 10.000 × giá m² (150 / 250 / 150) | 1 | `sl_ghi * dai_in * rong_in * don_gia_khoan` |
| UV định hình 80 đ/**tờ** (sổ ghi "/lần"); chụp film CF 100.000/lần đi cùng UV | 1 | Công đoạn UV 80 đ/tờ; CF là việc phát sinh của UV |
| Lệnh không có khổ in ra 0 đ | 1 | Chủ chốt 22/10: đúng |
| Phủ UV 25 đ/con (ghi đầu sheet) | 3 | Không dòng nào dùng, chưa có công đoạn; hỏi còn dùng không |
| Quỹ chia theo giờ × hệ số gõ tay (0,24 / 0,29 / 0,18; cột Q 31 / 36 / 28 trên 95); tổ trưởng Phú trích 5% quỹ nhóm | 3 | Hệ số theo người; phần mềm chia theo lương bù lỗ, chênh từng người là đúng thiết kế (chủ chốt 21/10) |
| Cột Q lương cán màng ở `TH SL`: `canmang!#REF!` | 3 | Không đối chiếu được |

### Bồi (`Bồi- Giang`, `Bồi- Qúy`, 188 dòng)

| Luật sổ | Nhóm | Cách khai |
| --- | --- | --- |
| Tờ × R × D ÷ 10.000 × giá tờ (140 / 170 / 210 / 250 theo loại bồi) | 1 | Công đoạn theo loại bồi |
| Bồi tay: giá cũ (170 / 200 / 250), chênh +30 (+40 với BTĐ) | 2 | Tick `boi_tay`: `sl_ghi*dai_in*rong_in*(don_gia_khoan + 30*boi_tay)`; quên tick là lỗi thợ |
| Gỡ phôi trong sổ Bồi tính 5 đ (GID5) | 1 | Công đoạn gỡ riêng |
| Hai sheet là hai máy, gộp một quỹ 4 người, chia giờ × 0,3 / 0,23 / 0,23 / 0,24; tiêu đề "5% trách nhiệm tổ trưởng" nhưng công thức dòng không trích | 3 | Như cán màng |

### Bế (11 sheet; 383 dòng khớp)

| Luật sổ | Nhóm | Cách khai |
| --- | --- | --- |
| Lên khuôn (khuôn cũ 50.000, mới 80.000, trùng khuôn thì bỏ) + SL × tờ rớt theo loại khuôn (40 / 60 / 80 / 100…) | 1 | `gia_co_dinh * (1 - trung_khuon) + sl_ghi * don_gia_khoan` |
| Chọc lỗ 1–6 lỗ +20, từ 7 lỗ +50 | 2 | Tuỳ chọn gõ số `so_lo` + `if` trong công thức |
| Bế nổi chung bế đứt: tính hai giá cộng lại, lên khuôn nổi bằng giá lên khuôn bế | 2 | Hai lần ghi hoặc việc phát sinh; sổ cộng tay |
| Giấy nhãn C200 trở xuống 40, từ C210 60 | 2 | `don_gia_khoan + if(dinh_luong > 0.2, 20, 0)`; lệnh chưa có giấy ăn 40 |
| Ép kim 60 → 80 theo kíp | 2 | Giá theo tổ |
| Lô thùng 4 mảnh Đại Thắng Lợi bế 2 ngày: 150 → 300 đ/nhịp (bế 4 lần) | 3 | Không có chỗ khai theo khách; hiện ghi như hai lượt |
| Nhịp/1 tờ, nhịp/2 tờ (bế sô Tùng), hàng gia công chị Ngọc nhịp/10 tờ | 2 | Đơn vị lần ghi khác nhau; cần công thức riêng; bế sô Tùng ăn theo giờ |
| Bế đờ mi decal chỉ bế tay | 3 | Chặn theo loại hàng, không có chỗ khai |
| 5 dòng đục lỗ sổ quên cộng (324.900 đ) | — | Máy cao hơn sổ, coi là sổ sai |
| Chia kíp 6 nhóm: Kiệt+Tâm 60/40; Long+Thạch 65/35; Linh+Nguyên+Phú 65/25/10; Linh+Phú 80/20; Linh+Phú+Lĩnh 75/15/10; thử việc tháng đầu 80/20 rồi 65/35 | 3 | Tỷ lệ cố định theo tập người |
| Cường, Hòa, Bằng: một người, lương = `IF(SP > bù lỗ, SP, bù lỗ)` với bù lỗ cố định 12.000.000 | 3 | Hòa 20,5 công vẫn lấy 12.000.000 không theo công |

### Gỡ phôi (430 / 436 dòng khớp)

| Luật sổ | Nhóm | Cách khai |
| --- | --- | --- |
| Số con × đơn giá mã (mã GID, DL, DLM, GCT, theo số con hoặc số lỗ), đơn giá đ/tấn, đ/lượt, đ/cuốn, đ/hộp tuỳ mã | 2 | Đã gộp 12 công đoạn còn 4, công thức dạng `sl_ghi * (don_gia_khoan + if(so_con >= 5, 0, if(so_con >= 2, 5, 15)) + 10 * lop_5_7)` |
| Dòng sổ ghi giá khác bảng (GID1 giá 20, bảng 10) | 3 | Máy theo danh mục; kế toán gõ đè |
| 5 dòng bỏ trống tiền (không thấy lệnh, dư SL) | 3 | Xem mục 6 |
| Quỹ nhóm chia giờ (NC+CN)×8+TC | 3 | Mục 4 |

### Dán (424 dòng, 423 khớp)

| Luật sổ | Nhóm | Cách khai |
| --- | --- | --- |
| SL × đơn giá theo mã (50 / 20 / 30 / 15 / 60…) | 1 | Công đoạn theo mã |
| Tiền canh máy 50.000 mỗi lệnh chia số lần chạy; dòng ghi "phước canh" thì nhóm không ăn canh | 2 | `(1 - khong_canh) * gia_co_dinh / so_lan_chay`; chip `so_lan_chay` đếm số lần ghi, sổ gõ tay số lần |
| Số lần chạy kế toán gõ tay: đếm theo lần ghi chỉ khớp ~233 / 273 dòng; có lúc gộp công đoạn; thử việc chạy chung không đếm | 3 | Chủ chốt 23/10: giữ cách cũ, kế toán sửa tay |
| Lệnh vắt hai kỳ: kỳ trước chốt chia ít lần ⇒ tổng canh vượt 50.000; sổ có cột bổ sung canh T6, T7 gõ tay (~125k) | 3 | Chủ chốt 23/10: không quyết toán chéo kỳ tự động |
| Trưởng máy (Khánh, Quí, Nghĩa) 5% quỹ nhóm rồi chia theo giờ | 1 | Tổ trưởng ăn chia 5% (đã có) |
| Nhóm thử việc (Tùng, Linh) 8.275.250 không vào bảng chia | 3 | Mục 5 |

### Thành phẩm (632 dòng, 516 khớp)

| Luật sổ | Nhóm | Cách khai |
| --- | --- | --- |
| SL × đơn giá một bảng chung (KHM 50, KCT3L 50, KCT5L 80, KNHT 5, CDT 5, KVN3L 10, đan khay 150…) | 1 | Công đoạn gộp + tick; D2M 350 cho tổ 70–73, 77 |
| Hàng Wipro dán băng keo 2 mặt + đóng gói 50; + bỏ 3 túi dầu gội + cột 200 | 2 | Tick theo hàng; sổ phân biệt bằng ghi chú |
| 9 dòng "xem lại giá (tính thời gian)" ~2,8 triệu: tổng lương ÷26÷8 × giờ hành chính + (vị trí + trách nhiệm) ÷26÷8 × giờ tăng ca × 1,5 | 3 | Chip `tien_gio` chỉ lấy vị trí + trách nhiệm, không ×1,5 ⇒ lệch; chủ chốt 23/10: kế toán sửa tay |
| "KO THẤY LỆNH" (dòng 78, 170) | 3 | Mục 6 |
| Chia 4 nhóm theo giờ | 3 | Mục 4 |

### Cột dây (253 dòng, 251 khớp)

| Luật sổ | Nhóm | Cách khai |
| --- | --- | --- |
| SL × giá (C5L 50, LH 50, D1MEB 100, D2MEB 350, ĐK2EB 350, ĐK2M5 500…) | 2 | Đã gộp tick 2 dây, 5 lớp |
| Dòng "Dư số lượng", "KO THẤY LỆNH" sổ không trả | 3 | Mục 6 |
| 4 dòng Nhựt (người tổ khác) 153.600 trả riêng, ngoài bảng chia | 3 | Người ghi khác tổ |
| Danh Đến thử việc ăn nửa quỹ (cột N 0,5) nhưng chia thật theo giờ | 3 | Mục 4 |

### Cắt (4 sheet, 1.087 dòng có tiền khớp)

| Luật sổ | Nhóm | Cách khai |
| --- | --- | --- |
| kg = R × D × định lượng × SL ÷ 10⁶; xả cuộn (CGC, CX) 110 đ/kg, cắt tờ, TP, tề (CTST, CT, CTP) 130 đ/kg | 1 | `sl_ghi * dai_in * rong_in * dinh_luong * don_gia_khoan` |
| Cắt thành phẩm VCB đ/cuốn: C2L 400, C3L 600, B2L 450, B3L 600 | 1 | Đơn vị cuốn |
| Đóng gói hàng nhãn / thẻ / carton 3 lớp 5 / 2 / 10 đ | 1 | SL × giá |
| Cắt rơm + rũ rơm | 2 | Một lần ghi CR tick rũ rơm |
| Người "Làm cùng" kiêm nhiều việc: Phương tính cả tiền Đạt thử việc (941.640) và giấy cắt MĐ (278.333) | 3 | Mục 5 |
| Điểu Than: lương SP = (cắt SVN + cắt MĐ) × 0,7 + phần riêng | 3 | Hệ số 0,7 chủ 21/10 không làm |
| Duy "Dọn kho 8h–11h" 165.865 | 3 | Theo giờ, kế toán sửa tay |
| **Giấy cắt MĐ** (khách ngoài, số lệnh "MD") 11,43 triệu, đơn giá 130 / 110 / 2 | 3 | Không gắn lệnh SVN, mục 5 |
| Thử việc: 16 dòng bỏ trống tiền (không thấy lệnh / thiếu NPL / dư SL) | 3 | Mục 6 |

### Xe tải (5 sheet xe)

| Luật sổ | Nhóm | Cách khai |
| --- | --- | --- |
| Mỗi chặng giữa hai điểm tính riêng: km = hiệu số đồng hồ × một đơn giá theo bậc km của chính chặng (không lũy tiến) | ngoài tab | Lượt xe có sẵn; xe 5 tấn: 19.800 (≤5), 12.320 (≤20), 9.020 (≤40), 7.920 (≤60), 6.930 (≤80), 5.940 (≤100), 4.950 (≤150), 3.960 (>150); xe 3,5 tấn: 18.000 → 3.600, xe 2,5 tấn riêng. Tái lập chuyến 01/08: 113 km × 4.950 + 46 × 7.920 + 74 × 6.930 = 1.436.490 (khớp sổ). Đường cũ không dùng lượt xe tra theo km cả chuyến (233 × 3.960 = 922.680), nên phải ghi bằng lượt xe |
| Chia tài xế 60% / phụ xe 40% theo vai; tài xế Việt đi một mình ăn 80% (`K97*0.6 + K98*0.8`) | 3 | Chia 60/40 đã có ở phòng ban; đi một mình code cho 100% (đã quyết 24/08/2026) nên phiếu Việt cao hơn sổ 302.764 đ (17.937.590 so 17.634.826) |
| Bù lỗ xe = 12.500.000 ÷ 26 × công + 7.500.000 ÷ 26 ÷ 8 × TC × 1,5 + CN × 2 | 1 | Vế lương thời gian (đã có) |
| Định mức xăng dầu: chênh lít × đơn giá trung bình (Việt 2,70 triệu, Tùng 1,54 triệu, Giang 0,58 triệu) | 3 | Có ô tính, không ô lương nào đọc; mục 5 |

### Máy 2 màu trong `lk_2mau.xlsx` (bản của sheet `2` và `Trang_tính2`)

| Luật sổ | Nhóm | Cách khai |
| --- | --- | --- |
| Bảng giá A 150.000 / 30; B 225.000 / 30; C 300.000 / 60; D 450.000 / 40; E 187.500 (xuống bài); G 1.250.000 (máy hư) | 1–2 | Như mục In |
| Tăng ca theo NGÀY của kíp: (tổng tiền bài ngày − 1.250.000) × 50% nếu dương | 1 | Tăng ca khoán, chỉ tiêu ngày của tổ |
| Tỷ lệ chia kíp theo lương ca máy (vị trí + TN + phụ cấp): Tuấn 16,5 / Huy 14,5 / Linh 9 triệu | 1 | Đã chốt 21/10 |
| Cột J: thực nhận Huy = bù lỗ dù khoán cao hơn | 3 | Chủ 20/10: sổ ghi nhầm, phải ăn khoán |
| Lương vượt năng suất Tuấn, Linh cộng một ô từ file ngoài (`'[1]5'!F215`) | 3 | Không có nguồn |

## 3. Kiểu tính lặp lại giữa các tổ

Mỗi kiểu: tổ dùng, ô người khai chỉ điền số.

1. **Giá cố định + phần vượt ngưỡng nhân tờ rớt** (giá bài in). Dùng ở In (5 máy + máy 2 màu), Bế (lên khuôn + tờ rớt, ngưỡng 0). Ô: Giá cố định, Ngưỡng SL, Đơn giá vượt ngưỡng, tick "bỏ giá cố định khi trùng khuôn". Hiện phải gõ `gia_co_dinh + max(0, sl_ghi - 3000) * don_gia_khoan`.
2. **SL × đơn giá một mã.** Dán, Thành phẩm, Cột dây, Gỡ phôi, Cắt (đóng gói, cuốn), Cán màng UV. Ô: Đơn vị, Đơn giá. Đã có.
3. **Diện tích × giá m²** (cán màng, bồi): `SL × R × D × (giá + phụ thu)`. Ô: Đơn giá m² (hoặc theo tờ), Phụ thu theo tick (bồi tay +30). Nguồn R, D là khổ in của lệnh nên lệnh thiếu khổ ra 0 đ.
4. **Khối lượng kg × giá** (cắt xả cuộn, cắt tờ). Ô: Đơn giá/kg. Nguồn định lượng từ giấy của lệnh.
5. **Bậc theo số màu, số con, số lỗ** (in, gỡ, đục lỗ ở bế): một giá cho một khoảng. Ô: bảng Từ – Đến – Giá, tick điều kiện (có pha, UV, metaline).
6. **Phụ thu cộng thêm theo tuỳ chọn** (thay kẽm +100k, bế nổi +20, chọc lỗ +20 / +50, ép kim, wipro băng keo +): tick hoặc số, mỗi cái một giá. Hiện phải viết `if` dài.
7. **Hệ số nhân cả dòng** (UV ×2, metaline ×3, tự trở ×2 SL, xuống bài 50%): tick + hệ số. Hiện là công thức bọc ngoài.
8. **Canh máy chia số lần chạy** (dán): tiền cố định mỗi lệnh ÷ số lần ghi, có tick "không canh". Ô: Tiền canh, tick.
9. **Bậc theo km chặng** (xe): giá bậc tính trên chính chặng. Đã có ở lượt xe.
10. **Theo giờ** (thành phẩm 9 dòng, dọn kho): tổng lương ÷26÷8 × giờ HC + (vị trí + TN) ÷26÷8 × giờ TC × 1,5. Chưa có (chip `tien_gio` lệch).
11. **Một ngày chỉ tiêu cho máy hư** (in, bế): trả bằng đúng chỉ tiêu ngày của tổ. Đã có ở dừng máy.

Hệ quả cho tab: nhóm 1, 2, 3, 4 và 8 gần như là điền số; nhóm 5, 6, 7 là chỗ người dùng phải viết công thức dài. Nếu tab đưa các kiểu 5, 6, 7 thành ô có sẵn (bậc, phụ thu, hệ số) thì công thức không cần gõ.

## 4. Phần chia người

| Kiểu chia | Tổ dùng | Phần mềm |
| --- | --- | --- |
| Theo lương ca máy (vị trí + TN + phụ cấp) của người được tick, từng lần ghi | In (máy 2, 4, 5), lk_2mau | Có, đây là cách phần mềm chia cho mọi tổ |
| Tỷ lệ cố định theo tập người (60/40, 65/35, 80/20, 65/25/10, 75/15/10; máy 7: 0,5/0,29/0,21) | Bế 6 kíp, In máy 7 | Không; từng người lệch sổ |
| Theo giờ thuần `(NC + CN) × 8 + TC` | Gỡ phôi (DUYÊN, DUY+THÔNG), Dán, Thành phẩm, Cột dây | Không; chủ chốt 21/10 chia theo lương ca máy, lệch sổ là đúng thiết kế |
| Theo giờ × hệ số gõ tay | Cán màng, Bồi | Không, như trên |
| Theo vai 60/40; đi một mình 80% | Xe tải | Chia 60/40 và bậc theo chặng đã có; đi một mình code 100%, lệch sổ 80% |
| Một người, `IF(SP > bù lỗ cố định, SP, bù lỗ cố định)` | Bế Cường, Hòa, Bằng | Phần mềm so theo công, không theo mức cố định 12 triệu |
| Trích tổ trưởng / trưởng máy 5% quỹ nhóm rồi chia | Cán màng (Phú), Dán (Khánh, Quí, Hữu Nghĩa) | Có (Tổ trưởng ăn chia) |
| Hệ số nhân riêng cho một người (Than ×0,7) | Cắt | Không, chủ 21/10 không làm |
| Người ghi khác tổ trả riêng ngoài bảng chia | Cột dây (Nhựt) | Tick người làm có thể chọn người tổ khác; bảng chia riêng thì không |

## 5. Các khoản trong sổ "rơi", phần mềm cần quyết

Tính ra tiền nhưng không ô lương nào đọc, hoặc có dòng nhưng không có chỗ trả. Số trước đó đọc ở sổ T08 bản cũ (ghi chú 22/10); các số đo lại trên bản 12.09 đã ghi.

1. **Giấy cắt MĐ** (cắt cho khách ngoài, số lệnh "MD"): 11,43 triệu (đo lại 11.433.337): Than 6,70 triệu, Duy 4,31 triệu, Phương 0,28 triệu, Đạt 0,14 triệu. Một phần đi vào lương Than và Phương qua cột "cắt MĐ", phần còn lại không vào BL CT. Cần quyết: có "công đoạn không gắn lệnh" cho việc cắt khách ngoài không.
2. **Tiền thử việc và thời vụ**: Dán 8,28 triệu (nhóm Tùng, Linh), Thành phẩm 7,42 triệu, tiền Đạt 0,94 triệu cộng vào Phương. Chủ chốt 21/10: thử việc khoán về 0, phần bỏ; chưa có chỗ trả theo công nhật cho nhóm thử việc.
3. **Hoa hồng tổ trưởng bế** 5,53 triệu (bản cũ 5% × tổng SL tổ bế cho Nhất); bản 12.09 đã gỡ dòng. Chủ chốt 20/10: Bế không ăn thưởng.
4. **Nhất (bế)**: 6,13 triệu sản phẩm; Nguyên 3,73 triệu (BL CT xếp công nhật); Lĩnh 0,73 triệu (không có dòng trong BL CT).
5. **20% dòng Linh bế một mình** 1,45 triệu: sổ chia 65/25/10 nhưng người vắng; phần chưa gán ai.
6. **Điều độ xe 5%**, **hoa hồng 1% `TH SL`** 8,34 triệu: tính ra, không vào lương.
7. **Định mức xăng dầu** xe (Việt 2,70 triệu, Tùng 1,54 triệu, Giang 0,58 triệu): ô tiền, không đọc.
8. **Phép năm**: chỉ trả bằng tiền khi nghỉ việc (O chỉ ở 3 dòng chữ đỏ); người đang làm không có tiền phép.
9. **Thực nhận BL CT cột AK** `#REF!` cả 108 dòng (AD, AH, AI VLOOKUP file ngoài gãy); chấm công BL CT nghi là số tháng 7. File không cho ra thực nhận, nên đối chiếu thực nhận không có chuẩn.
10. **Lương vượt năng suất ngoài file** (`'[1]5'!F215/F216` của Tuấn, Linh ở sheet 2 màu) và **cộng bổ sung canh máy T6, T7** của Dán gõ tay.

## 6. Dòng sổ cố ý không trả

Ô tiền để trống kèm ghi chú: "KO THẤY LỆNH", "Dư số lượng", "THIẾU NPL". Có ở Gỡ phôi (5 dòng), Thành phẩm (dòng 78, 170), Cột dây (206, 250), Cắt (16 dòng), Dán (D2M5 "THIẾU NPL"), In (không trả khi chạy máy tổ khác hoặc lỗi thợ). Phần mềm không có cờ "không trả" trên lần ghi: lệnh có thì ghi đủ tiền, kế toán gõ đè về 0.

## 7. Điều đáng ghi cho thiết kế lại tab Khoán

- Tab hiện đã khai được lõi của mọi tổ: giá theo tổ, bậc theo số màu, tuỳ chọn, công thức. Phần chia người của sổ khác hẳn phần mềm ở mọi tổ trừ In, nên khi đối chiếu từng người luôn lệch; chủ đã chấp nhận.
- Chỗ vất vả nhất là công thức bọc ngoài nhiều tầng `if` (UV, metaline, tự trở, trùng khuôn, số con, số lỗ, định lượng): người khai phải biết chip và cú pháp. Sổ thì chỉ có "một bảng giá + ghi chú".
- Chỗ không bao được: tỷ lệ chia cố định theo tập người (bế), chia theo giờ, bù lỗ cố định không theo công, lô thùng 4 mảnh theo khách, việc cắt không gắn lệnh, việc theo giờ, thử việc, canh máy qua kỳ.
- Câu hỏi còn mở cho chủ: số 5,128… và "10% tổng bài in" ở máy 4, 5, 6, 7 nghĩa là gì; phủ UV 25 đ/con còn dùng không; có làm "công đoạn không gắn lệnh" cho cắt khách ngoài không.
