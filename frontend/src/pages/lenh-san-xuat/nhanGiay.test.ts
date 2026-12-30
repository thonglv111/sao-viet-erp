import { describe, expect, it } from "vitest";
import { nhanGiay } from "./nhanGiay";

describe("tiêu đề khối giấy ở tab Quy cách", () => {
  it("lệnh có đơn vị tờ thì ghi theo đơn vị đó", () => {
    expect(nhanGiay("tờ")).toEqual({ tieuDe: "Giấy & tờ", kho: "Khổ tờ" });
  });

  it("lệnh chưa có đơn vị tờ thì không để trơ dấu & và chữ Khổ", () => {
    expect(nhanGiay("")).toEqual({ tieuDe: "Giấy", kho: "Khổ in" });
  });
});
