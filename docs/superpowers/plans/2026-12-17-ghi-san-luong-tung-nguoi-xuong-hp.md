# Ghi sản lượng và lỗi từng người ở màn Sản xuất tại xưởng (chỉ In Hà Phương)

> **Người thi hành:** dùng `superpowers:executing-plans`, làm lần lượt từng việc, đánh dấu ô `- [ ]`. Đọc hết "Luật chung" và "Thiết kế" trước khi viết dòng code đầu tiên. Không có bước commit: chủ dự án chưa cho commit.

**Mục tiêu:** Chọn ngày, máy bày sẵn tên người trong tổ của công đoạn, kế toán gõ Tốt và Hỏng cạnh từng tên, bấm Ghi một lần là lưu hết; mở lại lần ghi thấy từng người làm bao nhiêu, hỏng bao nhiêu.

**Cách làm:** Thêm cột `hong` cho dòng người của lần ghi. Cửa ghi và cửa sửa số sẵn có nhận thêm số hỏng từng người; máy chủ kiểm lại tổng. Một cửa đọc mới trả danh sách người theo ngày làm. Giao diện thêm một dải ghi mới, chỉ hiện khi bật cả `san_xuat_tai_xuong` lẫn `san_luong_tung_nguoi`; dải cũ giữ nguyên cho trường hợp còn lại.

**Công nghệ:** FastAPI, SQLAlchemy, migration thủ công; React, Vite, TypeScript, vitest; XeLaTeX.

**Nền:** `docs/design-san-xuat-mot-nguoi-nhap-ha-phuong.md`.

## Luật chung

- Chủ dự án chốt: "tôi muốn ghi sản lượng và lỗi ở từng lần ghi cho mỗi người ấy". KHÔNG có kiểu ghi một số chung cho cả nhóm, KHÔNG chia số, không gợi ý chia.
- Bản không bật cờ (Sao Việt Nhật) y nguyên: cùng hành vi, cùng chữ, cùng JSON (không thêm khoá mới khi giá trị là None ở phần người làm lần ghi).
- Chỉ bật `san_xuat_tai_xuong` mà không bật `san_luong_tung_nguoi`: hành vi và dải ghi cũ giữ nguyên, test cũ vẫn xanh không sửa.
- Không commit, không push, không gộp sang HP. Không `git add -A`, `git stash`, `git checkout`, `git restore` file nào. Không worktree, không nhánh.
- Không chạy `./init.ps1`, không chạy cả bộ pytest, cả bộ vitest. Chỉ chạy file test liên quan.
- `python` trần trong `backend/` trỏ vào Postgres dev thật: không dùng để đụng dữ liệu. Không chép `drop_all` của fixture.
- Cây làm việc chung nhiều phiên. Đang có phần chưa commit của phiên khác ở: `backend/app/phan_he.py`, `backend/app/services/quyen_to.py`, `backend/app/services/san_xuat/quyen_xuong.py`, `backend/app/services/thong_bao_man.py`, `backend/tests/test_xuong_thay_quyen_to.py`, `backend/app/db_migrations.py`, `backend/app/models/stock_lot.py`, `backend/tests/test_chong_ghi_trung.py`, `docs/DB_SCHEMA.md`, `scripts/do-tai/*`, `.claude/launch.json`, và ở HAPHUONG `docs/huong-dan-ha-phuong/huong-dan-cau-hinh/cau-hinh-he-thong.tex` + `.pdf`. Không hoàn tác, không dọn. File nào cũng phải sửa thì chỉ thêm đoạn của mình.
- Kiểu xuống dòng giữ nguyên: CRLF ở `backend/app/db_migrations.py` và `frontend/src/pages/san-xuat-xuong/useHanhDongXuong.ts`; LF ở các file còn lại. Không `sed -i` file CRLF. Không ghi `.tex` bằng heredoc Bash.
- Tối đa 2 subagent, tốt nhất không dùng. Chỉ tắt tiến trình do mình bật, theo đúng PID.
- Không lặp lại mật khẩu trong báo cáo.
- Chữ trên màn: tiếng Việt dễ hiểu, giữ chữ "Tốt", "Hỏng" đang dùng. Không chữ đậm (độ đậm tối đa 500 và chỉ ở chỗ đang dùng), không nối mẩu thông tin bằng `·` hay dấu phẩy, không ô số gốc, ô ngày gốc, `select` gốc của trình duyệt, không `--rust-soft`, không viền một cạnh, mỗi thông tin nói một lần. Không câu giải thích dài trên màn.
- Ngoài phạm vi: giờ Bắt đầu lệch 7 tiếng ở `BuocDangChon.tsx`, màn năng suất theo người, lương khoán.

## Chỗ dễ sai cần để ý

