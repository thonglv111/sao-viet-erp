# Quy trình duyệt tự cấu hình, Hộp thư, bỏ màn Đơn mua hàng của Kế toán

Trạng thái: chủ dự án cho làm 24/12/2026, bám sát qt-mold. Kế hoạch: `docs/superpowers/plans/2026-12-24-quy-trinh-duyet.md`. Làm cho cả Sao Việt Nhật và In Hà Phương.

## Chủ dự án yêu cầu

1. Phiếu giao hàng chỉ cần một mẫu, không dựng ba phương án.
2. Có module quy trình duyệt, thôi viết cứng ai duyệt trong code.
3. Có một chỗ gom việc chờ duyệt và nhận thông báo.
4. Có quy trình duyệt rồi thì bỏ màn Đơn mua hàng ở Kế toán. Luồng của Báo giá và Đơn mua hàng cấu hình sau.
5. Nghỉ phép, tăng ca, tạm ứng và các đơn nhân sự khác cũng phải đi qua quy trình duyệt, không để sau.
6. Làm xong hết thì kiểm và sửa lại ma trận phân quyền một lần nữa.
7. Làm đủ cả bốn màn chủ dự án gửi ảnh 24/12: Công việc › Duyệt, Công việc › Việc của tôi, Hộp thư, ngăn chứng từ có tab Quy trình. Tab Chứng từ
   và tab Bình luận trong ngăn chứng từ thì bỏ, chủ dự án nói không cần.
8. Bám sát qt-mold. Chỗ nào khác thì phải nằm trong mục "Chỗ khác qt-mold" dưới đây.

Tham khảo: erp-qt-mold (GitHub `main`, `server/approval`, `server/process`, `docs/design/approval.md`, `inbox-redo.md`) và
trang đang chạy: Cài đặt > Quy trình duyệt, Hộp thư, Công việc.

## Hiện trạng bên mình

| Loại | Ai duyệt đang nằm ở đâu |
| --- | --- |
| Báo giá | ô quyền `bao_gia:approve_exception`. Sao Việt Nhật duyệt mọi báo giá in ấn, Hà Phương chỉ duyệt báo giá đặc thù (`phan_he.bao_gia_phai_duyet`). Mốc 1 tỷ nằm trong `exception_gate.py` |
| Đơn mua hàng | ô quyền `ke_toan:approve`, bấm ở màn Kế toán > Đơn mua hàng. Hà Phương tắt bằng phân hệ `duyet_don_mua` |
| Nghỉ phép, Xin hủy nghỉ phép | `nghi_phep:approve` |
| Tăng ca, Xin hủy tăng ca | `tang_ca:approve` |
| Đi muộn, về sớm | `cham_cong:approve_late_early` |
| Yêu cầu chỉnh công | `cham_cong:approve` |
| Máy chấm công | `cham_cong:approve_devices` |
| Tạm ứng, lương đợt 1 | `luong:approve` |
| Cập nhật hồ sơ | `nhan_su:approve` |

Mười một loại, chín ô quyền, bảy màn duyệt khác nhau. Loại nào cũng một cấp, ai có ô quyền bấm trước là xong. Muốn thêm cấp thì
phải sửa code.
Chuông thông báo đã có (`chuong_thong_bao.py`), nhưng chỉ liệt kê tin, không duyệt được từ đó.

## Ba phần sẽ làm

### 1. Quy trình duyệt (nhóm quản trị)

Đúng module của qt-mold (`docs/design/luong-duyet-dag.md`, `client/pages/settings/process/`), ba tab:

- **Luồng duyệt**: bảng các loại chứng từ, gom theo phân hệ, cột Duyệt (Cần duyệt, Không cần duyệt), Ai duyệt, Kiểm tra. Bấm một loại
  thì mở trang riêng có ba tab con: **Luồng duyệt** (sơ đồ), **Trạng thái** (sơ đồ trạng thái của loại, chỉ đọc), **Nhật ký** (các bản
  đã lưu, ai bật tắt, so hai bản).
- **Ủy quyền**: giao việc duyệt của một người cho người khác trong một khoảng thời gian; "Thay hẳn một người" ở mọi luồng.
- **Lượt chạy**: mọi chứng từ đang và đã đi qua duyệt, lọc Đang chờ, Kẹt, Đã xong; mở một lượt thì thấy sơ đồ và đã qua ai.

Trang sơ đồ: ba loại ô là Bước duyệt, Điều kiện (theo mốc của một trường, hoặc tự đặt điều kiện), Song song. Dấu cộng trên đường để chèn.
Thẻ bước có ba dòng: tên, ai duyệt, "Từ chối → về đâu". Bấm ô thì phần cấu hình mở bên phải. Có công tắc Cần duyệt, số lỗi, nút "Thử với
chứng từ" kèm giả sử từ chối, hoàn tác, thanh lưu nói đã sửa mấy chỗ. Lưu là ra bản mới, chứng từ đã gửi đi tiếp luồng cũ.

Bước duyệt: nhiều nguồn người duyệt cộng lại; cách quyết là một người, tất cả, lần lượt, hoặc đủ số; không tìm được ai thì bỏ qua bước
hoặc không cho gửi; từ chối về người lập, bước trước, một bước chọn sẵn, để người từ chối chọn, hoặc kết thúc; gửi lại thì duyệt từ đầu hay
tiếp từ bước đó; hạn, nhắc trước hạn, quá hạn thì làm gì; cho thêm người, cho chuyển người khác hay không.

**Đặt điều kiện để rẽ nhánh** (ảnh `qt-02b`, `qt-04`; mã `flow/panel.tsx`, `condition-rows.tsx`, `components/condition-sentences.tsx`), làm đủ như qt-mold. Bấm ô Điều kiện thì bảng bên phải có hai tab:

