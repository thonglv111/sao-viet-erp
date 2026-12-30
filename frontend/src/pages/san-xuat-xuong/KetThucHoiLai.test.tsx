// Kết thúc công đoạn không mở lại được (27/12/2026): bấm là hỏi lại, nêu tên công đoạn và số đã ghi.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { SxWorkItemChiTiet } from "../../api/client";
import type { BuocXuong } from "../../api/sanXuatXuong";
import { PhanCuaBuoc } from "./BuocDangChon";
import { useHanhDongXuong } from "./useHanhDongXuong";

const { ketThuc } = vi.hoisted(() => ({ ketThuc: vi.fn() }));
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("../../api/client", async (goc) => {
  const m = await goc<typeof import("../../api/client")>();
  const kcsCongViec = () => Promise.resolve({ cong_viec_id: 9, lan_kiem: [], lan_kiem_buoc_sau: [], cuoi: null });
  return { ...m, api: { ...m.api, sanXuat: { ...m.api.sanXuat, ketThuc, kcsCongViec } } };
});

function Man({ daLam = 0 }: { daLam?: number }) {
  const hd = useHanhDongXuong(() => {});
  const buoc = {
    cong_viec_id: 9, ten: "Bế", to: null, trang_thai: "running", da_nhan: null, da_nhan_la_ke_hoach: false, da_lam: daLam,
    hong: 0, tran_ghi: null, don_vi: "to", don_vi_vao: "to", bat_dau_luc: null, ket_thuc_luc: null, ghi_chu_buoc: null,
    so_loi_kcs: 0, so_loi_chua_xem: 0, luu_y: [], la_thue_ngoai: false, version: 1,
  } as unknown as BuocXuong;
  const ct = {
    trang_thai: "running", quyen: { run_order: true }, version: 1, vat_tu_chua_san_sang: null, thieu_dau_vao: [],
    san_luong: { batches: [] }, tran_ghi: null, cong_viec: { id: 9, don_vi_ra: "to", don_vi_vao: "to", khuons: [] },
  } as unknown as SxWorkItemChiTiet;
  return <PhanCuaBuoc buoc={buoc} ct={ct} tick={0} hd={hd} donViTinhLenh="cuốn" ngayGhi={undefined} onNgayGhi={() => {}} onDaKetThuc={() => {}} />;
}

beforeEach(() => { ketThuc.mockReset(); ketThuc.mockResolvedValue({}); });

const bamKetThuc = () => userEvent.click(screen.getByRole("button", { name: "Kết thúc Bế" }));

describe("Kết thúc công đoạn ở xưởng hỏi lại", () => {
  it("chưa ghi số nào thì nói thẳng, chưa gọi máy chủ; Hủy thì thôi", async () => {
    render(<Man />);
    await bamKetThuc();
    const hop = screen.getByRole("dialog", { name: "Kết thúc Bế?" });
    expect(hop).toHaveTextContent("Chưa ghi sản lượng");
    expect(ketThuc).not.toHaveBeenCalled();
    await userEvent.click(within(hop).getByRole("button", { name: "Hủy" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(ketThuc).not.toHaveBeenCalled();
  });

  it("đã ghi thì nêu số đã ghi; bấm Kết thúc trong hộp mới gọi máy chủ", async () => {
    render(<Man daLam={1817} />);
    await bamKetThuc();
    const hop = screen.getByRole("dialog", { name: "Kết thúc Bế?" });
    expect(hop).toHaveTextContent("Đã ghi 1.817 to.");
    await userEvent.click(within(hop).getByRole("button", { name: "Kết thúc" }));
    expect(ketThuc).toHaveBeenCalledWith("t", 9, { expected_version: 1 });
  });
});
