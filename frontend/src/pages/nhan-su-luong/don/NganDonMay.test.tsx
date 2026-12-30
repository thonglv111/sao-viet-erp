import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { DeviceRow } from "../../../api/client";
import { NganDonMay } from "./NganDonMay";

vi.mock("../../../components/duyet/NutDuyetChungTu", () => ({
  useDuyetChungTu: () => ({
    tab: { duong: { rounds: [], work: [], pending: [], next: [] } }, duong: null, chip: null, coNut: false,
    rutDuoc: false, choQuyet: false,
  }),
  useManHep: () => false,
  NutDuyetChungTu: () => null,
}));

const may = (trang_thai: string) => ({
  id: 1, employee_id: 7, ten_nhan_vien: "Đặng Quốc Bảo", ten_may: "Chrome", loai: "web", phong_ban: null,
  requested_at: "2026-12-24T01:00:00Z", trang_thai, decided_at: null,
}) as unknown as DeviceRow;

afterEach(cleanup);

describe("ngăn máy chấm công", () => {
  it.each(["dang_dung", "thu_hoi"])("máy %s không có lượt duyệt là máy được nhận thẳng", (tt) => {
    render(<NganDonMay token="t" don={may(tt)} onDong={vi.fn()} onThayDoi={vi.fn()} />);
    fireEvent.click(screen.getByRole("tab", { name: /Quy trình/ }));
    expect(document.body.textContent).toContain("Máy này được nhận thẳng nên không qua duyệt.");
    expect(document.body.textContent).not.toContain("chưa gửi duyệt lần nào");
  });
});