- Tab Nhánh, cách **chia theo mốc**: chọn trường (số, tiền, ngày), mỗi nhánh một thẻ tự ghi "Dưới 200.000.000", "Từ 50.000.000 đến dưới 200.000.000", "Từ 200.000.000 trở lên"; sửa mốc ngay trong thẻ, thêm mốc, bỏ mốc.
- Tab Nhánh, cách **tự đặt điều kiện**: mỗi nhánh có tên (để trống thì tự viết theo điều kiện) và nhiều điều kiện, đủ cả mới vào nhánh. Mỗi điều kiện là một câu: trường, phép so, giá trị. Xét từ trái sang phải, vào nhánh
  đầu tiên khớp; nhánh cuối luôn là "Còn lại". Đổi thứ tự, thêm, xóa nhánh.
- Phép so theo loại trường. Số, tiền, ngày: lớn hơn, từ, nhỏ hơn, đến, trong khoảng, bằng, khác, để trống, có giá trị. Có hoặc không: một công tắc. Danh sách: là, khác, là một trong, để trống, có giá trị. Phòng: thêm
  "thuộc phòng" gồm cả phòng con. Ô giá trị đi theo loại: ô tiền có tách nghìn và đọc bằng chữ, ô ngày, chọn người, chọn phòng, chọn từ danh mục có tìm.
- Mỗi nhánh có công tắc bật tắt và "Đi hết nhánh thì": đi tiếp luồng, duyệt xong luôn, hoặc không cho gửi duyệt kèm lời báo cho người lập.
- Tab Khác: trường để trống thì vào nhánh nào; chuyển qua lại giữa chia theo mốc và tự đặt điều kiện mà không mất nhánh.
- Bấm tên nhánh trên sơ đồ thì mở đúng thẻ nhánh đó. Nhánh lồng trong nhánh được. Soát lỗi: mốc không tăng dần, nhánh không bao giờ tới, hai nhánh giống hệt, nhánh trống không ai duyệt.

Tên trường và số tiền luôn hiện bằng tiếng Việt có tách nghìn (bản qt-mold đang chạy lộ "grandTotal" và "200000000", không chép chỗ này).

Trường dùng để rẽ nhánh do code khai cho từng loại, người cấu hình chọn trong danh sách. Loại nào cũng có người lập và phòng người lập; đơn nhân sự có thêm người đứng tên:

- Báo giá: khách hàng, giá trị trước VAT, lãi trên giá vốn, chiết khấu, bán dưới giá vốn, ngoài mức cho phép của khách, phòng người lập.
- Đơn mua hàng: nhà cung cấp, tổng tiền, cọc, loại mua, vượt hạn mức nợ nhà cung cấp, phòng người lập.
- Nghỉ phép: số ngày, loại nghỉ, có lương hay không, phòng. Xin hủy: đơn đang nghỉ dở hay chưa tới ngày.
- Tăng ca: số giờ, loại ngày (thường, chủ nhật, lễ), phòng. Đi muộn: số phút, có trừ phép không, phòng.
- Tạm ứng: số tiền, loại (tạm ứng, lương đợt 1), phòng. Chỉnh công: vào hay ra, phòng.
- Cập nhật hồ sơ: có đổi số tài khoản ngân hàng không, có đổi số người phụ thuộc không.

### 2. Hộp thư và Công việc (đầu thanh bên, ai cũng có)

**Hộp thư** (`docs/design/inbox-redo.md`, `client/extensions/nocobase-inbox/`): một danh sách cho việc duyệt và thông báo, bốn tab Tất cả,
Cần duyệt, Chưa đọc, Đã xử lý, gom theo ngày. Bên phải là nội dung: tiêu đề, số tiền, hạn, dải "đã qua ai", bảng dòng hàng, các dữ kiện cần
để quyết. Dưới đáy là ô ý kiến, Mở chứng từ, Thêm (hỏi ý kiến, thêm người duyệt sau tôi, thêm cùng tôi, chuyển cho người khác), Trả lại,
Duyệt, "Duyệt và sang việc kế tiếp". Duyệt chờ 5 giây có Hoàn tác, trả lại thì gửi ngay và bắt ghi lý do. Dưới 1024px nội dung mở bằng ngăn.

**Công việc** (`client/pages/work/`, ảnh `chu-01`, `chu-04`): một chỗ cho mọi việc của một người, ba loại tab.

*Việc của tôi*: việc phòng trước chuyển sang và đã giao cho tôi, việc gần hạn đứng trên. Hai chế độ Đang mở (kèm số), Đã xong. Nút Lọc: tìm theo
hàng, khách, số chứng từ; loại việc; chỉ việc trễ hạn. Cột: Việc (tên việc, tên khách hoặc nhà cung cấp), Hàng (tên hàng, số lượng, "Đã giao 300, còn
700"), Theo chứng từ, Người giao, Hạn (Hôm nay, Trễ 2 ngày), Làm (một nút: Lập phiếu giao, Lập lệnh, Nhận hàng, Lập hóa đơn, Làm tiếp khi đang có
bản nháp). Menu dòng: Mở chi tiết, Mở chứng từ gốc, Trả lại việc kèm lý do. Hết việc thì hiện "Bạn đã làm hết việc."

