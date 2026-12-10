import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

const gia = vi.hoisted(() => ({
  nhatKyNgay: vi.fn(), locLogs: vi.fn(), anhMau: vi.fn(), thuHoiNgay: vi.fn(), khoiPhucNgay: vi.fn(), lamAnhMau: vi.fn(),
}));

vi.mock("../../../../api/client", async (goc) => ({
  ...(await goc<typeof import("../../../../api/client")>()),
  api: { attendance: gia },
}));

import type { AttendanceLog, NgayChamCong } from "../../../../api/client";
import { AnhTheoNguoi } from "./AnhTheoNguoi";

const luot = (id: number, gio: string, them: Partial<AttendanceLog> = {}): AttendanceLog => ({
  id,
  employee_id: 7,
  check_type: "in",
  checked_at: `2026-12-10T${gio}:00+07:00`,
  within_range: true,
  anh_url: `/api/files/cham-cong-anh/7/a${id}.jpg`,
  mat_ket_qua: "dung",
  ...them,
});
const BO = { bo_luc: "2026-12-10T03:35:00Z" };
const ngay = (iso: string, ds: AttendanceLog[], them: Partial<NgayChamCong> = {}): NgayChamCong => ({
  employee_id: 7, employee_code: "NV007", employee_name: "Nam", ngay: iso, luot: ds, thu_hoi: null, ...them,
});
const MUOI = ngay(
  "2026-12-10",
  [
    luot(1, "10:29", { mat_ket_qua: "nghi_gia", ...BO }),
    luot(2, "10:30", { check_type: "out", ...BO }),
    luot(3, "10:36", { mat_ket_qua: "nghi_gia" }),
    luot(4, "10:37", { check_type: "out" }),
  ],
  { thu_hoi: { luc: "2026-12-10T03:35:00Z", ly_do: "Ảnh không phải nhân viên", nguoi: "Quản trị viên" } },
);
const TAM = ngay("2026-12-08", [luot(5, "14:02", { checked_at: "2026-12-08T14:02:00+07:00" })]);
const traVe = (items: NgayChamCong[]) => ({ items, total: items.length, page: 1, size: 60 });

beforeEach(() => {
  gia.nhatKyNgay.mockResolvedValue(traVe([MUOI, TAM]));
  gia.locLogs.mockResolvedValue([
    { id: 7, ten: "Nam", so: 3 },
    { id: 8, ten: "Bình", so: 4 },
  ]);
  gia.anhMau.mockResolvedValue({ anh_url: null, updated_at: null });
});
afterEach(() => vi.resetAllMocks());

const dung = () =>
  render(<AnhTheoNguoi token="t" employeeId={7} tenNguoi="Nam" thang="2026-12" onQuayLai={() => undefined} />);
const thamSoCuoi = () => gia.nhatKyNgay.mock.calls.at(-1)![1];
const dsNgay = () => screen.findByRole("list", { name: "Ngày công" });
const chiTiet = (ten: string) => screen.getByRole("region", { name: ten });
const NGAY_10 = "Thứ Năm 10/12/2026";

