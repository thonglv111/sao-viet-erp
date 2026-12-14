/* Cấu hình tab Khoán của công đoạn cho từng trường hợp, theo khuôn mockup đã chốt tab-khoan-cong-thuc (bản ghép).
   Chỉ dùng chip có thật trong backend/app/services/bien_cong_thuc.py (SYS_CHIP bên dưới) hoặc chip tự khai của chính công đoạn.
   Mỗi cd có công thức máy sẽ chạy (sau) và bộ số thử (thu). Mảng kiem gồm các lần ghi trong trường hợp, máy tính lại để so với tiền ở bước 4. */

/* Chip hệ thống có thật, nhãn và giải thích lấy từ bien_cong_thuc.py. loai: "0/1" là chip có thể khai giá trị riêng theo công đoạn. */
const SYS_CHIP = [
  { ma: "sl_ghi", ten: "SL ghi", nhom: "lan", goi: "Số lượng thợ ghi ở lần ghi, cột Số lượng ở Việc của tổ." },
  { ma: "so_lan_chay", ten: "Số lần ghi sản lượng", nhom: "lan", goi: "Số lần ghi của cùng lệnh ở cùng công đoạn tính tới cuối kỳ lương, tối thiểu 1." },
  { ma: "so_lan_thu_viec", ten: "Số lần ghi có thử việc", nhom: "lan", goi: "Trong số lần ghi, số lần có người đang thử việc làm." },
  { ma: "chay_tiep", ten: "Chạy tiếp", nhom: "lan", goi: "1 khi lần ghi liền trước trên cùng máy là chính lệnh này và cùng ngày.", loai: "0/1" },
  { ma: "dai_in", ten: "Dài tờ in", nhom: "lenh", goi: "Dài tờ chạy máy in, đơn vị mét." },
  { ma: "rong_in", ten: "Rộng tờ in", nhom: "lenh", goi: "Rộng tờ chạy máy in, đơn vị mét." },
  { ma: "dai_tp", ten: "Dài sản phẩm", nhom: "lenh", goi: "Dài khổ thành phẩm của lệnh, đơn vị mét." },
  { ma: "rong_tp", ten: "Rộng sản phẩm", nhom: "lenh", goi: "Rộng khổ thành phẩm của lệnh, đơn vị mét." },
  { ma: "so_mau", ten: "Số màu in", nhom: "lenh", goi: "Số kẽm một tay, đổi theo quy cách in." },
  { ma: "so_con", ten: "Số con/tờ in", nhom: "lenh", goi: "Một tờ in ra mấy cái, theo bình bài của lệnh." },
  { ma: "dinh_luong", ten: "Định lượng giấy", nhom: "lenh", goi: "Định lượng giấy, kg/m², bằng gsm chia 1.000." },
  { ma: "trung_khuon", ten: "Trùng khuôn", nhom: "lenh", goi: "1 khi lần ghi liền trước trên cùng máy dùng cùng bộ khuôn.", loai: "0/1" },
  { ma: "khuon_moi", ten: "Khuôn mới", nhom: "lenh", goi: "1 khi đây là lần ghi đầu tiên dùng khuôn do lệnh làm mới.", loai: "0/1" },
  { ma: "tu_tro", ten: "Tự trở", nhom: "lenh", goi: "1 khi quy cách in là tự trở hoặc trở nhíp.", loai: "0/1" },
  { ma: "muc_uv", ten: "Mực UV", nhom: "lenh", goi: "1 khi lệnh chạy mực UV.", loai: "0/1" },
  { ma: "gia_gom_uv", ten: "Giá đã gồm UV", nhom: "lenh", goi: "1 khi bậc giá của lần ghi đã gồm mực UV.", loai: "0/1" },
  { ma: "gia_co_dinh", ten: "Giá cố định", nhom: "gia", goi: "Giá cố định của tổ ghi, theo bậc nếu công đoạn chia bậc." },
  { ma: "don_gia_khoan", ten: "Đơn giá khoán", nhom: "gia", goi: "Đơn giá của tổ ghi, máy không tự nhân, muốn theo sản lượng thì nhân với SL ghi." },
];

