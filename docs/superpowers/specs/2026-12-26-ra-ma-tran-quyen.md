# Rà ma trận phân quyền (26/12/2026)

Rà đọc mã, không đổi mã và không đổi quyền ai. Bản SVN là `D:\jobs\SVN` nhánh `dev`, bản HP là `D:\jobs\HAPHUONG` nhánh `dev`. Số dòng lấy tại HEAD `bccf9399` của SVN. Đang có phiên khác sửa dở cửa đọc Phiếu giao hàng (chưa commit), tệp này không tính phần đó.

Giới hạn của lần rà: không mở trình duyệt, không đọc DB thật nên không biết vai nào trên DB đang chạy đang bật ô nào. Cột "Máy chủ gác" lấy bằng cách dò chuỗi phụ thuộc của mọi route, ghi một chỗ tiêu biểu và số route còn lại trong ngoặc. Ô "Xem" của một số dòng chỉ quyết định mục menu.

## Kết luận ngắn

Vai mẫu ngoài Ban giám đốc chỉ được dựng ở máy dùng dữ liệu mẫu (`SEED_DEMO=true`). Bản cài thật chạy `khoi_tao_admin`, chỉ có vai của Ban giám đốc, quản trị tự lập các vai còn lại. Mọi chỗ nói "vai mẫu" trong bản rà này là vai của máy dùng dữ liệu mẫu.

1. Máy dùng dữ liệu mẫu của SVN không có vai mẫu nào ngoài Giám đốc dùng được Phiếu giao hàng, và không có vai Trợ lý kinh doanh.
2. Các ô "Duyệt" không còn quyết định ai duyệt. Tên và gợi ý của chúng chưa đổi theo thiết kế, nên người cấp quyền dễ tưởng bật ô là duyệt được.
3. Cột người đang duyệt trên danh sách báo giá và chấm báo ở thanh bên vẫn đi theo ô, không theo người đang giữ việc.
4. Ô còn bấm được mà không có tác dụng: Nhật ký "Chỉnh sửa", Xếp lịch "Chỉnh sửa".

## Ô nào không còn tác dụng

Đã khóa xám đúng (`deps.py`, `O_CHET_DA_XAC_MINH`): cột Chỉnh sửa của Hồ sơ của tôi, Quy trình kinh doanh, Hồ sơ lệnh, Theo dõi SX, Đơn mua hàng (`ke_toan`), hai dòng Công nợ, Báo cáo kinh doanh, Báo cáo kho; cột xóa của Phiếu giao hàng, Hóa đơn mua và vài dòng khác (ma trận gộp ba cột nên không thấy riêng).

Bấm được mà vô tác dụng:

- `activity_log` Chỉnh sửa: không route, service hay màn nào hỏi.
- `xep_lich` Chỉnh sửa: chỉ gác `POST` và `DELETE vung-khoa` (`routers/xep_lich.py:348,364`), không trang nào gọi hai route này.
- `don_hang_ban:request` "Xuất hàng": ở SVN đã ẩn (`PermissionMatrix.tsx:1476-1477`). Ở HP còn hiện và còn tác dụng (`routers/giao_hang_hp.py:90,117`).

Các ô Duyệt còn gác gì:

| Ô | Còn gác | Dựng luồng ban đầu (`services/duyet/luong_ban_dau.py`) |
|---|---|---|
| `bao_gia:approve_exception` | route duyệt cũ (`quotations.py:859-889`, giao diện không còn gọi), cột người duyệt, chấm báo | có |
| `ke_toan:approve` | route duyệt cũ (`purchases.py:920,933`), hủy đơn mua đã gửi (`purchases.py:1015`, `purchase_service.py`) | có |
| `nghi_phep:approve` | mở tab Tất cả đơn, lịch, hủy hộ (`leaves.py`), route duyệt cũ | có |
| `tang_ca:approve` | mở tab, lập hộ, danh sách thợ, hủy (`overtime.py`), route duyệt cũ | có |
| `cham_cong:approve_late_early` | mở tab, khai hộ (`late_early.py`), route duyệt cũ | có |
| `cham_cong:approve` | tab và danh sách yêu cầu chỉnh công (`attendance.py:1138-1198`) | không |
| `cham_cong:approve_devices` | tab Máy chấm công, duyệt, từ chối, thu hồi (`attendance.py:1240-1334`); duyệt còn đòi đang giữ việc | không |
| `luong:approve` | mở tab Tạm ứng, hủy (`payroll.py:881`); duyệt và từ chối không có cổng ô, service đòi giữ việc | không |
| `nhan_su:approve` | danh sách yêu cầu cập nhật (`employees.py:681,692`); duyệt còn đòi giữ việc | không |

Route duyệt cũ nào cũng đòi thêm "đang giữ việc duyệt" (`services/duyet/loai/_don_nhan_su.py`, `purchase_service._quyet`, `quotation_service.record_approval`), nên có ô mà không được luồng chọn thì không duyệt được. Người được luồng chọn mà không có ô vẫn duyệt được qua Hộp thư.

## Đường ở máy chủ không có ô, hoặc gác bằng ô của màn khác

Không có ô gác ở router, đã kiểm trong handler hoặc service:

- Đơn bán: hủy đơn (`orders.py:443`, hỏi ô theo trạng thái), danh sách và chi tiết (lọc theo phạm vi trong service).
- Kho: ngưỡng tồn hỏi `ton_kho_<id>:set_threshold` (`kho_voucher.py:1495`); nhập tay hỏi Xem và `adjust` (`kho_nhap_tay.py:45`).
- Mua hàng: chi tiết đơn mua và công nợ NCC mở cho Xem của Mua hàng, Đơn mua hàng, Phiếu chi, Công nợ phải trả, hoặc người giữ việc duyệt (`purchases.py:780-797,1151`).
- Hộp thư, Phân việc, Việc của tôi, hồ sơ cá nhân: tự giới hạn theo người.
- Trang quét mã công khai (`public_scan`): cố ý không đăng nhập.
- `POST accounting/sales-invoices` cũ chỉ trả 410.

Gác bằng ô của màn khác:

- Cấu hình km giao hàng ở `delivery.py:1315-1433` đi theo `luong` hoặc `phong_ban`.
- Danh mục giấy, vật tư, đơn vị, công đoạn, máy mở đọc cho rất nhiều ô khác (`tinh_gia_thanh`, `san_xuat`, `kho`, `thu_mua`, quyền tổ).
- Tài khoản ngân hàng của NCC: `tk_ngan_hang` hoặc `nha_cung_cap`.
- Đơn vị vận chuyển (HP): `don_hang_ban:request`.
- Dừng máy: `ky_thuat_may:request`. Tồn khóa: `san_xuat_xuong:request`.
- Nhập dữ liệu MISA: ô tạo và sửa của danh mục đích.

Cái cuối là chủ ý, không đề nghị đổi, trừ cấu hình km (nên đi theo một dòng duy nhất khi bật lại giao hàng).

HP khác SVN ở sáu route đọc của `giao_hang_hp` (HP cho thêm `don_ban_thuong_mai`), và `thue_gia_cong` của HP có thêm chốt tắt phân hệ.

## Nút hiện mà máy chủ chặn, và ngược lại

| Chỗ | Lệch | Tệp |
|---|---|---|
| Tab Tăng ca, Đi muộn, Nghỉ phép, Tạm ứng, Yêu cầu chỉnh công, Máy chấm công | Người được luồng chọn mà không có ô không thấy tab (phải qua Hộp thư) | `TangCaPage.tsx:63`, `ChamCongPage.tsx:90,102`, `NghiPhepPage.tsx:30`, `LuongPage.tsx:61` |
| Tab Máy chấm công, nút Duyệt | Có ô nhưng không giữ việc thì bấm bị chặn | `MayChamCongTab.tsx:188`, `services/may_cham_cong.py:396-441` |
| Tạm ứng, lập hộ | Màn đòi `luong:create` và `luong:approve`, máy chủ chỉ đòi `create` cùng phạm vi | `LuongPage.tsx:244`, `payroll.py:765` |
| In phiếu thu, phiếu chi | Ô `export` chỉ ẩn nút, gợi ý đã nói đúng | `PaymentVouchersPage.tsx:98` |
| Đơn đã chốt, chuyển sản xuất | Máy chủ nhận `don_hang_ban:update`, không màn nào có nút (đơn đủ cọc tự chuyển) | `orders.py:411` |

Phần còn lại đã kiểm khớp nhau: Phiếu giao hàng (lập, sửa, lên xe, hủy, khách trả), sửa lưu ý sản xuất và hủy đơn chốt, hủy đơn mua, ghi đợt giao, nút duyệt ở Tạm ứng (theo việc đang giữ).

## Mục 244 đến 265 của thiết kế (đổi tên, gỡ ô)

| Việc | Trạng thái |
|---|---|
| Gỡ "Duyệt báo giá" | chưa |
| Gỡ cả dòng Đơn mua hàng (Kế toán), thêm `thu_mua:cancel` "Hủy đơn đã duyệt" | chưa |
| Đổi "Quản lý đơn nghỉ", "Quản lý tăng ca", "Quản lý phiếu đi muộn, về sớm" | chưa |
| Đổi "Xem yêu cầu chỉnh công", "Quản lý máy chấm công", "Quản lý tạm ứng" | chưa |
| Gỡ "Duyệt yêu cầu cập nhật", danh sách theo ô Xem | chưa |
| Giữ "Sửa, hủy đơn đã chốt", "Phát hành lịch" | đúng như cũ |
| Dòng "Quy trình duyệt" (Xem, Sửa) | đã làm, cột tạo và xóa khóa xám |
| Khối "Vai này đang duyệt" trên trang vai | chưa |

Khi gỡ ô phải xử lý trước các chỗ còn đọc ô: `services/duyet/luong_ban_dau.py:92-173` (chỉ chạy lúc dựng luồng), `repositories/quotation_repo.py:531-540`, `services/thong_bao_man.py:24-35`, route duyệt cũ.

## Phiếu giao hàng và đơn bán

Lập và xác nhận gửi kho đi ô `phieu_giao_hang:create` (`phieu_giao_hang.py:203,252`), không có luật nào theo phòng Kỹ thuật. DB đã chạy: migration `_migrate_phieu_giao_hang` (`db_migrations.py:22149`) chép Xem, Lập, Sửa và Xem tiền sang những vai đang có `don_hang_ban:request`, để `handover` tắt. Vai mẫu: `seed.py` không có vai Trợ lý kinh doanh và không vai nào ngoài Giám đốc có dòng này.

Kinh doanh sau khi chốt đơn: sửa đơn, đính kèm, gia hạn báo giá đều chặn khi đơn không còn nháp (`order_service.py`). Sửa lưu ý sản xuất và hủy đơn đã chốt đi ô `approve_exception` (`orders.py:386`). NV Sales không có ô này, nên đúng là chỉ xem. Vai mẫu Trưởng phòng KD và Giám đốc Kinh doanh đang được bật ô này, tức hai vai đó vẫn thao tác được sau khi chốt. Ngoại lệ còn lại là route chuyển sản xuất ở bảng trên.

Ô "Xuất hàng" cũ: chỉ hiện ở HP.

Khách trả hàng (`phieu_giao_hang:handover`): trên DB đã chạy migration để tắt cho mọi vai chép sang; trong vai mẫu chỉ Giám đốc có (vì được cấp mọi ô).

## Ô phải bật cùng nhau trong Phân việc

Theo `services/phan_viec/khau.py:465-512`, câu cảnh báo ghép ở `services/phan_viec/xem.py:100-125`.

| Việc | Ô phải cùng bật | Vai mẫu đủ (ngoài Giám đốc) |
|---|---|---|
| Đặt mua | Xem, Thao tác (tạo, sửa) ở Mua hàng; xem được yêu cầu mua | Nhân viên mua hàng, Trưởng bộ phận mua hàng |
| Nhận hàng | Xem, Thao tác (sửa) ở Mua hàng; "Thao tác" ở Yêu cầu nhập xuất (`kho:request`); xem được đơn mua đó | Nhân viên mua hàng, Trưởng bộ phận mua hàng |
| Ghi hóa đơn mua | Xem, Thao tác ở Hóa đơn mua | Nhân viên mua hàng, Kế toán tổng hợp. Trưởng bộ phận mua hàng thiếu |
| Lập phiếu chi | Xem, Thao tác ở Phiếu chi | Kế toán tổng hợp |
| Lập phiếu giao hàng | Xem, Thao tác ở Phiếu giao hàng; thấy được đơn trong phạm vi Phiếu giao hàng | không vai nào |

Câu cảnh báo gọi `kho:request` là "Thao tác ở Yêu cầu nhập xuất", còn người cấp quyền tìm thấy nó dưới dòng Mua hàng với tên "Ghi đợt giao". Hai chỗ bật cùng một ô nên không sai, chỉ khó tìm.

## Số tiền

Người giữ việc duyệt thấy giá bán và tổng tiền trên thẻ duyệt của chính chứng từ đó là đã chốt, không tính là lộ. Giá vốn báo giá không lọt sang người chỉ giữ việc (`quotations.py:157-163`).

Đã che ở máy chủ cho người không có ô xem tiền: phiếu và yêu cầu kho, báo cáo kho, lô và lịch sử mặt hàng, danh mục giấy, vật tư, hàng thương mại, công đoạn (cả file Excel), phiếu tính giá (chi tiết giá vốn), phiếu giao hàng, giá NCC, giá bán ở gửi nhập kho.

Còn trả tiền mà không hỏi ô xem tiền nào:

- Thuê gia công: ai có ô Xem là thấy tiền công và đơn giá gợi ý (`routers/thue_gia_cong.py`). Gợi ý của dòng đã ghi "có tiền công". Vai Kế hoạch SX đang xem được.
- Mua hàng, Hóa đơn, Phiếu thu, chi, Công nợ, Đơn bán: không có ô xem tiền riêng, Xem là thấy tiền. Đây là cách các dòng này được thiết kế.

Lần kiểm này dò theo tên trường tiền trong router, không đối chiếu từng schema trả ra.

## Vai mẫu của máy dùng dữ liệu mẫu

Hai bản cùng một `seed.py` (chỉ khác tên xưởng demo). Mọi vai còn có: Hồ sơ của tôi, Nội quy (Xem), Chấm công, Nghỉ phép, Tăng ca (Xem, Thao tác), Lương (Xem và gửi tạm ứng của mình). Vai mẫu chỉ dùng khi seed; DB thật do người quản trị tự chỉnh. Bảng dưới chụp trước các đổi ở bước 3c, phần đã đổi xem mục "Vai mẫu đã đổi".

