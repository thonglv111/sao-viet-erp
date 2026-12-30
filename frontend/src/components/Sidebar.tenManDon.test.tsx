import { expect, it } from "vitest";

import { tenManDon } from "./Sidebar";

it("dòng tên trên ngăn đơn lấy theo tên màn trên thanh bên", () => {
  expect(tenManDon("thuong_mai", true)).toBe("Đơn hàng thương mại");
  expect(tenManDon("bao_gia", true)).toBe("Đơn hàng sản xuất");
  expect(tenManDon("bao_gia", false)).toBe("Đơn hàng bán");
});
