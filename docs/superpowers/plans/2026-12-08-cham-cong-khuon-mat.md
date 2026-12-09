# Chấm công có ảnh khuôn mặt: kế hoạch làm

> **Cho phiên làm:** đọc spec trước, rồi làm đúng việc được giao, từng bước một. Không mở subagent. Không commit, không push: làm xong báo phiên điều phối nghiệm thu. Phiên điều phối commit.

**Goal:** Chấm công kèm một ảnh mặt, máy chủ tự so với ảnh mẫu và gắn nhãn để nhân sự lọc, không chặn ai chấm công.

**Architecture:** Ảnh đi trong yêu cầu `/api/attendance/check`. Lượt chấm và việc so mặt ghi cùng một giao dịch Postgres qua PGMQ. Một service Docker riêng lấy từng việc, so bằng OpenCV, ghi kết quả vào lượt.

**Tech Stack:** FastAPI, SQLAlchemy, PostgreSQL 16 + PGMQ cài bằng SQL, OpenCV (YuNet + SFace), React + TypeScript.

**Spec:** [2026-12-08-cham-cong-khuon-mat-design.md](../specs/2026-12-08-cham-cong-khuon-mat-design.md)

## Global Constraints

- Làm thẳng ở `D:\jobs\SVN`, nhánh `dev`. Chỉ sửa file thuộc việc của mình. Không `git add -A`, không stash, không reset hay checkout đè, không đụng `.claude/launch.json`.
- Test: `python -m pytest tests/<file> -q` từ `backend/`, `npx tsc --noEmit` từ `frontend/`. Không chạy cả bộ, không `./init.ps1`. `python` trần trong `backend/` trỏ vào database dev thật.
- Migration mới nối cuối `backend/app/db_migrations.py` (số kế tiếp hiện là 0505). Đọc inspector trước lệnh ghi đầu tiên, raw SQL, chạy lại vô hại, được cả SQLite lẫn Postgres. Cột mới phải có trong `docs/DB_SCHEMA.md`.
- Pytest chạy SQLite và CI không có OpenCV: mọi lời gọi PGMQ và `cv2` nằm sau lớp thay được; `cv2` chỉ import trong hàm.
- Cờ phân hệ `khuon_mat` tắt: hành vi y hệt hôm nay, không camera, không cột ảnh, API ảnh trả 404.
- Chữ trên màn là tiếng Việt thường, không in đậm, không nối bằng dấu chấm giữa, mỗi trạng thái một màu chip theo `docs/UI_DESIGN.md`.
- Không in mật khẩu, không commit bí mật, không xoá hay reset database, không đổi quyền của vai nào.

## Review Focus

1. Kho ảnh treo lúc 7:55: lượt chấm vẫn ghi, trả lời chậm thêm nhiều nhất 2 giây (Việc 2).
2. PGMQ lỗi hoặc chưa cài: lượt chấm vẫn ghi (Việc 2).
3. Một việc bị lấy hai lần: kết quả như nhau, không tạo hai ảnh mẫu (Việc 3).
4. Bỏ lượt VÀO của ca đêm: lượt RA sáng hôm sau không nhảy sang ngày khác (Việc 4).
5. Người phạm vi phòng ban mở ảnh của phòng khác bằng đường dẫn: 403 (Việc 2).

## Các đợt

| Đợt | Phiên | Việc | Xong nghĩa là |
| --- | --- | --- | --- |
| 1 | A | 1 rồi 2 | Gửi ảnh lên, lượt có ảnh, việc nằm trong PGMQ thật |
| 2 | B, C, D chạy cùng lúc | 3 / 4 / 5 | So được mặt; bỏ được lượt; nhân viên chụp được |
| 3 | E | 6 rồi 7 | Nhân sự xem, lọc, bỏ lượt; ảnh cũ tự xoá |
| 4 | F | 8 rồi 9 | Đo tải đạt; app có quyền camera; tài liệu đủ |

