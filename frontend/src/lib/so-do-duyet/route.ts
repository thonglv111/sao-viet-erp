import { comparable, conditionsHold, type WithinUnit } from './parts.ts';
import {
  FlowDefinitionError,
  indexNodes,
  type ConditionBranch,
  type ConditionNode,
  type FlowGraph,
  type JoinNode,
  type ParallelNode,
  type StepNode,
} from './types.ts';

/** One step of the plan: the node and the steps right before it on the path ("after"), by index in the plan. */
export interface PlannedStep {
  readonly node: StepNode;
  readonly after: readonly number[];
  /** With `returnTo: 'step'`: the index in this plan of the step a rejection goes back to. */
  readonly returnIndex?: number;
}

/** The path a document took, kept in the run so the diagram can draw it with the values it read. */
export interface RunRoute {
  /** Every node the path went through, in order, joins included. */
  readonly nodes: string[];
  /** The branch each Điều kiện took, by the node's id. */
  readonly choices: Record<string, string>;
  /** The fields the conditions read, as they were at Gửi duyệt. */
  readonly values: Record<string, unknown>;
}

export interface PlannedParallel {
  readonly node: string;
  /** The steps of its branches are `steps[from]` up to `steps[to - 1]`. */
  readonly from: number;
  readonly to: number;
  readonly whenAllEmpty: 'skip' | 'error';
}

export interface RoutePlan {
  readonly steps: PlannedStep[];
  readonly route: RunRoute;
  readonly parallels: PlannedParallel[];
  /** "Không cho gửi": the branch that refuses Gửi duyệt, and the message its administrator left. */
  readonly refused?: {
    readonly node: string;
    readonly branch: string;
    readonly message?: string;
  };
  /** "Duyệt xong luôn": the path stopped at the end of a branch, the rest of the diagram does not count. */
  readonly early?: { readonly node: string; readonly branch: string };
}

/** A value as the run keeps it (JSON): dates as ISO text. */
function jsonable(value: unknown): unknown {
  if (value instanceof Date) return value.toISOString();
  if (value === undefined) return null;
  return value;
}

function isBlank(value: unknown): boolean {
  return value === null || value === undefined || value === '';
}

/** The nearest branch that is on at `index`: itself, then the ones to its right, then the ones to its left. */
function nearestActive(
  branches: readonly ConditionBranch[],
  index: number,
): ConditionBranch {
  for (let at = index; at < branches.length; at += 1)
    if (branches[at].active) return branches[at];
  for (let at = index - 1; at >= 0; at -= 1)
    if (branches[at].active) return branches[at];
  return branches[Math.min(index, branches.length - 1)];
}

/** The branch a document takes at a Điều kiện, and the values read to decide. */
export function chooseBranch(
  node: ConditionNode,
  record: Readonly<Record<string, unknown>>,
  within: WithinUnit,
  values: Record<string, unknown> = {},
): ConditionBranch {
  const { rule, branches } = node;
  if (rule.kind === 'ranges') {
    const actual = record[rule.field];
    values[rule.field] = jsonable(actual);
    if (isBlank(actual)) {
      const at = branches.findIndex((branch) => branch.key === rule.empty);
      return nearestActive(branches, Math.max(at, 0));
    }
    const value = comparable(actual);
    let index = 0;
    if (value !== undefined)
      for (const bound of rule.bounds) {
        const limit = comparable(bound);
        if (
          limit !== undefined &&
          typeof limit === typeof value &&
          value >= limit
        )
          index += 1;
      }
    return nearestActive(branches, index);
  }
  for (const branch of branches) {
    if (!branch.active) continue;
    for (const condition of branch.when ?? [])
      values[condition.field] = jsonable(record[condition.field]);
    if (!branch.when?.length || conditionsHold(branch.when, record, within))
      return branch;
  }
  return branches.at(-1)!;
}

/**
 * The path a document takes through a diagram, as the steps on it (approval.md, "Gửi duyệt"). Pure: the record as
 * submitted and `within` (unit below unit) are all it reads, so the browser draws the same path as the server runs.
 * Every choice is made now: the run needs no diagram once it has this plan. `after` of a step is the step or steps
 * right before it on the path; the steps after a parallel node wait for the last step of every branch.
 */
