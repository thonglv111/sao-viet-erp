import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { TheXuatHang } from "./DonThuongMai";

let doc = true;
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t", user: { id: 1 } }) }));
vi.mock("../../auth/permissions", () => ({
  useCan: () => () => doc, useTat: () => (m: string) => m === "giao_hang" || m === "giao_hang_hp",
}));

afterEach(cleanup);

const luot = { id: 1, ma: "TM009-X1", kho_id: 1, kho_ten: "Kho", trang_thai: "da_xuat", stock_request_id: 2,
  stock_request_ma: "DNX1", nguoi_lap: null, created_at: "2026-12-26T10:00:00", xuat_luc: null, ghi_chu: null,
  phieu_giao_hang_id: 42, phieu_giao_hang_ma: "PGH0003",
  dong: [{ order_line_id: 1, ten: "Giấy", don_vi_tinh: "tờ", qty: 1, qty_thuc: 1, gia_von: null }] };
const xh = { st: { luot: [luot], con_lai: {}, kho: [] }, err: null, conTong: 0, xong: true, taiLai: () => {}, setSt: () => {} };
const order = { id: 9, status: "ordered", source_type: "thuong_mai", lines: [] };

function ve(di = vi.fn()) {
  render(<TheXuatHang order={order as never} canUpdate xh={xh as never} navigate={di} />);
  return di;
}

it("lần xuất sinh từ phiếu giao ghi số phiếu, bấm mở đúng phiếu", () => {
  doc = true;
  const di = ve();
  fireEvent.click(screen.getByRole("button", { name: "PGH0003" }));
  expect(di).toHaveBeenCalledWith("phieu-giao-hang", { openPhieuGiaoId: 42 });
});

it("không có quyền Xem phiếu giao hàng thì chỉ thấy chữ", () => {
  doc = false;
  ve();
  expect(screen.getByText("PGH0003")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "PGH0003" })).toBeNull();
});
