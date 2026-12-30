/**
 * The steps of a run as a small graph (docs/design/luong-duyet-dag.md, 6.2 to 6.4). A step knows the steps right
 * before it (`after`, by index); a run of the old shape has none stored and reads as a line, `after = [index - 1]`,
 * so one engine runs both. A step the plan skipped (nobody to ask) lets its successors through once its own
 * predecessors are done.
 */
export interface StepLike {
  readonly index: number;
  readonly status: string;
  readonly after?: readonly number[];
}

export const afterOf = (step: StepLike): readonly number[] =>
  step.after ?? (step.index === 0 ? [] : [step.index - 1]);

const DONE = new Set(['passed', 'carried']);

/** Whether the step before every way into `index` has been passed through: passed, carried, or skipped and open. */
export function isReady(steps: readonly StepLike[], index: number): boolean {
  const memo = new Map<number, boolean>();
  const settled = (at: number): boolean => {
    const known = memo.get(at);
    if (known !== undefined) return known;
    const step = steps[at];
    let result = false;
    if (!step) result = true;
    else if (DONE.has(step.status)) result = true;
    else if (step.status === 'skipped')
      result = afterOf(step).every((before) => settled(before));
    memo.set(at, result);
    return result;
  };
  return afterOf(steps[index]).every((before) => settled(before));
}

/** The passed or carried steps right before `index`, looking through skipped ones. */
export function nearestDone(
  steps: readonly StepLike[],
  index: number,
): number[] {
  const found = new Set<number>();
  const seen = new Set<number>();
  const visit = (at: number) => {
    if (seen.has(at)) return;
    seen.add(at);
    const step = steps[at];
    if (!step) return;
    if (DONE.has(step.status)) found.add(at);
    else if (step.status === 'skipped')
      for (const before of afterOf(step)) visit(before);
  };
  for (const before of afterOf(steps[index])) visit(before);
  return [...found].sort((a, b) => a - b);
}

/** Every step before `index` on any way into it, skipped ones included. */
export function ancestors(
  steps: readonly StepLike[],
  index: number,
): Set<number> {
  const result = new Set<number>();
  const visit = (at: number) => {
    for (const before of afterOf(steps[at])) {
      if (result.has(before)) continue;
      result.add(before);
      visit(before);
    }
  };
  visit(index);
  return result;
}

/** The steps that come after any of `roots`, the roots included. */
export function descendants(
  steps: readonly StepLike[],
  roots: readonly number[],
): Set<number> {
  const result = new Set<number>(roots);
  // `after` always points backwards, so one pass in index order reaches them all.
  for (const step of steps)
    if (afterOf(step).some((before) => result.has(before)))
      result.add(step.index);
  return result;
}
