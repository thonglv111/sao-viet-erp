import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { OChonLienHe } from "./ChonKhachHang";

vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ token: "t", user: { id: 1 } }) }));
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("khách chưa có danh bạ: hiện người nhận lấy từ hồ sơ, bấm Không ghi thì báo cho nơi gọi", async () => {
  const goi = vi.spyOn(api.customers, "contacts").mockResolvedValue({ items: [] } as never);
  const bo = vi.fn();
  render(<OChonLienHe customerId={1} value={null} onChange={() => {}} choTrong
    tenSan={{ name: "Chị Ngọc", phone: "0908 123 456" }} onBoTrong={bo} />);
  await waitFor(() => expect(goi).toHaveBeenCalled());
  expect(screen.getByText("Chị Ngọc")).toBeTruthy();
  expect(screen.getByText("0908 123 456")).toBeTruthy();
  expect(screen.queryByText("Không ghi người nhận")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: /Người nhận/ }));
  fireEvent.click(await screen.findByText("Không ghi người nhận"));
  expect(bo).toHaveBeenCalled();
});
