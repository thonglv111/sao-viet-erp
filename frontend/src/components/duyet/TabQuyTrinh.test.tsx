import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { TabQuyTrinh, type DuongNgan } from "./TabQuyTrinh";

const luc = (gio: number, phut: number) => new Date(2026, 11, 24, gio, phut).toISOString();
const BAY_GIO = new Date(2026, 11, 24, 18, 0);
const TRANG = { id: "1", name: "Dương Quỳnh Trang" };
const PHUC = { id: "2", name: "Ngô Hồng Phúc" };

const DUONG: DuongNgan = {
  work: [], pending: [], next: [],
  rounds: [{
    runId: "1", round: 1, flowTitle: "Đơn mua hàng", flowVersion: 1, status: "running", submitter: TRANG,
    submittedAt: luc(17, 36), endedAt: null, currentLevel: 1, active: [1], message: null, returned: null,
    changes: null, graph: null, route: null,
    levels: [
      {
        index: 0, key: "s1", node: "s1", after: [], title: "Trưởng phòng mua hàng duyệt", status: "passed",
        skipReason: null, pass: 1,
        groups: [{ index: 0, title: null, mode: "one", quorum: null, status: "passed", members: [PHUC] }],
        tasks: [{
          taskId: "9", pass: 1, assignee: PHUC, kind: "original", parentId: null, addedBy: null, delegatedFrom: null,
          status: "approved", auto: null, comment: "Đồng ý, làm đi.", dueAt: null, decidedAt: luc(17, 40),
          createdAt: luc(17, 36),
        }],
      },
      {
        index: 1, key: "s2", node: "s2", after: [0], title: "Giám đốc duyệt", status: "active", skipReason: null,
        pass: 1, groups: [{ index: 0, title: null, mode: "one", quorum: null, status: "open", members: [TRANG] }],
        tasks: [],
      },
    ],
  }],
};

describe("TabQuyTrinh", () => {
  it("đường đi ở trên, bảng lịch sử mới nhất trước ở dưới", () => {
    render(<TabQuyTrinh duong={DUONG} bayGio={BAY_GIO} />);
    const duong = within(screen.getByRole("list", { name: "Đường đi của chứng từ" }));
    expect(duong.getByText("Người lập")).toBeTruthy();
    expect(duong.getByText("Duyệt 17:40")).toBeTruthy();
    expect(duong.getByText("Đang chờ")).toBeTruthy();
    const dong = within(screen.getByRole("table", { name: "Lịch sử duyệt" })).getAllByRole("row");
    expect(dong.map((r) => r.textContent)).toEqual([
      "LúcAiLàm gìNội dungLần gửi",
      expect.stringContaining("Ngô Hồng PhúcDuyệtĐồng ý, làm đi.1"),
      expect.stringContaining("Dương Quỳnh TrangGửi duyệtKhông ghi gì1"),
    ]);
  });

  it("chưa gửi thì nói việc tiếp theo; lỗi thì có nút Thử lại", () => {
    const { rerender } = render(<TabQuyTrinh duong={{ rounds: [], work: [], pending: [], next: [] }} />);
    expect(screen.getByText(/chưa gửi duyệt lần nào/)).toBeTruthy();
    const thu = vi.fn();
    rerender(<TabQuyTrinh duong={null} loi onThuLai={thu} />);
    screen.getByRole("button", { name: "Thử lại" }).click();
    expect(thu).toHaveBeenCalledOnce();
  });
});
