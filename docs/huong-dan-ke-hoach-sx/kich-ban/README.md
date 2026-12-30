# Kịch bản chụp ảnh cho Hướng dẫn Kế hoạch sản xuất

Mỗi file `cNN-*.mjs` lái trình duyệt thật (Playwright, Chrome) trên dev `http://localhost:5173` (đổi bằng biến
`CHUP_BASE`, ví dụ `CHUP_BASE=http://localhost:5174` khi chạy dev thứ hai), bấm đúng
luồng của một chương rồi chụp ảnh có ô đỏ đánh số. Đăng nhập lấy `SEED_ADMIN_USERNAME`/`SEED_ADMIN_PASSWORD`
ở `.env.example`; muốn chụp bằng tài khoản người dùng thật thì đặt `CHUP_USER` và `CHUP_MK`. Ảnh khsx-10 đến 29 và 40 đến 44 (23/12/2026) chụp trên một DB SQLite chạy thử có
sẵn 23 lệnh, chép lại trước mỗi đoạn; ảnh khsx-50 đến 58 (24/12/2026) cũng vậy; các ảnh khác dùng đơn DH003 (Café Katinat), lệnh LSX26-0007, 0008, 0009 trên DB dev.

Chạy trong thư mục này, ảnh ghi thẳng vào `../hinh`:

    node chup-ui.mjs c05-xep-lich.mjs ../hinh

Biến `BUOC` chọn đoạn của kịch bản (đọc chú thích đầu từng file). Nhiều đoạn có thao tác ghi dữ liệu thật
(tạo lệnh, giữ hàng, gửi đề nghị mua, phát hành, thu hồi, đặt gia công trọn gói), chạy lại sẽ ghi thêm vào DB:

| File | Chương | Ảnh |
|---|---|---|
| c02b-giao-lenh.mjs | Nhận đơn và giao lệnh. `BUOC=giao` người có ô Giao lệnh, còn ít nhất hai lệnh Chưa giao (`LENH1`, `LENH2`, `NGUOI`), không bấm Giao cuối. `BUOC=lenh` người vừa được giao một bài ghép mà chưa mở (`BAI`). `BUOC=tao` xoá thật lệnh Nháp `LENH1` rồi tạo lại, chỉ chạy trên DB thử | khsx-10 đến 14 |
| c03-ra-lenh.mjs | Bản cũ của trang lệnh, chỉ còn giữ hàm `moLenh` cho c06 | |
| c11-lenh-va-bai.mjs | Trang lệnh và trang bài. `BUOC=lenh` (GHI dữ liệu: chọn khuôn, lưu, Sẵn sàng; chạy trên bản sao DB với `API`), `tick`, `bai` (đặt `CHUP_RONG=1600 CHUP_CAO=2200`) | khsx-20 đến 29 |
| c04-vat-tu.mjs | 4 Vật tư (`BUOC=1` giữ hàng, `BUOC=2 GUI=1` đề nghị mua) | khsx-30 đến 34 |
| c05-xep-lich.mjs | Xếp lịch, không ghi dữ liệu. `BUOC=cho` cần một cụm đủ vật tư (`CUM1`, `CUM2`) và một lệnh thiếu (`THIEU`). `BUOC=da` lệnh `DA_DAY` ở tab Đã đẩy | khsx-40 đến 44 |
| c08-ke-hoach-bo-phan.mjs | Kế hoạch của bộ phận (Tổ in: thanh bên, Bảng việc, khay Giao đổi máy có lý do rồi Hủy, Kanban chọn việc, Giao vào máy theo báo giá, ngăn, cuối cùng Rút lại; Tổ Cán màng: tích hai việc, khay Giao nhiều việc rồi Hủy). `BUOC=bang` chỉ chụp Bảng việc và giao nhiều việc, không ghi dữ liệu; `LENH` chọn lệnh mẫu ở Tổ in, bỏ trống thì lấy việc Chưa giao đầu bảng | khsx-48, 48a, 48b, 48c, 48d, 48e, 49 |
| c06-gia-cong.mjs | Thuê gia công. GHI DỮ LIỆU THẬT, chỉ chạy trên DB thử, lần lượt `BUOC=1` (đặt trọn gói `TRON` và `GIAY`), `2` (đặt nhà, mang đi, nhận về), `2b` (ngăn chi tiết, hộp Lập phiếu chi, chỉ xem), `3` (khối trên lệnh, chỉ xem) | khsx-50 đến 58 |
| c07-theo-doi.mjs | 7 Theo dõi (`BUOC=1` theo đơn, `2` hồ sơ lệnh) | khsx-60 đến 64 |
| c09-hop-thu-cong-viec.mjs | Hộp thư và Công việc. Chỉ chạy trên DB thử có sẵn tin chưa đọc và một việc Lập lệnh chờ nhận (đọc chú thích đầu file) | ht-01, ht-02, viec-03 |

`xuat-so-do.mjs <html> <png>` xuất sơ đồ archify ra `khsx-00-luong.png`. `kiem-lien-ket.py <thư mục docs>`
kiểm mọi liên kết sang PDF Cấu hình và Kinh doanh trỏ tới mục có thật (cần `pip install pypdf`).
