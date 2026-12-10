/** Dữ liệu mẫu cho test màn Hóa đơn mua. */
import type { HoaDonMua, HoaDonMuaDongChuaGhi } from "../../../api/client";

export const dongChuaGhiMau = (ph: Partial<HoaDonMuaDongChuaGhi> = {}): HoaDonMuaDongChuaGhi => ({
  purchase_delivery_line_id: 71, purchase_request_id: 9, phieu_ma: "PMH-0009", delivery_id: 31, dot_seq: 1,
  delivery_date: "2026-12-01", item_name: "Giấy Couche 150gsm", unit: "kg", so_nhan: 1000, da_ghi: 0, con_lai: 1000,
  don_gia: 10_000, vat_pct: 10, tien_truoc_thue_goi_y: 10_000_000, tien_thue_goi_y: 1_000_000,
  thanh_tien_goi_y: 11_000_000,
  ...ph,
});

export const hoaDonMuaMau = (ph: Partial<HoaDonMua> = {}): HoaDonMua => ({
  id: 1, ma: "HDM00001", supplier_id: 5, supplier_name: "Công ty Giấy Hồng Hà", supplier_code: "NCC-005", invoice_symbol: "1C26TAA",
  invoice_number: "0004571", invoice_date: "2026-12-02", tien_truoc_thue_go: 10_000_000, tien_thue_go: 1_000_000,
  tong_go: 11_000_000, status: "issued", due_date: "2027-01-01", note: null, cancel_reason: null, cancelled_at: null,
  created_by_id: 1, created_by_name: "Kế toán", created_at: "2026-12-02T03:00:00Z", updated_at: null,
  so_dong_hang: 1, so_dong_dich_vu: 0, phieu_mua: [{ id: 9, code: "PMH-0009" }],
  doi_chieu: {
    tien_truoc_thue_dong: 10_000_000, tien_thue_dong: 1_000_000, tong_dong: 11_000_000, tien_truoc_thue_go: 10_000_000,
    tien_thue_go: 1_000_000, tong_go: 11_000_000, lech_truoc_thue: 0, lech_thue: 0, lech_tong: 0, lech: false,
  },
  lech: false,
  ...ph,
});