*Duyệt*: ba chế độ Chờ tôi duyệt (kèm số), Tôi đã gửi, Đã xong. Cột ở Chờ tôi duyệt: ô tick, Chứng từ (biểu tượng theo loại, tên loại và đối tác, mã bấm được),
Tổng tiền, Người gửi, Đi qua ai (ảnh từng người, viền xanh là đã duyệt, viền cam là đang chờ, kèm "bạn là cuối" hoặc "sau bạn còn ..."), Đã chờ (2 giờ;
quá hạn thì đỏ), Quyết định (Mở, Duyệt), menu dòng (Trả lại, Hỏi ý kiến hoặc chuyển người duyệt, Ủy quyền). Tôi đã gửi: Đang chờ ai, Gửi lúc, Trạng thái, Rút lại.
Tick nhiều dòng để duyệt một lượt, hộp xác nhận nói số chứng từ và tổng tiền. Duyệt chờ 5 giây có Hoàn tác. Loại không có tiền thì để trống ô Tổng tiền, cả
trang không có thì ẩn cột. Tạm ứng giữ luật được cả hoặc không phiếu nào; các loại khác thì phiếu vướng ở lại, báo rõ vì sao.

*Việc phòng ...*: mỗi hàng việc mà tôi là người chia hoặc người được nhận có một tab. Cột có thêm Người làm: bấm là chọn người, ai ít việc đứng trên, có
"Tôi tự làm" và "Chia theo từng món". Tick nhiều việc để giao một lượt. Hàng "ai rảnh thì nhận" thì có nút Nhận việc.

Bấm một việc thì mở ngăn: việc này từ đâu tới, ai duyệt, ai giao, đang ở ai, xong thì việc gì về tiếp; bảng món hàng; nút Lập chứng từ, Trả lại việc,
Giao cho, Chia từng món. Vào màn lập từ một việc thì đầu phiếu có dải nói việc đó và nút Trả lại việc, dữ liệu điền sẵn. Điện thoại: mỗi việc một thẻ.

Chuông giữ nguyên chỗ, bấm tin duyệt thì mở đúng việc đó trong Hộp thư. Việc mới tới ngay bằng SSE. Số trên Hộp thư là tin chưa đọc và việc chờ duyệt; số trên
Công việc là việc của tôi, việc chờ duyệt và việc trong hàng chưa ai nhận.

#### Phân việc: chứng từ xong khâu này thì thành việc của khâu sau

Theo `server/assignment/`. Mỗi khâu khai một lần trong code: chứng từ nguồn, chứng từ phải lập, đo còn bao nhiêu. Đo bằng đúng hàm hàng chờ đang chạy, không
viết công thức thứ hai. Còn lại bằng 0 thì việc tự xong; hủy chứng từ hay trả hàng thì việc mở lại.

| Khâu | Từ | Việc | Đo còn lại bằng |
| --- | --- | --- | --- |
| Kinh doanh | Báo giá khách đồng ý | Lập đơn hàng bán | báo giá chưa lên đơn |
| Kỹ thuật | Đơn hàng bán đã chốt | Lập lệnh sản xuất | dòng đơn chưa có lệnh, hoặc lệnh chưa Sẵn sàng |
| Giao hàng | Đơn hàng bán, kho có thành phẩm | Lập phiếu giao hàng | số còn phải giao của từng dòng (gói G) |
| Kế toán | Phiếu giao hàng khách đã nhận | Lập hóa đơn bán | `hoa_don_ban/hang_cho.py` |
| Thu mua | Yêu cầu mua hàng | Đặt mua | món chưa vào đơn mua |
| Nhận hàng | Đơn mua hàng đã duyệt | Nhận hàng | số chưa nhận của từng dòng |
| Kế toán | Đợt nhận hàng | Ghi hóa đơn mua | `hoa_don_mua/hang_cho.py` |
| Kho | Yêu cầu nhập xuất | Lập phiếu kho | yêu cầu chưa lập phiếu |
| Kế toán | Cọc và hóa đơn khách chưa trả hết | Lập phiếu thu | `ban_hang_cho_thu_chi.py` |
| Kế toán | Đơn mua còn phải trả | Lập phiếu chi | `purchase_service.hang_cho_chi` |

- **Ai nhận** khai ở màn Vai trò và quyền, trong từng vai: vai này nhận việc của chứng từ nào, theo một trong ba cách như qt-mold: Trưởng phòng chia, Ai rảnh thì
  nhận, Luôn giao một người. Chưa khai thì khâu đó không sinh việc, các màn chạy như hôm nay. Hạn làm khai ở tab con Phân việc của loại chứng từ nguồn trong
  Quy trình duyệt.
- **Quyền không đổi**: nhận việc không cho thêm quyền lập chứng từ. Người giữ việc mà thiếu quyền thì ô Làm ghi "Bạn chưa có quyền lập chứng từ này".
- **Lập lệnh sản xuất đã có nút Giao** ở màn Lệnh sản xuất. Người được giao đọc và ghi vào đúng chỗ đang có (người phụ trách của lệnh, lệnh trong bài ghép thì của cả bài), không tạo người giữ việc thứ hai.
- **Vì sao khâu lập lệnh không đo "dòng chưa có lệnh"** (đổi 25/12/2026): chốt đơn đủ cọc thì phần mềm tự sinh lệnh Nháp cho mọi dòng, việc đo kiểu đó mở ra là tự đóng ngay và Kế hoạch không bao giờ thấy. Khâu xong khi lệnh đã Sẵn sàng: đó là hết phần của người lập lệnh, còn đẩy xuống xưởng là phần của người xếp lịch (ô Duyệt của Xếp lịch, tab Chờ đẩy). Người xong là người bấm Sẵn sàng; Mở lại để sửa thì việc mở lại đúng người. Gia công trọn gói đi thẳng tới Đã phát hành, không qua Sẵn sàng, việc xong ở lúc đó.
- **Tổ sản xuất vẫn dùng Việc của tổ**, không đưa việc xưởng vào đây.
- Chứng từ đang dở lúc bật một khâu được tạo việc ngay lần lưu đó, để không bỏ sót.
- Quá hạn thì nhắc người giữ việc, quá thêm một hạn nữa thì báo người chia. Người giữ việc nghỉ việc hoặc đổi phòng thì việc quay về hàng chờ chia.

