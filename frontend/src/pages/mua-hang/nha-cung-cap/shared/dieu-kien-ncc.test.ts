import { describe, expect, it } from "vitest";

import { locNccLenUrl, locNccTuUrl, thamSoLocNcc } from "./dieu-kien-ncc";

describe("lọc Loại nhà (nhà làm khuôn)", () => {
  it("co gửi lam_khuon=true, khong gửi lam_khuon=false, bỏ trống thì không gửi", () => {
    expect(thamSoLocNcc({ khuon: "co" }).lam_khuon).toBe(true);
    expect(thamSoLocNcc({ khuon: "khong" }).lam_khuon).toBe(false);
    expect(thamSoLocNcc({}).lam_khuon).toBeUndefined();
  });

  it("đi lên URL rồi đọc lại đúng, giá trị lạ bị bỏ", () => {
    const loc = locNccTuUrl(new URLSearchParams("khuon=co"));
    expect(loc.khuon).toBe("co");
    expect(locNccLenUrl(loc).khuon).toBe("co");
    expect(locNccTuUrl(new URLSearchParams("khuon=abc")).khuon).toBeUndefined();
  });
});