| Phòng, vai mẫu | Ô đang bật (ngoài phần mọi người đều có) |
|---|---|
| Ban giám đốc: Giám đốc | mọi ô của mọi dòng |
| Hành chính nhân sự: Trưởng phòng HCNS | `phong_ban` [Xem] `nhan_su` [Xem; Thao tác (không xóa); Xem lương & BHXH; Sửa lương & BHXH; Đổi trạng thái nhân viên; Điều chuyển & đổi chức danh; Duyệt yêu cầu cập nhật; Xuất Excel danh sách; Đặt lại mật khẩu; Khóa / Mở tài khoản; Thu hồi phiên; Gán vai trò] `cham_cong` [Xem; Thao tác; Bảng công tháng; Duyệt phiếu đi muộn / về sớm / nghỉ nửa buổi; Điểm chấm công; Khai ca; Lịch & Ngày lễ; Xem Nhật ký chấm công; Duyệt yêu cầu chỉnh công; Duyệt máy chấm công; Chấm bù / sửa công; Chốt kỳ công / Mở lại kỳ] `nghi_phep` [Xem; Thao tác; Duyệt đơn nghỉ phép; Huỷ đơn nghỉ của mình] `tang_ca` [Xem; Thao tác (không xóa); Duyệt phiếu tăng ca] `luong` [Xem; Thao tác; Lương nhân viên; Bảng lương tháng; Chốt bảng lương / Mở lại kỳ; Đánh dấu đã chi lương; Xem cấu hình lương; Duyệt tạm ứng; Xuất bảng lương / file chuyển khoản] `activity_log` [Xem]. |
| Hành chính nhân sự: Nhân viên | `nghi_phep` [Xem; Thao tác (không sửa, xóa); Huỷ đơn nghỉ của mình, của tôi]. |
| Sản xuất: Kế hoạch SX | `san_xuat` [Xem; Thao tác (không xóa)] `thue_gia_cong` [Xem; Thao tác (không xóa); Nhận hàng; Huỷ] `lenh_san_xuat` [Xem] `theo_doi_san_xuat` [Xem] `ke_hoach_vat_tu` [Xem; Thao tác (không xóa)] `xep_lich` [Xem; Thao tác (không xóa); Phát hành lịch] `ky_thuat_may` [Xem] `phieu_bao_tri` [Xem] `yeu_cau_mua_hang` [Xem; Thao tác (không xóa)] `thu_mua` [Xem] `dm_thiet_bi` [Xem] `dm_cong_doan` [Xem] `khuon_be` [Xem] `phong_ban` [Xem] `nghi_phep` [Xem; Thao tác (không sửa, xóa); Huỷ đơn nghỉ của mình, của tôi]. |
| Sản xuất: Tổ trưởng SX | `san_xuat` [Xem] `lenh_san_xuat` [Xem] `theo_doi_san_xuat` [Xem] `ke_hoach_vat_tu` [Xem] `xep_lich` [Xem] `ky_thuat_may` [Xem; Báo máy hỏng] `yeu_cau_mua_hang` [Xem; Thao tác (không xóa), cả phòng] `kho` [Xem; Thao tác, cả phòng] `dm_thiet_bi` [Xem] `cham_cong` [Xem; Duyệt phiếu đi muộn / về sớm / nghỉ nửa buổi, cả phòng] `nghi_phep` [Xem; Thao tác (không sửa, xóa); Duyệt đơn nghỉ phép; Huỷ đơn nghỉ của mình, cả phòng] `tang_ca` [Xem; Thao tác (không xóa); Duyệt phiếu tăng ca, cả phòng]. |
| Sản xuất: Thợ sửa chữa | `ky_thuat_may` [Xem; Thao tác; Báo máy hỏng] `phieu_bao_tri` [Xem; Thao tác] `dm_thiet_bi` [Xem] `nghi_phep` [Xem; Thao tác (không sửa, xóa); Huỷ đơn nghỉ của mình, của tôi]. |
| Sản xuất: Thợ SX | `san_xuat` [Xem] `lenh_san_xuat` [Xem] `theo_doi_san_xuat` [Xem] `ke_hoach_vat_tu` [Xem] `xep_lich` [Xem] `ky_thuat_may` [Xem; Báo máy hỏng] `nghi_phep` [Xem; Thao tác (không sửa, xóa); Huỷ đơn nghỉ của mình, của tôi]. |
| Sản xuất: QC | `san_xuat` [Xem] `lenh_san_xuat` [Xem] `theo_doi_san_xuat` [Xem] `ke_hoach_vat_tu` [Xem] `xep_lich` [Xem] `ky_thuat_may` [Xem; Báo máy hỏng] `nghi_phep` [Xem; Thao tác (không sửa, xóa); Huỷ đơn nghỉ của mình, của tôi]. Cấp thừa trên phân hệ đã tắt: `kcs`. |
| Kinh doanh: Trưởng phòng KD | `quy_trinh_kinh_doanh` [Xem] `tinh_gia_thanh` [Xem; Thao tác; Xem chi tiết giá vốn, cả phòng] `bao_gia` [Xem; Thao tác; Duyệt báo giá đặc thù, cả phòng] `don_hang_ban` [Xem; Thao tác; Sửa, hủy đơn đã chốt, cả phòng] `khach_hang` [Xem; Thao tác; Điều chuyển; Thiết lập chính sách tài chính, cả phòng] `lenh_san_xuat` [Xem, cả phòng] `theo_doi_san_xuat` [Xem, cả phòng] `bao_cao_kinh_doanh` [Xem, cả phòng] `nghi_phep` [Xem; Thao tác (không sửa, xóa); Huỷ đơn nghỉ của mình, của tôi]. Cấp thừa trên phân hệ đã tắt: `giao_hang`. |
| Kinh doanh: Giám đốc Kinh doanh | `quy_trinh_kinh_doanh` [Xem] `tinh_gia_thanh` [Xem; Thao tác; Xem chi tiết giá vốn] `bao_gia` [Xem; Thao tác; Duyệt báo giá đặc thù] `don_hang_ban` [Xem; Thao tác; Sửa, hủy đơn đã chốt] `khach_hang` [Xem; Thao tác; Điều chuyển; Thiết lập chính sách tài chính] `lenh_san_xuat` [Xem] `theo_doi_san_xuat` [Xem] `bao_cao_kinh_doanh` [Xem] `nghi_phep` [Xem; Thao tác (không sửa, xóa); Huỷ đơn nghỉ của mình, của tôi]. Cấp thừa trên phân hệ đã tắt: `giao_hang`. |
| Kinh doanh: NV Sales | `quy_trinh_kinh_doanh` [Xem] `tinh_gia_thanh` [Xem; Thao tác (không xóa); Xem chi tiết giá vốn, của tôi] `bao_gia` [Xem; Thao tác, của tôi] `don_hang_ban` [Xem; Thao tác (không xóa), của tôi] `khach_hang` [Xem; Thao tác (không xóa), của tôi] `lenh_san_xuat` [Xem, của tôi] `theo_doi_san_xuat` [Xem, của tôi] `bao_cao_kinh_doanh` [Xem, của tôi] `nghi_phep` [Xem; Thao tác (không sửa, xóa); Huỷ đơn nghỉ của mình, của tôi]. Cấp thừa trên phân hệ đã tắt: `giao_hang`. |
| Kho: Thủ kho | `san_xuat` [Xem] `lenh_san_xuat` [Xem] `theo_doi_san_xuat` [Xem] `ke_hoach_vat_tu` [Xem] `xep_lich` [Xem] `yeu_cau_mua_hang` [Xem; Thao tác (không xóa)] `kho` [Xem; Tiếp nhận yêu cầu, lập phiếu] `dm_giay` [Xem; Thao tác; Xem giá] `dm_vat_tu` [Xem; Thao tác] `dm_kho_hang` [Xem; Thao tác] từng kho [Xem; Thao tác]. |
| Kho: Quản lý kho | `san_xuat` [Xem] `lenh_san_xuat` [Xem] `theo_doi_san_xuat` [Xem] `ke_hoach_vat_tu` [Xem] `xep_lich` [Xem] `yeu_cau_mua_hang` [Xem; Thao tác (không xóa)] `kho` [Xem; Tiếp nhận yêu cầu, lập phiếu] `dm_giay` [Xem; Thao tác; Xem giá] `dm_vat_tu` [Xem; Thao tác] `dm_kho_hang` [Xem; Thao tác] từng kho [Xem; Thao tác]. |
| Kế toán: Kế toán bán hàng | `don_hang_ban` [Xem] `lenh_san_xuat` [Xem] `theo_doi_san_xuat` [Xem] `phieu_thu` [Xem; Thao tác (không xóa)] `hoa_don_ban` [Xem; Thao tác (không xóa)] `bao_cao_kinh_doanh` [Xem]. |
| Kế toán: Kế toán tổng hợp | `don_hang_ban` [Xem] `lenh_san_xuat` [Xem] `theo_doi_san_xuat` [Xem] `thu_mua` [Xem] `nha_cung_cap` [Xem] `ke_toan` [Xem] `phieu_chi` [Xem; Thao tác (không xóa); Hủy phiếu chi; Nút In phiếu chi] `cong_no_phai_tra` [Xem] `hoa_don_mua` [Xem; Thao tác (không xóa); Hủy hóa đơn mua] `phieu_thu` [Xem; Thao tác (không xóa); Hủy phiếu thu; Nút In phiếu thu] `hoa_don_ban` [Xem; Thao tác (không xóa); Hủy chứng từ bán] `cong_no_phai_thu` [Xem] `tk_ngan_hang` [Xem; Thao tác (không tạo, xóa)] `bao_cao_kinh_doanh` [Xem] `nghi_phep` [Xem; Thao tác (không sửa, xóa); Huỷ đơn nghỉ của mình, của tôi] `luong` [Xem; Thao tác (không sửa, xóa); Bảng lương tháng; Đánh dấu đã chi lương; Xem cấu hình lương; Xuất bảng lương / file chuyển khoản]. Cấp thừa trên phân hệ đã tắt: `tai_san`. |
| Kế toán: Kế toán kho | `kho` [Xem; Xem giá thành] `bao_cao_kho` [Xem; Xem giá thành; Khóa kỳ] `dm_giay` [Xem] `dm_vat_tu` [Xem] từng kho [Xem; Thao tác; Xem giá thành]. |
| Sản xuất: Nhân viên sản xuất | `san_xuat` [Xem; Thao tác (không xóa)] `lenh_san_xuat` [Xem] `theo_doi_san_xuat` [Xem] `ke_hoach_vat_tu` [Xem; Thao tác (không xóa)] `xep_lich` [Xem; Thao tác (không xóa)] `yeu_cau_mua_hang` [Xem; Thao tác (không xóa), của tôi] `kho` [Xem; Thao tác, của tôi]. |
| Sản xuất: Quản lý sản xuất | `san_xuat` [Xem; Thao tác; Giao lệnh] `lenh_san_xuat` [Xem] `theo_doi_san_xuat` [Xem] `ke_hoach_vat_tu` [Xem; Thao tác] `xep_lich` [Xem; Thao tác; Phát hành lịch] `ky_thuat_may` [Xem] `phieu_bao_tri` [Xem] `yeu_cau_mua_hang` [Xem; Thao tác (không xóa), cả phòng] `kho` [Xem; Thao tác, cả phòng]. |
| Mua hàng: Nhân viên mua hàng | `yeu_cau_mua_hang` [Xem; Thao tác (không xóa)] `thu_mua` [Xem; Thao tác (không xóa)] `nha_cung_cap` [Xem; Thao tác (không xóa)] `hoa_don_mua` [Xem; Thao tác (không xóa); Hủy hóa đơn mua] `kho` [Xem; Thao tác, của tôi]. |
| Mua hàng: Trưởng bộ phận mua hàng | `yeu_cau_mua_hang` [Xem; Thao tác] `thu_mua` [Xem; Thao tác] `nha_cung_cap` [Xem; Thao tác] `kho` [Xem; Thao tác, cả phòng]. |
| Giao hàng: Quản lý giao hàng | `don_hang_ban` [Xem] `khach_hang` [Xem] `lenh_san_xuat` [Xem] `theo_doi_san_xuat` [Xem] `bao_cao_kinh_doanh` [Xem] `nghi_phep` [Xem; Thao tác (không sửa, xóa); Huỷ đơn nghỉ của mình, của tôi]. Cấp thừa trên phân hệ đã tắt: `giao_hang`. |
| Giao hàng: Nhân viên giao hàng | `nghi_phep` [Xem; Thao tác (không sửa, xóa); Huỷ đơn nghỉ của mình, của tôi]. Cấp thừa trên phân hệ đã tắt: `giao_hang`. |

### Còn thiếu gì để làm hết việc của vai

| Vai | Thiếu |
|---|---|
| (chưa có) Trợ lý kinh doanh | cả vai: Phiếu giao hàng (Xem, Chỉnh sửa, Xem tiền, Khách trả hàng), Đơn hàng bán (Xem) |
| Kế hoạch SX | `san_xuat:reassign` (Giao lệnh): không nhận được việc Lập lệnh sản xuất. Quản lý sản xuất thì đủ |
| Trưởng bộ phận mua hàng | Hóa đơn mua |
| Kế toán bán hàng | Xem Phiếu giao hàng để đối chiếu khi ghi hóa đơn |
| Thủ kho, Quản lý kho | chưa thấy thiếu cho nhập, xuất |
| Quản lý giao hàng, Nhân viên giao hàng | ở SVN và HP phân hệ Giao hàng tắt, hai vai này gần như chỉ còn ô Xem |
| NV Sales, Trưởng phòng KD | đủ cho báo giá và đơn bán |

Vai nào duyệt do Quy trình duyệt quyết; vai mẫu không có `quy_trinh_duyet` ngoài Giám đốc.

## Bảng từng dòng, từng ô

Dòng động theo dữ liệu:

| Dòng | Ô | Bản | Máy chủ gác | Giao diện | Tên và gợi ý | Đề nghị |
|---|---|---|---|---|---|---|
| `ton_kho_<kho>` | Xem | cả hai | `require_xem_kho_nao`, `services/quyen_kho.py` | thanh bên, màn Tồn | đúng | giữ |
| `ton_kho_<kho>` | Thao tác (khai ngưỡng) | cả hai | `kho_voucher.py:1495` | màn Tồn | đúng | giữ |
| `ton_kho_<kho>` | Xem giá thành | cả hai | `quyen_kho.py:95` `gia_lo_theo_man` | màn Tồn | đúng | giữ |
| `ton_kho_<kho>` | Thêm, xóa, import, export hàng | cả hai | `kho_nhap_tay.py:45` | màn Tồn | đúng | giữ |
| `to_sx_<tổ>` | Xem | SVN | route `san_xuat` (quyền tổ, 34 route) | Việc của tổ | đúng | giữ |
| `to_sx_<tổ>` | Thực hiện lệnh | SVN | `san_xuat.py:569` và 12 route | Việc của tổ | đúng | giữ |
| `to_sx_<tổ>` | Xác nhận sản lượng | SVN | `san_xuat.py:304` và 9 route | Việc của tổ | đúng | giữ |
| `to_sx_<tổ>` | Kho | SVN | `san_xuat.py:601,627,650` | Việc của tổ | đúng | giữ |
| `ke_hoach_bp_<bộ phận>` | Xem, Giao việc | SVN | `ke_hoach_bo_phan.py:74-189` | Kế hoạch bộ phận | đúng | giữ |

