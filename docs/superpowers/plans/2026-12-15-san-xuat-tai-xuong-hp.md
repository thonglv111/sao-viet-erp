# Sản xuất tại xưởng (In Hà Phương) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Khi bật cờ phân hệ `san_xuat_tai_xuong`, In Hà Phương bỏ "Kế hoạch" và "Việc của tổ" dưới từng tổ, thay bằng MỘT mục "Sản xuất tại xưởng" hứng mọi lệnh đã đẩy xuống: quản đốc xem, xin vật tư, Bắt đầu/Tạm dừng/Kết thúc, xem lỗi KCS; kế toán nhập sản lượng từ tờ giấy. Tắt cờ thì Sao Việt Nhật y nguyên.

**Architecture:** Không dựng engine mới. Tái dùng đúng các service đang có (`thuc_thi`, `san_luong`, `ban_giao`, `dau_vao`, `vat_tu_de_nghi`, `vat_tu_nhap_lai`, `kcs`) và đổi ba thứ khi cờ bật: (1) cổng quyền theo tổ (`quyen_to`) đổi thành quyền module `san_xuat_xuong` ở MỘT điểm chặn (`thuc_thi._gate` + `deps.require_quyen_to`), (2) phát hành đẩy việc thẳng vào trạng thái sẵn sàng (không qua Giao của bộ phận), (3) vài luật chỉ-vì-nhiều-người (≥1 thợ, bàn giao khác tổ chờ nhận, bắt buộc việc khoán, chọn người làm) được nới. Thêm một router đọc mới `/api/san-xuat-xuong` (danh sách lệnh, chi tiết lệnh, lệnh trước/sau); các nút ghi của frontend gọi lại đúng endpoint `/api/san-xuat/work-items/...` đang có. Frontend dựng một trang mới trong `frontend/src/pages/san-xuat-xuong/`, ghép lại `ThsxHop`, `VatTuSection`, `ThsxKetQuaKcs`, `ThsxTepLenh`, `PhanTrangDayDu`, `ThanhLoc`.

**Tech Stack:** FastAPI + SQLAlchemy (SQLite khi test), React + Vite + TypeScript, vitest, SSE qua `backend/app/realtime.py`.

**Spec:** `docs/design-san-xuat-mot-nguoi-nhap-ha-phuong.md` (thiết kế đã chốt), mockup `docs/mockups/san-xuat-mot-nguoi-nhap-3-phuong-an.html` phần Phương án A, ảnh `docs/mockups/tham-khao-san-xuat-mot-nguoi-nhap/pa-A-1440.png`, `pa-A-375.png`.

## Global Constraints

- Cờ mới tên đúng `san_xuat_tai_xuong` trong `backend/app/phan_he.py`, mặc định TẮT, bật bằng `PHAN_HE_BAT` (cùng nhóm `CHI_BAT_KHI_KHAI` như `thuong_mai`). Module quyền riêng khoá `san_xuat_xuong`, nhãn "Sản xuất tại xưởng".
- Tắt cờ: mọi đường mã cũ giữ nguyên từng dòng hành vi; mỗi nhánh mới bọc bằng `not phan_he.tat(SAN_XUAT_TAI_XUONG)` (đọc lại mỗi lần như `phan_he_tat()`), có test cờ tắt chứng minh.
- Quản đốc và kế toán gán qua ma trận vai; KHÔNG hardcode theo tên vai hay tên tài khoản.
- Giữ nguyên: cổng Bắt đầu theo vật tư (`trang_thai_vat_tu.chan_bat_dau`), cổng theo hàng đã nhận (`dau_vao.kiem_bat_dau`), trần ghi = số nhận × `he_so_quy_doi` trừ lỗi KCS (`dau_vao.tran_ghi`), tự giao sang bước sau, KCS, nhập kho thành phẩm, đóng lệnh, Phát hành cập nhật.
- Chỉ nắn khi bật cờ: Bắt đầu không đòi ≥1 thợ; giao sang bước sau luôn tự xác nhận; không gác `quyen_to`; ghi sản lượng không bắt buộc việc khoán, không chọn người làm (kể cả khi `san_luong_tung_nguoi` bật), thêm cột `san_xuat_batch.ngay_lam` (DATE, không được sau hôm nay). Người nhập (`created_by`) và giờ nhập (`created_at`, `bat_dau`, `ket_thuc`) vẫn do máy chủ ghi.
- Không tính khoán. Tiền chỉ lộ cho người có quyền, gác ở router (module này không trả số tiền nào).
- Mọi chữ trên UI tiếng Việt dễ hiểu; không nối thông tin bằng `·` hay dấu phẩy; không chữ đậm cho mã và tên; không ETA/"Dự kiến"/vòng % to.
- Người báo/người làm/người duyệt do máy chủ gán từ tài khoản.
- Migration viết vào `backend/app/db_migrations.py` (id kế tiếp sau `0524_ma_giay_vat_tu_khong_phan_biet_hoa_thuong`: `0525`, `0526`), có dòng trong `docs/DB_SCHEMA.md`. Cột Boolean dùng `server_default` `false`/`true`.
- Xác minh: `python -m pytest tests/<file> -q` từ `backend/`, `npx tsc --noEmit` và `npx vitest run <file>` từ `frontend/`. KHÔNG cả bộ pytest, KHÔNG `./init.ps1`, KHÔNG bật Docker. `python` trần trong `backend/` trỏ Postgres dev: không ghi dữ liệu bằng nó.
- Chỉ `git add` đúng file của mình; commit tiếng Việt, tiền tố `feat`/`fix`/`docs`/`chore`; không `Co-Authored-By`. Plan này CHƯA được commit; chỉ commit khi phiên điều phối bảo.

## Review Focus

- Cờ tắt nhưng ai đó vẫn có dòng `san_xuat_xuong` trong ma trận: module phải biến mất (403, không hiện ở ma trận), `MODULE_CUA_PHAN_HE` lo.
- Việc `department_id = NULL` (bước routing không khai tổ) chạy qua toàn luồng bật cờ: Bắt đầu, ghi, giao sang bước sau, KCS Đã xem, vật tư. Người dùng kỳ vọng không văng lỗi 500 hay "tổ không xác định".
- Kế toán ghi bước sau trước bước trước: phải bị trần/cổng chặn bằng câu tiếng Việt chỉ rõ chờ bước nào (cổng và trần không được tắt cùng `quyen_to`).
- Ghi hai lần liên tiếp cùng Ngày làm (kế toán gõ nhiều tờ một ngày): không bị chống-ghi-trùng 30 giây nuốt oan khi số khác nhau, và bị chặn đúng khi bấm đúp cùng số.
- Ngày làm ở tương lai hoặc rỗng: máy chủ chặn bằng câu tiếng Việt, không lưu ngày sau hôm nay; ngày làm rỗng ⇒ lấy hôm nay (giờ xưởng).
- Lệnh đang lọc có 1 lệnh, hoặc đứng ở đầu/cuối trang: Lệnh trước / Lệnh sau phải mờ đúng chỗ và vẫn qua được ranh giới trang.
- Hai người cùng mở một lệnh (quản đốc Bắt đầu lúc kế toán ghi): SSE làm tươi thẻ bước, `expected_version` lệch thì hiện câu tải lại chứ không ghi đè.
- Bước thuê gia công ngoài (`tgc_viec_id`) nằm trong chuỗi: hiện thẻ chỉ-xem, mọi nút khoá kèm lý do, không gọi endpoint ghi.

---

## File Structure

Backend tạo mới:
- `backend/app/services/san_xuat/quyen_xuong.py`: cổng quyền module `san_xuat_xuong` (map việc → action).
- `backend/app/services/san_xuat/xuong.py`: đọc cho module (danh sách lệnh, chi tiết lệnh, lệnh trước/sau, vật tư gộp theo lệnh, lưu ý).
- `backend/app/routers/san_xuat_xuong.py`: router đọc `/api/san-xuat-xuong`.
- `backend/app/schemas/san_xuat_xuong.py`: schema ra.
- Test: `backend/tests/test_phan_he_san_xuat_xuong.py`, `test_san_xuat_xuong_quyen.py`, `test_san_xuat_xuong_phat_hanh.py`, `test_san_xuat_xuong_ghi.py`, `test_san_xuat_xuong_doc.py`, `test_migration_0525_0526_san_xuat_xuong.py`.

