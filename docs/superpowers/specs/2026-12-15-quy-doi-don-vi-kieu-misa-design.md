# Quy đổi đơn vị kiểu MISA: thiết kế

Ngày 15/12/2026. Chủ dự án đã nói "làm đi" cho hướng này. Mockup: [docs/mockups/quy-doi-don-vi-kieu-misa.html](../../mockups/quy-doi-don-vi-kieu-misa.html), ảnh 1440 trong `docs/mockups/quy-doi-don-vi-kieu-misa/`. Tham khảo: MISA, mục "Quản lý hàng hoá theo nhiều đơn vị tính" (helpact.misa.vn).

Nền: [spec 10/10 nhiều ĐVT](2026-10-10-mat-hang-nhieu-don-vi-tinh-design.md) (mỗi đơn vị khai là một nhóm tồn riêng), [spec 12/12 quy đổi khi mua](2026-12-12-quy-doi-don-vi-mua-hang-design.md) (tỷ lệ gõ trên dòng đơn mua, kho đếm theo ĐVT chính). Spec này thay phần "tỷ lệ chỉ biết lúc mua" của 12/12: tỷ lệ khai một lần ở danh mục, dòng đơn vẫn sửa được.

## 1. Vì sao

Hôm nay danh mục chỉ biết Chỉ khâu có thùng, không biết một thùng bao nhiêu cuộn. Lần mua nào cũng phải gõ lại "1 thùng = 50 cuộn" trên dòng đơn (4 thao tác cho một dòng đã quen), và yêu cầu mua, xuất kho, tồn kho không đọc được tỷ lệ đó. MISA khai tỷ lệ một lần trên mặt hàng, chứng từ chỉ chọn đơn vị.

## 2. Luật