1. Trong 30 giây ghi hai lần cùng tổng nhưng khác người (A 100, rồi B 100): phải thành hai lần ghi; luật chống bấm đúp hiện nuốt mất lần hai.
2. Công đoạn không khai tổ: vẫn ghi được bằng Thêm người, lần sau những người đó tự bày sẵn.
3. Đổi ngày sau khi đã gõ số mà người đã gõ lại nghỉ hôm đó: số không được rơi im lặng.
4. Gõ dở rồi bấm sang công đoạn khác, quay lại: số đang gõ còn nguyên. Máy chủ báo có thay đổi (nạp lại màn) cũng không xoá số đang gõ.
5. Hai người trùng tên: phải phân biệt được (hiện mã nhân viên).

## Thiết kế

### Dữ liệu

Cột `san_xuat_batch_nguoi.hong NUMERIC(18,3) NULL`, migration `0529_batch_nguoi_hong`. Trống = lần ghi không có số hỏng từng người (lần cũ).

### Ai được bày sẵn

Người bày sẵn (`san = true`) = người thuộc tổ của công đoạn và các tổ con, cộng người đã có tên ở lần ghi trước của chính công việc này. Những người khác trong khối sản xuất trả cùng danh sách với `san = false`, dùng cho nút Thêm người. Không tính nghiệp vụ theo tên.

Người nghỉ xét theo Ngày làm trên tờ giấy, không theo hôm nay:
- chưa vào làm, đã nghỉ việc, nghỉ dài hạn, đình chỉ: `bien_che.ly_do_ngoai_bien_che(emp, events, ngay)` (dùng lại, `resign_date` là ngày đầu không làm);
- nghỉ phép đã duyệt phủ ngày đó: `LeaveRepository.approved_for_employees(ids, tu=ngay, den=ngay)`.

Người đã nghỉ việc hoặc chưa vào làm ở ngày đó không trả về danh sách, kể cả người từng ghi ở công việc này (phiếu giấy không in họ, hai bên phải khớp dòng; số cũ của họ vẫn xem ở Các lần ghi). Người nghỉ phép, nghỉ dài hạn, đình chỉ trả về kèm `nghi`.

### Bố cục dải ghi (màn rộng)

Nằm đúng chỗ dải ghi cũ trong phần của bước, cùng cỡ chữ 13px với trang.

```
[17/12/2026 ▾]   [+ Thêm người]
Người              Tốt      Hỏng  |  Người              Tốt      Hỏng
Nguyễn Văn An     [   400] [    5] |  Phạm Thị Dung     [      ] [     ]
Trần Thị Bình     [   350] [   12] |  Lê Văn Em         Nghỉ phép
Hoàng Văn Cường   [      ] [     ] |  Đỗ Thị Hoa        [      ] [     ]  Tổ dán  ×
Tổng   Tốt 750 tờ   Hỏng 17 tờ   Còn ghi được 1.250 tờ   [Ghi chú            ] [Ghi sản lượng]
```

- Hàng đầu: ô ngày (`ChonNgay`, rộng 132px, cao 32px như cũ), cạnh nó nút `sxx-nut` "Thêm người".
- Lưới người: 1 cột khi ≤4 người, 2 cột khi 5 tới 12, 3 cột khi trên 12 và phần của bước rộng từ 1080px (hẹp hơn thì 2). Đổ theo cột từ trên xuống (thứ tự DOM = thứ tự đọc = thứ tự Tab). Mỗi cột rộng 300 tới 400px, cách nhau 28px, dồn trái. Dòng cao 30px, kẻ mảnh `--rule-hair`. Cột nào cũng có đầu cột "Người", "Tốt", "Hỏng" chữ 12px `--ash`; cột hai, ba trống thì không vẽ đầu cột.
- Ô số: cao 26px, rộng 84px (Tốt) và 68px (Hỏng), chữ canh phải, `tabular-nums`, viền `--rule`, bo 5px, viền xanh khi đang gõ như `.sxx-ghi__khung`. Không chữ mờ trong ô. Đơn vị không lặp ở từng dòng, chỉ ở dòng Tổng.
- Tên dài thì cắt ba chấm và có `title` đủ tên. Trùng tên trong danh sách bày ra thì kèm mã nhân viên màu `--ash` sau tên (cả hai người). Người tổ khác thì tên tổ màu `--ash` sau tên.
- Thứ tự: đúng thứ tự máy chủ trả (quy tắc ở Việc 3), vì kế toán chép từ trên xuống theo phiếu giấy in cùng thứ tự; người vừa thêm đứng sau cùng, theo thứ tự thêm. Người nghỉ ĐỨNG NGUYÊN CHỖ, không dồn xuống cuối.
- Người nghỉ: tên mờ, chỗ hai ô số là chữ lý do ("Nghỉ phép", "Nghỉ dài hạn", "Đang đình chỉ"), không có ô nhập, không vào thứ tự Tab.
- Người vừa thêm có nút × nhỏ (`aria-label` "Bỏ <tên>") ở cuối dòng.
- Dòng Tổng: máy tự cộng, là chữ chứ không phải ô. "Còn ghi được N" lấy `conGhi`, không có trần thì không vẽ. Chưa gõ gì thì Tốt 0, Hỏng 0.
- Vượt trần: số Tốt ở dòng Tổng đỏ, chỗ "Còn ghi được" thay bằng câu đỏ `Quá N tờ so với số còn ghi được (M tờ).`, nút khoá.
- Câu lỗi máy chủ hiện nguyên văn dưới dòng Tổng, `role="alert"`, số đang gõ giữ nguyên.
- Công đoạn không có người nào để bày: lưới thay bằng một dòng "Công đoạn chưa khai tổ, bấm Thêm người." (không có tổ) hoặc "Tổ chưa có người, bấm Thêm người." (có tổ). Nạp danh sách lỗi: câu lỗi kèm nút "Tải lại".
- Đang nạp lần đầu: giữ chỗ một dòng chữ "Đang tải…", không nhảy khung nhiều.