Backend sửa: `phan_he.py`, `seed.py` (`MODULES`, ma trận mặc định), `db_migrations.py`, `models/san_xuat_san_luong.py` (`SanXuatBatch.ngay_lam`), `deps.py` (`require_quyen_to`), `services/san_xuat/thuc_thi.py` (`_gate`, `bat_dau`), `services/san_xuat/san_luong.py` (`tao_batch`), `services/san_xuat/ban_giao.py` (`lap_ban_giao`, `_nguoi_nhan`), `services/san_xuat/kcs.py` (`da_xem_loi`), `services/san_xuat/snapshot.py` + `release_update.py` (phát hành), `services/san_xuat/board.py` (`chi_tiet_cong_viec`, `teams`), `services/quyen_to.py` (`quyen_tren_viec`), `schemas/san_xuat.py` (`BatchIn`, batch ra), `routers/san_xuat.py` (`tao_batch`), `main.py` (include router), `docs/DB_SCHEMA.md`.

Frontend tạo mới trong `frontend/src/pages/san-xuat-xuong/`: `SanXuatXuongPage.tsx` (định tuyến danh sách / chi tiết), `DanhSachLenhXuong.tsx`, `ChiTietLenhXuong.tsx`, `HangNeoXuong.tsx`, `ChuoiCongDoan.tsx`, `KhoiCongDoanChon.tsx`, `HopGhiSanLuongXuong.tsx`, `VatTuLenhXuong.tsx`, `QuyCachVaLuuY.tsx`, `useHanhDongXuong.ts` (thay vai trò `exec` của `ThucHienSxPage`), `san-xuat-xuong.css`, cùng test vitest đặt cạnh.

Frontend sửa: `api/client.ts` (kiểu + hàm `api.sanXuatXuong`, thêm `ngay_lam` vào `SxBatchIn`/`SxBatch`), `auth/permissions.tsx` (`PhanHe`), `components/Sidebar.tsx` (mục tĩnh), `components/AppShell.tsx` (ẩn dynamic tổ, route, `tickCua`), `components/PermissionMatrix.tsx` (`MODULE_GROUPS`, nhãn ô), `pages/ThsxExecPanels.tsx` (chỉ `export` thêm `nguonTranGhi`).

---

### Task 1: Cờ phân hệ và module quyền

**Files:**
- Modify: `backend/app/phan_he.py`, `backend/app/seed.py`, `backend/app/db_migrations.py`, `frontend/src/auth/permissions.tsx`, `frontend/src/components/PermissionMatrix.tsx`, `docs/DB_SCHEMA.md` (không đổi bảng, chỉ nếu `modules` có liệt kê)
- Test: `backend/tests/test_phan_he_san_xuat_xuong.py`

**Interfaces:**
- Produces: `phan_he.SAN_XUAT_TAI_XUONG = "san_xuat_tai_xuong"`; `phan_he.tat(SAN_XUAT_TAI_XUONG) -> bool`; module khoá `san_xuat_xuong`; ánh xạ action (dùng ở Task 2): `read`=Xem, `update`=Điều hành (Bắt đầu, Tạm dừng, Kết thúc, nhận/trả khuôn, đổi máy), `record_output`=Ghi sản lượng, `request`=Xin vật tư, `manage_status`=Đã xem lỗi KCS (tái dùng cột có sẵn của `role_permissions`, KHÔNG thêm cột RBAC).

- [ ] **Step 1: Viết test** trong `test_phan_he_san_xuat_xuong.py` theo khuôn `test_phan_he_ha_phuong.py`: `test_mac_dinh_tat` (`settings.phan_he_bat=""` ⇒ `tat("san_xuat_tai_xuong")` và `module_bi_tat("san_xuat_xuong")`), `test_bat_bang_phan_he_bat` (`phan_he_bat="san_xuat_tai_xuong"` ⇒ không tắt, module không bị tắt), `test_module_co_trong_seed_va_matrix` (khoá `san_xuat_xuong` có trong `seed.MODULES`, nhãn "Sản xuất tại xưởng").
- [ ] **Step 2: Chạy** `python -m pytest tests/test_phan_he_san_xuat_xuong.py -q` từ `backend/`. Mong đợi FAIL (chưa có hằng).
- [ ] **Step 3: Sửa `phan_he.py`**: thêm hằng, đưa vào `CHI_BAT_KHI_KHAI` và `CAC_PHAN_HE`, thêm `MODULE_CUA_PHAN_HE[SAN_XUAT_TAI_XUONG] = frozenset({"san_xuat_xuong"})`. Tắt cờ thì module mất hẳn (AuthorizationService coi mọi vai không quyền, kể cả admin), giống `thuong_mai`.
- [ ] **Step 4: Sửa `seed.py`**: thêm `("san_xuat_xuong", "Sản xuất tại xưởng")` vào `MODULES` ngay dưới `thue_gia_cong`. Không cấp mặc định cho vai nào (quản đốc và kế toán do người quản trị tick qua ma trận); `test_seed` hiện có không được đỏ.
- [ ] **Step 5: Migration `0525_san_xuat_xuong_module`**: hàm `_migrate_san_xuat_xuong_module(db)` chèn dòng `modules (key='san_xuat_xuong', label='Sản xuất tại xưởng')` nếu thiếu, raw SQL theo khuôn `_migrate_tgc_quyen` (đọc bảng trước, `WHERE NOT EXISTS`), KHÔNG chép quyền cho vai nào. Nối `MIGRATIONS.append(("0525_san_xuat_xuong_module", ...))` ở cuối file.
- [ ] **Step 6: Frontend**: thêm `"san_xuat_tai_xuong"` vào kiểu `PhanHe` (`auth/permissions.tsx`); trong `PermissionMatrix.tsx` thêm `"san_xuat_xuong"` vào nhóm "Sản xuất" của `MODULE_GROUPS` ngay sau `"thue_gia_cong"`, thêm vào tập `moduleTat` khi `tat("san_xuat_tai_xuong")`, thêm khối nhãn ô chi tiết như `thue_gia_cong`: `can_update` "Điều hành" (hint: Bắt đầu, Tạm dừng, Kết thúc, nhận trả khuôn, đổi máy), `can_record_output` "Ghi sản lượng" (hint: nhập sản lượng từ tờ giấy, giao sang bước sau, sửa số lần ghi), `can_request` "Xin vật tư" (hint: yêu cầu cấp, bổ sung, trả kho), `can_manage_status` "Đã xem lỗi KCS" (hint: bấm đã xem lỗi KCS do bước gây ra), và dòng mô tả module (cạnh `thue_gia_cong` ở bảng mô tả).
- [ ] **Step 7: Chạy** test Step 1 (PASS) và `python -m pytest tests/test_phan_he_ha_phuong.py tests/test_phan_he_tat.py tests/test_giao_dien_khop_may_chu.py tests/test_migration_0511_go_so_ke_tinh_trang_khuon.py -q` (không hỏng cái cũ); `npx tsc --noEmit` từ `frontend/`.
- [ ] **Step 8: Commit** `feat(san-xuat-xuong): cờ phân hệ san_xuat_tai_xuong và module quyền san_xuat_xuong`.

---

### Task 2: Cổng quyền một điểm chặn

**Files:**
- Create: `backend/app/services/san_xuat/quyen_xuong.py`
- Modify: `backend/app/services/san_xuat/thuc_thi.py:79-82` (`_gate`), `backend/app/deps.py:747-778` (`require_quyen_to`), `backend/app/services/quyen_to.py:371` (`quyen_tren_viec`), `backend/app/services/san_xuat/board.py:1290-1320` (`chi_tiet_cong_viec` đoạn `_pham_vi_doc`), `backend/app/services/san_xuat/kcs.py:564` (`da_xem_loi`), `backend/app/services/san_xuat/ban_giao.py:31-38` (`_nguoi_nhan`)
- Test: `backend/tests/test_san_xuat_xuong_quyen.py`

