// Sản xuất tại xưởng (In Hà Phương, cờ `san_xuat_tai_xuong`) — mặt ĐỌC theo lệnh.
// Máy chủ: `backend/app/routers/san_xuat_xuong.py`. Thao tác ghi (bắt đầu, ghi sản lượng, xin vật tư…)
// đi các endpoint `api.sanXuat.*` sẵn có; ở đây không có số tiền nào.
import { authed, type SxVatTuCap } from "./client";

export type TrangThaiLenhXuong = "chua_bat_dau" | "dang_lam" | "tam_dung" | "hoan_thanh";

export interface LenhXuongDong {
  lsx_id: number;
  ma: string | null;
  san_pham: string | null;
  khach: string | null;
  don: string | null;
  so_luong: number | null;
  don_vi: string | null;
  han_giao: string | null;
  gap: boolean;
  ngay_tao: string | null;
  /** `ten` rỗng khi lệnh đã xong hết (không còn bước đang làm): chỉ còn "xong 5/5". */
  buoc_dang_lam: { ten: string; vi_tri: string } | null;
  trang_thai: TrangThaiLenhXuong;
  /** Mức vật tư đang chặn bắt đầu (`cho_kho`, `kho_dang_soan`, `cap_thieu`, `chua_yeu_cau`); null = không chặn. */
  vat_tu_muc: string | null;
  co_viec_can_ghi: boolean;
  loi_kcs_cho_xem: boolean;
  /** Bản cài không dùng KCS: bước cuối còn số đã làm mà chưa bấm Gửi nhập kho. */
  chua_gui_kho?: boolean;
  ghi_chu: string | null;
}

export interface LenhXuongList {
  items: LenhXuongDong[];
  total: number;
  page: number;
  page_size: number;
  facets: Record<string, number>;
  /** Giá trị điều kiện Khách hàng / Công đoạn đang làm của nút Lọc, kèm số lệnh (máy chủ đếm). */
  khach_loc?: { id: number; ten: string; so: number }[];
  buoc_loc?: { ten: string; so: number }[];
}

/** Bộ lọc danh sách — cũng là bộ lọc của `lan-can`, để Trước/Sau đi đúng tập đang xem. */
export interface LocLenhXuong {
  q?: string;
  trang_thai?: TrangThaiLenhXuong[];
  co_viec_can_ghi?: boolean;
  cho_vat_tu?: boolean;
  loi_kcs_cho_xem?: boolean;
  chua_gui_kho?: boolean;
  khach_hang_id?: number;
  buoc?: string;
  tu_ngay?: string;
  den_ngay?: string;
  moc?: "tao" | "han_giao";
  sap_xep?: "gap" | "han_giao" | "ma";
}

/** Một dòng lưu ý của bước: loại, nội dung (null = không có), người ghi và lúc ghi (chỉ ghi chú kế hoạch). */
export interface LuuYBuoc {
  loai: string;
  noi_dung: string | null;
  nguoi: string | null;
  luc: string | null;
}

/** Thành phẩm của bước cuối sang kho, theo đơn vị ra của bước. Máy chủ tính cả ba số. */
export interface NhapKhoBuoc {
  con_gui: number;
  da_gui: number;
  da_nhan: number;
}

/** Bước chạy CHUNG của bài ghép: số đã ghi và số kế hoạch là của CẢ bài, ghi ở lệnh nào cũng cộng vào đó. */
export interface InChungBuoc {
  bai_ghep_id: number | null;
  bai_ghep_ma: string | null;
  /** Mã các lệnh còn lại cùng chạy chung bước này. */
  cung_lenh: string[];
  da_ghi: number;
  ke_hoach: number | null;
}

export interface BuocXuong {
  cong_viec_id: number;
  ten: string | null;
  to: string | null;
  trang_thai: string;
  da_nhan: number | null;
  /** Bước đầu chuỗi: `da_nhan` là số vào KẾ HOẠCH chứ chưa phải số nhận thật. */
  da_nhan_la_ke_hoach?: boolean;
  da_lam: number;
  hong: number;
  tran_ghi: number | null;
  /** Đơn vị ĐẦU RA của bước (Đã làm, Hỏng). */
  don_vi: string | null;
  /** Đơn vị ĐẦU VÀO của bước (Đã nhận): tờ giấy, tờ in... */
  don_vi_vao: string | null;
  bat_dau_luc: string | null;
  ket_thuc_luc: string | null;
  ghi_chu_buoc: string | null;
  /** Tổng số cái lỗi KCS ghi cho công đoạn này (công đoạn GÂY lỗi), đã xem hay chưa. */
  so_loi_kcs: number;
  so_loi_chua_xem: number;
  luu_y: LuuYBuoc[];
  la_thue_ngoai: boolean;
  /** Chỉ bước cuối, khi bản cài không dùng KCS và bước không thuê ngoài. */
  nhap_kho?: NhapKhoBuoc | null;
  /** Có khi bước chạy chung với lệnh khác trong một bài ghép. */
  in_chung?: InChungBuoc | null;
  version: number;
}

