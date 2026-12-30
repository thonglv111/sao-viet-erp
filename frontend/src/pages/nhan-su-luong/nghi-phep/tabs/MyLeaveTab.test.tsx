import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { api } from "../../../../api/client";
import { duyetApi } from "../../../../api/duyet";
import { MyLeaveTab } from "./MyLeaveTab";

vi.mock("../../../../auth/useAuth", () => ({ useAuth: () => ({ token: "t", user: { id: 1 }, can: () => false }) }));

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const don = {
  id: 9, employee_id: 1, employee_name: null, leave_type_id: 1, leave_type_name: "Phép năm", is_paid: true,
  start_date: "2026-08-10", end_date: "2026-08-10", days: 1, reason: null, status: "pending", decided_by: null,
  decided_at: null, decision_note: null, created_at: "2026-08-01T00:00:00",
};

function dung(rut_duoc: boolean) {
  vi.spyOn(api.leaves, "me").mockResolvedValue(
    { has_employee: true, employee_name: "A", items: [{ ...don, rut_duoc }], quotas: [], total: 1, page: 1, size: 20 } as never);
  vi.spyOn(api.leaves, "types").mockResolvedValue({ items: [] });
  render(<MyLeaveTab token="t" dau={() => null} coQuyenGhi coQuyenHuy={false} />);
}

it("thiếu ô hủy mà máy chủ cho rút thì dòng có Rút lại đơn và rút qua Quy trình duyệt", async () => {
  const rut = vi.spyOn(duyetApi, "rut").mockResolvedValue(undefined as never);
  const huy = vi.spyOn(api.leaves, "cancel");
  dung(true);
  fireEvent.click(await screen.findByRole("button", { name: "Rút lại đơn" }));
  fireEvent.click(document.querySelector(".cdlg__foot button:last-child")!);
  await waitFor(() => expect(rut).toHaveBeenCalledWith("t", "nghi_phep", 9));
  expect(huy).not.toHaveBeenCalled();
});

it("thiếu ô hủy và máy chủ không cho rút thì không có nút", async () => {
  dung(false);
  expect(await screen.findByText("Phép năm")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Rút lại đơn" })).toBeNull();
});
