import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { viecDuocGiaoApi, type DuongViec, type ViecDuocGiao } from "../../api/viecDuocGiao";
import { moDeLam } from "./lamViec";
import { NganViecGiao } from "./NganViecGiao";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const KHONG = { create: false, giveBack: false, dispatch: false, selfAssign: false, split: false, claim: false, takeBack: false };
const item: ViecDuocGiao["item"] = {
  id: 7, step: "dat_mua", title: "Đặt mua", status: "assigned", queue: null,
  unit: { id: 3, title: "Thu mua" }, assignee: { id: 2, name: "Hùng" }, assignedBy: { id: 1, name: "Thanh" },
  source: { type: "yeu_cau_mua_hang", id: 5, number: "YCMH-1" }, target: { type: "don_mua_hang", module: "thu_mua" },
  arrivedAt: null, assignedAt: null, doneAt: null, dueAt: null, overdue: false,
  summary: { party: null, goods: [], goodsCount: 0, left: null, uom: null, amount: null },
};
const duong: DuongViec = {
  source: { submitter: { id: 4, name: "Lan" }, approvers: ["Giám đốc"], approvedAt: null },
  mode: "dispatch", returned: { by: { id: 8, name: "Trả Lại" }, reason: "thiếu giá", at: "2026-12-25T01:00:00+00:00" },
  next: [{ title: "Nhận hàng", unit: "Kho", mode: "pool" }],
};

function dung(viec: Partial<ViecDuocGiao["item"]>, actions: Partial<ViecDuocGiao["actions"]>) {
  const xem = vi.spyOn(viecDuocGiaoApi, "xem").mockResolvedValue(
    { item: { ...item, ...viec }, lines: [], history: [], actions: { ...KHONG, ...actions } });
  vi.spyOn(viecDuocGiaoApi, "duong").mockResolvedValue(duong);
  vi.spyOn(viecDuocGiaoApi, "nguoiDeChia").mockResolvedValue(
    { people: [{ id: 8, name: "Trả Lại", open: 0 }, { id: 9, name: "Bận", open: 3 }, { id: 10, name: "Nguyễn Lan", open: 1 }] });
  const dong = vi.fn();
  const mo = vi.fn();
  render(<NganViecGiao token="t" viecId={7} toiId={1} onDong={dong} onMo={mo} />);
  return { xem, dong, mo };
}

