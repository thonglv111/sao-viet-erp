# Làm lại tab Khoán và năm chỗ hở Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tab Khoán khai được giá trị sẵn cho chip (công thức ngắn đi), có bảng chip chia nhóm và ô thử; cộng năm chỗ hở: giá theo khách, không trả, kíp chia tỷ lệ, bù lỗ cố định, ghi không gắn lệnh.

**Architecture:** Mọi giá trị chip được giải thành SỐ lúc ghi và chụp vào lần ghi (`tuy_chon_khoan.gia_tri`, `chip_he_thong_snapshot`), nên engine `KhoanKyService` hầu như không đổi và lần ghi cũ chạy y nguyên. Chỗ hở mới thêm cột/bảng qua migration thủ công; tiền gác ở router; thao tác kế toán qua `KhoanSuaTayService` kèm nhật ký.

**Tech Stack:** FastAPI + SQLAlchemy (`backend/app`), pytest (SQLite), React + Vite + TypeScript (`frontend/src`), LaTeX XeLaTeX cho tài liệu.

**Spec:** `docs/superpowers/specs/2026-12-14-khoan-lam-lai-design.md` (đọc kèm; mục "Đối chiếu với code" nói chỗ vướng). Mockup: `docs/mockups/tab-khoan-cong-thuc/`.

## Global Constraints

- Chưa code khi chủ chưa nói "làm đi". Làm thẳng ở nhánh `dev`, không worktree; chỉ `git add` đúng file mình sửa; không `--no-verify`; commit tiếng Việt, tiền tố `feat`/`fix`/`docs`, không `Co-Authored-By`; không push.
- Không có Alembic: mọi cột/bảng mới viết migration vào `backend/app/db_migrations.py` (mã nối tiếp `0523_xep_lich_bo_hen`: 0524…0529), đọc cột bằng inspector TRƯỚC lệnh ghi đầu tiên, backfill bằng raw SQL đích danh cột.
- Mọi bảng và cột mới phải có trong `docs/DB_SCHEMA.md`; guard `test_schema_documented` chặn nếu thiếu.
- Công thức cũ chạy y nguyên: lần ghi đã chụp công thức và tuỳ chọn; tuỳ chọn không khai giá trị mới = tick 1/0, gõ số = đúng số gõ. Không migrate đổi tiền lần ghi cũ.
- Tiền chỉ người có quyền xem, gác ở router (số không có trong JSON nếu không có quyền). Tên người bật/sửa do máy chủ gán từ tài khoản, không có ô gõ tay.
- Ghi nhật ký qua `KhoanSuaTayService._ghi`; nhãn nhật ký thêm vào `backend/app/audit_registry.py` (nguồn nhãn duy nhất).
- Mọi chữ người dùng thấy là tiếng Việt dễ hiểu; không chữ đậm, không nối thông tin bằng dấu `·` hay dấu phẩy; mỗi thông tin nói một lần; một nút Lưu; token CSS, không hex thô; chip trạng thái dùng `--tt-*`.
- Không chạy `./init.ps1`, không chạy cả bộ pytest: chỉ `python -m pytest tests/<file> -q` từ `backend/`, frontend `npx tsc --noEmit` từ `frontend/`. `python` trần trong `backend/` trỏ Postgres dev thật: không dùng `python -c` đụng DB.
- Sửa route/schema backend thì khởi động lại uvicorn. Luồng UI phải bấm thử bằng chuột bàn phím thật trên dev-browser trước khi báo xong; báo cáo liệt kê bấm gì, gõ gì, thấy gì.
- Sửa logic hoặc UI mà tài liệu có mô tả thì sửa doc cùng lượt (Task 13), hoặc ghi "không ảnh hưởng tài liệu".

## Review Focus

- Lần ghi cũ (tuỳ chọn không có `chon`, `chip_he_thong_snapshot` NULL, `ty_le` NULL) tính ra đúng số tiền cũ: pin ở Task 2, 3, 9.
- Sửa tuỳ chọn/kíp/giá theo khách ở danh mục SAU khi ghi không đổi tiền lần đã ghi: pin ở Task 3, 7, 9.
- Số gõ rơi ngoài mọi dòng bảng bậc, hoặc hai dòng bậc chồng nhau, hoặc `den` trống: ra 0 hoặc dòng đầu khớp, không văng lỗi: pin ở Task 2.
- Kíp: tập người tick thừa/thiếu một người, người trùng lặp, tổng tỷ lệ khác 100: không khớp thì quay về lương ca máy, khai lệch thì báo lỗi: pin ở Task 8, 9.
- Lần ghi `khong_tra` rồi kỳ khoá/chốt hoặc kế toán không có quyền: không bật được; bỏ cờ thì tiền trở về số máy: pin ở Task 6.
- Bù lỗ cố định bằng 0 hoặc NULL, người nghỉ cả tháng, tháng khoán vượt mức: không trả thêm, không âm: pin ở Task 10.
- Lần ghi không gắn lệnh: không tạo bàn giao, không trừ kho, không lọt danh sách tiến độ lệnh, vẫn hiện ở Khoán theo tổ và Sản lượng: pin ở Task 11, 12.
- Khách của lệnh không có đơn, hoặc tên khách gõ tay không khớp bảng: ra giá trị mặc định: pin ở Task 7.

