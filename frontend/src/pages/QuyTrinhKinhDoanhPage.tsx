import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useTat } from "../auth/permissions";
import { Icon } from "../components/Icons";
import { useLaDienThoai } from "../utils/dienThoai";
import "./quy-trinh-kinh-doanh.css";

/** Quy trình kinh doanh — sơ đồ làn "đơn hàng đi qua những bộ phận nào, làm ở màn nào".
  *
  * Làm lại 05/10/2026. Sơ đồ cũ sai nghĩa: làn "Khách hàng" có ô bấm được (khách không dùng hệ
  * thống), thiếu hẳn Cọc, Kế hoạch SX, KCS, Hóa đơn; Nhập kho và Phiếu xuất báo "đang phát triển"
  * dù màn Kho đã chạy; toạ độ gõ tay, chữ 10px. Nay: CỘT = bộ phận thật trong xưởng, mỗi bước là
  * một ô số, mũi tên mang điều kiện ngắn ("cần cọc", "kho đã nhận"). Trên sơ đồ chỉ có tên bước —
  * bấm vào ô mới hiện mô tả và nút mở màn. Toạ độ x/y TÍNH từ làn + hàng, không gõ pixel. */

export type BoPhan = "kd" | "kt" | "khsx" | "to" | "kcs" | "kho" | "gh" | "mh";

export const BO_PHAN: { key: BoPhan; nhan: string }[] = [
  { key: "kd", nhan: "Kinh doanh" },
  { key: "kt", nhan: "Kế toán" },
  { key: "khsx", nhan: "Kế hoạch SX" },
  { key: "to", nhan: "Tổ sản xuất" },
  { key: "kcs", nhan: "KCS" },
  { key: "kho", nhan: "Kho" },
  { key: "gh", nhan: "Giao hàng" },
];

export interface Buoc {
  id: string;
  /** Số thứ tự hiện trên ô; ô mở đầu/kết thúc không có số. */
  stt?: number;
  ten: string;
  boPhan: BoPhan;
  /** Hàng trên sơ đồ (0 = trên cùng). */
  hang: number;
  loai?: "dau" | "cuoi";
  moTa?: string;
  /** Id màn trên menu; bỏ trống = bước không có màn riêng. */
  man?: string;
  /** Tên màn hiện trên nút — đúng nhãn menu để người dùng tìm lại được. */
  tenMan?: string;
}

