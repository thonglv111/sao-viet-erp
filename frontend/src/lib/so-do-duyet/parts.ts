import {
  CONDITION_OPS,
  FlowDefinitionError,
  GRAPH_LIMITS,
  SOURCE_KINDS,
  type ApproverSource,
  type FieldInfo,
  type FlowCondition,
} from './types.ts';

/**
 * The checks of the pieces both flow shapes share: a condition and an approver source. They read what a condition
 * may name from `fields` (the type's fields) and never from a document type, so the browser can run them too.
 */
export const isRecord = (value: unknown): value is Record<string, unknown> =>
  !!value && typeof value === 'object' && !Array.isArray(value);

export const fail = (field: string, message: string): never => {
  throw new FlowDefinitionError(message, field);
};

export const text = (value: unknown, field: string, max: number): string => {
  if (typeof value !== 'string' || !value.trim() || value.length > max)
    fail(field, `A text of 1 to ${max} characters.`);
  return (value as string).trim();
};

export const optionalText = (
  value: unknown,
  field: string,
  max: number,
): string | undefined =>
  value === undefined || value === null || value === ''
    ? undefined
    : text(value, field, max);

export const integer = (
  value: unknown,
  field: string,
  min: number,
  max: number,
): number => {
  if (
    typeof value !== 'number' ||
    !Number.isInteger(value) ||
    value < min ||
    value > max
  )
    fail(field, `A whole number from ${min} to ${max}.`);
  return value as number;
};

export const oneOf = <T extends string>(
  value: unknown,
  field: string,
  allowed: readonly T[],
  fallback: T,
): T => {
  if (value === undefined || value === null) return fallback;
  if (typeof value !== 'string' || !allowed.includes(value as T))
    fail(field, `One of ${allowed.join(', ')}.`);
  return value as T;
};

export const flag = (
  value: unknown,
  field: string,
  fallback: boolean,
): boolean => {
  if (value === undefined || value === null) return fallback;
  if (typeof value !== 'boolean') fail(field, 'true or false.');
  return value as boolean;
};

const ID = /^[A-Za-z0-9][A-Za-z0-9._@-]{0,63}$/u;
export const id = (value: unknown, field: string): string => {
  if (typeof value !== 'string' || !ID.test(value)) fail(field, 'An id.');
  return value as string;
};

export const hours = (value: unknown, field: string): number | null =>
  value === undefined || value === null
    ? null
    : integer(value, field, 1, GRAPH_LIMITS.hours);

const ORDERED = new Set(['integer', 'decimal', 'date', 'datetime']);
export const isOrdered = (kind: string): boolean => ORDERED.has(kind);

/** The conditions of a level, a flow or a branch, checked against the fields of `typeKey`. */
export function normalizeConditions(
  value: unknown,
  fields: FieldInfo,
  typeKey: string,
  path: string,
): FlowCondition[] {
  if (value === undefined || value === null) return [];
  if (!Array.isArray(value) || value.length > GRAPH_LIMITS.conditions)
    fail(path, `At most ${GRAPH_LIMITS.conditions} conditions.`);
  return (value as unknown[]).map((raw, index) => {
    const at = `${path}.${index}`;
    if (!isRecord(raw)) fail(at, 'A condition.');
    const item = raw as Record<string, unknown>;
    const field = text(item.field, `${at}.field`, 64);
    const target = fields[field];
    if (!target) fail(`${at}.field`, `${typeKey} has no field ${field}.`);
    const known = target as { kind: string; ref?: 'user' | 'unit' };
    const op = oneOf(item.op, `${at}.op`, CONDITION_OPS, 'eq');
    if (['gt', 'gte', 'lt', 'lte'].includes(op) && !isOrdered(known.kind))
      fail(`${at}.op`, `${field} is not a number or a date.`);
    if (op === 'within' && known.ref !== 'unit')
      fail(`${at}.op`, `${field} does not hold a unit.`);
    if (op === 'empty' || op === 'notEmpty') return { field, op };
    const scalar = (candidate: unknown, where: string): string | number => {
      if (known.kind === 'integer' || known.kind === 'decimal') {
        const number =
          typeof candidate === 'string' ? Number(candidate) : candidate;
        if (typeof number !== 'number' || !Number.isFinite(number))
          fail(where, 'A number.');
        return number as number;
      }
      if (known.kind === 'boolean') {
        if (typeof candidate === 'boolean') return String(candidate);
        if (candidate === 'true' || candidate === 'false') return candidate;
        fail(where, 'true or false.');
      }
      if (
        (typeof candidate !== 'string' && typeof candidate !== 'number') ||
        String(candidate).length > 200
      )
        fail(where, 'A value of at most 200 characters.');
      return String(candidate);
    };
    if (op === 'in') {
      if (
        !Array.isArray(item.value) ||
        !item.value.length ||
        item.value.length > 50
      )
        fail(`${at}.value`, 'A list of 1 to 50 values.');
      return {
        field,
        op,
        value: (item.value as unknown[]).map((entry, i) =>
          scalar(entry, `${at}.value.${i}`),
        ),
      };
    }
    return { field, op, value: scalar(item.value, `${at}.value`) };
  });
}

