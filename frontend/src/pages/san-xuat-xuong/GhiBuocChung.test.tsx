// Bước chạy chung của bài ghép (16/12/2026): ghi nhiều đợt vẫn được, chỉ hỏi một câu khi tổng cả bài vượt kế hoạch.
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { GhiSanLuongTaiCho } from "./HopGhiSanLuongXuong";
import type { HanhDongXuong } from "./useHanhDongXuong";

function dung(chung: { daGhi: number; keHoach: number | null } | null) {
  const ghi = vi.fn().mockResolvedValue({ ketQua: [] });
  const hd = { busy: false, ghiSanLuong: ghi } as unknown as HanhDongXuong;
  render(<GhiSanLuongTaiCho congViecId={1} donVi="to_in" conGhi={null} chung={chung} hd={hd} onDaGhi={() => {}} />);
  return ghi;
}
async function go(so: string) {
  await userEvent.type(screen.getByLabelText("Số tốt"), so);
  await userEvent.click(screen.getByRole("button", { name: /Ghi sản lượng/ }));
}

describe("Ghi sản lượng ở bước chạy chung", () => {
  it("tổng chưa vượt kế hoạch của bài thì ghi luôn, không hỏi", async () => {
    const ghi = dung({ daGhi: 100, keHoach: 400 });
    await go("200");
    await waitFor(() => expect(ghi).toHaveBeenCalledTimes(1));
    expect(screen.queryByText("Ghi vượt số kế hoạch của bài?")).toBeNull();
  });

  it("vượt kế hoạch của bài thì hỏi, nêu đủ ba số, chỉ ghi khi xác nhận", async () => {
    const ghi = dung({ daGhi: 300, keHoach: 400 });
    await go("200");
    expect(await screen.findByText("Ghi vượt số kế hoạch của bài?")).toBeTruthy();
    expect(screen.getByText(/Cả bài đã ghi 300/)).toBeTruthy();
    expect(screen.getByText(/thành 500/)).toBeTruthy();
    expect(screen.getByText(/kế hoạch của bài là 400/)).toBeTruthy();
    expect(ghi).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Vẫn ghi" }));
    await waitFor(() => expect(ghi).toHaveBeenCalledTimes(1));
  });

  it("bước riêng của lệnh không hỏi gì", async () => {
    const ghi = dung(null);
    await go("999999");
    await waitFor(() => expect(ghi).toHaveBeenCalledTimes(1));
  });
});