Màn hẹp (≤640px): mọi thứ xếp dọc, lưới một cột, một đầu cột; dòng cao 42px, ô số cao 36px, chữ trong ô 16px (tránh điện thoại tự phóng to), rộng 84 và 68px; tên co lại; nút × đủ 32px bấm. Hàng đầu: ô ngày và nút Thêm người chia đôi. Tổng: một hàng Tốt, Hỏng; hàng sau là "Còn ghi được" hoặc câu đỏ; rồi Ghi chú và nút Ghi hết bề rộng cao 38px. Không thanh dính đáy, không cuộn ngang ở 375px.

### Phím

- Tab: Tốt, Hỏng, sang người kế; sau người cuối là Ghi chú, rồi nút Ghi. Nút × không nằm trong thứ tự Tab (`tabIndex={-1}`).
- Enter và mũi tên xuống: cùng ô của người kế; người cuối thì sang Ghi chú. Mũi tên lên: người trước. Vào ô thì chọn sẵn chữ trong ô.
- Enter ở Ghi chú: ghi. Ctrl+Enter ở ô nào trong dải cũng ghi.
- Gõ số tự chấm nghìn (12500 thành 12.500), nhận dấu phẩy thập phân, dùng `OGoDinhDang` để không hỏng bộ gõ Việt. Con trỏ giữa số không được nhảy lung tung khi sửa giữa chuỗi (nếu giữ con trỏ khó thì chỉ chấm nghìn khi rời ô, trong lúc gõ để nguyên chữ; chọn cách này thì "12.5" gõ tay phải đọc ra 125 và ô hiện lại 125 khi rời ô, không im lặng).
- Ghi xong: số, Ghi chú trống lại; ngày và người vừa thêm giữ nguyên; con trỏ về ô Tốt của người đầu tiên đi làm.

### Luật ghi

- Nút Ghi mở khi: có ít nhất một người có Tốt + Hỏng > 0, không vượt trần, có ngày, không bận, không dòng nào đang lỗi. Để trống hết thì nút khoá.
- Ô trống là 0. Người cả hai ô 0 thì không gửi, không lưu tên.
- Đổi ngày: nạp lại danh sách. Người đã gõ số mà nghỉ ở ngày mới thì dòng giữ ô số và số, kèm lý do màu đỏ ở dòng đó, nút Ghi khoá tới khi xoá số hoặc đổi ngày. Người vừa thêm cũng xét như thế.
- Bài ghép (`chung`): giữ nguyên hộp "Ghi vượt số kế hoạch của bài?" và cách tính cũ, với Tốt là tổng các người.

### Thêm người

Hộp nổi (`PopoverO`) neo ở nút Thêm người, rộng 300px, gồm ô tìm (`OTim` nếu hợp, đã có tiêu điểm) và danh sách cuộn tối đa 280px: tên bên trái, tổ màu `--ash` bên phải, trùng tên thì kèm mã. Chỉ liệt kê người chưa nằm trong lưới. Tìm bỏ dấu theo tên, mã, tên tổ. Người nghỉ ngày đó hiện mờ kèm lý do, không bấm được. Mũi tên lên xuống di chuyển, Enter chọn (mặc định người đầu tiên chọn được), bấm chuột cũng chọn. Chọn xong đóng hộp, con trỏ vào ô Tốt của người đó. Gõ không khớp: "Không tìm thấy."

### Các lần ghi

- Dòng lần ghi như cũ. Lần có số từng người thì cuối dòng có nút chữ nhỏ "N người" (`aria-expanded`); bấm thì bung ngay dưới dòng: mỗi người một dòng tên (kèm tổ nếu `la_ho_tro`, kèm mã nếu trùng tên), Tốt, Hỏng. Không lặp tổng vì đã ở dòng trên. Hỏng 0 hiện 0.
- Nhiều người thì phần bung chia cột như lưới ghi.
- Lần cũ không có số từng người: chỉ số tổng, không có nút bung, không có nút sửa.

### Sửa một lần ghi

