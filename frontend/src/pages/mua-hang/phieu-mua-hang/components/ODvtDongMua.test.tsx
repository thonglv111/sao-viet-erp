import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ApiError, type DonViDungDuoc } from "../../../../api/client";
import { ChipTyLeDong, ODvtDongMua } from "./ODvtDongMua";

const dv = (ma: string, ten: string, he: number, extra: Partial<DonViDungDuoc> = {}): DonViDungDuoc =>
  ({ ma, ten, he_so: he, he_so_ve_goc: he, la_goc: ma === "cuon", dien_giai: "", goc: "cuon", nguon: "mat_hang", ...extra });
const DS = [dv("cuon", "cuộn", 1, { nguon: "goc" }), dv("thung", "thùng", 50, { ty_le_danh_muc: 50 }),
  dv("hop", "hộp", 10, { ty_le_danh_muc: 10 })];
const DANH_MUC = [{ ma: "cuon", ten: "cuộn" }, { ma: "thung", ten: "thùng" }, { ma: "hop", ten: "hộp" },
  { ma: "kien", ten: "kiện" }, { ma: "kip", ten: "kíp" }];
const CHINH = { ma: "cuon", ten: "cuộn" };

function dung(rieng: Partial<React.ComponentProps<typeof ODvtDongMua>> = {}) {
  const onChon = vi.fn();
  const onThem = vi.fn().mockResolvedValue([...DS, dv("kien", "kiện", 20, { ty_le_danh_muc: 20 })]);
  render(<ODvtDongMua value="cuon" opts={DS} chinh={CHINH} tenMatHang="Chỉ khâu" coQuyenThem
    danhMucDonVi={DANH_MUC} ariaLabel="Đơn vị tính" onChon={onChon} onThem={onThem} {...rieng} />);
  return { onChon, onThem };
}
const mo = async (u: ReturnType<typeof userEvent.setup>) => u.click(screen.getByRole("button", { name: "Đơn vị tính" }));

describe("ODvtDongMua", () => {
  it("lựa chọn thùng có dòng phụ 1 thùng = 50 cuộn", async () => {
    const u = userEvent.setup();
    dung();
    await mo(u);
    expect(screen.getByText("1 thùng = 50 cuộn")).toBeTruthy();
    expect(screen.getByText("đơn vị kho")).toBeTruthy();
  });

  it("gõ ki, Enter, gõ 20, Enter gọi onThem(kien, 20) rồi chọn kiện", async () => {
    const u = userEvent.setup();
    const { onChon, onThem } = dung();
    await mo(u);
    await u.type(screen.getByPlaceholderText("Gõ tìm hoặc thêm đơn vị"), "kiện");
    await u.keyboard("{Enter}");
    await u.keyboard("20{Enter}");
    await waitFor(() => expect(onThem).toHaveBeenCalledWith("kien", 20));
    await waitFor(() => expect(onChon).toHaveBeenCalledWith("kien", expect.any(Array)));
  });

  it("không có quyền thì chỉ thấy câu nhờ người quản lý, không mở khối thêm", async () => {
    const u = userEvent.setup();
    const { onThem } = dung({ coQuyenThem: false });
    await mo(u);
    await u.type(screen.getByPlaceholderText("Gõ tìm hoặc thêm đơn vị"), "kiện");
    expect(screen.getByText("Chỉ khâu chưa có đơn vị này, nhờ người quản lý danh mục khai.")).toBeTruthy();
    await u.keyboard("{Enter}");
    expect(screen.queryByRole("group", { name: /Thêm đơn vị vào danh mục/ })).toBeNull();
    expect(onThem).not.toHaveBeenCalled();
  });

  it("chữ khớp đơn vị đã có thì không hiện chân thêm", async () => {
    const u = userEvent.setup();
    dung();
    await mo(u);
    await u.type(screen.getByPlaceholderText("Gõ tìm hoặc thêm đơn vị"), "thù");
    expect(screen.queryByText(/Thêm “thù”/)).toBeNull();
  });

  it("Esc đóng khối thêm, không lưu gì", async () => {
    const u = userEvent.setup();
    const { onThem } = dung();
    await mo(u);
    await u.type(screen.getByPlaceholderText("Gõ tìm hoặc thêm đơn vị"), "kiện");
    await u.keyboard("{Enter}");
    expect(screen.getByRole("group", { name: /Thêm đơn vị vào danh mục/ })).toBeTruthy();
    await u.keyboard("{Escape}");
    expect(screen.queryByRole("group", { name: /Thêm đơn vị vào danh mục/ })).toBeNull();
    expect(onThem).not.toHaveBeenCalled();
  });

  it("409 thì nạp lại danh sách và chọn đơn vị có sẵn", async () => {
    const u = userEvent.setup();
    const dsMoi = [...DS, dv("kien", "kiện", 20, { ty_le_danh_muc: 20 })];
    const onNapLai = vi.fn().mockResolvedValue(dsMoi);
    const { onChon } = dung({ onThem: vi.fn().mockRejectedValue(new ApiError("Đã có", 409)), onNapLai });
    await mo(u);
    await u.type(screen.getByPlaceholderText("Gõ tìm hoặc thêm đơn vị"), "kiện");
    await u.keyboard("{Enter}");
    await u.keyboard("20{Enter}");
    await waitFor(() => expect(onChon).toHaveBeenCalledWith("kien", dsMoi));
    expect(onNapLai).toHaveBeenCalled();
  });
});

describe("ChipTyLeDong", () => {
  it("tỷ lệ khớp danh mục không có chip vàng; sửa 48 thì có và gọi onDat", async () => {
    const u = userEvent.setup();
    const onDat = vi.fn();
    const { rerender } = render(<ChipTyLeDong ten="thùng" chinhTen="cuộn" quyDoi={50} tyLeDanhMuc={50} onDat={onDat} />);
    expect(screen.getByText(/1 thùng = 50 cuộn/)).toBeTruthy();
    expect(screen.queryByText("khác danh mục")).toBeNull();
    await u.click(screen.getByRole("button", { name: "Sửa tỷ lệ 1 thùng" }));
    await u.clear(screen.getByLabelText("Tỷ lệ 1 thùng bằng bao nhiêu cuộn"));
    await u.type(screen.getByLabelText("Tỷ lệ 1 thùng bằng bao nhiêu cuộn"), "48");
    expect(onDat).toHaveBeenLastCalledWith(48);
    rerender(<ChipTyLeDong ten="thùng" chinhTen="cuộn" quyDoi={48} tyLeDanhMuc={50} onDat={onDat} />);
    expect(screen.getByText("khác danh mục")).toBeTruthy();
  });
});
