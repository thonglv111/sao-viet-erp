// Thuê gia công (spec docs/superpowers/specs/2026-12-24-thue-gia-cong-gon-design.md).
// Máy chủ: `backend/app/routers/thue_gia_cong.py`. Lệnh chỉ còn cờ Thuê ngoài; đặt nhà, mang đi, nhận
// về, trả tiền nằm ở màn Thuê gia công: mỗi việc một dòng, mỗi dòng một nút cho việc kế tiếp.
import { authed } from "./client";

/** Thông tin lệnh đi kèm mọi bản ghi gia công: mã lệnh, khách, mã đơn, mặt hàng, hạn giao. */
export interface TgcLenh {
  lsx_id: number;
  lsx_ma: string;
  khach_hang: string;
  don_hang_ma: string;
  mat_hang: string;
  han_giao: string | null;
}

/** Nhà gia công: danh sách riêng (mg 0484), thêm bỏ ngay ở ô Nhà gia công của hộp Đặt nhà. */
export interface TgcNhaGiaCong { id: number; ten: string; active: boolean }

export type TgcKieu = "mot_phan" | "tron_goi";
/** Tình trạng một việc: chưa đặt, chờ mang đi, đang ở ngoài, chờ trả tiền, xong. */
export type TgcTinhTrang = "dat" | "di" | "ngoai" | "tra" | "xong";
/** Chip lọc: `song` = mọi việc chưa Xong. */
export type TgcLoc = "song" | TgcTinhTrang;
/** Việc kế tiếp của dòng. `ket_thuc` = hàng đã về hết, tổ trước hết hàng: chỉ còn chốt xong. */
export type TgcNut = "dat" | "di" | "nhan" | "ket_thuc" | "tra";

/** Một dòng của màn Thuê gia công. `phien_ban` gửi lại nguyên khi thao tác. */
export interface TgcViec {
  viec_id: number;
  phien_ban: number;
  don_id: number | null;
  don_dong_id: number | null;
  ma_don: string | null;
  kieu: TgcKieu;
  ten_viec: string;
  /** Số bước liền nhau gộp trong việc; trên 1 thì tách được khi chưa đặt. */
  so_buoc: number;
  lsx_id: number | null;
  bai_ghep_id: number | null;
  bai_ghep_ma: string | null;
  lenh: TgcLenh[];
  so_luong: number | null;
  don_vi: string | null;
  xuong_cap_giay: boolean;
  nha_id: number | null;
  nha_ten: string | null;
  ngay_dat: string | null;
  ngay_hen_ve: string | null;
  qua_hen: boolean;
  don_gia: number | null;
  tien_cong: number;
  dat: number;
  hong: number;
  /** Số hụt chốt lúc việc xong; null = chưa xong. */
  hut: number | null;
  da_mang_di: number;
  con_ngoai: number;
  co_nhan: boolean;
  tinh_trang: TgcTinhTrang;
  nhan: string;
  nut: TgcNut | null;
  /** Đang ở ngoài mà tổ trước vừa giao thêm đợt: mang đi tiếp được. */
  nut_phu: "di" | null;
  /** Chữ thay nút khi chưa làm được gì, vd "Chờ Tổ in". */
  cho: string | null;
  ket_thuc_duoc: boolean;
  phieu_nhan_cho_tra: number[];
  xong_luc: string | null;
}

export interface TgcViecListOut {
  items: TgcViec[];
  total: number;
  page: number;
  size: number;
  facets: Partial<Record<TgcLoc, number>>;
}

export interface TgcLanGhi {
  loai: "dat" | "di" | "nhan" | "xong" | "tra";
  luc: string;
  ma: string | null;
  nguoi_ten: string | null;
  la_cuoi: boolean;
  /** Lần nhận này làm việc tự xong. */
  ket_thuc: boolean;
  nha_ten: string | null;
  /** Mang đi: `ten` trống = bán thành phẩm tổ trước giao sang. */
  hang: { ten: string | null; kho: string | null; so_luong: number; don_vi_ten: string }[];
  dat: number | null;
  hong: number | null;
  hut: number | null;
  noi_ve: TgcNoiVe | null;
  dich_ten: string | null;
  ngay_khach_nhan: string | null;
  so_tien: number | null;
}

export interface TgcViecChiTiet extends TgcViec {
  /** Mới trước. */
  lan_ghi: TgcLanGhi[];
  huy_loai: TgcLanGhi["loai"] | null;
  ly_do_khong_huy: string | null;
}