Quyền Ghi sản lượng vốn đã gồm "sửa số lần ghi" và máy chủ đã có cửa sửa số, chỉ màn xưởng chưa có nút. Trong phần bung, người có quyền (`duocGhi`) và lần ghi mà mọi người đều có cả `so_luong` và `hong` thì có nút "Sửa". Bấm thì phần bung đổi thành đúng lưới ghi, điền sẵn số của những người trong lần ghi (không bày cả tổ), có Thêm người, dòng Tổng, nút "Lưu" và "Huỷ". Không đổi được ngày và ghi chú. Trần khi sửa = `conGhi` + Tốt cũ của lần ghi (`conGhi` null thì không kiểm ở màn). Máy chủ chặn gì thì câu lỗi hiện nguyên văn tại chỗ. Lưu xong phần bung về dạng đọc, toast "Đã sửa lần ghi.". Phiên bản lần ghi (`version`) gửi kèm `expected_version`.

Mọi luật cũ của `sua_so_me` giữ nguyên: lệnh đã đóng, bài ghép đã chia số, không dưới số đã gửi kho, không dưới số bước sau đã dùng, lần đã giao không về 0.

## Việc 1. Cột `hong` và đường đọc

**File:** sửa `backend/app/models/san_xuat_san_luong.py`, `backend/app/db_migrations.py`, `docs/DB_SCHEMA.md`, `backend/app/services/san_xuat/nguoi_trong_me.py`, `backend/app/services/san_xuat/board.py` (`_nguoi_me`), `backend/app/schemas/san_xuat.py` (`NguoiThamGiaBatchOut`). Test: tạo `backend/tests/test_xuong_tung_nguoi.py`.

**Cho việc sau:** `SanXuatBatchNguoi.hong: Mapped[Decimal | None]`; `nguoi_theo_me` trả thêm `"hong": float | None` và `"ma": str | None` (mã nhân viên); `NguoiThamGiaBatchOut.hong: float | None = None`, `.ma: str | None = None`.

- [x] Migration `_migrate_batch_nguoi_hong`, id `0529_batch_nguoi_hong`, nối vào cuối danh sách, theo đúng mẫu `_migrate_batch_nguoi_so_luong` (soi cột trước, có rồi thì thôi). Trước khi nối, xem lại id cuối: phiên khác vừa thêm thì lấy số kế tiếp.
- [x] `docs/DB_SCHEMA.md`, mục `### san_xuat_batch_nguoi`: thêm dòng cột và tên trong dòng "Tất cả cột".
- [x] `_nguoi_me` chỉ thêm khoá `hong`, `ma` khi `so_luong` khác None; lần ghi cũ và Sao Việt Nhật giữ nguyên dạng JSON cũ. Kiểm response_model của cửa chi tiết công việc có loại None không; nếu model luôn in khoá với giá trị null như `so_luong` hiện tại thì `hong`, `ma` theo đúng cách đó.
- [x] Chạy `python -m pytest tests/test_schema_documented.py -q` (tên file đúng thì tìm bằng `grep -l test_schema_documented -r tests`), và test migration có sẵn liên quan `batch_nguoi` nếu có.

## Việc 2. Cửa ghi nhận số từng người ở xưởng

**File:** sửa `backend/app/services/san_xuat/nguoi_ghi.py`, `san_luong.py` (`tao_batch`), `backend/app/repositories/san_xuat_san_luong_repo.py` (`me_vua_ghi`), `backend/app/schemas/san_xuat.py` (`BatchIn`), `backend/app/routers/san_xuat.py`. Test: `backend/tests/test_xuong_tung_nguoi.py`.

**Chữ ký:**

```python
# schemas
class BatchIn: hong_nguoi: dict[int, float] | None = None
# nguoi_ghi.py
class SoNguoi(NamedTuple):
    tot: float
    hong: float | None

def chuan_so_luong_nguoi(so_luong_nguoi, tot, hong_nguoi=None, hong=0.0, *, xuong=False) -> dict[int, SoNguoi] | None
def dat_so_luong(db, batch_id, ds: dict[int, SoNguoi] | None) -> list[str]
def ly_do_nghi_ngay(db, emp_ids: set[int], ngay: date) -> dict[int, str | None]
def chot_nguoi_xuong(db, cv, ids: list[int], ngay: date) -> list[tuple[int, int | None, bool]]
# quyen_xuong hoặc nguoi_ghi (không sửa quyen_xuong.py nếu tránh được vì phiên khác đang sửa)
def ghi_tung_nguoi_o_xuong() -> bool   # hai cờ cùng bật
```

