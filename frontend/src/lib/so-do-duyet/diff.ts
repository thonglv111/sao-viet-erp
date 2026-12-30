import {
  indexNodes,
  type Branch,
  type ConditionNode,
  type FlowGraph,
  type FlowNode,
  type ParallelNode,
  type StepNode,
} from './types.ts';

/**
 * What changed between two versions of a flow (docs/design/luong-duyet-dag.md, 5.10, "Tóm tắt thay đổi bằng lời"):
 * `diffFlows` lists the changes in the order the diagram is read, `mergeFlows` draws both versions as one diagram with
 * what was removed left where it stood. Both compare by node id, so a step keeps its identity across versions.
 *
 * A change names things, never words: the browser writes the sentence (`luongDuyet.log.change.*`), so the server sends
 * no Vietnamese. A fork added with the steps in it is ONE change that lists their titles; so is a branch added with its
 * steps (a new bound copies the steps of the branch it splits).
 */

type Fork = ConditionNode | ParallelNode;
const isFork = (node: FlowNode | undefined): node is Fork =>
  node?.kind === 'condition' || node?.kind === 'parallel';

export type ChangeOp = 'add' | 'remove' | 'change';
export type ChangeWhat = 'step' | 'condition' | 'parallel' | 'branch' | 'bound';

/** The settings of a step a change names. */
export type StepField =
  | 'title'
  | 'who'
  | 'decide'
  | 'due'
  | 'overdue'
  | 'reject'
  | 'resubmit'
  | 'whenEmpty'
  | 'permissions'
  | 'place';
export type ForkField = 'rule' | 'whenAllEmpty';
export type BranchField = 'label' | 'active' | 'when' | 'end';

export interface FlowChange {
  readonly op: ChangeOp;
  readonly what: ChangeWhat;
  /** The step or fork; for a branch or a bound, the fork it belongs to. */
  readonly node: string;
  /** A step's title, or a branch's name when the administrator gave one; the earlier version's for a removal. */
  readonly title?: string;
  /** The key of the branch this is about (`what` is `branch`) or the branch the thing sits in. */
  readonly branch?: string;
  /** The fork the thing sits in (a snapshot, so no diagram is needed to word it): the later version's, the earlier's for a removal. */
  readonly in?: Fork;
  /** The title of the step right before a thing added or removed, in the same chain. */
  readonly after?: string;
  /** A change: which setting. */
  readonly field?: StepField | ForkField | BranchField;
  readonly from?: unknown;
  readonly to?: unknown;
  /** For a fork or branch added or removed: the titles of the steps inside, in reading order. */
  readonly steps?: readonly string[];
  /**
   * For a changed `reject` (where a refusal goes): the titles the sentence needs for both values. `fromStep` and `toStep`
   * name the chosen step when the target is 'step'; `previous` is the step right before this one in the later version,
   * which is where 'previous' leads (absent when nothing stands before it: the submitter).
   */
  readonly fromStep?: string;
  readonly toStep?: string;
  readonly previous?: string;
}

/** Both versions as one diagram, and what is marked on it. */
export interface FlowMerge {
  readonly graph: FlowGraph;
  readonly added: readonly string[];
  readonly removed: readonly string[];
  /** Node id → the settings that differ. */
  readonly changed: Readonly<Record<string, readonly string[]>>;
  /** `fork:branch` → how that branch (its name, its condition, its being on) differs. */
  readonly branches: Readonly<Record<string, ChangeOp>>;
}

interface Place {
  readonly fork?: Fork;
  readonly branch?: string;
}

