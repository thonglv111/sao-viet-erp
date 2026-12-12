# Quy đổi đơn vị khi mua hàng: thiết kế

Ngày 12/12/2026. Chủ dự án đã chốt luồng và bảo làm.

## Vì sao

Vật tư mua theo đơn vị này, dùng theo đơn vị khác. Tỷ lệ chỉ biết lúc mua: thùng keo lần này 15 kg, lần sau 20 kg. Cách làm theo MISA: trên chứng từ gõ theo đơn vị mua, dòng nhỏ bên dưới hiện số theo đơn vị chính, kho luôn đếm theo đơn vị chính.

Ba ví dụ chủ dự án đã xem và gật:

| | Gõ lúc mua | Máy hiện | Kho ghi |
|---|---|---|---|
| Giấy C150, 650 × 860 mm, 150 gsm | 1.000 kg, giá đ/kg | = 11.926 tờ | tờ |
| Sóng, 520 × 1015 mm | 2.100 tờ, 4.820 đ/m² | = 1.108,38 m², thành tiền 5.342.392 đ | tờ |
| Keo AN-235 (danh mục chỉ khai kg) | 10 thùng, 1 thùng = 15 kg, 600.000 đ/thùng | = 150 kg | kg |

## Luật

**1. Đơn vị thêm.** Dùng đúng ô "Đơn vị thêm" đang có ở Vật tư khác, không tạo ô mới. Danh mục chỉ lưu chữ "thùng", không lưu số 15.

- Lập đơn mua, ở ô ĐVT có mục "Thêm đơn vị…", chọn từ bảng Đơn vị & quy đổi, không gõ tay. Lưu đơn xong thì Đơn vị thêm của vật tư đó tự có đơn vị mới, ghi nhật ký danh mục. Lưu đơn hỏng thì danh mục không đổi.
- Vật tư khác mua hay nhập theo đơn vị thêm thì KHO LUÔN GHI THEO ĐVT CHÍNH. Luật này thay quyết định 10/10/2026 (mỗi đơn vị thêm một nhóm tồn riêng) cho đường nhập kho của vật tư khác. Lô cũ đang đếm theo đơn vị thêm giữ nguyên và xuất được như cũ.
- Giấy, sóng, thành phẩm, hàng thương mại giữ y như hiện nay.

**2. Tỷ lệ trên dòng mua.** Dòng vật tư khác chọn đơn vị thêm (không tự đổi được về ĐVT chính) thì hiện "1 thùng = [ ] kg", dưới là "= 150 kg".

- Để trống được, thủ kho gõ lúc nhập.
- Gợi ý tỷ lệ của lần mua gần nhất cùng vật tư, cùng đơn vị bằng chữ mờ, không tự điền.
- Dòng đến từ yêu cầu theo kg, đổi sang thùng và đã gõ tỷ lệ mà ô Số lượng còn trống: điền sẵn số thùng = làm tròn lên (số đề nghị ÷ tỷ lệ), sửa được.
- Đổi sang đơn vị khác nhóm (kg → thùng): giữ số đề nghị gốc ở dòng xám "Đề nghị 150 kg", xoá ô Số lượng. Gõ tỷ lệ xong mới điền số lượng; người lập đã tự gõ số thì tỷ lệ không đè. Đổi về kg trả lại 150.
- Đơn giá đi theo đơn vị: khi người lập CHƯA tự sửa ô Đơn giá, đơn giá = giá theo ĐVT chính × tỷ lệ (40.000 đ/kg × 15 = 600.000 đ/thùng); chưa có tỷ lệ thì để trống ô giá; xoá tỷ lệ thì trống lại; đổi về ĐVT chính trả giá gốc. Người lập đã tự gõ giá thì máy không đè nữa.
- Ô ĐVT chỉ liệt kê: ĐVT chính, đơn vị thêm đã khai của vật tư, đơn vị đổi được về ĐVT chính (g, tấn…), và mục "Thêm đơn vị…" mở ô gõ tìm trong bảng Đơn vị & quy đổi. Không liệt kê cả bảng.

