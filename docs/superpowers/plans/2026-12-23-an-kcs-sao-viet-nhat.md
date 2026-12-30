# Ẩn KCS ở Sao Việt Nhật

**Yêu cầu (chủ dự án, 23/12/2026):** "tôi đang muốn ẩn module KCS giống bên in hà phương".

**Mục tiêu:** Sao Việt Nhật chạy với phân hệ `kcs` tắt. Không còn màn KCS, Tiêu chí KCS, và không còn chữ KCS ở các
màn khác. Thành phẩm sang kho bằng nút Gửi nhập kho ở bước cuối, bấm ngay trong Việc của tổ.

**Đã có sẵn, dùng lại:** cờ `kcs` (`backend/app/phan_he.py`), nhãn "Xưởng" thay "KCS", `kho.tao_yeu_cau_nhap_kho_xuong`,
`so_con_gui_kho_xuong`, `lenh_coi_nhu_dong`, nút ở `san-xuat-xuong/BuocDangChon.tsx` (`HangNhapKho`). Bản làm cho
Hà Phương: `2026-12-16-bo-kcs-ha-phuong.md`. Khác biệt: Hà Phương bấm ở màn Sản xuất tại xưởng
(phân hệ `san_xuat_tai_xuong`), Sao Việt Nhật không có màn đó nên nút phải nằm ở Việc của tổ.

## Quyết định

1. **Không xoá code KCS**, chỉ theo cờ. Bật lại `kcs` là mọi thứ như cũ, dữ liệu cũ còn nguyên.
2. **Ai được gửi:** người có quyền Thực hiện lệnh (`run_order`) trên tổ của bước, đúng người đang ghi sản lượng được ở
   bước đó, kể cả mức Của tôi. Không thêm ô quyền mới.
3. **Chỗ đặt nút:** tab Giao và nhận, khối Giao đi của bước cuối. Khối này đang chỉ ghi "Bước cuối, hàng tốt đề nghị nhập
   kho ở tab KCS." Thay bằng: nút `Gửi nhập kho` ở góc phải khối (đúng vị trí và kiểu nút `Đề xuất giao`), câu
   "còn 2.000 cái chưa gửi kho" ở vị trí câu "còn … tốt chưa giao", và khi đã gửi thì hai số Đã gửi kho, Kho đã nhận.
   Chưa ghi sản lượng thì "Chưa có hàng tốt nào chờ gửi kho." Bước đã Hoàn thành vẫn gửi được số còn lại.
4. **Máy chỉ ghi nhận:** không chặn Kết thúc khi còn hàng chưa gửi kho, không cảnh báo, không hỏi lại.
5. **Số gửi do máy chủ tính** (Σ Tốt − lỗi KCS cũ − đã đề nghị còn hiệu lực). Màn không gửi số lên.
6. **Lỗi KCS cũ** của lệnh đang dở vẫn trừ vào số còn làm được (số thật đã ghi); dòng ở cột phải đổi nhãn "KCS bắt lỗi"
   thành "Lỗi đã bắt".
7. **Lịch sử không bị sửa:** nhật ký và tab Lịch sử giữ các dòng KCS đã xảy ra; mục lọc "KCS" ở tab Lịch sử chỉ hiện khi việc
   đó có dòng KCS.

## Task 1: Máy chủ

**Tệp:** `services/san_xuat/kho.py`, `services/san_xuat/board.py`, `routers/san_xuat.py`, `schemas/san_xuat.py`,
`services/san_xuat/ban_giao.py`, `services/san_xuat/dau_vao.py`, `services/lenh_sx/phieu_cong_nghe.py`, `phan_he.py`.

- `tao_yeu_cau_nhap_kho_xuong`: bỏ câu chặn khi không bật Sản xuất tại xưởng. Bật xưởng thì gác
  `quyen_xuong.GHI_SAN_LUONG` như cũ; không bật thì gác `run_order` trên tổ của bước (`thuc_thi._gate`, cùng cổng với
  `san_luong.tao_batch`). Thứ tự kiểm: tìm thấy việc rồi mới gác được theo tổ. Các luật còn lại giữ nguyên.
- `POST /api/san-xuat/work-items/{id}/gui-nhap-kho` (201, thân rỗng, trả `GuiNhapKhoOut` sẵn có): 404 khi `kcs` bật, 403,
  409 hết số, 400 nghiệp vụ. Bắn SSE để người khác đang mở cùng tổ thấy số đổi.
- Chi tiết việc (`chi_tiet_cong_viec`) thêm `nhap_kho: {con_gui, da_gui, da_nhan} | null`: chỉ có khi `kcs` tắt, bước
  cuối tự làm (`_la_buoc_cuoi_tu_lam`). Dùng lại cách tính ở `xuong.chi_tiet`, tách một hàm dùng chung, không chép công thức.
  Không thêm truy vấn khi `kcs` bật hoặc không phải bước cuối.
- `_bao_ban_to_yeu_cau` / `phat_su_kien_kho`: khi `kcs` tắt và không bật xưởng, kho nhận hoặc huỷ yêu cầu thì Việc của tổ
  phải tự đổi số (hiện cố ý không báo vì trước đây do KCS gửi). Người bấm gửi vẫn nhận thông báo riêng như KCS trước đây.
