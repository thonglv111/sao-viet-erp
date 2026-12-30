import { cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { useDanhMucBuoc } from "./danhMucBuoc";

const goi: string[] = [];
let quyen: string[] = [];
const rong = () => Promise.resolve({ items: [] });
vi.mock("../../auth/permissions", () => ({ useCan: () => (m: string) => quyen.includes(m) }));
vi.mock("../../api/client", () => ({ api: { congDoan: { list: () => { goi.push("cong-doan"); return rong(); } } } }));
vi.mock("../../api/rebuildCatalog", () => ({ crud: (d: string) => ({ list: () => { goi.push(d); return rong(); } }) }));

afterEach(() => { cleanup(); goi.length = 0; });

const CAM = ["cong-doan", "/api/cong-doan/phong-ban", "/api/may-thiet-bi"];

it("không có quyền đọc Công đoạn, Máy thì không gọi", async () => {
  quyen = [];
  renderHook(() => useDanhMucBuoc("t"));
  await waitFor(() => expect(goi).toContain("/api/vat-lieu-kho/giay"));
  expect(goi.filter((g) => CAM.includes(g))).toEqual([]);
});

it("quyền Tính giá đọc được cả ba danh mục", async () => {
  quyen = ["tinh_gia_thanh"];
  renderHook(() => useDanhMucBuoc("t"));
  await waitFor(() => expect(CAM.every((c) => goi.includes(c))).toBe(true));
});
