/* Trường hợp bổ sung j đến u, lấy từ sổ lương T08.2026 (bản 12.09). Cùng khuôn 5 hình với a đến i.
   Dòng nào là ví dụ tính theo ghi chú bảng giá mà sổ không có dòng thật thì nhãn ghi rõ "ví dụ". */
const COT = ["Lệnh sản xuất", "Khách hàng", "Công đoạn", "Tuỳ chọn", "Số lượng", "Tiền", "Người tham gia"];
const hop = (tieuDe, phuDe, so, soNhan, ticks, nguoi, ra, tien, chia) => ({ tieuDe, phuDe, so, soNhan, ticks, nguoi, ra, tien, chia });

/* ---------- j. In: tự trở, thay một kẽm, xuống bài 50% ---------- */
CA.j = {
  ten: "In: tự trở, thay một kẽm, xuống bài 50%",
  mota: "Ba việc cộng thêm hoặc giảm bớt trên một lần ghi in: đếm tờ hai lần, cộng 100.000 khi thay kẽm giữa lệnh, trả nửa giá bài khi xuống bài do lỗi máy.",
  excel: [{ anh: "j2g", nhom: 2, nhan: "Máy 5 (sheet 5): lệnh 74 xuống bài 90.000, lệnh 19 tự trở 380.000" }, { anh: "j3g", nhom: 2, nhan: "Máy 6 Mitsu: bốn lệnh 1AB đến 4AB ghi thay 1 tấm kẽm, 475.000" }, { anh: "j1", nhan: "Bảng giá bài in máy 5" }],
  nguon: 'Sheet "5" các dòng lệnh 74 và lệnh 19 (cột Tăng ca và Ghi chú "Tự trở"); sheet "6 Mitsu" dòng lệnh 1AB đến 4AB, ô J41 là VLOOKUP cộng 100000',
  cauHinh: {
    congDoan: "In",
    congThuc: "(gia_co_dinh + thay_kem * 100000) * (1 - 0,5 * xuong_bai) + max(0, sl_ghi * (1 + tu_tro) - 3000) * don_gia_khoan",
    chips: [["Tick khi ghi", "tu_tro", "đếm số tờ hai lần", "tờ rớt tính trên số đã nhân đôi"], ["Tick khi ghi", "thay_kem", "cộng 100.000 vào giá bài", "thay một kẽm giữa lệnh để chạy tiếp"], ["Tick khi ghi", "xuong_bai", "trả 50% giá bài", "lỗi máy hoặc bộ phận khác; lỗi thợ in thì không ghi"]],
    khoi: [{ ten: "Bảng giá bài theo máy", head: ["Máy", "Bậc", "Giá bài", "Tờ rớt"], rows: [["Máy 5", "B, 3 đến 4 màu", "180.000", "30"], ["Máy 5", "F, 5 màu", "240.000", "35"], ["Máy 5", "D, xuống bài", "90.000", "50% bài in"], ["Máy 6 Mitsu", "F, 5 màu", "375.000", "40"]] }],
  },
  nhap: [
    hop("Ghi sản lượng", "Lệnh 19 LOCK máy 5, tự trở", "3.500", "Số lượng làm được (tờ)", [["Mã", "F, 5 màu", "240.000 đ"], ["Tự trở", "có", "đếm đôi, 3.500 thành 7.000 tờ"]], [["Huy", 1], ["Đan", 1]], [["Giá bài", "240.000 đ"], ["7.000 tờ, vượt 4.000 tờ nhân 35", "140.000 đ"]], 380000, [["Huy", Math.round(380000 * 22 / 36.5)], ["Đan", 380000 - Math.round(380000 * 22 / 36.5)]]),
    hop("Ghi sản lượng", "Lệnh 1AB SSG máy 6, thay kẽm", "1.000", "Số lượng làm được (tờ)", [["Mã", "F, 5 màu", "375.000 đ"], ["Thay một kẽm", "có", "cộng 100.000 đ"]], [["Hùng", 1], ["Tính", 1]], [["Giá bài 375.000 cộng 100.000", "475.000 đ"], ["Chưa quá 3.000 tờ", "0 đ"]], 475000, [["Hùng và Tính", 475000]]),
    hop("Ghi xuống bài", "Lệnh 74 máy 5, lỗi máy", "1", "Số lần xuống bài", [["Xuống bài", "do lỗi máy", "50% của 180.000"]], [["Huy", 1], ["Đan", 1]], [["0,5 nhân 180.000", "90.000 đ"]], 90000, [["Huy", Math.round(90000 * 22 / 36.5)], ["Đan", 90000 - Math.round(90000 * 22 / 36.5)]]),
  ],
  so: { cot: COT, ngay: [{ nhan: "08/08/2026" }], rows: [["74", "ĐẠI TRƯỜNG PHÚ", "In", "xuống bài, lỗi máy", "1 lần", 90000, "Huy, Đan", true], ["46", "KARTA", "In", "F, 5 màu", "1.100", 240000, "Huy, Đan"], ["19", "LOCK", "In", "F, 5 màu, tự trở (3.500 đếm đôi)", "7.000", 380000, "Huy, Đan", true], ["1AB", "SSG", "In", "máy 6 Mitsu, thay một kẽm", "1.000", 475000, "Hùng, Tính", true]] },
  luong: { ten: "Huỳnh Quốc Huy", chuc: "Thợ in máy 5", ngayCong: "", ghi: "Chỉ tính hai dòng của máy 5 (lệnh 74 và lệnh 19) chia cho Huy và Đan theo lương ca máy 22.000.000 và 14.500.000. Dòng thay kẽm thuộc kíp máy 6.",
    rows: [["Lệnh 19, tự trở, 380.000 đ", Math.round(380000 * 22 / 36.5), "22 trên 36,5 lương ca máy"], ["Lệnh 74, xuống bài, 90.000 đ", Math.round(90000 * 22 / 36.5), "22 trên 36,5 lương ca máy"]], tong: ["Phần khoán từ hai dòng ví dụ", Math.round(380000 * 22 / 36.5) + Math.round(90000 * 22 / 36.5)] },
  lech: "Sổ chia nhiều quỹ theo tập người đi cùng nhau (công thức F213 ở sheet 5); hình 5 chia gọn một quỹ hai người nên chỉ minh hoạ, tiền từng người lệch sổ. Sổ ghi tự trở ở cột ghi chú, phần mềm dùng tick.",
};

