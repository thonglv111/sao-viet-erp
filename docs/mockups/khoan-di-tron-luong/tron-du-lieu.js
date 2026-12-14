/* Dữ liệu 9 trường hợp, lấy từ sổ lương T08.2026. Mỗi trường hợp dùng MỘT bộ số cho cả 5 bước. */
const fmt = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
const t = (n) => `${fmt(n)} đ`;
const phan = (tong, w, tongW) => Math.round((tong * w) / tongW);

const CA = {};

/* ---------- a. In máy 2 màu, bài C có UV, ngày vượt chỉ tiêu ---------- */
{
  const tien = 300000 + (7500 - 3000) * 60; // 570.000
  const ngayTong = 2587400, tc = (ngayTong - 1250000) * 0.5; // 668.700
  const tu = [16500000, 14500000];
  CA.a = {
    ten: "In máy 2 màu, bài C có UV, 7.500 tờ",
    mota: "Giá bài theo bậc, tờ rớt khi quá 3.000 tờ, chia hai thợ theo lương ca máy, tăng ca khoán theo ngày.",
    excel: [
      { anh: "a2", nhan: "Bảng giá bài in (D2:J9)" },
      { anh: "a1g", nhom: 3, nhan: "Ngày 10/08, dòng 61 là lệnh 365 EISHIN, dòng 63 là tổng ngày và tăng ca" },
      { anh: "a3", nhan: "Chia kíp theo lương ca máy" },
    ],
    nguon: 'Sheet "2", dòng 61 (lệnh 365, bài C, 7.500 tờ), tổng ngày dòng 63, chia kíp dòng 145 đến 149',
    gioiThieu: "Sổ tính: giá bài C 300.000, cộng (7.500 trừ 3.000) nhân 60 đ tờ rớt, ra 570.000.",
    cauHinh: {
      congDoan: "In máy 2 màu",
      congThuc: "gia_bai + max(0; so_luong - nguong) * to_rot",
      chips: [
        ["Bài in", "gia_bai", "theo bậc đang chọn", "A 150.000, B 225.000, C 300.000, D 450.000"],
        ["Bài in", "to_rot", "theo bậc đang chọn", "A 30, B 30, C 60, D 40"],
        ["Cố định", "nguong", "3.000", "tờ"],
      ],
      khoi: [
        { ten: "Bậc theo bài in", head: ["Bài", "Tên bài", "Giá bài", "Tờ rớt mỗi tờ"], rows: [["A", "1 màu hoặc 2 màu CMYK", "150.000", "30"], ["B", "Pantone", "225.000", "30"], ["C", "CMYK có UV", "300.000", "60"], ["D", "Pantone có UV", "450.000", "40"]] },
        { ten: "Chia kíp theo lương ca máy", head: ["Thợ", "Lương ca máy", "Tỷ lệ"], rows: [["Tuấn", "16.500.000", "53,2%"], ["Huy Tuấn", "14.500.000", "46,8%"]] },
        { ten: "Tăng ca khoán theo ngày", head: ["Chỉ tiêu ngày", "Hệ số"], rows: [["1.250.000", "50% phần vượt"]] },
      ],
    },
    nhap: [{
      tieuDe: "Ghi sản lượng", phuDe: "In máy 2 màu của lệnh 365 EISHIN, ngày 10/08/2026",
      so: "7.500", soNhan: "Số lượng làm được (tờ)",
      ticks: [["Bài in", "C", "300.000 đ, tờ rớt 60"]],
      nguoi: [["Tuấn", 1], ["Huy Tuấn", 1]],
      ra: [["Giá bài C", "300.000 đ"], ["Tờ rớt: (7.500 trừ 3.000) nhân 60", "270.000 đ"]],
      tien: tien, chia: [["Tuấn", phan(tien, tu[0], 31000000)], ["Huy Tuấn", phan(tien, tu[1], 31000000)]],
    }],
    so: {
      cot: ["Lệnh sản xuất", "Khách hàng", "Công đoạn", "Tuỳ chọn", "Số lượng", "Tiền", "Người tham gia"],
      ngay: [{ nhan: "10/08/2026", tong: 2587400 }],
      rows: [
        ["8", "YOUNGPOONG", "In máy 2 màu", "Bài A", "800", 150000, "Tuấn, Huy Tuấn"],
        ["12", "YOUNGPOONG", "In máy 2 màu", "Bài A", "860", 150000, "Tuấn, Huy Tuấn"],
        ["10", "YOUNGPOONG", "In máy 2 màu", "Bài A", "700", 150000, "Tuấn, Huy Tuấn"],
        ["55A", "Á CHÂU", "In máy 2 màu", "Bài C", "3.540", 332400, "Tuấn, Huy Tuấn"],
        ["55B", "Á CHÂU", "In máy 2 màu", "Bài C, thay 1 lẽm", "1.200", 100000, "Tuấn, Huy Tuấn"],
        ["55C", "Á CHÂU", "In máy 2 màu", "Bài C, thay 1 lẽm", "1.050", 100000, "Tuấn, Huy Tuấn"],
        ["53", "Á CHÂU", "In máy 2 màu", "Bài C", "5.750", 465000, "Tuấn, Huy Tuấn"],
        ["365", "EISHIN", "In máy 2 màu", "Bài C", "7.500", 570000, "Tuấn, Huy Tuấn", true],
        ["365", "EISHIN", "In máy 2 màu", "Bài C", "7.500", 570000, "Tuấn, Huy Tuấn"],
      ],
      chanTong: ["Tăng ca khoán cuối ngày: (2.587.400 trừ 1.250.000) nhân 50%", tc],
      tongNgay: ngayTong,
    },
    luong: {
      ten: "Phạm Huy Tuấn", chuc: "Thợ in máy 2 màu", ngayCong: "11", ghi: "Dòng lệnh 365 ngày 10/08 góp 266.613 đ vào phần khoán của Huy Tuấn. Chia theo lương ca máy 14.500.000 trên 31.000.000.",
      rows: [
        ["Tiền khoán chia theo lương ca máy", 6274145, "46,8% của 13.413.690 tổng kíp Tuấn và Huy Tuấn"],
        ["Bù lỗ theo công", 6134615, "14.500.000 chia 26 nhân 11 công"],
        ["Lấy số cao hơn", 6274145, "tiền khoán lớn hơn bù lỗ nên lấy tiền khoán"],
        ["Tăng ca khoán", 598569, "46,8% của 1.279.700 tăng ca các ngày vượt chỉ tiêu"],
      ],
      tong: ["Phần khoán trên phiếu", 6872714],
    },
    lech: "Sổ ghi cột Thực nhận của Huy Tuấn bằng bù lỗ 6.134.615; phần mềm theo thiết kế lấy số cao hơn giữa khoán và bù lỗ.",
  };
}

