import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

const gia = vi.hoisted(() => ({ nhatKyNgay: vi.fn(), locLogs: vi.fn(), anhMau: vi.fn() }));

vi.mock("../../../../api/client", async (goc) => ({
  ...(await goc<typeof import("../../../../api/client")>()),
  api: { attendance: { nhatKyNgay: gia.nhatKyNgay, locLogs: gia.locLogs, anhMau: gia.anhMau } },
}));

import type { AttendanceLog, NgayChamCong } from "../../../../api/client";
import { AnhTheoNguoi } from "./AnhTheoNguoi";

const luot = (id: number, them: Partial<AttendanceLog> = {}): AttendanceLog => ({
  id,
  employee_id: 7,
  check_type: "in",
  checked_at: "2026-12-08T00:58:00Z",
  within_range: true,
  anh_url: `/api/files/cham-cong-anh/7/a${id}.jpg`,
  mat_ket_qua: "dung",
  ...them,
});
const ngay = (iso: string, ds: AttendanceLog[]): NgayChamCong => ({
  employee_id: 7, employee_code: "NV007", employee_name: "Nam", ngay: iso, luot: ds, thu_hoi: null,
});
const NGAY = [
  ngay("2026-12-08", [luot(1, { mat_ket_qua: "khong_dung" }), luot(2, { check_type: "out" })]),
  ngay("2026-12-07", [luot(3, { checked_at: "2026-12-07T00:58:00Z", mat_ket_qua: "khong_ro" })]),
];
const traVe = (items: NgayChamCong[]) => ({ items, total: items.length, page: 1, size: 60 });

beforeEach(() => {
  gia.nhatKyNgay.mockResolvedValue(traVe(NGAY));
  gia.locLogs.mockResolvedValue([
    { id: 7, ten: "Nam", so: 3 },
    { id: 8, ten: "Bình", so: 4 },
  ]);
  gia.anhMau.mockResolvedValue({ anh_url: null, updated_at: null });
});
afterEach(() => vi.resetAllMocks());

const dung = () =>
  render(<AnhTheoNguoi token="t" employeeId={7} tenNguoi="Nam" thang="2026-12" onQuayLai={() => undefined} />);
const oAnh = () => document.querySelectorAll<HTMLButtonElement>('.cc-luoi-anh__o[aria-label^="Xem ảnh"]');
const thamSoCuoi = () => gia.nhatKyNgay.mock.calls.at(-1)![1];

describe("ảnh một tháng của một người", () => {
  it("một lời gọi theo ngày công của tháng; ảnh gom theo ngày; lượt có nhãn mang viền đúng màu", async () => {
    gia.anhMau.mockResolvedValue({ anh_url: "/api/files/cham-cong-mau/7/m.jpg", updated_at: null });
    dung();
    await waitFor(() => expect(oAnh()).toHaveLength(3));
    expect(thamSoCuoi()).toMatchObject({
      employee_id: 7, tu_ngay: "2026-12-01", den_ngay: "2026-12-31", moc: "cham", page: 1,
    });
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
      "Thứ Ba 08/12/2026", "Thứ Hai 07/12/2026",
    ]);
    expect(Array.from(oAnh()).map((e) => e.className.match(/co-nhan--\w+/)?.[0] ?? "")).toEqual([
      "co-nhan--cam", "", "co-nhan--vang",
    ]);
    const mau = await screen.findByRole("img", { name: "Ảnh đăng ký" });
    expect(mau.getAttribute("src")).toContain("cham-cong-mau/7/m.jpg");
  });

  it("bấm một ảnh mở khung của cả ngày đó, mũi tên sang ngày khác", async () => {
    dung();
    await waitFor(() => expect(oAnh()).toHaveLength(3));
    fireEvent.click(oAnh()[1]);
    const hop = screen.getByRole("dialog", { name: "Ảnh chấm công" });
    expect(within(hop).getByText("Thứ Ba 08/12/2026")).toBeInTheDocument();
    expect(within(hop).getByText("1 trên 2")).toBeInTheDocument();
    expect(within(hop).queryByRole("button", { name: "Xem cả tháng" })).toBeNull();
    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(within(hop).getByText("Thứ Hai 07/12/2026")).toBeInTheDocument();
  });

  it("đổi tháng, đổi người thì tải lại đúng tham số", async () => {
    dung();
    await waitFor(() => expect(oAnh()).toHaveLength(3));
    fireEvent.click(screen.getByRole("button", { name: /Chọn tháng/ }));
    fireEvent.click(screen.getByRole("button", { name: "Tháng 11" }));
    await waitFor(() => expect(thamSoCuoi()).toMatchObject({ tu_ngay: "2026-11-01", den_ngay: "2026-11-30" }));
    fireEvent.click(screen.getByRole("button", { name: "Nhân viên" }));
    fireEvent.mouseDown(await screen.findByRole("option", { name: /Bình/ }));
    await waitFor(() => expect(thamSoCuoi()).toMatchObject({ employee_id: 8 }));
  });

  it("chưa có ảnh đăng ký thì ghi rõ", async () => {
    dung();
    expect(await screen.findByText("Chưa có ảnh đăng ký")).toBeInTheDocument();
  });

  it("tích Chỉ ngày có nhãn thì máy chủ lọc đủ bốn nhãn", async () => {
    dung();
    await waitFor(() => expect(oAnh()).toHaveLength(3));
    expect(thamSoCuoi().nhan).toBeUndefined();
    gia.nhatKyNgay.mockResolvedValue(traVe([]));
    fireEvent.click(screen.getByRole("checkbox", { name: "Chỉ ngày có nhãn" }));
    await waitFor(() => expect(thamSoCuoi().nhan).toEqual(["khong_dung", "khong_ro", "khong_anh", "da_bo"]));
    expect(await screen.findByText("Tháng này không có ngày nào mang nhãn.")).toBeInTheDocument();
  });

  it("tải lỗi thì cho thử lại", async () => {
    gia.nhatKyNgay.mockRejectedValueOnce(new Error("mất mạng"));
    dung();
    fireEvent.click(await screen.findByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(oAnh()).toHaveLength(3));
  });
});
