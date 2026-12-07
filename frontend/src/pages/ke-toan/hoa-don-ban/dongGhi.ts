/** Dòng của màn ghi chứng từ bán (04/12/2026): đổi gợi ý của máy chủ thành dòng sửa được, tính tiền
 *  tạm theo số đang gõ, dựng thân lời gọi ghi. Hàm thuần, không React.
 *
 *  Tiền dòng hàng do MÁY CHỦ chốt khi ghi (người ghi chỉ gửi số lượng và đơn giá nếu sửa). Số hiện ở
 *  màn ghi là số tạm: dòng chưa sửa lấy nguyên số máy chủ gợi ý, dòng đã sửa nhân lại theo số đang gõ. */
import type { HoaDonBanDongGoiY, HoaDonBanDongIn, HoaDonBanLuot } from "../../../api/client";
import type { CotLuoi } from "../../../components/LuoiDs";

/** Cột của bảng hàng ở ngăn ghi và ngăn xem. Cột Hàng không đặt bề rộng: ăn phần còn lại, tên dài thì xuống dòng. */
export interface CotHang extends CotLuoi { w?: number; n?: boolean }
export const COT_HANG: CotHang[] = [
  { key: "hang", label: "Hàng", coDinh: true },
  { key: "sl", label: "Số lượng", w: 116, n: true },
  { key: "gia", label: "Đơn giá", w: 124, n: true },
  { key: "vat", label: "VAT %", w: 68, n: true },
  { key: "tien", label: "Thành tiền", w: 116, n: true },
];

export type DongGhi = {
  /** Khoá React, không gửi lên máy chủ. */
  khoa: string;
  kind: "hang" | "khac";
  order_id: number;
  order_code: string | null;
  // Dòng hàng.
  order_line_id?: number;
  kind_luot?: "trip" | "tm";
  luot_id?: number;
  luot_ma?: string;
  mo_ta?: string | null;
  /** Số còn ghi được của cặp (dòng đơn, lượt): trần của ô số lượng. */
  qty_con?: number;
  /** Số lượng và đơn giá đang gõ (chữ số). */
  qty: string;
  don_gia: string;
  /** Gợi ý ban đầu — dòng chưa sửa thì dùng nguyên số máy chủ. */
  goc?: HoaDonBanDongGoiY;
  // Dòng khác.
  dien_giai?: string;
  /** Tiền trước thuế của dòng khác. */
  tien: string;
  vat_pct: string;
};

export const khoaLuot = (kind: string, id: number) => `${kind}:${id}`;

const so = (v: string) => (v.trim() === "" ? 0 : Number(v.replace(/\D/g, "")) || 0);
export const soTuChu = so;

/** Dòng hàng gợi ý của một lượt → dòng sửa được. */
export function dongTuGoiY(l: HoaDonBanLuot, d: HoaDonBanDongGoiY): DongGhi {
  return {
    khoa: `h-${d.kind_luot}-${d.luot_id}-${d.order_line_id}`,
    kind: "hang",
    order_id: d.order_id,
    order_code: d.order_code,
    order_line_id: d.order_line_id,
    kind_luot: d.kind_luot,
    luot_id: d.luot_id,
    luot_ma: l.ma,
    mo_ta: d.mo_ta_hang,
    qty_con: d.qty_con,
    qty: String(d.qty_con),
    don_gia: String(d.don_gia),
    goc: d,
    tien: "",
    vat_pct: String(d.vat_pct),
  };
}

export function dongKhacMoi(orderId: number, orderCode: string | null, so: number): DongGhi {
  return {
    khoa: `k-${so}`,
    kind: "khac",
    order_id: orderId,
    order_code: orderCode,
    qty: "",
    don_gia: "",
    dien_giai: "",
    tien: "",
    vat_pct: "",
  };
}

/** Tiền tạm của một dòng. Dòng hàng chưa sửa số lượng hay đơn giá thì lấy đúng số máy chủ gợi ý. */
export function tienDong(d: DongGhi): { truoc: number; thue: number; tong: number } {
  if (d.kind === "khac") {
    const truoc = so(d.tien);
    const thue = Math.round((truoc * so(d.vat_pct)) / 100);
    return { truoc, thue, tong: truoc + thue };
  }
  const g = d.goc;
  if (g && so(d.qty) === g.qty_con && so(d.don_gia) === g.don_gia) {
    return { truoc: g.tien_truoc_thue, thue: g.tien_thue, tong: g.thanh_tien };
  }
  const truoc = so(d.qty) * so(d.don_gia);
  const thue = Math.round((truoc * so(d.vat_pct)) / 100);
  return { truoc, thue, tong: truoc + thue };
}

/** Cộng theo đơn, giữ thứ tự đơn xuất hiện đầu tiên. */
export function tongTheoDon(ds: DongGhi[]) {
  const ra = new Map<number, { order_id: number; order_code: string | null; truoc: number; thue: number; tong: number }>();
  for (const d of ds) {
    const t = tienDong(d);
    const x = ra.get(d.order_id) ?? { order_id: d.order_id, order_code: d.order_code, truoc: 0, thue: 0, tong: 0 };
    x.truoc += t.truoc;
    x.thue += t.thue;
    x.tong += t.tong;
    ra.set(d.order_id, x);
  }
  return [...ra.values()];
}

/** Lỗi theo khoá dòng. Rỗng = ghi được. Số lượng vượt phần còn ghi của lượt là lỗi chặn ngay ở ô. */
export function loiDong(d: DongGhi): string | undefined {
  if (d.kind === "khac") {
    if (!(d.dien_giai ?? "").trim()) return "Ghi diễn giải của dòng khác.";
    if (so(d.tien) <= 0) return "Ghi số tiền của dòng khác.";
    return undefined;
  }
  const q = so(d.qty);
  if (q <= 0) return "Số lượng phải lớn hơn 0.";
  if (d.qty_con != null && q > d.qty_con) return `Chỉ còn ${d.qty_con.toLocaleString("vi-VN")} chưa ghi.`;
  return undefined;
}

/** Dòng → thân lời gọi ghi. Đơn giá chỉ gửi khi người ghi sửa khác gợi ý. */
export function dongGuiDi(d: DongGhi): HoaDonBanDongIn {
  if (d.kind === "khac") {
    return {
      kind: "khac",
      order_id: d.order_id,
      dien_giai: (d.dien_giai ?? "").trim(),
      tien_truoc_thue: so(d.tien),
      vat_pct: d.vat_pct.trim() === "" ? null : so(d.vat_pct),
    };
  }
  const goc = d.goc;
  return {
    kind: "hang",
    order_id: d.order_id,
    order_line_id: d.order_line_id,
    delivery_trip_id: d.kind_luot === "trip" ? d.luot_id : undefined,
    luot_xuat_tm_id: d.kind_luot === "tm" ? d.luot_id : undefined,
    qty: so(d.qty),
    don_gia: goc && so(d.don_gia) === goc.don_gia ? undefined : so(d.don_gia),
  };
}
