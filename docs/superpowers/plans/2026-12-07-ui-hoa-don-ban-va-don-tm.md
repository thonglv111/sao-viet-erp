# Giao diện Hóa đơn bán và ngăn đơn thương mại

> Người làm: phiên Sonnet, effort medium, sửa thẳng ở `D:\jobs\SVN`, nhánh `dev`. Người điều phối đã chốt các quyết định dưới đây, không hỏi lại chủ dự án. Chỗ plan không nói thì tự chọn cách hợp lý và ghi vào báo cáo.

Chủ dự án gửi 5 ảnh màn hình ngày 07/12/2026 và viết: "ui/ux lại đi, hình 2 nó là bảng nên phải cho kéo cột chứ. hình 3,4,5 ui/ux tệ quá."

Ảnh ở `C:\Users\WINDOW~1\AppData\Local\Temp\claude\32233e85029c788a\5867a373-0955-4c97-81f4-c3faf1f3db6a\images\1.png` đến `5.png`. Xem cả năm trước khi làm.

Việc chia hai phần:

- **Phần 1 (hình 1 và 2): sửa code luôn.**
- **Phần 2 (hình 3, 4, 5): chỉ dựng 3 phương án HTML rồi dừng.** Chủ dự án chọn xong mới code.

Đọc trước: `.agents/rules/ui.md`, `.agents/rules/testing.md`, `docs/UI_DESIGN.md`.

## Phần 1: sửa code

### Hình 1, khung đỏ trên: dải tiến độ của ngăn đơn

`frontend/src/pages/DonHangBanPage.tsx` (khối `dhb__path`) và `frontend/src/pages/don-hang-ban.css` dòng 785 trở đi.

Nguyên nhân: CSS chia cứng 5 cột và lề trục 10%, trong khi đơn thương mại có 3 chặng và đơn sản xuất có 4 (chặng Hóa đơn đã bỏ ngày 04/12). Đường xanh lại tô từ đầu tới chặng đang chạy, đi ngang qua cả chặng chưa xong.

Phải thành:

- Số cột bằng số chặng thật. Trục bắt đầu ở giữa chấm đầu và kết thúc ở giữa chấm cuối.
- Mỗi đoạn nối hai chấm tô xanh khi chặng bên trái đã xong, không thì xám. Trong ảnh, đoạn Chốt tới Thu tiền xanh, đoạn Thu tiền tới Xuất hàng xám.
- Đơn huỷ: cả trục xám như hiện nay.
- Đơn thương mại đã gửi hết sang kho mà kho chưa xuất: chữ phụ của chặng Xuất hàng là "chờ kho xuất", không phải "còn 0 chưa xuất".

Đơn sản xuất dùng chung dải này ở cả hai bản cài nên cũng phải đúng. Kiểm cả độ rộng 375px.

### Hình 1, khung đỏ dưới: Cách giao

`frontend/src/pages/thuong-mai/DonThuongMai.tsx` (`TheXuatHang`), `frontend/src/pages/giao-hang-hp/BangCachGiao.tsx`, chỗ gọi ở `DonHangBanPage.tsx` dòng 1100.

Hiện bảng Cách giao dính sát hai mép thẻ, nằm dưới chân thẻ, và lặp lại cột Lần xuất của bảng ngay trên.

Phải thành:

- **Đơn thương mại:** bỏ bảng Cách giao riêng. Cách giao là một cột của bảng Xuất hàng, mỗi lần xuất một ô: dòng chính là cách giao, dòng phụ là người giao và xe, hoặc đơn vị vận chuyển, mã vận đơn và tiền cước. Mỗi mẩu một thẻ nhỏ hay một dòng phụ, không nối bằng dấu chấm hay phẩy, không in gạch ngang cho mẩu không có. "Không cần giao" thì chỉ có dòng chính.
- **Đơn sản xuất** có bảng lần xuất riêng: nếu ghép được vào bảng đó theo `ma_lan_xuat` thì ghép như trên. Không ghép được chắc chắn thì giữ bảng riêng nhưng nằm trong thân thẻ, trên chân thẻ, lề bằng bảng trên. Nói rõ trong báo cáo đã chọn cách nào.
- Cột chỉ có khi bật `giao_hang_hp`. Bản Sao Việt Nhật giữ nguyên bảng cũ. Tiền cước vẫn do máy chủ quyết theo quyền Phiếu chi, không đổi.
- Chân thẻ Xuất hàng: còn lượt chờ kho thì ghi "Đã gửi kho hết, chờ kho xuất." Chỉ khi `xh.xong` mới ghi "Đã xuất hết hàng của đơn." Đơn vừa còn hàng chưa gửi vừa có lượt chờ kho thì giữ "Còn N chưa xuất."

