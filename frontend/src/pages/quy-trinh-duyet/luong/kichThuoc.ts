// Kích thước các phần của sơ đồ (px), theo qt-mold: thẻ bước rộng 264. Thẻ cao theo số dòng chữ để
// không chữ nào bị cắt.
export const CO = { rong: 264, buoc: 76, re: 54, ho: 30, hoRe: 64, nhan: 24 } as const;

const CHU_TEN = CO.rong - 24 - 24;
const CHU_DONG = CO.rong - 24;

let but: CanvasRenderingContext2D | null | undefined;
let phong = "";
const nho = new Map<string, number>();

function do_(chu: string, font: string): number {
  const khoa = `${font}|${chu}`;
  const san = nho.get(khoa);
  if (san !== undefined) return san;
  if (but === undefined) {
    but = typeof document === "undefined" ? null : document.createElement("canvas").getContext("2d");
    phong = typeof document === "undefined" ? "sans-serif" : getComputedStyle(document.body).fontFamily || "sans-serif";
    // Số đo lấy trước khi phông của trang về là đo sai phông.
    if (typeof document !== "undefined") void document.fonts?.ready.then(() => nho.clear());
  }
  if (!but) return chu.length * 7.4;
  but.font = `${font} ${phong}`;
  const w = but.measureText(chu).width;
  nho.set(khoa, w);
  return w;
}

function soDong(chu: string, font: string, rong: number): number {
  if (!chu) return 0;
  let dong = 1;
  let dang = "";
  for (const tu of chu.split(/\s+/u)) {
    const thu = dang ? `${dang} ${tu}` : tu;
    if (dang && do_(thu, font) > rong) {
      dong += 1;
      dang = tu;
    } else dang = thu;
  }
  return dong;
}

export function caoBuoc(c: { title: string; who: string; reject: string; nhac?: string }): number {
  const a = Math.max(1, soDong(c.title, "400 14px", CHU_TEN));
  const b = Math.max(1, soDong(c.who, "400 12px", CHU_DONG));
  const d = soDong(c.reject, "400 12px", CHU_DONG);
  const e = soDong(c.nhac ?? "", "400 12px", CHU_DONG);
  return Math.max(CO.buoc, 18 + a * 20 + b * 16 + d * 16 + e * 16 + 4);
}

export function caoRe(c: { title: string; sub: string }): number {
  const a = Math.max(1, soDong(c.title, "400 14px", CHU_TEN));
  const b = Math.max(1, soDong(c.sub, "400 12px", CHU_DONG));
  return Math.max(CO.re, 18 + a * 20 + b * 16 + 2);
}
