// Luồng không có bước nào: đầu trang phải nói cùng một điều với danh sách (Không cần duyệt).
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const goi = vi.hoisted(() => ({ flow: vi.fn(), luu: vi.fn() }));
vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "t", user: { id: 1 } }) }));
vi.mock("../../../api/duyet", async (goc) => ({
  ...(await goc<typeof import("../../../api/duyet")>()),
  duyetApi: {
    flow: goi.flow, saveFlow: goi.luu,
    types: () => Promise.resolve([{ type: "don_mua_hang", title: "Đơn mua hàng", subsystem: "Thu mua" }]),
    fields: () => Promise.resolve([]), roleHolders: () => Promise.resolve({}), units: () => Promise.resolve([]),
    users: () => Promise.resolve([]), suggestions: () => Promise.resolve([]), options: () => Promise.resolve([]),
  },
}));

import { TrangLuong } from "./TrangLuong";

const buoc = {
  id: "a", kind: "step", title: "Duyệt", who: [{ kind: "user", userIds: ["1"] }], decide: "one", returnTo: "end",
  resubmit: "restart", whenEmpty: "error", allowAdd: false, allowTransfer: false, next: "end",
  remindAfterHours: null, dueAfterHours: null, onOverdue: "escalate",
};
const luong = (coBuoc: boolean) => ({
  flowId: 1, active: true, version: 2, refs: { users: { "1": "Lan" }, units: {}, goneUsers: [] },
  graph: {
    schema: 2,
    nodes: [{ id: "start", kind: "start", next: coBuoc ? "a" : "end" }, ...(coBuoc ? [buoc] : []), { id: "end", kind: "end" }],
  },
});
const ve = () => render(
  <TrangLuong loai="don_mua_hang" suaDuoc muc="so-do" onMuc={vi.fn()} onVe={vi.fn()} />);
const gat = () => screen.findByRole("switch", { name: /cần duyệt/i });

beforeEach(() => { goi.flow.mockReset(); goi.luu.mockReset().mockResolvedValue({ version: 3 }); });
afterEach(cleanup);
Element.prototype.scrollIntoView = vi.fn();

describe("luồng chưa có bước nào", () => {
  it("công tắc tắt, chữ Không cần duyệt, có câu giải thích, không khoe Không có lỗi", async () => {
    goi.flow.mockResolvedValue(luong(false));
    ve();
    expect((await gat()).getAttribute("aria-checked")).toBe("false");
    expect((await gat()).textContent).toBe("Không cần duyệt");
    expect(screen.getByText(/gửi là chốt luôn/)).toBeTruthy();
    expect(screen.queryByText("Không có lỗi")).toBeNull();
  });

  it("bật công tắc là thêm luôn bước đầu tiên, thành Cần duyệt", async () => {
    goi.flow.mockResolvedValue(luong(false));
    ve();
    fireEvent.click(await gat());
    expect((await gat()).getAttribute("aria-checked")).toBe("true");
    expect((await gat()).textContent).toBe("Cần duyệt");
    expect(screen.queryByText(/gửi là chốt luôn/)).toBeNull();
    expect(screen.getByText(/Đã sửa/)).toBeTruthy();
  });

  it("bỏ hết bước rồi lưu thì hỏi lại trước", async () => {
    goi.flow.mockResolvedValue(luong(true));
    ve();
    await gat();
    fireEvent.keyDown(document.body, { key: "s", ctrlKey: true });
    expect(goi.luu).not.toHaveBeenCalled();
    // chọn bước rồi xóa bằng phím
    fireEvent.click(document.querySelector('[data-nut="a"] button, [data-nut="a"]')!);
    fireEvent.keyDown(document.body, { key: "Delete" });
    expect((await gat()).textContent).toBe("Không cần duyệt");
    fireEvent.click(screen.getByRole("button", { name: "Lưu luồng" }));
    expect(goi.luu).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Lưu không có bước" }));
    await waitFor(() => expect(goi.luu).toHaveBeenCalledTimes(1));
  });
});
