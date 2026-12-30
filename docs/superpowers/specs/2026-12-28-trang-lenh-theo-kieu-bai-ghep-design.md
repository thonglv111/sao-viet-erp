# Trang chi tiết lệnh sản xuất theo kiểu trang bài ghép

Chủ dự án 28/12/2026: "làm lại UI/UX của lsx hiển thị kiểu như module ghép bài đi, bỏ chữ sẵn sàng lập kế hoạch thành sẵn sàng đi". Khuôn là trang bài ghép đang chạy (`frontend/src/pages/lenh-san-xuat/bai/`), nên không dựng phương án khác. Áp cho cả SVN và Hà Phương. Chữ trên nút đã đổi ở `db256925`.

Làm sau khi trang bài ghép xong phần số tờ, sơ đồ và khung Vật liệu đầu vào, vì hai việc cùng sửa `LsxRoutingTable.tsx`, `KhoiVatLieu.tsx`, `bai-in.css`.

## Đang vướng gì

- Mở lệnh ra phải lướt qua đầu trang, băng còn thiếu, bảy ô số rồi mới tới tab. Phần làm việc bắt đầu ở khoảng 610 px.
- Quy cách, công đoạn và hình tờ in nằm ở các tab khác nhau, phải bấm qua lại mới đối chiếu được.
- Một thông tin hiện nhiều lần: tên hàng ba chỗ, khách hai chỗ, hạn giao hai chỗ, số tờ ba chỗ, vật tư ba chỗ.
- Hai nút lưu khác nhau: Lưu thay đổi và Lưu công đoạn (nút này lại có ở cả trên và dưới bảng).

## Bố cục mới

```
[Quay lại] LSX26-0049 (Nháp) Gấp            [Làm mới] [⋯] [Còn 1 ô chưa điền] [Hoàn tác] [Lưu thay đổi | Sẵn sàng]
Lệnh in   Vật tư   Tệp đính kèm   Nhật ký
(các băng báo, chỉ khi có)
┌ Quy cách ───────────────────────────────────────────────────────────────────────────┐
│ Sản phẩm │ Thành phẩm │ Giấy │ Khổ tờ in │ Màu và cách in │ Số lượng │ Hạn giao │ Con trên tờ │
└─────────────────────────────────────────────────────────────────────────────────────┘
┌ Vật liệu đầu vào (khung đang có) ─────────────────────────────────────────────────────┐
┌ Công đoạn            [Bảng | Sơ đồ] ───────────────────┐ ┌ Tờ in ────────────────────┐
│ bảng bước đang có                                      │ │ hình, Vào máy in, Giấy lấy │
│                                                        │ │ kho, Kẽm, Lượt chạy        │
└────────────────────────────────────────────────────────┘ └────────────────────────────┘
┌ Tên lệnh, Hàng gấp, Ghi chú kế hoạch │ Đơn, báo giá, phiếu tính giá, người phụ trách ─┐
```

### Đầu trang
- Một hàng, cùng lớp CSS `bi-dau` với bài ghép. Mã lệnh, trạng thái, chip Gấp. Không lặp tên hàng, tên khách ở đây.
- Nút còn thiếu hoạt động như bài ghép: bấm là nhảy tới chỗ thiếu đứng trước nhất và mở ngăn bước nếu mục đó thuộc một bước. Mục thiếu không gắn với ô nào thì hiện nguyên câu ngay dưới đầu trang.
- Nút ⋯ mở danh sách: Thuê gia công trọn gói, Xoá lệnh. Đang bị chặn thì mục vẫn hiện kèm lý do bằng chữ, không giấu trong chữ nổi khi rê chuột. Không có mục nào dùng được theo quyền thì không vẽ nút.
- Một nút Lưu thay đổi cho cả trang (tên, gấp, ghi chú, số lượng, công đoạn) và một nút Hoàn tác. Dùng `onNhap` sẵn có của `LsxRoutingTable`. Có thay đổi chưa lưu thì hiện Lưu thay đổi, lưu xong mới hiện Sẵn sàng.
- Rời trang, mở bài ghép, mở đơn, bấm Làm mới khi còn thay đổi chưa lưu: hỏi như bài ghép.
- Lưu dở giữa chừng: nói phần nào đã lưu, phần nào chưa và vì sao, như bài ghép.

