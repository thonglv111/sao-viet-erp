# Kịch bản chụp ảnh cho Hướng dẫn Việc của tổ

Mỗi file `cNN-*.mjs` lái trình duyệt thật (Playwright, Chrome) trên dev `http://localhost:5173`, bấm đúng
luồng của một chương rồi chụp ảnh có ô đỏ đánh số. Đăng nhập lấy `SEED_ADMIN_USERNAME`/`SEED_ADMIN_PASSWORD`
ở `.env.example`, tức mọi ảnh chụp bằng tài khoản quản trị. Dữ liệu mẫu là lệnh LSX26-0007 (Folder A4, 1.000
cái, Café Katinat) trên DB dev, chạy đủ bảy bước.

Chạy trong thư mục này, ảnh ghi thẳng vào `../hinh`:

    node chup-ui.mjs c02-man.mjs ../hinh

`DT=1` mở khung điện thoại 390x844. Biến `BUOC` chọn đoạn của kịch bản (đọc chú thích đầu từng file).
Nhiều đoạn GHI dữ liệu thật, chạy lại sẽ ghi thêm vào DB, nên chỉ chạy lại các đoạn "chỉ chụp" trên DB
đã có sẵn lệnh ở đúng trạng thái.

| File | Chương | Ảnh |
|---|---|---|
| c02-man.mjs, `DT=1` c02b-dien-thoai.mjs | 2 Màn Việc của tổ (chỉ chụp) | vtt-10 đến 15 |
| c10-ngan-viec.mjs (`BUOC=13,21,23,…`, `bai`) | 3 đến 7 Ngăn việc một màn | vtt-13, 21 đến 63, 33 |
| c08-hop-thu.mjs (`BUOC=1` tổ trưởng, `2` thợ, `3` kèm `DT=1`; chỉ chụp) | 8 Hộp thư và Công việc | vtt-70 đến 74 |

`API=http://localhost:8011` cho giao diện gọi một máy chủ khác, dùng khi đoạn chụp cần ghi hay sửa dữ liệu:
chép DB dev thành bản sao, chạy máy chủ riêng cổng 8011 với `DATABASE_URL` trỏ vào bản sao và `REDIS_URL` rỗng,
chụp xong thì tắt và xoá bản sao. Chỗ cần sửa trên bản sao ghi ở đầu c10. Ảnh vtt-33 (bài ghép) cần một bản sao
có bài đã phát hành.

`chay-buoc.mjs` chạy trọn một việc của LSX26-0007 ở một tổ (xác nhận nhận hàng, nhận khuôn, Bắt đầu, ghi
sản lượng, Kết thúc): `TO=<id tổ> THU=<thứ tự việc> SL="150,100" KET=0 KHUON=<tên ảnh>`. `xem.mjs` mở một
màn rồi in chữ ra để dò.

Các kịch bản nhận `BASE` (địa chỉ app), `TO` (id tổ), `MA` (mã lệnh) để chụp trên app và dữ liệu khác.

Ảnh ngăn việc chụp lại ngày 28/12/2026 bằng c10. Ảnh 10 chụp ngày 23/12/2026 bằng c02 với
`TO=13 TEN="Tổ Dán" MA=LSX26-0012`, màn danh sách chưa đổi.

Ảnh 70 đến 74 chụp ngày 26/12/2026 trên app thử SQLite (không phải dev): tổ Tổ in có hai lệnh mẫu, thợ gửi đơn
nghỉ phép, tăng ca, đi muộn, chỉnh công và một yêu cầu cấp vật tư được kho xuất đủ. Đăng nhập tổ trưởng hoặc thợ
bằng `CHUP_USER`, `CHUP_MK`; `BASE` trỏ tới app thử.

`xuat-so-do.mjs <html> <png>` xuất sơ đồ archify (`.archify/workflow-luong-viec-cua-to-*/`) ra
`vtt-00-luong.png`. `kiem-lien-ket.py <thư mục docs>` kiểm mọi liên kết sang PDF Cấu hình và Kế hoạch SX trỏ
tới mục có thật (cần `pip install pypdf`).
