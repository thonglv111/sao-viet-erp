# Khuôn không đi qua Mua hàng

Ngày 24/12/2026, chủ dự án chốt. Thay phần "Mua khuôn mới" của [2026-12-11-bon-loai-khuon-design.md](2026-12-11-bon-loai-khuon-design.md). Làm cho cả Sao Việt Nhật và In Hà Phương.

## Vì sao

Kỹ thuật tự làm hoặc tự đặt khuôn bên ngoài rồi báo kế toán. Kế toán lập phiếu chi và chọn mục chi. Không cần yêu cầu mua, đơn mua, nhà cung cấp cho khuôn. Trên hai bản chính chưa có yêu cầu mua khuôn nào.

## Cách đã cân nhắc

1. Bỏ khuôn khỏi Mua hàng, báo kế toán bằng lời (chủ dự án chọn). Ít bước nhất. Đổi lại, khuôn đặt nợ không hiện ở Công nợ phải trả và phiếu chi không gắn mã khuôn.
2. Thêm nút Báo kế toán, đẩy khoản tiền sang hàng chờ của Phiếu chi. Không sót khoản nào nhưng thêm một bước nhập.

## Bỏ

- Nút Yêu cầu mua khuôn ở bước lệnh, `POST /api/lsx/{id}/khuon/yeu-cau-mua`.
- Trạng thái Chờ khuôn: mã thiếu `cho_khuon`, `cho_khuon_chung`, cờ `cho_khuon`, `cho_ve_kho`, thông báo khuôn về kho.
- Cờ Nhà làm khuôn: `suppliers.lam_khuon` (mg 0536 gỡ cột), ô ở form Nhà cung cấp, bộ lọc Loại nhà.
- Khuôn trong dòng yêu cầu mua và đơn mua: máy chủ từ chối dòng `hang_loai = "khuon"`. Dòng cũ vẫn xem và huỷ được, huỷ không đụng tới mã khuôn.

## Thay bằng

- Nút Khuôn mới ở bước lệnh: tên, loại (khi bước dùng nhiều loại), dài, rộng. `POST /api/lsx/{id}/khuon-moi` tạo mã khuôn và gắn vào bước trong một giao dịch. Gác bằng quyền sửa Lệnh sản xuất.
- Khách lấy từ đơn của lệnh, người phụ trách là người phụ trách lệnh, `lam_moi_lsx_id` ghi lệnh làm ra khuôn để khoán tính giá khuôn mới.
- Trùng tên và loại với khuôn lệnh này đã tạo ở cùng bước thì chặn (bấm hai lần).
- Gắn khuôn xong là lệnh hết thiếu khuôn. Khuôn chưa làm xong thì tổ chưa bấm Đã nhận khuôn nên chưa bắt đầu được, như hiện nay.

## Chọn và tạo khuôn ngay trên dòng bước

Chủ dự án chốt chỗ này là bảng Các bước ở tab Công đoạn của lệnh, không phải danh sách lệnh.

- Bước cần khuôn có nút cạnh tên bước: chưa có khuôn thì Chọn khuôn, có rồi thì mã khuôn đầu và số khuôn còn lại. Bấm mở hộp ngay cạnh nút, không mở ngăn bước.
- Hộp liệt kê thẳng khuôn đúng khách đúng loại, bấm một dòng là chọn; từ 7 khuôn trở lên có ô tìm. Chọn xong vẫn phải Lưu công đoạn. Khuôn mới thì gắn ngay, không cần lưu, mục còn thiếu ở đầu trang tự mất, phần đang sửa dở giữ nguyên.
- Trang bài ghép có nút này ở cả bước riêng lẫn bước làm chung. Bước làm chung chỉ chọn khuôn có sẵn, vì khuôn mới luôn thuộc một lệnh.
- Lệnh hoặc bài đã khoá, hay người không có quyền sửa, chỉ thấy nhãn mã khuôn.

## Giữ nguyên

Danh mục Khuôn & phim, phí khuôn ở phiếu tính giá, nhập xuất trả khuôn ở Kho, tiền khoán khuôn mới, màn Phiếu chi và Mục thu chi.
