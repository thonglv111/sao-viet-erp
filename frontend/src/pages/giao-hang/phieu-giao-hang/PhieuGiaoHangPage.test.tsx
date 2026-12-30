/** Danh sách phiếu giao hàng: tab có số, "+2 đơn", cờ giao thiếu, cột tiền theo quyền, thẻ điện thoại. */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { dsMau } from "./mauPhieuGiao";

const goi = vi.hoisted(() => ({ danhSach: vi.fn(), boLoc: vi.fn(), excel: vi.fn(), khoXuat: vi.fn() }));
const quyen = vi.hoisted(() => ({ tien: true, lap: true }));

vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test", user: { id: 2 } }) }));
vi.mock("../../../auth/permissions", async (goc) => ({
  ...(await goc<typeof import("../../../auth/permissions")>()),
  useCan: () => (_m: string, viec: string) => (viec !== "view_cost" || quyen.tien) && (viec !== "create" || quyen.lap),
}));
vi.mock("../../../api/phieuGiaoHang", () => ({ phieuGiaoHangApi: goi }));

const viec = vi.hoisted(() => ({ gia: null as unknown }));
vi.mock("../../../components/phan-viec/DaiViec", () => ({
  useViecTrenPhieu: () => viec.gia ?? { viecId: null, du: null, loi: false, bo: () => {} },
  DaiViec: () => null,
  NutTraViec: () => null,
}));
vi.mock("./NganLapPhieu", () => ({
  NganLapPhieu: ({ id, donId }: { id: number | null; donId?: number }) => (
    <div role="dialog" aria-label="Phiếu giao mới">{`lập id=${id} đơn=${donId}`}</div>
  ),
}));

import { PhieuGiaoHangPage } from "./PhieuGiaoHangPage";

const giaDienThoai = (dung: boolean) => vi.stubGlobal("matchMedia", (q: string) => ({
  matches: dung, media: q, addEventListener: () => {}, removeEventListener: () => {},
}));

