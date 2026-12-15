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

## Giao diện đã chốt: bản bám ảnh tham khảo (15/12/2026)

Sau hai vòng làm gọn bị chê (càng xa ảnh tham khảo càng tệ), chủ dự án chốt bản bám sát ba ảnh `ban-tham-khao-*.png`:
mockup `docs/mockups/san-xuat-tai-xuong-bam-anh.html`, ảnh `ba-lenh-1440.png`, `ba-lenh-375.png`, `ba-hop-ghi-1440.png`.
Chủ dự án: "mọi thứ oki", trừ quy cách in.

Trang một lệnh, từ trên xuống:

1. Hàng đầu: Quay lại danh sách, Lệnh trước, Lệnh sau.
2. Đầu lệnh khối tối (`--charcoal`): chip trạng thái, tên sản phẩm to, mã lệnh, Đơn hàng, Khách hàng; bên phải hai ô
   Số lượng và Hạn giao (kèm "còn N ngày").
3. Cột trái, khối Công đoạn: thẻ ngang có mũi tên nối; thẻ xong nền xanh cả thẻ (giữ như ảnh, chủ đồng ý), thẻ đang
   chọn viền cam đủ bốn cạnh, thẻ chưa làm nhạt. Trên thẻ: số thứ tự, trạng thái bằng chữ, tên bước, TỔ khai ở quy
   trình (không bịa máy), một mốc (Kết thúc / Bắt đầu / Chờ hàng từ bước trước). Không chip "N công đoạn".
   Dưới thẻ là phần của bước đang chọn: Đã nhận, Đã làm, Hỏng (nói một lần, đơn vị đúng đầu vào); lưu ý của bước nếu có;
   lỗi KCS do bước gây nếu có; các lần ghi. Mục trống không hiện.
   Bước đầu chuỗi không ai giao sang: ô đầu ghi "Kế hoạch nhận" (số theo lệnh), không ghi "Đã nhận". Hỏng chỉ tô
   đỏ khi lớn hơn 0. Vật tư chip Đủ thì không kèm câu "Còn thiếu".
4. Cột phải, khung Thao tác: In phiếu công nghệ (nút cam), Bắt đầu hoặc Kết thúc <bước> (nút tối, của quản đốc),
   Ghi sản lượng (nút viền, của kế toán). Nút bị chặn có lý do ngắn ngay dưới. Không Tạm dừng, không "Ghi và sang
   bước sau".
5. Khối Vật tư kiểu danh sách tích: ô dấu tích, tên món kèm thẻ nhỏ định lượng/khổ, dòng phụ là câu ("Đã xuất 220 tờ
   ngày 15/12"), chip Đủ / Chờ kho cuối dòng, tóm tắt "2/3 đủ". Dưới là Xin vật tư và Trả vật tư thừa.
6. Quy cách in: GIỮ khuôn cũ đang có (lưới thông số + hàng Mực in có chip C M Y K và Pantone theo mặt, `ThsxQuyCach`),
   không dùng danh sách nhãn-giá trị của mockup. Đặt toàn chiều rộng dưới Vật tư.
7. Tệp của lệnh chỉ hiện khi có tệp.

Hộp Ghi sản lượng: Ngày làm, Số tốt (kèm đơn vị), Số hỏng (không bắt buộc), Ghi chú, Huỷ / Ghi.
Điện thoại: đầu lệnh xếp dọc, thẻ công đoạn cuộn ngang tự tới thẻ đang chọn, khung Thao tác thành thanh dính đáy
(nút in chỉ biểu tượng, Kết thúc / Bắt đầu, Ghi sản lượng).
Danh sách lệnh giữ như bản đã code.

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