export function normalizeSource(
  raw: unknown,
  fields: FieldInfo,
  path: string,
): ApproverSource {
  if (!isRecord(raw)) fail(path, 'An approver source.');
  const item = raw as Record<string, unknown>;
  const kind = oneOf(item.kind, `${path}.kind`, SOURCE_KINDS, 'user');
  const alsoRole = optionalText(item.alsoRole, `${path}.alsoRole`, 64);
  const allowSelf = flag(item.allowSelf, `${path}.allowSelf`, false);
  const extra = {
    ...(alsoRole ? { alsoRole } : {}),
    ...(allowSelf ? { allowSelf } : {}),
  };
  switch (kind) {
    case 'user': {
      if (
        !Array.isArray(item.userIds) ||
        !item.userIds.length ||
        item.userIds.length > GRAPH_LIMITS.users
      )
        fail(`${path}.userIds`, `1 to ${GRAPH_LIMITS.users} people.`);
      const userIds = [
        ...new Set(
          (item.userIds as unknown[]).map((user, i) =>
            id(user, `${path}.userIds.${i}`),
          ),
        ),
      ];
      return { kind, userIds, ...extra };
    }
    case 'role': {
      const scope = oneOf(item.scope, `${path}.scope`, ['all', 'unit', 'ownUnit'] as const, 'all');
      return {
        kind,
        role: text(item.role, `${path}.role`, 64),
        ...(scope !== 'all' ? { scope } : {}),
        ...extra,
      };
    }
    case 'field': {
      const field = text(item.field, `${path}.field`, 64);
      if (fields[field]?.ref !== 'user')
        fail(`${path}.field`, `${field} does not hold a person.`);
      return { kind, field, ...extra };
    }
    case 'head':
      return {
        kind,
        level: integer(item.level ?? 1, `${path}.level`, 1, 20),
        ...extra,
      };
    case 'headChain':
      return {
        kind,
        ...(item.levels === undefined || item.levels === null
          ? {}
          : { levels: integer(item.levels, `${path}.levels`, 1, 20) }),
        ...(item.stopAt === undefined || item.stopAt === null
          ? {}
          : { stopAt: id(item.stopAt, `${path}.stopAt`) }),
        ...extra,
      };
    case 'unitHead':
      return { kind, unitId: id(item.unitId, `${path}.unitId`), ...extra };
  }
}

/** A stored value as text: scalars as themselves, anything else as JSON (never "[object Object]"). */
const asText = (value: unknown): string =>
  value === null || value === undefined
    ? ''
    : typeof value === 'string'
      ? value
      : typeof value === 'number' ||
          typeof value === 'boolean' ||
          typeof value === 'bigint'
        ? String(value)
        : JSON.stringify(value);

export const comparable = (value: unknown): number | string | undefined => {
  if (value === null || value === undefined || value === '') return undefined;
  if (typeof value === 'number') return value;
  if (value instanceof Date) return value.getTime();
  const as = asText(value);
  const number = Number(as);
  if (as.trim() !== '' && Number.isFinite(number)) return number;
  const time = Date.parse(as);
  return Number.isNaN(time) ? as : time;
};

const same = (actual: unknown, expected: unknown): boolean => {
  const a = comparable(actual);
  const b = comparable(expected);
  if (typeof a === 'number' && typeof b === 'number') return a === b;
  return asText(actual) === asText(expected);
};

/** Whether `unitId` is the unit `rootId` or below it: the organisation answers, so this package knows no tree. */
export type WithinUnit = (unitId: string, rootId: string) => boolean;

/** Whether every condition holds on the document as submitted. Pure: `within` answers the unit conditions. */
export function conditionsHold(
  conditions: readonly FlowCondition[],
  record: Readonly<Record<string, unknown>>,
  within: WithinUnit,
): boolean {
  return conditions.every((condition) => {
    const actual = record[condition.field];
    switch (condition.op) {
      case 'empty':
        return actual === null || actual === undefined || actual === '';
      case 'notEmpty':
        return !(actual === null || actual === undefined || actual === '');
      case 'eq':
        return same(actual, condition.value);
      case 'ne':
        return !same(actual, condition.value);
      case 'in':
        return (
          Array.isArray(condition.value) &&
          condition.value.some((value) => same(actual, value))
        );
      case 'within':
        return (
          typeof actual === 'string' &&
          typeof condition.value === 'string' &&
          within(actual, condition.value)
        );
      default: {
        const a = comparable(actual);
        const b = comparable(condition.value);
        if (a === undefined || b === undefined || typeof a !== typeof b)
          return false;
        if (condition.op === 'gt') return a > b;
        if (condition.op === 'gte') return a >= b;
        if (condition.op === 'lt') return a < b;
        return a <= b;
      }
    }
  });
}
