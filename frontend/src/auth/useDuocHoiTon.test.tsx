// Cột Tồn gộp mọi kho: máy chủ đòi xem được MỌI kho đang dùng, giao diện phải hỏi đúng điều đó.
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { PermissionsProvider, buildCapabilities, useDuocHoiTon } from "./permissions";

const { list } = vi.hoisted(() => ({ list: vi.fn() }));
vi.mock("../api/rebuildCatalog", () => ({ crud: () => ({ list }) }));

const o = (module_key: string, them: Record<string, boolean> = {}) =>
  ({ module_key, can_read: true, ...them }) as never;

const chay = (rows: never[]) =>
  renderHook(() => useDuocHoiTon("t"), {
    wrapper: ({ children }: { children: ReactNode }) => (
      <PermissionsProvider caps={buildCapabilities(rows)}>{children}</PermissionsProvider>
    ),
  });

beforeEach(() => {
  list.mockReset();
  list.mockResolvedValue({ items: [{ id: 1 }, { id: 2 }] });
});

describe("useDuocHoiTon", () => {
  it("chỉ xem được một phần kho thì không hỏi tồn gộp", async () => {
    const { result } = chay([o("ton_kho_1")]);
    await waitFor(() => expect(list).toHaveBeenCalled());
    await Promise.resolve();
    expect(result.current).toBe(false);
  });

  it("xem được mọi kho đang dùng thì hỏi", async () => {
    const { result } = chay([o("ton_kho_1"), o("ton_kho_2")]);
    await waitFor(() => expect(result.current).toBe(true));
  });

  it("người lập phiếu kho hỏi luôn, không cần nạp danh sách kho", () => {
    const { result } = chay([o("kho", { can_create: true })]);
    expect(result.current).toBe(true);
    expect(list).not.toHaveBeenCalled();
  });
});
