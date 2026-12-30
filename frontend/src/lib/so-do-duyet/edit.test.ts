import { describe, expect, it } from 'vitest';
import {
  addBound,
  addBranch,
  canMoveDown,
  canSave,
  checkFlow,
  insertCondition,
  insertParallel,
  insertStep,
  layoutFlow,
  locate,
  moveStep,
  moveStepInto,
  removeBound,
  removeBranch,
  removeNode,
  returnSteps,
  rangesToRules,
  rulesToRanges,
  rulesAsRanges,
  setRejectEverywhere,
  setReject,
  stepCount,
  templateGraph,
  type FlowGraph,
} from './index.ts';
import { FIELDS, byAmount, graph, step } from './builders.ts';

const STRUCTURE = new Set(['cycle', 'unreachable', 'deadEnd', 'badNesting']);
const sound = (diagram: FlowGraph): string[] =>
  checkFlow(diagram, { fields: FIELDS })
    .map((item) => item.code)
    .filter((code) => STRUCTURE.has(code));

const words = { head: 'Trưởng đơn vị', up: 'Cấp trên' };

describe('the editor moves keep the diagram series-parallel', () => {
  it('adds a step on every edge of a diagram, and every result is sound', () => {
    const base = byAmount();
    const places = [
      { from: 'start' },
      { from: 's1' },
      { from: 'amount', branch: 'low' },
      { from: 'amount', branch: 'mid' },
      { from: 's2' },
      { from: 'amountJoin' },
    ];
    for (const place of places) {
      const next = insertStep(base, place);
      expect(next.id).not.toBe('');
      expect(stepCount(next.graph)).toBe(stepCount(base) + 1);
      expect(sound(next.graph)).toEqual([]);
    }
  });

  it('a new step copies how the step above it rejects; the first one goes back to the submitter', () => {
    const base = graph(
      step('a', 'end', { returnTo: 'previous', resubmit: 'resume' }),
    );
    const first = insertStep(base, { from: 'start' });
    const after = insertStep(base, { from: 'a' });
    const get = (g: FlowGraph, id: string) =>
      g.nodes.find((node) => node.id === id) as ReturnType<typeof step>;
    expect(get(first.graph, first.id).returnTo).toBe('submitter');
    expect(get(first.graph, first.id).resubmit).toBe('restart');
    expect(get(after.graph, after.id).returnTo).toBe('previous');
    expect(get(after.graph, after.id).resubmit).toBe('resume');
    const viaStep = graph(
      step('a', 'end', { returnTo: 'step', returnStep: 'zz' }),
    );
    const copy = insertStep(viaStep, { from: 'a' });
    expect(get(copy.graph, copy.id).returnTo).toBe('previous');
  });

  it('a Điều kiện and a Song song come with their join; what followed the edge follows the join', () => {
    const base = graph(step('a', 'end'));
    const withCondition = insertCondition(base, { from: 'start' });
    expect(sound(withCondition.graph)).toEqual([]);
    const condition = withCondition.graph.nodes.find(
      (n) => n.id === withCondition.id,
    );
    expect(condition?.kind === 'condition' && condition.branches).toHaveLength(
      2,
    );
    const join = withCondition.graph.nodes.find((n) => n.kind === 'join');
    expect(join && join.kind === 'join' && join.next).toBe('a');
    const withParallel = insertParallel(withCondition.graph, {
      from: withCondition.id,
      branch: 'b1',
    });
    expect(sound(withParallel.graph)).toEqual([]);
    const ranges = insertCondition(
      base,
      { from: 'a' },
      { field: 'total', bound: 1_000_000 },
    );
    expect(sound(ranges.graph)).toEqual([]);
  });

  it('removes a step, or a fork keeping one branch', () => {
    const base = byAmount();
    expect(sound(removeNode(base, 's1'))).toEqual([]);
    expect(stepCount(removeNode(base, 's1'))).toBe(stepCount(base) - 1);
    const keptLast = removeNode(base, 'amount');
    expect(sound(keptLast)).toEqual([]);
    expect(keptLast.nodes.some((node) => node.id === 'amount')).toBe(false);
    expect(keptLast.nodes.some((node) => node.id === 'amountJoin')).toBe(false);
    const keptLow = removeNode(base, 'amount', 'low');
    expect(sound(keptLow)).toEqual([]);
    expect(stepCount(keptLow)).toBeLessThan(stepCount(base));
    expect(removeNode(base, 'start')).toBe(base);
    expect(removeNode(base, 'end')).toBe(base);
  });

  it('moves a step down and up within its row', () => {
    const base = graph(step('a', 'b'), step('b', 'c'), step('c', 'end'));
    expect(canMoveDown(base, 'a')).toBe(true);
    expect(canMoveDown(base, 'c')).toBe(false);
    const down = moveStep(base, 'a', 'down');
    expect(sound(down)).toEqual([]);
    const order = (g: FlowGraph) => {
      const byId = new Map(g.nodes.map((n) => [n.id, n]));
      const out: string[] = [];
      let cur = byId.get('start') as { next: string };
      while (cur.next !== 'end') {
        out.push(cur.next);
        cur = byId.get(cur.next) as { next: string };
      }
      return out;
    };
    expect(order(down)).toEqual(['b', 'a', 'c']);
    expect(order(moveStep(down, 'c', 'up'))).toEqual(['b', 'c', 'a']);
  });

  it('moves a step into a branch and keeps the diagram series-parallel', () => {
    const fork = insertParallel(graph(), { from: 'start' });
    const first = insertStep(fork.graph, { from: 'start' }, { title: 'Moved' });
    const parallel = first.graph.nodes.find((n) => n.id === fork.id);
    const key = parallel?.kind === 'parallel' ? parallel.branches[0]!.key : '';
    const moved = moveStepInto(first.graph, first.id, { from: fork.id, branch: key });
    expect(moved.id).not.toBe('');
    expect(sound(moved.graph)).toEqual([]);
    expect(stepCount(moved.graph)).toBe(stepCount(first.graph));
    const into = moved.graph.nodes.find((n) => n.id === moved.id);
    expect(into?.kind === 'step' && into.title).toBe('Moved');
    // A branch that is not there leaves the diagram as it was.
    expect(moveStepInto(first.graph, first.id, { from: fork.id, branch: 'nope' }).id).toBe('');
  });

  it('adds and removes branches of a Song song and of rules', () => {
    const parallel = insertParallel(graph(), { from: 'start' });
    const three = addBranch(parallel.graph, parallel.id);
    expect(sound(three)).toEqual([]);
    const node = three.nodes.find((n) => n.id === parallel.id);
    expect(node?.kind === 'parallel' && node.branches).toHaveLength(3);
    const key = node?.kind === 'parallel' ? node.branches[2]!.key : '';
    const back = removeBranch(three, parallel.id, key);
    const rest = back.nodes.find((n) => n.id === parallel.id);
    expect(rest?.kind === 'parallel' && rest.branches).toHaveLength(2);
    expect(sound(back)).toEqual([]);
    // Two branches stay.
    expect(removeBranch(back, parallel.id, 'b1')).toBe(back);

    const rules = insertCondition(graph(), { from: 'start' });
    const more = addBranch(rules.graph, rules.id);
    const cond = more.nodes.find((n) => n.id === rules.id);
    expect(cond?.kind === 'condition' && cond.branches.map((b) => b.key)).toEqual(
      ['b1', 'b3', 'b2'],
    );
    // "Còn lại" cannot be taken out.
    expect(removeBranch(more, rules.id, 'b2')).toBe(more);
  });

  it('a new bound copies the steps of the branch it splits; removing it takes the range above', () => {
    const base = byAmount();
    const split = addBound(base, 'amount', 50_000_000);
    expect(sound(split)).toEqual([]);
    const cond = split.nodes.find((n) => n.id === 'amount');
    expect(cond?.kind === 'condition' && cond.branches).toHaveLength(4);
    expect(
      cond?.kind === 'condition' &&
        cond.rule.kind === 'ranges' &&
        cond.rule.bounds,
    ).toEqual([1_000_000, 20_000_000, 50_000_000]);
    // The top range had two steps; its twin has the same two steps with new ids.
    expect(stepCount(split)).toBeGreaterThan(stepCount(base));
    const ids = split.nodes.map((n) => n.id);
    expect(new Set(ids).size).toBe(ids.length);
    const back = removeBound(split, 'amount', 2);
    expect(stepCount(back)).toBe(stepCount(base));
    expect(sound(back)).toEqual([]);
  });

  it('ranges and rules go both ways while the rules are ranges', () => {
    const base = byAmount();
    const rules = rangesToRules(base, 'amount');
    const cond = rules.nodes.find((n) => n.id === 'amount');
    expect(cond?.kind === 'condition' && cond.rule.kind).toBe('rules');
    expect(
      cond?.kind === 'condition' && cond.branches.at(-1)?.when,
    ).toBeUndefined();
    expect(sound(rules)).toEqual([]);
    expect(cond?.kind === 'condition' && rulesAsRanges(cond)).toMatchObject({
      field: 'total',
      bounds: [1_000_000, 20_000_000],
    });
    const again = rulesToRanges(rules, 'amount');
    const ranges = again.nodes.find((n) => n.id === 'amount');
    expect(ranges?.kind === 'condition' && ranges.rule.kind).toBe('ranges');
  });

  it('knows the steps every path goes through, for "Một bước ở trên…"', () => {
    const base = byAmount();
    expect(returnSteps(base, 's1')).toEqual([]);
    expect(returnSteps(base, 's2')).toEqual(['s1']);
    // The last step of a branch may go back to the step before it in the same branch, never to a neighbouring branch.
    const last = base.nodes
      .filter((n) => n.kind === 'step')
      .map((n) => n.id)
      .filter((id) => returnSteps(base, id).length === 2);
    for (const id of last) expect(returnSteps(base, id)[0]).toBe('s1');
    const loc = locate(base);
    expect(loc.above.get('s2')).toBe('s1');
  });

  it('sets how one step, or every step, rejects', () => {
    const base = byAmount();
    const target = base.nodes.find((n) => n.kind === 'step' && returnSteps(base, n.id).length === 2)!;
    const one = setReject(base, target.id, {
      returnTo: 'step',
      returnStep: 's1',
      resubmit: 'resume',
    });
    expect(one.nodes.find((n) => n.id === target.id)).toMatchObject({
      returnTo: 'step',
      returnStep: 's1',
      resubmit: 'resume',
    });
    expect(canSave(checkFlow(one, { fields: FIELDS }))).toBe(true);
    const all = setRejectEverywhere(one, {
      returnTo: 'previous',
      resubmit: 'restart',
    });
    expect(all.nodes.find((n) => n.id === 's1')).toMatchObject({
      returnTo: 'submitter',
    });
    const later = all.nodes.find((n) => n.id === target.id);
    expect(later).toMatchObject({ returnTo: 'previous' });
    expect(later && 'returnStep' in later).toBe(false);
  });

  it('the three templates are diagrams the checker finds sound', () => {
    for (const id of ['one', 'two', 'ranges'] as const) {
      const g = templateGraph(id, words, { field: 'total', bound: 20_000_000 });
      expect(sound(g)).toEqual([]);
      const errors = checkFlow(g, { fields: FIELDS }).filter(
        (item) => item.level === 'error' && item.code !== 'noApprover',
      );
      expect(errors).toEqual([]);
    }
  });

  it('40 steps: an edit, a layout and a check stay far under the budget', () => {
    let g = graph(step('s0', 'end'));
    for (let i = 1; i < 40; i += 1) {
      const last = g.nodes.find((n) => n.kind === 'step' && n.next === 'end')!;
      g = insertStep(g, { from: last.id }).graph;
    }
    expect(stepCount(g)).toBe(40);
    const started = performance.now();
    for (let i = 0; i < 20; i += 1) {
      const out = insertStep(g, { from: 'start' });
      layoutFlow(out.graph, { nodeWidth: 264, stepHeight: 76, forkHeight: 54 });
      checkFlow(out.graph, { fields: FIELDS });
    }
    expect((performance.now() - started) / 20).toBeLessThan(25);
  });
});
