# Ghép bài và giao việc trong màn Lệnh sản xuất: kế hoạch code

> **For agentic workers:** làm tuần tự từng Task trong MỘT phiên, không mở subagent. Hết mỗi CHẶNG thì dừng lượt và báo điều phối; điều phối rà, commit rồi mới giao chặng sau. Bước dùng ô `- [ ]`.

**Goal:** Giao lệnh thay cho giao đơn, ghép bài ngay trong màn Lệnh sản xuất, bỏ màn Bài ghép, và từng lệnh trong bài nhận đúng số từ In tới nhập kho.

**Architecture:** Giữ bảng và engine `bai_ghep*`. Thêm một hàm đồng bộ bước chung chạy trong mọi thao tác ghi của bài. Trạng thái và người phụ trách của bài và lệnh con đổi qua một cửa. Màn Lệnh sản xuất đọc một danh sách trộn "bài + lệnh lẻ" cắt trang ở SQL. Trang chi tiết bài dùng lại trang chi tiết lệnh.

**Tech Stack:** FastAPI + SQLAlchemy (SQLite cho pytest, Postgres thật), React + Vite + TypeScript, SSE.

**Spec:** `docs/superpowers/specs/2026-12-23-ghep-bai-trong-lenh-san-xuat-design.md`. ĐỌC HẾT trước khi code. Kế hoạch này chỉ chia việc và chốt tên; mọi luật ở spec. Mẫu giao diện `docs/mockups/ghep-bai-tren-man-that.html`, trừ mục 9 của spec.

## Global Constraints

- Sửa thẳng `D:\jobs\SVN`, nhánh `dev`. KHÔNG commit, KHÔNG push, không stash, không checkout đè, không reset. Điều phối commit.
- Tệp dở của người khác, không đụng: `.claude/launch.json`, `backend/app/models/stock_lot.py`, `backend/tests/test_chong_ghi_trung.py`, `scripts/do-tai/*`. `backend/app/db_migrations.py` và `docs/DB_SCHEMA.md` đang có hunk `0508` của người khác: chỉ THÊM phần của mình, `db_migrations.py` giữ nguyên kiểu xuống dòng đang có, không định dạng lại.
- Một phiên khác đang sửa `XepLichPage.tsx`, `xep-lich-a.css`, `xep-lich-hen.css` và component riêng của màn đó: không đụng.
- Migration mới bắt đầu từ `0531`, nối cuối danh sách `MIGRATIONS`, chạy lại được nhiều lần, không dùng ORM select cả hàng, đọc cột và bảng trước lệnh ghi đầu tiên. Mọi bảng và cột mới ghi vào `docs/DB_SCHEMA.md`.
- `python` trần trong `backend/` trỏ Postgres dev THẬT. Chỉ chạy `python -m pytest tests/<tệp> -q` từ `backend/`. Không chạy cả bộ, không `./init.ps1`, không bật Docker.
- Frontend: `npx tsc --noEmit`, `npx vitest run <tệp>` từ `frontend/`.
- `routers → services → repositories`. Không số tiền trong JSON mới. Tên người do máy chủ gán từ tài khoản.
- UI: chữ không đậm, chip `--tt-*`, không nối dữ liệu bằng "·" hay dấu phẩy, `PhanTrangDayDu`, `ThanhLoc`, `useCauHinhLuoi`, không control trần, mọi chữ tiếng Việt.
- Test cũ đỏ vì đổi luật thì sửa test theo luật mới và liệt kê trong báo cáo. Test đỏ vì lý do khác thì báo, không sửa cho qua.

## Review Focus

1. Hai phiếu thu cọc cùng lúc của một đơn, hoặc gọi lại sinh lệnh: mỗi dòng vẫn chỉ một lệnh. (Task 2)
2. Đơn 3 dòng, một dòng hỏng dữ liệu: phiếu thu vẫn ghi, 2 dòng kia có lệnh, dòng hỏng ở chip Chưa có lệnh. (Task 2)
3. Bộ phận, vật tư gõ tay, khuôn đã khai ở bước chung còn nguyên sau khi thêm một lệnh vào bài. (Task 5)
4. Bế chung ra số lẻ (8.001 với 8, 12, 12 con): ba phần là số nguyên, cộng lại đúng 8.001; sửa mẻ xuống 7.999 vẫn khớp. (Task 7)
5. Lưu một lệnh con khi bài đang Nháp: lệnh KHÔNG nhảy sang Chờ bổ sung vì bộ phận hay khuôn của bước đã làm chung. (Task 6)

