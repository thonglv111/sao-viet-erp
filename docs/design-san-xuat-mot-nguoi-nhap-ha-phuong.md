# Sản xuất một người nhập liệu (chỉ In Hà Phương)

15/12/2026. Trạng thái: bản code đầu theo phương án A bị chê rối; giao diện mới đã chốt ở mục "Giao diện đã chốt: bản
bám ảnh tham khảo", đã code lại trang một lệnh và nghiệm thu, chưa commit. Ảnh tham khảo chủ dự án gửi: `docs/mockups/tham-khao-san-xuat-mot-nguoi-nhap/`.

## Ý chủ dự án

Logic sản xuất hiện có giữ nguyên. Chỉ đổi NGƯỜI thao tác: thay vì mỗi tổ tự bấm trên "Việc của tổ", ở Hà Phương chỉ có
hai người dùng màn sản xuất, cộng người KCS riêng:

- Quản đốc xưởng: nhìn thấy mọi lệnh đã đẩy xuống, xin vật tư cho lệnh, bấm Bắt đầu.
- Kế toán: thỉnh thoảng đi vòng xưởng gom tờ giấy công nhân ghi, rồi nhập sản lượng vào máy.
- KCS (chủ xác nhận 15/12/2026 là Hà Phương có người KCS riêng): dùng màn KCS theo lệnh đang có, không đổi; ghi lỗi theo
  công đoạn gây, KCS cuối, đóng lệnh như hiện nay.

Không tính khoán. Sao Việt Nhật không đổi gì.

## Cái đang có (đã đọc code)

Đẩy lệnh (`services/san_xuat/release.py`) khoá snapshot, tự lập yêu cầu xuất vật tư (`vat_tu_tu_lap.py`), việc về bộ
phận nhận chờ Giao (`ke_hoach_bo_phan.py`). Bộ phận Giao chọn máy + nhóm, việc hiện ở Việc của tổ. Tổ Bắt đầu / Tạm dừng /
Kết thúc (`thuc_thi.py`), ghi sản lượng từng lần (`san_luong.tao_batch`, bắt buộc công việc khoán, giờ do máy chủ lấy), ghi
xong tự đề xuất giao sang bước sau (`_tu_de_xuat_giao`), khác tổ thì bên nhận xác nhận (`ban_giao.py`). Bước sau chỉ bắt
đầu khi đã nhận, ghi tối đa số nhận × hệ số quy đổi (`dau_vao.py`). Rồi KCS (`kcs.py`), nhập kho thành phẩm (`kho.py`),
đóng lệnh (`dong_lenh.py`).

## Thay đổi ở Hà Phương (bật bằng cờ phân hệ)

1. Ẩn "Kế hoạch" và "Việc của tổ" dưới từng tổ. Bỏ bước bộ phận Giao: công việc không cần gắn nhóm.
2. Một module mới hứng mọi lệnh đã đẩy xuống: danh sách lệnh, mở một lệnh thấy chuỗi công đoạn, mỗi công đoạn có đúng các
   thao tác Việc của tổ đang có (dùng lại thành phần sẵn có: hộp ghi sản lượng, Bắt đầu, xin vật tư).
3. Quyền tách theo người: quản đốc xem, xin vật tư, Bắt đầu / Tạm dừng / Kết thúc; kế toán ghi sản lượng.
4. Giữ nguyên: tự giao sang bước sau, cổng bắt đầu, trần ghi theo số nhận, KCS, nhập kho, đóng lệnh, thuê gia công.

## Chỗ code phải nắn vì chỉ một người

- Giao sang bước sau luôn tự xác nhận (không còn "khác tổ").
- Giữ cổng và trần ⇒ kế toán nhập bước trước rồi mới nhập được bước sau.
- Bỏ ô công việc khoán khi ghi.
- Lần ghi có ô Ngày làm theo tờ giấy (hiện máy chủ không cho lùi giờ); người nhập và giờ nhập thật vẫn do máy ghi.
- Gác quyền theo tổ (`quyen_to`) không áp vì việc không có tổ ⇒ thay bằng dòng quyền của module mới.

## Giao diện đã chốt (15/12/2026, làm thẳng trong code)