#### Tab Quy trình trong ngăn chứng từ, và "gửi đi sẽ qua ai"

Ảnh `chu-02`; `server/process/path.ts`, `client/components/approval/road-*.tsx`. Có ở ngăn chi tiết của mọi loại có duyệt.

- Trên: các ô nằm ngang nối bằng mũi tên: Người lập (Gửi 17:36), ô rẽ nhánh nói trường nào và giá trị thật ("Xét tổng cộng, 244.200.000 đ"), tên nhánh ghi trên mũi tên
  ("Từ 200 triệu"), nhánh không đi vẽ nét đứt bên dưới và nói ở đó ai duyệt, từng bước duyệt với người, giờ, trạng thái, ô cuối "Duyệt xong thì" ai làm gì. Đã qua viền
  xanh, đang chờ viền cam. Dưới 672px thì xếp dọc.
- Dưới: bảng Lúc, Ai, Làm gì, Nội dung, Lần gửi. Gửi lại nhiều lần thì thấy từng lần, lần sau nói người lập đã sửa trường nào, dòng nào.
- Bị trả lại: dải đỏ trên đầu chứng từ nói ai trả, vì sao, dòng nào cần sửa (người trả tick dòng). Gửi lại có ô nhắn người duyệt.
- Trước khi gửi: dải trên phiếu nháp cho thấy sẽ đi qua ai theo số liệu đang nhập, đổi số liệu thì đổi theo; thiếu người duyệt thì nói thiếu ở bước nào. Dùng đúng
  hàm của nút Gửi duyệt, không tính lần hai.
- Đầu ngăn: mã, tên loại, chip trạng thái ("Chờ bạn duyệt"), rồi Thêm, Trả lại, Duyệt, menu, In, Đóng. Nút duyệt chỉ hiện cho người giữ việc.
- Số tiền người xem không có quyền thì máy chủ không trả, kể cả mốc và tên nhánh.

### 3. Bỏ Kế toán > Đơn mua hàng

| Việc đang làm ở màn cũ | Chuyển tới |
| --- | --- |
| Duyệt, từ chối | Hộp thư, hoặc ngay trong đơn ở Mua hàng |
| Xem đơn từ Phiếu chi, Công nợ phải trả | mở ngăn đơn mua chỉ xem ngay tại màn đó |
| Lập phiếu chi | đã ở Phiếu chi > Mua hàng chờ chi, không đổi |
| Xem toàn bộ đơn mua | màn Mua hàng, người cần thì bật ô Xem |
| Nhắc đợt giao quá hạn | màn Mua hàng |

Dòng quyền Đơn mua hàng của Kế toán gỡ khỏi ma trận. Các cổng đang dựa vào `ke_toan` phải đổi từng chỗ: `deps.py` (578, 579, 629),
`routers/purchases.py`, `don_vi_do.py`, `files.py`, `purchase_service.py`, `thong_bao_man.py`, `AppShell.tsx`. Người đang xem được đơn mua từ
Phiếu chi và Công nợ không được mất quyền xem đó. Đường hủy đơn (`/purchase-requests/{id}/cancel`) đang đòi `ke_toan:approve`
cho đơn đã gửi; đổi thành: đang chờ duyệt thì người lập rút lại, đã duyệt thì đi ô riêng Hủy đơn ở Mua hàng.

### 4. Đơn nhân sự

qt-mold không có phân hệ nhân sự, nên phần này theo luật đang chạy bên mình. Những điểm bộ máy phải đỡ được:

| Loại | Điểm riêng phải giữ |
| --- | --- |
| Nghỉ phép | Duyệt mới trừ quỹ phép. Chặn duyệt khi ngày đó đã chấm công, ngoài biên chế, hoặc kỳ công đã chốt |
| Xin hủy nghỉ phép, tăng ca | Là loại riêng: đơn gốc vẫn hiệu lực tới khi đồng ý. Hai nút ghi "Đồng ý hủy" và "Giữ nguyên đơn". Nghỉ dở thì đồng ý là rút ngắn |
| Tăng ca | Tổ trưởng lập hộ thì duyệt luôn. Người lập được sửa phiếu khi còn chờ |
| Đi muộn, về sớm | Như Tăng ca, duyệt xong là miễn phạt và có thể trừ phép |
| Chỉnh công | Người duyệt phải nhập giờ, sang hôm sau hay không, lỗi do ai. Duyệt xong sinh lượt chấm bù |
| Máy chấm công | Duyệt máy mới thì tự thu hồi máy cũ. Thu hồi máy đang dùng không phải duyệt, để lại màn Chấm công |
| Tạm ứng, lương đợt 1 | Lập cả xưởng một lượt thì mở và duyệt cả lô trong một giao dịch, không chạy từng phiếu. Kỳ lương đã khóa thì chặn. Duyệt xong mới sang chờ chi |
| Cập nhật hồ sơ | Hiện người duyệt thiếu ô Sửa lương thì máy lặng lẽ bỏ phần số tài khoản mà vẫn báo đã duyệt (`employee_service.decide_update_request`). Đổi thành chặn và nói rõ thiếu ô nào |

Từ đó bộ máy có thêm bốn thứ so với bản nháp đầu:

- **Kiểm trước khi duyệt.** Mỗi loại khai một hàm kiểm, chạy lúc gửi và chạy lại ở từng lần bấm Duyệt. Vướng thì việc vẫn chờ, câu báo
  nói rõ vướng gì. Từ chối thì không bị chặn, trừ tạm ứng của kỳ đã khóa như hiện nay.
