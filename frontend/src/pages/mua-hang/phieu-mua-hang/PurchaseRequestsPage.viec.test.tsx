/** Mở màn Mua hàng từ việc "Đặt mua": form đơn mở sẵn đúng món của việc, có dải việc và nút trả lại. */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { viecDuocGiaoApi, type DuongViec, type ViecDuocGiao } from "../../../api/viecDuocGiao";

const goi = vi.hoisted(() => ({ yeuCau: vi.fn(), donMua: vi.fn(), motDon: vi.fn() }));

vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test", user: { id: 2 } }) }));
vi.mock("../../../auth/permissions", async (goc) => ({
  ...(await goc<typeof import("../../../auth/permissions")>()),
  useCan: () => () => true,
}));
vi.mock("../../../api/client", async (goc) => {
  const trong = () => Promise.resolve({ items: [], total: 0, page: 1, size: 25, dem_theo_tab: {}, ds: [] });
  const nhom = (rieng: Record<string, unknown> = {}) =>
    new Proxy(rieng, { get: (o, k: string) => o[k] ?? trong });
  return {
    ...(await goc<typeof import("../../../api/client")>()),
    api: new Proxy({ departmentPurchaseRequests: nhom({ get: goi.yeuCau }),
      purchaseRequests: nhom({ list: goi.donMua, get: goi.motDon }) } as Record<string, unknown>,
      { get: (o, k: string) => o[k] ?? nhom() }),
  };
});

import { PurchaseRequestsPage } from "./PurchaseRequestsPage";

const mon = (id: number, ten: string) => ({
  id, item_name: ten, unit: "tờ", quantity: 500, expected_unit_price: 0, note: null,
  hang_loai: null, hang_id: null, kho_rong: 0, kho_dai: 0, cancelled_at: null, fulfilment: null, mua_cho: null,
});
const viec = {
  item: {
    id: 5, step: "dat_mua", title: "Đặt mua", status: "assigned", queue: null, unit: null,
    assignee: { id: 2, name: "Lê Thu Mua" }, assignedBy: null,
    source: { type: "yeu_cau_mua_hang", id: 9, number: "YCMH-009" },
    target: { type: "don_mua_hang", module: "thu_mua" }, lineIds: [12], missing: [], doneAt: null,
  },
  lines: [], history: [], actions: { create: true, giveBack: true },
} as unknown as ViecDuocGiao;
const duong = { source: { submitter: null, approvers: [], approvedAt: null }, mode: null, returned: null, next: [] } as DuongViec;

beforeEach(() => {
  window.history.replaceState(null, "", "/");
  goi.yeuCau.mockReset().mockResolvedValue({
    id: 9, code: "YCMH-009", status: "open", needed_date: "2027-01-15", content: "Mua giấy", purpose: null,
    requesting_department_name: "Kho", lines: [mon(11, "Giấy Kraft"), mon(12, "Giấy Duplex")],
  });
  goi.donMua.mockReset().mockResolvedValue({ items: [], total: 0, page: 1, size: 25, dem_theo_tab: {} });
  vi.spyOn(viecDuocGiaoApi, "xem").mockResolvedValue(viec);
  vi.spyOn(viecDuocGiaoApi, "duong").mockResolvedValue(duong);
});

