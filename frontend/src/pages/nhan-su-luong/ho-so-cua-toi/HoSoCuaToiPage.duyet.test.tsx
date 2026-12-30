// Đề nghị cập nhật hồ sơ được duyệt: trang đang mở phải tự đọc lại hồ sơ, không đợi mở lại màn.
import { render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const me = vi.fn().mockResolvedValue({ has_employee: true, employee: { id: 1, full_name: "Mai Thị Hồ" } });

vi.mock("../../../api/client", () => {
  const rong = () => Promise.resolve({ items: [], total: 0 });
  const nhom = (rieng: Record<string, unknown> = {}) =>
    new Proxy(rieng, { get: (t, k: string) => t[k] ?? rong });
  return {
    ApiError: class extends Error {},
    api: new Proxy({ employees: nhom({ me: (...a: unknown[]) => me(...a) }) } as Record<string, unknown>, {
      get: (t, k: string) => t[k] ?? (k === "profile" ? rong : nhom()),
    }),
    authed: rong,
    assetUrl: (u: string) => u,
  };
});
const auth = { token: "t", user: { id: 1, name: "Mai Thị Hồ", username: "tho" }, refresh: async () => {} };
vi.mock("../../../auth/useAuth", () => ({ useAuth: () => auth }));
vi.mock("../../../auth/permissions", () => {
  const khong = () => false, co = () => true;
  return { useCan: () => khong, useSelfServiceWrite: () => false, useTat: () => co };
});

import { HoSoCuaToiPage } from "./HoSoCuaToiPage";

describe("Hồ sơ của tôi khi có người duyệt đề nghị", () => {
  it("eventTick nhảy thì hỏi lại hồ sơ", async () => {
    const { rerender } = render(<HoSoCuaToiPage navigate={() => {}} eventTick={0} />);
    await waitFor(() => expect(me).toHaveBeenCalledTimes(1));
    await new Promise((r) => setTimeout(r, 300));
    expect(me).toHaveBeenCalledTimes(1);
    rerender(<HoSoCuaToiPage navigate={() => {}} eventTick={1} />);
    await waitFor(() => expect(me).toHaveBeenCalledTimes(2));
  });
});
