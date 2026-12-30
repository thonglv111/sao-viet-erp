import { afterEach, expect, it, vi } from "vitest";

import { napPhongBan } from "./napPhongBan";

const departments = vi.fn(async () => [{ id: 1, name: "In", code: "IN" }]);
const meta = vi.fn(async () => ({ departments: [{ id: 2, name: "Bế" }] }));
vi.mock("../../../../api/client", () => ({ api: { rbac: { departments: () => departments() }, employees: { meta: () => meta() } } }));

afterEach(() => { departments.mockClear(); meta.mockClear(); });

const quyen = (phongBan: boolean, nhanSu: boolean) => ({ phongBan, nhanSu });

it("có quyền Phòng ban thì lấy cây phòng ban", async () => {
  expect((await napPhongBan("t", quyen(true, false))).map((d) => d.id)).toEqual([1]);
});

it("chỉ có quyền Nhân sự thì lấy danh mục phẳng", async () => {
  expect((await napPhongBan("t", quyen(false, true))).map((d) => d.id)).toEqual([2]);
  expect(departments).not.toHaveBeenCalled();
});

it("không có cả hai thì không gọi gì", async () => {
  expect(await napPhongBan("t", quyen(false, false))).toEqual([]);
  expect(departments).not.toHaveBeenCalled();
  expect(meta).not.toHaveBeenCalled();
});
