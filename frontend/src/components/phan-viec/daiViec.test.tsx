import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { viecDuocGiaoApi, type DuongViec, type ViecDuocGiao } from "../../api/viecDuocGiao";
import { DaiViec, NutTraViec, useViecTrenPhieu } from "./DaiViec";
import { moDeLam } from "./lamViec";

const quyenXem = vi.hoisted(() => ({ co: true }));
vi.mock("../../auth/permissions", async (goc) => ({
  ...(await goc<typeof import("../../auth/permissions")>()),
  useCan: () => () => quyenXem.co,
}));

afterEach(() => {
  cleanup();
  quyenXem.co = true;
  vi.restoreAllMocks();
  window.history.replaceState(null, "", "/");
});

const KHONG = { create: false, giveBack: false, dispatch: false, selfAssign: false, split: false, claim: false, takeBack: false };
const item: ViecDuocGiao["item"] = {
  id: 7, step: "lap_don_ban", title: "Lập đơn hàng bán", status: "assigned", queue: null,
  unit: { id: 3, title: "Kinh doanh" }, assignee: { id: 2, name: "Phúc" }, assignedBy: { id: 1, name: "Trang" },
  source: { type: "bao_gia", id: 5, number: "BG-1" }, target: { type: "don_hang_ban", module: "don_hang_ban" },
  arrivedAt: null, assignedAt: null, doneAt: null, dueAt: null, overdue: false,
  summary: { party: null, goods: [], goodsCount: 0, left: null, uom: null, amount: null },
};
const duong: DuongViec = {
  source: {
    submitter: { id: 4, name: "Lan" }, approvers: ["Đạt", "Hà"], approvedAt: null,
    made: { id: 4, name: "Lan", kind: "submit", at: "2026-12-20T02:00:00Z" },
    approvals: [{ id: 5, name: "Đạt", at: "2026-12-21T02:00:00Z" }, { id: 6, name: "Hà", at: "2026-12-22T02:00:00Z" }],
  },
  mode: "dispatch", returned: null, next: [{ title: "Lập lệnh sản xuất", unit: "Kế hoạch", mode: "pool" }],
};

/** Mỗi mốc của chuỗi: hai dòng chữ. */
const moc = () => Array.from(document.querySelectorAll(".dv__moc"))
  .map((m) => [m.querySelector(".dv__ten")!.textContent, m.querySelector(".dv__duoi")!.textContent]);

function Thu({ toiId = 2, onXong = vi.fn(), onMo = vi.fn() }: {
  toiId?: number; onXong?: () => void; onMo?: (nav: string, params?: Record<string, unknown>) => void;
}) {
  const v = useViecTrenPhieu("t", "don-hang-ban", 7);
  return (
    <>
      <DaiViec viec={v} toiId={toiId} onMo={onMo} />
      <NutTraViec token="t" viec={v} onXong={onXong} />
    </>
  );
}

function dung(viec: Partial<ViecDuocGiao["item"]> = {}, giveBack = true, sua: Partial<DuongViec["source"]> = {}) {
  vi.spyOn(viecDuocGiaoApi, "xem").mockResolvedValue(
    { item: { ...item, ...viec }, lines: [], history: [], actions: { ...KHONG, create: giveBack, giveBack } });
  vi.spyOn(viecDuocGiaoApi, "duong").mockResolvedValue({ ...duong, source: { ...duong.source, ...sua } });
}

it("chuỗi người theo đúng thứ tự: lập, từng người duyệt, giao, làm, bộ phận nhận tiếp", async () => {
  dung({ assignedAt: "2026-12-23T02:26:00Z" });
  render(<Thu />);
  await screen.findByText("Phúc");
  expect(moc()).toEqual([
    ["Lan", "Lập báo giá"],
    ["Đạt", "Duyệt 21/12/2026"],
    ["Hà", "Duyệt 22/12/2026"],
    ["Trang", expect.stringMatching(/^Giao 09:26 23\/12\/2026$/)],
    ["Phúc", "Lập đơn hàng bán"],
    ["Kế hoạch", "Lập lệnh sản xuất"],
  ]);
  const ds = document.querySelectorAll(".dv__moc");
  expect(ds[4]!.classList.contains("is-nay")).toBe(true);
  expect(ds[4]!.querySelector(".dy-anh")).toBeTruthy();
  expect(ds[5]!.querySelector(".dy-anh")).toBeNull();
  expect(window.location.search).toContain("workItem=7");
});

it.each([
  ["máy giao", { assignedBy: null }],
  ["tự nhận", { assignedBy: { id: 2, name: "Phúc" } }],
] as const)("%s thì không có mốc người giao", async (_ten, viec) => {
  dung(viec as Partial<ViecDuocGiao["item"]>);
  render(<Thu />);
  await screen.findByText("Lập đơn hàng bán");
  expect(moc().map((m) => m[0])).toEqual(["Lan", "Đạt", "Hà", "Phúc", "Kế hoạch"]);
});

it("đơn không qua duyệt thì mốc đầu là người chốt đơn", async () => {
  dung({ source: { type: "don_hang_ban", id: 9, number: "DH001" } }, true,
    { made: { id: 4, name: "Lan", kind: "confirm", at: "2026-12-20T02:00:00Z" }, approvals: [] });
  render(<Thu />);
  await screen.findByText("Phúc");
  expect(moc()[0]).toEqual(["Lan", "Chốt đơn 20/12/2026"]);
});