**Interfaces:**
- Produces:
  - `quyen_xuong.MODULE = "san_xuat_xuong"`; hằng hành động `DIEU_HANH`, `GHI_SAN_LUONG`, `XIN_VAT_TU`, `XEM_LOI_KCS`.
  - `quyen_xuong.dang_bat() -> bool` (= `not phan_he.tat(SAN_XUAT_TAI_XUONG)`).
  - `quyen_xuong.gate(db, user, hanh_dong: str) -> None` (PermissionError nếu thiếu ô module).
  - `quyen_xuong.quyen_tren_viec(db, user) -> dict[str, bool]` trả đúng ba khoá cũ `run_order` / `confirm_output` / `warehouse` (để FE dùng lại `chiTiet.quyen`) cộng `xem_loi_kcs`.
  - `thuc_thi._gate(db, user, cv, viec=VIEC_THUC_HIEN, *, xuong=DIEU_HANH)`: cờ bật thì `quyen_xuong.gate(db, user, xuong)` và bỏ qua `gate_to`.

Ánh xạ: `VIEC_THUC_HIEN` ← `update` (mặc định `DIEU_HANH`); `tao_batch` và `sua_so_me` truyền `xuong=GHI_SAN_LUONG` (`record_output`); `VIEC_XAC_NHAN` (đề xuất giao, xác nhận giao) ← `GHI_SAN_LUONG`; `VIEC_KHO` (xin vật tư, bổ sung, trả kho) ← `XIN_VAT_TU` (`request`); `da_xem_loi` ← `XEM_LOI_KCS` (`manage_status`).

- [ ] **Step 1: Viết test** `test_san_xuat_xuong_quyen.py` (fixture quyền: `tests/quyen_to_fixtures.py` + tạo vai có dòng `san_xuat_xuong`): `test_quan_doc_bat_dau_nhung_khong_ghi_duoc` (vai chỉ `read+update+request+manage_status`: `thuc_thi.bat_dau` qua, `san_luong.tao_batch` PermissionError), `test_ke_toan_ghi_duoc_khong_bat_dau` (vai chỉ `read+record_output`), `test_khong_co_dong_quyen_to_van_chay_khi_bat_co` (không dòng `to_sx_*` nào), `test_co_tat_van_gac_theo_to` (cờ tắt ⇒ người có `san_xuat_xuong` mà không có dòng tổ vẫn bị `PermissionError` ở `bat_dau`, tức SVN y nguyên), `test_router_cong_tho_cho_qua_khi_bat_co` (gọi `POST /api/san-xuat/work-items/{id}/bat-dau` bằng token vai quản đốc không dòng tổ ⇒ không 403 ở cổng thô).
- [ ] **Step 2: Chạy** `python -m pytest tests/test_san_xuat_xuong_quyen.py -q`. Mong đợi FAIL.
- [ ] **Step 3: Viết `quyen_xuong.py`** với `gate` dùng `AuthorizationService(...).can(user, MODULE, action)` (chọn đúng cách khởi tạo như `services/thue_gia_cong/phieu_nhan.py` gate quyền module).
- [ ] **Step 4: Sửa `thuc_thi._gate`** thêm tham số `xuong`; sửa các chỗ gọi cần nhóm khác: `san_luong.tao_batch` (`xuong=GHI_SAN_LUONG`), `san_luong.sua_so_me`, `san_luong.them_lot`, `ban_giao` (3 chỗ `VIEC_XAC_NHAN`: map `GHI_SAN_LUONG`), `vat_tu_de_nghi` 2 chỗ, `vat_tu_nhap_lai` 1 chỗ, `khuon_xuat_tra` 2 chỗ (`VIEC_KHO` ⇒ `XIN_VAT_TU`; chỗ `VIEC_THUC_HIEN` ⇒ `DIEU_HANH`). Cách gọn: trong `_gate`, suy `xuong` từ `viec` khi không truyền (`VIEC_XAC_NHAN`→`GHI_SAN_LUONG`, `VIEC_KHO`→`XIN_VAT_TU`, còn lại `DIEU_HANH`); chỉ `tao_batch`/`sua_so_me`/`them_lot` truyền tường minh `GHI_SAN_LUONG` vì chúng đang xài `VIEC_THUC_HIEN`.
- [ ] **Step 5: Sửa `deps.require_quyen_to`**: trước dòng `quyen_to_cua(db, user).co_viec(viec)`, nếu `quyen_xuong.dang_bat()` và `authz.can(user, MODULE, {read:"read", run_order:"update", confirm_output:"record_output", warehouse:"request"}[viec])` thì cho qua; đăng ký `O_QUYEN_DUOC_GAC.update({(MODULE, "read"), (MODULE, "update"), (MODULE, "record_output"), (MODULE, "request"), (MODULE, "manage_status")})` ở thân hàm. Gác thực nằm ở service.
- [ ] **Step 6: Sửa `board.chi_tiet_cong_viec`**: khi cờ bật bỏ `_pham_vi_doc` theo tổ, thay bằng `quyen_xuong.gate(db, user, "read")`-tương đương (ô `read`), `quyen` trả từ `quyen_xuong.quyen_tren_viec`. Sửa `quyen_to.quyen_tren_viec` là KHÔNG cần (hàm vẫn cho đường cũ).
- [ ] **Step 7: Sửa `kcs.da_xem_loi`** (`gate_to_tron(...)` ⇒ `quyen_xuong.gate(... XEM_LOI_KCS)` khi cờ bật) và `ban_giao._nguoi_nhan` (cờ bật: danh sách người nhận thông báo = người có ô `record_output` module, để toast bàn giao vẫn tới kế toán; dùng truy vấn quyền sẵn có của `AuthorizationService`/repo `rbac_repo`, không viết SQL thô).
- [ ] **Step 8: Chạy** test Step 1 (PASS) và `python -m pytest tests/test_quyen_to.py tests/test_san_xuat_ban_giao.py tests/test_san_xuat_kcs.py -q` (cờ tắt, không đổi).
- [ ] **Step 9: Commit** `feat(san-xuat-xuong): cổng quyền module san_xuat_xuong thay quyền theo tổ khi bật cờ`.

---

### Task 3: Phát hành đẩy việc thẳng vào sẵn sàng

**Files:**
- Modify: `backend/app/services/san_xuat/snapshot.py:285-290,449-470` (`_hanh_ly`, `cong_viec_theo_phan_doan`), `backend/app/services/san_xuat/release_update.py` (nơi dựng/ghép công việc mới), `backend/app/services/san_xuat/thuc_thi.py:133-150` (`giao_ca_to`)
- Test: `backend/tests/test_san_xuat_xuong_phat_hanh.py`

**Interfaces:**
- Consumes: `phan_he.tat(SAN_XUAT_TAI_XUONG)`.
- Produces: cờ bật ⇒ mỗi `SanXuatCongViec` Nội bộ mới có `bo_phan_id=None`, `department_id=cd.department_id` (tổ khai ở routing, có thể None), `may_id=may_id or cd.may_id` (snapshot lệnh, không tính thêm), `da_giao_at=now`, `da_giao_by_id=actor.id`, `trang_thai=CV_PHAT_HANH`, không phân công (`giao_ca_to` no-op). Đây là đường "không bộ phận ⇒ coi như đã giao" mà `snapshot.py` đã có sẵn, chỉ thêm `da_giao_at`.

