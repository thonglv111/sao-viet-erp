import { describe, expect, it } from "vitest";
import { gioCuaDon } from "./gioCuaDon";

const don = { status: "pending", suggested_time: null, suggested_next_day: false, logged_time: null, logged_next_day: false };

describe("gioCuaDon: giờ hiện ở bảng yêu cầu chỉnh công", () => {
  it("chưa duyệt mà người gửi để trống thì Chưa ghi", () => {
    expect(gioCuaDon(don)).toEqual({ gio: "Chưa ghi", homSau: false });
  });
  it("chưa duyệt thì hiện giờ người gửi đề xuất", () => {
    expect(gioCuaDon({ ...don, suggested_time: "06:00", suggested_next_day: true })).toEqual({ gio: "06:00", homSau: true });
  });
  it("đã duyệt thì hiện giờ người duyệt đã ghi, kể cả khi khác giờ đề xuất", () => {
    expect(gioCuaDon({ ...don, status: "approved", suggested_time: "17:00", logged_time: "17:20" }))
      .toEqual({ gio: "17:20", homSau: false });
    expect(gioCuaDon({ ...don, status: "approved", logged_time: "06:05", logged_next_day: true }))
      .toEqual({ gio: "06:05", homSau: true });
  });
  it("đã duyệt mà lượt chấm bù không còn thì giữ giờ đề xuất", () => {
    expect(gioCuaDon({ ...don, status: "approved", suggested_time: "17:00" })).toEqual({ gio: "17:00", homSau: false });
  });
});
