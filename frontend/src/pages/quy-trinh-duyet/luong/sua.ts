// Trạng thái của trình sửa luồng: sơ đồ đang sửa, hoàn tác và làm lại (giữ 50 bước), cùng vài phép đọc
// trên sơ đồ mà thư viện không có. Chuyển từ `flow/model.ts` của qt-mold.
import { useCallback, useMemo, useReducer, useRef } from "react";

import {
  diffFlows, indexNodes, locate, type ConditionNode, type FlowGraph, type FlowIssue, type StepNode,
} from "../../../lib/so-do-duyet/index.ts";

interface LichSu {
  now: FlowGraph;
  past: readonly FlowGraph[];
  future: readonly FlowGraph[];
}

type Lenh =
  | { type: "sua"; graph: FlowGraph; gop?: boolean }
  | { type: "hoan" }
  | { type: "lam-lai" }
  | { type: "dat-lai"; graph: FlowGraph };

const GIU = 50;

function doi(s: LichSu, a: Lenh): LichSu {
  if (a.type === "dat-lai") return { now: a.graph, past: [], future: [] };
  if (a.type === "sua") {
    if (a.graph === s.now) return s;
    if (a.gop && s.past.length) return { now: a.graph, past: s.past, future: [] };
    return { now: a.graph, past: [...s.past, s.now].slice(-GIU), future: [] };
  }
  if (a.type === "hoan") {
    const truoc = s.past.at(-1);
    return truoc ? { now: truoc, past: s.past.slice(0, -1), future: [s.now, ...s.future] } : s;
  }
  const [sau, ...con] = s.future;
  return sau ? { now: sau, past: [...s.past, s.now], future: con } : s;
}

export function useLichSu(dau: FlowGraph) {
  const [s, gui] = useReducer(doi, { now: dau, past: [], future: [] });
  // Gõ liên tiếp trong cùng một ô là một bước hoàn tác: hết khi rời ô hoặc dừng gõ một giây.
  const go = useRef<{ o: Element; luc: number } | null>(null);
  const sua = useCallback((graph: FlowGraph) => {
    const o = document.activeElement;
    const oChu = o instanceof HTMLTextAreaElement || (o instanceof HTMLInputElement && o.type !== "checkbox" && o.type !== "radio");
    const gop = oChu && go.current?.o === o && Date.now() - go.current.luc < 1000;
    if (oChu && go.current?.o !== o) o.addEventListener("blur", () => { go.current = null; }, { once: true });
    go.current = oChu ? { o, luc: Date.now() } : null;
    gui({ type: "sua", graph, gop });
  }, []);
  const hoan = useCallback(() => { go.current = null; gui({ type: "hoan" }); }, []);
  const lamLai = useCallback(() => { go.current = null; gui({ type: "lam-lai" }); }, []);
  const datLai = useCallback((graph: FlowGraph) => { go.current = null; gui({ type: "dat-lai", graph }); }, []);
  return useMemo(
    () => ({ graph: s.now, hoanDuoc: s.past.length > 0, lamLaiDuoc: s.future.length > 0, sua, hoan, lamLai, datLai }),
    [s, sua, hoan, lamLai, datLai],
  );
}

/** Số thứ tự của từng bước theo đường đọc từ trên xuống ("Bước 3"). */
export function soBuoc(graph: FlowGraph): ReadonlyMap<string, number> {
  const byId = indexNodes(graph);
  const so = new Map<string, number>();
  let n = 0;
  const di = (tu: string, dung: string | undefined): void => {
    let id = tu;
    for (let chan = 0; chan < 2000 && id !== dung; chan += 1) {
      const node = byId.get(id);
      if (!node || node.kind === "end") return;
      if (node.kind === "step") so.set(node.id, ++n);
      if (node.kind === "condition" || node.kind === "parallel") {
        for (const nhanh of node.branches) di(nhanh.next, node.join);
        const gop = byId.get(node.join);
        id = gop?.kind === "join" ? gop.next : "";
        continue;
      }
      id = node.next;
    }
  };
  di("start", undefined);
  return so;
}

