# Kế hoạch gói G: Phiếu giao hàng

> Người làm: đọc phần chung của `2026-12-24-quy-trinh-duyet.md` trước (cách làm việc, luật giao diện, điều cấm). Làm lần lượt từng bước, mỗi bước một commit, báo điều phối sau mỗi bước. Không mở thêm session hay subagent.

**Mục tiêu:** màn Phiếu giao hàng gộp nhiều đơn cùng khách, một đề nghị kho, lập hóa đơn và in từ phiếu, thay nút Xuất hàng trên đơn.

**Thiết kế:** `docs/superpowers/specs/2026-12-24-phieu-giao-hang-design.md`. Bắt đầu sau gói D và I.

**Cách dựng:** đầu phiếu mới nằm trên các bảng đang có. `phieu_giao_hang` gọi lại `DeliveryService.tao_yeu_cau`, `len_ke_hoach` và `LuotXuatService.tao`, không chép luật số lượng. Mọi chỗ hỏi "đề nghị kho của chuyến này" đi qua một hàm.

## Hợp đồng

```python
# services/phieu_giao_hang/__init__.py
class PhieuGiaoHangService:
    def don_lay_duoc(self, *, actor, scope, khach_id=None, q=None, trang=1) -> dict
    def hang_cua_don(self, *, order_ids: list[int], actor, scope) -> list[dict]      # một dòng mỗi cụm: con_phai_giao, giao_duoc, ton, don_gia
    def luu(self, *, id: int | None, data: dict, ban: int | None, actor, scope) -> PhieuGiaoHang     # nháp
    def xac_nhan(self, id: int, *, ban: int, actor, scope) -> PhieuGiaoHang          # hoặc gửi duyệt
    def gui_kho(self, phieu, *, actor) -> StockRequest                               # một đề nghị cho cả phiếu; duyệt xong cũng gọi hàm này
    def huy(self, id: int, *, ly_do: str, actor, scope) -> PhieuGiaoHang
    def khach_tra(self, id: int, *, dong: list[dict], ly_do: str, actor, scope) -> StockRequest
    def chi_tiet(self, id: int, *, actor, scope, xem_tien: bool) -> dict
    def du_lieu_in(self, id: int, *, xem_tien: bool) -> dict                         # đủ cho cả hai mẫu

def trang_thai(phieu, kho, hoa_don) -> str      # một hàm duy nhất; danh sách, đếm, lọc dùng cùng biểu thức SQL tương ứng
```

API `/api/phieu-giao-hang`: `GET /` (tab, q, kỳ, khach_id, kho_id, trang_thai, nguoi_lap_id, ca_huy, trang), `GET /dem`, `GET /xuat-excel`, `GET /don-lay-duoc`, `GET /hang-cua-don`, `POST /`, `GET|PUT /{id}`, `POST /{id}/xac-nhan|huy|khach-tra|len-xe`,
`GET /{id}/so-kho`, `GET /{id}/nhat-ky`, `GET /{id}/in`, `POST /{id}/da-in`.

`repositories/delivery_repo.py`: `yeu_cau_kho_cua_nhieu_chuyen(trip_ids, loai)` tìm theo `stock_requests.delivery_trip_id`, hoặc theo `delivery_trips.phieu_giao_hang_id = stock_requests.phieu_giao_hang_id`. Mọi chỗ khác gọi hàm này.

## Các bước

### G1. Bảng, quyền, dữ liệu cũ

Tệp: tạo `backend/app/models/phieu_giao_hang.py`, `backend/tests/phieu_giao_hang/`; sửa `db_migrations.py`, `seed.py`, `role_service.py`, `phan_he.py`, `PermissionMatrix.tsx`, `docs/DB_SCHEMA.md`.

- [ ] Bảng và cột như thiết kế. Phân hệ `phieu_giao_hang` chỉ có khi `giao_hang` tắt.
- [ ] Migration bằng SQL thuần: chuyển quyền từ ô Xuất hàng, chạy lại không cấp lại; tạo một phiếu cho mỗi yêu cầu giao có chuyến và mỗi lượt xuất thương mại, nối cột ở năm bảng, nối dòng đề nghị kho.
- [ ] Test: dữ liệu cũ gồm đang chờ kho, đã xuất, đã hủy, có hóa đơn, đơn có ruột và bìa; sau migration tổng đã giao, đang giữ, còn phải ghi hóa đơn không đổi một số nào; chạy hai lần không sinh thêm.

### G2. Lập và xác nhận phiếu

- [ ] `don_lay_duoc`, `hang_cua_don`, `luu`, `xac_nhan`, `gui_kho`, `huy`. Xác nhận khóa dòng khách bằng `with_for_update` rồi mới kiểm số.
- [ ] `_validate_lines` thêm `phieu_giao_hang_dong_id` vào khóa trùng. Phiếu chờ duyệt cộng vào phần đang giữ của `_so_giao` và `kha_dung_theo_ma`.
- [ ] Test: gộp ba đơn; hai đơn cùng một mặt hàng; khác khách bị chặn; đơn sản xuất và thương mại chung phiếu bị chặn; vượt còn phải giao; vượt tồn tính cả hai dòng cộng lại; phiếu nháp không giữ hàng; sửa bằng bản cũ bị báo; xác nhận hai lần chỉ ra một đề nghị.

### G3. Kho ghi sổ, sửa giảm, hủy, khách trả

