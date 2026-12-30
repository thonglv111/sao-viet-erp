import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { DaiHangToiDau, type BuocDai } from "./DaiHangToiDau";

const buoc = (bai: BuocDai["bai"]): BuocDai[] => [
  { key: "1", ten: "In offset", phu: ["Tổ in"], trangThai: null, bai },
];

describe("DaiHangToiDau · bước in ghép bài", () => {
  it("có quyền xem Bài ghép: mã bài là nút, bấm mở đúng bài", () => {
    const mo = vi.fn();
    render(<DaiHangToiDau cau="Hàng đang ở In offset" buoc={buoc({ ma: "GB26-0001", mo })} />);
    fireEvent.click(screen.getByRole("button", { name: "in ghép bài GB26-0001" }));
    expect(mo).toHaveBeenCalledTimes(1);
  });

  it("không có quyền xem Bài ghép: chỉ có chữ, không có nút", () => {
    render(<DaiHangToiDau cau="Hàng đang ở In offset" buoc={buoc({ ma: "GB26-0001" })} />);
    expect(screen.getByText("in ghép bài GB26-0001")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });
});
