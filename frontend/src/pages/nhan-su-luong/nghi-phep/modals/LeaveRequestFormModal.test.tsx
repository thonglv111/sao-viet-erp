import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

vi.mock("../../../../components/duyet/DaiGuiDuyet", () => ({ DaiGuiDuyet: () => null, useXemTruoc: () => null }));

import { LeaveRequestFormModal } from "./LeaveRequestFormModal";

const LOAI = [{ id: 1, name: "Phép năm", is_paid: true, annual_quota: 12 }] as never;

function ve(form: { leave_type_id: number | ""; start_date: string; end_date: string; reason: string }) {
  const onSubmit = vi.fn();
  render(<LeaveRequestFormModal token="t" types={LOAI} busy={false} error={null} form={form} setForm={vi.fn()}
    onClose={vi.fn()} onSubmit={onSubmit} />);
  fireEvent.click(screen.getByRole("button", { name: "Gửi đơn xin nghỉ" }));
  return onSubmit;
}

describe("Đơn nghỉ phép để trống ô bắt buộc", () => {
  it("báo tại từng ô bằng tiếng Việt và không gửi", () => {
    const onSubmit = ve({ leave_type_id: "", start_date: "", end_date: "", reason: "" });
    expect(screen.getByText("Chọn loại nghỉ")).toBeInTheDocument();
    expect(screen.getByText("Chọn ngày bắt đầu nghỉ")).toBeInTheDocument();
    expect(screen.getByText("Chọn ngày kết thúc nghỉ")).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("đủ ô thì gửi, không báo gì", () => {
    const onSubmit = ve({ leave_type_id: 1, start_date: "2026-12-28", end_date: "2026-12-29", reason: "" });
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Chọn ngày bắt đầu nghỉ")).not.toBeInTheDocument();
  });
});