---

## CHẶNG 1: Giao lệnh (backend)

### Task 1: Người phụ trách ở lệnh

**Files:** `backend/app/models/lsx.py`, `models/order.py` (chú thích DEPRECATED), `db_migrations.py`, `docs/DB_SCHEMA.md`, `repositories/lsx_repo.py`, `routers/lsx.py`; mọi chỗ khác đang dùng `nguoi_phu_trach_id or created_by` hay coalesce (grep cả `services`, `routers`, `repositories`). Test mới `backend/tests/test_giao_lenh.py`, `test_migration_0531_giao_lenh.py`.

**Produces:** cột `Lsx.giao_luc`, `Lsx.nguoi_giao_id`, `Lsx.phu_trach_mo_luc`; migration `0531_giao_lenh` điền dữ liệu theo spec 5.2; `lenh_trong_pham_vi(db, lsx, ids)` chỉ xét `nguoi_phu_trach_id`; `_guard_scope` có nhánh người giao (spec mục 8).

- [ ] Test: lệnh `nguoi_phu_trach_id=None` thì người phạm vi Của tôi không thấy dù là `created_by`; người có `reassign` với chủ đơn trong phạm vi thì GET chi tiết 200, ngoài phạm vi 404; phạm vi Tất cả thấy. Migration: lệnh NULL nhận `created_by`, `giao_luc` từ đơn, chạy hai lần không đổi thêm.
- [ ] Đỏ, code, xanh. Chạy kèm `test_lsx_service.py`, `test_lsx_trang_thai_api.py`, `test_schema_documented.py`.

### Task 2: Lệnh tự sinh

**Files:** `services/lsx_service.py` (`tao`), `services/order_service.py` (`_tu_chuyen_sx`), `routers/orders.py`, `routers/accounting.py` (`_bao_xuong_sx`). Test `test_lenh_tu_sinh.py`.

**Produces:**
- `LsxService._dung_lenh(order: Order, line: OrderLine, *, nguoi_phu_trach_id: int | None, actor) -> Lsx`: dựng một lệnh, không commit.
- `LsxService.tao(*, order_id, order_line_ids, actor)`: giữ chữ ký, dùng `_dung_lenh`, người phụ trách lấy từ `orders.nguoi_lam_lenh_id` cũ hoặc NULL, không tự gán người bấm.
- `LsxService.tu_sinh_cho_don(order_id: int, *, actor) -> dict` trả `{"da_tao": [mã], "hong": [{"order_line_id", "ly_do"}]}`, không ném lỗi.

- [ ] Test: thu đủ cọc qua API kế toán thì đơn 2 dòng có 2 lệnh Nháp, chưa giao; đơn thương mại không có; gọi lại không thêm; Review Focus 2 bằng monkeypatch `_dung_lenh` ném lỗi ở một dòng; hai lần gọi trên hai session thì vẫn một lệnh mỗi dòng.
- [ ] Đỏ, code, xanh. Chạy kèm `test_orders_api.py`, `test_giao_don_lam_lenh.py`, `test_ban_hang_cho_thu_chi.py`.

### Task 3: Danh sách trộn và giao lệnh

**Files:** `repositories/lsx_repo.py`, `services/lsx_service.py`, `routers/lsx.py`, `schemas/lsx.py`, `services/thong_bao*` hoặc `bao(...)` nơi đang báo giao đơn, `audit_registry.py`. Test `test_giao_lenh.py`, `test_danh_sach_lenh_va_bai.py`. Viết lại `test_giao_don_lam_lenh.py` theo luật mới.

