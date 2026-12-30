/**
 * The approval flow as a branching diagram (docs/design/luong-duyet-dag.md, section 3). Stored as JSON in
 * `approvalFlowVersions.definition` when `schema` is 2. Nodes form a series-parallel diagram: every node that opens
 * branches (Điều kiện, Song song) has exactly one join, so there is no cycle and every branch ends at its join.
 */
export type DecisionMode = 'one' | 'all' | 'sequential' | 'quorum';
/** Where a rejection goes: the submitter, the step before, one step above on the same path (`returnStep`), a passed step the rejecter picks, or the end. */
export type ReturnTarget =
  | 'submitter'
  | 'previous'
  | 'step'
  | 'choose'
  | 'end';
export type ResubmitMode = 'restart' | 'resume';
export type OverdueAction = 'none' | 'escalate' | 'approve' | 'reject';

export const CONDITION_OPS = [
  'eq',
  'ne',
  'in',
  'gt',
  'gte',
  'lt',
  'lte',
  'within',
  'empty',
  'notEmpty',
] as const;
export type ConditionOp = (typeof CONDITION_OPS)[number];

/** "Số tiền > 50.000.000", "Trường K = X", "Đơn vị = Phòng 2" (within: the unit or below it). All must hold. */
export interface FlowCondition {
  readonly field: string;
  readonly op: ConditionOp;
  readonly value?: string | number | boolean | readonly (string | number)[];
}

/**
 * One source of approvers; `alsoRole` keeps only the people who also hold that role ("đồng thời giữ vai trò").
 * `allowSelf` lets the person the document stands for approve it (off by default, as in qt-mold).
 * A role is the id of a role as text; `scope: 'unit'` keeps only the holders whose department is the document's or above it,
 * `'ownUnit'` only those of the document's own department.
 */
export type ApproverSource = (
  | { readonly kind: 'user'; readonly userIds: readonly string[] }
  | { readonly kind: 'role'; readonly role: string; readonly scope?: RoleScope }
  | { readonly kind: 'field'; readonly field: string }
  | { readonly kind: 'head'; readonly level: number }
  | {
      readonly kind: 'headChain';
      readonly levels?: number;
      readonly stopAt?: string;
    }
  | { readonly kind: 'unitHead'; readonly unitId: string }
) & { readonly alsoRole?: string; readonly allowSelf?: boolean };
export type RoleScope = 'all' | 'unit' | 'ownUnit';
export type ApproverSourceKind = ApproverSource['kind'];
export const SOURCE_KINDS: readonly ApproverSourceKind[] = [
  'user',
  'role',
  'field',
  'head',
  'headChain',
  'unitHead',
];

export interface StartNode {
  readonly id: 'start';
  readonly kind: 'start';
  readonly next: string;
}
/** "Duyệt xong": the document goes to Đã duyệt (or Ghi sổ for an accounting type). */
export interface EndNode {
  readonly id: 'end';
  readonly kind: 'end';
}

/** Bước duyệt: one group of people and one way to decide. Several groups at once use Song song. */
export interface StepNode {
  readonly id: string;
  readonly kind: 'step';
  readonly next: string;
  readonly title: string;
  readonly who: readonly ApproverSource[];
  readonly decide: DecisionMode;
  readonly quorum?: number;
  readonly whenEmpty: 'skip' | 'error';
  readonly remindAfterHours: number | null;
  readonly dueAfterHours: number | null;
  readonly onOverdue: OverdueAction;
  readonly returnTo: ReturnTarget;
  /** Only with 'step': the id of a step every path to this one goes through (R15, `returnTarget`). Each step carries its own; there is no flow-wide default. */
  readonly returnStep?: string;
  readonly resubmit: ResubmitMode;
  readonly allowAdd: boolean;
  readonly allowTransfer: boolean;
  /** Bắt ghi ý kiến khi duyệt (chỉ ghi vào sơ đồ khi bật). */
  readonly requireComment?: boolean;
}