Bản bám ảnh tham khảo (thẻ công đoạn ngang, khung Thao tác bên phải, hộp Ghi sản lượng, thanh nút dính đáy trên điện
thoại) đã bỏ: chủ dự án chê to, thưa, nhiều khoảng trắng. Bản hiện tại làm thẳng trong code, mật độ ngang danh sách lệnh
(chữ 13 đến 14px, số chỉ nhỉnh hơn chữ một chút, đệm khối 12 đến 16px). Ảnh: `docs/mockups/tham-khao-san-xuat-mot-nguoi-nhap/that-moi-*.png`.
Không tràn ngang từ 375 đến 1920px, kể cả trình duyệt phóng 125%.

Vào màn từ thanh bên luôn ra danh sách. Chỉ đường dẫn có sẵn `lsx` (dán link, tải lại trang, Lệnh trước / sau) mới mở
thẳng một lệnh; bộ nhớ theo màn chỉ giữ bộ lọc, không giữ lệnh đang mở.

Danh sách lệnh theo khuôn chung mọi danh sách bản ghi: hàng lọc nhanh trạng thái kèm số (Tất cả, Chưa bắt đầu, Đang
làm, Tạm dừng, Hoàn thành), ô tìm, nút kỳ (mặc định Mọi thời gian, mốc Ngày tạo lệnh hoặc Hạn giao khách), nút Lọc với
Trạng thái, Cần lo (Có việc cần ghi, Chờ vật tư, Lỗi KCS chờ xem), Khách hàng, Công đoạn đang làm, mỗi giá trị kèm số;
nút Cột (ẩn, xếp, kéo rộng, ghim cột). Cột: Mã lệnh (thẻ Gấp), Ngày tạo, Sản phẩm, Khách hàng, Số lượng, Hạn giao, Bước
đang làm (kèm "xong 2/7"), Trạng thái (kèm thẻ Lỗi KCS), Vật tư, Ghi chú. Tìm, lọc, đếm, phân trang ở máy chủ; chân bảng
`PhanTrangDayDu`, 25 dòng một trang.

Trang một lệnh, từ trên xuống:

1. Đầu lệnh khối tối: Danh sách lệnh, vị trí "2/213", Lệnh trước, Lệnh sau (theo danh sách đang lọc, qua được trang);
   tên sản phẩm, mã lệnh, thẻ Gấp, Đơn hàng, Khách hàng; Số lượng, Hạn giao kèm chip "quá N ngày" (đỏ), "đến hạn hôm
   nay" hoặc "còn N ngày" khi còn 3 ngày trở xuống (vàng); nút cam In phiếu công nghệ. Không chip trạng thái lệnh.
2. Khối Công đoạn: tuyến nút tròn nối vạch ngắn, các bước sát nhau và dồn trái. Nút xanh lá có dấu tích là Xong, nút xanh
   lam là Đang làm, nút vàng biểu tượng dừng là Tạm dừng, nút viền đậm là Có hàng, nút viền đứt là chưa có hàng, nút
   tím là Gia công ngoài. Chấm đỏ khi có lỗi KCS chưa xem. Bước đang chọn viền cam. Mở lệnh tự chọn bước: người có
   quyền Bắt đầu thấy bước đã có hàng mà chưa bắt đầu, rồi tới bước đang làm; người chỉ ghi thấy bước đang làm. Kết
   thúc xong tự chọn bước cần làm tiếp.
3. Phần của bước đang chọn, ngay dưới tuyến:
   - Một hàng đầu: tên bước, tổ, Bắt đầu / Kết thúc lúc nào, Đã nhận (bước đầu chuỗi ghi "Kế hoạch nhận"), Đã làm,
     Hỏng (chỉ khi lớn hơn 0), và nút Bắt đầu / Tiếp tục / Kết thúc (nút không nhắc tên bước). Bắt đầu bị chặn thì nút mờ,
     lý do ngắn đứng cạnh nút.
   - Lưu ý của bước (ghi chú kỹ thuật, ghi chú kế hoạch, dặn dò) nếu có.
   - Dải ghi tại chỗ khi bước đang làm hoặc tạm dừng và người có quyền ghi: ngày làm (không quá hôm nay), ô Tốt có chữ
     mờ "còn N", ô Hỏng, ô Ghi chú, nút Ghi sản lượng. Nhãn nằm trong ô, không hộp xám. Gõ quá số còn ghi được thì ô
     viền đỏ, hiện một dòng "Quá … so với số còn ghi được (…)" và khoá nút. Enter là ghi. Ghi xong ô số trống lại,
     ngày giữ nguyên, con trỏ về ô Tốt. Bước chưa bắt đầu thì người chỉ ghi thấy câu "Chờ quản đốc bấm Bắt đầu…".
   - Các lần ghi (ngày, Tốt, Hỏng, ghi chú, người nhập) và KCS. Màn rộng hai khối này cạnh nhau, hẹp thì xếp dọc. KCS
     một dòng tóm tắt (Lỗi, Đạt, Đã đề nghị nhập kho), mỗi lỗi một dòng (mô tả, số, Bắt ở bước nào nếu bắt ở bước sau,
     người kiểm, ngày, chip "chưa xem" khi chưa xem, ảnh nhỏ bấm ra xem trước). Không lặp "tổ ghi tốt" vì đã có Đã làm.
     Mở bước là các lỗi chưa xem được ghi đã xem (người có quyền xem lỗi KCS).
   - Bước thuê ngoài chỉ có một câu: theo dõi ở màn Thuê gia công.
