import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Dong, DongViec } from "../../api/hopThu";
import { ghiViecDaXong } from "../../components/duyet/HoanDuyet";
import { SU_KIEN_HOP_THU } from "../../lib/demHopThu";
import { moHopThu } from "../../lib/moHopThu";
import { HopThuPage } from "./HopThuPage";

const api = vi.hoisted(() => ({
  ds: vi.fn(),
  dem: vi.fn(),
  motDong: vi.fn(),
  daDoc: vi.fn(() => Promise.resolve()),
  daDocNgay: vi.fn(() => Promise.resolve()),
  daDocHet: vi.fn(() => Promise.resolve()),
  chuaDoc: vi.fn(() => Promise.resolve()),
  dongHang: vi.fn(() => Promise.resolve({ items: [] })),
  xemTruocDuyet: vi.fn(),
  tienTrinh: vi.fn(() => Promise.resolve([])),
  uyQuyen: vi.fn(() => Promise.resolve([])),
}));
vi.mock("../../api/hopThu", () => ({ hopThuApi: api }));
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t", user: { id: 1 } }) }));

const viec = (n: number, them: Partial<DongViec> = {}): DongViec => ({
  key: `task:${n}`, kind: "task", at: "2026-12-24T08:00:00+07:00", day: "2026-12-24",
  title: `Đơn mua hàng PMH${n} chờ bạn duyệt`, sub: "Giấy Bãi Bằng", unread: true, noticeIds: [`moi:${n}`], count: 1,
  amount: 1000 * n, dueAt: null, overdue: false, taskId: String(n), taskKind: "approve", status: "pending",
  type: "don_mua_hang", typeTitle: "Đơn mua hàng", recordId: String(n), number: `PMH${n}`, party: null, submitter: null,
  ...them,
});
const trang = (items: Dong[]) => ({ items, nextCursor: null, types: [] });

beforeEach(() => {
  vi.clearAllMocks();
  api.dem.mockResolvedValue({ total: 2, pending: 2, overdue: 0, unread: 2, unreadTasks: [] });
  api.ds.mockResolvedValue(trang([viec(1), viec(2)]));
});

