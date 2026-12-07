# Giao diện ghi Hóa đơn mua và ô chọn hàng của Báo giá thương mại

> Người làm: phiên Sonnet, effort medium, sửa thẳng ở `D:\jobs\SVN`, nhánh `dev`. Quyết định dưới đây đã chốt, không hỏi lại chủ dự án. Chỗ plan không nói thì tự chọn cách hợp lý và ghi vào báo cáo.

Chủ dự án gửi 6 ảnh ngày 07/12/2026, viết "ui/ux khó chịu quá". Ảnh: `C:\Users\WINDOW~1\AppData\Local\Temp\claude\32233e85029c788a\5867a373-0955-4c97-81f4-c3faf1f3db6a\images\7.png` đến `12.png`. Xem cả sáu trước khi làm.

Không dựng 3 phương án: chủ dự án đã chọn phương án A (một màn) cho Hóa đơn bán, Hóa đơn mua làm theo đúng khuôn đó.

Đọc trước: `.agents/rules/ui.md`, `docs/UI_DESIGN.md`, `frontend/src/pages/ke-toan/hoa-don-ban/NganGhi.tsx` cùng CSS của nó, và §5 của spec `docs/superpowers/specs/2026-12-04-hoa-don-ban-mua-design.md`.

## Việc 1. Báo giá thương mại: danh sách hàng bị nhốt trong thẻ (ảnh 7)

`frontend/src/pages/thuong-mai/BaoGiaThuongMai.tsx`, `ChonHang` trong `DonThuongMai.tsx`, `tao-don-thuong-mai.css` dòng 163.

Danh sách gợi ý thả tuyệt đối trong khung `overflow-x: auto` nên khung tự sinh cuộn dọc, chỉ thấy một dòng hàng. Luật mở khung đã có (`.bgtm .bg-dong-cuon`) nhưng cùng độ ưu tiên với `.rdx-quote .bg-dong-cuon` ở `bao-gia.css` dòng 1972. Nghi bản build nạp `bao-gia.css` sau nên luật kia thắng. Kiểm chứng trước khi sửa, trên bản build (`npm run build` rồi xem trước), đừng chỉ nhìn bản dev.

Phải thành: danh sách nổi trên mọi khung, không bị thẻ hay khung cuộn cắt ở bề rộng nào, sát đáy màn thì lật lên trên, cuộn trang thì bám theo ô. Làm ở `ChonHang` để Tạo đơn thương mại, sửa đơn và báo giá cùng được; app đã có ô chọn nào thả danh sách ra ngoài khung thì dùng lại cách đó. Bàn phím (mũi tên, Enter, Esc) và bấm chuột giữ nguyên. Bỏ các luật CSS vá tạm không còn cần.

## Việc 2. Ghi hóa đơn mua một màn (ảnh 8 đến 12)

`frontend/src/pages/ke-toan/hoa-don-mua/NganGhi.tsx`, `dongGhi.ts`, `hoa-don-mua.css`, `shared/hoa-don-chung.css`, test đi kèm.

### Lỗi đang có

- Ảnh 8: đơn vị hiện mã (`cai`, `doi`) thay vì tên. Các cột rộng bằng nhau nên ô tích chiếm một phần năm màn. Dòng nào tích cũng đóng khung đen dày.
- Ảnh 9: "Còn lại ..." và "Đợt 1" bị cắt. Cột cuối trống. Câu dẫn dài.
- Ảnh 10: chưa gõ gì đã báo Lệch đỏ âm cả tiền hóa đơn và hiện băng vàng.
- Ảnh 11: ba ô hóa đơn rộng quá khổ, ngày thì hẹp, nhãn "(để trống được)".
- Ảnh 12: chân ngăn chật nút, chip Lệch sai, phải cuộn mới thấy hết.

### Phải thành

**Một màn, không chia bước.** Chọn nhà cung cấp xong thì bảng hàng hiện ngay, mọi dòng tích sẵn, gom theo phiếu mua và đợt. Bỏ dải bước, nút "Tiếp" và "Quay lại chọn dòng".

**Bảng hàng** (lưới chung, kéo được cột và nhớ độ rộng, bảng nhiều phiếu vẫn là một bảng):

- Dòng đầu nhóm cho mỗi đợt: ô tích cả đợt, mã phiếu mua, đợt số mấy, ngày nhận. Bỏ tích thì hàng của đợt thu lại như bên Hóa đơn bán.
- Khác bên bán một điểm: ở đây vẫn phải bỏ được từng mặt hàng trong đợt, vì nhà cung cấp hay xuất hóa đơn một phần. Ô tích nằm ngay trong cột Nội dung, trước tên hàng, không thành cột riêng. Dòng bỏ tích chữ mờ, không có ô gõ, số đã sửa giữ lại để tích lại.
- Cột: Nội dung (rộng nhất, xuống dòng chứ không cắt), Số lượng, Đơn giá, VAT %, Thành tiền đã gồm thuế. Đơn vị hiện tên, đứng cạnh ô số lượng.
- Số còn lại và số đã ghi chỉ hiện khi có ích: dòng đã ghi một phần ở hóa đơn khác, hoặc số đang gõ khác số còn lại. Trường hợp thường không có chữ phụ nào dưới ô.
- Không khung đen quanh dòng tích. Không câu dẫn dài.
- Dòng dịch vụ: thêm, bỏ, diễn giải, số lượng, đơn giá, VAT, mục chi giữ đủ như hiện nay, trình bày như dòng khác bên Hóa đơn bán. Nhà cung cấp không còn dòng nào vẫn ghi được hóa đơn chỉ có dịch vụ.

**Cột phải** như bên bán, dính theo khi cuộn:

1. Thẻ tổng: Tiền trước thuế, Tiền thuế GTGT, Tổng thanh toán (số lớn).
2. Thẻ hóa đơn: Số hóa đơn (bắt buộc), Ngày hóa đơn (bắt buộc), Ký hiệu, Ghi chú. Ô rộng bằng nhau. Ô không bắt buộc không ghi chú thêm gì ở nhãn, dấu sao đã nói ô nào bắt buộc.
3. Thẻ "Số trên hóa đơn giấy", thay cả bảng đối chiếu: ba ô Tiền trước thuế, Tiền thuế GTGT, Tổng thanh toán. Chữ mờ trong ô là số máy cộng. Một câu dưới tiêu đề: "Chỉ gõ khi hóa đơn giấy ghi khác."
   - Ô để trống nghĩa là hóa đơn giấy đúng bằng số máy, lúc lưu gửi số đang mờ trong ô. Ô Tổng để trống thì lấy Tiền trước thuế cộng Tiền thuế đang có hiệu lực.
   - Gõ khác thì dưới ô đó hiện chênh lệch, ví dụ "Cao hơn 1.600". Gõ khác mới có chip Lệch, đứng cạnh tiêu đề thẻ. Không băng vàng. Lệch vẫn lưu được.
   - Phân biệt ô trống với gõ số 0.
   - Sửa hóa đơn cũ: ba số đã lưu bằng số máy thì để ô trống, khác thì điền.

**Chân ngăn:** bên trái để trống (điện thoại thì hiện Tổng thanh toán như bên bán), bên phải Đóng và "Ghi hóa đơn mua". Lỗi máy chủ hiện nguyên câu ở chỗ bên Hóa đơn bán đang hiện.

**Giữ nguyên:** mở từ hàng chờ, mở để sửa (dòng của hóa đơn tích sẵn, dòng còn lại của nhà cung cấp hiện nhưng không tích), khoá nhà cung cấp khi sửa, không gõ quá số còn lại, hỏi trước khi đóng chỉ khi đã tự sửa gì, con trỏ nhảy tới ô sai đầu tiên, quyền. Không đổi API hay schema. Đơn giá vẫn khoá theo phiếu mua.

**Ô chọn nhà cung cấp** trình bày như ô chọn khách của Hóa đơn bán.

### Tên đơn vị

Dùng `tenDonVi` và `useNapTenDonVi` (`frontend/src/pages/tenDonVi.ts`). Soát cả ngăn chi tiết, hàng chờ của Hóa đơn mua và Hóa đơn bán, cùng các câu lỗi máy chủ của Hóa đơn mua: chỗ nào in mã đơn vị thì đổi thành tên. Ngoài việc đó không sửa gì ngăn chi tiết.

Phần dùng chung được với Hóa đơn bán thì đưa vào `shared/`, đừng chép. Hóa đơn bán phải y như cũ.

## Kiểm

- Test frontend của các file sửa (viết lại `NganGhi.test.tsx` theo màn mới; có test cho ô trống, ô số 0, ô gõ khác, sửa hóa đơn lệch và không lệch), `npx tsc --noEmit`. Backend chỉ chạy test liên quan nếu có sửa câu lỗi.
- Bấm thử thật bằng chuột và bàn phím trên SQLite trong scratchpad theo memory `bam-thu-tren-sqlite-khong-bat-docker`, cổng 8143 và 5197, cờ như Hà Phương:
  1. Báo giá thương mại mới: mở danh sách hàng, gõ tìm, chọn bằng mũi tên và chuột, thêm ba dòng. Làm lại ở Tạo đơn thương mại. Thử cả bản build.
  2. Ghi hóa đơn mua từ hàng chờ, hai phiếu ba đợt: bỏ một đợt, bỏ một mặt hàng, sửa số lượng, thêm dòng dịch vụ, để trống ba ô, ghi. Vào danh sách thấy không Lệch.
  3. Ghi phần còn lại, gõ tổng khác máy: thấy chip Lệch, vẫn ghi được, danh sách đánh dấu Lệch.
  4. Sửa hóa đơn vừa ghi, lưu lại.
- Chụp vào `docs/mockups/tham-khao-ghi-hoa-don-mua/` ở 1440px, 1920px và 375px: báo giá lúc mở danh sách; ghi hóa đơn mua ca một đợt, ca nhiều phiếu, ca lệch, ca sửa. Đo cắt chữ bằng `scrollWidth > clientWidth`. Tự soi từng ảnh theo `.agents/rules/ui.md` trước khi báo.

## Tài liệu

Tìm trong mọi `.tex` của SVN chỗ tả màn ghi hóa đơn mua hoặc ô chọn hàng báo giá thương mại (`docs/huong-dan-cau-hinh/cau-hinh-he-thong.tex` quanh dòng 1274 đến 1300), sửa lời và ảnh nếu lệch, biên dịch lại. Với `D:\jobs\HAPHUONG\docs\huong-dan-ha-phuong` chỉ đọc và ghi ra chỗ cần sửa.

## Không làm

- Không commit, không push, không `git add`, không `git stash`, không sửa gì trong `D:\jobs\HAPHUONG`.
- Không đụng `frontend/src/pages/don-hang-ban.css`, `frontend/src/pages/giao-hang/tien-do-don/TienDoDon.tsx`, `.claude/launch.json`: đang có thay đổi chờ commit.
- Không bật Docker, không `./init.ps1`, không cả bộ pytest, không quá 2 subagent.

## Báo cáo cuối

Câu đầu nêu kết quả. Sau đó: file đã sửa, test đã chạy, các bước đã bấm và thấy gì, đường dẫn ảnh, tự quyết ngoài plan, chỗ tài liệu Hà Phương cần sửa. Còn mục chưa kiểm thì kiểm nốt trước khi báo. Tắt các tiến trình mình bật.