/* ---------- k. In: bậc theo số màu, giá riêng từng máy ---------- */
CA.k = {
  ten: "In: giá bài và tờ rớt đổi theo số màu và theo máy",
  mota: "Cùng một bậc B nhưng máy 7 là 250.000 và 30 đ mỗi tờ rớt, máy 4 là 300.000 và 40 đ; mỗi lần ghi tính đủ giá bài kể cả bài ghép chạy tiếp.",
  excel: [{ anh: "l6g", nhom: 2, nhan: "Máy 7 (sheet 7): lệnh 107 THIÊN PHÚC LỘC, bậc B, 5.150 tờ, 314.500" }, { anh: "l4", nhan: "Bảng giá máy 7, ghi chú bài ghép nối tiếp ở M4 đến M6" }, { anh: "l1g", nhom: 2, nhan: "Bảng giá máy 4 (sheet 4)" }],
  nguon: 'Sheet "7" dòng lệnh 107 (7M50) và ô ghi chú M4 đến M6; sheet "4" bảng giá F2:L10',
  cauHinh: {
    congDoan: "In",
    congThuc: "gia_co_dinh + max(0, sl_ghi - 3000) * don_gia_khoan",
    chips: [["Bảng giá In", "gia_co_dinh", "250.000", "máy 7 bậc B; máy 4 bậc B là 300.000"], ["Bảng giá In", "don_gia_khoan", "30", "tờ rớt máy 7 bậc B; máy 4 bậc B là 40"]],
    khoi: [{ ten: "Bảng giá theo máy", head: ["Máy", "Bậc", "Giá bài", "Tờ rớt"], rows: [["Máy 7", "B, 3 đến 4 màu", "250.000", "30"], ["Máy 7", "F, 5 màu", "375.000", "40"], ["Máy 4", "B, 3 đến 4 màu", "300.000", "40"]] }, { ten: "Bài ghép chạy tiếp", head: ["Khoản", "Giá trị"], rows: [["Cách tính", "mỗi lần ghi tính đủ giá bài, kể cả bài ghép chạy tiếp"]] }],
  },
  nhap: [
    hop("Ghi sản lượng", "Lệnh 107 máy 7, ngày 12/08/2026", "5.150", "Số lượng làm được (tờ)", [["Mã", "B, 4 màu", "250.000 đ"], ["Tờ rớt", "vượt 3.000 tờ", "30 đ"]], [["Sơn", 1], ["Y Ra", 1], ["Tâm", 1]], [["Giá bài", "250.000 đ"], ["2.150 tờ vượt nhân 30", "64.500 đ"]], 314500, [["Sơn", 157250], ["Y Ra", 91205], ["Tâm", 66045]]),
    { vd: true, ...hop("Ví dụ so sánh", "Cùng việc chạy máy 4, sổ không có dòng này", "5.150", "Số lượng làm được (tờ)", [["Mã", "B, 4 màu", "300.000 đ"], ["Tờ rớt", "vượt 3.000 tờ", "40 đ"]], [["Kíp máy 4", 1]], [["Giá bài", "300.000 đ"], ["2.150 tờ vượt nhân 40", "86.000 đ"]], 386000, [["Kíp máy 4", 386000]]) },
  ],
  so: { cot: COT, ngay: [{ nhan: "12/08/2026" }], rows: [["107", "THIÊN PHÚC LỘC", "In", "máy 7, bậc B", "5.150", 314500, "Sơn, Y Ra, Tâm", true]] },
  luong: { ten: "Sơn", chuc: "Trưởng máy 7", ngayCong: "25", ghi: "Dòng lệnh 107 góp 314.500 đ vào quỹ máy 7; Sơn hưởng 0,50 theo tỷ lệ lương ca máy 25.000.000 trên 50.000.000.",
    rows: [["Dòng lệnh 107, 314.500 đ", 157250, "0,50 theo lương ca máy"]], tong: ["Phần khoán từ dòng ví dụ", 157250] },
  lech: "Sổ ghi chú bài ghép chạy tiếp tính lên bài một lần, còn lại chỉ thay kẽm; đã quyết ngày 22/10 là ăn đủ giá bài mỗi lần ghi nên phần mềm lệch sổ ở đúng chỗ này. Số 5,128… và dòng 10% tổng bài in chưa rõ nghĩa, nằm ở mục Không phủ.",
};

/* ---------- l. In: UV nhân 2, metaline nhân 3 ---------- */
CA.l = {
  ten: "In: mực UV nhân 2, UV cán metaline nhân 3",
  mota: "Máy 2 màu có bậc UV riêng bằng 2 lần bậc thường; ghi chú máy 7 nói UV có cán màng metaline thì một bài tính thành ba bài.",
  excel: [{ anh: "k2g", nhom: 3, nhan: "Máy 2 màu: lệnh 58 HANS ghi chú UV, mã C 300.000" }, { anh: "x4", nhan: "Bảng giá máy 2 màu, A 150.000 và C 300.000" }, { anh: "u9", nhan: "Máy 7: ghi chú M4 (metaline ×3) và M5 (UV ×2), không có dòng thật áp dụng" }],
  nguon: 'Sheet "2" dòng lệnh 58 HANS và bảng D2:J9; sheet "7" ô ghi chú M4, M5 (không có dòng metaline thật trong T08)',
  cauHinh: {
    congDoan: "In",
    congThuc: "(gia_co_dinh + max(0, sl_ghi - 3000) * don_gia_khoan) * if(metaline > 0, 3, if(muc_uv > 0, 2, 1))",
    chips: [["Tick khi ghi", "muc_uv", "nhân 2 giá bài", "mực UV"], ["Tick khi ghi", "metaline", "nhân 3 giá bài", "UV cán màng metaline, thay cho UV"]],
    khoi: [{ ten: "Hệ số nhân cả dòng", head: ["Tick", "Hệ số"], rows: [["Mực UV", "2"], ["UV có cán metaline", "3"]] }],
  },
  nhap: [
    hop("Ghi sản lượng", "In lệnh 58 HANS máy 2 màu, ngày 16/08/2026", "2.100", "Số lượng làm được (tờ)", [["Mã", "A, 1 đến 2 màu", "150.000 đ"], ["Mực UV", "có", "nhân 2"]], [["Tuấn", 1], ["Linh", 1]], [["150.000 nhân 2", "300.000 đ"], ["Chưa quá 3.000 tờ", "0 đ"]], 300000, [["Tuấn", Math.round(300000 * 16.5 / 25.5)], ["Linh", 300000 - Math.round(300000 * 16.5 / 25.5)]]),
    { vd: true, ...hop("Ví dụ theo ghi chú", "Máy 7, UV cán metaline, sổ không có dòng thật", "3.000", "Số lượng làm được (tờ)", [["Mã", "C", "275.000 đ"], ["Metaline", "có", "nhân 3"]], [["Sơn", 1], ["Y Ra", 1], ["Tâm", 1]], [["275.000 nhân 3", "825.000 đ"]], 825000, [["Cả kíp máy 7", 825000]]) },
  ],
  so: { cot: COT, ngay: [{ nhan: "16/08/2026" }], rows: [["58", "HANS", "In", "máy 2 màu, bậc A, mực UV", "2.100", 300000, "Tuấn, Linh", true]] },
  luong: { ten: "Nguyễn Văn Tuấn", chuc: "Thợ in máy 2 màu", ngayCong: "", ghi: "Dòng lệnh 58 góp 300.000 đ cho Tuấn và Linh chia theo lương ca máy 16.500.000 và 9.000.000. Tính theo tỷ lệ này, không theo cột Người làm của sổ.",
    rows: [["Dòng lệnh 58, mực UV", Math.round(300000 * 16.5 / 25.5), "16,5 trên 25,5 lương ca máy"]], tong: ["Phần khoán từ dòng ví dụ", Math.round(300000 * 16.5 / 25.5)] },
  lech: "Sổ máy 2 màu có sẵn ô C bằng đúng 2 lần ô A nên dòng UV tra thẳng ra 300.000; hệ số nhân chỉ có ở ghi chú. Hộp thứ hai là ví dụ theo ghi chú máy 7, không có dòng thật trong tháng 08.",
};