- `tao_batch(..., hong_nguoi: dict[int, float] | None = None)`. Ở xưởng có bật từng người: giữ `so_luong_nguoi`, `hong_nguoi`; chỉ bật cờ xưởng: ép None như hiện nay.
- `xuong=True`: `so_luong_nguoi` và `hong_nguoi` cùng trống thì báo `"Nhập số của từng người."`; hợp khoá hai dict; bỏ người 0 và 0; không còn ai thì `"Nhập số của ít nhất một người."`; số âm `"Số của từng người không được âm."`; tổng Tốt lệch `"Số tốt phải bằng tổng số của từng người."`; tổng Hỏng lệch `"Số hỏng phải bằng tổng số hỏng của từng người."`. `SoNguoi.hong` luôn là số.
- `xuong=False`: hành vi cũ, `hong=None`; cờ từng người tắt mà gửi `so_luong_nguoi` hoặc `hong_nguoi` thì câu chặn cũ.
- `chot_nguoi_xuong`: không hỏi roster; người không có hồ sơ báo câu cũ của `_kiem_nguoi_ngoai`; người nghỉ theo `ngay_lam` báo `"<Tên> nghỉ ngày 17/12/2026 (nghỉ phép), không ghi sản lượng được."`, người ngoài biên chế dùng nguyên câu của `ly_do_ngoai_bien_che`. Phần tử thứ ba (`la_ho_tro`) = công việc có tổ và tổ của người không nằm trong `dept_subtree_ids(tổ công đoạn)`; không có tổ thì False. Phòng ban lưu là phòng ban hiện tại.
- `ly_do_nghi_ngay` trả nhãn ngắn cho màn: "Nghỉ phép", "Nghỉ dài hạn", "Đang đình chỉ", "Đã nghỉ việc", "Chưa vào làm"; nạp sự kiện theo lô bằng `EmployeeRepository.events_map`, không N+1.
- Chống bấm đúp: `me_vua_ghi` thêm tham số số từng người (`{employee_id: (tot, hong)}` hoặc None). Có thì duyệt mọi lần ghi khớp trong cửa sổ và chỉ coi là trùng khi bộ số từng người giống hệt; None thì như cũ.

Các test phải có trong `test_xuong_tung_nguoi.py` (fixture bật hai cờ theo cách `test_san_xuat_xuong.py` đang làm, dùng lại helper ở đó):

- [x] ghi A 400/5, B 350/12, gửi tot 750, hong 17, tong 767: lưu đúng hai dòng người với `so_luong`, `hong`; đọc lại qua cửa chi tiết công việc thấy đủ.
- [x] tổng Tốt lệch, tổng Hỏng lệch, số âm, không gửi người, tất cả 0: mỗi ca đúng câu lỗi và không lưu lần ghi nào.
- [x] người 0/0 không lưu tên; người chỉ có hỏng (0/3) được lưu.
- [x] vượt trần còn ghi được vẫn bị chặn; ghi đúng trần thì được.
- [x] gửi y hệt trong 30 giây: một lần ghi. Cùng tổng khác người: hai lần ghi. Gửi lại lần thứ nhất sau lần thứ hai: vẫn hai lần ghi.
- [x] người nghỉ phép đúng ngày làm bị chặn, ngày khác thì được; người nghỉ việc từ 10/12: ghi ngày 09/12 được, ngày 10/12 bị chặn, dù hồ sơ hôm nay đang là đã nghỉ việc.
- [x] người tổ khác: `la_ho_tro=True`; người tổ con của tổ công đoạn: False; công đoạn không tổ: False và ghi được.
- [x] ghi xong vẫn tự giao sang bước sau đúng tổng Tốt; bước cuối Gửi nhập kho đúng tổng Tốt; bước in chung của bài ghép ghi được.
- [x] chỉ bật cờ xưởng: gửi `so_luong_nguoi`, `hong_nguoi` vẫn ghi theo số tổng, không lưu người, như trước.
- [x] không bật cờ nào: gửi `hong_nguoi` bị chặn; ghi thường không có dòng `hong` nào khác None và JSON người làm không đổi.
- [x] chạy lại: `test_san_xuat_xuong.py test_san_xuat_nguoi_ghi.py test_chong_ghi_trung.py test_xuong_buoc_chung.py test_bo_kcs_xuong.py test_san_xuat_xuong_ton.py`.

## Việc 3. Cửa đọc danh sách người

**File:** sửa `backend/app/routers/san_xuat_xuong.py`, `backend/app/schemas/san_xuat_xuong.py`; tạo `backend/app/services/san_xuat/nguoi_xuong.py`; truy vấn mới đặt trong repository (`san_xuat_batch_nguoi_repo.py` cho người từng ghi ở công việc; nhân viên của tập phòng ban đặt ở repo nhân viên đang có hàm gần nhất). Test: cùng file test.

`GET /api/san-xuat-xuong/cong-viec/{cong_viec_id}/nguoi-ghi?ngay=YYYY-MM-DD` trả:

```python
class NguoiGhiXuongOut(BaseModel):
    employee_id: int
    ma: str | None
    ho_ten: str
    to_ten: str | None          # tổ hiện tại của người
    san: bool                   # bày sẵn
    to_khac: bool               # không thuộc tổ của công đoạn (kể cả tổ con); không có tổ ⇒ False
    nghi: str | None
class DanhSachNguoiGhiOut(BaseModel):
    co_to: bool                 # công đoạn có khai tổ
    nguoi: list[NguoiGhiXuongOut]
```

Hai hàm ở `nguoi_xuong.py`:

```python
def nguoi_bay_san(db, *, department_id: int | None, cong_viec_id: int | None, ngay: date) -> list[dict]
def danh_sach(db, user, cong_viec_id: int, ngay: date) -> dict   # cửa đọc của màn
```

