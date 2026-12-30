/** Ai thấy tab Tạm ứng: người duyệt, và người lập phiếu chi (24/12/2026). Trước đó kế toán có ô Phiếu chi →
 *  Tạo mà không thấy phiếu đã duyệt để chi. */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { buildCapabilities, PermissionsProvider } from "../../../auth/permissions";

vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("./tabs/TamUngTab", () => ({
  TamUngTab: (p: { canCreateAdvance: boolean; canApproveAdvance: boolean }) => (
    <div data-testid="tab-tam-ung">{`lập ${p.canCreateAdvance} duyệt ${p.canApproveAdvance}`}</div>
  ),
}));
vi.mock("./tabs/PhieuLuongTab", () => ({ PhieuLuongTab: () => null }));
vi.mock("./tabs/BangLuongTab", () => ({ BangLuongTab: () => null }));

import { LuongPage } from "./LuongPage";

afterEach(cleanup);

function dung(luong: object, phieuChi?: object) {
  const rows = [{ module_key: "luong", can_read: true, ...luong }];
  if (phieuChi) rows.push({ module_key: "phieu_chi", can_read: true, ...phieuChi } as never);
  render(
    <PermissionsProvider caps={buildCapabilities(rows as never)}>
      <LuongPage />
    </PermissionsProvider>,
  );
  return screen.queryByRole("button", { name: "Tạm ứng" });
}

describe("Lương — ai thấy tab Tạm ứng", () => {
  it("kế toán lập phiếu chi thấy tab, không có quyền duyệt hay lập thay", () => {
    const nut = dung({ can_create: true, scope: "all" }, { can_create: true, scope: "all" });
    expect(nut).not.toBeNull();
    fireEvent.click(nut!);
    expect(screen.getByTestId("tab-tam-ung").textContent).toBe("lập false duyệt false");
  });

  it("người duyệt vẫn lập thay và duyệt như trước", () => {
    const nut = dung({ can_create: true, can_approve: true, scope: "all" });
    fireEvent.click(nut!);
    expect(screen.getByTestId("tab-tam-ung").textContent).toBe("lập true duyệt true");
  });

  it("chỉ xem được phiếu chi thì không thấy tab", () => {
    expect(dung({ can_create: true, scope: "all" }, { scope: "all" })).toBeNull();
  });

  it("phạm vi Lương của tôi thì không thấy tab dù lập được phiếu chi", () => {
    expect(dung({ can_create: true, scope: "own" }, { can_create: true, scope: "all" })).toBeNull();
  });
});