Mọi phiên dùng Sonnet 5.5, effort medium. Việc 3, 4, 5 không chung file: B chỉ tạo file mới và sửa Docker; C giữ `attendance_service.py`, `attendance_repo.py`, `routers/attendance.py`, `schemas/attendance.py`; D chỉ ở `frontend/`. Riêng `frontend/src/api/client.ts` C và D cùng sửa: C chỉ thêm hàm mới cạnh `logs`, D chỉ sửa hàm `check`, cả hai sửa từng đoạn, không ghi đè cả file.

Sau mỗi việc, phiên điều phối: đọc diff, chạy lại test, bấm thử luồng thật trên trình duyệt, đạt thì commit. Hỏng thì trả về đúng phiên đó.

---

### Việc 1: Nền dữ liệu, PGMQ, cờ và ô quyền

**Files**
- Tạo: `backend/app/sql/pgmq.sql`, `backend/app/services/hang_doi.py`, `backend/tests/test_khuon_mat_nen.py`
- Sửa: `backend/app/models/attendance.py`, `models/__init__.py`, `db_migrations.py`, `phan_he.py`, `config.py`, `docker-compose.yml`, `.github/workflows/deploy.yml`, `docs/DB_SCHEMA.md`
- Sửa theo khuôn `can_approve_devices` (grep đủ các chỗ): `models/role.py`, `repositories/rbac_repo.py`, `schemas/auth.py`, `schemas/rbac.py`, `seed.py`, `services/rbac_service.py`, `services/role_service.py`, `frontend/src/api/client.ts`, `auth/permissions.tsx`, `components/PermissionMatrix.tsx`, `pages/nhan-su-luong/phong-ban/shared/constants.ts`

**Produces**
- `AttendanceLog` thêm: `anh_url: str|None` (dạng `/api/files/cham-cong-anh/<employee_id>/<tên>.jpg`, để bộ dọn tệp mồ côi nhận ra), `mat_ket_qua: str|None`, `mat_diem: float|None`, `mat_giong_employee_id: int|None`, `bo_luc: datetime|None`, `bo_boi_user_id: int|None`, `bo_ly_do: str|None` (300 ký tự).
- `mat_ket_qua`: rỗng = không áp dụng; `cho`, `dung`, `khong_dung`, `khong_ro`, `khong_anh`, `khong_chac`, `loi`. Chỉ `khong_dung`, `khong_ro`, `khong_anh` ra nhãn.
- Bảng `employee_khuon_mat` (model `EmployeeKhuonMat`): `employee_id` duy nhất, `anh_url` (thư mục `cham-cong-mau`), `vector` (128 số float32, bytes; rỗng khi nhân sự vừa đổi và chưa tính), `nguon` (`tu_dong`/`nhan_su`), `log_id`, `cap_nhat_boi_user_id`, `updated_at`.
- `hang_doi.py`: `HANG_KHUON_MAT = "cham_cong_mat"`; `gui(db, hang, noi_dung: dict) -> None` (không tự commit); `lay(db, hang, an_giay=60) -> ViecHangDoi|None` với `.id`, `.so_lan`, `.noi_dung`; `xong(db, hang, id)`; `cat_di(db, hang, id)`. Không phải Postgres thì dùng danh sách trong bộ nhớ, có `xoa_het()` cho test.
- `phan_he.KHUON_MAT = "khuon_mat"`, thuộc `CHI_BAT_KHI_KHAI`, bật bằng env `KHUON_MAT=true` theo đúng khuôn `APP_DIEN_THOAI`; `deploy.yml` chỉ bật ở nhánh `dev` của repo Sao Việt Nhật.
- Quyền `cham_cong:view_face`, cột `role_permissions.can_view_face`, nhãn "Xem ảnh chấm công, bỏ lượt chấm". Mọi vai mặc định tắt.

