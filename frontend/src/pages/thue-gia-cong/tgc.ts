/** Hàm THUẦN của Thuê gia công (spec docs/superpowers/specs/2026-12-24-thue-gia-cong-gon-design.md).
 *  Không gọi API, không React — vitest soi thẳng. */
import type { LsxListGiaCong, LsxLoaiBuoc } from "../../api/client";
import type { MauTT } from "../../components/LuoiDs";
import type { TgcNoiVe, TgcNut, TgcTinhTrang, TgcTrangThai, TgcViec } from "../../api/thueGiaCong";

/** Tối thiểu một bước cần có để suy dải — `EditRow` của bảng routing khớp kiểu này. */
export interface BuocDai {
  /** `step_key` — khớp `LsxCongDoanPhuThuoc.buoc_truoc_id`/`buoc_sau_id` ở server. */
  key: string;
  ten: string;
  loai_buoc: LsxLoaiBuoc;
  /** Tiền nhiệm TRỰC TIẾP của bước này (cạnh DAG `truoc → bước này`). */
  phu_thuoc_step_keys: string[];
}

export interface ViTriDai {
  /** Tên bước liền trước CÙNG việc (null = bước này mở đầu việc). */
  truoc: string | null;
  /** Tên bước liền sau CÙNG việc (null = bước này là cuối việc). */
  sau: string | null;
  laCuoi: boolean;
}

/** Lệnh có khai ÍT NHẤT một cạnh phụ thuộc không — routing tuyến tính cũ (chưa từng khai cạnh
 *  nào) thì "liền nhau" lùi về so THỨ TỰ MẢNG, đúng luật server (`quet_dai_thue_ngoai`). */
function coCanhNao(rows: BuocDai[]): boolean {
  return rows.some((r) => r.phu_thuoc_step_keys.length > 0);
}

function cungViec(rows: BuocDai[], a: BuocDai | undefined, c: BuocDai | undefined): boolean {
  if (!a || !c) return false;
  if (a.loai_buoc !== "thue_ngoai" || c.loai_buoc !== "thue_ngoai") return false;
  // "Liền nhau" theo CẠNH DAG; routing không khai cạnh nào thì so thứ tự mảng.
  return !coCanhNao(rows) || c.phu_thuoc_step_keys.includes(a.key);
}

/** Vị trí của bước `i` trong DẢI thuê gia công — cùng luật máy chủ lúc phát hành
 *  (`services/thue_gia_cong/viec.py::quet_dai_thue_ngoai`): các bước Thuê ngoài LIỀN NHAU theo
 *  cạnh DAG ⇒ MỘT việc. Lệnh không chọn nhà gia công nên không còn điều kiện cùng nhà. */
export function viTriTrongDai(rows: BuocDai[], i: number): ViTriDai | null {
  const r = rows[i];
  if (!r || r.loai_buoc !== "thue_ngoai") return null;
  const truoc = cungViec(rows, rows[i - 1], r) ? rows[i - 1].ten : null;
  const sau = cungViec(rows, r, rows[i + 1]) ? rows[i + 1].ten : null;
  return { truoc, sau, laCuoi: sau == null };
}

export const NHAN_TINH_TRANG: Record<TgcTinhTrang, string> = {
  dat: "Chưa đặt",
  di: "Chờ mang đi",
  ngoai: "Đang ở ngoài",
  tra: "Chờ trả tiền",
  xong: "Xong",
};

export const MAU_TINH_TRANG: Record<TgcTinhTrang, MauTT> = {
  dat: "vang",
  di: "xanh",
  ngoai: "tim",
  tra: "cam",
  xong: "la",
};

/** Chữ trên nút của việc kế tiếp. */
export const NHAN_NUT: Record<TgcNut, string> = {
  dat: "Đặt nhà",
  di: "Mang đi",
  nhan: "Nhận về",
  ket_thuc: "Chốt xong",
  tra: "Lập phiếu chi",
};

export const NHAN_NOI_VE: Record<TgcNoiVe, string> = {
  xuong: "Về xưởng", kho: "Kho thành phẩm", khach: "Giao thẳng cho khách",
};

/** Quyền từng thao tác của người đang xem. */
export type QuyenTgc = Record<TgcNut | "sua" | "huy", boolean>;

/** Nút của dòng với người đang xem: nút bấm được, chữ chờ, hoặc trống. */
export function nutCuaDong(v: TgcViec, q: QuyenTgc): { nut: TgcNut } | { cho: string } | null {
  if (v.nut == null) return v.cho ? { cho: v.cho } : null;
  if (q[v.nut]) return { nut: v.nut };
  return v.nut === "tra" ? { cho: "Chờ kế toán" } : null;
}

