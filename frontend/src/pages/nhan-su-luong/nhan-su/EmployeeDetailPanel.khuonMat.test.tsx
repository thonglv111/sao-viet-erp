import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";

const gia = vi.hoisted(() => ({ quyen: new Set<string>(), tat: new Set<string>() }));

vi.mock("../../../auth/permissions", async (goc) => ({
  ...(await goc<typeof import("../../../auth/permissions")>()),
  useCan: () => (m: string, a: string) => gia.quyen.has(`${m}:${a}`),
  useTat: () => (ten: string) => gia.tat.has(ten),
}));
vi.mock("../../../api/client", async (goc) => ({
  ...(await goc<typeof import("../../../api/client")>()),
  api: {
    employees: {
      get: async () => ({ id: 7, code: "NV007", full_name: "Nam", status: "active", user_id: null }),
    },
  },
}));
vi.mock("./tabs/InfoTab", () => ({ InfoTab: () => null }));

import { EmployeeDetailPanel } from "./EmployeeDetailPanel";

afterEach(() => {
  gia.quyen.clear();
  gia.tat.clear();
});

const tenTab = async () => {
  render(<EmployeeDetailPanel token="t" employeeId={7} meta={null} onClose={() => {}} onChanged={() => {}} />);
  await screen.findByRole("button", { name: "Nhật ký" });
  return [...document.querySelectorAll(".ns2-detail__tabs button")].map((b) => b.textContent);
};

describe("tab Khuôn mặt trong hồ sơ", () => {
  it("có quyền xem ảnh thì đứng ngay trước Nhật ký", async () => {
    gia.quyen.add("cham_cong:view_face");
    const ds = await tenTab();
    expect(ds.slice(-2)).toEqual(["Khuôn mặt", "Nhật ký"]);
  });

  it("không quyền thì không có tab", async () => {
    expect(await tenTab()).not.toContain("Khuôn mặt");
  });

  it("cờ khuôn mặt tắt thì không có tab", async () => {
    gia.quyen.add("cham_cong:view_face");
    gia.tat.add("khuon_mat");
    expect(await tenTab()).not.toContain("Khuôn mặt");
  });
});
