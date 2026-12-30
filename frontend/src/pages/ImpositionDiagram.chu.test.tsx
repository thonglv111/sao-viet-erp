import { cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { ImpositionDiagram } from "./ImpositionDiagram";

const lay = { con: 10, cols: 2, rows: 5, rotated: true, hieu_suat: 65, chua_dai: 2, chua_rong: 3,
  piece_dai: 90, piece_rong: 54, cao_tp: 0 };
vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("../api/client", () => ({ api: { tinhGia: { binhBai: () => Promise.resolve(lay) } } }));
afterEach(cleanup);

async function ve(soCon: number, dvTo: string) {
  const { container } = render(
    <ImpositionDiagram khoInDai={650} khoInRong={430} daiTP={90} rongTP={54} chuaMm={2} soCon={soCon}
      dvCon="cái" dvTo={dvTo} />);
  const chu = () => container.querySelector(".tg-imp__caption")!.textContent!;
  await waitFor(() => expect(chu()).toContain("65%"), { timeout: 3000 });
  return { container, chu: () => chu().replace(/\s+/g, " ") };
}

it("không có đơn vị tờ thì không để trơ dấu gạch, không chữ engine, không dấu chấm giữa", async () => {
  const { container, chu } = await ve(1, "");
  expect(chu()).not.toMatch(/[\/·]|engine/);
  expect(chu()).toContain("xếp được 10");
  expect(container.textContent).not.toContain("·");
  expect(container.querySelector("svg")!.getAttribute("aria-label")).toContain("1 cái mỗi khổ in");
});

it("có đơn vị tờ thì giữ cái/tờ, số con đè quá thì nhắc bằng lời thường", async () => {
  const { chu } = await ve(12, "tờ");
  expect(chu()).toContain("cái/tờ");
  expect(chu()).not.toContain("engine");
  expect(chu()).toContain("đè quá số xếp được là 10");
});
