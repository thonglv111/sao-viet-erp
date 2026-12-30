import { comparable, isOrdered } from './parts.ts';
import {
  GRAPH_LIMITS,
  indexNodes,
  type ConditionBranch,
  type ConditionNode,
  type FieldInfo,
  type FlowCondition,
  type FlowGraph,
  type FlowNode,
  type NodeIndex,
  type ParallelNode,
  type StepNode,
} from './types.ts';

export type IssueCode =
  | 'cycle'
  | 'unreachable'
  | 'deadEnd'
  | 'badNesting'
  | 'noOtherwise'
  | 'neverTaken'
  | 'boundsOrder'
  | 'rangeField'
  | 'refuseWithSteps'
  | 'noApprover'
  | 'deadline'
  | 'limit'
  | 'field'
  | 'roleNobody'
  | 'earlyInParallel'
  | 'returnTarget'
  | 'roleEmpty'
  | 'selfApprove'
  | 'twiceInRow'
  | 'quorumHigh'
  | 'emptyBranch'
  | 'sameBranches';

/**
 * One finding of `checkFlow`. A client writes the short line and the full sentence from `code` and `params` in the
 * user's language; `message` is the English sentence for logs and the API. `level` 'error' cannot be saved, a
 * 'warning' can.
 */
export interface FlowIssue {
  readonly code: IssueCode;
  readonly level: 'error' | 'warning';
  readonly node?: string;
  readonly branch?: string;
  readonly message: string;
  readonly params?: Readonly<Record<string, unknown>>;
}

/** What only the server knows: who holds each role, company-wide and by unit (the codes roleNobody, roleEmpty). */
export interface CheckFacts {
  readonly roleHolders?: Readonly<
    Record<
      string,
      {
        readonly total: number;
        /** Titles of the units where nobody holds the role, when the server looked. */
        readonly emptyUnits?: readonly string[];
      }
    >
  >;
  /** Named people who have left or are locked. */
  readonly goneUsers?: readonly string[];
  /** Ids of the units that still exist. */
  readonly unitIds?: readonly string[];
}

export interface CheckContext {
  readonly fields: FieldInfo;
  readonly facts?: CheckFacts;
}

const ERROR_CODES = new Set<IssueCode>([
  'cycle',
  'unreachable',
  'deadEnd',
  'badNesting',
  'noOtherwise',
  'neverTaken',
  'boundsOrder',
  'rangeField',
  'refuseWithSteps',
  'noApprover',
  'deadline',
  'limit',
  'field',
  'roleNobody',
  'earlyInParallel',
  'returnTarget',
]);

function issue(
  code: IssueCode,
  message: string,
  where: {
    readonly node?: string;
    readonly branch?: string;
    readonly params?: Record<string, unknown>;
  } = {},
): FlowIssue {
  return {
    code,
    level: ERROR_CODES.has(code) ? 'error' : 'warning',
    ...(where.node ? { node: where.node } : {}),
    ...(where.branch ? { branch: where.branch } : {}),
    message,
    ...(where.params ? { params: where.params } : {}),
  };
}

// ---------------------------------------------------------------------------------------------------------------
// "Whoever matches this also matches that": the test behind R6 (a branch that is never taken)
// ---------------------------------------------------------------------------------------------------------------

const list = (condition: FlowCondition): (string | number)[] =>
  Array.isArray(condition.value)
    ? [...(condition.value as (string | number)[])]
    : condition.value === undefined
      ? []
      : [condition.value as string | number];

const asNumber = (value: unknown): number | undefined => {
  const c = comparable(value);
  return typeof c === 'number' ? c : undefined;
};