- `nguoi_bay_san` là hàm riêng vì phiếu công nghệ in giấy sẽ gọi lại (phần phiếu KHÔNG làm ở đây). Chỉ trả người bày sẵn, cùng khoá với `NguoiGhiXuongOut`. Không gác quyền, không hỏi cờ, không hỏi trạng thái công việc: bước chưa bắt đầu, đã xong, hay chưa có công việc (`cong_viec_id=None`) đều gọi được. Không nhận ngày tương lai là luật của `danh_sach`, không phải của hàm này.
- `danh_sach` gọi `nguoi_bay_san` rồi nối người `san=False`; không viết lại luật chọn hay luật xếp.

- Gác: module đọc như cả router, và `quyen_xuong.gate(db, user, GHI_SAN_LUONG)` (403 câu cũ). Một trong hai cờ tắt: 404. Không thấy công việc: 404. Ngày sau hôm nay: 400 "Ngày làm không được sau hôm nay." (xét theo giờ xưởng, như `tao_batch`).
- Thứ tự cố định, dùng chung cho màn nhập và phiếu giấy: (1) người của tổ công đoạn và tổ con đứng trước, người tổ khác từng ghi ở công việc này đứng sau; (2) trong mỗi nhóm xếp theo tên gọi (chữ cuối của họ tên), rồi cả họ tên, rồi mã nhân viên, rồi `employee_id`; so theo bảng chữ cái tiếng Việt, không phân biệt hoa thường (a ă â, d đ, e ê, o ô ơ, u ư; cùng chữ cái thì mới xét dấu thanh huyền, hỏi, ngã, sắc, nặng). Nghỉ hay không nghỉ KHÔNG làm đổi chỗ. Công đoạn không khai tổ thì chỉ còn quy tắc (2). Viết thành một hàm khoá xếp `khoa_ten(ho_ten)`; nếu dự án đã có hàm xếp tên Việt đúng như thế thì dùng lại.
- Không trả số tiền, số điện thoại, hay bất kỳ dữ liệu hồ sơ nào khác.

- [x] Test thứ tự: cùng danh sách nhân viên, đổi ngày để có người nghỉ thì thứ tự những người còn lại không đổi; Đ đứng sau D, Ân đứng sau An; hai người trùng tên xếp theo mã; `nguoi_bay_san` và phần `san=True` của `danh_sach` cho cùng thứ tự; gọi được với bước chưa bắt đầu, bước đã xong, `cong_viec_id=None`.
- [x] Test: tổ cha con, người tổ khác `san=False`, người từng ghi `san=True` dù công đoạn không tổ, nghỉ theo ngày, đã nghỉ việc trước ngày thì vắng mặt, tài khoản chỉ có ô Ghi sản lượng và Xem gọi được, thiếu ô thì 403, cờ tắt 404, số truy vấn không tăng theo số người (so 3 người với 15 người).

## Việc 4. Sửa một lần ghi

**File:** sửa `san_luong.py` (`sua_so_me`, `_sua_nguoi_me`), `nguoi_ghi.py` (`sua_nguoi`), `schemas/san_xuat.py` (`SuaSoMeIn`), `routers/san_xuat.py`, `lich_su_viec.py`. Test: cùng file test.

`SuaSoMeIn` thêm `hong: float | None = None`, `hong_nguoi: dict[int, float] | None = None`; `sua_so_me(..., hong=None, hong_nguoi=None)`. `hong` None = không đổi.

- Ở xưởng có bật từng người: bắt buộc có số từng người (câu "Nhập số của từng người."), kiểm hai tổng như cửa ghi, `batch.hong`, `batch.tong` cập nhật cùng lúc; người mới thêm xét nghỉ theo `batch.ngay_lam` (không có thì ngày của `bat_dau`) và `la_ho_tro` theo luật Việc 2; người đã có sẵn không xét nghỉ lại.
- Tổng Tốt và Hỏng không đổi mà số chia giữa người đổi: đi `_sua_nguoi_me`. Tổng Tốt giữ nguyên, Hỏng đổi: cũng đi nhánh đó và cập nhật `hong`, `tong`; không đụng bàn giao. Không gì đổi: câu cũ "Số và người làm đều chưa đổi gì."
- Nhánh `_sua_nguoi_me` hiện không khoá công việc: ở nhánh này khoá `repo.khoa_cong_viec(cv.id)` trước khi ghi khi có đổi số.
- Ngoài xưởng: gửi `hong` hay `hong_nguoi` mà cờ từng người tắt thì bị chặn bằng câu cũ; không gửi thì y nguyên.
- Audit `san_xuat_sua_batch`: giữ `tot=a->b`, thêm ` hong=a->b` khi Hỏng đổi, `so_tung_nguoi=` ghi `Tên: 400/5->390/8` (bản không có số hỏng giữ dạng cũ `Tên: 400->390`). `lich_su_viec.py`: khi có `hong=` thì thêm mẩu "hỏng từ 5 thành 8" vào danh sách chi tiết của dòng; Tốt không đổi thì câu chính là "Sửa số hỏng từ 5 thành 8 tờ"; hai tổng đều không đổi thì "Sửa số từng người". Câu của bản cũ không đổi.