export const BUOC: Buoc[] = [
  { id: "dau", ten: "Khách hỏi giá", boPhan: "kd", hang: 0, loai: "dau" },
  { id: "khach", stt: 1, ten: "Ghi nhận khách", boPhan: "kd", hang: 1, man: "khach-hang", tenMan: "Khách hàng",
    moTa: "Khách mới thì lập hồ sơ; khách cũ chọn lại để kế thừa người phụ trách và điều khoản." },
  { id: "tinhgia", stt: 2, ten: "Lập phiếu tính giá", boPhan: "kd", hang: 2, man: "tinh-gia", tenMan: "Tính giá",
    moTa: "Chọn quy cách, giấy và các công đoạn từ In trở đi; phần mềm tính ra giá vốn và giá bán." },
  { id: "baogia", stt: 3, ten: "Làm báo giá", boPhan: "kd", hang: 3, man: "bao-gia", tenMan: "Báo giá in ấn",
    moTa: "Một phiếu tính giá ra đúng một báo giá. Báo giá thuộc diện phải duyệt thì gửi duyệt trước khi gửi khách." },
  { id: "guikhach", stt: 4, ten: "Gửi khách, ghi kết quả", boPhan: "kd", hang: 4, man: "bao-gia", tenMan: "Báo giá in ấn",
    moTa: "Gửi báo giá cho khách rồi ghi lại khách đồng ý hay từ chối. Khách từ chối thì dừng ở đây." },
  { id: "chotdon", stt: 5, ten: "Lên đơn, chốt đơn", boPhan: "kd", hang: 5, man: "don-hang-ban", tenMan: "Đơn hàng bán",
    moTa: "Tạo đơn hàng bán từ báo giá khách đã đồng ý, điền hạn giao và lưu ý sản xuất rồi chốt đơn." },
  { id: "coc", stt: 6, ten: "Thu cọc", boPhan: "kt", hang: 5, man: "ke-toan-phieu-thu", tenMan: "Phiếu thu",
    moTa: "Lập phiếu thu cọc theo tỷ lệ của đơn. Đủ cọc thì đơn tự xuống hàng chờ của Kế hoạch sản xuất." },
  { id: "lenh", stt: 7, ten: "Lên lệnh sản xuất", boPhan: "khsx", hang: 5, man: "ke-hoach-sx", tenMan: "Lệnh sản xuất",
    moTa: "Nhận đơn ở hàng chờ, lên lệnh cho từng món. Món đủ tồn kho thì lấy từ kho, không cần lệnh." },
  { id: "vattu", stt: 8, ten: "Lo vật tư", boPhan: "khsx", hang: 6, man: "ke-hoach-vat-tu", tenMan: "Kế hoạch vật tư",
    moTa: "Xem lệnh còn thiếu giấy, vật tư gì và hạn phải đặt mua." },
  { id: "xeplich", stt: 9, ten: "Xếp lịch máy", boPhan: "khsx", hang: 7, man: "xep-lich", tenMan: "Xếp lịch",
    moTa: "Đặt giờ chạy cho lệnh theo từng máy, thấy trước lệnh nào có nguy cơ trễ hạn." },
  { id: "chay", stt: 10, ten: "Chạy công đoạn", boPhan: "to", hang: 7, man: "theo-doi-san-xuat", tenMan: "Theo dõi sản xuất",
    moTa: "Mỗi tổ nhận việc và khai sản lượng ngay ở Việc của tổ mình (menu Tổ sản xuất)." },
  { id: "kcs", stt: 11, ten: "Kiểm hàng, gửi kho", boPhan: "kcs", hang: 7, man: "kcs", tenMan: "KCS",
    moTa: "KCS kiểm thành phẩm theo lệnh; phần đạt được gửi sang kho." },
  { id: "nhapkho", stt: 12, ten: "Nhận thành phẩm", boPhan: "kho", hang: 7, man: "kho-main", tenMan: "Yêu cầu nhập xuất",
    moTa: "Kho đối chiếu rồi nhận phần KCS gửi. Kho nhận đủ mọi món thì đơn mới tính là xong sản xuất." },
  { id: "ycgiao", stt: 13, ten: "Lập yêu cầu giao", boPhan: "kd", hang: 8, man: "don-hang-ban", tenMan: "Đơn hàng bán",
    moTa: "Lập ở chặng Giao của đơn, chỉ cho phần kho đã nhận. Mỗi yêu cầu là một chuyến; giao thiếu thì lập yêu cầu mới." },
  { id: "chuyen", stt: 14, ten: "Xếp chuyến giao", boPhan: "gh", hang: 8, man: "giao-hang", tenMan: "Giao hàng",
    moTa: "Xếp xe, người giao, giờ lấy và giờ giao. Mỗi chuyến sinh một phiếu xuất kho." },
  { id: "xuatkho", stt: 15, ten: "Soạn hàng, xuất kho", boPhan: "kho", hang: 9, man: "kho-main", tenMan: "Yêu cầu nhập xuất",
    moTa: "Kho soạn hàng theo phiếu xuất của chuyến rồi ghi sổ khi giao cho tài xế." },
  { id: "giao", stt: 16, ten: "Giao, ghi kết quả", boPhan: "gh", hang: 9, man: "giao-hang", tenMan: "Giao hàng",
    moTa: "Ghi khách nhận đủ, nhận thiếu hay không nhận. Hàng không giao được quay về kho." },
  { id: "hoadon", stt: 17, ten: "Ghi hóa đơn", boPhan: "kt", hang: 10, man: "ke-toan-hoa-don-ban", tenMan: "Hóa đơn bán",
    moTa: "Ghi số hóa đơn đã xuất bên MISA theo phần đã giao, ở màn Hóa đơn bán (số để trống điền sau được). Có hóa đơn mới phát sinh công nợ." },
  { id: "thutien", stt: 18, ten: "Thu tiền, đối công nợ", boPhan: "kt", hang: 11, man: "ke-toan-cong-no-phai-thu", tenMan: "Công nợ phải thu",
    moTa: "Theo dõi khoản phải thu của từng khách, lập phiếu thu khi khách trả." },
  { id: "cuoi", ten: "Đơn hoàn tất", boPhan: "kt", hang: 12, loai: "cuoi" },
];

export interface Noi {
  tu: string;
  toi: string;
  /** Điều kiện ngắn in trên mũi tên. */
  nhan?: string;
  /** Cùng hàng nhưng phải vòng xuống dưới để khỏi đè lên ô ở giữa. */
  vongDuoi?: boolean;
}

export const NOI: Noi[] = [
  { tu: "dau", toi: "khach" },
  { tu: "khach", toi: "tinhgia" },
  { tu: "tinhgia", toi: "baogia" },
  { tu: "baogia", toi: "guikhach" },
  { tu: "guikhach", toi: "chotdon", nhan: "khách đồng ý" },
  { tu: "chotdon", toi: "coc", nhan: "cần cọc" },
  { tu: "coc", toi: "lenh", nhan: "đủ cọc" },
  { tu: "chotdon", toi: "lenh", nhan: "không cần cọc", vongDuoi: true },
  { tu: "lenh", toi: "vattu" },
  { tu: "vattu", toi: "xeplich" },
  { tu: "xeplich", toi: "chay" },
  { tu: "chay", toi: "kcs" },
  { tu: "kcs", toi: "nhapkho", nhan: "hàng đạt" },
  { tu: "nhapkho", toi: "ycgiao", nhan: "kho đã nhận" },
  { tu: "ycgiao", toi: "chuyen" },
  { tu: "chuyen", toi: "xuatkho" },
  { tu: "xuatkho", toi: "giao" },
  { tu: "giao", toi: "hoadon", nhan: "khách đã nhận" },
  { tu: "hoadon", toi: "thutien" },
  { tu: "thutien", toi: "cuoi", nhan: "thu đủ" },
];