describe("PurchaseRequestsPage · mở từ việc Đặt mua", () => {
  it("mở form đơn từ đúng yêu cầu, chỉ tick món của việc, có dải việc và nút trả lại", async () => {
    render(<PurchaseRequestsPage navigate={vi.fn()} viecId={5} />);
    expect(await screen.findByText("Đơn mua hàng mới")).toBeInTheDocument();
    expect(goi.yeuCau).toHaveBeenCalledWith("token-test", 9);
    expect(screen.getByRole("region", { name: "Việc đang làm" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Trả lại việc/ })).toBeInTheDocument();
    const tick = screen.getAllByRole("checkbox", { name: /Giấy/ }) as HTMLInputElement[];
    expect(tick.map((o) => [o.getAttribute("aria-label")?.includes("Duplex"), o.checked]))
      .toEqual([[false, false], [true, true]]);
  });

  it("đóng form khi chưa lập thì rời việc, không bật lại", async () => {
    render(<PurchaseRequestsPage navigate={vi.fn()} viecId={5} />);
    await userEvent.click(await screen.findByRole("button", { name: "Huỷ" }));
    await waitFor(() => expect(screen.queryByText("Đơn mua hàng mới")).toBeNull());
    expect(screen.queryByRole("region", { name: "Việc đang làm" })).toBeNull();
  });

  it("đơn đã lập mà chưa gửi thì lọc đúng đơn đó, không mở form đơn mới", async () => {
    vi.spyOn(viecDuocGiaoApi, "xem").mockResolvedValue({
      ...viec,
      item: { ...viec.item, summary: { toSubmit: true,
        drafts: [{ type: "don_mua_hang", id: 7, number: "PMH-007" }] } },
    } as unknown as ViecDuocGiao);
    render(<PurchaseRequestsPage navigate={vi.fn()} viecId={5} />);
    await waitFor(() => expect(goi.donMua.mock.calls.some((c) => JSON.stringify(c).includes("PMH-007"))).toBe(true));
    expect(screen.queryByText("Đơn mua hàng mới")).toBeNull();
    expect(goi.yeuCau).not.toHaveBeenCalled();
    expect(screen.getByRole("region", { name: "Việc đang làm" })).toBeInTheDocument();
  });
});

describe("PurchaseRequestsPage · mở từ việc Nhận hàng", () => {
  const don = (status: string) => ({
    id: 7, code: "DMH-007", status, supplier_name: "Giấy Tân Mai", supplier_credit_days: null,
    supplier_debt_cutoff_day: null, deliveries: [], sources: [], mua_cho: [], loai_mua_cac: [], attachments: [],
    contract_attachments: [], activity_history: [], payment_voucher_count: 0, paid_amount: 0, needed_date: "2027-01-15", created_at: "2026-12-25T08:00:00Z",
    lines: [{ id: 71, item_name: "Giấy Duplex", unit: "tờ", quantity: 500, expected_unit_price: 2200,
      hang_loai: null, hang_id: null, kho_rong: 0, kho_dai: 0, vat_percent: 0 }],
  });
  const viecNhan = {
    ...viec,
    item: { ...viec.item, id: 8, step: "nhan_hang", title: "Nhận hàng", lineIds: [],
      source: { type: "don_mua_hang", id: 7, number: "DMH-007" } },
  } as unknown as ViecDuocGiao;

  beforeEach(() => { vi.spyOn(viecDuocGiaoApi, "xem").mockResolvedValue(viecNhan); });

  it("đơn đã đặt hàng thì mở luôn hộp ghi đợt giao, có dải việc và nút trả lại", async () => {
    goi.motDon.mockReset().mockResolvedValue(don("purchased"));
    render(<PurchaseRequestsPage navigate={vi.fn()} viecId={8} />);
    expect(await screen.findByRole("button", { name: "Lưu đợt giao" })).toBeInTheDocument();
    expect(goi.motDon).toHaveBeenCalledWith("token-test", 7);
    expect(screen.getByRole("region", { name: "Việc đang làm" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Trả lại việc/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Huỷ" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Lưu đợt giao" })).toBeNull());
  });

  it("đơn chưa đặt hàng thì mở ngăn đơn có dải việc và nút trả lại ngay trong ngăn", async () => {
    goi.motDon.mockReset().mockResolvedValue(don("approved"));
    goi.donMua.mockReset().mockResolvedValue({ items: [don("approved")], total: 1, page: 1, size: 25, dem_theo_tab: {} });
    render(<PurchaseRequestsPage navigate={vi.fn()} viecId={8} />);
    const dat = await screen.findByRole("button", { name: "Đã đặt hàng" });
    const ngan = dat.closest(".kt-ngan") as HTMLElement;
    expect(within(ngan).getByRole("region", { name: "Việc đang làm" })).toBeInTheDocument();
    expect(within(ngan).getByRole("button", { name: /Trả lại việc/ })).toBeInTheDocument();
    expect(screen.getAllByRole("region", { name: "Việc đang làm" })).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Lưu đợt giao" })).toBeNull();
  });
});
