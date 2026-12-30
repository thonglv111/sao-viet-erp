import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ModuleDef, PermissionRow } from "../api/client";
import { PermissionMatrix, trangThaiGhi } from "./PermissionMatrix";

const dong = (co: Partial<PermissionRow>): PermissionRow =>
  ({ module_key: "khach_hang", can_read: true, can_create: false, can_update: false, can_delete: false,
    scope: "own", ...co }) as PermissionRow;
const COT = ["can_create", "can_update", "can_delete"] as const;
const taoSua = dong({ can_create: true, can_update: true });

function dung(row: PermissionRow, viec_ghi: string[]) {
  const onToggle = vi.fn();
  const modules: ModuleDef[] = [{ key: "khach_hang", label: "Khách hàng", viec_ghi }];
  render(<PermissionMatrix modules={modules} matrix={[row]} onToggle={onToggle} onScope={() => undefined} />);
  return { onToggle, o: screen.getByRole("checkbox", { name: /Chỉnh sửa.*Khách hàng/ }) as HTMLInputElement };
}

describe("Công tắc Thao tác chỉ xét cột máy chủ gác", () => {
  it("ba trạng thái", () => {
    expect(trangThaiGhi(taoSua, [...COT], ["create", "update"])).toBe("bat");
    expect(trangThaiGhi(taoSua, [...COT], ["create", "update", "delete"])).toBe("mot_phan");
    expect(trangThaiGhi(dong({}), [...COT], ["create", "update", "delete"])).toBe("tat");
    // Cột không ai gác bật một mình thì không tính là có quyền.
    expect(trangThaiGhi(dong({ can_delete: true }), [...COT], ["create", "update"])).toBe("tat");
    // Máy chủ không gác cột nào thì xét cả ba.
    expect(trangThaiGhi(taoSua, [...COT], [])).toBe("mot_phan");
  });

  it("thiếu cột không ai gác thì vẫn là bật, bấm thì tắt hết", () => {
    const { o, onToggle } = dung(taoSua, ["create", "update"]);
    expect(o.checked).toBe(true);
    fireEvent.click(o);
    expect(onToggle.mock.calls.map((c) => [c[1], c[2]])).toEqual(COT.map((k) => [k, false]));
  });

  it("một phần: nói rõ có gì thiếu gì, bấm thì bật đủ", () => {
    const { o, onToggle } = dung(taoSua, ["create", "update", "delete"]);
    expect(o.checked).toBe(false);
    expect(o.getAttribute("aria-checked")).toBe("mixed");
    expect(o.title).toContain("Đang có: Thêm, Sửa. Thiếu: Xóa.");
    fireEvent.click(o);
    expect(onToggle.mock.calls.map((c) => [c[1], c[2]])).toEqual(COT.map((k) => [k, true]));
  });

  it("mở vai mà không chạm thì không đổi quyền", () => {
    for (const row of [taoSua, dong({}), dong({ can_create: true, can_update: true, can_delete: true })]) {
      const { onToggle } = dung(row, ["create", "update", "delete"]);
      expect(onToggle).not.toHaveBeenCalled();
      document.body.innerHTML = "";
    }
  });
});

describe("Dòng Sản xuất tại xưởng", () => {
  it("chú giải không nhắc tạm dừng: màn không có nút đó", () => {
    const row = dong({ module_key: "san_xuat_xuong", scope: "all" });
    const modules: ModuleDef[] = [{ key: "san_xuat_xuong", label: "Sản xuất tại xưởng", viec_ghi: ["update"] }];
    const { container } = render(
      <PermissionMatrix modules={modules} matrix={[row]} onToggle={() => undefined} onScope={() => undefined} />);
    expect(container.innerHTML).toContain("Điều hành");
    expect(container.innerHTML.toLowerCase()).not.toContain("tạm dừng");
  });

  it("chú giải ô Ghi sản lượng chỉ tả việc màn làm được", () => {
    const row = dong({ module_key: "san_xuat_xuong", scope: "all" });
    const modules: ModuleDef[] = [{ key: "san_xuat_xuong", label: "Sản xuất tại xưởng", viec_ghi: ["update"] }];
    const { container } = render(
      <PermissionMatrix modules={modules} matrix={[row]} onToggle={() => undefined} onScope={() => undefined} />);
    fireEvent.click(screen.getByRole("button", { name: /chi tiết/ }));
    const chu = container.innerHTML + [...container.querySelectorAll("[title]")].map((e) => e.getAttribute("title")).join(" ");
    expect(chu).toContain("sửa lần đã ghi");
    expect(chu).not.toContain("lô đầu vào");
  });
});