/* ---------- m. In: máy hư ăn một ngày chỉ tiêu, tăng ca khoán ---------- */
CA.m = {
  ten: "In: máy hư trả một ngày chỉ tiêu, tăng ca khoán theo ngày",
  mota: "Ngày máy hư do công ty, kíp nhận đúng chỉ tiêu ngày; ngày thường tổng tiền bài chưa tới chỉ tiêu thì tăng ca khoán bằng 0, không âm.",
  excel: [{ anh: "k2g", nhom: 3, nhan: "Máy 2 màu: ngày 16/08 tổng 1.200.000 tăng ca âm 25.000; ngày 17/08 máy hư 1.250.000" }, { anh: "x4", nhan: "Bảng giá máy 2 màu, ô G máy hư 1.250.000" }, { anh: "l4", nhan: "Máy 7: chỉ tiêu máy hư 1.923.077" }],
  nguon: 'Sheet "2" dòng ngày 16/08 và 17/08 (mã G máy hư, ô M99 là 1.250.000); chỉ tiêu máy khác ở ô I của bảng giá sheet "4", "5", "6 Mitsu", "7"',
  cauHinh: {
    congDoan: "Dừng máy",
    congThuc: "chi_tieu_ngay (đã có ở Dừng máy)",
    chips: [["Chỉ tiêu ngày của tổ", "chi_tieu_ngay", "theo máy", "máy 2 màu 1.250.000"]],
    khoi: [{ ten: "Chỉ tiêu ngày theo máy", head: ["Máy", "Chỉ tiêu một ngày"], rows: [["Máy 2 màu", "1.250.000"], ["Máy 4 và 5", "1.403.846"], ["Máy 6 Mitsu", "1.800.000"], ["Máy 7", "1.923.077"]] }, { ten: "Tăng ca khoán", head: ["Khoản", "Giá trị"], rows: [["Công thức ngày", "(tổng tiền bài trong ngày trừ chỉ tiêu) nhân 50%"], ["Âm", "tính 0"]] }],
  },
  nhap: [
    hop("Ghi dừng máy", "Máy 2 màu hư do công ty, ngày 17/08/2026", "1", "Số ngày dừng", [["Lý do", "máy hư, do công ty", "ăn chỉ tiêu ngày"]], [["Tuấn", 1], ["Linh", 1]], [["Chỉ tiêu một ngày", "1.250.000 đ"]], 1250000, [["Tuấn", Math.round(1250000 * 16.5 / 25.5)], ["Linh", 1250000 - Math.round(1250000 * 16.5 / 25.5)]]),
    hop("Kết ngày 16/08", "Tổng tiền bài của ngày thấp hơn chỉ tiêu", "1.200.000", "Tổng tiền bài trong ngày", [["Chỉ tiêu ngày", "1.250.000", ""]], [["Tuấn", 1], ["Linh", 1]], [["1.200.000 trừ 1.250.000 nhân 50%", "âm 25.000 đ"], ["Tăng ca khoán lấy tối thiểu 0", "0 đ"]], 0, [["Tăng ca khoán", 0]]),
  ],
  so: { cot: COT, ngay: [{ nhan: "16/08/2026", tong: 1200000 }], rows: [["25", "HANS", "In", "mực UV", "2.200", 300000, "Tuấn, Linh"], ["25", "HANS", "In", "mực UV", "2.200", 300000, "Tuấn, Linh"], ["58", "HANS", "In", "mực UV", "2.100", 300000, "Tuấn, Linh"], ["58", "HANS", "In", "mực UV", "2.100", 300000, "Tuấn, Linh"]], ngay2: [{ nhan: "17/08/2026", tong: 1250000 }], rows2: [["Dừng máy", "", "Dừng máy", "máy hư, do công ty", "1 ngày", 1250000, "Tuấn, Linh", true]] },
  luong: { ten: "Nguyễn Văn Tuấn", chuc: "Thợ in máy 2 màu", ngayCong: "", ghi: "Hai ngày ví dụ cộng 2.450.000 đ, Tuấn hưởng 16,5 trên 25,5 theo lương ca máy; tăng ca khoán hai ngày là 0.",
    rows: [["Ngày 16/08, tổng bài 1.200.000 đ", Math.round(1200000 * 16.5 / 25.5), "16,5 trên 25,5"], ["Ngày 17/08, dừng máy 1.250.000 đ", Math.round(1250000 * 16.5 / 25.5), "16,5 trên 25,5"], ["Tăng ca khoán", 0, "tổng ngày dưới chỉ tiêu"]], tong: ["Phần khoán từ hai ngày ví dụ", Math.round(1200000 * 16.5 / 25.5) + Math.round(1250000 * 16.5 / 25.5)] },
  lech: "Sổ ghi tăng ca âm 25.000 màu đỏ ở ngày 16/08; phần mềm lấy 0 vì đã quyết tăng ca khoán không âm. Ngày 16/08 có bốn dòng 300.000 đ (lệnh 25 và lệnh 58, mỗi lệnh hai dòng) cộng 1.200.000 đ.",
};

/* ---------- n. In: chia kíp theo lương ca máy, máy 7 chia cố định ---------- */
CA.n = {
  ten: "In: chia kíp theo lương ca máy, máy 7 chia cố định 0,5 / 0,29 / 0,21",
  mota: "Phần mềm chia theo lương ca máy của những người được tick; sổ máy 7 chia cố định ba người kể cả ngày một người vắng, nên ngày vắng sẽ khác sổ.",
  excel: [{ anh: "l5g", nhom: 1, nhan: "Sheet 7: kíp ba người Sơn, Y Ra, Tâm, tỷ lệ 0,50, 0,29, 0,21" }],
  nguon: 'Sheet "7" dòng 161 đến 170 (G168 là M161 nhân I168); sheet "5" dòng 205 đến 217 (ô F213 và các cột tỷ lệ P, Q, R)',
  cauHinh: {
    congDoan: "In",
    congThuc: "gia_co_dinh + max(0, sl_ghi - 3000) * don_gia_khoan, rồi chia cho người được tick theo lương ca máy",
    chips: [["Chia người", "luong_ca_may", "vị trí cộng trách nhiệm cộng phụ cấp", "lấy từ hồ sơ từng người, không khai ở tab Khoán"]],
    khoi: [{ ten: "Lương ca máy máy 7", head: ["Người", "Lương ca máy", "Tỷ lệ khi đủ ba người"], rows: [["Sơn", "25.000.000", "0,50"], ["Y Ra", "14.500.000", "0,29"], ["Tâm", "10.500.000", "0,21"]] }],
  },
  nhap: [
    hop("Ghi sản lượng, đủ ba người", "Lệnh 107 máy 7, ngày 12/08/2026", "5.150", "Số lượng làm được (tờ)", [["Mã", "B, 4 màu", "250.000 đ"], ["Tờ rớt", "vượt 3.000 tờ", "30 đ"]], [["Sơn", 1], ["Y Ra", 1], ["Tâm", 1]], [["Giá bài", "250.000 đ"], ["2.150 tờ vượt nhân 30", "64.500 đ"], ["Chia theo lương ca máy 25 : 14,5 : 10,5", ""]], 314500, [["Sơn", 157250], ["Y Ra", 91205], ["Tâm", 66045]]),
    { vd: true, ...hop("Ví dụ: Y Ra vắng", "Ngày Y Ra nghỉ, không tick Y Ra", "5.150", "Số lượng làm được (tờ)", [["Mã", "B, 4 màu", "250.000 đ"], ["Tờ rớt", "vượt 3.000 tờ", "30 đ"]], [["Sơn", 1], ["Y Ra", 0], ["Tâm", 1]], [["Giá bài", "250.000 đ"], ["2.150 tờ vượt nhân 30", "64.500 đ"], ["Chia lại 25 : 10,5", "tổng 35,5"]], 314500, [["Sơn", Math.round(314500 * 25 / 35.5)], ["Tâm", 314500 - Math.round(314500 * 25 / 35.5)]]) },
  ],
  so: { cot: COT, ngay: [{ nhan: "12/08/2026" }], rows: [["107", "THIÊN PHÚC LỘC", "In", "máy 7, bậc B", "5.150", 314500, "Sơn, Y Ra, Tâm", true], ["Ví dụ", "THIÊN PHÚC LỘC", "In", "Y Ra vắng, chia lại cho Sơn và Tâm", "5.150", 314500, "Sơn, Tâm"]] },
  luong: { ten: "Sơn", chuc: "Trưởng máy 7", ngayCong: "25", ghi: "Sổ lấy quỹ 51.059.650 đ nhân 0,50 là 25.529.825 đ. Phần mềm cộng từng lần ghi theo người có mặt nên số cuối tháng khác sổ khi có ngày vắng.",
    rows: [["Quỹ máy 7 nhân 0,50", 25529825, "25.000.000 chia 50.000.000, theo sổ"]], tong: ["Phần khoán theo sổ", 25529825] },
  lech: "Sổ máy 7 chia cố định nên ngày Y Ra vắng Sơn vẫn chỉ 0,50; phần mềm chia lại giữa người có mặt, nên Sơn nhiều hơn. Chủ đã chấp nhận lệch này (mục 4 tài liệu đối chiếu). Chia theo tập người ở máy 2, 4, 5 trùng cách phần mềm làm.",
};

