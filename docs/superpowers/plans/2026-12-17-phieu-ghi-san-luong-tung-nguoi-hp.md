# Phiếu công nghệ in sẵn tên người và quét QR mở màn xưởng (chỉ In Hà Phương)

> **Người thi hành:** dùng `superpowers:executing-plans`, làm lần lượt từng việc, đánh dấu ô `- [x]`. Không có bước commit: chủ dự án chưa cho commit.
>
> **Chỉ bắt đầu khi** kế hoạch `2026-12-17-ghi-san-luong-tung-nguoi-xuong-hp.md` đã được nghiệm thu đạt.

**Mục tiêu:** Phiếu giấy có sẵn tên người dưới từng công đoạn để thợ viết tay sản lượng và lỗi; kế toán quét QR là mở đúng lệnh ở màn Sản xuất tại xưởng và chép từ trên xuống.

**Cách làm:** `phieu_cong_nghe.render_pdf` giữ nguyên đường cũ; khi bật cờ thì phần bảng các bước được thay bằng khối từng bước kèm bảng người làm, tên lấy từ `nguoi_xuong.nguoi_bay_san`. Deep link trong `AppShell` chờ nạp xong quyền rồi mới chọn màn đích. Màn xưởng nhận lệnh và phiên bản phiếu từ deep link.

**Công nghệ:** ReportLab platypus, FastAPI; React, TypeScript, vitest; XeLaTeX.

**Nền:** `docs/design-phieu-ghi-san-luong-ha-phuong.md`. **Mẫu chủ dự án đã duyệt, phiếu thật phải giống:** `docs/mockups/phieu-ghi-san-luong-tung-nguoi.html` và `.pdf`.

## Luật chung

- Mọi mục "Luật chung" của kế hoạch `2026-12-17-ghi-san-luong-tung-nguoi-xuong-hp.md` áp nguyên, gồm danh sách file bẩn của phiên khác, không commit, không push, không gộp HP, không worktree, không `git stash/checkout/restore`, không pytest cả bộ, không `python` trần đụng Postgres dev, không lặp mật khẩu, không ghi `.tex` bằng heredoc Bash.
- Tắt cờ (Sao Việt Nhật): phiếu cũ, thứ tự chữ trên giấy, QR và đích deep link y nguyên. Mọi test sẵn có của phiếu và `AppShell` xanh mà không phải sửa.
- Không có số tiền nào lên giấy. Giữ `test_khong_mot_so_tien_nao_len_giay`, thêm bản bật cờ.
- Không thêm thư viện. Không đổi chuỗi QR `{base}/#lsx=<id>&pv=<phiên bản>`.
- Phiếu mới áp khi bật CẢ `san_xuat_tai_xuong` và `san_luong_tung_nguoi` (không có cờ sau thì màn không nhập được từng người). Đích của QR chỉ theo `san_xuat_tai_xuong`.

## Chỗ dễ sai cần để ý

1. Tổ 60 người: khối của bước dài hơn một trang, ReportLab ném `LayoutError`. Phải tự chia, trang sau lặp tên công đoạn và đầu cột.
2. Dải khâu nằm trơ ở cuối trang, bước đầu tiên nhảy sang trang sau.
3. Quét mã khi quyền và cờ chưa nạp: rơi nhầm về màn cũ.
4. Đang mở lệnh A ở màn xưởng, quét mã lệnh B, rồi quét lại A: lần nào cũng phải đổi.
5. Tên trên giấy lệch dòng với màn do mỗi bên tự xếp.

## Tên trên giấy khớp với màn

Hai bên gọi cùng `nguoi_xuong.nguoi_bay_san(db, *, department_id, cong_viec_id, ngay)`; phiếu truyền `ngay` = ngày in theo giờ xưởng.