- [ ] **Step 1: Viết test** (dựng lệnh bằng `tests/lenh_sx_fixtures.py`, phát hành bằng `release.phat_hanh`): `test_co_bat_viec_vao_thang_san_sang` (mỗi việc Nội bộ: `bo_phan_id is None`, `da_giao_at is not None`, `trang_thai == "released"`, `may_id` đúng máy bước, KHÔNG dòng `SanXuatPhanCong`), `test_co_tat_viec_chua_giao_nhu_cu` (cờ tắt: `bo_phan_id` khác None khi bước có bộ phận, `da_giao_at is None`), `test_buoc_thue_ngoai_khong_doi`, `test_phat_hanh_cap_nhat_giu_luat_moi` (sau `release_update` việc mới sinh cũng vào thẳng sẵn sàng).
- [ ] **Step 2: Chạy** `python -m pytest tests/test_san_xuat_xuong_phat_hanh.py -q`. Mong đợi FAIL.
- [ ] **Step 3: Sửa `snapshot.py`**: `_hanh_ly` nhận thêm tham số hoặc đọc cờ để trả `bo_phan_id=None` khi cờ bật; sau `repo.flush()` đặt `cv.da_giao_at`, `cv.da_giao_by_id` (người phát hành truyền xuống từ `dung_cong_viec`: thêm tham số `actor=None` có mặc định, `release.phat_hanh` truyền `actor`). `giao_ca_to` thêm `if quyen_xuong.dang_bat(): return` ở đầu.
- [ ] **Step 4: Sửa `release_update.py`** ở chỗ nó đẻ công việc mới, gọi chung hàm dựng (đọc bằng `grep "SanXuatCongViec(" release_update.py` rồi dùng `cong_viec_buoc_lsx` đã có) để cùng luật; nếu nó tự dựng riêng thì thêm đúng ba dòng gán `da_giao_*` ở đó.
- [ ] **Step 5: Chạy** test Step 1 (PASS) và `python -m pytest tests/test_ke_hoach_bo_phan.py tests/test_san_xuat_g5_tich_hop.py -q` (cờ tắt, không đổi).
- [ ] **Step 6: Commit** `feat(san-xuat-xuong): phát hành đẩy việc thẳng sẵn sàng khi bật cờ`.

---

### Task 4: Nắn luật chỉ-vì-nhiều-người, thêm Ngày làm

**Files:**
- Modify: `backend/app/models/san_xuat_san_luong.py` (cột `ngay_lam`), `backend/app/db_migrations.py`, `backend/app/schemas/san_xuat.py:1107` (`BatchIn.ngay_lam: date | None = None`, và schema batch ra có `ngay_lam`), `backend/app/routers/san_xuat.py:832-860` (truyền `ngay_lam`), `backend/app/services/san_xuat/thuc_thi.py:263-283` (`bat_dau`), `backend/app/services/san_xuat/san_luong.py:229-405` (`tao_batch`), `backend/app/services/san_xuat/ban_giao.py:74-103` (`lap_ban_giao`), `backend/app/services/san_xuat/board.py` (dòng `SxBatch` ra thêm `ngay_lam`), `docs/DB_SCHEMA.md` (mục `san_xuat_batch`: bảng cột + dòng "Tất cả cột")
- Test: `backend/tests/test_san_xuat_xuong_ghi.py`, `backend/tests/test_migration_0525_0526_san_xuat_xuong.py`

**Interfaces:**
- Consumes: `quyen_xuong.dang_bat()`.
- Produces: `SanXuatBatch.ngay_lam: Mapped[date | None]` (nullable); `san_luong.tao_batch(..., ngay_lam: date | None = None)`; mọi lỗi bằng `ValueError` tiếng Việt như code hiện có.

Hành vi khi cờ bật:
1. `thuc_thi.bat_dau`: bỏ khối `roster`/`di_lam` (không "Cần giao ít nhất 1 thợ", không "Người được giao đều nghỉ"); không mở `SanXuatKhoangThamGia`; vẫn mở `SanXuatPhienChay`. Mọi cổng khác (BƯỚC GHÉP, `kiem_bat_dau`, máy dừng, khuôn) đứng nguyên.
2. `san_luong.tao_batch`: bỏ `chuan_hoa_khi_ghi` (dùng `o_khoan` = dict cột snapshot `None` y như nhánh `khoan is None`, `cac_phat_sinh=[]`, KHÔNG đọc `repo.khoan_cua_cong_viec`); bỏ `chot_nguoi`/`ghi_nguoi`/`dat_so_luong` (không dòng `san_xuat_batch_nguoi`), `so_luong_nguoi` và `nguoi_ids` từ client bị bỏ qua; `ngay_lam` rỗng ⇒ hôm nay theo giờ xưởng (`gio_xuong.ve_gio_xuong(_moc()).date()`), sau hôm nay ⇒ `ValueError("Ngày làm không được sau hôm nay.")`. `bat_dau`/`ket_thuc` từ client bị bỏ qua, luôn tính bằng `_khoang_luc_bam` (giờ nhập thật do máy chủ).
3. Chống ghi trùng `repo.me_vua_ghi` giữ nguyên cửa 30 giây (so số, người, cửa sổ giờ). Thêm `ngay_lam` vào khoá so khớp chỉ khi tham số hàm repo cho phép mà không đổi chữ ký cũ (xem Step 4).
4. `ban_giao.lap_ban_giao`: `tu_xac_nhan = cung_to or quyen_xuong.dang_bat()`; `trang_thai=BG_XAC_NHAN if tu_xac_nhan`; `xac_nhan_by_id/luc` điền theo `tu_xac_nhan`; cột `cung_to` vẫn lưu `cung_to` THẬT (cổng và trần `dau_vao` đọc hàm `cung_to_cung_lsx`, KHÔNG sửa ⇒ cổng Bắt đầu và trần ghi y nguyên).

- [ ] **Step 1: Viết test migration** `test_migration_0525_0526_san_xuat_xuong.py`: `test_them_cot_ngay_lam_idempotent` (chạy hàm migration hai lần trên SQLite có bảng `san_xuat_batch` cũ không cột ⇒ cột `ngay_lam` có, kiểu DATE, nullable, dòng cũ NULL), `test_module_row_idempotent` (hàm 0525 chạy hai lần chỉ một dòng `modules`).
- [ ] **Step 2: Viết test ghi** `test_san_xuat_xuong_ghi.py` (dựng lệnh ba bước In → Cán màng → Bế qua fixture `san_xuat_me_fixtures.py`, cờ bật, user có `record_output`+`update`): `test_bat_dau_khong_can_tho`, `test_ghi_khong_can_viec_khoan_khong_chon_nguoi` (không `nguoi_ids`/`piece_rate`; batch lưu, `san_xuat_batch_nguoi` rỗng, các cột snapshot khoán None), `test_ghi_bo_qua_so_luong_nguoi_khi_cung_bat_san_luong_tung_nguoi` (gửi `so_luong_nguoi` mà bật cả `san_luong_tung_nguoi` ⇒ vẫn ghi theo `tot`), `test_ngay_lam_luu_va_tra_ra`, `test_ngay_lam_sau_hom_nay_bi_chan` (assert thông điệp đúng), `test_ngay_lam_rong_lay_hom_nay`, `test_nguoi_nhap_va_gio_nhap_do_may_chu` (`created_by == user.id`, `created_at` gần `now`; client gửi `bat_dau/ket_thuc` giả thì cờ bật bỏ qua, cửa sổ giờ vẫn do `_khoang_luc_bam` tính), `test_ghi_hong_va_tot` (`hong` > 0 ⇒ `tong == tot + hong`), `test_tu_giao_sang_buoc_sau_khac_to_xac_nhan_ngay` (hai bước hai tổ khác nhau: `SanXuatBanGiao.trang_thai == BG_XAC_NHAN`, `xac_nhan_by_id == user.id`, `cung_to is False`), `test_cong_bat_dau_buoc_sau_van_chan_khi_chua_nhan` (bước sau Bắt đầu trước khi bước trước ghi ⇒ ValueError "Chưa nhận hàng từ công đoạn trước"), `test_tran_ghi_buoc_sau_theo_so_nhan_nhan_he_so_tru_loi_kcs` (sau khi bước trước ghi 1000 và KCS ghi 100 lỗi, bước sau ghi tối đa `1000 × he_so − lỗi`; ghi vượt ⇒ ValueError "Vượt số nhận"), `test_department_id_none_chay_het_luong` (bước không tổ: Bắt đầu, ghi, giao, đều không lỗi), và cặp cờ tắt: `test_co_tat_bat_dau_van_doi_it_nhat_mot_tho`, `test_co_tat_ghi_van_bat_buoc_viec_khoan_va_nguoi`, `test_co_tat_khac_to_van_cho_xac_nhan`.
- [ ] **Step 3: Chạy** hai file test. Mong đợi FAIL.
- [ ] **Step 4: Cài đặt**: thêm cột model + migration `0526_san_xuat_batch_ngay_lam` (raw `ALTER TABLE san_xuat_batch ADD COLUMN ngay_lam DATE`, đọc `_existing_columns` trước, idempotent); `BatchIn.ngay_lam`; `tao_batch` nhận `ngay_lam` và rẽ nhánh theo cờ như mô tả; `repo.me_vua_ghi` nhận thêm `ngay_lam` tuỳ chọn mặc định `None` (không đổi hành vi cũ), `tao_batch` chỉ truyền khi cờ bật; `bat_dau` rẽ nhánh; `lap_ban_giao` rẽ nhánh; dòng batch ra của `board`/`schemas` có `ngay_lam` (`date | None`).
- [ ] **Step 5: Cập nhật `docs/DB_SCHEMA.md`** mục `san_xuat_batch`: thêm dòng bảng `ngay_lam | Date | — | yes | — | Ngày làm theo tờ giấy (chỉ khi bật cờ san_xuat_tai_xuong, mg 0526); NULL = lần ghi cũ.`, thêm vào "Tất cả cột" (sau `hong`... đặt trước `mo_ta_loi`) và nêu `modules` migration 0525 nếu doc liệt kê module. Chạy `python -m pytest tests/test_schema_documented.py -q`.
- [ ] **Step 6: Chạy** Step 2 + Step 1 (PASS) và `python -m pytest tests/test_san_xuat_ban_giao.py tests/test_san_xuat_dau_vao.py tests/test_san_xuat_nguoi_ghi.py tests/test_san_xuat_gio_luc_bam.py -q`.
- [ ] **Step 7: Commit** `feat(san-xuat-xuong): bắt đầu không cần thợ, ghi không khoán không chọn người, cột ngay_lam, giao luôn tự xác nhận`.

