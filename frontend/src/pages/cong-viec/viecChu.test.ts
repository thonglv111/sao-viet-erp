import { money } from "../../utils/format";
import { describe, expect, it } from "vitest";

import type { TheViec } from "../../api/phanViec";
import { moDeLam } from "../../components/phan-viec/lamViec";
import { chuNut, chuHang, chuThieuQuyen } from "./viecChu";

const the = (direction?: "nhap" | "xuat") => ({
  step: "lap_phieu_kho", summary: { drafts: [] }, source: { type: "yeu_cau_kho", id: 1, number: "YC-1", direction },
}) as unknown as TheViec;

describe("chuNut · phiếu kho", () => {
  it("yêu cầu nhập ghi Nhập kho, yêu cầu xuất ghi Xuất kho", () => {
    expect(chuNut(the("nhap"))).toBe("Nhập kho");
    expect(chuNut(the("xuat"))).toBe("Xuất kho");
  });

  it("chưa biết chiều thì không đoán", () => {
    expect(chuNut(the())).toBe("Lập phiếu kho");
  });
});

describe("chuNut · lập lệnh", () => {
  it("lệnh đã tự sinh sẵn nên nút là mở lệnh để làm tiếp tới khi phát", () => {
    expect(chuNut({ step: "lap_lenh_sx", summary: { drafts: [] }, source: {} } as unknown as TheViec)).toBe("Mở lệnh");
  });
});

describe("chuHang · khâu đếm theo dòng", () => {
  const the = (uom: string, done: number) =>
    ({ summary: { goods: ["Hộp bánh"], goodsCount: 2, left: 2, done, uom } }) as unknown as TheViec;

  it("tên đã nói còn mấy món nên không nhắc số dòng nữa", () => {
    expect(chuHang(the("dòng", 0))).toEqual({ ten: "Hộp bánh và 1 món nữa", sl: "", da: "", con: "" });
    expect(chuHang(the("dòng", 1))).toMatchObject({ da: "", con: "" });
  });

  it("số lượng thật thì giữ", () => {
    expect(chuHang(the("cái", 0)).sl).toBe("2 cái");
  });
});

describe("chuHang · đơn mua chưa gửi", () => {
  const the = (so: string[]) => ({
    step: "dat_mua",
    summary: { goods: ["Giấy Duplex"], goodsCount: 1, left: 500, done: 0, uom: "tờ", toSubmit: true,
      drafts: so.map((number, id) => ({ type: "don_mua_hang", id, number })) },
  }) as unknown as TheViec;

  it("nói còn gửi duyệt đơn nào", () => {
    expect(chuHang(the(["PMH-1"]))).toEqual({ ten: "Giấy Duplex", sl: "Còn gửi duyệt PMH-1", da: "", con: "" });
    expect(chuHang(the(["PMH-2", "PMH-1", "PMH-0"])).sl).toBe("Còn gửi duyệt PMH-2 và 2 đơn nữa");
  });
});

describe("chuThieuQuyen", () => {
  it("nói đúng ô còn thiếu", () => {
    expect(chuThieuQuyen(["Sửa ở Lệnh sản xuất"])).toBe("Bạn chưa làm được vì thiếu quyền Sửa ở Lệnh sản xuất");
    expect(chuThieuQuyen(["Thêm ở Mua hàng", "Xem yêu cầu này ở Yêu cầu mua hàng"]))
      .toBe("Bạn chưa làm được vì thiếu quyền Thêm ở Mua hàng và Xem yêu cầu này ở Yêu cầu mua hàng");
    expect(chuThieuQuyen(undefined)).toBe("Bạn chưa có quyền lập chứng từ này");
  });
});

describe("chuHang · khâu thu chi tiền", () => {
  const the = (step: string, amount: number | null, depositOnly = false) => ({
    step, summary: { goods: ["Hộp bánh"], goodsCount: 1, left: amount, done: null, uom: null, amount, depositOnly },
  }) as unknown as TheViec;

  it("nói còn thu bao nhiêu, cọc thì nói là cọc", () => {
    expect(chuHang(the("lap_phieu_thu", 3_750_000, true)).sl).toBe(`Còn thu cọc ${money(3_750_000)}`);
    expect(chuHang(the("lap_phieu_thu", 12_500_000)).sl).toBe(`Còn thu ${money(12_500_000)}`);
    expect(chuHang(the("lap_phieu_chi", 500_000)).sl).toBe(`Còn chi ${money(500_000)}`);
  });

  it("máy chủ không trả tiền thì không hiện", () => {
    expect(chuHang(the("lap_phieu_thu", null)).sl).toBe("");
  });
});

describe("việc Nhận hàng mà đơn chưa đặt nhà cung cấp", () => {
  const v = { step: "nhan_hang", summary: { goods: ["Giấy Duplex"], goodsCount: 1, left: 500, uom: "tờ", done: 0,
    amount: null, drafts: [], toOrder: true } } as unknown as TheViec;

  it("nói chưa đặt nhà cung cấp và nút là Đặt hàng", () => {
    expect(chuHang(v).sl).toBe("Chưa đặt nhà cung cấp");
    expect(chuNut(v)).toBe("Đặt hàng");
  });

  it("việc hóa đơn mua mở thẳng ngăn ghi kèm mã việc", () => {
    expect(moDeLam("ghi_hoa_don_mua", { type: "dot_nhan_hang", id: 3, number: "DMH-1 đợt 1" }))
      .toEqual({ nav: "ke-toan-hoa-don-mua", params: { deLam: true } });
  });
});

it("làm hết rồi thì không ghi Còn 0", () => {
  const v = { step: "ghi_hoa_don_mua", summary: { goods: ["Giấy Duplex"], goodsCount: 1, left: 0, uom: "tờ", done: 600,
    amount: null, drafts: [] } } as unknown as TheViec;
  expect(chuHang(v)).toMatchObject({ da: "Đã làm 600 tờ", con: "" });
});
