/** Dữ liệu mẫu cho test màn Phiếu giao hàng. */
import type { PhieuGiaoChiTiet, PhieuGiaoDs } from "../../../api/phieuGiaoHang";

export const dsMau = (coTien = true): PhieuGiaoDs => ({
  tong: 1, trang: 1, moi_trang: 25,
  dem: { tat_ca: 1, hom_nay: 1, cho_hoa_don: 1, nhap: 0 },
  items: [{
    id: 7, ma: "PGH-2026-00007", customer_id: 3, khach_ten: "Công ty An Phát", kho_id: 1, kho_ten: "Kho thành phẩm",
    ngay_giao: "2026-12-20", nguoi_lap_id: 2, nguoi_lap_ten: "Lan", nguoi_nhan: "Anh Bình",
    sdt_nguoi_nhan: "0900 000 000",
    orders: [
      { id: 11, no: "DH-11", thuong_mai: false },
      { id: 12, no: "DH-12", thuong_mai: false },
      { id: 13, no: "DH-13", thuong_mai: false },
    ],
    trang_thai_hien: "cho_hoa_don", giao_thieu: true, co_hang_tra: false, so_ngay_cho_hoa_don: 3,
    ...(coTien ? { tam_tinh: 1234000 } : {}),
  }],
});

export const chiTietMau = (coTien = true): PhieuGiaoChiTiet => ({
  id: 7, ma: "PGH-2026-00007", customer_id: 3, khach_ten: "Công ty An Phát", khach_ma_so_thue: "0312345678",
  khach_dia_chi: "12 Lê Lợi", kho_id: 1, kho_ten: "Kho thành phẩm", ngay_giao: "2026-12-20", dia_chi: "KCN Tân Bình",
  nguoi_nhan: "Anh Bình", sdt_nguoi_nhan: "0900 000 000", bien_so_xe: "61C-205.77", ghi_chu: null,
  trang_thai: "da_gui_kho", ly_do_huy: null, nguoi_lap_ten: "Lan", ban_sua: 2,
  trang_thai_hien: "cho_hoa_don", giao_thieu: false, co_hang_tra: false, so_ngay_cho_hoa_don: 3,
  orders: [
    { id: 11, no: "DH-11", thuong_mai: false, chua_ghi_duoc_vi: null },
    { id: 12, no: "DH-12", thuong_mai: false, chua_ghi_duoc_vi: "Kho chưa xuất xong hàng của đơn này." },
  ],
  dong: [11, 12].map((oid, i) => ({
    id: 100 + i, order_id: oid, order_no: `DH-${oid}`, order_line_id: 200 + i, ten: `Hộp giấy ${oid}`, dvt: "hộp",
    so_luong: 10, so_xuat: 10, so_giao: 10, da_ghi: 4, cho_tra: 0, con_tra: 0, tra_ngay: 0, lo: [`LOT-${oid}`], gio_len_xe: null,
    ...(coTien ? { don_gia: 1000, thanh_tien: 10000 } : {}),
  })),
  tong_quan: coTien
    ? {
        so_mat_hang: 2,
        hoa_don: { chung_tu: [], tien_da_ghi: 0, tien_con_lai: 20000 },
        thu: { da_thu: 0, tong: 0 },
      }
    : { so_mat_hang: 2, hoa_don: { chung_tu: [] } },
  ...(coTien ? { tam_tinh: 20000 } : {}),
});
