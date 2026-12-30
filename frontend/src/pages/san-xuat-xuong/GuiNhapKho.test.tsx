// Bỏ KCS ở In Hà Phương (16/12/2026): nút Gửi nhập kho ở bước cuối thế chỗ khối KCS.
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { SxWorkItemChiTiet } from "../../api/client";
import type { BuocXuong, NhapKhoBuoc } from "../../api/sanXuatXuong";
import { PermissionsProvider, buildCapabilities, type PhanHe } from "../../auth/permissions";
import { ChuoiCongDoan, PhanCuaBuoc } from "./BuocDangChon";
import { useHanhDongXuong } from "./useHanhDongXuong";

const guiNhapKho = vi.fn();
const kcsCongViec = vi.fn();
vi.mock("../../api/sanXuatXuong", () => ({ sxxApi: { guiNhapKho: (...a: unknown[]) => guiNhapKho(...a) } }));
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("../../api/client", async (goc) => {
  const m = await goc<typeof import("../../api/client")>();
  return { ...m, api: { ...m.api, sanXuat: { ...m.api.sanXuat, kcsCongViec: (...a: unknown[]) => kcsCongViec(...a) } } };
});

const KHO: NhapKhoBuoc = { con_gui: 1000, da_gui: 0, da_nhan: 0 };
function buoc(over: Partial<BuocXuong> = {}): BuocXuong {
  return {
    cong_viec_id: 9, ten: "Đóng gói", to: null, trang_thai: "completed", da_nhan: 1000, da_nhan_la_ke_hoach: false,
    da_lam: 1000, hong: 0, tran_ghi: null, don_vi: "cai", don_vi_vao: "cai", bat_dau_luc: null,
    ket_thuc_luc: null, ghi_chu_buoc: null, so_loi_kcs: 0, so_loi_chua_xem: 0, luu_y: [], la_thue_ngoai: false,
    nhap_kho: KHO, version: 1, ...over,
  };
}
const CT = (trang_thai: string, quyen: Record<string, boolean>) => ({
  trang_thai, quyen, version: 1, vat_tu_chua_san_sang: null, thieu_dau_vao: [], san_luong: { batches: [] },
  cong_viec: { id: 9, don_vi_ra: "cai", don_vi_vao: "cai" }, tran_ghi: null,
}) as unknown as SxWorkItemChiTiet;

function Man({ b, ct = null, duocGhi = true, onXong = () => {} }: {
  b: BuocXuong; ct?: SxWorkItemChiTiet | null; duocGhi?: boolean; onXong?: () => void;
}) {
  const hd = useHanhDongXuong(onXong);
  return (
    <>
      <ChuoiCongDoan buoc={[b]} chon={9} onChon={() => {}} />
      <PhanCuaBuoc buoc={b} ct={ct} tick={0} hd={hd} duocGhi={duocGhi} donViTinhLenh="cuốn" ngayGhi={undefined}
        onNgayGhi={() => {}} onDaKetThuc={() => {}} />
      {hd.toast && <div role="status">{hd.toast}</div>}
    </>
  );
}
const boc = (node: React.ReactNode, tat: PhanHe[] = ["kcs"]) => (
  <PermissionsProvider caps={buildCapabilities([])} phanHeTat={new Set<PhanHe>(tat)}>{node}</PermissionsProvider>
);
const nut = () => screen.queryByRole("button", { name: /^Gửi nhập kho/ });

beforeEach(() => {
  guiNhapKho.mockReset();
  guiNhapKho.mockResolvedValue({ request_id: 5, ma: "YCN-0005", cong_viec_id: 9, so_luong: 1000, don_vi: "cuốn" });
  kcsCongViec.mockReset();
  kcsCongViec.mockResolvedValue({ cong_viec_id: 9, lan_kiem: [], lan_kiem_buoc_sau: [], cuoi: null });
});

