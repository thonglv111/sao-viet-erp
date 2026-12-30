import {
  fail,
  flag,
  hours,
  id,
  integer,
  isRecord,
  normalizeConditions,
  normalizeSource,
  oneOf,
  optionalText,
  text,
} from './parts.ts';
import {
  GRAPH_LIMITS,
  type Branch,
  type ConditionNode,
  type EndNode,
  type FieldInfo,
  type FlowGraph,
  type FlowNode,
  type JoinNode,
  type ParallelNode,
  type StartNode,
  type StepNode,
} from './types.ts';

/** What the shape check reads about the document type: its fields, and its key for the messages. */
export interface NormalizeContext {
  readonly fields: FieldInfo;
  readonly typeKey: string;
}

function normalizeBranch(
  raw: unknown,
  path: string,
  keys: Set<string>,
  condition: boolean,
): Branch & { readonly rawWhen?: unknown } {
  if (!isRecord(raw)) fail(path, 'A branch.');
  const item = raw as Record<string, unknown>;
  const key = id(item.key, `${path}.key`);
  if (keys.has(key)) fail(`${path}.key`, `Two branches use the key ${key}.`);
  keys.add(key);
  const label = optionalText(item.label, `${path}.label`, 200);
  const end = oneOf(
    item.end,
    `${path}.end`,
    ['continue', 'approve', 'refuse'] as const,
    'continue',
  );
  if (!condition && end !== 'continue')
    fail(`${path}.end`, 'Only a branch of a condition ends early.');
  const refuseMessage = optionalText(
    item.refuseMessage,
    `${path}.refuseMessage`,
    500,
  );
  return {
    key,
    ...(label ? { label } : {}),
    active: flag(item.active, `${path}.active`, true),
    next: id(item.next, `${path}.next`),
    ...(end === 'continue' ? {} : { end }),
    ...(refuseMessage ? { refuseMessage } : {}),
    ...(condition ? { rawWhen: item.when } : {}),
  };
}

function normalizeStep(
  item: Record<string, unknown>,
  at: string,
  context: NormalizeContext,
): StepNode {
  if (
    !Array.isArray(item.who) ||
    !item.who.length ||
    item.who.length > GRAPH_LIMITS.sources
  )
    fail(`${at}.who`, `1 to ${GRAPH_LIMITS.sources} sources.`);
  const who = (item.who as unknown[]).map((source, index) =>
    normalizeSource(source, context.fields, `${at}.who.${index}`),
  );
  let decide = oneOf(
    item.decide,
    `${at}.decide`,
    ['one', 'all', 'sequential', 'quorum'] as const,
    'one',
  );
  // "Chuỗi trưởng đi lên ... phải đứng một mình trong nhóm, và nhóm đó luôn quyết theo kiểu Lần lượt."
  if (who.some((source) => source.kind === 'headChain')) {
    if (who.length > 1)
      fail(`${at}.who`, 'The chain of heads stands alone in its step.');
    decide = 'sequential';
  }
  const returnTo = oneOf(
    item.returnTo,
    `${at}.returnTo`,
    ['submitter', 'previous', 'step', 'choose', 'end'] as const,
    'submitter',
  );
  return {
    id: id(item.id, `${at}.id`),
    kind: 'step',
    next: id(item.next, `${at}.next`),
    title: text(item.title, `${at}.title`, 200),
    who,
    decide,
    ...(decide === 'quorum'
      ? { quorum: integer(item.quorum, `${at}.quorum`, 1, 50) }
      : {}),
    whenEmpty: oneOf(
      item.whenEmpty,
      `${at}.whenEmpty`,
      ['skip', 'error'] as const,
      'error',
    ),
    remindAfterHours: hours(item.remindAfterHours, `${at}.remindAfterHours`),
    dueAfterHours: hours(item.dueAfterHours, `${at}.dueAfterHours`),
    onOverdue: oneOf(
      item.onOverdue,
      `${at}.onOverdue`,
      ['none', 'escalate', 'approve', 'reject'] as const,
      'none',
    ),
    returnTo,
    ...(returnTo === 'step'
      ? { returnStep: id(item.returnStep, `${at}.returnStep`) }
      : {}),
    resubmit: oneOf(
      item.resubmit,
      `${at}.resubmit`,
      ['restart', 'resume'] as const,
      'restart',
    ),
    allowAdd: flag(item.allowAdd, `${at}.allowAdd`, false),
    allowTransfer: flag(item.allowTransfer, `${at}.allowTransfer`, false),
    ...(flag(item.requireComment, `${at}.requireComment`, false) ? { requireComment: true } : {}),
  };
}

