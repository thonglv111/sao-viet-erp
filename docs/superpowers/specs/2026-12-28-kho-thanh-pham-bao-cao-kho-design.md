# Thiết kế lại Kho thành phẩm và Báo cáo kho

Ngày 28/12/2026. Trạng thái: chờ chủ dự án duyệt, chưa sửa code. Áp cho cả SVN và Hà Phương (tám tệp chính của phần này ở hai bản đang giống hệt nhau).

## Lời yêu cầu

"bạn thiết kế lại giúp tôi về cái logic kho thành phẩm và báo cáo kho cho hợp lý được không"

## Đang bất hợp lý ở đâu

Kiểm bằng cách đọc mã và mở màn trên máy dev ngày 28/12.

1. **Giá vốn thành phẩm phải gõ tay, trong khi đơn hàng đã có sẵn.** Hàng từ xưởng luôn vào kho với giá 0 đồng (`services/san_xuat/kho.py`, `"don_gia": 0`), rồi kế toán gõ từng lô ở tab Giá gốc thành phẩm. Dòng đơn hàng đã giữ giá vốn từ Tính giá (`order_lines.cost_snapshot`), ví dụ Hangtag của DH026 là 593,37 đ một cái, nhưng kho không đọc.

2. **Có hàng giá 0 đồng mà không ai được nhắc.** Tab Giá gốc và chốt chặn khóa sổ chỉ xét lô đi từ công đoạn sản xuất (`kho_gia_goc_repo._lo_goc_tu_kcs`). Trên dev, TP-00002 còn 4.000 hộp và TP-00003 còn 500 thùng nhập đường khác, giá 0: màn kho ghi thẳng "0 đ", tab Giá gốc không liệt kê, cũng không sửa được ở đó, và khóa sổ vẫn cho qua. Cả hai mã đều có giá vốn trên đơn hàng.

3. **Màn Kho thành phẩm là màn của giấy và vật tư.** Có Khổ, Định lượng, Mức tồn, "Chưa đặt mức", "Cần sản xuất", là những thứ hàng đặt riêng không dùng. Lại thiếu khách nào, đơn nào, còn phải giao bao nhiêu, dư bao nhiêu. Năm dòng "Hangtag ép kim xỏ dây" đứng liền nhau, của năm khách, nhìn không biết dòng nào của ai.

4. **Một lần xuất có hai giá vốn.** Phiếu xuất lấy giá đúng lô đã xuất, còn Nhập-Xuất-Tồn lấy bình quân cả kỳ. Cùng một mã có hai lô khác giá thì hai nơi ra hai số.

5. **Báo cáo gộp ba loại hàng rất khác nhau.** Tháng 12 đang là 1.071 dòng, giấy, vật tư và thành phẩm chung một bảng, chung bộ cột. Phần thành phẩm không có khách và đơn.

6. **Khóa sổ xong thì không xem được kỳ đang chạy.** Đã khóa một kỳ thì Nhập-Xuất-Tồn chỉ cho chọn trong các kỳ đã khóa (`KhoBaoCaoPage.tsx`, đoạn "bám theo KỲ ĐÃ KHÓA"). Khóa tháng 11 rồi thì không xem được tháng 12 cho tới khi khóa tiếp.

7. **Khóa sổ và Tính giá kỳ là hai nút ở hai tab**, làm xong nút này phải tự nhớ sang nút kia.

8. **Báo cáo đọc toàn bộ phiếu từ ngày đầu rồi mới lọc**, dữ liệu càng nhiều càng chậm, và không chia trang ở máy chủ.

## Bên ngoài làm thế nào