**Bước**
- [ ] Lấy `pgmq.sql` bản phát hành mới nhất từ kho `pgmq/pgmq`, ghi số bản và giấy phép ở đầu file.
- [ ] Viết test đỏ: `test_co_tat_mac_dinh` (`phan_he.tat("khuon_mat")` là đúng); `test_quyen_view_face_mac_dinh_tat`; `test_hang_doi_gui_lay_xong` (gửi `{"log_id": 1}`, lấy ra đúng, `xong` rồi lấy tiếp ra `None`); `test_hang_doi_rollback_thi_mat` (gửi rồi rollback, lấy ra `None`).
- [ ] Migration 0505: cột và bảng ở trên, index `(mat_ket_qua, checked_at)`; Postgres mà chưa có schema `pgmq` thì chạy `pgmq.sql` bằng con trỏ psycopg2 thô và `pgmq.create('cham_cong_mat')`; SQLite bỏ qua phần này. Migration 0506: cột quyền.
- [ ] Làm cho test xanh, chạy thêm `test_schema_documented` và test phân quyền sẵn có.
- [ ] Thử trên Postgres 16 thật, database riêng tạo tạm (không phải `svn_erp_trong`): `python -m app.migrate` hai lượt, lượt 2 không làm gì; `gui` rồi `lay` rồi `xong` ra đúng; rollback sau `gui` thì hàng trống. Dán kết quả vào báo cáo. Máy dev chưa bật Docker thì báo điều phối, không tự bật.

### Việc 2: Chấm công kèm ảnh và quyền xem ảnh

**Files**
- Tạo: `backend/app/services/anh_cham_cong.py`, `backend/tests/test_cham_cong_anh.py`
- Sửa: `schemas/attendance.py`, `routers/attendance.py`, `routers/files.py`, `services/attendance_service.py` (`check`), `repositories/attendance_repo.py` (`create_log`)

**Consumes:** Việc 1.

**Produces**
- `CheckIn.anh: str|None`: JPEG dạng base64, không tiền tố `data:`. Giải mã quá 120 KB, sai base64 hoặc không bắt đầu bằng `FF D8 FF` thì coi như không gửi, không trả 422.
- `anh_cham_cong.luu_anh(employee_id: int, du_lieu: bytes) -> str|None`: chờ kho tệp tối đa 2 giây, lỗi trả `None`.
- `anh_cham_cong.gui_so_mat(db, log_id: int) -> bool`: gửi `{"log_id": …}` trong savepoint, lỗi thì ghi log và trả `False`.
- `AttendanceLogOut` thêm `anh_url`, `mat_ket_qua`, `mat_giong_ten`, `bo_luc`, `bo_ly_do`; `GET /logs` xoá `anh_url`, `mat_ket_qua`, `mat_giong_ten` khi người gọi không có `view_face`; `/me/logs` không trả kết quả so mặt.

Ảnh chỉ lưu ngay trước `create_log`, sau khi qua hết kiểm vùng, giờ, máy. `create_log` ghi lượt và gửi việc trong cùng một commit. Đường dẫn `cham-cong-anh` và `cham-cong-mau` trong `files.py`: cho qua khi là hồ sơ của chính người gọi, hoặc có `view_face` và nhân viên nằm trong phạm vi; kiểm trước nhánh 304.

**Bước**
- [ ] Test đỏ, mỗi test một trường hợp:
  - `test_cham_co_anh`: `anh_url` bắt đầu bằng `/api/files/cham-cong-anh/`, `mat_ket_qua == "cho"`, hàng đợi có đúng một việc mang `log_id` đó.
  - `test_cham_khong_anh`: thành công, `mat_ket_qua == "khong_anh"`, hàng đợi trống.
  - `test_ngoai_vung_khong_luu_anh`: không lượt, kho tệp không có tệp mới.
  - `test_bam_lai_90s_khong_luu_them`: hai lần gửi, một lượt, một tệp.
  - `test_kho_anh_treo_van_cham`: kho tệp giả ngủ 10 giây, lượt ghi xong dưới 4 giây, `khong_anh`.
  - `test_hang_doi_loi_van_cham`: `hang_doi.gui` ném lỗi, lượt vẫn ghi và có ảnh.
  - `test_co_tat_bo_qua_anh`: gửi ảnh khi cờ tắt, `mat_ket_qua` rỗng, không lưu tệp.
  - `test_anh_rac_khong_422`: chuỗi bậy, quá to, PNG đều thành `khong_anh`.
  - `test_quyen_xem_anh`: chủ ảnh 200; người khác 403; `view_face` phạm vi phòng với người phòng khác 403; phạm vi tất cả 200; cả với `?w=160` và `If-None-Match`.
