import { describe, expect, it } from "vitest";

import { NHOM_MON, dangO } from "./tdsxDon";
import { chiTietO, type MonCoBan } from "./giao-hang/tien-do-don/monSanXuat";

const mon = (chua_giao: boolean): MonCoBan => ({
  ten: "Hộp", don_vi: "Hộp", dat: 100, co_hang: 0, o: "chua_xuong", co_lenh: true, tu_ton: false, giao_thang: 0,
  lenh: [{ id: 1, ma: "LSX1", o: "chua_xuong", kieu: "xuong", buoc: null, pct: null, chua_giao, gia_cong: null }],
});
const tom = (chua_giao: boolean) => ({
  o: "chua_xuong", nhom: "chua" as const, buoc: null, buoc_so: null, buoc_tong: null, pct: null, nha_gia_cong: null,
  kho_da_nhan: 0, dat: 100, chua_giao,
});

describe("đơn có lệnh mà chưa giao", () => {
  it("đơn hàng và Theo dõi theo đơn đều nói chưa giao", () => {
    expect(chiTietO(mon(true))).toBe("lệnh chưa giao ai làm");
    expect(chiTietO(mon(false))).toBe("chờ phát hành lệnh");
    expect(dangO(tom(true))).toEqual(["Chưa xuống xưởng", "lệnh chưa giao"]);
    expect(dangO(tom(false))).toEqual(["Chưa xuống xưởng", null]);
  });

  it("nhóm chưa xuống xưởng không gọi là chưa có lệnh vì đơn xuống là có lệnh", () => {
    expect(NHOM_MON.find((n) => n.key === "chua")?.ten).toBe("Chưa xuống xưởng");
  });
});
