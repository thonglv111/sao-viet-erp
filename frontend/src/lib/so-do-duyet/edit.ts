import {
  indexNodes,
  type Branch,
  type ConditionBranch,
  type ConditionNode,
  type FlowCondition,
  type FlowGraph,
  type FlowNode,
  type JoinNode,
  type ParallelNode,
  type ResubmitMode,
  type ReturnTarget,
  type StepNode,
} from './types.ts';

/**
 * The editor's moves on a diagram, as pure functions on an immutable `FlowGraph` (docs/design/luong-duyet-dag.md, 5.3,
 * 5.4, 9). Every move keeps the diagram a series-parallel one: a node is added on an edge ("+"), a node that opens
 * branches comes with its join, and what follows the edge stays after the join. The browser's editor and the AI's
 * proposal tool both build diagrams with these, so neither can produce a shape `checkFlow` calls R1 to R4.
 */

/** A place on the diagram where something can be put: right after a node, or at the head of one branch of a fork. */
export interface Place {
  /** A start, step or join node (its `next`), or a Điều kiện or Song song node together with `branch`. */
  readonly from: string;
  readonly branch?: string;
}

export const placeKey = (place: Place): string =>
  place.branch ? `${place.from}:${place.branch}` : place.from;

type Forkish = ConditionNode | ParallelNode;
const isFork = (node: FlowNode | undefined): node is Forkish =>
  node?.kind === 'condition' || node?.kind === 'parallel';

/** What the place points at now. */
export function targetOf(graph: FlowGraph, place: Place): string | undefined {
  const node = graph.nodes.find((item) => item.id === place.from);
  if (!node) return undefined;
  if (isFork(node))
    return node.branches.find((branch) => branch.key === place.branch)?.next;
  return node.kind === 'end' ? undefined : node.next;
}

function pointTo(node: FlowNode, branch: string | undefined, to: string): FlowNode {
  if (node.kind === 'condition')
    return {
      ...node,
      branches: node.branches.map((item) =>
        item.key === branch ? { ...item, next: to } : item,
      ),
    };
  if (node.kind === 'parallel')
    return {
      ...node,
      branches: node.branches.map((item) =>
        item.key === branch ? { ...item, next: to } : item,
      ),
    };
  if (node.kind === 'end') return node;
  return { ...node, next: to };
}

/** The graph with `changes` swapped in by id, `removed` dropped and `added` appended. */
function patched(
  graph: FlowGraph,
  changes: ReadonlyMap<string, FlowNode>,
  removed: ReadonlySet<string> = new Set(),
  added: readonly FlowNode[] = [],
): FlowGraph {
  return {
    schema: 2,
    nodes: [
      ...graph.nodes
        .filter((node) => !removed.has(node.id))
        .map((node) => changes.get(node.id) ?? node),
      ...added,
    ],
  };
}

/** Everything that points at `id`: the places a move of `id` has to repair. */
export function pointersTo(graph: FlowGraph, id: string): Place[] {
  const found: Place[] = [];
  for (const node of graph.nodes) {
    if (isFork(node)) {
      for (const branch of node.branches)
        if (branch.next === id) found.push({ from: node.id, branch: branch.key });
    } else if (node.kind !== 'end' && node.next === id) found.push({ from: node.id });
  }
  return found;
}

export function freshId(graph: FlowGraph, prefix: string): string {
  const used = new Set(graph.nodes.map((node) => node.id));
  for (let n = 1; ; n += 1) if (!used.has(`${prefix}${n}`)) return `${prefix}${n}`;
}

const freshKey = (branches: readonly Branch[], prefix = 'b'): string => {
  const used = new Set(branches.map((branch) => branch.key));
  for (let n = 1; ; n += 1) if (!used.has(`${prefix}${n}`)) return `${prefix}${n}`;
};

// ---------------------------------------------------------------------------------------------------------------
// Where a node stands: the step above it and the steps every path to it goes through
// ---------------------------------------------------------------------------------------------------------------