1. **Bảng Đơn vị chuyển đổi** trên Vật tư khác và Giấy. Mỗi dòng: đơn vị, tỷ lệ "1 đơn vị này = bao nhiêu ĐVT chính", mô tả tự sinh "1 thùng = 50 cuộn". Chỉ phép nhân, cho số lẻ tới 6 chữ số thập phân, tỷ lệ > 0.
2. **Bảng chỉ nhận đơn vị KHÁC nhóm với ĐVT chính**, và hai dòng của bảng cũng không được cùng nhóm với nhau. Nhóm là những đơn vị nối nhau bằng cặp chung của module Đơn vị và quy đổi (mục 3). Khai trùng nhóm thì máy chủ trả 422 bằng câu tiếng Việt: "“tấn” đã đổi được sang “kg” ở danh mục Đơn vị và quy đổi, không khai ở đây." Không bao giờ có hai con số cho một cặp đơn vị.
3. **Tỷ lệ trống được.** Dòng có đơn vị mà chưa có tỷ lệ giữ đúng cách cư xử hôm nay: đơn vị đó là một nhóm riêng (spec 10/10), mua theo nó thì gõ tỷ lệ trên dòng đơn (spec 12/12). Dữ liệu cũ đi vào trạng thái này.
4. **Dòng đơn mua chọn đơn vị có tỷ lệ** thì tỷ lệ của danh mục chép vào dòng (`purchase_request_lines.quy_doi`) ngay lúc chọn. Dưới ô Số lượng có "= 3.500 cuộn", dưới Đơn giá có "9.000/cuộn". Tỷ lệ sửa được trên dòng; khác danh mục thì có chip vàng "khác danh mục", rê chuột thấy tỷ lệ danh mục. Sửa trên dòng không đổi danh mục.
5. **Thêm đơn vị mới ngay trong ô ĐVT của đơn mua, một bước.** Ô ĐVT là ô chọn của app có ô tìm. Gõ tên đơn vị mà mặt hàng chưa có, chân danh sách hiện đơn vị khớp trong danh mục Đơn vị; Enter chọn, con trỏ sang ô tỷ lệ "1 kiện = [ ] cuộn"; gõ số, Enter. Máy chủ ghi dòng vào bảng của mặt hàng ngay lúc đó, ghi nhật ký danh mục, dòng đơn chọn đơn vị đó và quy số lượng, đơn giá theo luật 12/12. Huỷ đơn thì dòng danh mục vẫn còn. Không còn mục "Thêm đơn vị…" gõ tay, không còn hộp riêng.
6. **Chỉ người có quyền sửa danh mục** (`dm_vat_tu:update` cho Vật tư khác, `dm_giay:update` cho Giấy) thêm được đơn vị từ đơn mua. Người khác thấy câu "Chỉ khâu chưa có đơn vị này, nhờ người quản lý danh mục khai", chọn trong số đã khai. Lưu đơn có dòng theo đơn vị mặt hàng chưa khai thì máy chủ chặn (hôm nay máy chủ tự gom vào danh mục, luật đó bỏ).
7. **Giấy** có sẵn tờ và kg (sóng: m² và tờ), máy giữ, không sửa không xoá; bảng hiện dòng tờ (hoặc kg) khoá, tỷ lệ "theo khổ", vì một tờ nặng bao nhiêu tuỳ khổ của từng dòng và định lượng. Ram, tấn không khai ở đây vì đã đổi được qua cặp chung. Dòng thêm cho giấy (kiện, pallet) **chờ chủ dự án chốt** (mục 11); tới khi chốt, máy chủ giữ luật 24/10 "giấy chỉ có tờ và kg".
8. **Yêu cầu mua, đơn mua, phiếu nhập (thủ kho chốt số thực nhận), phiếu xuất, yêu cầu kho, tồn kho, kế hoạch vật tư, nhập Excel danh mục** cùng gọi MỘT hàm ở máy chủ (mục 4).
9. **Kho vẫn đếm theo ĐVT chính.** Phiếu nhập dòng theo thùng điền sẵn số cuộn = số thùng × tỷ lệ của dòng đơn (hoặc của danh mục nếu nhập tay); thủ kho sửa được; lô nhớ đơn vị mua và tỷ lệ thật (`stock_lots.don_vi_mua`, `quy_doi_mua`, giữ nguyên 12/12).
10. **Xuất theo thùng** (yêu cầu kho, phiếu xuất) được khi thùng có tỷ lệ ở danh mục: số ghi sổ = số thùng × tỷ lệ danh mục lúc ghi sổ.
11. **Tồn kho xem theo thùng** dùng tỷ lệ danh mục: 3.360 cuộn ÷ 50 = 67,2 thùng. Đơn vị chưa có tỷ lệ ở danh mục thì vẫn xem theo tỷ lệ của lô như 12/12.
12. **Đổi tỷ lệ ở danh mục** không đụng chứng từ đã có: dòng đơn mua và dòng yêu cầu nhập đã chép tỷ lệ riêng, lô đã lưu `sl_goc`. Yêu cầu xuất theo thùng chưa ghi sổ thì ghi theo tỷ lệ lúc ghi sổ.
13. **Bỏ một dòng** bị chặn khi đơn vị còn được dùng, cùng luật bỏ đơn vị của 10/10 (`noi_dung_don_vi`): còn đơn mua chưa về hết, yêu cầu mua, yêu cầu kho chưa xong, dòng bảng giá nhà cung cấp, hay lô còn tồn đếm riêng theo đơn vị đó.
14. **Điền tỷ lệ cho dòng đang trống** bị chặn khi còn lô tồn đếm riêng theo đơn vị đó (nhóm cũ): "Còn 12 thùng tồn đếm riêng theo thùng, xuất hết trước khi khai tỷ lệ." Lý do: lô đó đang mang khoá tồn `goc = thùng`; gộp vào nhóm cuộn mà không quy lại lô thì thẻ kho lệch.
15. **Đổi ĐVT chính** khi bảng còn dòng có tỷ lệ bị chặn: "Tỷ lệ đang tính theo cuộn, xoá hoặc khai lại các dòng Đơn vị chuyển đổi trước khi đổi ĐVT chính." Máy không tự quy tỷ lệ sang ĐVT mới. Luật chặn đổi ĐVT chính khi còn tồn của 10/10 vẫn đứng trước.

## 3. Ranh giới với module Đơn vị và quy đổi

Đây là chỗ bắt buộc không được đá nhau.

| Câu hỏi | Ai trả lời | Ví dụ |
|---|---|---|
| Hai đơn vị đổi được bằng hằng số đúng cho mọi mặt hàng | Cặp chung `don_vi_quy_doi`, dò đường BFS ở `quy_doi_service` | 1 tấn = 1.000 kg, 1 ram = 500 tờ |
| Tờ và kg của một loại giấy | Luật giấy: khổ hai cạnh của dòng × định lượng của mã (`kho_giay.kg_tu_to`, `to_tu_kg`); sóng m² ra tờ theo khổ (`to_tu_m2`) | 1.000 kg C150 khổ 650 × 860 ≈ 11.926 tờ |
| Một đơn vị đóng gói của RIÊNG mặt hàng này | Bảng Đơn vị chuyển đổi của mặt hàng (mới) | 1 thùng Chỉ khâu = 50 cuộn, 1 thùng keo = 15 kg |