- Nghỉ phép, nghỉ dài hạn, đình chỉ: màn giữ chỗ và mờ đi; giấy in như thường, không ghi chú gì.
- Đã nghỉ việc hoặc chưa vào làm ở ngày đó: không có ở cả hai bên, kể cả người từng ghi ở công đoạn này. Số cũ của họ vẫn xem được ở Các lần ghi.
- Người tổ khác từng ghi ở công đoạn: đứng cuối danh sách ở cả hai bên. Ghi sau khi in thì chỉ thêm dòng cuối trên màn.
- Trùng tên trong một công đoạn: giấy in kèm mã nhân viên sau tên, chữ 7pt xám, như màn.
- Ngày in và Ngày làm khác nhau mà giữa hai ngày có người vào hoặc nghỉ việc thì hai danh sách lệch đúng người đó. Chấp nhận.

## Việc 1. Dữ liệu cho phiếu

**File:** `backend/app/services/lenh_sx/ho_so.py` (`_routing`), `backend/tests/test_lenh_sx_pdf_tung_nguoi.py` (tạo).

- [x] `nodes[]` thêm khoá `to_id: int | None` (chính biến `to_id` đang có). `response_model` của hồ sơ không khai khoá này nên JSON không đổi; kiểm bằng một assertion.
- [x] Bước bị bài ghép phủ: `to_id`, `cong_viec_id` là của bước chung như đang tính. Chưa có công việc: `cong_viec_id=None`, tổ của bước.

## Việc 2. Khối từng bước và bảng người làm

**File:** tạo `backend/app/services/lenh_sx/phieu_tung_nguoi.py` (dựng các flowable mới); sửa `phieu_cong_nghe.py` (rẽ nhánh, chuyển cho file mới những hàm dựng chữ nó đang có); test `test_lenh_sx_pdf_tung_nguoi.py`.

Giữ nguyên và dùng chung, không chép: đầu trang, QR, chân trang, dòng thông tin lệnh, ghi chú, `ts_khau`, `dai_thong_so`, `thu_tu_in`, `_lam_sau`, `vat_tu_buoc`, hàm số và đơn vị, ô Xưởng ghi chú và Người kiểm ký. Cập nhật docstring đầu `phieu_cong_nghe.py` một đoạn ngắn về nhánh mới.

Bố cục theo mẫu, khung 180 mm dùng 179 mm:

- **Dải khâu**: nền xám nhạt, vạch trên đậm, tên khâu rồi các cặp thông số chảy ngang như phiếu cũ. Khâu chỉ có thông số, không có bước thì vẫn in dải.
- **Đầu bước**, một hàng ba phần: số bước 7 mm; tên công đoạn (9,5pt), dưới là dòng phụ 7,5pt chảy ngang gồm máy, tổ, "Lấy" từng vật tư kèm số, từng khuôn kèm kích thước, câu "Làm sau bước…"; khối Nhận và Ra rộng 42 mm; ô "Ngày làm" 38 × 8 mm có viền. Các mẩu ở dòng phụ cách nhau bằng khoảng trắng, không dấu nối, mỗi mẩu không gãy giữa nhãn và giá trị; nhiều mẩu thì xuống dòng, không cắt chữ.
- **Bảng người làm**, hai nửa bằng nhau, mỗi nửa Người làm 26%, Sản lượng 15%, Lỗi 9% bề rộng; vạch giữa hai nửa đậm 1,8pt. Đầu cột cao 4,6 mm: "Người làm", "Sản lượng (<đơn vị ra>)", "Lỗi", lặp ở nửa phải. Dòng cao tối thiểu 6,6 mm, chữ 8,5pt.
- Số dòng = `max(3, ceil((số người + 2) / 2))`; tên xếp xuống hết nửa trái rồi sang nửa phải. Như thế luôn có ít nhất 2 ô trống; không có tổ hoặc tổ không có người thì 6 ô trống.
- Tên dài hơn ô thì xuống dòng thứ hai và dòng tự cao thêm, không cắt, không tràn sang ô Sản lượng.
- **Bước thuê ngoài**: dòng phụ "Thuê ngoài: <nhà gia công>" như cũ; không có ô Ngày làm, không có bảng người; thay bằng một hàng hai ô cao 9 mm "Giao đi" và "Nhận về".
- Không còn các cột Bắt đầu, Xong, Số đạt, Số hỏng, Người làm ký, Bước sau nhận ký, và không còn hàng đầu bảng cũ.
- Khe giữa hai bước 2,5 mm. Bước đầu của khâu dính liền dưới dải khâu.