/* ---------- o. Bế: giấy nhãn theo định lượng, bù lỗ cố định Cường và Bằng ---------- */
CA.o = {
  ten: "Bế: giấy nhãn theo định lượng, và Cường, Bằng lấy số cao hơn bù lỗ cố định",
  mota: "Giấy nhãn từ C210 trở lên tờ rớt 60, C200 trở xuống 40; thợ làm một mình lấy số cao hơn giữa tiền khoán và mức bù lỗ cố định của riêng mình.",
  excel: [{ anh: "m3g", nhom: 1, nhan: "Bảng mã bế của Cường: KN2M tờ rớt 40, KN21M tờ rớt 60" }, { anh: "m4g", nhom: 2, nhan: "Cường dòng 10: lệnh 438 LOCK, KN21M, 700 tờ, 122.000" }, { anh: "o1", nhan: "Cường: tổng 14.381.800, bù lỗ 12.000.000, lấy số cao hơn" }],
  nguon: 'Sheet "Bế- Cường" bảng E1:I17, dòng 28 (BẾ-CƯỜNG10), ô M87 và dòng 90; sheet "Bế- Bằng" dòng 68 đến 71',
  cauHinh: {
    congDoan: "Bế",
    congThuc: "gia_co_dinh * (1 - trung_khuon) + sl_ghi * (don_gia_khoan + if(dinh_luong > 0.2, 20, 0))",
    chips: [["Loại khuôn", "gia_co_dinh", "80.000", "khuôn mới KN21M"], ["Loại khuôn", "don_gia_khoan", "40", "giấy nhãn, cả C200 trở xuống và C210 trở lên"], ["Giấy của lệnh", "dinh_luong", "tự lấy từ lệnh", "từ C210 (0,21) trở lên thì cộng 20, thành 60; lệnh chưa chọn giấy thì không cộng, vẫn 40"]],
    khoi: [{ ten: "Bù lỗ cố định theo người", head: ["Thợ", "Bù lỗ một tháng", "Cách lấy"], rows: [["Cường", "12.000.000", "số cao hơn"], ["Bằng", "9.000.000", "số cao hơn"]] }],
  },
  nhap: [hop("Ghi sản lượng", "Bế lệnh 438 LOCK, ngày 08/08/2026", "700", "Số lượng làm được (tờ)", [["Loại khuôn", "KN21M, giấy nhãn C210 trở lên, khuôn mới", "80.000 đ"], ["Giấy", "C210 trở lên", "tờ rớt 40 cộng 20 là 60 đ"]], [["Cường", 1]], [["Lên khuôn", "80.000 đ"], ["700 tờ nhân 60", "42.000 đ"]], 122000, [["Cường", 122000]])],
  so: { cot: COT, ngay: [{ nhan: "08/08/2026" }], rows: [["438", "LOCK", "Bế", "KN21M, C210 trở lên", "700", 122000, "Cường", true]] },
  luong: { ten: "Cường", chuc: "Thợ bế", ngayCong: "23", ghi: "Dòng lệnh 438 góp 122.000 đ vào tổng 14.381.800 đ của Cường; số này cao hơn bù lỗ cố định 12.000.000 đ nên lấy tiền khoán.",
    rows: [["Tiền khoán cả tháng", 14381800, "gồm dòng lệnh 438 là 122.000 đ"], ["Bù lỗ cố định", 12000000, "mức riêng của Cường"], ["Lấy số cao hơn", 14381800, "khoán lớn hơn"]], tong: ["Phần khoán trên phiếu", 14381800] },
  lech: "Bằng cùng cách: tổng 10.867.540 so với bù lỗ 9.000.000 (sheet Bế- Bằng, dòng 68 đến 71, ảnh o2 trong thư mục anh-excel). Sổ ghi chú đầu sheet nói bù lỗ 9,5 triệu chia 26 ngày nhưng ô nhập của Cường là 12.000.000 và của Bằng là 9.000.000. Hoà (trường hợp c) thì phần mềm so theo công; Cường, Bằng so theo mức cố định như sổ.",
};

/* ---------- p. Bế: ép kim giá theo tổ, bế nổi cộng bế đứt, nhịp 2 tờ ---------- */
CA.p = {
  ten: "Bế: ép kim giá theo tổ, bế nổi cộng bế đứt, nhịp theo 2 tờ",
  mota: "Tờ rớt ép kim mới là 60 ở tổ Nhất và 100 ở tổ Cường; bế nổi chung bế đứt tính hai giá cộng lại; bế sô Tùng đếm theo nhịp mỗi nhịp hai tờ.",
  excel: [{ anh: "p1x", nhom: 2, nhan: "Tổ Nhất: ba dòng ngày 29/07, bế nổi cũ BNC lệnh 403 (650 tờ, 76.000), ép kim cũ EKC lệnh 403 (660 tờ, 89.600), ép kim mới EKM lệnh 394 (4.300 tờ, 338.000)" }, { anh: "m3g", nhom: 1, nhan: "Bảng mã tổ Cường: EKM tờ rớt 100" }, { anh: "n1x", nhom: 1, nhan: "Bế sô Tùng: bảng mã khuôn, cột nhịp mỗi nhịp hai tờ" }, { anh: "n2", nhan: "Bế sô Tùng: KDCM 1.773 nhịp, 150.920, tính theo giờ" }],
  nguon: 'Sheet "Bế- NHẤT" dòng 19 (BẾ NHAT3); sheet "Bế- Cường" bảng E1:I14; sheet "bế sô Tùng" ô J2 và dòng 17 (BẾ-TÙNG1)',
  cauHinh: {
    congDoan: "Bế",
    congThuc: "gia_co_dinh * (1 - trung_khuon) + sl_ghi * don_gia_khoan",
    chips: [["Loại khuôn", "gia_co_dinh", "theo mã loại", "EKM 80.000"], ["Bảng giá theo tổ", "don_gia_khoan", "mỗi tổ một cột tờ rớt", "tổ Nhất EKM 60, tổ Cường EKM 100"], ["Tick khi ghi", "bo_noi_chung", "cộng giá bế nổi vào giá bế đứt", "lên khuôn nổi bằng giá lên khuôn bế"], ["Đơn vị đếm", "sl_ghi", "số nhịp", "bế sô Tùng đếm theo nhịp, mỗi nhịp 2 tờ; tờ rớt tính trên mỗi nhịp, không nhân 2"]],
    khoi: [{ ten: "Tờ rớt ép kim theo tổ", head: ["Tổ", "EKC", "EKM"], rows: [["Nhất", "60", "60"], ["Cường", "100", "100"]] }],
  },
  nhap: [
    hop("Ghi sản lượng", "Bế tổ Nhất, lệnh 394 BEST BASE, ép kim mới", "4.300", "Số lượng làm được (tờ)", [["Loại khuôn", "EKM ép kim mới", "80.000 đ"], ["Tờ rớt tổ Nhất", "60", ""]], [["Nhất", 1]], [["Lên khuôn", "80.000 đ"], ["4.300 nhân 60", "258.000 đ"]], 338000, [["Nhất", 338000]]),
    { vd: true, ...hop("Ví dụ cộng hai giá", "Bế nổi chung bế đứt, 1.000 tờ", "1.000", "Số lượng làm được (tờ)", [["Bế đứt", "KDCM", "80.000 và 40"], ["Bế nổi", "BNM", "80.000 và 80, lên khuôn nổi bằng lên khuôn bế"], ["Tick", "bế nổi chung bế đứt", "tính 2 giá cộng lại"]], [["Nhất", 1]], [["Bế đứt 80.000 cộng 40 nhân 1.000", "120.000 đ"], ["Bế nổi 80.000 cộng 80 nhân 1.000", "160.000 đ"]], 280000, [["Nhất", 280000]]) },
    { vd: true, ...hop("Ví dụ nhịp 2 tờ", "Bế sô Tùng, KDCM, 1.773 nhịp", "1.773", "Số nhịp", [["Loại khuôn", "KDCM", "80.000 đ"], ["Mỗi nhịp", "2 tờ", "tờ rớt 40 trên mỗi nhịp"]], [["Tùng", 1]], [["80.000 cộng 40 nhân 1.773", "150.920 đ"]], 150920, [["Tùng, trả theo giờ nên không vào quỹ khoán", 150920]]) },
  ],
  so: { cot: COT, ngay: [{ nhan: "29/07/2026" }], rows: [["394", "BEST BASE", "Bế", "EKM, 60 đ mỗi tờ", "4.300", 338000, "Nhất", true], ["403", "3K", "Bế", "BNC bế nổi cũ", "650", 76000, "Nhất"], ["403", "3K", "Bế", "EKC ép kim cũ", "660", 89600, "Nhất"]] },
  luong: { ten: "Nhất", chuc: "Thợ bế", ngayCong: "", ghi: "Ba dòng của Nhất ngày 29/07 trong sổ cộng 503.600 đ vào tiền khoán của Nhất. Hai ví dụ còn lại không cộng vì sổ cộng tay hoặc Tùng trả theo giờ.",
    rows: [["Ép kim mới, lệnh 394", 338000, "80.000 cộng 60 nhân 4.300"], ["Ép kim cũ, lệnh 403", 89600, "50.000 cộng 60 nhân 660"], ["Bế nổi cũ, lệnh 403", 76000, "50.000 cộng 40 nhân 650"]], tong: ["Phần khoán từ ba dòng thật", 503600] },
  lech: "Sổ Nhất ghi tờ rớt bế nổi cũ là 40 còn bảng Cường ghi 80, nên mỗi tổ giữ bảng giá riêng. Sổ không có dòng thật bế nổi chung bế đứt (chỉ ghi chú J2 của sheet bế sô Tùng nói tính 2 giá), hộp thứ hai là ví dụ; sheet bế sô Tùng trả theo giờ nên nhịp 2 tờ chỉ để minh hoạ luật đếm.",
};

