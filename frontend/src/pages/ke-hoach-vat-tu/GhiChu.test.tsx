import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { GhiChu } from "./LuoiVatTu";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("hai câu ghi chú giống hệt chỉ hiện một lần, không báo trùng khóa", () => {
  const loi = vi.spyOn(console, "error");
  render(<GhiChu ds={["Chưa khai đơn vị", "Chưa khai đơn vị"]} />);
  expect(screen.getAllByText("Chưa khai đơn vị")).toHaveLength(1);
  expect(loi).not.toHaveBeenCalled();
});
