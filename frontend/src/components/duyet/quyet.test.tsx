import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../../api/client";
import type { VongDuyet } from "../../api/duyet";
import { duyetViecApi, type ChiTietViec } from "../../api/duyetViec";
import { hopThuApi } from "../../api/hopThu";
import { SU_KIEN_TOAST } from "../../lib/toastNoi";
import { chuDauTen } from "./ChuoiNguoi";
import { oTuVong } from "./DaiQuaAi";
import { chuTrangThaiViec } from "../../pages/hop-thu/chu";
import { CHO_HOAN_TAC_MS, duyetSau5Giay, guiHetKhiRoi, hoanTac } from "./HoanDuyet";
import { HopDuyetNhieu } from "./HopDuyetNhieu";
import { ThanhQuyet } from "./ThanhQuyet";

const viec = (them: Partial<ChiTietViec> = {}): ChiTietViec => ({
  taskId: "1", runId: "9", type: "don_mua_hang", typeTitle: "Đơn mua hàng", round: 1,
  submitter: { id: "5", name: "Dương Quỳnh Trang" }, submittedAt: "2026-12-24T10:00:00Z",
  delegatedFrom: null, addedBy: null, decidedAt: null, recordId: "3", number: "PMH-0003", kind: "original",
  status: "pending", comment: null, dueAt: null,
  level: { index: 0, title: "Giám đốc duyệt", returnTo: "submitter", allowAdd: true, allowTransfer: true, requireComment: false },
  actions: { approve: true, reject: true, answer: false, consult: true, addAfter: true, addWith: true, transfer: true },
  returnTargets: [], inputs: [],
  summary: { title: "Đơn mua hàng", number: "PMH-0003", party: null, amount: null, columns: [], rows: [], moreRows: 0, facts: [], open: null },
  ...them,
});

let toast: string[] = [];
const ghiToast = (e: Event) => toast.push((e as CustomEvent<{ text: string }>).detail.text);