Bật Sản xuất tại xưởng (HP) thì hai loại dòng `to_sx_` và `ke_hoach_bp_` ẩn.

Cột "Bản": SVN hoặc HP là chỉ bản đó hiện dòng; "tắt cả hai" là phân hệ đang tắt, chưa đề nghị gì cho tới khi bật lại.

### Tổng quan

| Dòng | Ô | Bản | Máy chủ gác (routers, services) | Giao diện | Tên và gợi ý | Đề nghị |
|---|---|---|---|---|---|---|
| `self_service` Hồ sơ của tôi | Xem | cả hai | không có | thanh bên, AppShell | đúng | giữ |
| `self_service` Hồ sơ của tôi | Chỉnh sửa | cả hai | không có | không hỏi riêng | Ô khóa xám, đúng là không gác gì | gỡ khỏi ma trận |

### Kinh doanh

| Dòng | Ô | Bản | Máy chủ gác (routers, services) | Giao diện | Tên và gợi ý | Đề nghị |
|---|---|---|---|---|---|---|
| `quy_trinh_kinh_doanh` Quy trình kinh doanh | Xem | cả hai | không có | thanh bên, AppShell | đúng | giữ |
| `quy_trinh_kinh_doanh` Quy trình kinh doanh | Chỉnh sửa | cả hai | không có | không hỏi riêng | Ô khóa xám, đúng là không gác gì | gỡ khỏi ma trận |
| `tinh_gia_thanh` Tính giá | Xem | cả hai | phieu_tinh_gia.py:413 (+45) | BaoGiaPage.tsx:884 | đúng | giữ |
| `tinh_gia_thanh` Tính giá | Chỉnh sửa | cả hai | tạo phieu_tinh_gia.py:561 (+1); sửa phieu_tinh_gia.py:766 (+1); xóa phieu_tinh_gia.py:834 | KhachHangPage.tsx:1454; PhieuTinhGiaDetailView.tsx:2052 (+1 tệp) | đúng | giữ |
| `tinh_gia_thanh` Tính giá | Xem chi tiết giá vốn | cả hai | phieu_tinh_gia.py:561 (+7) | PhieuTinhGiaDetailView.tsx:1317 | đúng | giữ |
| `bao_gia` Báo giá in ấn | Xem | cả hai | quotations.py:547 (+3) | BaoGiaPage.tsx:882; DonHangBanPage.tsx:1168 (+1 tệp) | đúng | giữ |
| `bao_gia` Báo giá in ấn | Chỉnh sửa | cả hai | tạo quotations.py:685; sửa quotations.py:733 | BaoGiaPage.tsx:872 | đúng | giữ |
| `bao_gia` Báo giá in ấn | Duyệt báo giá đặc thù | cả hai | s/duyet/luong_ban_dau.py:92 | không hỏi riêng | SAI: người được luồng chọn duyệt không cần ô này | gỡ (mục 248), sau khi sửa các chỗ còn đọc ô |
| `bao_gia` Báo giá in ấn | Tạo đơn hàng (ô của `don_hang_ban`) | cả hai | tạo orders.py:350 | BaoGiaPage.tsx:887 | đúng | giữ |
| `bao_gia_thuong_mai` Báo giá thương mại | Xem | HP | quotations.py:145 | BaoGiaPage.tsx:883; DonHangBanPage.tsx:1163 | đúng | giữ |
| `bao_gia_thuong_mai` Báo giá thương mại | Chỉnh sửa | HP | tạo thuong_mai.py:781 (+15) | BaoGiaPage.tsx:223; BaoGiaPage.tsx:880 | đúng | giữ |
| `bao_gia_thuong_mai` Báo giá thương mại | Xem giá vốn | HP | quotations.py:162 | không hỏi riêng | đúng | giữ |
| `bao_gia_thuong_mai` Báo giá thương mại | Tạo đơn hàng (ô của `don_ban_thuong_mai`) | HP | tạo thuong_mai.py:167 (+7); sửa thuong_mai.py:192 (+5) | DonHangBanPage.tsx:179; BaoGiaThuongMai.tsx:82 | đúng | giữ |
| `don_hang_ban` Đơn hàng bán | Xem | cả hai | orders.py:140 (+7) | BaoGiaPage.tsx:222; LsxDetailView.tsx:819 (+7 tệp) | đúng | giữ |
| `don_hang_ban` Đơn hàng bán | Chỉnh sửa | cả hai | tạo orders.py:350 | BaoGiaPage.tsx:887 | đúng | giữ |
| `don_hang_ban` Đơn hàng bán | Xuất hàng | HP | orders.py:288 (+12) | TienDoDon.tsx:458 | đúng; chỉ hiện ở HP | giữ |
| `don_hang_ban` Đơn hàng bán | Sửa, hủy đơn đã chốt | cả hai | orders.py:386 | DonHangBanPage.tsx:712 | đúng (lưu ý sản xuất và hủy) | giữ |
| `don_hang_ban` Đơn hàng bán | Trả lại cọc (ô của `phieu_chi`) | cả hai | tạo accounting.py:1065 (+6) | DonHangBanPage.tsx:1035; AccountingReceivablesPage.tsx:124 (+5 tệp) | đúng | giữ |
| `don_hang_ban` Đơn hàng bán | Chọn hàng thương mại, thấy giá bán (ô của `hang_thuong_mai`) | cả hai | xem catalog_base.py:261 (+6); vat_lieu_kho.py:190 | không hỏi riêng | đúng | giữ |
| `don_hang_ban` Đơn hàng bán | Xuất kho ngay khi bán (ô của `kho`) | cả hai | tạo kho_request.py:875 (+15) | khoShared.tsx:34; KhoTonKhoPage.tsx:384 (+2 tệp) | đúng | giữ |
| `don_ban_thuong_mai` Đơn hàng thương mại | Xem | HP | orders.py:140 (+1) | BaoGiaThuongMai.tsx:83 | đúng | giữ |
| `don_ban_thuong_mai` Đơn hàng thương mại | Chỉnh sửa | HP | tạo thuong_mai.py:167 (+7); sửa thuong_mai.py:192 (+5) | DonHangBanPage.tsx:179; BaoGiaThuongMai.tsx:82 | đúng | giữ |
| `phieu_giao_hang` Phiếu giao hàng | Xem | SVN | phieu_giao_hang.py:152 (+10) | TienDoDon.tsx:567 | đúng | giữ |
| `phieu_giao_hang` Phiếu giao hàng | Chỉnh sửa | SVN | tạo phieu_giao_hang.py:203 (+1); sửa phieu_giao_hang.py:245 (+2) | PhieuGiaoHangPage.tsx:190; TienDoDon.tsx:457 (+1 tệp) | đúng; cột xóa bị khóa vì không có đường xóa | giữ |
| `phieu_giao_hang` Phiếu giao hàng | Khách trả hàng | SVN | phieu_giao_hang.py:261 | NganPhieu.tsx:130 | đúng | giữ, cấp cho vai mẫu |
| `phieu_giao_hang` Phiếu giao hàng | Xem tiền | SVN | phieu_giao_hang.py:118 | NganLapPhieu.tsx:90; NganPhieu.tsx:56 (+1 tệp) | đúng | giữ |
| `giao_hang` Giao hàng | Xem | tắt cả hai | catalog_base.py:261 (+13) | TienDoDon.tsx:456 | đúng | giữ |
| `giao_hang` Giao hàng | Chỉnh sửa | tắt cả hai | tạo delivery.py:589 (+9) | GiaoHangPage.tsx:106; TienDoDon.tsx:458 | đúng | giữ |
| `giao_hang` Giao hàng | Lên đơn giao hàng | tắt cả hai | delivery.py:767 (+6) | GiaoHangPage.tsx:104 | đúng | giữ |
| `giao_hang` Giao hàng | Huỷ yêu cầu / huỷ chuyến | tắt cả hai | delivery.py:720 (+1) | GiaoHangPage.tsx:107 | đúng | giữ |
| `giao_hang` Giao hàng | Nhân viên giao hàng | tắt cả hai | delivery.py:1217 | GiaoHangPage.tsx:105 | đúng | giữ |
| `khach_hang` Khách hàng | Xem | cả hai | customers.py:201 (+22) | TienDoDon.tsx:890; AccountingReceivablesPage.tsx:126 (+3 tệp) | đúng | giữ |
| `khach_hang` Khách hàng | Chỉnh sửa | cả hai | tạo customers.py:688 (+3); sửa customers.py:542 (+22) | KhachHangPage.tsx:350; CareCalendar.tsx:181 (+1 tệp) | đúng | giữ |
| `khach_hang` Khách hàng | Điều chuyển | cả hai | customers.py:419 | KhachHangPage.tsx:348 | đúng | giữ |
| `khach_hang` Khách hàng | Thiết lập chính sách tài chính | cả hai | customers.py:704,1164 | KhachHangPage.tsx:1110 | đúng | giữ |

### Sản xuất

| Dòng | Ô | Bản | Máy chủ gác (routers, services) | Giao diện | Tên và gợi ý | Đề nghị |
|---|---|---|---|---|---|---|
| `san_xuat` Lệnh sản xuất | Xem | cả hai | lsx.py:171 (+60) | DonHangBanPage.tsx:287; LenhSxNgan.tsx:284 (+5 tệp) | đúng | giữ |
| `san_xuat` Lệnh sản xuất | Chỉnh sửa | cả hai | sửa lsx.py:537 (+21); xóa lsx.py:882 | DanhSachLenh.tsx:80; LsxDetailView.tsx:190 (+4 tệp) | đúng | giữ |
| `san_xuat` Lệnh sản xuất | Giao lệnh | cả hai | lsx.py:348 (+4) | KeHoachSXPage.tsx:62; DanhSachLenh.tsx:77 | đúng | giữ |
| `thue_gia_cong` Thuê gia công | Xem | SVN | thue_gia_cong.py:73 (+5) | LsxDetailView.tsx:1139 | đúng | giữ |
| `thue_gia_cong` Thuê gia công | Chỉnh sửa | SVN | tạo thue_gia_cong.py:86 (+4); sửa thue_gia_cong.py:215 (+1) | ThueGiaCongPage.tsx:160; ThueGiaCongPage.tsx:165 | đúng | giữ |
| `thue_gia_cong` Thuê gia công | Nhận hàng | SVN | thue_gia_cong.py:187 | ThueGiaCongPage.tsx:162 | đúng | giữ |
| `thue_gia_cong` Thuê gia công | Huỷ | SVN | thue_gia_cong.py:228 | ThueGiaCongPage.tsx:166 | đúng | giữ |
| `san_xuat_xuong` Sản xuất tại xưởng | Xem | HP | san_xuat_xuong.py:69 (+4) | thanh bên, AppShell | đúng | giữ |
| `san_xuat_xuong` Sản xuất tại xưởng | Điều hành (bắt đầu, tạm dừng, kết thúc) | HP | s/san_xuat/quyen_xuong.py:74 | không hỏi riêng | đúng | giữ |
| `san_xuat_xuong` Sản xuất tại xưởng | Ghi sản lượng | HP | s/san_xuat/quyen_xuong.py:76 | không hỏi riêng | đúng | giữ |
| `san_xuat_xuong` Sản xuất tại xưởng | Xin vật tư | HP | kho_voucher.py:1035 | không hỏi riêng | đúng | giữ |
| `san_xuat_xuong` Sản xuất tại xưởng | Đã xem lỗi KCS | HP | s/san_xuat/quyen_xuong.py:80 | không hỏi riêng | đúng | giữ |
| `lenh_san_xuat` Hồ sơ lệnh sản xuất | Xem | cả hai | lenh_san_xuat.py:38 (+7) | LenhSxNgan.tsx:546; TheoDoiSanXuatPage.tsx:87 | đúng | giữ |
| `lenh_san_xuat` Hồ sơ lệnh sản xuất | Chỉnh sửa | cả hai | không có | không hỏi riêng | Ô khóa xám, đúng là không gác gì | gỡ khỏi ma trận |
| `theo_doi_san_xuat` Theo dõi sản xuất | Xem | cả hai | theo_doi_san_xuat.py:40 (+6) | thanh bên, AppShell | đúng | giữ |
| `theo_doi_san_xuat` Theo dõi sản xuất | Chỉnh sửa | cả hai | không có | không hỏi riêng | Ô khóa xám, đúng là không gác gì | gỡ khỏi ma trận |
| `ke_hoach_vat_tu` Kế hoạch vật tư | Xem | cả hai | ke_hoach_vat_tu.py:94 (+7) | BaiDetailView.tsx:411 | đúng | giữ |
| `ke_hoach_vat_tu` Kế hoạch vật tư | Chỉnh sửa | cả hai | sửa ke_hoach_vat_tu.py:235 (+2) | LuoiVatTu.tsx:222 | đúng | giữ |
| `ke_hoach_vat_tu` Kế hoạch vật tư | Đề nghị mua (ô của `yeu_cau_mua_hang`) | cả hai | tạo purchases.py:346; sửa purchases.py:371 (+2) | KhoTonKhoPage.tsx:493; NganHangThuongMai.tsx:50 (+3 tệp) | đúng | giữ |
| `xep_lich` Xếp lịch | Xem | cả hai | xep_lich.py:114 (+8) | thanh bên, AppShell | đúng | giữ |
| `xep_lich` Xếp lịch | Chỉnh sửa | cả hai | sửa xep_lich.py:348 (+1) | không hỏi riêng | SAI: chỉ còn gác khóa vùng máy, không màn nào gọi | gỡ cột, hoặc gác lại xếp/dời giờ bằng nó |
| `xep_lich` Xếp lịch | Phát hành lịch | cả hai | xep_lich.py:141 (+3) | XepLichPage.tsx:78 | gợi ý SAI: xếp, dời giờ cũng đi ô này, không cần kèm Thao tác | đổi gợi ý thành “xếp, dời giờ, phát hành, thu hồi” |
| `kcs` KCS | Xem | tắt cả hai | san_xuat.py:1201 (+3) | thanh bên, AppShell | đúng | giữ |
| `kcs` KCS | Thao tác (kiểm, gửi nhập kho, đóng lệnh) | tắt cả hai | s/san_xuat/kcs.py:98 | KcsSoDoNhom.tsx:405 | đúng | giữ |
| `kcs` KCS | Đóng lệnh thiếu | tắt cả hai | s/san_xuat/dong_lenh.py:39 | không hỏi riêng | đúng | giữ |

### Sửa chữa & bảo dưỡng

