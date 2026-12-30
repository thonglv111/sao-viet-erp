// Câu báo sau khi gửi phiếu đi muộn/về sớm phải theo trạng thái máy chủ trả về: luồng duyệt đang TẮT thì phiếu
// duyệt ngay, không được báo "đang chờ duyệt".
import { describe, expect, it } from "vitest";

import { cauSauGuiPhieu } from "./cauSauGuiPhieu";

describe("cauSauGuiPhieu", () => {
  it("phiếu của mình", () => {
    expect(cauSauGuiPhieu("pending", { sua: false })).toBe("Đã gửi phiếu, đang chờ duyệt.");
    expect(cauSauGuiPhieu("approved", { sua: false })).toBe("Đã gửi phiếu, phiếu được duyệt ngay.");
  });
  it("sửa phiếu", () => {
    expect(cauSauGuiPhieu("pending", { sua: true })).toBe("Đã lưu phiếu, đang chờ duyệt.");
    expect(cauSauGuiPhieu("approved", { sua: true })).toBe("Đã lưu phiếu, phiếu được duyệt ngay.");
  });
  it("khai hộ", () => {
    expect(cauSauGuiPhieu("pending", { sua: false, hoCho: "Huy" })).toBe("Đã gửi phiếu của Huy đi duyệt.");
    expect(cauSauGuiPhieu("approved", { sua: false, hoCho: "Huy" })).toBe("Đã tạo và duyệt phiếu cho Huy.");
  });
});
