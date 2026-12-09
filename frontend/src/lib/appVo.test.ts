import { describe, expect, it } from "vitest";
import { headerApp, thongTinApp, trongApp, viTriApp } from "./appVo";


describe("appVo ngoài app (không có Capacitor native)", () => {
  it("trongApp là false", () => {
    expect(trongApp()).toBe(false);
  });
  it("headerApp rỗng, không gọi plugin", async () => {
    expect(await headerApp()).toEqual({});
  });
  it("thongTinApp và viTriApp báo lỗi thay vì treo", async () => {
    await expect(thongTinApp()).rejects.toBeDefined();
    await expect(viTriApp()).rejects.toBeDefined();
  });
});
