import { describe, expect, it } from 'vitest';
import {
  afterOf,
  ancestors,
  descendants,
  isReady,
  nearestDone,
  routeOf,
  type ConditionNode,
  type ParallelNode,
} from './index.ts';
import { branch, byAmount, graph, step, when, within } from './builders.ts';

const ids = (plan: ReturnType<typeof routeOf>) =>
  plan.steps.map((entry) => entry.node.id);

describe('routeOf: a condition by ranges', () => {
  const plan = (total: unknown) => routeOf(byAmount(), { total }, within);

  it('takes the lowest range below the first bound', () => {
    const result = plan(500_000);
    expect(ids(result)).toEqual(['s1']);
    expect(result.route.choices).toEqual({ amount: 'low' });
    expect(result.route.values).toEqual({ total: 500_000 });
  });

  it('a bound belongs to the range above it', () => {
    expect(ids(plan(1_000_000))).toEqual(['s1', 's2']);
    expect(ids(plan(19_999_999))).toEqual(['s1', 's2']);
    expect(ids(plan(20_000_000))).toEqual(['s1', 's3', 's4']);
  });

  it('reads a number sent as text, and records the value', () => {
    const result = plan('35200000.50');
    expect(result.route.choices.amount).toBe('high');
    expect(result.route.values.total).toBe('35200000.50');
  });

  it('a blank field goes to the branch named empty', () => {
    expect(plan(null).route.choices.amount).toBe('low');
    expect(plan('').route.choices.amount).toBe('low');
  });

  it('every step knows the steps right before it', () => {
    const result = plan(25_000_000);
    expect(result.steps.map((entry) => entry.after)).toEqual([[], [0], [1]]);
    expect(result.route.nodes).toEqual([
      'start',
      's1',
      'amount',
      's3',
      's4',
      'amountJoin',
      'end',
    ]);
  });

  it('a switched-off branch is not considered: the document goes to the next one', () => {
    const diagram = byAmount();
    const nodes = diagram.nodes.map((node) =>
      node.id === 'amount'
        ? ({
            ...(node as ConditionNode),
            branches: (node as ConditionNode).branches.map((entry) =>
              entry.key === 'mid' ? { ...entry, active: false } : entry,
            ),
          } satisfies ConditionNode)
        : node,
    );
    const result = routeOf({ ...diagram, nodes }, { total: 5_000_000 }, within);
    expect(result.route.choices.amount).toBe('high');
  });
});

describe('routeOf: a condition by rules', () => {
  const diagram = graph(
    {
      id: 'c',
      kind: 'condition',
      join: 'cj',
      rule: { kind: 'rules' },
      branches: [
        branch('vip', 'a', { when: [when('supplier', 'eq', 'VIP')] }),
        branch('big', 'b', {
          when: [when('total', 'gte', 1000), when('title', 'ne', 'x')],
        }),
        branch('rest', 'cj'),
      ],
    },
    step('a', 'cj'),
    step('b', 'cj'),
    { id: 'cj', kind: 'join', of: 'c', next: 'end' },
  );

  it('the first branch that holds wins, the last takes the rest', () => {
    expect(
      ids(routeOf(diagram, { supplier: 'VIP', total: 5000 }, within)),
    ).toEqual(['a']);
    expect(ids(routeOf(diagram, { supplier: 'N', total: 5000 }, within))).toEqual(
      ['b'],
    );
    const rest = routeOf(diagram, { supplier: 'N', total: 5, title: 'x' }, within);
    expect(ids(rest)).toEqual([]);
    expect(rest.route.choices.c).toBe('rest');
  });

  it('records the fields it read', () => {
    const result = routeOf(diagram, { supplier: 'N', total: 5000 }, within);
    expect(result.route.values).toEqual({
      supplier: 'N',
      total: 5000,
      title: null,
    });
  });

  it('a unit condition asks the organisation', () => {
    const byUnit = graph(
      {
        id: 'c',
        kind: 'condition',
        join: 'cj',
        rule: { kind: 'rules' },
        branches: [
          branch('in', 'a', { when: [when('unitId', 'within', 'U1')] }),
          branch('out', 'cj'),
        ],
      },
      step('a', 'cj'),
      { id: 'cj', kind: 'join', of: 'c', next: 'end' },
    );
    expect(ids(routeOf(byUnit, { unitId: 'U1/U2' }, within))).toEqual(['a']);
    expect(ids(routeOf(byUnit, { unitId: 'U9' }, within))).toEqual([]);
  });
});

