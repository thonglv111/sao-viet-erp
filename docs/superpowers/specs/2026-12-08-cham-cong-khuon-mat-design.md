# Chấm công có ảnh khuôn mặt, phiên bản 1

Ngày 08/12/2026. Chủ dự án đã chốt từng điểm trong lúc bàn; chỗ tôi tự giả định nằm ở mục cuối.

## Mục tiêu

Nhân viên đưa điện thoại cho đồng nghiệp chấm hộ. Phiên bản 1 trả lời một câu: người trong ảnh có đúng là người đã đăng ký không. Phát hiện chụp qua màn hình, ảnh in, gọi video để phiên bản sau: không làm nháy màu, chớp mắt hay quay đầu.

## Nhân viên chấm công

1. Mở Chấm công. GPS dò nền như hiện nay.
2. Bấm CHẤM VÀO (hoặc CHẤM RA). Camera trước mở, có khung tròn, hai nút **Chụp** và **Đóng**. Không có chụp tự động dưới bất kỳ hình thức nào.
3. Tự bấm **Chụp**. Ảnh hiện ra với hai nút **Chụp lại** và **Chấm công**.
4. Bấm **Chấm công**. Giờ chấm là lúc máy chủ nhận lần bấm này. Hiện "Đã chấm vào lúc 07:58".

Bấm Đóng trước bước 4 thì không có lượt chấm, không lưu ảnh. Hộp "Xác nhận kết thúc ca" bỏ vì đã có bước 3. Đứng ngoài vùng vẫn bị từ chối như cũ. Mỗi lượt đúng một khung hình.

Camera bị từ chối, hỏng hoặc không có: màn báo một câu và có nút **Chấm công không ảnh**; lượt vẫn ghi, mang nhãn "Không có ảnh". Khuôn mặt không bao giờ chặn chấm công.

## Nhân sự

Không thêm việc: lượt nào cũng mặc định hợp lệ, không có hàng chờ, không có bước duyệt. Lượt đáng ngờ chỉ có nhãn ở Nhật ký chấm công để lọc:

| Nhãn | Khi nào |
| --- | --- |
| Không đúng mặt, giống Bình | Khác hẳn ảnh mẫu của chủ tài khoản và khớp ảnh mẫu của Bình |
| Không đúng mặt | Khác hẳn ảnh mẫu, không khớp ai |
| Không rõ mặt | Không thấy mặt, mặt quá nhỏ, quá mờ, quá tối |
| Không có ảnh | Lượt gửi lên không kèm ảnh, hoặc máy chủ không lưu được ảnh |

Máy không chắc thì không gắn nhãn. Nhãn và lượt bị bỏ không chặn chốt công.

Việc duy nhất nhân sự có thể làm là **Bỏ lượt chấm**, bắt buộc ghi lý do. Bấm nhầm thì chấm bù như hiện nay.

### Xem ảnh

Nhật ký chấm công có thêm cột ảnh nhỏ và điều kiện lọc theo nhãn. Bấm ảnh mở khung lớn: ảnh mẫu và ảnh lượt chấm cạnh nhau, nút Bỏ lượt chấm, nút **Dùng làm ảnh mẫu**, mũi tên sang lượt trước/sau. **Xem theo người** là lưới ảnh cả tháng của một nhân viên. Ảnh tải khi cuộn tới, trình duyệt nhớ ảnh đã xem.

### Ảnh mẫu

Ảnh chấm đầu tiên thấy rõ mặt tự thành ảnh mẫu. Mặt đó đã khớp mẫu của người khác thì không nhận làm mẫu, lượt ấy mang nhãn "Không đúng mặt, giống …". Nhân sự đổi mẫu khi thấy sai; đổi xong các lượt còn ảnh của người đó được so lại.

## Cách chạy

```
Điện thoại ── ảnh ~60 KB nằm trong yêu cầu chấm công ──► máy chủ ghi lượt + gửi việc vào PGMQ (cùng một lần ghi)
                                                         trả "Đã chấm" ngay
Tiến trình khuôn mặt (riêng, giới hạn CPU) ── lấy từng việc ──► so ảnh ──► ghi kết quả vào lượt ──► xoá việc
```