- **Ô người duyệt phải nhập.** Loại nào cần thì khai, như Chỉnh công. Luồng nhiều bước thì người sau thấy và sửa được số người trước nhập.
- **Lập hộ.** Người lập hộ đang có tên ở bước đầu thì bước đó coi như đã duyệt. Còn bước sau thì vẫn chờ, không vượt cấp.
- **Từ chối là kết thúc hay trả về sửa** do từng loại quy định. Đơn nhân sự là kết thúc, người lao động gửi đơn mới. Đơn mua hàng là trả về.

## Luật chạy

- Gửi duyệt: xét điều kiện, chụp lại đường đi. Không bước nào áp dụng thì sang Đã duyệt ngay.
- Người duyệt chụp lại lúc gửi như qt-mold. Khóa tài khoản hoặc nghỉ việc thì việc đang chờ chuyển cho người được ủy quyền, không có thì
  trưởng phòng. Đổi người lâu dài thì dùng "Thay hẳn một người", việc đang chờ chuyển theo.
- Bước không tìm được người: bỏ qua bước, hoặc không cho gửi. Luồng nhân sự ban đầu luôn có thêm vai phạm vi Tất cả nên không rơi vào đây.
- Đang duyệt thì khóa nội dung. Người lập rút lại được khi chưa ai quyết. Tăng ca và Đi muộn vẫn sửa được lúc chờ: sửa là rút và gửi lại
  trong một thao tác, xét lại điều kiện từ đầu.
- Đơn mua hàng bị trả lại thì sửa rồi gửi lại, duyệt từ đầu, người duyệt thấy những chỗ đã đổi so với lần trước. Báo giá giữ cách hiện
  nay: Bị từ chối, bấm Tạo phiên bản mới.
- Báo giá vẫn bắt ghi ý kiến khi duyệt, như đã chốt. Thành một ô bật tắt trên bước.
- Một người đã duyệt ở bước trước thì bước sau tự qua.
- Bước đặt "Một người duyệt là đủ": ai quyết trước thì theo người đó, một người từ chối hay trả lại là bước đó dừng, như nút Từ chối
  đang chạy. qt-mold chỉ dừng khi mọi người trong bước đều từ chối. Đủ số người thì giữ cách tính của qt-mold.
- Hai người cùng bấm: khóa dòng chứng từ rồi khóa dòng lượt duyệt, đọc lại trạng thái dưới khóa. Người sau nhận câu "Nguyễn Văn A đã
  quyết việc này".
- Người đang hoặc đã giữ việc xem được chứng từ đó kể cả ngoài phạm vi thường ngày, gồm tổng tiền. Giá vốn vẫn theo ô xem giá vốn.
- Tin báo chỉ có tên loại, mã, người gửi. Không có số tiền, lý do nghỉ hay số tài khoản.
- Ủy quyền khi nghỉ: từ ngày tới ngày, giao cho ai, một bậc. Quản trị chuyển được việc đang kẹt sang người khác. Vai đang có tên trong
  luồng thì không xóa được.
- **Tự duyệt.** qt-mold cấm hẳn. Bên mình đang có hai luật: đơn mua thì được tự duyệt (chốt 20/09/2026); đơn nhân sự thì vai phạm vi
  phòng không được, vai phạm vi Tất cả được (chốt 07/09/2026). Thành ô "Cho duyệt chứng từ của chính mình" trên từng nguồn người duyệt, mặc định tắt như qt-mold, luồng ban đầu bật đúng chỗ đang có.
  Với đơn nhân sự, "tự" tính theo người đứng tên đơn.

## Ngày đưa lên không đổi gì

Migration dựng luồng ban đầu đúng bằng hiện trạng, để chủ dự án cấu hình sau mà không ai bị kẹt:

- Sao Việt Nhật, Báo giá in ấn: một bước, người duyệt là các vai đang có ô Duyệt báo giá đặc thù. Vai có phạm vi phòng thì chỉ duyệt
  báo giá phòng mình.
- Sao Việt Nhật, Đơn mua hàng: một bước, các vai đang có `ke_toan:approve`.
- Hà Phương, Báo giá: rẽ nhánh theo các điều kiện đặc thù hiện có, còn lại không cần duyệt. Báo giá thương mại không cần duyệt.
- Hà Phương, Đơn mua hàng: không cần duyệt.
- Đơn nhân sự: mỗi loại một bước, người duyệt là "Trưởng đơn vị của người đứng tên đơn" (năm tổ đều đã khai trưởng) cộng các vai phạm vi
  Tất cả đang có ô duyệt. Ai đang duyệt theo phạm vi phòng mà không phải trưởng đơn vị thì thêm nguồn vai trò của họ, chọn "chỉ người quản lý
  phòng của đơn". Xin hủy dùng chung người với đơn gốc. Sau đó đổi ở màn Quy trình duyệt, không cần sửa code.
- Hà Phương tắt Lương và Chấm công nên chỉ còn Cập nhật hồ sơ; loại của phân hệ tắt không hiện trong danh sách.
- Chứng từ đang chờ duyệt lúc nâng cấp được mở sẵn một lượt duyệt.
- Hai chỗ lệch hiện trạng, đã chấp nhận: người có ô duyệt phạm vi phòng mà chưa được xếp phòng nào trước đây tự duyệt được đơn mua
  của mình, nay không; người duyệt báo giá phạm vi "của tôi" trước đây duyệt được báo giá thấy qua nhóm dùng chung, nay không.

Sau đó gỡ công tắc `duyet_don_mua` và `bao_gia_phai_duyet()`; mốc 1 tỷ thành con số trong luồng.

## Kỹ thuật

- Bảng mới: `duyet_luong` (loại, bật tắt, bản đang dùng), `duyet_luong_ban` (sơ đồ JSON, không sửa sau khi lưu), `duyet_luot` (chứng từ,
  vòng, ảnh chụp, trạng thái), `duyet_viec` (người, bước, kết quả, ý kiến, hạn), `duyet_uy_quyen`.
