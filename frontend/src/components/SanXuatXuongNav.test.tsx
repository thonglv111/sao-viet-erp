import { describe, expect, it } from "vitest";
import { mucToSanXuat } from "./mucToSanXuat";
import { NAV, type NavItem } from "./Sidebar";

const MUC_TO: NavItem[] = [
  { id: "thuc-hien-sx:1", label: "Tổ In", icon: "users", module: "to_sx" },
  { id: "ke-hoach-bo-phan:1", label: "Kế hoạch", icon: "gantt", module: "ke_hoach_bo_phan_1" },
];

describe("mục tổ sản xuất theo phân hệ san_xuat_tai_xuong", () => {
  it("cờ bật (phân hệ KHÔNG nằm trong tập tắt): không còn Kế hoạch và Việc của tổ", () => {
    expect(mucToSanXuat(MUC_TO, new Set(["luong"]))).toEqual([]);
  });

  it("cờ tắt (phân hệ nằm trong tập tắt): giữ nguyên mục tổ và Kế hoạch", () => {
    expect(mucToSanXuat(MUC_TO, new Set(["san_xuat_tai_xuong"]))).toEqual(MUC_TO);
  });

  it("có mục tĩnh Sản xuất tại xưởng gác bằng module san_xuat_xuong, đứng sau Thuê gia công", () => {
    const khoi = NAV.find((k) => k.id === "san-xuat");
    const ids = khoi!.items.map((i) => i.id);
    expect(ids.indexOf("san-xuat-xuong")).toBe(ids.indexOf("thue-gia-cong") + 1);
    expect(khoi!.items.find((i) => i.id === "san-xuat-xuong")).toMatchObject({
      label: "Sản xuất tại xưởng", module: "san_xuat_xuong",
    });
  });
});