Chia trang:

- Một bước không bị cắt đôi. Dải khâu luôn đi cùng bước đầu tiên của nó.
- Bước tự nó dài hơn một trang thì bắt đầu ở đầu trang mới (cùng dải khâu nếu là bước đầu), cắt ở ranh giới dòng; trang sau lặp lại số bước, tên công đoạn kèm chữ "tiếp theo" và đầu cột.
- Hai ô cuối phiếu đi cùng nhau, không đứng một mình trên trang nếu còn cách tránh được; không tránh được thì chấp nhận.

Chữ ký:

```python
# phieu_tung_nguoi.py
def so_dong(so_nguoi: int) -> int
def xep_hai_cot(nguoi: list[dict]) -> list[tuple[dict | None, dict | None]]
def khoi_buoc(...) -> list            # flowable của các bước, theo thứ tự in
# nguoi_xuong.py: không đổi
```

Test (bọc chỗ vẽ bằng `_bat_chu` sẵn có, import lại, không chép):

- [x] `so_dong`: 0, 1, 4 ra 3; 5 ra 4; 13, 14 ra 8; 16 ra 9; 60 ra 31. `xep_hai_cot` với 13 người: nửa trái 8, nửa phải 5 rồi 3 ô trống.
- [x] Tên trên giấy đúng thứ tự `nguoi_bay_san` cho từng bước; người nghỉ phép vẫn có; người đã nghỉ việc không có; người tổ khác từng ghi đứng cuối; trùng tên có mã.
- [x] Lệnh chưa bước nào bắt đầu in được; bước không tổ có 6 ô trống; bước thuê ngoài không có tên, có "Giao đi", "Nhận về", không có "Ngày làm".
- [x] Không còn chữ "Bắt đầu", "Xong", "Số đạt", "Người làm ký", "Bước sau nhận ký".
- [x] Số lần "Ngày làm" bằng số bước tự làm. Đầu cột mang đúng tên đơn vị ("Sản lượng (tờ in)"), không phải mã.
- [x] Tổ 60 người in được, hơn một trang, không bỏ sót ai (60 người = 31 dòng còn vừa một trang); tổ 80 và 150 người chia trang, có "tiếp theo". Lệnh `lenh_dai` 40 công đoạn in được.
- [x] Dải khâu không đứng cuối trang: dựng ca chỗ còn lại vừa đủ dải mà không đủ bước đầu, kiểm số trang lúc vẽ dải bằng số trang lúc vẽ bước đầu. Ghi lại trang bằng cách bọc chỗ vẽ (`Paragraph.drawOn`).
- [x] Mọi trang có mã lệnh, phiên bản, QR. Lệnh gấp có ô GẤP. Không số tiền nào. In xong phiên bản không tăng.
- [x] Nhiều vật tư, nhiều khuôn, tên sản phẩm dài, tên người 40 ký tự: đủ chữ.
- [x] Tắt một trong hai cờ: cùng chuỗi chữ trên giấy như trước (so bộ `giay.o` của nhánh cũ với danh sách đầu cột cũ).
- [x] Chạy `python -m pytest tests/test_lenh_sx_pdf.py tests/test_lenh_sx_pdf_tung_nguoi.py -q` và file test hồ sơ lệnh có đụng `_routing` (tìm bằng grep `"nodes"`).

## Việc 3. Đích của deep link

**File:** `frontend/src/components/AppShell.tsx`, `frontend/src/components/appShellDeepLink.ts`; test `AppShell.test.tsx`, `appShellDeepLink.test.ts`.

