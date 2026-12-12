/** Bốn loại khuôn — khớp `models/khuon_be.LOAI_KHUON` / `NHAN_LOAI_KHUON` ở backend. */
export const LOAI_KHUON_CHON: Record<string, string> = {
  khuon_be: "Khuôn bế đứt",
  khuon_be_noi: "Khuôn bế nổi",
  khuon_ep: "Khuôn ép kim",
  fim: "FIM",
};
/** Loại đã gỡ: dữ liệu cũ còn mang mã này vẫn hiện đúng chữ, không gán mới được. */
export const LOAI_KHUON_CU: Record<string, string> = { khung_lua: "Khung lụa" };
export const NHAN_LOAI_KHUON: Record<string, string> = { ...LOAI_KHUON_CHON, ...LOAI_KHUON_CU };

export const nhanLoaiKhuon = (ma: string | null | undefined): string =>
  ma ? (NHAN_LOAI_KHUON[ma] ?? ma) : "";

export const MA_LOAI_KHUON = Object.keys(LOAI_KHUON_CHON);

/** Chữ thường đứng giữa câu: một loại thì gọi tên ("khuôn ép kim"), nhiều loại thì "khuôn". */
export function chuLoaiKhuon(loais: readonly string[] | null | undefined): string {
  const ds = loais ?? [];
  if (ds.length !== 1) return "khuôn";
  const nhan = nhanLoaiKhuon(ds[0]);
  return ds[0] === "fim" ? nhan : nhan.charAt(0).toLowerCase() + nhan.slice(1);
}

const soCm = (v: number | string) => Number(v).toLocaleString("vi-VN", { maximumFractionDigits: 2 });

/** "5,1 × 9,3 cm". Thiếu một cạnh thì rỗng. */
export function chuKichThuoc(
  dai: number | string | null | undefined,
  rong: number | string | null | undefined,
): string {
  if (!Number(dai) || !Number(rong)) return "";
  return `${soCm(dai!)} × ${soCm(rong!)} cm`;
}