---

### Task 5: API đọc của module

**Files:**
- Create: `backend/app/services/san_xuat/xuong.py`, `backend/app/routers/san_xuat_xuong.py`, `backend/app/schemas/san_xuat_xuong.py`
- Modify: `backend/app/main.py` (include router cạnh `thue_gia_cong`, kèm `chan_khi_tat(SAN_XUAT_TAI_XUONG)` như `thue_gia_cong` ⇒ cờ tắt 404)
- Test: `backend/tests/test_san_xuat_xuong_doc.py`

**Interfaces:**
- Produces (đều gác `read` của module `san_xuat_xuong`, không trả tiền):
  - `GET /api/san-xuat-xuong/lenh?page&size&q&trang_thai[]&co_viec_can_ghi&cho_vat_tu&loi_kcs_cho_xem&tu_ngay&den_ngay&moc&sap_xep` ⇒ `{items: LenhXuongDong[], total, facets: {tong, dang_lam, tam_dung, chua_bat_dau, hoan_thanh, co_viec_can_ghi, cho_vat_tu, loi_kcs_cho_xem}}`; `LenhXuongDong` = `lsx_id, ma, san_pham, khach, han_giao, buoc_dang_lam (ten + vi_tri "xong N/M"), trang_thai, vat_tu_muc, ghi_chu`.
  - `GET /api/san-xuat-xuong/lenh/{lsx_id}` ⇒ đầu lệnh (tên sản phẩm, mã, khách, đơn, số lượng, hạn giao, trạng thái), `buoc[]` (`cong_viec_id, ten, to, trang_thai, da_nhan, da_lam, hong, tran_ghi, bat_dau_luc, ket_thuc_luc, ghi_chu_buoc, so_loi_kcs, so_loi_chua_xem, la_thue_ngoai, version`), `vat_tu[]` (gộp theo món: kế hoạch, đã xin, kho đã xuất, nhập lại, thực dùng, còn thiếu, tình trạng, bước dùng), `de_nghi[]` (bảng Đề nghị + phiếu kho), `quy_cach`, `luu_y` (ghi chú kỹ thuật, ghi chú kế hoạch có người và lúc ghi, dặn dò từng bước), đếm cho hàng neo.
  - `GET /api/san-xuat-xuong/lenh/{lsx_id}/lan-can?<cùng bộ lọc danh sách>` ⇒ `{vi_tri, tong, truoc_id, sau_id}` (tính ở máy chủ trên đúng tập lọc đã sắp).
  - Quyền hiện trên chi tiết (`quyen: {run_order, confirm_output, warehouse, xem_loi_kcs}`) lấy từ `quyen_xuong.quyen_tren_viec`.

Tái dùng: danh sách + chi tiết dựng từ các hàm đọc đang có (`SanXuatRepository.lsx_nhan`, `trang_thai_vat_tu.trang_thai_vat_tu`, `board._vat_tu_cap` cho đối chiếu vật tư từng bước rồi gộp theo món, `dau_vao.tran_ghi`, `ThsxTepLenh` nạp tệp qua endpoint `/work-items/{id}/tep-lenh` sẵn có, lỗi KCS qua `kcs` đã có). Lọc, sắp, phân trang ở SQL, không cắt trong Python.

- [ ] **Step 1: Viết test** `test_san_xuat_xuong_doc.py`: `test_danh_sach_chi_lenh_da_phat_hanh_va_phan_trang` (30 lệnh, `size=25` ⇒ 25 + `total=30`), `test_loc_co_viec_can_ghi` (bước đang chạy chưa ghi đủ trần ⇒ có; xong ⇒ không), `test_loc_cho_vat_tu_dung_khop_chan_bat_dau`, `test_loc_loi_kcs_cho_xem`, `test_cot_buoc_dang_lam_xong_n_tren_m`, `test_facets_khong_tinh_chinh_chip_dang_chon`, `test_chi_tiet_chuoi_buoc_dung_thu_tu_routing`, `test_chi_tiet_buoc_thue_ngoai_la_chi_xem`, `test_vat_tu_gop_theo_mon_con_thieu_do`, `test_lan_can_theo_bo_loc_va_qua_ranh_trang`, `test_khong_tra_so_tien_nao` (chuỗi JSON không chứa `don_gia`, `thanh_tien`, `gia_`), `test_thieu_quyen_read_403`, `test_co_tat_404`.
- [ ] **Step 2: Chạy** `python -m pytest tests/test_san_xuat_xuong_doc.py -q`. Mong đợi FAIL.
- [ ] **Step 3: Cài đặt** `schemas` (Pydantic `model_config` giống schema `lenh_san_xuat`), `services/san_xuat/xuong.py` (hàm `danh_sach(db, user, loc)`, `chi_tiet(db, user, lsx_id)`, `lan_can(db, user, loc, lsx_id)`) và router; đăng ký `app.include_router(san_xuat_xuong.router)` ở `main.py`.
- [ ] **Step 4: Chạy** Step 1 (PASS) và `python -m pytest tests/test_lenh_sx_api.py tests/test_loc_danh_sach_san_xuat.py -q`.
- [ ] **Step 5: Commit** `feat(san-xuat-xuong): API đọc danh sách lệnh, chi tiết lệnh, lệnh trước sau`.

---

### Task 6: Thanh bên, định tuyến, SSE, kiểu API frontend

**Files:**
- Modify: `frontend/src/components/Sidebar.tsx` (mục tĩnh), `frontend/src/components/AppShell.tsx:1255-1326` (ẩn mục động tổ), `frontend/src/components/AppShell.tsx` (case route + `tickCua`), `frontend/src/api/client.ts` (kiểu + `api.sanXuatXuong`, `SxBatchIn.ngay_lam?: string`, `SxBatch.ngay_lam?: string | null`), `frontend/src/pages/ThsxExecPanels.tsx` (`export` thêm `nguonTranGhi`)
- Test: `frontend/src/components/SanXuatXuongNav.test.tsx`

**Interfaces:**
- Produces: nav id `san-xuat-xuong`, nhãn "Sản xuất tại xưởng", icon có sẵn (`factory` hoặc `clipboardList`, chọn một icon đã có trong `IconName`), `module: "san_xuat_xuong"`; trong `NAV` mục "Sản xuất" đặt ngay sau "Lệnh sản xuất"/"Thuê gia công". `api.sanXuatXuong.{danhSach, chiTiet, lanCan}` trả kiểu `LenhXuongList`, `LenhXuongChiTiet`, `LanCan`.

