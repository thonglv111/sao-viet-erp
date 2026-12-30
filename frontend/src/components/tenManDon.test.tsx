/** Thanh đầu điện thoại (bảng `bangMuc`) và thanh bên phải gọi màn đơn bằng cùng một tên. */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, test } from "vitest";
import { PermissionsProvider, buildCapabilities, type PhanHe } from "../auth/permissions";
import { bangMuc } from "./MobileTabBar";
import { Sidebar } from "./Sidebar";

afterEach(cleanup);

const DOC = new Set(["don_hang_ban"]);

describe.each([
  { tat: [] as PhanHe[], ten: "Đơn hàng sản xuất" },
  { tat: ["thuong_mai"] as PhanHe[], ten: "Đơn hàng bán" },
])("phân hệ tắt: $tat", ({ tat, ten }) => {
  test(`điện thoại và máy tính cùng gọi "${ten}"`, () => {
    render(
      <PermissionsProvider caps={buildCapabilities([])} phanHeTat={new Set<PhanHe>(tat)}>
        <Sidebar activeId="don-hang-ban" onSelect={() => undefined} readable={DOC} />
      </PermissionsProvider>,
    );
    expect(screen.getByText(ten)).toBeTruthy();
    expect(bangMuc({}, {}, DOC, new Set(), !tat.includes("thuong_mai")).get("don-hang-ban")?.label).toBe(ten);
  });
});
