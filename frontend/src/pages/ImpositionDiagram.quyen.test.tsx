import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { ImpositionDiagram } from "./ImpositionDiagram";

let tra: () => Promise<unknown> = () => new Promise(() => {});
const binhBai = vi.fn(() => tra());
vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("../api/client", () => ({ api: { tinhGia: { binhBai: () => binhBai() } } }));

afterEach(() => { cleanup(); binhBai.mockClear(); });

const ve = () => render(<ImpositionDiagram khoInDai={650} khoInRong={430} daiTP={90} rongTP={54} chuaMm={2} soCon={8} />);

it("ai mở được màn đều gọi bình bài, máy chủ quyết quyền", async () => {
  tra = () => new Promise(() => {});
  ve();
  await waitFor(() => expect(binhBai).toHaveBeenCalled());
});

it("máy chủ từ chối thì nói một câu, không vẽ tờ trắng", async () => {
  tra = () => Promise.reject(Object.assign(new Error("403"), { status: 403 }));
  const { container } = ve();
  await waitFor(() => expect(screen.getByText("Bạn không có quyền xem sơ đồ bình khổ.")).toBeTruthy());
  expect(container.querySelector(".tg-imp--empty")).toBeTruthy();
});
