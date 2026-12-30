// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { ConfirmDialog } from "./ConfirmDialog";

afterEach(cleanup);

const hop = (props: { confirmLabel?: string; cancelLabel?: string }) =>
  render(<ConfirmDialog open title="Hỏi lại" onConfirm={() => {}} onCancel={() => {}} {...props} />);
const nutChan = () =>
  Array.from(document.querySelectorAll(".cdlg__foot button")).map((b) => b.textContent);

describe("ConfirmDialog", () => {
  it.each(["Hủy phiếu", "Huỷ chuyến"])("nút xác nhận là %s thì nút kia ghi Đóng", (confirmLabel) => {
    hop({ confirmLabel });
    expect(nutChan()).toEqual(["Đóng", confirmLabel]);
    expect(screen.queryByText("Hủy")).toBeNull();
  });

  it("nơi gọi tự đặt chữ thì giữ", () => {
    hop({ confirmLabel: "Hủy đề nghị", cancelLabel: "Giữ lại" });
    expect(nutChan()).toEqual(["Giữ lại", "Hủy đề nghị"]);
  });

  it("việc khác vẫn là Hủy", () => {
    hop({ confirmLabel: "Lưu" });
    expect(nutChan()).toEqual(["Hủy", "Lưu"]);
  });
});