/** Every node's reading position and the branch it sits in, from one walk. */
function walk(graph: FlowGraph): {
  readonly order: string[];
  readonly place: Map<string, Place>;
  readonly pred: Map<string, string | undefined>;
} {
  const byId = indexNodes(graph);
  const order: string[] = [];
  const place = new Map<string, Place>();
  const pred = new Map<string, string | undefined>();
  const seen = new Set<string>();
  const go = (
    from: string,
    stop: string | undefined,
    where: Place,
    before: string | undefined,
  ): void => {
    let current = from;
    let last = before;
    for (let guard = 0; guard < 2000 && current !== stop; guard += 1) {
      const node = byId.get(current);
      if (!node || seen.has(current)) return;
      seen.add(current);
      order.push(current);
      place.set(current, where);
      pred.set(current, last);
      if (node.kind === 'end') return;
      if (isFork(node)) {
        for (const branch of node.branches)
          go(branch.next, node.join, { fork: node, branch: branch.key }, node.id);
        const join = byId.get(node.join);
        if (join?.kind !== 'join') return;
        seen.add(join.id);
        order.push(join.id);
        place.set(join.id, where);
        pred.set(join.id, node.id);
        last = join.id;
        current = join.next;
        continue;
      }
      last = current;
      current = (node as { next: string }).next;
    }
  };
  go('start', undefined, {}, undefined);
  return { order, place, pred };
}

const same = (a: unknown, b: unknown): boolean =>
  JSON.stringify(a) === JSON.stringify(b);

/** Titles of the steps inside a fork (every depth), in reading order. */
function stepsInside(graph: FlowGraph, fork: Fork, only?: string): string[] {
  const byId = indexNodes(graph);
  const titles: string[] = [];
  const go = (from: string, stop: string): void => {
    let current = from;
    for (let guard = 0; guard < 2000 && current !== stop; guard += 1) {
      const node = byId.get(current);
      if (!node || node.kind === 'end') return;
      if (node.kind === 'step') titles.push(node.title);
      if (isFork(node)) {
        for (const branch of node.branches) go(branch.next, node.join);
        const join = byId.get(node.join);
        if (join?.kind !== 'join') return;
        current = join.next;
        continue;
      }
      current = (node as { next: string }).next;
    }
  };
  for (const branch of fork.branches)
    if (only === undefined || branch.key === only) go(branch.next, fork.join);
  return titles;
}

const STEP_FIELDS: readonly (readonly [
  StepField,
  (step: StepNode) => unknown,
])[] = [
  ['title', (step) => step.title],
  ['who', (step) => step.who],
  ['decide', (step) => [step.decide, step.quorum ?? null]],
  ['due', (step) => [step.dueAfterHours, step.remindAfterHours]],
  ['overdue', (step) => step.onOverdue],
  ['reject', (step) => [step.returnTo, step.returnStep ?? null]],
  ['resubmit', (step) => step.resubmit],
  ['whenEmpty', (step) => step.whenEmpty],
  ['permissions', (step) => [step.allowAdd, step.allowTransfer, step.requireComment ?? false]],
];

/** The settings of a node that differ between two versions of it. */
function differences(before: FlowNode, after: FlowNode): string[] {
  if (before.kind === 'step' && after.kind === 'step')
    return STEP_FIELDS.filter(
      ([, read]) => !same(read(before), read(after)),
    ).map(([name]) => name);
  if (before.kind === 'condition' && after.kind === 'condition')
    return same(before.rule, after.rule) ? [] : ['rule'];
  if (before.kind === 'parallel' && after.kind === 'parallel')
    return before.whenAllEmpty === after.whenAllEmpty ? [] : ['whenAllEmpty'];
  return [];
}

/** How a branch present in both versions differs. */
function branchDifferences(before: Branch, after: Branch): BranchField[] {
  const out: BranchField[] = [];
  if ((before.label ?? '') !== (after.label ?? '')) out.push('label');
  if (before.active !== after.active) out.push('active');
  const beforeWhen = (before as { when?: unknown }).when;
  const afterWhen = (after as { when?: unknown }).when;
  if (!same(beforeWhen ?? null, afterWhen ?? null)) out.push('when');
  if (
    (before.end ?? 'continue') !== (after.end ?? 'continue') ||
    (before.refuseMessage ?? '') !== (after.refuseMessage ?? '')
  )
    out.push('end');
  return out;
}

/**
 * Both versions as one diagram: the later one, with each node that was removed put back right after the node that stood
 * before it in the same chain (after the first branch node when it was the first of its branch). A removed fork comes
 * back with its join and its removed steps. Nothing is invented: a step that was only moved is not "removed".
 */