Luật ranh giới:

- Cặp chung và luật giấy là nguồn duy nhất cho đơn vị cùng nhóm. Bảng mặt hàng không bao giờ chứa đơn vị đổi được sang ĐVT chính (hay sang đơn vị khác của bảng) qua cặp chung. Máy chủ kiểm lúc ghi danh mục bằng `GocMatHang.cung_nhom` dựng từ cặp chung, KHÔNG dựng từ cạnh của mặt hàng.
- Bảng mặt hàng nối được với cặp chung, không thay nó: khai "1 thùng = 15 kg" thì tự có "1 thùng = 0,015 tấn" vì tấn ↔ kg là cặp chung. Ngược lại cũng vậy: cặp chung có "1 thùng = 10 hộp" thì khai hộp ở bảng là đủ, thùng tự đổi qua hộp, và máy chủ chặn khai thêm thùng.
- Có người thêm cặp chung SAU khi mặt hàng đã khai (ví dụ thêm cặp chung "1 thùng = 12 hộp" khi Chỉ khâu đã khai cả thùng và hộp): `don_vi_do_service` chặn lưu cặp đó, kể tên mặt hàng đang khai cả hai đơn vị, để không sinh hai đường. Đây là thay đổi duy nhất ở module Đơn vị.
- Không thêm khái niệm "nhóm", "đơn vị chuẩn" vào `quy_doi_service`. Hàm thuần đó giữ nguyên chữ ký; cạnh của mặt hàng đi vào bằng đúng lối đang có: nối dòng `{tu_ma, den_ma, he_so}` (`canh_quy_cach`) vào `cap_rows` trước khi gọi `don_vi_dung_duoc`.

## 4. Một hàm duy nhất

**Cửa:** `VatLieuKhoService.quy_ve_goc(hang_loai, hang_id, dvt, so_luong, *, goc=None, kho_rong=0, kho_dai=0, info=None, obj=None, ty_le_dong=None)`. Bản nhiều dòng là `don_vi_nhieu_mat_hang` + `quy_tu_don_vi` / `he_so_ve_goc` như hôm nay. Không thêm hàm thứ hai.

Thứ tự trả lời cho (mặt hàng, đơn vị):

1. Đơn vị là ĐVT chính (hay mã chặng tờ của lệnh với giấy): hệ số 1.
2. Đơn vị nối với ĐVT chính (hay với một nhóm đã khai) qua cặp chung: hệ số của đường BFS.
3. Giấy khổ hai cạnh, đơn vị thuộc nhóm kg (sóng: m²), gốc tờ: luật giấy (`_quy_kg_ra_to`, giữ nguyên).
4. Đơn vị là dòng của bảng mặt hàng (hay nối với dòng đó qua cặp chung): `ty_le_dong` nếu nơi gọi đưa (tỷ lệ chép trên dòng đơn mua, dòng yêu cầu nhập), không thì tỷ lệ danh mục. Dòng bảng chưa có tỷ lệ: nhóm riêng như hôm nay, hoặc lỗi "Chưa có tỷ lệ 1 thùng = ? cuộn, gõ số nhập kho" ở đường nhập theo đơn vị mua.
5. Còn lại: lỗi "Đơn vị chưa khai" như hôm nay. Không lùi về hệ số 1.

Kết quả thêm khoá `nguon`: `"goc" | "cap_chung" | "giay" | "mat_hang" | "dong"`, để giao diện biết khi nào hiện chip "khác danh mục" và khi nào hiện tỷ lệ dưới ô ĐVT. `ds` của `don_vi_cua_mat_hang` mang `nguon` và `ty_le_danh_muc` cho mỗi đơn vị.