export interface Locations {
  /** The step right above the node on the path (the one a new step copies its way of rejecting from). */
  readonly above: ReadonlyMap<string, string | undefined>;
  /** The steps every path from the start to the node goes through, nearest last (R15's valid targets). */
  readonly before: ReadonlyMap<string, readonly string[]>;
}

/** One walk of the diagram, O(n): for every node, the step above it and the steps that dominate it. */
export function locate(graph: FlowGraph): Locations {
  const byId = indexNodes(graph);
  const above = new Map<string, string | undefined>();
  const before = new Map<string, readonly string[]>();
  let guard = 0;
  const walk = (from: string, stop: string | undefined, prefix: readonly string[]): void => {
    let current = from;
    let path = prefix;
    while (current !== stop && guard < 20_000) {
      guard += 1;
      const node = byId.get(current);
      if (!node || before.has(node.id)) return;
      above.set(node.id, path.at(-1));
      before.set(node.id, path);
      if (node.kind === 'end') return;
      if (isFork(node)) {
        for (const branch of node.branches) walk(branch.next, node.join, path);
        const join = byId.get(node.join);
        if (join?.kind !== 'join') return;
        above.set(join.id, path.at(-1));
        before.set(join.id, path);
        current = join.next;
        continue;
      }
      if (node.kind === 'step') path = [...path, node.id];
      current = node.next;
    }
  };
  walk('start', undefined, []);
  return { above, before };
}

/** The steps a rejection at `stepId` may be sent back to ("Một bước ở trên…"): R15's valid ones. */
export function returnSteps(graph: FlowGraph, stepId: string): string[] {
  return [...(locate(graph).before.get(stepId) ?? [])];
}

/** The step right above a place, for the way of rejecting a new step copies. */
function stepAboveAt(graph: FlowGraph, place: Place): StepNode | undefined {
  const node = graph.nodes.find((item) => item.id === place.from);
  if (!node) return undefined;
  const loc = locate(graph);
  const id = node.kind === 'step' ? node.id : loc.above.get(node.id);
  const found = id ? graph.nodes.find((item) => item.id === id) : undefined;
  return found?.kind === 'step' ? found : undefined;
}

// ---------------------------------------------------------------------------------------------------------------
// Adding
// ---------------------------------------------------------------------------------------------------------------

/** A step with the defaults of a new one; `returnTo` and `resubmit` come from the step above (docs 3.1). */
export function blankStep(
  id: string,
  next: string,
  above?: StepNode,
): StepNode {
  const returnTo: ReturnTarget =
    above?.returnTo === 'step' ? 'previous' : (above?.returnTo ?? 'submitter');
  const resubmit: ResubmitMode = above?.resubmit ?? 'restart';
  return {
    id,
    kind: 'step',
    next,
    title: '',
    who: [],
    decide: 'one',
    whenEmpty: 'skip',
    remindAfterHours: null,
    dueAfterHours: null,
    onOverdue: 'none',
    returnTo: above ? returnTo : 'submitter',
    resubmit,
    allowAdd: false,
    allowTransfer: false,
  };
}

export interface Added {
  readonly graph: FlowGraph;
  readonly id: string;
}

/** Puts a step on an edge. `init` fills what the caller already knows (a pasted step, a role picked). */
export function insertStep(
  graph: FlowGraph,
  place: Place,
  init: Partial<StepNode> = {},
): Added {
  const target = targetOf(graph, place);
  if (target === undefined) return { graph, id: '' };
  const id = freshId(graph, 's');
  const base = blankStep(id, target, stepAboveAt(graph, place));
  const step: StepNode = { ...base, ...init, id, next: target };
  const node = graph.nodes.find((item) => item.id === place.from)!;
  return {
    id,
    graph: patched(
      graph,
      new Map([[node.id, pointTo(node, place.branch, id)]]),
      new Set(),
      [step],
    ),
  };
}