/* ---------- b. Bế khuôn mới có chọc lỗ, thêm dòng trùng khuôn ---------- */
{
  const t1 = 80000 + 15750 * 60; // 1.025.000
  const t2 = 1530 * 70; // 107.100
  CA.b = {
    ten: "Bế khuôn mới có chọc lỗ, thêm dòng trùng khuôn, kíp 60/40",
    mota: "Lên khuôn mới 80.000, chọc 1 đến 6 lỗ cộng 20 đ mỗi tờ, dòng trùng khuôn không tính lên khuôn.",
    excel: [{ anh: "b1", nhan: "Dòng 100 trùng khuôn (BCTC, ký x), dòng 104 khuôn mới chọc lỗ (KDCM), phần chia kíp ở dòng 117 và 118" }],
    nguon: 'Sheet "Bế- Kiệt+Tâm", dòng 100 và 104, tổng dòng 113, chia kíp dòng 117 đến 118 (sổ chia 60 và 40)',
    cauHinh: {
      congDoan: "Bế",
      congThuc: "len_khuon + (to_rot + cong_lo) * so_luong",
      chips: [
        ["Loại khuôn", "len_khuon", "theo mã loại", "KDCM khuôn đứt cấn mới 80.000, BCTC bế carton cũ 50.000"],
        ["Loại khuôn", "to_rot", "theo mã loại", "KDCM 40, BCTC 70"],
        ["Chọc lỗ", "cong_lo", "0 hoặc 20 hoặc 50", "1 đến 6 lỗ cộng 20, từ 7 lỗ cộng 50"],
        ["Trùng khuôn", "len_khuon", "bằng 0 khi tick", "khuôn đã lên ở lệnh trước"],
      ],
      khoi: [
        { ten: "Chia kíp theo tỷ lệ khai", head: ["Thợ", "Tỷ lệ"], rows: [["Kiệt", "60%"], ["Tâm", "40%"]] },
        { ten: "Bù lỗ theo công", head: ["Thợ", "Mức tháng", "Chia ngày chuẩn"], rows: [["Kiệt", "12.000.000", "26"], ["Tâm", "9.000.000", "26"]] },
      ],
    },
    nhap: [
      { tieuDe: "Ghi sản lượng", phuDe: "Bế của lệnh 324 C.P, ngày 28/08/2026", so: "15.750", soNhan: "Số lượng làm được (tờ)",
        ticks: [["Loại khuôn", "KDCM khuôn đứt cấn mới", "80.000 đ"], ["Chọc lỗ", "1 đến 6 lỗ", "cộng 20 đ"]],
        nguoi: [["Kiệt", 1], ["Tâm", 1]], ra: [["Lên khuôn", "80.000 đ"], ["15.750 tờ nhân (40 cộng 20)", "945.000 đ"]],
        tien: t1, chia: [["Kiệt", Math.round(t1 * 0.6)], ["Tâm", Math.round(t1 * 0.4)]] },
      { tieuDe: "Ghi sản lượng", phuDe: "Bế của lệnh 301 PINACO, ngày 27/08/2026", so: "1.530", soNhan: "Số lượng làm được (tờ)",
        ticks: [["Loại khuôn", "BCTC bế carton cũ", "50.000 đ"], ["Trùng khuôn", "đã lên khuôn", "không tính lên khuôn"]],
        nguoi: [["Kiệt", 1], ["Tâm", 1]], ra: [["Lên khuôn", "0 đ (trùng khuôn)"], ["1.530 tờ nhân 70", "107.100 đ"]],
        tien: t2, chia: [["Kiệt", Math.round(t2 * 0.6)], ["Tâm", Math.round(t2 * 0.4)]] },
    ],
    so: {
      cot: ["Lệnh sản xuất", "Khách hàng", "Công đoạn", "Tuỳ chọn", "Số lượng", "Tiền", "Người tham gia"],
      ngay: [{ nhan: "27/08/2026" }],
      rows: [["301", "PINACO", "Bế", "BCTC, trùng khuôn", "1.530", t2, "Kiệt, Tâm", true]],
      ngay2: [{ nhan: "28/08/2026" }],
      rows2: [["324", "C.P", "Bế", "KDCM, khuôn đứt cấn mới", "15.750", t1, "Kiệt, Tâm", true, null, null, ["3 số lỗ chọc"]]],
    },
    luong: {
      ten: "Nguyễn Tuấn Kiệt", chuc: "Thợ bế", ngayCong: "23", ghi: "Hai dòng ví dụ góp 679.260 đ vào phần khoán 19.682.760 của Kiệt (60% của 32.804.600 tổng sản lượng kíp).",
      rows: [
        ["Tiền khoán chia theo tỷ lệ 60%", 19682760, "60% của 32.804.600"],
        ["Bù lỗ theo công", 10615385, "12.000.000 chia 26 nhân 23 công"],
        ["Lấy số cao hơn", 19682760, "tiền khoán lớn hơn bù lỗ"],
      ],
      tong: ["Phần khoán trên phiếu", 19682760],
    },
    lech: "Sổ có kíp bế 65/35 (Hồng Châu, Linh, Nhất, Long) nhưng các dòng đó chưa nhập đơn giá nên không có số tiền để dùng; ví dụ lấy kíp Kiệt và Tâm chia 60/40.",
  };
}

