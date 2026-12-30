# Phiếu giao hàng

Trạng thái: chủ dự án cho làm 24/12/2026, bám qt-mold, không dựng ba phương án. Là gói G của `docs/superpowers/plans/2026-12-24-quy-trinh-duyet.md`.
Kế hoạch: `docs/superpowers/plans/2026-12-24-phieu-giao-hang.md`. Làm cho cả Sao Việt Nhật và In Hà Phương.

## Chủ dự án yêu cầu

1. Tách phần giao hàng khỏi Đơn hàng bán thành module Phiếu giao hàng.
2. Một phiếu gộp được nhiều đơn của cùng một khách.
3. Lập được hóa đơn từ phiếu giao hàng.
4. In được phiếu xuất kho bán hàng, chọn một trong hai mẫu đang có.
5. Trợ lý bấm xuất hàng, có ô quyền riêng. Kinh doanh chỉ thao tác khi đơn còn nháp.
6. In Hà Phương không cho tồn kho âm.
7. Trong ngăn chứng từ không làm tab Chứng từ và tab Bình luận.

Tham khảo: ảnh `gh-01` đến `gh-14` trong `.tham-khao-qt-mold/anh`; mã `client/pages/sales/selling/`, `server/sales/delivery*.ts`, `docs/design/ban-hang-fields/dot-2-giao-hang.md`,
`.agents/rules/sales.md` mục "Phiếu giao hàng", `.agents/rules/short-form.md`.

## Hôm nay đang chạy thế nào

Cả hai bản đều tắt phân hệ Giao hàng cũ (xe, tài xế, chuyến). Trợ lý mở từng đơn, bấm Xuất hàng. Máy lập một yêu cầu giao, một chuyến ẩn và một đề nghị xuất kho. Thủ kho lập phiếu
xuất, ghi sổ xong thì coi như khách đã nhận, kế toán ghi hóa đơn theo lượt đó. Đơn thương mại của Hà Phương đi đường riêng: lượt xuất, có thể tự xuất ngay khi chốt.

Vướng: muốn biết hôm nay giao gì phải mở từng đơn; ba đơn của một khách đi chung xe thành ba lần xuất và ba phiếu in.

## Luồng mới

1. **Lập phiếu**: chọn khách, lấy hàng từ một hay nhiều đơn của khách đó, sửa số lượng, chọn ngày, nơi nhận, người nhận. Lưu nháp được.
2. **Xác nhận**: kiểm số còn phải giao và tồn kho, rồi gửi **một** đề nghị xuất cho kho. Nếu Quy trình duyệt của loại này đang bật thì phiếu đi duyệt trước, duyệt xong mới gửi kho.
3. **Kho ghi sổ phiếu xuất**: hàng coi như đã giao, phiếu sang Chờ lập hóa đơn. Từ đây in được hai mẫu.
4. **Lập hóa đơn** từ phiếu: mở màn ghi hóa đơn đang có, điền sẵn khách và tick sẵn các lượt của phiếu này.

### Trạng thái

| Hiện trên màn | Khi nào |
| --- | --- |
| Nháp | chưa xác nhận |
| Chờ duyệt | đã gửi, quy trình duyệt đang bật |
| Bị trả lại | người duyệt trả về, sửa rồi gửi lại được |
| Chờ kho xuất | đã gửi đề nghị, kho chưa ghi sổ dòng nào |
| Kho xuất một phần | có dòng đã ghi sổ, còn dòng chưa đủ |
| Chờ lập hóa đơn | kho xong, chưa ghi hóa đơn dòng nào. Dòng phụ: "3 ngày chưa lập hóa đơn" |
| Đã lập hóa đơn một phần | |
| Hoàn thành | đã ghi hóa đơn đủ số giao |
| Đã trả hàng | khách trả hết |
| Đã hủy | kèm lý do |