- [ ] **Step 1: Viết test** `SanXuatXuongNav.test.tsx`: `cờ bật ⇒ không có mục "Kế hoạch" và "Việc của tổ" dưới "Tổ sản xuất", có mục "Sản xuất tại xưởng"` và `cờ tắt ⇒ giữ mục tổ và Kế hoạch, không có "Sản xuất tại xưởng"` (dựng như `AppShell` test hiện có nếu có; không có thì test hàm thuần: tách đoạn dựng `sanXuatDong` thành hàm `dungMucToSanXuat(teamList, khbpList, readable, anCoXuong: boolean)` export từ file mới `components/mucToSanXuat.ts` rồi test hàm đó).
- [ ] **Step 2: Chạy** `npx vitest run src/components/SanXuatXuongNav.test.tsx` từ `frontend/`. Mong đợi FAIL.
- [ ] **Step 3: Cài đặt**: tách khối `sanXuatDong` ở `AppShell.tsx:1264-1326` thành hàm thuần (giữ nguyên thân), cờ bật (`phanHeTat` KHÔNG chứa `san_xuat_tai_xuong`) ⇒ trả mảng rỗng; thêm mục tĩnh vào `NAV`; thêm `case "san-xuat-xuong"` render `SanXuatXuongPage` (lazy, như `KeHoachBoPhanPage`) với `eventTick={tickCua("san_xuat", "kho")}`. Chi tiết lệnh dùng URL con (`navParams`/hash theo khuôn `openHoSoLsxId`) để nút Quay lại của trình duyệt về danh sách.
- [ ] **Step 4: Chạy** test Step 1 (PASS) và `npx tsc --noEmit`.
- [ ] **Step 5: Commit** `feat(san-xuat-xuong): mục thanh bên, ẩn Kế hoạch và Việc của tổ khi bật cờ`.

---

### Task 7: Danh sách lệnh (phương án A)

**Files:**
- Create: `frontend/src/pages/san-xuat-xuong/SanXuatXuongPage.tsx`, `DanhSachLenhXuong.tsx`, `san-xuat-xuong.css`
- Test: `frontend/src/pages/san-xuat-xuong/DanhSachLenhXuong.test.tsx`

**Interfaces:**
- Consumes: `api.sanXuatXuong.danhSach`, `ThanhLoc` (`pages/thanh-loc/ThanhLoc`, khuôn `pages/loc-kinh-doanh/dieu-kien-bao-gia.ts`), `PhanTrangDayDu`, `useCauHinhLuoi`.
- Produces: `SanXuatXuongPage({ eventTick }: { eventTick: number })` giữ `?lsx=<id>` trên URL; danh sách truyền xuống chi tiết `bo_loc` hiện tại (để `lan-can` dùng đúng bộ lọc).

Chế độ: cột Mã lệnh, Sản phẩm, Khách hàng, Hạn giao, Bước đang làm (tên bước và "xong N/M" tách bằng hai thẻ nhỏ, không dấu `·`), Trạng thái (chip `--tt-*`), Vật tư, Ghi chú. Chip lọc trạng thái kèm số (`facets`) và ba chip nhanh "Có việc cần ghi", "Chờ vật tư", "Lỗi KCS chờ xem". Kỳ + bộ lọc ghi lên URL; chân bảng `PhanTrangDayDu` 25 dòng; ô cao 34px, chữ 13px.

- [ ] **Step 1: Viết test** (RTL, mock `api`): `hiện 25 dòng và chân bảng PhanTrangDayDu`, `bấm chip "Chờ vật tư" gửi cho_vat_tu=true và ghi lên URL`, `cột Bước đang làm hiện tên bước và "xong 1/5" ở hai thẻ riêng`, `eventTick đổi ⇒ nạp lại`, `không có chữ "·" trong ô nào`.
- [ ] **Step 2: Chạy** test; mong đợi FAIL.
- [ ] **Step 3: Cài đặt** theo mockup A; dùng lại token/chip có sẵn, không hex mới.
- [ ] **Step 4: Chạy** test PASS và `npx tsc --noEmit`.
- [ ] **Step 5: Commit** `feat(san-xuat-xuong): danh sách lệnh có chip lọc nhanh, phân trang và lọc ở máy chủ`.

---

### Task 8: Trang chi tiết lệnh, chuỗi công đoạn, khối công đoạn đang chọn

**Files:**
- Create: `ChiTietLenhXuong.tsx`, `HangNeoXuong.tsx`, `ChuoiCongDoan.tsx`, `KhoiCongDoanChon.tsx`, `useHanhDongXuong.ts`
- Test: `ChuoiCongDoan.test.tsx`, `KhoiCongDoanChon.test.tsx`, `useHanhDongXuong.test.ts`

**Interfaces:**
- Consumes: `api.sanXuatXuong.chiTiet/lanCan`; `api.sanXuat.chiTiet` (endpoint `/work-items/{id}` đang có, đã mở cổng ở Task 2) cho bước đang chọn; `ThsxKetQuaKcs`; `api.sanXuat.batDau/tamDung/ketThuc`, `ThsxTamDungHop` (lý do bắt buộc khi Tạm dừng, dùng lại).
- Produces: `useHanhDongXuong(token): { exec: ThsxExec, batDau(cvId, version), tamDung(cvId, version), ketThuc(cvId, version), daXemLoiKcs(loiId), busy }` (cùng hợp đồng `ThsxExec` của `ThsxExecPanels.tsx:37` để dùng lại form vật tư; hàm nào cần `cvId` nhận tường minh, không lấy `selectedId`); thông điệp toast giữ y như `ThucHienSxPage` ("Đã bắt đầu.", "Đã tạm dừng.", "Đã kết thúc.", "Đã ghi sản lượng.").

Nội dung: đầu trang "← Danh sách", "Lệnh N trên M", nút Lệnh trước/Lệnh sau (mờ ở biên), tên sản phẩm, mã, khách, đơn, số lượng, hạn giao, chip trạng thái, nút In phiếu công nghệ (tái dùng hàm in ở `LenhSxNgan.tsx:185` bằng cách export hàm `inPhieuCongNghe(token, lsxId)` từ file đó, không chép). Hàng neo `position: sticky` (Công đoạn, Vật tư, Quy cách in ấn, Lưu ý, Tệp, kèm số đếm). Chuỗi thẻ ngang mỗi thẻ có chip trạng thái, Đã nhận, Đã làm, Hỏng, thanh mảnh, chip lỗi KCS khi bước có lỗi. Bấm thẻ ⇒ khối "công đoạn đang chọn" ngay dưới: tên bước, tổ, số, trần ghi, mốc giờ, lưu ý của bước, lỗi KCS do bước gây (số lỗi, mô tả, ảnh, nút Đã xem theo quyền `xem_loi_kcs`), nút theo `chiTiet.quyen`: quản đốc Bắt đầu / Tạm dừng / Kết thúc, kế toán Ghi sản lượng; nút mờ kèm câu lý do ngay dưới (lấy nguyên văn lỗi của cổng: vật tư `ly_do_vat_tu`, thiếu đầu vào `dau_vao.thieu_dau_vao`, chưa Bắt đầu thì không ghi được). Không cột thao tác riêng bên phải.

- [ ] **Step 1: Viết test**: `ChuoiCongDoan`: `bấm thẻ chọn bước và giữ viền đủ bốn cạnh`, `thẻ có chip lỗi KCS khi so_loi>0`; `KhoiCongDoanChon`: `quản đốc thấy Bắt đầu, không thấy Ghi sản lượng`, `kế toán thấy Ghi sản lượng, không thấy Bắt đầu`, `nút Bắt đầu mờ kèm lý do khi vật tư chưa sẵn sàng`, `Đã xem lỗi KCS gọi đúng endpoint và đổi thành "đã xem"`, `bước thuê ngoài chỉ xem`; `useHanhDongXuong`: `batDau gọi POST /work-items/{id}/bat-dau với expected_version`, `lỗi 400 hiện nguyên văn câu tiếng Việt của máy chủ`.
- [ ] **Step 2: Chạy** `npx vitest run src/pages/san-xuat-xuong`. Mong đợi FAIL.
- [ ] **Step 3: Cài đặt** như mô tả; SSE: trang nghe `eventTick` ⇒ nạp lại chi tiết lệnh và bước đang chọn (không mất bước đang chọn).
- [ ] **Step 4: Chạy** PASS và `npx tsc --noEmit`.
- [ ] **Step 5: Commit** `feat(san-xuat-xuong): trang chi tiết lệnh với chuỗi công đoạn và khối công đoạn đang chọn`.

