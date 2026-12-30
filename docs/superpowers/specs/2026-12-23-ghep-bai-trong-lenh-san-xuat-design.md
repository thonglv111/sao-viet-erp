# Ghép bài và giao việc trong màn Lệnh sản xuất, bỏ màn Bài ghép

Ngày 23/12/2026. Chủ dự án giao phiên điều phối viết thiết kế rồi giao phiên khác code, điều phối nghiệm thu. Áp cho cả SVN và In Hà Phương.

Mẫu giao diện: [ghep-bai-tren-man-that.html](../../mockups/ghep-bai-tren-man-that.html). Mẫu là chuẩn về bố cục và thao tác, **trừ** những chỗ mục 9 ghi khác. Mẫu dựng bằng dữ liệu giả, công thức trong mẫu không phải chuẩn.

## 1. Vì sao làm

- Hiện nay giao **đơn** cho người phụ trách. Một đơn nhiều sản phẩm, còn ghép bài lại cần ghép lệnh của nhiều đơn, nhiều người. Chủ dự án: "tôi nghĩ là nên giao lsx ấy".
- Ghép bài nằm ở một màn riêng, phải tự gộp từng bước. Chủ dự án muốn bỏ màn đó, ghép ngay trong Lệnh sản xuất với thao tác ít nhất.
- "phần in và trước in của bài ghép là làm ý chang nhau", còn gia công sau in "thường là sẽ khác".
- "phần mềm không đề xuất gì cả, nhưng ở ngoài bản ghi phải hiển thị giấy, số lượng đặt, hạn giao, màu in, khổ in và đơn".

## 2. Mục tiêu

1. Đơn xuống sản xuất thì mỗi dòng hàng tự có một lệnh; người giao chia **lệnh**, không chia đơn.
2. Tick vài lệnh, bấm Ghép là có bài. Máy tự gộp phần trước in và in.
3. Mở bài bằng đúng trang chi tiết lệnh. Người dùng chỉ khai: số con từng lệnh, tách sau bước nào, giấy và khổ in của bài.
4. Bấm Sẵn sàng một lần cho cả bài.
5. Từ đó xuống xưởng, vật tư, kho, hồ sơ, theo dõi chạy đúng số cho từng lệnh.

## 3. Không làm

- Không gợi ý ghép, không cảnh báo khác giấy, khác màu, bài thưa, vượt diện tích.
- Không vẽ công cụ bình bài.
- Không đổi luật đẩy lệnh ở Xếp lịch, không đổi cách tính khoán, lương, KCS.
- Không gỡ bảng `bai_ghep*`, không gỡ engine ghép. Chỉ gỡ màn, ô quyền và những bước bấm tay.
- Không làm khuôn mới ngay trong bài (mục 6.4).

## 4. Các cách đã cân nhắc

- **A. Giữ bảng và engine bài ghép, đưa thao tác vào màn Lệnh, máy tự gộp bước (chọn).** Kho, giữ chỗ, vật tư, phát hành, xưởng, hồ sơ đang đọc `bai_ghep_id`; giữ thì chỉ phải vá chỗ gãy.
- **B. Biến bài thành một lệnh cha có lệnh con.** Một khái niệm thay vì hai, nhưng phải viết lại khoảng 110 tệp backend và chuyển dữ liệu.
- **C. Giữ màn Bài ghép, chỉ thêm nút Ghép ở màn Lệnh.** Rẻ nhất, nhưng vẫn hai màn, trái yêu cầu.

## 5. Giao lệnh

### 5.1 Lệnh tự sinh

