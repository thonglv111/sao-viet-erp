// Bước đang không ra người duyệt: nhắc trên thẻ, ở ngăn cấu hình bước và ở tab Trạng thái.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const goi = vi.hoisted(() => ({ flow: vi.fn(), luu: vi.fn(), thieu: vi.fn() }));
vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "t", user: { id: 1 } }) }));
vi.mock("../../../api/duyet", async (goc) => ({
  ...(await goc<typeof import("../../../api/duyet")>()),
  duyetApi: {
    flow: goi.flow, saveFlow: goi.luu, vacancies: goi.thieu,
    states: () => Promise.resolve({ states: [{ key: "pending", label: "Chờ duyệt", tone: "warning" }], moves: [], cho_duyet: "pending" }),
    types: () => Promise.resolve([{ type: "don_mua_hang", title: "Đơn mua hàng", subsystem: "Thu mua" }]),
    fields: () => Promise.resolve([]), roleHolders: () => Promise.resolve({}), units: () => Promise.resolve([]),
    users: () => Promise.resolve([]), suggestions: () => Promise.resolve([]), options: () => Promise.resolve([]),
  },
}));

import { TrangLuong } from "./TrangLuong";

const buoc = {
  id: "a", kind: "step", title: "Duyệt", who: [{ kind: "user", userIds: ["1"] }], decide: "one", returnTo: "end",
  resubmit: "restart", whenEmpty: "error", allowAdd: false, allowTransfer: false, next: "end",
  remindAfterHours: null, dueAfterHours: 24, onOverdue: "escalate",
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

beforeEach(() => { goi.thieu.mockReset().mockResolvedValue([]); goi.flow.mockReset(); goi.luu.mockReset().mockResolvedValue({ version: 3 }); });
afterEach(cleanup);
Element.prototype.scrollIntoView = vi.fn();

const CAU = "Tổ In chưa có trưởng đơn vị. Khai ở màn Phòng ban.";
const thieu = (skip = false) => [{ node: "a", title: "Duyệt", skip, message: CAU }];
const the = () => document.querySelector('[data-nut="a"]')!;

describe("bước không ra người duyệt", () => {
  it("nhắc trên thẻ bước và trong ngăn cấu hình, không khoá nút Lưu", async () => {
    goi.flow.mockResolvedValue(luong(true));
    goi.thieu.mockResolvedValue(thieu());
    ve();
    expect(await screen.findByText(CAU)).toBeTruthy();
    expect(the().textContent).toContain(CAU);
    fireEvent.click(the());
    expect(screen.getByRole("region", { name: "Duyệt" }).textContent).toContain(CAU);
    expect(goi.thieu).toHaveBeenCalledWith("t", "don_mua_hang", expect.objectContaining({ schema: 2 }));
  });

  it("bước đặt bỏ qua thì không tô như lỗi", async () => {
    goi.flow.mockResolvedValue(luong(true));
    goi.thieu.mockResolvedValue(thieu(true));
    ve();
    expect((await screen.findByText(CAU)).className).toContain("is-bo-qua");
    expect(the().querySelector(".is-loi")).toBeNull();
  });

  it("tab Trạng thái nhắc ở đầu cột, kèm tên bước", async () => {
    goi.flow.mockResolvedValue(luong(true));
    goi.thieu.mockResolvedValue(thieu());
    render(<TrangLuong loai="don_mua_hang" suaDuoc muc="trang-thai" onMuc={vi.fn()} onVe={vi.fn()} />);
    expect(await screen.findByText(`Bước Duyệt: ${CAU}`)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Ai duyệt: xem Luồng duyệt" })).toBeTruthy();
  });
});