**Produces:**
- `GET /api/lsx/danh-sach?tab=cho|lenh&trang_thai&q&customer_id&nguoi_phu_trach_id&tu_ngay&den_ngay&moc&page&size` trả `{dong, tong, dem}`. Mỗi `dong` có `loai: "lenh"|"bai"`, `id`, `ma`, các cột ở spec 5.3, và `con: [...]` khi là bài. Cắt trang ở SQL theo đơn vị bài hoặc lệnh lẻ. `tab=cho` cần `reassign`, khoanh theo chủ đơn; bài có lệnh thuộc nhiều chủ thì thấy khi ÍT NHẤT một lệnh trong phạm vi. `dem` gồm số từng chip và `chua_co_lenh`.
- `GET /api/lsx/chua-co-lenh` cùng thanh lọc, trả dòng đơn kèm `ton_san`; `POST /api/lsx/tao-tu-dong-don` nhận `order_line_ids`, dùng `_dung_lenh`.
- `POST /api/lsx/giao` nhận `{lsx_ids, bai_ghep_ids, nguoi_nhan_id}` trả `{nguoi_nhan_ten, da_giao, giao_lai, bo_qua}`.
- `GET /api/lsx/cham` trả `{"cho": bool, "lenh": bool}`; `POST /api/lsx/{id}/da-mo`.
- Nhật ký `giao_lsx`, `giao_lai_lsx`.
- Gỡ `/hang-cho*`, `/preview`, `/tao/{order_id}` và code chết đi theo ở CHẶNG 3, sau khi frontend thôi gọi.

- [ ] Test: trang 1 cỡ 2 với một bài 3 lệnh và hai lệnh lẻ trả bài kèm đủ 3 con và 1 lệnh; tìm trúng một lệnh con thì ra cả bài; giao bài thì mọi con đổi người; giao lẻ lệnh trong bài thì 409 nêu mã bài; người nhận ngoài danh sách thì 400; vai không có `reassign` gọi `tab=cho` hay `giao` thì 403; SSE bắn sau commit; số câu SQL không tăng theo số dòng.
- [ ] Đỏ, code, xanh.

**DỪNG. Báo điều phối chặng 1.**

---

## CHẶNG 2: Ghép bài (backend)

### Task 4: Ghép, rút, tan bài

**Files:** `services/bai_ghep_service.py`, `bai_ghep_2_service.py`, `models/bai_ghep.py`, `db_migrations.py`, `docs/DB_SCHEMA.md`; router mới `backend/app/routers/lsx_bai_ghep.py` tiền tố `/api/lsx/bai-ghep`, `main.py`. Test `test_ghep_bai_trong_lenh.py`.

**Produces:**
- Cột `bai_ghep.tach_sau_cong_doan_id` (NULL là In), migration `0532`.
- `POST /api/lsx/bai-ghep/ghep` nhận `{lsx_ids, bai_ghep_id?, nguoi_phu_trach_id?}`; các lệnh khác người mà thiếu `nguoi_phu_trach_id` thì 409 kèm `can_chon_nguoi: [{id, ten}]`.
- `DELETE /api/lsx/bai-ghep/{id}/lenh/{lsx_id}` trả `{da_tan: bool, ma_bai}`.
- `GET /api/lsx/bai-ghep/{id}`, `PUT /api/lsx/bai-ghep/{id}` (giấy, khổ in, bù hao, tách sau, số con từng lệnh, hạn, ghi chú; một lần lưu), và các đường đọc đang có của router cũ (sơ đồ, vật tư hiệu lực, nhật ký).
- Quyền: `san_xuat:read`/`update` và mọi lệnh liên quan trong phạm vi (spec mục 8).

- [ ] Test: ba trường hợp ghép ở spec 6.1; từng ca không ghép được, thông báo có mã lệnh; ghép xong số con là 0, khổ khác nhau để trống; cùng người phụ trách; rút còn một thì tan, lệnh còn lại về Nháp và có lại bước, giấy, số con riêng; từng ca chặn rút ở spec 6.7; người ngoài phạm vi một lệnh thì 404.
- [ ] Đỏ, code, xanh.

### Task 5: Máy tự gộp bước, vật tư, khuôn

**Files:** `services/bai_ghep_service.py` đã rất lớn, đặt phần mới ở `services/ghep_bai/dong_bo.py`; `models/bai_ghep.py`, `db_migrations.py`, `docs/DB_SCHEMA.md`, `services/san_xuat/snapshot.py` (`_khuon`). Test `test_ghep_bai_dong_bo.py`.