---

### Task 1: Cột dữ liệu cho tab Khoán và không trả

**Files:**
- Modify: `backend/app/db_migrations.py` (thêm cuối file), `backend/app/models/cong_doan.py` (`CongDoanKhoan`), `backend/app/models/san_xuat_san_luong.py` (`SanXuatBatch`), `docs/DB_SCHEMA.md`
- Test: `backend/tests/test_khoan_lam_lai_migration.py`

**Interfaces:**
- Produces: `CongDoanKhoan.gia_tri_chip: dict | None`; `SanXuatBatch.chip_he_thong_snapshot: dict | None`; `SanXuatBatch.khong_tra: bool`, `khong_tra_ly_do: str | None`, `khong_tra_ghi_chu: str | None`, `khong_tra_boi_id: int | None`, `khong_tra_luc: datetime | None`. Migration `0524_khoan_gia_tri_chip`, `0525_batch_chip_he_thong`, `0526_batch_khong_tra`.

- [ ] **Step 1: Write the failing test.** `test_migration_them_cot_khoan_lam_lai`: tạo DB SQLite có bảng cũ không có các cột, chạy migration hai lần, assert các cột có mặt, `khong_tra` mặc định false cho dòng cũ và không đổi dữ liệu dòng cũ.
- [ ] **Step 2: Run** `python -m pytest tests/test_khoan_lam_lai_migration.py -q`. Expected: FAIL (thiếu migration).
- [ ] **Step 3: Implement** ba hàm `_migrate_*` theo khuôn `_migrate_xep_lich_bo_hen`, đăng ký bằng `MIGRATIONS.append`; thêm cột vào model (`khong_tra` `Boolean server_default false`); ghi các bảng/cột vào `docs/DB_SCHEMA.md`.
- [ ] **Step 4: Run** test trên cộng `python -m pytest tests/test_schema_documented.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(khoan): thêm cột giá trị chip, chụp chip hệ thống và cờ không trả`.

### Task 2: Giải tuỳ chọn thành số lúc ghi (tick hai giá trị, bảng bậc)

**Files:**
- Modify: `backend/app/services/san_xuat/viec_khoan.py` (`anh_chup_tuy_chon`, và nơi kiểm khai tuỳ chọn ở `services/cong_doan_service.py`), `backend/app/schemas` (schema khai tuỳ chọn)
- Test: `backend/tests/test_khoan_tuy_chon_gia_tri.py`

**Interfaces:**
- Consumes: `anh_chup_tuy_chon(khoan, tuy_chon: dict[str, float]) -> list[dict] | None` hiện có.
- Produces: phần tử ảnh chụp `{ma, ten, kieu, gia_tri: float (số đã giải), chon: float}`; hàm `giai_tuy_chon(t: dict, chon: float, khach: str | None = None) -> float` trong `viec_khoan.py`.

