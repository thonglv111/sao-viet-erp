import { describe, expect, it } from "vitest";
import { coNguoiDuyet, lanTraTruocKhiHuy } from "./trang-thai-mua";

const viec = (id: number, to_status: string) =>
  ({ id, event_type: "status", to_status, created_at: `2026-12-26T0${id}:00:00` });
const don = (status: string, ...ds: string[]) =>
  ({ status, approved_by_name: "Minh", activity_history: ds.map((s, i) => viec(i + 1, s)).reverse() }) as never;

describe("người duyệt của đơn mua", () => {
  it("bị trả lại rồi hủy: không ghi người trả lại thành người duyệt", () => {
    const row = don("cancelled", "draft", "pending_approval", "rejected", "cancelled");
    expect(lanTraTruocKhiHuy(row)).toMatchObject({ to_status: "rejected" });
    expect(coNguoiDuyet(row)).toBe(false);
  });

  it("đã duyệt rồi hủy: vẫn ghi người duyệt, kể cả từng bị trả lại trước đó", () => {
    const row = don("cancelled", "pending_approval", "rejected", "pending_approval", "approved", "cancelled");
    expect(coNguoiDuyet(row)).toBe(true);
  });

  it("đang bị trả lại: không có người duyệt", () => {
    expect(coNguoiDuyet(don("rejected", "pending_approval", "rejected"))).toBe(false);
  });
});
