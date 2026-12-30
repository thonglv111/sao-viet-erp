import { describe, expect, it } from "vitest";

import { fmtNgayVN } from "./format";

describe("fmtNgayVN", () => {
  it("mốc 0 đến 7 giờ sáng giờ Việt Nam không lùi một ngày", () => {
    // 01:47 ngày 25/12 ở Việt Nam, máy chủ cất là 18:47 ngày 24/12 (UTC, không ghi múi).
    expect(fmtNgayVN("2026-12-24T18:47:00")).toBe("25/12/2026");
    expect(fmtNgayVN("2026-12-24T23:59:59Z")).toBe("25/12/2026");
    expect(fmtNgayVN("2026-12-24T16:59:00")).toBe("24/12/2026");
  });
});
