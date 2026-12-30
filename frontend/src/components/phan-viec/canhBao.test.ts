import { expect, it } from "vitest";

import { CANH_BAO } from "./canhBao";

it("cảnh báo thiếu quyền gọi đúng tên ô trên ma trận, không gọi Thêm hay Sửa", () => {
  for (const cau of Object.values(CANH_BAO)) expect(cau).not.toMatch(/Thêm|Sửa/);
  expect(CANH_BAO.cannotIssue).toContain("Tiếp nhận yêu cầu, lập phiếu");
  expect(CANH_BAO.cannotBuy).toContain("Thao tác");
});