| Dòng | Ô | Bản | Máy chủ gác (routers, services) | Giao diện | Tên và gợi ý | Đề nghị |
|---|---|---|---|---|---|---|
| `ky_thuat_may` Sửa chữa máy | Xem | SVN | ky_thuat_may.py:190 (+8) | SuaChuaMayPage.tsx:221 | đúng | giữ |
| `ky_thuat_may` Sửa chữa máy | Chỉnh sửa | SVN | tạo ky_thuat_may.py:240 (+1); sửa ky_thuat_may.py:249 (+5) | SuaChuaMayPage.tsx:227; SuaChuaMayPage.tsx:228 | đúng | giữ |
| `ky_thuat_may` Sửa chữa máy | Báo máy hỏng | SVN | ky_thuat_may.py:330 (+6) | SuaChuaMayPage.tsx:226 | đúng | giữ |
| `phieu_bao_tri` Phiếu bảo trì | Xem | SVN | ky_thuat_may.py:330 (+7) | thanh bên, AppShell | đúng | giữ |
| `phieu_bao_tri` Phiếu bảo trì | Chỉnh sửa | SVN | tạo ky_thuat_may.py:584; sửa ky_thuat_may.py:599 (+5) | PhieuBaoTriPage.tsx:109; PhieuBaoTriPage.tsx:108 | đúng | giữ |

### Thu mua

| Dòng | Ô | Bản | Máy chủ gác (routers, services) | Giao diện | Tên và gợi ý | Đề nghị |
|---|---|---|---|---|---|---|
| `yeu_cau_mua_hang` Yêu cầu mua hàng | Xem | cả hai | purchases.py:155 (+9) | KeHoachVatTuPage.tsx:38; KhoTonKhoPage.tsx:493 (+5 tệp) | đúng | giữ |
| `yeu_cau_mua_hang` Yêu cầu mua hàng | Chỉnh sửa | cả hai | tạo purchases.py:346; sửa purchases.py:371 (+2) | KhoTonKhoPage.tsx:493; NganHangThuongMai.tsx:50 (+3 tệp) | đúng | giữ |
| `thu_mua` Mua hàng | Xem | cả hai | purchases.py:155 (+28) | KhoTonKhoPage.tsx:1145 | đúng | giữ |
| `thu_mua` Mua hàng | Chỉnh sửa | cả hai | tạo purchases.py:816 (+1); sửa purchases.py:851 (+14); xóa purchases.py:866 | PurchaseRequestsPage.tsx:129; DepartmentPurchaseRequestsPage.tsx:578 (+1 tệp) | đúng | giữ |
| `thu_mua` Mua hàng | Thấy yêu cầu mua của mọi phòng (ô của `yeu_cau_mua_hang`) | cả hai | purchases.py:155 (+9) | KeHoachVatTuPage.tsx:38; KhoTonKhoPage.tsx:493 (+5 tệp) | đúng | giữ |
| `thu_mua` Mua hàng | Ghi đợt giao (ô của `kho`) | cả hai | kho_request.py:778 (+7) | KhoDeNghiPage.tsx:117; KhoPage.tsx:44 (+3 tệp) | đúng | giữ |
| `nha_cung_cap` Nhà cung cấp | Xem | cả hai | purchases.py:473 (+7) | AccountingPayablesPage.tsx:81; SuppliersPage.tsx:553 (+1 tệp) | đúng | giữ |
| `nha_cung_cap` Nhà cung cấp | Chỉnh sửa | cả hai | tạo purchases.py:636 (+1); sửa purchases.py:615 (+6) | SuppliersPage.tsx:92; SuppliersPage.tsx:93 | đúng | giữ |

### Kế toán

| Dòng | Ô | Bản | Máy chủ gác (routers, services) | Giao diện | Tên và gợi ý | Đề nghị |
|---|---|---|---|---|---|---|
| `ke_toan` Đơn mua hàng | Xem | cả hai | purchases.py:485 (+11) | thanh bên, AppShell | tên dòng trùng việc của Mua hàng | gỡ cả dòng (mục 249 của thiết kế) |
| `ke_toan` Đơn mua hàng | Chỉnh sửa | cả hai | không có | không hỏi riêng | Ô khóa xám, đúng là không gác gì | gỡ cùng dòng |
| `ke_toan` Đơn mua hàng | Duyệt đơn mua hàng | cả hai | purchases.py:920 (+2) | PurchaseDetailDrawer.tsx:83 | SAI tên: thực chất là hủy đơn đã gửi duyệt và gieo luồng ban đầu | chuyển thành thu_mua:cancel “Hủy đơn đã duyệt” |
| `phieu_chi` Phiếu chi | Xem | cả hai | accounting.py:797 (+23) | NganThuChi.tsx:173; BangCachGiao.tsx:37 (+7 tệp) | đúng | giữ |
| `phieu_chi` Phiếu chi | Chỉnh sửa | cả hai | tạo accounting.py:1065 (+6) | DonHangBanPage.tsx:1035; AccountingReceivablesPage.tsx:124 (+5 tệp) | đúng | giữ |
| `phieu_chi` Phiếu chi | Hủy phiếu chi | cả hai | accounting.py:1228 | PaymentVouchersPage.tsx:97 | đúng | giữ |
| `phieu_chi` Phiếu chi | Nút In phiếu chi | cả hai | không có | PaymentVouchersPage.tsx:98 | đúng, gợi ý đã nói chỉ ẩn nút | giữ |
| `cong_no_phai_tra` Công nợ phải trả | Xem | cả hai | accounting.py:186 (+11) | AccountingPayablesPage.tsx:79 | đúng | giữ |
| `cong_no_phai_tra` Công nợ phải trả | Chỉnh sửa | cả hai | không có | không hỏi riêng | Ô khóa xám, đúng là không gác gì | gỡ khỏi ma trận |
| `hoa_don_mua` Hóa đơn mua | Xem | cả hai | purchases.py:485 (+16) | AccountingPayablesPage.tsx:80; PaymentVouchersPage.tsx:102 | đúng | giữ |
| `hoa_don_mua` Hóa đơn mua | Chỉnh sửa | cả hai | tạo hoa_don_mua.py:136; sửa hoa_don_mua.py:153 (+2) | HoaDonMuaPage.tsx:47; HoaDonMuaPage.tsx:48 | đúng | giữ |
| `hoa_don_mua` Hóa đơn mua | Hủy hóa đơn mua | cả hai | hoa_don_mua.py:168 | HoaDonMuaPage.tsx:49 | đúng | giữ |
| `phieu_thu` Phiếu thu | Xem | cả hai | accounting.py:749 (+9) | DonHangBanPage.tsx:1054; AccountingReceivablesPage.tsx:125 (+1 tệp) | đúng | giữ |
| `phieu_thu` Phiếu thu | Chỉnh sửa | cả hai | tạo accounting.py:1392 (+8) | DonHangBanPage.tsx:196; AccountingReceivablesPage.tsx:122 (+3 tệp) | đúng | giữ |
| `phieu_thu` Phiếu thu | Hủy phiếu thu | cả hai | accounting.py:1582 | PaymentReceiptsPage.tsx:81 | đúng | giữ |
| `phieu_thu` Phiếu thu | Nút In phiếu thu | cả hai | không có | PaymentReceiptsPage.tsx:82 | đúng, gợi ý đã nói chỉ ẩn nút | giữ |
| `hoa_don_ban` Hóa đơn bán | Xem | cả hai | hoa_don_ban.py:65 (+4) | DonHangBanPage.tsx:982; AccountingReceivablesPage.tsx:128 (+1 tệp) | đúng | giữ |
| `hoa_don_ban` Hóa đơn bán | Chỉnh sửa | cả hai | tạo hoa_don_ban.py:113 (+3); sửa hoa_don_ban.py:153 | NganPhieu.tsx:126; HoaDonBanPage.tsx:65 (+1 tệp) | đúng | giữ |
| `hoa_don_ban` Hóa đơn bán | Hủy chứng từ bán | cả hai | hoa_don_ban.py:168 | HoaDonBanPage.tsx:67 | đúng | giữ |
| `cong_no_phai_thu` Công nợ phải thu | Xem | cả hai | accounting.py:259 (+4) | ThuTienHoaDon.tsx:109; PaymentReceiptsPage.tsx:85 | đúng | giữ |
| `cong_no_phai_thu` Công nợ phải thu | Chỉnh sửa | cả hai | không có | không hỏi riêng | Ô khóa xám, đúng là không gác gì | gỡ khỏi ma trận |
| `tk_ngan_hang` Tài khoản ngân hàng | Xem | cả hai | accounting.py:797 (+3) | PaymentVouchersPage.tsx:103; PaymentReceiptsPage.tsx:83 | đúng | giữ |
| `tk_ngan_hang` Tài khoản ngân hàng | Chỉnh sửa | cả hai | sửa accounting.py:843 (+5) | AccountingBankAccountsPage.tsx:84 | đúng | giữ |
| `tai_san` Tài sản & CCDC | Xem | tắt cả hai | tai_san.py:143 (+5) | thanh bên, AppShell | đúng | giữ |
| `tai_san` Tài sản & CCDC | Chỉnh sửa | tắt cả hai | tạo tai_san.py:176 (+2); sửa tai_san.py:151 (+4); xóa tai_san.py:313 | ChiTietDialog.tsx:110; DanhSachView.tsx:238 (+3 tệp) | đúng | giữ |

### Kho hàng

| Dòng | Ô | Bản | Máy chủ gác (routers, services) | Giao diện | Tên và gợi ý | Đề nghị |
|---|---|---|---|---|---|---|
| `kho` Yêu cầu nhập xuất | Xem | cả hai | kho_request.py:467 (+62) | khoShared.tsx:34; NganPhieu.tsx:129 | đúng | giữ |
| `kho` Yêu cầu nhập xuất | Thao tác (tạo yêu cầu) | cả hai | kho_request.py:778 (+7) | KhoDeNghiPage.tsx:117; KhoPage.tsx:44 (+3 tệp) | đúng | giữ |
| `kho` Yêu cầu nhập xuất | Tiếp nhận yêu cầu, lập phiếu | cả hai | tạo kho_request.py:875 (+15) | khoShared.tsx:34; KhoTonKhoPage.tsx:384 (+2 tệp) | đúng | giữ |
| `kho` Yêu cầu nhập xuất | Xem giá thành | cả hai | purchases.py:558 | KhoDeNghiPage.tsx:405; KhoYeuCauPage.tsx:183 | đúng | giữ |

### Báo cáo

| Dòng | Ô | Bản | Máy chủ gác (routers, services) | Giao diện | Tên và gợi ý | Đề nghị |
|---|---|---|---|---|---|---|
| `bao_cao_kinh_doanh` Báo cáo kinh doanh | Xem | cả hai | bao_cao_kinh_doanh.py:92 (+3) | thanh bên, AppShell | đúng | giữ |
| `bao_cao_kinh_doanh` Báo cáo kinh doanh | Chỉnh sửa | cả hai | không có | không hỏi riêng | Ô khóa xám, đúng là không gác gì | gỡ khỏi ma trận |
| `bao_cao_kho` Báo cáo kho | Xem | cả hai | kho_baocao.py:479 (+9) | thanh bên, AppShell | đúng | giữ |
| `bao_cao_kho` Báo cáo kho | Chỉnh sửa | cả hai | không có | không hỏi riêng | Ô khóa xám, đúng là không gác gì | gỡ khỏi ma trận |
| `bao_cao_kho` Báo cáo kho | Xem giá thành | cả hai | kho_voucher.py:686 (+1) | KhoBaoCaoPage.tsx:454 | đúng | giữ |
| `bao_cao_kho` Báo cáo kho | Khóa kỳ (chốt sổ) + tính giá kỳ | cả hai | kho_baocao.py:890 (+1) | KhoBaoCaoPage.tsx:457 | đúng | giữ |
| `bao_cao_cong_no` Báo cáo công nợ | Xem | cả hai | accounting.py:443 (+12) | thanh bên, AppShell | đúng | giữ |
| `bao_cao_cong_no` Báo cáo công nợ | Chỉnh sửa | cả hai | sửa accounting.py:630 (+1) | BaoCaoCongNoPage.tsx:187 | đúng | giữ |
| `bao_cao_thu_chi` Báo cáo thu chi | Xem | cả hai | catalog_base.py:261 (+5) | rebuildCatalogConfigs.tsx:1165 | đúng | giữ |
| `bao_cao_thu_chi` Báo cáo thu chi | Chỉnh sửa | cả hai | sửa bao_cao_thu_chi.py:92 | BaoCaoThuChiPage.tsx:114 | đúng | giữ |

### Cấu hình danh mục