describe('routeOf: parallel nodes, early ends and refusals', () => {
  const parallel = graph(
    step('s1', 'p'),
    {
      id: 'p',
      kind: 'parallel',
      join: 'pj',
      whenAllEmpty: 'skip',
      branches: [
        { key: 'a', active: true, next: 'a1' },
        { key: 'b', active: true, next: 'b1' },
      ],
    } satisfies ParallelNode,
    step('a1', 'a2'),
    step('a2', 'pj'),
    step('b1', 'pj'),
    { id: 'pj', kind: 'join', of: 'p', next: 'last' },
    step('last', 'end'),
  );

  it('runs every branch from the same step and waits for the last of each', () => {
    const result = routeOf(parallel, {}, within);
    expect(ids(result)).toEqual(['s1', 'a1', 'a2', 'b1', 'last']);
    expect(result.steps.map((entry) => entry.after)).toEqual([
      [],
      [0],
      [1],
      [0],
      [2, 3],
    ]);
    expect(result.parallels).toEqual([
      { node: 'p', from: 1, to: 4, whenAllEmpty: 'skip' },
    ]);
  });

  it('an empty branch is done at once, the step after waits for the others', () => {
    const empty = graph(
      step('s1', 'p'),
      {
        id: 'p',
        kind: 'parallel',
        join: 'pj',
        whenAllEmpty: 'skip',
        branches: [
          { key: 'a', active: true, next: 'a1' },
          { key: 'b', active: true, next: 'pj' },
        ],
      } satisfies ParallelNode,
      step('a1', 'pj'),
      { id: 'pj', kind: 'join', of: 'p', next: 'last' },
      step('last', 'end'),
    );
    expect(routeOf(empty, {}, within).steps.map((entry) => entry.after)).toEqual(
      [[], [0], [1]],
    );
  });

  it('"Duyệt xong luôn" stops the path: nothing after the join counts', () => {
    const early = graph(
      {
        id: 'c',
        kind: 'condition',
        join: 'cj',
        rule: { kind: 'rules' },
        branches: [
          branch('small', 'cj', {
            when: [when('total', 'lt', 500)],
            end: 'approve',
          }),
          branch('rest', 'cj'),
        ],
      },
      { id: 'cj', kind: 'join', of: 'c', next: 'after' },
      step('after', 'end'),
    );
    const small = routeOf(early, { total: 100 }, within);
    expect(ids(small)).toEqual([]);
    expect(small.early).toEqual({ node: 'c', branch: 'small' });
    const rest = routeOf(early, { total: 900 }, within);
    expect(ids(rest)).toEqual(['after']);
    expect(rest.early).toBeUndefined();
  });

  it('"Không cho gửi" says which branch refused and why', () => {
    const refuse = graph(
      {
        id: 'c',
        kind: 'condition',
        join: 'cj',
        rule: { kind: 'rules' },
        branches: [
          branch('no', 'cj', {
            when: [when('total', 'eq', 0)],
            end: 'refuse',
            refuseMessage: 'Nhập số tiền.',
          }),
          branch('rest', 'cj'),
        ],
      },
      { id: 'cj', kind: 'join', of: 'c', next: 'end' },
    );
    expect(routeOf(refuse, { total: 0 }, within).refused).toEqual({
      node: 'c',
      branch: 'no',
      message: 'Nhập số tiền.',
    });
  });

  it('a condition inside a parallel branch rejoins before the parallel join', () => {
    const nested = graph(
      {
        id: 'p',
        kind: 'parallel',
        join: 'pj',
        whenAllEmpty: 'skip',
        branches: [
          { key: 'a', active: true, next: 'c' },
          { key: 'b', active: true, next: 'b1' },
        ],
      } satisfies ParallelNode,
      {
        id: 'c',
        kind: 'condition',
        join: 'cj',
        rule: { kind: 'rules' },
        branches: [
          branch('x', 'cx', { when: [when('total', 'gt', 10)] }),
          branch('y', 'cj'),
        ],
      },
      step('cx', 'cj'),
      { id: 'cj', kind: 'join', of: 'c', next: 'pj' },
      step('b1', 'pj'),
      { id: 'pj', kind: 'join', of: 'p', next: 'end' },
    );
    const big = routeOf(nested, { total: 20 }, within);
    expect(ids(big)).toEqual(['cx', 'b1']);
    const small = routeOf(nested, { total: 1 }, within);
    expect(ids(small)).toEqual(['b1']);
  });
});