```ts
// appShellDeepLink.ts
export function manCuaDeepLink(readable: ReadonlySet<string>, phanHeTat: ReadonlySet<string>): "san-xuat-xuong" | "lenh-san-xuat"
```

- `san-xuat-xuong` khi phân hệ `san_xuat_tai_xuong` không tắt và `readable` có `san_xuat_xuong`; còn lại `lenh-san-xuat`. `PHAN_HE_TAT_MAC_DINH` là mặc định lúc chưa nạp, không được dùng để quyết định.
- Đọc hash lúc mount và khi `hashchange` như cũ, xoá hash ngay, nhưng chỉ giữ lại làm yêu cầu chờ. Khi `readable` đã nạp (khác null) mới `navigate`. Nạp quyền lỗi rồi bấm Thử lại thì yêu cầu chờ vẫn còn. Quét mã khác trong lúc chờ thì lấy mã sau cùng.
- Mỗi lượt quét là một `navSeq` mới. Đổi quyền sau đó (SSE) không kích lại deep link cũ.
- Đích xưởng truyền `openHoSoLsxId`, `openHoSoPv` sẵn có trong `NavParams`.

- [x] Test: bật cờ và có quyền đi màn xưởng với đúng id, pv, seq; có cờ nhưng chỉ có `lenh_san_xuat` đi màn cũ; có quyền mà tắt cờ đi màn cũ; quyền trả về chậm thì chưa có màn nào mount trước rồi mới tới màn đúng; quét mã thứ hai khi đang ở màn xưởng; lượt hỏi quyền đầu hỏng rồi Thử lại vẫn tới lệnh; test cũ xanh nguyên văn.

## Việc 4. Màn xưởng nhận lệnh từ QR

**File:** `frontend/src/pages/san-xuat-xuong/SanXuatXuongPage.tsx`, `ChiTietLenhXuong.tsx`, `frontend/src/api/sanXuatXuong.ts`; `backend/app/services/san_xuat/xuong.py`, `backend/app/schemas/san_xuat_xuong.py`; test `SanXuatXuongPage.test.tsx` (tạo), `backend/tests/test_san_xuat_xuong.py` hoặc `test_xuong_tung_nguoi.py`.

- `LenhXuongChiTietOut.phien_ban: int | None`: gói đang hiệu lực, dùng lại đúng cách tính của `ho_so` (`_goi_id` rồi `version_hien_tai`), không viết truy vấn thứ hai. Đổi tên hàm cho dùng chung thì giữ chỗ gọi cũ.
- `SanXuatXuongPage` thêm prop `openLsxId?: number | null`, `openPv?: number | null`, `openSeq?: number | null`. Có `openLsxId` và `openSeq` mới thì mở lệnh đó, đè lệnh đang mở; bộ lọc danh sách giữ nguyên. Không nháy danh sách trước khi vào lệnh.
- `ManXuong` thêm `pv?: number`, đi cùng `lsx` trên URL (`?lsx=2&pv=1`), để tải lại trang vẫn còn dòng báo. Mở lệnh khác bằng bất kỳ cách nào khác (danh sách, lệnh trước, lệnh sau, về danh sách) thì bỏ `pv`. Vào từ thanh bên vẫn ra danh sách như hiện nay.
- `pv` nhỏ hơn `phien_ban`: một dòng `banner banner--warn` `role="status"` trên đầu phần Công đoạn: "Phiếu giấy là bản 1, lệnh nay là bản 2. In lại phiếu trước khi ghi." Bằng nhau, thiếu `pv`, hoặc lệnh không có phiên bản thì không vẽ.
- Lệnh không tồn tại, đã thu hồi hoặc ngoài phạm vi: câu máy chủ trả, kèm nút Về danh sách như hiện có. Nếu máy chủ đang trả một lệnh không có công đoạn nào thì màn nói "Lệnh này chưa xuống xưởng." thay vì trang trống.
- Số đang gõ dở khi quét sang lệnh khác: theo đúng cách màn đang xử lý khi đổi lệnh (bỏ số gõ dở của lệnh cũ). Quét lại chính lệnh đang mở thì không nạp trắng lại trang và không mất số đang gõ.

