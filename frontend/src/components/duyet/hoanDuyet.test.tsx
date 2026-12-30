// Lần duyệt không được mất im lặng và không được gửi hai lần: mất mạng, người khác quyết trước, duyệt nhiều
// hỏng một phần, đóng trang.
import { act, cleanup, fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../../api/client";
import { duyetViecApi } from "../../api/duyetViec";
import { hopThuApi, type KetQuaViec } from "../../api/hopThu";
import { CHO_HOAN_TAC_MS, baoChuaGui, boQua, duyetSau5Giay, guiHetKhiRoi, khoiPhucDuyet } from "./HoanDuyet";

/** Token giả, chỉ cần đọc được chủ. */
const TOKEN = `x.${btoa(JSON.stringify({ sub: "7" }))}.y`;
const ket = (them: Partial<KetQuaViec> = {}): KetQuaViec =>
  ({ status: "pending", action: null, by: null, byMe: false, at: null, ...them });
const chu = () => document.body.textContent ?? "";
const troi = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

beforeEach(() => {
  vi.useFakeTimers();
  localStorage.clear();
});
afterEach(async () => {
  for (const id of ["1", "2", "3", "4", "5"]) await act(async () => boQua(id));
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("duyệt chờ gửi", () => {
  it("mất mạng thì nói chưa gửi được, Thử lại gửi đúng một lần nữa", async () => {
    const lam = vi.spyOn(duyetViecApi, "lam")
      .mockRejectedValueOnce(new ApiError("Không kết nối được máy chủ.", 0))
      .mockResolvedValue({ status: "approved" });
    act(() => duyetSau5Giay(TOKEN, [{ taskId: "1", tieuDe: "Đơn A", yKien: "Ổn" }]));
    await troi(CHO_HOAN_TAC_MS + 10);
    expect(chu()).toContain("Chưa gửi được duyệt Đơn A");
    expect(chu()).toContain("Ý kiến bạn đã ghi: Ổn");
    expect(localStorage.getItem("svn:duyet-cho")).toContain("Đơn A");

    fireEvent.click(screen.getByRole("button", { name: "Thử lại" }));
    await troi(10);
    expect(lam).toHaveBeenCalledTimes(2);
    expect(lam.mock.calls[1]![3]).toMatchObject({ comment: "Ổn" });
    expect(chu()).not.toContain("Chưa gửi được");
    expect(localStorage.getItem("svn:duyet-cho")).toBeNull();
  });

  it("mạng đứt từ lúc bấm thì có Thử lại; lỗi nghiệp vụ thì không nhận", () => {
    let nhan = false;
    act(() => { nhan = baoChuaGui(TOKEN, { taskId: "1", tieuDe: "Đơn A" }, new ApiError("Mất mạng.", 0)); });
    expect(nhan).toBe(true);
    expect(chu()).toContain("Chưa gửi được duyệt Đơn A");
    expect(baoChuaGui(TOKEN, { taskId: "2", tieuDe: "Đơn B" }, new ApiError("Không được.", 409))).toBe(false);
  });

  it("hết phiên thì người bấm biết là chưa gửi", async () => {
    vi.spyOn(duyetViecApi, "lam").mockRejectedValue(new ApiError("Unauthorized", 401));
    act(() => duyetSau5Giay(TOKEN, [{ taskId: "1", tieuDe: "Đơn A" }]));
    await troi(CHO_HOAN_TAC_MS + 10);
    expect(chu()).toContain("Phiên đăng nhập đã hết hạn");
  });

  it("duyệt nhiều hỏng một đơn: nói rõ đơn nào, ai quyết lúc nào; đơn còn lại qua", async () => {
    vi.spyOn(duyetViecApi, "nhieu").mockResolvedValue({
      done: ["1", "3"], failed: [{ taskId: "2", message: "Trang đã quyết việc này." }],
    });
    vi.spyOn(hopThuApi, "ketQuaViec").mockResolvedValue(
      ket({ status: "notNeeded", action: "rejected", by: "Lê Thị Thanh", at: "2026-12-25T02:12:00Z" }));
    act(() => duyetSau5Giay(TOKEN, [1, 2, 3].map((i) => ({ taskId: `${i}`, tieuDe: `Đơn ${i}` }))));
    await troi(CHO_HOAN_TAC_MS + 10);
    expect(chu()).toMatch(/Không duyệt được Đơn 2Lê Thị Thanh đã trả lại việc này lúc \d\d:\d\d ngày 25\/12\./);
    expect(chu()).not.toContain("Không duyệt được Đơn 1");
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
  });

  it("gửi lại một việc chính mình đã duyệt thì coi là xong, không báo lỗi", async () => {
    vi.spyOn(duyetViecApi, "lam").mockRejectedValue(
      new ApiError("Đã quyết việc này.", 409, { code: "TASK_NOT_PENDING" }));
    vi.spyOn(hopThuApi, "ketQuaViec").mockResolvedValue(
      ket({ status: "approved", action: "approved", by: "Tôi", byMe: true }));
    act(() => duyetSau5Giay(TOKEN, [{ taskId: "1", tieuDe: "Đơn A" }]));
    await troi(CHO_HOAN_TAC_MS + 10);
    expect(chu()).not.toContain("Không duyệt được");
  });

  it("đóng trang: gửi một lần; mở lại, máy chủ đã nhận thì im, chưa nhận thì cho Thử lại", async () => {
    const roi = vi.spyOn(duyetViecApi, "guiKhiRoi").mockImplementation(() => {});
    const lam = vi.spyOn(duyetViecApi, "lam");
    act(() => duyetSau5Giay(TOKEN, [{ taskId: "4", tieuDe: "Đơn D" }]));
    act(() => duyetSau5Giay(TOKEN, [{ taskId: "5", tieuDe: "Đơn E" }]));
    act(() => { guiHetKhiRoi(); guiHetKhiRoi(); });
    await troi(CHO_HOAN_TAC_MS + 10);
    expect(roi).toHaveBeenCalledTimes(2);
    expect(lam).not.toHaveBeenCalled();

    vi.spyOn(hopThuApi, "ketQuaViec").mockImplementation(async (_t, id) =>
      id === "4" ? ket({ status: "approved", action: "approved", by: "Tôi", byMe: true }) : ket());
    act(() => { khoiPhucDuyet(TOKEN); });
    await troi(3100);
    expect(chu()).not.toContain("Đơn D");
    expect(chu()).toContain("Chưa gửi được duyệt Đơn E");
  });
});