/* ---------- c. Bế của Hòa, bù lỗ cố định ---------- */
{
  const tien = 60000 + 100 * 905; // 150.500
  CA.c = {
    ten: "Bế của Hòa, bù lỗ cố định 12 triệu, 20,5 công",
    mota: "Một thợ làm một mình; cuối tháng lấy số cao hơn giữa tiền khoán và mức bù lỗ cố định.",
    excel: [{ anh: "c1", nhan: "Dòng 80 là lệnh 301, dòng 84 tổng, dòng 85 đến 87 là bù lỗ" }],
    nguon: 'Sheet "Bế- Hòa", dòng 80 (lệnh 301 PINACO), tổng dòng 84, bù lỗ dòng 85 đến 87 (20,5 công)',
    cauHinh: {
      congDoan: "Bế",
      congThuc: "len_khuon + to_rot * so_luong",
      chips: [
        ["Loại khuôn", "len_khuon", "theo mã loại", "BCTC bế carton cũ 60.000"],
        ["Loại khuôn", "to_rot", "theo mã loại", "BCTC 100"],
      ],
      khoi: [{ ten: "Bù lỗ cố định của Hòa", head: ["Thợ", "Mức tháng", "Cách tính"], rows: [["Hòa", "12.000.000", "cố định cả tháng, không nhân theo công"]] }],
    },
    nhap: [{ tieuDe: "Ghi sản lượng", phuDe: "Bế của lệnh 301 PINACO, ngày 29/08/2026", so: "905", soNhan: "Số lượng làm được (tờ)",
      ticks: [["Loại khuôn", "BCTC bế carton cũ", "60.000 đ, 100 đ mỗi tờ"]], nguoi: [["Hòa", 1]],
      ra: [["Lên khuôn", "60.000 đ"], ["905 tờ nhân 100", "90.500 đ"]], tien, chia: [["Hòa", tien]] }],
    so: { cot: ["Lệnh sản xuất", "Khách hàng", "Công đoạn", "Tuỳ chọn", "Số lượng", "Tiền", "Người tham gia"],
      ngay: [{ nhan: "29/08/2026", tong: 150500 + 65300 + 441200 + 382700 }],
      rows: [["301", "PINACO", "Bế", "BCTC", "905", tien, "Hòa", true], ["71", "JUSHIN", "Bế", "BCTC", "53", 65300, "Hòa"], ["264", "JUSHIN", "Bế", "KN21M khuôn mới", "6.020", 441200, "Hòa"], ["276", "HOÀNG LONG", "Bế", "BCT5LM", "2.018", 382700, "Hòa"]] },
    luong: { ten: "Hòa", chuc: "Thợ bế", ngayCong: "20,5", ghi: "Dòng lệnh 301 góp 150.500 đ vào tổng sản lượng 12.402.000 của Hòa.",
      rows: [["Tiền khoán cả tháng", 12402000, "tổng các dòng bế của Hòa"], ["Bù lỗ cố định", 12000000, "không nhân theo 20,5 công"], ["Lấy số cao hơn", 12402000, "tiền khoán lớn hơn nên lấy tiền khoán"]],
      tong: ["Phần khoán trên phiếu", 12402000] },
    lech: "Sổ lấy 12.402.000 vì tiền khoán vượt 12 triệu; nếu tiền khoán thấp hơn thì lấy đúng 12.000.000 dù chỉ đi 20,5 công.",
  };
}