**3. Giấy mua theo kg** đủ khổ hai cạnh và có định lượng: hiện "= 11.926 tờ" dưới ô Số lượng. Thiếu dữ kiện thì không hiện. Chỉ để xem.

**4. Sóng mua theo tờ, giá theo m².** Dòng sóng đếm tờ có ô nhỏ cạnh Đơn giá chọn `đ/m²` hoặc `đ/tờ`; dòng mới mặc định theo đơn vị trong bảng giá nhà cung cấp, chưa có giá thì `đ/m²`. Chọn `đ/m²` phải có khổ hai cạnh.

- Nhà cung cấp báo giá sóng theo m² mà dòng đang đếm tờ: giữ tờ và số lượng, chỉ đổi cách tính giá sang `đ/m²` (hiện nay máy đổi dòng sang m² và xoá số lượng).
- Tiền = số tờ × rộng × dài × giá m², chỉ làm tròn MỘT lần ở tiền hàng của dòng, không làm tròn đơn giá tờ. Áp cho mọi nơi tính tiền của dòng mua: đơn mua, đợt giao, công nợ, hoá đơn mua, danh sách, báo cáo.
- Đơn mua cũ giữ nguyên số tiền.

**5. Nhập kho.** Dòng phiếu nhập có đơn vị khác đơn vị kho (giấy kg ra tờ, sóng m² ra tờ, vật tư khác theo đơn vị thêm) hiện thêm ô "Số nhập kho", điền sẵn số máy tính, thủ kho sửa được. Không có số điền sẵn (đơn vị thêm chưa có tỷ lệ) thì bắt buộc gõ. Dòng đã cùng đơn vị với kho: không có ô này.

- Tiền không đổi khi sửa số nhập kho: giá vốn một đơn vị kho = tiền dòng ÷ số nhập kho.
- Lô nhớ đơn vị mua và tỷ lệ thật của nó (10 thùng, cân 148 kg thì 14,8 kg mỗi thùng).

**6. Kế hoạch vật tư.** Hàng đang đặt mua quy về đơn vị kho sẽ nhận rồi mới trừ nhu cầu: đặt 1.000 kg giấy khổ hai cạnh bù được 11.926 tờ cùng mã cùng khổ; sóng m² bù tờ; 10 thùng đã có tỷ lệ bù 150 kg. Chưa có tỷ lệ thì chưa bù. Dòng mua sinh từ ô nhu cầu nào (nguồn lệnh) thì vẫn bù ô đó như hiện nay, không tính hai lần.

**7. Xem tồn.** Màn Tồn kho đã có ô đổi ĐVT. Thêm đơn vị thêm của vật tư: 146 kg, lô 15 kg mỗi thùng hiện `9,73` và dòng nhỏ "9 thùng và 11 kg lẻ". Nhiều lô khác tỷ lệ thì mỗi lô chia theo tỷ lệ của nó rồi cộng, dòng lẻ không hiện. Lô không có tỷ lệ thì theo lô mới nhất có tỷ lệ cùng mặt hàng; không lô nào có thì không cho chọn đơn vị đó. Chỉ là cách xem.

**8. Xuất.** Tổ xin, phiếu xuất, đếm kho, điều chuyển đều theo đơn vị kho. Ô chọn ĐVT ở những chỗ đó chỉ hiện đơn vị thêm khi kho còn lô đếm theo nó; bước lệnh đang khai lượng theo đơn vị thêm (cây nhũ, cm²) giữ nguyên. Điều chuyển kho thì lô đích giữ đơn vị mua và tỷ lệ của lô nguồn.

**9. Bản in đơn mua.** Đơn có dòng sóng in thêm cột Khổ (cm), Dài (cm), Giá/m², Giá/tờ. Đơn không có sóng in như cũ.

## Không làm

Không đổi bước duyệt, đợt giao, hoá đơn. Không quy đổi lại lô và đơn cũ. Không tự đổi ĐVT chính của vật tư đang khai thùng (chủ dự án tự sửa ở danh mục). Không cho âm kho thay đổi gì.

## Người làm tự quyết

Vị trí chính xác của ô nhỏ, câu báo lỗi, tên hàm nội bộ, miễn theo khuôn giao diện sẵn có.
