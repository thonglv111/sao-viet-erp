import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { duyetViecApi, type ChiTietViec } from "../../api/duyetViec";
import { HopDuyetMot } from "./HopDuyetMot";

const viec: ChiTietViec = {
  taskId: "1", runId: "9", type: "chinh_cong", typeTitle: "Chỉnh công", round: 1,
  submitter: { id: "5", name: "Đặng Quốc Bảo" }, submittedAt: "2026-12-24T10:00:00Z",
  delegatedFrom: null, addedBy: null, decidedAt: null, recordId: "3", number: "CC3", kind: "original",
  status: "pending", comment: null, dueAt: null,
  level: { index: 0, title: "Duyệt", returnTo: "end", allowAdd: false, allowTransfer: false, requireComment: false },
  actions: { approve: true, reject: true, answer: false, consult: false, addAfter: false, addWith: false, transfer: false },
  returnTargets: [], inputs: [{ key: "gio", label: "Giờ chấm bù", kind: "time", required: true, value: null }],
  summary: {
    title: "Chỉnh công", number: "CC3", party: "Đặng Quốc Bảo", amount: null, columns: [], rows: [], moreRows: 0,
    facts: [{ label: "Ngày công", value: "02/03/2027" }, { label: "Vào hay ra", value: "Ra" },
      { label: "Lý do", value: "Quên bấm" }],
    open: null,
  },
};

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("hộp Duyệt mở từ dòng danh sách", () => {
  it("nói đang duyệt gì: đúng khối tóm tắt của ngăn, rồi mới tới ô phải điền", async () => {
    vi.spyOn(duyetViecApi, "chiTiet").mockResolvedValue(viec);
    render(<HopDuyetMot token="t" taskId="1" onDong={vi.fn()} />);
    const hop = within(await screen.findByRole("dialog"));
    for (const chu of ["Đặng Quốc Bảo", "Ngày công", "02/03/2027", "Vào hay ra", "Ra", "Quên bấm", "Giờ chấm bù"]) {
      expect(hop.getAllByText(chu, { exact: false }).length).toBeGreaterThan(0);
    }
  });
});
