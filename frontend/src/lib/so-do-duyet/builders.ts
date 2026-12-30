import type {
  ConditionBranch,
  FieldInfo,
  FlowCondition,
  FlowGraph,
  FlowNode,
  StepNode,
} from './index.ts';

/** A step with the defaults a normalised one has. */
export const step = (
  id: string,
  next: string,
  extra: Partial<StepNode> = {},
): StepNode => ({
  id,
  kind: 'step',
  next,
  title: `Bước ${id}`,
  who: [{ kind: 'user', userIds: [`u-${id}`] }],
  decide: 'one',
  whenEmpty: 'error',
  remindAfterHours: null,
  dueAfterHours: null,
  onOverdue: 'none',
  returnTo: 'submitter',
  resubmit: 'restart',
  allowAdd: false,
  allowTransfer: false,
  ...extra,
});

export const branch = (
  key: string,
  next: string,
  extra: Partial<ConditionBranch> = {},
): ConditionBranch => ({ key, active: true, next, ...extra });

export const graph = (...nodes: FlowNode[]): FlowGraph => ({
  schema: 2,
  nodes: [
    { id: 'start', kind: 'start', next: nodes[0]?.id ?? 'end' },
    ...nodes,
    { id: 'end', kind: 'end' },
  ],
});

export const when = (
  field: string,
  op: FlowCondition['op'],
  value?: FlowCondition['value'],
): FlowCondition => ({ field, op, ...(value === undefined ? {} : { value }) });

export const FIELDS: FieldInfo = {
  total: { kind: 'decimal' },
  title: { kind: 'string' },
  dueDate: { kind: 'date' },
  supplier: { kind: 'string' },
  unitId: { kind: 'string', ref: 'unit' },
  ownerId: { kind: 'string', ref: 'user' },
};

export const within = (unit: string, root: string): boolean =>
  unit === root || unit.startsWith(`${root}/`);

/**
 * The diagram of the design document: a chain of three amounts, a parallel pair at the top.
 * start > S1 > amount(<1m: empty, 1m..20m: S2, >=20m: S2 then S3) > join > end
 */
export const byAmount = (): FlowGraph =>
  graph(
    step('s1', 'amount'),
    {
      id: 'amount',
      kind: 'condition',
      join: 'amountJoin',
      rule: { kind: 'ranges', field: 'total', bounds: [1_000_000, 20_000_000], empty: 'low' },
      branches: [
        branch('low', 'amountJoin', { label: 'Dưới 1 triệu' }),
        branch('mid', 's2', { label: 'Từ 1 triệu' }),
        branch('high', 's3', { label: 'Từ 20 triệu' }),
      ],
    },
    step('s2', 'amountJoin'),
    step('s3', 's4'),
    step('s4', 'amountJoin'),
    { id: 'amountJoin', kind: 'join', of: 'amount', next: 'end' },
  );