function normalizeCondition(
  item: Record<string, unknown>,
  at: string,
  context: NormalizeContext,
): ConditionNode {
  if (
    !Array.isArray(item.branches) ||
    item.branches.length < 2 ||
    item.branches.length > GRAPH_LIMITS.conditionBranches
  )
    fail(
      `${at}.branches`,
      `2 to ${GRAPH_LIMITS.conditionBranches} branches.`,
    );
  const keys = new Set<string>();
  const branches = (item.branches as unknown[]).map((raw, index) => {
    const branch = normalizeBranch(raw, `${at}.branches.${index}`, keys, true);
    const { rawWhen, ...rest } = branch;
    const when = normalizeConditions(
      rawWhen,
      context.fields,
      context.typeKey,
      `${at}.branches.${index}.when`,
    );
    return { ...rest, ...(when.length ? { when } : {}) };
  });
  const rule = item.rule;
  if (!isRecord(rule)) fail(`${at}.rule`, 'A rule.');
  const ruleItem = rule as Record<string, unknown>;
  const kind = oneOf(
    ruleItem.kind,
    `${at}.rule.kind`,
    ['ranges', 'rules'] as const,
    'rules',
  );
  const join = id(item.join, `${at}.join`);
  if (kind === 'rules')
    return {
      id: id(item.id, `${at}.id`),
      kind: 'condition',
      join,
      rule: { kind: 'rules' },
      branches,
    };
  const field = text(ruleItem.field, `${at}.rule.field`, 64);
  const target = context.fields[field];
  if (!target) fail(`${at}.rule.field`, `${context.typeKey} has no field ${field}.`);
  if (
    !['integer', 'decimal', 'date', 'datetime'].includes(
      (target as { kind: string }).kind,
    )
  )
    fail(`${at}.rule.field`, `${field} is not a number or a date.`);
  const bounds = ruleItem.bounds;
  if (
    !Array.isArray(bounds) ||
    !bounds.length ||
    bounds.length > GRAPH_LIMITS.bounds
  )
    fail(`${at}.rule.bounds`, `1 to ${GRAPH_LIMITS.bounds} bounds.`);
  const kindOfField = (target as { kind: string }).kind;
  const numeric = kindOfField === 'integer' || kindOfField === 'decimal';
  const cleaned = (bounds as unknown[]).map((bound, index) => {
    const where = `${at}.rule.bounds.${index}`;
    if (numeric) {
      const number = typeof bound === 'string' ? Number(bound) : bound;
      if (typeof number !== 'number' || !Number.isFinite(number))
        fail(where, 'A number.');
      return number as number;
    }
    if (typeof bound !== 'string' || Number.isNaN(Date.parse(bound)))
      fail(where, 'A date.');
    return bound as string;
  });
  if (branches.length !== cleaned.length + 1)
    fail(
      `${at}.branches`,
      `${cleaned.length + 1} branches for ${cleaned.length} bounds.`,
    );
  const empty = id(ruleItem.empty, `${at}.rule.empty`);
  if (!keys.has(empty))
    fail(`${at}.rule.empty`, `No branch has the key ${empty}.`);
  return {
    id: id(item.id, `${at}.id`),
    kind: 'condition',
    join,
    rule: { kind: 'ranges', field, bounds: cleaned, empty },
    branches,
  };
}

function normalizeParallel(
  item: Record<string, unknown>,
  at: string,
): ParallelNode {
  if (
    !Array.isArray(item.branches) ||
    item.branches.length < 2 ||
    item.branches.length > GRAPH_LIMITS.parallelBranches
  )
    fail(
      `${at}.branches`,
      `2 to ${GRAPH_LIMITS.parallelBranches} branches.`,
    );
  const keys = new Set<string>();
  return {
    id: id(item.id, `${at}.id`),
    kind: 'parallel',
    join: id(item.join, `${at}.join`),
    branches: (item.branches as unknown[]).map((raw, index) => {
      const { rawWhen: _ignored, ...branch } = normalizeBranch(
        raw,
        `${at}.branches.${index}`,
        keys,
        false,
      );
      return branch;
    }),
    whenAllEmpty: oneOf(
      item.whenAllEmpty,
      `${at}.whenAllEmpty`,
      ['skip', 'error'] as const,
      'error',
    ),
  };
}

/**
 * Checks the shape of a flow diagram and fills in defaults. What is checked here is what one node can say about
 * itself; whether the nodes hold together (cycles, joins, unreachable nodes, ranges, people) is `checkFlow`'s.
 */
export function normalizeGraph(
  input: unknown,
  context: NormalizeContext,
): FlowGraph {
  if (!isRecord(input)) fail('', 'A flow definition.');
  const raw = input as Record<string, unknown>;
  if (raw.schema !== 2) fail('schema', 'The schema is 2.');
  if (
    !Array.isArray(raw.nodes) ||
    !raw.nodes.length ||
    raw.nodes.length > GRAPH_LIMITS.nodes
  )
    fail('nodes', `1 to ${GRAPH_LIMITS.nodes} nodes.`);
  const seen = new Set<string>();
  const nodes = (raw.nodes as unknown[]).map((rawNode, index): FlowNode => {
    const at = `nodes.${index}`;
    if (!isRecord(rawNode)) fail(at, 'A node.');
    const item = rawNode as Record<string, unknown>;
    const nodeId = id(item.id, `${at}.id`);
    if (seen.has(nodeId)) fail(`${at}.id`, `Two nodes use the id ${nodeId}.`);
    seen.add(nodeId);
    switch (item.kind) {
      case 'start': {
        if (nodeId !== 'start') fail(`${at}.id`, 'The start node is "start".');
        return {
          id: 'start',
          kind: 'start',
          next: id(item.next, `${at}.next`),
        } satisfies StartNode;
      }
      case 'end': {
        if (nodeId !== 'end') fail(`${at}.id`, 'The end node is "end".');
        return { id: 'end', kind: 'end' } satisfies EndNode;
      }
      case 'step':
        return normalizeStep(item, at, context);
      case 'condition':
        return normalizeCondition(item, at, context);
      case 'parallel':
        return normalizeParallel(item, at);
      case 'join':
        return {
          id: nodeId,
          kind: 'join',
          of: id(item.of, `${at}.of`),
          next: id(item.next, `${at}.next`),
        } satisfies JoinNode;
      default:
        return fail(`${at}.kind`, 'A kind of node.');
    }
  });
  return { schema: 2, nodes };
}