| Dòng | Ô | Bản | Máy chủ gác (routers, services) | Giao diện | Tên và gợi ý | Đề nghị |
|---|---|---|---|---|---|---|
| `dm_thiet_bi`  | Xem | cả hai | catalog_base.py:261 (+14) | thanh bên, AppShell | đúng | giữ |
| `dm_thiet_bi`  | Chỉnh sửa | cả hai | tạo catalog_base.py:339 (+2); sửa catalog_base.py:339 (+2); xóa catalog_base.py:427 (+2) | không hỏi riêng | đúng | giữ |
| `dm_thiet_bi`  | Nhân bản | cả hai | catalog_base.py:443 | không hỏi riêng | đúng | giữ |
| `dm_cong_doan` Công đoạn gia công | Xem | cả hai | catalog_base.py:261 (+13) | thanh bên, AppShell | đúng | giữ |
| `dm_cong_doan` Công đoạn gia công | Chỉnh sửa | cả hai | tạo catalog_base.py:339 (+1); sửa catalog_base.py:339 (+2); xóa catalog_base.py:427 (+1) | không hỏi riêng | đúng | giữ |
| `dm_cong_doan` Công đoạn gia công | Nhân bản | cả hai | catalog_base.py:443 | không hỏi riêng | đúng | giữ |
| `dm_cong_doan` Công đoạn gia công | Xem giá | cả hai | cong_doan.py:51 | không hỏi riêng | đúng | giữ |
| `dm_don_vi`  | Xem | cả hai | catalog_base.py:261 (+8) | thanh bên, AppShell | đúng | giữ |
| `dm_don_vi`  | Chỉnh sửa | cả hai | tạo catalog_base.py:339 (+2); sửa catalog_base.py:339 (+3); xóa catalog_base.py:427 (+2) | không hỏi riêng | đúng | giữ |
| `dm_giay`  | Xem | cả hai | misa.py:140 (+15) | thanh bên, AppShell | đúng | giữ |
| `dm_giay`  | Chỉnh sửa | cả hai | tạo misa.py:154 (+2); sửa misa.py:154 (+4); xóa catalog_base.py:427 (+1) | không hỏi riêng | đúng | giữ |
| `dm_giay`  | Nhân bản | cả hai | catalog_base.py:443 | không hỏi riêng | đúng | giữ |
| `dm_giay`  | Xem giá | cả hai | vat_lieu_kho.py:379 | không hỏi riêng | đúng | giữ |
| `dm_vat_tu`  | Xem | cả hai | misa.py:140 (+15) | thanh bên, AppShell | đúng | giữ |
| `dm_vat_tu`  | Chỉnh sửa | cả hai | tạo misa.py:154 (+2); sửa misa.py:154 (+3); xóa catalog_base.py:427 (+1) | không hỏi riêng | đúng | giữ |
| `dm_vat_tu`  | Nhân bản | cả hai | catalog_base.py:443 | không hỏi riêng | đúng | giữ |
| `dm_thanh_pham`  | Xem | cả hai | catalog_base.py:261 (+2) | thanh bên, AppShell | đúng | giữ |
| `dm_thanh_pham`  | Chỉnh sửa | cả hai | tạo catalog_base.py:339 (+1); sửa catalog_base.py:339 (+2); xóa catalog_base.py:427 (+1) | không hỏi riêng | đúng | giữ |
| `hang_thuong_mai`  | Xem | HP | catalog_base.py:261 (+6) | thanh bên, AppShell | đúng | giữ |
| `hang_thuong_mai`  | Chỉnh sửa | HP | tạo catalog_base.py:339 (+1); sửa catalog_base.py:339 (+2); xóa catalog_base.py:427 (+1) | không hỏi riêng | đúng | giữ |
| `hang_thuong_mai`  | Nhân bản | HP | catalog_base.py:443 | không hỏi riêng | đúng | giữ |
| `hang_thuong_mai`  | Xem giá | HP | vat_lieu_kho.py:190 | không hỏi riêng | đúng | giữ |
| `khuon_be`  | Xem | cả hai | khuon_be.py:36 (+4) | thanh bên, AppShell | đúng | giữ |
| `khuon_be`  | Chỉnh sửa | cả hai | tạo catalog_base.py:339 (+1); sửa catalog_base.py:339 (+2); xóa catalog_base.py:427 (+1) | không hỏi riêng | đúng | giữ |
| `dm_kho_hang`  | Xem | cả hai | catalog_base.py:261 (+5) | thanh bên, AppShell | đúng | giữ |
| `dm_kho_hang`  | Chỉnh sửa | cả hai | tạo catalog_base.py:339 (+2); sửa catalog_base.py:339 (+3); xóa catalog_base.py:427 (+3) | không hỏi riêng | đúng | giữ |
| `dm_kcs_tieu_chi`  | Xem | tắt cả hai | san_xuat_kcs_tieu_chi.py:56 (+2) | thanh bên, AppShell | đúng | giữ |
| `dm_kcs_tieu_chi`  | Chỉnh sửa | tắt cả hai | tạo catalog_base.py:380; sửa san_xuat_kcs_tieu_chi.py:90 (+2); xóa catalog_base.py:456 | không hỏi riêng | đúng | giữ |
| `dm_xe`  | Xem | tắt cả hai | catalog_base.py:261 (+3) | thanh bên, AppShell | đúng | giữ |
| `dm_xe`  | Chỉnh sửa | tắt cả hai | tạo catalog_base.py:339 (+1); sửa catalog_base.py:339 (+2); xóa catalog_base.py:427 (+1) | không hỏi riêng | đúng | giữ |
| `xe_giao_hang`  | Xem | HP | catalog_base.py:261 (+3) | thanh bên, AppShell | đúng | giữ |
| `xe_giao_hang`  | Chỉnh sửa | HP | tạo catalog_base.py:380; sửa catalog_base.py:397 (+1); xóa catalog_base.py:427 (+1) | không hỏi riêng | đúng | giữ |
| `dm_muc_thu_chi`  | Xem | cả hai | catalog_base.py:261 (+2) | thanh bên, AppShell | đúng | giữ |
| `dm_muc_thu_chi`  | Chỉnh sửa | cả hai | tạo catalog_base.py:380; sửa catalog_base.py:397 (+1); xóa catalog_base.py:427 (+1) | không hỏi riêng | đúng | giữ |

### Nhân sự & Lương

| Dòng | Ô | Bản | Máy chủ gác (routers, services) | Giao diện | Tên và gợi ý | Đề nghị |
|---|---|---|---|---|---|---|
| `phong_ban` Phòng ban | Xem | cả hai | rbac.py:259 (+9) | thanh bên, AppShell | đúng | giữ |
| `phong_ban` Phòng ban | Chỉnh sửa | cả hai | tạo rbac.py:298 (+3); sửa rbac.py:339 (+7); xóa rbac.py:410 (+2) | UnitLevelsDialog.tsx:42; DepartmentsPage.tsx:120 (+4 tệp) | đúng | giữ |
| `phong_ban` Phòng ban | Đặt trưởng phòng | cả hai | r/rbac.py:390 | DepartmentsPage.tsx:155 | đúng | giữ |
| `phong_ban` Phòng ban | Đổi cấp trên (cây tổ chức) | cả hai | r/rbac.py:391 | DepartmentsPage.tsx:156 | đúng | giữ |
| `phong_ban` Phòng ban | Sửa ma trận phân quyền | cả hai | rbac.py:787 (+5) | DepartmentsPage.tsx:131 | đúng | giữ |
| `nhan_su` Hồ sơ nhân sự | Xem | cả hai | employees.py:380 (+12) | EmployeeDetailPanel.tsx:69; DepartmentsPage.tsx:161 | đúng | giữ |
| `nhan_su` Hồ sơ nhân sự | Chỉnh sửa | cả hai | tạo employees.py:325 (+2); sửa employees.py:325 (+9) | NhanSuPage.tsx:79; DepartmentsPage.tsx:158 (+3 tệp) | đúng | giữ |
| `nhan_su` Hồ sơ nhân sự | Xem lương & BHXH (dữ liệu nhạy cảm) | cả hai | s/duyet/loai/cap_nhat_ho_so.py:91 | EmployeeDetailPanel.tsx:63 | đúng | giữ |
| `nhan_su` Hồ sơ nhân sự | Sửa lương & BHXH | cả hai | s/duyet/loai/cap_nhat_ho_so.py:110 | EmployeeDetailPanel.tsx:61; NhanSuPage.tsx:81 (+1 tệp) | đúng | giữ |
| `nhan_su` Hồ sơ nhân sự | Đổi trạng thái nhân viên | cả hai | employees.py:246 | EmployeeDetailPanel.tsx:64 | đúng | giữ |
| `nhan_su` Hồ sơ nhân sự | Điều chuyển & đổi chức danh | cả hai | rbac.py:446 | EmployeeDetailPanel.tsx:65; DepartmentsPage.tsx:140 | đúng | giữ |
| `nhan_su` Hồ sơ nhân sự | Duyệt yêu cầu cập nhật | cả hai | employees.py:681 (+1) | NhanSuPage.tsx:80 | SAI: danh sách theo ô này, duyệt theo luồng | gỡ, danh sách đi theo Xem (mục 256) |
| `nhan_su` Hồ sơ nhân sự | Xuất Excel danh sách | cả hai | employees.py:277 | NhanSuPage.tsx:84 | đúng | giữ |
| `nhan_su` Hồ sơ nhân sự | Đặt lại mật khẩu | cả hai | rbac.py:680 | AccountTab.tsx:107 | đúng | giữ |
| `nhan_su` Hồ sơ nhân sự | Khóa / Mở tài khoản | cả hai | rbac.py:621 | AccountTab.tsx:108 | đúng | giữ |
| `nhan_su` Hồ sơ nhân sự | Thu hồi phiên | cả hai | rbac.py:694 | AccountTab.tsx:109 | đúng | giữ |
| `nhan_su` Hồ sơ nhân sự | Gán vai trò | cả hai | rbac.py:473 (+1) | AccountTab.tsx:106; DepartmentsPage.tsx:141 | đúng | giữ |
| `cham_cong` Chấm công | Xem | SVN | attendance.py:427 (+4) | HoSoCuaToiPage.tsx:86; EmployeeDetailPanel.tsx:58 | gợi ý dòng còn nhắc ô “Duyệt yêu cầu chỉnh công” | sửa gợi ý dòng |
| `cham_cong` Chấm công | Chỉnh sửa | SVN | tạo attendance.py:307 (+9); sửa attendance.py:327 (+6); xóa attendance.py:348 (+1) | ChamCongPage.tsx:75; ChamCongPage.tsx:79 | đúng | giữ |
| `cham_cong` Chấm công | Bảng công tháng | SVN | attendance.py:866 (+1) | ChamCongPage.tsx:82 | đúng | giữ |
| `cham_cong` Chấm công | Duyệt phiếu đi muộn / về sớm / nghỉ nửa buổi | SVN | late_early.py:248 (+9) | ChamCongPage.tsx:102 | SAI tên | đổi “Quản lý phiếu đi muộn, về sớm” (mục 252) |
| `cham_cong` Chấm công | Điểm chấm công | SVN | attendance.py:475 (+3) | ChamCongPage.tsx:71 | đúng | giữ |
| `cham_cong` Chấm công | Khai ca | SVN | attendance.py:295 (+5) | ChamCongPage.tsx:76; EmployeeDetailPanel.tsx:73 | đúng | giữ |
| `cham_cong` Chấm công | Lịch & Ngày lễ | SVN | calendar.py:79 (+5) | ChamCongPage.tsx:77 | đúng | giữ |
| `cham_cong` Chấm công | Xem Nhật ký chấm công | SVN | attendance.py:644 (+2) | ChamCongPage.tsx:86; EmployeeDetailPanel.tsx:546 | gợi ý dòng còn nhắc ô “Duyệt yêu cầu chỉnh công” | sửa gợi ý dòng |
| `cham_cong` Chấm công | Duyệt yêu cầu chỉnh công | SVN | attendance.py:1138 (+3) | ChamCongPage.tsx:90 | SAI tên | đổi “Xem yêu cầu chỉnh công” (mục 253) |
| `cham_cong` Chấm công | Duyệt máy chấm công | SVN | attendance.py:1240 (+4) | ChamCongPage.tsx:92 | tên thiếu: nút Duyệt còn đòi đang giữ việc duyệt | đổi “Quản lý máy chấm công” (mục 254) |
| `cham_cong` Chấm công | Xem ảnh chấm công, thu hồi ngày công | SVN | attendance.py:771 (+4) | LogsTab.tsx:50; EmployeeDetailPanel.tsx:71 | gợi ý dòng còn nhắc ô “Duyệt yêu cầu chỉnh công” | sửa gợi ý dòng |
| `cham_cong` Chấm công | Chấm bù / sửa công | SVN | attendance.py:992 (+3) | ChamCongPage.tsx:295 | đúng | giữ |
| `cham_cong` Chấm công | Chốt kỳ công / Mở lại kỳ | SVN | attendance.py:952 (+1) | ChamCongPage.tsx:296 | đúng | giữ |
| `nghi_phep` Nghỉ phép | Xem | SVN | leaves.py:209 (+4) | EmployeeDetailPanel.tsx:59 | gợi ý dòng còn nhắc ô “Duyệt đơn nghỉ phép” | sửa gợi ý dòng |
| `nghi_phep` Nghỉ phép | Chỉnh sửa | SVN | tạo leaves.py:248 | NghiPhepPage.tsx:39 | đúng | giữ |
| `nghi_phep` Nghỉ phép | Duyệt đơn nghỉ phép | SVN | leaves.py:321 (+9) | NghiPhepPage.tsx:30 | SAI tên: ô chỉ mở tab Tất cả đơn, lịch, hủy hộ; duyệt đi theo luồng | đổi “Quản lý đơn nghỉ” (mục 250) |
| `nghi_phep` Nghỉ phép | Huỷ đơn nghỉ của mình | SVN | leaves.py:333 (+2) | NghiPhepPage.tsx:43 | đúng | giữ |
| `nghi_phep` Nghỉ phép | Quản danh mục loại nghỉ | SVN | leaves.py:214 (+2) | NghiPhepPage.tsx:51 | đúng | giữ |
| `tang_ca` Tăng ca | Xem | SVN | overtime.py:322 (+1) | thanh bên, AppShell | gợi ý dòng còn nhắc ô “Duyệt phiếu tăng ca” | sửa gợi ý dòng |
| `tang_ca` Tăng ca | Chỉnh sửa | SVN | tạo overtime.py:199 (+4) | TangCaPage.tsx:72 | đúng | giữ |
| `tang_ca` Tăng ca | Duyệt phiếu tăng ca | SVN | overtime.py:281 (+11) | TangCaPage.tsx:63 | SAI tên: ô chỉ mở tab, lập hộ, hủy phiếu đã duyệt | đổi “Quản lý tăng ca” (mục 251) |
| `luong` Lương | Xem | SVN | payroll.py:724 (+4) | LuongPage.tsx:85; EmployeeDetailPanel.tsx:60 | đúng | giữ |
| `luong` Lương | Chỉnh sửa | SVN | tạo payroll.py:765 (+4); sửa payroll.py:426 (+50); xóa payroll.py:1403 | LuongPage.tsx:60; LuongPage.tsx:57 | đúng | giữ |
| `luong` Lương | Lương nhân viên | SVN | payroll.py:633 (+2) | LuongPage.tsx:79; EmployeeDetailPanel.tsx:80 | đúng | giữ |
| `luong` Lương | Bảng lương tháng | SVN | payroll.py:968 (+1) | LuongPage.tsx:78 | đúng | giữ |
| `luong` Lương | Chốt bảng lương / Mở lại kỳ | SVN | payroll.py:1044 (+3) | LuongPage.tsx:62 | đúng | giữ |
| `luong` Lương | Đánh dấu đã chi lương | SVN | payroll.py:1093 (+1) | LuongPage.tsx:69 | đúng | giữ |
| `luong` Lương | Xem cấu hình lương | SVN | payroll.py:426 (+18) | LuongPage.tsx:92; EmployeeDetailPanel.tsx:80 | đúng | giữ |
| `luong` Lương | Duyệt tạm ứng | SVN | payroll.py:881 | LuongPage.tsx:61 | SAI tên: mở tab, lập thay, hủy; duyệt đi theo luồng | đổi “Quản lý tạm ứng” (mục 255) |
| `luong` Lương | Xuất bảng lương / file chuyển khoản | SVN | payroll.py:821 (+2) | LuongPage.tsx:70; TamUngTab.tsx:74 | đúng | giữ |
| `noi_quy` Nội quy công ty | Xem | cả hai | noi_quy.py:77 (+1) | thanh bên, AppShell | đúng | giữ |
| `noi_quy` Nội quy công ty | Thao tác (thêm, xóa) | cả hai | tạo noi_quy.py:114; xóa noi_quy.py:141 | NoiQuyPage.tsx:87; NoiQuyPage.tsx:88 | đúng | giữ |

### Quản lý hệ thống

| Dòng | Ô | Bản | Máy chủ gác (routers, services) | Giao diện | Tên và gợi ý | Đề nghị |
|---|---|---|---|---|---|---|
| `quy_trinh_duyet` Quy trình duyệt | Xem | cả hai | duyet.py:105 (+18) | DepartmentsPage.tsx:1311 | đúng | giữ |
| `quy_trinh_duyet` Quy trình duyệt | Chỉnh sửa | cả hai | sửa duyet.py:115 (+9) | DepartmentsPage.tsx:1312; QuyTrinhDuyetPage.tsx:35 | đúng | giữ |
| `activity_log` Nhật ký | Xem | cả hai | rbac.py:136 (+1) | thanh bên, AppShell | đúng | giữ |
| `activity_log` Nhật ký | Chỉnh sửa | cả hai | không có | không hỏi riêng | SAI: bấm được mà máy chủ không hỏi | thêm vào O_CHET_DA_XAC_MINH |
| `activity_log` Nhật ký | Xuất CSV nhật ký | cả hai | rbac.py:180 | ActivityLogPage.tsx:314 | đúng | giữ |

