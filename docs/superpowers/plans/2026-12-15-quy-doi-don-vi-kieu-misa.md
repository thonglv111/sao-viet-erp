# Quy đổi đơn vị kiểu MISA: kế hoạch làm

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tỷ lệ đơn vị chuyển đổi khai một lần trên Vật tư khác (Giấy chỉ đọc), mọi màn mua, kho, tồn đọc qua một hàm máy chủ, đơn mua thêm đơn vị mới một bước ngay trong ô ĐVT.

**Architecture:** Cột JSON `ty_le_them {mã: tỷ lệ}` cạnh `don_vi_them`. Dòng có tỷ lệ thành một cạnh `{tu_ma, den_ma: ĐVT chính, he_so}` nối vào `cap_rows` trước khi gọi `quy_doi_service.don_vi_dung_duoc`, nên `VatLieuKhoService.quy_ve_goc` (cửa duy nhất) tự trả hệ số; cặp chung và luật giấy đứng trước, bảng mặt hàng chỉ nhận đơn vị khác nhóm. Giao diện chỉ nhân với hệ số máy chủ trả.

**Tech Stack:** FastAPI, SQLAlchemy, pytest (SQLite), React + Vite + TypeScript, vitest.

**Spec:** [docs/superpowers/specs/2026-12-15-quy-doi-don-vi-kieu-misa-design.md](../specs/2026-12-15-quy-doi-don-vi-kieu-misa-design.md). Mockup: [docs/mockups/quy-doi-don-vi-kieu-misa.html](../../mockups/quy-doi-don-vi-kieu-misa.html).

## Global Constraints

- Làm thẳng trên `dev` ở `D:\jobs\SVN`; chỉ `git add` đúng file mình sửa; không `git add -A`, không `git stash`, không `--no-verify`.
- Commit tiếng Việt, tiền tố `feat`/`fix`/`docs`/`refactor`, KHÔNG dòng `Co-Authored-By`. Không push trừ khi được bảo.
- Không chạy `./init.ps1`, không chạy cả bộ pytest. Backend: `python -m pytest tests/<file> -q` từ `backend/`. Frontend: `npx tsc --noEmit` và `npx vitest run <file>` từ `frontend/`.
- `python -c` trong `backend/` trỏ vào Postgres dev thật; soi dữ liệu thì viết test tạm.
- Migration: số `0528_ty_le_don_vi_chuyen_doi`, grep lại `MIGRATIONS.append` trước khi viết (phiên khác có thể đã lấy 0528; working tree còn `0508` chưa commit của phiên khác, không đụng). Raw SQL `text()`, đọc cột trước lệnh ghi đầu, không ORM full-select.
- Mọi cột mới phải có trong `docs/DB_SCHEMA.md` (hook pre-commit chặn).
- Tỷ lệ: số > 0, làm tròn 6 chữ số thập phân, chỉ phép nhân. Giấy: máy chủ giữ luật 24/10 (chỉ tờ và kg), `ty_le_them` của giấy khác rỗng ⇒ 422, cho tới khi chủ dự án chốt (spec §11).
- Câu lỗi tiếng Việt dễ hiểu, đúng chữ spec: cùng nhóm "“tấn” đã đổi được sang “kg” ở danh mục Đơn vị và quy đổi, không khai ở đây."; còn tồn nhóm cũ "Còn 12 thùng tồn đếm riêng theo thùng, xuất hết trước khi khai tỷ lệ."; đổi ĐVT chính "Tỷ lệ đang tính theo cuộn, xoá hoặc khai lại các dòng Đơn vị chuyển đổi trước khi đổi ĐVT chính."
- UI: không in đậm, không nối dữ liệu bằng `·` hay dấu phẩy, ô số dùng `OGoDinhDang`, ô chọn dùng `components/Select.tsx`, focus viền `--rust` + quầng slate.
- Sửa route hay schema backend thì khởi động lại uvicorn trước khi bấm thử.

## Review Focus

1. Gõ tỷ lệ "12,5" bằng bộ gõ Việt hay dấu phẩy thập phân: phải lưu 12.5, không thành 125 (Task 7 test `docTyLe`, Task 6 test Excel `kiện=12,5`).
2. Đổi ĐVT chính khi bảng đã có tỷ lệ: phải bị chặn bằng câu spec luật 15, không lặng lẽ giữ tỷ lệ sai nghĩa (Task 2 test `test_doi_dvt_chinh_khi_con_ty_le_bi_chan`).
3. Hai người cùng thêm kiện từ đơn mua: người sau nhận 409, ô ĐVT nạp lại và chọn kiện có sẵn, không mất dòng (Task 5 test `test_them_lan_hai_tra_409`, Task 8 test `them xong 409 thi nap lai va chon`).
4. Đơn vị đã ngừng dùng ở danh mục Đơn vị mà còn nằm trong bảng mặt hàng: dòng cũ vẫn quy được, ô tìm không gợi ý nó (Task 3 test `test_don_vi_ngung_dung_van_quy_duoc`).
5. Xoá dòng thùng khi còn đơn mua chưa về hết theo thùng: bị chặn, kể rõ còn gì (Task 2 test `test_bo_dong_dang_dung_bi_chan`).

