import { describe, expect, it } from 'vitest';
import {
  FlowDefinitionError,
  canSave,
  checkFlow,
  implies,
  layoutFlow,
  normalizeGraph,
  type ConditionNode,
  type FlowGraph,
  type FlowNode,
  type ParallelNode,
  type StepNode,
} from './index.ts';
import { FIELDS, branch, byAmount, graph, step, when } from './builders.ts';

const codes = (diagram: FlowGraph, facts?: Parameters<typeof checkFlow>[1]['facts']) =>
  checkFlow(diagram, { fields: FIELDS, ...(facts ? { facts } : {}) }).map(
    (item) => item.code,
  );
const rulesDiagram = (
  branches: ConditionNode['branches'],
  extra: FlowNode[] = [],
): FlowGraph =>
  graph(
    { id: 'c', kind: 'condition', join: 'cj', rule: { kind: 'rules' }, branches },
    step('a', 'cj'),
    step('b', 'cj'),
    ...extra,
    { id: 'cj', kind: 'join', of: 'c', next: 'end' },
  );

describe('checkFlow', () => {
  it('a sound diagram has no error', () => {
    expect(canSave(checkFlow(byAmount(), { fields: FIELDS }))).toBe(true);
  });

  it('R1 cycle, R2 unreachable, R3 dead end, R4 bad nesting: only an API sends these', () => {
    const loop = graph(step('a', 'b'), step('b', 'a'));
    expect(codes(loop)).toContain('cycle');
    const lonely = graph(step('a', 'end'), step('z', 'end'));
    expect(codes(lonely)).toEqual(['unreachable']);
    const dead = graph(
      step('a', 'p'),
      {
        id: 'p',
        kind: 'parallel',
        join: 'pj',
        whenAllEmpty: 'skip',
        branches: [
          { key: 'x', active: true, next: 'x1' },
          { key: 'y', active: true, next: 'pj' },
        ],
      } satisfies ParallelNode,
      step('x1', 'end'),
      { id: 'pj', kind: 'join', of: 'p', next: 'end' },
    );
    expect(codes(dead)).toContain('deadEnd');
    const crossed = graph(
      {
        id: 'p',
        kind: 'parallel',
        join: 'pj',
        whenAllEmpty: 'skip',
        branches: [
          { key: 'x', active: true, next: 'x1' },
          { key: 'y', active: true, next: 'pj' },
        ],
      } satisfies ParallelNode,
      step('x1', 'qj'),
      { id: 'pj', kind: 'join', of: 'p', next: 'end' },
      { id: 'qj', kind: 'join', of: 'q', next: 'end' },
    );
    expect(codes(crossed)).toContain('badNesting');
  });

  it('R5: the last branch is "Còn lại"', () => {
    const open = rulesDiagram([
      branch('x', 'a', { when: [when('total', 'gt', 5)] }),
      branch('y', 'b', { when: [when('total', 'lte', 5)] }),
    ]);
    expect(codes(open)).toContain('noOtherwise');
  });

  it('R6: a branch an earlier one already takes everything of', () => {
    const shadow = rulesDiagram([
      branch('wide', 'a', { when: [when('total', 'gte', 1000)] }),
      branch('narrow', 'b', { when: [when('total', 'gte', 5000)] }),
      branch('rest', 'cj'),
    ]);
    const found = checkFlow(shadow, { fields: FIELDS }).find(
      (item) => item.code === 'neverTaken',
    );
    expect(found).toMatchObject({ node: 'c', branch: 'narrow', level: 'error' });
    const fine = rulesDiagram([
      branch('narrow', 'a', { when: [when('total', 'gte', 5000)] }),
      branch('wide', 'b', { when: [when('total', 'gte', 1000)] }),
      branch('rest', 'cj'),
    ]);
    expect(codes(fine)).not.toContain('neverTaken');
  });

  it('R7 bounds rise strictly, R8 a range needs a number or date, R13 the field must exist', () => {
    const range = (field: string, bounds: (number | string)[]) =>
      graph(
        {
          id: 'c',
          kind: 'condition',
          join: 'cj',
          rule: { kind: 'ranges', field, bounds, empty: 'k0' },
          branches: bounds.concat(0).map((_, i) => branch(`k${i}`, 'cj')),
        },
        { id: 'cj', kind: 'join', of: 'c', next: 'end' },
      );
    expect(codes(range('total', [10, 10]))).toContain('boundsOrder');
    expect(codes(range('total', [10, 5]))).toContain('boundsOrder');
    expect(codes(range('total', [10, 20]))).not.toContain('boundsOrder');
    expect(codes(range('supplier', [10]))).toContain('rangeField');
    expect(codes(range('nope', [10]))).toContain('field');
  });

  it('R9: "Không cho gửi" only on a branch without steps', () => {
    const wrong = rulesDiagram([
      branch('no', 'a', { when: [when('total', 'eq', 0)], end: 'refuse' }),
      branch('rest', 'b'),
    ]);
    expect(codes(wrong)).toContain('refuseWithSteps');
    const right = rulesDiagram([
      branch('no', 'cj', { when: [when('total', 'eq', 0)], end: 'refuse' }),
      branch('rest', 'cj'),
    ]);
    expect(codes(right)).not.toContain('refuseWithSteps');
  });

  it('R10, R11 and R13 on a step', () => {
    const base = (extra: Partial<StepNode>) => graph(step('a', 'end', extra));
    expect(codes(base({ who: [] }))).toContain('noApprover');
    expect(codes(base({ who: [{ kind: 'user', userIds: [] }] }))).toContain(
      'noApprover',
    );
    expect(codes(base({ remindAfterHours: 10, dueAfterHours: 5 }))).toContain(
      'deadline',
    );
    expect(codes(base({ onOverdue: 'approve' }))).toContain('deadline');
    expect(codes(base({ who: [{ kind: 'field', field: 'title' }] }))).toContain(
      'field',
    );
    expect(codes(base({ who: [{ kind: 'field', field: 'ownerId' }] }))).not.toContain(
      'field',
    );
  });

  it('R12: limits of nodes, steps on a path and nesting', () => {
    const chain = (count: number) =>
      graph(
        ...Array.from({ length: count }, (_, i) =>
          step(`s${i}`, i === count - 1 ? 'end' : `s${i + 1}`),
        ),
      );
    expect(codes(chain(20))).not.toContain('limit');
    expect(codes(chain(21))).toContain('limit');
    expect(codes(chain(41))).toContain('limit');
    const deep = (levels: number): FlowGraph => {
      const nodes: FlowNode[] = [];
      for (let i = 0; i < levels; i += 1)
        nodes.push({
          id: `p${i}`,
          kind: 'parallel',
          join: `j${i}`,
          whenAllEmpty: 'skip',
          branches: [
            { key: 'a', active: true, next: i === levels - 1 ? `j${i}` : `p${i + 1}` },
            { key: 'b', active: true, next: `j${i}` },
          ],
        });
      for (let i = levels - 1; i >= 0; i -= 1)
        nodes.push({ id: `j${i}`, kind: 'join', of: `p${i}`, next: i === 0 ? 'end' : `j${i - 1}` });
      return graph(...nodes);
    };
    expect(codes(deep(3))).not.toContain('limit');
    expect(codes(deep(4))).toContain('limit');
  });

  it('R14 and W1 from who holds a role', () => {
    const role = (whenEmpty: 'skip' | 'error') =>
      graph(step('a', 'end', { who: [{ kind: 'role', role: 'kttruong' }], whenEmpty }));
    const nobody = { roleHolders: { kttruong: { total: 0 } } };
    expect(codes(role('error'), nobody)).toContain('roleNobody');
    expect(codes(role('skip'), nobody)).toEqual(['roleEmpty']);
    expect(codes(role('error'))).not.toContain('roleNobody');
    expect(
      codes(role('error'), {
        roleHolders: { kttruong: { total: 2, emptyUnits: ['Phòng Kế toán'] } },
      }),
    ).toEqual(['roleEmpty']);
  });

  it('a source that can yield nobody: deleted role, gone person, gone unit', () => {
    const facts = { roleHolders: { co: { total: 2 } }, goneUsers: ['u7'], unitIds: ['d1'] };
    const issues = (who: StepNode['who'], whenEmpty: 'skip' | 'error' = 'error') =>
      checkFlow(graph(step('a', 'end', { who, whenEmpty })), { fields: FIELDS, facts })
        .filter((i) => i.code === 'roleNobody' || i.code === 'roleEmpty')
        .map((i) => [i.code, i.params]);
    const gone = { roles: ['mat'], goneRoles: ['mat'] };
    expect(issues([{ kind: 'role', role: 'mat' }])).toEqual([['roleNobody', gone]]);
    expect(issues([{ kind: 'role', role: 'mat' }], 'skip')).toEqual([['roleEmpty', gone]]);
    expect(issues([{ kind: 'role', role: 'co' }, { kind: 'role', role: 'mat' }])).toEqual([
      ['roleEmpty', { ...gone, partial: true }],
    ]);
    expect(issues([{ kind: 'user', userIds: ['u7'] }])).toEqual([['roleNobody', { goneUsers: ['u7'] }]]);
    expect(issues([{ kind: 'user', userIds: ['u7', 'u3'] }])).toEqual([]);
    expect(issues([{ kind: 'unitHead', unitId: 'd9' }])).toEqual([['roleNobody', { goneUnits: ['d9'] }]]);
    expect(issues([{ kind: 'unitHead', unitId: 'd1' }])).toEqual([]);
  });

  it('warnings do not stop a save', () => {
    const twice = graph(
      step('a', 'b', { who: [{ kind: 'user', userIds: ['x'] }] }),
      step('b', 'end', { who: [{ kind: 'user', userIds: ['x'] }] }),
    );
    const found = checkFlow(twice, { fields: FIELDS });
    expect(found.map((item) => item.code)).toContain('twiceInRow');
    expect(canSave(found)).toBe(true);
  });

  it('W2 W4 W5 W7', () => {
    const head = (allowSelf?: boolean) =>
      graph(step('a', 'end', { who: [{ kind: 'head', level: 1, ...(allowSelf ? { allowSelf } : {}) }] }));
    expect(codes(head(true))).toContain('selfApprove');
    // The submitter is left out by default, so a head step alone says nothing.
    expect(codes(head())).not.toContain('selfApprove');
    expect(
      codes(
        graph(
          step('a', 'end', {
            decide: 'quorum',
            quorum: 3,
            who: [{ kind: 'user', userIds: ['x', 'y'] }],
          }),
        ),
      ),
    ).toContain('quorumHigh');
    // Nothing before, nothing after and the branch is empty: approved at once.
    const quick = rulesDiagram([
      branch('small', 'cj', { when: [when('total', 'lt', 5)] }),
      branch('mid', 'a', { when: [when('total', 'lt', 50)] }),
      branch('rest', 'b'),
    ]);
    expect(codes(quick)).toContain('emptyBranch');
    const same = graph(
      {
        id: 'c',
        kind: 'condition',
        join: 'cj',
        rule: { kind: 'rules' },
        branches: [
          branch('x', 'a', { when: [when('total', 'gt', 5)] }),
          branch('y', 'b'),
        ],
      },
      step('a', 'cj', { who: [{ kind: 'user', userIds: ['q'] }] }),
      step('b', 'cj', { who: [{ kind: 'user', userIds: ['q'] }] }),
      { id: 'cj', kind: 'join', of: 'c', next: 'end' },
    );
    expect(codes(same)).toContain('sameBranches');
  });

  it('an early end inside a parallel branch is refused', () => {
    const inner = graph(
      {
        id: 'p',
        kind: 'parallel',
        join: 'pj',
        whenAllEmpty: 'skip',
        branches: [
          { key: 'a', active: true, next: 'c' },
          { key: 'b', active: true, next: 'pj' },
        ],
      } satisfies ParallelNode,
      {
        id: 'c',
        kind: 'condition',
        join: 'cj',
        rule: { kind: 'rules' },
        branches: [
          branch('x', 'cj', { when: [when('total', 'gt', 5)], end: 'approve' }),
          branch('y', 'cj'),
        ],
      },
      { id: 'cj', kind: 'join', of: 'c', next: 'pj' },
      { id: 'pj', kind: 'join', of: 'p', next: 'end' },
    );
    expect(codes(inner)).toContain('earlyInParallel');
  });

  it('is fast on 80 nodes', () => {
    const chain = graph(
      ...Array.from({ length: 19 }, (_, i) => step(`s${i}`, `s${i + 1}`)),
      step('s19', 'end'),
    );
    const started = performance.now();
    for (let i = 0; i < 20; i += 1) checkFlow(chain, { fields: FIELDS });
    expect((performance.now() - started) / 20).toBeLessThan(5);
  });
});

