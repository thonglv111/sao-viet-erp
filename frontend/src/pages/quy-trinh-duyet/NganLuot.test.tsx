import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { NganLuot, tinhTrangBuoc } from "./NganLuot";

let mo: unknown = null;
let cacBuoc: unknown[] = [];
let ket: unknown = null;
const run = () => ({
  run: { id: "1", type: "bao_gia", typeTitle: "Báo giá", recordId: "7", number: "BG-1", status: "running",
    submitter: { id: "2", name: "An" }, submittedAt: "2026-12-26T10:00:00Z", endedAt: null, active: [],
    waitingSince: null, overdueSince: null, stuck: ket },
  flow: { id: null, title: "Luồng", version: 1 }, graph: null, route: null, levels: cacBuoc, amount: null, open: mo,
});
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t", user: { id: 1 } }) }));
vi.mock("../../api/duyet", async (goc) => ({
  ...(await goc<typeof import("../../api/duyet")>()),
  duyetApi: {
    run: () => Promise.resolve(run()), fields: () => Promise.resolve([]), roleHolders: () => Promise.resolve({}),
    units: () => Promise.resolve([]), flow: () => Promise.resolve(null),
  },
}));

afterEach(cleanup);

const ve = (onMo = vi.fn()) => {
  render(<NganLuot id={String(Math.random())} suaDuoc={false} onDong={() => {}} onMoLoai={() => {}} onMo={onMo} />);
  return onMo;
};

it("mở được chứng từ thì có nút, bấm mở đúng đích", async () => {
  mo = { nav: "bao-gia", params: { openQuoteId: 7 } };
  const onMo = ve();
  fireEvent.click(await screen.findByRole("button", { name: "Mở chứng từ" }));
  expect(onMo).toHaveBeenCalledWith("bao-gia", { openQuoteId: 7 });
});

it("không mở được thì không có nút", async () => {
  mo = null;
  ve();
  await screen.findByText("Người lập");
  expect(screen.queryByRole("button", { name: "Mở chứng từ" })).toBeNull();
});

it.each([
  ["Admin, tro_ly_2", "Duyệt"],
  ["Giám đốc duyệt", "Giám đốc duyệt"],
])("ngăn lượt không nói tên hai lần: bước %s", async (title, dau) => {
  mo = null;
  cacBuoc = [{ index: 0, node: "a", title, status: "active",
    people: ["Admin", "tro_ly_2"].map((name) => ({ name, status: "pending", decidedAt: null, delegatedFrom: null })) }];
  ve();
  await screen.findByText("Người lập");
  expect(screen.getByText(dau)).toBeTruthy();
  expect(screen.queryByText("Admin, tro_ly_2")).toBeNull();
  cacBuoc = [];
});

it.each([
  ["Admin, tro_ly_2", "Đã chờ "],
  ["Giám đốc duyệt", "Đang chờ Admin, tro_ly_2 đã "],
])("khối trên sơ đồ không kê lại tên đã ở đầu khối: bước %s", (title, dau) => {
  const people = ["Admin", "tro_ly_2"].map((name) => ({ name, status: "pending", createdAt: new Date().toISOString() }));
  const d = { run: { stuck: null, waitingSince: null }, levels: [{ node: "a", title, status: "active", people }] };
  expect(tinhTrangBuoc(d as never).get("a")?.chu).toBe(`${dau}0 phút`);
});

it.each([
  ["Admin, tro_ly_2", ""],
  ["Giám đốc duyệt", " ở bước Giám đốc duyệt"],
])("câu kẹt không thừa dấu cách: bước %s", async (title, doan) => {
  mo = null;
  ket = { code: "locked", level: 0, title, since: new Date().toISOString() };
  cacBuoc = [{ index: 0, node: "a", title, status: "active",
    people: ["Admin", "tro_ly_2"].map((name) => ({ name, status: "pending", decidedAt: null, delegatedFrom: null })) }];
  ve();
  await screen.findByText("Người lập");
  expect(document.querySelector(".qtd__ket span")?.textContent).toContain(`Kẹt 0 phút${doan}. Người duyệt đã bị khóa tài khoản.`);
  ket = null;
  cacBuoc = [];
});