---

### Task 1: Cột `ty_le_them`, migration 0528, backfill

**Files:**
- Modify: `backend/app/models/vat_lieu_kho.py` (thêm cột ở `GiayNguyen` dưới `don_vi_them` dòng ~83 và `VatTuInAn` dòng ~148)
- Modify: `backend/app/db_migrations.py` (hàm `_migrate_ty_le_don_vi_chuyen_doi` + `MIGRATIONS.append` cuối file)
- Modify: `docs/DB_SCHEMA.md` (mục `giay_nguyen` ~3718, `vat_tu_in_an` ~3748, đoạn `don_vi_them`, ghi chú `don_vi_quy_doi` ~4106), `backend/app/models/don_vi_do.py` (docstring đầu: thay `material.don_vi_phu` bằng `ty_le_them`)
- Test: `backend/tests/test_ty_le_don_vi_chuyen_doi_migration.py`

**Interfaces:**
- Produces: `GiayNguyen.ty_le_them`, `VatTuInAn.ty_le_them: Mapped[dict[str, float] | None]` (JSON, nullable). Khoá là mã đơn vị chữ thường, phải nằm trong `don_vi_them`.

- [ ] **Step 1: Viết test hỏng**

Dựng bảng bằng `create_all`, xoá cột `ty_le_them` không làm được trên SQLite nên test gọi thẳng hàm migration trên dữ liệu chèn bằng `text()`:
```python
def test_backfill_lay_ty_le_lan_mua_moi_nhat(db): ...
    # vat_tu keo: don_vi_gia="kg", don_vi_them=["thung","hop"]
    # purchase_request_lines: (id=1, thung, quy_doi=15), (id=2, thung, quy_doi=20), hop không có dòng nào
    _migrate_ty_le_don_vi_chuyen_doi(db)
    assert ty_le_them(keo) == {"thung": 20.0}
def test_backfill_bo_qua_don_vi_con_lo_ton(db): ...
    # stock_lots hang_loai="vat_tu", don_vi_goc="thung", sl_con_lai=3
    assert ty_le_them(keo) in (None, {})
def test_backfill_khong_dung_giay_thanh_pham_hang_thuong_mai(db): ...
def test_chay_lai_khong_ghi_de(db): ...
    # ty_le_them đã {"thung": 50} thì giữ 50
```

- [ ] **Step 2:** `python -m pytest tests/test_ty_le_don_vi_chuyen_doi_migration.py -q` → FAIL (import lỗi).
- [ ] **Step 3:** Thêm cột ở hai model, viết `_migrate_ty_le_don_vi_chuyen_doi(db)` đúng spec §5 bước 1–5, append `("0528_ty_le_don_vi_chuyen_doi", _migrate_ty_le_don_vi_chuyen_doi)`. Ghi `DB_SCHEMA.md`.
- [ ] **Step 4:** Chạy lại test → PASS. Chạy thêm `python -m pytest tests/test_schema_documented.py -q` → PASS.
- [ ] **Step 5:** Commit `feat(vat-lieu): cột tỷ lệ đơn vị chuyển đổi trên Giấy và Vật tư khác, điền từ lần mua gần nhất (mg 0528)`.

### Task 2: Danh mục kiểm và lưu tỷ lệ, nhật ký

**Files:**
- Modify: `backend/app/services/vat_lieu_kho_service.py` `_kiem_don_vi_them` (dòng ~220), `_chot_don_vi_giay` (~335)
- Modify: `backend/app/repositories/vat_lieu_kho_repo.py` `noi_dung_don_vi` (~234) nếu cần trả thêm lô theo đơn vị
- Modify: `backend/app/schemas/vat_lieu_kho.py` (vào, ra của Giấy, Vật tư khác: `ty_le_them: dict[str, float] | None = None`)
- Modify: `backend/app/services/nhat_ky_danh_muc.py` (nhãn ~80, định dạng dict ~440)
- Test: `backend/tests/test_don_vi_chuyen_doi_danh_muc.py` (dùng `_admin`, `_don_vi`, `_tao_vt`, `_sua` từ `tests/test_mat_hang_nhieu_don_vi.py`)

**Interfaces:**
- Consumes: cột Task 1.
- Produces: PUT/POST `/api/vat-lieu-kho/vat-tu-in-an` nhận và trả `ty_le_them`; `_kiem_don_vi_them(kind, data, obj)` chuẩn hoá `data["ty_le_them"]` về `{mã: float}` hoặc `None`.

