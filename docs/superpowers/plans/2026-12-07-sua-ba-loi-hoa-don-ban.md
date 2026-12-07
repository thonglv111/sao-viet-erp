# Sửa ba lỗi Hóa đơn bán làm sai công nợ

> Người làm: phiên Sonnet, effort medium, sửa thẳng ở `D:\jobs\SVN`, nhánh `dev`. Người điều phối đã chốt các quyết định dưới đây, không hỏi lại chủ dự án. Chỗ plan không nói thì tự chọn cách hợp lý và ghi vào báo cáo.

**Mục tiêu:** hàng đã tới tay khách thì luôn thành công nợ, và thành đúng số lượng khách nhận. Áp cho đơn sản xuất và đơn thương mại, cả bản Sao Việt Nhật lẫn bản In Hà Phương.

Cả hai bản cài đều tắt phân hệ `giao_hang` trên production. Khi đó đơn sản xuất xuất hàng bằng chuyến giao ẩn: kho ghi sổ phiếu xuất xong thì chuyến tự thành `thanh_cong` (`delivery_service.sau_ghi_so_xuat`). Đơn thương mại (chỉ Hà Phương) dùng lượt xuất `LuotXuatThuongMai`.

Ba lỗi đã tái hiện trên SQLite ngày 07/12/2026, ở commit `84cbe3bc`.

## Lỗi 1: huỷ được đơn đã giao hàng, khoản đó mất khỏi công nợ

`OrderService.cancel` (`backend/app/services/order_service.py`) chỉ chặn khi đơn còn hóa đơn hiệu lực hoặc còn yêu cầu giao đang chạy. Đơn đã giao mà chưa ghi hóa đơn vẫn huỷ được, rồi rụng khỏi hàng chờ của Hóa đơn bán vì hàng chờ chỉ đọc đơn đã chốt.

Quyết định, áp cho đơn ở trạng thái đã chốt:

- Khách đã nhận hàng (số đã giao của bất kỳ dòng nào lớn hơn 0) thì chặn huỷ, kể cả mới giao một phần. Đơn sản xuất đọc `DeliveryRepository.da_giao_theo_dong`, đơn thương mại đọc `ThuongMaiRepository.da_xuat_theo_dong`. Câu báo: "Đơn đã giao hàng cho khách nên không huỷ được. Khách trả hàng thì ghi hóa đơn rồi lập hóa đơn điều chỉnh."
- Đơn thương mại còn lượt xuất chờ kho (`LXTM_CHO_XUAT`) thì chặn huỷ, nêu đúng mã lượt. Câu báo: "Đơn còn lượt xuất đang chờ kho: TM001-X1. Huỷ yêu cầu xuất ở kho trước."
- Giữ nguyên hai điều kiện chặn đang có và câu báo của chúng.

Lỗi trả 409 như các điều kiện đang có (`OrderConflict`).

## Lỗi 2: kho sửa giảm số xuất mà số khách nhận không đổi

`StockVoucherService.dieu_chinh_xuat` (`backend/app/services/stock_voucher_service.py`) sửa giảm phiếu xuất đã ghi sổ, nhưng không đụng `delivery_trip_lines.qty_giao` hay `luot_xuat_thuong_mai_dong.qty_thuc`. Kho sửa 10 còn 7 thì Hóa đơn bán vẫn gợi ý ghi 10.

Quyết định:

- **Đơn thương mại** (yêu cầu kho có `luot_xuat_tm_id`, lượt đã `LXTM_DA_XUAT`): `qty_thuc` và `gia_von` của dòng lượt, cùng `cost_snapshot` của dòng đơn, tính lại từ số mới. Dòng lượt nối thẳng qua `stock_request_line_id`. Tách phần tính này ra khỏi `_chot_da_xuat` của `services/thuong_mai/luot_xuat.py` để dùng chung; không đổi `xuat_luc`, không bắn lại thông báo "khách đã nhận".
- **Đơn sản xuất** (yêu cầu kho có `delivery_trip_id`): chỉ làm khi `tat(GIAO_HANG)` và chuyến đã `thanh_cong`. `qty_giao` của dòng chuyến hạ theo số mới. Bản bật Giao hàng giữ nguyên, vì số khách nhận do tài xế báo.
  - Dòng yêu cầu kho sinh từ `DeliveryService.hang_can_xuat`, theo đúng thứ tự dòng yêu cầu giao. Đọc hàm đó trước khi viết phép nối. Kiểm mặt hàng hai bên khớp nhau; không nối được chắc chắn thì chặn, không đoán.
  - Cụm bán (bìa và ruột của một cuốn): dòng đầu cụm mang số xuất, các dòng theo sau của cụm trong chuyến nhận cùng số đó.