- Trong `OrderService._tu_chuyen_sx`, ngay sau khi đơn được ghi `san_xuat_released_at`, tạo một lệnh cho mỗi dòng đơn chưa có lệnh, gọi chung phần dựng lệnh đang nằm trong `LsxService.tao`. Lệnh ở Nháp, `nguoi_phu_trach_id = NULL` (Chưa giao), `created_by` là người thao tác.
- Đơn thương mại không sinh lệnh, như hiện nay.
- Sinh lệnh hỏng thì KHÔNG được làm hỏng phiếu thu hay việc chốt đơn: ghi log, đơn vẫn xuống sản xuất, dòng đó nằm ở chip "Chưa có lệnh" (5.3).
- `LsxService.tao` hiện tự gán người bấm làm người phụ trách đơn, và commit một lần cho mọi dòng. Tách phần dựng một lệnh ra hàm riêng; bỏ hẳn việc tự gán. Mỗi dòng một lần ghi riêng: dòng hỏng thì rollback dòng đó, các dòng khác vẫn có lệnh.
- Chạy lại, hoặc hai phiếu thu cùng lúc, không đẻ trùng: khoá dòng đơn hàng (`SELECT ... FOR UPDATE` trên Postgres) rồi mới kiểm `san_xuat_released_at` và lệnh đã có.
- Kho đã có sẵn hàng vẫn sinh lệnh. Số tồn hiện ở cột "Có sẵn trong kho" của Hàng chờ (5.3); người giao thấy không cần làm thì xoá lệnh.

### 5.2 Người phụ trách gắn vào lệnh

- Thêm vào `lsx`: `giao_luc`, `nguoi_giao_id`, `phu_trach_mo_luc` (lúc người được giao mở lệnh lần đầu, nuôi chấm "chưa mở").
- `Lsx.nguoi_phu_trach_id = NULL` nghĩa là **Chưa giao**. Bỏ mọi chỗ `coalesce(nguoi_phu_trach_id, created_by)` và `nguoi_phu_trach_id or created_by`. Migration điền trước: lệnh cũ đang NULL thì lấy `created_by`; `giao_luc` lấy từ `orders.giao_lam_lenh_at`, thiếu thì `created_at`; `phu_trach_mo_luc` điền luôn để không bật chấm hàng loạt.
- Bốn cột `orders.nguoi_lam_lenh_*`, `giao_lam_lenh_at`, `nguoi_giao_lam_lenh_id` ngừng đọc ghi, giữ cột, ghi chú DEPRECATED trong model và `DB_SCHEMA.md`. Đơn đã giao mà còn dòng chưa có lệnh: khi tạo lệnh cho dòng đó thì người phụ trách lấy từ cột cũ này (chỗ đọc duy nhất còn lại).

### 5.3 Màn Lệnh sản xuất còn hai tab

**Hàng chờ tiếp nhận** (chỉ người có ô `san_xuat:reassign`, khoanh theo chủ đơn như hiện nay): liệt kê **lệnh và bài** chưa đóng băng, gồm chưa giao và đã giao mà còn Nháp hoặc Chờ bổ sung. Chip: Tất cả, Chưa giao, Đã giao, Chưa có lệnh. Tick rồi Ghép hoặc Giao.

- Chip **Chưa có lệnh**: các dòng đơn đã xuống sản xuất mà không có lệnh (đơn cũ trước khi lên bản này, lệnh đã xoá, hoặc tự sinh hỏng). Tick một hay nhiều dòng rồi "Tạo lệnh". Chip chỉ hiện khi có dòng. Chấm đỏ của tab không đếm chip này.
- Tab này có thêm cột **Có sẵn trong kho**: tồn thành phẩm của món đó, cùng nguồn `ton_san` mà ngăn Lệnh dự kiến đang dùng, không có thì để trống. Tick lệnh Nháp thì có nút Xoá (quyền xoá như hiện nay, có hỏi xác nhận).

**Lệnh sản xuất** (người có quyền xem, khoanh theo người phụ trách): lệnh và bài đã giao. Chip trạng thái như hiện nay. Tick rồi Ghép; có ô `reassign` thì có thêm Giao.

Bỏ tab Tạo lệnh và ngăn Lệnh dự kiến (`LsxPreviewDrawer`).

**Cột của cả hai tab**: Lệnh, Sản phẩm, Khách hàng, Đơn, Số lượng đặt kèm đơn vị, Hạn giao, Giấy (tên), Định lượng, Khổ giấy, Màu in, Khổ in, Người phụ trách, Trạng thái, Ngày tạo. Bật tắt bằng nút Cột. Thiếu dữ liệu thì ô để trống. Lọc, tìm, phân trang ở máy chủ.

**Bài trên lưới**: một dòng bài, bấm mũi tên bung các lệnh con ngay dưới, dòng con có nút Rút. Bài hiện một dòng dù lệnh con khác khách; ô nào các lệnh con khác nhau thì ghi "Nhiều" và bung ra để xem. Phân trang tính bài là một đơn vị, lệnh con đi theo bài. Ô tìm và bộ lọc trúng một lệnh con thì hiện cả bài.