/** Whether every document that satisfies `a` also satisfies `b` (same field, conservative: unsure means false). */
export function implies(a: FlowCondition, b: FlowCondition): boolean {
  if (a.field !== b.field) return false;
  if (a.op === b.op) {
    if (a.op === 'empty' || a.op === 'notEmpty') return true;
    if (a.op === 'eq' || a.op === 'ne' || a.op === 'within')
      return comparable(a.value) === comparable(b.value);
    if (a.op === 'in') {
      const bs = list(b).map((item) => comparable(item));
      return list(a).every((item) => bs.includes(comparable(item)));
    }
  }
  const x = asNumber(a.value);
  const y = asNumber(b.value);
  switch (b.op) {
    case 'notEmpty':
      return a.op !== 'empty' && a.op !== 'ne';
    case 'in':
      if (a.op === 'eq')
        return list(b).some((item) => comparable(item) === comparable(a.value));
      return false;
    case 'ne':
      if (a.op === 'eq') return comparable(a.value) !== comparable(b.value);
      if (a.op === 'in')
        return !list(a).some(
          (item) => comparable(item) === comparable(b.value),
        );
      return false;
    case 'gt':
    case 'gte': {
      if (x === undefined || y === undefined) return false;
      const strict = b.op === 'gt';
      if (a.op === 'eq') return strict ? x > y : x >= y;
      if (a.op === 'gt') return x >= y;
      if (a.op === 'gte') return strict ? x > y : x >= y;
      return false;
    }
    case 'lt':
    case 'lte': {
      if (x === undefined || y === undefined) return false;
      const strict = b.op === 'lt';
      if (a.op === 'eq') return strict ? x < y : x <= y;
      if (a.op === 'lt') return x <= y;
      if (a.op === 'lte') return strict ? x < y : x <= y;
      return false;
    }
    default:
      return false;
  }
}

/** `earlier` takes every document `later` takes: each of its conditions follows from one of the later's. */
function covers(
  earlier: readonly FlowCondition[] | undefined,
  later: readonly FlowCondition[] | undefined,
): boolean {
  if (!earlier?.length) return true;
  if (!later?.length) return false;
  return earlier.every((c) => later.some((d) => implies(d, c)));
}

// ---------------------------------------------------------------------------------------------------------------
// The structure: R1 to R4, then the limits
// ---------------------------------------------------------------------------------------------------------------

function nodeBranches(node: FlowNode): readonly { key: string; next: string }[] {
  return node.kind === 'condition' || node.kind === 'parallel'
    ? node.branches
    : [];
}

interface Structure {
  readonly issues: FlowIssue[];
  /** True when the diagram holds together well enough to measure paths. */
  readonly sound: boolean;
  readonly visited: ReadonlySet<string>;
  readonly depthMax: number;
  /** Fork nodes inside a parallel branch (R15). */
  readonly inParallel: ReadonlySet<string>;
}