- [ ] **Step 1: Viết test hỏng**
```python
def test_luu_ty_le_va_doc_lai(client): # don_vi_them=["thung"], ty_le_them={"Thùng": "15"} → ra {"thung": 15.0}
def test_ty_le_khong_duong_bi_chan(client): # 0, -1, "abc" → 422
def test_khoa_ty_le_ngoai_don_vi_them_bi_bo(client): # ty_le_them={"hop": 3}, don_vi_them=["thung"] → 422 "hộp chưa có trong bảng"
def test_cung_nhom_bi_chan_dung_cau(client): # don_vi_them=["tan"] trên keo kg → 422 chứa "“tấn” đã đổi được sang “kg” ở danh mục Đơn vị và quy đổi, không khai ở đây."
def test_dien_ty_le_khi_con_lo_nhom_cu_bi_chan(client): # lô vat_tu don_vi_goc="thung" sl_con_lai=12 → 422 "Còn 12 thùng tồn đếm riêng theo thùng, xuất hết trước khi khai tỷ lệ."
def test_doi_dvt_chinh_khi_con_ty_le_bi_chan(client): # keo kg có {"thung":15}, sửa don_vi_gia="to" → 422 câu luật 15 với "kg" thay "cuộn"
def test_bo_dong_dang_dung_bi_chan(client): # đơn mua chưa về theo thùng → bỏ thùng 422 "Chưa bỏ được đơn vị “thùng”: 1 dòng đơn mua chưa về hết."
def test_giay_gui_ty_le_bi_chan(client): # giấy ty_le_them={"kien": 250} → 422
def test_lam_tron_6_chu_so(client): # 12.3456789 → 12.345679
def test_nhat_ky_ghi_ty_le(client): # sửa 15 → 20, /api/audit-logs có "Tỷ lệ đơn vị chuyển đổi" và "1 thùng = 20 kg"
```
- [ ] **Step 2:** Chạy file test → FAIL.
- [ ] **Step 3:** Mở rộng `_kiem_don_vi_them`: chuẩn hoá khoá về mã (cùng lối `don_vi_them`), kiểm số, kiểm khoá ⊂ `don_vi_them`, luật 14 (đọc lô qua `repo.noi_dung_don_vi(...)["ton"]`), luật 15 (so `don_vi_gia` cũ và mới khi `ty_le_them` của obj còn dòng). Câu cùng nhóm thay câu cũ "đã nằm trong nhóm của". `_chot_don_vi_giay` từ chối `ty_le_them` khác rỗng. Nhật ký: nhãn `"ty_le_them": "Tỷ lệ đơn vị chuyển đổi"`, dict hiện mỗi khoá "1 <tên> = <số> <tên ĐVT chính>".
- [ ] **Step 4:** Chạy file test mới và `tests/test_mat_hang_nhieu_don_vi.py`, `tests/test_giay_luon_co_to_kg.py` → PASS (sửa assert câu cũ nếu test cũ khẳng định câu "đã nằm trong nhóm").
- [ ] **Step 5:** Commit `feat(vat-lieu): danh mục lưu tỷ lệ đơn vị chuyển đổi, chặn trùng nhóm, ghi nhật ký`.

### Task 3: Một hàm quy đổi

**Files:**
- Modify: `backend/app/services/vat_lieu_kho_service.py`: `_quy_cach_cua` (~728) → `_canh_mat_hang`, `_don_vi_tu` (~960), `quy_ve_goc` (~745), `quy_tu_don_vi` (~807), `can_ty_le` (~286), `don_vi_kho_cho_mua` (~297)
- Modify: `backend/app/services/kho_giay.py`: `don_vi_khai` (~114), `GocMatHang.goc` (~155)
- Modify: `backend/app/schemas/vat_lieu_kho.py` `DonViDungDuocRow` thêm `nguon: str | None`, `ty_le_danh_muc: float | None`
- Test: `backend/tests/test_quy_doi_mot_ham.py`

**Interfaces:**
- Produces:
  - `VatLieuKhoService._canh_mat_hang(hang_loai: str, obj) -> list[dict]` trả `canh_quy_cach(u, ty_le, obj.don_vi_gia)` cho mỗi khoá `ty_le_them`.
  - `VatLieuKhoService.quy_ve_goc(hang_loai, hang_id, dvt, so_luong, *, goc=None, kho_rong=0, kho_dai=0, info=None, obj=None, ty_le_dong: float | None = None) -> dict` thêm khoá `nguon` ∈ `"goc" | "cap_chung" | "giay" | "mat_hang" | "dong"`.
  - Mỗi dòng `ds` của `don_vi_cua_mat_hang` có `nguon`, `ty_le_danh_muc` (chỉ dòng `mat_hang`).
  - `kho_giay.don_vi_khai(obj) -> list[str]`: ĐVT chính + đơn vị thêm KHÔNG có khoá trong `ty_le_them`.
  - `GocMatHang.goc(dvt, khai, ty_le: dict[str, float] | None = None) -> str | None`.
  - `can_ty_le(obj, dvt, gm=None) -> bool`: True khi `dvt` là dòng bảng chưa có tỷ lệ.
  - `don_vi_kho_cho_mua(hang_loai, hang_id, dvt, *, obj=None, gm=None) -> str | None`: ĐVT chính khi `dvt` là dòng bảng (có hay chưa tỷ lệ).
  - `VatLieuKhoService.la_don_vi_mat_hang(obj, dvt) -> bool`: `dvt` (mã hay tên) nằm trong `don_vi_them` của vật tư khác và không cùng nhóm cặp chung với ĐVT chính.

