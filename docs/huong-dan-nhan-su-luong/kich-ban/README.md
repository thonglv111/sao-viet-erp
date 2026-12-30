# Kịch bản chụp ảnh cho Hướng dẫn Nhân sự và lương

Mỗi file `cNN-*.mjs` lái trình duyệt thật (Playwright, Chrome), bấm đúng luồng của một chương rồi chụp ảnh có ô đỏ
đánh số. Ảnh 24/12/2026 chụp trên một DB SQLite chạy thử có 13 nhân viên, công tháng 11 và 12/2026. Kịch bản GHI DỮ LIỆU
THẬT (gửi đơn, duyệt, chốt công, chốt lương, lập phiếu chi), chỉ chạy trên DB thử.

    CHUP_BASE=http://localhost:5186 CHUP_USER=... CHUP_MK=... BUOC=nghi node chup-ui.mjs c02-duyet.mjs ../hinh

`BUOC` chọn đoạn của kịch bản, đọc chú thích đầu từng file. Chương 2 chụp cỡ điện thoại: `CHUP_RONG=390 CHUP_CAO=844`.

| File | Đăng nhập bằng | Ảnh |
|---|---|---|
| c01-nhan-vien.mjs | Thợ in | ns-01 đến 14 |
| c02-duyet.mjs | Tổ trưởng là trưởng đơn vị | ns-20 đến 25, ns-34 |
| c03-cong.mjs | Trưởng phòng HCNS | ns-30 đến 37 |
| c04-luong.mjs | Trưởng phòng HCNS, riêng `dachi` là kế toán | ns-40 đến 46 |
| c05-tam-ung.mjs | Trưởng phòng HCNS, riêng `phieuchi` là kế toán | ns-50 đến 53 |
| c06-ho-so.mjs | Trưởng phòng HCNS | ns-60 đến 65 |

Thứ tự chạy: `c01` gửi phiếu rồi `c01 doncho`, `c02` lần lượt `viec`, `tangca`, `vang`, `lich`, `duyet`, rồi `c01 huy`,
`c02 huy`, `c03`, `c05`, `c04`, cuối cùng `c01 phieu`. Cần bật luồng duyệt đơn nhân sự và chỉ định trưởng đơn vị.

Ảnh ns-15, ns-16, ns-31, ns-35 (25/12/2026) chụp tay, chưa có trong kịch bản. Đoạn chụp ns-31 trong `c03-cong.mjs` còn bấm
ô chọn nguyên nhân và nút Từ chối ngay trên dòng, hai thứ này đã chuyển vào ngăn đơn và hộp Duyệt.

`kiem-lien-ket.py <thư mục docs>` kiểm mọi liên kết sang PDF Cấu hình trỏ tới mục có thật (cần `pip install pypdf`).