describe('R15 returnTarget', () => {
  const fork = (back: Partial<StepNode>, other: Partial<StepNode> = {}) =>
    graph(
      step('s1', 'c'),
      {
        id: 'c',
        kind: 'condition',
        join: 'cj',
        rule: { kind: 'rules' },
        branches: [
          branch('x', 'a', { when: [when('total', 'gt', 5)] }),
          branch('y', 'b'),
        ],
      },
      step('a', 'cj', other),
      step('b', 'cj', back),
      { id: 'cj', kind: 'join', of: 'c', next: 'last' },
      step('last', 'end'),
    );
  const bad = (diagram: FlowGraph) =>
    checkFlow(diagram, { fields: FIELDS }).filter(
      (item) => item.code === 'returnTarget',
    );

  it('a step above on the same path is fine, also above the fork', () => {
    expect(bad(fork({ returnTo: 'step', returnStep: 's1' }))).toEqual([]);
    expect(
      bad(
        graph(
          step('a', 'b'),
          step('b', 'c'),
          step('c', 'end', { returnTo: 'step', returnStep: 'a' }),
        ),
      ),
    ).toEqual([]);
  });

  it('another branch of a condition, a step after, itself or nothing is refused', () => {
    expect(bad(fork({ returnTo: 'step', returnStep: 'a' }))).toHaveLength(1);
    expect(
      bad(
        graph(
          step('a', 'b', { returnTo: 'step', returnStep: 'b' }),
          step('b', 'end'),
        ),
      ),
    ).toHaveLength(1);
    expect(
      bad(graph(step('a', 'end', { returnTo: 'step', returnStep: 'a' }))),
    ).toHaveLength(1);
    expect(bad(graph(step('a', 'end', { returnTo: 'step' })))).toHaveLength(1);
  });

  it('a neighbouring parallel branch is refused, but a step before the parallel node, and all of it after the join, are fine', () => {
    const p = (back: Partial<StepNode>, tail: Partial<StepNode> = {}) =>
      graph(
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
        step('a1', 'pj'),
        step('b1', 'pj', back),
        { id: 'pj', kind: 'join', of: 'p', next: 'last' },
        step('last', 'end', tail),
      );
    expect(bad(p({ returnTo: 'step', returnStep: 'a1' }))).toHaveLength(1);
    expect(bad(p({ returnTo: 'step', returnStep: 's1' }))).toEqual([]);
    expect(bad(p({}, { returnTo: 'step', returnStep: 'a1' }))).toEqual([]);
    expect(bad(p({}, { returnTo: 'step', returnStep: 'b1' }))).toEqual([]);
  });

  it('moving the target into another branch makes the step report it', () => {
    const ok = fork({ returnTo: 'step', returnStep: 's1' });
    expect(bad(ok)).toEqual([]);
    const moved = {
      ...ok,
      nodes: ok.nodes.map((node) =>
        node.id === 'b' ? ({ ...node, returnStep: 'a' } as FlowNode) : node,
      ),
    };
    expect(bad(moved)[0]).toMatchObject({ node: 'b', level: 'error' });
  });
});