- **Đã ghi hóa đơn:** nếu số đã ghi của cặp (dòng đơn, lượt) lớn hơn số mới thì chặn cả lần sửa xuất. Số đã ghi đọc `HoaDonBanRepository.da_ghi_theo_cap`, chỉ gồm hóa đơn gốc và thay thế còn hiệu lực, không trừ điều chỉnh. Câu báo: "Lần xuất này đã ghi hóa đơn 10, không giảm còn 7 được. Sửa, thay thế hoặc huỷ hóa đơn ở Hóa đơn bán trước."
- **Số lẻ:** số mới quy ra đơn vị của dòng đơn phải là số nguyên, không thì chặn và nói rõ.
- **Giao dịch:** mọi điều kiện kiểm ở pha 1, trước khi ghi dòng đầu tiên. Phần cập nhật nằm cùng giao dịch với phiếu kho. Không nuốt lỗi như các móc `kho_ghi_so_luot_xuat`.
- Sau commit, đẩy SSE để Đơn hàng bán và Hóa đơn bán đang mở tự nạp lại. Dùng sự kiện hai màn đó đang nghe, không đẻ sự kiện mới nếu không cần.
- Sửa xong, phần vừa giảm (3 trong ví dụ) phải xuất lại được ở đơn bằng một lần xuất mới.

Phiếu xuất cho sản xuất (không gắn chuyến hay lượt) giữ nguyên hành vi.

## Lỗi 3: lập điều chỉnh giảm xong thì không ghi được hóa đơn cho lần giao sau

Trong `HoaDonBanService._dung_dong` (`backend/app/services/hoa_don_ban/ghi.py`), trần là `tổng đơn + điều chỉnh`, còn vế đã ghi (`tong["hang"]`) lại chưa cộng điều chỉnh. Điều chỉnh giảm bị trừ hai lần.

Tái hiện: đơn 1.000 cái, 1.000.000 đ, VAT 8%. Giao 500, ghi hóa đơn, điều chỉnh giảm 50. Giao nốt 500 rồi ghi thì bị từ chối: "Tiền hàng đã ghi của đơn vượt tổng đơn (1.026.000 đ)".

Quyết định: spec §4.2 nói điều chỉnh giảm hạ cả phần đã ghi lẫn trần, nên cộng `tong["dieu_chinh"]` vào cả hai vế. Sửa cả câu chặn lẫn câu cảnh báo dòng khác. Không đụng cờ "ghi đủ" của chiết khấu/kê. Kiểm luôn các hàm khác có cùng phép so này (grep `dieu_chinh` trong `services/hoa_don_ban` và `accounting_service.py`); có lỗi giống hệt thì sửa, khác thì báo.

## Test

Viết test đỏ trước, rồi sửa code. Chạy từ `backend/`, chỉ các file liên quan; không chạy cả bộ.

- Lỗi 1: đơn sản xuất giao một phần, đơn thương mại đã xuất, đơn thương mại chờ kho đều bị 409 và đơn vẫn ở đã chốt. Đơn chưa giao gì vẫn huỷ được. Lượt chờ kho bị huỷ rồi thì huỷ đơn được.
- Lỗi 2:
  - đơn thương mại 10 còn 7: hàng chờ Hóa đơn bán ra 7, giá vốn theo 7, xuất tiếp được 3;
  - đơn sản xuất tắt giao hàng 100 còn 70: hàng chờ ra 70, xuất tiếp được 30;
  - cụm bán nhiều dòng: mọi dòng của cụm hạ như nhau;
  - đã ghi hóa đơn 10: bị chặn, tồn kho và phiếu kho không đổi. Huỷ hóa đơn rồi thì sửa được;
  - bản bật giao hàng: `qty_giao` không đổi;
  - phiếu xuất cho sản xuất: test cũ của `dieu_chinh_xuat` vẫn đạt.