/** Tick nhiều dòng làm một lượt: thao tác chung, hoặc lý do chưa làm được. */
export function thaoTacChung(ds: TgcViec[], q: QuyenTgc): { nut: TgcNut } | { loi: string } {
  if (new Set(ds.map((v) => v.tinh_trang)).size > 1) return { loi: "Chọn các việc cùng tình trạng để làm một lượt" };
  if (ds[0].tinh_trang !== "dat" && new Set(ds.map((v) => v.nha_id)).size > 1) {
    return { loi: "Chọn các việc cùng một nhà gia công" };
  }
  if (ds.some((v) => v.nut == null)) return { loi: "Có việc tổ trước chưa giao hàng sang" };
  if (new Set(ds.map((v) => v.nut)).size > 1) return { loi: "Có việc đã về hết hàng, chốt xong riêng việc đó" };
  const nut = ds[0].nut!;
  if (nut === "ket_thuc" && ds.length > 1) return { loi: "Chốt xong từng việc một" };
  if (!q[nut]) return { loi: nut === "tra" ? "Việc trả tiền do kế toán làm" : "Bạn chưa có quyền làm việc này" };
  return { nut };
}

/** Mốc so của "Đã về": trọn gói so số đặt, một phần so số đã mang đi. */
export const mocDaVe = (v: TgcViec) => (v.kieu === "tron_goi" ? v.so_luong ?? 0 : v.da_mang_di);

/** Phần còn thiếu sau lần nhận đang gõ và câu phải hỏi. `con` = phần chưa về trước lần này. */
export function hoiSauKhiNhan(con: number, lanNay: number, hetLaXong: boolean): { thieu: number; hoi: "thieu" | "to_truoc" | null } {
  const thieu = Math.round((con - lanNay) * 1000) / 1000;
  if (thieu > 0) return { thieu, hoi: "thieu" };
  return { thieu: 0, hoi: hetLaXong ? null : "to_truoc" };
}

/** Nhãn NGẮN cho chip dòng bảng lệnh. */
export const NHAN_NGAN_LENH: Record<LsxListGiaCong["trang_thai"], string> = {
  chua_dat: "chưa đặt",
  da_dat: "đã đặt",
  da_xong: "xong",
};

/** Màu chip theo trạng thái việc trên lệnh (bộ `--tt-*` qua `ChipTT`). */
export const MAU_TRANG_THAI_VIEC: Record<TgcTrangThai, MauTT> = {
  chua_dat: "vang",
  da_dat: "xanh",
  dang_o_ngoai: "tim",
  da_ve: "cam",
  xong: "la",
};

export const so = (n: number | null | undefined) =>
  n == null ? "—" : n.toLocaleString("vi-VN", { maximumFractionDigits: 3 });

export const tien = (n: number | null | undefined) =>
  n == null ? "—" : `${Math.round(n).toLocaleString("vi-VN")}đ`;

/** Tạm tính của một dòng = số × đơn giá, làm tròn đồng. */
export function tamTinh(sl: number | null | undefined, donGia: number | null | undefined): number {
  return Math.round((Number(sl) || 0) * (Number(donGia) || 0));
}

/** dd/mm từ chuỗi ngày ISO (yyyy-mm-dd hoặc có giờ). Trống ⇒ "". */
export function ngayNgan(iso: string | null | undefined): string {
  if (!iso) return "";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return y && m && d ? `${d}/${m}` : "";
}

/** Số gõ trong ô định dạng (chấm nghìn, phẩy thập phân) ⇒ số; trống ⇒ null. */
export function docSoVi(s: string): number | null {
  const t = s.replace(/\./g, "").replace(",", ".").trim();
  if (!t) return null;
  const n = Number(t);
  return Number.isFinite(n) ? n : null;
}

/** Hiện lại số đang gõ có chấm nghìn, giữ phần thập phân người đang gõ dở ("1.234,5"). */
export function vietSoGo(s: string): string {
  const sach = s.replace(/[^\d,]/g, "");
  const [nguyen, ...le] = sach.split(",");
  const n = nguyen.replace(/^0+(?=\d)/, "");
  const co = n ? Number(n).toLocaleString("vi-VN") : "";
  return le.length ? `${co || "0"},${le.join("").slice(0, 3)}` : co;
}

/** Số sẵn có ⇒ chữ trong ô gõ ("1.234,5"); trống hoặc 0 ⇒ ô trống. */
export const oSo = (n: number | null | undefined) =>
  n == null || n <= 0 ? "" : vietSoGo(String(Math.round(n * 1000) / 1000).replace(".", ","));