Chỉ lưu nháp, chờ duyệt, bị trả lại, đã gửi kho, đã hủy. Các trạng thái sau khi gửi kho tính từ phiếu kho và hóa đơn thật, để không có hai nơi lệch nhau.

### Luật

- Một phiếu một khách, một kho xuất. Đơn sản xuất xuất từ Kho thành phẩm; đơn thương mại xuất từ kho thương mại. Hai loại đơn không chung một phiếu, vì khác kho.
- Chỉ lấy đơn đã chốt, chưa hủy, còn hàng phải giao, trong phạm vi người lập được xem.
- Số giao không vượt số còn phải giao và không vượt tồn, cả hai bản. Tính bằng `nguon_giao_theo_cum_nhieu` đang chạy. Phiếu chờ duyệt cũng giữ hàng, để lúc duyệt xong không bị hết. Nháp thì không giữ.
- Hai người xác nhận cùng lúc: khóa dòng khách trước khi kiểm số, người sau nhận lỗi nói còn bao nhiêu. Hôm nay chưa có khóa này.
- Ngày giao ở quá khứ chỉ chặn lúc người lập gửi. Phiếu duyệt xong sau ngày giao thì không từ chối: ngày cần gửi kho là ngày muộn hơn giữa ngày giao và hôm nay, ngày giao trên phiếu giữ nguyên.
- Kho xuất xong đơn nào thì đơn đó được ghi hóa đơn ngay, không chờ đơn khác trong phiếu.
- Kho hủy phần còn lại: chưa xuất gì thì phiếu hủy và hàng trở lại đơn; đã xuất một phần thì phiếu chốt đúng số đã ra, phần thiếu trở lại đơn.
- Hủy phiếu: được khi kho chưa ghi sổ. Đã ghi sổ thì dùng Khách trả hàng.
- Hủy đơn hàng bán khi còn phiếu giao chưa xong thì chặn, nói số phiếu.
- **Khách trả hàng**: chọn dòng và số trả, máy gửi đề nghị nhập lại kho. Kho ghi sổ xong thì số đã giao giảm, phần đó trở lại "còn phải giao". Phần đã ghi hóa đơn thì phải điều chỉnh hóa đơn
  trước, giống luật đang chặn khi kho sửa giảm phiếu xuất.
- Giá bán, thành tiền, tạm tính chỉ trả cho người có ô Xem tiền của module. Máy chủ bỏ số, không chỉ ẩn trên màn. Không có ô này thì chỉ in được mẫu không giá.

## Màn hình

### Danh sách (`gh-01`, `gh-02`, `gh-14`)

Vào từ thanh bên: Kinh doanh, giữa Đơn hàng bán và Khách hàng. Tab Tất cả, Giao hôm nay, Chờ lập hóa đơn (kèm số), Nháp; nút bật tắt Đã hủy. Tìm theo số phiếu, khách, số đơn. Lọc theo khách, kho,
trạng thái, người lập; dải kỳ dùng chung. Xuất Excel. Cột: ô tick, Số, Khách hàng, Tạm tính chưa thuế, Trạng thái, Ngày giao, Kho xuất, Đơn bán, Người lập; Hà Phương thêm Cách giao, Người giao. Ẩn hiện, kéo
rộng, ghim cột như các bảng khác. Phiếu trong ngày và phiếu chờ hóa đơn đứng trên.

Điện thoại: mỗi phiếu một thẻ. Tab Giao hôm nay có nút Gọi người nhận và Mở phiếu, trong phiếu tick từng món đã lên xe.

### Phiếu mới (`gh-09`, `gh-10`, `gh-11`, `gh-12`)

Cột trái: thẻ khách (tên, mã số thuế, địa chỉ, các đơn đã lấy bấm được), rồi Ngày giao, Kho xuất, Biển số xe, Người nhận, Địa chỉ giao, Ghi chú cho kho. Hà Phương có thêm Cách giao
(không cần giao, nội bộ, dịch vụ kèm đơn vị vận chuyển, cước, mã vận đơn) dùng lại phần đang có.

