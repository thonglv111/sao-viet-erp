/** Bấm "Mở chứng từ" lần hai cho cùng một báo giá (đã đóng) thì phải mở lại. */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

const get = vi.hoisted(() => vi.fn(() => Promise.resolve({
  id: 7, code: "BG26-0013", version: 1, customer_id: null, customer: null, phieu_tinh_gia_id: null,
  phieu_tinh_gia_ma: null, valid_until: null, status: "draft", cancel_reason: null, terms_text: null,
  delivery_address: null, contact_name_snapshot: null, contact_phone_snapshot: null, contact_title_snapshot: null,
  contact_email_snapshot: null, customer_note: null, internal_note: null, total_cost: 0, subtotal_amount: 0,
  discount_amount: 0, vat_amount: 0, total: 0, allowed_transitions: [], items: [], exception_required: false,
  exception_status: "none", exception_cleared: false, exceptions: [], exception_note: null, markup_pct: null,
  versions: [{ version: 1, status: "draft", created_at: "2026-10-18T00:00:00Z" }],
})));
vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ token: "t", user: { id: 1 } }) }));
vi.mock("../auth/permissions", () => ({ useCan: () => () => false, useTat: () => () => false }));
vi.mock("../api/client", async (goc) => {
  const trong = () => Promise.resolve({ items: [], total: 0, dem: {}, dem_theo_tab: {} });
  const nhom = (rieng: Record<string, unknown> = {}) => new Proxy(rieng, { get: (o, k: string) => o[k] ?? trong });
  return {
    ...(await goc<typeof import("../api/client")>()),
    authed: () => Promise.reject(new Error("không mock")),
    api: new Proxy({ quotations: nhom({ get, activity: trong, nguoiPhuTrach: () => Promise.resolve([]) }) } as Record<string, unknown>, { get: (o, k: string) => o[k] ?? nhom() }),
  };
});

import { BaoGiaPage } from "./BaoGiaPage";

describe("BaoGiaPage · mở lại cùng một báo giá", () => {
  it("đóng rồi điều hướng lại đúng báo giá đó thì mở lại", async () => {
    const ve = (seq: number) => <BaoGiaPage navigate={vi.fn()} openQuoteId={7} navSeq={seq} />;
    const { rerender } = render(ve(1));
    await waitFor(() => expect(get).toHaveBeenCalledTimes(1));
    await userEvent.click(await screen.findByRole("button", { name: /Danh sách/ }));
    rerender(ve(2));
    await waitFor(() => expect(get).toHaveBeenCalledTimes(2));
  });
});