const DAU_H = 48;      // hàng tên bộ phận
const HANG_H = 66;
const NUT_H = 44;
const LE = 12;         // lề hai bên ô trong làn
const LAN_MIN = 152;   // hẹp hơn thì tên bước 2 dòng bị cắt — thà kéo ngang khung
const LAN_MAX = 210;
const THE_W = 300;

const KHOA_LOC = "qtkd:bo-phan";

const KHOA_LOAI = "qtkd:loai";

function docLoc(): BoPhan | "all" {
  try {
    const v = localStorage.getItem(KHOA_LOC);
    return [...BO_PHAN, ...BO_PHAN_TM].some((b) => b.key === v) ? (v as BoPhan) : "all";
  } catch {
    return "all";
  }
}

function docLoai(): "sx" | "tm" {
  try {
    return localStorage.getItem(KHOA_LOAI) === "tm" ? "tm" : "sx";
  } catch {
    return "sx";
  }
}

/** Hàng thương mại — chỉ bản cài bật phân hệ `thuong_mai` (In Hà Phương, 16/11/2026). Hàng mua về bán lại,
 *  không qua sản xuất: phần trên là đường nhập hàng vào kho cửa hàng, phần dưới là đường bán
 *  (docs/design-hang-thuong-mai-ha-phuong.md, cuốn Kinh doanh HP chương Đơn thương mại). */
export const BO_PHAN_TM: { key: BoPhan; nhan: string }[] = [
  { key: "kd", nhan: "Kinh doanh" },
  { key: "mh", nhan: "Mua hàng" },
  { key: "kho", nhan: "Kho" },
  { key: "kt", nhan: "Kế toán" },
];

/** Dải tách hai đường trên cùng một sơ đồ: hàng bắt đầu + tên dải. */
export interface Nhom { hang: number; ten: string }

export const NHOM_TM: Nhom[] = [
  { hang: 0, ten: "Nhập hàng về cửa hàng" },
  { hang: 4, ten: "Bán hàng cho khách" },
];

export const BUOC_TM: Buoc[] = [
  { id: "dau-nhap", ten: "Cần hàng để bán", boPhan: "kd", hang: 0, loai: "dau" },
  { id: "mathang", stt: 1, ten: "Khai mặt hàng", boPhan: "kd", hang: 1, man: "hang-thuong-mai", tenMan: "Hàng thương mại",
    moTa: "Khai mã, tên, đơn vị và giá bán của mặt hàng. Nhiều mặt hàng thì tải mẫu Excel, điền rồi nhập một lần. Chỉ người có quyền hàng thương mại thấy và khai được." },
  { id: "ycmh", stt: 2, ten: "Tạo yêu cầu mua", boPhan: "kd", hang: 2, man: "hang-thuong-mai", tenMan: "Hàng thương mại",
    moTa: "Ở ngăn mặt hàng bấm Tạo yêu cầu mua, ghi số lượng cần. Yêu cầu sang bộ phận Mua hàng." },
  { id: "muahang", stt: 3, ten: "Đặt mua, nhận hàng", boPhan: "mh", hang: 2, man: "mua-hang", tenMan: "Mua hàng",
    moTa: "Lập đơn mua với nhà cung cấp từ yêu cầu. Hàng về thì ghi đợt giao, phần mềm tự gửi yêu cầu nhập sang kho." },
  { id: "nhapkho", stt: 4, ten: "Nhập kho cửa hàng", boPhan: "kho", hang: 2, man: "kho-main", tenMan: "Yêu cầu nhập xuất",
    moTa: "Thủ kho đối chiếu rồi ghi sổ nhập vào kho hàng thương mại, thường là kho Cửa hàng. Ghi sổ xong hàng mới có tồn để bán." },
  { id: "trancc", stt: 5, ten: "Trả tiền nhà cung cấp", boPhan: "kt", hang: 2, man: "ke-toan-phieu-chi", tenMan: "Phiếu chi",
    moTa: "Lập phiếu chi cho đơn mua khi tới hạn trả theo điều khoản của nhà cung cấp." },
  { id: "coton", ten: "Hàng có ở cửa hàng", boPhan: "kho", hang: 3, loai: "cuoi" },
  { id: "dau-ban", ten: "Khách hỏi giá, mua hàng", boPhan: "kd", hang: 4, loai: "dau" },
  { id: "baogiatm", stt: 6, ten: "Báo giá thương mại", boPhan: "kd", hang: 5, man: "bao-gia-thuong-mai", tenMan: "Báo giá thương mại",
    moTa: "Bấm Báo giá mới, chọn khách và mặt hàng rồi Lưu báo giá. Bấm Xem bản in để in hoặc lưu PDF gửi khách, gửi xong bấm Gửi khách. Khách đồng ý thì bấm Khách đồng ý rồi Tạo đơn thương mại. Khách mua ngay tại tiệm thì bỏ qua bước này." },
  { id: "dontm", stt: 7, ten: "Lập đơn thương mại", boPhan: "kd", hang: 6, man: "don-hang-thuong-mai", tenMan: "Đơn hàng thương mại",
    moTa: "Ở Đơn hàng thương mại bấm Tạo đơn thương mại, chọn khách và mặt hàng. Tạo từ báo giá khách đã đồng ý thì khách và dòng hàng điền sẵn. Khách trả ngay tại tiệm thì một nút lưu, chốt, xuất hàng và thu tiền luôn. Mã đơn bắt đầu bằng TM." },
  { id: "coctm", stt: 8, ten: "Thu cọc", boPhan: "kt", hang: 6, man: "ke-toan-phieu-thu", tenMan: "Phiếu thu",
    moTa: "Đơn có tiền cọc thì lập phiếu thu cọc. Cọc không chặn xuất hàng: hàng chưa về vẫn chốt và thu cọc được." },
  { id: "xuattm", stt: 9, ten: "Lập phiếu giao hàng", boPhan: "kd", hang: 7, man: "phieu-giao-hang", tenMan: "Phiếu giao hàng",
    moTa: "Lập phiếu cho đơn đã chốt: kho hàng thương mại, số lượng, cách giao rồi Xác nhận. Xuất ngay khi chốt đơn thì phần mềm tự lập phiếu; người có quyền ghi sổ kho đó thì hàng trừ tồn ngay, khỏi qua bước 10." },
  { id: "ghisotm", stt: 10, ten: "Kho ghi sổ xuất", boPhan: "kho", hang: 7, man: "kho-main", tenMan: "Yêu cầu nhập xuất",
    moTa: "Xác nhận phiếu là yêu cầu xuất sang kho. Thủ kho lập phiếu xuất rồi ghi sổ, lúc đó hàng mới trừ tồn." },
  { id: "hoadontm", stt: 11, ten: "Ghi hóa đơn", boPhan: "kt", hang: 8, man: "ke-toan-hoa-don-ban", tenMan: "Hóa đơn bán",
    moTa: "Ghi số hóa đơn theo phần đã giao, từ phiếu giao hàng hoặc ở màn Hóa đơn bán. Có hóa đơn mới phát sinh công nợ." },
  { id: "thutm", stt: 12, ten: "Thu tiền, đối công nợ", boPhan: "kt", hang: 9, man: "ke-toan-cong-no-phai-thu", tenMan: "Công nợ phải thu",
    moTa: "Theo dõi khoản phải thu của từng khách, lập phiếu thu khi khách trả." },
  { id: "cuoitm", ten: "Đơn hoàn tất", boPhan: "kt", hang: 10, loai: "cuoi" },
];