describe("Gửi nhập kho ở bước cuối", () => {
  it("bước đã Kết thúc còn số chưa gửi: nút ghi sẵn số, không gọi API KCS", () => {
    render(boc(<Man b={buoc()} />));
    expect(nut()?.textContent).toBe("Gửi nhập kho 1.000 cuốn");
    expect(screen.queryByText("Đã gửi kho")).toBeNull();
    expect(kcsCongViec).not.toHaveBeenCalled();
  });

  it("thiếu quyền Ghi sản lượng thì không có nút, vẫn thấy số đã gửi và kho đã nhận", () => {
    render(boc(<Man duocGhi={false} b={buoc({ nhap_kho: { con_gui: 400, da_gui: 600, da_nhan: 250 } })} />));
    expect(nut()).toBeNull();
    expect(screen.getByText("Đã gửi kho").parentElement?.textContent).toBe("Đã gửi kho600 cuốn");
    expect(screen.getByText("Kho đã nhận").parentElement?.textContent).toBe("Kho đã nhận250 cuốn");
  });

  it("hết số chưa gửi thì nút biến mất; chưa có số nào thì không vẽ hàng", () => {
    const { rerender, container } = render(boc(<Man b={buoc({ nhap_kho: { con_gui: 0, da_gui: 1000, da_nhan: 0 } })} />));
    expect(nut()).toBeNull();
    expect(container.querySelector(".sxx-nk")).not.toBeNull();
    rerender(boc(<Man b={buoc({ nhap_kho: { con_gui: 0, da_gui: 0, da_nhan: 0 } })} />));
    expect(container.querySelector(".sxx-nk")).toBeNull();
    rerender(boc(<Man b={buoc({ nhap_kho: null })} />));
    expect(container.querySelector(".sxx-nk")).toBeNull();
  });

  it("bấm một lần là gửi, khoá tới khi số mới về, báo mã yêu cầu", async () => {
    let tra: (v: unknown) => void = () => {};
    guiNhapKho.mockReturnValue(new Promise((r) => { tra = r; }));
    const onXong = vi.fn();
    const b = buoc();
    const { rerender } = render(boc(<Man b={b} onXong={onXong} />));
    await userEvent.click(nut()!);
    expect(guiNhapKho).toHaveBeenCalledWith("t", 9);
    expect(nut()).toBeDisabled();
    await act(async () => { tra({ request_id: 5, ma: "YCN-0005", cong_viec_id: 9, so_luong: 1000, don_vi: "cuốn" }); });
    expect(await screen.findByText("Đã gửi yêu cầu nhập kho YCN-0005")).toBeInTheDocument();
    expect(onXong).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(nut()).toBeDisabled());
    await userEvent.click(nut()!);
    expect(guiNhapKho).toHaveBeenCalledTimes(1);
    // Số mới về (vừa ghi thêm 200) thì gửi tiếp được.
    rerender(boc(<Man b={{ ...b, nhap_kho: { con_gui: 200, da_gui: 1000, da_nhan: 0 } }} onXong={onXong} />));
    expect(nut()).toBeEnabled();
  });

  it("còn nút Kết thúc ở cùng bước thì nút gửi chỉ là nút viền; một mình thì là nút chính", () => {
    const { rerender } = render(boc(<Man b={buoc({ trang_thai: "running" })} ct={CT("running", { run_order: true })} />));
    expect(screen.getByRole("button", { name: "Kết thúc Đóng gói" }).className).toContain("sxx-nut--toi");
    expect(nut()!.className).not.toContain("sxx-nut--toi");
    rerender(boc(<Man b={buoc()} ct={CT("completed", { run_order: true })} />));
    expect(nut()!.className).toContain("sxx-nut--toi");
  });

  it("kcs bật: không có nút gửi, vẫn đọc khối KCS và chấm lỗi trên tuyến", async () => {
    const { container } = render(boc(<Man b={buoc({ so_loi_chua_xem: 2 })} />, []));
    expect(nut()).toBeNull();
    await waitFor(() => expect(kcsCongViec).toHaveBeenCalled());
    expect(container.querySelector(".sxx-tram__cham")).not.toBeNull();
  });

  it("kcs tắt: không có chấm lỗi KCS trên tuyến", () => {
    const { container } = render(boc(<Man b={buoc({ so_loi_chua_xem: 2 })} />));
    expect(container.querySelector(".sxx-tram__cham")).toBeNull();
  });
});