- [x] Test: sửa A 400/5 thành 390/8 thì tổng, Tốt, Hỏng, dòng người, số đã giao sang bước sau đều khớp; chuyển 10 từ A sang B giữ tổng; chỉ đổi Hỏng; thêm người tổ khác, bỏ một người; tổng lệch bị chặn; dưới số đã gửi kho bị chặn; sai `expected_version` bị chặn như cũ; câu lịch sử đúng.
- [x] Chạy lại: `test_san_xuat_nguoi_ghi.py test_san_xuat_xuong.py test_bo_kcs_xuong.py test_audit_registry.py` và file test của `lich_su_viec` (tìm bằng grep).

## Việc 5. Dải ghi từng người

**File:** tạo `frontend/src/pages/san-xuat-xuong/LuoiNguoi.tsx` (lưới dùng chung, trạng thái và phím), `GhiTungNguoi.tsx` (dải ghi), `ThemNguoi.tsx` (hộp nổi), `ghiTungNguoi.ts` (hàm thuần: cộng tổng, kiểm, xếp dòng, trùng tên, chấm nghìn); sửa `BuocDangChon.tsx`, `ChiTietLenhXuong.tsx`, `san-xuat-xuong.css`, `frontend/src/api/sanXuatXuong.ts`, `frontend/src/api/client.ts` (`SxBatchIn.hong_nguoi`, `SxNguoiThamGiaBatch.hong`, `.ma`). `HopGhiSanLuongXuong.tsx` giữ nguyên, trừ khi cần xuất thêm hàm. Test: `GhiTungNguoi.test.tsx`.

- `PhanCuaBuoc`: `!useTat()("san_luong_tung_nguoi")` thì vẽ `GhiTungNguoi`, không thì `GhiSanLuongTaiCho`.
- Số đang gõ dở giữ ở `ChiTietLenhXuong` theo `cong_viec_id` (ngày, số từng người, người vừa thêm, ghi chú), xoá khi ghi xong; đổi lệnh thì bỏ.
- Gửi: `{tong, tot, hong, don_vi, ghi_chu, ngay_lam, so_luong_nguoi, hong_nguoi}`, chỉ người có số.
- Cộng số thập phân làm tròn 3 số lẻ để 0,1 + 0,2 không lệch.
- Danh sách người nạp theo `(congViecId, ngay)`; trả lời đến muộn của ngày cũ bị bỏ; nạp lại không xoá số đang gõ.
- `boDauTim` trong `ThsxExecPanels.tsx` không export: nếu có hàm bỏ dấu dùng chung trong `lib` thì dùng, không thì viết hàm nhỏ ở `ghiTungNguoi.ts`; không sửa `ThsxExecPanels.tsx`.

- [x] Test giao diện: gõ 400/5 và 350/12 thì Tổng hiện 750 và 17, bấm Ghi gửi đúng một lần với đủ hai dict; trống hết thì nút khoá; vượt trần thì câu đỏ và khoá; Enter đi xuống, người cuối sang Ghi chú, Enter ở Ghi chú thì ghi; Ctrl+Enter ghi; người nghỉ không có ô; đổi ngày làm người đã gõ thành nghỉ thì giữ số và khoá; thêm người tổ khác rồi gõ; trùng tên hiện mã; lỗi máy chủ giữ nguyên số; ghi xong ô trống, ngày giữ; bài ghép vượt kế hoạch vẫn hỏi; công đoạn không tổ hiện câu nhắc.
- [x] Test cờ tắt: `PhanCuaBuoc` vẽ dải cũ, không gọi cửa `nguoi-ghi`.
- [x] `npx vitest run src/pages/san-xuat-xuong` và `npx tsc --noEmit` trong `frontend/`.

## Việc 6. Các lần ghi: xem từng người và sửa

**File:** tạo `frontend/src/pages/san-xuat-xuong/CacLanGhi.tsx` (chuyển khối "Các lần ghi" từ `BuocDangChon.tsx` sang); sửa `useHanhDongXuong.ts` (thêm `suaLanGhi(batchId, body): Promise<{ ok: true } | { loi: string }>`), `client.ts` (`SxSuaSoMeIn.hong`, `.hong_nguoi`), css. Test: `CacLanGhi.test.tsx`.

- [x] Test: lần ghi cũ không có nút bung; "2 người" bung ra đúng số từng người và tổ khác; không có quyền thì không có nút Sửa; Sửa điền sẵn, đổi số thì Tổng đổi, Lưu gửi đúng `tot, hong, so_luong_nguoi, hong_nguoi, expected_version`; Huỷ trả về; lỗi máy chủ hiện nguyên văn; màn cũ (cờ tắt) JSX các lần ghi không đổi.
- [x] Chạy lại vitest thư mục và `tsc`.

## Việc 7. Bấm thử

