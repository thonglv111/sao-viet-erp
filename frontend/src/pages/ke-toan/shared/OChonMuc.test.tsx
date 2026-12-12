import { describe, expect, it, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";

const list = vi.fn();
vi.mock("../../../api/client", () => ({ api: { mucThuChi: { list: (...a: unknown[]) => list(...a) } } }));
vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));

import { useMucThuChi } from "./OChonMuc";

describe("useMucThuChi", () => {
  beforeEach(() => list.mockReset());

  it("hai nơi cùng nạp mục chi một lúc chỉ gọi máy chủ một lần", async () => {
    list.mockResolvedValue({ items: [{ id: 1, ten: "Cước vận chuyển", co_dinh: false }] });
    const a = renderHook(() => useMucThuChi("chi"));
    const b = renderHook(() => useMucThuChi("chi"));
    await waitFor(() => expect(a.result.current.ds).toHaveLength(1));
    await waitFor(() => expect(b.result.current.ds).toHaveLength(1));
    expect(list).toHaveBeenCalledTimes(1);
  });
});
