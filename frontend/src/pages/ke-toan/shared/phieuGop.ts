/** Phiếu chi/thu GỘP nhiều chứng từ (17/10/2026: "một phiếu cho cả lượt"): một số phiếu, bên trong là
 *  bảng phân bổ `lines`. Phiếu lẻ có đúng một dòng (hoặc chưa trả `lines`) — mọi màn đọc như cũ. */
import type { PaymentReceiptLineRow, PaymentVoucherLineRow, PaymentVoucherRow } from "../../../api/client";
import { nhanHoaDon } from "./phanHoaDon";

/** Dòng trả một hóa đơn dịch vụ (04/12/2026): trỏ `purchase_invoice_id`, không có phiếu mua và đợt. */
export const laDongDichVu = (l: unknown) => (l as { purchase_invoice_id?: number | null }).purchase_invoice_id != null;

/** Phiếu có nhiều dòng, hoặc dù một dòng mà trả hóa đơn dịch vụ: đầu phiếu không có đơn mua nguồn nên màn
 *  đọc theo bảng dòng, không theo phiếu lẻ của đơn mua. */
export const laGop = (row: { lines?: unknown[] | null }) =>
  (row.lines?.length ?? 0) > 1 || (row.lines ?? []).some(laDongDichVu);

/** "HDM00001 số 0004571": mã nội bộ rồi tới số trên tờ hóa đơn của nhà cung cấp. */
const hoaDonMua = (l: PaymentVoucherLineRow) =>
  l.hoa_don_ma ? `${l.hoa_don_ma}${l.invoice_number ? ` số ${l.invoice_number}` : ""}` : l.invoice_number ?? "";

/** "PMH-0009 cọc" / "PMH-0010 đợt 2" / "hóa đơn HDM00001 số 0004571 Cước vận chuyển" — tên một dòng của phiếu chi. */
export const tenDongChi = (l: PaymentVoucherLineRow) =>
  laDongDichVu(l)
    ? `hóa đơn ${hoaDonMua(l)}${l.dien_giai ? ` ${l.dien_giai}` : ""}`.trim()
    : `${l.purchase_code ?? ""} ${l.delivery_seq_no != null ? `đợt ${l.delivery_seq_no}` : "cọc"}`.trim();

/** "HDB00001 đơn DH-0018" / "Cọc đơn DH-0021" — tên một dòng của phiếu thu gộp. Dòng trỏ chứng từ
 *  (`sales_invoice_id`) mà không số thì KHÔNG phải cọc. */
export const tenDongThu = (l: PaymentReceiptLineRow) =>
  `${l.sales_invoice_id != null || l.invoice_number ? nhanHoaDon(l.invoice_number, l.hoa_don_ma) : "Cọc"} đơn ${l.order_code ?? ""}`.trim();

/** Một phiếu chi nhìn từ MỘT đơn mua: phiếu lẻ là chính nó; phiếu gộp tách thành từng dòng của đơn
 *  đó (đầu phiếu gộp không có đợt — xếp theo `delivery_id` của phiếu thì nó rơi nhầm vào cọc). */
export type KhoanPhieuChi = { v: PaymentVoucherRow; deliveryId: number | null; amount: number; gop: boolean };

export function khoanPhieuChiCuaDon(donId: number, ds: PaymentVoucherRow[]): KhoanPhieuChi[] {
  return ds.flatMap((v): KhoanPhieuChi[] =>
    laGop(v)
      ? v.lines!.filter((l) => l.purchase_request_id === donId)
          .map((l) => ({ v, deliveryId: l.delivery_id, amount: l.amount, gop: true }))
      : [{ v, deliveryId: v.delivery_id, amount: v.amount_vnd, gop: false }],
  );
}