describe("Hộp thư", () => {
  it("còn việc chờ thì mở tab Cần duyệt, hết danh sách thì nói Đã hết.", async () => {
    render(<HopThuPage onMo={vi.fn()} />);
    expect(await screen.findByText("Đã hết.")).toBeTruthy();
    expect(api.ds.mock.calls[0]![1]).toMatchObject({ tab: "todo" });
    expect(screen.getByRole("tab", { name: /Cần duyệt/ }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByText("1.000 đ")).toBeTruthy();
  });

  it("tick nhiều: nói trước đơn nào không duyệt được một lượt và không đếm nó", async () => {
    api.xemTruocDuyet.mockResolvedValue({
      blocked: [{ taskId: "2", number: "PMH2", typeTitle: "Đơn mua hàng", reason: "Bước này bắt ghi ý kiến." }],
    });
    render(<HopThuPage onMo={vi.fn()} />);
    fireEvent.click(await screen.findByRole("checkbox", { name: /PMH1/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: /PMH2/ }));
    fireEvent.click(screen.getByRole("button", { name: "Duyệt 2 đơn" }));
    const hop = await screen.findByRole("dialog");
    expect(within(hop).getByText("Bước này bắt ghi ý kiến.")).toBeTruthy();
    expect(within(hop).getByRole("button", { name: "Duyệt 1 đơn" })).toBeTruthy();
  });

  it("vừa từ chối xong: dòng nói Đã từ chối, hết chữ chờ duyệt và hết nút duyệt nhanh", async () => {
    api.ds.mockResolvedValue(trang([viec(905, { returnTo: "end" })]));
    render(<HopThuPage onMo={vi.fn()} />);
    await screen.findByText("Đã hết.");
    expect(screen.getByLabelText(/^Duyệt Đơn mua hàng PMH905/)).toBeTruthy();
    act(() => ghiViecDaXong(["905"], "reject"));
    expect(screen.getByText("Đã từ chối")).toBeTruthy();
    expect(screen.getByText("Đơn mua hàng PMH905")).toBeTruthy();
    expect(screen.queryByLabelText(/^Duyệt Đơn mua hàng PMH905/)).toBeNull();
  });

  it.each([
    ["danh sách nạp lại theo tin mới", () => window.dispatchEvent(new Event(SU_KIEN_HOP_THU))],
    ["cửa sổ lấy lại tiêu điểm", () => window.dispatchEvent(new Event("focus"))],
  ])("nút duyệt nhanh đang mờ được hỏi lại khi %s", async (_ten, baoTin) => {
    const khoa = { taskId: "1", number: "PMH1", typeTitle: "Đơn mua hàng", reason: "Kỳ lương đã khóa.", input: false };
    api.xemTruocDuyet.mockResolvedValue({ blocked: [khoa] });
    render(<HopThuPage onMo={vi.fn()} />);
    const nut = () => screen.getByLabelText(/^Duyệt Đơn mua hàng PMH1/) as HTMLButtonElement;
    await waitFor(() => expect(nut().disabled).toBe(true));
    api.xemTruocDuyet.mockResolvedValue({ blocked: [] });
    act(() => { baoTin(); });
    await waitFor(() => expect(nut().disabled).toBe(false), { timeout: 3000 });
    api.xemTruocDuyet.mockResolvedValue({ blocked: [khoa] });
    act(() => { baoTin(); });
    await waitFor(() => expect(nut().disabled).toBe(true), { timeout: 3000 });
  });

  it("hai đơn cùng người khác nhau ở câu mô tả, cả trên dòng lẫn trong hộp duyệt nhiều đơn", async () => {
    api.ds.mockResolvedValue(trang([viec(1, { note: "Chấm vào ngày 02/03/2027" }),
      viec(2, { note: "Chấm ra ngày 02/03/2027" })]));
    api.xemTruocDuyet.mockResolvedValue({
      blocked: [{ taskId: "2", number: "PMH2", typeTitle: "Đơn mua hàng", reason: "Bước này bắt ghi ý kiến." }],
    });
    render(<HopThuPage onMo={vi.fn()} />);
    expect(await screen.findByText("Chấm vào ngày 02/03/2027")).toBeTruthy();
    fireEvent.click(screen.getByRole("checkbox", { name: /PMH1/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: /PMH2/ }));
    fireEvent.click(screen.getByRole("button", { name: "Duyệt 2 đơn" }));
    const hop = within(await screen.findByRole("dialog"));
    expect(hop.getByText("Chấm vào ngày 02/03/2027")).toBeTruthy();
    expect(hop.getByText("Chấm ra ngày 02/03/2027")).toBeTruthy();
  });

  it("phím J chọn dòng và đánh dấu đã đọc", async () => {
    render(<HopThuPage onMo={vi.fn()} />);
    await screen.findByText("Đã hết.");
    fireEvent.keyDown(window, { key: "j" });
    await waitFor(() => expect(api.daDoc).toHaveBeenCalledWith("t", ["moi:1"]));
  });

  it("phím U đảo đọc và chưa đọc, ngăn đang mở không tự đọc lại", async () => {
    render(<HopThuPage onMo={vi.fn()} />);
    await screen.findByText("Đã hết.");
    fireEvent.keyDown(window, { key: "j" });
    await waitFor(() => expect(api.daDoc).toHaveBeenCalledTimes(1));
    fireEvent.keyDown(window, { key: "u" });
    await waitFor(() => expect(api.chuaDoc).toHaveBeenCalledWith("t", ["moi:1"]));
    expect(api.daDoc).toHaveBeenCalledTimes(1);
    fireEvent.keyDown(window, { key: "u" });
    await waitFor(() => expect(api.daDoc).toHaveBeenCalledTimes(2));
  });

  it("trống và lỗi nói rõ bằng chữ", async () => {
    api.ds.mockResolvedValueOnce(trang([]));
    const { unmount } = render(<HopThuPage onMo={vi.fn()} />);
    expect(await screen.findByText("Hết việc chờ bạn xử lý")).toBeTruthy();
    unmount();
    api.ds.mockRejectedValueOnce(new Error("Máy chủ không trả lời."));
    render(<HopThuPage onMo={vi.fn()} />);
    expect(await screen.findByText("Không tải được hộp thư")).toBeTruthy();
  });

  it("đường dẫn ?man=hop-thu&viec=… mở đúng việc đã có người quyết, gọi một lần rồi gỡ khỏi đường dẫn", async () => {
    window.history.replaceState(null, "", "/?man=hop-thu&viec=9");
    api.motDong.mockResolvedValue(viec(9, { status: "notNeeded", title: "Đơn mua hàng PMH9" }));
    render(<HopThuPage onMo={vi.fn()} />);
    await waitFor(() => expect(screen.getByRole("tab", { name: /Đã xử lý/ }).getAttribute("aria-selected")).toBe("true"));
    expect(api.motDong).toHaveBeenCalledTimes(1);
    expect(api.motDong.mock.calls[0]![1]).toEqual({ viec: "9", tin: undefined });
    await waitFor(() => expect(api.daDoc).toHaveBeenCalledWith("t", ["moi:9"]));
    // Tab đang đứng được ghi vào địa chỉ; còn `viec` thì đã gỡ.
    await waitFor(() => expect(window.location.search).toBe("?man=hop-thu&muc=done"));
  });

  it("đang ở Hộp thư mà bấm chuông thì vẫn mở đúng việc", async () => {
    api.motDong.mockResolvedValue(viec(2));
    render(<HopThuPage onMo={vi.fn()} />);
    await screen.findByText("Đã hết.");
    moHopThu({ viec: "2" });
    await waitFor(() => expect(api.daDoc).toHaveBeenCalledWith("t", ["moi:2"]));
  });
});

const tin = (khoa: string, them: Record<string, unknown> = {}): Dong => ({
  key: `notice:${khoa}`, kind: "notice", at: "2026-12-24T08:00:00+07:00", day: "2026-12-24", title: `Tin ${khoa}`,
  sub: "Lý do: hết hàng", unread: true, noticeIds: [khoa], count: 1, event: null,
  target: { kenh: "kho", params: {} }, ...them,
} as unknown as Dong);

describe("Hộp thư trên điện thoại", () => {
  beforeEach(() => {
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: true, media: q, addEventListener() {}, removeEventListener() {} }));
    return () => { vi.unstubAllGlobals(); };
  });

  it.each([["bảng tin cũ", "cu:12"], ["bảng tin mới", "moi:12"]])(
    "tin %s bấm dòng là vào chứng từ, nên có nút Xem nội dung để xoá hay đánh dấu chưa đọc",
    async (_loai, id) => {
      api.ds.mockResolvedValue(trang([tin(id)]));
      render(<HopThuPage onMo={vi.fn()} />);
      fireEvent.click(await screen.findByRole("button", { name: `Xem nội dung Tin ${id}` }));
      expect(await screen.findByRole("heading", { name: `Tin ${id}` })).toBeTruthy();
    },
  );

  it("tin không có đích thì không cần nút: bấm dòng đã mở nội dung", async () => {
    api.ds.mockResolvedValue(trang([tin("cu:13", { target: { kenh: null, params: {} } })]));
    render(<HopThuPage onMo={vi.fn()} />);
    await screen.findByText("Tin cu:13");
    expect(screen.queryByRole("button", { name: /^Xem nội dung/ })).toBeNull();
  });
});
