// Ca thử chung với máy chủ: backend/tests/duyet/ca_so_do.json (tests/duyet/test_so_do.py chạy cùng tệp).
// Kết quả mong đợi là hợp đồng hai bên, không sửa ở đây.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import {
  afterOf, ancestors, canSave, checkFlow, descendants, implies, isReady, nearestDone, normalizeGraph, routeOf, diffFlows,
  type FieldInfo, type FlowCondition, type FlowGraph, type StepLike,
} from "./index";

/* eslint-disable @typescript-eslint/no-explicit-any */
const CA = JSON.parse(readFileSync(join(__dirname, "../../../../backend/tests/duyet/ca_so_do.json"), "utf-8")) as any;
const TRUONG = CA.fields as FieldInfo;
const trongPhong = (phong: string, goc: string) => phong === goc || phong.startsWith(`${goc}/`);
const chuanHoa = (s: unknown) => normalizeGraph(s, { fields: TRUONG, typeKey: "ca_thu" });
const tang = (a: Iterable<number>) => [...a].sort((x, y) => x - y);

describe("đường đi", () => {
  it.each(CA.route as any[])("$name", (ca) => {
    const kq = routeOf(ca.diagram as FlowGraph, ca.record, trongPhong);
    const mong = ca.expect;
    if ("steps" in mong) expect(kq.steps.map((b) => b.node.id)).toEqual(mong.steps);
    if ("after" in mong) expect(kq.steps.map((b) => b.after)).toEqual(mong.after);
    if ("returnIndex" in mong) expect(kq.steps.map((b) => b.returnIndex ?? null)).toEqual(mong.returnIndex);
    if ("choices" in mong) expect(kq.route.choices).toEqual(mong.choices);
    if ("values" in mong) expect(kq.route.values).toEqual(mong.values);
    if ("routeNodes" in mong) expect(kq.route.nodes).toEqual(mong.routeNodes);
    for (const khoa of ["parallels", "refused", "early"] as const) {
      if (khoa in mong) expect((kq as any)[khoa] ?? null).toEqual(mong[khoa]);
    }
  });
});

describe("soát sơ đồ", () => {
  it.each(CA.check as any[])("$name", (ca) => {
    const loi = checkFlow(ca.diagram as FlowGraph, { fields: TRUONG, facts: ca.facts });
    const ma: string[] = loi.map((x) => x.code);
    const mong = ca.expect;
    if ("codes" in mong) expect(ma).toEqual(mong.codes);
    for (const m of mong.contains ?? []) expect(ma).toContain(m);
    for (const m of mong.excludes ?? []) expect(ma).not.toContain(m);
    for (const [m, so] of Object.entries(mong.count ?? {})) expect(ma.filter((x) => x === m)).toHaveLength(so as number);
    if ("find" in mong) expect(loi.find((x) => x.code === mong.find.code)).toMatchObject(mong.find);
    if ("canSave" in mong) expect(canSave(loi)).toBe(mong.canSave);
  });
});

describe("điều kiện kéo theo", () => {
  it.each(CA.implies as [FlowCondition, FlowCondition, boolean][])("%j kéo theo %j: %s", (a, b, mong) => {
    expect(implies(a, b)).toBe(mong);
  });
});

describe("các bước của lượt", () => {
  it.each(CA.steps as any[])("$name", (ca) => {
    const buoc = ca.steps as StepLike[];
    for (const [i, mong] of ca.after ?? []) expect([...afterOf(buoc[i])]).toEqual(mong);
    for (const [i, mong] of ca.ready ?? []) expect(isReady(buoc, i)).toBe(mong);
    for (const [i, mong] of ca.nearestDone ?? []) expect(nearestDone(buoc, i)).toEqual(mong);
    for (const [i, mong] of ca.ancestors ?? []) expect(tang(ancestors(buoc, i))).toEqual(mong);
    for (const [goc, mong] of ca.descendants ?? []) expect(tang(descendants(buoc, goc))).toEqual(mong);
  });
});

describe("so hai bản", () => {
  it.each(CA.diff as any[])("$name", (ca) => {
    expect(JSON.parse(JSON.stringify(diffFlows(ca.before as FlowGraph, ca.after as FlowGraph)))).toEqual(ca.expect);
  });
});

describe("chuẩn hóa", () => {
  it.each(CA.normalize as any[])("$name", (ca) => {
    if ("errorField" in ca) {
      expect(() => chuanHoa(ca.input)).toThrowError(expect.objectContaining({ field: ca.errorField }) as any);
      return;
    }
    const nut = chuanHoa(ca.input).nodes.find((n) => n.id === ca.node) as any;
    expect(Object.fromEntries(Object.keys(ca.expect).map((k) => [k, nut[k]]))).toEqual(ca.expect);
  });

  it("sơ đồ đã chuẩn hóa đi cùng đường với sơ đồ gốc", () => {
    for (const ca of CA.route as any[]) {
      const a = routeOf(chuanHoa(ca.diagram), ca.record, trongPhong);
      const b = routeOf(ca.diagram as FlowGraph, ca.record, trongPhong);
      expect(a.steps.map((x) => x.node.id), ca.name).toEqual(b.steps.map((x) => x.node.id));
    }
  });
});