/* ---------- d. Lô thùng 4 mảnh Đại Thắng Lợi ---------- */
{
  const tienGia = 60000 + 300 * 1110; // 393.000
  const tienMd = 60000 + 150 * 1110; // 226.500
  CA.d = {
    ten: "Lô thùng 4 mảnh Đại Thắng Lợi, giá gấp đôi 300 đ mỗi nhịp",
    mota: "Cùng một loại khuôn nhưng giá nhịp bế đổi theo khách, chọn khách trong danh mục, không dò tên.",
    excel: [{ anh: "d2", nhan: "Ghi chú trong sổ tổ Hồng Châu (ô N8)" }, { anh: "d1", nhom: 2, nhan: "Dòng 31 của sổ Cường: bế carton 5 lớp, giá 150 đ mỗi nhịp (số làm mẫu)" }],
    nguon: 'Sheet "Bế-Hồng Châu" ô N8 (ghi chú giá gấp đôi) và "Bế- Cường" dòng 31. Sổ T08 chưa có dòng Đại Thắng Lợi nên số tiền ở các bước sau là ví dụ trên cùng 1.110 tờ',
    cauHinh: {
      congDoan: "Bế",
      congThuc: "len_khuon + gia_nhip * so_luong",
      chips: [
        ["Loại khuôn", "len_khuon", "theo mã loại", "BCT5LC bế carton cũ 5 lớp 60.000"],
        ["Giá theo khách", "gia_nhip", "theo khách của lệnh", "mặc định 150, Đại Thắng Lợi 300"],
      ],
      khoi: [{ ten: "Giá nhịp theo khách (chọn khách trong danh mục)", head: ["Khách", "Giá mỗi nhịp"], rows: [["Mặc định, mọi khách khác", "150"], ["Đại Thắng Lợi", "300"]] }],
    },
    nhap: [{ tieuDe: "Ghi sản lượng", phuDe: "Bế lô thùng 4 mảnh, khách Đại Thắng Lợi, 2 người bế", so: "1.110", soNhan: "Số lượng làm được (tờ)",
      ticks: [["Loại khuôn", "BCT5LC bế carton cũ 5 lớp", "60.000 đ"], ["Giá theo khách", "Đại Thắng Lợi", "300 đ mỗi nhịp"]],
      nguoi: [["Cường", 1], ["Người bế thứ hai", 1]], ra: [["Lên khuôn", "60.000 đ"], ["1.110 tờ nhân 300", "333.000 đ"]],
      tien: tienGia, chia: [["Cường", tienGia / 2], ["Người bế thứ hai", tienGia / 2]] }],
    so: { cot: ["Lệnh sản xuất", "Khách hàng", "Công đoạn", "Tuỳ chọn", "Số lượng", "Tiền", "Người tham gia"],
      ngay: [{ nhan: "11/08/2026" }],
      rows: [["411", "CENTER", "Bế", "BCT5LC, giá 150", "1.110", tienMd, "Cường"], ["Ví dụ", "ĐẠI THẮNG LỢI", "Bế", "BCT5LC, giá 300", "1.110", tienGia, "Cường, người bế thứ hai", true]] },
    luong: { ten: "Cường", chuc: "Thợ bế", ngayCong: "", ghi: "Chỉ hai dòng ví dụ, không phải cả tháng: dòng CENTER 226.500 đ và nửa dòng Đại Thắng Lợi 196.500 đ.",
      rows: [["Dòng CENTER giá 150", 226500, "60.000 cộng 150 nhân 1.110"], ["Nửa dòng Đại Thắng Lợi giá 300", 196500, "393.000 chia 2 người"]],
      tong: ["Phần khoán từ hai dòng ví dụ", 423000] },
    lech: "Sổ T08 chỉ có ghi chú về hàng Đại Thắng Lợi, không có dòng nào; số tiền ở các bước sau là ví dụ tính đúng công thức của sổ. Tên người bế thứ hai không có trong sổ.",
  };
}

