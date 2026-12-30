import { afterEach, describe, expect, it } from "vitest";
import { nhanChang, nhanDonVi } from "../pages/lsxBuoc";
import { chuCon, chuConHoa, datChuBat } from "./chuCon";

describe("chữ con / bát theo bản cài", () => {
  afterEach(() => datChuBat(false));

  it("cờ tắt: y nguyên", () => {
    expect([chuCon(), chuConHoa()]).toEqual(["con", "Con"]);
    expect(nhanDonVi("con")).toBe("con");
  });

  it("cờ bật: bát, mã đơn vị khác giữ nguyên", () => {
    datChuBat(true);
    expect([chuCon(), chuConHoa()]).toEqual(["bát", "Bát"]);
    expect(nhanDonVi("con")).toBe("bát");
    expect(nhanChang("con")).toBe("bát");
    expect(nhanDonVi("kg")).toBe("kg");
  });
});
