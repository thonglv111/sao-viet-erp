import { describe, expect, it } from 'vitest';
import {
  diffFlows,
  layoutFlow,
  mergeFlows,
  type ConditionNode,
  type FlowGraph,
  type FlowNode,
  type ParallelNode,
} from './index.ts';
import { branch, byAmount, graph, step } from './builders.ts';

const swap = (source: FlowGraph, ...nodes: FlowNode[]): FlowGraph => ({
  ...source,
  nodes: [
    ...source.nodes.filter((node) => !nodes.some((next) => next.id === node.id)),
    ...nodes,
  ],
});
const without = (source: FlowGraph, ...ids: string[]): FlowGraph => ({
  ...source,
  nodes: source.nodes.filter((node) => !ids.includes(node.id)),
});
const amount = (source: FlowGraph) =>
  source.nodes.find((node) => node.id === 'amount') as ConditionNode;
/** A Song song of two steps put after s3, in the branch "high" of byAmount. */
const withParallel = (): FlowGraph => {
  const base = byAmount();
  const parallel: ParallelNode = {
    id: 'p',
    kind: 'parallel',
    join: 'pj',
    whenAllEmpty: 'skip',
    branches: [branch('l', 'p1'), branch('r', 'p2')],
  };
  return swap(
    base,
    step('s3', 'p'),
    parallel,
    step('p1', 'pj'),
    step('p2', 'pj'),
    { id: 'pj', kind: 'join', of: 'p', next: 's4' },
  );
};

