import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { ChipPtg } from "./ChipPtg";

let duoc = false;
vi.mock("../../auth/permissions", () => ({ useCan: () => (m: string, a: string) => duoc && m === "tinh_gia_thanh" && a === "read" }));

afterEach(cleanup);

it("có quyền xem Tính giá thì bấm mở phiếu", () => {
  duoc = true;
  const mo = vi.fn();
  render(<ChipPtg ma="PTG-1" onMo={mo} />);
  fireEvent.click(screen.getByRole("button", { name: /PTG-1/ }));
  expect(mo).toHaveBeenCalled();
});

it("không có quyền thì chỉ là chữ, không dẫn vào màn bị chặn", () => {
  duoc = false;
  render(<ChipPtg ma="PTG-1" onMo={() => {}} />);
  expect(screen.getByText(/PTG-1/)).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});
