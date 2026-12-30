import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../../api/client";
import type { DonViLsx } from "../../api/lsxGhep";
import { AuthContext, type AuthState } from "../../auth/AuthContext";

const goi = vi.hoisted(() => ({
  danhSach: vi.fn(), chuaCoLenh: vi.fn(), ghep: vi.fn(), rut: vi.fn(), giao: vi.fn(), nguoiNhan: vi.fn(), taoLenh: vi.fn(),
}));
vi.mock("../../api/lsxGhep", () => ({ lsxGhepApi: goi }));
vi.mock("../../auth/permissions", async (goc) => ({
  ...(await goc<typeof import("../../auth/permissions")>()), useCan: () => () => true,
}));

import { DanhSachLenh, type XemTab } from "./DanhSachLenh";

const AUTH: AuthState = {
  status: "authenticated", user: { id: 1, username: "a", name: "Người thử" }, token: "t",
  login: async () => {}, logout: async () => {}, updateUser: () => {}, notice: null, setNotice: () => {},
};

function dv(p: Partial<DonViLsx>): DonViLsx {
  return {
    loai: "lenh", id: 1, ma: "LSX-1", ten: "Hộp bánh", order_id: 1, order_no: "DH1", customer_name: "Khách A",
    so_luong_dat: 1000, don_vi_tinh: "cai", han_giao_khach: "2027-01-10", is_rush: false, giay_ten: "Couche 250",
    dinh_luong: 250, kho_giay_dai: 1090, kho_giay_rong: 790, so_mau_a: 4, so_mau_b: 0, quy_cach_in: "mot_mat",
    kho_in_dai: 790, kho_in_rong: 540, nguoi_phu_trach_id: null, nguoi_phu_trach_ten: null, trang_thai: "nhap",
    created_at: "2026-12-20T01:00:00Z", chua_mo: false, ton_san: null, ton_dvt: null, nhieu: [], con: [], ...p,
  };
}
const CON = [dv({ id: 11, ma: "LSX-11" }), dv({ id: 12, ma: "LSX-12" })];
const BAI = dv({ loai: "bai", id: 5, ma: "GB-5", giay_ten: null, nhieu: ["giay_ten"], con: CON });

function Khung() {
  const [xem, setXem] = useState<XemTab>({ chip: "tat_ca", q: "", trang: 1 });
  const [bao, setBao] = useState<string | null>(null);
  return (
    <AuthContext.Provider value={AUTH}>
      <p data-testid="bao">{bao}</p>
      <DanhSachLenh tab="cho" dieuKien={{ chinh: [], chuaCo: [] }} locTab={{ ky: { loai: "tat_ca", moc: "tao" }, loc: {} }}
        onLocTab={() => {}} xem={xem} onXem={setXem} size={25} onSize={() => {}} tick={0} onMo={() => {}}
        onDoi={() => {}} onBao={setBao} />
    </AuthContext.Provider>
  );
}
const dong = (ma: string) => screen.getByText(ma).closest("tr")!;

beforeEach(() => {
  localStorage.clear();
  Object.values(goi).forEach((f) => f.mockReset());
  goi.danhSach.mockResolvedValue({ dong: [BAI, dv({})], tong: 2, dem: { tat_ca: 2, chua_giao: 2, da_giao: 0, chua_co_lenh: 0 } });
});

describe("lưới Lệnh sản xuất", () => {
  it("tick một bài và một lệnh rồi Ghép thì thêm lệnh vào đúng bài đó", async () => {
    goi.ghep.mockResolvedValue({ id: 5, ma: "GB-5", trang_thai: "nhap", nguoi_phu_trach_id: null, thanh_vien: [] });
    render(<Khung />);
    fireEvent.click(await screen.findByLabelText("Chọn GB-5"));
    fireEvent.click(screen.getByLabelText("Chọn LSX-1"));
    expect(screen.getByText("Đã chọn 3 lệnh")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Ghép" }));
    await waitFor(() => expect(goi.ghep).toHaveBeenCalledWith("t", { lsx_ids: [1], bai_ghep_id: 5, nguoi_phu_trach_id: null }));
    await waitFor(() => expect(screen.getByTestId("bao").textContent).toBe("Đã thêm 1 lệnh vào GB-5."));
  });

  it("lệnh khác người phụ trách: máy chủ đòi chọn người thì hộp hiện ô chọn, chọn xong gửi lại", async () => {
    goi.danhSach.mockResolvedValue({ dong: [dv({}), dv({ id: 2, ma: "LSX-2" })], tong: 2, dem: {} });
    goi.ghep
      .mockRejectedValueOnce(new ApiError("Chọn người phụ trách", 409, {
        message: "Chọn người phụ trách", can_chon_nguoi: [{ id: 7, ten: "Lan" }, { id: 8, ten: "Hùng" }],
      }))
      .mockResolvedValueOnce({ id: 9, ma: "GB-9", trang_thai: "nhap", nguoi_phu_trach_id: 8, thanh_vien: [] });
    render(<Khung />);
    fireEvent.click(await screen.findByLabelText("Chọn LSX-1"));
    fireEvent.click(screen.getByLabelText("Chọn LSX-2"));
    fireEvent.click(screen.getByRole("button", { name: "Ghép" }));
    const hop = await screen.findByRole("dialog");
    fireEvent.click(within(hop).getByLabelText("Hùng"));
    fireEvent.click(within(hop).getByRole("button", { name: "Ghép" }));
    await waitFor(() => expect(goi.ghep).toHaveBeenLastCalledWith("t", { lsx_ids: [1, 2], bai_ghep_id: null, nguoi_phu_trach_id: 8 }));
  });

  it("ô thiếu dữ liệu để trống, các lệnh trong bài khác nhau thì ghi Nhiều", async () => {
    goi.danhSach.mockResolvedValue({
      dong: [BAI, dv({ giay_ten: null, dinh_luong: null, han_giao_khach: null, so_mau_a: null, customer_name: null })], tong: 2, dem: {},
    });
    render(<Khung />);
    await screen.findByText("LSX-1");
    expect(within(dong("GB-5")).getByText("Nhiều")).toBeTruthy();
    expect(dong("LSX-1").textContent).not.toContain("—");
    expect(dong("LSX-1").textContent).not.toContain("Nhiều");
  });

  it("mũi tên gập bung lệnh con; Rút ở dòng con, bài hai lệnh hỏi trước khi tan", async () => {
    goi.rut.mockResolvedValue({ da_tan: true, ma_bai: "GB-5" });
    render(<Khung />);
    fireEvent.click(await screen.findByLabelText("Gập các lệnh của GB-5"));
    expect(screen.queryByText("LSX-11")).toBeNull();
    fireEvent.click(screen.getByLabelText("Bung các lệnh của GB-5"));
    fireEvent.click(screen.getByLabelText("Rút LSX-11 khỏi GB-5"));
    expect(goi.rut).not.toHaveBeenCalled();
    fireEvent.click(await screen.findByRole("button", { name: "Rút và tan bài" }));
    await waitFor(() => expect(goi.rut).toHaveBeenCalledWith("t", 5, 11));
    await waitFor(() => expect(screen.getByTestId("bao").textContent).toContain("GB-5 chỉ còn một lệnh nên đã tan"));
  });
});