Cài đặt: `_quy_cach_cua(loai, obj)` (đang trả `None, []`) đổi tên thành `_canh_mat_hang(loai, obj)`, trả cạnh từ các dòng có tỷ lệ của bảng. `kho_giay.don_vi_khai(obj)` chỉ trả ĐVT chính và các đơn vị thêm CHƯA có tỷ lệ (đơn vị có tỷ lệ đã nằm trong nhóm ĐVT chính qua cạnh). `GocMatHang.goc(dvt, khai, ty_le=None)` nhận thêm bảng tỷ lệ của mặt hàng: đơn vị có tỷ lệ ⇒ gốc là ĐVT chính.

### Chỗ đang tự tính riêng, lấy bằng grep

Lệnh: `grep -rnw "quy_doi\|quy_doi_mua\|don_vi_mua\|can_ty_le\|don_vi_kho_cho_mua\|them_don_vi_them\|ty_le_cu\|_quy_cach_cua" backend/app` và `grep -rn "canTyLe\|soKhoUoc\|datTyLe\|doiDonViForm\|MA_THEM_DON_VI\|tyLeCu\|nhomCua\|doThi" frontend/src`, ngày 15/12/2026 tại HEAD `37373c72`.

Máy chủ:

| Chỗ | Hôm nay | Sau |
|---|---|---|
| `services/purchase_service.py:282` `quy_dong_mua_ve_kho` | vật tư khác: `qty × line.quy_doi` tự nhân | gọi `quy_ve_goc(..., ty_le_dong=line.quy_doi)` |
| `services/purchase_service.py:2934` `_chot_don_vi_dong` | gọi `them_don_vi_them` gom đơn vị vào danh mục khi lưu đơn | bỏ; dòng theo đơn vị mặt hàng chưa khai ⇒ 422. Dòng chọn đơn vị có tỷ lệ mà `quy_doi` trống ⇒ chép tỷ lệ danh mục |
| `services/purchase_service.py:2995` `_nap_so_kho` | gợi ý tỷ lệ lần mua gần nhất (`ty_le_cac_dong_cu`) | bỏ gợi ý; tỷ lệ danh mục đi trong `ds` |
| `services/purchase_service.py:3873` dòng yêu cầu nhập từ đợt giao | `don_vi_kho_cho_mua` + chép `pl.quy_doi` | giữ chép `pl.quy_doi`; `don_vi_kho_cho_mua` đổi nghĩa (dưới) |
| `repositories/purchase_repo.py:1308` `ty_le_cac_dong_cu` | nguồn gợi ý tỷ lệ cũ | chỉ còn migration backfill dùng; gỡ khỏi router |
| `routers/vat_lieu_kho.py:326` `_gan_ty_le_cu`, `schemas/vat_lieu_kho.py:295` `ty_le_cu` | gắn gợi ý vào đáp án đơn vị | gỡ |
| `services/vat_lieu_kho_service.py:286` `can_ty_le` | đơn vị không đổi được về ĐVT chính | đơn vị là dòng bảng chưa có tỷ lệ |
| `services/vat_lieu_kho_service.py:297` `don_vi_kho_cho_mua` | dựa `can_ty_le` | đơn vị là dòng bảng (có hay chưa có tỷ lệ) ⇒ ĐVT chính |
| `services/vat_lieu_kho_service.py:308` `them_don_vi_them` | thêm đơn vị không tỷ lệ khi lưu đơn | thay bằng `them_don_vi_chuyen_doi(loai, id, don_vi, ty_le, actor)` cho endpoint mục 6 |
| `services/vat_lieu_kho_service.py:728` `_quy_cach_cua` | trả rỗng | `_canh_mat_hang`, trả cạnh bảng |
| `services/kho_giay.py:114` `don_vi_khai`, `:155` `GocMatHang.goc` | mọi đơn vị thêm là nhóm riêng | bỏ đơn vị có tỷ lệ khỏi danh sách nhóm; `goc` nhận bảng tỷ lệ |
| `services/stock_voucher_service.py:157` `_nhap_theo_don_vi_mua`, `:321` `qty × rl.quy_doi` | tự nhân | `quy_ve_goc(..., ty_le_dong=rl.quy_doi)`, rơi về tỷ lệ danh mục khi dòng trống |
| `services/stock_voucher_service.py:749` ghi `don_vi_mua`, `quy_doi_mua` của lô | tỷ lệ thật lúc nhập | giữ nguyên, đây là số thật không phải số tính |
| `routers/kho_request.py:165` `_so_nhap_kho` | `ty = ln.quy_doi`, trống thì bắt gõ | `ln.quy_doi` hoặc tỷ lệ danh mục, cùng hàm |
| `services/kho_nhap_tay.py:1199` `_don_vi_mua_xem` | Tồn kho xem theo tỷ lệ lô | chỉ cho đơn vị chưa có tỷ lệ danh mục; đơn vị có tỷ lệ đi theo `ds` |
| `services/ke_hoach_vat_tu_service.py:362` hàng đang mua bù nhu cầu | gọi `quy_dong_mua_ve_kho` | không đổi code, đổi theo hàm trên; thêm test |
| `services/purchase_service.py:1035` `quy_doi_bang_gia` | `he_so_ve_goc` từ `don_vi_nhieu_mat_hang` | không đổi code; bảng giá NCC theo thùng tự so được giá cuộn |
| `services/san_xuat/kho.py:205` `he_so` KCS | đơn vị thành phẩm | ngoài phạm vi, không đụng |

