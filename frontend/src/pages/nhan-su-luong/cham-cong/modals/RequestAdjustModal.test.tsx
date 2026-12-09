import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { AdjustQuota, TimesheetDay } from "../../../../api/client";

const gui = vi.hoisted(() => vi.fn());
vi.mock("../../../../api/client", async (goc) => ({
  ...(await goc<typeof import("../../../../api/client")>()),
  api: { attendance: { createAdjustRequest: gui } },
}));

import { RequestAdjustModal } from "./RequestAdjustModal";

const NGAY = "2026-12-08";
const han = (sua: Partial<AdjustQuota> = {}): AdjustQuota =>
  ({ year: 2026, month: 12, limit: 5, used: 0, remaining: 5, days: [], ...sua }) as AdjustQuota;

function mo(day?: Partial<TimesheetDay>, quota: AdjustQuota | null = han()) {
  const onClose = vi.fn();
  const onSaved = vi.fn();
  render(
    <RequestAdjustModal token="t" date={NGAY} day={day as TimesheetDay | undefined} quota={quota}
      onClose={onClose} onSaved={onSaved} />,
  );
  return { onClose, onSaved };
}
const chon = (ten: string) => screen.getByRole("button", { name: ten });
const goGio = (ten: string, gio: string) => {
  const o = screen.getByRole("textbox", { name: ten });
  fireEvent.change(o, { target: { value: gio } });
  fireEvent.blur(o);
};
const bamGui = () => fireEvent.click(chon("Gửi nhân sự duyệt"));

beforeEach(() => {
  gui.mockReset();
  gui.mockResolvedValue({});
});

describe("Xin chỉnh công", () => {
  it("nói hôm đó đã chấm gì và chọn sẵn lượt còn thiếu", () => {
    mo({ first_in: "07:58", last_out: null });
    expect(screen.getByText("Thứ Ba 08/12/2026")).toBeTruthy();
    expect(screen.getByText("Bạn đã chấm vào 07:58, chưa chấm ra.")).toBeTruthy();
    expect(chon("Chấm ra").getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByText("Tháng 12 bạn còn xin được 5 ngày.")).toBeTruthy();
  });

  it("chưa chấm lượt nào thì xin cả hai, gửi hai yêu cầu", async () => {
    const { onSaved } = mo();
    goGio("Giờ vào", "0800");
    goGio("Giờ ra", "1700");
    fireEvent.click(chon("Quên chấm"));
    bamGui();
    await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(1));
    expect(gui.mock.calls.map((c) => c[1])).toEqual([
      { date: NGAY, check_type: "in", suggested_time: "08:00", suggested_next_day: false, reason: "Quên chấm" },
      { date: NGAY, check_type: "out", suggested_time: "17:00", suggested_next_day: false, reason: "Quên chấm" },
    ]);
  });

  it("lượt ra gửi lỗi thì chỉ còn xin lượt ra, đóng hộp vẫn tải lại", async () => {
    gui.mockResolvedValueOnce({}).mockRejectedValueOnce(new Error("Mất mạng"));
    const { onSaved, onClose } = mo();
    fireEvent.click(chon("Quên chấm"));
    bamGui();
    expect((await screen.findByRole("alert")).textContent).toContain("Đã gửi yêu cầu chấm vào.");
    expect(chon("Chấm ra").getAttribute("aria-pressed")).toBe("true");
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onSaved).toHaveBeenCalledTimes(1);
    expect(onClose).not.toHaveBeenCalled();
  });

  it("chỉ hỏi sáng hôm sau khi giờ ra rơi vào buổi sáng", async () => {
    const { onSaved } = mo({ first_in: "22:00", last_out: null });
    goGio("Giờ ra", "1700");
    expect(screen.queryByRole("checkbox")).toBeNull();
    goGio("Giờ ra", "0600");
    fireEvent.click(screen.getByRole("checkbox", { name: "06:00 là sáng hôm sau, Thứ Tư 09/12/2026" }));
    fireEvent.click(chon("Quên chấm"));
    bamGui();
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(gui.mock.calls[0][1]).toMatchObject({ suggested_time: "06:00", suggested_next_day: true });
  });

  it("thiếu lý do thì báo ngay dưới ô, không gửi", () => {
    mo();
    bamGui();
    expect(screen.getByText("Bạn chưa ghi lý do.")).toBeTruthy();
    expect(gui).not.toHaveBeenCalled();
  });

  it("hết lượt của tháng thì khoá nút gửi", () => {
    mo(undefined, han({ used: 5, remaining: 0 }));
    expect((chon("Gửi nhân sự duyệt") as HTMLButtonElement).disabled).toBe(true);
  });

  it("hạn mức của tháng khác không khoá nút", () => {
    mo(undefined, han({ month: 11, used: 5, remaining: 0 }));
    expect((chon("Gửi nhân sự duyệt") as HTMLButtonElement).disabled).toBe(false);
  });
});