/**
 * Puts a Điều kiện on an edge. With a number or date `field`, by ranges with one bound; without, by rules with one
 * unfinished branch and "Còn lại" (docs 5.3). Both branches are empty: what followed the edge now follows the join.
 */
export function insertCondition(
  graph: FlowGraph,
  place: Place,
  by?: { readonly field: string; readonly bound: number | string },
): Added {
  const target = targetOf(graph, place);
  if (target === undefined) return { graph, id: '' };
  const id = freshId(graph, 'c');
  const joinId = freshId(graph, 'j');
  const join: JoinNode = { id: joinId, kind: 'join', of: id, next: target };
  const node: ConditionNode = by
    ? {
        id,
        kind: 'condition',
        join: joinId,
        rule: { kind: 'ranges', field: by.field, bounds: [by.bound], empty: 'b1' },
        branches: [
          { key: 'b1', active: true, next: joinId },
          { key: 'b2', active: true, next: joinId },
        ],
      }
    : {
        id,
        kind: 'condition',
        join: joinId,
        rule: { kind: 'rules' },
        branches: [
          { key: 'b1', active: true, next: joinId },
          { key: 'b2', active: true, next: joinId },
        ],
      };
  const from = graph.nodes.find((item) => item.id === place.from)!;
  return {
    id,
    graph: patched(
      graph,
      new Map([[from.id, pointTo(from, place.branch, id)]]),
      new Set(),
      [node, join],
    ),
  };
}

export function insertParallel(graph: FlowGraph, place: Place): Added {
  const target = targetOf(graph, place);
  if (target === undefined) return { graph, id: '' };
  const id = freshId(graph, 'p');
  const joinId = freshId(graph, 'j');
  const node: ParallelNode = {
    id,
    kind: 'parallel',
    join: joinId,
    whenAllEmpty: 'skip',
    branches: [
      { key: 'b1', active: true, next: joinId },
      { key: 'b2', active: true, next: joinId },
    ],
  };
  const from = graph.nodes.find((item) => item.id === place.from)!;
  return {
    id,
    graph: patched(
      graph,
      new Map([[from.id, pointTo(from, place.branch, id)]]),
      new Set(),
      [node, { id: joinId, kind: 'join', of: id, next: target }],
    ),
  };
}

// ---------------------------------------------------------------------------------------------------------------
// Removing
// ---------------------------------------------------------------------------------------------------------------

/** Every node from `from` up to, not including, `stop`: a whole branch with whatever it opens. */
export function rangeOf(graph: FlowGraph, from: string, stop: string): string[] {
  const byId = indexNodes(graph);
  const found: string[] = [];
  const seen = new Set<string>();
  const queue = [from];
  while (queue.length) {
    const id = queue.pop()!;
    if (id === stop || seen.has(id)) continue;
    seen.add(id);
    const node = byId.get(id);
    if (!node) continue;
    found.push(id);
    if (isFork(node)) for (const branch of node.branches) queue.push(branch.next);
    else if (node.kind !== 'end') queue.push(node.next);
  }
  return found;
}

/** How many steps a branch holds (a nested fork's included). */
export function stepsIn(graph: FlowGraph, from: string, stop: string): number {
  const byId = indexNodes(graph);
  return rangeOf(graph, from, stop).filter((id) => byId.get(id)?.kind === 'step')
    .length;
}

/**
 * Takes a node out. A step leaves what is around it joined. A Điều kiện or Song song leaves with its join and its
 * branches, keeping the steps of the branch `keep` (default the last, "Còn lại") in a row where the node stood.
 * Start, end and join cannot be taken out.
 */
