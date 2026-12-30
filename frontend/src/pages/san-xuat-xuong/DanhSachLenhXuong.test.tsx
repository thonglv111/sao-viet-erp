import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { LenhXuongDong, LenhXuongList } from "../../api/sanXuatXuong";
import { PermissionsProvider, buildCapabilities, type PhanHe } from "../../auth/permissions";
import { DanhSachLenhXuong } from "./DanhSachLenhXuong";
import { locTuMan, type ManXuong } from "./SanXuatXuongPage";

const danhSach = vi.fn();
vi.mock("../../api/sanXuatXuong", () => ({ sxxApi: { danhSach: (...a: unknown[]) => danhSach(...a) } }));
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));

const MAN: ManXuong = { lsx: null, q: "", tt: [], ky: { loai: "tat_ca", moc: "tao" } };

function dong(i: number, over: Partial<LenhXuongDong> = {}): LenhXuongDong {
  return {
    lsx_id: i, ma: `LSX-${i}`, san_pham: `Hộp ${i}`, khach: "Khách A", don: "DH-1", so_luong: 1000,
    don_vi: "cái", han_giao: "2026-12-30", gap: false, ngay_tao: "2026-12-01T08:00:00",
    buoc_dang_lam: { ten: "In", vi_tri: "xong 1/5" }, trang_thai: "dang_lam", vat_tu_muc: null,
    co_viec_can_ghi: false, loi_kcs_cho_xem: false, ghi_chu: null, ...over,
  };
}
function tra(n: number, total = n): LenhXuongList {
  return {
    items: Array.from({ length: n }, (_, i) => dong(i + 1)), total, page: 1, page_size: 25,
    facets: { tong: total, dang_lam: total, tam_dung: 0, chua_bat_dau: 0, hoan_thanh: 0, co_viec_can_ghi: 3, cho_vat_tu: 2, loi_kcs_cho_xem: 1 },
    khach_loc: [{ id: 7, ten: "Khách A", so: total }],
    buoc_loc: [{ ten: "In", so: total }],
  };
}

describe("DanhSachLenhXuong", () => {
  beforeEach(() => { danhSach.mockReset(); danhSach.mockResolvedValue(tra(25, 30)); });

  it("hiện 25 dòng và chân bảng phân trang", async () => {
    render(<DanhSachLenhXuong man={MAN} onMan={vi.fn()} loc={{}} onMo={vi.fn()} />);
    await screen.findByText("LSX-1");
    expect(screen.getAllByRole("row").length).toBe(26); // 25 dòng + dòng tiêu đề
    expect(screen.getByLabelText("Phân trang danh sách lệnh")).toBeTruthy();
  });

  it("cột Bước đang làm tách tên bước và vị trí 'xong 1/5' ở hai thẻ riêng, không có dấu chấm giữa", async () => {
    render(<DanhSachLenhXuong man={MAN} onMan={vi.fn()} loc={{}} onMo={vi.fn()} />);
    await screen.findByText("LSX-1");
    expect(screen.getAllByText("xong 1/5")[0].className).toContain("sxx-the");
    expect(document.body.textContent).not.toContain("·");
  });

  it("nút Lọc có Trạng thái đầu menu, Cần lo gộp ba chip cũ; chọn Chờ vật tư là áp ngay", async () => {
    const onMan = vi.fn();
    render(<DanhSachLenhXuong man={MAN} onMan={onMan} loc={{}} onMo={vi.fn()} />);
    await screen.findByText("LSX-1");
    expect(screen.queryByRole("button", { name: /^Chờ vật tư/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /^Lọc/ }));
    const muc = screen.getAllByRole("menuitem").map((m) => m.textContent ?? "");
    expect(muc[0]).toContain("Trạng thái");
    expect(muc.some((t) => t.includes("Cần lo"))).toBe(true);
    await userEvent.click(screen.getAllByRole("menuitem").find((m) => m.textContent?.includes("Cần lo"))!);
    await userEvent.click(await screen.findByRole("radio", { name: /Chờ vật tư/ }));
    expect(onMan).toHaveBeenCalledWith({ ...MAN, lo: "vt" });
  });

  async function moCanLo() {
    await screen.findByText("LSX-1");
    await userEvent.click(screen.getByRole("button", { name: /^Lọc/ }));
    await userEvent.click(screen.getAllByRole("menuitem").find((m) => m.textContent?.includes("Cần lo"))!);
    await screen.findByRole("radio", { name: /Chờ vật tư/ });
  }

  it("kcs tắt: Cần lo có Chưa gửi kho kèm số, không còn Lỗi KCS; dòng không có thẻ Lỗi KCS", async () => {
    const r = tra(2);
    danhSach.mockResolvedValue({
      ...r, items: [dong(1, { loi_kcs_cho_xem: true }), dong(2)], facets: { ...r.facets, chua_gui_kho: 7 },
    });
    const onMan = vi.fn();
    render(
      <PermissionsProvider caps={buildCapabilities([])} phanHeTat={new Set<PhanHe>(["kcs"])}>
        <DanhSachLenhXuong man={MAN} onMan={onMan} loc={{}} onMo={vi.fn()} />
      </PermissionsProvider>,
    );
    await moCanLo();
    expect(document.body.textContent).not.toContain("KCS");
    const o = screen.getByRole("radio", { name: /Chưa gửi kho/ });
    expect(o.closest("label, li, div")?.textContent).toContain("7");
    await userEvent.click(o);
    expect(onMan).toHaveBeenCalledWith({ ...MAN, lo: "gui_kho" });
    expect(locTuMan({ ...MAN, lo: "gui_kho" })).toMatchObject({ chua_gui_kho: true, loi_kcs_cho_xem: undefined });
  });

  it("kcs bật: Cần lo vẫn có Lỗi KCS chờ xem, không có Chưa gửi kho", async () => {
    render(<DanhSachLenhXuong man={MAN} onMan={vi.fn()} loc={{}} onMo={vi.fn()} />);
    await moCanLo();
    expect(screen.getByRole("radio", { name: /Lỗi KCS chờ xem/ })).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: /Chưa gửi kho/ })).toBeNull();
  });

  it("có cột Ngày tạo và nút Cột", async () => {
    render(<DanhSachLenhXuong man={MAN} onMan={vi.fn()} loc={{}} onMo={vi.fn()} />);
    await screen.findByText("LSX-1");
    expect(screen.getByRole("columnheader", { name: /Ngày tạo/ })).toBeTruthy();
    expect(screen.getAllByText("01/12/2026").length).toBe(25);
    expect(screen.getByRole("button", { name: /Cột/ })).toBeTruthy();
  });

  it("eventTick đổi thì nạp lại", async () => {
    const { rerender } = render(<DanhSachLenhXuong man={MAN} onMan={vi.fn()} loc={{}} onMo={vi.fn()} eventTick={1} />);
    await screen.findByText("LSX-1");
    const truoc = danhSach.mock.calls.length;
    rerender(<DanhSachLenhXuong man={MAN} onMan={vi.fn()} loc={{}} onMo={vi.fn()} eventTick={2} />);
    await waitFor(() => expect(danhSach.mock.calls.length).toBeGreaterThan(truoc));
  });
});
