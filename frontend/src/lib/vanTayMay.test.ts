import { afterEach, describe, expect, it, vi } from "vitest";
import { vanTayMay, xoaNhoVanTay } from "./vanTayMay";

function datMay(p: { w?: number; h?: number; dpr?: number; subtle?: boolean }) {
  vi.stubGlobal("screen", { width: p.w ?? 390, height: p.h ?? 844, colorDepth: 24 });
  vi.stubGlobal("devicePixelRatio", p.dpr ?? 3);
  vi.stubGlobal("navigator", { hardwareConcurrency: 8, maxTouchPoints: 5 });
  if (p.subtle === false) vi.stubGlobal("crypto", {});
  else vi.stubGlobal("crypto", globalThis.crypto ?? {});
  xoaNhoVanTay();
}

afterEach(() => {
  vi.unstubAllGlobals();
  xoaNhoVanTay();
});

describe("vanTayMay", () => {
  it("hex SHA-256 64 ký tự, cùng đầu vào cùng kết quả", async () => {
    datMay({});
    const a = await vanTayMay();
    xoaNhoVanTay();
    const b = await vanTayMay();
    expect(a).toMatch(/^[0-9a-f]{64}$/);
    expect(b).toBe(a);
  });
  it("xoay màn hình (đổi chỗ rộng/cao) không đổi vân tay", async () => {
    datMay({ w: 390, h: 844 });
    const a = await vanTayMay();
    datMay({ w: 844, h: 390 });
    expect(await vanTayMay()).toBe(a);
  });
  it("khác màn hình thì khác vân tay", async () => {
    datMay({ w: 390, h: 844 });
    const a = await vanTayMay();
    datMay({ w: 412, h: 915 });
    expect(await vanTayMay()).not.toBe(a);
  });
  it("thiếu crypto.subtle thì null", async () => {
    datMay({ subtle: false });
    expect(await vanTayMay()).toBeNull();
  });
});