beforeEach(() => {
  toast = [];
  window.addEventListener(SU_KIEN_TOAST, ghiToast);
});
afterEach(() => {
  cleanup();
  window.removeEventListener(SU_KIEN_TOAST, ghiToast);
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("ảnh và dải", () => {
  it("lấy chữ đầu hai từ cuối", () => {
    expect(chuDauTen("Đỗ Tiến Đạt")).toBe("TĐ");
    expect(chuDauTen("Admin")).toBe("A");
    expect(chuDauTen(null)).toBe("?");
  });

  it("dựng ô từ một vòng duyệt, bỏ bước bị bỏ qua", () => {
    const buoc = (node: string, status: string, tasks: unknown[], members: unknown[]) => ({
      index: 0, key: node, node, after: [], title: node, status, skipReason: null, pass: 1,
      groups: [{ index: 0, title: null, mode: "one", quorum: null, status: "open", members }], tasks,
    });
    const nguoi = (id: string, name: string) => ({ id, name });
    const vong = {
      runId: "1", round: 1, flowTitle: null, flowVersion: 1, status: "running", submitter: nguoi("1", "Trang"),
      submittedAt: "2026-12-24T10:00:00Z", endedAt: null, currentLevel: 1, active: [1],
      levels: [
        buoc("Kế toán trưởng duyệt", "passed",
          [{ pass: 1, kind: "original", status: "approved", assignee: nguoi("2", "Hà"), decidedAt: "2026-12-24T10:05:00Z" }],
          [nguoi("2", "Hà")]),
        buoc("Bỏ qua", "skipped", [], []),
        buoc("Giám đốc duyệt", "active",
          [{ pass: 1, kind: "original", status: "pending", assignee: nguoi("3", "Hưng"), decidedAt: null }],
          [nguoi("3", "Hưng"), nguoi("4", "Phúc")]),
      ],
    } as unknown as VongDuyet;
    const o = oTuVong(vong, new Date("2026-12-24T12:00:00Z"));
    expect(o.map((x) => x.nhan)).toEqual(["Người lập", "Kế toán trưởng duyệt", "Giám đốc duyệt"]);
    expect(o.map((x) => x.trang)).toEqual(["done", "done", "current"]);
    expect(o[1]!.chu).toMatch(/^Duyệt \d\d:\d\d$/);
    expect(o[2]!.chu).toBe("Đang chờ");
  });

  it("bị từ chối thì ô ghi Từ chối, còn quay về mới là Trả lại", () => {
    const vong = (status: string) => ({
      status, submitter: null, submittedAt: "2026-12-24T10:00:00Z",
      levels: [{ key: "b", title: "Giám đốc duyệt", status: "rejected", pass: 1,
        groups: [{ members: [] }], tasks: [{ pass: 1, kind: "original", status: "rejected", assignee: null, decidedAt: null }] }],
    }) as unknown as VongDuyet;
    const chu = (status: string, loai = "") => oTuVong(vong(status), new Date(), loai)[1]!.chu;
    expect(chu("rejected")).toBe("Từ chối");
    expect(chu("returned")).toBe("Trả lại");
    expect(chu("running")).toBe("Trả lại");
    expect(chu("rejected", "huy_nghi_phep")).toBe("Giữ nguyên đơn");
    expect(chuTrangThaiViec("rejected", "chinh_cong", "end")!.chu).toBe("Đã từ chối");
    expect(chuTrangThaiViec("rejected", "chinh_cong", "submitter")!.chu).toBe("Đã trả lại");
    expect(chuTrangThaiViec("rejected", "huy_nghi_phep", "end")!.chu).toBe("Đã giữ nguyên đơn");
    expect(chuTrangThaiViec("approved", "chinh_cong", "end")!.chu).toBe("Đã duyệt");
  });
});

describe("duyệt chờ 5 giây", () => {
  it("hoàn tác thì không gửi gì; hết giờ thì gửi một lần", async () => {
    vi.useFakeTimers();
    const lam = vi.spyOn(duyetViecApi, "lam").mockResolvedValue({ status: "approved" });
    act(() => duyetSau5Giay("t", [{ taskId: "11", tieuDe: "Đơn A" }]));
    expect(document.body.textContent).toContain("Đã duyệt Đơn A");
    fireEvent.click(screen.getByRole("button", { name: "Hoàn tác" }));
    await act(async () => { await vi.advanceTimersByTimeAsync(CHO_HOAN_TAC_MS + 10); });
    expect(lam).not.toHaveBeenCalled();

    act(() => duyetSau5Giay("t", [{ taskId: "11", tieuDe: "Đơn A", yKien: "ok" }]));
    await act(async () => { await vi.advanceTimersByTimeAsync(CHO_HOAN_TAC_MS + 10); });
    expect(lam).toHaveBeenCalledTimes(1);
    expect(lam).toHaveBeenCalledWith("t", "11", "approve", { comment: "ok", inputs: undefined });
    act(() => hoanTac(999));
  });

  it("nhiều việc đi một lượt, việc hỏng nói tên người đã quyết", async () => {
    vi.useFakeTimers();
    const nhieu = vi.spyOn(duyetViecApi, "nhieu")
      .mockResolvedValue({ done: ["21"], failed: [{ taskId: "22", message: "Trần Quốc Hưng đã quyết việc này." }] });
    vi.spyOn(hopThuApi, "ketQuaViec").mockRejectedValue(new ApiError("Không có việc này.", 404));
    act(() => duyetSau5Giay("t", [{ taskId: "21", tieuDe: "Đơn B" }, { taskId: "22", tieuDe: "Đơn C" }]));
    await act(async () => { await vi.advanceTimersByTimeAsync(CHO_HOAN_TAC_MS + 10); });
    expect(nhieu).toHaveBeenCalledWith("t", ["21", "22"]);
    expect(document.body.textContent).toContain("Không duyệt được Đơn CTrần Quốc Hưng đã quyết việc này.");
  });

  it("rời trang thì gửi ngay", () => {
    vi.useFakeTimers();
    const roi = vi.spyOn(duyetViecApi, "guiKhiRoi").mockImplementation(() => {});
    const lam = vi.spyOn(duyetViecApi, "lam").mockResolvedValue({ status: "approved" });
    act(() => duyetSau5Giay("t", [{ taskId: "31", tieuDe: "Đơn D" }]));
    act(() => guiHetKhiRoi());
    expect(roi).toHaveBeenCalledWith("t", "31", { comment: undefined, inputs: undefined });
    vi.advanceTimersByTime(CHO_HOAN_TAC_MS + 10);
    expect(lam).not.toHaveBeenCalled();
  });
});

describe("thanh quyết", () => {
  it("chỉ hiện nút của người giữ việc", () => {
    const { container } = render(<ThanhQuyet token="t" viec={viec({
      actions: { approve: false, reject: false, answer: false, consult: false, addAfter: false, addWith: false, transfer: false },
    })} />);
    expect(container.innerHTML).toBe("");
  });

  it("nút Thêm có đủ bốn mục", () => {
    render(<ThanhQuyet token="t" viec={viec()} />);
    fireEvent.click(screen.getByRole("button", { name: "Thêm" }));
    expect(screen.getAllByRole("menuitem").map((m) => m.textContent)).toEqual([
      "Xin ý kiến", "Thêm người duyệt sau tôi", "Thêm người duyệt cùng tôi", "Chuyển cho người khác",
    ]);
  });

  it("bước bắt ghi ý kiến thì chưa ghi là chưa duyệt", () => {
    vi.useFakeTimers();
    const onDuyet = vi.fn();
    render(<ThanhQuyet token="t" onDuyet={onDuyet} viec={viec({
      taskId: "41", level: { index: 0, title: "B", returnTo: "submitter", allowAdd: false, allowTransfer: false, requireComment: true },
    })} />);
    fireEvent.click(screen.getByRole("button", { name: "Duyệt" }));
    expect(screen.getByText("Bước này bắt ghi ý kiến khi duyệt.")).toBeTruthy();
    expect(onDuyet).not.toHaveBeenCalled();
    fireEvent.change(screen.getByRole("textbox", { name: "Ý kiến" }), { target: { value: "đồng ý" } });
    fireEvent.click(screen.getByRole("button", { name: "Duyệt" }));
    expect(onDuyet).toHaveBeenCalledWith(false);
    // Thanh Hoàn tác nói thay: chân không còn gì để bấm, cũng không lặp câu.
    expect(screen.queryByRole("group", { name: "Quyết định của bạn" })).toBeNull();
  });

  it("bước cần nhiều người thì hộp Từ chối nói đơn chưa dừng", () => {
    render(<ThanhQuyet token="t" viec={viec({ level: { index: 0, title: "B", returnTo: "end", allowAdd: false,
      allowTransfer: false, requireComment: false, quorum: 2, rejectEnds: false } })} />);
    fireEvent.click(screen.getByRole("button", { name: "Từ chối" }));
    expect(screen.getByText("Bước này cần 2 người đồng ý. Còn người khác quyết được nên đơn chưa dừng.")).toBeTruthy();
  });

  it("trả lại phải ghi lý do, người khác quyết trước thì báo tên", async () => {
    const lam = vi.spyOn(duyetViecApi, "lam").mockRejectedValue(
      new ApiError("Lê Thị Thanh đã quyết việc này.", 409, { code: "TASK_NOT_PENDING" }),
    );
    vi.spyOn(hopThuApi, "ketQuaViec").mockResolvedValue(
      { status: "notNeeded", action: "approved", by: "Lê Thị Thanh", byMe: false, at: null });
    const doi = vi.fn();
    render(<ThanhQuyet token="t" viec={viec({ taskId: "51" })} dong={[{ id: "7", ten: "Giấy C300" }]} onThayDoi={doi} />);
    fireEvent.click(screen.getByRole("button", { name: "Trả lại" }));
    const gui = () => fireEvent.click(screen.getByRole("button", { name: "Trả lại cho Dương Quỳnh Trang" }));
    // Chưa ghi lý do thì nút mờ, bấm không gửi.
    expect((screen.getByRole("button", { name: "Trả lại cho Dương Quỳnh Trang" }) as HTMLButtonElement).disabled).toBe(true);
    gui();
    expect(lam).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.change(screen.getByRole("textbox", { name: /Vì sao/ }), { target: { value: "sai giá" } });
    await act(async () => { gui(); });
    expect(lam).toHaveBeenCalledWith("t", "51", "reject", { reason: "sai giá", lineIds: ["7"] });
    // Hộp vẫn mở cùng lý do đã gõ, và nói ai đã quyết.
    expect(screen.getByText("Lê Thị Thanh đã duyệt việc này.")).toBeTruthy();
    expect((screen.getByRole("textbox", { name: /Vì sao/ }) as HTMLTextAreaElement).value).toBe("sai giá");
    expect(doi).toHaveBeenCalled();
  });
});

describe("biết trước là máy chủ sẽ chặn", () => {
  it("khóa Duyệt, giữ câu lý do, Từ chối vẫn bấm được", () => {
    render(<ThanhQuyet token="t" coViecKe viec={viec({ approveWarning: "Bạn chưa có ô Sửa lương." })} />);
    expect(screen.getByText("Bạn chưa có ô Sửa lương.")).toBeTruthy();
    for (const nut of screen.getAllByRole("button", { name: /^Duyệt/ })) expect((nut as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Trả lại" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("hộp duyệt nhiều đếm theo câu máy chủ trả", () => {
    const nhac = (taskId: string) => ({ taskId, note: "Ghi lỗi: NV quên chấm", message: "đơn chỉnh công sẽ ghi lỗi." });
    render(<HopDuyetNhieu onDong={() => {}} onDuyet={() => {}} hop={{
      viec: [{ taskId: "1", ten: "A", amount: null }, { taskId: "2", ten: "B", amount: null }], vuong: [], canhBao: [nhac("1"), nhac("2")],
    }} />);
    expect(screen.getByRole("alert").textContent).toBe("2 đơn chỉnh công sẽ ghi lỗi.");
    expect(screen.getAllByText("Ghi lỗi: NV quên chấm")).toHaveLength(2);
  });
});

describe("máy chủ đã nhận mà màn chưa đọc lại", () => {
  const nut = (ten: string) => screen.queryByRole("button", { name: ten });

  it("duyệt: hết 5 giây, gửi xong, nút không hiện lại", async () => {
    vi.useFakeTimers();
    vi.spyOn(duyetViecApi, "lam").mockResolvedValue({ status: "approved" });
    render(<ThanhQuyet token="t" viec={viec({ taskId: "901" })} />);
    fireEvent.click(screen.getByRole("button", { name: "Duyệt" }));
    await act(async () => { await vi.advanceTimersByTimeAsync(CHO_HOAN_TAC_MS + 10); });
    expect(nut("Duyệt")).toBeNull();
    expect(nut("Trả lại")).toBeNull();
  });

  it("hoàn tác thì nút trở lại", () => {
    vi.useFakeTimers();
    render(<ThanhQuyet token="t" viec={viec({ taskId: "904" })} />);
    fireEvent.click(screen.getByRole("button", { name: "Duyệt" }));
    expect(nut("Duyệt")).toBeNull();
    // Thanh Hoàn tác là của chung cả tệp test: nút cuối là của lần bấm này.
    act(() => { fireEvent.click(screen.getAllByRole("button", { name: "Hoàn tác" }).at(-1)!); });
    expect(nut("Duyệt")).not.toBeNull();
  });

  it("duyệt hỏng thì nút trở lại", async () => {
    vi.useFakeTimers();
    vi.spyOn(duyetViecApi, "lam").mockRejectedValue(new ApiError("Máy chủ lỗi.", 500));
    render(<ThanhQuyet token="t" viec={viec({ taskId: "902" })} />);
    fireEvent.click(screen.getByRole("button", { name: "Duyệt" }));
    await act(async () => { await vi.advanceTimersByTimeAsync(CHO_HOAN_TAC_MS + 10); });
    expect(nut("Duyệt")).not.toBeNull();
  });

  it("trả lại: máy chủ trả lời xong thì không còn nút quyết", async () => {
    vi.spyOn(duyetViecApi, "lam").mockResolvedValue({ status: "returned" });
    render(<ThanhQuyet token="t" viec={viec({ taskId: "903" })} />);
    fireEvent.click(screen.getByRole("button", { name: "Trả lại" }));
    const hop = screen.getByRole("dialog");
    fireEvent.change(hop.querySelector("textarea")!, { target: { value: "Sai giờ" } });
    await act(async () => { fireEvent.click(within(hop).getByRole("button", { name: /^Trả lại/ })); });
    expect(nut("Duyệt")).toBeNull();
    expect(nut("Trả lại")).toBeNull();
  });
});
