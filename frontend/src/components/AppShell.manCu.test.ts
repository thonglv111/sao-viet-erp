import { describe, expect, it } from "vitest";

import { manHienHanh } from "./AppShell";

describe("liên kết tới màn đã gỡ", () => {
  it("Bài ghép cũ mở Lệnh sản xuất, màn khác giữ nguyên", () => {
    expect(manHienHanh("bai-ghep-2")).toBe("ke-hoach-sx");
    expect(manHienHanh("xep-lich")).toBe("xep-lich");
  });
});
