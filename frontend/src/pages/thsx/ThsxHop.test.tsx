import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import { LoiGhiContext, ThsxHop } from "./ThsxHop";

function ve(p: Partial<Parameters<typeof ThsxHop>[0]> = {}) {
  const onDong = vi.fn();
  const onChinh = vi.fn();
  const onPhimTat = vi.fn();
  render(
    <ThsxHop tieuDe="Ghi sản lượng" phuDe="Cắt tờ của LSX26-0004" nutChinh="Ghi sản lượng" phimTat="Ctrl + Enter để ghi"
      onDong={onDong} onChinh={onChinh} onPhimTat={onPhimTat} {...p}>
      <input aria-label="Số lượng" />
    </ThsxHop>,
  );
  return { onDong, onChinh, onPhimTat };
}

describe("ThsxHop", () => {
  it("có tiêu đề, phụ đề, gắn nhãn hộp bằng tiêu đề", () => {
    ve();
    expect(screen.getByRole("dialog", { name: "Ghi sản lượng" })).toBeInTheDocument();
    expect(screen.getByText("Cắt tờ của LSX26-0004")).toBeInTheDocument();
    expect(screen.getByText("Ctrl + Enter để ghi")).toBeInTheDocument();
  });

  it("Esc đóng, trừ khi đang gửi", () => {
    const { onDong } = ve();
    fireEvent.keyDown(screen.getByLabelText("Số lượng"), { key: "Escape" });
    expect(onDong).toHaveBeenCalledTimes(1);
  });

  it("Ctrl+Enter gọi phím tắt khi nút chính không khoá", () => {
    const { onPhimTat } = ve();
    fireEvent.keyDown(screen.getByLabelText("Số lượng"), { key: "Enter", ctrlKey: true });
    expect(onPhimTat).toHaveBeenCalledTimes(1);
  });

  it("nút chính khoá thì disabled và Ctrl+Enter không gọi", () => {
    const { onPhimTat, onChinh } = ve({ nutChinhKhoa: true });
    const nut = screen.getByRole("button", { name: "Ghi sản lượng" });
    expect(nut).toBeDisabled();
    fireEvent.keyDown(screen.getByLabelText("Số lượng"), { key: "Enter", ctrlKey: true });
    fireEvent.click(nut);
    expect(onPhimTat).not.toHaveBeenCalled();
    expect(onChinh).not.toHaveBeenCalled();
  });

  it("đang gửi: Esc không đóng, có câu lỗi thì hiện", () => {
    const { onDong } = ve({ dangGui: true, loi: "Mất kết nối" });
    fireEvent.keyDown(screen.getByLabelText("Số lượng"), { key: "Escape" });
    expect(onDong).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("Mất kết nối");
  });

  it("câu máy chủ từ chối hiện trong hộp, còn tới khi sửa ô hoặc bấm trong thân hộp", () => {
    const xoa = vi.fn();
    render(
      <LoiGhiContext.Provider value={{ loi: "Công đoạn chưa có đơn vị sản lượng", xoa }}>
        <ThsxHop tieuDe="Ghi sản lượng" nutChinh="Ghi sản lượng" onDong={vi.fn()} onChinh={vi.fn()}>
          <input aria-label="Số lượng" />
          <button type="button">+10</button>
        </ThsxHop>
      </LoiGhiContext.Provider>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Công đoạn chưa có đơn vị sản lượng");
    xoa.mockClear(); // lúc mở hộp đã xoá câu cũ một lần
    fireEvent.input(screen.getByLabelText("Số lượng"), { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "+10" }));
    expect(xoa).toHaveBeenCalledTimes(2);
  });

  it("nút phụ mặc định Huỷ gọi onDong", () => {
    const { onDong } = ve();
    fireEvent.click(screen.getByRole("button", { name: "Huỷ" }));
    expect(onDong).toHaveBeenCalled();
  });
});