/* ---------- q. Cán màng: UV định hình, chụp film, trưởng tổ 5% ---------- */
CA.q = {
  ten: "Cán màng: UV định hình 80 đ mỗi tờ, chụp film 100.000, Phú trích 5%",
  mota: "Hai việc phát sinh đi cùng một lệnh: UV theo số tờ và chụp film theo lần; trưởng tổ trích 5% quỹ nhóm.",
  excel: [{ anh: "p1", nhan: "Bảng giá cán màng: CV, MB 150, MT 250, CF 100.000 mỗi lần, UV định hình 80" }, { anh: "p2", nhan: "Lệnh 342 VẠN NHẤT: chụp film 100.000 và UV định hình 16.300 tờ" }, { anh: "p3g", nhom: 1, nhan: "Bảng chia quỹ năm người, cột 5% trách nhiệm tổ trưởng của Phú" }],
  nguon: 'Sheet "canmang" bảng E2:K7, dòng 322 và 323 (lệnh 342 VẠN NHẤT), bảng chia dòng 329 đến 335 (ô N330 là O326 nhân 5%)',
  cauHinh: {
    congDoan: "Cán màng",
    congThuc: "sl_ghi * dai_in * rong_in * don_gia_khoan (MB, MT, CV); sl_ghi * don_gia_khoan (UV)",
    chips: [["Bảng giá Cán màng", "don_gia_khoan", "theo công đoạn", "CV 150, MB 150, MT 250 mỗi m2"], ["Bảng giá UV", "don_gia_khoan", "80 đ mỗi tờ", "sổ ghi mỗi lần nhưng nhân với số tờ"], ["Việc phát sinh", "chup_film", "100.000 mỗi lần", "đi cùng UV"], ["Quy cách", "dai_in, rong_in", "lấy từ lệnh", "lệnh chưa khai khổ in thì tiền là 0 đ, không báo lỗi"]],
    khoi: [{ ten: "Tổ trưởng", head: ["Khoản", "Giá trị"], rows: [["Tổ trưởng", "Phú"], ["Trích", "5% quỹ nhóm"]] }],
  },
  nhap: [
    hop("Ghi sản lượng", "UV định hình lệnh 342 VẠN NHẤT, ngày 30/08/2026", "16.300", "Số lượng làm được (tờ)", [["Công đoạn", "UV định hình", "80 đ mỗi tờ"]], [["Phú", 1], ["Hảo", 1], ["Tài", 1], ["Nhựt", 1], ["Tiến", 1]], [["16.300 nhân 80", "1.304.000 đ"]], 1304000, [["Cả nhóm năm người", 1304000]]),
    hop("Ghi việc phát sinh", "Chụp film lệnh 342 VẠN NHẤT", "1", "Số lần", [["Việc", "Chụp film, khung bảng lụa", "100.000 đ mỗi lần"]], [["Phú", 1], ["Hảo", 1], ["Tài", 1], ["Nhựt", 1], ["Tiến", 1]], [["1 nhân 100.000", "100.000 đ"]], 100000, [["Cả nhóm năm người", 100000]]),
  ],
  so: { cot: COT, ngay: [{ nhan: "30/08/2026" }], rows: [["342", "VẠN NHẤT", "Cán màng", "UV định hình", "16.300", 1404000, "Phú, Hảo, Tài, Nhựt, Tiến", true, "Chụp film, 1 lần"]] },
  luong: { ten: "Phạm Gia Phú", chuc: "Tổ trưởng cán màng", ngayCong: "24,5 và 3 chủ nhật", ghi: "Quỹ nhóm 105.491.142 đ. Đơn giá giờ của Phú lấy theo tỷ lệ 21% ở cột Q của sổ (dùng chia đơn giá giờ cho cả nhóm, không phải phần trăm quỹ Phú nhận). Thực nhận 30.322.963 đ gồm trích 5%, tiền giờ và khoản gõ tay.",
    rows: [["Trích tổ trưởng 5%", 5274557, "5% của quỹ nhóm 105.491.142 đ"], ["Chia theo giờ: 266 giờ nhân 93.080,4 đ", 24759391, "giờ công của Phú nhân đơn giá giờ"], ["Cộng bổ sung gõ tay", 289015, "cột R của sổ"]], tong: ["Phần khoán thực nhận theo sổ", 30322963] },
  lech: "Sổ chia theo giờ nhân hệ số gõ tay 0,24 / 0,29 / 0,18, phần mềm chia theo lương ca máy nên tiền từng người lệch sổ. Phần trích 5% của tổ trưởng khớp cách phần mềm làm (Tổ trưởng ăn chia).",
};

/* ---------- r. Thành phẩm: bảng giá chung, hàng Wipro ---------- */
CA.r = {
  ten: "Thành phẩm: số lượng nhân bảng giá chung, hàng Wipro tick phụ thu",
  mota: "Mỗi loại việc một đơn giá trong bảng chung; hàng Wipro dán băng keo 2 mặt có giá riêng 50 và 200 chọn bằng tick.",
  excel: [{ anh: "q1", nhan: "Bảng giá Thành phẩm: KHM 50, KCT3L 50, KCT5L 80 và ghi chú hàng Wipro 50 và 200" }, { anh: "r1g", nhom: 3, nhan: "Dòng lệnh 342 NAM HOA (KCT3L, 160.000) và dòng lệnh 101 WIPRO (KHM, 615.000)" }],
  nguon: 'Sheet "Thành phẩm" bảng F2:J8 (ô J3, J4 là ghi chú Wipro), dòng 306 (KCT3L NAM HOA) và dòng 313 (KHM WIPRO)',
  cauHinh: {
    congDoan: "Thành phẩm",
    congThuc: "sl_ghi * don_gia_khoan",
    chips: [["Bảng giá Thành phẩm", "don_gia_khoan", "theo mã việc", "KHM 50, KCT3L 50, KCT5L 80, KNHT 5, CDT 5, KVN3L 10"], ["Tick khi ghi", "wipro_bang_keo", "dán băng keo 2 mặt và đóng gói", "50 đ"], ["Tick khi ghi", "wipro_tui_dau_goi", "thêm bỏ 3 túi dầu gội và cột", "200 đ"]],
    khoi: [{ ten: "Hàng Wipro", head: ["Tick", "Đơn giá"], rows: [["Dán băng keo 2 mặt và đóng gói", "50"], ["Thêm bỏ 3 túi dầu gội và cột", "200"]] }],
  },
  nhap: [
    hop("Ghi sản lượng", "Lệnh 342 NAM HOA, 21/08/2026", "3.200", "Số lượng làm được", [["Việc", "KCT3L kiểm phẩm hộp carton 3 lớp", "50 đ"]], [["Linh", 1], ["Trinh", 1], ["Trinh (người thứ hai cùng tên)", 1], ["Dô", 1]], [["3.200 nhân 50", "160.000 đ"]], 160000, [["Cả nhóm bốn người", 160000]]),
    hop("Ghi sản lượng", "Lệnh 101 WIPRO, 21/08/2026", "12.300", "Số lượng làm được", [["Việc", "KHM kiểm phẩm hộp mềm, đóng gói", "50 đ"], ["Wipro", "dán băng keo 2 mặt và đóng gói", "50 đ, bằng giá KHM"]], [["Linh", 1], ["Trinh", 1], ["Trinh (người thứ hai cùng tên)", 1], ["Dô", 1]], [["12.300 nhân 50", "615.000 đ"]], 615000, [["Cả nhóm bốn người", 615000]]),
    { vd: true, ...hop("Ví dụ tick Wipro 200", "Wipro, thêm bỏ 3 túi dầu gội và cột", "1.000", "Số lượng làm được", [["Việc", "KHM kiểm phẩm hộp mềm, đóng gói", "50 đ"], ["Wipro", "thêm bỏ 3 túi dầu gội và cột", "đổi 50 thành 200"]], [["Linh", 1], ["Trinh", 1], ["Trinh (người thứ hai cùng tên)", 1], ["Dô", 1]], [["Không tick: 1.000 nhân 50", "50.000 đ"], ["Có tick: 1.000 nhân 200", "200.000 đ"]], 200000, [["Cả nhóm bốn người", 200000]]) },
  ],
  so: { cot: COT, ngay: [{ nhan: "21/08/2026" }], rows: [["342", "NAM HOA", "Thành phẩm", "KCT3L", "3.200", 160000, "Linh, Trinh, Trinh, Dô"], ["101", "WIPRO", "Thành phẩm", "KHM, Wipro dán băng keo", "12.300", 615000, "Linh, Trinh, Trinh, Dô", true]] },
  luong: { ten: "Linh", chuc: "Thợ thành phẩm", ngayCong: "", ghi: "Ví dụ chia đều: lương ca máy của bốn người trong nhóm không có trong sổ nên chia bằng nhau để thấy phiếu một người. Sổ chia quỹ theo giờ công, phần mềm chia theo lương ca máy nên số thật khác.",
    rows: [["Dòng lệnh 342, KCT3L", 160000, "góp vào quỹ nhóm bốn người"], ["Dòng lệnh 101, hàng Wipro", 615000, "góp vào quỹ nhóm bốn người"], ["Quỹ nhóm từ hai dòng", 775000, "160.000 cộng 615.000"], ["Phần của Linh, ví dụ chia đều bốn người", 193750, "775.000 chia 4, mỗi người trong nhóm cùng 193.750"]],
    tong: ["Phần khoán của Linh từ hai dòng thật, ví dụ chia đều", 193750] },
  lech: "Sổ không có dòng nào ăn giá Wipro 200 (chỉ ghi chú ở bảng), nên tick đổi giá chỉ có trong ví dụ; dòng Wipro thật 50 trùng giá KHM nên tick không đổi tiền. Đan khay Wipro (dòng 308) là mã khác, 150 đ mỗi nhịp.",
};