### 5.4 Giao

- `POST /api/lsx/giao` nhận `lsx_ids`, `bai_ghep_ids`, `nguoi_nhan_id`. Người nhận lấy từ danh sách `nguoi_lam_lenh_chon_duoc` hiện có. Giao bài là giao mọi lệnh trong bài và chính bài. Giao một lệnh đang trong bài thì báo "Lệnh nằm trong GB…, giao ở bài".
- Lệnh khác đơn, khác khách giao một lần được.
- Giao lại hỏi xác nhận như hiện nay ("N lệnh đang giao cho X sẽ chuyển sang Y").
- Người nhận có toast, chấm, thông báo ngay qua SSE. Nhật ký ghi `giao_lsx`, `giao_lai_lsx` ở lệnh và bài. Nhãn cũ giữ cho nhật ký cũ.

### 5.5 Huỷ đơn, xoá lệnh

- Huỷ đơn: lệnh của đơn còn Nháp, Chờ bổ sung, Sẵn sàng thì gỡ theo trong cùng thao tác: rút khỏi bài nếu có, nhả giữ chỗ của riêng lệnh đó, rồi xoá. Bài đang giữ chỗ thì KHÔNG tự nhả vì chỗ giữ chung với đơn khác: lệnh nằm lại, người phụ trách bài nhận thông báo "Đơn … đã huỷ, LSX… còn trong GB…". Lệnh đã phát hành hoặc đã đóng giữ như hiện nay. Lệnh nào không gỡ được (6.7) thì để lại, đơn vẫn huỷ, thông báo trả về nêu mã lệnh và lý do, nhật ký ghi lại.
- Xoá lệnh Nháp như hiện nay; dòng đơn quay về chip Chưa có lệnh.

## 6. Ghép bài

### 6.1 Ghép

- Tick từ hai mục trở lên rồi Ghép. Hai lệnh trở lên không thuộc bài nào: tạo bài mới. Một bài cộng các lệnh lẻ: thêm lệnh vào bài đó. Hai bài: báo "Chọn tối đa một bài".
- Lệnh ghép được: Nháp, Chờ bổ sung, Sẵn sàng. Ghép xong bài và mọi lệnh con về Nháp.
- Không ghép được, báo đúng mã lệnh và lý do: sản phẩm nhiều tờ mỗi cuốn, sách gấp nhiều tay mỗi cuốn (luật có sẵn trong `BaiGhep2Service._validate_them`); lệnh đang giữ chỗ; lệnh thuê gia công trọn gói; hai lệnh phụ thuộc nhau (bìa chờ ruột) nên gộp In sinh vòng; lệnh đã có yêu cầu xuất kho hoặc phiếu xuất còn hiệu lực.
- Khác giấy, khác khổ, khác màu, khác khách, khác đơn, khác hạn: ghép được, không cảnh báo.
- Người phụ trách bài: các lệnh cùng một người (hoặc cùng chưa giao) thì lấy theo. Khác nhau thì hộp Ghép hỏi một ô "Người phụ trách bài", chọn trong những người đang phụ trách các lệnh đó, người có ô `reassign` chọn được cả danh sách người nhận. Sau khi ghép, **bài và mọi lệnh con luôn cùng một người phụ trách**.
- Giấy và khổ in của bài: mọi lệnh cùng một giấy thì điền giấy đó, cùng một khổ in thì điền khổ đó, khác nhau thì để trống cho người chọn. (Hiện `_goi_y_giay_kho` lấy khổ của lệnh đầu tiên, sửa.)
- `so_con_tren_to` lúc tạo và lúc thêm là 0, giao diện hiện ô trống. Không điền từ `lsx.so_con`.

### 6.2 Máy tự gộp bước

Một hàm đồng bộ duy nhất trong service (đề xuất tên `dong_bo_buoc_chung(bg)`), chạy sau: tạo, thêm, rút, đổi "Tách sau", đổi routing của lệnh con. Chạy lại nhiều lần cho cùng kết quả.