### Hình 2: bảng "Đã giao chưa ghi" kéo được cột

`frontend/src/pages/ke-toan/hoa-don-ban/HangCho.tsx`.

- Dùng lưới chung của app có kéo rộng và ghim cột, nhớ độ rộng theo người dùng (`useCauHinhLuoi` và `CuonLuoi` trong `components/LuoiDs.tsx`; mẫu dùng: `pages/giao-hang/giao-hang/tabs/BangNhanVien.tsx`). Không tự viết cơ chế kéo mới.
- Cột Khách rộng nhất và không cắt chữ ở độ rộng ngăn mặc định với tên khách dài thường gặp. Số đơn, Số lượt giao, Nhận sớm nhất vừa đủ chữ. Cột nút hẹp.
- Làm y hệt cho `frontend/src/pages/ke-toan/hoa-don-mua/HangCho.tsx`, vì cùng một khuôn.
- Điện thoại vẫn thành thẻ như cũ.

### Kiểm phần 1

- Test frontend của các file đã sửa, `npx tsc --noEmit`.
- Đây là việc hiển thị, nhưng phải mở màn thật để nhìn: chạy SQLite trong scratchpad theo memory `bam-thu-tren-sqlite-khong-bat-docker`, cổng backend 8142, frontend 5196, cờ như Hà Phương (`PHAN_HE_TAT`, `PHAN_HE_BAT` mặc định trong `D:\jobs\HAPHUONG\docker-compose.yml`). Dữ liệu mẫu được ghi thẳng DB hay gọi API.
- Chụp: đơn thương mại chờ kho và đã xuất, có cách giao nội bộ, dịch vụ, không cần giao; đơn sản xuất 4 chặng; hàng chờ trước và sau khi kéo cột, tải lại trang vẫn giữ. Thêm một ảnh 375px cho dải tiến độ và cho hàng chờ. Đo cắt chữ bằng `scrollWidth > clientWidth`.
- Tài liệu: ảnh hoặc lời trong các cuốn `.tex` có tả dải tiến độ hay khối Cách giao thì ghi ra chỗ cần sửa. Phiên `sua-hoa-don-ban` đang sửa `docs/huong-dan-kinh-doanh/`, nên chưa động vào thư mục đó; cuốn khác thì sửa luôn.

## Phần 2: ba phương án cho hình 3, 4, 5

Một file `docs/mockups/ghi-hoa-don-ban-3-phuong-an.html`, có nút chuyển A, B, C và nút chuyển màn. **Không sửa code app ở phần này.**

### Công việc thật của người dùng

Kế toán ghi hóa đơn bán cho hàng khách đã nhận. Chọn khách, tích các lần giao đưa vào hóa đơn, kiểm số lượng và đơn giá, gõ ký hiệu, số, ngày hóa đơn, rồi ghi. Đa số là một khách, một đơn, một lần giao. Cuối tháng có ca gộp nhiều đơn, nhiều lần giao. Mở lại chứng từ là để xem còn nợ bao nhiêu, hoặc sửa sai (Sửa, Thay thế, Điều chỉnh, Hủy).

### Lỗi đang có

- **Hình 3 (chọn lượt):** cột ô tích rộng bằng cột dữ liệu. Nhãn "Khách hàng" lặp hai lần. Một lượt chiếm hai dòng, vì có dòng nhóm của đơn rồi mới tới dòng lượt, mã gần như lặp lại. Dòng nào tích cũng đóng khung đen dày.
- **Hình 4 (kiểm dòng):** tên hàng bị cắt trong khi cột thuế rộng thừa. Tràn mép phải. Không có cột thành tiền. Bảng "Phần theo đơn" lặp số đã có ở trên, vô ích khi chỉ một đơn. Câu dẫn dài. Ba nhãn cùng ghi "(để trống được)". Tổng tiền nằm ở chân, khó thấy.
- **Hình 5 (chi tiết):** nhãn sát trái, giá trị sát phải, mắt phải đi cả màn. Tên hàng bị cắt. Đã thu và còn nợ giấu trong tab hai. Tiền bằng chữ đứng tranh chỗ với tiêu đề.

### Ràng buộc chung cho cả ba phương án