- `services/duyet/`: mỗi loại chứng từ khai một mục gồm trường rẽ nhánh, cách đọc tóm tắt, việc làm khi duyệt xong, trả lại, rút lại.
  Bộ máy không biết gì về báo giá hay đơn mua.
- Đổi trạng thái chứng từ và đóng việc duyệt phải cùng một giao dịch. Hiện `purchase_service.approve`, `quotation_service.record_approval`
  và các hàm `_decide` của nhân sự tự commit bên trong, phải tách.
- Mỗi loại một cửa: mọi đường duyệt cũ (duyệt lẻ, duyệt nhiều, lập hộ, xin hủy) gọi vào bộ máy, không còn đường nào tự đổi trạng thái.
  Có test quét để không sót.
- Các cột người duyệt, giờ duyệt, ghi chú trên bảng đơn vẫn ghi ở lần duyệt cuối, vì bảng công, lương, báo cáo đang đọc.
- Thông báo đi qua `thong_bao_man.bao` với `nguoi_nhan` đích danh, không dựng đường mới.
- Tin báo ghi cùng giao dịch và chỉ đẩy sau khi commit; lượt quét mỗi phút nhắc hạn, xử lý quá hạn và gửi lại tin sót.

## Ma trận phân quyền

Ai được duyệt nằm ở luồng, nên các ô "Duyệt" phải gỡ khỏi ma trận, nếu không sẽ có hai chỗ cùng nói một việc. Nhưng nhiều ô đang kiêm
việc khác, gỡ thẳng là mất luôn các việc đó:

| Ô hiện nay | Sau khi đổi |
| --- | --- |
| Báo giá: Duyệt báo giá | gỡ |
| Đơn mua hàng (Kế toán): cả dòng | gỡ. Mua hàng có ô mới "Hủy đơn đã duyệt", dùng lại cột `can_cancel` đang bỏ trống |
| Nghỉ phép: Duyệt đơn nghỉ phép | đổi tên "Quản lý đơn nghỉ": lịch nghỉ, hủy đơn đã duyệt của người khác |
| Tăng ca: Duyệt phiếu tăng ca | đổi tên "Quản lý tăng ca": lập hộ, danh sách thợ, hủy phiếu đã duyệt |
| Chấm công: Duyệt phiếu đi muộn | đổi tên "Quản lý phiếu đi muộn, về sớm": xem trong phạm vi, khai hộ |
| Chấm công: Duyệt yêu cầu chỉnh công | đổi tên "Xem yêu cầu chỉnh công" |
| Chấm công: Duyệt máy chấm công | đổi tên "Quản lý máy chấm công": xem, thu hồi |
| Lương: Duyệt tạm ứng | đổi tên "Quản lý tạm ứng": mở tab, lập thay, hủy |
| Hồ sơ nhân sự: Duyệt yêu cầu cập nhật | gỡ, danh sách đi theo ô Xem |
| Đơn hàng bán: Sửa, hủy đơn đã chốt; Xếp lịch: Phát hành lịch | giữ nguyên, không phải duyệt |
| mới | dòng "Quy trình duyệt" (Xem, Sửa). Có ô Sửa là đổi được người duyệt của cả công ty nên chỉ cấp cho quản trị |

Hộp thư không cần quyền, mỗi người chỉ thấy việc của mình. Trên trang của mỗi vai thêm một khối chỉ đọc "Vai này đang duyệt", liệt kê loại
chứng từ và bước, bấm là sang luồng.

Lần kiểm cuối, sau khi mọi phần đã xong, ở cả hai repo:

1. Đối chiếu từng ô máy chủ gác với ô bày trên ma trận: không ô nào thừa, không ô nào gác mà không cấp được.
2. Chụp trước và sau: với từng vai, danh sách việc làm được phải bằng nhau, khác chỗ nào thì giải thích được chỗ đó.
3. Đăng nhập thử từng vai chính: thợ, tổ trưởng, HCNS, sale, trưởng phòng kinh doanh, thu mua, kế toán, giám đốc.
4. Rà tiền: người duyệt không vì được giao việc mà thấy giá vốn hay lương ngoài đơn đó.

## Thứ tự làm

1. Bộ máy duyệt, màn Quy trình duyệt, Hộp thư, Công việc › Duyệt, tab Quy trình trong ngăn chứng từ; nối Báo giá và Đơn mua hàng.
2. Nối đơn nhân sự: Nghỉ phép, Tăng ca và hai loại xin hủy trước; rồi Đi muộn, Chỉnh công, Máy chấm công; rồi Tạm ứng, Cập nhật hồ sơ.
3. Bỏ màn Đơn mua hàng của Kế toán.
4. Phân việc: Việc của tôi, Việc phòng, khai vai nào nhận việc gì.
5. Phiếu giao hàng, khai sẵn là một loại chứng từ, ban đầu Không cần duyệt.
6. Kiểm và sửa lại ma trận phân quyền theo mục trên, gồm cả phần nhận việc mới trong từng vai.

Tài liệu sửa cùng lượt với từng phần: Kinh doanh, Nhân sự và lương, Cấu hình, và bộ riêng của Hà Phương.

## Chỗ khác qt-mold

