// Màn Lệnh sản xuất gộp bài ghép (spec 2026-12-23-ghep-bai-trong-lenh-san-xuat-design).
// Máy chủ: `routers/lsx.py` (danh sách trộn, giao) và `routers/lsx_bai_ghep.py` (bài). Không trả tiền.
import {
  authed, type BaiGhep2Activity, type BaiGhep2Detail, type BaiGhep2VatTuHieuLuc, type BaiGhepSoDo,
  type GiaoDonOut, type KhuonChonDuoc, type LuaChonLoc, type LsxDinhKem, type LsxTrangThai, type NguoiLamLenh, type ThamSoLoc, type VatLieuDauVao,
} from "./client";

export type TabLenh = "cho" | "lenh";

/** Một dòng của lưới: lệnh lẻ, hoặc bài kèm `con`. Ở dòng bài, ô các lệnh con khác nhau thì null và tên ô
 *  nằm trong `nhieu`. */
export interface DonViLsx {
  loai: "lenh" | "bai";
  id: number;
  ma: string;
  ten: string | null;
  order_id: number | null;
  order_no: string | null;
  customer_name: string | null;
  so_luong_dat: number | null;
  don_vi_tinh: string | null;
  han_giao_khach: string | null;
  is_rush: boolean;
  giay_ten: string | null;
  dinh_luong: number | null;
  kho_giay_dai: number | null;
  kho_giay_rong: number | null;
  so_mau_a: number | null;
  so_mau_b: number | null;
  quy_cach_in: string | null;
  kho_in_dai: number | null;
  kho_in_rong: number | null;
  nguoi_phu_trach_id: number | null;
  nguoi_phu_trach_ten: string | null;
  trang_thai: LsxTrangThai | null;
  created_at: string;
  chua_mo: boolean;
  ton_san: number | null;
  ton_dvt: string | null;
  nhieu: string[];
  con: DonViLsx[];
}

export interface DanhSachLsx {
  dong: DonViLsx[];
  /** Số dòng khớp bộ lọc, một bài tính một. */
  tong: number;
  dem: Record<string, number>;
}

/** Dòng đơn đã xuống sản xuất mà chưa có lệnh. */
export interface DongChuaCoLenh {
  order_id: number;
  order_line_id: number;
  order_no: string;
  customer_name: string | null;
  ten: string;
  so_luong_dat: number;
  don_vi_tinh: string;
  han_giao_khach: string | null;
  is_rush: boolean;
  ton_san: number | null;
  ton_dvt: string | null;
  created_at: string | null;
}

export interface BaiThieu {
  ma: string;
  chu: string;
  lsx_id: number | null;
  step_key: string | null;
}

export interface BuocDoan {
  cong_doan_id: number;
  ten: string;
  /** step_key của bước này ở từng lệnh con. */
  buoc: string[];
  /** Bước đổi từ tờ sang con (bế). */
  ra_con: boolean;
}

export interface BaiTrongLenh extends Omit<BaiGhep2Detail, "thieu"> {
  thieu: BaiThieu[];
  updated_at: string;
  giu_cho_bat: boolean;
  /** Người đã chọn tay khổ giấy lấy ở kho. */
  giay_kho_tay: boolean;
  /** Khối Vật liệu đầu vào của bài (chỉ có giấy). */
  vat_lieu: VatLieuDauVao | null;
  /** null = máy tự làm chung tới hết bước đầu tiên ra con. */
  tach_sau_cong_doan_id: number | null;
  /** Công đoạn mà luật tự động làm chung tới. */
  tach_tu_dong: number | null;
  /** Nguồn cột "Làm chung": In rồi các bước sau In còn khớp ở mọi lệnh. */
  doan_chung: BuocDoan[];
  loi_in: string | null;
  thieu_chu: string[];
}

function duoi(loc: ThamSoLoc): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(loc)) {
    if (v == null || v === "") continue;
    qs.set(k, String(v));
  }
  const s = qs.toString();
  return s ? `?${s}` : "";
}
const gui = (body: unknown, method = "POST") => ({ method, body: JSON.stringify(body) });

