/** Dữ liệu mẫu cho test màn Hóa đơn bán. */
import type { HoaDonBan, HoaDonBanLuot } from "../../../api/client";

export const luotMau = (ph: Partial<HoaDonBanLuot> = {}): HoaDonBanLuot => ({
  order_id: 40, order_code: "DH-0412", kind_luot: "trip", luot_id: 5, ma: "GH-0005",
  ngay_giao: "2026-12-01", gia_tri: 11_000_000, gia_tri_con: 11_000_000,
  dong: [{
    order_id: 40, order_code: "DH-0412", order_line_id: 9, mo_ta_hang: "Hộp carton 3 lớp", kind_luot: "trip",
    luot_id: 5, qty_giao: 100, qty_da_ghi: 0, qty_con: 100, don_gia: 100_000, vat_pct: 10,
    tien_truoc_thue: 10_000_000, tien_thue: 1_000_000, thanh_tien: 11_000_000, chiet_khau: 0, ke_gia: 0,
  }],
  ...ph,
});

export const hoaDonMau = (ph: Partial<HoaDonBan> = {}): HoaDonBan => ({
  id: 1, ma: "HDB00001", customer_id: 12, customer_name: "Thực phẩm An Phát", ngay_chung_tu: "2026-12-02", loai: "goc",
  status: "issued", invoice_symbol: "C26TAA", invoice_number: "0001234", invoice_date: "2026-12-02",
  co_so: true, ngay_tinh_han: "2026-12-02", due_date: null, payment_term_days_snapshot: null,
  thay_boi_id: null, het_hieu_luc_tu: null, ghi_chu: null, amount_vnd: 11_000_000,
  tien_truoc_thue: 10_000_000, tien_thue: 1_000_000, chiet_khau: 0, ke_gia: 0, so_dong: 1, so_don: 1,
  don_hang: ["DH-0412"], created_by_user_id: 1, created_by_name: "Kế toán", created_at: "2026-12-02T03:00:00Z",
  cancelled_by_user_id: null, cancelled_by_name: null, cancelled_at: null, cancel_reason: null,
  received_amount: 0, remaining_amount: 0, direct_received_amount: 0, deposit_offset_amount: 0,
  ke_thue_tndn_pct: null, ke_thue_tndn: 0, lines: [], parts: [], lich_su: [],
  thay_boi: null, thay_cho: [], dieu_chinh: [], dieu_chinh_cho: [], canh_bao: [],
  ...ph,
} as HoaDonBan);
