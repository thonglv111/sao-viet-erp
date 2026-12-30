import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { BuocTrenDuong, NhiemVuTrenDuong, VongTrenDuong } from "../../api/duyet";
import { nhacHopThu } from "../../lib/demHopThu";
import { cauNguoiKhac, chipDuyet } from "./duongDi";
import { ChipDuyet, NutDuyetChungTu, useDuyetChungTu } from "./NutDuyetChungTu";

const api = vi.hoisted(() => ({ authed: vi.fn() }));
vi.mock("../../api/client", async (goc) => ({ ...(await goc<typeof import("../../api/client")>()), authed: api.authed }));

const PHUC = { id: "2", name: "Ngô Hồng Phúc" };
const LOAN = { id: "4", name: "Phan Kim Loan" };
const viec = (taskId: string, nguoi: typeof PHUC, them: Partial<NhiemVuTrenDuong> = {}): NhiemVuTrenDuong => ({
  taskId, pass: 1, assignee: nguoi, kind: "original", parentId: null, addedBy: null, delegatedFrom: null,
  status: "pending", auto: null, comment: null, dueAt: null, decidedAt: null, createdAt: "", ...them,
});
const vong = (tasks: NhiemVuTrenDuong[], status = "running"): VongTrenDuong => ({
  runId: "r", round: 1, flowTitle: null, flowVersion: 1, status, submitter: { id: "1", name: "Dương Quỳnh Trang" },
  submittedAt: "2026-12-24T10:00:00Z", endedAt: null, currentLevel: 0, active: status === "running" ? [0] : [],
  levels: [{
    index: 0, key: "s", node: "s", after: [], title: "Kho duyệt", status: "active", skipReason: null, pass: 1,
    groups: [{ index: 0, title: null, mode: "one", quorum: null, status: "open", members: [PHUC, LOAN] }], tasks,
  } as BuocTrenDuong],
  message: null, returned: null, changes: null, graph: null, route: null,
});

describe("chipDuyet", () => {
  it("nói đúng ai đang giữ việc", () => {
    const v = vong([viec("1", PHUC), viec("2", LOAN)]);
    expect(chipDuyet(v, null)?.chu).toBe("Chờ Ngô Hồng Phúc và Phan Kim Loan duyệt");
    expect(chipDuyet(v, { kind: "original" })?.chu).toBe("Chờ bạn duyệt");
    expect(chipDuyet(v, { kind: "original" }, true)?.chu).toBe("Bạn đã duyệt");
    expect(chipDuyet(vong([], "returned"), null)?.chu).toBe("Bị trả lại");
    expect(chipDuyet(undefined, null)).toBeNull();
  });
});

describe("cauNguoiKhac", () => {
  const xong = { status: "approved", decidedAt: "2026-12-24T11:00:00Z" };
  it("người khác quyết trước thì nói tên họ, chính mình thì im", () => {
    expect(cauNguoiKhac(vong([viec("1", PHUC, { status: "cancelled" }), viec("2", LOAN, xong)]), "1"))
      .toBe("Phan Kim Loan đã duyệt bước này.");
    expect(cauNguoiKhac(vong([viec("1", PHUC, xong)]), "1")).toBe("");
    expect(cauNguoiKhac(vong([viec("1", PHUC)]), "1")).toBe("");
  });
});

/** Máy chủ giả: đổi `may` rồi báo tín hiệu "duyet" như SSE. */
let may: { taskId: string | null; canWithdraw: boolean; tasks: NhiemVuTrenDuong[] };
function traLoi(url: string) {
  if (url.endsWith("/summary")) return { hasRuns: true, taskId: may.taskId, canWithdraw: may.canWithdraw };
  if (url.endsWith("/road")) return { rounds: [vong(may.tasks)], work: [], pending: [], next: [] };
  return {
    taskId: may.taskId, type: "don_mua_hang", typeTitle: "Đơn mua hàng", number: "DMH-1", kind: "original", level: null,
    submitter: null, returnTargets: [], inputs: [],
    actions: { approve: true, reject: true, answer: false, consult: false, addAfter: false, addWith: false, transfer: false },
  };
}

function Ngan() {
  const duyet = useDuyetChungTu("t", "don_mua_hang", 1);
  return (<><ChipDuyet duyet={duyet} /><NutDuyetChungTu duyet={duyet} /></>);
}

describe("NutDuyetChungTu", () => {
  beforeEach(() => {
    api.authed.mockImplementation((url: string) => Promise.resolve(traLoi(url)));
  });

  it("người giữ việc thấy nút; người khác quyết trước thì nút mất và có câu nói ai", async () => {
    may = { taskId: "1", canWithdraw: false, tasks: [viec("1", PHUC), viec("2", LOAN)] };
    render(<Ngan />);
    expect(await screen.findByRole("button", { name: "Duyệt" })).toBeTruthy();
    expect(screen.getByText("Chờ bạn duyệt")).toBeTruthy();
    may = {
      taskId: null, canWithdraw: false,
      tasks: [viec("1", PHUC, { status: "cancelled" }),
        viec("2", LOAN, { status: "approved", decidedAt: "2026-12-24T11:00:00Z" })],
    };
    act(() => nhacHopThu());
    expect(await screen.findByText("Phan Kim Loan đã duyệt bước này.", {}, { timeout: 3000 })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Duyệt" })).toBeNull();
  });

  it("bấm Duyệt thì cụm nút biến hẳn, chỉ còn chip và thanh Hoàn tác", async () => {
    may = { taskId: "9", canWithdraw: false, tasks: [viec("9", PHUC)] };
    render(<Ngan />);
    fireEvent.click(await screen.findByRole("button", { name: "Duyệt" }));
    expect(await screen.findByText("Bạn đã duyệt")).toBeTruthy();
    expect(screen.queryByRole("group", { name: "Quyết định của bạn" })).toBeNull();
    expect(screen.queryByText(/vẫn hoàn tác/)).toBeNull();
    fireEvent.click(await screen.findByRole("button", { name: "Hoàn tác" }));
    expect(await screen.findByRole("button", { name: "Duyệt" })).toBeTruthy();
  });

  it("người gửi chỉ có Rút lại; người ngoài chỉ có chip", async () => {
    may = { taskId: null, canWithdraw: true, tasks: [viec("1", PHUC)] };
    const { unmount } = render(<Ngan />);
    expect(await screen.findByRole("button", { name: "Rút lại" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Duyệt" })).toBeNull();
    unmount();
    may = { taskId: null, canWithdraw: false, tasks: [viec("1", PHUC)] };
    render(<Ngan />);
    expect(await screen.findByText("Chờ Ngô Hồng Phúc duyệt")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });
});