function checkStructure(graph: FlowGraph, byId: NodeIndex): Structure {
  const issues: FlowIssue[] = [];
  const visited = new Set<string>();
  const open = new Set<string>();
  // The nodes of the sequences being walked now: reaching one of them again is a loop, not a second way in.
  const onPath = new Set<string>();
  const inParallel = new Set<string>();
  let sound = true;
  let depthMax = 0;
  const bad = (
    code: 'cycle' | 'deadEnd' | 'badNesting',
    message: string,
    node?: string,
    branch?: string,
  ) => {
    sound = false;
    issues.push(issue(code, message, { node, branch }));
  };

  const starts = graph.nodes.filter((node) => node.kind === 'start');
  const ends = graph.nodes.filter((node) => node.kind === 'end');
  if (starts.length !== 1 || ends.length !== 1) {
    sound = false;
    issues.push(
      issue('unreachable', 'A flow has one start and one end.', {
        node: starts.length !== 1 ? 'start' : 'end',
      }),
    );
    return { issues, sound, visited, depthMax, inParallel };
  }

  /** Walks one sequence up to `stop`; returns false when it could not get there. */
  const walk = (
    from: string,
    stop: string | undefined,
    depth: number,
    parallel: boolean,
    label: { node: string; branch: string } | undefined,
  ): boolean => {
    let current = from;
    const mine: string[] = [];
    try {
      return run();
    } finally {
      for (const id of mine) onPath.delete(id);
    }
    function run(): boolean {
    for (;;) {
      if (current === stop) return true;
      const node = byId.get(current);
      if (!node) {
        bad(
          'deadEnd',
          `No node ${current}.`,
          label?.node,
          label?.branch,
        );
        return false;
      }
      if (open.has(current) || onPath.has(current)) {
        bad('cycle', `The diagram loops back to ${current}.`, current);
        return false;
      }
      if (visited.has(current)) {
        bad(
          'badNesting',
          `Node ${current} is reached from two places.`,
          current,
        );
        return false;
      }
      visited.add(current);
      onPath.add(current);
      mine.push(current);
      switch (node.kind) {
        case 'start':
          current = node.next;
          break;
        case 'end':
          if (stop !== undefined) {
            bad(
              'deadEnd',
              `A branch ends at the end node instead of its join.`,
              label?.node,
              label?.branch,
            );
            return false;
          }
          return true;
        case 'step':
          current = node.next;
          break;
        case 'join':
          bad(
            'badNesting',
            `The join ${node.id} is reached outside the branches of ${node.of}.`,
            node.id,
          );
          return false;
        case 'condition':
        case 'parallel': {
          open.add(node.id);
          depthMax = Math.max(depthMax, depth + 1);
          if (parallel) inParallel.add(node.id);
          for (const branch of nodeBranches(node))
            if (
              !walk(
                branch.next,
                node.join,
                depth + 1,
                parallel || node.kind === 'parallel',
                { node: node.id, branch: branch.key },
              )
            ) {
              open.delete(node.id);
              return false;
            }
          open.delete(node.id);
          const join = byId.get(node.join);
          if (!join || join.kind !== 'join' || join.of !== node.id) {
            bad(
              'badNesting',
              `${node.id} has no join ${node.join} that points back to it.`,
              node.id,
            );
            return false;
          }
          if (visited.has(join.id)) {
            bad('badNesting', `The join ${join.id} is used twice.`, join.id);
            return false;
          }
          visited.add(join.id);
          current = join.next;
          break;
        }
      }
    }
    }
  };
  walk('start', undefined, 0, false, undefined);
  if (sound)
    for (const node of graph.nodes)
      if (!visited.has(node.id))
        issues.push(
          issue('unreachable', `${node.id} cannot be reached from the start.`, {
            node: node.id,
          }),
        );
  return { issues, sound: sound && issues.length === 0, visited, depthMax, inParallel };
}

// ---------------------------------------------------------------------------------------------------------------
// Measures over a sound diagram
// ---------------------------------------------------------------------------------------------------------------

/** Fewest and most steps a fork adds to a path: a condition takes one branch, a parallel node all of them. */
function forkRange(
  byId: NodeIndex,
  node: ConditionNode | ParallelNode,
): { min: number; max: number } {
  const branches = node.branches as readonly { next: string; active: boolean }[];
  const ranges = branches.map((branch) =>
    stepRange(byId, branch.next, node.join),
  );
  const live = ranges.filter((_, i) => branches[i].active);
  const use = live.length ? live : ranges;
  if (node.kind === 'condition')
    return {
      min: Math.min(...use.map((r) => r.min)),
      max: Math.max(...use.map((r) => r.max)),
    };
  return {
    min: Math.max(...use.map((r) => r.min)),
    max: Math.max(...use.map((r) => r.max)),
  };
}

/** Fewest steps on any path from `from` to `stop`, and most steps. */
function stepRange(
  byId: NodeIndex,
  from: string,
  stop: string | undefined,
): { min: number; max: number } {
  let min = 0;
  let max = 0;
  let current = from;
  for (let guard = 0; guard < 500 && current !== stop; guard += 1) {
    const node = byId.get(current);
    if (!node || node.kind === 'end') break;
    if (node.kind === 'step') {
      min += 1;
      max += 1;
      current = node.next;
    } else if (node.kind === 'condition' || node.kind === 'parallel') {
      const range = forkRange(byId, node);
      min += range.min;
      max += range.max;
      const join = byId.get(node.join);
      current = join && join.kind === 'join' ? join.next : 'end';
    } else current = node.kind === 'start' || node.kind === 'join' ? node.next : 'end';
  }
  return { min, max };
}

