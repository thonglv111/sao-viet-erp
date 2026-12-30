// Xếp chỗ và vẽ đường cho sơ đồ trạng thái. Luật: đường ngang chỉ chạy trong khe giữa hai hàng, đường dọc
// dài chỉ chạy ở làn ngoài hai bên, nên không đường nào đi xuyên qua một khối.
import type { TrangThaiLoai } from "../../../api/duyet";

export const RONG = 168;
export const CAO = 40;
const HANG = 104;
const KHE = HANG - CAO;
const COT = 184;
const LAN = 96;
/** Lề trên đủ cho đường vòng vào hàng đầu. */
const TREN = KHE;

export interface Diem { x: number; y: number }
export interface DuongTT { tu: string; den: string; chu: string; diem: Diem[]; nhan: Diem }

/** Xếp hàng: trạng thái đầu ở trên, mỗi bước đi tới xuống thêm một hàng; bước quay lại đi làn bên trái,
 *  bước nhảy cóc đi làn bên phải. */
export function xepTrangThai(d: TrangThaiLoai) {
  const canh: { tu: string; den: string; chu: string }[] = [];
  const co = new Set(d.states.map((s) => s.key));
  for (const m of d.moves) {
    if (!co.has(m.from) || !co.has(m.to)) continue;
    const cu = canh.find((c) => c.tu === m.from && c.den === m.to);
    if (cu) cu.chu = `${cu.chu} / ${m.label}`;
    else canh.push({ tu: m.from, den: m.to, chu: m.label });
  }
  // Cạnh quay lại là cạnh trỏ về một trạng thái đang nằm trên đường đang đi.
  const lui = new Set<(typeof canh)[number]>();
  const dang = new Set<string>();
  const xong = new Set<string>();
  const di = (k: string) => {
    if (xong.has(k)) return;
    dang.add(k);
    for (const c of canh.filter((x) => x.tu === k)) {
      if (dang.has(c.den)) lui.add(c);
      else di(c.den);
    }
    dang.delete(k);
    xong.add(k);
  };
  d.states.forEach((s) => di(s.key));
  const hang = new Map<string, number>(d.states.map((s) => [s.key, 0]));
  for (let lap = 0; lap < d.states.length; lap += 1) {
    for (const c of canh) {
      if (!lui.has(c)) hang.set(c.den, Math.max(hang.get(c.den) ?? 0, (hang.get(c.tu) ?? 0) + 1));
    }
  }
  const theoHang: string[][] = [];
  for (const s of d.states) (theoHang[hang.get(s.key)!] ??= []).push(s.key);
  const rongNhat = Math.max(...theoHang.map((h) => h?.length ?? 0), 1);
  const nhay = (c: (typeof canh)[number]) => Math.abs(hang.get(c.den)! - hang.get(c.tu)!);
  const ben = (c: (typeof canh)[number]) =>
    lui.has(c) || hang.get(c.den)! <= hang.get(c.tu)! ? "trai" : nhay(c) > 1 ? "phai" : null;
  // Đường ngắn nằm làn trong để bớt cắt nhau.
  const trai = canh.filter((c) => ben(c) === "trai").sort((a, b) => nhay(a) - nhay(b));
  const phai = canh.filter((c) => ben(c) === "phai").sort((a, b) => nhay(a) - nhay(b));
  const leTrai = trai.length * LAN + 24;
  const giua = leTrai + (rongNhat * COT) / 2;
  const cho = new Map<string, Diem>();
  theoHang.forEach((h, i) => h.forEach((k, j) => cho.set(k, { x: giua + (j - (h.length - 1) / 2) * COT, y: TREN + i * HANG })));
  const rong = leTrai + rongNhat * COT + phai.length * LAN + 24;
  const cao = TREN + theoHang.length * HANG;

  // Mỗi đường vòng có chỗ ra, chỗ vào và độ cao riêng trong khe để không đè lên nhau.
  const dem = new Map<string, number>();
  const lay = (khoa: string) => {
    const n = dem.get(khoa) ?? 0;
    dem.set(khoa, n + 1);
    return n;
  };
  const cong = (n: number) => Math.min(36 + n * 16, RONG / 2 - 8);
  const ve: DuongTT[] = canh.map((c) => {
    const a = cho.get(c.tu)!;
    const b = cho.get(c.den)!;
    const phia = ben(c);
    if (!phia) {
      const mid = b.y - KHE / 2;
      return { ...c, diem: [{ x: a.x, y: a.y + CAO }, { x: a.x, y: mid }, { x: b.x, y: mid }, { x: b.x, y: b.y }], nhan: { x: b.x, y: mid } };
    }
    const dau = phia === "trai" ? -1 : 1;
    const i = (phia === "trai" ? trai : phai).indexOf(c);
    const lan = phia === "trai" ? leTrai - i * LAN - LAN / 2 : leTrai + rongNhat * COT + i * LAN + LAN / 2;
    const x1 = a.x + dau * cong(lay(`ra:${c.tu}:${phia}`));
    const x2 = b.x + dau * cong(lay(`vao:${c.den}:${phia}`));
    // Ra từ đáy khối nguồn xuống khe dưới, vào đỉnh khối đích từ khe trên.
    const y1 = a.y + CAO + 8 + (lay(`duoi:${a.y}`) % 4) * 5;
    const y2 = b.y - 8 - (lay(`tren:${b.y}`) % 4) * 5;
    return {
      ...c,
      diem: [{ x: x1, y: a.y + CAO }, { x: x1, y: y1 }, { x: lan, y: y1 }, { x: lan, y: y2 }, { x: x2, y: y2 }, { x: x2, y: b.y }],
      nhan: { x: lan, y: (y1 + y2) / 2 },
    };
  });
  return { cho, ve, rong, cao };
}

export const thanhNet = (diem: readonly Diem[]) => diem.map((p, i) => `${i ? "L" : "M"}${p.x} ${p.y}`).join("");