1. **Hai bước khớp nhau** khi cùng `cong_doan_id` (khác rỗng), cùng đơn vị vào và ra; bước In thêm điều kiện cùng kiểu in (`quy_cach_in`), như `gop` đang đòi.
2. **Trước In** (bước đứng trước bước In đầu tiên): công đoạn nào mọi lệnh đều có và khớp thì gộp. Công đoạn không phải lệnh nào cũng có thì để riêng. Bước nào gộp vào sinh vòng (`kiem_gop` báo) thì bỏ qua, để riêng. Khâu chuẩn bị giấy giữ cơ chế `_dung_khau_chuan_bi_bai`.
3. **In**: luôn gộp nếu khớp. Lệnh in nhiều lượt liền nhau thì các lượt khớp ở mọi lệnh đều gộp, và "In" trong ô Tách sau là lượt cuối cùng trong số đó.
4. **Sau In**: đi lần lượt từng bước, còn khớp ở mọi lệnh thì còn nằm trong **đoạn chung có thể**; gặp chỗ lệch đầu tiên là dừng.
5. **Bước cuối cùng của mỗi lệnh không bao giờ gộp**, để số thành phẩm, nhập kho và giao hàng luôn theo đúng lệnh, đúng đơn. Riêng bước In thì vẫn gộp; lệnh kết thúc ngay ở In thì bài không Sẵn sàng được, danh sách thiếu ghi "LSX… chưa có công đoạn sau In để tách hàng" (ghép bài thì luôn phải cắt rời).
6. **Tách sau bước**: ô chọn gồm bước In và các bước trong đoạn chung có thể. Mặc định In. Lưu ở `bai_ghep.tach_sau_cong_doan_id` (NULL là In). Các bước sau In tới đúng bước đã chọn thì gộp, còn lại riêng. Routing đổi làm bước đã chọn rơi khỏi đoạn chung thì tự lùi về In và ghi nhật ký.
7. Lệnh không có bước In, hoặc bước In không khớp: bài vẫn tồn tại, danh sách thiếu ghi "Bước In của các lệnh khác nhau" kèm khác ở đâu (công đoạn, kiểu in, đơn vị), không Sẵn sàng được.
8. Bước chung đã có mà vẫn cùng các bước con thì giữ nguyên dòng cũ, để không mất bộ phận, vật tư, khuôn, ghi chú người đã khai. So theo tập bước con, không theo tên.
9. Hàm này chỉ chạy trong thao tác ghi, không bao giờ trong GET. Nó cũng chạy đầu tiên khi bấm Sẵn sàng và khi Mở lại, để bài cũ tự về đúng luật.

Bỏ các nút Gộp, Tách từng bước và API tương ứng.

**Bước chung không cần máy.** Từ 07/11/2026 lệnh chỉ chọn bộ phận nhận. Bước chung theo cùng luật: thiếu khi không có bộ phận (trừ thuê ngoài), không đòi máy. Bộ phận điền sẵn: các lệnh con cùng bộ phận thì lấy bộ phận đó, khác nhau thì để trống. `may_id` vẫn điền sẵn như hiện nay, chỉ là gợi ý. Bản cài bật `san_xuat_tai_xuong` (Hà Phương) theo đúng luật thiếu bộ phận mà lệnh thường đang theo ở bản đó.

### 6.3 Vật tư của bước chung

- Khi bước mới gộp, chép vật tư (không phải giấy) của các bước con vào bước chung, gộp theo mã vật tư. Mọi dòng nguồn là định mức thì dòng chung là `dinh_muc`, máy tính lại theo công thức với quy cách và số tờ của bài. Có dòng gõ tay thì dòng chung là `thu_cong`, số là tổng các dòng.
- Thêm lệnh vào bài: chỉ thêm mã vật tư chưa có. Không đè số người đã sửa.
- Tách bước hoặc rút lệnh: vật tư riêng của lệnh hiện lại vì chưa bao giờ bị xoá.
- Giấy của bài là một dòng theo `bai_ghep.giay_id`, như hiện nay.

### 6.4 Khuôn của bước chung