4. Vật tư: tiêu đề kèm "Đủ cả" hoặc "N/M món đủ", hai nút ở đầu khối: "Xin vật tư cho <bước đang chọn>" và "Trả vật tư
   thừa". Một dòng một món: ô tích, tên kèm thẻ khổ và bước dùng, câu tình trạng ("Đã xuất 643 tờ"), chip Đủ / Chờ kho /
   Kho cấp thiếu…
5. Quy cách in: giữ khuôn cũ (`ThsxQuyCach`), toàn chiều rộng.
6. Tệp của lệnh chỉ hiện khi có tệp.

Điện thoại: đầu lệnh xếp dọc, In phiếu công nghệ thành nút ngang hết bề rộng; Lệnh trước / sau chỉ còn mũi tên; tuyến
cuộn ngang tự tới bước đang chọn; nút Bắt đầu / Kết thúc và nút Ghi sản lượng hết bề rộng, nằm ngay trong phần của bước
(không còn thanh dính đáy); dải ghi xếp hai hàng (ngày; Tốt, Hỏng; ghi chú; nút).

## Làm gọn lại (15/12/2026, vòng trung gian, đã thay bằng mục trên)

Chủ dự án chê bản đầu: hiện quá nhiều thông tin không cần, quá nhiều nút, sắp xếp chưa hợp lý. Chốt lại:

- Quản đốc chỉ cần ba nút: Bắt đầu, Kết thúc, In phiếu công nghệ. Bỏ Tạm dừng khỏi màn (máy chủ vẫn giữ logic).
- Kế toán chỉ vào và ghi sản lượng. Bỏ nút "Ghi và sang bước sau" và vòng "chọn thẻ bước rồi mở hộp ghi".
- Chia nút theo người để sau này phân quyền; lúc đầu một tài khoản có thể thấy cả hai.
- Xin vật tư và trả kho vẫn giữ (chủ dự án đòi ở vòng mockup trước), nhưng gọn.

Thông tin bỏ hoặc chỉ hiện khi có nội dung (giả định của người điều phối, chờ chủ dự án xem mockup):

- Không lặp số: Đã nhận / Đã làm / Hỏng chỉ nói một chỗ. Bỏ giờ bắt đầu, giờ kết thúc, chip tổ khỏi chỗ thao tác.
- Lưu ý trống thì không hiện dòng "không có"; tab Lưu ý, Tệp ẩn khi bằng 0. Lỗi KCS không có thì không hiện khối.
- Vật tư còn Vật tư, Bước, Cần, Đã xuất, Thiếu, Tình trạng. Đề nghị và phiếu kho chỉ hiện cái đang chờ.
- Quy cách in ấn gập lại, cần thì mở.

## Giao diện cũ: phương án A (15/12/2026, đang được thay)

Mockup: `docs/mockups/san-xuat-mot-nguoi-nhap-3-phuong-an.html`, phần Phương án A; ảnh `pa-A-1440.png`, `pa-A-375.png`.
B và C trong cùng file chỉ để đối chiếu, không làm.

Danh sách lệnh: Mã lệnh, Sản phẩm, Khách hàng, Hạn giao, Bước đang làm (kèm "xong 1/5"), Trạng thái, Vật tư, Ghi chú.
Chip lọc trạng thái, cộng hai chip lọc nhanh "Có việc cần ghi" (cho kế toán) và "Chờ vật tư" (cho quản đốc).

Chi tiết một lệnh là trang toàn khung, thứ tự từ trên xuống:

1. Đầu trang: "← Danh sách", "Lệnh N trên M", Lệnh trước / Lệnh sau theo danh sách đang lọc (kế toán nhập liên tiếp
   nhiều lệnh không phải quay ra). Đầu lệnh: tên sản phẩm, mã, khách, đơn, số lượng, hạn giao, chip trạng thái, nút
   In phiếu công nghệ.
