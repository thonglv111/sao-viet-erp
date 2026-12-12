import { describe, expect, it } from "vitest";
import { nhanTrangThaiLsx } from "./keHoachSxShared";

describe("nhanTrangThaiLsx", () => {
  it("lệnh chờ bổ sung mà đang chờ khuôn về kho thì mang nhãn Chờ khuôn", () => {
    expect(nhanTrangThaiLsx("cho_bo_sung", true)).toBe("Chờ khuôn");
  });
  it("không chờ khuôn thì giữ nhãn cũ, lệnh đã sẵn sàng không bị đổi nhãn", () => {
    expect(nhanTrangThaiLsx("cho_bo_sung")).toBe(nhanTrangThaiLsx("cho_bo_sung", false));
    expect(nhanTrangThaiLsx("san_sang", true)).toBe(nhanTrangThaiLsx("san_sang"));
  });
});
