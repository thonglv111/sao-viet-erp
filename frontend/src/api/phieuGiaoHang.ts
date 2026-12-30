// API phiếu giao hàng — gọi tới /api/phieu-giao-hang.
import type { CachGiaoDoDang, CachGiaoRow, LoaiCachGiao } from "./giaoHangHp";
import { authed, fetchNhiPhan, type StockRequestKind, type StockRequestStatus } from "./client";

export interface PhieuGiaoDongIn {
  order_id: number;
  order_no: string;
  order_line_id: number;
  ten: string;
  dvt: string | null;
  ma_hang: string | null;
  /** Số khách thực nhận (mẫu có giá) và số kho thực xuất (mẫu 02-VT). */
  so_luong: number;
  so_xuat: number;
  /** Số ghi trên phiếu giao — cột "Yêu cầu" của mẫu in. */
  so_yeu_cau?: number;
  /** Chỉ có khi người xem có Xem tiền. */
  thanh_tien?: number;
  tien_vat?: number;
  vat_pct?: number | null;
}

export interface PhieuGiaoDuLieuIn {
  ma: string;
  bien_so_xe?: string | null;
  so_phieu: string[];
  ngay: string;
  kho_ten?: string | null;
  nguoi_lap: string | null;
  nguoi_mua: string | null;
  khach_ten: string | null;
  khach_ma_so_thue: string | null;
  khach_dia_chi: string | null;
  khach_dien_thoai: string | null;
  orders: { id: number; no: string; po: string | null; sale_name: string | null }[];
  dong: PhieuGiaoDongIn[];
}

/** Số máy chủ tính từ kho và hóa đơn thật (mười trạng thái). */
export type TrangThaiPhieu =
  | "nhap" | "cho_duyet" | "bi_tra_lai" | "cho_kho" | "xuat_mot_phan"
  | "cho_hoa_don" | "hoa_don_mot_phan" | "hoan_thanh" | "da_tra_hang" | "da_huy";

export interface PhieuGiaoHien {
  trang_thai_hien: TrangThaiPhieu;
  giao_thieu: boolean;
  co_hang_tra: boolean;
  so_ngay_cho_hoa_don: number | null;
}

export interface PhieuGiaoDong extends PhieuGiaoHien {
  id: number;
  ma: string;
  customer_id: number | null;
  khach_ten: string | null;
  kho_id: number | null;
  kho_ten: string | null;
  ngay_giao: string;
  nguoi_lap_id: number | null;
  nguoi_lap_ten: string | null;
  nguoi_nhan: string | null;
  sdt_nguoi_nhan: string | null;
  orders: DonCuaPhieuGiao[];
  /** Chỉ có khi người xem có Xem tiền. */
  tam_tinh?: number;
  /** Chỉ bản cài Hà Phương gửi về. */
  cach_giao?: LoaiCachGiao | null;
  nguoi_giao_ten?: string | null;
}

export interface DonCuaPhieuGiao {
  id: number;
  no: string;
  thuong_mai: boolean;
}

export type TabPhieu = "tat_ca" | "hom_nay" | "cho_hoa_don" | "nhap";

export interface PhieuGiaoDs {
  items: PhieuGiaoDong[];
  tong: number;
  trang: number;
  moi_trang: number;
  dem: Record<TabPhieu, number>;
}

export interface PhieuGiaoThamSo {
  tab?: TabPhieu;
  q?: string;
  khach_id?: number;
  kho_id?: number;
  nguoi_lap_id?: number;
  trang_thai?: TrangThaiPhieu;
  tu?: string;
  den?: string;
  da_huy?: boolean;
  /** Cột đang sắp; vắng = thứ tự mặc định. Thiếu Xem tiền thì máy chủ bỏ qua `tam_tinh`. */
  sap_xep?: "ma" | "tam_tinh" | "trang_thai" | "ngay_giao";
  chieu?: "asc" | "desc";
  trang?: number;
  moi_trang?: number;
}

export interface PhieuGiaoBoLoc {
  khach: { id: number; ten: string }[];
  kho: { id: number; ten: string }[];
  nguoi_lap: { id: number; ten: string }[];
}

export interface PhieuGiaoHangDongCT {
  id: number;
  order_id: number;
  order_no: string;
  order_line_id: number;
  ten: string;
  dvt: string | null;
  so_luong: number;
  so_xuat: number;
  /** Số khách thực nhận đã chốt; null = đơn chưa chốt. */
  so_giao: number | null;
  da_ghi: number;
  /** Khách đã trả, đang chờ kho ghi sổ phiếu nhập. */
  cho_tra: number;
  /** Số còn trả được (đã trừ phần đang chờ kho). */
  con_tra: number;
  /** Phần của `con_tra` chưa lập hóa đơn: trả được ngay, không phải điều chỉnh hóa đơn trước. */
  tra_ngay: number;
  lo: string[];
  gio_len_xe: string | null;
  don_gia?: number;
  thanh_tien?: number;
}

