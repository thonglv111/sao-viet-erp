/** Danh sách Hóa đơn bán: gọi máy chủ với page, size và kỳ; mở theo đơn thì có dải lọc và kỳ Tất cả. */
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { viecDuocGiaoApi, type DuongViec, type ViecDuocGiao } from "../../../api/viecDuocGiao";

import { hoaDonMau } from "./mauHoaDonBan";

const goi = vi.hoisted(() => ({ danhSach: vi.fn(), hangCho: vi.fn(), chiTiet: vi.fn(), luotChuaGhi: vi.fn() }));

vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test", user: { id: 2 } }) }));
vi.mock("../../../auth/permissions", async (goc) => ({
  ...(await goc<typeof import("../../../auth/permissions")>()),
  useCan: () => () => true,
}));
vi.mock("../../../api/client", async (goc) => ({
  ...(await goc<typeof import("../../../api/client")>()),
  api: { hoaDonBan: goi, orders: { get: vi.fn() } },
}));

import { HoaDonBanPage } from "./HoaDonBanPage";

const tra = (items = [hoaDonMau()]) => ({
  items, total: items.length, page: 1, size: 25,
  facets: { trang_thai: {}, loai: {}, co_so: { co: 1, khong: 0 }, khach_hang: [] },
});

beforeEach(() => {
  goi.danhSach.mockReset();
  goi.danhSach.mockImplementation(async () => tra());
  goi.hangCho.mockReset();
  goi.hangCho.mockResolvedValue([]);
});
afterEach(() => window.history.replaceState(null, "", "/"));

describe("HoaDonBanPage", () => {
  it("tải danh sách với page, size và kỳ theo mốc ngày chứng từ; hiện dòng chứng từ", async () => {
    window.history.replaceState(null, "", "/?man=ke-toan-hoa-don-ban&ky=thang");
    render(<HoaDonBanPage />);
    await waitFor(() => expect(goi.danhSach).toHaveBeenCalled());
    const p = goi.danhSach.mock.calls[0][1];
    expect(p).toMatchObject({ page: 1, size: 25, moc: "chung_tu" });
    expect(p.tu_ngay).toBeTruthy();
    expect(p.den_ngay).toBeTruthy();
    expect(await screen.findByText("Thực phẩm An Phát")).toBeInTheDocument();
    expect(screen.getByText("0001234")).toBeInTheDocument();
  });

  it("mở theo đơn: gửi order_id, kỳ Tất cả không có ngày, dải Đơn có nút bỏ lọc", async () => {
    render(<HoaDonBanPage locDon={{ id: 40, ma: "DH-0412" }} />);
    await waitFor(() => expect(goi.danhSach).toHaveBeenCalled());
    const p = goi.danhSach.mock.calls[0][1];
    expect(p.order_id).toBe(40);
    expect(p.tu_ngay).toBeUndefined();
    expect(screen.getByRole("button", { name: "Bỏ lọc theo đơn" })).toBeInTheDocument();
    expect(screen.getAllByText(/DH-0412/).length).toBeGreaterThan(0);
  });

  it("bán không số: ô Ký hiệu và số ghi Không số", async () => {
    goi.danhSach.mockImplementation(async () => tra([hoaDonMau({ invoice_number: null, invoice_symbol: null, co_so: false })]));
    render(<HoaDonBanPage />);
    expect(await screen.findByText("Không số")).toBeInTheDocument();
  });

  function viecGhi(status: "assigned" | "done") {
    const create = status === "assigned";
    vi.spyOn(viecDuocGiaoApi, "xem").mockResolvedValue({
      item: {
        id: 7, step: "lap_hoa_don_ban", title: "Lập hóa đơn bán", status, assignee: { id: 2, name: "Phúc" },
        assignedBy: null, source: { type: "don_hang_ban", id: 40, number: "DH-0412" },
        summary: { party: "Thực phẩm An Phát" },
      },
      actions: { create, giveBack: create },
    } as unknown as ViecDuocGiao);
    vi.spyOn(viecDuocGiaoApi, "duong").mockResolvedValue(
      { source: { customerId: 9, approvals: [], made: null }, next: [] } as unknown as DuongViec);
    const luot = (order_id: number, id: number, ma: string) => ({
      order_id, order_code: `DH-${order_id}`, kind_luot: "trip", luot_id: id, ma, ngay_giao: null,
      gia_tri: 1000, gia_tri_con: 1000,
      dong: [{
        order_id, order_code: `DH-${order_id}`, order_line_id: id * 10, mo_ta_hang: "Hộp", kind_luot: "trip",
        luot_id: id, qty_giao: 10, qty_da_ghi: 0, qty_con: 10, don_gia: 100, vat_pct: 0,
        tien_truoc_thue: 1000, tien_thue: 0, thanh_tien: 1000, chiet_khau: 0, ke_gia: 0,
      }],
    });
    goi.luotChuaGhi.mockResolvedValue([luot(40, 1, "LUOT-A"), luot(41, 2, "LUOT-B")]);
  }

  it("mở từ việc được giao: ngăn ghi chọn sẵn khách, chỉ tích lượt của đơn đó, có dải việc và nút trả", async () => {
    viecGhi("assigned");
    render(<HoaDonBanPage viecId={7} />);
    expect(await screen.findByRole("checkbox", { name: "Lượt LUOT-A" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Lượt LUOT-B" })).not.toBeChecked();
    expect(goi.luotChuaGhi).toHaveBeenCalledWith("token-test", 9, undefined);
    expect(screen.getByRole("button", { name: "Trả lại việc" })).toBeInTheDocument();
    expect(screen.getByText("Phúc")).toBeInTheDocument();
  });

  it("việc đã xong nơi khác: nói rõ, không mở ngăn ghi", async () => {
    viecGhi("done");
    render(<HoaDonBanPage viecId={7} />);
    expect(await screen.findByText("Việc này đã xong. Không cần lập nữa.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ghi chứng từ" })).toBeNull();
  });
});