Giao diện (chỉ nhân với hệ số máy chủ trả, hoặc mirror để hiện ngay):

| Chỗ | Hôm nay | Sau |
|---|---|---|
| `pages/mua-hang/phieu-mua-hang/shared/helpers.ts:134` `canTyLe` | tự suy "khác nhóm" từ `ds` | đọc `nguon` của đơn vị trong `ds` |
| `helpers.ts:147` `soKhoUoc` nhánh vật tư | `qty × quy_doi` | `qty × (quy_doi ?? ty_le_danh_muc)`, cùng số máy chủ trả |
| `helpers.ts` `soKhoUoc` nhánh giấy kg ra tờ, sóng tờ ra m² | mirror công thức `kg_tu_to` để hiện theo phím | giữ, chỉ để hiện; ghi chú nêu hàm máy chủ nó phản chiếu; test chung số với `test_mua_quy_doi.py` |
| `helpers.ts:297` `doiDonViForm`, `:334` `datTyLe` | đổi đơn vị khác nhóm thì xoá số chờ tỷ lệ | chọn đơn vị có tỷ lệ danh mục thì đi thẳng nhánh có tỷ lệ (chép tỷ lệ, điền số lượng, giá) |
| `components/PurchaseFormDrawer.tsx:140` `tyLeCu`, `goiYTyLe`; `:343` `<select>` gốc, `MA_THEM_DON_VI`, `<datalist>` | ô chọn gốc, gõ tay đơn vị | `Select` của app có ô tìm + chân thêm tại chỗ; gỡ `tyLeCu`, `datalist` |
| `pages/danh-muc/ODonViNhieu.tsx` `doThi`, `nhomCua` | tự dựng nhóm từ cặp chung để lọc ô thêm | giữ để lọc danh sách gợi ý; máy chủ là cửa chặn; `ODonViNhieu` thôi dùng cho Giấy, Vật tư khác (vẫn dùng ở Hàng thương mại) |
| `pages/KhoTonKhoPage.tsx:1452` "9 thùng và 11 kg lẻ" | `ty_le` của lô | `ty_le` máy chủ trả (danh mục trước, lô sau) |
| `KhoYeuCauPage.tsx`, `KhoDeNghiPage.tsx`, `MaterialCombobox.tsx`, `SupplierItemsTab.tsx` | nhân `he_so_ve_goc` máy chủ trả | không đổi code; thùng tự xuất hiện trong `ds` |

## 5. Dữ liệu

### Schema

Thêm cột `ty_le_them JSON NULL` vào `giay_nguyen` và `vat_tu_in_an`: `{mã đơn vị: tỷ lệ}`, ví dụ `{"thung": 50, "hop": 10}`. Khoá phải nằm trong `don_vi_them`; đơn vị trong `don_vi_them` mà vắng khoá là dòng chưa có tỷ lệ. `don_vi_them` giữ vai danh sách và thứ tự dòng.

Vì sao không bảng con:

- `don_vi_them` có hơn 40 chỗ đọc ở máy chủ và giao diện, cộng 15 chỗ gọi `don_vi_khai`. Cột cạnh nó để những chỗ đó y nguyên; chỉ engine quy đổi và màn danh mục đọc tỷ lệ.
- Bảng con phải đa hình `(hang_loai, hang_id)` không khoá ngoại được, và nhật ký danh mục phải viết hàm chụp riêng; cột JSON được `nhat_ky_danh_muc.anh_chup` tự chụp.
- Đã có tiền lệ cùng dạng: `vat_tu_in_an.gia_ban_theo_dvt` (`{mã: giá}`) của Hàng thương mại, kiểm ở `_kiem_gia_ban_theo_dvt`.
- Danh sách ngắn, chỉ đọc cùng bản ghi (lý do 10/10 không đẻ bảng vẫn đúng).