export const NOI_TM: Noi[] = [
  { tu: "dau-nhap", toi: "mathang" },
  { tu: "mathang", toi: "ycmh" },
  { tu: "ycmh", toi: "muahang", nhan: "cần nhập" },
  { tu: "muahang", toi: "nhapkho", nhan: "hàng về" },
  { tu: "nhapkho", toi: "trancc", nhan: "tới hạn trả" },
  { tu: "nhapkho", toi: "coton" },
  { tu: "dau-ban", toi: "baogiatm" },
  { tu: "baogiatm", toi: "dontm", nhan: "khách đồng ý" },
  { tu: "dontm", toi: "coctm", nhan: "có cọc" },
  { tu: "dontm", toi: "xuattm", nhan: "chốt đơn" },
  { tu: "xuattm", toi: "ghisotm", nhan: "chờ kho ghi sổ" },
  { tu: "xuattm", toi: "hoadontm", nhan: "trừ tồn ngay" },
  { tu: "ghisotm", toi: "hoadontm", nhan: "đã xuất" },
  { tu: "hoadontm", toi: "thutm" },
  { tu: "thutm", toi: "cuoitm", nhan: "thu đủ" },
];

/** Bản cài tắt giao hàng: không có làn Giao hàng, Trợ lý kinh doanh lập Phiếu giao hàng, kho xuất là xong. */
const BUOC_XUAT: Buoc[] = [
  ...BUOC.filter((b) => b.stt == null || b.stt <= 12).filter((b) => b.id !== "cuoi"),
  { id: "ycgiao", stt: 13, ten: "Lập phiếu giao hàng", boPhan: "kd", hang: 8, man: "phieu-giao-hang", tenMan: "Phiếu giao hàng",
    moTa: "Trợ lý kinh doanh lập phiếu cho phần kho đã nhận, gộp được nhiều đơn cùng khách. Xác nhận (phiếu phải duyệt thì duyệt xong) là đề nghị xuất sang kho." },
  { id: "xuatkho", stt: 14, ten: "Soạn hàng, xuất kho", boPhan: "kho", hang: 8, man: "kho-main", tenMan: "Yêu cầu nhập xuất",
    moTa: "Thủ kho lập phiếu xuất theo phiếu giao rồi ghi sổ. Ghi sổ xong thì đơn tính là đã giao số kho xuất." },
  { id: "hoadon", stt: 15, ten: "Ghi hóa đơn", boPhan: "kt", hang: 9, man: "ke-toan-hoa-don-ban", tenMan: "Hóa đơn bán",
    moTa: "Ghi số hóa đơn đã xuất bên MISA theo phần đã giao, từ phiếu giao hàng hoặc ở màn Hóa đơn bán (số để trống điền sau được). Có hóa đơn mới phát sinh công nợ." },
  { id: "thutien", stt: 16, ten: "Thu tiền, đối công nợ", boPhan: "kt", hang: 10, man: "ke-toan-cong-no-phai-thu", tenMan: "Công nợ phải thu",
    moTa: "Theo dõi khoản phải thu của từng khách, lập phiếu thu khi khách trả." },
  { id: "cuoi", ten: "Đơn hoàn tất", boPhan: "kt", hang: 11, loai: "cuoi" },
];