- Giữ đủ khả năng hiện có. Đọc hết `NganGhi.tsx`, `NganChiTiet.tsx`, `HopSuaSai.tsx`, `dongGhi.ts`, `dongChungTu.ts` và spec `docs/superpowers/specs/2026-12-04-hoa-don-ban-mua-design.md`. Liệt kê các khả năng ra, đối chiếu từng phương án, không rơi cái nào: dòng khác, cảnh báo vượt, chứng từ không số, chứng từ liên quan, khung hủy, quyền ẩn nút.
- Không bịa tính năng máy chủ chưa có. Ví dụ chưa có: ghi trước khi giao, sửa VAT của dòng hàng, bỏ một mặt hàng lúc ghi.
- Mọi bảng kéo được cột, và kéo được thật trong mockup. Cột tên hàng được ưu tiên chỗ; chữ dài xuống dòng, không cắt.
- Nhãn và giá trị đứng gần nhau. Mỗi số nói một lần. Một đơn thì không hiện gì về "theo đơn". Khách và các số tiền chính (tổng thanh toán, đã thu, còn nợ) thấy ngay khi mở.
- Theo `.agents/rules/ui.md`: ngăn có đầu cố định, tab, mép trái kéo được; không nối bằng dấu chấm giữa hay phẩy; không đậm mã và tên; không viền một cạnh; không nền hồng; chữ tiếng Việt dễ hiểu. Dùng token từ `tokens.css` và phông thật của app.

### Ba phương án phải khác nhau về cách làm việc

Khác màu hay đổi chỗ khối không tính là phương án khác. Hướng gợi ý, được đổi nếu tham khảo cho thấy hướng tốt hơn:

- **A, một màn không chia bước:** chọn khách xong thì mọi lượt đã tích sẵn, hàng hiện ngay bên dưới gom theo lượt, ô hóa đơn và tổng tiền ở cột phải cố định.
- **B, hai cột:** trái là danh sách lượt để tích, phải là tờ hóa đơn dựng dần theo những gì đã tích.
- **C, tờ hóa đơn:** màn ghi và màn xem cùng hình một tờ hóa đơn giấy; chọn lượt nằm trong hộp "Thêm hàng đã giao".

Mỗi phương án vẽ đủ: ghi với một đơn một lượt; ghi với ba đơn năm lượt, có dòng khác và có cảnh báo; chi tiết chứng từ đã thu một phần; chi tiết chứng từ không số và có chứng từ điều chỉnh; bản 375px.

### Tham khảo thật

Trước khi vẽ, mở bằng trình duyệt ít nhất ba trang thật về màn lập hóa đơn từ hàng đã giao hoặc chi tiết hóa đơn, ví dụ Odoo, Stripe, QuickBooks, Xero, Shopify Polaris. Ghi link và học được gì ở cuối file HTML, mỗi trang một câu. Trang nào không mở được thì thay trang khác.

Đọc thêm mockup cũ được chủ dự án ưng: `docs/mockups/ngan-don-hang-ban-3-phuong-an.html`, `docs/mockups/ngan-cong-no-3-phuong-an.html`.

### Kiểm phần 2

Mở file, bấm hết các nút chuyển, chụp từng màn của từng phương án ở 1440px và 375px vào `docs/mockups/tham-khao-ghi-hoa-don-ban/`. Tự soi từng ảnh: không cắt chữ, không tràn ngang, không hai nút chính cạnh nhau, không chữ đậm thừa. Sửa xong mới báo. Cuối cùng ghi một câu đề xuất chọn phương án nào và vì sao.

## Không làm

- Không commit, không push, không `git add`, không `git stash`, không đụng `D:\jobs\HAPHUONG`.
- **Không bật Docker.** Không chạy `./init.ps1`, không chạy cả bộ pytest.
- Không đụng các file phiên `sua-hoa-don-ban` đang sửa: `backend/app/services/{delivery_service,order_service,stock_voucher_service}.py`, `backend/app/services/hoa_don_ban/`, `backend/app/services/thuong_mai/luot_xuat.py`, `docs/huong-dan-kinh-doanh/`. Không kill tiến trình của phiên đó (cổng 8141, 5195).
- Không quá 2 subagent.

## Báo cáo cuối

Câu đầu nêu kết quả. Sau đó: file đã sửa, test đã chạy, đường dẫn ảnh phần 1, đường dẫn file HTML và ảnh phần 2, phương án đề xuất. Cuối cùng là các tự quyết ngoài plan và chỗ tài liệu cần sửa. Còn mục chưa kiểm thì tự kiểm nốt trước khi báo xong. Dừng các tiến trình mình bật.
