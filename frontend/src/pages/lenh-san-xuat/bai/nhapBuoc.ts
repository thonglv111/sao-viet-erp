// Bản đang sửa của một bước làm chung.
import type { BaiGhepSoDoBuocChung } from "../../../api/client";

export interface NhapBuoc {
  department_id: number | null;
  so_gio: string;
  ghi_chu: string;
  vat_tus: { vat_tu_id: number; ma: string; ten: string; don_vi: string; so_luong: string; nguon: string }[];
  khuon_be_ids: number[];
}

export function nhapTuBuoc(g: BaiGhepSoDoBuocChung): NhapBuoc {
  return {
    department_id: g.department_id,
    so_gio: g.so_gio_ke_hoach ? String(g.so_gio_ke_hoach).replace(".", ",") : "",
    ghi_chu: g.ghi_chu ?? "",
    vat_tus: g.vat_tus.map((v) => ({
      vat_tu_id: v.vat_tu_id, ma: v.ma, ten: v.ten, don_vi: v.don_vi, so_luong: String(v.so_luong), nguon: v.nguon_so_luong,
    })),
    khuon_be_ids: g.khuon_ids ?? [],
  };
}

/** Chỉ gửi trường đã đổi. null = chưa đổi gì. */
export function bodyBuoc(g: BaiGhepSoDoBuocChung, n: NhapBuoc | undefined): Record<string, unknown> | null {
  if (!n) return null;
  const goc = nhapTuBuoc(g);
  const body: Record<string, unknown> = {};
  if (n.department_id !== goc.department_id) body.department_id = n.department_id;
  if (n.so_gio !== goc.so_gio) body.so_gio_ke_hoach = Number(n.so_gio.replace(",", ".")) || 0;
  if (n.ghi_chu !== goc.ghi_chu) body.ghi_chu = n.ghi_chu || null;
  if (JSON.stringify(n.vat_tus) !== JSON.stringify(goc.vat_tus)) {
    body.vat_tus = n.vat_tus.map((v) => ({
      vat_tu_id: v.vat_tu_id, so_luong: Number(v.so_luong) || 0, nguon_so_luong: v.nguon,
    }));
  }
  if (JSON.stringify(n.khuon_be_ids) !== JSON.stringify(goc.khuon_be_ids)) body.khuon_be_ids = n.khuon_be_ids;
  return Object.keys(body).length ? body : null;
}