- [ ] **Step 1: Viết test hỏng** (keo kg, thùng = 15 qua PUT danh mục; tấn = 1.000 kg là cặp chung từ `_don_vi()`)
```python
def test_thung_quy_ve_kg_theo_danh_muc(): assert quy_ve_goc("vat_tu", keo, "thung", 10)["sl_goc"] == 150 and r["nguon"] == "mat_hang"
def test_ty_le_dong_thang_danh_muc(): assert quy_ve_goc(..., "thung", 10, ty_le_dong=14.8)["sl_goc"] == 148 and r["nguon"] == "dong"
def test_tan_van_di_cap_chung(): assert quy_ve_goc(..., "tan", 2)["sl_goc"] == 2000 and r["nguon"] == "cap_chung"
def test_ds_co_thung_kem_ty_le(): # GET /mat-hang/vat_tu/{id}/don-vi → dòng thung he_so_ve_goc 15, nguon "mat_hang", ty_le_danh_muc 15
def test_thung_chua_ty_le_van_la_nhom_rieng(): # don_vi_khai == ["kg","thung"], can_ty_le(...,"thung") is True
def test_thung_co_ty_le_vao_nhom_chinh(): # don_vi_khai == ["kg"], GocMatHang.goc("thung", ["kg"], {"thung":15}) == "kg", can_ty_le False, don_vi_kho_cho_mua == "kg"
def test_giay_kg_ra_to_khong_doi(): # C150 650x860 1.000 kg → ≈ 11.926 tờ như test_mua_quy_doi
def test_don_vi_ngung_dung_van_quy_duoc(): # đặt DonViDo thung active=False → quy_ve_goc vẫn ra 150
```
- [ ] **Step 2:** Chạy → FAIL.
- [ ] **Step 3:** Cài theo spec §4 thứ tự 1–5. `_don_vi_tu` nối `self._canh_mat_hang(...)` vào `cap_rows`, gắn `nguon` cho mỗi dòng `ds` (đơn vị gốc ⇒ `goc`, có trong `ty_le_them` hoặc đường đi qua cạnh mặt hàng ⇒ `mat_hang`, còn lại `cap_chung`). `quy_ve_goc` với `ty_le_dong` và đơn vị `mat_hang` ⇒ `sl_goc = so_luong × ty_le_dong`, `nguon="dong"`. Mọi nơi đang gọi `GocMatHang.goc(..., khai)` cho vật tư khác truyền thêm `obj.ty_le_them` (grep `\.goc(`).
- [ ] **Step 4:** Chạy file mới và `tests/test_kho_giay.py`, `tests/test_mat_hang_nhieu_don_vi.py`, `tests/test_don_vi_ncc_luu_ma.py` → PASS.
- [ ] **Step 5:** Commit `refactor(vat-lieu): quy_ve_goc đọc tỷ lệ danh mục của mặt hàng sau cặp chung và luật giấy, trả nguồn hệ số`.

### Task 4: Cặp chung không được đè bảng mặt hàng

**Files:**
- Modify: `backend/app/services/don_vi_do_service.py` (hàm lưu cặp, tìm `find_cap`)
- Test: `backend/tests/test_don_vi_chuyen_doi_danh_muc.py` (thêm)

**Interfaces:**
- Consumes: `ty_le_them` Task 1.

- [ ] **Step 1: Test hỏng** `test_cap_chung_noi_hai_don_vi_cua_mot_mat_hang_bi_chan`: keo khai `thung: 15`, `hop: 2` (hộp khác nhóm kg); POST `/api/don-vi/quy-doi` `1 thung = 12 hop` → 422 chứa tên "Keo ZZKEO". Cặp `1 thung = 12 hop` khi không mặt hàng nào khai cả hai → 200.
- [ ] **Step 2:** Chạy → FAIL.
- [ ] **Step 3:** Trước khi lưu cặp `(a, b)`: tính cụm sau khi thêm cặp (`quy_doi_service.cum_tinh`), tìm `vat_tu_in_an`/`giay_nguyen` có ít nhất hai mã thuộc cụm đó trong {`don_vi_gia`} ∪ khoá `ty_le_them` ⇒ 422 "Cặp này làm <tên mặt hàng> có hai cách đổi thùng sang hộp; sửa bảng Đơn vị chuyển đổi của mặt hàng trước." Đọc bằng repository, một truy vấn.
- [ ] **Step 4:** Chạy → PASS, thêm `tests/test_don_vi_do*.py` liên quan → PASS.
- [ ] **Step 5:** Commit `fix(don-vi): chặn cặp quy đổi chung làm một mặt hàng có hai tỷ lệ cho một cặp đơn vị`.

### Task 5: Mua hàng, kho, tồn, kế hoạch gọi một hàm; endpoint thêm tại chỗ

