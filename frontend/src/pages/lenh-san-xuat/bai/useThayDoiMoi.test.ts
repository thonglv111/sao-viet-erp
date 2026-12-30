// @vitest-environment jsdom
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { useThayDoiMoi } from "./useThayDoiMoi";

afterEach(cleanup);

describe("báo có thay đổi mới ở trang bài", () => {
  it("người khác sửa thì báo, nạp lại xong thì tắt ngay ở lần vẽ đó", () => {
    const h = renderHook(({ t }) => useThayDoiMoi(t), { initialProps: { t: 0 } });
    expect(h.result.current.coMoi).toBe(false);
    h.rerender({ t: 1 });
    expect(h.result.current.coMoi).toBe(true);
    act(() => h.result.current.danhDauXem());
    h.rerender({ t: 1 });
    expect(h.result.current.coMoi).toBe(false);
  });

  it("tín hiệu do chính mình gây ra thì không báo", () => {
    const h = renderHook(({ t }) => useThayDoiMoi(t), { initialProps: { t: 0 } });
    act(() => h.result.current.tuLam());
    h.rerender({ t: 1 });
    expect(h.result.current.coMoi).toBe(false);
  });
});