Cột chết `vat_tu_in_an.don_vi_dong_goi`, `he_so_dong_goi` không dùng lại: chỉ chở được một đơn vị.

### Migration `0528_ty_le_don_vi_chuyen_doi`

Số kế tiếp sau `0527` (HEAD) và `0508` (working tree, chưa commit của phiên khác). Lúc làm phải grep lại `MIGRATIONS.append` vì phiên song song có thể đã lấy 0528.

1. Đọc `_existing_columns` của hai bảng TRƯỚC lệnh ghi đầu tiên; thiếu thì `ALTER TABLE ... ADD COLUMN ty_le_them JSON`.
2. Backfill bằng `text()` nêu đích danh cột, không ORM: với mỗi `vat_tu_in_an` không phải thành phẩm, không phải hàng thương mại, có `don_vi_them`: mỗi đơn vị `u`
   - bỏ qua nếu còn lô `stock_lots` của mã đó có `lower(don_vi_goc) = u` và `sl_con_lai > 0` (nhóm cũ đang có tồn, luật 14);
   - lấy `quy_doi` của dòng `purchase_request_lines` mới nhất (`id` lớn nhất) có `hang_loai = 'vat_tu'`, đúng `hang_id`, `lower(unit) = u`, `quy_doi > 0`; có thì ghi vào `ty_le_them`.
3. Giấy không backfill: `don_vi_them` của giấy là đơn vị bắt buộc còn lại (tờ hoặc kg), không bao giờ có tỷ lệ.
4. Ghi log số mã được điền, số đơn vị bỏ qua vì còn lô, để kiểm trên staging.
5. Chạy được lại (đã có cột thì chỉ backfill dòng `ty_le_them IS NULL`).

`docs/DB_SCHEMA.md`: thêm `ty_le_them` vào hai mục bảng, câu ở `don_vi_them` nói đơn vị có tỷ lệ không còn là nhóm riêng, sửa ghi chú cũ ở `don_vi_quy_doi` ("chỗ đó là `material.don_vi_phu`") trỏ sang `ty_le_them`. Sửa luôn docstring đầu `models/don_vi_do.py` nói cùng ý.

## 6. Máy chủ

- `VatLieuKhoService._kiem_don_vi_them` kiểm thêm `ty_le_them`: khoá về mã, khoá phải có trong `don_vi_them`, số > 0, làm tròn 6 chữ số; luật 2 (cùng nhóm) giữ nguyên câu; luật 14 (điền tỷ lệ cho nhóm còn tồn). Giấy: gửi `ty_le_them` khác rỗng ⇒ 422 cho tới khi chủ dự án chốt mục 11.
- Schema vào/ra `VatTuIn`, `VatTuRow`, `GiayRow` thêm `ty_le_them: dict[str, float] | None`.
- Endpoint mới `POST /api/vat-lieu-kho/mat-hang/{hang_loai}/{hang_id}/don-vi-chuyen-doi`, thân `{don_vi, ty_le}`. Gác `require_permission(MODULE_BY_KIND[hang_loai], "update")`, chỉ `vat_tu` (và `giay` khi mục 11 mở). Đi qua `_kiem_don_vi_them` y như sửa danh mục, ghi nhật ký bằng `nk.ghi_sua`, commit riêng. Trả `DonViCuaMatHangOut` mới để ô ĐVT nạp lại danh sách. Đơn vị đã có trong bảng mà chưa có tỷ lệ thì điền tỷ lệ; đã có tỷ lệ thì 409 "thùng đã có tỷ lệ 50, sửa ở danh mục".
- `don_vi_do_service`: lưu cặp chung mới mà nối hai đơn vị cùng nằm trong bảng của một mặt hàng ⇒ 422 kể tên mặt hàng (mục 3).
- Nhật ký: `nhat_ky_danh_muc.py` thêm nhãn `"ty_le_them": "Tỷ lệ đơn vị chuyển đổi"` và định dạng dict thành từng dòng "1 thùng = 50 cuộn". Endpoint dùng hành động nhật ký danh mục đã có; nếu phải đẻ mã hành động mới thì khai ở `audit_registry.py`.
- Quyền tiền: tỷ lệ không phải tiền, không gác `view_cost`. Đơn giá theo đơn vị trên đơn mua vẫn theo luật đang có.
- Real-time: không cần. Danh mục đổi chỉ cần màn đang mở nạp lại `ds` khi người đó tự thêm.

