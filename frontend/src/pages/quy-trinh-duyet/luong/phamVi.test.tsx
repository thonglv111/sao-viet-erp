// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { normalizeGraph, type ApproverSource, type FlowGraph, type StepNode } from "../../../lib/so-do-duyet/index.ts";
import { taoMoTa, type TenGoi } from "./chu";
import { NguonDuyet } from "./NguonDuyet";
import type { NguCanh } from "./BangCauHinh";

afterEach(cleanup);

const ten: TenGoi = { nguoi: (i) => i, vai: (i) => (i === "3" ? "Trưởng ca" : i), phong: (i) => i, danhMuc: (_f, i) => i };
const nc = { truong: [], giu: {}, phong: [], ten, chiXem: false } as unknown as NguCanh;
const vai = (scope?: string) => ({ kind: "role", role: "3", ...(scope ? { scope } : {}) }) as unknown as ApproverSource;
const dangChon = () => screen.getByRole("group", { name: "Duyệt đơn của" })
  .querySelectorAll('[aria-pressed="true"]');

describe("phạm vi duyệt của người giữ vai trò", () => {
  it.each([
    [undefined, "Mọi phòng"],
    ["unit", "Phòng họ quản lý"],
    ["ownUnit", "Đúng phòng mình"],
  ])("mở luồng có scope %s thì chọn đúng nút %s", (scope, nhan) => {
    render(<NguonDuyet nguon={vai(scope)} nc={nc} onDoi={vi.fn()} />);
    expect([...dangChon()].map((b) => b.textContent)).toEqual([nhan]);
  });

  it("bấm Đúng phòng mình thì ghi ownUnit, bấm Mọi phòng thì bỏ scope", () => {
    const onDoi = vi.fn();
    const { rerender } = render(<NguonDuyet nguon={vai()} nc={nc} onDoi={onDoi} />);
    fireEvent.click(screen.getByRole("button", { name: "Đúng phòng mình" }));
    expect(onDoi).toHaveBeenLastCalledWith({ kind: "role", role: "3", scope: "ownUnit" });
    rerender(<NguonDuyet nguon={vai("ownUnit")} nc={nc} onDoi={onDoi} />);
    fireEvent.click(screen.getByRole("button", { name: "Mọi phòng" }));
    expect(onDoi).toHaveBeenLastCalledWith({ kind: "role", role: "3" });
  });

  it("giá trị lạ thì không nút nào được chọn và nói rõ", () => {
    render(<NguonDuyet nguon={vai("cuaToi")} nc={nc} onDoi={vi.fn()} />);
    expect(dangChon().length).toBe(0);
    expect(screen.getByText(/chưa nhận ra/)).toBeTruthy();
  });

  it("thẻ bước nói đúng phạm vi và lưu lại không mất ownUnit", () => {
    const buoc = {
      id: "a", kind: "step", title: "Duyệt", who: [vai("ownUnit")], decide: "one", returnTo: "end", resubmit: "restart",
      whenEmpty: "error", allowAdd: false, allowTransfer: false, next: "end", remindAfterHours: null,
      dueAfterHours: null, onOverdue: "escalate",
    } as unknown as StepNode;
    const graph = { schema: 2, nodes: [{ id: "start", kind: "start", next: "a" }, buoc, { id: "end", kind: "end" }] } as unknown as FlowGraph;
    expect(taoMoTa(graph, [], ten, {}).buoc(buoc, 1).who).toBe("Trưởng ca duyệt đơn đúng phòng mình");
    const sau = normalizeGraph(graph, { typeKey: "don_mua_hang", fields: {} });
    expect((sau.nodes.find((n) => n.id === "a") as StepNode).who[0]).toMatchObject({ scope: "ownUnit" });
  });
});
