import { describe, expect, it } from "vitest";

import { tenKhachGon } from "./LuoiDs";

describe("tenKhachGon", () => {
  it.each([
    ["Công ty TNHH Minh Phát", "Minh Phát"],
    ["CÔNG TY CỔ PHẦN IN A", "IN A"],
    ["Công ty Cổ phần Bao bì B", "Bao bì B"],
    ["Công ty Trách nhiệm hữu hạn Thực phẩm An Khang", "Thực phẩm An Khang"],
    ["CÔNG TY TRÁCH NHIỆM HỮU HẠN MỘT THÀNH VIÊN HOA SEN", "HOA SEN"],
    ["Công ty TNHH MTV Sao Mai", "Sao Mai"],
    ["Công ty TNHH", "Công ty TNHH"],
    ["Bao Bì Việt", "Bao Bì Việt"],
  ])("%s", (ten, gon) => expect(tenKhachGon(ten)).toBe(gon));
});
