import { indexNodes, type FlowGraph, type FlowNode, type NodeIndex } from './types.ts';

/** Sizes in pixels. The step card is 240 wide (docs/design/luong-duyet-dag.md, 5.2). */
export interface LayoutOptions {
  readonly nodeWidth?: number;
  readonly stepHeight?: number;
  /** The words "Người lập gửi duyệt" and "Ghi sổ" at the top and the bottom: no frame. */
  readonly labelHeight?: number;
  readonly gapX?: number;
  readonly gapY?: number;
  /** A Điều kiện or Song song card (two lines): `stepHeight` when absent. */
  readonly forkHeight?: number;
  /** Between a fork card and the first row of its branches (room for the branch names). `gapY` when absent. */
  readonly forkGap?: number;
  /** Between the last row of the branches and the join. `gapY` when absent. */
  readonly joinGap?: number;
  /** The height of one card whose text needs more lines than the standard; `undefined` keeps the standard one. */
  readonly heightFor?: (node: FlowNode) => number | undefined;
}

export interface PlacedNode {
  readonly id: string;
  readonly kind: FlowNode['kind'];
  readonly x: number;
  readonly y: number;
  readonly width: number;
  /** A join has no height: it is the line where the branches meet. */
  readonly height: number;
}

export interface PlacedEdge {
  readonly id: string;
  readonly from: string;
  readonly to: string;
  /** The branch this edge opens, for the label written on it. */
  readonly branch?: string;
}

/** Where a branch of a fork stands: the middle of its column and the top of its first row (an empty branch has no node, only this). */
export interface PlacedBranch {
  readonly fork: string;
  readonly branch: string;
  readonly cx: number;
  readonly y: number;
}

export interface Layout {
  readonly nodes: PlacedNode[];
  readonly slots: PlacedBranch[];
  readonly edges: PlacedEdge[];
  readonly width: number;
  readonly height: number;
}

interface Sizes {
  readonly w: number;
  readonly h: number;
  readonly fh: number;
  readonly fg: number;
  readonly jg: number;
  readonly label: number;
  readonly gx: number;
  readonly gy: number;
}

interface Box {
  readonly width: number;
  readonly height: number;
}

/**
 * Places a series-parallel diagram from the top down in one recursive pass (O(n)): a sequence is a column, a fork
 * lays its branches side by side under its card and meets again at its join. No library, no asynchronous step: the
 * editor lays out on every edit in under a millisecond for 80 nodes.
 */