Cột phải: "Hàng giao, 12 mặt hàng, 6 còn thiếu", ô gõ hoặc quét mã hàng để nhảy tới dòng, nút Lấy từ đơn bán. Bảng: Mặt hàng, Đơn bán (khi lấy từ hai đơn trở lên), Còn phải giao, Số lượng, ĐVT, Tồn sau khi giao (thanh xanh,
thiếu thì đỏ và nói thiếu bao nhiêu), Đơn giá, Thành tiền, nút xóa dòng. Ruột và bìa của một sản phẩm là một dòng như hiện nay. Thiếu tồn thì có dải đỏ trên bảng, chọn "Giao 65, còn 55 giao sau". Dưới cùng là tổng.

Hộp Lấy từ đơn bán: tick nhiều đơn; cột Đơn bán, Khách hàng, PO khách, Ngày đặt, Ngày giao, Đã giao %. Tick một đơn thì đơn của khách khác mờ đi. Chân hộp nhắc "Một phiếu chỉ giao cho một khách".

Chân màn: Bỏ thay đổi (Esc), Lưu nháp (Ctrl S), Xác nhận. Bật duyệt thì nút là Gửi duyệt và có dải "gửi đi sẽ qua ai".

### Xem phiếu (`gh-03`, `gh-04`, `gh-05`)

Đầu ngăn: số, chip trạng thái, phiếu trước, phiếu sau, menu (Hủy phiếu), In phiếu, Khách trả hàng, Lập hóa đơn. Nút chính là việc làm tiếp theo mà người xem có quyền. Cột trái như phiếu mới, chỉ đọc. Tab:

- **Hàng giao**: dải bốn ô Đơn bán, Giao hàng, Hóa đơn, Thu tiền; bảng có thêm Lô và Đã lập hóa đơn (thanh kèm "còn 140").
- **Sổ kho**: các dòng kho đã ghi cho phiếu, liên kết sang phiếu xuất.
- **Quy trình**: chỉ khi phiếu có đi duyệt, dùng tab chung của gói K.
- **Nhật ký**: ai tạo, sửa, xác nhận, in mẫu nào, kho xuất, hủy.

### In (`gh-07`, `gh-08`)

Hộp xem trước, chọn Có giá (phiếu xuất kho bán hàng) hoặc Không giá (02-VT), giữ nguyên hai mẫu đang dùng. Luôn mở sẵn mẫu Có giá (công tắc In không có tiền bỏ ngày 28/12/2026). Phiếu nhiều đơn in chung một tờ, cột tên hàng ghi thêm số
đơn. Mẫu có giá in theo giá bán, không theo giá vốn như qt-mold.

### Trên Đơn hàng bán

Khối Giao vẫn cho xem tiến độ từng mặt hàng, bảng lần xuất đổi thành bảng phiếu giao hàng bấm mở được. Nút Xuất hàng đổi thành Lập phiếu giao hàng, mở màn mới có sẵn hàng của đơn; chỉ người có quyền lập phiếu mới thấy.
Đơn thương mại đặt "xuất ngay khi chốt" thì tự có phiếu giao hàng đã xác nhận.

## Dữ liệu

Một đầu phiếu ở trên, bên dưới **mỗi đơn vẫn một yêu cầu giao và một chuyến** (đơn thương mại: một lượt xuất). Tiến độ đơn, lệnh sản xuất và hóa đơn đang đọc các bảng này nên không phải đổi.

