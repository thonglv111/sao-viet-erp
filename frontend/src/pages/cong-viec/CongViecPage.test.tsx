import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { hopThuApi } from "../../api/hopThu";
import { viecBangApi } from "../../api/phanViec";
import { CongViecPage } from "./CongViecPage";

// Hai khối được thay bằng bản rút gọn: ca này chỉ soi trang ghép chúng lại.
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t", user: { id: 1 } }) }));
vi.mock("./BangPhong", () => ({
  BangPhong: ({ onViec }: { onViec: (id: number) => void }) => (
    <section data-testid="bang-vai"><button type="button" onClick={() => onViec(2)}>Dòng việc</button></section>
  ),
}));
vi.mock("../../components/phan-viec/NganViecGiao", () => ({
  NganViecGiao: ({ onDong }: { onDong: () => void }) => <button type="button" onClick={onDong}>Đóng ngăn</button>,
}));

// Cờ ẩn phân việc: ca đầu soi màn khi phân việc còn hiện, các ca sau soi màn chỉ còn Duyệt.
const co = vi.hoisted(() => ({ an: false }));
vi.mock("../../components/phan-viec/anPhanViec", () => ({ get AN_KHAI_PHAN_VIEC() { return co.an; } }));

afterEach(() => { cleanup(); vi.restoreAllMocks(); co.an = false; window.history.replaceState(null, "", "/"); });

it("vai và việc trùng số: mở rồi đóng ngăn vẫn chỉ có một bảng", async () => {
  vi.spyOn(viecBangApi, "tabs").mockResolvedValue(
    { mine: 0, units: [{ id: 2, title: "Kho", role: "dispatch", open: 1, queued: 1 }] });
  vi.spyOn(hopThuApi, "bang").mockResolvedValue(
    { items: [], total: 0, counts: { waiting: 0, sent: 0 }, types: [] } as never);
  render(<CongViecPage onMo={vi.fn()} />);

  fireEvent.click(await screen.findByRole("tab", { name: /Việc Kho/ }));
  for (let lan = 0; lan < 2; lan++) {
    fireEvent.click(screen.getAllByRole("button", { name: "Dòng việc" })[0]!);
    fireEvent.click(screen.getByRole("button", { name: "Đóng ngăn" }));
  }
  expect(screen.getAllByTestId("bang-vai")).toHaveLength(1);
  fireEvent.click(screen.getByRole("tab", { name: "Việc của tôi" }));
  expect(screen.queryByTestId("bang-vai")).toBeNull();
});

it.each(["mine", "unit-3"])("ẩn phân việc: địa chỉ cũ tab=%s ra phần Duyệt, không có dải tab", async (tab) => {
  co.an = true;
  window.history.replaceState(null, "", `/?man=cong-viec&tab=${tab}&view=done`);
  const tabs = vi.spyOn(viecBangApi, "tabs");
  vi.spyOn(hopThuApi, "bang").mockResolvedValue(
    { items: [], total: 0, counts: { waiting: 0, sent: 0 }, types: [] } as never);
  render(<CongViecPage onMo={vi.fn()} />);

  expect(await screen.findByText("Không có đơn nào chờ bạn duyệt.")).toBeTruthy();
  expect(screen.queryByRole("tab", { name: /^Việc/ })).toBeNull();
  expect(screen.queryByRole("tablist", { name: "Công việc" })).toBeNull();
  expect(window.location.search).toBe("?man=cong-viec");
  expect(tabs).not.toHaveBeenCalled();
});