export function removeNode(graph: FlowGraph, id: string, keep?: string): FlowGraph {
  const byId = indexNodes(graph);
  const node = byId.get(id);
  if (!node || node.kind === 'start' || node.kind === 'end' || node.kind === 'join')
    return graph;
  const changes = new Map<string, FlowNode>();
  const removed = new Set<string>([id]);
  const repoint = (to: string): void => {
    for (const place of pointersTo(graph, id)) {
      const holder = changes.get(place.from) ?? byId.get(place.from)!;
      changes.set(place.from, pointTo(holder, place.branch, to));
    }
  };
  if (node.kind === 'step') {
    repoint(node.next);
    return patched(graph, changes, removed);
  }
  const join = byId.get(node.join) as JoinNode;
  removed.add(join.id);
  const kept = node.branches.find((branch) => branch.key === keep) ??
    node.branches.at(-1)!;
  for (const branch of node.branches)
    if (branch.key !== kept.key)
      for (const gone of rangeOf(graph, branch.next, join.id)) removed.add(gone);
  if (kept.next === join.id) repoint(join.next);
  else {
    repoint(kept.next);
    // The last node of the kept row used to lead to the join: it now leads to what followed the join.
    for (const item of graph.nodes)
      if (
        !removed.has(item.id) &&
        item.kind !== 'end' &&
        !isFork(item) &&
        item.next === join.id
      )
        changes.set(item.id, pointTo(item, undefined, join.next));
  }
  return patched(graph, changes, removed);
}

// ---------------------------------------------------------------------------------------------------------------
// Moving and copying a step
// ---------------------------------------------------------------------------------------------------------------

/** Swaps a step with the step right after it in the same row; false when it has none. */
export function canMoveDown(graph: FlowGraph, id: string): boolean {
  const byId = indexNodes(graph);
  const node = byId.get(id);
  return node?.kind === 'step' && byId.get(node.next)?.kind === 'step';
}

export function canMoveUp(graph: FlowGraph, id: string): boolean {
  const byId = indexNodes(graph);
  return pointersTo(graph, id).some(
    (place) => byId.get(place.from)?.kind === 'step',
  );
}

export function moveStep(
  graph: FlowGraph,
  id: string,
  direction: 'up' | 'down',
): FlowGraph {
  const byId = indexNodes(graph);
  if (direction === 'up') {
    const before = pointersTo(graph, id).find(
      (place) => byId.get(place.from)?.kind === 'step',
    );
    return before ? moveStep(graph, before.from, 'down') : graph;
  }
  const first = byId.get(id);
  if (first?.kind !== 'step') return graph;
  const second = byId.get(first.next);
  if (second?.kind !== 'step') return graph;
  const changes = new Map<string, FlowNode>();
  for (const place of pointersTo(graph, id)) {
    const holder = changes.get(place.from) ?? byId.get(place.from)!;
    changes.set(place.from, pointTo(holder, place.branch, second.id));
  }
  changes.set(second.id, { ...second, next: first.id });
  changes.set(first.id, { ...first, next: second.next });
  return patched(graph, changes);
}

/** The settings of a step to paste elsewhere: everything but where it stands. */
export function copyOfStep(graph: FlowGraph, id: string): Partial<StepNode> | undefined {
  const node = graph.nodes.find((item) => item.id === id);
  if (node?.kind !== 'step') return undefined;
  const { id: _id, next: _next, kind: _kind, returnStep: _returnStep, ...rest } = node;
  return { ...rest, returnTo: rest.returnTo === 'step' ? 'previous' : rest.returnTo };
}

/**
 * "Chuyển vào nhánh…" (docs 5.3): takes a step out of where it stands and puts it first in a branch of a Điều kiện
 * or Song song. The step keeps its settings and gets a new id; a rejection that pointed at it by id is reported by
 * `checkFlow` (R15) like any other step that moved. Returns the graph unchanged and `id: ''` when the branch is not
 * there or lies inside the step's own branches.
 */
export function moveStepInto(graph: FlowGraph, id: string, place: Place): Added {
  const step = graph.nodes.find((item) => item.id === id);
  if (step?.kind !== 'step' || place.from === id || !place.branch)
    return { graph, id: '' };
  const without = removeNode(graph, id);
  return insertStep(without, place, copyOfStep(graph, id) ?? {});
}

// ---------------------------------------------------------------------------------------------------------------
// Editing one node
// ---------------------------------------------------------------------------------------------------------------