- Lỗi 3: đúng ca tái hiện trên ra 201, và lần ghi vượt tổng đơn thật vẫn bị chặn.
- Chạy lại: `test_hoa_don_ban_api`, `test_hoa_don_ban_thay_the_dieu_chinh`, `test_hoa_don_ban_du_lieu`, `test_sales_invoices_api`, `test_luot_xuat_thuong_mai`, `test_xuat_hang_don_ban`, test huỷ đơn, test điều chỉnh xuất kho (grep `dieu-chinh-xuat`, `/cancel`).

Test cũ nào đỏ vì dựa vào hành vi sai thì sửa test và nêu trong báo cáo.

## Bấm thử

Theo `.agents/rules/testing.md`: thao tác thật bằng chuột và bàn phím, không dùng API hay curl thay bước nào.

- **Không bật Docker.** Chạy trên SQLite trong scratchpad, theo memory `bam-thu-tren-sqlite-khong-bat-docker`. Cổng lạ: backend 8141, frontend 5195. Không kill tiến trình của phiên khác.
- Cờ như Hà Phương: lấy `PHAN_HE_TAT` và `PHAN_HE_BAT` mặc định trong `D:\jobs\HAPHUONG\docker-compose.yml`. Cấu hình này có cả đơn thương mại lẫn đơn sản xuất tắt giao hàng, nên một bản là đủ cho cả hai loại đơn.
- Đơn thương mại, làm qua giao diện từ đầu:
  1. Nhập kho hàng thương mại, tạo và chốt đơn 10 cái, xuất hàng.
  2. Bấm huỷ đơn: phải thấy câu báo tiếng Việt dễ hiểu ngay trên màn, đơn không đổi.
  3. Ở Kho, sửa phiếu xuất 10 còn 7. Mở Hóa đơn bán: hàng chờ phải ra 7.
  4. Ghi hóa đơn 7. Quay lại Kho sửa 7 còn 5: phải bị chặn, đúng câu báo.
  5. Xuất tiếp 3 cái ở đơn, ghi hóa đơn lần hai.
  6. Đơn khác: xuất một phần, ghi hóa đơn, điều chỉnh giảm, xuất nốt, ghi hóa đơn lần hai thành công.
- Đơn sản xuất: lặp bước 2, 3, 4. Dựng đơn và tồn thành phẩm được phép ghi thẳng DB để khỏi đi cả luồng sản xuất; từ bước xuất hàng trở đi phải bấm trên giao diện. Nói rõ trong báo cáo phần nào ghi thẳng.

## Tài liệu

Grep các cuốn `.tex` trong `docs/` xem chỗ nào mô tả huỷ đơn đã chốt, sửa số phiếu xuất đã ghi sổ, hoặc ghi hóa đơn sau điều chỉnh. Có thì sửa và biên dịch theo `.agents/rules/pdf-docs.md`. Không có thì ghi một câu "không ảnh hưởng tài liệu". Bộ tài liệu Hà Phương ở `D:\jobs\HAPHUONG\docs\huong-dan-ha-phuong` là nguồn riêng: chỉ liệt kê chỗ cần sửa, chưa sửa.

## Không làm

- Không commit, không push, không đụng `D:\jobs\HAPHUONG`.
- Không sửa các hạn chế khác của Hóa đơn bán: ghi trước khi giao, sửa VAT, bỏ mặt hàng lúc ghi, mã lượt YCGH.
- Không đụng file đang dở của phiên khác (`.claude/launch.json`, các file chưa theo dõi). Không `git stash`, không `git add`.
- Không chạy quá 2 subagent.

## Báo cáo cuối

Câu đầu nêu kết quả. Sau đó: file đã sửa, test đã chạy và kết quả, từng bước bấm thử (bấm gì, gõ gì, thấy gì), kèm ảnh chụp các câu báo chặn. Cuối cùng là các tự quyết ngoài plan và mọi thứ chưa kiểm được. Còn mục chưa kiểm thì tự kiểm nốt trước khi báo xong. Dừng các tiến trình mình bật.