- MISA cho nhập kho thành phẩm theo giá thành kế hoạch trước, tính xong giá thành thì cập nhật lại giá nhập, rồi tính lại giá xuất ([đối chiếu giá thành và giá trị nhập kho](https://helpact.misa.vn/kb/bao-cao-doi-chieu-gia-thanh-va-gia-tri-nhap-kho/), [cập nhật giá nhập kho thành phẩm](https://helpact.misa.vn/kb/cap_nhat_gia_nhap_kho_thanh_pham/)).
- Với hàng làm theo đơn, MISA coi mục đích của giá thành là ra giá vốn của từng đơn ([giá thành theo đơn hàng](https://helpact.misa.vn/kb/tinhgiathanh_theodonhang_theott200/)).
- Thông tư 99/2025 vẫn cho cả hai cách, đích danh và bình quân ([tóm tắt](https://ketoanleanh.edu.vn/kinh-nghiem-ke-toan/nguyen-tac-ke-toan-hang-ton-kho-theo-thong-tu-99-2025-tt-btc.html)). Đây là bài tóm tắt, kế toán của công ty nên xác nhận trước khi đổi cách tính.

Chưa tìm được tài liệu tiếng Việt nào nói kỹ về quản hàng in dư, nên phần hàng dư dưới đây là đề xuất của tôi.

## Các cách đã cân nhắc

| Cách | Được | Mất |
| --- | --- | --- |
| A. Giá vốn tự lấy từ đơn, kế toán sửa khi cần (chọn) | Hàng vào kho là có giá ngay, dùng số đã có | Là giá dự tính, chưa phải chi phí thật |
| B. Tự cộng chi phí thật của từng lệnh: giấy xuất, khoán, gia công, khuôn | Đúng chi phí thật | Phải ghi đủ giấy xuất và sản lượng cho mọi lệnh. Dev có 793 lệnh, chỉ 3 lệnh có phiếu xuất gắn vào, nên giờ tính sẽ ra số thiếu |
| C. Giữ gõ tay, chỉ sửa màn hình | Ít việc | Vẫn phải gõ từng lô, vẫn sót |

Chọn A. Khi xưởng ghi đủ số thì làm B, lúc đó chỉ thay nguồn giá, màn không đổi.

## Logic mới

### 1. Giá vốn

- Hàng vào Kho thành phẩm tự nhận giá vốn từ đơn: tổng giá vốn các dòng của món chia cho số lượng món. Đây là giá vốn ở Tính giá, chưa cộng lợi nhuận, chiết khấu, kê giá, thuế.
- Hàng nhập đường khác thì tìm theo đúng mã thành phẩm, lấy đơn đã chốt gần nhất của mã đó. Không tìm theo tên.
- Mỗi lô ghi rõ giá từ đâu: "Theo tính giá" hoặc "Kế toán nhập". Kế toán sửa được, sửa rồi thì hệ thống không ghi đè.
- Không có giá thì ghi "Chưa có giá vốn", không ghi 0 đ. Gồm đơn nhập tay không qua Tính giá và đơn có cờ thiếu tiền giấy.
- Mọi lô thành phẩm chưa có giá vốn, nhập đường nào cũng vậy, đều được liệt kê và đều chặn khóa sổ.
- Khách trả hàng giữ giá vốn của lô đã xuất, như hiện nay.

### 2. Chờ giao và hàng dư

Tính theo từng mã thành phẩm, mà mỗi mã chỉ thuộc một khách:

- Còn phải giao = số đặt của các đơn đã chốt trừ số đã giao.
- Chờ giao = phần tồn nằm trong số còn phải giao.
- Dư = phần tồn vượt số còn phải giao.

Ví dụ đơn đặt 20.000, xưởng nhập 20.500, đã giao 12.000: tồn 8.500, chờ giao 8.000, dư 500. Khách đặt tái bản đúng mã đó thì phần dư tự thành hàng chờ giao của đơn mới. Không phải chuyển kho, không phải tạo phiếu.

### 3. Màn Kho thành phẩm

Bỏ Khổ, Định lượng, Mức tồn, Tình trạng, và dải lọc Cần sản xuất, Vượt tối đa, Chưa đặt mức. Thay bằng:

| Khách hàng | Mặt hàng | Đơn hàng | Tồn | Chờ giao | Dư | Hạn giao | Nhập từ | Giá trị |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cao Lợi Hưng | Hangtag ép kim xỏ dây | DH024 | 8.500 | 8.000 | 500 | 30/12/2026 | 12 ngày | 5.043.645 đ |

Số trong bảng là ví dụ. Lọc nhanh: Tất cả, Chờ giao, Hàng dư, Để quá 90 ngày. Mã hết tồn không hiện, trừ khi bật lọc. Cột Giá trị chỉ hiện với người có ô Xem giá thành, chặn ở máy chủ như hiện nay.

Bấm một dòng mở ngăn: các lô, phiếu nhập và phiếu giao của mã đó, nối tới đơn, lệnh, phiếu giao hàng. Tab Phiếu nhập và Phiếu xuất giữ nguyên. Màn của kho giấy và vật tư không đổi.

### 4. Giá xuất

Thành phẩm tính đích danh theo lô ở cả phiếu lẫn báo cáo, nên mọi nơi ra một số. Giấy và vật tư giữ bình quân cuối kỳ như hiện nay.

### 5. Báo cáo kho

Còn hai tab:

- **Nhập-Xuất-Tồn**, chọn một trong ba nhóm Giấy, Vật tư, Thành phẩm. Nhóm Thành phẩm có thêm Khách hàng, Đơn hàng và giá vốn sửa được ngay trên dòng, lọc nhanh "Chưa có giá vốn". Tab Giá gốc thành phẩm vì thế bỏ. Phần Chi tiết phiếu và Biểu đồ giữ nguyên.
- **Kỳ kế toán**, một nút Chốt kỳ: khóa sổ rồi tính giá luôn trong một lần, đúng thứ tự đang có. Vướng gì thì hiện danh sách ngay trong hộp và bấm được tới chỗ sửa. Mở kỳ thì bỏ số đã chốt, như hiện nay.

Ô kỳ chọn được mọi tháng. Tháng chưa chốt ghi "Tạm tính". Kỳ không phát sinh gì vẫn chốt được.

Lọc và chia trang làm ở máy chủ. Số đầu kỳ đọc từ kỳ đã chốt gần nhất, không cộng lại từ đầu.

## Không làm trong đợt này

- Tính chi phí thật của lệnh (cách B).
- Lãi gộp theo đơn, vì đó là báo cáo bán hàng, nên để riêng.
- Xuất kho xong có tự lên công nợ hay không: việc riêng, đang chờ chủ quyết, không ảnh hưởng thiết kế này.
- Gộp các mã thành phẩm trùng tên của cùng một khách. Wipro đang có sáu mã "Hộp mỹ phẩm ghép metalize UV" vì mỗi đơn không chọn tái bản thì sinh mã mới. Bảng mới xếp theo khách nên các mã này đứng cạnh nhau, nhưng tồn vẫn tách.

## Dữ liệu và chuyển đổi

- Thêm một cột nguồn giá vốn trên `stock_lots` (migration 0552 trở đi, ghi vào `docs/DB_SCHEMA.md`).
- Lô đang có giá đánh dấu "Kế toán nhập", giữ nguyên số. Lô giá 0 được điền theo đơn nếu có, trừ lô nằm trong kỳ đã khóa. Trên dev có ba lô như vậy và cả ba đều có giá vốn trên đơn.
- Không thêm ô quyền. Người xem báo cáo, xem giá, chốt kỳ vẫn theo các ô hiện có.
- Hà Phương: hàng thương mại không phải thành phẩm nên vẫn ở nhóm Vật tư. Luật không cho tồn âm giữ nguyên.

## Đạt khi

1. Nhập hàng từ xưởng của đơn có Tính giá: lô có giá vốn ngay, nguồn "Theo tính giá".
2. Lô nhập đường khác, giá 0: hiện "Chưa có giá vốn", có trong danh sách, chặn chốt kỳ.
3. Đơn 20.000, nhập 20.500, giao 12.000 ra tồn 8.500, chờ giao 8.000, dư 500. Đơn tái bản cùng mã làm phần dư giảm đúng số.
4. Hai lô cùng mã khác giá: giá vốn trên phiếu xuất bằng giá trị xuất trên báo cáo.
5. Đã chốt tháng 11 vẫn xem được tháng 12, ghi "Tạm tính".
6. Người không có ô Xem giá thành không nhận được số tiền nào trong dữ liệu trả về.
7. Bấm thử đủ luồng trên cả hai bản.

## Thứ tự làm

1. Giá vốn tự lấy từ đơn và bịt chỗ sót lô giá 0.
2. Màn Kho thành phẩm.
3. Báo cáo kho và Chốt kỳ.

Trước bước 2 và 3 dựng mockup trên giao diện thật để chủ duyệt.
