import { describe, expect, it } from "vitest";

import { rongCotTien, khoangNgay, doiSo, ngay, tien, trieu } from "./dinhDang";

describe("dinhDang", () => {
  it("tiền có dấu chấm và chữ đ, rỗng thành gạch", () => {
    expect(tien(1_204_000)).toBe("1.204.000 đ");
    expect(tien(0)).toBe("0 đ");
    expect(tien(null)).toBe("—");
    expect(tien(undefined)).toBe("—");
  });

  it("triệu rút gọn: từ 1 triệu ghi 'tr' tối đa một chữ số lẻ, dưới 1 triệu giữ số đủ", () => {
    expect(trieu(100_000_000)).toBe("100 tr");
    expect(trieu(96_540_000)).toBe("96,5 tr");
    expect(trieu(1_000_000)).toBe("1 tr");
    expect(trieu(1_250_000_000)).toBe("1.250 tr");
    expect(trieu(500_000)).toBe("500.000");
  });

  it("ngày dd/mm/yyyy", () => {
    expect(ngay("2026-10-05")).toBe("05/10/2026");
    expect(ngay(null)).toBe("—");
  });

  it("mốc máy chủ không ghi múi giờ là giờ UTC, lấy ngày theo giờ Việt Nam", () => {
    expect(ngay("2026-12-25T18:36:00")).toBe("26/12/2026");
    expect(ngay("2026-12-25T18:36:00.123456")).toBe("26/12/2026");
    expect(ngay("2026-12-25T18:36:00+00:00")).toBe("26/12/2026");
    expect(ngay("2026-12-25T16:59:00")).toBe("25/12/2026");
  });

  it("đổi so với cùng kỳ: hướng và phần trăm, cùng kỳ bằng 0 thì không có phần trăm", () => {
    expect(doiSo(128_450_000, 114_600_000)).toEqual({ huong: "len", phanTram: 12 });
    expect(doiSo(80, 100)).toEqual({ huong: "xuong", phanTram: 20 });
    expect(doiSo(100, 100)).toEqual({ huong: "bang", phanTram: 0 });
    expect(doiSo(50, 0)).toEqual({ huong: "len", phanTram: null });
    expect(doiSo(0, 0)).toEqual({ huong: "bang", phanTram: null });
    // Làm tròn ra 0% thì là "bằng" — khớp `soCungKy` của Thống kê khách hàng.
    expect(doiSo(1001, 1000)).toEqual({ huong: "bang", phanTram: 0 });
    expect(doiSo(999, 1000)).toEqual({ huong: "bang", phanTram: 0 });
  });
});

describe("khoangNgay — chữ kỳ trong ô chọn của Sao kê (phải vừa màn 390px)", () => {
  it("cùng năm thì chỉ ghi năm ở cuối", () => {
    expect(khoangNgay("2026-12-01", "2026-12-31")).toBe("01/12 đến 31/12/2026");
  });
  it("khác năm thì ghi đủ hai đầu", () => {
    expect(khoangNgay("2025-10-01", "2026-03-31")).toBe("01/10/2025 đến 31/03/2026");
  });
});

describe("rongCotTien", () => {
  // Đệm ô 10px hai bên, dư 6px: chữ "648.000.000" đo trên màn khoảng 87px.
  it("số nhỏ giữ mức tối thiểu, số lớn nới đủ chữ, đệm và phần dư", () => {
    expect(rongCotTien(0, 90)).toBe(90);
    expect(rongCotTien(648_000_000, 90)).toBeGreaterThanOrEqual(87 + 20 + 6);
    expect(rongCotTien(2_434_320_000, 90)).toBeGreaterThanOrEqual(98 + 20 + 6);
  });
  it("lấy số rộng nhất, không lấy số lớn nhất", () => {
    expect(rongCotTien([711_111_111, 648_000_000], 90)).toBe(rongCotTien(648_000_000, 90));
  });
  it("tính cả dấu trước số", () => {
    expect(rongCotTien("−648.000.000", 90)).toBeGreaterThan(rongCotTien(648_000_000, 90));
  });
});