---

### Task 9: Hộp Ghi sản lượng

**Files:**
- Create: `frontend/src/pages/san-xuat-xuong/HopGhiSanLuongXuong.tsx`
- Test: `HopGhiSanLuongXuong.test.tsx`

**Interfaces:**
- Consumes: `ThsxHop`, `ChonNgay`, `OGoDinhDang`, `nguonTranGhi` (export ở Task 6), `exec.taoBatch`.
- Produces: `HopGhiSanLuongXuong({ cv, tranGhi, buocSau: {id, ten, dangChay}|null, ngayLamNho?, onXong, onSangBuocSau })`.

Hộp MỚI (không sửa `BatchForm`, vì nó ràng người làm và khoán ở 2.500 dòng chung với SVN): ô Ngày làm theo tờ giấy (`ChonNgay`, tối đa hôm nay), Số tốt kèm trần ghi (thanh trần và câu nguồn như `BatchForm`), Số hỏng, Ghi chú. Hai nút chính: "Ghi sản lượng" và "Ghi và sang bước sau" (chỉ hiện khi `buocSau?.dangChay`; ghi xong gọi `onSangBuocSau(buocSau.id, ngayLam)` để trang chọn thẻ bước sau và giữ Ngày làm). Ctrl + Enter ghi. Ghi xong ở lại trang, toast, thẻ bước cập nhật số. Dòng nhắc: "Ghi xong tự giao lần này sang <bước sau> và <bước sau> nhận luôn. Người nhập và giờ nhập do máy ghi theo tài khoản đang đăng nhập." Điện thoại: `dienThoai="toan"` của `ThsxHop`.

- [ ] **Step 1: Viết test**: `gửi body có ngay_lam, tot, hong, ghi_chu và KHÔNG có nguoi_ids, phat_sinh, so_luong_nguoi`, `ngày sau hôm nay bị chặn ở ô và không gửi`, `vượt trần khoá nút và hiện câu "Vượt số còn ghi được"`, `"Ghi và sang bước sau" chỉ hiện khi bước sau đang chạy`, `bấm Ghi và sang bước sau gọi onSangBuocSau sau khi lưu`, `Ctrl+Enter ghi`.
- [ ] **Step 2: Chạy** vitest file đó; mong đợi FAIL.
- [ ] **Step 3: Cài đặt**; `exec.taoBatch` dùng chung với `useHanhDongXuong` (Task 8).
- [ ] **Step 4: Chạy** PASS và `npx tsc --noEmit`.
- [ ] **Step 5: Commit** `feat(san-xuat-xuong): hộp ghi sản lượng có Ngày làm, Số hỏng và nút sang bước sau`.

---

### Task 10: Vật tư, Quy cách in ấn, Lưu ý, Tệp, điện thoại

**Files:**
- Create: `VatTuLenhXuong.tsx`, `QuyCachVaLuuY.tsx`
- Modify: `san-xuat-xuong.css` (điện thoại)
- Test: `VatTuLenhXuong.test.tsx`, `QuyCachVaLuuY.test.tsx`

**Interfaces:**
- Consumes: form xin/bổ sung/trả kho của `VatTuSection` (`ThsxExecPanels.tsx:1743`) qua `exec.deNghiVatTu`/`suaDeNghiVatTu`/`nhapLaiVatTu`; `ChungTuKhoNoi`; `ThsxTepLenh` (`congViecId` của bước bất kỳ trong lệnh); `ThsxQuyCachThe`.
- Produces: bảng Vật tư (cột Vật tư, Công đoạn dùng, Kế hoạch, Đã xin, Kho đã xuất, Nhập lại, Thực dùng, Còn thiếu đỏ khi > 0, Tình trạng; dòng của bước đang chọn nền nhạt `--rule-hair`); nút chính "Yêu cầu cấp vật tư" khi lệnh chưa xin gì, "Yêu cầu bổ sung" khi đã xin, luôn có "Yêu cầu trả kho"; bảng Đề nghị và phiếu kho (Yêu cầu, Chiều, Cần lúc, Người gửi, Trạng thái, Phiếu kho); Quy cách in ấn (giấy, định lượng, khổ giấy nguyên, khổ tờ in, khổ thành phẩm, cách in, số màu, số kẽm, con/tờ, SL đặt của đơn, mực in theo mặt); Lưu ý của các bộ phận (ghi chú kỹ thuật, ghi chú kế hoạch kèm người ghi và lúc ghi, dặn dò mọi bước ghi rõ bước và tổ, dòng bước đang chọn có viền); Tệp (Xem, Tải về, không sửa).

Điện thoại 375px: hàng neo và chuỗi bước cuộn ngang; vật tư dạng thẻ gọn (tên, chip, Kế hoạch / Kho đã xuất / Còn thiếu; chạm mở đủ cột); nút chính của bước đang chọn dính đáy màn, lý do nằm ngay trên nút (`position: sticky; bottom: 0`, kiểm `space-between` và `min-width` theo khuôn mục "Điện thoại" của `.agents/rules/ui.md`).

- [ ] **Step 1: Viết test**: `lệnh chưa xin gì ⇒ nút chính là "Yêu cầu cấp vật tư"`, `đã xin ⇒ "Yêu cầu bổ sung"`, `luôn có "Yêu cầu trả kho"`, `Còn thiếu > 0 có class cảnh báo đỏ`, `dòng bước đang chọn có nền nhạt`, `Lưu ý hiện tên người ghi và lúc ghi của ghi chú kế hoạch`, `Tệp chỉ có Xem và Tải về`, `không có "·" nối thông tin`.
- [ ] **Step 2: Chạy** `npx vitest run src/pages/san-xuat-xuong`; mong đợi FAIL.
- [ ] **Step 3: Cài đặt** + CSS điện thoại.
- [ ] **Step 4: Chạy** PASS và `npx tsc --noEmit` từ `frontend/`.
- [ ] **Step 5: Commit** `feat(san-xuat-xuong): vật tư, quy cách, lưu ý, tệp và bản điện thoại`.

---

### Task 11: Tài liệu PDF

**Files:**
- Tham chiếu luật: `.agents/rules/pdf-docs.md`. Bản SVN KHÔNG đổi (cờ tắt, màn không hiện) ⇒ báo "không ảnh hưởng tài liệu Sao Việt Nhật" trong báo cáo. Bản HP: repo `D:\jobs\HAPHUONG`, thư mục `docs/huong-dan-ha-phuong/` (hiện có `huong-dan-cau-hinh`, `huong-dan-kinh-doanh`, bộ RIÊNG không chung nguồn `.tex` với SVN).

- [ ] **Step 1: Cấu hình** (`huong-dan-ha-phuong/huong-dan-cau-hinh/*.tex`): thêm mô tả ô quyền của module "Sản xuất tại xưởng" (Xem, Điều hành, Ghi sản lượng, Xin vật tư, Đã xem lỗi KCS) và cách gán cho vai quản đốc, kế toán; chụp lại ảnh ma trận.
- [ ] **Step 2: Cuốn mới** `huong-dan-ha-phuong/huong-dan-san-xuat-tai-xuong/huong-dan-san-xuat-tai-xuong.tex`: hai chương theo người dùng (Quản đốc: danh sách, mở lệnh, xin vật tư, Bắt đầu, Tạm dừng, Kết thúc, xem lỗi KCS; Kế toán: nhập sản lượng từ tờ giấy với Ngày làm, Ghi và sang bước sau), ảnh chụp từ kịch bản tại `kich-ban/` theo khuôn hai cuốn hiện có. Biên dịch XeLaTeX hai lần (`xelatex`, font Times New Roman, `babel[vietnamese]`), 0 tham chiếu treo, dọn `*.aux *.log *.out *.toc`; ghi file `.tex` bằng công cụ ghi trực tiếp, KHÔNG heredoc.
- [ ] **Step 3: Phối hợp**: việc này nằm ở repo HP nên phải làm sau khi code sang HP (HP merge `svn/dev`). Commit `.tex`, `.pdf`, ảnh cùng commit; nêu trong báo cáo cuốn nào đã đổi và cuốn nào "không ảnh hưởng".