**Files:**
- Modify: `backend/app/services/purchase_service.py`: `quy_dong_mua_ve_kho` (282), `_chot_don_vi_dong` (2934), `_nap_so_kho` (2995)
- Modify: `backend/app/services/stock_voucher_service.py`: `_nhap_theo_don_vi_mua` (157), nhánh `so_kho = qty * float(rl.quy_doi)` (321)
- Modify: `backend/app/routers/kho_request.py` `_so_nhap_kho` (165)
- Modify: `backend/app/services/kho_nhap_tay.py` `_don_vi_mua_xem` (1199) và chỗ gọi (1196)
- Modify: `backend/app/services/vat_lieu_kho_service.py`: gỡ `them_don_vi_them`, thêm `them_don_vi_chuyen_doi`
- Modify: `backend/app/routers/vat_lieu_kho.py`: gỡ `_gan_ty_le_cu` (326) và hai chỗ gọi; thêm route POST
- Modify: `backend/app/schemas/vat_lieu_kho.py`: gỡ `ty_le_cu`; thêm `ThemDonViChuyenDoiIn {don_vi: str, ty_le: float}`
- Modify: `backend/app/repositories/purchase_repo.py` `ty_le_cac_dong_cu` (1308): giữ nếu migration dùng, không thì gỡ
- Test: sửa `backend/tests/test_mua_quy_doi.py`, viết lại `backend/tests/test_don_vi_them_khi_mua.py` thành test endpoint, sửa `backend/tests/test_ton_xem_don_vi_mua.py`, thêm vào `backend/tests/test_ke_hoach_vat_tu_quy_doi.py`

**Interfaces:**
- Consumes: Task 3 (`quy_ve_goc(..., ty_le_dong=)`, `la_don_vi_mat_hang`, `don_vi_kho_cho_mua`, `ds[].nguon`, `ds[].ty_le_danh_muc`).
- Produces:
  - `VatLieuKhoService.them_don_vi_chuyen_doi(hang_loai: str, hang_id: int, don_vi: str, ty_le: float, *, actor) -> dict` (trả kết quả `don_vi_cua_mat_hang`), đi qua `_kiem_don_vi_them`, ghi `nk.ghi_sua`, commit.
  - `POST /api/vat-lieu-kho/mat-hang/{hang_loai}/{hang_id}/don-vi-chuyen-doi` → `DonViCuaMatHangOut`; gác `require_permission(MODULE_BY_KIND[hang_loai], "update")`; 409 khi đơn vị đã có tỷ lệ ("thùng đã có tỷ lệ 15, sửa ở danh mục"); `hang_loai != "vat_tu"` ⇒ 422 tới khi spec §11 chốt.
  - Dòng đơn mua: chọn đơn vị `mat_hang` có tỷ lệ mà `quy_doi` trống ⇒ máy chủ chép tỷ lệ danh mục vào `quy_doi` lúc lưu.

- [ ] **Step 1: Test hỏng**
```python
# test_mua_quy_doi.py
def test_thung_co_ty_le_danh_muc_luu_don_tu_chep(client, auth_headers): # dòng thung quy_doi trống → đơn lưu quy_doi 15, so_luong_kho 150 kg
def test_dong_sua_ty_le_khac_danh_muc_giu_so_dong(client, auth_headers): # quy_doi 14 → kho 140, danh mục vẫn 15
def test_don_vi_mat_hang_chua_khai_bi_chan(client, auth_headers): # unit "kien" không có trong bảng → 422, danh mục không đổi
# test_don_vi_them_khi_mua.py (viết lại)
def test_them_tai_cho_ghi_danh_muc_va_nhat_ky(client): # POST {don_vi:"thung", ty_le:20} → 200, ds có thung 20, audit có "1 thùng = 20 kg"
def test_them_lan_hai_tra_409(client):
def test_khong_quyen_sua_danh_muc_bi_403(client): # user chỉ có quyền mua hàng
def test_cung_nhom_bi_422(client): # don_vi "tan"
# phiếu nhập
def test_phieu_nhap_dien_san_tu_ty_le_danh_muc(client): # yêu cầu nhập thùng không quy_doi → so_nhap_kho.so = 10 × 15, bat_buoc False
def test_yeu_cau_xuat_theo_thung_ghi_so_kg(client): # xuất 2 thùng → lô trừ 30 kg (spec luật 10)
def test_doi_ty_le_danh_muc_khong_dung_don_da_luu(client): # đơn đã chép 15, danh mục đổi 20 → so_luong_kho của đơn vẫn theo 15 (luật 12)
# test_ton_xem_don_vi_mua.py
def test_xem_ton_theo_thung_dung_ty_le_danh_muc(): # 3.360 kg tồn, thùng = 50 → ty_le 50, so 67.2
# test_ke_hoach_vat_tu_quy_doi.py
def test_dang_mua_theo_thung_bu_nhu_cau_kg_theo_danh_muc():
```
- [ ] **Step 2:** Chạy bốn file → FAIL.
- [ ] **Step 3:** Thay từng chỗ theo bảng spec §4 "Máy chủ". `quy_dong_mua_ve_kho`: vật tư khác đơn vị `mat_hang` ⇒ `hang.quy_ve_goc(loai, hid, unit, qty, ty_le_dong=line.quy_doi, obj=obj, info=info)`; lỗi thiếu tỷ lệ ⇒ None. `stock_voucher_service` dòng 321: `tay` trước, rồi `quy_ve_goc(..., ty_le_dong=rl.quy_doi)`, lỗi ⇒ câu "nhập số {ten_kho} vào kho" như cũ. `_so_nhap_kho`: `ty = ln.quy_doi or ty_le_danh_muc`. `_don_vi_mua_xem` bỏ qua đơn vị đã có trong `ds` với `nguon="mat_hang"`.
- [ ] **Step 4:** Chạy bốn file + `tests/test_ke_hoach_vat_tu.py`, `tests/test_kho_giay.py` → PASS. Khởi động lại uvicorn.
- [ ] **Step 5:** Commit `feat(mua-hang): đơn mua, phiếu nhập, tồn kho, kế hoạch vật tư đọc tỷ lệ danh mục qua một hàm; thêm đơn vị chuyển đổi tại chỗ`.