describe('diffFlows', () => {
  it('two equal versions change nothing and merge into themselves', () => {
    expect(diffFlows(byAmount(), byAmount())).toEqual([]);
    const merged = mergeFlows(byAmount(), byAmount());
    expect(merged.added).toEqual([]);
    expect(merged.removed).toEqual([]);
    expect(merged.changed).toEqual({});
    expect(merged.branches).toEqual({});
    expect(merged.graph.nodes).toHaveLength(byAmount().nodes.length);
  });

  it('a fork added with the steps in it is one change that lists them', () => {
    const changes = diffFlows(byAmount(), withParallel());
    expect(changes).toHaveLength(1);
    expect(changes[0]).toMatchObject({
      op: 'add',
      what: 'parallel',
      node: 'p',
      branch: 'high',
      after: 'Bước s3',
      steps: ['Bước p1', 'Bước p2'],
    });
    expect(changes[0]?.in?.id).toBe('amount');
  });

  it('removing that fork is one change too, and the merge keeps it where it stood', () => {
    const before = withParallel();
    const after = byAmount();
    const changes = diffFlows(before, after);
    expect(changes).toHaveLength(1);
    expect(changes[0]).toMatchObject({
      op: 'remove',
      what: 'parallel',
      node: 'p',
      steps: ['Bước p1', 'Bước p2'],
    });
    const merged = mergeFlows(before, after);
    expect(merged.removed).toEqual(['p', 'p1', 'p2']);
    const ids = merged.graph.nodes.map((node) => node.id);
    for (const id of ['p', 'pj', 'p1', 'p2']) expect(ids).toContain(id);
    // It draws: every node gets a place and the removed ones sit after s3.
    const placed = new Map(
      layoutFlow(merged.graph).nodes.map((node) => [node.id, node]),
    );
    expect(placed.get('p')!.y).toBeGreaterThan(placed.get('s3')!.y);
    expect(placed.get('p1')).toBeDefined();
    expect(placed.get('s4')!.y).toBeGreaterThan(placed.get('pj')!.y);
  });

  it('a removed step stays after the step that stood before it', () => {
    const after = swap(without(byAmount(), 's4'), step('s3', 'amountJoin'));
    const changes = diffFlows(byAmount(), after);
    expect(changes).toEqual([
      expect.objectContaining({
        op: 'remove',
        what: 'step',
        node: 's4',
        title: 'Bước s4',
        after: 'Bước s3',
        branch: 'high',
      }),
    ]);
    const merged = mergeFlows(byAmount(), after);
    expect(merged.removed).toEqual(['s4']);
    const s3 = merged.graph.nodes.find((node) => node.id === 's3');
    expect(s3).toMatchObject({ next: 's4' });
    expect(merged.graph.nodes.find((node) => node.id === 's4')).toMatchObject({
      next: 'amountJoin',
    });
  });

  it('a step added first in an empty branch and one added in a chain', () => {
    const after = swap(
      byAmount(),
      step('s1', 'sx'),
      step('sx', 'amount'),
    );
    expect(diffFlows(byAmount(), after)).toEqual([
      expect.objectContaining({
        op: 'add',
        what: 'step',
        node: 'sx',
        after: 'Bước s1',
      }),
    ]);
    const low = swap(
      byAmount(),
      { ...amount(byAmount()), branches: amount(byAmount()).branches.map((item) => item.key === 'low' ? { ...item, next: 'sl' } : item) } as ConditionNode,
      step('sl', 'amountJoin'),
    );
    const changes = diffFlows(byAmount(), low);
    expect(changes).toHaveLength(1);
    expect(changes[0]).toMatchObject({ op: 'add', node: 'sl', branch: 'low' });
    expect(changes[0]?.after).toBeUndefined();
  });

  it('changing a bound is one change, adding one is another', () => {
    const moved = swap(byAmount(), {
      ...amount(byAmount()),
      rule: {
        kind: 'ranges',
        field: 'total',
        bounds: [1_000_000, 30_000_000],
        empty: 'low',
      },
    } as ConditionNode);
    expect(diffFlows(byAmount(), moved)).toEqual([
      expect.objectContaining({
        op: 'change',
        what: 'bound',
        node: 'amount',
        from: 20_000_000,
        to: 30_000_000,
      }),
    ]);
    const base = amount(byAmount());
    const more = swap(byAmount(), {
      ...base,
      rule: {
        kind: 'ranges',
        field: 'total',
        bounds: [1_000_000, 20_000_000, 50_000_000],
        empty: 'low',
      },
      branches: [...base.branches, branch('top', 'amountJoin', { label: 'Từ 50 triệu' })],
    } as ConditionNode);
    const changes = diffFlows(byAmount(), more);
    expect(changes.map((item) => [item.op, item.what])).toEqual([
      ['add', 'bound'],
      ['add', 'branch'],
    ]);
    expect(changes[0]).toMatchObject({ to: 50_000_000 });
    expect(changes[1]).toMatchObject({ branch: 'top', title: 'Từ 50 triệu', steps: [] });
    expect(mergeFlows(byAmount(), more).branches).toEqual({ 'amount:top': 'add' });
  });

  it('a removed branch lists its steps; the merge keeps them', () => {
    const base = amount(byAmount());
    const after = swap(
      without(byAmount(), 's3', 's4'),
      {
        ...base,
        rule: { kind: 'ranges', field: 'total', bounds: [1_000_000], empty: 'low' },
        branches: base.branches.filter((item) => item.key !== 'high'),
      } as ConditionNode,
    );
    const changes = diffFlows(byAmount(), after);
    const kinds = changes.map((item) => [item.op, item.what]);
    expect(kinds).toContainEqual(['remove', 'branch']);
    expect(kinds).toContainEqual(['remove', 'bound']);
    const gone = changes.find((item) => item.what === 'branch');
    expect(gone?.steps).toEqual(['Bước s3', 'Bước s4']);
    // The steps of a removed branch are not listed twice.
    expect(changes.filter((item) => item.what === 'step')).toEqual([]);
  });

  it('a changed rejection says from and to, and marks the step', () => {
    const after = swap(
      byAmount(),
      step('s2', 'amountJoin', { returnTo: 'previous' }),
    );
    expect(diffFlows(byAmount(), after)).toEqual([
      expect.objectContaining({
        op: 'change',
        what: 'step',
        node: 's2',
        field: 'reject',
        from: ['submitter', null],
        to: ['previous', null],
        branch: 'mid',
        // "Bước ngay trước": the step before s2 on its way from the start, passing over the fork.
        previous: 'Bước s1',
      }),
    ]);
    expect(mergeFlows(byAmount(), after).changed).toEqual({ s2: ['reject'] });
  });

  it('a rejection sent to a chosen step names that step, old and new', () => {
    const before = swap(
      byAmount(),
      step('s4', 'amountJoin', { returnTo: 'step', returnStep: 's3' }),
    );
    const after = swap(
      byAmount(),
      step('s4', 'amountJoin', { returnTo: 'step', returnStep: 's1' }),
    );
    const [change] = diffFlows(before, after);
    expect(change).toMatchObject({
      field: 'reject',
      fromStep: 'Bước s3',
      toStep: 'Bước s1',
      previous: 'Bước s3',
    });
  });

  it('a step with nothing before it has no previous step', () => {
    const after = swap(byAmount(), step('s1', 'amount', { returnTo: 'previous' }));
    const [change] = diffFlows(byAmount(), after);
    expect(change?.field).toBe('reject');
    expect(change?.previous).toBeUndefined();
  });

  it('a renamed or switched-off branch is a change of the branch', () => {
    const base = amount(byAmount());
    const after = swap(byAmount(), {
      ...base,
      branches: base.branches.map((item) =>
        item.key === 'mid' ? { ...item, active: false } : item,
      ),
    } as ConditionNode);
    expect(diffFlows(byAmount(), after)).toEqual([
      expect.objectContaining({
        op: 'change',
        what: 'branch',
        branch: 'mid',
        field: 'active',
        from: true,
        to: false,
      }),
    ]);
    expect(mergeFlows(byAmount(), after).branches).toEqual({
      'amount:mid': 'change',
    });
  });

  it('changes come in the order the diagram is read', () => {
    const after = swap(
      byAmount(),
      step('s1', 'amount', { title: 'Đổi tên' }),
      step('s4', 'amountJoin', { dueAfterHours: 24 }),
    );
    expect(diffFlows(byAmount(), after).map((item) => item.node)).toEqual([
      's1',
      's4',
    ]);
  });

  it('a graph of no steps against one of many still diffs and lays out', () => {
    const empty = graph();
    const changes = diffFlows(empty, byAmount());
    expect(changes.length).toBeGreaterThan(0);
    const merged = mergeFlows(byAmount(), empty);
    expect(layoutFlow(merged.graph).nodes.length).toBeGreaterThan(2);
  });
});