export function patchStep(
  graph: FlowGraph,
  id: string,
  patch: Partial<Omit<StepNode, 'id' | 'kind' | 'next'>>,
): FlowGraph {
  return patched(
    graph,
    new Map(
      graph.nodes.flatMap((node): [string, FlowNode][] =>
        node.id === id && node.kind === 'step' ? [[id, { ...node, ...patch }]] : [],
      ),
    ),
  );
}

export function patchBranch(
  graph: FlowGraph,
  forkId: string,
  key: string,
  patch: Partial<Omit<ConditionBranch, 'key' | 'next'>>,
): FlowGraph {
  const node = graph.nodes.find((item) => item.id === forkId);
  if (!isFork(node)) return graph;
  const branches = node.branches.map((branch) =>
    branch.key === key ? { ...branch, ...patch } : branch,
  );
  return patched(graph, new Map([[forkId, { ...node, branches } as FlowNode]]));
}

export function patchFork(
  graph: FlowGraph,
  id: string,
  patch: Partial<Pick<ParallelNode, 'whenAllEmpty'>>,
): FlowGraph {
  const node = graph.nodes.find((item) => item.id === id);
  return node?.kind === 'parallel'
    ? patched(graph, new Map([[id, { ...node, ...patch }]]))
    : graph;
}

/** Sets how a step sends a rejection back (what the "Từ chối →" line on its card says). */
export function setReject(
  graph: FlowGraph,
  id: string,
  reject: {
    readonly returnTo: ReturnTarget;
    readonly returnStep?: string;
    readonly resubmit: ResubmitMode;
  },
): FlowGraph {
  return patched(
    graph,
    new Map(
      graph.nodes.flatMap((node): [string, FlowNode][] => {
        if (node.id !== id || node.kind !== 'step') return [];
        const { returnStep: _drop, ...rest } = node;
        return [
          [
            id,
            {
              ...rest,
              returnTo: reject.returnTo,
              ...(reject.returnTo === 'step' && reject.returnStep
                ? { returnStep: reject.returnStep }
                : {}),
              resubmit: reject.resubmit,
            },
          ],
        ];
      }),
    ),
  );
}

