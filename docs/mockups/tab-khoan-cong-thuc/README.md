# Mockup tab Khoán giữ ô công thức và chip (13/12/2026)

Đổi hướng so với `../tab-khoan/` (hướng khối, giữ lại để so). Ở đây ô công thức và chip vẫn là trung tâm. Mockup vẽ ô công thức giống bản đang chạy (Trực quan hoặc Dạng chữ, dải toán tử, chip) và chỉ vẽ kỹ phần thêm hoặc đổi. Ba khối Đơn giá, Bậc giá, Giá theo tổ giữ nguyên nên chỉ nhắc một dòng.

Ảnh bản đang chạy: `anh/hien-tai-khoan-1366x768.png` và `anh/hien-tai-khoan-cuoi-1366x768.png` (app thử SQLite, công đoạn Bài in).

## Ô công thức hiện có làm được gì (FormulaField.tsx)
Gõ ra chip tiếng Việt có gợi ý biến, kiểm cú pháp, chế độ Trực quan (phần A B C, bậc thang if) và Dạng chữ, Sao chép, bảng Cú pháp, dải chèn toán tử, nhân đôi hoặc xoá bậc, bảng "Danh sách biến khả dụng" là một dải chip phẳng chỉ phân biệt bằng màu. Tuỳ chọn khi ghi (tick hoặc gõ số) đã thành chip qua `tuyChonThanhBien`. Chưa có: chia nhóm chip, giải thích từng chip, ô thử, giá trị khai sẵn cho chip, công thức mẫu, bản đọc bằng chữ.

## Ba phương án (mọi ô sửa được, ô thử chạy thật công thức)
A. Bảng chip chia nhóm có tìm kiếm cộng ô thử có bảng giá trị từng chip. Công thức giữ nguyên độ dài.
B. Chip có giá trị khai sẵn: tick ra hai số, gõ số ra bảng bậc nhỏ. Công thức ngắn đi nhiều.
C. Công thức mẫu bấm để chèn cộng một đoạn "Đọc là" bằng chữ tiếng Việt. Công thức giữ nguyên độ dài.

## Độ dài công thức (ký tự)
| Công đoạn | Trước | Sau phương án B | Sau A hoặc C |
| --- | --- | --- | --- |
| In | 135 | 86 | 135 |
| Bế | 138 | 89 | 138 |
| Dán | 77 | 71 | 77 |

Cả hai bản công thức cho cùng kết quả với số liệu sổ: In bậc D 4.000 tờ ra 490.000 đ, Bế 5.000 tờ khuôn loại 2 khuôn mới 3 lỗ ra 480.000 đ, Dán 12.000 sản phẩm mã 3 canh chia 2 lần ra 385.000 đ.

Chỗ mockup tự giả định: tên bậc Bế và Dán là tên tạm; B cho chip có sẵn của hệ thống (Mực UV, Tự trở) mang giá trị khai sẵn theo từng công đoạn, cần xác nhận vì hiện chúng chỉ ra 0 hoặc 1; bản đọc ở C chỉ hiện cho công thức mẫu và công thức theo sổ, bản làm thật phải tự sinh từ cây công thức.

## Đợt 2 (14/12/2026): bản chốt B ghép A và bốn mockup cho chỗ hở
Chủ chốt B ghép bảng chip chia nhóm của A. Spec và plan: `docs/superpowers/specs/2026-12-14-khoan-lam-lai-design.md`, `docs/superpowers/plans/2026-12-14-khoan-lam-lai.md`.

| Trang | Nội dung | Ảnh |
| --- | --- | --- |
| `phuong-an-b-ghep-a.html#in`, `#be`, `#dan` | Tab Khoán chốt: giá trị khai sẵn, bảng bậc, kiểu Theo khách của lệnh, bảng chip chia nhóm, ô thử kèm giá trị từng chip | `anh/ghep-*` |
| `khai-kip-to.html` | Khai kíp tỷ lệ cố định ở tổ | `anh/kip-*` |
| `bu-lo-co-dinh.html` | Bù lỗ cố định trong hồ sơ lương, xem thử kỳ | `anh/bu-lo-*` |
| `ghi-khong-gan-lenh.html` | Ghi sản lượng việc ngoài lệnh | `anh/khong-lenh-*` |
| `khong-tra.html` | Cờ không trả ở Khoán theo tổ | `anh/khong-tra-*` |

Mỗi trang có ảnh `-1366x768.png` và `-toan-trang.png`. Mở qua máy chủ tĩnh đặt ở gốc dự án (`python -m http.server`), không mở file trực tiếp.