/** Một yêu cầu kho của phiếu (xuất, hoặc nhập lại hàng khách trả) kèm các phiếu kho đã ghi sổ. */
export interface PhieuGiaoYeuCauKho {
  id: number;
  ma: string;
  loai: StockRequestKind;
  trang_thai: StockRequestStatus;
  phieu_kho: { id: number; ma: string }[];
}

export interface PhieuGiaoChiTiet extends PhieuGiaoHien {
  /** Máy chủ cũ chưa trả thì vắng. */
  yeu_cau_kho?: PhieuGiaoYeuCauKho[];
  id: number;
  ma: string;
  customer_id: number | null;
  khach_ten: string | null;
  khach_ma_so_thue: string | null;
  khach_dia_chi: string | null;
  kho_id: number | null;
  kho_ten: string | null;
  ngay_giao: string;
  dia_chi: string;
  nguoi_nhan: string | null;
  sdt_nguoi_nhan: string | null;
  bien_so_xe: string | null;
  ghi_chu: string | null;
  trang_thai: string;
  ly_do_huy: string | null;
  nguoi_lap_ten: string | null;
  ban_sua: number;
  dong: PhieuGiaoHangDongCT[];
  orders: { id: number; no: string; thuong_mai: boolean; chua_ghi_duoc_vi: string | null }[];
  tong_quan: {
    so_mat_hang: number;
    hoa_don: { chung_tu: { id: number; ma: string }[]; tien_da_ghi?: number; tien_con_lai?: number };
    thu?: { da_thu: number; tong: number };
  };
  tam_tinh?: number;
  cach_giao?: CachGiaoRow | null;
}

export interface PhieuGiaoSoKho {
  voucher_id: number;
  phieu_ma: string;
  loai: "XUAT" | "NHAP";
  ngay: string;
  order_id: number | null;
  order_no: string | null;
  ten: string | null;
  dvt: string | null;
  so_luong: number;
  kho_id: number;
  kho_ten: string | null;
  ma_lo: string | null;
  /** Tồn của mặt hàng ở kho đó ngay sau khi dòng được ghi sổ, theo `dvt`. */
  ton_sau: number;
}

export interface PhieuGiaoNhatKy {
  luc: string | null;
  nguoi: string | null;
  noi_dung: string;
}

export interface DonLayDuoc {
  order_id: number;
  order_no: string;
  khach_id: number;
  khach_ten: string | null;
  khach_ma_so_thue: string | null;
  khach_dia_chi: string | null;
  po_khach: string | null;
  thuong_mai: boolean;
  ngay_dat: string | null;
  ngay_hen: string | null;
  da_giao_pct: number;
  dia_chi_giao: string | null;
  nguoi_nhan: string | null;
  sdt_nguoi_nhan: string | null;
}

export interface HangCuaDon {
  order_id: number;
  order_no: string;
  order_line_id: number;
  ten: string;
  ma_hang: string | null;
  dvt: string | null;
  con_phai_giao: number;
  giao_duoc: number;
  ton: number;
  /** Dòng cùng khoá ăn chung `ton_kha_dung` (đơn vị gốc của món); `he_so` = một đơn vị dòng bằng mấy gốc. */
  ton_khoa: string | null;
  ton_kha_dung: number;
  he_so: number;
  /** Nơi giao đơn bán ghi. */
  dia_chi_giao?: string | null; nguoi_nhan?: string | null; sdt_nguoi_nhan?: string | null;
  /** Chỉ có khi người xem có Xem tiền. `don_gia` là giá sau CK; `don_gia_goc` chỉ có khi dòng có CK. */
  don_gia?: number;
  don_gia_goc?: number | null;
  vat_pct?: number;
  ck_pct?: number | null;
  ck_tien?: number | null;
}

export interface KhoXuat {
  san_xuat: { id: number; ten: string }[];
  thuong_mai: { id: number; ten: string }[];
  /** "submit": loại đang bật duyệt, nút là Gửi duyệt. */
  nhan_gui?: "submit" | "confirm";
}

export interface PhieuGiaoLapIn {
  customer_id: number;
  kho_id: number | null;
  ngay_giao: string;
  dia_chi: string;
  nguoi_nhan: string;
  sdt_nguoi_nhan: string;
  bien_so_xe: string;
  ghi_chu: string;
  dong: { order_id: number; order_line_id: number; so_luong: number }[];
  phuong_thuc?: CachGiaoDoDang;
}