2. Hàng neo dính khi cuộn: Công đoạn, Vật tư, Quy cách in ấn, Lưu ý, Tệp, kèm số đếm.
3. Công đoạn: chuỗi thẻ ngang, mỗi thẻ chỉ có chip trạng thái, Đã nhận / Đã làm / Hỏng và thanh mảnh. Bấm một thẻ thì
   ngay dưới chuỗi hiện khối "công đoạn đang chọn": tên bước, tổ, số, trần ghi, mốc giờ, lưu ý của chính bước đó, và
   nút của người đang dùng (quản đốc: Bắt đầu / Tạm dừng / Kết thúc; kế toán: Ghi sản lượng). Nút mờ có câu lý do ngay
   dưới. Không có cột thao tác riêng bên phải.
4. Vật tư: bảng Vật tư, Công đoạn dùng, Kế hoạch, Đã xin, Kho đã xuất, Nhập lại, Thực dùng, Còn thiếu (đỏ khi > 0),
   Tình trạng. Dòng của bước đang chọn có nền nhạt. Nút đổi theo trạng thái: lệnh chưa xin gì thì nút chính là
   Yêu cầu cấp vật tư; đã xin thì nút chính là Yêu cầu bổ sung. Luôn có Yêu cầu trả kho (trả vật tư thừa, đi đường yêu
   cầu nhập kho). Dưới là bảng Đề nghị và phiếu kho (Yêu cầu, Chiều, Cần lúc, Người gửi, Trạng thái, Phiếu kho).
5. Quy cách in ấn: giấy, định lượng, khổ giấy nguyên, khổ tờ in, khổ thành phẩm, cách in, số màu, số kẽm, con/tờ,
   SL đặt của đơn, mực in theo mặt.
6. Lưu ý của các bộ phận: ghi chú kỹ thuật, ghi chú kế hoạch (người ghi, lúc ghi), dặn dò của mọi bước trong lệnh, ghi
   rõ bước và tổ; dòng của bước đang chọn có viền.
7. Tệp của lệnh: Xem, Tải về, không sửa.

KCS trong module này chỉ để xem: khối công đoạn đang chọn hiện lỗi KCS do bước đó gây (số lỗi, mô tả, ảnh), đúng nội
dung tab KCS của Việc của tổ; dấu "đã xem lỗi" trước do tổ bấm, ở Hà Phương do quản đốc bấm. Thẻ công đoạn có chip
lỗi KCS khi bước đó có lỗi. Người KCS ghi ở màn KCS riêng.

Hộp Ghi sản lượng: ô Ngày làm theo tờ giấy (không chọn ngày sau hôm nay), Số tốt kèm trần ghi, Số hỏng, Ghi chú. Nút
Ghi sản lượng và "Ghi và sang bước sau" (chỉ hiện khi bước sau cùng lệnh đang chạy). Ghi xong ở lại trang, toast, thẻ
bước cập nhật số; giao sang bước sau tự xác nhận.

Điện thoại: hàng neo và chuỗi bước cuộn ngang, vật tư dạng thẻ gọn (tên, chip, Kế hoạch / Kho đã xuất / Còn thiếu;
chạm mở đủ cột), nút chính của bước đang chọn dính đáy màn, lý do nằm ngay trên nút.

Đã bỏ so với ảnh tham khảo (trái luật đã chốt): ETA, "còn ~1h máy", "Dự kiến" (cấm ước lượng); vòng % to cạnh số sản
lượng; chữ hoa giãn cách, chữ tiếng Anh; nối thông tin bằng `·`; chữ đậm cho tên người, mã.

Cần lưu ý khi code: hộp ghi thật hiện chỉ có một ô số, chưa có Số hỏng; máy chủ đang đòi ít nhất 1 thợ mới cho Bắt đầu
và câu chặn nhận hàng nhắc "tổ mình xác nhận" — cả hai phải nắn cho Hà Phương.

## Còn để ngỏ

- Tên module: tạm "Sản xuất tại xưởng".
- Bài ghép chung (công việc có `lsx_id` NULL, chạy chung cho nhiều lệnh) nằm NGOÀI phạm vi lần làm này (chủ dự án chốt 15/12/2026): màn nhìn theo lệnh nên không bày công đoạn chung của bài ghép. Bước thuê ngoài của lệnh chỉ hiện để xem, thao tác ở màn Thuê gia công.