describe('routeOf: where a rejection goes back to', () => {
  it('turns the id of the step into a place in the plan', () => {
    const diagram = graph(
      step('a', 'b'),
      step('b', 'c'),
      step('c', 'end', { returnTo: 'step', returnStep: 'a' }),
    );
    const plan = routeOf(diagram, {}, within);
    expect(plan.steps.map((entry) => entry.returnIndex)).toEqual([
      undefined,
      undefined,
      0,
    ]);
  });

  it('follows the path that was taken: the same id has another place on another path', () => {
    const diagram = graph(
      {
        id: 'c',
        kind: 'condition',
        join: 'cj',
        rule: { kind: 'rules' },
        branches: [
          branch('x', 'a', { when: [when('total', 'gt', 5)] }),
          branch('y', 'cj'),
        ],
      },
      step('a', 'cj'),
      { id: 'cj', kind: 'join', of: 'c', next: 'z' },
      step('z', 'end', { returnTo: 'step', returnStep: 'a' }),
    );
    expect(routeOf(diagram, { total: 9 }, within).steps[1].returnIndex).toBe(0);
    // R15 refuses this diagram when saved; a plan made of it anyway has no place to go back to.
    expect(routeOf(diagram, { total: 1 }, within).steps[0].returnIndex).toBeUndefined();
  });
});

describe('steps of a run read as a graph', () => {
  const level = (index: number, status: string, after?: number[]) => ({
    index,
    status,
    ...(after ? { after } : {}),
  });

  it('a run of the old shape reads as a line', () => {
    expect(afterOf(level(0, 'waiting'))).toEqual([]);
    expect(afterOf(level(3, 'waiting'))).toEqual([2]);
  });

  it('a step is ready once what is before it is passed, carried or skipped through', () => {
    const steps = [
      level(0, 'passed'),
      level(1, 'skipped'),
      level(2, 'waiting'),
      level(3, 'waiting'),
    ];
    expect(isReady(steps, 2)).toBe(true);
    expect(isReady(steps, 3)).toBe(false);
    // A skipped step lets a successor through only when its own predecessors are done.
    expect(
      isReady([level(0, 'active'), level(1, 'skipped'), level(2, 'waiting')], 2),
    ).toBe(false);
  });

  it('a parallel pair gates the step after both', () => {
    const steps = [
      level(0, 'passed'),
      level(1, 'passed', [0]),
      level(2, 'active', [0]),
      level(3, 'waiting', [1, 2]),
    ];
    expect(isReady(steps, 3)).toBe(false);
    steps[2].status = 'passed';
    expect(isReady(steps, 3)).toBe(true);
  });

  it('finds the passed steps before, the ancestors and the descendants', () => {
    const steps = [
      level(0, 'passed'),
      level(1, 'skipped', [0]),
      level(2, 'passed', [0]),
      level(3, 'active', [1]),
      level(4, 'waiting', [2, 3]),
    ];
    expect(nearestDone(steps, 3)).toEqual([0]);
    expect(nearestDone(steps, 4)).toEqual([2]);
    expect([...ancestors(steps, 4)].sort()).toEqual([0, 1, 2, 3]);
    expect([...descendants(steps, [1])].sort()).toEqual([1, 3, 4]);
  });
});
