// Thứ tự cột mặc định (27/12/2026): cột tiền chính thấy ngay ở màn 1440, cột phụ được ra ngoài khung.
import { describe, expect, it } from "vitest";

import { COT_HDB } from "./BangHoaDonBan";

describe("COT_HDB", () => {
  it("tới hết Còn nợ rộng không quá khung 1146px và không bỏ cột nào", () => {
    const den = COT_HDB.findIndex((c) => c.key === "con_no");
    expect(COT_HDB.slice(0, den + 1).reduce((t, c) => t + (c.w ?? 0), 0)).toBeLessThanOrEqual(1146);
    expect(COT_HDB.map((c) => c.key).sort()).toEqual(
      ["con_no", "don", "khach", "ky_hieu", "loai", "ma", "ngay", "ngay_hd", "ngay_tao", "so", "thue", "tong", "trang_thai", "truoc"]);
  });
});