| qt-mold | Bên mình | Vì sao |
| --- | --- | --- |
| Nguồn "phó đơn vị" | không có | phòng ban bên mình không khai phó |
| Nguồn "vai trò" lấy mọi người giữ vai | thêm lựa chọn "chỉ người quản lý phòng của đơn" | là một ô chọn trong bước duyệt, không viết cứng. Sáu vai "Tổ trưởng SX" cùng tên, thiếu ô này thì phải rẽ một nhánh cho mỗi tổ |
| Người lập không bao giờ tự duyệt | có ô bật cho từng nguồn, mặc định tắt | hai luật chủ dự án đã chốt 07/09 và 20/09/2026 |
| Phòng để tìm người duyệt là phòng của chứng từ | đơn nhân sự lấy phòng của người đứng tên | có lập hộ |
| Người duyệt chỉ duyệt hoặc trả lại | loại nào cần thì khai thêm ô phải nhập | Chỉnh công |
| Khâu của xưởng (thẻ công việc, nhập thành phẩm) nằm trong Việc của tôi | xưởng giữ màn Việc của tổ | đã có màn riêng, đưa vào thì một việc ở hai nơi |
| Có thêm việc phiếu kho, phiếu thu, phiếu chi | qt-mold không có ba khâu này | bên mình đang có hàng chờ sẵn, chưa khai người nhận thì không sinh việc |
| Tab Chứng từ, tab Bình luận trong ngăn | không làm | chủ dự án bỏ 24/12 |
| Việc nhắn riêng do người tự giao | không làm | bản qt-mold đang chạy cũng tắt (`fullEntry`) |
| Hỏi AI, tả luồng bằng lời | không làm | bản chạy của qt-mold cũng chỉ hiện khi đã cài dịch vụ AI |
| Tham số của quy trình, việc tự làm | không làm | gắn với bộ máy chứng từ riêng của qt-mold |
| Gửi email, thông báo đẩy của trình duyệt | dùng chuông, SSE và thông báo app đang có | đã có đường gửi |
| Chữ đậm, màu xanh dương | chữ thường, màu của mình | quy ước giao diện đã chốt |

Viết lại bằng Python và React của mình, không chép bộ máy: qt-mold chạy trên NocoBase, không ghép vào FastAPI được. Riêng phần tính
trên sơ đồ (`packages/approval-graph`) là TypeScript thuần nên dùng lại được ở giao diện; máy chủ viết lại bằng Python và chạy chung một bộ
ca thử để hai bên ra cùng kết quả.

## Đối chiếu luật của bộ máy với qt-mold

Theo `.agents/rules/approval.md` của qt-mold, ba mục "How it plugs in", "Flow as a branching diagram", "Notices and the sweep". Soát 24/12/2026
cho phần máy chủ. Đường dẫn hàm tính từ `backend/app/services/duyet/`, test ở `backend/tests/duyet/`. "Gói D, E, F" là các gói nối loại
chứng từ thật: bộ máy đã có chỗ, loại thật phải viết.

### Cách cắm vào

| Luật qt-mold | Bên mình | Ở đâu, ghi chú |
| --- | --- | --- |
| Gửi duyệt chuẩn bị ảnh chụp trước giao dịch, mở lượt trong giao dịch | khác | `may._gui` làm cả hai trong một giao dịch, khóa chứng từ trước khi đọc nên ảnh chụp không lệch |
| Rút lại chỉ người gửi, và khi chưa ai quyết | có | `may.rut_lai`; `test_may::test_rut_khi_chua_ai_quyet`, `test_khong_rut_duoc_khi_da_co_nguoi_quyet` |
| Rút lại và Huỷ lúc đang duyệt thì kết thúc lượt | có | `may.rut_lai`, `may.dong_luot`; `test_dong_luot_khi_chung_tu_bi_huy`. Gói D, E, F gọi `dong_luot` ở đường hủy |
| Chỉ bộ máy được gọi duyệt, trả lại, từ chối | có | `LoaiDuyet.khi_*`. Gói D, E, F gỡ mọi đường đổi trạng thái cũ và có test quét |
| Không có luồng, hoặc mọi bước bị bỏ qua, thì gửi là duyệt ngay | có | `may._gui`, `may._tien`; `test_khong_co_luong_thi_duyet_ngay`, `test_bo_qua_het_thi_duyet_ngay` |
| Nút ghi "Xác nhận" khi không luồng nào đang bật có bước | có | `may.nhan_gui`; `test_nhan_nut_gui_theo_luong_dang_bat`. Gói D, E, F trả chữ này kèm chứng từ |
| Khóa dòng chứng từ rồi khóa lượt, mọi nơi cùng thứ tự | có | `may._khoa`, `rut_lai`, `dong_luot`; chạy trên SQLite nên chưa thử hai người bấm cùng lúc trên Postgres |
| Không chỗ nào khác được ghi lượt, việc, danh sách người duyệt | có | chỉ `may` ghi `duyet_luot`, `duyet_viec` |
| Người đang hoặc đã giữ việc xem được chứng từ | có ở `/api/duyet` | `chung.xem_duoc`, `DuyetRepository.lien_quan_trong`; `test_api::test_chi_thay_luot_cua_chung_tu_minh_xem_duoc`. Đường đọc chứng từ của từng loại: gói D, E, F nối |
| Điều kiện và nguồn "trường" đọc chứng từ lúc gửi, kèm phòng, chủ, người lập, số chứng từ | có | `dang_ky.TRUONG_CHUNG`, `gia_tri_du`; `test_loai_nao_cung_co_truong_chung`. Tên trường: `phong_id`, `nguoi_dung_ten`, `nguoi_lap`, `so_chung_tu` |
| Trường người chỉ làm nguồn khi khai `ref: user` | có | `so_do.chuan_hoa_nguon`; ca thử chung `ca_so_do.json` |
| Tin báo gọi tên loại theo khóa dịch hai phía | khác | bên mình một ngôn ngữ, lấy thẳng `LoaiDuyet.ten` |

### Sơ đồ rẽ nhánh