Dùng bản dữ liệu thử riêng, không dùng Postgres dev, không dùng cổng 8130, 5294 (phiên nghiệm thu dùng):

- Chép `nt.db` và `be.py` từ `C:\Users\Windows10 Pro\AppData\Local\Temp\claude\s\374062982834\scratchpad\nt\` sang scratchpad của mình, đổi cổng backend thành 8140 và `CORS_ORIGINS` thành `http://localhost:5295`. Vite: `VITE_API_BASE_URL=http://localhost:8140`, `npx vite --port 5295 --strictPort`. Bật tách rời bằng `Invoke-CimMethod Win32_Process Create`. Migration 0529 phải tự chạy lúc khởi động trên bản chép này.
- Tài khoản quản trị của bản thử theo cấu hình seed có sẵn; không ghi mật khẩu ra báo cáo.
- Lệnh `LSX26-0006`: `?page=san-xuat-xuong&man=san-xuat-xuong&lsx=6`, bước Cán màng đang làm. Muốn thử tổ 13 tới 16 người thì thêm nhân viên vào BẢN CHÉP.

- [x] Bấm và gõ thật ở 1440 và 375: hai người cùng lúc, thêm người tổ khác, vượt trần, trống hết, mở lại xem, sửa, tải lại trang. Chụp ảnh và tự soi: gọn, không cắt chữ, không chữ đậm, không control gốc, không cuộn ngang.
- [x] Bật bản thứ hai không có `san_luong_tung_nguoi`: dải cũ y nguyên.
- [x] Tắt đúng các tiến trình mình bật.

## Việc 8. Tài liệu

- [x] `docs/design-san-xuat-mot-nguoi-nhap-ha-phuong.md`: thêm mục "Ghi sản lượng từng người (17/12/2026)" nói ý chủ, người bày sẵn, nghỉ theo Ngày làm, phím, xem lại và sửa; sửa các dòng nói dải ghi một ô Tốt, một ô Hỏng (khoảng dòng 76 và dòng 91) cho khớp. Không đụng các mục lịch sử.
- [x] `D:\jobs\HAPHUONG\docs\huong-dan-ha-phuong\huong-dan-san-xuat-tai-xuong\huong-dan-san-xuat-tai-xuong.tex`: viết lại `\section{Ghi sản lượng}` (bỏ câu "Dải ghi… ô Tốt, ô Hỏng" kiểu cũ; thêm: chọn ngày, gõ cạnh từng tên, để trống người không làm, Thêm người, Tổng tự cộng, người nghỉ, phím, xem lại từng người, sửa một lần ghi), và các dòng khác nhắc dải ghi hay các lần ghi (khoảng 141 tới 147, 199 tới 209, 245). Giọng và macro như phần còn lại của cuốn. Cuốn này viết cho người dùng: nêu luật và cách bấm, không kể code.
- [x] Chụp lại `hinh/02-chi-tiet.png`, `hinh/03-ghi-tai-cho.png`, `hinh/05-dien-thoai-lenh.png` từ bản thử, cùng khung hình với ảnh cũ, thêm một ảnh phần xem lại từng người nếu cần. Kịch bản chụp lưu thành `kich-ban/x02-ghi-tung-nguoi.mjs`, theo mẫu `x01-gui-kho-hp.mjs`. Ảnh không được lộ địa chỉ localhost.
- [x] `huong-dan-cau-hinh/cau-hinh-he-thong.tex`: mục `\so{3} \oo{Ghi sản lượng}` chỉ sửa tối thiểu nếu câu hiện tại thành sai; đang có thay đổi chưa commit của phiên khác, giữ nguyên phần đó.
- [x] Biên dịch XeLaTeX hai lần trong thư mục cuốn, kiểm log không có tham chiếu thiếu hay tràn khung, xem lại trang PDF đã đổi thành ảnh.

## Nghiệm thu

1. Mọi test nêu ở Việc 1 tới 6 xanh, `npx tsc --noEmit` sạch.
2. Ở 1440 và 375: đúng bố cục, tổ 13 tới 16 người vẫn gọn, không cuộn ngang, không cắt số.
3. Ghi 400/5 và 350/12 ra tổng 750/17, mở lại và tải lại trang vẫn thấy từng người.
4. Bản tắt cờ không đổi.
5. Không có thay đổi nào ngoài danh sách file của kế hoạch; phần chưa commit của phiên khác còn nguyên.

## Giả định đã chọn

- Làm luôn đường sửa số từng người ở màn xưởng, vì quyền và cửa máy chủ đã có, tài liệu đã nói tới, chỉ thiếu nút.
- Người nghỉ phép ngày đó không ghi được số, kể cả đơn nghỉ một phần ngày (đơn phép hiện chỉ theo nguyên ngày).
- Lần ghi cũ không có số từng người thì chỉ xem, không sửa ở màn xưởng.
- Công đoạn không khai tổ thì danh sách ban đầu trống, những người đã ghi ở chính công đoạn đó của lệnh được bày sẵn từ lần sau.
