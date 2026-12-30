// Báo giá thương mại (27/12/2026): hàng chưa có giá vốn thì không tính lãi, không lấy 0.
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { QuotationDetail } from "../../api/client";
import { TrangBaoGiaThuongMai } from "./BaoGiaThuongMai";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("../../auth/permissions", async (goc) => ({
  ...(await goc<typeof import("../../auth/permissions")>()), useCan: () => () => true, useTat: () => () => false,
}));
vi.mock("../../api/client", async (goc) => {
  const m = await goc<typeof import("../../api/client")>();
  return { ...m, api: { ...m.api, quotations: { ...m.api.quotations, get, activity: () => Promise.resolve({ items: [] }) } } };
});

const dong = (id: number, ten: string, von: number, ban: number) => ({
  id, product_name: ten, unit: "Cái", quantity: 10, unit_price: ban / 10, selling_price: ban, discount_amount: 0,
  discount_percent: 0, vat_percent: 10, total_cost_snapshot: von, hang_thuong_mai_id: id,
});

async function ve(items: ReturnType<typeof dong>[]) {
  const truoc = items.reduce((t, i) => t + i.selling_price, 0);
  get.mockResolvedValue({
    id: 1, code: "BG-1", status: "sent", items, versions: [], allowed_transitions: [], customer_id: 1,
    customer: { name: "An Phát" }, subtotal_amount: truoc, discount_amount: 0, vat_amount: 0, total: truoc,
    total_cost: items.reduce((t, i) => t + i.total_cost_snapshot, 0), loai: "thuong_mai",
  } as unknown as QuotationDetail);
  render(<TrangBaoGiaThuongMai quotationId={1} statuses={[]} onClose={() => {}} onChanged={() => {}} />);
  await screen.findByText("Máy in nhiệt");
}

const oTong = (nhan: string) =>
  [...document.querySelectorAll(".drow")].find((r) => r.querySelector(".k")?.textContent === nhan)?.querySelector(".v")?.textContent;

describe("Báo giá thương mại: lãi khi thiếu giá vốn", () => {
  it("một dòng chưa có giá vốn: giá vốn và lãi tổng để gạch, nói thiếu giá vốn", async () => {
    await ve([dong(1, "Máy in nhiệt", 0, 9_000_000), dong(2, "Giấy in", 100_000, 150_000)]);
    expect(oTong("Giá vốn")).toBe("—");
    expect(oTong("Lãi trước VAT")).toBe("—");
    expect(screen.getByText("Thiếu giá vốn của hàng chưa nhập.")).toBeInTheDocument();
  });

  it("đủ giá vốn thì tính lãi như cũ", async () => {
    await ve([dong(1, "Máy in nhiệt", 6_000_000, 9_000_000)]);
    expect(oTong("Lãi trước VAT")).toBe("+3.000.000 đ");
    expect(screen.queryByText("Thiếu giá vốn của hàng chưa nhập.")).toBeNull();
  });
});