export interface TgcKetQua { viec_ids: number[]; canh_bao: string[] }

interface ViecChon { viec_id: number; phien_ban: number }

export type TgcTrangThai = "chua_dat" | "da_dat" | "dang_o_ngoai" | "da_ve" | "xong";

/** Trạng thái CHỈ ĐỌC của một việc thuê gia công trên màn lệnh. */
export interface TgcTrangThaiViec {
  viec_id: number;
  version: number;
  kieu: TgcKieu;
  ten_viec: string;
  sl_can: number | null;
  don_vi: string | null;
  xuong_cap_giay: boolean;
  bai_ghep_id: number | null;
  bai_ghep_ma: string | null;
  /** Bước của lệnh (hoặc bước chung bài ghép) thuộc việc này. */
  step_keys: string[];
  don_id: number | null;
  ma_don: string | null;
  nha_cung_cap_ten: string | null;
  ngay_hen_ve: string | null;
  da_giao: number;
  dat: number;
  hong: number;
  con_ngoai: number;
  sl_dat: number | null;
  hao_hut: number | null;
  trang_thai: TgcTrangThai;
  nhan: string;
}

/** Một dòng của phiếu nhận chờ trả tiền: số đạt / hỏng / hụt cạnh tiền tạm tính (Q3: không tự trừ). */
export interface TgcChoTraTienDong {
  ten_viec: string;
  dat: number;
  hong: number;
  /** Hụt khi dòng đơn đã hoàn tất (null = chưa hoàn tất). */
  hut: number | null;
  don_vi: string | null;
  don_gia: number;
  tam_tinh: number;
}

/** Phiếu nhận chưa có phiếu chi còn hiệu lực — hàng "Chờ trả tiền". */
export interface TgcChoTraTien {
  phieu_nhan_id: number;
  ma: string;
  nhan_luc: string;
  don_id: number;
  ma_don: string;
  nha_cung_cap_id: number;
  nha_cung_cap_ten: string;
  nguoi_nhan_ten: string | null;
  lenh: TgcLenh[];
  dong: TgcChoTraTienDong[];
  tam_tinh: number;
}

/** Vật tư kho của một việc: ghi lúc mang đi, kho xuất thực, đã trả, còn ở nhà gia công. */
export interface TgcVatTuNgoai {
  hang_loai: string;
  hang_id: number;
  kho_rong: number;
  kho_dai: number;
  kho: string | null;
  ten: string;
  don_vi: string | null;
  giao: number;
  xuat: number;
  tra: number;
  con_ngoai: number;
}

export type TgcNoiVe = "xuong" | "kho" | "khach";

/** Điền sẵn hộp Nhận về của MỘT việc. */
export interface TgcNhanVeViec {
  viec_id: number;
  phien_ban: number;
  ngay_hen_ve: string | null;
  ten_viec: string;
  kieu: TgcKieu;
  lenh: TgcLenh[];
  sl_dat: number;
  don_vi: string | null;
  /** null với người không có ô Xem Thuê gia công (tổ bước sau nhận hàng). */
  don_gia: number | null;
  da_giao: number;
  don_vi_giao: string | null;
  giao_quy_doi: number;
  da_dat: number;
  da_hong: number;
  /** Một phần: số còn ở nhà gia công (đơn vị nhận), trần của lần nhận. Trọn gói: null, không có trần. */
  con_ngoai: number | null;
  /** Phần chưa về (trọn gói: còn thiếu tới số đặt). */
  con_lai: number;
  /** Nhận hết phần còn lại thì việc tự xong; false = tổ trước còn hàng chưa giao sang. */
  het_la_xong: boolean;
  vat_tu_ngoai: TgcVatTuNgoai[];
  noi_ve_hop_le: TgcNoiVe[];
  buoc_sau: { cong_viec_id: number; ten: string; xac_nhan_duoc: boolean }[];
  chia_theo_lenh: { lsx_id: number; lsx_ma: string; so_con: number; he_so_nhan: number; thu?: number; don_vi: string | null;
    buoc_nhan: string | null }[];
  ly_do_khong_nhan: string | null;
}

export interface TgcNhanVeMoi { nha_ten: string; viec: TgcNhanVeViec[] }