export function mergeFlows(before: FlowGraph, after: FlowGraph): FlowMerge {
  const beforeIds = new Set(before.nodes.map((node) => node.id));
  const afterIds = new Set(after.nodes.map((node) => node.id));
  const added = after.nodes
    .filter(
      (node) =>
        !beforeIds.has(node.id) && node.kind !== 'join' && node.kind !== 'end',
    )
    .map((node) => node.id);
  const nodes = new Map<string, FlowNode>(
    after.nodes.map((node) => [node.id, node]),
  );
  const beforeById = indexNodes(before);
  const at = walk(before);
  const removed: string[] = [];

  const setNext = (id: string, next: string): void => {
    const node = nodes.get(id);
    if (!node) return;
    if (node.kind === 'start' || node.kind === 'step' || node.kind === 'join')
      nodes.set(id, { ...node, next });
  };
  for (const id of at.order) {
    if (afterIds.has(id)) continue;
    const node = beforeById.get(id);
    if (!node || node.kind === 'join' || node.kind === 'end') continue;
    const parent = at.pred.get(id);
    if (!parent) continue;
    // The slot the node goes into: where the node before it points now.
    const from = nodes.get(parent);
    if (!from) continue;
    const where = at.place.get(id);
    const opens = isFork(from) && where?.fork?.id === from.id;
    let slot: string;
    if (opens) {
      const fork = from as Fork;
      const branch = fork.branches.find((item) => item.key === where?.branch);
      if (!branch) continue;
      slot = branch.next;
      nodes.set(fork.id, {
        ...fork,
        branches: fork.branches.map((item) =>
          item.key === branch.key ? { ...item, next: id } : item,
        ),
      } as Fork);
    } else if (from.kind === 'start' || from.kind === 'step' || from.kind === 'join') {
      slot = from.next;
      setNext(parent, id);
    } else continue;
    if (isFork(node)) {
      const join = beforeById.get(node.join);
      if (join?.kind !== 'join') continue;
      nodes.set(node.id, {
        ...node,
        branches: node.branches.map((branch) => ({ ...branch, next: node.join })),
      } as Fork);
      nodes.set(join.id, { ...join, next: slot });
    } else if (node.kind === 'step') nodes.set(id, { ...node, next: slot });
    removed.push(id);
  }

  const merged: FlowGraph = { schema: 2, nodes: [...nodes.values()] };
  const changed: Record<string, string[]> = {};
  const branches: Record<string, ChangeOp> = {};
  for (const node of after.nodes) {
    const was = beforeById.get(node.id);
    if (!was || was.kind !== node.kind) continue;
    const fields = differences(was, node);
    if (fields.length) changed[node.id] = fields;
    if (isFork(node) && isFork(was)) {
      const keys = new Set(was.branches.map((branch) => branch.key));
      for (const branch of node.branches) {
        const old = was.branches.find((item) => item.key === branch.key);
        if (!old) branches[`${node.id}:${branch.key}`] = 'add';
        else if (branchDifferences(old, branch).length)
          branches[`${node.id}:${branch.key}`] = 'change';
        keys.delete(branch.key);
      }
      // A branch that went away is drawn nowhere: its steps come back as removed ones, its name is listed in the changes.
      void keys;
    }
  }
  // A step that stands in another place now (moved between branches).
  const placed = walk(after);
  for (const id of afterIds) {
    const was = beforeById.get(id);
    const now = nodes.get(id);
    if (was?.kind !== 'step' || now?.kind !== 'step') continue;
    const a = at.place.get(id);
    const b = placed.place.get(id);
    if (a?.fork?.id !== b?.fork?.id || a?.branch !== b?.branch)
      changed[id] = [...(changed[id] ?? []), 'place'];
  }
  return { graph: merged, added, removed, changed, branches };
}