it("người làm thấy đường đi, trả lại qua hộp thoại, trả xong thì đóng ngăn", async () => {
  const tra = vi.spyOn(viecDuocGiaoApi, "traLai").mockResolvedValue({});
  const { dong, mo } = dung({}, { create: true, giveBack: true });

  fireEvent.click(await screen.findByRole("button", { name: "Đặt mua" }));
  expect(mo).toHaveBeenCalledWith("mua-hang", { deLam: true });
  expect(screen.getByText("Đã duyệt bởi Giám đốc")).toBeTruthy();
  expect(screen.getByText("Lý do: thiếu giá")).toBeTruthy();
  expect(screen.getByText("Có đơn mua hàng thì việc nhận hàng về")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Người làm" })).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: "Trả lại" }));
  const hop = screen.getByRole("dialog", { name: "Trả lại việc" });
  const gui = hop.querySelector(".cdlg__foot button:last-child") as HTMLButtonElement;
  expect(gui.disabled).toBe(true);
  fireEvent.change(screen.getByRole("textbox"), { target: { value: " thiếu báo giá " } });
  fireEvent.click(gui);
  await waitFor(() => expect(tra).toHaveBeenCalledWith("t", 7, "thiếu báo giá"));
  await waitFor(() => expect(dong).toHaveBeenCalled());
});

it("người chia được gợi ý người ít việc nhất, bỏ người vừa trả lại, chia xong thì đóng", async () => {
  const chia = vi.spyOn(viecDuocGiaoApi, "chia").mockResolvedValue({});
  const { dong } = dung({ status: "queued", queue: "dispatch", assignee: null }, { dispatch: true, selfAssign: true });

  fireEvent.click(await screen.findByRole("button", { name: "Chia cho Lan" }));
  await waitFor(() => expect(chia).toHaveBeenCalledWith("t", 7, 10));
  await waitFor(() => expect(dong).toHaveBeenCalled());
});

it("nhận việc thì giữ ngăn và chỉ đọc lại một lần", async () => {
  vi.spyOn(viecDuocGiaoApi, "nhan").mockResolvedValue({});
  const { dong, xem } = dung({ status: "queued", queue: "pool", assignee: null }, { claim: true });

  fireEvent.click(await screen.findByRole("button", { name: "Nhận việc" }));
  await waitFor(() => expect(xem).toHaveBeenCalledTimes(2));
  await new Promise((r) => setTimeout(r, 20));
  expect(xem).toHaveBeenCalledTimes(2);
  expect(dong).not.toHaveBeenCalled();
});

it("khâu lạ thì không có chỗ để làm", () => {
  expect(moDeLam("khong_co", { type: "bao_gia", id: 1, number: "BG-1" })).toBeNull();
});

// Nút chính của ngăn nói cùng một chữ với nút trên dòng ở bảng việc (`chuNut`), đủ mười khâu.
const MUOI_KHAU: [string, string, string, Partial<ViecDuocGiao["item"]["summary"]>, ("nhap" | "xuat")?][] = [
  ["lap_don_ban", "Lập đơn bán", "Lập đơn", {}],
  ["lap_lenh_sx", "Lập lệnh sản xuất", "Mở lệnh", {}],
  ["lap_phieu_giao", "Lập phiếu giao hàng", "Lập phiếu giao", {}],
  ["lap_hoa_don_ban", "Lập hóa đơn bán", "Lập hóa đơn", {}],
  ["dat_mua", "Đặt mua", "Đặt mua", {}],
  ["nhan_hang", "Nhận hàng", "Nhận hàng", {}],
  ["ghi_hoa_don_mua", "Ghi hóa đơn mua", "Ghi hóa đơn", {}],
  ["lap_phieu_kho", "Lập phiếu kho", "Nhập kho", {}, "nhap"],
  ["lap_phieu_thu", "Lập phiếu thu", "Lập phiếu thu", {}],
  ["lap_phieu_chi", "Lập phiếu chi", "Lập phiếu chi", {}],
  ["lap_phieu_giao", "Lập phiếu giao hàng", "Làm tiếp", { drafts: [{ id: 1, number: "PGH-1" }] }],
  ["lap_phieu_giao", "Lập phiếu giao hàng", "Giao nốt", { done: 5 }],
  ["dat_mua", "Đặt mua", "Đặt hàng", { toOrder: true }],
];

it.each(MUOI_KHAU)("khâu %s (%s): nút làm ghi %s", async (step, title, chu, summary, direction) => {
  dung({ step, title, source: { ...item.source, direction }, summary: { ...item.summary, drafts: [], ...summary } },
    { create: true });
  const nut = await screen.findByRole("button", { name: chu });
  expect(nut.className).toContain("btn--accent");
});

it("việc đã xong: đầu ngăn ghi số đã làm, không ghi số còn lại bằng không", async () => {
  dung({ status: "done", summary: { ...item.summary, goods: ["Hộp bánh"], goodsCount: 1, left: 0, done: 50, uom: "hop" } }, {});
  expect(await screen.findByText("Đã làm 50 hop")).toBeTruthy();
  expect(screen.queryByText("0 hop")).toBeNull();
});

it("việc đóng do người không giữ việc làm xong: ngăn vẫn ghi ai làm và lúc nào, không có nút thao tác", async () => {
  dung({ status: "done", assignee: null, doneAt: "2026-12-23T03:00:00Z", doneBy: { id: 9, name: "Ngô Hồng Phúc" } }, {});
  expect(await screen.findByText("Ngô Hồng Phúc")).toBeTruthy();
  expect(screen.getByText(/Đã xong lúc/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Nhận việc|Trả lại|Thu lại|Chia/ })).toBeNull();
});