**Produces:**
- `dong_bo_buoc_chung(svc, bg: BaiGhep, lsx_map: dict[int, Lsx], *, actor) -> KetQuaDongBo` với `doan_chung: list[dict]` (nguồn của ô Tách sau) và `loi_in: str | None`. Gọi ở mọi thao tác ghi nêu trong spec 6.2, kể cả chỗ sửa routing lệnh (`lsx_service.py` khoảng dòng 4492).
- Bảng `bai_ghep_cong_doan_khuon`; `BaiGhepCongDoan.khuon_ids`, `dat_khuons(ids)`.
- `PUT /api/lsx/bai-ghep/{id}/buoc/{step_key}`: bộ phận, giờ kế hoạch, ghi chú, vật tư, khuôn.

- [ ] Test: đủ 9 luật ở 6.2, mỗi luật một ca, gồm CTP chỉ một lệnh có, In hai lượt, bước cuối giống nhau vẫn riêng, tách sau Cán rồi đổi routing làm Cán lệch thì lùi về In; chạy hai lần cho cùng id bước; Review Focus 3; vật tư theo 6.3 (hai lệnh cùng màng, một gõ tay); khuôn vào gói phát hành.
- [ ] Đỏ, code, xanh. Chạy kèm `test_bai_ghep_chuan_bi_giay.py`, `test_bai_ghep_graph.py`, `test_bai_ghep_service.py`.

### Task 6: Trạng thái, phát hành, thu hồi, huỷ đơn

**Files:** `services/lsx_service.py`, `services/khuon_mua.py`, `services/bai_ghep_service.py`, `services/xep_lich/service.py`, `services/order_service.py`, `db_migrations.py`. Test `test_ghep_bai_trang_thai.py`.

**Produces:** `POST /api/lsx/bai-ghep/{id}/trang-thai` nhận `san_sang|nhap`; danh sách thiếu của bài là `[{ma, chu, lsx_id?, step_key?}]`; một hàm duy nhất đổi trạng thái lệnh theo thiếu; migration `0533` gỡ bài kẹt.

- [ ] Test: Sẵn sàng một lần đổi cả bài và lệnh; thiếu ở lệnh con thì nêu mã lệnh; Review Focus 5; từng nơi trong bốn đoạn chép luật; đổi thẳng lệnh con thì 409; giấy khác nhau, con vượt tối đa vẫn Sẵn sàng được; lệnh kết thúc ở In thì không; bài Nháp thì phát hành bị chặn; phát hành, thu hồi, rút một lệnh, Sẵn sàng, phát hành lại chạy hết; huỷ đơn đủ ba ca ở 5.5.
- [ ] Đỏ, code, xanh. Chạy kèm `test_xep_lich_lenh_service.py`, `test_xep_lich_du_vat_tu.py`, `test_lich_su_phat_hanh_qua_thu_hoi.py`, `test_lsx_nhieu_khuon.py`.

### Task 7: Chia sản lượng và vá phân hệ

**Files:** `models/san_xuat.py`, `services/san_xuat/snapshot.py`, `san_luong.py`, `dau_vao.py`, `xuong.py`, `services/thue_gia_cong/noi_ve.py`, `services/ke_hoach_vat_tu_service.py`, `services/lenh_sx/ho_so.py`, `services/don_hang_san_xuat.py`, `services/lenh_sx/theo_doi_don.py`, `db_migrations.py`, `docs/DB_SCHEMA.md`. Test `test_ghep_bai_chia_san_luong.py`.

**Produces:** cột `san_xuat_phu_thuoc.he_so_chia` (migration `0534`); `chia_theo_nhanh(tot: float, canhs: list[SanXuatPhuThuoc]) -> dict[int, float]` là hàm duy nhất tính phần từng nhánh, phần dư lớn nhất, hoà thì id nhỏ trước.

