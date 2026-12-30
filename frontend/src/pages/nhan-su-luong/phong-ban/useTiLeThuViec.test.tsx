import { cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { useTiLeThuViec } from "./useTiLeThuViec";

let quyen: string[] = [];
let luongTat = false;
const getParams = vi.fn(() => Promise.resolve({ probation_ratio: 0.85 }));
vi.mock("../../../auth/permissions", () => ({
  useCan: () => (m: string, a: string) => quyen.includes(`${m}:${a}`), useTat: () => () => luongTat,
}));
vi.mock("../../../api/client", () => ({ api: { luong: { getParams: () => getParams() } } }));

afterEach(() => { cleanup(); getParams.mockClear(); quyen = []; luongTat = false; });

it("không có quyền xem lương thì không hỏi tham số lương", () => {
  const { result } = renderHook(() => useTiLeThuViec("t"));
  expect(getParams).not.toHaveBeenCalled();
  expect(result.current).toBeNull();
});

it.each(["luong:view_salary", "luong:update"])("quyền %s thì đọc được tỷ lệ", async (q) => {
  quyen = [q];
  const { result } = renderHook(() => useTiLeThuViec("t"));
  await waitFor(() => expect(result.current).toBe(0.85));
});

it("bản cài tắt lương thì không hỏi", () => {
  quyen = ["luong:update"];
  luongTat = true;
  renderHook(() => useTiLeThuViec("t"));
  expect(getParams).not.toHaveBeenCalled();
});