- Khi `kcs` tắt, Việc của tổ không trả lỗi KCS chờ xem: `cho_xac_nhan` cho `kcs_loi` rỗng, số trên thanh bên và chip đếm
  không cộng lỗi KCS cũ (nếu không, huy hiệu đứng mãi vì không còn tab để xem). `kcs_so_lan`/`kcs_loi` của dòng về 0.
- Câu chữ máy chủ trả ra màn khi tắt: rà hết `services/`, `routers/` (kể cả `lenh_sx/`, thuê gia công `CHAN_…`, `dong_lenh`,
  `lsx_service` 4633, `dau_vao` 281, nhãn tiêu chí KCS đổi ở lệnh, xuất Excel, thông báo đẩy). Không câu nào nhắc KCS khi tắt.
- Sửa chú thích "Sao Việt Nhật y nguyên" ở `phan_he.py` và `permissions.tsx`.
- Test mới `tests/test_an_kcs_svn.py` với `phan_he_tat = "giao_hang,tai_san,kcs"`, `phan_he_bat = ""` (đúng cấu hình SVN):
  gửi một phần rồi gửi tiếp; bấm hai lần chỉ một yêu cầu; người không có `run_order` ở tổ đó bị 403; mức Của tôi mà việc
  chưa giao cho mình bị 403; bước không phải cuối và bước thuê gia công bị 400; `kcs` bật thì 404 và `nhap_kho` null;
  kho huỷ thì số quay về, kho nhận thì `da_nhan` tăng; sửa lần ghi không xuống dưới số đã gửi; lệnh cũ có số KCS đã kiểm và đã
  gửi một phần thì chỉ gửi phần còn lại; lệnh trong bài ghép gửi theo từng lệnh; huy hiệu không đếm lỗi KCS cũ; đơn làm
  xong và kho nhận đủ thì Theo dõi, Đơn bán, Giao hàng coi là xong mà không cần đóng lệnh; bước cuối đi thuê gia công vẫn về
  kho bằng Phiếu nhận.

## Task 2: Giao diện

**Tệp:** `ThsxExecPanels.tsx` (`GiaoDiSection`), `ThsxDrawer.tsx`, `ThsxDanhSach.tsx`, `ThsxLichNgay.tsx`, `ThucHienSxPage.tsx`,
`ThsxTuyenNho.tsx`, `thsxTuyen.ts`, `ThsxChoNgoaiBan.tsx`, `thsxChoXacNhan.tsx`, `thsx/ThsxCotPhai.tsx`,
`thsx/ThsxDemTrangThai.tsx`, `thsx/ThsxTabLichSu.tsx`, `loc-san-xuat/dieu-kien-ban-to.ts`, `api/client.ts`.

- `useTat()("kcs")` bật thì: ẩn tab KCS, chip KCS, "KCS cuối", đếm và lọc lỗi KCS, dòng lỗi KCS ngoài bàn; chấm bước cuối trên
  dải tuyến vẽ như bước thường và bỏ mục "KCS cuối" ở chú giải. Đường dẫn cũ trỏ tab KCS thì về tab mặc định.
- Khối Gửi nhập kho theo quyết định 3. Bấm xong nút khoá tới khi số mới về (như `HangNhapKho`), toast "Đã gửi nhập kho 2.000
  cái". Lỗi 409 thì nạp lại số.
- Ngăn mở từ Kế hoạch bộ phận (chỉ xem): thấy số, không thấy nút.
- Rà mọi màn còn chữ KCS khi tắt: Lệnh sản xuất (băng cập nhật tiêu chí KCS), Theo dõi sản xuất, Hồ sơ lệnh, Đơn hàng bán,
  Kho (yêu cầu, tồn, phiếu, bản in), Thuê gia công, Quy trình kinh doanh, ma trận quyền, công đoạn. Nơi đã theo cờ thì thôi.
- Test giao diện: nút hiện đúng quyền, đúng bước; ẩn hết chữ KCS trong ngăn khi tắt; bật lại thì y như cũ.

## Task 3: Bật ở Sao Việt Nhật

- `docker-compose.yml` hai chỗ: `PHAN_HE_TAT: ${PHAN_HE_TAT:-giao_hang,tai_san,kcs}`. Tệp này đổi thì xem lại toàn bộ diff.
- `backend/.env` của máy dev: người điều phối tự sửa, phiên code không đụng.

## Nghiệm thu bằng tay (cấu hình SVN, kcs tắt)

1. Thanh bên và ma trận quyền không còn KCS, Tiêu chí KCS.
2. Bước cuối: ghi 1.200, bấm Gửi nhập kho, kho thấy yêu cầu nguồn Xưởng, ghi sổ nhập; màn của tổ tự đổi Kho đã nhận 1.200.
3. Ghi thêm 800, gửi tiếp, kho nhận đủ: Theo dõi, Đơn bán báo đủ hàng, giao được cho khách.
4. Tài khoản chỉ có Xem ở tổ: thấy số, không thấy nút.
5. Lệnh cũ có số KCS: không kẹt, không còn chấm đỏ.
6. Khoán và lương của lần ghi không đổi trước và sau khi tắt.
7. Bật lại `kcs`: Việc của tổ và KCS như trước.
8. 1440, 1024, 375: không tràn, không cắt chữ.
