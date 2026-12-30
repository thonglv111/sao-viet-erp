# Phiếu công nghệ có chỗ ghi sản lượng từng người (In Hà Phương)

Ngày 17/12/2026. Trạng thái: đã làm xong ngày 17/12/2026.
Mẫu: `docs/mockups/phieu-ghi-san-luong-tung-nguoi.html` và bản PDF cùng tên.

## Chủ đã chốt

- Quét QR trên phiếu thì mở đúng lệnh đó để nhập.
- Phiếu chia theo công đoạn, máy in sẵn tên người, có cột sản lượng và cột lỗi để thợ viết tay.

## Phiếu

- Dưới mỗi công đoạn là bảng Người làm, Sản lượng, Lỗi, chia hai cột. Tên xếp xuống hết cột trái rồi sang cột phải.
- Danh sách tên lấy cùng một hàm với màn ghi sản lượng, cùng thứ tự. Không viết cách lấy thứ hai. Lấy người đang làm tại ngày in.
- Chừa ít nhất 2 ô trống cho người tổ khác. Công đoạn chưa khai tổ hoặc tổ chưa có người thì in 6 ô trống.
- Mỗi công đoạn có một ô Ngày làm. Làm sang ngày khác thì in thêm phiếu.
- Bước thuê ngoài không in tên, giữ ô Giao đi và Nhận về.
- Một công đoạn không bị cắt đôi qua hai trang. Dải khâu không đứng một mình ở cuối trang. Đầu trang, QR và phiên bản có trên mọi trang.
- Giữ nguyên thông số theo khâu, vật tư, khuôn, dòng chờ bước trước, ô Xưởng ghi chú và ô Người kiểm ký.
- Bỏ các cột Bắt đầu, Xong, Số đạt, Số hỏng, Người làm ký, Bước sau nhận ký.
- Không có số tiền nào trên phiếu.

Chốt thêm lúc làm:

- Phiếu từng người chỉ in khi bật **cả** `san_xuat_tai_xuong` lẫn `san_luong_tung_nguoi`; thiếu một trong hai thì in phiếu cũ. Đích của mã QR thì chỉ theo `san_xuat_tai_xuong` và quyền của người quét.
- Người đã nghỉ việc hoặc chưa vào làm vào ngày in không lên phiếu; người đang nghỉ phép in như thường.
- Tổ quá đông (khoảng 80 người trở lên) thì bảng tự chia theo dòng sang trang sau, trang sau lặp tên công đoạn kèm "tiếp theo".
- Phiên bản in trên giấy đi theo lệnh trên đường dẫn (`?lsx=2&pv=1`), tải lại trang vẫn còn dòng báo; mở lệnh khác thì bỏ.

Số trang đo trên mẫu, tổ 13 đến 16 người: lệnh 4 công đoạn 2 trang, lệnh 10 công đoạn 4 trang.

## Quét QR

- Chuỗi trong QR giữ nguyên (`#lsx=<id>&pv=<phiên bản>`), nên phiếu đã in trước đây quét cũng mở đúng màn mới.
- Bật `san_xuat_tai_xuong` và người quét có quyền xem màn đó thì mở lệnh ở màn Sản xuất tại xưởng. Các trường hợp còn lại mở màn Lệnh sản xuất như hiện nay.
- Phiếu in từ phiên bản cũ của lệnh thì màn báo phiếu giấy này là bản cũ.
- Chưa đăng nhập thì đăng nhập xong vẫn vào đúng lệnh.

## Phạm vi

Phiếu mới cần cả hai cờ, đích QR cần `san_xuat_tai_xuong` (xem trên). Sao Việt Nhật in phiếu cũ và quét QR ra màn cũ, có test giữ.

## Nơi sửa

- `backend/app/services/lenh_sx/phieu_cong_nghe.py`: thêm bảng người làm khi bật cờ.
- `frontend/src/components/AppShell.tsx`: đích của deep link.
- `frontend/src/pages/san-xuat-xuong/SanXuatXuongPage.tsx`: mở lệnh từ deep link và báo phiếu bản cũ.
- Tài liệu Hà Phương: cuốn Sản xuất tại xưởng.

Làm sau khi phần ghi sản lượng và lỗi từng người ở màn xưởng xong, vì dùng chung hàm lấy danh sách người.