### Task 6: Excel danh mục

**Files:**
- Modify: `backend/app/services/catalog_excel_specs.py`: `_doc_dvt_them` (169), `_ghi_dvt_them` (185), cột "ĐVT thêm" của Vật tư khác (417), hook trước khi ghi của spec Vật tư khác
- Test: `backend/tests/test_import_excel.py` (thêm) hoặc file mới `backend/tests/test_excel_ty_le_don_vi.py`

**Interfaces:**
- Consumes: `_kiem_don_vi_them` Task 2.
- Produces: ô "ĐVT thêm" Vật tư khác đọc `thùng=15; hộp; kiện=12,5` ⇒ `don_vi_them=["thung","hop","kien"]`, `ty_le_them={"thung":15.0,"kien":12.5}`; xuất ngược đúng dạng `thùng=15; hộp; kiện=12,5`. Ô kiểu cũ `thùng, hộp` vẫn đọc được. Giấy giữ như cũ.

- [ ] **Step 1: Test hỏng** `test_doc_o_dvt_them_co_ty_le`, `test_doc_o_kieu_cu_chi_ten`, `test_xuat_roi_nhap_lai_khong_tinh_la_sua`, `test_cung_nhom_bao_dung_o` (ô `tấn=1000` trên keo kg ⇒ lỗi ô chứa câu cùng nhóm).
- [ ] **Step 2:** Chạy → FAIL.
- [ ] **Step 3:** Hàm thuần `doc_o_dvt_them(chu: str) -> list[tuple[str, float | None]]` (tách `;` rồi `,` khi không có `=`; số dùng phẩy thập phân); `doc` trả list dict, hook tách hai khoá. Số xuất in kiểu Việt (`_so` của `quy_doi_service`).
- [ ] **Step 4:** Chạy → PASS, cộng `tests/test_excel_giay_bao_du_loi.py`.
- [ ] **Step 5:** Commit `feat(danh-muc): Excel Vật tư khác nhập xuất tỷ lệ đơn vị chuyển đổi ở cột ĐVT thêm`.

### Task 7: Lưới Đơn vị chuyển đổi ở danh mục

**Files:**
- Create: `frontend/src/pages/danh-muc/BangDonViChuyenDoi.tsx`, `frontend/src/pages/danh-muc/bang-don-vi-chuyen-doi.css`, `frontend/src/pages/danh-muc/BangDonViChuyenDoi.test.tsx`
- Modify: `frontend/src/pages/danh-muc/CatalogDrawer.tsx` (chỗ dùng `ODonViNhieu` ~473: Vật tư khác và Giấy dùng bảng mới; Hàng thương mại giữ `ODonViNhieu`)
- Modify: `frontend/src/pages/rebuildCatalogConfigs.tsx` (field `don_vi_them` ~115 thêm `ty_le_them` vào payload và cột lưới ~659 không hiện tỷ lệ)
- Modify: `frontend/src/api/rebuildCatalog.ts` hoặc type hàng tương ứng: `ty_le_them?: Record<string, number> | null`

**Interfaces:**
- Consumes: API Task 2.
- Produces: `BangDonViChuyenDoi({ donVi, tyLe, chinh, danhMucDonVi, chiDoc, khoa, onChange })` với `donVi: string[]`, `tyLe: Record<string, number>`, `chinh: {ma, ten}`, `khoa: string[]` (đơn vị máy giữ của giấy), `onChange(donVi, tyLe)`. Hàm thuần `docTyLe(chu: string): number | null` export để test.

