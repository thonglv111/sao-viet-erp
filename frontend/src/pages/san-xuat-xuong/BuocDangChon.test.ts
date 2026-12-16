import { describe, expect, it } from "vitest";
import type { BuocXuong } from "../../api/sanXuatXuong";
import { buocMacDinh, chuTrenTuyen, kieuThe } from "./BuocDangChon";
import { soNgayConLai } from "./ChiTietLenhXuong";
import { docSo, kiemGhi } from "./HopGhiSanLuongXuong";

function b(id: number, trang_thai: string, over: Partial<BuocXuong> = {}): BuocXuong {
  return {
    cong_viec_id: id, ten: `Bước ${id}`, to: null, trang_thai, da_nhan: null, da_nhan_la_ke_hoach: false,
    da_lam: 0, hong: 0, tran_ghi: null, don_vi: "to", don_vi_vao: "to", bat_dau_luc: null, ket_thuc_luc: null,
    ghi_chu_buoc: null, so_loi_kcs: 0, so_loi_chua_xem: 0, luu_y: [], la_thue_ngoai: false, version: 1, ...over,
  };
}

// Lệnh như ảnh chủ dự án gửi: 2 bước xong, Cán màng đang làm đã giao 758 sang Bồi, các bước sau chưa có hàng.
const LENH = [
  b(1, "completed", { da_nhan: 1285, da_nhan_la_ke_hoach: true, da_lam: 1285 }),
  b(2, "completed", { da_nhan: 1285, da_lam: 1270 }),
  b(3, "running", { da_nhan: 1270, da_lam: 758, hong: 4 }),
  b(4, "released", { da_nhan: 758 }),
  b(5, "released", { da_nhan: 0 }),
  b(6, "released"),
];

describe("kieuThe", () => {
  it("chưa làm: có hàng khi đã nhận > 0 hoặc là số kế hoạch đầu chuỗi", () => {
    expect(LENH.map(kieuThe)).toEqual(["xong", "xong", "dang", "san", "cho", "cho"]);
    expect(kieuThe(b(9, "released", { da_nhan: 220, da_nhan_la_ke_hoach: true }))).toBe("san");
    expect(kieuThe(b(9, "paused"))).toBe("dang");
  });
});

describe("buocMacDinh", () => {
  it("người bấm Bắt đầu thấy ngay bước đã có hàng mà chưa bắt đầu", () => {
    expect(buocMacDinh(LENH, { run_order: true, confirm_output: true })).toBe(4);
  });
  it("người chỉ ghi sản lượng thấy ngay bước đang làm", () => {
    expect(buocMacDinh(LENH, { confirm_output: true })).toBe(3);
  });
  it("không có bước có hàng thì về bước đang làm, rồi bước đầu chưa xong, rồi bước cuối", () => {
    expect(buocMacDinh([b(1, "completed"), b(2, "paused"), b(3, "released")], { run_order: true })).toBe(2);
    expect(buocMacDinh([b(1, "completed"), b(2, "released")], { run_order: true })).toBe(2);
    expect(buocMacDinh([b(1, "completed"), b(2, "completed")], {})).toBe(2);
  });
  it("bỏ qua bước thuê ngoài", () => {
    expect(buocMacDinh([b(1, "running", { la_thue_ngoai: true }), b(2, "released", { da_nhan: 5 })], { confirm_output: true })).toBe(2);
  });
});

describe("chuTrenTuyen", () => {
  it("mỗi bước một chữ ngắn, bước chưa có hàng chỉ còn tên", () => {
    expect(LENH.map(chuTrenTuyen)).toEqual(["Xong", "Xong", "Đang làm", "Có hàng", null, null]);
    expect(chuTrenTuyen(b(9, "paused"))).toBe("Tạm dừng");
    expect(chuTrenTuyen(b(9, "released", { la_thue_ngoai: true, da_nhan: 10 }))).toBe("Gia công ngoài");
  });
});

describe("kiemGhi", () => {
  it("đọc số kiểu Việt, hỏng để trống là 0", () => {
    expect(docSo("1.250")).toBe(1250);
    expect(docSo("12,5")).toBe(12.5);
    expect(Number.isNaN(docSo(""))).toBe(true);
    expect(kiemGhi("300", "", 758)).toEqual({ tot: 300, hong: 0, daGo: true, vuot: 0 });
  });
  it("số tốt quá số còn ghi được thì báo phần vượt", () => {
    expect(kiemGhi("770", "4", 758).vuot).toBe(12);
    expect(kiemGhi("758", "20", 758).vuot).toBe(0);
    expect(kiemGhi("99999", "", null).vuot).toBe(0);
  });
  it("chưa gõ gì thì chưa ghi được", () => {
    expect(kiemGhi("", "", 758).daGo).toBe(false);
    expect(kiemGhi("0", "0", 758).daGo).toBe(false);
    expect(kiemGhi("0", "3", 758).daGo).toBe(true);
  });
});

describe("soNgayConLai", () => {
  const homNay = new Date(2026, 11, 15);
  it("đếm ngày lịch, âm là quá hạn", () => {
    expect(soNgayConLai("2026-12-03", homNay)).toBe(-12);
    expect(soNgayConLai("2026-12-15", homNay)).toBe(0);
    expect(soNgayConLai("2026-12-18", homNay)).toBe(3);
    expect(soNgayConLai(null, homNay)).toBeNull();
  });
});
