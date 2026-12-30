import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { api } from "../../../../api/client";
import { TaiKhoanMoi } from "./TaiKhoanMoi";

describe("TaiKhoanMoi", () => {
  it("chỉ nói đã có hay chưa, lưu số mới xong thì xóa ô", async () => {
    vi.spyOn(api.employees, "taiKhoan").mockResolvedValue({ co_so_tai_khoan: true, co_ngan_hang: false });
    const doi = vi.spyOn(api.employees, "doiTaiKhoan")
      .mockResolvedValue({ co_so_tai_khoan: true, co_ngan_hang: false });
    render(<TaiKhoanMoi token="t" employeeId={3} />);

    expect(await screen.findByText("Đã có số tài khoản. Để trống là giữ nguyên.")).toBeTruthy();
    expect(screen.getByText("Chưa có tên ngân hàng.")).toBeTruthy();
    const [so] = screen.getAllByRole("textbox") as HTMLInputElement[];
    expect(so.value).toBe("");
    const nut = screen.getByRole("button", { name: "Lưu tài khoản" }) as HTMLButtonElement;
    expect(nut.disabled).toBe(true);

    fireEvent.change(so, { target: { value: "222" } });
    fireEvent.click(nut);
    await waitFor(() => expect(so.value).toBe(""));
    expect(doi).toHaveBeenCalledWith("t", 3, { bank_account: "222", bank_name: "" });
    expect(screen.getByRole("status").textContent).toBe("Đã lưu.");
  });
});