const CH = {};
const IN = "gia_co_dinh + max(0, sl_ghi - 3000) * don_gia_khoan";

CH.a = {
  cd: { ten: "Bài in", donVi: "tờ", to: "Máy in 2 màu", bacTen: "Bậc giá", bac: [
    { ten: "A, in CMYK", gcd: 150000, dg: 30 }, { ten: "B, in Pantone", gcd: 225000, dg: 30 },
    { ten: "C, in CMYK có UV", gcd: 300000, dg: 60, gom: 1 }, { ten: "D, in Pantone có UV", gcd: 450000, dg: 40, gom: 1 }],
    tc: [], he: [], sau: IN, thu: { sl: 7500, bac: 2, v: {} } },
  kiem: [{ sl: 7500, bac: 2, v: {}, ra: 570000 }],
  lenh: ["Số màu in", "Mực UV"],
};
CH.b = {
  cd: { ten: "Bế", donVi: "tờ", to: "Tổ bế Kiệt và Tâm", bacTen: "Loại khuôn", bac: [
    { ten: "KDCM, khuôn đứt cấn mới", gcd: 80000, dg: 40 }, { ten: "BCTC, bế carton cũ", gcd: 50000, dg: 70 }],
    tc: [{ ma: "so_lo", ten: "Số lỗ chọc", kieu: "bang", goi: "Thợ gõ số lỗ chọc trên mỗi tờ.", hang: [{ tu: 1, den: 6, ra: 20 }, { tu: 7, den: null, ra: 50 }] }],
    he: [], sau: "gia_co_dinh * (1 - trung_khuon) + sl_ghi * (don_gia_khoan + so_lo)", thu: { sl: 15750, bac: 0, v: { so_lo: 3 } } },
  kiem: [{ sl: 15750, bac: 0, v: { so_lo: 3 }, ra: 1025000 }, { sl: 1530, bac: 1, v: { trung_khuon: 1 }, ra: 107100 }],
  lenh: ["Trùng khuôn"],
};
CH.c = {
  cd: { ten: "Bế", donVi: "tờ", to: "Tổ bế Hòa", bacTen: "Loại khuôn", bac: [{ ten: "BCTC, bế carton cũ", gcd: 60000, dg: 100 }, { ten: "KN21M, giấy nhãn C210 trở lên, khuôn mới", gcd: 80000, dg: 60 }, { ten: "BCT5LM, bế carton mới 5 lớp", gcd: 80000, dg: 150 }],
    tc: [], he: [], sau: "gia_co_dinh * (1 - trung_khuon) + sl_ghi * don_gia_khoan", thu: { sl: 905, bac: 0, v: {} } },
  kiem: [{ sl: 905, bac: 0, v: {}, ra: 150500 }, { sl: 53, bac: 0, v: {}, ra: 65300, chiDoi: true }, { sl: 6020, bac: 1, v: {}, ra: 441200, chiDoi: true }, { sl: 2018, bac: 2, v: {}, ra: 382700, chiDoi: true }],
  lenh: ["Trùng khuôn"],
};
CH.d = {
  cd: { ten: "Bế", donVi: "tờ", to: "Tổ bế Cường", bacTen: "Loại khuôn", bac: [{ ten: "BCT5LC, bế carton cũ 5 lớp", gcd: 60000, dg: 0 }],
    tc: [{ ma: "gia_nhip", ten: "Giá nhịp theo khách", kieu: "khach", goi: "Giá một nhịp bế, tra theo khách của lệnh.", mac_dinh: 150, bang: [{ ten: "Đại Thắng Lợi", ra: 300 }, { ten: "Hải Phát", ra: 220 }] }],
    he: [], sau: "gia_co_dinh * (1 - trung_khuon) + sl_ghi * gia_nhip", thu: { sl: 1110, bac: 0, v: { khach: "Đại Thắng Lợi" } } },
  kiem: [{ sl: 1110, bac: 0, v: { khach: "Đại Thắng Lợi" }, ra: 393000 }],
  lenh: ["Trùng khuôn", "Khách của lệnh"],
};
CH.e = {
  cd: { ten: "Dán", donVi: "sản phẩm", to: "Tổ dán", bacTen: "Mã hàng dán", bac: [{ ten: "MDT1EB, dán tự động 1 mảnh sóng EB, đóng thùng", gcd: 50000, dg: 90 }, { ten: "GTX, gấp tờ xả hàng", gcd: 0, dg: 25 }, { ten: "ĐTL, dán tự động bỏ palet hoặc thùng", gcd: 50000, dg: 15 }, { ten: "SPN, dán tự động suppor dưới 60 cm", gcd: 0, dg: 45 }],
    tc: [], he: [], sau: "sl_ghi * don_gia_khoan + gia_co_dinh / max(1, so_lan_chay)", thu: { sl: 1400, bac: 0, v: { so_lan_chay: 3 } } },
  kiem: [{ sl: 1400, bac: 0, v: { so_lan_chay: 3 }, ra: 142667 }, { sl: 6100, bac: 1, v: {}, ra: 152500, chiDoi: true }, { sl: 24474, bac: 2, v: { so_lan_chay: 1 }, ra: 417110, chiDoi: true }, { sl: 6881, bac: 3, v: {}, ra: 309645, chiDoi: true }],
  lenh: ["Số lần ghi sản lượng"],
};
CH.f = {
  cd: { ten: "Bồi", donVi: "tờ", to: "Tổ bồi Giang", bacTen: "Mã hàng bồi", bac: [{ ten: "BCT3LEB", gcd: 0, dg: 140 }],
    tc: [{ ma: "boi_tay", ten: "Bồi tay", kieu: "tick", goi: "Thợ tick khi bồi bằng tay.", co: 30, khong: 0 }],
    he: [], sau: "dai_tp * rong_tp * sl_ghi * (don_gia_khoan + boi_tay)", thu: { sl: 3540, bac: 0, v: { boi_tay: 1, dai_tp: 0.65, rong_tp: 0.44 } } },
  kiem: [{ sl: 3540, bac: 0, v: { boi_tay: 1, dai_tp: 0.65, rong_tp: 0.44 }, ra: 172115 }],
  lenh: ["Dài sản phẩm", "Rộng sản phẩm"],
};
CH.g = {
  cd: { ten: "Cắt", donVi: "tờ", to: "Tổ cắt Duy", bacTen: "Việc cắt", bac: [{ ten: "Cắt xả cuộn", gcd: 0, dg: 110 }, { ten: "Cắt tờ", gcd: 0, dg: 130 }],
    tc: [], he: [], sau: "(dai_in * 100) * (rong_in * 100) * (dinh_luong * 1000) * sl_ghi / 1000000 * don_gia_khoan",
    thu: { sl: 13300, bac: 0, v: { dai_in: 1.08, rong_in: 0.89, dinh_luong: 0.029 } } },
  kiem: [{ sl: 13300, bac: 0, v: { dai_in: 1.08, rong_in: 0.89, dinh_luong: 0.029 }, ra: 407808 }, { sl: 8740, bac: 0, v: { dai_in: 0.89, rong_in: 0.98, dinh_luong: 0.028 }, ra: 234789 }],
  lenh: ["Dài tờ in", "Rộng tờ in", "Định lượng giấy"],
};
CH.h = {
  cd: { ten: "Gỡ phôi", donVi: "tờ", to: "Tổ gỡ phôi", bacTen: "Số con mỗi tờ", bac: [{ ten: "Từ 5 con mỗi tờ", gcd: 0, dg: 5 }, { ten: "Từ 1 đến 4 con mỗi tờ", gcd: 0, dg: 10 }],
    tc: [], he: [], sau: "sl_ghi * don_gia_khoan", thu: { sl: 13560, bac: 0, v: {} } },
  kiem: [{ sl: 13560, bac: 0, v: {}, ra: 67800 }, { sl: 7260, bac: 0, v: {}, ra: 36300 }],
  lenh: ["Số con/tờ in"],
};
CH.i = {
  cd: { ten: "Bế", donVi: "tờ", to: "Tổ bế Kiệt và Tâm", bacTen: "Loại khuôn", bac: [{ ten: "KDCC, khuôn đứt cấn cũ", gcd: 50000, dg: 40 }],
    tc: [], he: [], sau: "gia_co_dinh * (1 - trung_khuon) + sl_ghi * don_gia_khoan", thu: { sl: 6850, bac: 0, v: {} } },
  kiem: [{ sl: 6850, bac: 0, v: {}, ra: 324000 }, { sl: 110, bac: 0, v: { trung_khuon: 1 }, raCT: 4400, ra: 0, khongTra: true }],
  lenh: ["Trùng khuôn"],
};
CH.j = {
  cd: { ten: "Bài in", donVi: "tờ", to: "Máy 5 và máy 6", bacTen: "Bậc giá", bac: [
    { ten: "Máy 5, B 3 đến 4 màu", gcd: 180000, dg: 30 }, { ten: "Máy 5, F 5 màu", gcd: 240000, dg: 35 }, { ten: "Máy 6 Mitsu, F 5 màu", gcd: 375000, dg: 40 }],
    tc: [{ ma: "thay_kem", ten: "Thay kẽm", kieu: "tick", goi: "Thợ tick khi thay một kẽm giữa lệnh để chạy tiếp.", co: 100000, khong: 0 },
         { ma: "xuong_bai", ten: "Xuống bài", kieu: "tick", goi: "Thợ tick khi xuống bài do lỗi máy hoặc bộ phận khác, trả một nửa giá bài.", co: 0.5, khong: 0 }],
    he: [], sau: "(gia_co_dinh + thay_kem) * (1 - xuong_bai) + max(0, sl_ghi * (1 + tu_tro) - 3000) * don_gia_khoan",
    thu: { sl: 3500, bac: 1, v: { tu_tro: 1 } } },
  kiem: [{ sl: 3500, bac: 1, v: { tu_tro: 1 }, ra: 380000 }, { sl: 1000, bac: 2, v: { thay_kem: 1 }, ra: 475000 }, { sl: 0, bac: 0, v: { xuong_bai: 1 }, ra: 90000 }],
  lenh: ["Tự trở", "Số màu in"],
};
CH.k = {
  cd: { ten: "Bài in", donVi: "tờ", to: "Máy 7 và máy 4", bacTen: "Bậc giá", bac: [{ ten: "Máy 7, B 4 màu", gcd: 250000, dg: 30 }, { ten: "Máy 4, B 4 màu", gcd: 300000, dg: 40 }],
    tc: [], he: [], sau: IN, thu: { sl: 5150, bac: 0, v: {} } },
  kiem: [{ sl: 5150, bac: 0, v: {}, ra: 314500 }, { sl: 5150, bac: 1, v: {}, ra: 386000 }],
  lenh: ["Số màu in"],
};
CH.l = {
  cd: { ten: "Bài in", donVi: "tờ", to: "Máy 2 màu và máy 7", bacTen: "Bậc giá", bac: [{ ten: "Máy 2 màu, A 1 đến 2 màu", gcd: 150000, dg: 30 }, { ten: "Máy 7, C", gcd: 275000, dg: 30 }],
    tc: [{ ma: "metaline", ten: "UV cán metaline", kieu: "tick", goi: "Thợ tick khi tờ in mực UV có cán màng metaline.", co: 3, khong: 1 }],
    he: [{ ma: "muc_uv", co: 2, khong: 1 }], sau: "(gia_co_dinh + max(0, sl_ghi - 3000) * don_gia_khoan) * max(metaline, muc_uv)",
    thu: { sl: 2100, bac: 0, v: { muc_uv: 1 } } },
  kiem: [{ sl: 2100, bac: 0, v: { muc_uv: 1 }, ra: 300000 }, { sl: 3000, bac: 1, v: { muc_uv: 1, metaline: 1 }, ra: 825000 }],
  lenh: ["Mực UV", "Số màu in"],
};
CH.m = { cd: CH.l.cd, kiem: [{ sl: 2200, bac: 0, v: { muc_uv: 1 }, ra: 300000 }, { sl: 2100, bac: 0, v: { muc_uv: 1 }, ra: 300000 }], lenh: ["Mực UV"] };
CH.n = {
  cd: { ten: "Bài in", donVi: "tờ", to: "Máy 7", bacTen: "Bậc giá", bac: [{ ten: "Máy 7, B 4 màu", gcd: 250000, dg: 30 }],
    tc: [], he: [], sau: IN, thu: { sl: 5150, bac: 0, v: {} } },
  kiem: [{ sl: 5150, bac: 0, v: {}, ra: 314500 }, { sl: 5150, bac: 0, v: {}, ra: 314500, vang: true }],
  lenh: ["Số màu in"],
};
CH.o = {
  cd: { ten: "Bế", donVi: "tờ", to: "Tổ bế Cường và Bằng", bacTen: "Loại khuôn", bac: [{ ten: "KN21M, giấy nhãn, khuôn mới", gcd: 80000, dg: 40 }],
    tc: [], he: [], sau: "gia_co_dinh * (1 - trung_khuon) + sl_ghi * (don_gia_khoan + if(dinh_luong > 0.2, 20, 0))",
    thu: { sl: 700, bac: 0, v: { dinh_luong: 0.21 } } },
  kiem: [{ sl: 700, bac: 0, v: { dinh_luong: 0.21 }, ra: 122000 }],
  lenh: ["Trùng khuôn", "Định lượng giấy"],
};
CH.p = {
  cd: { ten: "Bế", donVi: "tờ", to: "Tổ bế Nhất, Cường, Tùng", bacTen: "Loại khuôn", bac: [
    { ten: "EKM tổ Nhất, ép kim mới", gcd: 80000, dg: 60 }, { ten: "EKM tổ Cường, ép kim mới", gcd: 80000, dg: 100 },
    { ten: "KDCM, khuôn đứt cấn mới", gcd: 80000, dg: 40 }, { ten: "BNM, bế nổi mới", gcd: 80000, dg: 80 }, { ten: "BNC tổ Nhất, bế nổi cũ", gcd: 50000, dg: 40 }, { ten: "EKC tổ Nhất, ép kim cũ", gcd: 50000, dg: 60 }],
    tc: [], he: [], sau: "gia_co_dinh * (1 - trung_khuon) + sl_ghi * don_gia_khoan", thu: { sl: 4300, bac: 0, v: {} } },
  kiem: [{ sl: 4300, bac: 0, v: {}, ra: 338000 }, { sl: 1000, bac: 2, v: {}, ra: 120000 }, { sl: 1000, bac: 3, v: {}, ra: 160000 }, { sl: 1773, bac: 2, v: {}, ra: 150920 }, { sl: 650, bac: 4, v: {}, ra: 76000 }, { sl: 660, bac: 5, v: {}, ra: 89600 }],
  lenh: ["Trùng khuôn"],
};
CH.q = {
  cd: { ten: "Cán màng", donVi: "tờ", to: "Tổ cán màng Phú", bacTen: "Việc cán màng", bac: [{ ten: "UV định hình", gcd: 0, dg: 80 }],
    tc: [], he: [], sau: "sl_ghi * don_gia_khoan", thu: { sl: 16300, bac: 0, v: {} },
    ps: [{ ten: "Chụp film", don_gia: 100000, don_vi: "lần" }] },
  kiem: [{ sl: 16300, bac: 0, v: {}, ra: 1304000 }],
  lenh: [],
};
CH.r = {
  cd: { ten: "Thành phẩm", donVi: "sản phẩm", to: "Tổ thành phẩm", bacTen: "Mã việc", bac: [{ ten: "KHM, kiểm phẩm hộp mềm", gcd: 0, dg: 50 }, { ten: "KCT3L, kiểm phẩm carton 3 lớp", gcd: 0, dg: 50 }],
    tc: [{ ma: "tui_dau_goi", ten: "Thêm bỏ 3 túi dầu gội và cột", kieu: "tick", goi: "Thợ tick cho hàng Wipro thêm bỏ 3 túi dầu gội và cột.", co: 200, khong: 0 }],
    he: [], sau: "sl_ghi * max(don_gia_khoan, tui_dau_goi)", thu: { sl: 12300, bac: 0, v: {} } },
  kiem: [{ sl: 12300, bac: 0, v: {}, ra: 615000 }, { sl: 3200, bac: 1, v: {}, ra: 160000 }, { sl: 1000, bac: 0, v: { tui_dau_goi: 1 }, ra: 200000 }],
  lenh: [],
};
CH.s = {
  cd: { ten: "Cột dây", donVi: "cái", to: "Tổ cột dây Khôm và Đến", bacTen: "Mã cột", bac: [{ ten: "CEB1, một dây", gcd: 0, dg: 30 }, { ten: "CEB2, hai dây", gcd: 0, dg: 35 }, { ten: "C5L1, carton 5 lớp", gcd: 0, dg: 50 }],
    tc: [], he: [], sau: "sl_ghi * don_gia_khoan", thu: { sl: 5140, bac: 1, v: {} } },
  kiem: [{ sl: 5140, bac: 1, v: {}, ra: 179900 }, { sl: 2160, bac: 2, v: {}, ra: 108000 }],
  lenh: [],
};
CH.t = {
  cd: { ten: "Cắt", donVi: "cái", to: "Tổ cắt Phương", bacTen: "Mã việc", bac: [{ ten: "DGC, cân đóng nhãn thẻ", gcd: 0, dg: 2, dv: "cái" }, { ten: "CR, cắt rơm", gcd: 0, dg: 150, dv: "kg" }, { ten: "RR, rũ rơm", gcd: 0, dg: 150, dv: "kg" }, { ten: "C2L, cắt thành phẩm 2 liên", gcd: 0, dg: 400, dv: "cuốn" }],
    tc: [], he: [], sau: "sl_ghi * don_gia_khoan", thu: { sl: 120200, bac: 0, v: {} } },
  kiem: [{ sl: 120200, bac: 0, v: {}, ra: 240400 }, { sl: 500, bac: 1, v: {}, ra: 75000 }, { sl: 500, bac: 2, v: {}, ra: 75000 }, { sl: 1200, bac: 3, v: {}, ra: 480000 }],
  lenh: [],
};
CH.u = { cd: null, kiem: [] };