- [ ] Làm cho xanh; chạy lại test chấm công, máy chấm công, tệp đang có.

---

### Việc 3: Tiến trình so mặt

**Files**
- Tạo: `backend/app/khuon_mat/__init__.py`, `so_khop.py`, `mo_hinh.py`, `xu_ly.py`, `chay.py`, thư mục `mo_hinh_onnx/`, `backend/requirements-khuon-mat.txt`, `backend/tests/test_khuon_mat_so_khop.py`
- Sửa: `backend/Dockerfile`, `docker-compose.yml`

**Consumes:** `hang_doi`, `AttendanceLog`, `EmployeeKhuonMat`, `anh_cham_cong`.

**Produces**
- `mo_hinh.doc_mat(jpeg: bytes) -> KetQuaDoc` với `.vector: np.ndarray|None`, `.ly_do: str|None` (`khong_thay_mat`, `mat_nho`, `mo`, `toi`). Nhiều mặt thì lấy mặt to nhất.
- `so_khop.ket_luan(vector: list[float], mau_cua_minh: list[float]|None, mau_nguoi_khac: dict[int, list[float]]) -> KetLuan` với `.ket_qua`, `.diem`, `.giong: int|None`, `.lam_mau: bool`; không cần numpy hay `cv2`, test được ở CI.
- `xu_ly.xu_ly_mot_viec(db, doc_mat) -> bool`: có việc thì làm và trả `True`.

Ngưỡng độ giống, để một chỗ trong `so_khop.py`: từ 0,40 là đúng; dưới 0,25 là khác; ở giữa là `khong_chac`. Giống người khác khi đạt từ 0,45 và hơn điểm với mẫu của mình từ 0,10 thì `khong_dung` kèm tên. Chưa có mẫu: giống người khác từ 0,45 thì `khong_dung` kèm tên; ngược lại nhận làm mẫu và `dung`. Ảnh mẫu là bản chép riêng ở `cham-cong-mau`, xoá ảnh lượt không mất mẫu. Mẫu có ảnh mà chưa có vector thì tính trước khi so.

Docker: stage `khuon-mat` đặt trước stage cuối để `build: ./backend` hiện tại không đổi; service `khuon-mat` có `profiles: ["backend"]` (máy chủ không phải sửa `.env`), `cpus: 0.5`, giới hạn 512 MB, `restart: unless-stopped`. Cờ tắt thì nằm chờ, không nạp mô hình. Hàng trống nghỉ 2 giây. Lúc khởi động, lượt còn `cho` quá 1 giờ được gửi lại vào hàng (so trùng không hại gì).

**Bước**
- [ ] Lấy YuNet và SFace bản int8 (khoảng 10 MB) từ OpenCV Zoo, ghi nguồn, giấy phép và SHA-256.
- [ ] Test đỏ `ket_luan`: đúng mặt; khác hẳn; ở giữa; khác mình và giống B; chưa có mẫu; chưa có mẫu nhưng giống B.
- [ ] Test đỏ `xu_ly_mot_viec` với `doc_mat` giả: ghi đúng kết quả; làm cùng việc hai lần chỉ một mẫu; lượt đã bị xoá thì bỏ việc, không lỗi; lượt đã mất ảnh thì bỏ việc; `doc_mat` ném lỗi đến lần thứ 4 thì việc vào kho lưu và lượt là `loi`.
- [ ] Làm cho xanh, dựng image, chạy service với Postgres thật.
- [ ] Thử ảnh mặt thật do điều phối cấp (không tự tải ảnh người lạ): báo điểm giống của cùng người và khác người, thời gian mỗi ảnh, RAM.

