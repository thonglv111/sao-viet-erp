import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { LenhXuongDong, LenhXuongList } from "../../api/sanXuatXuong";
import { DanhSachLenhXuong } from "./DanhSachLenhXuong";
import type { ManXuong } from "./SanXuatXuongPage";

const danhSach = vi.fn();
vi.mock("../../api/sanXuatXuong", () => ({ sxxApi: { danhSach: (...a: unknown[]) => danhSach(...a) } }));
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));

const MAN: ManXuong = { lsx: null, q: "", tt: [], ghi: false, vt: false, kcs: false, ky: { loai: "tat_ca", moc: "han_giao" } };

function dong(i: number, over: Partial<LenhXuongDong> = {}): LenhXuongDong {
  return {
    lsx_id: i, ma: `LSX-${i}`, san_pham: `Hộp ${i}`, khach: "Khách A", don: "DH-1", so_luong: 1000,
    don_vi: "cái", han_giao: "2026-12-30", gap: false,
    buoc_dang_lam: { ten: "In", vi_tri: "xong 1/5" }, trang_thai: "dang_lam", vat_tu_muc: null,
    co_viec_can_ghi: false, loi_kcs_cho_xem: false, ghi_chu: null, ...over,
  };
}
function tra(n: number, total = n): LenhXuongList {
  return {
    items: Array.from({ length: n }, (_, i) => dong(i + 1)), total, page: 1, page_size: 25,
    facets: { tong: total, dang_lam: total, tam_dung: 0, chua_bat_dau: 0, hoan_thanh: 0, co_viec_can_ghi: 3, cho_vat_tu: 2, loi_kcs_cho_xem: 1 },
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

  it("bấm chip Chờ vật tư đổi bộ lọc cho_vat_tu", async () => {
    const onMan = vi.fn();
    render(<DanhSachLenhXuong man={MAN} onMan={onMan} loc={{}} onMo={vi.fn()} />);
    await screen.findByText("LSX-1");
    await userEvent.click(screen.getByRole("button", { name: /Chờ vật tư/ }));
    expect(onMan).toHaveBeenCalledWith({ ...MAN, vt: true });
  });

  it("eventTick đổi thì nạp lại", async () => {
    const { rerender } = render(<DanhSachLenhXuong man={MAN} onMan={vi.fn()} loc={{}} onMo={vi.fn()} eventTick={1} />);
    await screen.findByText("LSX-1");
    const truoc = danhSach.mock.calls.length;
    rerender(<DanhSachLenhXuong man={MAN} onMan={vi.fn()} loc={{}} onMo={vi.fn()} eventTick={2} />);
    await waitFor(() => expect(danhSach.mock.calls.length).toBeGreaterThan(truoc));
  });
});