- [ ] **Step 1: Write the failing tests.** `test_tick_hai_gia_tri`: tuỳ chọn `co_khong` với `gia_co=3, gia_khong=1`: tick ra `gia_tri` 3, không tick 1, `chon` 1/0. `test_khong_khai_gia_tri_ra_mot_khong`: không có `gia_co`/`gia_khong` ra 1 và 0 (như cũ). `test_bang_bac_so_lo`: bảng `[{1,6,20},{7,null,50}]`: gõ 3 ra 20, 7 ra 50, 100 ra 50, 0 ra 0. `test_bang_bac_roi_khoang`: bảng `[{1,6,20}]` gõ 9 ra 0. `test_so_khong_bang_ra_dung_so_go`. `test_bang_chong_nhau_lay_dong_dau`.
- [ ] **Step 2: Run** `python -m pytest tests/test_khoan_tuy_chon_gia_tri.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `giai_tuy_chon` và dùng nó trong `anh_chup_tuy_chon`; validate lúc khai: `gia_co`/`gia_khong` số hữu hạn, bảng bậc `tu <= den`, ra không âm; mặc định như spec.
- [ ] **Step 4: Run** test trên và `python -m pytest tests/test_khoan_bac_gia.py -q`. Expected: PASS (bậc theo tuỳ chọn vẫn đọc `chon`, không đọc `gia_tri` đã giải: sửa `_khop_bac`/`anh_bac` lấy `chon` nếu có, thiếu thì `gia_tri`).
- [ ] **Step 5: Commit** `feat(khoan): tuỳ chọn tick hai giá trị và bảng bậc ra thẳng số`.

### Task 3: Chip hệ thống có giá trị riêng theo công đoạn

**Files:**
- Modify: `backend/app/services/san_xuat/viec_khoan.py` (`chuan_hoa_khi_ghi` chụp `chip_he_thong_snapshot`), `backend/app/services/khoan_ky.py` (`_ngu_canh`), `backend/app/services/bien_cong_thuc.py` (cờ chip 0/1), schema khoán
- Test: `backend/tests/test_khoan_chip_he_thong.py`

**Interfaces:**
- Consumes: `CongDoanKhoan.gia_tri_chip`, `SanXuatBatch.chip_he_thong_snapshot` (Task 1).
- Produces: `chip_he_thong_khai_duoc() -> list[str]` trong `bien_cong_thuc.py` (mã chip loại 0/1); `_ngu_canh` đè chip bằng snapshot khi có.

- [ ] **Step 1: Write the failing tests.** `test_chip_muc_uv_ra_so_khai_rieng`: công đoạn khai `muc_uv: {co: 2, khong: 1}`, lần ghi có lệnh chạy UV: `ngu_canh["muc_uv"] == 2`. `test_doi_danh_muc_sau_khi_ghi_khong_doi_tien`: sửa `gia_tri_chip` sau khi ghi, tiền lần ghi cũ không đổi. `test_lan_ghi_cu_snapshot_null_khong_de`: `chip_he_thong_snapshot` NULL cho ra giá trị 1/0 cũ. `test_khai_chip_khong_phai_he_thong_bi_tu_choi`.
- [ ] **Step 2: Run** `python -m pytest tests/test_khoan_chip_he_thong.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** theo spec (vướng 1): lúc ghi tính chip hệ thống từ `gia_tri_chip` rồi chụp; `_ngu_canh` áp snapshot sau khi dựng chip từ lệnh. Chỉ chip loại 0/1 khai được, ràng buộc ở service.
- [ ] **Step 4: Run** test trên và `python -m pytest tests/test_khoan_bac_gia.py tests/test_cong_doan_khoan.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(khoan): chip hệ thống khai giá trị riêng từng công đoạn, chụp vào lần ghi`.

### Task 4: API chip theo nhóm và ô thử

**Files:**
- Modify: `backend/app/services/bien_cong_thuc.py` (thêm `nhom`, `goi` mỗi chip), `backend/app/routers/cong_doan.py` (endpoint thử), schema
- Test: `backend/tests/test_khoan_thu_cong_thuc.py`

**Interfaces:**
- Produces: `GET /api/bien-cong-thuc?loai=khoan` mỗi chip thêm `nhom: "lan"|"lenh"|"tu_khai"|"gia"` và `goi: str`; `POST /api/cong-doan/{id}/khoan/thu` body `{cong_thuc: str, sl_ghi: float, bac_ma?: str, tuy_chon: dict, chip_lenh: dict}` trả `{tien: float, chip: [{ma, ten, gia_tri}], loi: str|null}`; quyền `view` của màn Công đoạn kèm cờ giá như mục tiền.

