import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

const gia = vi.hoisted(() => ({
  anhMau: vi.fn(),
  logs: vi.fn(),
  lamAnhMau: vi.fn(),
  goKhuonMat: vi.fn(),
}));

vi.mock("../../../../api/client", async (goc) => ({
  ...(await goc<typeof import("../../../../api/client")>()),
  api: { attendance: gia },
}));

import type { AttendanceLog, ThamSoLoc } from "../../../../api/client";
import { ApiError } from "../../../../api/client";
import type { BoNhoTab } from "../shared/useNapGiuQuaTab";
import { FaceTab } from "./FaceTab";

const luot = (id: number, them: Partial<AttendanceLog> = {}): AttendanceLog => ({
  id,
  employee_id: 7,
  employee_name: "Nam",
  check_type: "in",
  checked_at: "2026-12-07T00:58:00",
  within_range: true,
  anh_url: `/api/files/cham-cong-anh/7/a${id}.jpg`,
  mat_ket_qua: "dung",
  ...them,
});

const trang = (items: AttendanceLog[], total = items.length) => ({ items, total, page: 1, size: 60 });

const MAU = {
  anh_url: "/api/files/cham-cong-anh/mau/7.jpg",
  updated_at: "2026-12-08T00:58:00Z",
  nguon: "tu_dong" as const,
  nguoi_doi: null,
};
const CHUA_CO = { anh_url: null, updated_at: null };

beforeEach(() => {
  gia.anhMau.mockResolvedValue(MAU);
  gia.logs.mockResolvedValue(trang([luot(1), luot(2, { check_type: "out" })]));
});
afterEach(() => vi.resetAllMocks());

const dung = (canXemLuot = true) =>
  render(
    <FaceTab token="t" employeeId={7} tenNguoi="Nguyễn Văn Nam" canXemLuot={canXemLuot}
      boNho={new Map() as BoNhoTab} />,
  );
const nut = (ten: string | RegExp) => screen.getByRole("button", { name: ten });
const oAnh = () => document.querySelectorAll<HTMLButtonElement>(".ns-mat-chon .cc-luoi-anh__o");

