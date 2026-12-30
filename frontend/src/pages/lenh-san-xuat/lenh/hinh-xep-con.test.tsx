// Sơ đồ bình khổ từng làm sập cả trang lệnh ("Maximum update depth exceeded") khi đổi tab hoặc thu
// màn: nó đo kích thước sau MỖI lần vẽ rồi đặt lại state, số đo lệch qua lại là lặp mãi.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ImpositionDiagram } from "../../ImpositionDiagram";

vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("số đo hình lệch qua lại cũng không lặp vô hạn", () => {
  let lan = 0;
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(() => {
    lan += 1;
    return { width: lan % 2 ? 100 : 200, height: 100 } as DOMRect;
  });
  render(<ImpositionDiagram khoInDai={720} khoInRong={1020} daiTP={700} rongTP={450} chuaMm={0} soCon={2} />);
  expect(screen.getByRole("img")).toBeTruthy();
  expect(lan).toBeLessThan(5);
});
