import type {
  ApproverSource,
  FlowGraph,
  FlowNode,
  StepNode,
} from './types.ts';

/** The words a template writes into the steps it makes; the caller passes them in its own language. */
export interface TemplateWords {
  readonly head: string;
  readonly up: string;
}

export type TemplateId = 'one' | 'two' | 'ranges';

const step = (
  id: string,
  next: string,
  title: string,
  who: readonly ApproverSource[],
): StepNode => ({
  id,
  kind: 'step',
  next,
  title,
  who,
  decide: 'one',
  whenEmpty: 'skip',
  remindAfterHours: null,
  dueAfterHours: null,
  onOverdue: 'none',
  returnTo: 'submitter',
  resubmit: 'restart',
  allowAdd: false,
  allowTransfer: false,
});

const HEAD: ApproverSource = { kind: 'head', level: 1 };
const UP: ApproverSource = { kind: 'head', level: 2 };

/**
 * The three ready-made flows of an empty type ("Bắt đầu từ một mẫu", docs/design/luong-duyet-dag.md, 5.2): one person,
 * two steps, or a split by ranges of a money field with one more step above the bound. They are plain diagrams for the
 * editor to show, unsaved; nothing here needs a role the company may not have.
 */
export function templateGraph(
  id: TemplateId,
  words: TemplateWords,
  options: { readonly field?: string; readonly bound?: number } = {},
): FlowGraph {
  const nodes: FlowNode[] = [];
  if (id === 'one') {
    nodes.push(
      { id: 'start', kind: 'start', next: 's1' },
      step('s1', 'end', words.head, [HEAD]),
    );
  } else if (id === 'two') {
    nodes.push(
      { id: 'start', kind: 'start', next: 's1' },
      step('s1', 's2', words.head, [HEAD]),
      step('s2', 'end', words.up, [UP]),
    );
  } else {
    nodes.push(
      { id: 'start', kind: 'start', next: 'c1' },
      {
        id: 'c1',
        kind: 'condition',
        join: 'j1',
        rule: {
          kind: 'ranges',
          field: options.field ?? '',
          bounds: [options.bound ?? 20_000_000],
          empty: 'b1',
        },
        branches: [
          { key: 'b1', active: true, next: 's1' },
          { key: 'b2', active: true, next: 's2' },
        ],
      },
      step('s1', 'j1', words.head, [HEAD]),
      step('s2', 's3', words.head, [HEAD]),
      step('s3', 'j1', words.up, [UP]),
      { id: 'j1', kind: 'join', of: 'c1', next: 'end' },
    );
  }
  nodes.push({ id: 'end', kind: 'end' });
  return { schema: 2, nodes };
}
