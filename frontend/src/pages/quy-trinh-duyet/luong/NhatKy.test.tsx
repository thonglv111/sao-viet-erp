// Bộ lọc Nhật ký lọc ở máy chủ: đổi bộ lọc là hỏi lại từ trang đầu với đúng tham số.
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { duyetApi } from "../../../api/duyet";
import type { NguCanh } from "./BangCauHinh";
import { NhatKy } from "./NhatKy";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const nc = { token: "t", loai: "nghi_phep" } as unknown as NguCanh;
const DONG = { id: "a1", kind: "flowActive" as const, at: "2026-12-24T03:00:00Z", actor: { id: "1", name: "Admin" }, active: true };

test("đổi loại dòng thì hỏi lại máy chủ từ trang đầu", async () => {
  const log = vi.spyOn(duyetApi, "log").mockResolvedValue({ data: [DONG], meta: { nextCursor: "a1" } });
  render(<NhatKy nc={nc} onDung={() => {}} />);
  await screen.findByText("Bật Cần duyệt");
  expect(log).toHaveBeenLastCalledWith("t", "nghi_phep", undefined, {});

  await userEvent.click(screen.getByRole("button", { name: "Bật tắt" }));
  await waitFor(() => expect(log).toHaveBeenLastCalledWith("t", "nghi_phep", undefined, { kinds: "active" }));

  // Tải thêm giữ nguyên bộ lọc.
  await userEvent.click(screen.getByRole("button", { name: "Tải thêm" }));
  await waitFor(() => expect(log).toHaveBeenLastCalledWith("t", "nghi_phep", "a1", { kinds: "active" }));
});

test("lọc không ra dòng nào thì vẫn còn bộ lọc và nút xóa lọc", async () => {
  const log = vi.spyOn(duyetApi, "log").mockImplementation(async (_t, _l, _c, loc) =>
    ({ data: loc?.kinds ? [] : [DONG], meta: { nextCursor: null } }));
  render(<NhatKy nc={nc} onDung={() => {}} />);
  await screen.findByText("Bật Cần duyệt");
  await userEvent.click(screen.getByRole("button", { name: "Bản luồng" }));
  await screen.findByText("Không có thay đổi nào khớp bộ lọc.");

  await userEvent.click(screen.getByRole("button", { name: "Xóa lọc" }));
  await screen.findByText("Bật Cần duyệt");
  expect(log).toHaveBeenLastCalledWith("t", "nghi_phep", undefined, {});
});