/** A branch's content as text, without ids, so two branches that do the same compare equal. */
function signature(
  byId: NodeIndex,
  from: string,
  stop: string | undefined,
): string {
  const parts: string[] = [];
  let current = from;
  for (let guard = 0; guard < 500 && current !== stop; guard += 1) {
    const node = byId.get(current);
    if (!node || node.kind === 'end') break;
    if (node.kind === 'step') {
      const { id: _id, next: _next, title: _title, ...rest } = node;
      parts.push(JSON.stringify(rest));
      current = node.next;
    } else if (node.kind === 'condition' || node.kind === 'parallel') {
      parts.push(
        `${node.kind}[${(node.branches as readonly ConditionBranch[])
          .map(
            (branch) =>
              `${branch.end ?? 'continue'}:${JSON.stringify(branch.when ?? null)}:${signature(byId, branch.next, node.join)}`,
          )
          .join('|')}]`,
      );
      const join = byId.get(node.join);
      current = join && join.kind === 'join' ? join.next : 'end';
    } else current = node.kind === 'join' || node.kind === 'start' ? node.next : 'end';
  }
  return parts.join(';');
}

function stepsIn(
  byId: NodeIndex,
  from: string,
  stop: string | undefined,
): number {
  return stepRange(byId, from, stop).max;
}

// ---------------------------------------------------------------------------------------------------------------
// The checks
// ---------------------------------------------------------------------------------------------------------------

function sourceRoles(step: StepNode): string[] {
  return step.who.flatMap((source) =>
    source.kind === 'role' ? [source.role] : [],
  );
}

type DeadSource = Partial<
  Record<'goneRoles' | 'emptyRoles' | 'goneUsers' | 'goneUnits', readonly string[]>
>;

/** Why a source can no longer yield anybody; empty when it can, or when the facts do not say. */
function deadSource(
  source: StepNode['who'][number],
  facts: CheckFacts | undefined,
): DeadSource {
  const holders = facts?.roleHolders;
  if (holders)
    for (const role of [
      source.kind === 'role' ? source.role : undefined,
      source.alsoRole,
    ]) {
      if (!role) continue;
      if (!holders[role]) return { goneRoles: [role] };
      if (holders[role].total === 0) return { emptyRoles: [role] };
    }
  if (
    source.kind === 'user' &&
    source.userIds.length &&
    facts?.goneUsers &&
    source.userIds.every((id) => facts.goneUsers!.includes(id))
  )
    return { goneUsers: source.userIds };
  if (source.kind === 'unitHead' && source.unitId && facts?.unitIds && !facts.unitIds.includes(source.unitId))
    return { goneUnits: [source.unitId] };
  return {};
}

/** Parameters of the dead sources, keys matching the server. */
function deadParams(dead: readonly DeadSource[]): Record<string, readonly string[]> {
  const all: Record<string, string[]> = {};
  for (const item of dead)
    for (const [key, ids] of Object.entries(item))
      all[key] = [...new Set([...(all[key] ?? []), ...ids])];
  const { emptyRoles = [], ...rest } = all;
  const roles = [...(all.goneRoles ?? []), ...emptyRoles];
  return { ...(roles.length ? { roles } : {}), ...rest };
}

