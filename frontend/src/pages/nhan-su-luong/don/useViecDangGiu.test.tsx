import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useViecDangGiu } from "./useViecDangGiu";

const authed = vi.fn();
vi.mock("../../../api/client", () => ({ authed: (...a: unknown[]) => authed(...a) }));

describe("useViecDangGiu", () => {
  beforeEach(() => { authed.mockReset(); });

  it("hỏi đúng các dòng đang hiện, quá 500 thì chia lượt", async () => {
    authed.mockImplementation(async (url: string) => ({ recordIds: url.split("ids=")[1].split(",").map(Number) }));
    const ids = Array.from({ length: 620 }, (_, i) => i + 1);
    const { result } = renderHook(() => useViecDangGiu("t", "chinh_cong", ids));
    await waitFor(() => expect(result.current.ds.size).toBe(620));
    expect(authed).toHaveBeenCalledTimes(2);
  });

  it("đọc hỏng thì giữ kết quả cũ và nói lỗi", async () => {
    authed.mockResolvedValueOnce({ recordIds: [7] }).mockRejectedValueOnce(new Error("Mất mạng"));
    const { result } = renderHook(() => useViecDangGiu("t", "may_cham_cong", [7, 8]));
    await waitFor(() => expect(result.current.ds.has(7)).toBe(true));
    act(() => result.current.thuLai());
    await waitFor(() => expect(result.current.loi).toBe("Mất mạng"));
    expect(result.current.ds.has(7)).toBe(true);
  });
});