- [ ] Test: ba dòng của bảng ở spec 6.5, mỗi dòng đi từ phát hành tới bước cuối của từng lệnh, so kế hoạch vào, phần nhận và trần ghi; 8.000 ra 2.000, 3.000, 3.000; Review Focus 4; cạnh cũ `he_so_chia` NULL cho số như trước; thuê ngoài bước chung về hàng chia đúng; bước cuối nhập kho thành phẩm theo từng lệnh; xuất vật tư riêng của lệnh trong bài không trừ vào bài (spec mục 10); hồ sơ và lỗi KCS như spec mục 10.
- [ ] Đỏ, code, xanh. Chạy kèm `test_san_xuat_san_luong.py`, `test_san_xuat_san_luong_to.py`, `test_tgc_phieu_nhan_bai_ghep.py`, `test_gia_cong_bai_ghep_ke_hoach.py`.

**DỪNG. Báo điều phối chặng 2.**

---

## CHẶNG 3: Giao diện

### Task 8: Lưới, Ghép, Giao

**Files:** `frontend/src/api/client.ts`, `KeHoachSXPage.tsx` (tách lưới ra `frontend/src/pages/lenh-san-xuat/`), `HopGiaoDon.tsx` đổi thành hộp giao lệnh, hộp ghép mới, `ke-hoach-sx.css`. Xoá `LsxPreviewDrawer.tsx` và test của nó. Test vitest cho lưới và hộp ghép.

- [ ] Hai tab, chip, cột, dòng bài bung được, thanh chọn, hộp Ghép, hộp Giao, Rút, chip Chưa có lệnh, Xoá lệnh Nháp theo spec 5.3, 5.4, 6.1 và mẫu. Test: tick một bài cộng một lệnh thì nút Ghép gọi thêm vào bài đó; máy chủ trả `can_chon_nguoi` thì hộp hiện ô chọn; ô thiếu dữ liệu để trống.

### Task 9: Trang chi tiết bài

**Files:** `LsxDetailView.tsx` chỉ thêm chỗ rẽ, phần của bài ở `frontend/src/pages/lenh-san-xuat/bai/*`; dùng lại `BaiGhepBuocChungForm.tsx`, `LsxBuocDrawer.tsx`, `LsxVatTuPanel.tsx`.

- [ ] Sáu tab theo spec mục 7 và mẫu: khối Các lệnh trong bài, ô Tách sau bước, nhóm Làm chung, danh sách thiếu bấm tới đúng ô, một nút lưu, Sẵn sàng và Mở lại. Lệnh con hiện "Làm chung ở GB…" chỉ đọc.
- [ ] Test vitest: ô số con trống khi 0; danh sách Tách sau đúng `doan_chung`; bài đã phát hành thì chỉ đọc.

### Task 10: Gỡ màn Bài ghép, quyền, liên kết

**Files:** các tệp ở spec mục 8, `routers/bai_ghep_2.py` (xoá), `db_migrations.py` (`0535`), test quyền `test_ma_tran_quyen_khop_thanh_ben.py`, `test_o_quyen_chet_tu_sinh.py`, `test_catalog_registry.py`, và các đường API hàng chờ cũ để lại từ Task 3.

- [ ] Không còn chỗ nào gọi `/api/bai-ghep-2`, `/api/lsx/hang-cho`, `/api/lsx/preview`, khoá `bai_ghep_2` ngoài migration cũ và nhãn nhật ký. Liên kết cũ mở đúng bài. Migration in tên vai có `bai_ghep_2` mà thiếu `san_xuat`.
- [ ] `npx tsc --noEmit` sạch, vitest các tệp liên quan xanh, pytest các tệp quyền xanh.

### Task 11: Bấm thử trên bản SQLite

- [ ] Bấm thật mục 13 của spec, ca 1 đến 9, ở 1440; ca 2, 3, 5 ở 375. Chụp ảnh từng bước. Sửa tới khi không còn lỗi.

**DỪNG. Báo điều phối chặng 3.**

---

## CHẶNG 4: Tài liệu

### Task 12: PDF và tài liệu thiết kế

- [ ] Theo spec mục 12 và `.agents/rules/pdf-docs.md`: sửa `.tex`, chụp lại ảnh từ bản thử (không lộ localhost), biên dịch XeLaTeX hai lần, không tham chiếu treo. Kèm phần Xếp lịch nếu điều phối giao thêm.
