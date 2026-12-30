import { describe, expect, it } from "vitest";
import { chuCk, ckGui, ckQuaTien, ckTuDong, goCk, thanhTienDong, tongGomVat } from "./DonThuongMai";
import { ApiError } from "../../api/client";
import { donDaLuu, mucGoiY, nhanNutChinh } from "./TaoDonThuongMai";

describe("trang Tạo đơn thương mại", () => {
  it("mức gợi ý tiền khách đưa: đúng số, chục nghìn, trăm nghìn, năm trăm nghìn, bỏ trùng", () => {
    expect(mucGoiY(259_000)).toEqual([259_000, 260_000, 300_000, 500_000]);
    expect(mucGoiY(500_000)).toEqual([500_000]);
    expect(mucGoiY(0)).toEqual([]);
  });

  it("chữ nút chính đổi theo Thanh toán và Xuất hàng", () => {
    expect(nhanNutChinh(true, true)).toBe("Tạo, chốt, xuất hàng và thu tiền");
    expect(nhanNutChinh(true, false)).toBe("Tạo, chốt và thu tiền");
    expect(nhanNutChinh(false, true)).toBe("Tạo, chốt và xuất hàng");
    expect(nhanNutChinh(false, false)).toBe("Tạo và chốt đơn");
  });
});

describe("CK % dòng đơn thương mại", () => {
  it("ô CK nhận số lẻ bằng phẩy hoặc chấm, tối đa 2 số lẻ, không quá 100", () => {
    expect(goCk("2.5")).toBe("2,5");
    expect(goCk("12,345")).toBe("12,34");
    expect(goCk("150")).toBe("100");
    expect(goCk("a5%")).toBe("5");
  });

  it("thành tiền trừ CK rồi mới tính VAT, khớp máy chủ", () => {
    expect(thanhTienDong(10_000, 3, "12,5")).toBe(26_250);
    expect(tongGomVat([{ g: 10_000, sl: 3, ck: "12,5", vat: "10" }, { g: null, sl: 1, ck: "", vat: "0" }])).toBe(28_875);
    expect(chuCk(2.5)).toBe("2,5");
    expect(chuCk(null)).toBe("");
  });

  it("CK theo số tiền cả dòng: trừ thẳng rồi tính VAT, gửi đúng một trong hai trường, mở lại đúng tab", () => {
    expect(thanhTienDong(10_000, 3, "3750", "so")).toBe(26_250);
    expect(thanhTienDong(10_000, 1, "20000", "so")).toBe(0);
    expect(tongGomVat([{ g: 10_000, sl: 3, ck: "3750", ckKieu: "so", vat: "10" }])).toBe(28_875);
    expect(ckGui({ ck: "3750", ckKieu: "so" })).toEqual({ ck_pct: 0, ck_tien: 3750 });
    expect(ckGui({ ck: "2,5", ckKieu: "pct" })).toEqual({ ck_pct: 2.5, ck_tien: 0 });
    expect(ckTuDong({ ck_pct: null, ck_tien: 3750 })).toEqual({ ck: "3750", ckKieu: "so" });
    expect(ckTuDong({ ck_pct: 5, ck_tien: null })).toEqual({ ck: "5", ckKieu: "pct" });
    expect(ckQuaTien({ ck: "10001", ckKieu: "so" }, 10_000, 1)).toBe(true);
    expect(ckQuaTien({ ck: "100", ckKieu: "pct" }, 10_000, 1)).toBe(false);
  });
});

describe("đơn đã tạo nhưng bước sau hỏng", () => {
  it("đọc loại và mã đơn máy chủ trả, không đọc câu chữ", () => {
    const detail = { loai: "don_da_luu", order_id: 7, ma_don: "TM002", message: "câu nào cũng được" };
    expect(donDaLuu(new ApiError("câu nào cũng được", 409, detail))).toEqual({ orderId: 7, ma: "TM002" });
    expect(donDaLuu(new ApiError("Đã tạo đơn TM002 nhưng chưa xuất hàng", 409, "Đã tạo đơn TM002 nhưng chưa xuất hàng"))).toBeNull();
    expect(donDaLuu(new ApiError("Chọn khách hàng cho đơn.", 400))).toBeNull();
    expect(donDaLuu(new Error("mạng"))).toBeNull();
  });
});
