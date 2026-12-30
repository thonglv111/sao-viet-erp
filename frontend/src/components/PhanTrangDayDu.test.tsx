import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { PhanTrangDayDu } from "./PhanTrangDayDu";

describe("PhanTrangDayDu", () => {
  // KCS cắt 30 dòng/trang — không nằm trong [15, 25, 50, 100]. Ô chọn mà thiếu số đang dùng thì
  // trình duyệt lặng lẽ hiện "15", người dùng tưởng đang xem 15 dòng.
  it("giữ cỡ trang lạ trong ô chọn", () => {
    render(<PhanTrangDayDu trang={1} size={30} tong={90} soDong={30} onTrang={vi.fn()} onSize={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Dòng/trang" }).textContent).toContain("30");
  });

  it("ô Dòng/trang là ô chọn của phần mềm, không phải ô gốc của trình duyệt", () => {
    const onSize = vi.fn();
    const { container } = render(<PhanTrangDayDu trang={1} size={25} tong={80} soDong={25} onTrang={vi.fn()} onSize={onSize} />);
    expect(container.querySelector("select")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Dòng/trang" }));
    fireEvent.mouseDown(screen.getByRole("option", { name: "50" }));
    expect(onSize).toHaveBeenCalledWith(50);
  });

  it("in ghi chú sau dòng thông tin", () => {
    render(
      <PhanTrangDayDu trang={1} size={25} tong={3} soDong={3} onTrang={vi.fn()}
        ghiChu="duyệt hàng loạt chỉ áp cho trang đang xem" />,
    );
    expect(screen.getByText("duyệt hàng loạt chỉ áp cho trang đang xem")).toBeTruthy();
  });
});