---

### Task 12: Xác minh cuối

- [ ] **Step 1: Pytest nhắm file** (từ `backend/`): `python -m pytest tests/test_phan_he_san_xuat_xuong.py tests/test_san_xuat_xuong_quyen.py tests/test_san_xuat_xuong_phat_hanh.py tests/test_san_xuat_xuong_ghi.py tests/test_san_xuat_xuong_doc.py tests/test_migration_0525_0526_san_xuat_xuong.py tests/test_schema_documented.py tests/test_giao_dien_khop_may_chu.py tests/test_audit_registry.py tests/test_phan_he_ha_phuong.py tests/test_phan_he_tat.py tests/test_quyen_to.py tests/test_san_xuat_ban_giao.py tests/test_san_xuat_dau_vao.py tests/test_san_xuat_kcs.py tests/test_ke_hoach_bo_phan.py tests/test_san_xuat_nguoi_ghi.py tests/test_san_xuat_gio_luc_bam.py -q`. Mong đợi toàn xanh; file nào đỏ vì lý do không dính cờ thì ghi rõ trong báo cáo.
- [ ] **Step 2: Frontend**: `npx tsc --noEmit` và `npx vitest run src/pages/san-xuat-xuong src/components/SanXuatXuongNav.test.tsx` từ `frontend/`.
- [ ] **Step 3: Dựng môi trường bấm thử** theo memory `bam-thu-tren-sqlite-khong-bat-docker` (SQLite trong scratchpad, `MINIO_ENDPOINT` rỗng, `khoi_tao_admin`, uvicorn bật qua WMI, vite cổng riêng; không Docker, không đụng Postgres dev). Hai lần chạy backend: `PHAN_HE_BAT=san_xuat_tai_xuong` và để trống.
- [ ] **Step 4: Bấm thử luồng thật trên dev-browser, cờ BẬT** (không API/curl thay bước nào; chuẩn bị dữ liệu bằng UI: tổ, máy, công đoạn, đơn vị, một lệnh ba bước có vật tư, phát hành qua Xếp lịch; tạo hai tài khoản quản đốc và kế toán, gán ô qua ma trận vai): (1) quản đốc vào "Sản xuất tại xưởng" thấy lệnh vừa đẩy, mở lệnh, bấm "Yêu cầu cấp vật tư", điền và gửi; kho (tài khoản kho) lập phiếu xuất; (2) quản đốc bấm Bắt đầu bước 1, thấy nút mờ kèm lý do khi vật tư chưa đủ rồi hết mờ khi đủ; (3) kế toán đăng nhập, mở lệnh qua chip "Có việc cần ghi", bấm Ghi sản lượng ở bước 1, chọn Ngày làm lùi 1 ngày, gõ Số tốt, Số hỏng, Ghi chú, bấm "Ghi và sang bước sau" (cần bước 2 đang chạy: quản đốc Bắt đầu bước 2 trước); thấy thẻ bước 2 được chọn và số Đã nhận tăng; thử gõ Ngày làm mai thấy bị chặn; (4) KCS ghi một lỗi ở bước 1 qua màn KCS; quản đốc thấy chip lỗi KCS, bấm "Đã xem". Chụp màn từng bước, kiểm 1440px và 375px (`resize_window`).
- [ ] **Step 5: Bấm thử cờ TẮT**: khởi động lại backend không có cờ; thanh bên vẫn có "Kế hoạch" và "Việc của tổ" dưới tổ, KHÔNG có "Sản xuất tại xưởng"; mở Việc của tổ thấy hộp Ghi sản lượng y nguyên (ô người làm, việc khoán). Chụp màn.
- [ ] **Step 6: Báo cáo**: liệt kê đã bấm gì, gõ gì, thấy gì từng bước; nêu rõ chỗ dựng dữ liệu phải dùng API (nếu có) và phần nào chưa kiểm.

---

## Self-Review

- Spec coverage: cờ và module (T1), cổng quyền (T2), phát hành sẵn sàng (T3), luật nắn và Ngày làm và migration và DB_SCHEMA (T4), API đọc có lọc và phân trang máy chủ (T5), sidebar ẩn/hiện (T6), danh sách A (T7), chi tiết A (T8), hộp ghi (T9), vật tư/quy cách/lưu ý/tệp/điện thoại (T10), tài liệu (T11), xác minh đúng danh sách bốn luồng và cờ tắt (T12). SSE: T6 (tick) và T8 (nạp lại); backend dùng lại `_phat_sse` nên không thêm kênh mới.
- Gõ lại tên: `quyen_xuong.gate/dang_bat/quyen_tren_viec`, `DIEU_HANH/GHI_SAN_LUONG/XIN_VAT_TU/XEM_LOI_KCS`, `useHanhDongXuong`, `HopGhiSanLuongXuong` nhất quán giữa task.
- Chưa phủ vì thiết kế không đòi: báo cáo sản lượng theo ngày làm (xem mục lệch bên dưới), chấm đỏ/badge riêng cho module, bài ghép chung (công việc `lsx_id = NULL`).

## Chỗ code hiện tại buộc lệch thiết kế hoặc cần chốt

1. "Một mục = một module, action gợi ý" không có cột RBAC trống: `role_permissions` có sẵn ~50 cột `can_*`; plan tái dùng `can_update` (Điều hành), `can_record_output`, `can_request`, `can_manage_status` và chỉ đổi nhãn ở ma trận (giống `thue_gia_cong`). Thêm cột riêng nghĩa là migration + schema + repo + FE; không làm trừ khi chủ muốn.
2. `department_id` không thể bỏ hẳn: nhiều chỗ (SSE `kem_ban_to`, KCS tổ chịu lỗi, `cung_to_cung_lsx`) đọc nó. Plan giữ `department_id = tổ khai ở routing` (ảnh chụp, không tính ngầm), chỉ bỏ bộ phận/nhóm/thợ; bước không khai tổ ⇒ `NULL` và có test chạy hết luồng.
3. `cung_to_cung_lsx` KHÔNG sửa: nếu "luôn tự xác nhận" làm bằng cách coi mọi bước là cùng tổ thì cổng Bắt đầu theo hàng đã nhận và trần theo số nhận bị tắt theo. Plan chỉ đổi `lap_ban_giao` (bàn giao luôn `BG_XAC_NHAN`, vẫn lưu `cung_to` thật) nên cổng và trần vẫn đúng.
4. Ngày làm chỉ lưu và hiển thị; `ngay_cua_me(bat_dau)` vẫn là ngày nhập thật nên tab Sản lượng, Theo dõi sản xuất và báo cáo theo ngày gom theo ngày nhập, không theo Ngày làm. Muốn báo cáo theo Ngày làm phải sửa `san_luong_to` và các báo cáo (việc riêng). Cần chủ chốt.
5. Hộp ghi sản lượng là component mới, không sửa `BatchForm` (ràng người làm và khoán, dùng chung SVN); chấp nhận lặp một phần UI để SVN không rủi ro.
6. Tài liệu HP nằm ở repo `D:\jobs\HAPHUONG` (bộ riêng `huong-dan-ha-phuong/`, hiện chỉ có Cấu hình và Kinh doanh, chưa có cuốn Việc của tổ). Plan thêm cuốn mới và sửa cuốn Cấu hình ở repo đó; không làm được từ thư mục SVN này, cần một phiên HP sau khi merge.
7. Bài ghép chung (công việc `lsx_id = NULL`) và bước thuê gia công ngoài không thao tác được trong module: bài ghép chưa vào danh sách (chưa thấy HP dùng, `BAI_GHEP_ENABLED` đang tắt), thuê ngoài hiện thẻ chỉ-xem.