- Bước chung cần khuôn (Bế chung) có danh sách khuôn riêng. Thêm bảng `bai_ghep_cong_doan_khuon` cùng dạng `lsx_cong_doan_khuon`, và thuộc tính `khuon_ids`, `dat_khuons` trên `BaiGhepCongDoan` để `snapshot._khuon` đọc được mà không rẽ nhánh.
- Chọn trong danh mục khuôn, đúng loại của công đoạn. Danh sách gồm khuôn của mọi khách có lệnh trong bài và khuôn không gắn khách. Khuôn làm mới cho cả bài: khai ở danh mục Khuôn rồi chọn. Mua khuôn từ lệnh không áp cho bước đã làm chung.
- Lệnh con không bị đòi khuôn ở bước đã làm chung. Bước Bế riêng vẫn theo luật cũ.
- Nhận, xuất, trả khuôn ở Việc của tổ và màn xưởng Hà Phương phải chạy được với việc chung.

### 6.5 Số tờ và chia sản lượng

- Số tờ của bài giữ cách tính của `tinh_so_to`: nhu cầu tờ lớn nhất trong các lệnh (gồm hao các bước riêng sau khi tách) cộng hao của bước chung. Bù hao hiện một ô như mẫu: trống là máy tính, gõ số là lấy số đó, gõ 0 là không bù.
- Số dư từng lệnh hiện ở bảng "Các lệnh trong bài", tính bằng `san_luong_du_kien − can` như hiện nay.
- **Chia tại điểm tách** (`snapshot.dung_diem_toa`, `san_luong._toa_san_luong`), ba trường hợp:

| Bước chung cuối ra | Bước riêng đầu nhận | Lệnh nhận | Ghi chú |
| --- | --- | --- | --- |
| tờ | con hoặc thành phẩm | số tờ × số con của lệnh | đang đúng |
| tờ | tờ | nguyên số tờ | đúng, vì mỗi tờ ghép có một phần của lệnh. Bước riêng ĐẦU TIÊN đổi từ tờ sang con, dù đứng sau vài bước, phải dùng số con của lệnh trong bài |
| con hoặc thành phẩm | cùng đơn vị | số ra × số con của lệnh ÷ tổng số con | **đang sai**, hiện mỗi lệnh nhận toàn bộ |

- Trường hợp ba: phần chia là số nguyên và tổng các lệnh đúng bằng số ra của mẻ (phần lẻ dồn theo phần dư lớn nhất). Kế hoạch vào của bước riêng chia cùng tỷ lệ. Nhận biết theo trạm của đơn vị (`tram_cua`), không so mã `cai`. Gói đã phát hành trước bản này giữ hệ số cũ.
- Tỷ lệ chia lưu lúc phát hành vào cột mới `san_xuat_phu_thuoc.he_so_chia` (NULL là gói cũ, tính như trước). KHÔNG nhét vào `ty_le_ghep`, vì `thue_gia_cong/noi_ve.py` đang đọc cột đó là số con trên tờ. Mọi nơi tính phần của lệnh (`he_so_nhanh_toa`, `noi_ve`, kế hoạch vào, trần nhận của bước riêng) đọc chung một hàm.
- Huỷ hoặc sửa một mẻ đã chia thì các phần chia đổi theo và tổng vẫn khớp.

Ví dụ kiểm: A 8 con, B 12 con, C 12 con. Bế chung ra 8.000 thì A nhận 2.000, B 3.000, C 3.000.

### 6.6 Trạng thái