/** "Áp cách này cho mọi bước": one way of rejecting for every step; a step that has no step above it goes to the submitter. */
export function setRejectEverywhere(
  graph: FlowGraph,
  reject: {
    readonly returnTo: ReturnTarget;
    readonly resubmit: ResubmitMode;
  },
): FlowGraph {
  const above = locate(graph).above;
  return patched(
    graph,
    new Map(
      graph.nodes.flatMap((node): [string, FlowNode][] => {
        if (node.kind !== 'step') return [];
        const { returnStep: _drop, ...rest } = node;
        const back =
          (reject.returnTo === 'previous' || reject.returnTo === 'step') &&
          !above.get(node.id)
            ? 'submitter'
            : reject.returnTo === 'step'
              ? 'previous'
              : reject.returnTo;
        return [[node.id, { ...rest, returnTo: back, resubmit: reject.resubmit }]];
      }),
    ),
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Branches
// ---------------------------------------------------------------------------------------------------------------

/** Copies the nodes of one row with fresh ids, so a new branch starts as its neighbour's twin (docs 5.4, "Thêm mốc"). */
function cloneRow(
  graph: FlowGraph,
  from: string,
  stop: string,
  newStop: string,
): { nodes: FlowNode[]; first: string } {
  const ids = rangeOf(graph, from, stop);
  if (!ids.length) return { nodes: [], first: newStop };
  const byId = indexNodes(graph);
  let scratch = graph;
  const names = new Map<string, string>();
  for (const id of ids) {
    const node = byId.get(id)!;
    const prefix = node.kind === 'step' ? 's' : node.kind === 'condition' ? 'c' : node.kind === 'parallel' ? 'p' : 'j';
    const next = freshId(scratch, prefix);
    names.set(id, next);
    scratch = { schema: 2, nodes: [...scratch.nodes, blankStep(next, stop)] };
  }
  const map = (id: string): string => names.get(id) ?? (id === stop ? newStop : id);
  const nodes = ids.map((id): FlowNode => {
    const node = byId.get(id)!;
    const renamed = names.get(id)!;
    if (node.kind === 'step')
      return {
        ...node,
        id: renamed,
        next: map(node.next),
        ...(node.returnStep ? { returnStep: names.get(node.returnStep) ?? node.returnStep } : {}),
      };
    if (node.kind === 'join')
      return { ...node, id: renamed, of: map(node.of), next: map(node.next) };
    if (isFork(node))
      return {
        ...node,
        id: renamed,
        join: map(node.join),
        branches: node.branches.map((branch) => ({ ...branch, next: map(branch.next) })),
      } as FlowNode;
    return node;
  });
  return { nodes, first: map(from) };
}

/** A new branch for a Song song, or for the rules of a Điều kiện, before "Còn lại"; empty. */
export function addBranch(graph: FlowGraph, forkId: string): FlowGraph {
  const node = graph.nodes.find((item) => item.id === forkId);
  if (!isFork(node)) return graph;
  const key = freshKey(node.branches);
  const fresh: Branch = { key, active: true, next: node.join };
  if (node.kind === 'parallel')
    return patched(graph, new Map([[forkId, { ...node, branches: [...node.branches, fresh] }]]));
  if (node.rule.kind === 'ranges') return graph;
  const last = node.branches.at(-1)!;
  return patched(
    graph,
    new Map([
      [forkId, { ...node, branches: [...node.branches.slice(0, -1), fresh, last] }],
    ]),
  );
}

/** Takes a branch out with what it holds. A Điều kiện keeps two branches and its "Còn lại". */
export function removeBranch(graph: FlowGraph, forkId: string, key: string): FlowGraph {
  const node = graph.nodes.find((item) => item.id === forkId);
  if (!isFork(node) || node.branches.length <= 2) return graph;
  const index = node.branches.findIndex((branch) => branch.key === key);
  if (index < 0) return graph;
  if (node.kind === 'condition' && (index === node.branches.length - 1 || node.rule.kind === 'ranges'))
    return graph;
  const gone = new Set(rangeOf(graph, node.branches[index]!.next, node.join));
  return patched(
    graph,
    new Map([[forkId, { ...node, branches: node.branches.filter((branch) => branch.key !== key) } as FlowNode]]),
    gone,
  );
}

/** Moves a rules branch up or down among the ones with a condition ("Lên", "Xuống"); "Còn lại" stays last. */
export function moveBranch(
  graph: FlowGraph,
  forkId: string,
  key: string,
  direction: 'up' | 'down',
): FlowGraph {
  const node = graph.nodes.find((item) => item.id === forkId);
  if (node?.kind !== 'condition' || node.rule.kind !== 'rules') return graph;
  const index = node.branches.findIndex((branch) => branch.key === key);
  const to = direction === 'up' ? index - 1 : index + 1;
  if (index < 0 || to < 0 || to >= node.branches.length - 1 || index >= node.branches.length - 1)
    return graph;
  const branches = [...node.branches];
  [branches[index], branches[to]] = [branches[to]!, branches[index]!];
  return patched(graph, new Map([[forkId, { ...node, branches }]]));
}

export function setBranchConditions(
  graph: FlowGraph,
  forkId: string,
  key: string,
  when: readonly FlowCondition[],
): FlowGraph {
  const node = graph.nodes.find((item) => item.id === forkId);
  if (node?.kind !== 'condition') return graph;
  return patched(
    graph,
    new Map([
      [
        forkId,
        {
          ...node,
          branches: node.branches.map((branch) => {
            if (branch.key !== key) return branch;
            const { when: _drop, ...rest } = branch;
            return when.length ? { ...rest, when } : rest;
          }),
        },
      ],
    ]),
  );
}

// ---------------------------------------------------------------------------------------------------------------
// A Điều kiện by ranges: its field and its bounds
// ---------------------------------------------------------------------------------------------------------------

const rangesOf = (node: ConditionNode) =>
  node.rule.kind === 'ranges' ? node.rule : undefined;

export function setRangeField(
  graph: FlowGraph,
  id: string,
  field: string,
  bounds?: readonly (number | string)[],
): FlowGraph {
  const node = graph.nodes.find((item) => item.id === id);
  const rule = node?.kind === 'condition' ? rangesOf(node) : undefined;
  if (node?.kind !== 'condition' || !rule) return graph;
  return patched(
    graph,
    new Map([[id, { ...node, rule: { ...rule, field, bounds: bounds ?? rule.bounds } }]]),
  );
}

export function setBound(
  graph: FlowGraph,
  id: string,
  index: number,
  value: number | string,
): FlowGraph {
  const node = graph.nodes.find((item) => item.id === id);
  const rule = node?.kind === 'condition' ? rangesOf(node) : undefined;
  if (node?.kind !== 'condition' || !rule || index < 0 || index >= rule.bounds.length)
    return graph;
  const bounds = rule.bounds.map((bound, at) => (at === index ? value : bound));
  return patched(graph, new Map([[id, { ...node, rule: { ...rule, bounds } }]]));
}

/**
 * "Thêm mốc": a new bound above the last one (or at `value`), and a new branch for the range it opens, a copy of the
 * steps of the branch it was split from, so the split changes nothing until the person changes it.
 */
export function addBound(
  graph: FlowGraph,
  id: string,
  value: number | string,
): FlowGraph {
  const node = graph.nodes.find((item) => item.id === id);
  const rule = node?.kind === 'condition' ? rangesOf(node) : undefined;
  if (node?.kind !== 'condition' || !rule || rule.bounds.length >= 9) return graph;
  const bounds = [...rule.bounds];
  let place = bounds.findIndex((bound) => bound > value);
  if (place < 0) place = bounds.length;
  bounds.splice(place, 0, value);
  // The range at `place` is split in two: the old branch keeps the lower part, a twin takes the upper part.
  const source = node.branches[place]!;
  const key = freshKey(node.branches);
  const copy = cloneRow(graph, source.next, node.join, node.join);
  const fresh: ConditionBranch = {
    key,
    active: true,
    next: copy.first,
    ...(source.end ? { end: source.end } : {}),
  };
  const branches = [...node.branches];
  branches.splice(place + 1, 0, fresh);
  return patched(
    graph,
    new Map([[id, { ...node, rule: { ...rule, bounds }, branches }]]),
    new Set(),
    copy.nodes,
  );
}

/** "Xoá mốc này": the bound and the range above it go; the steps of that range with it. */
export function removeBound(graph: FlowGraph, id: string, index: number): FlowGraph {
  const node = graph.nodes.find((item) => item.id === id);
  const rule = node?.kind === 'condition' ? rangesOf(node) : undefined;
  if (node?.kind !== 'condition' || !rule || rule.bounds.length <= 1) return graph;
  const gone = node.branches[index + 1];
  if (!gone) return graph;
  const bounds = rule.bounds.filter((_, at) => at !== index);
  const branches = node.branches.filter((branch) => branch.key !== gone.key);
  const empty = rule.empty === gone.key ? branches[0]!.key : rule.empty;
  return patched(
    graph,
    new Map([[id, { ...node, rule: { ...rule, bounds, empty }, branches }]]),
    new Set(rangeOf(graph, gone.next, node.join)),
  );
}

export function setEmptyBranch(graph: FlowGraph, id: string, key: string): FlowGraph {
  const node = graph.nodes.find((item) => item.id === id);
  const rule = node?.kind === 'condition' ? rangesOf(node) : undefined;
  if (node?.kind !== 'condition' || !rule) return graph;
  return patched(graph, new Map([[id, { ...node, rule: { ...rule, empty: key } }]]));
}

// ---------------------------------------------------------------------------------------------------------------
// Changing how a Điều kiện is set: by ranges or by its own conditions
// ---------------------------------------------------------------------------------------------------------------

/** "Theo khoảng" to "Tự đặt điều kiện": every range becomes a sentence, the branches and their steps stay. */
export function rangesToRules(graph: FlowGraph, id: string): FlowGraph {
  const node = graph.nodes.find((item) => item.id === id);
  const rule = node?.kind === 'condition' ? rangesOf(node) : undefined;
  if (node?.kind !== 'condition' || !rule) return graph;
  const branches = node.branches.map((branch, index): ConditionBranch => {
    const { when: _drop, ...rest } = branch;
    const low = rule.bounds[index - 1];
    const high = rule.bounds[index];
    const when: FlowCondition[] = [];
    // The last range is "Còn lại": whatever is not in the ranges before it.
    if (index === node.branches.length - 1) return rest;
    if (low !== undefined) when.push({ field: rule.field, op: 'gte', value: low });
    if (high !== undefined) when.push({ field: rule.field, op: 'lt', value: high });
    return { ...rest, when };
  });
  return patched(graph, new Map([[id, { ...node, rule: { kind: 'rules' }, branches }]]));
}

/** Whether every sentence of the rules is a range of one field, so the node can go back to ranges. */
export function rulesAsRanges(
  node: ConditionNode,
): { field: string; bounds: (number | string)[] } | undefined {
  if (node.rule.kind !== 'rules') return undefined;
  const bounds: (number | string)[] = [];
  let field: string | undefined;
  for (const [index, branch] of node.branches.entries()) {
    const last = index === node.branches.length - 1;
    const when = branch.when ?? [];
    if (last) {
      if (when.length) return undefined;
      continue;
    }
    for (const sentence of when) {
      field ??= sentence.field;
      if (sentence.field !== field) return undefined;
    }
    const lows = when.filter((sentence) => sentence.op === 'gte');
    const highs = when.filter((sentence) => sentence.op === 'lt');
    if (lows.length + highs.length !== when.length || highs.length !== 1 || lows.length > 1)
      return undefined;
    if ((index === 0) !== (lows.length === 0)) return undefined;
    const high = highs[0]!.value;
    if (typeof high !== 'number' && typeof high !== 'string') return undefined;
    if (lows[0] && lows[0].value !== bounds.at(-1)) return undefined;
    if (bounds.length && !(high > bounds.at(-1)!)) return undefined;
    bounds.push(high);
  }
  return field && bounds.length ? { field, bounds } : undefined;
}

export function rulesToRanges(graph: FlowGraph, id: string): FlowGraph {
  const node = graph.nodes.find((item) => item.id === id);
  if (node?.kind !== 'condition') return graph;
  const found = rulesAsRanges(node);
  if (!found) return graph;
  const branches = node.branches.map((branch) => {
    const { when: _drop, ...rest } = branch;
    return rest;
  });
  return patched(
    graph,
    new Map([
      [
        id,
        {
          ...node,
          rule: { kind: 'ranges', field: found.field, bounds: found.bounds, empty: branches[0]!.key },
          branches,
        },
      ],
    ]),
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Counting
// ---------------------------------------------------------------------------------------------------------------

export function stepCount(graph: FlowGraph): number {
  return graph.nodes.filter((node) => node.kind === 'step').length;
}

/** The ids of nodes whose content is not the same in `before` and `after` (the editor draws these in the primary colour). */
export function changedNodes(before: FlowGraph, after: FlowGraph): Set<string> {
  const old = new Map(before.nodes.map((node) => [node.id, JSON.stringify(node)]));
  const changed = new Set<string>();
  for (const node of after.nodes)
    if (old.get(node.id) !== JSON.stringify(node)) changed.add(node.id);
  return changed;
}

/** What a join of `fork` is called, for code that holds only the fork. */
export function joinOf(graph: FlowGraph, fork: Forkish): JoinNode {
  return graph.nodes.find((node) => node.id === fork.join) as JoinNode;
}