export interface TgcNhanVeViecIn extends ViecChon {
  sl_dat: number;
  sl_hong: number;
  noi_ve: TgcNoiVe | null;
  dich_cong_viec_id?: number | null;
  ngay_khach_nhan?: string | null;
  /** Chưa đủ số thì phải chọn: false = còn về tiếp, true = kết thúc ở đây (phần thiếu tính hụt). */
  khong_ve_nua?: boolean | null;
  tra_ve?: { hang_loai: string; hang_id: number; kho_rong: number; kho_dai: number; so_luong: number }[];
}

/** Điền sẵn hộp Mang đi của MỘT việc. */
export interface TgcMangDiViec {
  viec_id: number;
  phien_ban: number;
  ten_viec: string;
  kieu: TgcKieu;
  lenh: TgcLenh[];
  sl_dat: number;
  don_vi: string | null;
  da_giao: number;
  /** Null với trọn gói (nhà gia công làm cả lệnh, không có bán thành phẩm đưa sang). */
  ban_thanh_pham: {
    don_vi: string | null;
    ban_giao: { ban_giao_id: number; so_luong: number; don_vi: string | null; nguon_ten: string; luc: string | null }[];
    /** Dải đứng đầu lệnh: không có bước trước nên gõ số. */
    go_tay: boolean;
    cho_buoc_truoc: boolean;
  } | null;
  vat_tu: {
    lsx_cong_doan_vat_tu_id: number;
    hang_loai: string;
    hang_id: number;
    ten: string | null;
    ma: string | null;
    don_vi: string | null;
    kho_rong: number;
    kho_dai: number;
    dinh_muc: number;
    da_giao: number;
    goi_y: number;
    lsx_id: number | null;
    /** Tồn khả dụng gộp mọi kho, cùng đơn vị + khổ; null = không được xem số tồn. */
    ton: number | null;
  }[];
  giay: {
    giay_id: number | null;
    giay_ma: string | null;
    giay_ten: string | null;
    don_vi: string | null;
    nguon: string | null;
    de_xuat: { kho_rong: number; kho_dai: number; so_to: number | null; don_vi: string | null } | null;
    /** `ton` null = không được xem số tồn. */
    kho: { kho_rong: number; kho_dai: number; ton: number | null; don_vi: string | null; dung_de_xuat: boolean }[];
    ly_do: string | null;
  } | null;
}

export interface TgcMangDiMoi {
  nha_ten: string;
  /** Được xem số tồn kho — không thì các ô `ton` là null. */
  xem_ton: boolean;
  viec: TgcMangDiViec[];
}

export interface TgcMangDiViecIn extends ViecChon {
  giao_ban_thanh_pham: boolean;
  sl_go: number | null;
  vat_tu: { lsx_cong_doan_vat_tu_id: number; so_luong: number }[];
  giay: { kho_rong: number; kho_dai: number; so_luong: number } | null;
}

export interface TgcDatNhaIn {
  nha_cung_cap_id: number;
  ngay_hen_ve: string | null;
  /** `xuong_cap_giay` chỉ gửi với việc trọn gói; `sl_dat` chỉ khi việc chưa có số cần. */
  viec: (ViecChon & { don_gia: number; xuong_cap_giay?: boolean; sl_dat?: number })[];
}

function json(method: string, body: unknown) {
  return { method, body: JSON.stringify(body) };
}

function qs(p: Record<string, string | number | boolean | number[] | null | undefined>): string {
  const u = new URLSearchParams();
  for (const [k, v] of Object.entries(p)) {
    if (Array.isArray(v)) v.forEach((x) => u.append(k, String(x)));
    else if (v !== undefined && v !== null && v !== "") u.set(k, String(v));
  }
  const s = u.toString();
  return s ? `?${s}` : "";
}

