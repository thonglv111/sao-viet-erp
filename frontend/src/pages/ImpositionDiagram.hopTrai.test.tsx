// Hộp xếp đối đầu: hình (thân, nắp, tai) của con này không được cắt phần trong hình của con kia.
import { render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { BinhBaiOut } from "../api/client";

let tra: BinhBaiOut;
vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test" }) }));
vi.mock("../api/client", async (goc) => ({
  ...((await goc()) as object),
  api: { tinhGia: { binhBai: () => Promise.resolve(tra) } },
}));

import { ImpositionDiagram } from "./ImpositionDiagram";

type Box = [number, number, number, number];

/** Biến đổi (a b c d e f) của chuỗi transform gồm translate/rotate, nhân từ trái sang phải. */
function matran(t: string): number[] {
  let m = [1, 0, 0, 1, 0, 0];
  const nhan = (n: number[]) => {
    m = [
      m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1],
      m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3],
      m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5],
    ];
  };
  for (const [, ten, tham] of t.matchAll(/(translate|rotate)\(([^)]*)\)/g)) {
    const v = tham.trim().split(/[\s,]+/).map(Number);
    if (ten === "translate") nhan([1, 0, 0, 1, v[0], v[1] ?? 0]);
    else {
      const r = (v[0] * Math.PI) / 180;
      nhan([Math.cos(r), Math.sin(r), -Math.sin(r), Math.cos(r), 0, 0]);
    }
  }
  return m;
}

/** bbox mỗi hình `tg-imp__net` của từng con, trong hệ toạ độ tờ. */
function hinhTheoCon(root: HTMLElement): Box[][] {
  return [...root.querySelectorAll<SVGGElement>("g.tg-imp__hop")].map((g) => {
    const m = matran(g.getAttribute("transform") ?? "");
    return [...g.querySelectorAll<SVGElement>(".tg-imp__net")].map((el): Box => {
      let diem: [number, number][];
      if (el.tagName === "rect") {
        const x = +el.getAttribute("x")!, y = +el.getAttribute("y")!;
        const w = +el.getAttribute("width")!, h = +el.getAttribute("height")!;
        diem = [[x, y], [x + w, y + h]];
      } else {
        const so = (el.getAttribute("d") ?? "").match(/-?\d+(\.\d+)?/g)!.map(Number);
        diem = [];
        for (let i = 0; i + 1 < so.length; i += 2) diem.push([so[i], so[i + 1]]);
      }
      const xs = diem.map(([u, v]) => m[0] * u + m[2] * v + m[4]);
      const ys = diem.map(([u, v]) => m[1] * u + m[3] * v + m[5]);
      return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
    });
  });
}

const SAI_SO = 0.5; // mm
const cat = (a: Box, b: Box) =>
  Math.min(a[2], b[2]) - Math.max(a[0], b[0]) > SAI_SO && Math.min(a[3], b[3]) - Math.max(a[1], b[1]) > SAI_SO;

function khongChong(con: Box[][]) {
  const loi: string[] = [];
  for (let i = 0; i < con.length; i++)
    for (let j = i + 1; j < con.length; j++)
      con[i].forEach((a, ai) =>
        con[j].forEach((b, bi) => {
          if (cat(a, b)) loi.push(`con ${i + 1} hình ${ai} cắt con ${j + 1} hình ${bi}`);
        }),
      );
  return loi;
}

const goc: BinhBaiOut = {
  con: 0, cols: 0, rows: 0, rotated: false, usable_dai: 0, usable_rong: 0, chua_dai: 0, chua_rong: 0,
  piece_dai: 0, piece_rong: 0, cao_tp: 240, long_mm: 85.5, long_truc: "rong",
  kho_in_dai: 0, kho_in_rong: 0, dai_tp: 95, rong_tp: 95, hieu_suat: 95,
};

async function ve(khoInDai: number, khoInRong: number, lay: Partial<BinhBaiOut>) {
  tra = { ...goc, kho_in_dai: khoInDai, kho_in_rong: khoInRong, ...lay };
  const { container } = render(
    <ImpositionDiagram khoInDai={khoInDai} khoInRong={khoInRong} daiTP={95} rongTP={95} caoTP={240}
      chuaMm={0} soCon={tra.con} />,
  );
  await waitFor(() => expect(container.querySelectorAll("g.tg-imp__hop").length).toBe(tra.con), { timeout: 3000 });
  return hinhTheoCon(container);
}

describe("sơ đồ hộp trải phẳng xếp đối đầu", () => {
  // tấm = 2×(95+95)+23 = 403 dài, 240 + 1,8×95 = 411 rộng; lồng 0,9×95 = 85,5
  it("95×95×240 trên tờ 415 dài × 750 rộng: 2 con lồng theo trục rộng, không hình nào cắt hình con kia", async () => {
    const con = await ve(415, 750, {
      con: 2, cols: 2, rows: 1, rotated: false, piece_dai: 403, piece_rong: 411, usable_dai: 415, usable_rong: 750,
      long_mm: 85.5, long_truc: "rong",
    });
    // 2×411 − 85,5 = 736,5 ≤ 750
    expect(con.length).toBe(2);
    expect(khongChong(con)).toEqual([]);
    // Con 1 (xuôi): đầu trái sát mép đủ tai, đầu phải lồng chỉ nắp. Con 2 (ngược) đối xứng.
    expect(con.map((c) => c.length)).toEqual([4 + 2, 4 + 2]);
  });

  it("xoay 90° trên tờ 1100 dài × 415 rộng: 3 con lồng theo trục dài, không chồng", async () => {
    const con = await ve(1100, 415, {
      con: 3, cols: 1, rows: 3, rotated: true, piece_dai: 403, piece_rong: 411, usable_dai: 1100, usable_rong: 415,
      long_mm: 85.5, long_truc: "dai",
    });
    expect(con.length).toBe(3);
    expect(khongChong(con)).toEqual([]);
  });

  it("đầu sát mép tờ vẫn đủ tai: con đầu chuỗi giữ tai ở đầu ngoài, con giữa chỉ nắp hai đầu", async () => {
    const con = await ve(1100, 415, {
      con: 3, cols: 1, rows: 3, rotated: true, piece_dai: 403, piece_rong: 411, usable_dai: 1100, usable_rong: 415,
      long_mm: 85.5, long_truc: "dai",
    });
    // Thân + tai dán + 2 nắp = 4; mỗi tai chống bụi thêm 1 hình (tối đa 4).
    const dem = con.map((c) => c.length);
    expect(dem[0]).toBe(4 + 2); // đầu ngoài đủ 2 tai, đầu lồng không tai
    expect(dem[1]).toBe(4); // hai đầu đều lồng
    expect(dem[2]).toBe(4 + 2);
  });
});
