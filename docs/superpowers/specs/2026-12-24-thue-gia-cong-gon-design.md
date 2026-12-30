# Thuê gia công một danh sách (thiết kế)

Chủ dự án chọn phương án 1 ngày 24/12/2026. Mockup: `docs/mockups/thue-gia-cong-gon-3-phuong-an.html`.
Thay phần màn hình của `2026-11-13-module-gia-cong-ngoai-design.md`; bảng dữ liệu giữ nguyên, không đổi schema.

## Mục tiêu

Người lo thuê gia công nhìn một danh sách và biết ngay việc nào phải làm gì tiếp. Bỏ sáu tab, bỏ đơn nháp,
bỏ bước Hoàn tất riêng, bỏ luật người giao không được tự nhận.

Không làm: đổi cách tính giá, đổi luồng phiếu chi của kế toán, đổi cách lệnh đánh dấu thuê gia công.

## Phương án đã cân nhắc

1. Một danh sách, mỗi dòng một nút (đã chọn): ít màn nhất, nhìn ra việc kế tiếp.
2. Gom theo nhà gia công: tiện khi ít nhà nhiều việc, khó tìm một lệnh.
3. Bảng gõ thẳng như Excel: nhanh nhất cho người quen, dễ gõ nhầm và chật trên điện thoại.

## Tình trạng của một việc

Dẫn xuất từ chứng từ, không lưu cột mới.

| Tình trạng | Khi nào | Nút |
| --- | --- | --- |
| Chưa đặt | chưa nằm trong đơn đã đặt còn sống (kể cả đang ở đơn nháp cũ) | Đặt nhà |
| Chờ mang đi | đã đặt, chưa có hàng nào ở ngoài và việc chưa xong; trọn gói thì chỉ khi xưởng cấp giấy hoặc vật tư mà chưa giao | Mang đi, hoặc chữ "Chờ Tổ in" khi tổ trước chưa giao |
| Đang ở ngoài | còn hàng ở nhà gia công; trọn gói nhà tự lo giấy vào thẳng đây | Nhận về, kèm Mang đi khi tổ trước vừa giao thêm đợt |
| Chờ trả tiền | việc xong, còn lần nhận có số đạt chưa có phiếu chi | Lập phiếu chi, hoặc chữ "Chờ kế toán" khi không có quyền phiếu chi |
| Xong | việc xong, đã có phiếu chi hoặc không có gì để trả | |

## Thao tác

- **Đặt nhà.** Mỗi việc một đơn riêng, đặt luôn. Hẹn về, đơn giá sửa riêng từng việc. Việc đang ở đơn nháp cũ thì
  gỡ khỏi đơn nháp rồi đặt.
- **Mang đi.** Mỗi việc một phiếu giao và một đề nghị xuất kho (nếu có vật tư).
- **Nhận về.** Mỗi việc một phiếu nhận. Đủ số thì việc tự xong. Thiếu thì phải chọn "Còn về tiếp" hoặc "Không về
  nữa, tính hụt". Chọn vế sau với số 0 là kết thúc việc, không sinh phiếu nhận. Kho chưa xuất đề nghị vật tư không
  chặn nhận về.
- **Coi là đủ.** Một phần: hết hàng ở ngoài, không còn lần giao chờ mang đi, và tổ trước đã xong bước của mình (hoặc
  đã giao đủ số đặt, hoặc không có bước trước). Trọn gói: đạt cộng hỏng từ số đặt trở lên. Hết hàng ở ngoài mà tổ
  trước chưa xong thì hỏi "Còn mang đi tiếp" hay "Xong việc này".
- **Trả tiền.** Dùng luồng phiếu chi gia công có sẵn.
- **Huỷ lần cuối.** Lùi đúng một lần ghi, kèm lý do. Lần nhận làm việc tự xong thì lùi cả hai.
- **Làm nhiều việc một lượt.** Tick các dòng cùng tình trạng; trừ đặt nhà thì phải cùng một nhà. Một lượt là một
  giao dịch: một việc lỗi thì không việc nào được ghi.

## Hai chỗ mockup chưa vẽ

- **Tách bước.** Việc gồm nhiều bước liền nhau, chưa đặt: hộp Đặt nhà có nút "Tách theo bước". Tách xong mỗi bước là
  một dòng, đặt nhà riêng. Muốn gộp lại thì thu hồi phát hành như hiện nay.
- **Vật tư dư.** Hộp Nhận về, khi lần nhận này làm việc xong và kho đã xuất vật tư cho nhà gia công: hiện khối
  "Vật tư trả về kho", để trống là dùng hết. Có số thì sinh đề nghị nhập trả như trước.

## Quyền

Đặt, mang đi: `create`. Sửa giá và hẹn về, tách bước: `update`. Huỷ: `cancel`. Nhận về: `handover`, hoặc người xác nhận
sản lượng của tổ bước sau. Lập phiếu chi: `phieu_chi:create`. Máy chủ gác từng việc.

## Dữ liệu cũ

Đơn cũ nhiều dòng vẫn chạy: mỗi dòng là một việc trên danh sách; huỷ đặt chỉ huỷ dòng, hết dòng thì huỷ đơn. Mã đơn,
mã phiếu giao và phiếu nhận còn hiện ở "Các lần ghi" vì kho và kế toán gọi theo mã đó.

## Bổ sung 24/12/2026: số được nhận không trừ bù hao

Chủ chốt: việc một phần nhận về được tới đúng số đã mang đi. Quy đổi bằng hệ số của từng bước (`he_so_quy_doi`), cùng luật
với trần ghi sản lượng của tổ; trước đây lấy tỷ lệ ra ÷ vào của kế hoạch nên mang 100 tờ chỉ cho nhận 84. Hụt cũng tính trên số
đã mang đi. Riêng điều kiện tự đóng việc khi tổ trước còn làm vẫn so số vào kế hoạch (`giao_ke_hoach`).