### Tab Lệnh in
- **Quy cách**: một bảng một dòng, chỉ xem, cùng cột và cùng cách vẽ với Quy cách từng lệnh của bài. Ô Sản phẩm có tên hàng, tên khách và mã đơn bấm mở được. Giấy hiện đủ mọi giấy khi lệnh có nhiều giấy, thêm dòng Sóng khi có, định lượng nằm dưới tên giấy khi chỉ có một giấy. Màu dùng lại chấm màu của bài, đủ mặt A, mặt B và Pantone. Chưa khai khổ tờ in thì ghi "In thẳng khổ nguyên". Sách thêm số trang và số trang mỗi tay.
- **Lưu ý sản xuất** từ đơn giữ nguyên, đứng trên Quy cách.
- **Vật liệu đầu vào**: giữ cách chọn và cách lưu ngay như hiện nay, chỉ đổi thành một thẻ riêng. Đang sửa công đoạn chưa lưu thì khung này khoá, câu lý do hiện sẵn.
- **Công đoạn**: giữ mọi thao tác đang có (thêm, bỏ, kéo thứ tự, chọn khuôn, chọn bộ phận, làm sau, nhánh, ngăn chi tiết, lý do khi đổi cấu trúc, sơ đồ). Bỏ tiêu đề lặp "Chuỗi công đoạn", dải tên bước nằm trên bảng, nút lưu trong bảng. Tên bộ phận đưa xuống dưới tên công đoạn như bài ghép để bảng đủ chỗ cạnh cột phải.
- **Tờ in**: cột phải, đứng yên khi cuộn. Hình xếp con thu nhỏ, dưới là Vào máy in, Giấy lấy kho, Một tờ nguyên xả thành (chỉ khi khác 1), Kẽm, Lượt chạy máy, Số tờ mỗi sản phẩm (chỉ khi khác 1). Sách thì vẽ tay sách và ghi số tay mỗi cuốn. Không đủ khổ để vẽ thì chỉ hiện các số, không có số nào thì bỏ cả cột và bảng công đoạn chiếm hết bề ngang.
- **Cuối trang**: bên trái là ô Tên lệnh, công tắc Hàng gấp, Ghi chú kế hoạch. Bên phải là Đơn hàng, PO của khách, Báo giá, Phiếu tính giá, Kinh doanh, Người điều phối, ngày bàn giao. Mã nào mở được theo quyền thì bấm được.

### Tab Vật tư
Cùng hình với tab Vật tư của bài (`TabVatTu.tsx`): Vật tư, Mã, Khổ, Số lượng, Dùng ở bước. Chia nhóm Giấy, Vật tư khác, Khuôn. Món dùng ở nhiều bước thì ghi số từng bước. Bước cần khuôn mà chưa chọn hiện trong nhóm Khuôn, bấm mở ngăn bước đó. Bỏ dải tên bước và ô tổng số món. `LsxVatTuPanel` vẫn dùng ở Kế hoạch vật tư nên không xoá.

### Băng báo giữ lại
Danh mục đã đổi, Tiêu chí KCS đã đổi, đèn giữ hàng và tiến độ, khối Thuê gia công, đơn đã hủy, lỗi. Mọi băng cách thẻ trên và dưới 14 px, không dính nhau. Đèn "Chưa giữ hàng" đang dính vào thẻ đầu trang phải tách ra.

### Lệnh nằm trong bài ghép
- Đầu trang có nút Mở GB…, không có Sẵn sàng và Mở lại để sửa vì trạng thái đổi ở bài.
- Bước làm chung hiện mờ, ghi "Làm chung ở GB…", số lượng theo bài. Bước riêng vẫn sửa được như hiện nay.
- Khung Vật liệu đầu vào không có dòng Giấy in. Cột Tờ in hiện số của bài và ghi rõ tên bài.

### Lệnh thuê trọn gói, đơn đã hủy
- Trọn gói: không có cột Tờ in, chỉ giữ Giấy lấy kho nếu xưởng cấp giấy.
- Đơn đã hủy: không vẽ thẻ Công đoạn và Vật liệu đầu vào, còn lại chỉ xem.

## Chữ và kiểu
- Không viết hoa nhãn, không chữ đậm ngoài mã lệnh và số chính, không nối thông tin bằng dấu chấm giữa hay dấu phẩy, không nền hồng nhạt, không viền một cạnh.
- Dùng lại lớp `bi-*`. Lớp nào dùng chung cho hai trang thì để ở `bai-in.css`, không chép ra bản thứ hai.
- Mục tiêu ở 1440 × 900: thấy trọn Quy cách, Vật liệu đầu vào và ít nhất ba bước đầu của bảng công đoạn mà không cuộn, với lệnh không có băng báo.
- 375 px: không tràn ngang, bảng Quy cách thành khối dọc, Tờ in xuống dưới Công đoạn, nút chính vẫn bấm được.

## Cách tách tệp
`LsxDetailView.tsx` đang 1.925 dòng. Phần tải dữ liệu, lưu, băng báo ở lại; phần vẽ tách sang `frontend/src/pages/lenh-san-xuat/lenh/`: `DauLenhSx.tsx`, `QuyCachLenh.tsx`, `ToInLenh.tsx`, `CuoiLenh.tsx`, `VatTuLenh.tsx`. Hai trang dùng chung được phần nào thì dùng chung phần đó. Máy chủ không đổi, không thêm cột.

## Xong là khi
1. Mọi việc làm được ở trang cũ vẫn làm được ở trang mới. Người làm lập danh sách đối chiếu từng nút, từng ô trước khi viết và nộp lại trong báo cáo.
2. Có test cho: một nút lưu gửi đúng phần đã sửa, lưu dở giữa chừng, nhảy tới chỗ thiếu, lệnh trong bài, trọn gói, đơn đã hủy, sách, không có khổ tờ in, chỉ có quyền xem.
3. Bấm thử bằng chuột và bàn phím thật ở 1440 và 375 trên lệnh rời đang Nháp, lệnh trong GB26-0003, lệnh đã Sẵn sàng. Không ghi vào GB26-0002 và hai lệnh của nó.
4. Test nhắm tệp và kiểm kiểu sạch ở cả hai bản. Không đẩy lên remote.

Sách hướng dẫn Kế hoạch sản xuất sửa sau, theo lời chủ dự án; ghi mục này vào `docs/superpowers/plans/2026-12-24-loi-dan-cua-chu.md`.
