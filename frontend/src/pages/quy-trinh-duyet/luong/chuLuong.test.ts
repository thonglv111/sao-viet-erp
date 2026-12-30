import { describe, expect, it } from "vitest";
import { insertCondition, type FlowGraph, type StepNode } from "../../../lib/so-do-duyet/index.ts";
import { dichTuChoi, dienTenBuoc, ketQua, taoMoTa, type TenGoi } from "./chu";
import { loiDauBang, soChoSua } from "./sua";
import { duongDaTraLoi } from "./Thu";
import { keTheoNhanh } from "./thayDoi";

const ten: TenGoi = { nguoi: (i) => i, vai: (i) => i, phong: (i) => i, danhMuc: (_f, i) => i };
const buoc = (level: number): StepNode => ({
  id: "a", kind: "step", title: "", who: [{ kind: "head", level }], decide: "one", returnTo: "end",
  resubmit: "restart", whenEmpty: "error", allowAdd: false, allowTransfer: false, next: "e", remindAfterHours: null, dueAfterHours: null, onOverdue: "none",
});
const so = (level = 1): FlowGraph => ({
  nodes: [{ id: "s", kind: "start", next: "a" }, buoc(level), { id: "e", kind: "end" }],
}) as unknown as FlowGraph;
const moTa = (g: FlowGraph) => taoMoTa(g, [], ten, {}, { short: "Trả lại để sửa", sentence: "đơn trả lại để sửa" });

describe("chữ và cách đếm của màn luồng duyệt", () => {
  it("bước để trống tên được gửi đúng tên đang hiện trên thẻ", () => {
    const g = dienTenBuoc(so(), moTa(so()));
    expect((g.nodes[1] as StepNode).title).toBe("Trưởng đơn vị");
  });

  it("thẻ nói đủ trưởng đơn vị của ai", () => {
    expect(moTa(so(1)).buoc(buoc(1), 1).who).toBe("Trưởng đơn vị của người đứng tên chứng từ");
    expect(moTa(so(2)).buoc(buoc(2), 1).who).toBe("Cấp trên của trưởng đơn vị người đứng tên chứng từ");
    expect(moTa(so(3)).buoc(buoc(3), 1).who).toBe("Cấp trên nữa của trưởng đơn vị người đứng tên chứng từ");
  });

  it("từ chối kết thúc thì nói đúng điều xảy ra với loại chứng từ", () => {
    expect(moTa(so()).buoc(buoc(1), 1).reject).toBe("Từ chối → Trả lại để sửa");
    expect(dichTuChoi({ short: "Khóa báo giá", sentence: "x" }).end).toBe("Kết thúc, khóa báo giá");
  });

  it("chưa có trả lời đúng cho bản đang sửa thì không tô đường nào", () => {
    const kq = { route: { nodes: ["s", "a"] } } as never;
    expect(duongDaTraLoi(true, { cu: false, kq, loi: null })).toEqual(new Set(["s", "a"]));
    expect(duongDaTraLoi(true, { cu: true, kq, loi: null })).toBeUndefined();
    expect(duongDaTraLoi(true, { cu: false, kq: null, loi: "Cần một đoạn chữ" })).toBeUndefined();
    expect(duongDaTraLoi(false, { cu: false, kq, loi: null })).toBeUndefined();
  });

  it("ô giá trị còn trống chỉ nói ở dưới nhánh, không nhắc lại đầu bảng", () => {
    const trong = { code: "field", level: "error", node: "c", message: "", params: { empty: true } } as never;
    const khac = { code: "noApprover", level: "error", node: "c", message: "" } as never;
    expect(loiDauBang([trong, khac])).toEqual([khac]);
  });

  it("nhật ký nói nhánh trống cùng chữ với sơ đồ", () => {
    const ke = (truoc: FlowGraph) => {
      const g = insertCondition(truoc, { from: "s" }).graph;
      const re = g.nodes.find((n) => n.kind === "condition")!;
      return keTheoNhanh({ op: "add", what: "condition", node: re.id } as never, g, [], ten)!.nhanh.join("\n");
    };
    expect(ke(so())).toContain(": không thêm bước duyệt");
    expect(ke(so())).not.toContain("không cần duyệt");
    const rong = { nodes: [{ id: "s", kind: "start", next: "e" }, { id: "e", kind: "end" }] } as unknown as FlowGraph;
    expect(ke(rong)).toContain(": không cần duyệt");
  });

  it("thêm một điều kiện là sửa một chỗ", () => {
    const truoc = so();
    const sau = insertCondition(truoc, { from: "s" }).graph;
    expect(soChoSua(truoc, sau)).toBe(1);
  });
});

describe("thẻ bước nêu tên vai", () => {
  const vai: TenGoi = { ...ten, vai: () => "Tổ trưởng SX" };
  const dong = (scope: string, tenHien: string, total = 6) =>
    ketQua({ kind: "role", role: "3", scope } as never, [], vai,
      { "3": { total, people: [{ id: "1", name: "Lê Trưởng" }] } } as never, tenHien);

  it("tên bước không có tên vai thì dòng hai nói vai nào", () => {
    expect(dong("unit", "Duyệt")).toBe("Tổ trưởng SX duyệt đơn phòng họ quản lý");
    expect(dong("ownUnit", "Duyệt")).toBe("Tổ trưởng SX duyệt đơn đúng phòng mình");
    expect(dong("all", "Duyệt")).toBe("6 người giữ vai Tổ trưởng SX");
    expect(dong("all", "Duyệt", 1)).toBe("Lê Trưởng giữ vai Tổ trưởng SX");
  });

  it("tên bước đã có tên vai thì không nhắc lại", () => {
    expect(dong("unit", "Tổ trưởng SX duyệt")).toBe("Chỉ duyệt đơn phòng họ quản lý");
    expect(dong("all", "tổ trưởng sx")).toBe("6 người giữ vai trò này");
  });
});