function checkStep(
  step: StepNode,
  context: CheckContext,
  out: FlowIssue[],
): void {
  const node = step.id;
  if (
    !step.who.length ||
    step.who.some(
      (source) =>
        (source.kind === 'user' && !source.userIds.length) ||
        (source.kind === 'role' && !source.role),
    )
  )
    out.push(
      issue('noApprover', `Step "${step.title}" has nobody to approve it.`, {
        node,
        params: { title: step.title },
      }),
    );
  if (
    step.remindAfterHours !== null &&
    step.dueAfterHours !== null &&
    step.remindAfterHours >= step.dueAfterHours
  )
    out.push(
      issue('deadline', 'The reminder comes before the deadline.', { node }),
    );
  else if (step.onOverdue !== 'none' && step.dueAfterHours === null)
    out.push(
      issue('deadline', 'An overdue action needs a deadline.', { node }),
    );
  for (const [index, source] of step.who.entries())
    if (source.kind === 'field') {
      const target = context.fields[source.field];
      if (!target || target.ref !== 'user')
        out.push(
          issue('field', `The type has no person field ${source.field}.`, {
            node,
            params: { field: source.field, source: index },
          }),
        );
    }
  const holders = context.facts?.roleHolders;
  const dead = step.who.map((source) => deadSource(source, context.facts));
  if (step.who.length && dead.every((item) => Object.keys(item).length)) {
    out.push(
      issue(
        step.whenEmpty === 'error' ? 'roleNobody' : 'roleEmpty',
        step.whenEmpty === 'error'
          ? 'No source yields anybody, and the step refuses Gửi duyệt when nobody is found.'
          : 'No source yields anybody; the step is skipped.',
        { node, params: deadParams(dead) },
      ),
    );
  } else {
    // An existing role nobody holds, mixed with other sources, is left unmentioned.
    for (const item of dead)
      if (Object.keys(item).length && !item.emptyRoles)
        out.push(
          issue('roleEmpty', 'One source yields nobody.', {
            node,
            params: { ...deadParams([item]), partial: true },
          }),
        );
    if (holders)
      for (const role of sourceRoles(step)) {
        const holder = holders[role];
        if (holder && holder.total > 0 && holder.emptyUnits?.length)
          out.push(
            issue(
              'roleEmpty',
              `${role} has no holder in ${holder.emptyUnits.join(', ')}.`,
              { node, params: { role, units: holder.emptyUnits } },
            ),
          );
      }
  }
  // Here the submitter is left out unless a source says otherwise, so only an `allowSelf` head can be them.
  if (
    step.who.some(
      (source) =>
        source.allowSelf && (source.kind === 'head' || source.kind === 'headChain'),
    )
  )
    out.push(
      issue(
        'selfApprove',
        'The submitter can be the approver; the system then records the approval itself.',
        { node },
      ),
    );
  if (step.decide === 'quorum' && step.quorum !== undefined) {
    const known = step.who.every((source) => source.kind === 'user');
    const count = known
      ? new Set(
          step.who.flatMap((source) =>
            source.kind === 'user' ? source.userIds : [],
          ),
        ).size
      : undefined;
    const roleOnly = sourceRoles(step);
    const total =
      count ??
      (roleOnly.length === step.who.length && holders
        ? roleOnly.reduce((sum, role) => sum + (holders[role]?.total ?? 0), 0)
        : undefined);
    if (total !== undefined && total > 0 && step.quorum > total)
      out.push(
        issue(
          'quorumHigh',
          `${step.quorum} approvals are needed but there are ${total} people.`,
          { node, params: { quorum: step.quorum, people: total } },
        ),
      );
  }
}

function checkCondition(
  node: ConditionNode,
  context: CheckContext,
  byId: NodeIndex,
  sound: boolean,
  inParallel: boolean,
  out: FlowIssue[],
): void {
  const { rule, branches } = node;
  for (const branch of branches) {
    for (const condition of branch.when ?? [])
      if (!context.fields[condition.field])
        out.push(
          issue('field', `The type has no field ${condition.field}.`, {
            node: node.id,
            branch: branch.key,
            params: { field: condition.field },
          }),
        );
    if (inParallel && branch.end && branch.end !== 'continue')
      out.push(
        issue(
          'earlyInParallel',
          'A branch inside a parallel node does not end the approval early.',
          { node: node.id, branch: branch.key },
        ),
      );
    if (branch.end === 'refuse' && sound && stepsIn(byId, branch.next, node.join) > 0)
      out.push(
        issue(
          'refuseWithSteps',
          `Branch "${branch.label ?? branch.key}" refuses Gửi duyệt but has steps.`,
          { node: node.id, branch: branch.key },
        ),
      );
  }
  if (rule.kind === 'ranges') {
    const target = context.fields[rule.field];
    if (!target)
      out.push(
        issue('field', `The type has no field ${rule.field}.`, {
          node: node.id,
          params: { field: rule.field },
        }),
      );
    else if (!isOrdered(target.kind))
      out.push(
        issue(
          'rangeField',
          `${rule.field} is not a number or a date; use Tự đặt điều kiện.`,
          { node: node.id, params: { field: rule.field } },
        ),
      );
    let previous: number | string | undefined;
    for (const [index, bound] of rule.bounds.entries()) {
      const value = comparable(bound);
      if (
        previous !== undefined &&
        value !== undefined &&
        typeof value === typeof previous &&
        value <= previous
      )
        out.push(
          issue(
            'boundsOrder',
            `Bound ${String(bound)} is not above the bound before it.`,
            { node: node.id, params: { index, value: bound } },
          ),
        );
      if (value !== undefined) previous = value;
    }
    return;
  }
  const last = branches.at(-1);
  if (!last || last.when?.length || !last.active)
    out.push(
      issue('noOtherwise', 'The last branch has to be "Còn lại".', {
        node: node.id,
        ...(last ? { branch: last.key } : {}),
      }),
    );
  for (let at = 1; at < branches.length; at += 1) {
    const later = branches[at];
    if (!later.active) continue;
    const before = branches
      .slice(0, at)
      .find((branch) => branch.active && covers(branch.when, later.when));
    if (before)
      out.push(
        issue(
          'neverTaken',
          `Every document that matches "${later.label ?? later.key}" already matched "${before.label ?? before.key}".`,
          {
            node: node.id,
            branch: later.key,
            params: { before: before.key },
          },
        ),
      );
  }
}