describe("đã có khuôn mặt", () => {
  it("hiện ngày đăng ký theo giờ Việt Nam, nguồn tự động và hai nút; chưa gọi nhật ký", async () => {
    dung();
    expect(await screen.findByText("Đăng ký ngày 08/12/2026, 07:58")).toBeTruthy();
    expect(screen.getByText("Tự động, từ lần chấm công đầu tiên rõ mặt")).toBeTruthy();
    expect(nut("Đổi ảnh")).toBeTruthy();
    expect(nut("Gỡ")).toBeTruthy();
    expect(gia.logs).not.toHaveBeenCalled();
  });

  it("nhân sự đổi thì ghi tên người đổi", async () => {
    gia.anhMau.mockResolvedValue({ ...MAU, nguon: "nhan_su", nguoi_doi: "Trần Thị Hoa" });
    dung();
    expect(await screen.findByText("Trần Thị Hoa đổi")).toBeTruthy();
  });

  it("bấm ảnh thì phóng to, Esc đóng", async () => {
    dung();
    fireEvent.click(await screen.findByRole("button", { name: "Phóng to ảnh khuôn mặt" }));
    expect(screen.getByRole("dialog", { name: "Khuôn mặt của Nguyễn Văn Nam" })).toBeTruthy();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("đổi ảnh: lưới bỏ lượt không ảnh và lượt đã bỏ, chọn một, so cạnh ảnh đang dùng, rồi mới gửi", async () => {
    gia.logs.mockResolvedValue(
      trang([luot(1, { anh_url: null }), luot(2), luot(3, { bo_luc: "2026-12-07T02:00:00" }), luot(4)]),
    );
    gia.lamAnhMau.mockResolvedValue({ ...MAU, canh_bao: "Ảnh này từng giống người khác." });
    dung();
    fireEvent.click(await screen.findByRole("button", { name: "Đổi ảnh" }));
    await waitFor(() => expect(oAnh()).toHaveLength(2));
    expect(gia.logs).toHaveBeenCalledWith("t", { employee_id: 7, page: 1, size: 60 });

    fireEvent.click(oAnh()[1]);
    const hop = screen.getByRole("dialog", { name: "Đổi ảnh khuôn mặt" });
    expect(within(hop).getByAltText("Ảnh đang dùng")).toBeTruthy();
    expect(within(hop).getByAltText("Ảnh mới")).toBeTruthy();
    expect(gia.lamAnhMau).not.toHaveBeenCalled();

    fireEvent.click(nut("Dùng ảnh này"));
    expect(await screen.findByText("Đã đổi ảnh khuôn mặt.")).toBeTruthy();
    expect(screen.getByText("Ảnh này từng giống người khác.")).toBeTruthy();
    expect(gia.lamAnhMau).toHaveBeenCalledWith("t", 4);
    expect(screen.queryByRole("dialog")).toBeNull();
    // Nguồn và ngày đọc lại từ máy chủ.
    expect(gia.anhMau).toHaveBeenCalledTimes(2);
  });

  it("không lượt nào còn ảnh thì nói rõ", async () => {
    gia.logs.mockResolvedValue(trang([luot(1, { anh_url: null })]));
    dung();
    fireEvent.click(await screen.findByRole("button", { name: "Đổi ảnh" }));
    expect(await screen.findByText("Người này chưa có lượt chấm nào còn ảnh.")).toBeTruthy();
  });

  it("trang đầu toàn lượt không ảnh thì tự tìm sang trang sau", async () => {
    gia.logs.mockImplementation(async (_t: string, loc: ThamSoLoc) =>
      Number(loc.page) === 1 ? trang([luot(1, { anh_url: null })], 61) : trang([luot(2)], 61),
    );
    dung();
    fireEvent.click(await screen.findByRole("button", { name: "Đổi ảnh" }));
    await waitFor(() => expect(oAnh()).toHaveLength(1));
    expect(gia.logs).toHaveBeenCalledTimes(2);
  });

  it("tải lưới lỗi thì có Thử lại", async () => {
    gia.logs.mockRejectedValueOnce(new Error("mất mạng"));
    dung();
    fireEvent.click(await screen.findByRole("button", { name: "Đổi ảnh" }));
    fireEvent.click(await screen.findByRole("button", { name: "Thử lại" }));
    await waitFor(() => expect(oAnh()).toHaveLength(2));
  });

  it("máy chủ từ chối ảnh thì hộp vẫn mở và nói lý do", async () => {
    gia.lamAnhMau.mockRejectedValue(new ApiError("Lượt này không còn ảnh.", 422));
    dung();
    fireEvent.click(await screen.findByRole("button", { name: "Đổi ảnh" }));
    await waitFor(() => expect(oAnh()).toHaveLength(2));
    fireEvent.click(oAnh()[0]);
    fireEvent.click(nut("Dùng ảnh này"));
    expect(await screen.findByText("Lượt này không còn ảnh.")).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "Đổi ảnh khuôn mặt" })).toBeTruthy();
  });

  it("gỡ: hỏi lại đúng câu, đồng ý mới gỡ, xong về trạng thái chưa đăng ký", async () => {
    gia.goKhuonMat.mockResolvedValue(undefined);
    dung();
    fireEvent.click(await screen.findByRole("button", { name: "Gỡ" }));
    expect(
      screen.getByText("Gỡ khuôn mặt của Nguyễn Văn Nam? Lần chấm công rõ mặt kế tiếp sẽ tự đăng ký lại."),
    ).toBeTruthy();
    expect(gia.goKhuonMat).not.toHaveBeenCalled();

    gia.anhMau.mockResolvedValue(CHUA_CO);
    fireEvent.click(nut("Gỡ khuôn mặt"));
    expect(await screen.findByText("Đã gỡ khuôn mặt.")).toBeTruthy();
    expect(gia.goKhuonMat).toHaveBeenCalledWith("t", 7);
    expect(await screen.findByText("Chưa đăng ký khuôn mặt")).toBeTruthy();
  });

  it("không có quyền xem Nhật ký thì không có nút đổi, nói cần quyền gì", async () => {
    dung(false);
    expect(await screen.findByText("Muốn chọn ảnh khác cần quyền xem Nhật ký chấm công.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Đổi ảnh" })).toBeNull();
    expect(nut("Gỡ")).toBeTruthy();
    expect(gia.logs).not.toHaveBeenCalled();
  });
});

describe("chưa có khuôn mặt", () => {
  beforeEach(() => gia.anhMau.mockResolvedValue(CHUA_CO));

  it("có lượt còn ảnh thì mời Chọn ảnh, không có Gỡ", async () => {
    dung();
    expect(await screen.findByText("Chưa đăng ký khuôn mặt")).toBeTruthy();
    expect(screen.getByText("Lần chấm công rõ mặt kế tiếp sẽ tự đăng ký.")).toBeTruthy();
    fireEvent.click(await screen.findByRole("button", { name: "Chọn ảnh" }));
    expect(screen.getByRole("dialog", { name: "Chọn ảnh khuôn mặt" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Gỡ" })).toBeNull();
  });

  it("không lượt nào còn ảnh thì không có nút Chọn ảnh", async () => {
    gia.logs.mockResolvedValue(trang([]));
    dung();
    await screen.findByText("Chưa đăng ký khuôn mặt");
    await waitFor(() => expect(gia.logs).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: "Chọn ảnh" })).toBeNull();
  });
});

describe("đọc khuôn mặt lỗi", () => {
  it("hiện câu của máy chủ và Thử lại", async () => {
    gia.anhMau.mockRejectedValueOnce(new ApiError("Nhân viên ngoài phạm vi.", 403));
    dung();
    expect(await screen.findByText("Nhân viên ngoài phạm vi.")).toBeTruthy();
    fireEvent.click(nut("Thử lại"));
    expect(await screen.findByText("Đăng ký ngày 08/12/2026, 07:58")).toBeTruthy();
  });
});