/* ---------- s. Cột dây: 2 dây, 5 lớp ---------- */
CA.s = {
  ten: "Cột dây: một dây, hai dây và carton 5 lớp",
  mota: "Cột một dây 30 đ, hai dây 35 đ; cột carton sóng 5 lớp 50 đ; chọn theo mã việc trên cùng một công đoạn.",
  excel: [{ anh: "r1", nhan: "Bảng giá bộ phận cột hàng: C5L 50, D2MEB 350, ĐK2M5 500" }, { anh: "r2", nhan: "Nhóm Khôm và Đến: dòng cột 2 dây 179.900 và dòng 5 lớp 108.000" }],
  nguon: 'Sheet "cột dây" bảng G2:J12, dòng CD-KHOM7 (CEB2, 5.140 nhân 35) và dòng CD-KHOM13 (C5L1, 2.160 nhân 50)',
  cauHinh: {
    congDoan: "Cột dây",
    congThuc: "sl_ghi * (don_gia_khoan + 5 * so_day_2 + 20 * sau_lop)",
    chips: [["Bảng giá Cột dây", "don_gia_khoan", "30 đ một dây hộp mềm, carton EB", "mã CEB1"], ["Tick khi ghi", "so_day_2", "cộng 5 đ", "cột hai dây, thành 35"], ["Tick khi ghi", "sau_lop", "cộng 20 đ", "carton sóng 5 lớp, thành 50"]],
    khoi: [{ ten: "Bảng giá đã gộp", head: ["Việc", "Tick", "Đơn giá"], rows: [["Cột 1 dây", "không", "30"], ["Cột 2 dây", "hai dây", "35"], ["Cột carton sóng 5 lớp", "5 lớp", "50"]] }],
  },
  nhap: [
    hop("Ghi sản lượng", "Cột dây lệnh 317 và 318 HOÀNG LONG, hai dây, ngày 01/08/2026", "5.140", "Số lượng làm được", [["Việc", "Cột hàng hộp mềm, carton EB", "30 đ"], ["Hai dây", "có", "cộng 5, thành 35"]], [["Khôm", 1], ["Đến", 1]], [["5.140 nhân 35", "179.900 đ"]], 179900, [["Khôm và Đến", 179900]]),
    hop("Ghi sản lượng", "Cột dây lệnh 253 POWERTECH, 5 lớp, ngày 02/08/2026", "2.160", "Số lượng làm được", [["Việc", "Cột hàng carton sóng", "30 đ"], ["5 lớp", "có", "thành 50"]], [["Khôm", 1], ["Đến", 1]], [["2.160 nhân 50", "108.000 đ"]], 108000, [["Khôm và Đến", 108000]]),
  ],
  so: { cot: COT, ngay: [{ nhan: "01/08/2026" }], rows: [["317 và 318", "HOÀNG LONG", "Cột dây", "hai dây", "5.140", 179900, "Khôm, Đến", true]], ngay2: [{ nhan: "02/08/2026" }], rows2: [["253", "POWERTECH", "Cột dây", "5 lớp", "2.160", 108000, "Khôm, Đến", true]] },
  luong: { ten: "Danh Khôm", chuc: "Thợ cột dây", ngayCong: "23,5 và 2,5 chủ nhật", ghi: "Hai dòng cộng 287.900 đ vào quỹ nhóm Khôm và Đến 20.545.110 đ, chia theo giờ 234,5 trên 497,5.",
    rows: [["Hai dòng ví dụ, 287.900 đ", Math.round(287900 * 234.5 / 497.5), "234,5 trên 497,5 giờ"]], tong: ["Phần khoán từ hai dòng ví dụ", Math.round(287900 * 234.5 / 497.5)] },
  lech: "Sổ có mã riêng CEB2 và C5L1; phần mềm gộp về một công đoạn Cột dây, mỗi mã là một bậc giá. Sổ chia theo giờ công, phần mềm chia theo lương ca máy nên tiền từng người lệch.",
};