/** Vật tư MỘT bước: nguyên khối `vat_tu_cap` của tab Vật tư cũ, máy chủ không cộng gộp. */
export interface VatTuXuong {
  cong_viec_id: number;
  buoc: string | null;
  vat_tu_cap: SxVatTuCap;
}

export interface QuyenXuong {
  run_order: boolean;
  confirm_output: boolean;
  warehouse: boolean;
  xem_loi_kcs: boolean;
}

export interface LenhXuongChiTiet {
  lsx_id: number;
  ma: string | null;
  san_pham: string | null;
  khach: string | null;
  don: string | null;
  so_luong: number | null;
  don_vi: string | null;
  han_giao: string | null;
  gap: boolean;
  trang_thai: TrangThaiLenhXuong;
  buoc: BuocXuong[];
  vat_tu: VatTuXuong[];
  quy_cach: unknown;
  luu_y: { ghi_chu_lenh: string | null };
  quyen: QuyenXuong;
  /** Phiên bản gói đang phát hành; so với `pv` trên phiếu giấy vừa quét. */
  phien_ban?: number | null;
}

export interface KetQuaGuiKho {
  request_id: number;
  ma: string;
  cong_viec_id: number;
  so_luong: number;
  don_vi: string | null;
}

export interface LanCan {
  vi_tri: number | null;
  tong: number;
  truoc_id: number | null;
  sau_id: number | null;
}

function thamSo(loc: LocLenhXuong, them: Record<string, string | number | undefined> = {}): string {
  const s = new URLSearchParams();
  if (loc.q) s.set("q", loc.q);
  (loc.trang_thai ?? []).forEach((t) => s.append("trang_thai", t));
  if (loc.co_viec_can_ghi) s.set("co_viec_can_ghi", "true");
  if (loc.cho_vat_tu) s.set("cho_vat_tu", "true");
  if (loc.loi_kcs_cho_xem) s.set("loi_kcs_cho_xem", "true");
  if (loc.chua_gui_kho) s.set("chua_gui_kho", "true");
  if (loc.khach_hang_id != null) s.set("khach_hang_id", String(loc.khach_hang_id));
  if (loc.buoc) s.set("buoc", loc.buoc);
  if (loc.tu_ngay) s.set("tu_ngay", loc.tu_ngay);
  if (loc.den_ngay) s.set("den_ngay", loc.den_ngay);
  if (loc.moc) s.set("moc", loc.moc);
  if (loc.sap_xep) s.set("sap_xep", loc.sap_xep);
  for (const [k, v] of Object.entries(them)) if (v !== undefined) s.set(k, String(v));
  const t = s.toString();
  return t ? `?${t}` : "";
}

/** Một người ở dải ghi sản lượng từng người (cờ `san_luong_tung_nguoi`). */
export interface NguoiGhiXuong {
  employee_id: number;
  ma: string | null;
  ho_ten: string;
  to_ten: string | null;
  /** Bày sẵn trong lưới. */
  san: boolean;
  to_khac: boolean;
  /** Lý do không làm ngày đang chọn; null = đi làm. */
  nghi: string | null;
}
export interface DanhSachNguoiGhi {
  /** Công đoạn có khai tổ. */
  co_to: boolean;
  nguoi: NguoiGhiXuong[];
}

export const sxxApi = {
  nguoiGhi(token: string, congViecId: number, ngay: string): Promise<DanhSachNguoiGhi> {
    return authed<DanhSachNguoiGhi>(`/api/san-xuat-xuong/cong-viec/${congViecId}/nguoi-ghi?ngay=${ngay}`, token);
  },
  danhSach(token: string, loc: LocLenhXuong, page: number, size: number): Promise<LenhXuongList> {
    return authed<LenhXuongList>(`/api/san-xuat-xuong/lenh${thamSo(loc, { page, size })}`, token);
  },
  chiTiet(token: string, lsxId: number): Promise<LenhXuongChiTiet> {
    return authed<LenhXuongChiTiet>(`/api/san-xuat-xuong/lenh/${lsxId}`, token);
  },
  lanCan(token: string, lsxId: number, loc: LocLenhXuong): Promise<LanCan> {
    return authed<LanCan>(`/api/san-xuat-xuong/lenh/${lsxId}/lan-can${thamSo(loc)}`, token);
  },
  /** Gửi mọi số chưa gửi của bước cuối thành một yêu cầu nhập kho thành phẩm. */
  guiNhapKho(token: string, congViecId: number): Promise<KetQuaGuiKho> {
    return authed<KetQuaGuiKho>(`/api/san-xuat-xuong/cong-viec/${congViecId}/gui-nhap-kho`, token, { method: "POST" });
  },
};
