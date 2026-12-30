import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { EmployeeWizard } from "./EmployeeWizard";

const create = vi.fn(async (_x: unknown) => ({ employee: { id: 7 } }));
vi.mock("../../../auth/permissions", () => ({ useTat: () => () => true }));
vi.mock("../../../api/client", () => ({ api: { employees: { create: (_t: string, x: unknown) => create(x) } } }));

afterEach(() => { cleanup(); create.mockClear(); });

const meta = { departments: [{ id: 1, name: "Tổ in" }], roles: [], shifts: [] };

/** Điền họ tên, đi tới bước cuối, tick tạo tài khoản. */
function toiTaiKhoan() {
  render(<EmployeeWizard token="t" meta={meta as never} canSalary={false} onClose={() => {}} onCreated={() => {}} />);
  fireEvent.change(screen.getByRole("textbox", { name: /Họ tên/ }), { target: { value: "An" } });
  while (screen.queryByRole("button", { name: /Tiếp/ })) fireEvent.click(screen.getByRole("button", { name: /Tiếp/ }));
  fireEvent.click(screen.getByRole("checkbox", { name: /Tạo tài khoản đăng nhập/ }));
}
const luu = () => screen.getByRole("button", { name: /Lưu & xem hồ sơ/ }) as HTMLButtonElement;
const o = (ten: RegExp) => screen.getByRole("textbox", { name: ten });

it("tick tạo tài khoản mà thiếu tên đăng nhập, mật khẩu thì báo tại ô và không lưu được", () => {
  toiTaiKhoan();
  expect(screen.getByText("Gõ tên đăng nhập, hoặc bỏ tick để lưu không tạo tài khoản.")).toBeTruthy();
  expect(screen.getByText("Mật khẩu tạm cần ít nhất 6 ký tự.")).toBeTruthy();
  expect(luu().disabled).toBe(true);
  fireEvent.change(o(/Tên đăng nhập/), { target: { value: "an" } });
  expect(luu().disabled).toBe(true);
  fireEvent.change(o(/Mật khẩu tạm/), { target: { value: "123456" } });
  expect(luu().disabled).toBe(false);
  expect(screen.getByText(/chưa gán vai trò/)).toBeTruthy();
});

it("bỏ tick thì lưu bình thường, không gửi tài khoản", async () => {
  toiTaiKhoan();
  fireEvent.click(screen.getByRole("checkbox", { name: /Tạo tài khoản đăng nhập/ }));
  fireEvent.click(luu());
  await waitFor(() => expect(create).toHaveBeenCalled());
  expect(create.mock.calls[0][0]).not.toHaveProperty("account");
});