describe('implies', () => {
  const c = (op: string, value?: unknown) => ({ field: 'f', op, value }) as never;
  it('knows what follows from what', () => {
    expect(implies(c('eq', 5), c('gte', 5))).toBe(true);
    expect(implies(c('eq', 5), c('gt', 5))).toBe(false);
    expect(implies(c('gt', 10), c('gte', 5))).toBe(true);
    expect(implies(c('gte', 5), c('gt', 5))).toBe(false);
    expect(implies(c('lt', 5), c('lte', 5))).toBe(true);
    expect(implies(c('in', ['a', 'b']), c('in', ['a', 'b', 'c']))).toBe(true);
    expect(implies(c('eq', 'a'), c('in', ['a', 'b']))).toBe(true);
    expect(implies(c('eq', 'a'), c('ne', 'b'))).toBe(true);
    expect(implies(c('eq', 'a'), c('notEmpty'))).toBe(true);
    expect(implies(c('empty'), c('notEmpty'))).toBe(false);
  });
});

describe('normalizeGraph', () => {
  const context = { fields: FIELDS, typeKey: 'T' };
  it('fills in the defaults of a step', () => {
    const made = normalizeGraph(
      {
        schema: 2,
        nodes: [
          { id: 'start', kind: 'start', next: 'a' },
          {
            id: 'a',
            kind: 'step',
            next: 'end',
            title: ' Kế toán ',
            who: [{ kind: 'role', role: 'kt' }],
          },
          { id: 'end', kind: 'end' },
        ],
      },
      context,
    );
    expect(made.nodes[1]).toMatchObject({
      title: 'Kế toán',
      decide: 'one',
      whenEmpty: 'error',
      returnTo: 'submitter',
      resubmit: 'restart',
      onOverdue: 'none',
      allowAdd: false,
    });
  });

  it('refuses a shape that is wrong, naming the path', () => {
    const bad = (nodes: unknown[]) => () =>
      normalizeGraph({ schema: 2, nodes }, context);
    expect(bad([{ id: 'start', kind: 'start' }])).toThrow(FlowDefinitionError);
    expect(() => normalizeGraph({ schema: 1, nodes: [] }, context)).toThrow(
      FlowDefinitionError,
    );
    let message = '';
    try {
      bad([
        { id: 'start', kind: 'start', next: 'a' },
        { id: 'a', kind: 'step', next: 'end', title: 'x', who: [] },
      ])();
    } catch (error) {
      message = (error as FlowDefinitionError).field;
    }
    expect(message).toBe('nodes.1.who');
  });

  it('a headChain stands alone and decides in turn', () => {
    const made = normalizeGraph(
      {
        schema: 2,
        nodes: [
          { id: 'start', kind: 'start', next: 'a' },
          {
            id: 'a',
            kind: 'step',
            next: 'end',
            title: 'Chuỗi',
            who: [{ kind: 'headChain', levels: 2 }],
            decide: 'all',
          },
          { id: 'end', kind: 'end' },
        ],
      },
      context,
    );
    expect((made.nodes[1] as StepNode).decide).toBe('sequential');
  });
});

