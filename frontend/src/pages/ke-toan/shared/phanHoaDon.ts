/** Khoá và chữ hiển thị của PHẦN chứng từ bán (04/12/2026).
 *
 *  Công nợ phải thu tính theo phần (chứng từ, đơn): một chứng từ gộp hai đơn ra hai dòng. Mọi chỗ chọn dòng,
 *  gộp phiếu, React key của màn kế toán phải lấy khoá phần, không lấy `invoice_id` trần, kẻo hai dòng của
 *  cùng chứng từ đè nhau. Chứng từ được gọi bằng mã nội bộ (HDB…); số hoá đơn chỉ đứng thay khi thiếu mã. */

export const KHONG_SO = "Không số";

/** Khoá phần: cặp (chứng từ, đơn). Dùng được cho dòng công nợ, hàng chờ thu, hàng chờ chi CK/kê. */
export const khoaPhan = (r: { invoice_id: number; order_id: number }) => `${r.invoice_id}:${r.order_id}`;

/** Khoá phần của dòng chỉ có `sales_invoice_id` (hàng chờ CK/kê, dòng phiếu thu). */
export const khoaPhanHd = (r: { sales_invoice_id: number; order_id: number }) => `${r.sales_invoice_id}:${r.order_id}`;

/** Tên chứng từ: mã nội bộ; thiếu mã thì số hoá đơn, thiếu cả hai thì "Không số". */
export const soHoaDonHien = (so: string | null | undefined, ma?: string | null) =>
  ma || (so && so.trim() ? so : KHONG_SO);

/** Nhãn ngắn của chứng từ: "HDB00001"; thiếu mã thì "HĐ 0001234" hoặc "Không số". */
export const nhanHoaDon = (so: string | null | undefined, ma?: string | null) =>
  ma || (so && so.trim() ? `HĐ ${so}` : KHONG_SO);

/** Ngày hiển thị của chứng từ: ngày chứng từ, thiếu thì ngày hoá đơn. Hạn trả vẫn là `due_date`. */
export const ngayChungTu = (r: { ngay_chung_tu?: string | null; invoice_date?: string | null }) =>
  r.ngay_chung_tu ?? r.invoice_date ?? "";
