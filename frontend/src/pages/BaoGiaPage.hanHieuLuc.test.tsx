// Chip cạnh "Hạn hiệu lực báo giá": đếm từ HÔM NAY (ngày ở Việt Nam) tới ngày hạn.
import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("../auth/permissions", () => ({ useCan: () => () => false, useTat: () => () => false }));
vi.mock("../api/client", async (goc) => ({
  ...(await goc<typeof import("../api/client")>()),
  authed: () => Promise.reject(new Error("không mock")),
  api: {
    quotations: {
      get: (...a: unknown[]) => get(...a),
      activity: () => Promise.resolve({ items: [] }),
    },
  },
}));

import { QuotationDetailView } from "./BaoGiaPage";

async function moHan(han: string | null, status = "sent") {
  get.mockResolvedValue({
    id: 7, code: "BG26-0013", version: 1, customer_id: null, customer: null,
    phieu_tinh_gia_id: null, phieu_tinh_gia_ma: null, valid_until: han, status,
    cancel_reason: null, terms_text: null, delivery_address: null, contact_name_snapshot: null,
    contact_phone_snapshot: null, contact_title_snapshot: null, contact_email_snapshot: null,
    customer_note: null, internal_note: null, total_cost: 0, subtotal_amount: 0, discount_amount: 0,
    vat_amount: 0, total: 0, allowed_transitions: [],
    // Bản tạo từ lâu: số ngày không được tính theo mốc này.
    versions: [{ version: 1, status, created_at: "2026-10-01T00:00:00Z" }],
    items: [], exception_required: false, exception_status: "none", exception_cleared: false,
    exceptions: [], exception_note: null, markup_pct: null,
  });
  const { container } = render(
    <QuotationDetailView quotationId={7} statuses={[]} onClose={() => {}} onChanged={() => {}} eventTick={0} />,
  );
  await screen.findByText("Hạn hiệu lực báo giá");
  return () => container.querySelector(".validity-tag");
}

describe("Chip Hạn hiệu lực báo giá", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    // 18:30 UTC ngày 26 = 01:30 ngày 27 ở Việt Nam.
    vi.setSystemTime(new Date("2026-12-26T18:30:00Z"));
  });
  afterEach(() => vi.useRealTimers());

  it("còn hạn: đếm từ hôm nay", async () => {
    const chip = await moHan("2026-12-30");
    expect(chip()?.textContent).toBe("Còn 3 ngày");
    expect(chip()?.classList.contains("validity-tag--qua")).toBe(false);
  });

  it("đúng ngày hạn", async () => {
    const chip = await moHan("2026-12-27");
    expect(chip()?.textContent).toBe("Hết hạn hôm nay");
  });

  it("quá hạn: ghi đã hết hạn, màu cảnh báo", async () => {
    const chip = await moHan("2026-12-26");
    expect(chip()?.textContent).toBe("Đã hết hạn");
    expect(chip()?.classList.contains("validity-tag--qua")).toBe(true);
  });

  it.each(["accepted", "converted_to_order", "rejected", "cancelled", "expired"])(
    "báo giá đã kết thúc (%s): chỉ hiện ngày, không hiện chip",
    async (status) => {
      const chip = await moHan("2026-11-30", status);
      expect(chip()).toBeNull();
      expect(screen.getByText("30/11/2026")).toBeTruthy();
    },
  );

  it.each(["draft", "pending_approval", "approved"])("còn đang chạy (%s): có chip", async (status) => {
    const chip = await moHan("2026-12-30", status);
    expect(chip()?.textContent).toBe("Còn 3 ngày");
  });

  it("chưa có hạn thì không hiện chip", async () => {
    const chip = await moHan(null);
    expect(chip()).toBeNull();
  });
});
