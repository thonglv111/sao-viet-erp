// Lỗi #53 (nút Hủy đơn cho người chỉ có Xem) và #54 (ô Sản xuất "chờ lệnh" khi không xem được lệnh).
import { describe, expect, it } from "vitest";

import { duocHuyDon, trangThaiSanXuat } from "./don-hang-ban-dieu-kien";

describe("Ngăn đơn hàng bán", () => {
  it("#53 chỉ có Xem thì không thấy Hủy đơn, kể cả đơn đã chốt", () => {
    expect(duocHuyDon("draft", false, true)).toBe(false);
    expect(duocHuyDon("draft", true, false)).toBe(true);
    expect(duocHuyDon("cancelled", true, true)).toBe(false);
  });
  it("Đơn đã chốt: có ô Sửa đơn vẫn không hủy được, phải có ô Sửa, hủy đơn đã chốt", () => {
    expect(duocHuyDon("ordered", true, false)).toBe(false);
    expect(duocHuyDon("ordered", false, true)).toBe(true);
  });

  it("#54 đọc lệnh bị 403 (0 lệnh) mà máy chủ báo có lệnh ⇒ không ghi chờ lệnh", () => {
    expect(trangThaiSanXuat(true, 0, true)).toBe("chay");
    expect(trangThaiSanXuat(true, 0, false)).toBe("cho_kh");
    expect(trangThaiSanXuat(false, 3, true)).toBe("chua");
  });
});
