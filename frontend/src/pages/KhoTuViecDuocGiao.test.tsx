/** Yêu cầu nhập xuất mở từ việc được giao "Lập phiếu kho": vào thẳng form lập phiếu của đúng yêu cầu. */
import { render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { viecDuocGiaoApi, type DuongViec, type ViecDuocGiao } from "../api/viecDuocGiao";
import { KhoPage } from "./KhoPage";

const goi = vi.hoisted(() => ({ get: vi.fn() }));

vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ token: "t", user: { id: 2 } }) }));
vi.mock("../auth/permissions", async (goc) => ({
  ...(await goc<typeof import("../auth/permissions")>()),
  useCan: () => () => true,
}));
vi.mock("../api/rebuildCatalog", async (goc) => ({
  ...(await goc<typeof import("../api/rebuildCatalog")>()),
  crud: () => ({ list: async () => ({ items: [{ id: 1, ma: "KHO-A", ten: "Kho vật tư" }] }) }),
}));
vi.mock("../api/client", async (goc) => {
  // Gọi gì không khai ở đây thì treo: test chỉ nhìn đường từ việc tới form lập phiếu.
  const vo = (khai: object = {}): unknown =>
    new Proxy(Object.assign(() => new Promise(() => {}), khai), {
      get: (t, k) => (k in t ? (t as never)[k] : k === "then" ? undefined : vo()),
    });
  return {
    ...(await goc<typeof import("../api/client")>()),
    api: vo({ kho: vo({ deNghi: vo({ get: goi.get }) }) }),
  };
});

afterEach(() => {
  vi.restoreAllMocks();
  window.history.replaceState(null, "", "/");
});

function viecKho(status: "assigned" | "done") {
  const create = status === "assigned";
  vi.spyOn(viecDuocGiaoApi, "xem").mockResolvedValue({
    item: {
      id: 7, step: "lap_phieu_kho", title: "Lập phiếu kho", status, assignee: { id: 2, name: "Phúc" },
      assignedBy: null, source: { type: "yeu_cau_kho", id: 55, number: "YC-55" }, summary: { party: null },
    },
    actions: { create, giveBack: create },
  } as unknown as ViecDuocGiao);
  vi.spyOn(viecDuocGiaoApi, "duong").mockResolvedValue(
    { source: { approvals: [], made: null }, next: [] } as unknown as DuongViec);
  goi.get.mockReset();
  goi.get.mockResolvedValue({
    id: 55, ma: "YC-55", loai: "XUAT", trang_thai: "approved", lines: [], open_voucher_id: null,
    dieu_chuyen: false, nguoi_tao_ten: "Lan", kho_id: null,
  });
}

it("mở từ việc: form lập phiếu của đúng yêu cầu, có dải việc và nút trả lại", async () => {
  viecKho("assigned");
  render(<KhoPage viecId={7} />);
  expect(await screen.findByText("Theo YC-55")).toBeInTheDocument();
  expect(goi.get).toHaveBeenCalledWith("t", 55);
  expect(screen.getByRole("button", { name: "Trả lại việc" })).toBeInTheDocument();
  expect(screen.getByText("Phúc")).toBeInTheDocument();
});

it("việc đã xong nơi khác: nói rõ, không mở form", async () => {
  viecKho("done");
  render(<KhoPage viecId={7} />);
  expect(await screen.findByText("Việc này đã xong. Không cần lập nữa.")).toBeInTheDocument();
  expect(screen.queryByText("Theo YC-55")).toBeNull();
});