describe('layoutFlow', () => {
  it('places every node once, inside the bounds, branches side by side', () => {
    const placed = layoutFlow(byAmount());
    const names = placed.nodes.map((node) => node.id).sort();
    expect(names).toEqual(
      ['amount', 'amountJoin', 'end', 's1', 's2', 's3', 's4', 'start'].sort(),
    );
    for (const node of placed.nodes) {
      expect(node.x).toBeGreaterThanOrEqual(0);
      expect(node.x + node.width).toBeLessThanOrEqual(placed.width + 0.001);
      expect(node.y).toBeGreaterThanOrEqual(0);
      expect(node.y + node.height).toBeLessThanOrEqual(placed.height + 0.001);
    }
    const at = (id: string) => placed.nodes.find((node) => node.id === id)!;
    expect(at('s2').x).not.toBe(at('s3').x);
    expect(at('s2').y).toBe(at('s3').y);
    expect(at('s4').y).toBeGreaterThan(at('s3').y);
    expect(at('amountJoin').y).toBeGreaterThan(at('s4').y);
    expect(at('end').y).toBeGreaterThan(at('amountJoin').y);
  });

  it('no two cards overlap and the edges name real nodes', () => {
    const placed = layoutFlow(byAmount());
    const boxes = placed.nodes.filter((node) => node.height > 0);
    for (const [i, a] of boxes.entries())
      for (const b of boxes.slice(i + 1))
        expect(
          a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y,
        ).toBe(true);
    const known = new Set(placed.nodes.map((node) => node.id));
    for (const edge of placed.edges) {
      expect(known.has(edge.from)).toBe(true);
      expect(known.has(edge.to)).toBe(true);
    }
    expect(placed.edges.filter((edge) => edge.from === 'amount')).toHaveLength(3);
  });

  it('lays out 40 steps in under 5 ms', () => {
    const chain = graph(
      ...Array.from({ length: 39 }, (_, i) => step(`s${i}`, `s${i + 1}`)),
      step('s39', 'end'),
    );
    const started = performance.now();
    for (let i = 0; i < 20; i += 1) layoutFlow(chain);
    expect((performance.now() - started) / 20).toBeLessThan(5);
  });
});