- [ ] **Step 1: Test hỏng** (vitest + Testing Library)
  - `luon co dong trong cuoi`: render 2 dòng ⇒ 3 hàng thân bảng, hàng cuối ô Đơn vị placeholder "Gõ đơn vị".
  - `go ki enter chon kien sang o ty le`: gõ "ki" ở ô trống ⇒ gợi ý "kiện"; Enter ⇒ focus ô tỷ lệ của dòng kiện; gõ "20", Enter ⇒ `onChange(["thung","hop","kien"], {..., kien: 20})` và focus ô Đơn vị của dòng trống mới.
  - `goi y bo don vi cung nhom va da khai`: danh mục có tấn (cặp với kg chính) và thùng (đã khai) ⇒ không gợi ý hai cái đó.
  - `mo ta tu sinh`: dòng thùng 50 ⇒ ô mô tả "1 thùng = 50 cuộn".
  - `docTyLe`: `"12,5"` ⇒ 12.5, `"1.000"` ⇒ 1000, `"0"` ⇒ null, `"abc"` ⇒ null.
  - `dong giay khoa`: `khoa=["to"]` ⇒ dòng tờ có biểu tượng khoá, không nút xoá, ô tỷ lệ "theo khổ".
  - `xoa het chu bo dong`.
- [ ] **Step 2:** `npx vitest run src/pages/danh-muc/BangDonViChuyenDoi.test.tsx` → FAIL.
- [ ] **Step 3:** Cài theo spec §7 và ảnh `1-danh-muc-truoc-sau.png`, `1b-giay.png` (lưới `.lg` của mockup). Ô tỷ lệ `OGoDinhDang`. Tab, Enter, Shift Tab bằng `onKeyDown` trên ô. Lọc gợi ý dùng `nhomCua`, `doThi` của `ODonViNhieu.tsx`. Bỏ chip cạnh ô ĐVT chính. Dòng chưa có tỷ lệ: viền vàng `--tt-vang-dot`, mô tả "Chưa có tỷ lệ, đơn mua gõ trên dòng".
- [ ] **Step 4:** vitest file mới + `CatalogDrawer.test.tsx`, `ODonViNhieu.test.tsx` → PASS; `npx tsc --noEmit` → 0 lỗi.
- [ ] **Step 5:** Commit `feat(danh-muc): bảng Đơn vị chuyển đổi gõ như lưới MISA trên Vật tư khác, Giấy chỉ đọc`.

### Task 8: Ô ĐVT đơn mua, thêm tại chỗ một bước

**Files:**
- Create: `frontend/src/pages/mua-hang/phieu-mua-hang/components/ODvtDongMua.tsx`, `ODvtDongMua.test.tsx`
- Modify: `frontend/src/components/Select.tsx` + `select.css` (khe chân `chan?: (query: string, dong: () => void) => ReactNode`, phím trong chân không bị Select nuốt) nếu cách bọc không đủ
- Modify: `frontend/src/pages/mua-hang/phieu-mua-hang/components/PurchaseFormDrawer.tsx` (343–430: `<select>`, `MA_THEM_DON_VI`, `datalist`, `tyLeCu`, `goiYTyLe`)
- Modify: `frontend/src/pages/mua-hang/phieu-mua-hang/shared/helpers.ts` (`canTyLe` 134, `soKhoUoc` 147, `doiDonViForm` 297, `datTyLe` 334) + `helpers.test.ts`
- Modify: `frontend/src/api/client.ts` (type `DonViDungDuoc` thêm `nguon`, `ty_le_danh_muc`; gỡ `ty_le_cu`; hàm `themDonViChuyenDoi(token, hangLoai, hangId, donVi, tyLe)`)

**Interfaces:**
- Consumes: Task 3 `ds[].nguon`, `ds[].ty_le_danh_muc`; Task 5 POST endpoint.
- Produces: `ODvtDongMua({ value, ds, chinh, tenMatHang, coQuyenThem, onChon, onThem })`; `onThem(donVi: string, tyLe: number): Promise<DonViCuaMatHang>`.

- [ ] **Step 1: Test hỏng**
  - helpers: `canTyLe` true chỉ khi đơn vị `nguon="mat_hang"` mà không có `ty_le_danh_muc`; `doiDonViForm` sang thùng có `ty_le_danh_muc` 50 từ dòng đề nghị 3.500 cuộn ⇒ `quy_doi 50`, `quantity 70`, `expected_unit_price 450000`; `soKhoUoc` thùng 70 ⇒ `{so: 3500, ten: "cuộn"}`.
  - ODvtDongMua: `go ki enter go 20 enter goi onThem("kien", 20)`; `khong quyen thi chi thay cau nho nguoi quan ly`; `chu khop don vi da co thi khong hien chan them`; `esc khong luu gi`; `them xong 409 thi nap lai va chon` (onThem reject 409 ⇒ gọi lại nạp `ds`, chọn kiện).