| Luật qt-mold | Bên mình | Ở đâu, ghi chú |
| --- | --- | --- |
| Một loại một luồng; ô bắt đầu, bước, điều kiện, song song, gộp, kết thúc; khớp trước thắng, nhánh cuối "Còn lại"; không vòng | có | `so_do.chuan_hoa`, `kiem_so_do`; `test_so_do`, `test_bang::test_khoa_duy_nhat` |
| Luồng dạng cũ (schema 1) vẫn đọc và chạy, có migration chuyển | khác | bên mình không có luồng cũ để chuyển |
| Phần tính thuần dùng chung, mã lỗi R1 đến R15 kèm ô và nhánh | có | `so_do.py` và `frontend/src/lib/so-do-duyet`, chung `ca_so_do.json`. Xếp hình chỉ ở giao diện |
| Gửi thì chụp các bước (ô, sau bước nào, trả về đâu) và đường đã đi; lượt không đọc lại sơ đồ | có | `may._lap_duong`, `may._gui`; `test_luot_giu_gia_tri_luc_gui_loi_nhan_va_lan_tra_lai` |
| Bước không có ai: bỏ qua, hoặc không cho gửi | có | `may._lap_duong`; `test_khong_tim_duoc_ai_thi_bo_qua_buoc`, `..._thi_khong_cho_gui` |
| Nhiều bước chờ cùng lúc, bước mở khi mọi bước trước xong, bước cuối kết thúc lượt, mở đúng một lần | có | `may._tien`, `so_do.san_sang`; `test_song_song_hai_nhanh_xong_moi_mo_buoc_sau_mot_lan` |
| Người đã duyệt chỉ được tự qua ở bước sau trên cùng đường | có | `may._da_duyet_truoc`; `test_nhanh_ben_khong_tinh_la_buoc_truoc` |
| Từ chối: kết thúc, người lập, bước trước, bước chọn sẵn, người từ chối chọn; làm lại đích và mọi bước sau, đóng việc đang mở | có | `may._buoc_tu_choi`; sáu ca `test_tu_choi_*` |
| Gửi lại "duyệt tiếp": giữ bản luồng cũ, giữ bước đã qua; bước đã trả không còn trên đường thì làm lại hết | có | `may.lap_ke_hoach`, `_lap_duong` (`restartReason`); `test_gui_lai_duyet_tiep_tu_buoc_da_tra` |
| API đọc và lưu luồng, `FLOW_CONFLICT`, `FLOW_INVALID` kèm ô và nhánh | có, khác hình trả | `cau_hinh.py`, `routers/duyet.py`; lỗi nằm ở `detail.issues`, không có cờ `legacy` |
| Lưu kèm `Idempotency-Key` | khác | `expectedVersion` đã chặn lưu chồng và lưu hai lần |
| Thử với một phiếu: đường, người duyệt, người được ủy quyền, chỗ bị chặn, từ chối thì về đâu | có | `cau_hinh.thu`; `test_api::test_thu_voi_mot_phieu` |
| Người giữ từng vai, tóm tắt luồng, bốn mẫu gợi ý, người duyệt bị khóa | có | `cau_hinh.nguoi_giu_vai`, `danh_sach_loai`, `goi_y`, `/admin/lockedApprovers` |
| Tiến trình kèm ô, bước trước và các bước đang chờ; danh sách đã gửi kèm bước đang chờ | có | `luot_chay.py`; `test_api::test_tien_trinh_va_rut_lai` |
| Lượt chạy, thay hẳn một người | có | `luot_chay.py`; `test_api::test_luot_chay`, `test_thay_nguoi_duyet` |

### Tin báo và lượt quét

| Luật qt-mold | Bên mình | Ở đâu, ghi chú |
| --- | --- | --- |
| Mỗi người mỗi sự kiện một tin, chống trùng bằng khóa của tin | khác | mỗi sự kiện chỉ xảy ra một lần dưới khóa (`da_nhac_luc`, mốc bắt đầu ủy quyền), không có khóa chống trùng riêng |
| Tin ghi vào hộp chờ trong giao dịch, một việc nền gửi sau, gửi sót thì quét gửi lại | khác | `thong_bao.ghi` ghi thẳng dòng chuông trong giao dịch, SSE đẩy sau commit (`test_thong_bao`); không có gì để gửi lại |
| Tin chỉ có loại, mã, người gửi và việc cần làm, không có giá trị trường | có | `thong_bao.ma_tin`, `tin`; `services/chuong_thong_bao.py` |
| Gửi trong app, thông báo đẩy trình duyệt, email; đẩy chỉ tới thiết bị đã bật | khác | chuông và SSE, không email, không đẩy trình duyệt |
| Bỏ tin giao việc khi việc không còn của người nhận | khác | dòng chuông đã ghi thì ở lại, bấm vào mở Hộp thư là thấy việc không còn chờ |
| Lượt quét mỗi phút, mỗi loại 500 dòng: nhắc hạn, quá hạn (không làm gì, chuyển lên trưởng, duyệt, từ chối), ủy quyền tới ngày | có | `duyet_quet.py`, `may.quet`; `test_nhac_han_mot_lan`, `test_qua_han`, `test_quet_chuyen_viec_cu_khi_uy_quyen_bat_dau` |
| Quét thêm người bị khóa tài khoản | khác (thêm) | theo luật bên mình: `may._thay_nguoi_bi_khoa`; `test_khoa_tai_khoan_*` |

Không dòng máy chủ nào còn "chưa có". Phần còn lại chờ gói D, E, F: `doc_dong`, `khoa_nhieu`, `doc_nhieu`, `xem_duoc_nhieu`, `lap_duoc`,
`cot_tien_dong`, `trang_thai` của từng loại, gọi `dong_luot` khi hủy, `nhan_gui` cho nút, và quyền đọc chứng từ cho người duyệt.