## 7. Giao diện

**Danh mục Vật tư khác (ảnh 1).** Ô "Đơn vị thêm" dạng chip bỏ. Thẻ "Đơn vị chuyển đổi" dưới thẻ Thông số, lưới bốn cột: Đơn vị, "Bằng bao nhiêu <ĐVT chính>", Mô tả, xoá. Luôn có một dòng trống cuối, gõ vào là thành dòng, dòng trống mới hiện ra. Ô Đơn vị gõ tìm trong danh mục Đơn vị, chỉ hiện đơn vị khác nhóm với ĐVT chính và chưa khai. Tab và Enter sang ô kế, Enter ở ô tỷ lệ xuống dòng trống, Shift Tab lùi. Mô tả tự sinh, chỉ đọc. Xoá hết chữ ở ô Đơn vị hoặc bấm thùng rác là bỏ dòng. Ô tỷ lệ dùng `OGoDinhDang` (bộ gõ Việt). Dòng chưa có tỷ lệ: ô tỷ lệ trống viền vàng, mô tả "Chưa có tỷ lệ, đơn mua gõ trên dòng". Lưu cùng nút Lưu thay đổi của ngăn. Không chip thùng, hộp cạnh ô ĐVT chính.

**Danh mục Giấy (ảnh 1b).** Cùng thẻ, dòng tờ (hoặc kg) khoá có biểu tượng khoá, tỷ lệ "theo khổ". Dòng trống cuối chỉ hiện khi mục 11 chốt cho thêm.

**Đơn mua (ảnh 2a, 2b, 2c, 3a, 3b).** Ô ĐVT thành `Select` của app, `searchable`, mỗi lựa chọn có dòng phụ "1 thùng = 50 cuộn". Chân danh sách là khối thêm tại chỗ (luật 5), chỉ hiện khi chữ gõ không khớp đơn vị nào của mặt hàng. `Select` hiện có `hanhDong` một nút; cần thêm khe chân `chan?: (query, dong) => ReactNode` nhận phím, hoặc một ô riêng `ODvtDongMua` bọc `Select`. Chọn đơn vị có tỷ lệ: chip "1 thùng = 50 cuộn" có bút sửa dưới ô; bấm ra ô số; khác danh mục thì chip vàng. Dòng "Cộng theo đơn vị kho" ở cuối bảng (spec 12/12 đã có số, lần này hiện ở bảng).

**Phiếu nhập (ảnh 4).** Ô "Số cuộn thực nhận" điền sẵn từ tỷ lệ dòng đơn, không có thì tỷ lệ danh mục; vẫn bắt buộc gõ khi cả hai trống.

**Tồn kho.** Ô đổi đơn vị xem có thùng khi danh mục có tỷ lệ.

**Yêu cầu kho, phiếu xuất.** Ô ĐVT có thùng khi danh mục có tỷ lệ; số quy về cuộn hiện dưới ô như các đơn vị cùng nhóm hôm nay.

## 8. Các màn đụng tới

| Màn | Đổi |
|---|---|
| Cấu hình danh mục > Vật tư khác | thẻ Đơn vị chuyển đổi thay ô Đơn vị thêm |
| Cấu hình danh mục > Giấy | thẻ Đơn vị chuyển đổi chỉ đọc |
| Cấu hình danh mục > Đơn vị và quy đổi | chặn cặp chung trùng bảng mặt hàng (chỉ câu lỗi) |
| Mua hàng > Lập đơn, sửa đơn, lập từ yêu cầu (`PurchaseFormDrawer`) | ô ĐVT, thêm tại chỗ, chip tỷ lệ |
| Mua hàng > Yêu cầu mua của bộ phận | ô ĐVT có thùng (danh sách từ máy chủ) |
| Mua hàng > Nhà cung cấp, bảng giá | ô ĐVT có thùng, giá quy về cuộn tự đúng |
| Kho > Yêu cầu nhập xuất, lập phiếu nhập, phiếu xuất | số kho điền sẵn từ tỷ lệ danh mục |
| Kho > Tồn kho | xem theo thùng bằng tỷ lệ danh mục |
| Kế hoạch vật tư | hàng đang mua theo thùng bù nhu cầu cuộn (không đổi giao diện) |
| Cấu hình danh mục > nhập, xuất Excel Vật tư khác | cột ĐVT thêm mang tỷ lệ |