Tệp: `delivery_service.py` (`sau_ghi_so_xuat`, `giam_so_khach_nhan`, `sau_kho_huy_xuat`), `delivery_notify.py`, `thuong_mai/luot_xuat.py`, `stock_voucher_service.py:433,1180`, `nguon_phieu_kho_repo.py`, `stock_request_repo.py:248-290`, `kho_request.py:159,354`, `kho_baocao.py:286-300`,
`du_bao_ton_service.py:89-106`, `kho_xuat_vuot.py:26`, `giao_hang_hp_repo.py:172`.

- [ ] Từng đơn chốt khi mọi dòng của đơn đó đủ, đọc số theo `phieu_giao_hang_dong_id`. Hết suy dòng theo thứ tự hay theo mặt hàng đối với phiếu mới; đề nghị cũ không có cột nối thì giữ cách cũ.
- [ ] Kho hủy phần còn lại, kho sửa giảm, khách trả hàng theo thiết kế.
- [ ] Test: xuất hai lần mới đủ; đơn A xong đơn B còn, A ghi hóa đơn được ngay; hai đơn cùng mặt hàng cùng lô xuất thiếu thì số vào đúng đơn; sửa giảm dưới số đã ghi hóa đơn bị chặn; hủy khi đã xuất một phần; trả hàng rồi giao lại; không lúc nào tồn âm.

### G4. Đọc, tiền, hóa đơn, in

- [ ] Danh sách, đếm, chi tiết, sổ kho, nhật ký, Excel. Số câu SQL không tăng theo số dòng. Test trạng thái: hàm Python và bộ lọc SQL cho cùng kết quả trên đủ mười trạng thái.
- [ ] Người không có Xem tiền: không số tiền nào trong JSON, Excel, dữ liệu in.
- [ ] `luot-chua-ghi` nhận `phieu_giao_hang_id`; màn ghi hóa đơn tick sẵn lượt của phiếu và hiện số phiếu.
- [ ] `PhieuXuatBanHangPrint` nhận dữ liệu từ `du_lieu_in`, in được một hay nhiều đơn; phiếu cũ một đơn in ra giống hệt trước.

### G5. Danh sách và ngăn xem phiếu

Tệp: `frontend/src/pages/phieu-giao-hang/{PhieuGiaoHangPage,BangPhieu,NganPhieu,TabHangGiao,TabSoKho,TabNhatKy,TheDienThoai,GiaoHomNay}.tsx`, `frontend/src/api/phieuGiaoHang.ts`, `Sidebar.tsx`, `AppShell.tsx`.

- [ ] Chuẩn: `gh-01`, `gh-02`, `gh-03`, `gh-04`, `gh-05`, `gh-14`. Dùng `PhanTrangDayDu`, `useCauHinhLuoi`, dải kỳ, `ChonNgay` sẵn có. SSE tự nạp lại.

### G6. Phiếu mới, hộp Lấy từ đơn bán, in, khách trả hàng

- [ ] `PhieuMoi.tsx`, `HopLayTuDon.tsx`, `BangHangGiao.tsx`, `HopIn.tsx`, `HopKhachTra.tsx`. Chuẩn: `gh-07` đến `gh-12`. Hà Phương dùng lại `ChonCachGiao`, `ChonDonViVc`.

### G7. Đơn hàng bán, duyệt, phân việc

- [ ] Khối Giao trên đơn theo thiết kế; bỏ `FormYeuCau` nhánh xuất và đường `POST /api/giao-hang/xuat-hang`; đơn thương mại xuất ngay thì tự có phiếu. Đường `POST /api/giao-hang-hp/xuat-hang` và nhánh Hà Phương của `FormYeuCau` giữ tới G8 (Hà Phương đang ẩn Phiếu giao hàng nên chưa có đường xuất nào khác); `giao_hang_hp` tắt thì máy chủ từ chối.
- [ ] Khai `LoaiDuyet` `phieu_giao_hang`; nối hai khâu phân việc; tab Quy trình.

### G8. Hà Phương, tài liệu, bấm thử

- [ ] Gộp sang Hà Phương. Cước một lần cho cả phiếu; hàng chờ chi hiện số phiếu và các đơn. Test tệp riêng của Hà Phương.
- [ ] Thêm cách giao và cước trên phiếu, chuyển `tests/test_giao_hang_hp.py` sang lập bằng phiếu, bỏ đường `POST /api/giao-hang-hp/xuat-hang` cùng nhánh Hà Phương của `FormYeuCau`, gỡ cổng ẩn Phiếu giao hàng khi bật `giao_hang_hp` (`phan_he.module_bi_tat`).
- [ ] Tài liệu Kinh doanh và Cấu hình, bộ riêng của Hà Phương, chụp lại ảnh.
- [ ] Bấm thật cả hai bản, mỗi người một tài khoản: Trợ lý lập phiếu gộp hai đơn, thủ kho xuất thiếu rồi xuất đủ, kế toán lập hóa đơn từ phiếu, in hai mẫu, khách trả một phần, giao lại. Hà Phương thêm giao dịch vụ có cước và đơn thương mại.

## Dễ sai

- Hai đơn cùng mặt hàng trong một phiếu: số kho xuất phải vào đúng đơn, kể cả khi thủ kho đổi lô hay tách dòng.
- Đơn có ruột và bìa: chỉ dòng đầu cụm trừ kho, hóa đơn phải thấy cả hai dòng.
- Đề nghị kho cũ và mới cùng tồn tại sau ngày đưa lên.
- Quy trình duyệt được bật khi đang có phiếu chờ kho: phiếu đó đi tiếp, không quay lại duyệt.
- Người lập mất quyền xem một đơn trong phiếu nháp: xác nhận phải báo đơn nào, không lặng lẽ bỏ dòng.