### Việc 4: Bỏ lượt chấm và các màn liên quan

**Files**
- Tạo: `backend/tests/test_bo_luot_cham.py`
- Sửa: `services/attendance_service.py`, `repositories/attendance_repo.py`, `routers/attendance.py`, `schemas/attendance.py`, `services/leave_service.py`, `services/overtime_service.py`, `audit_registry.py`, `frontend/src/api/client.ts` (chỉ phần kiểu và hàm gọi)

**Produces**
- `POST /api/attendance/logs/{id}/bo` body `{ly_do}`: cần `view_face`, trong phạm vi, kỳ công đang mở, lý do không rỗng. Lượt đã bỏ thì 400. Audit `bo_luot_cham`. Báo nhân viên ngay qua kênh sẵn có.
- `POST /api/attendance/logs/{id}/lam-mau`: lấy ảnh lượt làm ảnh mẫu, xoá vector, gửi so lại các lượt còn ảnh của người đó. Audit `doi_anh_mau`. Lượt đó đang mang nhãn giống người khác (`mat_giong_employee_id`) thì trả kèm `canh_bao` nêu tên người ấy.
- `GET /logs` thêm lọc `nhan` (nhiều giá trị: `khong_dung`, `khong_ro`, `khong_anh`, `da_bo`); không có `view_face` thì bỏ qua lọc này.
- `GET /api/attendance/khuon-mat/{employee_id}` → `{anh_url, updated_at}`.

Cách loại: `logs_in_range`, `list_by_employee_in_range`, `last_log`, `list_by_employee` vẫn trả đủ. Nơi tính công loại **sau** khi `_gan_ngay_cong` đã gán ngày: `monthly_timesheet`, `_day_punches`. Loại thẳng ở `_chan_da_cham_cong` (nghỉ phép), `_da_cham_vao_tang_ca`, số đi muộn trong ngày, `list_logs_created_after`. Chi tiết ngày vẫn hiện lượt bị bỏ kèm lý do.

**Bước**
- [ ] Test đỏ:
  - bỏ lượt VÀO: công ngày đó về 0, nút kế tiếp không đổi;
  - bỏ lượt RA: không thành ngày treo, `lock_period` chốt được;
  - ca đêm, bỏ lượt VÀO: lượt RA vẫn thuộc ngày công cũ, ngày sau không đổi;
  - kỳ đã chốt: 400, mở lại thì bỏ được;
  - không có quyền 403, ngoài phạm vi 404 hoặc 403 như các đường cùng loại, lý do rỗng 422;
  - bỏ hết lượt trong ngày: duyệt được đơn nghỉ ngày đó;
  - có nhãn `khong_dung` mà không bỏ: chốt công bình thường;
  - bỏ rồi chấm bù: công tính theo lượt bù.
- [ ] Làm cho xanh; chạy lại toàn bộ test chấm công, nghỉ phép, tăng ca, lương liên quan; `npx tsc --noEmit`.

### Việc 5: Màn chụp ảnh của nhân viên

**Files**
- Tạo: `frontend/src/pages/nhan-su-luong/cham-cong/shared/chupMat.ts`, `modals/ChupMatModal.tsx` và test cho cả hai
- Sửa: `tabs/MyCheckInTab.tsx` và test, `frontend/src/api/client.ts` (chỉ hàm `check`), CSS của màn

**Consumes:** trường `anh` của `/check`; cờ `khuon_mat` qua `useTat`.

**Produces:** `chupKhungHinh(video: HTMLVideoElement): string` trả base64 JPEG 320×320 cắt vuông giữa hình, chất lượng 0,8; `ChupMatModal` với `onChamCong(anh: string|null)`, `onDong()`.

