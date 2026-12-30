import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { PermissionsProvider, type PhanHe } from "../auth/permissions";
import { chuCon, datChuBat } from "./chuCon";

function Chu() {
  return <span data-testid="chu">{chuCon()}</span>;
}

const chu = () => screen.getByTestId("chu").textContent;

describe("chữ bát chỉ hiện khi máy chủ nói rõ là bật", () => {
  afterEach(() => datChuBat(false));

  it("danh sách quyền chưa tải về: con", () => {
    render(<PermissionsProvider caps={new Map()}><Chu /></PermissionsProvider>);
    expect(chu()).toBe("con");
  });

  it("máy chủ còn mã cũ, danh sách không nhắc tới cờ: con", () => {
    render(
      <PermissionsProvider caps={new Map()} phanHeTat={new Set<PhanHe>(["kcs"])}>
        <Chu />
      </PermissionsProvider>,
    );
    expect(chu()).toBe("con");
  });

  it("máy chủ nói bật: bát", () => {
    render(<PermissionsProvider caps={new Map()} chuBat><Chu /></PermissionsProvider>);
    expect(chu()).toBe("bát");
  });
});
