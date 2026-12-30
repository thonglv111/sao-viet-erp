// Thẻ bước trên sơ đồ: dòng phụ trùng tên bước thì bỏ.
import { describe, expect, it } from "vitest";

import type { FlowGraph, StepNode } from "../../../lib/so-do-duyet/index.ts";
import { taoMoTa, type TenGoi } from "./chu";

const ten: TenGoi = { nguoi: (i) => ({ "1": "Admin", "2": "tro_ly_2" })[i] ?? i, vai: (i) => i, phong: (i) => i, danhMuc: (_f, i) => i };
const the = (title: string) => {
  const buoc = {
    id: "a", kind: "step", title, who: [{ kind: "user", userIds: ["1", "2"] }], returnTo: "end", resubmit: "restart", next: "end",
  } as unknown as StepNode;
  const graph = { schema: 2, nodes: [{ id: "start", kind: "start", next: "a" }, buoc, { id: "end", kind: "end" }] } as unknown as FlowGraph;
  return taoMoTa(graph, [], ten, {}).buoc(buoc, 1);
};

describe("thẻ bước không nói một điều hai lần", () => {
  it("bước chưa đặt tên, hay tên đã lưu chính là danh sách người, thì bỏ dòng phụ", () => {
    expect(the("")).toMatchObject({ title: "Admin, tro_ly_2", who: "" });
    expect(the("Admin, tro_ly_2")).toMatchObject({ who: "" });
  });
  it("bước đặt tên riêng thì vẫn nói ai duyệt", () => {
    expect(the("Kế toán duyệt")).toMatchObject({ who: "Admin, tro_ly_2" });
  });
});