/* Hình 2b: những thứ KHÔNG nằm ở tab Khoán của công đoạn, đặt đúng màn của chúng. moi=true là phần thêm mới theo spec 2026-12-14. */
const KHAC = {
  luongca: (nguoi) => ({ man: "Lương, Lương nhân viên, Sửa lương", moi: false, ten: "Lương ca máy của người", doc: "Khi lần ghi tick một tập người không trùng kíp nào, tiền chia theo tỷ lệ lương ca máy của đúng những người được tick. Ngày có người vắng thì tỷ lệ tự chia lại cho người có mặt.",
    head: ["Người", "Lương ca máy", "Tỷ lệ khi đủ người"], rows: nguoi }),
  kip: (nguoi, ten) => ({ man: "Chỉnh sửa tổ, tab Kíp chia tiền", moi: true, ten: ten || "Kíp chia tiền cố định", doc: "Tick đúng người của kíp thì chia theo tỷ lệ kíp, tỷ lệ được chụp vào lần ghi. Tick khác kíp thì máy chia theo lương ca máy.",
    head: ["Người trong kíp", "Tỷ lệ"], rows: nguoi }),
  buLo: (nguoi) => ({ man: "Lương, Lương nhân viên, Sửa lương", moi: false, ten: "Bù lỗ theo công", doc: "Phần khoán của tháng được so với lương bù lỗ theo công, lấy số cao hơn. Đây là cách tính đang chạy, không đổi.",
    head: ["Người", "Mức tháng", "Chia ngày chuẩn"], rows: nguoi }),
  buLoCoDinh: (nguoi) => ({ man: "Lương, Lương nhân viên, Sửa lương", moi: true, ten: "Bù lỗ cố định của người", doc: "Ô mới trong hồ sơ lương. Có số thì bù lỗ của người này là đúng số đó cả tháng, không nhân theo công; để trống thì dùng bù lỗ theo công như cũ.",
    head: ["Người", "Bù lỗ cố định một tháng", "Cách lấy"], rows: nguoi }),
  chiTieu: (rows) => ({ man: "Lương, Cấu hình lương, Chỉ tiêu ngày", moi: false, ten: "Chỉ tiêu ngày và tăng ca khoán", doc: "Của tổ, không nằm ở công đoạn. Tổng tiền bài trong ngày trừ chỉ tiêu, nhân hệ số, âm tính 0.",
    head: ["Khoản", "Giá trị"], rows }),
  toTruong: (rows) => ({ man: "Lương, Cấu hình lương, Tổ trưởng", moi: false, ten: "Trách nhiệm tổ trưởng", doc: "Của tổ, trích từ quỹ khoán của tổ trước khi chia cho người. Màn đang có, không đổi.",
    head: ["Khoản", "Giá trị"], rows }),
  kmXe: (rows, rows2) => ({ man: "Lương, Cấu hình lương, Khoán km", moi: false, ten: "Bậc km xe 5 tấn, chia tiền chuyến cho kíp xe", doc: "Của phòng ban xe tải. Mỗi chặng của lượt xe tra bậc theo số km của chặng.",
    head: ["Đến km", "Đơn giá mỗi km"], rows, phu: rows2 }),
};
const H2B = {
  a: [KHAC.luongca([["Tuấn", "16.500.000", "53,2%"], ["Huy Tuấn", "14.500.000", "46,8%"]]), KHAC.chiTieu([["Chỉ tiêu một ngày máy 2 màu", "1.250.000"], ["Hệ số tăng ca khoán", "50% phần vượt"]])],
  b: [KHAC.kip([["Kiệt", "60%"], ["Tâm", "40%"]], "Kíp bế Kiệt và Tâm"), KHAC.buLo([["Kiệt", "12.000.000", "26"], ["Tâm", "9.000.000", "26"]])],
  c: [KHAC.buLoCoDinh([["Hòa", "12.000.000", "cố định cả tháng"]])],
  e: [KHAC.toTruong([["Trưởng máy", "5% quỹ tổ"], ["Phần còn lại", "chia theo giờ công và tăng ca"]])],
  f: [KHAC.toTruong([["Tổ trưởng Giang", "5% quỹ tổ"], ["Phần còn lại", "chia theo giờ công và tăng ca"]])],
  h: [KHAC.toTruong([["Tổ trưởng Giang", "5% quỹ tổ"], ["Phần còn lại chia cho Quý, Tâm, Hiền, Giang", "theo giờ công của kỳ và tỷ lệ kíp, Giang 30%"]])],
  i: [KHAC.kip([["Kiệt", "60%"], ["Tâm", "40%"]], "Kíp bế Kiệt và Tâm")],
  j: [KHAC.luongca([["Huy", "22.000.000", "22 trên 36,5"], ["Đan", "14.500.000", "14,5 trên 36,5"]])],
  k: [KHAC.luongca([["Sơn", "25.000.000", "0,50"], ["Y Ra", "14.500.000", "0,29"], ["Tâm", "10.500.000", "0,21"]])],
  l: [KHAC.luongca([["Tuấn", "16.500.000", "16,5 trên 25,5"], ["Linh", "9.000.000", "9 trên 25,5"]])],
  m: [KHAC.chiTieu([["Chỉ tiêu một ngày máy 2 màu", "1.250.000"], ["Máy 4 và 5", "1.403.846"], ["Máy 6 Mitsu", "1.800.000"], ["Máy 7", "1.923.077"], ["Hệ số tăng ca khoán", "50% phần vượt"]])],
  n: [KHAC.luongca([["Sơn", "25.000.000", "0,50"], ["Y Ra", "14.500.000", "0,29"], ["Tâm", "10.500.000", "0,21"]])],
  o: [KHAC.buLoCoDinh([["Cường", "12.000.000", "lấy số cao hơn"], ["Bằng", "9.000.000", "lấy số cao hơn"]])],
  q: [KHAC.toTruong([["Tổ trưởng Phú", "5% quỹ nhóm"]])],
  u: [KHAC.kmXe([["5", "19.800"], ["20", "12.320"], ["40", "9.020"], ["60", "7.920"], ["80", "6.930"], ["100", "5.940"], ["150", "4.950"], ["trên 150", "3.960"]])],
};