## Việc phải sửa, xếp theo mức nặng

Nặng (chặn việc hoặc hiện sai người):

1. Vai mẫu chưa dùng được Phiếu giao hàng: thêm vai Trợ lý kinh doanh, cấp Khách trả hàng. `backend/app/seed.py`. DB đang chạy: người quản trị tự bật Khách trả hàng trên ma trận.
2. Danh sách báo giá ghi "người đang duyệt" theo ô `approve_exception` thay vì người đang giữ việc. `backend/app/repositories/quotation_repo.py:527-560`.
3. Chấm báo thanh bên của Báo giá, Nghỉ phép, Tăng ca, Đi muộn, Lương đi theo ô Duyệt. `backend/app/services/thong_bao_man.py`.

Vừa (cấp quyền dễ nhầm):

4. Làm mục đổi tên, gỡ ô của thiết kế, kèm sửa gợi ý dòng Chấm công, Nghỉ phép, Tăng ca. `frontend/src/components/PermissionMatrix.tsx`, `backend/app/deps.py`, `services/duyet/luong_ban_dau.py`, migration cho `thu_mua:cancel`.
5. Người được luồng chọn mà không có ô thì không thấy tab danh sách: sau khi đổi tên, quyết định tab đi theo ô hay theo việc đang giữ. `TangCaPage.tsx`, `ChamCongPage.tsx`, `LuongPage.tsx`, `NghiPhepPage.tsx`.
6. Xếp lịch: sửa gợi ý "Phát hành lịch", gỡ hoặc gắn lại cột Chỉnh sửa. `PermissionMatrix.tsx`, `routers/xep_lich.py`.
7. Cấp đủ cho vai mẫu: Kế hoạch SX thêm Giao lệnh (nếu vai này được giao lệnh), Trưởng bộ phận mua hàng thêm Hóa đơn mua; bỏ cấp ô của phân hệ đã tắt. `seed.py`.
8. Thêm khối "Vai này đang duyệt" trên trang vai. `PermissionMatrix.tsx` hoặc trang vai, `services/duyet`.

Nhẹ:

9. Khóa xám `activity_log` Chỉnh sửa. `backend/app/deps.py`.
10. Lập tạm ứng hộ: màn đòi thêm ô duyệt so với máy chủ. `LuongPage.tsx:244`.
11. Cần chủ quyết, chưa phải lỗi: tiền công thuê gia công có nên có ô xem riêng; Trưởng phòng KD có nên giữ "Sửa, hủy đơn đã chốt"; route chuyển sản xuất bằng `update` có nên đóng.

## Đã chốt (26/12/2026)

Các mục này thay cho phần "cần chủ quyết" ở trên; gói H1 làm theo đúng như sau.

1. Tab quản lý (Tất cả đơn, Tăng ca, Đi muộn, Tạm ứng, Chỉnh công, Máy chấm công) đi theo ô "Quản lý …". Người được luồng chọn mà không có ô thì duyệt ở Công việc và Hộp thư, không mở thêm tab. Nút Duyệt trong các tab đó chỉ hiện ở dòng người đang xem giữ việc, kể cả Máy chấm công.
2. Tiền công thuê gia công giữ như cũ, không thêm ô.
3. Vai mẫu Trưởng phòng KD và Giám đốc Kinh doanh bỏ "Sửa, hủy đơn đã chốt", vì kinh doanh chỉ thao tác đơn lúc còn nháp. Chỉ sửa seed, không đụng DB đang chạy.
4. Route `release-production` không màn nào có nút: đổi cổng sang ô "Sửa, hủy đơn đã chốt". Đơn đủ cọc vẫn tự chuyển như cũ, có test giữ đường này.

Chấm đỏ ở màn nghiệp vụ (Báo giá, Nghỉ phép, Tăng ca, Chấm công, Lương) gửi đích danh người đang giữ việc và mở được tab đơn chờ, không còn đi theo ô duyệt. Cột "Người duyệt" của danh sách báo giá lấy người đang giữ việc.

## Kiểm cuối bản Sao Việt Nhật, bước 1 (26/12/2026)

Cách kiểm: đối chiếu ma trận với mã (53 dòng, 157 ô, 1.144 đường), rồi gọi thử 1.137 đường bằng một tài khoản không bật ô nào, trên bản sao DB thử (SQLite). Đường luồng sự kiện `/api/quotations/events` không gọi, chỉ đọc mã.

### Lộ tiền

Không thấy đường nào trả tiền của người khác cho tài khoản không có ô. Giới hạn: DB thử ít dữ liệu, phạm vi "Của tôi" ở chấm công, nghỉ phép, tăng ca, tạm ứng kiểm bằng đọc mã.

Màn mới: Phiếu giao hàng bỏ số ở máy chủ theo ô xem tiền (danh sách, chi tiết, Excel, bản in). Công việc chỉ trả tiền cho người xem được chứng từ đích. Lượt chạy che theo từng loại. Tab Quy trình không có trường tiền (ý kiến là chữ tự gõ). Hộp thư chỉ trả tiền trên việc duyệt giao cho chính người đó, kể cả việc đã xử lý xong.

Phần đã ghi ở mục "Số tiền" (Thuê gia công, Mua hàng, Kế toán, Đơn bán: Xem là thấy tiền) vẫn vậy.

### Ô và nút, hai chiều

| Loại | Kết quả |
|---|---|
| Ô có trên ma trận mà không đường nào dùng | Không thấy thêm ngoài các ô đã ghi ở trên |
| Máy chủ đòi mà ma trận không bày | `phieu_thu:manage_status` (mục dưới); `don_hang_ban:request` (chỉ tính năng Hà Phương); `legacy_readonly:read` (đường đọc cũ, không ai có) |
| Chỉ giao diện hỏi | `phieu_chi:export`, `phieu_thu:export` (nút In), `quy_trinh_kinh_doanh:read` (mục thanh bên) |
| Nút hiện mà máy chủ chặn, nút ẩn mà máy chủ cho | 57 test canh (`test_giao_dien_khop_may_chu`, `test_o_quyen_*`, `test_ma_tran_quyen_khop_thanh_ben`, hai test phạm vi duyệt) đều qua |

Chiều nút mới dựa vào các test canh, chưa bấm từng nút; bước đăng nhập từng vai sẽ soi tiếp.

### Đường không có cổng mà trả dữ liệu

| Đường | Trả gì |
|---|---|
| Hồ sơ, chấm công, nghỉ phép, tăng ca, đi muộn, tạm ứng, phiếu lương dạng `…/me` | Của chính người đăng nhập |
| `…/summary`, `…/notify-summary`, `…/mark-seen`, thông báo, Hộp thư, việc duyệt, Phân việc | Số đếm và dòng của chính người đó |
| `GET /api/duyet/userOptions` | Tên người trong công ty, để chọn người duyệt |
| `GET /api/bien-cong-thuc`, `GET /api/danh-muc/dang-ky`, `GET /api/department-purchase-requests/can-create` | Tên biến công thức, danh sách danh mục, một cờ; không có tiền |
| `GET /api/quotations/events` | Cần đăng nhập; tin lọc theo quyền, chỉ mang mã chứng từ |

Qua được cổng vì ô cố định ai cũng có (Xem Lương, Chấm công, Nghỉ phép, Tăng ca, Nội quy): `GET /api/luong/periods` (trạng thái kỳ, không có tiền), `GET /api/luong/advances` (lọc theo phạm vi), `GET /api/xe` và file mẫu Excel. Danh sách xe mở cho mọi người vì cổng nhận cả ô Xem Lương; không có tiền, chỉ có biển số, tải trọng, mã mức khoán. Chờ quyết có bỏ vế "Xem Lương" hay không.

### Đường ghi không có cổng ở router

| Nhóm | Ai chặn |
|---|---|
| Ảnh đại diện, hồ sơ của mình, đánh dấu đã đọc, xóa tin | Chỉ đụng dữ liệu của mình |
| Duyệt, từ chối đơn chấm công, nghỉ, tăng ca, đi muộn, tạm ứng, cập nhật hồ sơ, máy chấm công, đơn mua, việc duyệt | Service, theo người giữ việc hoặc phạm vi |
| Ngưỡng tồn, xóa và nhập Excel hàng tồn | Kiểm ô của đúng kho ngay đầu hàm |
| Ảnh và đơn vị chuyển đổi của mặt hàng | Kiểm ô Sửa của danh mục đó |
| Nhận về gia công, chia việc và nhận việc | Service |
| `POST /api/accounting/sales-invoices` | Đã đóng (410) |

Nhóm do service chặn: đọc mã thấy quyền được truyền xuống; lượt gọi thử dùng thân rỗng và mã 1 nên không chứng minh được gì thêm.

### Ô "Đã thu" của Phiếu thu

Máy chủ hỏi `phieu_thu:manage_status` (`POST …/payment-receipts/{id}/mark-received`), giao diện cũng hỏi để hiện nút, ma trận không bày ô. Gỡ ô ngày 27/08 vì phiếu thu lập ra là đã thu; nay không đường nào tạo phiếu ở trạng thái chờ, nên nút chỉ hiện với phiếu cũ còn chờ. Đã quyết 26/12: giữ nguyên, không bày lại ô. Lý do: phiếu thu lập ra là đã thu nên nút chỉ còn ý nghĩa với phiếu cũ đang chờ. Trong vai mẫu, hai vai còn bấm được là Giám đốc và Kế toán tổng hợp (vai nào trên DB đang chạy còn mang ô này thì vẫn bấm được).

### Lỗi đã sửa

`GET /api/attendance/adjust-requests/{id}` và `GET /api/attendance/devices/{id}` trả lỗi 500 cho người không được xem đơn, vì hàm xét quyền đi tìm loại "hủy đơn" không tồn tại. Nay trả 404 (`tests/test_mo_don_nguoi_ngoai.py`). Ai xem được thì không đổi.

## Đi từng vai trên trình duyệt, đợt 1 (26/12/2026)

Cách thử: mã đã commit ở `54212542`, SQLite tạm seed dữ liệu mẫu, vai mẫu, không tích thêm ô. Đăng nhập thật bằng từng vai, bắt mọi lượt gọi trả lỗi ở sự kiện response. Ảnh ở `.tham-khao-qt-mold/anh-cua-minh/quyen/`.

| Vai | Mục | Thấy gì | Đúng hay lệch |
|---|---|---|---|
| Thợ SX | Màn của 5 tổ | Máy chủ trả 403 khi tải danh sách người hỗ trợ cho người chỉ có ô Xem | Lệch, đã sửa: chỉ hỏi khi ghi được việc đang mở; bấm lại không còn 403 |
| Thợ SX | Thanh bên | Hộp thư, Công việc, Hồ sơ, 4 màn sản xuất và kế hoạch, 5 tổ, Sửa chữa máy, nhân sự của mình | Chờ quyết: thấy cả 5 tổ và các màn Lệnh sản xuất, Theo dõi, Kế hoạch vật tư, Xếp lịch |
| Thợ SX | Lệnh sản xuất, Hồ sơ lệnh sản xuất | Mở được, bảng trống (dữ liệu mẫu chưa có lệnh đã phát) | Đúng quyền |
| Thợ SX | Xin nghỉ phép, Gửi phiếu tăng ca, ngăn phiếu sửa chữa, ngăn Theo dõi | Mở được, không 403 | Đúng |
| Thợ SX | Tiền | Màn và JSON không có đơn giá, thành tiền, lương của người khác | Đúng |
| Tổ trưởng SX | Thiết bị & Máy móc | Chỉ có ô Xem mà ngăn vẫn hiện "Lưu thay đổi", bấm thì 403 | Lệch, đã sửa: chỉ còn "Đóng" (áp cho mọi danh mục chỉ xem) |
| Tổ trưởng SX | Màn của 5 tổ | 403 người hỗ trợ như thợ | Lệch, đã sửa |
| Tổ trưởng SX | Chấm công | "Tài khoản của bạn chưa được cấp quyền chấm công" | Chờ quyết: vai mẫu có Xem và duyệt đi muộn, không có ô Chỉnh sửa |
| Tổ trưởng SX | Tổ mình | Không ghi sản lượng, xác nhận hay làm kho được | Chờ quyết: vai mẫu không bật ô Giao việc, Xác nhận, Kho trên dòng tổ nào |
| Tổ trưởng SX | Yêu cầu mua hàng, Yêu cầu nhập xuất, Nghỉ phép, Tăng ca, Báo dừng máy | Nút chính mở được, không 403 | Đúng |
| Tổ trưởng SX | Tiền | Màn và JSON không có đơn giá, thành tiền | Đúng |
| Trưởng phòng HCNS | Thanh bên | Nhân sự, chấm công, nghỉ, tăng ca, lương, nội quy, nhật ký | Đúng |
| Trưởng phòng HCNS | Thêm nhân viên, Nhập Excel, các tab Chấm công và Lương, Khởi tạo bảng lương, ngăn hồ sơ | Không 403; thấy số lương theo ô Xem lương | Đúng |
| Trưởng phòng HCNS | Nhật ký | Báo có dòng bị ẩn vì không có quyền xem màn sinh ra chúng | Đúng thiết kế |
| NV Sales | Thanh bên | Kinh doanh, Hồ sơ lệnh, Theo dõi, Báo cáo kinh doanh, nhân sự của mình | Đúng; chờ quyết việc có Phiếu giao hàng (chỉ xem) trong khi Trưởng phòng không có |
| NV Sales | Đơn hàng bán, đơn đã chốt | Chỉ có các tab và đường dẫn báo giá, không nút sửa, hủy | Đúng |
| NV Sales | Phiếu giao hàng | Danh sách trống, không nút lập phiếu | Đúng |
| NV Sales | Tính giá, Báo giá, Khách hàng, Báo cáo | Lập phiếu tính giá, Báo giá mới, Tạo khách hàng, ngăn khách mở được, không 403 | Đúng |
| Trưởng phòng KD | Thanh bên | Như Sale, không có Phiếu giao hàng | Chờ quyết (xem dòng NV Sales) |
| Trưởng phòng KD | Đơn đã chốt và đơn nháp | Đã chốt chỉ xem; nháp có Sửa, Hủy đơn, Gia hạn, Chốt (khóa) | Đúng |
| Trưởng phòng KD | Điều chuyển, Tạo khách hàng, Xuất Excel báo cáo, chi tiết báo giá | Mở và tải được, không 403 | Đúng |

Về tiền: ô "Xem tiền" trên ma trận chỉ có ở Phiếu giao hàng, nên giá bán ở Đơn hàng bán, Khách hàng, Báo cáo kinh doanh đi theo ô Xem của màn.

Chưa kiểm được: Công việc và Hộp thư của cả năm vai đều trống trên dữ liệu mẫu nên chưa mở thử được việc nào; tab Vai trò của Phòng ban chưa bấm.

Chờ quyết (thêm hoặc bớt quyền, chưa sửa):

