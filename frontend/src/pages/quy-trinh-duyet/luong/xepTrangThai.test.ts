import { describe, expect, it } from "vitest";

import type { TrangThaiLoai } from "../../../api/duyet";
import { CAO, RONG, xepTrangThai } from "./xepTrangThai";

/** Các đoạn đường đi vào ruột một khối (chạm mép ở đầu, cuối đường thì không tính). */
function xuyen(d: TrangThaiLoai): string[] {
  const so = xepTrangThai(d);
  const ra: string[] = [];
  for (const c of so.ve) {
    for (let i = 1; i < c.diem.length; i += 1) {
      const a = c.diem[i - 1]!;
      const b = c.diem[i]!;
      for (const [k, o] of so.cho) {
        const trong = Math.max(a.x, b.x) > o.x - RONG / 2 && Math.min(a.x, b.x) < o.x + RONG / 2
          && Math.max(a.y, b.y) > o.y && Math.min(a.y, b.y) < o.y + CAO;
        if (trong) ra.push(`${c.tu}>${c.den} qua ${k}`);
      }
    }
  }
  return ra;
}

const loai = (khoa: string, di: [number, number][]): TrangThaiLoai => ({
  states: [...khoa].map((k) => ({ key: k, label: k, tone: "xam" })),
  moves: di.map(([a, b]) => ({ from: khoa[a]!, to: khoa[b]!, label: "đi" })),
});

describe("sơ đồ trạng thái", () => {
  it("đơn mua hàng: đường từ chối không chui qua khối khác", () => {
    // nháp, chờ duyệt, bị trả lại, đã duyệt, đã hủy, đã đặt, đã nhận
    expect(xuyen(loai("abcdefg", [[0, 1], [0, 3], [1, 3], [1, 2], [1, 0], [2, 1], [1, 4], [3, 5], [5, 6], [3, 4]]))).toEqual([]);
  });

  it("mọi cặp trạng thái đều nối nhau vẫn không xuyên khối", () => {
    const moi: [number, number][] = [];
    for (let a = 0; a < 6; a += 1) for (let b = 0; b < 6; b += 1) if (a !== b) moi.push([a, b]);
    expect(xuyen(loai("abcdef", moi))).toEqual([]);
  });

  it("hàng rộng ba khối, có đường nhảy cóc và quay lại", () => {
    expect(xuyen(loai("abcdefg", [[0, 1], [0, 2], [0, 3], [1, 4], [2, 5], [4, 6], [0, 6], [6, 0], [3, 1], [5, 2]]))).toEqual([]);
  });
});