export function layoutFlow(
  graph: FlowGraph,
  options: LayoutOptions = {},
): Layout {
  const sizes: Sizes = {
    w: options.nodeWidth ?? 240,
    h: options.stepHeight ?? 56,
    fh: options.forkHeight ?? options.stepHeight ?? 56,
    label: options.labelHeight ?? 24,
    gx: options.gapX ?? 32,
    gy: options.gapY ?? 40,
    fg: options.forkGap ?? options.gapY ?? 40,
    jg: options.joinGap ?? options.gapY ?? 40,
  };
  const byId = indexNodes(graph);
  const placed: PlacedNode[] = [];
  const slots: PlacedBranch[] = [];
  const edges: PlacedEdge[] = [];
  const memo = new Map<string, Box>();

  const heightOf = (node: FlowNode): number =>
    options.heightFor?.(node) ??
    (node.kind === 'start' || node.kind === 'end'
      ? sizes.label
      : node.kind === 'join'
        ? 0
        : node.kind === 'condition' || node.kind === 'parallel'
          ? sizes.fh
          : sizes.h);

  /** Width and height of the sequence that starts at `from` and stops before `stop`. */
  const measure = (from: string, stop: string | undefined): Box => {
    const key = `${from}>${stop ?? ''}`;
    const known = memo.get(key);
    if (known) return known;
    let width = 0;
    let height = 0;
    let current = from;
    for (let guard = 0; guard < 1000 && current !== stop; guard += 1) {
      const node = byId.get(current);
      if (!node) break;
      if (node.kind === 'condition' || node.kind === 'parallel') {
        const inner = node.branches.map((branch) =>
          measure(branch.next, node.join),
        );
        const spread =
          inner.reduce((sum, box) => sum + Math.max(box.width, sizes.w), 0) +
          sizes.gx * (inner.length - 1);
        width = Math.max(width, spread);
        height +=
          heightOf(node) +
          sizes.fg +
          Math.max(...inner.map((box) => box.height)) +
          (inner.some((box) => box.height > 0) ? sizes.jg : 0);
        const join = byId.get(node.join);
        current = join && join.kind === 'join' ? join.next : '';
        if (current) height += sizes.gy;
        continue;
      }
      width = Math.max(width, node.kind === 'step' ? sizes.w : sizes.w);
      height += heightOf(node);
      if (node.kind === 'end') break;
      current = node.kind === 'join' ? node.next : (node as { next: string }).next;
      if (current !== stop) height += sizes.gy;
    }
    const box = { width, height };
    memo.set(key, box);
    return box;
  };

  /** Places the sequence with its middle line at `cx`, its top at `y`; returns the y after its last node. */
  const place = (
    from: string,
    stop: string | undefined,
    cx: number,
    top: number,
  ): number => {
    let y = top;
    let current = from;
    for (let guard = 0; guard < 1000 && current !== stop; guard += 1) {
      const node = byId.get(current);
      if (!node) break;
      if (node.kind === 'condition' || node.kind === 'parallel') {
        const forkH = heightOf(node);
        placed.push({
          id: node.id,
          kind: node.kind,
          x: cx - sizes.w / 2,
          y,
          width: sizes.w,
          height: forkH,
        });
        const boxes = node.branches.map((branch) =>
          measure(branch.next, node.join),
        );
        const widths = boxes.map((box) => Math.max(box.width, sizes.w));
        const spread =
          widths.reduce((sum, value) => sum + value, 0) +
          sizes.gx * (widths.length - 1);
        let left = cx - spread / 2;
        const branchTop = y + forkH + sizes.fg;
        let bottom = branchTop;
        for (const [index, branch] of node.branches.entries()) {
          const middle = left + widths[index] / 2;
          slots.push({ fork: node.id, branch: branch.key, cx: middle, y: branchTop });
          const end = place(branch.next, node.join, middle, branchTop);
          bottom = Math.max(bottom, end);
          left += widths[index] + sizes.gx;
        }
        const join = byId.get(node.join);
        const joinY = bottom + (bottom > branchTop ? sizes.jg : 0);
        if (join && join.kind === 'join') {
          placed.push({
            id: join.id,
            kind: 'join',
            x: cx - spread / 2,
            y: joinY,
            width: spread,
            height: 0,
          });
          y = joinY;
          current = join.next;
          if (current !== stop) y += sizes.gy;
        } else current = '';
        continue;
      }
      const height = heightOf(node);
      placed.push({
        id: node.id,
        kind: node.kind,
        x: cx - sizes.w / 2,
        y,
        width: sizes.w,
        height,
      });
      y += height;
      if (node.kind === 'end') break;
      current = node.next;
      if (current !== stop) y += sizes.gy;
    }
    return y;
  };

  const box = measure('start', undefined);
  const cx = Math.max(box.width, sizes.w) / 2;
  place('start', undefined, cx, 0);
  edgesOf(byId, edges);
  return {
    nodes: placed,
    slots,
    edges,
    width: Math.max(box.width, sizes.w),
    height: box.height,
  };
}

/** The edges: each node to the next, a fork to the first node of each branch, the last of a branch to the join. */
function edgesOf(byId: NodeIndex, edges: PlacedEdge[]): void {
  const edge = (from: string, to: string, branch?: string) =>
    edges.push({
      id: branch ? `${from}:${branch}>${to}` : `${from}>${to}`,
      from,
      to,
      ...(branch ? { branch } : {}),
    });
  for (const node of byId.values()) {
    if (node.kind === 'start' || node.kind === 'step' || node.kind === 'join')
      edge(node.id, node.next);
    else if (node.kind === 'condition' || node.kind === 'parallel')
      for (const branch of node.branches)
        edge(node.id, branch.next, branch.key);
  }
}
