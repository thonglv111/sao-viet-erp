/** Cách viết số và ngày của 5 màn kế toán — dùng lại helper chung, không chép thêm bản thứ ba. */
import { ngayDeDoc } from "../../../utils/ky";
import { money } from "../../../utils/format";

/** "1.204.000 đ"; không có số thì "—". */
export function tien(n: number | null | undefined): string {
  return n == null ? "—" : money(n);
}

/** Ba nhãn tiền theo đúng chữ trên mẫu hóa đơn, dùng cho mọi chỗ của Hóa đơn bán và Hóa đơn mua (bảng, ngăn
 *  ghi, ngăn chi tiết, hộp sửa sai). Cột hẹp vẫn viết đủ chữ, tăng bề rộng thay vì rút gọn. */
export const NHAN_TIEN = {
  truocThue: "Tiền trước thuế",
  thue: "Tiền thuế GTGT",
  tong: "Tổng thanh toán",
} as const;

/** Số đếm có dấu chấm nghìn: "1.204" (phiếu, việc…). */
export function vietSo(n: number): string {
  return n.toLocaleString("vi-VN");
}

/** Bề rộng từng chữ số ở phông của ô, đo trên màn (chữ số không đều, `tabular-nums` không ăn). */
const RONG_CHU: Record<string, number> = {
  "0": 8.8, "1": 5.1, "2": 8.5, "3": 8.6, "4": 9.3, "5": 8.6, "6": 8.9, "7": 7.9, "8": 8.3, "9": 8.9, ".": 3.5,
};

/** Bề rộng cột tiền: đủ cho số RỘNG NHẤT trong `so` (chữ số không đều nên số lớn nhất chưa chắc rộng nhất),
 *  cộng tổng đệm hai bên ô `dem` (mặc định 10px mỗi bên) và dư 6px; không hẹp hơn `toiThieu`. Truyền chuỗi khi ô có dấu "+" hay "−". */
export function rongCotTien(so: number | string | (number | string)[], toiThieu: number, dem = 20): number {
  const rong = (x: number | string) =>
    [...(typeof x === "number" ? vietSo(x) : x)].reduce((t, c) => t + (RONG_CHU[c] ?? 9.3), 0);
  return Math.max(toiThieu, Math.ceil(Math.max(0, ...(Array.isArray(so) ? so : [so]).map(rong))) + dem + 6);
}

/** Số tiền rút gọn theo triệu cho ô hẹp (hạn mức): "100 tr", "96,5 tr"; dưới 1 triệu giữ số đủ. */
export function trieu(n: number): string {
  return n >= 1_000_000 ? `${(n / 1_000_000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} tr` : vietSo(n);
}

/** Mốc máy chủ là giờ UTC, có hoặc không hậu tố Z: thiếu thì gắn Z, đừng để trình duyệt hiểu là giờ máy. */
function mocUtc(moc: string): string {
  return moc.includes("T") && !/[zZ]$|[+-]\d{2}:?\d{2}$/.test(moc) ? `${moc}Z` : moc;
}

/** "05/10/2026" từ "2026-10-05" (mốc thời gian đầy đủ thì lấy ngày theo giờ Việt Nam). */
export function ngay(iso: string | null | undefined): string {
  return ngayDeDoc(iso && mocUtc(iso));
}

/** "01/12 đến 31/12/2026" — cùng năm thì năm ghi một lần, để ô chọn kỳ không cụt chữ trên điện thoại. */
export function khoangNgay(tu: string, den: string): string {
  const dau = ngay(tu);
  return `${tu.slice(0, 4) === den.slice(0, 4) ? dau.slice(0, 5) : dau} đến ${ngay(den)}`;
}

/** "05/10/2026 10:02" — mốc máy chủ (UTC, có hoặc không hậu tố Z) đọc theo giờ Việt Nam. */
export function ngayGio(moc: string | null | undefined): string {
  if (!moc) return "—";
  const d = new Date(mocUtc(moc));
  if (Number.isNaN(d.getTime())) return ngay(moc);
  const gio = d.toLocaleTimeString("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", hour12: false,
  });
  return `${ngay(d.toISOString())} ${gio}`;
}

/** Đổi so với cùng kỳ. `phanTram` là độ lớn đã làm tròn (≥ 0, chiều nằm ở `huong`); cùng kỳ
 *  bằng 0 thì không chia được ⇒ null. Làm tròn ra 0% thì coi là "bằng" — khớp `soCungKy` của
 *  Thống kê khách hàng, để mũi tên không chỉ lên cạnh chữ "0%". */
export function doiSo(nay: number, truoc: number): { huong: "len" | "xuong" | "bang"; phanTram: number | null } {
  const huong = nay > truoc ? "len" : nay < truoc ? "xuong" : "bang";
  if (!truoc) return { huong, phanTram: null };
  const phanTram = Math.round((Math.abs(nay - truoc) / Math.abs(truoc)) * 100);
  return { huong: phanTram === 0 ? "bang" : huong, phanTram };
}