export function routeOf(
  graph: FlowGraph,
  record: Readonly<Record<string, unknown>>,
  within: WithinUnit,
): RoutePlan {
  const byId = indexNodes(graph);
  const steps: PlannedStep[] = [];
  const parallels: PlannedParallel[] = [];
  const route: RunRoute = { nodes: [], choices: {}, values: {} };
  let refused: RoutePlan['refused'];
  let early: RoutePlan['early'];
  let halted = false;
  let guard = 0;

  /** Drops a step that is an ancestor of another in the list: waiting for the later one covers it. */
  const reduce = (tails: readonly number[]): number[] => {
    const unique = [...new Set(tails)].sort((a, b) => a - b);
    const covered = new Set<number>();
    const mark = (index: number) => {
      for (const before of steps[index]?.after ?? [])
        if (!covered.has(before)) {
          covered.add(before);
          mark(before);
        }
    };
    for (const index of unique) mark(index);
    return unique.filter((index) => !covered.has(index));
  };

  const walk = (
    from: string,
    tail: readonly number[],
    stop: string | undefined,
  ): number[] => {
    let current = from;
    let tails = [...tail];
    while (!halted && current !== stop) {
      guard += 1;
      if (guard > 5000)
        throw new FlowDefinitionError('The diagram loops.', current);
      const node = byId.get(current);
      if (!node)
        throw new FlowDefinitionError(`No node ${current}.`, current);
      switch (node.kind) {
        case 'start':
          route.nodes.push(node.id);
          current = node.next;
          break;
        case 'end':
          route.nodes.push(node.id);
          return tails;
        case 'step': {
          steps.push({ node, after: tails });
          tails = [steps.length - 1];
          route.nodes.push(node.id);
          current = node.next;
          break;
        }
        case 'condition': {
          const chosen = chooseBranch(
            node,
            record,
            within,
            route.values,
          );
          route.nodes.push(node.id);
          route.choices[node.id] = chosen.key;
          tails = walk(chosen.next, tails, node.join);
          if (chosen.end === 'refuse') {
            refused = {
              node: node.id,
              branch: chosen.key,
              ...(chosen.refuseMessage
                ? { message: chosen.refuseMessage }
                : {}),
            };
            halted = true;
            return tails;
          }
          if (chosen.end === 'approve') {
            early = { node: node.id, branch: chosen.key };
            halted = true;
            return tails;
          }
          current = leave(node);
          break;
        }
        case 'parallel': {
          const first = steps.length;
          route.nodes.push(node.id);
          const ends: number[] = [];
          for (const branch of (node).branches) {
            if (!branch.active) continue;
            ends.push(...walk(branch.next, tails, node.join));
            if (halted) return tails;
          }
          parallels.push({
            node: node.id,
            from: first,
            to: steps.length,
            whenAllEmpty: node.whenAllEmpty,
          });
          tails = reduce(ends.length ? ends : tails);
          current = leave(node);
          break;
        }
        case 'join':
          route.nodes.push(node.id);
          current = node.next;
          break;
      }
    }
    return tails;
  };

  /** Past the join of a node that opened branches: the node after it. */
  const leave = (node: ConditionNode | ParallelNode): string => {
    const join = byId.get(node.join) as JoinNode | undefined;
    if (!join || join.kind !== 'join')
      throw new FlowDefinitionError(
        `No join ${node.join} for ${node.id}.`,
        node.id,
      );
    route.nodes.push(join.id);
    return join.next;
  };

  walk('start', [], undefined);
  // "Một bước ở trên": the id becomes a place in this plan, so a run needs no diagram to know where to go back to.
  const placeOf = new Map(steps.map((entry, index) => [entry.node.id, index]));
  const placed = steps.map((entry): PlannedStep => {
    const target =
      entry.node.returnTo === 'step' && entry.node.returnStep
        ? placeOf.get(entry.node.returnStep)
        : undefined;
    return target === undefined ? entry : { ...entry, returnIndex: target };
  });
  return {
    steps: placed,
    route,
    parallels,
    ...(refused ? { refused } : {}),
    ...(early ? { early } : {}),
  };
}
