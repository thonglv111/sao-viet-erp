// Quét QR trên phiếu công nghệ: màn mở đúng lệnh, đổi lệnh khi quét mã khác, giữ phiên bản trên giấy
// đúng cho lệnh đó.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../tenDonVi", () => ({ useNapTenDonVi: () => {} }));
vi.mock("./DanhSachLenhXuong", async (goc) => {
  const that = await goc<typeof import("./DanhSachLenhXuong")>();
  return {
    ...that,
    DanhSachLenhXuong: (p: { onMo: (id: number) => void }) => (
      <button type="button" onClick={() => p.onMo(5)}>probe-danh-sach</button>
    ),
  };
});
vi.mock("./ChiTietLenhXuong", () => ({
  ChiTietLenhXuong: (p: { lsxId: number; banGiay?: number; onMo: (id: number | null) => void }) => (
    <div data-testid="probe-ct" data-lsx={p.lsxId} data-pv={String(p.banGiay)}>
      <button type="button" onClick={() => p.onMo(null)}>probe-ve</button>
      <button type="button" onClick={() => p.onMo(9)}>probe-sau</button>
      <input aria-label="probe-so-dang-go" />
    </div>
  ),
}));

import { SanXuatXuongPage } from "./SanXuatXuongPage";

const ct = () => screen.getByTestId("probe-ct");

afterEach(() => window.history.replaceState(null, "", "/"));

describe("SanXuatXuongPage · mở lệnh từ mã QR", () => {
  it("mã quét mở thẳng lệnh, ghi phiên bản lên URL; quét mã khác thì đổi lệnh", () => {
    const { rerender } = render(<SanXuatXuongPage openLsxId={2} openPv={1} openSeq={1} />);
    expect(ct().dataset.lsx).toBe("2");
    expect(ct().dataset.pv).toBe("1");
    expect(window.location.search).toContain("lsx=2");
    expect(window.location.search).toContain("pv=1");
    rerender(<SanXuatXuongPage openLsxId={3} openPv={4} openSeq={2} />);
    expect(ct().dataset.lsx).toBe("3");
    expect(ct().dataset.pv).toBe("4");
  });

  it("đổi lệnh bằng nút thì bỏ phiên bản trên giấy, và lượt quét cũ không kéo lại", async () => {
    render(<SanXuatXuongPage openLsxId={2} openPv={1} openSeq={1} />);
    await userEvent.click(screen.getByRole("button", { name: "probe-sau" }));
    expect(ct().dataset.lsx).toBe("9");
    expect(ct().dataset.pv).toBe("undefined");
    expect(window.location.search).not.toContain("pv=");
    await userEvent.click(screen.getByRole("button", { name: "probe-ve" }));
    expect(screen.getByRole("button", { name: "probe-danh-sach" })).toBeInTheDocument();
  });

  it("quét lại đúng lệnh đang mở không nạp trắng, số đang gõ còn nguyên; về danh sách rồi quét lại thì mở lại", async () => {
    const { rerender } = render(<SanXuatXuongPage openLsxId={2} openPv={1} openSeq={1} />);
    await userEvent.type(screen.getByRole("textbox"), "120");
    rerender(<SanXuatXuongPage openLsxId={2} openPv={1} openSeq={2} />);
    expect(screen.getByRole("textbox")).toHaveValue("120");
    await userEvent.click(screen.getByRole("button", { name: "probe-ve" }));
    rerender(<SanXuatXuongPage openLsxId={2} openPv={1} openSeq={3} />);
    expect(ct().dataset.lsx).toBe("2");
  });
});