- [ ] **Step 1: Write the failing tests.** `test_thu_in_bac_d_490000`: công thức In sau rút gọn, `sl_ghi=4000`, bậc D, tick UV ra `tien == 490000` và danh sách `chip` có `gia_co_dinh` 450000, `don_gia_khoan` 40. `test_thu_cong_thuc_loi_tra_loi_khong_500`. `test_thu_khong_quyen_xem_gia_tu_choi`. `test_chip_co_nhom_va_goi`: mọi chip có `nhom` thuộc bốn nhóm và `goi` không rỗng.
- [ ] **Step 2: Run** `python -m pytest tests/test_khoan_thu_cong_thuc.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** endpoint dùng `safe_eval` và `ngu_canh` không ghi DB; chip lệnh lấy từ `chip_lenh` gõ vào; không chấp nhận mã chip ngoài danh sách. Router kiểm quyền ở router.
- [ ] **Step 4: Run** test trên. Expected: PASS. Khởi động lại uvicorn.
- [ ] **Step 5: Commit** `feat(khoan): API chip chia nhóm có giải thích và ô thử công thức`.

### Task 5: Giao diện tab Khoán (B ghép A)

**Files:**
- Modify: `frontend/src/pages/danh-muc/fields/KhoanCongDoan.tsx`, `frontend/src/components/FormulaField.tsx` (bảng biến chia nhóm, ô tìm, dòng giải thích; prop để bật chế độ nhóm), `frontend/src/api/client.ts`
- Create: `frontend/src/pages/danh-muc/fields/KhoanTuyChonGiaTri.tsx` (khối giá trị khai sẵn), `frontend/src/pages/danh-muc/fields/KhoanThuCongThuc.tsx` (ô thử)
- Test: `frontend/src/pages/danh-muc/fields/KhoanCongDoan.test.tsx`

**Interfaces:**
- Consumes: API Task 4, schema tuỳ chọn Task 2/3.
- Produces: component `KhoanThuCongThuc({khoanId, congThuc, bac, tuyChon})`, `KhoanTuyChonGiaTri({tuyChon, chipHeThong, onChange})`.

- [ ] **Step 1: Write the failing tests.** Test: khối Tuỳ chọn hiển thị hai ô "Thợ tick thì bằng" và "Không tick thì bằng" cho tuỳ chọn tick; tuỳ chọn gõ số có bảng bậc và nút "Thêm bậc"; bảng chip có bốn tiêu đề nhóm và ô tìm lọc đúng; ô thử gọi API khi đổi số và hiện "490.000 đ".
- [ ] **Step 2: Run** `npx vitest run src/pages/danh-muc/fields/KhoanCongDoan.test.tsx` từ `frontend/`. Expected: FAIL.
- [ ] **Step 3: Implement** theo mockup `phuong-an-b.html` và bảng chip nhóm của `phuong-an-a.html`: một nút Lưu (nút của drawer), chữ thường, hậu tố "đ" trong ô tiền. Gỡ ô số chip 0/1 trùng khỏi chỗ cũ (mỗi thông tin nói một lần).
- [ ] **Step 4: Run** test trên và `npx tsc --noEmit`. Expected: PASS. Bấm thử trên dev-browser: mở Công đoạn "Bài in" > tab Khoán, khai Mực UV bằng 2, gõ công thức ngắn, ô thử ra đúng 490.000 đ; Lưu rồi mở lại còn nguyên.
- [ ] **Step 5: Commit** `feat(khoan): tab Khoán khai giá trị sẵn cho chip, bảng chip chia nhóm và ô thử`.

### Task 6: Cờ không trả

**Files:**
- Modify: `backend/app/services/khoan_sua_tay.py` (`sua_khong_tra`), `backend/app/services/khoan_ky.py` (nhánh tiền), `backend/app/routers/payroll.py`, `backend/app/schemas/payroll.py`, `backend/app/audit_registry.py`, `frontend/src/pages/nhan-su-luong/luong/tabs/KhoanTheoToTab.tsx`
- Create: `backend/app/services/khoan_khong_tra.py` (hằng `LY_DO`)
- Test: `backend/tests/test_khoan_khong_tra.py`

**Interfaces:**
- Produces: `LY_DO: dict[str, str] = {"khong_thay_lenh": "Không thấy lệnh", "du_so_luong": "Dư số lượng", "thieu_npl": "Thiếu NPL", "khac": "Khác"}`; `KhoanSuaTayService.sua_khong_tra(batch_id: int, *, actor, duoc_xem, bat: bool, ly_do: str | None, ghi_chu: str | None) -> None`; `PUT /api/payroll/khoan-theo-to/lan-ghi/{batch_id}/khong-tra` body `{bat: bool, ly_do?: str, ghi_chu?: str}` quyền `update`; dòng ngăn soi thêm `khong_tra: {ly_do, ghi_chu, boi}`.

- [ ] **Step 1: Write the failing tests.** `test_khong_tra_tien_ra_0_san_luong_con`: lần ghi có tiền 490000, bật không trả: `tien == 0`, `so_luong` của lần ghi vẫn tính cho lệnh, lần ghi không vào quỹ tổ/chia người. `test_bo_co_tien_ve_so_may`. `test_ly_do_khac_bat_buoc_ghi_chu`. `test_ly_do_ngoai_danh_sach_bi_tu_choi`. `test_ky_da_chot_khong_bat_duoc`. `test_ten_nguoi_bat_do_may_chu_gan`: `khong_tra_boi_id == actor.id`, body có `boi` thì bị bỏ qua. `test_nhat_ky_khong_tra`: có một dòng audit `payroll_khoan_khong_tra`.
- [ ] **Step 2: Run** `python -m pytest tests/test_khoan_khong_tra.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** Engine đặt `tien = 0` sau khi tính số máy, giữ số máy trong `chua_tinh`/ngăn soi để hiện "Không trả: lý do"; khối quỹ ngày/tổ trưởng bỏ qua lần ghi `khong_tra`. Router gọi service rồi `_bao_khoan_doi()` như các PUT cùng nhóm. FE: lồng vào `BangSo` của KhoanTheoToTab, không thêm nút lên dòng: bấm dòng mở ô Tiền (`OTienLan`/`OGo`) có thêm lựa chọn lý do; lần ghi không trả hiện chip "Không trả: lý do" ở ô Công đoạn cạnh chip `chua_tinh`, ô Tiền ra 0 đ kèm số máy gạch ngang. Theo mockup `khong-tra.html`.
- [ ] **Step 4: Run** test trên và `python -m pytest tests/test_khoan_sua_tay.py -q` (nếu có), `npx tsc --noEmit`. Expected: PASS. Bấm thử: Lương > Khoán theo tổ, bật không trả một lần ghi, số tiền lần đó về 0, tổng người giảm đúng, bỏ cờ trở lại.
- [ ] **Step 5: Commit** `feat(khoan): cờ không trả cho lần ghi, kèm lý do và nhật ký`.