export const lsxGhepApi = {
  dinhKem: (t: string, id: number) => authed<{ items: LsxDinhKem[] }>(`/api/lsx/bai-ghep/${id}/dinh-kem`, t),
  taiDinhKem: (t: string, id: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return authed<LsxDinhKem>(`/api/lsx/bai-ghep/${id}/dinh-kem`, t, { method: "POST", body: form });
  },
  xoaDinhKem: (t: string, id: number, tepId: number) =>
    authed<void>(`/api/lsx/bai-ghep/${id}/dinh-kem/${tepId}`, t, { method: "DELETE" }),
  danhSach: (t: string, tab: TabLenh, loc: ThamSoLoc) =>
    authed<DanhSachLsx>(`/api/lsx/danh-sach${duoi({ ...loc, tab })}`, t),
  oLoc: (t: string, o: "khach" | "phu-trach" | "don", tab: TabLenh) =>
    authed<LuaChonLoc[]>(`/api/lsx/danh-sach/${o}-loc?tab=${tab}`, t),
  chuaCoLenh: (t: string, loc: ThamSoLoc) =>
    authed<{ dong: DongChuaCoLenh[]; tong: number }>(`/api/lsx/chua-co-lenh${duoi(loc)}`, t),
  chuaCoLenhKhach: (t: string) => authed<LuaChonLoc[]>("/api/lsx/chua-co-lenh/khach-loc", t),
  taoLenh: (t: string, orderLineIds: number[]) =>
    authed<{ da_tao: string[]; hong: { order_line_id: number; ly_do: string }[] }>(
      "/api/lsx/tao-tu-dong-don", t, gui({ order_line_ids: orderLineIds })),
  nguoiNhan: (t: string) => authed<NguoiLamLenh[]>("/api/lsx/nguoi-nhan", t),
  giao: (t: string, body: { lsx_ids: number[]; bai_ghep_ids: number[]; nguoi_nhan_id: number }) =>
    authed<GiaoDonOut>("/api/lsx/giao", t, gui(body)),
  cham: (t: string) => authed<{ cho: boolean; lenh: boolean }>("/api/lsx/cham", t),
  daMo: (t: string, lsxId: number) => authed<void>(`/api/lsx/${lsxId}/da-mo`, t, { method: "POST" }),

  ghep: (t: string, body: { lsx_ids: number[]; bai_ghep_id: number | null; nguoi_phu_trach_id: number | null }) =>
    authed<BaiTrongLenh>("/api/lsx/bai-ghep/ghep", t, gui(body)),
  rut: (t: string, baiId: number, lsxId: number) =>
    authed<{ da_tan: boolean; ma_bai: string }>(`/api/lsx/bai-ghep/${baiId}/lenh/${lsxId}`, t, { method: "DELETE" }),
  bai: (t: string, id: number) => authed<BaiTrongLenh>(`/api/lsx/bai-ghep/${id}`, t),
  /** Số của bài theo các ô đang gõ, máy chủ tính rồi bỏ, không ghi gì. */
  tinhThu: (t: string, id: number, body: Record<string, unknown>) =>
    authed<{ bai: BaiTrongLenh; so_do: BaiGhepSoDo }>(`/api/lsx/bai-ghep/${id}/tinh-thu`, t, gui(body)),
  soDo: (t: string, id: number) => authed<BaiGhepSoDo>(`/api/lsx/bai-ghep/${id}/so-do`, t),
  vatTu: (t: string, id: number) => authed<BaiGhep2VatTuHieuLuc>(`/api/lsx/bai-ghep/${id}/vat-tu-hieu-luc`, t),
  nhatKy: (t: string, id: number) => authed<{ items: BaiGhep2Activity[] }>(`/api/lsx/bai-ghep/${id}/activity`, t),
  khuon: (t: string, id: number, loai: string[], dangChon: number[]) =>
    authed<KhuonChonDuoc[]>(`/api/lsx/bai-ghep/${id}/khuon-chon-duoc${duoi({
      loai: loai.join(",") || undefined, dang_chon: dangChon.join(",") || undefined,
    })}`, t),
  luuBai: (t: string, id: number, body: Record<string, unknown>) =>
    authed<BaiTrongLenh>(`/api/lsx/bai-ghep/${id}`, t, gui(body, "PUT")),
  suaBuoc: (t: string, id: number, stepKey: string, body: Record<string, unknown>) =>
    authed<BaiTrongLenh>(`/api/lsx/bai-ghep/${id}/buoc/${encodeURIComponent(stepKey)}`, t, gui(body, "PUT")),
  trangThai: (t: string, id: number, trangThai: "nhap" | "san_sang") =>
    authed<BaiTrongLenh>(`/api/lsx/bai-ghep/${id}/trang-thai`, t, gui({ trang_thai: trangThai })),
};