- [ ] **Step 2:** vitest hai file → FAIL.
- [ ] **Step 3:** Cài theo ảnh `2a`, `3a`, `3b`, `2b`, `2c`. Quyền: `useAuth().can("dm_vat_tu", "update")`. Chip "1 thùng = 50 cuộn" có bút; bấm ra ô `OGoDinhDang`; `quy_doi` khác `ty_le_danh_muc` ⇒ chip vàng "khác danh mục" `title="Danh mục: 1 thùng = 50 cuộn. Tỷ lệ 48 chỉ áp cho dòng đơn này."`. Dòng "Cộng theo đơn vị kho" cuối bảng. Gỡ `tyLeCu`, `datalist`, `MA_THEM_DON_VI`.
- [ ] **Step 4:** vitest `helpers.test.ts`, `ODvtDongMua.test.tsx`, `useHanMucNcc.test.tsx` → PASS; `npx tsc --noEmit` → 0 lỗi.
- [ ] **Step 5:** Commit `feat(mua-hang): ô ĐVT đơn mua gõ tìm, thêm đơn vị chuyển đổi tại chỗ một bước, chip khác danh mục`.

### Task 9: Tồn kho, phiếu nhập trên giao diện

**Files:**
- Modify: `frontend/src/pages/KhoTonKhoPage.tsx` (~147 type `donViXem`, ~1452 dòng lẻ)
- Modify: `frontend/src/pages/KhoYeuCauPage.tsx` (ô "Số … thực nhận" đọc `so_nhap_kho.so` điền sẵn, `bat_buoc` false)
- Test: `npx tsc --noEmit`; nếu có hàm thuần mới thì test vitest cạnh nó.

- [ ] **Step 1:** Đọc response mới từ Task 5 (`ty_le` có cả khi lấy từ danh mục) và sửa chỗ chỉ đọc tỷ lệ lô; không tự nhân tỷ lệ mới ở client.
- [ ] **Step 2:** `npx tsc --noEmit` → 0 lỗi.
- [ ] **Step 3:** Commit `feat(kho): tồn kho và phiếu nhập dùng tỷ lệ danh mục của đơn vị chuyển đổi`.

### Task 10: Bấm thử luồng thật trên dev-browser

**Files:** không sửa code (lỗi thấy thì quay lại task sở hữu, commit `fix`).

- [ ] **Step 1:** Khởi động lại uvicorn (WMI, xem `.agents/rules/testing.md`), đăng nhập admin.
- [ ] **Step 2:** Danh mục Vật tư khác, mở một vật tư cuộn: bấm ô dòng trống, gõ "th", Enter, gõ 50, Enter, gõ "hộ", Enter, gõ 10, bấm Lưu thay đổi. Mở lại thấy hai dòng và mô tả. Thử gõ tấn trên vật tư kg: thấy câu cùng nhóm.
- [ ] **Step 3:** Lập đơn từ yêu cầu 3.500 cuộn: bấm ô ĐVT, bấm thùng, thấy 70, "= 3.500 cuộn", "9.000/cuộn". Sửa tỷ lệ 48: thấy chip khác danh mục.
- [ ] **Step 4:** Dòng khác: bấm ô ĐVT, gõ "ki", Enter, gõ 20, Enter: thấy kiện, 175, danh mục Vật tư khác có dòng kiện, nhật ký có dòng.
- [ ] **Step 5:** Duyệt, giao, lập phiếu nhập: ô số cuộn điền sẵn 3.360, sửa 3.350, ghi phiếu; Tồn kho xem theo thùng.
- [ ] **Step 6:** Đăng nhập tài khoản chỉ có quyền Mua hàng: gõ "ki" chỉ thấy câu nhờ người quản lý.
- [ ] **Step 7:** Ghi báo cáo từng bước đã bấm, gõ, thấy gì; chụp ảnh từng màn.

### Task 11: Tài liệu PDF hai repo

**Files:**
- Modify: `docs/huong-dan-cau-hinh/cau-hinh-he-thong.tex` (mục `danh-muc-vat-tu` ~1030 chú thích số 2; `danh-muc-giay` ~990; Đơn vị và quy đổi ~923; nhập Excel ~870), ảnh `docs/huong-dan-cau-hinh/hinh/45-giay.png`, `47-vat-tu.png`, PDF
- Modify: `D:\jobs\HAPHUONG\docs\huong-dan-cau-hinh\cau-hinh-he-thong.tex` cùng bốn chỗ, ảnh, PDF (repo Hà Phương: commit ở đó khi merge `svn/dev` theo `.agents/rules/git-and-deployment.md`, không commit chéo từ SVN)

- [ ] **Step 1:** Grep bốn cuốn SVN và cuốn Cấu hình Hà Phương: `grep -n "Đơn vị thêm\|1 thùng\|Thêm đơn vị" docs/huong-dan-*/*.tex`.
- [ ] **Step 2:** Viết lại chú thích theo spec §10, câu chữ xưởng, không nối bằng `·`.
- [ ] **Step 3:** Chụp lại `45-giay.png`, `47-vat-tu.png` trên dev.
- [ ] **Step 4:** `xelatex` hai lần mỗi cuốn, 0 tham chiếu treo (`grep -c "undefined" *.log` = 0), dọn `*.aux *.log *.out *.toc`.
- [ ] **Step 5:** Commit SVN `docs(cau-hinh): tả bảng Đơn vị chuyển đổi của Vật tư khác và Giấy, cú pháp ô ĐVT thêm trong Excel, chụp lại ảnh 45 và 47`.