- [x] Test FE: mở từ prop; seq mới cùng id sau khi đã về danh sách thì mở lại; id khác thì đổi lệnh; banner ba ca; `pv` mất khi sang lệnh khác; quét lại lệnh đang mở vẫn còn số đang gõ; lệnh không tồn tại có câu báo.
- [x] Test BE: `phien_ban` đúng sau khi phát hành lại; lệnh thu hồi hết thì `None`.
- [x] `npx vitest run src/pages/san-xuat-xuong src/components/AppShell.test.tsx src/components/appShellDeepLink.test.ts src/pages/LenhSanXuatPage.test.tsx src/pages/LoginPage.test.tsx` và `npx tsc --noEmit`.

## Việc 5. Bấm thử và soi PDF

Bản dữ liệu chép riêng, cổng 8140 và 5295 như kế hoạch trước; không đụng 8130, 5294. Chưa có lệnh dài thì thêm vào BẢN CHÉP.

- [x] In PDF thật từ nút In phiếu công nghệ: một lệnh 4 công đoạn, một lệnh 8 tới 10 công đoạn, tổ 13 tới 16 người, có bước thuê ngoài và bước không tổ. Đổi từng trang ra ảnh (`miktex-pdftoppm`), đặt cạnh mẫu đã duyệt mà so: mép, cỡ chữ, vạch, khoảng cách, không cắt chữ. Số trang gần mẫu (2 và 4).
- [x] So tên và thứ tự trên giấy với màn ghi cùng công đoạn.
- [x] Giải mã QR từ ảnh trang phiếu bằng `cv2.QRCodeDetector`, mở đúng địa chỉ đó ở 1440 và 375: đang đăng nhập; chưa đăng nhập; đang mở lệnh khác; tài khoản chỉ có Lệnh sản xuất.
- [x] Bản tắt cờ: phiếu và QR như cũ.
- [x] Tắt đúng tiến trình mình bật.

## Việc 6. Tài liệu

- [x] `docs/design-phieu-ghi-san-luong-ha-phuong.md`: trạng thái và những chỗ chốt thêm ở kế hoạch này (điều kiện cờ, người nghỉ việc, tổ quá đông, `pv` trên URL).
- [x] Cuốn `D:\jobs\HAPHUONG\docs\huong-dan-ha-phuong\huong-dan-san-xuat-tai-xuong`: thêm mục về phiếu giấy: ai in và in ở đâu, thợ ghi gì vào ô nào, làm sang ngày khác thì in thêm phiếu, người tổ khác ghi vào ô trống, quét QR, chép lại từ trên xuống, phiếu là bản cũ thì làm gì. Quét mà không vào được màn xưởng thì cần quyền nào. Nối với mục Ghi sản lượng, không lặp lại. Ảnh mới: một trang phiếu thật, màn mở từ QR ở điện thoại. Kịch bản chụp lưu cùng chỗ với kịch bản khác. Ảnh không lộ localhost.
- [x] Rà các cuốn Hà Phương khác bằng grep "phiếu công nghệ", "QR": câu nào thành sai thì sửa tối thiểu; `cau-hinh-he-thong.tex` đang có thay đổi của phiên khác, giữ nguyên phần đó.
- [x] Biên dịch XeLaTeX hai lần, log sạch, xem lại trang PDF đã đổi.

## Nghiệm thu

1. Test ở các việc trên xanh, `tsc` sạch, test sẵn có không phải sửa.
2. Phiếu thật nhìn giống mẫu đã duyệt, lệnh 4 và 8 tới 10 công đoạn, tổ đông.
3. Tên trên giấy và trên màn cùng thứ tự.
4. QR giải mã từ giấy mở đúng lệnh ở 1440 và 375, đủ bốn trường hợp ở Việc 5.
5. Tắt cờ không đổi gì.
6. Không có số tiền, không có file ngoài danh sách.