/** Các nút khác bản đã lưu (viền xanh trên thẻ, số chỗ đã sửa trên thanh lưu). */
export function cacChoSua(cu: FlowGraph, moi: FlowGraph): ReadonlySet<string> {
  const truoc = new Map(cu.nodes.map((n) => [n.id, JSON.stringify(n)]));
  const sua = new Set<string>();
  for (const n of moi.nodes) if (truoc.get(n.id) !== JSON.stringify(n)) sua.add(n.id);
  for (const id of truoc.keys()) if (!moi.nodes.some((n) => n.id === id)) sua.add(`-${id}`);
  return sua;
}

/** Số chỗ đã sửa đúng như nhật ký kể: thêm một điều kiện là một chỗ, dù đổi ba nút. */
export function soChoSua(cu: FlowGraph, moi: FlowGraph): number {
  return diffFlows(cu, moi).length;
}

/** Ô giá trị còn trống đã báo ngay dưới nhánh, đầu bảng không nhắc lại. */
export function loiDauBang(loi: readonly FlowIssue[]): readonly FlowIssue[] {
  return loi.filter((i) => !i.params?.empty);
}

/** Lỗi và lưu ý của một nút, lỗi đứng trước. */
export function loiTai(issues: readonly FlowIssue[], node: string, branch?: string): readonly FlowIssue[] {
  return issues
    .filter((i) => i.node === node && (branch === undefined || i.branch === branch))
    .sort((a, b) => (a.level === b.level ? 0 : a.level === "error" ? -1 : 1));
}

/** Bước vừa thêm chưa có người duyệt: thư viện không kiểm được nên trình sửa tự báo lỗi `noApprover`. */
export function themBuocTrong(graph: FlowGraph, issues: readonly FlowIssue[]): readonly FlowIssue[] {
  const da = new Set(issues.filter((i) => i.code === "noApprover").map((i) => i.node));
  const them: FlowIssue[] = graph.nodes
    .filter((n): n is StepNode => n.kind === "step" && n.who.length === 0 && !da.has(n.id))
    .map((n) => ({ code: "noApprover", level: "error", node: n.id, message: "" }));
  return them.length ? [...them, ...issues] : issues;
}

/** Câu ghi giữa một nhánh điều kiện không có bước, để nó không đọc như chỗ hở. */
export function nhanhTrong(
  graph: FlowGraph, fork: ConditionNode, nhanh: ConditionNode["branches"][number],
): "Không cần duyệt" | "Không thêm bước duyệt" | null {
  if (nhanh.next !== fork.join || nhanh.end === "refuse") return null;
  if (locate(graph).before.get(fork.id)?.length) return "Không thêm bước duyệt";
  const byId = indexNodes(graph);
  let node = byId.get(fork.join);
  for (let chan = 0; node && node.kind !== "end" && chan < 200; chan += 1) {
    if (node.kind !== "join") return "Không thêm bước duyệt";
    node = byId.get(node.next);
  }
  return "Không cần duyệt";
}

/** Ô giá trị hay mốc còn trống: chặn lưu, vì để trống mà lưu thì nhánh đổi nghĩa mà không ai biết. */
export function thieuGiaTri(graph: FlowGraph): FlowIssue[] {
  const ra: FlowIssue[] = [];
  const trong = (v: unknown) => v === "" || v === undefined || (Array.isArray(v) && !v.length);
  const loi = (node: string, branch: string) =>
    ra.push({ code: "field", level: "error", node, branch, message: "Chưa nhập giá trị.", params: { empty: true } });
  for (const n of graph.nodes) {
    if (n.kind !== "condition") continue;
    if (n.rule.kind === "ranges") {
      n.rule.bounds.forEach((b, i) => { if (trong(b)) loi(n.id, n.branches[i]!.key); });
      continue;
    }
    for (const nhanh of n.branches) {
      if ((nhanh.when ?? []).some((c) => c.op !== "empty" && c.op !== "notEmpty" && trong(c.value))) loi(n.id, nhanh.key);
    }
  }
  return ra;
}

/** Chuyển chỗ rẽ chưa đặt điều kiện nào sang chia theo mốc: giữ nguyên nhánh và bước, mốc để trống. */
export function sangMoc(graph: FlowGraph, id: string, field: string): FlowGraph {
  return {
    ...graph,
    nodes: graph.nodes.map((n) => (n.id === id && n.kind === "condition"
      ? {
        ...n,
        rule: { kind: "ranges" as const, field, bounds: n.branches.slice(1).map(() => ""), empty: n.branches[0]!.key },
        branches: n.branches.map(({ when: _bo, ...b }) => b),
      }
      : n)),
  };
}