describe('nguồn người duyệt của SVN: scope và allowSelf', () => {
  const context = { fields: FIELDS, typeKey: 'don_mua_hang' };
  const sources = (who: unknown[]) => {
    const made = normalizeGraph(
      {
        schema: 2,
        nodes: [
          { id: 'start', kind: 'start', next: 'a' },
          { id: 'a', kind: 'step', title: 'Duyệt', next: 'end', who },
          { id: 'end', kind: 'end' },
        ],
      },
      context,
    );
    return (made.nodes[1] as unknown as { who: unknown[] }).who;
  };

  it('giữ scope unit và allowSelf, bỏ giá trị mặc định', () => {
    expect(
      sources([
        { kind: 'role', role: '7', scope: 'unit', allowSelf: true },
        { kind: 'role', role: '8', scope: 'all', allowSelf: false },
        { kind: 'user', userIds: ['1'] },
      ]),
    ).toEqual([
      { kind: 'role', role: '7', scope: 'unit', allowSelf: true },
      { kind: 'role', role: '8' },
      { kind: 'user', userIds: ['1'] },
    ]);
  });

  it('chặn scope lạ, allowSelf không phải đúng sai, và nguồn phó đơn vị', () => {
    expect(() => sources([{ kind: 'role', role: '7', scope: 'phong' }])).toThrow();
    expect(() => sources([{ kind: 'user', userIds: ['1'], allowSelf: 'co' }])).toThrow();
    expect(() => sources([{ kind: 'deputy', level: 1 }])).toThrow();
  });
});

describe('requireComment', () => {
  const chuan = (requireComment: unknown) =>
    normalizeGraph(
      {
        schema: 2,
        nodes: [
          { id: 'start', kind: 'start', next: 'a' },
          { id: 'a', kind: 'step', next: 'end', title: 'Kế toán', who: [{ kind: 'role', role: '7' }], requireComment },
          { id: 'end', kind: 'end' },
        ],
      },
      { fields: {}, typeKey: 't' },
    ).nodes[1];

  it('chỉ ghi vào sơ đồ khi true', () => {
    expect(chuan(true)).toHaveProperty('requireComment', true);
    expect(chuan(false)).not.toHaveProperty('requireComment');
  });

  it('sai kiểu thì báo đúng chỗ', () => {
    expect(() => chuan('co')).toThrowError(expect.objectContaining({ field: 'nodes.1.requireComment' }));
  });
});