it("việc ghi hóa đơn mua thì mốc đầu là người nhận hàng", async () => {
  dung({ source: { type: "dot_nhan_hang", id: 9, number: "PMH26-0009" } }, true,
    { made: { id: 4, name: "Lan", kind: "receive", at: "2026-12-20T02:00:00Z" }, approvals: [] });
  render(<Thu />);
  await screen.findByText("Phúc");
  expect(moc()[0]).toEqual(["Lan", "Nhận hàng"]);
});

it.each([
  ["Xem quy trình", { type: "bao_gia", id: 5, number: "BG-1" }, "bao-gia", { openQuoteId: 5, quyTrinh: true }],
  ["Xem đơn hàng bán", { type: "don_hang_ban", id: 9, number: "DH001" }, "don-hang-ban", { openOrderId: 9 }],
])("nút %s mở chứng từ nguồn", async (chu, source, nav, params) => {
  dung({ source });
  const mo = vi.fn();
  render(<Thu onMo={mo} />);
  fireEvent.click(await screen.findByRole("button", { name: chu }));
  expect(mo).toHaveBeenCalledWith(nav, params);
});

it.each([
  [{ status: "done" }, "Việc này đã xong."],
  [{ status: "cancelled" }, "Việc này đã hủy."],
  [{ status: "queued", assignee: null }, "Việc này không còn của bạn"],
] as const)("việc %o thì nói rõ, không còn nút trả lại", async (viec, chu) => {
  dung(viec as Partial<ViecDuocGiao["item"]>, false);
  render(<Thu />);
  expect(await screen.findByText(chu, { exact: false })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Trả lại việc" })).toBeNull();
  expect(document.querySelector(".dv__moc.is-nay")).toBeNull();
});

it("trả lại việc bắt ghi lý do", async () => {
  dung();
  const tra = vi.spyOn(viecDuocGiaoApi, "traLai").mockResolvedValue({});
  const xong = vi.fn();
  render(<Thu onXong={xong} />);
  fireEvent.click(await screen.findByRole("button", { name: "Trả lại việc" }));
  const hop = screen.getByRole("dialog", { name: "Trả lại việc" });
  const gui = hop.querySelector(".cdlg__foot button:last-child") as HTMLButtonElement;
  expect(gui.disabled).toBe(true);
  fireEvent.change(screen.getByRole("textbox"), { target: { value: " thiếu giá " } });
  fireEvent.click(gui);
  await waitFor(() => expect(tra).toHaveBeenCalledWith("t", 7, "thiếu giá"));
  await waitFor(() => expect(xong).toHaveBeenCalled());
});

it("khâu đã điền sẵn được thì nút làm mang theo dấu để màn đích nhận việc", () => {
  const n = { type: "bao_gia", id: 1, number: "BG-1" };
  expect(moDeLam("lap_don_ban", n)).toEqual({ nav: "don-hang-ban", params: { deLam: true } });
  expect(moDeLam("lap_lenh_sx", n)).toEqual({ nav: "ke-hoach-sx", params: { deLam: true } });
  expect(moDeLam("lap_phieu_giao", n))
    .toEqual({ nav: "phieu-giao-hang", params: { deLam: true, lapTuDon: n.id } });
  expect(moDeLam("lap_hoa_don_ban", n)).toEqual({ nav: "ke-toan-hoa-don-ban", params: { deLam: true } });
  expect(moDeLam("lap_phieu_kho", n)).toEqual({ nav: "kho-main", params: { deLam: true } });
  expect(moDeLam("lap_phieu_thu", n)).toEqual({ nav: "ke-toan-phieu-thu", params: { deLam: true } });
  expect(moDeLam("dat_mua", n)).toEqual({ nav: "mua-hang", params: { deLam: true } });
  expect(moDeLam("lap_phieu_chi", n)).toEqual({ nav: "ke-toan-phieu-chi", params: { deLam: true } });
});

it("không có quyền xem chứng từ nguồn thì không có nút mở (bấm vào chỉ gặp màn cấm)", async () => {
  quyenXem.co = false;
  dung();
  render(<Thu />);
  await screen.findByText("Phúc");
  expect(screen.queryByRole("button", { name: /^Xem/ })).toBeNull();
});

it("chứng từ không ghi ngày chốt thì mốc chỉ nói Chốt đơn, không in gạch", async () => {
  dung({}, true, { made: { id: 4, name: "Lan", kind: "confirm", at: null } as unknown as DuongViec["source"]["made"] });
  render(<Thu />);
  await screen.findByText("Phúc");
  expect(moc()[0]).toEqual(["Lan", "Chốt đơn"]);
});

it("người vừa tự làm xong thì không bị báo, chuỗi chỉ sang bộ phận nhận tiếp", async () => {
  dung({ status: "done", doneAt: "2026-12-23T03:00:00Z", doneBy: { id: 2, name: "Phúc" } }, false);
  render(<Thu />);
  await screen.findByText("Phúc");
  expect(document.querySelector(".dv__het")).toBeNull();
  expect(document.querySelector(".is-nay")).toBeNull();
  expect(moc().at(-1)).toEqual(["Kế hoạch", "Lập lệnh sản xuất"]);
});

it("người khác đã làm xong trước thì nói rõ ai, lúc nào", async () => {
  dung({ status: "done", doneAt: "2026-12-23T03:00:00Z", doneBy: { id: 9, name: "Ngô Hồng Phúc" } }, false);
  render(<Thu />);
  expect(await screen.findByText("Ngô Hồng Phúc đã làm xong việc này lúc 10:00 23/12/2026. Không cần lập nữa."))
    .toBeInTheDocument();
});
