import { beforeEach, describe, expect, it, vi } from "vitest";

// Giả lập đang chạy trong vỏ app: Capacitor báo native và plugin trả thông tin máy.
vi.mock("@capacitor/core", () => ({
  Capacitor: { isNativePlatform: () => true },
  registerPlugin: () => ({
    layThongTin: async () => ({ maThietBi: "a".repeat(64), heDieuHanh: "android", phienBan: "1.0.2" }),
    layViTri: async () => ({ latitude: 1, longitude: 2, accuracy: 3, gpsGia: false }),
  }),
}));

import { appDangBat, datAppBat, headerApp } from "./appVo";

describe("appVo theo cờ phân hệ app_dien_thoai", () => {
  beforeEach(() => datAppBat(true));

  it("bật: trong app gắn đủ ba header", async () => {
    expect(appDangBat()).toBe(true);
    expect(Object.keys(await headerApp()).sort()).toEqual(["X-App-Phien-Ban", "X-He-Dieu-Hanh", "X-Ma-Thiet-Bi"]);
  });

  it("tắt: không gắn header app dù đang trong vỏ app", async () => {
    datAppBat(false);
    expect(appDangBat()).toBe(false);
    expect(await headerApp()).toEqual({});
  });
});