### Task 7: Giá theo khách của lệnh

**Files:**
- Modify: `backend/app/services/san_xuat/viec_khoan.py` (`giai_tuy_chon` nhánh `theo_khach`, truyền khách lúc ghi), `backend/app/services/lsx_service.py` (hàm lấy khách của lệnh), schema khai tuỳ chọn, `frontend/src/pages/danh-muc/fields/KhoanTuyChonGiaTri.tsx`
- Test: `backend/tests/test_khoan_gia_theo_khach.py`

**Interfaces:**
- Consumes: `giai_tuy_chon(t, chon, khach)` (Task 2).
- Produces: `khach_cua_lenh(db, lsx_id: int | None) -> int | None` (`customer_id` qua `order.customer_id`); `giai_tuy_chon` nhận `customer_id: int | None` thay cho tên.

- [ ] **Step 1: Write the failing tests.** `test_khach_trong_bang_ra_gia_rieng`: bảng lưu theo `customer_id`, khách Đại Thắng Lợi ra 300. `test_khach_ngoai_bang_ra_mac_dinh`: ra 150. `test_lenh_khong_co_don_ra_mac_dinh`. `test_ten_tu_do_khong_bao_gio_so_chuoi`: lần ghi ngoài lệnh chỉ có `khach_ten` trùng chữ với khách trong danh mục vẫn ra giá trị mặc định. `test_doi_bang_khach_sau_khi_ghi_khong_doi_lan_cu`: giá chụp ở `gia_tri`.
- [ ] **Step 2: Run** `python -m pytest tests/test_khoan_gia_theo_khach.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `khach_cua_lenh` và nhánh `theo_khach`; kiểu này không hiện ô cho thợ nhập, chỉ chụp. FE: dòng "Theo khách của lệnh" có bảng chọn khách (ô chọn dùng danh mục khách hàng, lưu `customer_id`) và ô "Khách khác bằng".
- [ ] **Step 4: Run** test trên, `npx tsc --noEmit`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(khoan): tuỳ chọn giá theo khách của lệnh`.

### Task 8: Khai kíp ở tổ

**Files:**
- Modify: `backend/app/db_migrations.py` (`0527_to_kip`), `backend/app/models/` (model `ToKip`, `ToKipNguoi` trong file model tổ), `docs/DB_SCHEMA.md`, `backend/app/audit_registry.py`
- Create: `backend/app/services/to_kip_service.py`, router mới trong `backend/app/routers/` (khuôn router phòng ban), `frontend/src/pages/nhan-su-luong/to/KipTo.tsx`
- Test: `backend/tests/test_to_kip.py`

**Interfaces:**
- Produces: `ToKipService.tao(department_id: int, ten: str, nguoi: list[dict{employee_id, ty_le}], actor) -> ToKip`, `.sua(...)`, `.xoa(...)`, `.khop(department_id: int, employee_ids: set[int]) -> ToKip | None`; `GET/POST/PUT/DELETE /api/departments/{id}/kip`; cột `san_xuat_batch_nguoi.ty_le: Numeric(7,4) | None`.

- [ ] **Step 1: Write the failing tests.** `test_tong_ty_le_phai_100`: 40+40 bị `ValueError`. `test_khop_dung_tap_nguoi`: kíp {A 60, B 40} khớp tập {A, B}, không khớp {A}, {A, B, C}. `test_khong_cho_khai_trung_tap_nguoi`. `test_nguoi_phai_thuoc_to_hoac_to_con`. `test_nhat_ky_kip`. `test_quyen_sua_kip_gate_o_router`.
- [ ] **Step 2: Run** `python -m pytest tests/test_to_kip.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** migration, model, service, router; FE khai kíp ở màn Phòng ban/Tổ (bảng kíp, mỗi kíp chọn người và gõ %, báo tổng, một nút Lưu) theo mockup `khai-kip-to.html`.
- [ ] **Step 4: Run** test trên, `python -m pytest tests/test_schema_documented.py -q`, `npx tsc --noEmit`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(khoan): khai kíp chia tỷ lệ cố định ở tổ`.