const NOI_XUAT: Noi[] = [
  ...NOI.slice(0, NOI.findIndex((n) => n.tu === "nhapkho") + 1),
  { tu: "ycgiao", toi: "xuatkho" },
  { tu: "xuatkho", toi: "hoadon", nhan: "kho đã xuất" },
  { tu: "hoadon", toi: "thutien" },
  { tu: "thutien", toi: "cuoi", nhan: "thu đủ" },
];

function dung(boPhan: { key: BoPhan; nhan: string }[], buoc: Buoc[], noi: Noi[], nhom: Nhom[] = []) {
  const theoId = new Map(buoc.map((b) => [b.id, b]));
  return {
    NHOM: nhom,
    BO_PHAN: boPhan,
    BUOC: buoc,
    NOI: noi,
    theoId,
    lanCua: (b: Buoc) => boPhan.findIndex((x) => x.key === b.boPhan),
    SO_HANG: Math.max(...buoc.map((b) => b.hang)) + 1,
  };
}

/** Bản cài không dùng KCS: ô KCS thành bước Gửi nhập kho ở công đoạn cuối, nằm ngay dưới ô Chạy công đoạn nên mọi
 *  bước từ Nhận thành phẩm trở đi lùi một hàng. `taiXuong` (In Hà Phương) thì cả hai ô mở Sản xuất tại xưởng, không
 *  thì tổ làm ở Việc của tổ và hai ô mở Theo dõi sản xuất như sơ đồ gốc (Sao Việt Nhật, 23/12/2026). */
function boKcsBuoc(ds: Buoc[], taiXuong: boolean): Buoc[] {
  return ds.map((b) => {
    if (b.id === "chay" && taiXuong) {
      return { ...b, man: "san-xuat-xuong", tenMan: "Sản xuất tại xưởng",
        moTa: "Quản đốc bấm Bắt đầu, Kết thúc từng công đoạn; người nhập liệu ghi sản lượng theo tờ giấy xưởng gửi lên." };
    }
    if (b.id === "kcs") {
      return { ...b, id: "guikho", ten: "Gửi nhập kho", boPhan: "to", hang: 8,
        ...(taiXuong
          ? { man: "san-xuat-xuong", tenMan: "Sản xuất tại xưởng", moTa: "Ở công đoạn cuối của lệnh bấm Gửi nhập kho. Số làm tốt chưa gửi đi hết trong một yêu cầu nhập." }
          : { man: "theo-doi-san-xuat", tenMan: "Theo dõi sản xuất", moTa: "Tổ làm công đoạn cuối bấm Gửi nhập kho ngay ở Việc của tổ mình. Số làm tốt chưa gửi đi hết trong một yêu cầu nhập." }) };
    }
    if (b.id === "nhapkho") {
      return { ...b, hang: 8, moTa: "Kho đối chiếu rồi nhận phần xưởng gửi. Kho nhận đủ mọi món thì đơn mới tính là xong sản xuất." };
    }
    return b.hang >= 8 ? { ...b, hang: b.hang + 1 } : b;
  });
}
const boKcsNoi = (ds: Noi[]): Noi[] => ds.map((n) =>
  n.toi === "kcs" ? { ...n, toi: "guikho" } : n.tu === "kcs" ? { tu: "guikho", toi: n.toi } : n);

export function soDo(tatGiaoHang: boolean, boKcs = false, taiXuong = false) {
  const lan = BO_PHAN.filter((b) => !(tatGiaoHang && b.key === "gh") && !(boKcs && b.key === "kcs"));
  const [buoc, noi] = tatGiaoHang ? [BUOC_XUAT, NOI_XUAT] : [BUOC, NOI];
  return boKcs ? dung(lan, boKcsBuoc(buoc, taiXuong), boKcsNoi(noi)) : dung(lan, buoc, noi);
}
export const SO_DO_TM = dung(BO_PHAN_TM, BUOC_TM, NOI_TM, NHOM_TM);

/** Mép trên của thẻ chi tiết: dưới ô; không đủ chỗ thì lên trên ô; cả hai đều thiếu thì ép sát đáy khung.
 *  Đo chiều cao thật của thẻ, không đoán — câu mô tả dài ngắn khác nhau. */
export function viTriThe(yNut: number, cao: number, H: number): number {
  const duoi = yNut + NUT_H + 8;
  if (duoi + cao <= H - 6) return duoi;
  const tren = yNut - 8 - cao;
  return tren >= 6 ? tren : Math.max(6, H - cao - 6);
}

