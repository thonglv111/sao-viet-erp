// Hai việc phụ trên sơ đồ luồng: gom các nhánh chứng từ không đi thành một nhãn mờ (theo `run-fold.ts` của
// qt-mold), và nói một bước nằm trên nhánh nào.
import { duyetApi, type TruongLoai } from "../../../api/duyet";
import { indexNodes, type FlowGraph, type FlowNode } from "../../../lib/so-do-duyet/index.ts";
import { laDanhMuc } from "./chu";

/** Tên khách hàng, nhà cung cấp… mà điều kiện trên sơ đồ so với, theo khóa `trường:id`. */
export async function taiTenDanhMuc(token: string, loai: string, graph: FlowGraph, truong: readonly TruongLoai[]) {
  const can = new Map<string, Set<string>>();
  const danhMuc = new Set(truong.filter(laDanhMuc).map((t) => t.name));
  for (const n of graph.nodes) {
    if (n.kind !== "condition") continue;
    for (const c of n.branches.flatMap((b) => b.when ?? [])) {
      if (!danhMuc.has(c.field)) continue;
      for (const v of Array.isArray(c.value) ? c.value : [c.value]) {
        if (v !== undefined && v !== "") (can.get(c.field) ?? can.set(c.field, new Set()).get(c.field)!).add(String(v));
      }
    }
  }
  const ra: Record<string, string> = {};
  await Promise.all([...can].map(async ([field, ids]) => {
    const ds = await duyetApi.options(token, loai, field, { ids: [...ids].join(",") }).catch(() => []);
    for (const m of ds) ra[`${field}:${m.id}`] = m.name;
  }));
  return ra;
}

/** Khóa của nhánh đứng thay mọi nhánh chứng từ không đi. */
export const NHANH_KHAC = "~khac";

export function gomNhanh(graph: FlowGraph, duong: readonly string[] | undefined): { graph: FlowGraph; gom: ReadonlyMap<string, number> } {
  const gom = new Map<string, number>();
  if (!duong) return { graph, gom };
  const di = new Set(duong);
  const nodes = graph.nodes.map((node): FlowNode => {
    if (node.kind !== "condition") return node;
    const daDi = (next: string) => next !== node.join && di.has(next);
    const bo = node.branches.filter((b) => !daDi(b.next));
    if (!bo.length || bo.length === node.branches.length) return node;
    gom.set(node.id, bo.length);
    return {
      ...node,
      // Nhãn gom đứng ở chỗ nhánh bỏ đầu tiên.
      branches: node.branches.flatMap((b) => (daDi(b.next) ? [b] : b === bo[0] ? [{ key: NHANH_KHAC, active: true, next: node.join }] : [])),
    };
  });
  if (!gom.size) return { graph, gom };
  const moi = { ...graph, nodes };
  const byId = indexNodes(moi);
  const toi = new Set<string>();
  const di_ = (id: string) => {
    const n = byId.get(id);
    if (!n || toi.has(id)) return;
    toi.add(id);
    if (n.kind === "condition" || n.kind === "parallel") {
      n.branches.forEach((b) => di_(b.next));
      di_(n.join);
    } else if (n.kind !== "end") di_(n.next);
  };
  di_("start");
  return { graph: { ...moi, nodes: nodes.filter((n) => toi.has(n.id)) }, gom };
}

/** Các nhánh bao quanh một nút, ngoài cùng trước: `[chỗ rẽ, thứ tự nhánh]`. */
export function nhanhBao(graph: FlowGraph, dich: string): { re: string; i: number }[] {
  const byId = indexNodes(graph);
  const tim = (tu: string, dung: string | undefined, tren: { re: string; i: number }[]): { re: string; i: number }[] | null => {
    let id = tu;
    for (let buoc = 0; buoc < 1000 && id !== dung; buoc += 1) {
      if (id === dich) return tren;
      const n = byId.get(id);
      if (!n || n.kind === "end") return null;
      if (n.kind === "condition" || n.kind === "parallel") {
        for (const [i, b] of n.branches.entries()) {
          const thay = tim(b.next, n.join, [...tren, { re: n.id, i }]);
          if (thay) return thay;
        }
        const gop = byId.get(n.join);
        if (gop?.kind !== "join") return null;
        id = gop.next;
      } else id = n.next;
    }
    return null;
  };
  return tim("start", undefined, []) ?? [];
}