Chữ trên màn: **Chụp**, **Đóng**, **Chụp lại**, **Chấm công**, **Chấm công không ảnh**; lỗi camera ghi "Không mở được camera. Bạn vẫn chấm công được, lượt này sẽ ghi là không có ảnh." Hình xem trước lật như gương, ảnh gửi đi không lật. Đóng, rời màn hay ẩn trang thì tắt camera. Gửi lỗi mạng thì giữ ảnh, bấm Chấm công lại được; đang gửi thì khoá nút. Đã biết chắc ngoài vùng thì báo luôn, không mở camera. Bỏ hộp "Xác nhận kết thúc ca" khi cờ bật; cờ tắt giữ nguyên.

**Bước**
- [ ] Test đỏ: cờ tắt thì bấm CHẤM VÀO gọi API như cũ; cờ bật thì mở camera và chưa gọi API; không có gì tự chụp sau 10 giây giả; Chụp, Chụp lại, Chụp, Chấm công gọi API đúng một lần kèm ảnh cuối; Đóng thì không gọi API và camera tắt; camera bị từ chối thì Chấm công không ảnh gọi API với ảnh rỗng; lỗi mạng giữ ảnh.
- [ ] Làm cho xanh, `npx tsc --noEmit`.
- [ ] Bấm thử thật ở cỡ điện thoại 375×812 với camera giả của trình duyệt: chấm vào, chấm ra, Đóng giữa chừng, từ chối camera.

---

### Việc 6: Nhân sự xem ảnh, lọc nhãn, bỏ lượt

**Files**
- Tạo: `cham-cong/modals/XemAnhChamModal.tsx`, `cham-cong/tabs/AnhTheoNguoi.tsx` và test
- Sửa: `tabs/LogsTab.tsx`, `dieu-kien-cham-cong.ts`, `ChamCongPage.tsx`, CSS của màn

**Consumes:** các API của Việc 2 và 4.

Nhật ký thêm cột Ảnh (ô 40px, `?w=160`, `loading="lazy"`) và cột Nhãn; điều kiện "Nhãn" trong thanh lọc, lưu trên URL. Bấm ảnh mở khung lớn hai ảnh cạnh nhau (điện thoại thì xếp dọc), mũi tên trái phải và phím mũi tên sang lượt kế, hết trang thì nạp trang sau. Bỏ lượt chấm hỏi lý do rồi mới gửi. Lượt đã bỏ chữ mờ, nhãn "Đã bỏ" kèm lý do. "Xem theo người" mở từ khung lớn: lưới ảnh một tháng, đổi tháng và đổi người được. Không có quyền `view_face` hoặc cờ tắt thì màn y như hôm nay. Ảnh đã xoá theo hạn thì ô trống, không hiện hình vỡ. Nhân viên thấy lượt bị bỏ kèm lý do ở lịch sử của mình.

**Bước**
- [ ] Test đỏ cho: ẩn hiện theo quyền và cờ; chữ của từng nhãn, gồm "Không đúng mặt, giống Bình"; lọc gửi đúng tham số; bỏ lượt thiếu lý do không gửi; mũi tên sang trang.
- [ ] Làm cho xanh, `npx tsc --noEmit`.
- [ ] Bấm thử thật: lọc, mở ảnh, sang lượt kế, bỏ lượt, xem Bảng công đổi theo, đăng nhập nhân viên thấy thông báo; một lần bằng tài khoản không có quyền.

### Việc 7: Tự xoá ảnh cũ

**Files**
- Tạo: `backend/app/services/don_anh_cham_cong.py`, `backend/tests/test_don_anh_cham_cong.py`
- Sửa: `backend/app/don_dinh_ky.py`, nơi bật các vòng nền

**Produces:** `don_anh_cham_cong(db, store, bay_gio) -> dict` đếm số đã xoá; mỗi lượt tối đa 500 ảnh; xoá cả ảnh thu nhỏ; xong mới để rỗng `anh_url`. Chạy mỗi ngày, chỉ một worker.

