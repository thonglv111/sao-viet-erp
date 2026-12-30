# Bỏ KCS ở In Hà Phương: kế hoạch làm

Ý nghiệp vụ: `docs/design-san-xuat-mot-nguoi-nhap-ha-phuong.md`, mục "Bỏ KCS ở Hà Phương". File này chốt tên, hợp đồng API và phần việc.

## Luật chung

- Phân hệ mới `kcs` (hằng `KCS` ở `backend/app/phan_he.py`), tắt bằng `PHAN_HE_TAT`. Không có trong `CHI_BAT_KHI_KHAI`.
- `kcs` BẬT (Sao Việt Nhật, và mọi test cũ): hành vi, chữ, JSON cũ y nguyên, không truy vấn thêm ở đường nóng.
- Không xoá code KCS, không đổi bảng, không migration.
- Chữ trên giao diện là tiếng Việt dễ hiểu, không nối mẩu dữ liệu bằng `·` hay dấu phẩy, không chữ đậm cho mã và tên.
- Không trả số tiền nào ra API của màn xưởng.

## Máy chủ (backend/)

1. `phan_he.py`: `KCS = "kcs"`, vào `CAC_PHAN_HE`, `MODULE_CUA_PHAN_HE[KCS] = {"kcs", "dm_kcs_tieu_chi"}`. Rà cả router tiêu chí KCS lẫn chỗ đọc tiêu chí từ màn khác.
2. `services/san_xuat/kho.py`:
   - `so_con_gui_kho_xuong(db, cv, dong, *, tot=None) -> float` = max(0, Σ Tốt − lỗi KCS đã ghi ở chính bước − `so_da_de_nghi_kcs(dong)`).
   - `tao_yeu_cau_nhap_kho_xuong(db, *, user, cong_viec_id) -> dict`: chỉ chạy khi `kcs` tắt và `san_xuat_tai_xuong` bật; gác ô Ghi sản lượng (`quyen_xuong.gate(…, GHI_SAN_LUONG)`); chỉ bước `la_kcs_cuoi`, không phải bước thuê gia công, lệnh chưa đóng; khoá bằng `SanXuatSanLuongRepository.khoa_cong_viec` TRƯỚC khi đọc số (cùng khoá với sửa lần ghi); gọi `lap_yeu_cau_nhap_tp(nguon_ghi="xưởng")`; audit và báo kho như `tao_yeu_cau_nhap_kho_cong_doan`. Hết số thì `KhongConSoDuGuiKho`.
3. `POST /api/san-xuat-xuong/cong-viec/{cong_viec_id}/gui-nhap-kho`, 201, trả `{request_id, ma, cong_viec_id, so_luong, don_vi}` (không có giá). 403 thiếu quyền, 409 hết số, 400 lỗi nghiệp vụ, 404 khi `kcs` còn bật.
4. Màn xưởng (`services/san_xuat/xuong.py`, schema, router):
   - Mỗi bước thêm `nhap_kho: {con_gui, da_gui, da_nhan} | null`, theo đơn vị ra của bước. Chỉ có ở bước cuối, khi `kcs` tắt, không thuê ngoài. Lệnh đã đóng thì `con_gui = 0`.
   - Dòng danh sách thêm `chua_gui_kho: bool`, tham số lọc `chua_gui_kho`, số đếm `facets.chua_gui_kho`; `lan_can` hiểu tham số này. Tính theo lô, không N+1.
   - `kcs` tắt: `loi_kcs_cho_xem` luôn false, `so_loi_kcs` và `so_loi_chua_xem` luôn 0.
5. `san_luong.py` sửa lần ghi (và mọi đường khác làm giảm Tốt): `kcs` tắt và là bước cuối thì tổng Tốt trừ lỗi KCS cũ không xuống dưới số đã đề nghị nhập kho còn hiệu lực; câu lỗi nói "Đã gửi nhập kho N cuốn…".
6. Trạng thái lệnh và đơn, khi `kcs` tắt:
   - `lenh_sx/trang_thai.py`: xong mọi bước, đã có số đề nghị nhập kho mà kho chưa nhận thì "chờ nhập kho"; chưa gửi thì giữ mã `dang_kcs` / tab `kcs` (giao diện đổi chữ). Không dựng cờ `kcs_khong_dat`.
   - `don_hang_san_xuat.py`, `don_hang_tien_do.py` và các nơi tương tự dùng `TT_DA_DONG` để biết đơn làm thiếu: coi lệnh như đã đóng khi mọi bước `completed`, bước cuối không còn số chưa gửi và kho không còn đề nghị chờ nhận. Viết MỘT hàm dùng chung, theo lô.
   - Băng "Tiêu chí KCS đã đổi" ở hồ sơ lệnh trả rỗng.
   - Chữ máy chủ trả ra có "KCS" (nguồn yêu cầu kho, "Chờ KCS", thông báo, Excel kho): đổi thành "Sản xuất", "Chờ gửi nhập kho" khi `kcs` tắt. Nhật ký cũ và bản ghi cũ giữ nguyên.
7. Test mới `backend/tests/test_bo_kcs_xuong.py`: gửi một phần rồi ghi thêm rồi gửi tiếp; bấm hai lần; thiếu quyền; kho huỷ yêu cầu thì số quay về; sửa giảm dưới số đã gửi bị chặn; có lỗi KCS cũ thì trừ; đơn làm thiếu không kẹt "chờ kho"; `kcs` bật thì endpoint 404 và JSON bước có `nhap_kho = null`; admin không còn quyền `kcs`.

## Giao diện (frontend/)

Điều kiện chung: `const boKcs = useTat()("kcs")`. Thêm `"kcs"` vào kiểu `PhanHe`.

1. Bước cuối ở màn xưởng (`BuocDangChon.tsx`): nút "Gửi nhập kho 1.000 cuốn" khi `nhap_kho.con_gui > 0` và người dùng có quyền Ghi sản lượng, kể cả bước đã Kết thúc. Cạnh đó: Đã gửi kho, Kho đã nhận. Không có số nào thì không vẽ. Bấm một lần là gửi, nút khoá trong lúc chờ, toast "Đã gửi yêu cầu nhập kho <mã>", tải lại số. Chỗ này thế khối KCS, cùng mật độ với phần còn lại của trang.
2. `boKcs` thì không gọi API KCS và không vẽ khối KCS, chấm đỏ, thẻ Lỗi KCS. Lọc Cần lo: bỏ "Lỗi KCS chờ xem", thêm "Chưa gửi kho" (tham số `chua_gui_kho`).
3. Ma trận quyền: ẩn ô "Đã xem lỗi KCS" của Sản xuất tại xưởng. Hai dòng KCS và Tiêu chí KCS tự ẩn theo module.
4. Chữ ở màn khác khi `boKcs`: "Đang KCS" thành "Chờ gửi nhập kho"; "Chờ KCS gửi thành phẩm sang kho" thành "Chờ gửi nhập kho"; "KCS đã gửi" thành "xưởng đã gửi"; nguồn yêu cầu kho "KCS" thành "Sản xuất"; sơ đồ Quy trình kinh doanh đổi ô KCS thành bước Gửi nhập kho của màn Sản xuất tại xưởng. Rà hết `grep -i kcs` trong `frontend/src`, chỗ nào Hà Phương còn nhìn thấy thì xử lý.

## Sau khi code

- Bấm thử luồng thật trên bản sao dữ liệu Hà Phương, rồi sửa ba cuốn hướng dẫn Hà Phương.
- `docker-compose.yml` của Hà Phương: thêm `kcs` vào `PHAN_HE_TAT` (hai chỗ).
