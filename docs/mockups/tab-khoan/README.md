# Mockup tab Khoán của Công đoạn (13/12/2026)

Ba phương án cùng dùng `chung.css` (token của dự án), `chung.js` (số liệu thật từ sổ T08 và máy tính tiền thử) và `khoi.js` (các khối A và B dùng lại). Mở qua một máy chủ tĩnh đặt ở thư mục gốc dự án, ví dụ `python -m http.server`, vì CSS lấy token từ `frontend/src/styles`. Chọn công đoạn In, Bế, Dán bằng ba nút ở đầu trang. Mọi ô trong mockup sửa được và ô "Thử với số liệu mẫu" tính lại ngay.

Số liệu thật: In máy 2 màu bậc A 150.000 tờ rớt 30, B 225.000 tờ rớt 30, C 300.000 tờ rớt 60, D 450.000 tờ rớt 40, ngưỡng 3.000, thay kẽm +100.000, xuống bài 187.500, UV nhân 2, metaline nhân 3, tự trở đếm tờ hai lần. Bế lên khuôn 50.000, khuôn mới thêm 30.000 (tổng 80.000), trùng khuôn bỏ, tờ rớt 40/60/80/100 theo loại khuôn, chọc lỗ 1 đến 6 lỗ +20 và từ 7 lỗ +50, bế nổi +20. Dán đơn giá 50/20/30/15/60 theo mã, canh 50.000 chia số lần chạy. Phép thử In bậc D, 4.000 tờ ra 490.000 đ, khớp dòng thật của sổ.

Chỗ mockup tự giả định, cần chủ xác nhận khi làm thật: tên bậc Bế ("Khuôn loại 1 đến 4") và Dán ("Mã 1 đến 5") là tên tạm vì sổ chỉ có số; tổ thứ hai của mỗi công đoạn để trống giá nhằm cho thấy luật "ô trống là tổ không chạy"; khuôn mới khai dạng phụ thu +30.000 thay vì giá cố định 80.000.

Chưa làm trong mockup: xoá dòng, cờ "không trả", chia người, việc không gắn lệnh.

Ảnh ở `anh/`: `<a|b|c>-<in|be|dan>-1366x768.png` là khung nhìn đầu trang, `-toan-trang.png` là cả trang.