**Bước**
- [ ] Test đỏ: đúng mặt 44 ngày còn, 46 ngày mất; `khong_dung` 364 ngày còn, 366 ngày mất; lượt đã bỏ giữ 12 tháng; `khong_chac`, `cho`, `loi` theo 45 ngày; người nghỉ việc mất ảnh mẫu và vector; xoá tệp lỗi thì `anh_url` giữ nguyên để hôm sau xoá tiếp; kết quả so mặt và công không đổi.
- [ ] Làm cho xanh.

---

### Việc 8: Giờ cao điểm

**Files**
- Sửa: `scripts/do-tai/do_tai.py`, màn Chấm công và nơi nạp số báo chung ở frontend
- Tạo: báo cáo ở `scripts/do-tai/ket-qua/`

**Bước**
- [ ] Đo trước khi sửa: 200 và 400 người, kịch bản `daudca`, chưa có ảnh.
- [ ] Thêm ảnh 20 KB vào lượt chấm của kịch bản, tiến trình so mặt chạy cùng.
- [ ] Đếm yêu cầu khi mở app; màn Chấm công nạp phần chấm trước, số báo của màn khác nạp sau khi màn đã hiện.
- [ ] Kiểm `/check` không đẩy thông báo nào tới nhân sự theo từng lượt.
- [ ] Đo lại. Đạt khi 200 người: đủ 200 lượt, không lỗi, 95% lượt chấm không quá 1 giây, chậm hơn lúc chưa có ảnh không quá 20%. Mức 400 chỉ báo số. Ghi thời gian so xong hết hàng đợi.

Đo trên database riêng, không đo lên staging hay production.

### Việc 9: App điện thoại và tài liệu

> 08/12/2026, chủ dự án: chưa cần tài liệu hướng dẫn. Chỉ làm phần app, bỏ qua các bước tài liệu bên dưới.

**Files**
- Sửa: `mobile/android/app/src/main/AndroidManifest.xml` (`CAMERA`, camera không bắt buộc), `mobile/ios/App/App/Info.plist` (`NSCameraUsageDescription`: "App dùng camera để chụp ảnh khi chấm công."), `docs/huong-dan-cau-hinh/cau-hinh-he-thong.tex` cùng PDF và ảnh, `docs/huong-dan-cau-hinh` phần ma trận quyền

**Bước**
- [ ] Thêm quyền camera, kiểm WebView của Capacitor có hỏi quyền; bản app cũ phải rơi vào "Chấm công không ảnh" chứ không treo.
- [ ] Tài liệu Cấu hình, mục Chấm công: chụp ảnh khi chấm, nhãn, bỏ lượt, ảnh mẫu, thời hạn giữ ảnh, ô quyền mới. Biên dịch XeLaTeX hai lần, không tham chiếu treo.
- [ ] Grep ba cuốn còn lại, nói rõ có ảnh hưởng hay không.

---

## Nghiệm thu cuối

Phiên điều phối tự làm trên máy dev, rồi lặp lại trên staging khi chủ dự án bảo đẩy:

1. Nam chấm vào lần đầu: ảnh thành ảnh mẫu, không nhãn.
2. Bình cầm máy Nam chấm: lượt vẫn ghi, vài giây sau có nhãn "Không đúng mặt, giống Bình" (Bình đã có mẫu).
3. Che mặt: "Không rõ mặt". Từ chối camera: "Không có ảnh". Đều chấm được.
4. Nhân sự lọc nhãn, bỏ lượt của bước 2: Bảng công đổi, Nam nhận thông báo, chốt công không bị chặn.
5. Tắt tiến trình so mặt, chấm ba lượt, bật lại: ba lượt được so bù.
6. Tắt cờ: chấm công như hôm nay.
7. Một điện thoại thật do chủ dự án cầm, trên staging.