1. Thợ và Tổ trưởng thấy màn của cả 5 tổ.
2. Tổ trưởng SX không tự chấm công được.
3. Tổ trưởng SX không ghi được sản lượng ở tổ mình với vai mẫu.
4. NV Sales xem được Phiếu giao hàng còn Trưởng phòng KD thì không.

### Đã quyết sau đợt 1

Chỉ sửa vai mẫu, không viết migration, không đụng vai đang chạy.

1. Thợ và Tổ trưởng thấy cả 5 tổ: giữ. Vai mẫu dùng chung cho mọi tổ, quản trị bỏ tích tổ khác khi chia vai theo tổ.
2. Tổ trưởng tự chấm công được: đã sửa vai mẫu (`86630802`).
3. Tổ trưởng không ghi được sản lượng: giữ, vì vai mẫu không biết tổ nào là của họ, bật là ghi được cả 5 tổ. Người lập vai phải tích Thực hiện, Giao việc, Xác nhận ở dòng tổ của từng tổ trưởng.
4. Trưởng phòng KD xem được Phiếu giao hàng ở phạm vi phòng, không có Thao tác: đã sửa vai mẫu (`86630802`). Sale mẫu không có Xem tiền nên không thêm.

## Đi từng vai trên trình duyệt, đợt 2 (26/12/2026)

Mã đã commit ở `86630802`, SQLite tạm, vai mẫu, không tích thêm ô. Để Công việc và Hộp thư có dữ liệu, máy thử được khai thêm: tài khoản Trợ lý, phân việc theo vai, thành phẩm đã nhập kho, đơn mua chờ duyệt và đã duyệt có cọc, đơn xin nghỉ chờ duyệt.

| Vai | Mục | Thấy gì | Đúng hay lệch |
|---|---|---|---|
| Trợ lý KD | 13 mục thanh bên | Mở được, không 403 | Đúng |
| Trợ lý KD | Đơn đã chốt | Chỉ xem, thêm nút Lập phiếu giao hàng | Đúng |
| Trợ lý KD | Công việc | Nhận việc, lập và xác nhận được PGH0001, phiếu sang Chờ kho xuất | Đúng quyền |
| Trợ lý KD | Ngăn khách hàng | Có nút "Sửa thông tin" dù chỉ có ô Xem | Lệch, đã sửa: ẩn nút |
| Thủ kho | 26 mục thanh bên | Mở được, không 403 | Đúng |
| Thủ kho | Công việc, Hộp thư | Nhận việc, lập phiếu xuất và ghi sổ được; tin mở đúng chỗ | Đúng quyền, xem mục chờ quyết 1 |
| Thủ kho | Giấy, Vật tư khác | Thấy và sửa được đơn giá danh mục | Chờ quyết (mục 2) |
| Thu mua | 13 mục thanh bên | Mở được, không 403 | Đúng |
| Thu mua | Công việc "Đặt mua" | Nhận việc, sang Mua hàng, lập đơn mở được | Đúng |
| Thu mua | Hộp thư, tin "Có việc chờ nhận" của việc đã xong | Màn báo "Không thấy việc này" (404) | Lệch, chưa sửa (mục 4) |
| Kế toán tổng hợp | 21 mục thanh bên | Mở được, không 403 | Đúng |
| Kế toán tổng hợp | Ngăn nhà cung cấp | Có "Lưu" và "Ngừng hợp tác" dù chỉ có ô Xem | Lệch, đã sửa: chỉ còn "Đóng" |
| Kế toán tổng hợp | Công việc, Duyệt, Hộp thư | Lập được phiếu chi từ việc; đơn xin nghỉ và việc lập hóa đơn mở được | Đúng |
| Kế toán tổng hợp | Tài khoản ngân hàng | Tạo được tài khoản mới | Chờ quyết (mục 3) |
| Giám đốc | 58 mục thanh bên, ngăn một dòng | Không 403 | Đúng |
| Giám đốc | Phòng ban, tab Vai trò & Quyền | Mở vai, thấy ma trận và các nút | Đúng |
| Giám đốc | Công việc, Hộp thư | Đơn xin nghỉ mở được, có Duyệt và Từ chối | Đúng |
| Mọi vai không tải được nội quy | Nội quy công ty, bảng rỗng | Câu nhắc bấm "Thêm tài liệu" mà không có nút | Lệch, đã sửa câu chữ |

Chưa kiểm: chưa bấm Duyệt hay Từ chối; ở mỗi mục chỉ bấm một phần nút chính, không phải mọi nút.

Đã quyết sau đợt 2:

1. Thủ kho mẫu ghi sổ được phiếu kho: giữ, vận hành đã bỏ tách lập và ghi sổ. Đã sửa ghi chú cũ ở `seed.py`.
2. Thủ kho mẫu thấy và sửa đơn giá Giấy, Vật tư khác: giữ. Xem mục cân nhắc khi lập vai.
3. Tạo tài khoản ngân hàng bằng ô Thao tác: giữ, ma trận chỉ có một công tắc cho cả tạo và sửa; mô tả ô đã ghi "thêm, sửa, ngừng dùng". Đã sửa ghi chú ở `seed.py`.
4. Tin việc đã xong dẫn vào màn "Không thấy việc này" (chỉ người làm và người chia việc xem được việc đã đóng): giao người khác sửa.
5. Đơn không có địa chỉ giao thì không xác nhận được phiếu giao dù đã gõ địa chỉ trên phiếu (`delivery_service._noi_nhan` lấy địa chỉ của đơn trước): giao người khác sửa.

### Quản trị cân nhắc khi lập vai

- Thủ kho mẫu có toàn quyền ba danh mục kho nên thấy và sửa được đơn giá. Không muốn thì tắt Thao tác của Giấy, Vật tư khác ở vai Thủ kho.

## Hà Phương

Rà trên mã đã commit `f4fe9bc3` của Hà Phương (26/12), máy thử SQLite dựng riêng, đúng bộ phân hệ bật tắt trong `docker-compose.yml`.

### Ô quyền, máy chủ và nút

Đối chiếu ma trận đang hiện với chỗ gác ở máy chủ, chỉ phân hệ đang bật. Các ô riêng của Hà Phương (Báo giá thương mại, Đơn hàng thương mại, Phiếu giao hàng, Xe giao hàng, Hàng thương mại, Sản xuất tại xưởng, chuyển kho hai bước, lọc theo liên hệ) đều có chỗ gác, nút ở giao diện hỏi cùng ô.

| Chỗ lệch | Chi tiết | Xử lý |
|---|---|---|
| `POST /api/giao-hang-hp/xuat-hang` gác bằng `don_hang_ban:request` | Ma trận đã ẩn ô đó, giao diện không còn gọi đường này. Trong vai mẫu chỉ Giám đốc giữ ô | Chưa sửa: route giao hàng đang người khác giữ. Nên gỡ cả đường |
| Ghi chú ô "Tiếp nhận yêu cầu, lập phiếu" của Yêu cầu nhập xuất | Vẫn ghi chuyển kho là cộng ngay, không có bước kho nhận; nhắc ô ở "Đơn hàng bán". Hà Phương chuyển hai bước, có người quản lý kho, ô nằm ở Đơn hàng thương mại | Đã sửa ở Hà Phương, commit `e14f463b` |

### Số tiền

Gọi thật bằng tài khoản dò: có Xem mọi dòng trừ Phiếu chi, Phiếu thu, hai Công nợ, hai Hóa đơn, hai Báo cáo thu chi và công nợ, Tài khoản ngân hàng, Lương; không ô chi tiết nào. Quét các đường đọc (GET), so với tài khoản quản trị trên cùng dữ liệu có đơn thương mại, phiếu giao có cước, nhập kho có giá và một lượt chuyển kho.

| Đường | Người không có ô xem tiền |
|---|---|
| Phiếu giao hàng: danh sách, chi tiết, bản in, sổ kho, nhật ký, file Excel | không thấy tiền |
| Cách giao của đơn, lần giao mới nhất | không thấy cước |
| Cước chờ chi | 403 |
| Kho: phiếu, yêu cầu, báo cáo dòng và nhập xuất tồn, file Excel phiếu nhập | không thấy giá vốn |
| Kho: xuất Excel hàng tồn của một kho | 403 |
| Danh mục Hàng thương mại | không thấy giá bán |
| Báo giá thương mại | không thấy lãi; giá bán thì thấy |
| Công nợ phải thu lọc theo liên hệ | 403 |

Vẫn thấy tiền chỉ với ô Xem, đúng thiết kế chung với Sao Việt Nhật (không có ô xem tiền riêng): đơn hàng và báo giá (giá bán, cọc đã thu), danh sách hóa đơn bán của một đơn, Khách hàng (doanh số, công nợ), Báo cáo kinh doanh, Mua hàng, bảng giá nhà cung cấp, tổng giá vốn ở phiếu tính giá.

Lỗi gặp khi dò, chưa sửa: `GET /api/kho/bao-cao/nxt/export.xlsx` trả 500 với người không có ô xem giá thành (quản trị tải được). `_build_nxt_xlsx` trong `routers/kho_baocao.py` cộng dồn số tiền đã bị che thành `None`. Có ở cả Sao Việt Nhật. Không lộ số, nhưng người đó không tải được file.

Chưa kiểm: phản hồi của đường ghi (POST, PUT), đường đẩy sự kiện, đường tải tệp, và đường đọc cần tham số riêng mà phép quét không đoán được. Chưa đăng nhập thử từng vai (lượt sau).


## Sau lượt rà Hà Phương: xuất Excel kho và đi từng vai (26/12/2026)

### Xuất Excel kho

Lỗi 500 của bản Nhập xuất tồn đã sửa ở Sao Việt Nhật (commit 457691f3): người không có ô xem giá thành tải được tệp, tệp chỉ còn các cột Số lượng. Chưa gộp sang Hà Phương.

Các đường xuất khác đã tải thử bằng tài khoản không có ô xem tiền nào đều không lỗi: phiếu kho nhập và xuất, chuyển kho, mẫu Excel các danh mục, Kế hoạch vật tư, Khách hàng, Hồ sơ nhân sự, mẫu vật tư nhà cung cấp. Ba tệp phiếu kho (nhập, xuất, chuyển kho) là mẫu nhập MISA cố định cột, nên người không xem giá vẫn thấy tiêu đề Đơn giá và Thành tiền với ô trống. Giữ nguyên để tệp còn nhập được vào MISA; muốn bỏ cột thì chủ quyết.

### Đi từng vai ở Hà Phương

Máy thử dựng từ mã đã commit, dữ liệu mẫu. Đã đăng nhập Trợ lý, Sale, Trưởng phòng kinh doanh, Nhân viên mua hàng, Trưởng bộ phận mua hàng, Thủ kho, Quản lý kho, Kế toán bán hàng, Kế toán tổng hợp, Giám đốc, tổ trưởng tổ in, thợ tổ in. Mỗi vai mở hết mục trên thanh bên và bấm nút tạo ở màn việc hằng ngày: không mục nào lỗi, không nút nào ra 403. Ảnh ở `.tham-khao-qt-mold/anh-cua-minh/quyen/hp/`.

Duyệt và Từ chối trong Hộp thư chạy đúng ở Trưởng phòng kinh doanh (báo giá), tổ trưởng, Trưởng bộ phận mua hàng, Quản lý kho, Kế toán tổng hợp, Giám đốc (cập nhật hồ sơ). Trợ lý, Sale, Thủ kho, Kế toán bán hàng, thợ không được giao việc duyệt. Để có đơn chờ duyệt, trên máy thử đã khai trưởng đơn vị cho các phòng và hạ ngưỡng duyệt báo giá.

### Tiền ở phản hồi đường ghi

Gọi bằng tài khoản có ô ghi nhưng không có ô xem tiền. Phiếu yêu cầu và phiếu kho, đánh dấu lên xe: không trả tiền. Các đường ghi Phiếu giao hàng đều trả qua cùng một hàm đã che theo ô xem giá. Báo giá thương mại, đơn thương mại, bán nhanh trả giá bán (đúng thiết kế: xem được đơn thì xem được giá bán), không trả giá vốn hay lãi.

Chưa kiểm: đường đẩy sự kiện, đường tải tệp đính kèm, đường xuất hàng của đơn thương mại, tạo và sửa phiếu giao hàng bằng lời gọi thật (mới đọc mã).

### Chủ cần quyết

| Việc | Hiện trạng với vai mẫu |
| --- | --- |
| Ai dùng Sản xuất tại xưởng | chỉ Giám đốc; tổ trưởng, thợ, Kế hoạch, Quản lý sản xuất không có chỗ ghi sản lượng |
| Ai dùng Báo giá thương mại, Đơn hàng thương mại, Hàng thương mại | chỉ Giám đốc; Sale và Trưởng phòng kinh doanh không thấy |
| Trưởng đơn vị của Kinh doanh, Kho, Kế toán, Mua hàng, Giao hàng | để trống nên đơn của các phòng này không tìm được người duyệt cho tới khi quản trị khai |
| Đơn giá ở danh mục Giấy | Thủ kho và Quản lý kho thấy vì có ô Xem danh mục |

Không sửa mã hay quyền ở Hà Phương trong lượt đi vai này. Chưa thấy lỗi giao diện trong phần quyền.

### Vai mẫu theo phân hệ (chỉ máy dùng dữ liệu mẫu)

Sửa trong `app/seed.py`. Phân hệ tắt thì `seed_roles` bỏ qua các dòng này nên Sao Việt Nhật y nguyên. Không có migration, quyền của cơ sở dữ liệu đang chạy có `SEED_DEMO=false` không đổi; máy chạy `SEED_DEMO=true` thì vai mẫu được ghi lại mỗi lần khởi động như trước.

| Phân hệ | Vai mẫu | Ô được cấp |
| --- | --- | --- |
| Sản xuất tại xưởng | Tổ trưởng SX, Thợ SX | Xem, Điều hành, Ghi sản lượng. Có Điều hành vì chỉ ghi được cho việc đã Bắt đầu. Không có Xin vật tư |
| Sản xuất tại xưởng | Quản lý sản xuất, Kế hoạch SX | Xem |
| Thương mại | NV Sales, Trưởng phòng KD | Báo giá và đơn thương mại cùng mức với báo giá, đơn sản xuất (Của tôi, Phòng); Hàng thương mại: Xem, thấy giá |
| Thương mại | Trợ lý kinh doanh | Xem đơn thương mại (Tất cả); ô Phiếu giao hàng đã có sẵn |

Đã chốt (26/12/2026):

- Đơn thương mại đã chốt theo đúng luật đơn sản xuất: hủy đi ô "Sửa, hủy đơn đã chốt" ở dòng Đơn hàng thương mại. Đơn nháp vẫn đi ô Chỉnh sửa, nên Xuất ngay ở quầy không đổi. Migration `0549_o_don_thuong_mai_da_chot` chép ô này cho vai đang có Chỉnh sửa để không ai mất quyền trên cơ sở dữ liệu đang chạy; quản trị tự bỏ tích ở vai kinh doanh.
- Ô "thấy giá" của Hàng thương mại hiện cả giá nhập gần nhất: giữ như đã cấp.
- Giám đốc Kinh doanh có các mục thương mại cùng mức với đơn sản xuất của chính vai đó. NV Sales, Trưởng phòng Kinh doanh và Giám đốc Kinh doanh đều không có ô "Sửa, hủy đơn đã chốt"; chỉ vai quản trị Giám đốc có sẵn.

