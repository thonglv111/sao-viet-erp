// Chữ và phép tính của hai bảng việc, theo `work/model.ts` của qt-mold.
import { money } from "../../utils/format";
import type { TheViec } from "../../api/phanViec";
import { moDeLam, moNguon, type ChoToi } from "../../components/phan-viec/lamViec";
import { gio, ngayNgan } from "../hop-thu/chu";
import { soVN } from "../../components/LuoiDs";

const NUT: Record<string, string> = {
  lap_don_ban: "Lập đơn",
  lap_lenh_sx: "Mở lệnh",
  lap_phieu_giao: "Lập phiếu giao",
  lap_hoa_don_ban: "Lập hóa đơn",
  dat_mua: "Đặt mua",
  nhan_hang: "Nhận hàng",
  ghi_hoa_don_mua: "Ghi hóa đơn",
  lap_phieu_kho: "Lập phiếu kho",
  lap_phieu_thu: "Lập phiếu thu",
  lap_phieu_chi: "Lập phiếu chi",
};

/** Phần của một việc mà chữ trên nút cần: dòng ở bảng và ngăn việc được giao đều có đủ. */
type ViecCoNut = {
  step: string;
  source: { direction?: "nhap" | "xuat" | null };
  summary: { drafts?: readonly unknown[]; toOrder?: boolean; done?: number | null };
};

/** Chữ trên nút làm: đang có phiếu dở thì làm tiếp, đã giao một phần thì giao tiếp. */
export function chuNut(v: ViecCoNut): string {
  if (v.summary.drafts?.length) return "Làm tiếp";
  if (v.summary.toOrder) return "Đặt hàng";
  if (v.step === "lap_phieu_giao" && (v.summary.done ?? 0) > 0) return "Giao nốt";
  if (v.step === "lap_phieu_kho" && v.source.direction) return v.source.direction === "nhap" ? "Nhập kho" : "Xuất kho";
  return NUT[v.step] ?? "Lập chứng từ";
}

const ngayCua = (d: Date) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;

/** Ô "Hạn": trễ bao lâu, hôm nay, hay ngày. */
export function chuHan(han: string | null, bayGio: number): { chu: string; tre: boolean } {
  if (!han) return { chu: "Không hạn", tre: false };
  const tre = bayGio - new Date(han).getTime();
  if (tre > 0) {
    const phut = Math.max(1, Math.floor(tre / 60_000));
    if (phut < 60) return { chu: `Trễ ${phut} phút`, tre: true };
    if (phut < 24 * 60) return { chu: `Trễ ${Math.floor(phut / 60)} giờ`, tre: true };
    return { chu: `Trễ ${Math.floor(phut / 1440)} ngày`, tre: true };
  }
  const d = new Date(han);
  return { chu: ngayCua(d) === ngayCua(new Date(bayGio)) ? "Hôm nay" : ngayNgan(han), tre: false };
}

/** "09:12" hôm nay, "hôm qua", hay ngày. */
export function chuLuc(iso: string | null, bayGio: number): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (ngayCua(d) === ngayCua(new Date(bayGio))) return gio(iso);
  if (ngayCua(d) === ngayCua(new Date(bayGio - 86_400_000))) return "hôm qua";
  return ngayNgan(iso);
}

/** Bỏ "Công ty TNHH", "Cổ phần" cho tên khách vừa một dòng. */
export const tenBen = (ten: string | null) =>
  ten?.replace(/^\s*(công ty|cty)\s+(tnhh(\s+(mtv|một thành viên))?|cổ phần|cp)?\s*/i, "") || ten || "";

export const tenNguoiGon = (ten: string) => ten.trim().split(/\s+/).slice(-2).join(" ");

/** Phần "Hàng": tên món đầu, số còn lại, tiến độ. Trả từng mẩu, nơi vẽ tự xếp. */
export function chuHang(v: TheViec): { ten: string; sl: string; da: string; con: string } {
  const s = v.summary;
  const dau = s.goods[0] ?? "";
  const ten = s.goodsCount > 1 ? `${dau} và ${s.goodsCount - 1} món nữa` : dau;
  // Khâu đếm theo dòng: tên đã nói "và n món nữa", nhắc số dòng là nói hai lần.
  // Khâu tiền: người thu chi cần biết còn bao nhiêu; không có ô xem tiền thì máy chủ không trả `amount`.
  if (s.toOrder) return { ten, sl: "Chưa đặt nhà cung cấp", da: "", con: "" };
  if (s.toSubmit && s.drafts.length) {
    const them = s.drafts.length > 1 ? ` và ${s.drafts.length - 1} đơn nữa` : "";
    return { ten, sl: `Còn gửi duyệt ${s.drafts[0].number}${them}`, da: "", con: "" };
  }
  if (v.step === "lap_phieu_thu" || v.step === "lap_phieu_chi") {
    const chu = v.step === "lap_phieu_chi" ? "Còn chi" : s.depositOnly ? "Còn thu cọc" : "Còn thu";
    return { ten, sl: s.amount ? `${chu} ${money(s.amount)}` : "", da: "", con: "" };
  }
  return { ten, ...chuSo(s) };
}

/** Số lượng của việc, cho dòng ở bảng và đầu ngăn: đã làm (kèm còn lại), chưa làm gì thì số phải làm. */
export function chuSo(s: { left: number | null; done?: number | null; uom: string | null }) {
  const coSo = s.left !== null && !!s.uom && s.uom !== "dòng";
  if (coSo && (s.done ?? 0) > 0) {
    return { sl: "", da: `Đã làm ${soVN(s.done)} ${s.uom}`, con: s.left ? `Còn ${soVN(s.left)} ${s.uom}` : "" };
  }
  return { sl: coSo && s.left ? `${soVN(s.left)} ${s.uom}` : "", da: "", con: "" };
}

/** "Mở" ở bảng Đã xong: chứng từ đã lập từ việc này; không mở thẳng được thì màn của khâu. */
export function moDich(v: TheViec): ChoToi | null {
  const d = v.downstream;
  if (d?.type === "don_hang_ban") return { nav: "don-hang-ban", params: { openOrderId: d.id } };
  const man = moDeLam(v.step, v.source);
  if (man && !man.params.deLam) return { nav: man.nav, params: {} };
  return moNguon(v.source);
}

export const chuThieuQuyen = (thieu: string[] | undefined) =>
  thieu?.length ? `Bạn chưa làm được vì thiếu quyền ${thieu.join(" và ")}` : "Bạn chưa có quyền lập chứng từ này";
