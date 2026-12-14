# Tham khảo cho tab Khoán của Công đoạn (13/12/2026)

Hai trang đã mở thật trên trình duyệt trong app, ảnh chụp nằm cùng thư mục.

## Stripe: Recurring pricing models
Địa chỉ docs.stripe.com/products-prices/pricing-models, ảnh `stripe-mo-hinh-gia.jpg`.

Stripe không bắt người khai viết công thức. Họ cho chọn một mô hình giá có tên (giá phẳng, theo bậc, theo mức dùng, phí cố định cộng phần vượt) rồi mỗi mô hình chỉ hỏi đúng những con số nó cần. Bậc giá tách hai kiểu, tính cả khối theo số lượng hoặc tính luỹ tiến từng bậc, và nói rõ bằng một câu mô tả ngay cạnh tên kiểu.

Học được:
- Chọn kiểu tính trước, ô số hiện theo kiểu đã chọn. Đã dùng ở khối 1 (cách đo và giá gốc).
- Mỗi kiểu có một câu giải thích cùng hàng với tên, không phải đoạn dài. Đã dùng ở đầu mỗi khối.
- "Phí cố định cộng phần vượt" của Stripe chính là luật in 3.000 tờ đầu của sổ T08.

## Odoo 18: Pricelists, mục Price Rules
Địa chỉ odoo.com/documentation/18.0/applications/sales/sales/products_prices/prices/pricing.html, ảnh `odoo-quy-tac-bang-gia.jpg`.

Odoo khai bảng giá là một danh sách quy tắc, mỗi dòng là một quy tắc. Mỗi quy tắc có phạm vi áp dụng (sản phẩm hoặc nhóm), loại giá (giảm phần trăm, công thức, giá cố định), số lượng tối thiểu, và một ô "phụ phí" cộng thêm sau cùng. Thứ tự áp dụng được ghi rõ: giảm, làm tròn, rồi mới cộng phụ phí.

Học được:
- Quy tắc là dòng của bảng, có ô điều kiện rồi ô giá, không phải đoạn văn. Đã dùng ở khối bậc giá và phụ thu.
- Ghi rõ thứ tự ra tiền (giá gốc, rồi bậc, rồi phụ thu, rồi hệ số) để người khai biết cái nào áp trước. Đã dùng ở dải "cách máy ráp" của cả ba phương án.
- Ví dụ có số ngay dưới quy tắc. Đã dùng ở ô "Thử với số liệu mẫu".

## Chọn lọc cho tab Khoán
Cả hai đều tránh ô công thức tự do. Điều khác: sổ T08 cần nhân cả dòng (UV, metaline), cái mà Stripe và Odoo không có, nên khối "hệ số nhân" là phần dự án tự thêm.
