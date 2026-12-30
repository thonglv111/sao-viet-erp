import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { LuotChay } from "./LuotChay";

let dem = {};
let dong: unknown[] = [];
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t", user: { id: 1 } }) }));
vi.mock("../../api/duyet", async (goc) => ({
  ...(await goc<typeof import("../../api/duyet")>()),
  duyetApi: {
    runs: () => Promise.resolve({ items: dong, nextCursor: null }), runCounts: () => Promise.resolve(dem),
    types: () => Promise.resolve([]), unopened: () => Promise.resolve([]),
  },
}));

afterEach(cleanup);

const ve = () => render(<LuotChay suaDuoc={false} luot={null} onLuot={() => {}} onMoLoai={() => {}} />);

it("chạm trần quét thì số trên tab có dấu + và nói là ít nhất", async () => {
  dem = { waiting: 1000, waitingCapped: true, stuck: 7, stuckCapped: true };
  ve();
  expect((await screen.findByText("1000+")).getAttribute("title")).toBe("Ít nhất 1000 lượt");
  expect(screen.getByText("7+")).toBeTruthy();
});

it.each([
  ["Admin, tro_ly_2", ["tro_ly_2"], 1],
  ["Giám đốc duyệt", ["Admin", "tro_ly_2"], 1],
])("cột Đang ở không nói tên hai lần: bước %s", async (title, con, lan) => {
  dong = [{ id: "1", type: "bao_gia", recordId: "7", number: "BG-1", status: "running", submitter: { id: "9", name: "An" },
    submittedAt: "2026-12-26T10:00:00Z", endedAt: null, waitingSince: null, overdueSince: null, stuck: null,
    active: [{ index: 0, title, members: ["Admin", "tro_ly_2"], people: con.map((name) => ({ id: name, name, delegatedFrom: null })) }] }];
  ve();
  const o = (await screen.findByText("BG-1")).closest("tr")!;
  expect(within(o).getAllByText(/tro_ly_2/)).toHaveLength(lan);
  expect(within(o).queryByText(title) !== null).toBe(title === "Giám đốc duyệt");
});

it("đếm hết được thì chỉ có con số", async () => {
  dem = { waiting: 4, waitingCapped: false, stuck: 0, stuckCapped: false };
  const { container } = ve();
  await screen.findByText("4");
  expect([...container.querySelectorAll(".chip-count")].map((e) => e.textContent)).toEqual(["4", "0"]);
});