- `phieu_giao_hang`: mã `PGH`, khách, kho, ngày giao, địa chỉ, người nhận, số điện thoại, biển số xe, ghi chú, in không tiền, trạng thái, lý do hủy, người lập, người xác nhận, giờ xác nhận, bản sửa.
- `phieu_giao_hang_dong`: phiếu, đơn, dòng đơn đầu cụm, số lượng, thứ tự, giờ lên xe.
- Thêm `phieu_giao_hang_id` vào `delivery_requests`, `delivery_trips`, `luot_xuat_thuong_mai`, `stock_requests`, `phuong_thuc_giao_hp`.
- Thêm `phieu_giao_hang_dong_id` vào `stock_request_lines`. Đây là chỗ nối dòng kho với dòng đơn: hai đơn cùng một mặt hàng là hai dòng đề nghị, kho xuất bao nhiêu cho đơn nào là rõ. Hôm nay chặn hai
  dòng cùng mặt hàng; cột này vào khóa trùng, giống cách `lo_goc_id` đang làm.
- Cước Hà Phương tính một lần cho cả phiếu: `phuong_thuc_giao_hp.order_id` cho phép trống khi có phiếu.

**Dữ liệu cũ**: migration tạo một phiếu cho mỗi lần xuất đã có, để danh sách không trống và in lại được. Không đổi số lượng, trạng thái hay hóa đơn nào.

## Quyền

Module mới `phieu_giao_hang`: Xem (kèm phạm vi), Lập phiếu, Sửa và hủy, Khách trả hàng, Xem tiền. Vai đang bật ô Xuất hàng của Đơn hàng bán được chuyển sang Xem, Lập phiếu, Sửa và hủy, cùng phạm vi; ô Xuất hàng cũ thì bỏ.
Trợ lý lập phiếu và bấm Xuất hàng (chủ dự án sửa lại tối 24/12/2026, không phải Kỹ thuật), Xem và Xem tiền theo phạm vi của Đơn hàng bán. Sale chỉ được Xem, không được lập. Lập hóa đơn vẫn theo quyền của Hóa đơn bán.

## Nối với phần khác

- **Quy trình duyệt**: khai loại `phieu_giao_hang`, trường rẽ nhánh gồm tạm tính, phòng người lập, khách còn nợ quá hạn, số đơn. Lúc đưa lên là Không cần duyệt.
- **Phân việc**: hai khâu Lập phiếu giao hàng và Lập hóa đơn bán đọc số từ module này.
- **Hóa đơn bán**: màn ghi hiện số phiếu giao hàng thay cho mã lượt.
- **Kho**: đề nghị xuất ghi nguồn là số phiếu giao hàng, khách, các đơn.

## Chỗ khác qt-mold

| qt-mold | Bên mình | Vì sao |
| --- | --- | --- |
| Xác nhận là trừ kho luôn | gửi đề nghị, thủ kho ghi sổ mới trừ | thủ kho hai bên đang lập phiếu, chọn lô |
| Lập phiếu không cần đơn | luôn lấy từ đơn | bên mình không bán hàng ngoài đơn |
| Sửa đơn giá, chiết khấu, thuế trên phiếu | chỉ xem | giá chốt ở đơn, hóa đơn đang tính theo đơn |
| Trả hàng là phiếu riêng số âm | nút trên phiếu, kho nhập lại | hóa đơn đang tính theo số khách thực nhận |
| In theo giá vốn | in theo giá bán | mẫu đang dùng là phiếu bán hàng |
| Sổ kho có bút toán giá vốn | không | hai bên chưa có sổ cái kế toán |
| Quét sê-ri | không | hàng in không có sê-ri |
| Bộ lọc đã lưu | không | cả phần mềm chưa có, làm riêng một màn thì lạc |
| Tab Chứng từ, tab Bình luận | không | chủ dự án bỏ 24/12 |
| Chọn kho xuất trên phiếu | Sao Việt Nhật cố định Kho thành phẩm | thành phẩm chỉ vào ra kho này |
| Nhật ký có bộ lọc | không | một phiếu giao chỉ vài dòng |
| Cột #, Thêm mô tả, nút chép dòng trên phiếu | không | hàng lấy từ đơn, không thêm dòng tay |
