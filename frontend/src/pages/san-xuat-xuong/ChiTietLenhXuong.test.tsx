// Một lệnh mở từ mã QR: báo phiếu giấy bản cũ, lệnh chưa xuống xưởng, lệnh không mở được.
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const gia = vi.hoisted(() => ({ chiTiet: vi.fn() }));
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("../../api/sanXuatXuong", () => ({
  sxxApi: { chiTiet: gia.chiTiet, lanCan: () => Promise.resolve(null) },
}));
vi.mock("./useHanhDongXuong", () => ({ useHanhDongXuong: () => ({ busy: false, toast: null, exec: vi.fn() }) }));
vi.mock("./BuocDangChon", () => ({
  ChuoiCongDoan: () => <div />,
  PhanCuaBuoc: () => null,
  buocMacDinh: () => null,
  useCtBuoc: () => ({ ct: null }),
}));

import { ApiError } from "../../api/client";
import { ChiTietLenhXuong } from "./ChiTietLenhXuong";

const LENH = {
  lsx_id: 2, ma: "LSX26-0002", san_pham: "Hộp", khach: null, don: null, so_luong: 100, don_vi: "cái",
  han_giao: null, gap: false, trang_thai: "chua_bat_dau", buoc: [], vat_tu: [], quy_cach: null,
  luu_y: { ghi_chu_lenh: null }, quyen: {}, phien_ban: 2,
};
const ve = (banGiay?: number) =>
  render(<ChiTietLenhXuong lsxId={2} banGiay={banGiay} loc={{}} onMo={() => {}} />);

beforeEach(() => {
  gia.chiTiet.mockReset().mockResolvedValue(LENH);
});

describe("ChiTietLenhXuong · mở từ phiếu giấy", () => {
  it("phiếu bản cũ hơn thì nhắc in lại", async () => {
    ve(1);
    expect((await screen.findByRole("status")).textContent)
      .toBe("Phiếu giấy là bản 1, lệnh nay là bản 2. In lại phiếu trước khi ghi.");
  });

  it.each([
    ["phiếu đúng bản", 2, 2],
    ["không quét phiếu", undefined, 2],
    ["lệnh không có phiên bản", 1, null],
  ])("%s thì không nhắc", async (_ten, banGiay, phienBan) => {
    gia.chiTiet.mockResolvedValue({ ...LENH, phien_ban: phienBan });
    ve(banGiay as number | undefined);
    await screen.findByText("Lệnh này chưa xuống xưởng.");
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("lệnh không mở được thì hiện câu máy chủ trả và nút về danh sách", async () => {
    gia.chiTiet.mockRejectedValue(new ApiError("Không tìm thấy lệnh.", 404));
    ve(1);
    expect(await screen.findByText("Không tìm thấy lệnh.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Về danh sách" })).toBeInTheDocument();
  });
});