### Phải khai trước khi dùng

Trưởng đơn vị của Kinh doanh, Kho, Kế toán, Mua hàng, Giao hàng (màn Phòng ban). Để trống thì đơn của các phòng này không gửi duyệt được ở những bước "Trưởng đơn vị"; lỗi chỉ hiện lúc gửi. Màn Quy trình duyệt chưa cảnh báo trước trên thẻ bước hay tab Trạng thái, mới có chữ "Chưa khai trưởng" trong ô chọn đơn vị.

## Kiểm cuối ma trận quyền (26/12/2026, bước 3b)

Hai bản, vai mẫu, dữ liệu mẫu trên máy thử SQLite.

### Đối chiếu hai chiều

`tests/test_o_quyen_hai_chieu.py` quét cả `require_*`, `authz.can(...)` trong thân hàm, `can(...)` ở giao diện và thanh bên. Một ô lệch được giữ: `phieu_thu:manage_status` (nút Đã thu cho phiếu cũ còn chờ, điều phối chốt 26/12 không bày lại). Không có ô bày ra mà không đâu hỏi, ngoài các ô đã khóa xám.

### Đường đẩy sự kiện, tệp đính kèm, xuất hàng, phiếu giao

- Đẩy sự kiện (đọc mã): mọi lượt gửi đều có lọc theo màn, tổ hoặc người nhận; không tin nào mang số tiền.
- Tệp đính kèm: phải đăng nhập, có ô Xem của màn chứa tệp, và (bước 3c) mở được chính bản ghi. Khách hàng, báo giá, đơn bán cả thương mại, chuyến giao lọc theo phạm vi như route chi tiết; ảnh minh họa mà bản sao báo giá dùng lại thì người mở được bản sao vẫn xem được. Bản ghi đã xoá thì chỉ người phạm vi Tất cả mở được tệp sót. Người đã gửi hay đã giữ việc duyệt báo giá, đơn mua mở được tệp của đúng chứng từ đó dù ngoài phạm vi hay không có ô Xem, cùng luật với route chi tiết; các loại còn lại trong Quy trình duyệt (cập nhật hồ sơ, chỉnh công, đi muộn, tạm ứng, nghỉ phép, tăng ca, phiếu giao hàng, máy chấm công) không lưu tệp nào. Thư mục `giao-hang` vẫn gác bằng ô `giao_hang` vì route chuyến giao còn mở theo ô này dù phân hệ tắt (chỉ các route khoán km bị chặn), và không màn nào khác liệt kê tệp của chuyến. Test: `tests/test_tep_theo_pham_vi.py`.
- Xuất hàng đơn thương mại và lập, sửa, xác nhận phiếu giao (gọi thật, `tests/test_quyen_xuat_hang_phieu_giao.py`): thiếu ô hoặc ngoài phạm vi đều bị chặn; phản hồi xuất hàng không mang giá vốn. Đơn thương mại xuất hàng theo ô Chỉnh sửa, ghi sổ cần thêm ô của kho.

### Tiền theo từng vai mẫu

Đăng nhập cả 33 vai, gọi 579 đường đọc ở mỗi bản, dò trường tiền trong JSON. Không thấy đường nào trả tiền trái luật đang chạy (Xem đơn, mua hàng, kế toán là thấy tiền; kho và danh mục theo ô xem giá). Ba chỗ nên biết:

- Ghi chú công đoạn là chữ tự gõ, dữ liệu mẫu có ghi đơn giá trong đó nên người không có ô xem giá vẫn đọc được.
- Thủ kho và Quản lý kho được cấp Xem giá ở danh mục Giấy.
- Dữ liệu mẫu không có đơn thương mại, thuê gia công, phiếu giao nên phép dò không phủ số liệu của ba mảng này (đã phủ bằng test riêng và lượt rà trước).

### Dò tiền bù: đơn thương mại, phiếu giao, thuê gia công, hóa đơn (bước 3c)

Chạy trên bản chép hai cơ sở dữ liệu thử có số liệu (Hà Phương: 9 đơn thương mại, 3 phiếu giao; SVN: 52 đơn, 13 phiếu giao), quyền đặt lại đúng vai mẫu hiện tại, mỗi bản 23 vai, khoảng 90 mẫu đường, mỗi mẫu gọi vài mã. Không thấy đường nào trả tiền trái luật đang chạy.

| Vai | Đường đọc | Trường tiền thấy được | Kết luận |
| --- | --- | --- | --- |
| Kế toán bán hàng, Trợ lý kinh doanh | Phiếu giao hàng (chi tiết, dữ liệu in, hàng của đơn) | đơn giá, thành tiền, tiền đã ghi, tiền cước | Đúng: ô xem tiền của phiếu. Giám đốc Kinh doanh, Trưởng phòng KD, hai vai Giao hàng không thấy |
| Kế toán tổng hợp (Hà Phương) | Cách giao của đơn, cước chờ chi | tiền cước | Đúng: tiền cước gác bằng ô Xem Phiếu chi |
| Kế toán bán hàng, Kế toán tổng hợp | Hóa đơn bán, đơn chờ thu | số tiền, đơn giá, còn nợ | Đúng: việc của kế toán |
| Kế toán tổng hợp, Nhân viên và Trưởng bộ phận mua hàng | Hóa đơn mua | đơn giá, thành tiền, tổng tiền | Đúng: ô Xem hóa đơn mua |
| Vai có ô Xem đơn (Kinh doanh, hai vai Kế toán, Quản lý giao hàng) | Đơn hàng, hóa đơn của đơn, đơn của khách | tổng giá trị, cọc, đơn giá dòng | Đúng theo luật Xem đơn là thấy tiền. Quản lý giao hàng đã có ô này từ trước: chữ "không thấy tiền" ở quyết định chỉ áp cho ô Phiếu giao hàng vừa thêm |
| Chỉ Giám đốc | Xuất hàng đơn thương mại | giá vốn | Đúng |

#### Thuê gia công

Dựng trên bản chép SVN ba việc: chưa đặt nhà, đang ở ngoài, đã nhận về (đơn giá 613). Dò bằng Giám đốc, Thủ kho, ba vai Kế toán, Tổ trưởng, Thợ, Kế hoạch SX ở phòng Sản xuất, và Tổ trưởng, Thợ của tổ bước sau. Hà Phương tắt phân hệ này.

| Vai | Thấy tiền gia công ở | Vì ô nào |
| --- | --- | --- |
| Giám đốc, Kế hoạch SX | Danh sách việc, chi tiết việc, hộp Nhận về, Chờ trả tiền (đơn giá, tiền công) | Xem Thuê gia công |
| Kế toán tổng hợp | Chờ trả tiền (đơn giá) | Xem Phiếu chi |
| Tổ trưởng SX của tổ bước sau | Trước lượt này: đơn giá trong phản hồi hộp Nhận về, dù màn không hiện. Nay không còn | Xác nhận sản lượng ở dòng tổ, không có ô Xem Thuê gia công |
| Thủ kho, Kế toán bán hàng, Kế toán kho, Tổ trưởng và Thợ khác | Không thấy. Trạng thái gia công nhìn từ lệnh không trả trường tiền | |

Đã sửa: `GET /api/thue-gia-cong/viec/nhan-ve/moi` bỏ đơn giá với người không có ô Xem Thuê gia công. Ngoại lệ 27/09 (tiền gia công không gác ô xem giá) chỉ nói về người xem được màn. Test: `tests/test_tgc_thao_tac.py`.

### Vai mẫu lưu không đổi

`tests/test_vai_mau_luu_khong_doi.py`: cả 33 vai ở cả hai bản mở rồi Lưu, quyền y nguyên. Đã sửa: quyền ở dòng tổ cha được đẩy xuống tổ lá ngay lúc seed; Chấm công, Nghỉ phép, Tăng ca khai đủ như máy chủ ép. Trên SQLite các cột quyền chi tiết từng mặc định thành chữ `'false'` (đọc ra là bật) làm máy thử hiện thừa quyền; Postgres không bị.

### Vai mẫu đã đổi (bước 3c, điều phối chốt 26/12/2026)

Chỉ máy dùng dữ liệu mẫu, không migration. Test: `tests/test_vai_mau_quyet_3c.py`.

| Vai mẫu | Đổi |
| --- | --- |
| Quản lý giao hàng, Nhân viên giao hàng | thêm Xem Phiếu giao hàng, phạm vi Tất cả, không thấy tiền. Nhân viên cũng Tất cả vì phiếu giao chỉ lọc theo người lập và chủ đơn: để "Của tôi" thì người đi giao không thấy phiếu nào |
| Quản lý giao hàng | bỏ Khách hàng và Báo cáo kinh doanh: không bước giao hàng nào cần, mà hai màn này bày doanh số khách. Màn Tiến độ đơn chỉ mất đường bấm sang hồ sơ khách |
| Giám đốc Kinh doanh | thêm Xem Phiếu giao hàng, không thấy tiền (như Trưởng phòng KD) |
| Kế toán bán hàng | thêm Xem Công nợ phải thu, Khách hàng, Đơn hàng thương mại |
| Kế toán tổng hợp | thêm Xem Đơn hàng thương mại, Báo cáo công nợ, Báo cáo thu chi |
| Tổ trưởng SX của một tổ | chỉ còn dòng tổ mình: Xem, Thực hiện lệnh, Xác nhận sản lượng, Kho. Tổ là một bộ phận thì thêm Kế hoạch của chính bộ phận đó: Xem, Giao việc (27/12), vì trước đó ngoài Giám đốc không vai mẫu nào giao được việc sau khi phát lệnh |
| Thợ SX của một tổ | chỉ còn dòng tổ mình: Xem, Thực hiện lệnh |
| Thủ kho, Quản lý kho | bỏ mọi dòng tổ và Xếp lịch: các đường nhập xuất, phiếu kho không hỏi hai thứ này |

Giữ nguyên: Kế hoạch SX, Nhân viên HCNS, Tổ trưởng và Thợ ở phòng cha Sản xuất. Ô Kho ở dòng tổ (xin lĩnh, nhập lại vật tư, khuôn) chỉ tổ trưởng có, thợ không. Ở Hà Phương dòng theo tổ không có tác dụng, quyền xưởng đi theo Sản xuất tại xưởng.

### Trợ lý kinh doanh (bổ sung 26/12/2026)

Vai mẫu lệch sách Kinh doanh mục Trợ lý và Sale khác nhau ở đâu. Thêm vào vai mẫu, phạm vi mọi sale, chỉ máy dùng dữ liệu mẫu (không migration, cơ sở dữ liệu đang chạy không đổi):

| Màn | Ô |
| --- | --- |
| Quy trình kinh doanh | Xem |
| Tính giá | Xem, Thao tác (không xóa), Xem chi tiết giá vốn |
| Báo giá | Xem, Thao tác như NV Sales, không có ô duyệt |
| Đơn hàng bán | Xem, Thao tác (không xóa), không có Sửa, hủy đơn đã chốt |

Đơn thương mại vẫn chỉ Xem. NV Sales giữ nguyên.

### Bảng kết quả dò tiền theo vai

Gộp các vai thấy giống nhau; bỏ vai Giám đốc (đủ quyền). Số đo trước khi thêm ô cho Trợ lý kinh doanh: từ nay Trợ lý thấy thêm giá vốn, giá báo giá như Giám đốc Kinh doanh, đúng ô mới cấp. Hà Phương không có cặp vai, đường đọc nào thêm.

| Vai | Màn (đường đọc) | Trường tiền thấy được | Kết luận |
| --- | --- | --- | --- |
| Giám đốc Kinh doanh, Trưởng phòng KD | Báo giá | giá bán, giá vốn, biên, VAT | Đúng: ô Xem báo giá, phạm vi của vai |
| Giám đốc Kinh doanh, Trưởng phòng KD | Phiếu tính giá | giá vốn đơn, tổng giá vốn, đơn giá dòng | Đúng: ô Xem chi tiết giá vốn |
| Giám đốc Kinh doanh, Trưởng phòng KD, Trợ lý, Kế toán bán hàng, Kế toán tổng hợp, Quản lý giao hàng | Đơn hàng bán, hóa đơn của một đơn | tổng giá trị, cọc, số chưa xuất hóa đơn | Đúng: ô Xem đơn là thấy tiền; hóa đơn của đơn gác theo phạm vi đơn |
| Giám đốc Kinh doanh, Trưởng phòng KD, Trợ lý | Khách hàng | doanh số, tổng giá trị báo giá, tiền đơn đã chốt | Đúng: ô Xem khách hàng. Quản lý giao hàng đã bỏ ô này |
| Giám đốc Kinh doanh, Trưởng phòng KD, Kế toán bán hàng, Kế toán tổng hợp | Báo cáo kinh doanh | đơn giá, thành tiền, cọc theo khách | Đúng: ô Xem báo cáo. Quản lý giao hàng đã bỏ ô này |
| Kế toán bán hàng, Kế toán tổng hợp | Phiếu thu | số tiền phiếu và từng khoản | Đúng: việc của kế toán |
| Kế toán tổng hợp, Trưởng phòng HCNS | Lương, tạm ứng | lương cơ bản, số tạm ứng | Đúng: ô lương đã cấp |
| Kế hoạch SX, Kế toán tổng hợp, Nhân viên và Trưởng bộ phận mua hàng | Yêu cầu mua hàng, Nhà cung cấp | đơn giá mua, VAT | Đúng: ô Xem mua hàng là thấy tiền |
| Kế toán kho (cùng Kế hoạch SX, Kế toán tổng hợp, mua hàng) | So giá nhà cung cấp | đơn giá, giá quy đổi | Đúng: cùng luật mua hàng |
| NV Sales, Trưởng phòng KD, Giám đốc Kinh doanh | Danh mục Giấy, Vật tư khác | đơn giá mua | Đúng theo L-SX-39: ô Xem chi tiết giá vốn của Tính giá |
| Thủ kho, Quản lý kho | Danh mục Giấy, Vật tư khác | đơn giá mua và các phiên bản | Đúng theo ô đã cấp (Giấy: Xem giá; Vật tư dùng chung). Đã chốt giữ: thủ kho không xem giá vốn tồn kho, còn đơn giá mua ở danh mục thì thấy |
| Kế toán kho | Danh sách lô tồn | đơn giá nhập | Đúng: ô Xem giá thành. Thủ kho, Quản lý kho chỉ thấy số lượng |
| NV Sales, Trưởng phòng KD, Giám đốc Kinh doanh, Kế hoạch SX | Danh mục Công đoạn | đơn giá nằm trong ô Ghi chú tự gõ | Không phải trường tiền; chữ người khai tự viết trong dữ liệu mẫu |

Loại khỏi bảng vì tên giống tiền mà không phải: số lượng còn lại, số ngày còn lại, hệ số, số báo giá, bậc bù hao.
