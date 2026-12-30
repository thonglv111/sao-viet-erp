import { render, screen, fireEvent } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { api } from "../../api/client";
import { VaiDangDuyet } from "./VaiDangDuyet";

const DONG = { loai: "don_mua_hang", tenLoai: "Đơn mua hàng", buoc: "Kế toán duyệt" };

describe("VaiDangDuyet", () => {
  it("bấm dòng thì mở đúng loại chứng từ", async () => {
    vi.spyOn(api.rbac, "vaiDuyet").mockResolvedValue({ dong: [DONG], coTruongNguoiGui: false });
    const mo = vi.fn();
    render(<VaiDangDuyet token="t" vaiId={1} onMo={mo} />);
    fireEvent.click(await screen.findByRole("button", { name: /Đơn mua hàng/ }));
    expect(mo).toHaveBeenCalledWith("don_mua_hang");
  });

  it("không được mở Quy trình duyệt thì dòng chỉ để đọc", async () => {
    vi.spyOn(api.rbac, "vaiDuyet").mockResolvedValue({ dong: [DONG], coTruongNguoiGui: true });
    render(<VaiDangDuyet token="t" vaiId={1} />);
    expect(await screen.findByText("Kế toán duyệt")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.getByText(/trưởng đơn vị của người gửi/)).toBeTruthy();
  });

  it("vai không duyệt gì thì một câu ngắn", async () => {
    vi.spyOn(api.rbac, "vaiDuyet").mockResolvedValue({ dong: [], coTruongNguoiGui: false });
    render(<VaiDangDuyet token="t" vaiId={2} />);
    expect(await screen.findByText("Vai này chưa duyệt bước nào.")).toBeTruthy();
  });
});