/* ---------- t. Cắt: cuốn, đóng gói, cắt rơm kèm rũ rơm ---------- */
CA.t = {
  ten: "Cắt: theo cuốn, đóng gói, cắt rơm và rũ rơm",
  mota: "Cắt thành phẩm tính theo cuốn, đóng gói tính theo số, cắt rơm 150 đ mỗi kg và rũ rơm 150 đ mỗi kg; mỗi việc là một bậc riêng, người làm cả hai thì ghi hai lần ghi.",
  excel: [{ anh: "s1", nhan: "Bảng giá cắt: C2L 400, C3L 600, B2L 450, B3L 600 đ mỗi cuốn" }, { anh: "t1x", nhom: 2, nhan: "Ba dòng thật: PHUONG1 đóng gói thẻ (01/08), cắt rơm của Phương (19/08), rũ rơm của Đạt thử việc (10/08)" }, { anh: "s4", nhan: "Ghi chú: cắt rơm 150 đ mỗi kg, rũ rơm 150, cắt và rũ 300" }],
  nguon: 'Sheet "a Phương ct" bảng F1:J10, dòng 41 (PHUONG1, DGC), dòng 279 (CẮT RƠM), dòng 481 (Rũ rơm), ô K29; không có dòng cuốn nào trong tháng 08 ở sheet này',
  cauHinh: {
    congDoan: "Cắt",
    congThuc: "sl_ghi * (don_gia_khoan + 150 * ru_rom)",
    chips: [["Bảng giá Cắt", "don_gia_khoan", "theo mã việc", "C2L 400 đ mỗi cuốn, DGC 2, CR 150 mỗi kg"], ["Tick khi ghi", "ru_rom", "cộng 150 đ mỗi kg", "cắt cùng rũ là 300"], ["Đơn vị", "cuon", "đ mỗi cuốn", "cắt thành phẩm VCB"]],
    khoi: [{ ten: "Việc theo cuốn và theo số", head: ["Mã", "Việc", "Đơn giá"], rows: [["C2L", "Cắt thành phẩm 2 liên VCB", "400 đ mỗi cuốn"], ["B2L", "Bắt 2 liên VCB", "450 đ mỗi cuốn"], ["DGC", "Cân, đóng nhãn thẻ", "2 đ mỗi cái"], ["CR", "Cắt rơm", "150 đ mỗi kg"], ["RR", "Rũ rơm", "150 đ mỗi kg"]] }],
  },
  nhap: [
    { vd: true, ...hop("Ví dụ theo cuốn", "Cắt thành phẩm 2 liên VCB, sổ T08 không có dòng cuốn", "1.200", "Số cuốn", [["Việc", "C2L cắt thành phẩm 2 liên", "400 đ mỗi cuốn"]], [["Phương", 1]], [["1.200 nhân 400", "480.000 đ"]], 480000, [["Phương", 480000]]) },
    hop("Ghi sản lượng", "Lệnh 81 LOCK, ngày 01/08/2026", "120.200", "Số lượng làm được", [["Việc", "DGC cân, đóng nhãn thẻ", "2 đ"]], [["Phương", 1]], [["120.200 nhân 2", "240.400 đ"]], 240400, [["Phương", 240400]]),
    hop("Ghi sản lượng", "Cắt rơm lệnh 114, ngày 19/08/2026", "500", "Số kg", [["Việc", "CR cắt rơm", "150 đ mỗi kg"]], [["Phương", 1]], [["500 nhân 150", "75.000 đ"]], 75000, [["Phương", 75000]]),
    hop("Ghi sản lượng", "Rũ rơm lệnh 114, ngày 10/08/2026", "500", "Số kg", [["Việc", "Rũ rơm", "150 đ mỗi kg"]], [["Đạt, thử việc", 1]], [["500 nhân 150", "75.000 đ"]], 75000, [["Đạt", 75000]]),
  ],
  so: { cot: COT, nhom: [{ nhan: "01/08/2026", rows: [["81", "LOCK", "Cắt", "DGC, đóng gói thẻ", "120.200", 240400, "Phương"]] }, { nhan: "10/08/2026", rows: [["114", "NAM HOA", "Cắt", "rũ rơm", "500", 75000, "Đạt, thử việc", true]] }, { nhan: "19/08/2026", rows: [["114", "CẮT RƠM", "Cắt", "cắt rơm", "500", 75000, "Phương", true]] }] },
  luong: { ten: "Phương", chuc: "Thợ cắt", ngayCong: "", ghi: "Hai dòng thật của Phương cộng 315.400 đ. Dòng cuốn là ví dụ nên không cộng; dòng rũ rơm là của Đạt thử việc, đi theo phần thử việc.",
    rows: [["Đóng gói thẻ, lệnh 81", 240400, "120.200 nhân 2"], ["Cắt rơm, lệnh 114", 75000, "500 kg nhân 150"]], tong: ["Phần khoán từ hai dòng thật", 315400] },
  lech: "Sổ ghi hai dòng riêng: cắt rơm của Phương và rũ rơm của Đạt thử việc, 75.000 đ mỗi dòng; phần mềm ghi đúng như vậy, và nếu một người làm cả hai thì ghi thành hai lần ghi, 150 đ mỗi kg ở mỗi lần. Sổ T08 chỉ có bảng giá cuốn, không có dòng nào dùng.",
};

/* ---------- u. Xe tải: lượt xe bậc km, chia 60/40, đi một mình ---------- */
CA.u = {
  ten: "Xe tải: bậc km theo chặng, chia 60/40, tài xế đi một mình",
  mota: "Đã có ở lượt xe và phòng ban: chia 60% tài xế 40% phụ xe, bậc km tra theo từng chặng. Chỗ lệch với sổ là tài xế đi một mình: sổ cho 80%, phần mềm cho 100%.",
  excel: [{ anh: "u1g", nhom: 3, nhan: "Ba chặng ngày 01/08: km, đơn giá tra bậc và tiền từng chặng" }, { anh: "u2g", nhom: 1, nhan: "Bảng bậc km xe 5 tấn đủ tám bậc" }, { anh: "u4g", nhom: 2, nhan: "Chia lương khoán: tài xế K97 nhân 0,6 cộng K98 nhân 0,8, phụ xe 0,4" }],
  nguon: 'Sheet "xe tải a Việt" ô O1:P8, dòng 5 đến 7 (ngày 01/08), dòng 97 đến 99 và dòng 115 đến 117',
  cauHinh: {
    congDoan: "Phòng ban Xe tải (ngoài tab Khoán của công đoạn)",
    congThuc: "km_chang * don_gia_bac_km * phan_cua_nguoi, cộng từng chặng của lượt xe",
    chips: [["Phòng ban", "pct_tai_xe", "60", "khi có phụ xe, đi một mình thì 100"], ["Phòng ban", "pct_phu_xe", "40", "tổng hai phần bắt buộc 100"], ["Mức khoán xe", "bac_km", "theo bậc km", "tra theo km của từng chặng, không theo cả chuyến"]],
    khoi: [{ ten: "Bậc km xe 5 tấn", head: ["Đến km", "Đơn giá mỗi km"], rows: [["5", "19.800"], ["20", "12.320"], ["40", "9.020"], ["60", "7.920"], ["80", "6.930"], ["100", "5.940"], ["150", "4.950"], ["trên 150", "3.960"]] }, { ten: "Tài xế đi một mình", head: ["Sổ", "Phần mềm"], rows: [["80%", "100%, đã quyết ngày 24/08/2026"]] }],
  },
  nhap: [
    hop("Ghi lượt xe", "Ngày 01/08/2026: SVN, SSG, LOCK, SVN", "233", "Tổng km của ba chặng", [["Chặng 1", "113 km", "bậc đến 150 km, 4.950 đ"], ["Chặng 2", "46 km", "bậc đến 60 km, 7.920 đ"], ["Chặng 3", "74 km", "bậc đến 80 km, 6.930 đ"]], [["Việt", 1], ["Tín", 1]], [["113 nhân 4.950", "559.350 đ"], ["46 nhân 7.920", "364.320 đ"], ["74 nhân 6.930", "512.820 đ"]], 1436490, [["Việt 60%", Math.round(1436490 * 0.6)], ["Tín 40%", Math.round(1436490 * 0.4)]]),
    hop("Ghi lượt xe", "Việt đi một mình, theo tổng K98 của sổ", "1", "Số lượt", [["Phụ xe", "không có", "tài xế ăn 100%"]], [["Việt", 1]], [["Tổng khoán km của các lượt một mình", "1.513.820 đ"]], 1513820, [["Việt 100%", 1513820]]),
  ],
  so: { cot: ["Chuyến", "Điểm đi và đến", "Công đoạn", "Tuỳ chọn", "Số km", "Tiền", "Người tham gia"], ngay: [{ nhan: "01/08/2026" }], rows: [["01/08", "SVN, SSG, LOCK, SVN", "Khoán km", "xe 5 tấn, 3 chặng", "233", 1436490, "Việt, Tín", true]] },
  luong: { ten: "Nguyễn Văn Việt", chuc: "Tài xế xe 5 tấn", ngayCong: "24", ghi: "Sổ ra 17.634.826 đ vì cho đi một mình 80% (K97 nhân 0,6 cộng K98 nhân 0,8). Phần mềm: 60% của 27.372.950 đ chuyến đi cùng phụ xe và 100% của 1.513.820 đ chuyến đi một mình, nên cao hơn sổ 302.764 đ.",
    rows: [["Chuyến đi cùng phụ xe, 27.372.950 đ", 16423770, "tài xế 60%"], ["Chuyến đi một mình, 1.513.820 đ", 1513820, "tài xế 100%"]], tong: ["Phần khoán km trên phiếu", 17937590] },
  lech: "Đã đọc code. Khi ghi theo lượt xe, phần mềm tra bậc km theo từng chặng giống sổ nên chuyến ngày 01/08 ra đúng 1.436.490 đ (559.350 cộng 364.320 cộng 512.820). Chỉ đường cũ, một ô km cho cả chuyến, mới tra theo cả chuyến: 233 km nhân 3.960 là 922.680 đ, thấp hơn sổ. Chia 60/40 đã có ở phòng ban. Chỗ lệch thật: tài xế đi một mình phần mềm cho 100% (đã quyết ngày 24/08/2026), sổ cho 80%, nên phiếu Việt cao hơn sổ 302.764 đ. Từ 15/09/2026 tài xế và phụ xe không ăn bù lỗ.",
};