beforeEach(() => {
  quyen.tien = true;
  quyen.lap = true;
  viec.gia = null;
  goi.khoXuat.mockReset().mockResolvedValue({ san_xuat: [], thuong_mai: [] });
  goi.danhSach.mockReset().mockImplementation(async () => dsMau(quyen.tien));
  goi.boLoc.mockReset().mockResolvedValue({ khach: [], kho: [], nguoi_lap: [] });
});
afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("PhieuGiaoHangPage", () => {
  it("bốn tab có số; dòng nhiều đơn hiện số đầu và '+2 đơn' bấm thấy đủ; cờ giao thiếu và số ngày chờ", async () => {
    render(<PhieuGiaoHangPage />);
    expect(await screen.findByText("PGH-2026-00007")).toBeInTheDocument();
    const tab = screen.getByRole("group", { name: "Nhóm phiếu" });
    expect(within(tab).getAllByRole("button").map((b) => b.textContent))
      .toEqual(["Tất cả1", "Giao hôm nay1", "Chờ lập hóa đơn1", "Nháp0"]);
    expect(screen.getByText("3 ngày chưa lập hóa đơn")).toBeInTheDocument();
    expect(screen.getByText("Giao thiếu")).toBeInTheDocument();
    expect(screen.queryByText("DH-13")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "+2 đơn" }));
    expect(within(screen.getByRole("dialog", { name: "Các đơn của phiếu" })).getByText("DH-13")).toBeInTheDocument();

    await userEvent.click(within(tab).getByRole("button", { name: /Chờ lập hóa đơn/ }));
    await waitFor(() => expect(goi.danhSach.mock.lastCall?.[1]).toMatchObject({ tab: "cho_hoa_don", trang: 1 }));
    await userEvent.click(screen.getByRole("button", { name: "Đã hủy" }));
    await waitFor(() => expect(goi.danhSach.mock.lastCall?.[1]).toMatchObject({ da_huy: true }));
  });

  it("bấm đầu cột thì gửi cột sắp cho máy chủ; tick phiếu thì Excel chỉ xin phiếu đó", async () => {
    goi.excel.mockResolvedValue(new Blob());
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    render(<PhieuGiaoHangPage />);
    await screen.findByText("PGH-2026-00007");
    for (const mong of [{ sap_xep: "ngay_giao", chieu: "desc" }, { sap_xep: "ngay_giao", chieu: "asc" }]) {
      await userEvent.click(screen.getByRole("columnheader", { name: /Ngày giao/ }).querySelector("button")!);
      await waitFor(() => expect(goi.danhSach.mock.lastCall?.[1]).toMatchObject(mong));
    }
    await userEvent.click(screen.getByRole("columnheader", { name: /Ngày giao/ }).querySelector("button")!);
    await waitFor(() => expect(goi.danhSach.mock.lastCall?.[1]).not.toHaveProperty("sap_xep"));
    await userEvent.click(screen.getByRole("checkbox", { name: "Chọn phiếu PGH-2026-00007" }));
    await userEvent.click(screen.getByRole("button", { name: "Xuất Excel 1 phiếu" }));
    expect(goi.excel.mock.lastCall?.[2]).toEqual([7]);
  });

  it("tên khách dài: bảng và thẻ cho xuống hai dòng, rê chuột thấy đủ tên", async () => {
    for (const dienThoai of [false, true]) {
      giaDienThoai(dienThoai);
      const { unmount } = render(<PhieuGiaoHangPage />);
      await screen.findByText("PGH-2026-00007");
      const ten = document.querySelector(".pgh-khach")!;
      expect(ten.getAttribute("title")).toBe(ten.textContent);
      expect(ten.textContent).not.toBe("");
      unmount();
    }
  });

  it("nút Phiếu mới chỉ người có ô Lập phiếu thấy, bấm thì mở ngăn lập", async () => {
    const { unmount } = render(<PhieuGiaoHangPage />);
    await userEvent.click(screen.getByRole("button", { name: "Phiếu mới" }));
    expect(screen.getByRole("dialog", { name: "Phiếu giao mới" })).toBeInTheDocument();
    unmount();
    quyen.lap = false;
    render(<PhieuGiaoHangPage />);
    expect(screen.queryByRole("button", { name: "Phiếu mới" })).not.toBeInTheDocument();
  });

  it("không có Xem tiền thì không có cột tiền nào", async () => {
    quyen.tien = false;
    render(<PhieuGiaoHangPage />);
    await screen.findByText("PGH-2026-00007");
    expect(screen.queryByText("Tạm tính chưa thuế")).not.toBeInTheDocument();
    expect(screen.queryByText("1.234.000")).not.toBeInTheDocument();
  });

  it("điện thoại: mỗi phiếu một thẻ, tab Giao hôm nay có Gọi người nhận và Mở phiếu", async () => {
    giaDienThoai(true);
    window.history.replaceState(null, "", "/?man=phieu-giao-hang&tab=hom_nay");
    render(<PhieuGiaoHangPage />);
    const the = await screen.findByRole("article", { name: "PGH-2026-00007" });
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(within(the).getByRole("link", { name: "Gọi người nhận" })).toHaveAttribute("href", "tel:0900000000");
    expect(within(the).getByRole("button", { name: "Mở phiếu" })).toBeInTheDocument();
  });

  it("mở từ việc được giao: chưa có nháp thì phiếu mới của đơn, có nháp thì mở đúng nháp đó", async () => {
    const lam = (drafts: { id: number; number: string }[]) => ({
      viecId: 5, loi: false, bo: () => {},
      du: { item: { id: 5, status: "assigned", source: { type: "don_hang_ban", id: 3 }, summary: { drafts } } },
    });
    viec.gia = lam([]);
    const { unmount } = render(<PhieuGiaoHangPage lapTuDon={3} viecId={5} />);
    expect(await screen.findByText("lập id=null đơn=3")).toBeInTheDocument();
    unmount();
    viec.gia = lam([{ id: 9, number: "PGH0009" }]);
    render(<PhieuGiaoHangPage lapTuDon={3} viecId={5} />);
    expect(await screen.findByText("lập id=9 đơn=undefined")).toBeInTheDocument();
  });
});