/**
 * R15: the step a rejection goes back to must be on every path to the rejecting step. On a series-parallel diagram
 * that is a step before it in the same sequence, or before the node that opened the branch it sits in; a step of
 * another branch of a condition or of a neighbouring parallel branch is not, and neither is one after it.
 */
function checkReturnTargets(byId: NodeIndex, out: FlowIssue[]): void {
  const sure = new Map<string, Set<string>>();
  const walk = (
    from: string,
    stop: string | undefined,
    must: readonly string[],
  ): string[] => {
    const added: string[] = [];
    let current = from;
    for (let guard = 0; guard < 500 && current !== stop; guard += 1) {
      const node = byId.get(current);
      if (!node || node.kind === 'end') break;
      if (node.kind === 'step') {
        sure.set(node.id, new Set([...must, ...added]));
        added.push(node.id);
        current = node.next;
      } else if (node.kind === 'condition' || node.kind === 'parallel') {
        const base = [...must, ...added];
        const inner = node.branches.map((branch) =>
          walk(branch.next, node.join, base),
        );
        // Every branch of a parallel node runs, so its steps are on the way to what follows the join.
        if (node.kind === 'parallel') added.push(...inner.flat());
        const join = byId.get(node.join);
        current = join && join.kind === 'join' ? join.next : '';
      } else current = node.next;
    }
    return added;
  };
  walk('start', undefined, []);
  for (const node of byId.values())
    if (node.kind === 'step' && node.returnTo === 'step') {
      const target = node.returnStep;
      if (!target || !sure.get(node.id)?.has(target))
        out.push(
          issue(
            'returnTarget',
            `Step "${node.title}" goes back to a step that is not before it on every path.`,
            { node: node.id, params: { target: target ?? null } },
          ),
        );
    }
}

/**
 * Everything wrong with a flow diagram, errors first (docs/design/luong-duyet-dag.md, section 4). Pure: the browser
 * runs it on every edit, the server before it saves, and the AI tools on what they propose. `facts` is what only the
 * server knows (who holds a role); without it the role checks are left out.
 */