- **Bài và mọi lệnh con luôn cùng trạng thái, chỉ có Nháp hoặc Sẵn sàng** trước khi phát hành. Lệnh trong bài không có Chờ bổ sung: còn thiếu gì thì danh sách thiếu của bài nói. Đổi chỉ ở bài; đổi thẳng ở lệnh con thì máy chủ báo "Lệnh nằm trong GB…, bấm ở bài".
- Lệnh tự đổi trạng thái ở nhiều chỗ, không riêng nút bấm (`tinh_lai_trang_thai` và các đoạn chép lại luật đó khoảng dòng 3031, 3833, 4088, 4451 của `lsx_service.py`, và `khuon_mua.py`). Dồn về một hàm; lệnh thuộc bài thì hàm này không tự đổi lệnh, mà nếu bài đang Sẵn sàng và vừa phát sinh thiếu thì đưa cả bài về Nháp.
- `kiem_thieu` của lệnh thuộc bài tự bỏ các mục bài đã lo và mọi bước đã làm chung, ngay trong hàm, để mọi nơi gọi đều đúng.
- **Sẵn sàng** ở bài: kiểm bài, rồi kiểm từng lệnh con nhưng bỏ những mục mà bài đã lo (giấy, khổ in, con trên tờ, bộ phận và khuôn của bước làm chung). Thiếu ở lệnh con thì danh sách thiếu của bài ghi rõ mã lệnh, bấm vào tới đúng chỗ.
- Danh sách thiếu của bài: ít hơn 2 lệnh, chưa chọn giấy, chưa có khổ in, lệnh chưa nhập số con, bước In khác nhau, bước chung thiếu bộ phận, bước chung thiếu khuôn hoặc chờ khuôn. **Gỡ** các cổng `khac_giay`, `vuot_con_toi_da`, `vuot_dien_tich`, `thieu_buoc_chung_tren_giay`, `buoc_chung_thieu_thanh_vien` (khâu chuẩn bị giấy được phép chỉ gộp một phần lệnh) và cảnh báo mềm `lech_han`.
- **Mở lại để sửa**: cả bài về Nháp. Đang giữ chỗ thì theo luật lệnh thường.
- Sửa lệnh con hoặc bài khi đang Sẵn sàng thì theo đúng luật khoá sửa của lệnh thường.
- **Phát hành** ở Xếp lịch: thêm điều kiện bài trong cụm phải Sẵn sàng.
- **Thu hồi**: bài và lệnh con về Sẵn sàng, không dừng ở `da_lap_ke_hoach`. Sửa `_ve_san_sang` cho lệnh thuộc bài và hạ luôn bài. Migration gỡ kẹt cho bài đang ở `da_lap_ke_hoach` mà không còn gói phát hành hiệu lực và không có dòng `xep_lich_cong_doan`.

### 6.7 Rút lệnh, tan bài

- Rút: lệnh lấy lại phần trước in, in riêng, số con, giấy của chính nó, ở Nháp. Người phụ trách giữ nguyên.
- Còn một lệnh thì bài tự tan, lệnh còn lại cũng trở về như trên. Toast: "Đã rút LSX…. Bài GB… chỉ còn một lệnh nên đã tan."
- Không rút, không tan, và nói rõ vì sao, khi: đang giữ chỗ (báo nhả ở Kế hoạch vật tư); đã phát hành (báo thu hồi ở Xếp lịch); bài đã có yêu cầu xuất kho hoặc phiếu xuất còn hiệu lực (nêu số phiếu); việc thuê ngoài của bài đã nằm trong đơn gia công.
- Bài đã có phiếu mua hàng: vẫn tan được, nhật ký ghi số phiếu mua liên quan.

## 7. Trang chi tiết bài

- Đường mở `ke-hoach-sx` với tham số bài. Dùng chính trang chi tiết lệnh (`LsxDetailView`) và 6 tab của nó như mẫu, không dựng trang thứ hai. Tệp này đã 1.946 dòng: phần riêng của bài tách ra tệp con.
- Tab Thông tin chung có khối "Các lệnh trong bài": Lệnh, Sản phẩm, Khách hàng, Đơn, Số lượng đặt, Hạn giao, Con trên tờ (ô nhập), Dự kiến ra, Dư, Rút. Dưới bảng là ô "Tách sau bước".
- Tab Công đoạn: nhóm "Làm chung" rồi tới từng lệnh. Bước chung sửa tại đây: bộ phận, số giờ kế hoạch, ghi chú, vật tư, khuôn. Bước riêng của lệnh con sửa ngay trong bài bằng đúng hộp bước hiện có.
- Mở lệnh con: bước đã làm chung hiện "Làm chung ở GB…", bấm được để tới bài, chỉ đọc. Bước riêng sửa bình thường.
- Tab Vật tư, Quy cách, Lịch sử: gồm phần của bài và của từng lệnh, ghi rõ của ai.
- Mô hình lưu theo trang chi tiết lệnh hiện có, một nút lưu.
- Điện thoại 375: dùng được hết, không tràn ngang.

**Đổi ngày 28/12/2026** (mẫu `docs/mockups/bai-ghep-mot-man.html`), thay các ý tương ứng ở 6.1, 6.2 và mục 7:

- 6.1: số con vẫn để trống lúc ghép. Ô trống hiện số gợi ý mờ; chỉ điền khi bấm "Điền số con gợi ý". Gợi ý xếp mọi lệnh CHUNG một tờ (mỗi lệnh 1 con rồi thêm dần cho lệnh cần nhiều tờ nhất chừng nào còn vừa). Bỏ `con_goi_y` tính riêng từng lệnh. Không vừa tờ thì chỉ báo ở hình, không chặn Sẵn sàng.
- 6.2 mục 6: `tach_sau_cong_doan_id` NULL nghĩa là máy tự làm chung từ In qua các bước còn khớp, tới hết bước đầu tiên đổi tờ sang con (nhận theo trạm đơn vị). Chọn tách ngay sau In thì lưu id công đoạn In. Bước đã chọn không còn hợp lệ thì về tự động và ghi nhật ký. Bài Sẵn sàng hoặc đang giữ hàng không tự đổi bước.
- Mục 7: bốn tab (Bài in, Vật tư, Tệp đính kèm, Nhật ký). Tab Bài in gồm lưu ý gửi xưởng, bảng "Quy cách từng lệnh", một bảng Công đoạn mỗi lệnh một cột với cột tick "Làm chung" thay ô "Tách sau bước", khối "Tờ in chung". Đầu trang một nút "Còn N ô chưa điền", bỏ chip đơn và khách, bỏ dãy ô số.
- Số trên trang đổi ngay khi gõ nhờ `POST /api/lsx/bai-ghep/{id}/tinh-thu` (tính thử, không ghi gì).

## 8. Phân quyền và gỡ màn Bài ghép

- Xem bài: `san_xuat:read`, trong phạm vi người phụ trách; người có `reassign` thấy thêm hàng chờ trong phạm vi chủ đơn. Ghép, sửa, rút, Sẵn sàng: `san_xuat:update` và phải thấy được **mọi** lệnh liên quan. Ngoài phạm vi trả 404 như lệnh. Cửa xem của lệnh (`_guard_scope`) thêm nhánh: có `reassign`, lệnh chưa phát hành và chủ đơn nằm trong phạm vi thì mở được, không thì người giao không mở nổi lệnh Chưa giao. Mọi API bài đều qua cửa này, kể cả API đọc đang mở cho tất cả.
- `routers/thue_gia_cong.py` đường `/bai-ghep/{id}` đổi sang cửa của lệnh.
- Các màn Kho đề nghị, Kho yêu cầu đang gọi danh sách bài: đổi sang nguồn mới, gọi hỏng thì không kéo mất danh sách lệnh.
- Gỡ khoá `bai_ghep_2`: `seed.py`, `role_service.py`, `doi_tuong_nhan.py` (thay bằng `san_xuat`), ma trận quyền, thanh bên, `AppShell`, cờ `BAI_GHEP_ENABLED`. Migration xoá dòng `role_permissions` và `modules` của khoá này. **Không tự cấp** `san_xuat` cho vai chỉ có `bai_ghep_2`; migration in ra log tên các vai đó để báo chủ dự án.
- Xoá `BaiGhep2Page.tsx` và những tệp chỉ nó dùng. Router đổi sang `/api/lsx/bai-ghep`, gỡ router cũ.
- Địa chỉ cũ `bai-ghep-2` và mọi liên kết (`OMuaCho.tsx`, `LenhSanXuatPage.tsx`, `LenhSxNgan.tsx`, `LsxDetailView.tsx`, `AppShell.tsx`, thông báo cũ) mở bài ở màn Lệnh sản xuất.
- `audit_registry.py` giữ nhãn của nhật ký bài ghép cũ.
- Bài ghép cũ trong dữ liệu mở được ở trang mới. Bài chưa phát hành và không giữ chỗ: migration đưa bài và lệnh con chưa phát hành về Nháp; bước chung đồng bộ lại ở lần ghi đầu tiên (sửa hoặc bấm Sẵn sàng). Bài đang giữ chỗ: migration không đụng; người phụ trách nhả chỗ, bấm Mở lại thì đồng bộ. Đồng bộ có thể bỏ bước chung trái luật mới (đã gộp bước cuối), nhật ký ghi tên bước đã bỏ. Người phụ trách của lệnh con lấy theo bài nếu bài có. Bài đã phát hành không đụng.

## 9. Chỗ làm khác mẫu

