import { describe, expect, it } from "vitest";
import { lyDoThieu } from "./phieu-tinh-gia-thieu";

const DU = { ten: "Hộp A", giay_id: 1, dai_thanh_pham: 200, rong_thanh_pham: 100, kho_nguyen_dai: 790, kho_nguyen_rong: 1090 };
const cua = (cau: string) => [`Thành phần 'Hộp A': ${cau}`];

describe("lyDoThieu: các chip lý do thiếu trên dòng sản phẩm", () => {
  it("đủ giấy, đủ khổ thì không có chip", () => {
    expect(lyDoThieu(DU, true, [])).toEqual([]);
    expect(lyDoThieu(DU, undefined, [])).toEqual([]);
  });

  it("khổ nguyên trống thì nói rõ", () => {
    expect(lyDoThieu({ ...DU, kho_nguyen_rong: 0 }, false, [])).toEqual(["Chưa nhập Dài nguyên, Rộng nguyên"]);
    expect(lyDoThieu({ ...DU, kho_nguyen_dai: 0 }, undefined, [])).toEqual(["Chưa nhập Dài nguyên, Rộng nguyên"]);
  });

  it("giấy tính theo tờ: khổ nguyên trống mà tiền giấy đã ra thì không có chip", () => {
    expect(lyDoThieu({ ...DU, kho_nguyen_dai: 0, kho_nguyen_rong: 0 }, true, [])).toEqual([]);
  });

  it("thiếu nhiều thứ thì mỗi lý do một chip", () => {
    expect(lyDoThieu({ ...DU, giay_id: null, dai_thanh_pham: 0 }, false, []))
      .toEqual(["Chưa chọn giấy", "Chưa đủ khổ thành phẩm"]);
  });

  it.each([
    ["giấy chưa khai định lượng — phần tiền tính theo định lượng ra 0đ.", "Giấy chưa khai định lượng"],
    ["giấy chưa khai đơn giá, tiền giấy ra 0đ.", "Giấy chưa khai đơn giá"],
    ["lỗi công thức giấy (Lỗi công thức: float division by zero) — tính 0đ.", "Lỗi công thức giấy"],
    ["tiền giấy tính ra 0đ, xem lại công thức của giấy trong danh mục.", "Tiền giấy ra 0đ, xem lại công thức giấy"],
  ])("đủ ô mà tiền giấy 0đ: câu máy tính giá ghi (%s) rút thành chip ngắn", (cau, chip) => {
    expect(lyDoThieu(DU, false, cua(cau))).toEqual([chip]);
  });

  it("chỉ lấy cảnh báo giấy của đúng sản phẩm; không có câu nào thì nói chung", () => {
    const khac = [
      "Thành phần 'Hộp B': giấy chưa khai đơn giá, tiền giấy ra 0đ.",
      "Thành phần 'Hộp A': khổ tờ in 100×100 lớn hơn khổ giấy 50×50 — số con có thể sai.",
    ];
    expect(lyDoThieu(DU, false, khac)).toEqual(["Tiền giấy ra 0đ"]);
  });
});