/* ---------- e. Dán, đơn giá theo mã cộng tiền canh, trưởng máy 5% ---------- */
CA.e = {
  ten: "Dán theo mã, cộng tiền canh máy chia số lần chạy, trưởng máy 5%",
  mota: "Đơn giá theo mã, tiền canh 50.000 chia cho số lần chạy, trưởng máy trích 5% quỹ tổ.",
  excel: [{ anh: "e1", nhan: "Dòng 119 ô O119 là 50.000 tiền canh, dòng 201 là lệnh 349 chạy 3 lần" }, { anh: "e2", nhan: "Chia lương tổ Khánh, Thanh, Thắng ở dòng 581 đến 583" }],
  nguon: 'Sheet "DÁN", dòng 201 (lệnh 349 VIỆT ANH, MDT1EB) và dòng 581 đến 583',
  cauHinh: {
    congDoan: "Dán",
    congThuc: "don_gia * so_luong + canh_may / so_lan_chay",
    chips: [["Mã dán", "don_gia", "theo mã đang chọn", "MDT1EB 90 đ"], ["Cố định", "canh_may", "50.000", "đ mỗi lệnh"], ["Nhập khi ghi", "so_lan_chay", "tổ gõ", "số lần chạy máy"]],
    khoi: [{ ten: "Trưởng máy", head: ["Khoản", "Giá trị"], rows: [["Trích cho trưởng máy", "5% quỹ tổ"], ["Phần còn lại", "chia theo giờ công và tăng ca"]] }],
  },
  nhap: [{ tieuDe: "Ghi sản lượng", phuDe: "Dán của lệnh 349 VIỆT ANH, ngày 01/08/2026", so: "1.400", soNhan: "Số lượng làm được (cái)",
    ticks: [["Mã dán", "MDT1EB dán tự động 1 mảnh sóng EB, đóng thùng", "90 đ"], ["Số lần chạy", "3 lần", "canh 50.000 chia 3"]],
    nguoi: [["Khánh", 1], ["Thanh", 1], ["Thắng", 1]], ra: [["1.400 nhân 90", "126.000 đ"], ["Tiền canh: 50.000 chia 3", "16.667 đ"]],
    tien: 126000 + 16667, chia: [["Quỹ tổ ba người", 142667]] }],
  so: { cot: ["Lệnh sản xuất", "Khách hàng", "Công đoạn", "Tuỳ chọn", "Số lượng", "Tiền", "Người tham gia"],
    ngay: [{ nhan: "01/08/2026" }],
    rows: [["349", "VIỆT ANH", "Dán", "MDT1EB, canh chia 3 lần", "1.400", 142667, "Khánh, Thanh, Thắng", true], ["361", "LOCK", "Dán", "GTX", "6.100", 152500, "Khánh, Thanh, Thắng"], ["324", "HƯNG THỊNH", "Dán", "ĐTL, canh 1 lần", "24.474", 417110, "Khánh, Thanh, Thắng"], ["344", "WELLHOME", "Dán", "SPN, chạy 2 lần", "6.881", 309645, "Khánh, Thanh, Thắng"]] },
  luong: { ten: "Lê Duy Khánh", chuc: "Thợ dán, trưởng máy", ngayCong: "26,5 và 3 chủ nhật", ghi: "Dòng lệnh 349 góp 142.667 đ vào quỹ tổ 38.552.932 của Khánh, Thanh, Thắng. Số máy tính cho phần chia theo giờ công là 12.160.739 đ, số trong sổ là 12.168.661 đ; chưa rõ vì sao sổ lệch 7.922 đ.",
    rows: [["Trích trưởng máy 5%", 1927647, "5% của 38.552.932"], ["Chia theo giờ công 255 trên 768 giờ, số máy tính", 12160739, "(38.552.932 trừ 1.927.647) chia 768 nhân 255; sổ ghi 12.168.661, chưa rõ vì sao sổ lệch 7.922 đ"], ["Tiền canh máy bổ sung", 3802, "cộng thêm cuối kỳ"]],
    tong: ["Phần khoán trên phiếu, số máy tính", 14092188] },
  lech: "Trong sổ chỉ có hai dòng có số lần chạy; ở dòng 201 sổ ghi canh chia 3 lần ra 16.667, dòng 203 chia 1 lần ra 50.000.",
};