export function QuyTrinhKinhDoanhPage({
  navigate,
  moDuoc = () => true,
}: {
  navigate: (id: string) => void;
  /** Người đang xem có mở được màn này không — thiếu quyền thì nút mở bị khoá kèm lời nói rõ. */
  moDuoc?: (manId: string) => boolean;
}) {
  const laDT = useLaDienThoai();
  const tat = useTat();
  const coTM = !tat("thuong_mai");
  const [loaiQT, setLoaiQT] = useState<"sx" | "tm">(docLoai);
  const xemTM = coTM && loaiQT === "tm";
  // Bật thương mại thì thanh bên gọi đơn còn lại là "Đơn hàng sản xuất": nút mở màn gọi theo đúng tên đó.
  const nhanMan = (t?: string) => (coTM && t === "Đơn hàng bán" ? "Đơn hàng sản xuất" : t);
  const { NHOM, BO_PHAN, BUOC, NOI, theoId, lanCua, SO_HANG } = xemTM ? SO_DO_TM
    : soDo(tat("giao_hang"), tat("kcs"), tat("kcs") && !tat("san_xuat_tai_xuong"));
  const [locLuu, setLoc] = useState<BoPhan | "all">(docLoc);
  // Lọc bộ phận không có làn trong sơ đồ đang xem (vd Mua hàng khi xem đơn sản xuất) ⇒ coi như xem tất cả.
  const loc = locLuu !== "all" && BO_PHAN.some((b) => b.key === locLuu) ? locLuu : "all";
  const [chon, setChon] = useState<string | null>(null);
  const [roi, setRoi] = useState<string | null>(null);
  const [rong, setRong] = useState(0);
  const khungRef = useRef<HTMLDivElement>(null);
  const theRef = useRef<HTMLDivElement>(null);
  const [caoThe, setCaoThe] = useState(0);

  useLayoutEffect(() => {
    const el = khungRef.current;
    if (!el) return;
    const doi = () => setRong(el.clientWidth);
    doi();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(doi);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useLayoutEffect(() => {
    const cao = theRef.current?.offsetHeight ?? 0;
    if (cao !== caoThe) setCaoThe(cao);
  });

  useEffect(() => {
    if (chon == null) return;
    const dong = (e: KeyboardEvent) => { if (e.key === "Escape") setChon(null); };
    window.addEventListener("keydown", dong);
    return () => window.removeEventListener("keydown", dong);
  }, [chon]);

  const chonLoc = (v: BoPhan) => {
    const moi = loc === v ? "all" : v;
    setLoc(moi);
    try { localStorage.setItem(KHOA_LOC, moi); } catch { /* chỉ là tiện ích nhớ lựa chọn */ }
  };

  const chonLoai = (v: "sx" | "tm") => {
    setLoaiQT(v);
    setChon(null);
    try { localStorage.setItem(KHOA_LOAI, v); } catch { /* chỉ là tiện ích nhớ lựa chọn */ }
  };

  const nutLoai = coTM && (
    <div className="qtkd__loai" role="radiogroup" aria-label="Loại đơn">
      {([["sx", "Đơn sản xuất"], ["tm", "Hàng thương mại"]] as const).map(([k, nhan]) => (
        <button key={k} type="button" role="radio" aria-checked={loaiQT === k}
          className={`seg${loaiQT === k ? " is-active" : ""}`} onClick={() => chonLoai(k)}>
          {nhan}
        </button>
      ))}
    </div>
  );

  // ---- Toạ độ: tính từ làn + hàng ----
  const soLan = BO_PHAN.length;
  const lanW = Math.round(Math.min(LAN_MAX, Math.max(LAN_MIN, (rong || 1100) / soLan)));
  const W = lanW * soLan;
  const H = DAU_H + SO_HANG * HANG_H + 12;
  const nutW = lanW - 2 * LE;
  const x0 = (b: Buoc) => lanCua(b) * lanW + LE;
  const yTren = (b: Buoc) => DAU_H + b.hang * HANG_H + (HANG_H - NUT_H) / 2;
  const xGiua = (b: Buoc) => x0(b) + nutW / 2;

  const duong = NOI.map((n) => {
    const a = theoId.get(n.tu)!;
    const b = theoId.get(n.toi)!;
    const yA = yTren(a) + NUT_H / 2;
    let d: string;
    let nhanXY: [number, number];
    if (a.hang === b.hang && n.vongDuoi) {
      const yDuoi = yTren(a) + NUT_H + (HANG_H - NUT_H) / 2 - 2;
      // Vào ô đích lệch trái, chừa chính giữa đáy ô cho mũi tên đi ra của nó.
      const xVao = x0(b) + 18;
      d = `M${xGiua(a)} ${yTren(a) + NUT_H} V${yDuoi} H${xVao} V${yTren(b) + NUT_H + 2}`;
      nhanXY = [(xGiua(a) + xVao) / 2, yDuoi];
    } else if (a.hang === b.hang) {
      const phai = lanCua(b) > lanCua(a);
      const x1 = phai ? x0(a) + nutW : x0(a);
      const x2 = phai ? x0(b) - 2 : x0(b) + nutW + 2;
      d = `M${x1} ${yA} H${x2}`;
      // Khe giữa hai ô liền làn chỉ ~28px — chữ đặt lên khe TRÊN hàng, khỏi đè lên ô.
      nhanXY = [(x1 + x2) / 2, yTren(a) - 10];
    } else if (lanCua(a) === lanCua(b)) {
      const y1 = yTren(a) + NUT_H;
      const y2 = yTren(b) - 2;
      d = `M${xGiua(a)} ${y1} V${y2}`;
      nhanXY = [xGiua(a), (y1 + y2) / 2];
    } else {
      const y1 = yTren(a) + NUT_H;
      const y2 = yTren(b) - 2;
      const ym = Math.round((y1 + y2) / 2);
      d = `M${xGiua(a)} ${y1} V${ym} H${xGiua(b)} V${y2}`;
      nhanXY = [(xGiua(a) + xGiua(b)) / 2, ym];
    }
    return { ...n, d, nhanXY };
  });

  const nutChon = chon ? theoId.get(chon) ?? null : null;
  const sang = roi ?? chon;
  const mo = (bp: BoPhan) => loc !== "all" && bp !== loc;

  // Thẻ chi tiết: luôn nằm trọn trong khung sơ đồ (`viTriThe`).
  const theTrai = nutChon ? Math.max(6, Math.min(W - THE_W - 6, xGiua(nutChon) - THE_W / 2)) : 0;
  const theTren = nutChon ? viTriThe(yTren(nutChon), caoThe, H) : 0;

  // ĐIỆN THOẠI (14/10/2026): sơ đồ 7 làn không vừa 375px ⇒ dòng thời gian dọc, mỗi bước một thẻ có
  // sẵn mô tả + nút mở màn (không phải chạm ô mới thấy). Cùng dữ liệu `BUOC`, cùng bộ lọc bộ phận.
  if (laDT) {
    return (
      <main className="qtkd qtkd--dt">
        {nutLoai}
        <div className="qtkd-dt__loc" role="group" aria-label="Lọc theo bộ phận">
          <button type="button" className={loc === "all" ? "is-on" : ""}
            onClick={() => loc !== "all" && chonLoc(loc)}>
            Tất cả
          </button>
          {BO_PHAN.map((b) => (
            <button key={b.key} type="button" className={`is-${b.key}${loc === b.key ? " is-on" : ""}`}
              onClick={() => chonLoc(b.key)}>
              <span className="qtkd__cham" aria-hidden="true" />
              {b.nhan}
            </button>
          ))}
        </div>
        <ol className="qtkd-dt">
          {BUOC.filter((b) => b.loai || loc === "all" || b.boPhan === loc).flatMap((b) => [
            ...NHOM.filter((n) => n.hang === b.hang).map((n) => (
              <li key={`nhom-${n.hang}`} className="qtkd-dt__nhom">{n.ten}</li>
            )),
            b.loai ? (
              <li key={b.id} className={`qtkd-dt__moc${b.loai === "cuoi" ? " is-cuoi" : ""}`}>{b.ten}</li>
            ) : (
              <li key={b.id} className={`qtkd-dt__buoc is-${b.boPhan}`}>
                <span className="qtkd-dt__so">{b.stt}</span>
                <div className="qtkd-dt__than">
                  <span className="qtkd-dt__bp">
                    <span className="qtkd__cham" aria-hidden="true" />
                    {BO_PHAN.find((x) => x.key === b.boPhan)!.nhan}
                  </span>
                  <strong className="qtkd-dt__ten">{b.ten}</strong>
                  {b.moTa && <p className="qtkd-dt__mota">{b.moTa}</p>}
                  {b.man && (moDuoc(b.man) ? (
                    <button type="button" className="qtkd-dt__mo" onClick={() => navigate(b.man!)}>
                      Mở {nhanMan(b.tenMan)}
                      <Icon name="arrowRight" size={14} />
                    </button>
                  ) : (
                    <span className="qtkd-dt__mo is-khoa">
                      <Icon name="lock" size={13} />
                      {nhanMan(b.tenMan)}: chưa có quyền
                    </span>
                  ))}
                </div>
              </li>
            ),
          ])}
        </ol>
      </main>
    );
  }

  return (
    <main className="qtkd">
      <header className="qtkd__head">
        <h1 className="qtkd__title">Quy trình kinh doanh</h1>
        {nutLoai}
      </header>

      <div className="qtkd__khung" ref={khungRef}>
        <div className="qtkd__sodo" style={{ width: W, height: H }}
          onMouseDown={(e) => {
            if (!(e.target as HTMLElement).closest(".qtkd__nut, .qtkd__the")) setChon(null);
          }}>
          <svg className="qtkd__nen" width={W} height={H} aria-hidden="true">
            <defs>
              <marker id="qtkd-mui" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M1 1 L9 5 L1 9 Z" className="qtkd__mui" />
              </marker>
              <marker id="qtkd-mui-dam" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M1 1 L9 5 L1 9 Z" className="qtkd__mui is-dam" />
              </marker>
            </defs>

            {BO_PHAN.map((b, li) => (
              <rect key={b.key} x={li * lanW} y={0} width={lanW} height={H}
                className={`qtkd__lan${li % 2 ? " is-le" : ""}${loc === b.key ? ` is-sang is-${b.key}` : ""}`} />
            ))}
            {BO_PHAN.slice(1).map((b, i) => (
              <line key={b.key} className="qtkd__lan-ke" x1={(i + 1) * lanW} y1={0} x2={(i + 1) * lanW} y2={H} />
            ))}
            <line className="qtkd__lan-ke" x1={0} y1={DAU_H} x2={W} y2={DAU_H} />
            {NHOM.filter((n) => n.hang > 0).map((n) => (
              <line key={n.hang} className="qtkd__nhom-ke" x1={0} y1={DAU_H + n.hang * HANG_H} x2={W} y2={DAU_H + n.hang * HANG_H} />
            ))}

            {duong.map((d) => {
              const dam = sang != null && (d.tu === sang || d.toi === sang);
              const nhat = loc !== "all" && ![d.tu, d.toi].some((id) => theoId.get(id)!.boPhan === loc);
              return (
                <path key={`${d.tu}-${d.toi}`} d={d.d} fill="none"
                  className={`qtkd__noi${dam ? " is-dam" : ""}${nhat ? " is-nhat" : ""}`}
                  markerEnd={dam ? "url(#qtkd-mui-dam)" : "url(#qtkd-mui)"} />
              );
            })}
          </svg>

          {/* Tên dải: góc phải của hàng đầu dải — làn cuối hàng đó luôn trống (kiểm trong test). */}
          {NHOM.map((n) => (
            <span key={`nhom-${n.hang}`} className="qtkd__nhom"
              style={{ right: 10, top: DAU_H + n.hang * HANG_H + HANG_H / 2 }}>
              {n.ten}
            </span>
          ))}

          {/* Điều kiện trên mũi tên — chữ HTML để không bị co theo khung vẽ. */}
          {duong.filter((d) => d.nhan).map((d) => (
            <span key={`n-${d.tu}-${d.toi}`}
              className={`qtkd__nhan-noi${loc !== "all" && ![d.tu, d.toi].some((id) => theoId.get(id)!.boPhan === loc) ? " is-nhat" : ""}`}
              style={{ left: d.nhanXY[0], top: d.nhanXY[1] }}>
              {d.nhan}
            </span>
          ))}

          {BO_PHAN.map((b, li) => (
            <button key={b.key} type="button" aria-pressed={loc === b.key}
              className={`qtkd__lan-ten is-${b.key}${loc === b.key ? " is-on" : ""}`}
              style={{ left: li * lanW + 6, width: lanW - 12, top: 7, height: DAU_H - 14 }}
              title={loc === b.key ? "Bấm lần nữa để xem lại mọi bộ phận" : `Chỉ xem việc của ${b.nhan}`}
              onClick={() => chonLoc(b.key)}>
              <span className="qtkd__cham" aria-hidden="true" />
              {b.nhan}
            </button>
          ))}

          {BUOC.map((b) => (
            b.loai ? (
              <span key={b.id} className={`qtkd__moc${b.loai === "cuoi" ? " is-cuoi" : ""}${mo(b.boPhan) ? " is-nhat" : ""}`}
                style={{ left: x0(b) + nutW / 2, top: yTren(b) + NUT_H / 2 }}>
                {b.ten}
              </span>
            ) : (
              <button key={b.id} type="button"
                className={`qtkd__nut is-${b.boPhan}${chon === b.id ? " is-chon" : ""}${mo(b.boPhan) ? " is-nhat" : ""}`}
                style={{ left: x0(b), top: yTren(b), width: nutW, height: NUT_H }}
                aria-expanded={chon === b.id}
                aria-label={`Bước ${b.stt}: ${b.ten}`}
                onMouseEnter={() => setRoi(b.id)}
                onMouseLeave={() => setRoi(null)}
                onClick={() => setChon(chon === b.id ? null : b.id)}>
                <span className="qtkd__nut-so">{b.stt}</span>
                <span className="qtkd__nut-ten">{b.ten}</span>
              </button>
            )
          ))}

          {nutChon && (
            <div ref={theRef} className={`qtkd__the is-${nutChon.boPhan}`} role="dialog" aria-label={`Bước ${nutChon.stt}: ${nutChon.ten}`}
              style={{
                left: theTrai, width: THE_W, top: theTren,
              }}>
              <div className="qtkd__the-dau">
                <span className="qtkd__the-bp">
                  <span className="qtkd__cham" aria-hidden="true" />
                  {BO_PHAN.find((x) => x.key === nutChon.boPhan)!.nhan}
                </span>
                <button type="button" className="qtkd__the-dong" aria-label="Đóng" onClick={() => setChon(null)}>
                  <Icon name="x" size={14} />
                </button>
              </div>
              <h3 className="qtkd__the-ten">{nutChon.stt}. {nutChon.ten}</h3>
              <p className="qtkd__the-mota">{nutChon.moTa}</p>
              {nutChon.man && (moDuoc(nutChon.man) ? (
                <button type="button" className="qtkd__mo" onClick={() => navigate(nutChon.man!)}>
                  Mở {nhanMan(nutChon.tenMan)}
                  <Icon name="arrowRight" size={14} />
                </button>
              ) : (
                <span className="qtkd__mo is-khoa" title="Tài khoản của bạn chưa được cấp quyền mở màn này">
                  <Icon name="lock" size={13} />
                  {nhanMan(nutChon.tenMan)}: chưa có quyền
                </span>
              ))}
            </div>
          )}
        </div>
      </div>
    </main>
  );
}
