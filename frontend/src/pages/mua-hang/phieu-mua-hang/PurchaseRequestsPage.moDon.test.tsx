/** Mở màn Mua hàng từ Công việc, Hộp thư, chuông: ngăn đúng đơn, kể cả đơn nằm ngoài danh sách đang lọc. */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const goi = vi.hoisted(() => ({ donMua: vi.fn(), motDon: vi.fn() }));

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
    api: new Proxy({ purchaseRequests: nhom({ list: goi.donMua, get: goi.motDon }) } as Record<string, unknown>,
      { get: (o, k: string) => o[k] ?? nhom() }),
  };
});
vi.mock("./components/PurchaseDetailDrawer", () => ({
  PurchaseDetailDrawer: (p: { selected: { code: string }; setSelectedId: (id: number | null) => void }) => (
    <div data-testid="ngan">{p.selected.code}<button type="button" onClick={() => p.setSelectedId(null)}>dong</button></div>
  ),
}));

import { PurchaseRequestsPage } from "./PurchaseRequestsPage";

beforeEach(() => {
  window.history.replaceState(null, "", "/");
  goi.donMua.mockReset().mockResolvedValue({ items: [], total: 0, page: 1, size: 25, dem_theo_tab: {} });
  goi.motDon.mockReset().mockResolvedValue({ id: 7, code: "PMH-007", status: "draft", lines: [], deliveries: [] });
});

describe("PurchaseRequestsPage · mở thẳng một đơn mua", () => {
  it("mở ngăn dù đơn không nằm trong danh sách; đóng rồi thì nạp lại không mở lại; bấm lần hai mở lại", async () => {
    const ve = (seq: number, tick: number) => (
      <PurchaseRequestsPage navigate={vi.fn()} openDonMuaId={7} focusRequestCode="PMH-007" navSeq={seq} eventTick={tick} />
    );
    const { rerender } = render(ve(1, 0));
    expect(await screen.findByTestId("ngan")).toHaveTextContent("PMH-007");

    await userEvent.click(screen.getByRole("button", { name: "dong" }));
    const lan = goi.donMua.mock.calls.length;
    rerender(ve(1, 1));
    await waitFor(() => expect(goi.donMua.mock.calls.length).toBeGreaterThan(lan));
    expect(screen.queryByTestId("ngan")).toBeNull();

    rerender(ve(2, 1));
    expect(await screen.findByTestId("ngan")).toBeInTheDocument();
  });

  it("ngăn đang mở không bị đóng khi danh sách nạp lại mà không có đơn đó", async () => {
    const ve = (tick: number) => (
      <PurchaseRequestsPage navigate={vi.fn()} openDonMuaId={7} navSeq={1} eventTick={tick} />
    );
    const { rerender } = render(ve(0));
    await screen.findByTestId("ngan");
    const lan = goi.donMua.mock.calls.length;
    rerender(ve(1));
    await waitFor(() => expect(goi.donMua.mock.calls.length).toBeGreaterThan(lan));
    expect(screen.getByTestId("ngan")).toBeInTheDocument();
  });
});