/* ---------- f. Bồi theo diện tích có tick bồi tay ---------- */
CA.f = {
  ten: "Bồi theo diện tích, tick bồi tay cộng 30 đ mỗi m2",
  mota: "Tiền bằng diện tích tờ nhân đơn giá nhân số lượng; bồi tay đổi đơn giá từ 140 lên 170.",
  excel: [{ anh: "f1", nhan: "Dòng 11, lệnh 349 VIỆT ANH, bồi tay đơn giá 170" }, { anh: "f2g", nhom: 2, nhan: "Chia lương kíp Giang, Quý, Hiền, Tâm" }],
  nguon: 'Sheet "Bồi- Giang", dòng 11 (BCT3LEB, 65 nhân 44 cm, 3.540 tờ) và bảng chia ở dòng 108 đến 121',
  cauHinh: {
    congDoan: "Bồi",
    congThuc: "dien_tich * don_gia * so_luong",
    chips: [["Quy cách", "dien_tich", "dài nhân rộng chia 10.000", "m2 mỗi tờ"], ["Bảng giá Bồi", "don_gia", "140 mới, 170 khi bồi tay", "BCT3LEB"], ["Tick khi ghi", "boi_tay", "cộng 30 đ mỗi m2", "đổi 140 thành 170"]],
    khoi: [{ ten: "Trách nhiệm tổ trưởng", head: ["Khoản", "Giá trị"], rows: [["Tổ trưởng", "5% quỹ tổ"], ["Chia kíp", "theo giờ công, Giang 30%"]] }],
  },
  nhap: [{ tieuDe: "Ghi sản lượng", phuDe: "Bồi của lệnh 349 VIỆT ANH, ngày 01/08/2026", so: "3.540", soNhan: "Số lượng làm được (tờ)",
    ticks: [["Quy cách", "65 nhân 44 cm", "0,286 m2 mỗi tờ"], ["Mã", "BCT3LEB bồi carton 3 lớp EB", "140 đ mỗi m2"], ["Bồi tay", "có", "cộng 30, thành 170"]],
    nguoi: [["Quý", 1], ["Tâm", 1], ["Hiền", 1], ["Giang", 1]], ra: [["0,286 nhân 170 nhân 3.540", "172.115 đ"]],
    tien: 172115, chia: [["Cả kíp bốn người", 172115]] }],
  so: { cot: ["Lệnh sản xuất", "Khách hàng", "Công đoạn", "Tuỳ chọn", "Số lượng", "Tiền", "Người tham gia"],
    ngay: [{ nhan: "01/08/2026" }],
    rows: [["317", "HOÀNG LONG", "Bồi", "BCT3LEB, 0,47 m2", "10.110", 661098, "Quý, Tâm, Hiền, Giang"], ["349", "VIỆT ANH", "Bồi", "BCT3LEB, bồi tay, 0,286 m2", "3.540", 172115, "Quý, Tâm, Hiền, Giang", true]] },
  luong: { ten: "Trịnh Bạch Giang", chuc: "Thợ bồi", ngayCong: "23 và 2 chủ nhật", ghi: "Dòng lệnh 349 góp 172.115 đ vào quỹ bồi 43.963.981 của cả kíp, tỷ lệ chia Giang 30%.",
    rows: [["Giờ công 210 nhân 63.600,70 đ một giờ", 13356147, "quỹ 53.001 đ một giờ nhân 4 chia theo tỷ lệ 30%"], ["Khấu trừ trong sổ", -10494, "cột P của sổ; sổ cắt phần lẻ nên hiển thị 13.345.652, lệch 1 đ"]],
    tong: ["Phần khoán trên phiếu", 13345653] },
  lech: "Sổ ghi diện tích 0,29 hiển thị làm tròn; số tiền 172.115 tính từ 0,286. Sổ hiển thị 13.345.652 vì cắt phần lẻ của 10.494,11; khoản trừ này trong sổ không có tên, tạm gọi là khấu trừ trong sổ.",
};