CA.b.lech = (CA.b.lech || "") + " Sổ còn năm dòng đục lỗ quên cộng 324.900 đ; phần mềm tính đủ nên cao hơn sổ, coi là sổ sai.";
CA.h.lech = (CA.h.lech || "") + " Sổ có dòng GID1 ghi giá 20 trong khi bảng là 10; kế toán gõ đè, phần mềm theo bảng.";
THU_TU.push("j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u");

/* ---------- Mục Không phủ: kế toán sửa tay hoặc chủ đã bỏ ---------- */
const KHONG_PHU = [
  { ma: "v1", ten: "Việc trả theo giờ có nhân 1,5 khi tăng ca (thành phẩm, dọn kho)", anh: [["u1", "Thành phẩm dòng 121: lao bột và đóng thùng 3 người, 892.046, ô O121 là 3,5 nhân 1,5"], ["u2", "Duy dọn kho 8h đến 11h, 165.865"]], lyDo: "Tiền tính bằng tổng lương chia 26 chia 8 nhân giờ hành chính, cộng phần vị trí và trách nhiệm chia 26 chia 8 nhân giờ tăng ca nhân 1,5. Chip tien_gio chỉ lấy vị trí cộng trách nhiệm và không nhân 1,5 nên lệch.", nhom: "da", tay: true, quyet: "Chủ đã quyết 23/10: kế toán ghi bằng một dòng tay ở cuối Sổ sản lượng của màn Khoán theo tổ (khoan_dong_tay). Hình minh hoạ dòng tay ở ngay trên." },
  { ma: "v2", ten: "Canh dán khi lệnh vắt hai kỳ, và số lần chạy kế toán gõ tay", anh: [["u3", "Sheet DÁN: cộng bổ sung tiền canh máy tháng 6 và tháng 7, gõ tay"]], lyDo: "Kỳ trước chốt chia ít lần nên tổng canh vượt 50.000; sổ cộng bù bằng ô gõ tay. Số lần chạy cũng gõ tay và chỉ khớp 233 trên 273 dòng khi đếm theo lần ghi.", nhom: "da", quyet: "Chủ đã quyết 23/10: không quyết toán chéo kỳ tự động, kế toán sửa bằng ba chỗ gõ tay đã có: ô Tiền của lần ghi, dòng tay cuối sổ, cột Cộng thêm." },
  { ma: "v3", ten: "Thử việc: kíp 80/20 rồi 65/35, nhóm Dán 8,28 triệu", anh: [["u4a", "Sheet DÁN: nhóm thử việc trong bảng chia quỹ, ngoài bảng chia chính"], ["u4b", "Sheet Bế Linh: kíp 65/25/10, 80/20, 75/15/10"]], lyDo: "Nhóm thử việc ăn tỷ lệ riêng và quỹ riêng, không vào bảng chia; phần mềm không có chỗ khai theo tình trạng thử việc.", nhom: "da", quyet: "Chủ đã quyết 21/10: thử việc khoán về 0; kế toán trả phần của nhóm thử việc bằng ba chỗ gõ tay đã có: ô Tiền của lần ghi, dòng tay cuối sổ, cột Cộng thêm." },
  { ma: "v4", ten: "Hệ số 0,7 của Than", anh: [["u5", "Than-cc: lương sản phẩm bằng cắt SVN cộng cắt MĐ nhân 0,7 cộng phần riêng"]], lyDo: "Một người ăn hệ số nhân riêng; ở sổ Duy cũng có công thức nhân 0,7 cho phần cắt.", nhom: "da", quyet: "Chủ đã quyết 21/10: không làm hệ số riêng cho một người." },
  { ma: "v5", ten: "Bế đờ mi decal chỉ bế tay", anh: [["u6", "Bảng mã bế: BDMC, BDMM, ghi chú chỉ bế tay, không bế máy tự động"]], lyDo: "Quy tắc chặn theo loại hàng, hệ thống không có chỗ khai.", quyet: "Chưa có quyết định của chủ; tài liệu đối chiếu xếp nhóm 3. Phần mềm không chặn, thợ tự biết." },
  { ma: "v6", ten: "Nhựt khác tổ, trả riêng ngoài bảng chia", anh: [["u7a", "Cột dây: bốn dòng do Nhựt làm, 153.600 trả riêng"], ["u7b", "Bảng chia nhóm Khôm và Đến, không có Nhựt"]], lyDo: "Tick người làm chọn được người tổ khác, nhưng bảng chia riêng thì không.", quyet: "Chưa có ngày chốt; kế toán trả riêng." },
  { ma: "v7", ten: "Chia theo giờ của Gỡ phôi, Dán, Thành phẩm, Cột dây", anh: [["u8", "Gỡ phôi: quỹ chia theo (ngày công cộng chủ nhật) nhân 8 cộng tăng ca"], ["u7b", "Cột dây: bảng chia theo giờ"]], lyDo: "Sổ chia quỹ nhóm theo giờ công; phần mềm chia theo lương ca máy của người được tick.", nhom: "da", quyet: "Chủ đã quyết 21/10: mọi tổ chia theo lương ca máy; cuối tháng mỗi người ăn bên cao hơn giữa lương khoán và lương thời gian (đã quyết 19 và 20/10). Tiền từng người lệch sổ là đúng thiết kế, không phải lỗi." },
  { ma: "v8", ten: "Số 5,128… và dòng 10% tổng bài in", anh: [["u9", "Sheet 7: ô K5 ghi 10% tổng bài in, ô K8 chỉ có số 5"]], lyDo: "Không ô tiền nào đọc hai ô này. Số 5,128… tìm không ra ô nào trên bản 12.09 để chụp.", quyet: "Câu hỏi còn mở, chưa có quyết định của chủ." },
  { ma: "v9", ten: "Phủ UV 25 đ mỗi con", anh: [["u10", "Cán màng: ô K2 ghi phủ UV 25 đ mỗi con"]], lyDo: "Không dòng nào trong T08 dùng, phần mềm chưa có công đoạn này.", quyet: "Câu hỏi còn mở: còn dùng không, chưa có quyết định." },
  { ma: "v10", ten: "Định mức xăng dầu xe", anh: [["u11", "Xe 5 tấn: định mức 15 lít mỗi 100 km, chênh lít nhân đơn giá, 2.703.829"]], lyDo: "Ô tiền tính ra nhưng không ô lương nào đọc.", quyet: "Chưa quyết (tài liệu đối chiếu mục 5, khoản 7); phần mềm chưa tính." },
  { ma: "v11", ten: "Thợ in ăn công nhật, 'lấy bên cao hơn' không có công thức", anh: [["x5", "Sheet 5: cột Lương bù lỗ và Lương vượt năng suất; sổ in chỉ để đối chiếu"]], lyDo: "Cách trả thật nằm ngoài sổ; ô chọn do người.", quyet: "Chưa có quyết định riêng; cách trả thật ngoài sổ, phần mềm chia theo khoán." },
  { ma: "v12", ten: "Cột J của máy 2 màu và lương vượt năng suất lấy từ file ngoài", anh: [], lyDo: "Hai chỗ này nằm ở file lk_2mau.xlsx và ô '[1]5'!F215, không có trong sổ T08 bản 12.09 nên không chụp được ảnh.", quyet: "Cột J: đã quyết 20/10, Huy ăn khoán. Lương vượt năng suất từ file ngoài: không có nguồn, chưa quyết." },
  { ma: "v13", ten: "Cột lương cán màng ở TH SL báo canmang!#REF!", anh: [], lyDo: "Sheet TH SL không mở được trong bản 12.09 nên không chụp được ảnh ô lỗi.", quyet: "Không đối chiếu được, chưa quyết." },
];
for (const k of KHONG_PHU) if (!k.nhom) k.nhom = "cho";