### Task 9: Chụp tỷ lệ kíp lúc ghi và chia theo kíp

**Files:**
- Modify: nơi tạo `SanXuatBatchNguoi` (`backend/app/services/san_xuat/nguoi_ghi.py`, `san_luong.py`), `backend/app/services/khoan_ky.py` (dựng `w` tại các chỗ dòng 421, 632, 720), `frontend` màn ghi sản lượng (hiện nhãn "Chia theo kíp X")
- Test: `backend/tests/test_khoan_chia_theo_kip.py`

**Interfaces:**
- Consumes: `ToKipService.khop` (Task 8), `SanXuatBatchNguoi.ty_le`.
- Produces: `hop_trong_so(ds, luong_ca_may) -> dict[int, float]` trong `khoan_ky.py`: tỷ lệ kíp nếu mọi người có `ty_le`, ngược lại lương ca máy.

- [ ] **Step 1: Write the failing tests.** `test_khop_kip_chia_60_40`: tiền 1.000.000 chia 600.000 và 400.000 dù lương ca máy khác. `test_khong_khop_kip_chia_theo_luong_ca_may`. `test_may_7_vang_nguoi_quay_ve_luong_ca_may`. `test_sua_kip_sau_khi_ghi_khong_doi_lan_cu`. `test_lan_ghi_cu_ty_le_null_nhu_cu`. `test_chia_kip_nguoi_chua_co_luong_ca_may_van_chia_duoc`. `test_to_truong_va_he_so_cn_van_ap`.
- [ ] **Step 2: Run** `python -m pytest tests/test_khoan_chia_theo_kip.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** khớp và chụp `ty_le` lúc ghi, `hop_trong_so` thay các chỗ dựng `w` của nhánh lần ghi (không đụng nhánh tăng ca khoán, spec vướng 3).
- [ ] **Step 4: Run** test trên và `python -m pytest tests/test_chi_tieu_ngay_khoan.py tests/test_khoan_bac_gia.py -q`. Expected: PASS. Bấm thử: tick đúng bộ người của kíp ở bàn tổ, ghi, Khoán theo tổ hiện 60/40.
- [ ] **Step 5: Commit** `feat(khoan): lần ghi khớp kíp thì chia theo tỷ lệ kíp đã chụp`.

### Task 10: Bù lỗ cố định theo tháng

**Files:**
- Modify: `backend/app/db_migrations.py` (`0528_bu_lo_co_dinh`), `backend/app/models/payroll.py` (`EmployeeSalary.bu_lo_co_dinh`, `PayrollLine.bu_lo_co_dinh`), `backend/app/services/payroll_service.py` (quanh dòng 1748), router và schema hồ sơ lương, `backend/app/audit_registry.py`, `docs/DB_SCHEMA.md`, `frontend` hồ sơ lương
- Test: `backend/tests/test_bu_lo_co_dinh.py`

**Interfaces:**
- Produces: `EmployeeSalary.bu_lo_co_dinh: Decimal | None` (NULL = theo công); dòng lương `bu_lo_co_dinh: bool`; trong `_compute`: `bu_lo_theo_cong` = mức cố định khi bật.

- [ ] **Step 1: Write the failing tests.** `test_khoan_thap_hon_muc_tra_bu`: mức 8.000.000, khoán 5.000.000: `luong_cong == 3.000.000`, `lay_bu_lo`. `test_khoan_cao_hon_muc_khong_bu`. `test_khong_bat_thi_theo_cong_nhu_cu`: NULL cho kết quả bù lỗ theo công y như cũ. `test_tang_ca_khoan_va_cong_them_cong_sau`. `test_muc_khong_nhan_theo_cong_nghi_nua_thang` (giả định đã ghi ở spec vướng 4: không nhân theo công; đổi nếu chủ chọn khác). `test_khong_quyen_xem_tien_khong_thay_muc_trong_json`.
- [ ] **Step 2: Run** `python -m pytest tests/test_bu_lo_co_dinh.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** thay `bu_lo_theo_cong = (daily_rate + don_gia_phu_cap) * cong_bu_lo` bằng mức cố định khi `bu_lo_co_dinh` có số; dòng lương chụp `bu_lo_co_dinh`; ô nhập ở hồ sơ lương kèm cờ, gác quyền tiền ở router; nhật ký `payroll_bu_lo_co_dinh`. FE: ô "Bù lỗ cố định" trong hồ sơ lương, theo mockup `bu-lo-co-dinh.html`.
- [ ] **Step 4: Run** test trên, `python -m pytest tests/test_payroll_khoan.py -q` (file bù lỗ hiện có), `python -m pytest tests/test_schema_documented.py -q`, `npx tsc --noEmit`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(luong): bù lỗ cố định theo tháng trong hồ sơ lương`.

### Task 11: Cột cho việc không gắn lệnh và rà mọi truy vấn lần ghi

**Files:**
- Modify: `backend/app/db_migrations.py` (`0529_batch_viec_ngoai`), `backend/app/models/san_xuat_san_luong.py` (`SanXuatBatch`: `cong_viec_id` thành `int | None`, thêm `department_id`, `cong_doan_id`, `viec_ngoai`), `docs/DB_SCHEMA.md`, mọi truy vấn join lần ghi qua công việc (`backend/app/repositories/*khoan*`, `san_luong`, `kcs`, `board`)
- Test: `backend/tests/test_batch_khong_cong_viec.py`

**Interfaces:**
- Produces: `SanXuatBatch.department_id`, `cong_doan_id`, `viec_ngoai: dict | None` (`{khach_ten, dai, rong, dinh_luong, ...}`); hàm `to_cua_lan_ghi(b, cv) -> int | None` dùng thay cho `cv.department_id` ở chỗ đọc lần ghi (khoan_ky, san_luong_to, khoan_theo_to).

- [ ] **Step 1: Write the failing tests.** `test_batch_cong_viec_null_ghi_duoc`; `test_truy_van_lan_ghi_khoan_ky_thay_lan_ghi_khong_cong_viec`: lần ghi `cong_viec_id NULL` nằm trong kết quả `lan_ghi_khoan` của tổ; `test_board_va_kcs_khong_loi_khi_gap_lan_ghi_khong_cong_viec`; `test_migration_giu_nguyen_dong_cu`: lần ghi cũ được backfill `department_id` từ công việc.
- [ ] **Step 2: Run** `python -m pytest tests/test_batch_khong_cong_viec.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement**: đọc `Grep "cong_viec_id" backend/app` liệt kê từng chỗ join, đổi sang `outer join` hoặc `coalesce(batch.department_id, cv.department_id)`; backfill `department_id`, `cong_doan_id` từ công việc bằng raw SQL; thêm test từng chỗ vừa đổi.
- [ ] **Step 4: Run** test trên và `python -m pytest tests/test_san_xuat_san_luong.py tests/test_khoan_theo_to.py -q` (tên file kiểm bằng `Glob` trước). Expected: PASS.
- [ ] **Step 5: Commit** `refactor(san-xuat): lần ghi có thể không gắn công việc, rà các truy vấn đọc lần ghi`.

### Task 12: Ghi sản lượng không gắn lệnh

**Files:**
- Modify: `backend/app/services/san_xuat/san_luong.py` (hàm ghi ngoài lệnh), `backend/app/services/khoan_ky.py` (`_quy_cach` nhận `viec_ngoai`), router tổ, `frontend` màn Việc của tổ (nút "Ghi việc ngoài lệnh")
- Create: `backend/app/services/san_xuat/viec_ngoai.py`
- Test: `backend/tests/test_ghi_viec_ngoai_lenh.py`

**Interfaces:**
- Consumes: Task 11, `giai_tuy_chon` (Task 2, 7).
- Produces: `ghi_viec_ngoai(db, *, department_id: int, cong_doan_id: int, tot: float, don_vi: str, customer_id: int | None, khach_ten: str | None, chip_lenh: dict[str, float], tuy_chon: dict, nguoi_ids: list[int], actor) -> SanXuatBatch`; `POST /api/san-xuat/to/{department_id}/viec-ngoai`.

- [ ] **Step 1: Write the failing tests.** `test_giay_cat_md_tien_theo_cong_thuc`: công đoạn Cắt có công thức `sl_ghi * dai_in * rong_in / 1000000 * don_gia_khoan`, ghi 1000 tờ dài 790 rộng 1090 ra tiền đúng; `test_khong_tao_ban_giao_khong_tru_kho_khong_dich_tien_do_lenh`; `test_vao_khoan_ky_nhu_lan_ghi_thuong`; `test_thieu_chip_lenh_ma_cong_thuc_can_bi_chan_ro_rang`: báo chip nào thiếu; `test_chi_nguoi_co_quyen_ghi_o_to_do`; `test_chon_khach_danh_muc_vao_gia_theo_khach`: chọn khách trong danh mục thì chip theo khách tra bảng; `test_go_ten_tu_do_ra_gia_tri_mac_dinh`.
- [ ] **Step 2: Run** `python -m pytest tests/test_ghi_viec_ngoai_lenh.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** Quy cách chip lệnh dựng từ `viec_ngoai` thay vì lệnh; kiểm công thức dùng chip nào để báo thiếu; chụp công thức/giá/tuỳ chọn như lần ghi thường (tái dùng `chuan_hoa_khi_ghi`). FE: nút ở bàn tổ mở form chọn công đoạn, chọn khách trong danh mục hoặc gõ tên tự do, ô số theo chip cần, người làm, theo mockup `ghi-khong-gan-lenh.html`.
- [ ] **Step 4: Run** test trên, `npx tsc --noEmit`. Expected: PASS. Bấm thử trọn luồng trên dev-browser (tổ Cắt ghi giấy cắt MĐ, Khoán theo tổ thấy dòng và tiền).
- [ ] **Step 5: Commit** `feat(khoan): ghi sản lượng việc ngoài lệnh, tiền theo công thức khoán`.

### Task 13: Tài liệu

**Files:**
- Modify: `docs/huong-dan-cau-hinh/cau-hinh-he-thong.tex` (mục 4.6 nhãn `danh-muc-khoan` dòng ~1113, thêm khai kíp và bù lỗ cố định ở mục tổ/hồ sơ lương), `docs/huong-dan-viec-cua-to/huong-dan-viec-cua-to-va-kcs.tex` (mục `ghi-san-luong` dòng ~284), `docs/superpowers/specs/2026-12-13-logic-khoan-giai-thich.md`, hai `.pdf` biên dịch lại, ảnh trong `hinh/` và `kich-ban/` của từng cuốn
- Test: biên dịch `xelatex` không lỗi, kiểm liên kết theo `.agents/rules/pdf-docs.md`

- [ ] **Step 1: Đọc** `.agents/rules/pdf-docs.md` rồi viết lại mục 4.6 (tuỳ chọn hai giá trị, bảng bậc, chip hệ thống, bảng chip, ô thử, giá theo khách), mục tổ (kíp), hồ sơ lương (bù lỗ cố định), mục Ghi sản lượng (không gắn lệnh, tick người theo kíp), và nhắc cờ không trả ở phần Khoán theo tổ.
- [ ] **Step 2: Chụp lại** ảnh bằng kịch bản chụp có sẵn trong `kich-ban/` của từng cuốn (không dùng ảnh mockup).
- [ ] **Step 3: Biên dịch** hai file `.tex` bằng `xelatex` (hai lượt), mở PDF kiểm mục lục và liên kết.
- [ ] **Step 4: Cập nhật** `docs/superpowers/specs/2026-12-13-logic-khoan-giai-thich.md` theo logic mới.
- [ ] **Step 5: Commit** `docs(khoan): cập nhật Cấu hình, Việc của tổ và bản giải thích theo tab Khoán mới`.

---

## Migration, cột mới, DB_SCHEMA

| Task | Migration | Thêm vào `docs/DB_SCHEMA.md` |
| --- | --- | --- |
| 1 | 0524, 0525, 0526 | `cong_doan_khoan.gia_tri_chip`; `san_xuat_batch.chip_he_thong_snapshot`, `khong_tra`, `khong_tra_ly_do`, `khong_tra_ghi_chu`, `khong_tra_boi_id`, `khong_tra_luc` |
| 8 | 0527 | bảng `to_kip`, `to_kip_nguoi`; `san_xuat_batch_nguoi.ty_le` |
| 10 | 0528 | `employee_salaries.bu_lo_co_dinh`; `payroll_lines.bu_lo_co_dinh` |
| 11 | 0529 | `san_xuat_batch.department_id`, `cong_doan_id`, `viec_ngoai`; `cong_viec_id` cho phép NULL |

## Tài liệu phải sửa

Cấu hình mục 4.6 (và nơi khai kíp, bù lỗ cố định), Việc của tổ mục Ghi sản lượng, bản giải thích logic khoán; chi tiết ở Task 13.

## Self-review

Phủ spec: A ở Task 1 đến 5; chỗ hở 5 ở Task 6; 4 ở Task 7; 1 ở Task 8 và 9; 2 ở Task 10; 3 ở Task 11 và 12; tài liệu ở Task 13. Tên dùng nhất quán: `giai_tuy_chon`, `chip_he_thong_snapshot`, `ty_le`, `khong_tra`, `viec_ngoai`. Giả định đã nêu để chủ xác nhận trước khi làm: mức bù lỗ cố định không nhân theo công; `cong_viec_id` NULL thay vì công việc giả; lý do không trả là hằng số hệ thống; khách tra theo `customer_id`, tên gõ tự do không bao giờ so chuỗi (chủ chốt 14/12).