/* ---------- g. Cắt theo kg và giấy cắt MĐ ghi ngoài lệnh ---------- */
CA.g = {
  ten: "Cắt theo kg, và giấy cắt MĐ ghi ngoài lệnh",
  mota: "Số kg tự tính từ khổ giấy, định lượng và số tờ; việc cắt giấy MĐ không gắn lệnh.",
  excel: [{ anh: "g1", nhan: "Máy cắt cuộn, dòng 6 (lệnh 390, 13.300 tờ)" }, { anh: "g2", nhan: "Giấy cắt MĐ, dòng 25, không có số lệnh" }, { anh: "g3", nhan: "Lương Duy: sản lượng cắt, cắt giấy MĐ, gỡ phôi" }],
  nguon: 'Sheet "Duy-cc" dòng 6 và dòng 317 đến 320; sheet "GIẤY CẮT MĐ" dòng 25 (cắt xả cuộn, người làm DUY)',
  cauHinh: {
    congDoan: "Cắt",
    congThuc: "kg * don_gia_kg",
    chips: [["Quy cách", "kg", "dài nhân rộng nhân định lượng nhân số tờ chia 1.000.000", "tự tính"], ["Bảng giá Cắt", "don_gia_kg", "theo việc", "Cắt xả cuộn 110, Cắt tờ 130"]],
    khoi: [{ ten: "Việc ngoài lệnh", head: ["Khoản", "Giá trị"], rows: [["Khách", "chọn trong danh mục hoặc gõ tên tự do"], ["Công đoạn", "chọn Cắt, giữ đơn giá theo kg"]] }, { ten: "Tỷ lệ hưởng", head: ["Thợ", "Tỷ lệ", "Phần hưởng"], rows: [["Duy", "70%", "sản lượng cắt, gồm giấy cắt MĐ"], ["Duy", "100%", "gỡ phôi và việc khác"]] }],
  },
  nhap: [{ tieuDe: "Ghi sản lượng, việc ngoài lệnh", phuDe: "Cắt xả cuộn cho khách DANH TIÊNG PHÁT, không gắn lệnh", so: "8.740", soNhan: "Số tờ cắt",
    ticks: [["Khổ cắt", "89 nhân 98 cm", "định lượng 28"], ["Việc", "Cắt xả cuộn", "110 đ mỗi kg"], ["Khối lượng tự tính", "2.134,4 kg", ""]],
    nguoi: [["Duy", 1]], ra: [["2.134,4 kg nhân 110", "234.789 đ"]], tien: 234789, chia: [["Duy", 234789]] }],
  so: { cot: ["Lệnh sản xuất", "Khách hàng", "Công đoạn", "Tuỳ chọn", "Số lượng", "Tiền", "Người tham gia"],
    ngay: [{ nhan: "01/08/2026" }],
    rows: [["390", "Á CHÂU", "Cắt", "108 nhân 89, 29 g, 3.707 kg", "13.300", 407808, "Duy"]], ngay2: [{ nhan: "03/08/2026" }], rows2: [["Ngoài lệnh", "DANH TIÊNG PHÁT", "Cắt", "Cắt xả cuộn, 2.134,4 kg", "8.740", 234789, "Duy", true]] },
  luong: { ten: "Trần Trường Duy", chuc: "Thợ cắt", ngayCong: "25", ghi: "Dòng cắt xả cuộn ngoài lệnh góp 234.789 đ vào 4.314.566 đ cắt giấy MĐ của Duy.",
    rows: [["Sản lượng cắt", 17008612, "trên lệnh"], ["Cắt giấy MĐ", 4314566, "ngoài lệnh"], ["Hưởng 70% của hai khoản trên", 14926225, "21.323.178 nhân 70%"], ["Gỡ phôi và việc khác", 165865, "hưởng nguyên"]],
    tong: ["Phần khoán trên phiếu", 15092090] },
  lech: "Sổ không ghi số lệnh ở dòng giấy cắt MĐ; phần mềm cho chọn khách hoặc gõ tên tự do và không dò khách theo tên.",
};

/* ---------- h. Gỡ phôi theo số con ---------- */
CA.h = {
  ten: "Gỡ phôi theo số con mỗi tờ",
  mota: "Đơn giá đổi theo số con: từ 5 con mỗi tờ trở lên 5 đ, từ 1 đến 4 con 10 đ.",
  excel: [{ anh: "h1g", nhom: 2, nhan: "Dòng 19 gỡ hộp từ 5 con mỗi tờ trở lên, dòng 20 gỡ phôi hộp mềm" }],
  nguon: 'Sheet "Bồi- Giang", dòng 19 (lệnh 331 HƯNG THỊNH, 13.560) và dòng 20 (lệnh 325, 7.260)',
  cauHinh: {
    congDoan: "Gỡ phôi",
    congThuc: "so_luong * don_gia_con",
    chips: [["Bảng giá Gỡ phôi", "don_gia_con", "theo số con", "1 đến 4 con 10 đ, từ 5 con 5 đ"]],
    khoi: [{ ten: "Đơn giá theo số con", head: ["Mã", "Số con mỗi tờ", "Đơn giá"], rows: [["GID1", "1 đến 4 con", "10"], ["GID5", "từ 5 con", "5"]] }],
  },
  nhap: [{ tieuDe: "Ghi sản lượng", phuDe: "Gỡ phôi của lệnh 331 HƯNG THỊNH, ngày 05/08/2026", so: "13.560", soNhan: "Số lượng làm được (con)",
    ticks: [["Số con mỗi tờ", "từ 5 con trở lên", "5 đ"]], nguoi: [["Quý", 1], ["Tâm", 1], ["Hiền", 1], ["Giang", 1]],
    ra: [["13.560 nhân 5", "67.800 đ"]], tien: 67800, chia: [["Cả kíp bốn người", 67800]] }],
  so: { cot: ["Lệnh sản xuất", "Khách hàng", "Công đoạn", "Tuỳ chọn", "Số lượng", "Tiền", "Người tham gia"],
    ngay: [{ nhan: "05/08/2026" }],
    rows: [["331", "HƯNG THỊNH", "Gỡ phôi", "từ 5 con mỗi tờ", "13.560", 67800, "Quý, Tâm, Hiền, Giang", true], ["325", "HƯNG THỊNH", "Gỡ phôi", "hộp mềm", "7.260", 36300, "Quý, Tâm, Hiền, Giang"]] },
  luong: { ten: "Trịnh Bạch Giang", chuc: "Thợ bồi, gỡ phôi", ngayCong: "23 và 2 chủ nhật", ghi: "Hai dòng gỡ phôi cộng 104.100 đ, Giang hưởng 30% theo tỷ lệ kíp.",
    rows: [["Hai dòng gỡ phôi 104.100 đ", 31230, "30% theo tỷ lệ kíp"]], tong: ["Phần khoán từ hai dòng ví dụ", 31230] },
  lech: "Sổ ghi mã GID1 nhưng diễn giải là từ 5 con và lấy 5 đ; phần mềm chọn mã theo số con nên dòng này vào mã từ 5 con.",
};