Hàng đợi là PGMQ, cài bằng file SQL nằm trong code, migration chạy một lần lúc deploy. Không đổi image PostgreSQL, không khởi động lại database, không cài gì tay trên máy chủ. Việc đang làm bị ẩn 60 giây; tiến trình chết giữa chừng thì việc tự hiện lại. Hỏng quá 3 lần thì cất vào kho lưu của PGMQ, lượt chấm vẫn tính bình thường và không mang nhãn. Tiến trình khuôn mặt tắt cả ngày thì chấm công không ảnh hưởng, bật lên là so bù.

Mô hình: YuNet tìm mặt, SFace đổi mặt thành 128 số (OpenCV Zoo, được dùng thương mại). So trên máy chủ của mình, ảnh không gửi đi đâu.

## Lưu và xoá ảnh

Điện thoại cắt quanh khung mặt, thu về 640×640, JPEG ước 60 KB (chủ dự án tăng từ 320 ngày 08/12/2026 cho nét). So trên bản thu 320×320, một lần, lưu kết quả. Mỗi đêm tự xoá: ảnh đúng mặt sau 45 ngày; ảnh sai hoặc không rõ và ảnh của lượt bị bỏ sau 12 tháng; ảnh mẫu khi nhân viên nghỉ việc. Xoá ảnh không đụng công và kết quả đã ghi. 200 người ước khoảng 1 GB.

## Lượt bị bỏ ảnh hưởng gì

- Lượt được đánh dấu, không xoá; lưu người bỏ, giờ, lý do; ghi nhật ký hệ thống; báo ngay cho nhân viên (họ gửi được yêu cầu chỉnh công).
- Bảng công, tăng ca, nghỉ phép, lương, số đi muộn coi như không có lượt đó.
- Nút VÀO/RA của nhân viên vẫn tính lượt đó, để nút không nhảy ngược.
- Ghép lượt về ngày công vẫn dựa trên đủ các lượt, rồi mới loại lượt bị bỏ; bỏ lượt VÀO của ca đêm không đẩy lượt RA sang ngày khác.
- Ngày có lượt bị bỏ không tính là ngày treo, không chặn chốt công.
- Kỳ công đã chốt thì phải Mở lại kỳ công trước.

Chấm bù, chỉnh công không cần ảnh và không có nhãn. Bấm lại trong 90 giây không lưu thêm ảnh.

## Quyền

Ô quyền mới ở dòng Chấm công: **Xem ảnh chấm công, bỏ lượt chấm**. Mặc định tắt với mọi vai, chủ dự án tự tích. Phạm vi (cá nhân, phòng ban, tất cả) theo dòng Chấm công. Nhân viên chỉ xem được ảnh của mình.

## Giờ cao điểm

Ảnh đi chung yêu cầu chấm công, không thêm cuộc gọi. Lưu ảnh quá 2 giây thì bỏ ảnh, vẫn ghi lượt. So mặt chạy ngoài tiến trình web, một ảnh một lúc. Không đẩy thông báo cho nhân sự theo từng lượt. Màn Chấm công nạp phần chấm trước, số báo của màn khác nạp sau. Trước khi bật ở production phải đo: 200 người chấm trong 2 phút đầu ca, đủ 200 lượt, phần lớn dưới 1 giây; đo thêm mức 400 người.

## Bật tắt

Cờ `khuon_mat`, mặc định tắt. Staging bật trước, production bật sau khi đo tải và chủ dự án gật. In Hà Phương không bật.

## Không làm

Phát hiện giả mạo, chụp tự động, duyệt lượt chấm, máy quét mặt ở cổng, đổi cách sao lưu.

## Giả định cần chủ dự án biết

- Bỏ hộp "Xác nhận kết thúc ca".
- Đổi ảnh mẫu thì so lại các lượt còn ảnh của người đó.
- App điện thoại phải thêm quyền camera nên có một bản app mới; web thì không cần gì.
- Ảnh mặt là dữ liệu sinh trắc học, theo luật bảo vệ dữ liệu cá nhân phải báo và được nhân viên đồng ý. Phần mềm không xử lý việc này; công ty nên có giấy đồng ý trước khi bật thật.