/** The changes from `before` to `after`, in reading order. */
export function diffFlows(before: FlowGraph, after: FlowGraph): FlowChange[] {
  const merge = mergeFlows(before, after);
  const beforeById = indexNodes(before);
  const afterById = indexNodes(after);
  const rank = new Map(walk(merge.graph).order.map((id, index) => [id, index]));
  const now = walk(after);
  const was = walk(before);
  const out: { at: number; sub: number; change: FlowChange }[] = [];
  const push = (id: string, sub: number, change: FlowChange): void =>
    void out.push({ at: rank.get(id) ?? Number.MAX_SAFE_INTEGER, sub, change });
  const titleOf = (graphById: ReadonlyMap<string, FlowNode>, id?: string) => {
    const node = id ? graphById.get(id) : undefined;
    return node?.kind === 'step' ? node.title : undefined;
  };
  /** The nearest step before `id` on its way from the start, passing over forks and joins. */
  const previousStep = (
    byId: ReadonlyMap<string, FlowNode>,
    pred: ReadonlyMap<string, string | undefined>,
    id: string,
  ): string | undefined => {
    let current = pred.get(id);
    for (let guard = 0; current && guard < 2000; guard += 1) {
      const node = byId.get(current);
      if (node?.kind === 'step') return node.title || undefined;
      current = pred.get(current);
    }
    return undefined;
  };
  const labelOf = (fork: Fork, key: string): string | undefined =>
    fork.branches.find((branch) => branch.key === key)?.label || undefined;

  // A node inside a fork or branch that is itself added (or removed) is part of that change.
  const folded = (
    place: Place | undefined,
    known: ReadonlySet<string>,
    other: ReadonlyMap<string, FlowNode>,
  ): boolean => {
    if (!place?.fork) return false;
    const there = other.get(place.fork.id);
    if (!known.has(place.fork.id)) return true;
    return (
      isFork(there) && !there.branches.some((branch) => branch.key === place.branch)
    );
  };
  const afterKnown = new Set(beforeById.keys());
  const beforeKnown = new Set(afterById.keys());

  // Added nodes.
  for (const id of merge.added) {
    const node = afterById.get(id)!;
    const place = now.place.get(id);
    if (folded(place, afterKnown, beforeById)) continue;
    const parent = now.pred.get(id);
    const prev = titleOf(afterById, parent);
    const base = {
      op: 'add' as const,
      node: id,
      ...(place?.fork ? { in: place.fork, branch: place.branch } : {}),
      ...(prev ? { after: prev } : {}),
    };
    if (node.kind === 'step')
      push(id, 0, { ...base, what: 'step', title: node.title });
    else if (isFork(node))
      push(id, 0, {
        ...base,
        what: node.kind,
        steps: stepsInside(after, node),
      });
  }
  // Removed nodes (a join goes with its fork).
  for (const id of merge.removed) {
    const node = beforeById.get(id)!;
    const place = was.place.get(id);
    if (folded(place, beforeKnown, afterById)) continue;
    const parent = was.pred.get(id);
    const prior = titleOf(beforeById, parent);
    const base = {
      op: 'remove' as const,
      node: id,
      ...(place?.fork ? { in: place.fork, branch: place.branch } : {}),
      ...(prior ? { after: prior } : {}),
    };
    if (node.kind === 'step')
      push(id, 0, { ...base, what: 'step', title: node.title });
    else if (isFork(node))
      push(id, 0, {
        ...base,
        what: node.kind,
        steps: stepsInside(before, node),
      });
  }
  // Changes to what stayed.
  for (const node of after.nodes) {
    const old = beforeById.get(node.id);
    if (!old || old.kind !== node.kind) continue;
    const place = now.place.get(node.id);
    const where = place?.fork ? { in: place.fork, branch: place.branch } : {};
    if (node.kind === 'step' && old.kind === 'step')
      for (const field of merge.changed[node.id] ?? []) {
        if (field === 'place') {
          push(node.id, 1, {
            op: 'change',
            what: 'step',
            node: node.id,
            title: node.title,
            field: 'place',
            ...where,
          });
          continue;
        }
        const read = STEP_FIELDS.find(([name]) => name === field)?.[1];
        const reject =
          field === 'reject'
            ? {
                ...(titleOf(beforeById, old.returnStep)
                  ? { fromStep: titleOf(beforeById, old.returnStep) }
                  : {}),
                ...(titleOf(afterById, node.returnStep)
                  ? { toStep: titleOf(afterById, node.returnStep) }
                  : {}),
                ...(previousStep(afterById, now.pred, node.id)
                  ? { previous: previousStep(afterById, now.pred, node.id) }
                  : {}),
              }
            : {};
        push(node.id, 1, {
          op: 'change',
          what: 'step',
          node: node.id,
          title: node.title,
          field: field as StepField,
          from: read?.(old),
          to: read?.(node),
          ...reject,
          ...where,
        });
      }
    if (!isFork(node) || !isFork(old)) continue;
    if (node.kind === 'parallel' && old.kind === 'parallel') {
      if (node.whenAllEmpty !== old.whenAllEmpty)
        push(node.id, 1, {
          op: 'change',
          what: 'parallel',
          node: node.id,
          field: 'whenAllEmpty',
          from: old.whenAllEmpty,
          to: node.whenAllEmpty,
          ...where,
        });
    }
    if (node.kind === 'condition' && old.kind === 'condition') {
      const a = old.rule;
      const b = node.rule;
      if (
        a.kind === 'ranges' &&
        b.kind === 'ranges' &&
        a.field === b.field
      ) {
        const gone = a.bounds.filter((value) => !b.bounds.includes(value));
        const came = b.bounds.filter((value) => !a.bounds.includes(value));
        const pairs = Math.min(gone.length, came.length);
        for (let index = 0; index < pairs; index += 1)
          push(node.id, 2, {
            op: 'change',
            what: 'bound',
            node: node.id,
            in: node,
            field: 'rule',
            from: gone[index],
            to: came[index],
          });
        for (const value of came.slice(pairs))
          push(node.id, 2, {
            op: 'add',
            what: 'bound',
            node: node.id,
            in: node,
            to: value,
          });
        for (const value of gone.slice(pairs))
          push(node.id, 2, {
            op: 'remove',
            what: 'bound',
            node: node.id,
            in: old,
            from: value,
          });
      } else if (!same(a, b))
        push(node.id, 2, {
          op: 'change',
          what: 'condition',
          node: node.id,
          field: 'rule',
          from: a.kind === 'ranges' ? a.field : a.kind,
          to: b.kind === 'ranges' ? b.field : b.kind,
          in: node,
        });
    }
    // Branches present in both, added, removed.
    for (const branch of node.branches) {
      const prior = old.branches.find((item) => item.key === branch.key);
      if (!prior) {
        const title = labelOf(node, branch.key);
        push(node.id, 3, {
          op: 'add',
          what: 'branch',
          node: node.id,
          branch: branch.key,
          in: node,
          ...(title ? { title } : {}),
          steps: stepsInside(after, node, branch.key),
        });
        continue;
      }
      for (const field of branchDifferences(prior, branch))
        push(node.id, 3, {
          op: 'change',
          what: 'branch',
          node: node.id,
          branch: branch.key,
          in: node,
          field,
          from:
            field === 'label'
              ? (prior.label ?? '')
              : field === 'active'
                ? prior.active
                : field === 'end'
                  ? (prior.end ?? 'continue')
                  : (prior as { when?: unknown }).when,
          to:
            field === 'label'
              ? (branch.label ?? '')
              : field === 'active'
                ? branch.active
                : field === 'end'
                  ? (branch.end ?? 'continue')
                  : (branch as { when?: unknown }).when,
        });
    }
    for (const branch of old.branches)
      if (!node.branches.some((item) => item.key === branch.key)) {
        const title = labelOf(old, branch.key);
        push(node.id, 3, {
          op: 'remove',
          what: 'branch',
          node: node.id,
          branch: branch.key,
          in: old,
          ...(title ? { title } : {}),
          steps: stepsInside(before, old, branch.key),
        });
      }
  }
  return out
    .sort((a, b) => a.at - b.at || a.sub - b.sub)
    .map((item) => item.change);
}