/* ---------- i. Dòng không trả (dư số lượng) ---------- */
{
  const tien = 6850 * 40 + 50000; // 324.000
  CA.i = {
    ten: "Dòng không trả: dư 110 tờ so với lệnh",
    mota: "Tổ làm 6.960 tờ nhưng lệnh chỉ cần 6.850; 110 tờ dư không trả tiền, ghi rõ lý do.",
    excel: [{ anh: "i1g", nhom: 2, nhan: "Dòng 97: số lượng gõ 6.960 trừ 110, ghi chú Dư 110" }],
    nguon: 'Sheet "Bế- Kiệt+Tâm", dòng 97 (lệnh 238 LI DI JIA, KDCC, ô L97 là 6960 trừ 110)',
    cauHinh: {
      congDoan: "Bế",
      congThuc: "len_khuon + to_rot * (so_luong - khong_tra)",
      chips: [["Loại khuôn", "len_khuon", "theo mã loại", "KDCC khuôn đứt cấn cũ 50.000"], ["Loại khuôn", "to_rot", "theo mã loại", "KDCC 40"]],
      khoi: [{ ten: "Không trả", head: ["Khoản", "Giá trị"], rows: [["Lý do có sẵn", "Dư số lượng so với lệnh, cố định của hệ thống"], ["Cách tính", "số không trả bị loại khỏi tiền, vẫn lưu số đã làm"]] }],
    },
    nhap: [{ tieuDe: "Ghi sản lượng", phuDe: "Bế của lệnh 238 LI DI JIA, ngày 25/08/2026", so: "6.960", soNhan: "Số lượng làm được (tờ)",
      ticks: [["Loại khuôn", "KDCC khuôn đứt cấn cũ", "50.000 đ"], ["Không trả", "110 tờ", "Dư số lượng"]],
      nguoi: [["Kiệt", 1], ["Tâm", 1]], ra: [["Lên khuôn", "50.000 đ"], ["6.850 tờ nhân 40", "274.000 đ"], ["Nếu trả cả 6.960 tờ thì được", "328.400 đ"]],
      tien, chia: [["Kiệt", Math.round(tien * 0.6)], ["Tâm", Math.round(tien * 0.4)]] }],
    so: { cot: ["Lệnh sản xuất", "Khách hàng", "Công đoạn", "Tuỳ chọn", "Số lượng", "Tiền", "Người tham gia"],
      ngay: [{ nhan: "25/08/2026" }],
      rows: [["238", "LI DI JIA", "Bế", "KDCC, khuôn đứt cấn cũ", "6.850", tien, "Kiệt, Tâm", true], ["238", "LI DI JIA", "Bế", "KDCC, cùng khuôn lần trước", "110", 0, "Kiệt, Tâm", true, null, { ly: "Dư số lượng", may: 4400, boi: "kế toán Hoa", luc: "03/09/2026 09:15" }]] },
    luong: { ten: "Nguyễn Tuấn Kiệt", chuc: "Thợ bế", ngayCong: "23", ghi: "Dòng lệnh 238 góp 194.400 đ (60% của 324.000) vào 19.682.760 đ khoán của Kiệt.",
      rows: [["Tiền khoán chia theo tỷ lệ 60%", 19682760, "dòng lệnh 238 đã trừ 110 tờ không trả"], ["Bù lỗ theo công", 10615385, "12.000.000 chia 26 nhân 23 công"], ["Lấy số cao hơn", 19682760, "tiền khoán lớn hơn bù lỗ"]],
      tong: ["Phần khoán trên phiếu", 19682760] },
    lech: "Sổ chỉ trừ thẳng 110 vào ô số lượng, không lưu lý do riêng. Phần mềm ghi hai lần ghi: 6.850 tờ trả đủ, 110 tờ kế toán bật cờ không trả (lý do Dư số lượng) ở Sổ sản lượng nên tiền về 0 nhưng số đã làm vẫn lưu.",
  };
}

const THU_TU = ["a", "b", "c", "d", "e", "f", "g", "h", "i"];