export function checkFlow(
  graph: FlowGraph,
  context: CheckContext,
): FlowIssue[] {
  const byId = indexNodes(graph);
  const structure = checkStructure(graph, byId);
  const out: FlowIssue[] = [...structure.issues];
  const { sound } = structure;

  const steps = graph.nodes.filter(
    (node): node is StepNode => node.kind === 'step',
  );
  if (graph.nodes.length > GRAPH_LIMITS.nodes)
    out.push(
      issue('limit', `At most ${GRAPH_LIMITS.nodes} nodes.`, {
        params: { what: 'nodes', limit: GRAPH_LIMITS.nodes },
      }),
    );
  if (steps.length > GRAPH_LIMITS.steps)
    out.push(
      issue('limit', `At most ${GRAPH_LIMITS.steps} steps.`, {
        params: { what: 'steps', limit: GRAPH_LIMITS.steps },
      }),
    );
  if (structure.depthMax > GRAPH_LIMITS.nesting)
    out.push(
      issue('limit', `Branches nest at most ${GRAPH_LIMITS.nesting} deep.`, {
        params: { what: 'nesting', limit: GRAPH_LIMITS.nesting },
      }),
    );
  for (const node of graph.nodes) {
    if (
      node.kind === 'condition' &&
      node.branches.length > GRAPH_LIMITS.conditionBranches
    )
      out.push(
        issue('limit', `At most ${GRAPH_LIMITS.conditionBranches} branches.`, {
          node: node.id,
          params: { what: 'branches', limit: GRAPH_LIMITS.conditionBranches },
        }),
      );
    if (
      node.kind === 'parallel' &&
      node.branches.length > GRAPH_LIMITS.parallelBranches
    )
      out.push(
        issue('limit', `At most ${GRAPH_LIMITS.parallelBranches} branches.`, {
          node: node.id,
          params: { what: 'branches', limit: GRAPH_LIMITS.parallelBranches },
        }),
      );
  }
  if (sound) {
    const path = stepRange(byId, 'start', undefined);
    if (path.max > GRAPH_LIMITS.pathSteps)
      out.push(
        issue(
          'limit',
          `A path has ${path.max} steps; at most ${GRAPH_LIMITS.pathSteps}.`,
          {
            params: {
              what: 'pathSteps',
              limit: GRAPH_LIMITS.pathSteps,
              steps: path.max,
            },
          },
        ),
      );
  }

  for (const node of graph.nodes) {
    if (node.kind === 'step') checkStep(node, context, out);
    if (node.kind === 'condition')
      checkCondition(
        node,
        context,
        byId,
        sound,
        structure.inParallel.has(node.id),
        out,
      );
  }

  if (sound) checkReturnTargets(byId, out);
  if (sound) {
    // Warnings that read the shape: empty branches, equal branches, one person twice in a row.
    const warn = (
      node: ConditionNode | ParallelNode,
      pre: number,
      post: number,
    ) => {
      for (const branch of node.branches) {
        const inside = stepRange(byId, branch.next, node.join);
        if (
          node.kind === 'condition' &&
          branch.active &&
          inside.max === 0 &&
          (branch as ConditionBranch).end !== 'refuse' &&
          pre + post === 0
        )
          out.push(
            issue(
              'emptyBranch',
              `Branch "${branch.label ?? branch.key}" has no steps: the document is approved when it is sent.`,
              { node: node.id, branch: branch.key },
            ),
          );
      }
      if (node.kind !== 'condition') return;
      const live = node.branches.filter((branch) => branch.active);
      const seen = new Map<string, string>();
      for (const branch of live) {
        const sig = `${branch.end ?? 'continue'}|${signature(byId, branch.next, node.join)}`;
        const twin = seen.get(sig);
        if (twin !== undefined && sig.split('|')[1] !== '')
          out.push(
            issue(
              'sameBranches',
              `Branches "${twin}" and "${branch.label ?? branch.key}" do the same.`,
              {
                node: node.id,
                branch: branch.key,
                params: { other: twin },
              },
            ),
          );
        else seen.set(sig, branch.key);
      }
    };
    const visit = (
      from: string,
      stop: string | undefined,
      pre: number,
      post: number,
    ) => {
      let current = from;
      let before = pre;
      for (let guard = 0; guard < 500 && current !== stop; guard += 1) {
        const node = byId.get(current);
        if (!node || node.kind === 'end') return;
        if (node.kind === 'step') {
          const following = byId.get(node.next);
          if (following?.kind === 'step') {
            const a = JSON.stringify(node.who);
            if (a === JSON.stringify(following.who))
              out.push(
                issue('twiceInRow', 'The same people approve two steps in a row.', {
                  node: following.id,
                  params: { previous: node.id },
                }),
              );
          }
          before += 1;
          current = node.next;
        } else if (node.kind === 'condition' || node.kind === 'parallel') {
          const join = byId.get(node.join);
          const rest =
            join && join.kind === 'join'
              ? stepRange(byId, join.next, stop).min
              : 0;
          warn(node, before, post + rest);
          for (const branch of node.branches)
            visit(branch.next, node.join, before, post + rest);
          before += forkRange(byId, node).min;
          current = join && join.kind === 'join' ? join.next : 'end';
        } else current = node.next;
      }
    };
    visit('start', undefined, 0, 0);
  }

  out.sort((a, b) => (a.level === b.level ? 0 : a.level === 'error' ? -1 : 1));
  return out;
}

/** Whether a flow can be saved: no finding is an error. */
export const canSave = (issues: readonly FlowIssue[]): boolean =>
  !issues.some((item) => item.level === 'error');
