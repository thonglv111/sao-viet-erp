// Bảng vật tư của cả bài: một món một dòng, mỗi cột là một nơi dùng (phần làm chung, rồi từng lệnh).
// Lượng lấy nguyên từ bảng cân đối của máy chủ, ở đây chỉ xếp vào đúng ô.
import type { BaiGhep2VatTuHieuLuc, BaiGhepSoDo, LsxDetail } from "../../../api/client";

export type NhomMon = "giay" | "vat_tu" | "khuon";
/** Cột phần làm chung; các cột còn lại mang `lsx_id`. */
export const COT_CHUNG = 0;

export interface OMon { so: number | null; buoc: string[] }
export interface MonBai {
  khoa: string;
  nhom: NhomMon;
  ma: string;
  ten: string;
  rong: number;
  dai: number;
  donVi: string | null;
  tong: number | null;
  o: Record<number, OMon>;
}

const HANG: Record<NhomMon, number> = { giay: 0, vat_tu: 1, khuon: 2 };

export function monCuaBai(
  vt: BaiGhep2VatTuHieuLuc, sd: BaiGhepSoDo, lenhs: LsxDetail[], buocRieng: (l: LsxDetail) => LsxDetail["cong_doans"],
): MonBai[] {
  const hang: MonBai[] = vt.items.map((i) => {
    const o: Record<number, OMon> = {};
    for (const x of i.dong) {
      const cot = x.pham_vi === "bai_ghep" ? COT_CHUNG : x.lsx_id ?? COT_CHUNG;
      const co = (o[cot] ??= { so: 0, buoc: [] });
      co.so = (co.so ?? 0) + (Number(x.nhu_cau) || 0);
      if (x.ten_viec && !co.buoc.includes(x.ten_viec)) co.buoc.push(x.ten_viec);
    }
    const rong = i.kho_rong ?? 0;
    const dai = i.kho_dai ?? 0;
    return {
      khoa: `${i.hang_loai}:${i.hang_id}:${rong}:${dai}`,
      nhom: i.hang_loai === "giay" ? "giay" : "vat_tu",
      ma: i.hang_ma ?? "",
      ten: i.hang_ten || "Vật tư",
      rong,
      dai,
      donVi: i.don_vi_goc,
      tong: Number(i.tong_can) || 0,
      o,
    };
  });

  // Khuôn mượn rồi trả nên không có lượng, chỉ nói dùng ở bước nào.
  const khuon = new Map<number, MonBai>();
  const themKhuon = (k: { id: number; ma?: string | null; ten?: string | null }, cot: number, buoc: string) => {
    let m = khuon.get(k.id);
    if (!m) {
      m = {
        khoa: `khuon:${k.id}`, nhom: "khuon", ma: k.ma ?? "", ten: k.ten || "Khuôn",
        rong: 0, dai: 0, donVi: null, tong: null, o: {},
      };
      khuon.set(k.id, m);
    }
    const co = (m.o[cot] ??= { so: null, buoc: [] });
    if (!co.buoc.includes(buoc)) co.buoc.push(buoc);
  };
  for (const g of sd.gop) for (const k of g.khuons ?? []) themKhuon(k, COT_CHUNG, g.ten);
  for (const l of lenhs) for (const c of buocRieng(l)) for (const k of c.khuons ?? []) themKhuon(k, l.id, c.ten);

  return [...hang, ...khuon.values()].sort((a, b) => HANG[a.nhom] - HANG[b.nhom] || a.ten.localeCompare(b.ten, "vi"));
}