1. Không có bước "Cắt tách" trong mọi trường hợp.
2. Ô "Tách sau bước" liệt kê theo luật 6.2, không cố định In, Cán, Bế; bước cuối của lệnh không có trong danh sách.
3. Số tờ theo 6.5, không theo công thức của mẫu.
4. Thêm chip "Chưa có lệnh", ô "Người phụ trách bài" khi các lệnh khác người, và thông báo hàng không ghép được.
5. Bộ phận nhận thay cho mọi chỗ mẫu ghi chọn tổ hay máy.

## 10. Vá các phân hệ khác

| Chỗ | Sửa |
| --- | --- |
| `ke_hoach_vat_tu_service.py` khoảng dòng 605 | Phần đã cấp của lệnh trong bài: giấy quy về bài như cũ; vật tư khác chỉ quy về bài khi lệnh KHÔNG còn nhu cầu riêng món đó và bài CÓ. Cùng luật `stock_voucher_service.py` khoảng dòng 1270 |
| `lenh_sx/ho_so.py` khoảng dòng 385–421 | Bước làm chung: kế hoạch và số làm ra cùng là số của bài, có ghi "cả bài" |
| `san_xuat/xuong.py` khoảng dòng 121 | Lỗi KCS chưa xem tính cả việc chung |
| Theo dõi sản xuất, tiến độ đơn, Hồ sơ, Việc của tổ, màn xưởng Hà Phương | Chỉ kiểm lại với bài tự gộp; hỏng mới sửa |
| `don_hang_san_xuat.py`, `theo_doi_don.py` | Đơn vừa xuống đã có lệnh chưa giao: chữ trạng thái phải đúng là chưa giao, không ghi như đang làm |
| Sơ đồ, hướng dẫn trong app nhắc "Tạo lệnh" hay "Bài ghép" | Sửa chữ |

## 11. Real-time

Đơn xuống, ghép, rút, giao, đổi số con, Sẵn sàng, mở lại đều bắn `lsx_changed` tới `NGHE_LENH` như lệnh thường, và xoá đệm cân đối vật tư trước khi bắn. Hai người cùng mở một bài: người lưu sau trên bản cũ nhận báo tải lại, theo cách trang lệnh đang làm.

## 12. Tài liệu

Cuốn Kế hoạch sản xuất (chương nhận đơn, tạo lệnh, thêm mục ghép bài), Cấu hình (bảng quyền), Kinh doanh và Việc của tổ chỗ nào nhắc. Hà Phương có bộ tài liệu riêng, sửa ở lượt của Hà Phương. `docs/design-giao-don-lam-lenh.md` và dòng "Bài ghép chung" ở `docs/design-san-xuat-mot-nguoi-nhap-ha-phuong.md` thêm ghi chú đã thay.

## 13. Nghiệm thu

Điều phối tự bấm trên bản thử SQLite, bằng chuột và phím thật, SVN rồi Hà Phương:

1. Hai đơn khác khách, đơn một có 2 dòng: thu đủ cọc thì 3 lệnh tự hiện ở Hàng chờ, chưa giao, không cần tải lại trang.
2. Tick 3 lệnh, Ghép, Giao cho một người. Người đó đăng nhập thấy bài, người khác phạm vi Của tôi không thấy.
3. Nhập 8, 12, 12 con, tách sau In, bấm Sẵn sàng một lần; mở lại; Sẵn sàng lại.
4. Giữ chỗ, đẩy ở Xếp lịch, thu hồi, rút một lệnh, đẩy lại.
5. Ghi sản lượng In: mỗi lệnh nhận đúng số. Làm lại với tách sau Bế: 8.000 chia 2.000, 3.000, 3.000.
6. Làm tới bước cuối, nhập kho thành phẩm đúng từng lệnh, từng đơn.
7. Xuất vật tư riêng của một lệnh trong bài: dòng của lệnh đó hết thiếu, dòng của bài không đổi.
8. Ghép lệnh khác giấy, khác người phụ trách, khác kiểu in; ghép sách nhiều tay; huỷ đơn có lệnh trong bài; rút tới khi tan.
9. Bài ghép cũ có sẵn mở được, liên kết cũ tới đúng chỗ.
10. Ảnh 1440, 1024, 375 của lưới, hộp Ghép, trang bài, đối chiếu mẫu.