function chuoiLoc(p: PhieuGiaoThamSo): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(p)) if (v != null && v !== "" && v !== false) q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : "";
}

const GOC = "/api/phieu-giao-hang";

export const phieuGiaoHangApi = {
  danhSach(token: string, p: PhieuGiaoThamSo): Promise<PhieuGiaoDs> {
    return authed<PhieuGiaoDs>(`${GOC}${chuoiLoc(p)}`, token);
  },
  boLoc(token: string): Promise<PhieuGiaoBoLoc> {
    return authed<PhieuGiaoBoLoc>(`${GOC}/bo-loc`, token);
  },
  /** `ids` = các phiếu đã tick: có thì chỉ xuất đúng chúng, không thì theo bộ lọc. */
  async excel(token: string, p: PhieuGiaoThamSo, ids: number[] = []): Promise<Blob> {
    const them = ids.map((i) => `ids=${i}`).join("&");
    const q = chuoiLoc(p);
    return (await fetchNhiPhan(`${GOC}/xuat-excel${q}${them ? `${q ? "&" : "?"}${them}` : ""}`, token)).blob();
  },
  donLayDuoc(token: string, p: { q?: string; khach_id?: number; trang?: number; order_id?: number }):
    Promise<{ items: DonLayDuoc[]; total: number; trang: number }> {
    return authed(`${GOC}/don-lay-duoc${chuoiLoc(p)}`, token);
  },
  hangCuaDon(token: string, order_ids: number[], kho_id?: number | null): Promise<HangCuaDon[]> {
    const q = order_ids.map((i) => `order_ids=${i}`).join("&");
    return authed<HangCuaDon[]>(`${GOC}/hang-cua-don?${q}${kho_id ? `&kho_id=${kho_id}` : ""}`, token);
  },
  khoXuat(token: string): Promise<KhoXuat> {
    return authed<KhoXuat>(`${GOC}/kho-xuat`, token);
  },
  lap(token: string, body: PhieuGiaoLapIn): Promise<PhieuGiaoChiTiet> {
    return authed<PhieuGiaoChiTiet>(GOC, token, { method: "POST", body: JSON.stringify(body) });
  },
  sua(token: string, id: number, body: PhieuGiaoLapIn & { ban: number }): Promise<PhieuGiaoChiTiet> {
    return authed<PhieuGiaoChiTiet>(`${GOC}/${id}`, token, { method: "PUT", body: JSON.stringify(body) });
  },
  xacNhan(token: string, id: number, ban: number): Promise<PhieuGiaoChiTiet> {
    return authed<PhieuGiaoChiTiet>(`${GOC}/${id}/xac-nhan`, token, { method: "POST", body: JSON.stringify({ ban }) });
  },
  chiTiet(token: string, id: number): Promise<PhieuGiaoChiTiet> {
    return authed<PhieuGiaoChiTiet>(`${GOC}/${id}`, token);
  },
  soKho(token: string, id: number): Promise<PhieuGiaoSoKho[]> {
    return authed<PhieuGiaoSoKho[]>(`${GOC}/${id}/so-kho`, token);
  },
  nhatKy(token: string, id: number): Promise<PhieuGiaoNhatKy[]> {
    return authed<PhieuGiaoNhatKy[]>(`${GOC}/${id}/nhat-ky`, token);
  },
  huy(token: string, id: number, ban: number, ly_do: string): Promise<PhieuGiaoChiTiet> {
    return authed<PhieuGiaoChiTiet>(`${GOC}/${id}/huy`, token, { method: "POST", body: JSON.stringify({ ban, ly_do }) });
  },
  traHang(token: string, id: number, ban: number, dong: { dong_id: number; so_luong: number }[]):
    Promise<PhieuGiaoChiTiet> {
    return authed<PhieuGiaoChiTiet>(`${GOC}/${id}/tra-hang`, token, {
      method: "POST", body: JSON.stringify({ ban, dong }),
    });
  },
  lenXe(token: string, id: number, dong_id: number, len_xe: boolean): Promise<PhieuGiaoChiTiet> {
    return authed<PhieuGiaoChiTiet>(`${GOC}/${id}/len-xe`, token, {
      method: "POST", body: JSON.stringify({ dong_id, len_xe }),
    });
  },
  duLieuIn(token: string, id: number): Promise<PhieuGiaoDuLieuIn> {
    return authed<PhieuGiaoDuLieuIn>(`/api/phieu-giao-hang/${id}/du-lieu-in`, token);
  },
  daIn(token: string, id: number, mau: "co_gia" | "khong_gia"): Promise<void> {
    return authed<void>(`/api/phieu-giao-hang/${id}/in`, token, { method: "POST", body: JSON.stringify({ mau }) });
  },
};
