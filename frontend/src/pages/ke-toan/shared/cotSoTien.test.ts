// Phiếu thu, Phiếu chi ở màn 1366 (khung 1072px): Số tiền không được nằm vắt qua mép khung.
import { describe, expect, it } from "vitest";

import { COT_PHIEU_CHI } from "../phieu-chi/components/VouchersTable";
import { COT_PHIEU_THU } from "../phieu-thu/components/ReceiptsTable";

describe.each([["Phiếu thu", COT_PHIEU_THU], ["Phiếu chi", COT_PHIEU_CHI]] as const)("%s", (_, cot) => {
  it("tới hết cột Số tiền rộng không quá 1072px", () => {
    const den = cot.findIndex((c) => c.key === "so_tien");
    expect(cot.slice(0, den + 1).reduce((t, c) => t + (c.w ?? 0), 0)).toBeLessThanOrEqual(1072);
  });
});