export const tgcApi = {
  /** `caDaBo` kèm cả nhà đã bỏ khỏi danh sách — cho bộ lọc chứng từ cũ. */
  nhaGiaCong(token: string, caDaBo = false): Promise<TgcNhaGiaCong[]> {
    return authed<TgcNhaGiaCong[]>(`/api/thue-gia-cong/nha-gia-cong${qs({ ca_da_bo: caDaBo || undefined })}`, token);
  },
  themNhaGiaCong(token: string, ten: string): Promise<TgcNhaGiaCong> {
    return authed<TgcNhaGiaCong>("/api/thue-gia-cong/nha-gia-cong", token, json("POST", { ten }));
  },
  boNhaGiaCong(token: string, id: number): Promise<void> {
    return authed<void>(`/api/thue-gia-cong/nha-gia-cong/${id}`, token, { method: "DELETE" });
  },
  dsViec(
    token: string,
    p: { tinh_trang?: TgcLoc; q?: string; tu_ngay?: string; den_ngay?: string; page?: number; size?: number } = {},
  ): Promise<TgcViecListOut> {
    return authed<TgcViecListOut>(`/api/thue-gia-cong/viec${qs(p)}`, token);
  },
  viec(token: string, viecId: number): Promise<TgcViecChiTiet> {
    return authed<TgcViecChiTiet>(`/api/thue-gia-cong/viec/${viecId}`, token);
  },
  datNha(token: string, body: TgcDatNhaIn): Promise<TgcKetQua> {
    return authed<TgcKetQua>("/api/thue-gia-cong/viec/dat-nha", token, json("POST", body));
  },
  moiMangDi(token: string, viecIds: number[]): Promise<TgcMangDiMoi> {
    return authed<TgcMangDiMoi>(`/api/thue-gia-cong/viec/mang-di/moi${qs({ viec_id: viecIds })}`, token);
  },
  mangDi(token: string, viec: TgcMangDiViecIn[]): Promise<TgcKetQua> {
    return authed<TgcKetQua>("/api/thue-gia-cong/viec/mang-di", token, json("POST", { viec }));
  },
  moiNhanVe(token: string, viecIds: number[]): Promise<TgcNhanVeMoi> {
    return authed<TgcNhanVeMoi>(`/api/thue-gia-cong/viec/nhan-ve/moi${qs({ viec_id: viecIds })}`, token);
  },
  nhanVe(token: string, viec: TgcNhanVeViecIn[]): Promise<TgcKetQua> {
    return authed<TgcKetQua>("/api/thue-gia-cong/viec/nhan-ve", token, json("POST", { viec }));
  },
  suaViec(token: string, viecId: number, body: { phien_ban: number; don_gia: number; ngay_hen_ve: string | null }): Promise<TgcKetQua> {
    return authed<TgcKetQua>(`/api/thue-gia-cong/viec/${viecId}/sua`, token, json("POST", body));
  },
  huyLanCuoi(token: string, viecId: number, body: { phien_ban: number; ly_do: string }): Promise<TgcKetQua> {
    return authed<TgcKetQua>(`/api/thue-gia-cong/viec/${viecId}/huy-lan-cuoi`, token, json("POST", body));
  },
  tachTheoBuoc(token: string, viecId: number, version: number): Promise<number[]> {
    return authed<number[]>(`/api/thue-gia-cong/viec/${viecId}/tach-theo-buoc`, token, json("POST", { version }));
  },
  cuaLenh(token: string, lsxId: number): Promise<TgcTrangThaiViec[]> {
    return authed<TgcTrangThaiViec[]>(`/api/thue-gia-cong/lenh/${lsxId}`, token);
  },
  cuaBaiGhep(token: string, baiGhepId: number): Promise<TgcTrangThaiViec[]> {
    return authed<TgcTrangThaiViec[]>(`/api/thue-gia-cong/bai-ghep/${baiGhepId}`, token);
  },
  choTraTien(token: string, p: { q?: string; nha_cung_cap_id?: number } = {}): Promise<TgcChoTraTien[]> {
    return authed<TgcChoTraTien[]>(`/api/thue-gia-cong/cho-tra-tien${qs(p)}`, token);
  },
  demChoTraTien(token: string): Promise<{ so: number }> {
    return authed<{ so: number }>("/api/thue-gia-cong/cho-tra-tien/dem", token);
  },
  goiYDonGia(token: string, nhaId: number, tenViec: string): Promise<{ don_gia: number | null }> {
    return authed<{ don_gia: number | null }>(
      `/api/thue-gia-cong/goi-y-don-gia${qs({ nha_cung_cap_id: nhaId, ten_viec: tenViec })}`, token);
  },
  datTronGoi(token: string, lsxId: number, body: { sl_can?: number; xuong_cap_giay?: boolean } = {}): Promise<TgcTrangThaiViec> {
    return authed<TgcTrangThaiViec>(`/api/thue-gia-cong/lenh/${lsxId}/tron-goi`, token, json("POST", body));
  },
  huyTronGoi(token: string, viecId: number, body: { version: number; ly_do: string }): Promise<void> {
    return authed<void>(`/api/thue-gia-cong/viec/${viecId}/huy-tron-goi`, token, json("POST", body));
  },
};