Không đụng: Thành phẩm, Khuôn, Tính giá (chỉ đọc ĐVT chính và đơn giá), Hàng thương mại (cột `ty_le_them` có nhưng màn chưa hiện; Hà Phương muốn thì làm lượt sau).

## 9. Nhập Excel danh mục

`services/catalog_excel_specs.py`, cột "ĐVT thêm" của Giấy và Vật tư khác (dòng 399, 417):

- Đọc: `thùng=50; hộp=10; kiện` (dấu chấm phẩy tách dòng, dấu bằng tách tỷ lệ, số lẻ dấu phẩy "12,5"). Đơn vị không có tỷ lệ là dòng chưa có tỷ lệ. Vẫn nhận ô cũ chỉ có tên cách nhau dấu phẩy, để file xuất trước 15/12 nạp lại được.
- `doc` trả danh sách `{ma, ty_le}`; hook `truoc_khi_ghi` của spec tách ra `don_vi_them` và `ty_le_them`, rồi `_kiem_don_vi_them` kiểm như form. Lỗi cùng nhóm báo đúng ô.
- Xuất: `thùng=50; hộp=10` theo nhãn đơn vị (luật `_ghi_dvt_them`).
- Giấy: cột giữ như cũ (chỉ tên) cho tới khi mục 11 chốt.
- Đi qua cùng `quy_ve_goc` khi file nhập tồn đầu kỳ theo đơn vị thêm (nếu luồng nhập tồn từ Excel đọc ĐVT dòng).

## 10. Tài liệu PDF

Cuốn Cấu hình ở cả hai repo; ba cuốn còn lại không tả Mua hàng, Kho.

| Repo | File | Chỗ |
|---|---|---|
| SVN | `docs/huong-dan-cau-hinh/cau-hinh-he-thong.tex` | mục `danh-muc-vat-tu` (dòng ~1030, chú thích ảnh `47-vat-tu.png` số 2 "Đơn vị thêm"): viết lại thành thẻ Đơn vị chuyển đổi, bỏ câu "Tỷ lệ chỉ ghi trên đơn mua", "Gõ thêm một đơn vị mới ở đơn mua thì nó tự vào danh sách này"; mục `danh-muc-giay` (ảnh `45-giay.png`) thêm một câu dòng tờ, kg khoá; mục Đơn vị và quy đổi (~923) một câu ranh giới cặp chung và bảng mặt hàng; mục nhập Excel (~870) cú pháp ô ĐVT thêm. Chụp lại `45-giay.png`, `47-vat-tu.png` |
| Hà Phương `D:\jobs\HAPHUONG` | `docs/huong-dan-cau-hinh/cau-hinh-he-thong.tex` | cùng bốn chỗ (cùng số dòng hôm nay, bộ riêng, không chung nguồn tex); chụp lại ảnh trên bản Hà Phương |

Biên dịch XeLaTeX hai lần mỗi cuốn, 0 tham chiếu treo, dọn file phụ. Nhãn `danh-muc-vat-tu`, `danh-muc-giay` không đổi nên liên kết chéo giữ nguyên.

## 11. Điểm chờ chủ dự án

1. Giấy có được thêm đơn vị ngoài tờ và kg (kiện, pallet, 1 kiện = 250 kg) không. 24/10 đã chốt "giấy chỉ có tờ và kg"; spec này để máy chủ giữ luật đó, màn Giấy chỉ hiện dòng khoá, tới khi chủ nói khác.

## 12. Không làm

Không quy lại lô và chứng từ cũ. Không đổi bước duyệt, đợt giao, hoá đơn, công nợ. Không phép chia, không công thức trong tỷ lệ (quy đổi động đã gỡ 14/08). Không giá bán theo đơn vị chuyển đổi (cột Đơn giá bán 1, 2, 3 của MISA). Không đơn vị chuyển đổi cho Thành phẩm, Khuôn.