describe("ảnh một tháng của một người", () => {
  it("danh sách ngày bên trái nói giờ đang tính công và tình trạng; ngày mới nhất được chọn", async () => {
    dung();
    const [muoi, tam] = within(await dsNgay()).getAllByRole("button");
    expect(thamSoCuoi()).toMatchObject({
      employee_id: 7, tu_ngay: "2026-12-01", den_ngay: "2026-12-31", moc: "cham", page: 1,
    });
    expect(muoi).toHaveTextContent("Vào 10:36 → Ra 10:37");
    expect(muoi).toHaveTextContent("Cần xem");
    expect(muoi).toHaveAttribute("aria-current", "true");
    expect(tam).toHaveTextContent("Vào 14:02");
    expect(tam).toHaveTextContent("Thiếu giờ ra");
  });

  it("lượt còn tính đứng trên, lượt đã thu hồi gom riêng kèm lý do và người thu hồi", async () => {
    gia.anhMau.mockResolvedValue({ anh_url: "/api/files/cham-cong-mau/7/m.jpg", updated_at: null });
    dung();
    await dsNgay();
    const khung = chiTiet(NGAY_10);
    const tinh = within(khung).getByRole("group", { name: "Lượt đang tính công" });
    expect(within(tinh).getByText("Vào 10:36")).toBeInTheDocument();
    expect(within(tinh).getByText("Ra 10:37")).toBeInTheDocument();
    expect(within(tinh).queryByText("Vào 10:29")).toBeNull();
    const bo = within(khung).getByRole("group", { name: "Lượt đã thu hồi" });
    expect(within(bo).getByText("2 lượt đã thu hồi")).toBeInTheDocument();
    expect(within(bo).getByText("“Ảnh không phải nhân viên”")).toBeInTheDocument();
    expect(within(bo).getByText(/Quản trị viên thu hồi lúc 10:35/)).toBeInTheDocument();
    expect(within(bo).getByText("Vào 10:29")).toBeInTheDocument();
    // Việc đã xử lý không còn tô màu cảnh báo.
    expect(within(bo).getByText("Nghi mặt giả").className).toContain("cc-nhan--xam");
    expect(within(tinh).getByText("Nghi mặt giả").className).toContain("cc-nhan--do");
    const mau = await within(khung).findByRole("img", { name: "Ảnh đăng ký" });
    expect(mau.getAttribute("src")).toContain("cham-cong-mau/7/m.jpg");
  });

  it("chọn ngày khác thì khung phải đổi theo, thiếu lượt ra thì ghi rõ", async () => {
    dung();
    fireEvent.click(within(await dsNgay()).getAllByRole("button")[1]);
    const khung = chiTiet("Thứ Ba 08/12/2026");
    expect(within(khung).getByText("Vào 14:02")).toBeInTheDocument();
    expect(within(khung).getByText("Không có lượt ra")).toBeInTheDocument();
    expect(within(khung).queryByRole("group", { name: "Lượt đã thu hồi" })).toBeNull();
  });

  it("thu hồi phải có lý do, xong thì ngày đó đổi ngay", async () => {
    const sau = { ...MUOI, luot: MUOI.luot.map((l) => ({ ...l, ...BO })) };
    gia.thuHoiNgay.mockResolvedValue(sau);
    dung();
    await dsNgay();
    fireEvent.click(screen.getByRole("button", { name: "Thu hồi ngày công" }));
    const hop = screen.getByRole("dialog", { name: "Thu hồi ngày công" });
    const xacNhan = within(hop).getByRole("button", { name: "Xác nhận thu hồi" });
    expect(xacNhan).toBeDisabled();
    fireEvent.click(within(hop).getByRole("button", { name: "Người khác chấm hộ" }));
    fireEvent.click(xacNhan);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(gia.thuHoiNgay).toHaveBeenCalledWith("t", 7, "2026-12-10", "Người khác chấm hộ");
    expect(screen.getByText("Ngày này không còn lượt nào tính công.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Thu hồi ngày công" })).toBeNull();
    expect(within(await dsNgay()).getAllByRole("button")[0]).toHaveTextContent("Đã thu hồi");
  });

  it("khôi phục hỏi lại rồi mới gọi máy chủ", async () => {
    gia.khoiPhucNgay.mockResolvedValue(MUOI);
    dung();
    await dsNgay();
    fireEvent.click(screen.getByRole("button", { name: "Khôi phục" }));
    const hop = screen.getByRole("dialog", { name: "Khôi phục ngày công" });
    expect(gia.khoiPhucNgay).not.toHaveBeenCalled();
    fireEvent.click(within(hop).getByRole("button", { name: "Khôi phục" }));
    await waitFor(() => expect(gia.khoiPhucNgay).toHaveBeenCalledWith("t", 7, "2026-12-10"));
  });

  it("đổi ảnh đăng ký ngay dưới ảnh, hiện cảnh báo máy chủ trả", async () => {
    gia.lamAnhMau.mockResolvedValue({ anh_url: "/api/files/cham-cong-mau/7/n.jpg", updated_at: null, canh_bao: "Kiểm lại đúng người." });
    dung();
    await dsNgay();
    fireEvent.click(screen.getByRole("button", { name: "Dùng làm ảnh đăng ký, lượt Ra 10:37" }));
    fireEvent.click(screen.getByRole("button", { name: "Đổi ảnh đăng ký" }));
    expect(await screen.findByText("Kiểm lại đúng người.")).toBeInTheDocument();
    expect(gia.lamAnhMau).toHaveBeenCalledWith("t", 4);
    expect(gia.anhMau).toHaveBeenCalledTimes(2);
  });

  it("bấm một ảnh mở khung xem lớn của ngày đó, mũi tên sang ngày khác", async () => {
    dung();
    await dsNgay();
    fireEvent.click(screen.getByRole("button", { name: "Xem ảnh lớn, lượt Vào 10:36" }));
    const hop = screen.getByRole("dialog", { name: "Ảnh chấm công" });
    expect(within(hop).getByText("1 trên 2")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(within(hop).getByText("Thứ Ba 08/12/2026")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(chiTiet("Thứ Ba 08/12/2026")).toBeInTheDocument();
  });

  it("đổi tháng, đổi người thì tải lại đúng tham số", async () => {
    dung();
    await dsNgay();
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
    await dsNgay();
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
    expect(await dsNgay()).toBeInTheDocument();
  });
});
