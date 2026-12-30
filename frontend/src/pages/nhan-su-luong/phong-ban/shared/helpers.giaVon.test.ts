// Dòng Tính giá trong ma trận quyền: Thao tác không kéo theo ô tiền; ô chi tiết và ô tổng đi cùng nhau.
import { describe, expect, it } from "vitest";
import type { PermissionRow } from "../../../../api/client";
import { applyPermissionDependency as ap } from "./helpers";

const dong = (module_key: string, them: Partial<PermissionRow> = {}) =>
  ({ module_key, can_read: false, can_update: false, can_view_cost: false, can_view_cost_total: false, scope: "own", ...them }) as PermissionRow;

describe("ô giá vốn của Tính giá", () => {
  it("bật Thao tác không bật ô tiền nào", () => {
    const r = ap(dong("tinh_gia_thanh"), "can_update", true);
    expect([r.can_read, r.can_view_cost, r.can_view_cost_total]).toEqual([true, false, false]);
  });
  it("bật chi tiết thì tổng bật theo, tắt tổng thì chi tiết tắt theo", () => {
    const bat = ap(dong("tinh_gia_thanh"), "can_view_cost", true);
    expect([bat.can_read, bat.can_view_cost_total]).toEqual([true, true]);
    expect(ap(bat, "can_view_cost_total", false).can_view_cost).toBe(false);
    expect(ap(bat, "can_view_cost", false).can_view_cost_total).toBe(true);
  });
  it("dòng khác không bị kéo theo", () => {
    expect(ap(dong("dm_giay"), "can_view_cost", true).can_view_cost_total).toBe(false);
  });
});
