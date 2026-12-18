# Bình bài có chiều cao

Ngày 18/12/2026. Chủ dự án đã duyệt ("làm đi").

## Nhu cầu

Người tính giá gõ **dài, rộng, cao** của hộp, máy tự bình bài lên khổ in rồi tính ra số con trên tờ,
số tờ, số kg và tiền giấy. Ba số đi thẳng xuống báo giá, đơn hàng, lệnh sản xuất và các màn xưởng.

Ràng buộc chủ dự án đã chốt:

- Không có ô chọn kiểu hộp, không suy kiểu hộp từ chuỗi công đoạn.
- Không có khái niệm "khổ trải" trên giao diện. Người dùng chỉ thấy dài, rộng, cao. Phép trải hộp
  ra phẳng chạy ngầm bên trong bình bài.
- Ô cao trống hoặc 0 thì mọi thứ chạy y như hôm nay: dài × rộng là kích thước tấm (tờ rơi, nhãn,
  bìa, folder). Phiếu cũ không đổi số.

## Bằng chứng thực tế

Hộp bánh tiramisu 640 g (Want Want): ngang 340 × rộng 150 × cao 305 mm, khổ trải trên bảng báo giá
thật 1004 × 575 mm, bình 1 con trên tờ 1023,5 × 595.

- Chiều trải ngang: 340 + 150 + 340 + 150 = 980, cộng tai dán 23 mm = 1003.
- Chiều trải dọc: 305 + 270 = 575. Phần nắp và đáy 270 mm = 1,8 × rộng.

Hộp Genkai (lệnh 379, khuôn N-0778, giấy 41,5 × 75 cm): 2 con trên tờ, **xếp đối đầu**, nắp hai con
lồng vào nhau ở giữa tờ. Bình hình chữ nhật thường ra 1 con vì hai khung chữ nhật cộng lại vượt
75 cm. Kích thước thật chưa có; ước theo ảnh khoảng 95 × 95 × 240 mm.

## Quy tắc tính

Một hàm duy nhất ở `backend/app/services/thanh_phan_engine.py` đổi (dài, rộng, cao) thành tấm để bình.
Mọi nơi bình bài hoặc lấy diện tích tấm đều gọi hàm này, không nơi nào tự cộng.

```
cao <= 0:  tấm = dài × rộng, phần lồng = 0          (y như hôm nay)
cao >  0:  tấm_dài  = 2 × (dài + rộng) + TAI_DAN_MM
           tấm_rộng = cao + HE_SO_NAP_DAY × rộng
           phần lồng = HE_SO_NAP_DAY / 2 × rộng      (một đầu nắp)
TAI_DAN_MM = 23, HE_SO_NAP_DAY = 1.8   (hằng số đặt tên rõ, một chỗ, có chú thích nguồn tiramisu)
```

Bình bài khi có phần lồng: dọc theo trục `tấm_rộng`, các con xếp xen xuôi ngược, n con chiếm
`n × tấm_rộng − (n − 1) × phần lồng`. Trục kia xếp sát như cũ. Thử cả hai hướng đặt tấm lên tờ
(như `binh_bai_layout` đang thử xoay 90°), lấy hướng nhiều con hơn. Phần lồng = 0 thì kết quả phải
trùng từng con với hàm hiện tại.

Kiểm tay:

- Tiramisu 340 × 150 × 305 → tấm 1003 × 575, trên tờ 1023,5 × 595 ra 1 con.
- Ước Genkai 95 × 95 × 240 → tấm 403 × 411, phần lồng 85,5. Trục 75 cm: 2 con chiếm 736,5 mm.
  Tờ 415 × 750 trừ chừa của máy ra 2 con (bình chữ nhật ra 1). Số Genkai là ước, chỉ dùng làm ca
  kiểm "lồng làm tăng số con", không coi là chuẩn.

Từ số con trở đi (số tờ, bù hao, xả giấy, kg, tiền giấy, kẽm) giữ nguyên đường đang có.

## Dữ liệu

- `phieu_thanh_phan.cao_thanh_pham` Numeric(10,2), not null, mặc định 0. Migration mới trong
  `db_migrations.py`, ghi `docs/DB_SCHEMA.md`.
- Quy cách lệnh (`quy_cach_json`), schema sửa quy cách lệnh (`schemas/lsx.py`, `schemas/lenh_san_xuat.py`),
  sản phẩm tái bản, preview và `POST /api/tinh-gia/binh-bai` mang thêm `cao_thanh_pham`.
- Biến công thức: giữ `dai_tp`, `rong_tp` là số người gõ; thêm `cao_tp` (mét, như hai biến kia).

## Hiển thị

Mọi chỗ đang hiện kích thước thành phẩm (`_kho_tp` của báo giá, hồ sơ lệnh, phiếu công nghệ, bài
ghép, màn xưởng, tái bản) hiện `dài×rộng×cao mm` khi cao > 0, còn lại `dài×rộng mm` như cũ.

Phiếu tính giá: thêm ô **Cao** ngay sau Dài, Rộng, cùng hàng, cùng cỡ. Sơ đồ bình bài
(`ImpositionDiagram.tsx`) vẽ được cách xếp đối đầu: con xen xuôi ngược, chồng đúng phần lồng.

Lệnh sản xuất bình lại bằng cùng hàm nên ra cùng số con với phiếu tính giá.

## Không làm

Không chọn kiểu hộp, không khai hằng số theo danh mục, không vẽ đường dao cong, không sửa phiếu cũ.
Hộp lệch xa mẫu (thùng carton lớn, hộp nhiều mảnh) thì người tính giá tắt tự bình và gõ số con như
hôm nay.