export interface Branch {
  /** Stable across versions. */
  readonly key: string;
  /** The administrator's name; blank, and the client writes one from the condition. */
  readonly label?: string;
  /** A switched-off branch is not considered: the document goes to the next one. */
  readonly active: boolean;
  /** The first node of the branch, or the join's id when the branch is empty. */
  readonly next: string;
  /** "Đi hết nhánh thì" (a Điều kiện branch only): go on (default), approve now, or refuse Gửi duyệt. */
  readonly end?: 'continue' | 'approve' | 'refuse';
  readonly refuseMessage?: string;
}

export type ConditionRule =
  | {
      readonly kind: 'ranges';
      readonly field: string;
      readonly bounds: readonly (number | string)[];
      /** The key of the branch that takes a document whose field is empty. */
      readonly empty: string;
    }
  | { readonly kind: 'rules' };

export interface ConditionBranch extends Branch {
  /** A rules branch: every condition must hold. The last branch ("Còn lại") has none. */
  readonly when?: readonly FlowCondition[];
}

/**
 * Điều kiện: one node for every choice of path.
 * - ranges: one number or date field with 1 to 9 strictly rising bounds; branch i takes values from bound i-1 up to
 *   (not including) bound i, left to right from the lowest range; `empty` names the branch for a blank field.
 * - rules: each branch has `when` (all must hold), tried left to right, the first that holds is taken; the last
 *   branch has no `when` and takes the rest.
 */
export interface ConditionNode {
  readonly id: string;
  readonly kind: 'condition';
  readonly join: string;
  readonly rule: ConditionRule;
  readonly branches: readonly ConditionBranch[];
}

/** Song song: every branch runs at once; the join goes on when all are done; one rejection rejects the run. */
export interface ParallelNode {
  readonly id: string;
  readonly kind: 'parallel';
  readonly join: string;
  readonly branches: readonly Branch[];
  /** No branch found anybody: skip the node, or refuse Gửi duyệt. */
  readonly whenAllEmpty: 'skip' | 'error';
}

export interface JoinNode {
  readonly id: string;
  readonly kind: 'join';
  /** The id of the node whose branches meet here. */
  readonly of: string;
  readonly next: string;
}

export type FlowNode =
  | StartNode
  | EndNode
  | StepNode
  | ConditionNode
  | ParallelNode
  | JoinNode;

export interface FlowGraph {
  readonly schema: 2;
  /** The order carries no meaning; ids are unique within the flow. */
  readonly nodes: readonly FlowNode[];
}

export const GRAPH_LIMITS = {
  /** Nodes in a flow, joins included. */
  nodes: 80,
  steps: 40,
  /** Steps on one path. */
  pathSteps: 20,
  conditionBranches: 10,
  parallelBranches: 5,
  nesting: 3,
  conditions: 10,
  bounds: 9,
  sources: 10,
  users: 50,
  /** A year, in hours. */
  hours: 8760,
} as const;

/** A flow that does not hold together; `field` is the path in the definition, such as `nodes.2.who.0.role`. */
export class FlowDefinitionError extends Error {
  constructor(
    message: string,
    readonly field: string,
  ) {
    super(message);
    this.name = 'FlowDefinitionError';
  }
}

/** What a condition may read, by field name: its kind and, for a person or a unit, what it refers to. */
export type FieldInfo = Readonly<
  Record<string, { readonly kind: string; readonly ref?: 'user' | 'unit' }>
>;

/** A flow's nodes by id. */
export type NodeIndex = ReadonlyMap<string, FlowNode>;

export function indexNodes(graph: FlowGraph): Map<string, FlowNode> {
  const map = new Map<string, FlowNode>();
  for (const node of graph.nodes) map.set(node.id, node);
  return map;
}

export function isGraph(value: unknown): value is FlowGraph {
  return (
    !!value &&
    typeof value === 'object' &&
    !Array.isArray(value) &&
    (value as { schema?: unknown }).schema === 2 &&
    Array.isArray((value as { nodes?: unknown }).nodes)
  );
}
