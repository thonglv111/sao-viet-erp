// Từ một việc đi tới đâu: màn của chứng từ nguồn, và màn để làm khâu đó.
import type { NavParams } from "../AppShell";

export interface ChoToi {
  nav: string;
  params: NavParams;
}

export interface NguonViec {
  type: string;
  id: number;
  number: string;
}

export const TEN_NGUON: Record<string, string> = {
  bao_gia: "Báo giá",
  don_hang_ban: "Đơn hàng bán",
  yeu_cau_mua_hang: "Yêu cầu mua hàng",
  don_mua_hang: "Đơn mua hàng",
  dot_nhan_hang: "Đợt nhận hàng",
  yeu_cau_kho: "Yêu cầu kho",
};

// Đợt nhận không có mã riêng ("PMH… đợt 1"): mở theo mã đơn mua.
const maDau = (so: string) => so.split(" ")[0] ?? so;

/** Mở chứng từ nguồn của việc. */
export function moNguon(n: NguonViec): ChoToi | null {
  switch (n.type) {
    case "bao_gia": return { nav: "bao-gia", params: { openQuoteId: n.id } };
    case "don_hang_ban": return { nav: "don-hang-ban", params: { openOrderId: n.id } };
    case "yeu_cau_mua_hang": return { nav: "yeu-cau-mua-hang", params: { focusRequestCode: maDau(n.number) } };
    case "don_mua_hang":
    case "dot_nhan_hang": return { nav: "mua-hang", params: { focusRequestCode: maDau(n.number) } };
    case "yeu_cau_kho": return { nav: "kho-main", params: { khoOpenRequest: { id: n.id, view: "denghi" } } };
    default: return null;
  }
}

/** "Xem quy trình": chứng từ nguồn ở tab Quy trình. Báo giá có tab đó; loại chưa có thì mở chứng từ. */
export function moQuyTrinh(n: NguonViec): ChoToi | null {
  const toi = moNguon(n);
  return toi && n.type === "bao_gia" ? { nav: toi.nav, params: { ...toi.params, quyTrinh: true } } : toi;
}

/** Màn để làm từng khâu. Gói B nối phần điền sẵn chứng từ đích (J4) tại đây. */
const MAN_LAM: Record<string, string> = {
  lap_don_ban: "don-hang-ban",
  lap_lenh_sx: "ke-hoach-sx",
  lap_phieu_giao: "phieu-giao-hang",
  lap_hoa_don_ban: "ke-toan-hoa-don-ban",
  dat_mua: "mua-hang",
  nhan_hang: "mua-hang",
  ghi_hoa_don_mua: "ke-toan-hoa-don-mua",
  lap_phieu_kho: "kho-main",
  lap_phieu_thu: "ke-toan-phieu-thu",
  lap_phieu_chi: "ke-toan-phieu-chi",
};

/** Khâu đã mở thẳng được màn lập điền sẵn: `deLam` để nơi mở gắn thêm mã việc (`workItem`). */
const DIEN_SAN = new Set(["lap_don_ban", "lap_lenh_sx", "lap_hoa_don_ban", "lap_phieu_kho",
  "lap_phieu_thu", "dat_mua", "nhan_hang", "ghi_hoa_don_mua", "lap_phieu_chi"]);

export function moDeLam(khau: string, nguon: NguonViec): ChoToi | null {
  const nav = MAN_LAM[khau];
  if (!nav) return null;
  // Phiếu giao mở phiếu mới với đơn chọn sẵn.
  if (khau === "lap_phieu_giao") return { nav, params: { deLam: true, lapTuDon: nguon.id } };
  if (DIEN_SAN.has(khau)) return { nav, params: { deLam: true } };
  // Mua hàng lọc sẵn đúng mã; các màn khác tạm mở danh sách.
  return { nav, params: nav === "mua-hang" ? { focusRequestCode: maDau(nguon.number) } : {} };
}
