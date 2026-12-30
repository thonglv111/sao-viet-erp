// Hàng Khuôn ở bước đang chọn (16/12/2026): chưa nhận khuôn thì máy chủ không cho Bắt đầu, nên màn phải có chỗ nhận.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { SxWorkItemChiTiet } from "../../api/client";
import type { BuocXuong } from "../../api/sanXuatXuong";
import { PhanCuaBuoc } from "./BuocDangChon";
import { useHanhDongXuong } from "./useHanhDongXuong";

const { nhanKhuon, yeuCauXuatKhuon, traKhuon } = vi.hoisted(() => ({
  nhanKhuon: vi.fn(), yeuCauXuatKhuon: vi.fn(), traKhuon: vi.fn(),
}));
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("../../api/client", async (goc) => {
  const m = await goc<typeof import("../../api/client")>();
  const kcsCongViec = () => Promise.resolve({ cong_viec_id: 9, lan_kiem: [], lan_kiem_buoc_sau: [], cuoi: null });
  return { ...m, api: { ...m.api, sanXuat: { ...m.api.sanXuat, nhanKhuon, yeuCauXuatKhuon, traKhuon, kcsCongViec } } };
});

type Cv = Partial<SxWorkItemChiTiet["cong_viec"]>;
const KB = { id: 12, ma: "KB-0012", ten: "Hộp kem 50g", dai_cm: 30, rong_cm: 20.5, dang_o: "", trong_kho: false };
const QUAN_DOC = { run_order: true, warehouse: true };
const CHI_GHI = { confirm_output: true };

function Man({ tt = "released", cv = {}, quyen = QUAN_DOC, ct = {} }: {
  tt?: string; cv?: Cv; quyen?: Record<string, boolean>; ct?: Partial<SxWorkItemChiTiet>;
}) {
  const hd = useHanhDongXuong(() => {});
  const buoc = {
    cong_viec_id: 9, ten: "Bế", to: null, trang_thai: tt, da_nhan: null, da_nhan_la_ke_hoach: false, da_lam: 0, hong: 0,
    tran_ghi: null, don_vi: "to", don_vi_vao: "to", bat_dau_luc: null, ket_thuc_luc: null, ghi_chu_buoc: null,
    so_loi_kcs: 0, so_loi_chua_xem: 0, luu_y: [], la_thue_ngoai: false, version: 1,
  } as BuocXuong;
  const chiTiet = {
    trang_thai: tt, quyen, version: 1, vat_tu_chua_san_sang: null, thieu_dau_vao: [], san_luong: { batches: [] }, tran_ghi: null,
    cong_viec: { id: 9, don_vi_ra: "to", don_vi_vao: "to", khuons: [KB], khuon_da_nhan: false, khuon_da_tra: false, khuon_yeu_cau: null, ...cv },
    ...ct,
  } as unknown as SxWorkItemChiTiet;
  return (
    <>
      <PhanCuaBuoc buoc={buoc} ct={chiTiet} tick={0} hd={hd} donViTinhLenh="cuốn" ngayGhi={undefined} onNgayGhi={() => {}} onDaKetThuc={() => {}} />
      {hd.toast && <div data-testid="toast">{hd.toast}</div>}
    </>
  );
}
const batDau = () => screen.getByRole("button", { name: "Bắt đầu Bế" });
const hang = () => document.querySelector<HTMLElement>(".sxx-khuon");

beforeEach(() => { for (const f of [nhanKhuon, yeuCauXuatKhuon, traKhuon]) { f.mockReset(); f.mockResolvedValue({}); } });

describe("Khuôn của bước đang chọn", () => {
  it("chưa nhận: khoá Bắt đầu kèm lý do, bấm Đã nhận khuôn thì gọi máy chủ", async () => {
    render(<Man />);
    expect(batDau()).toBeDisabled();
    expect(screen.getByRole("status").textContent).toBe("Chưa nhận khuôn");
    expect(hang()?.textContent).toContain("KB-0012");
    expect(hang()?.textContent).toContain("30 × 20,5 cm");
    expect(hang()?.textContent).not.toContain("Đang ở");
    await userEvent.click(screen.getByRole("button", { name: "Đã nhận khuôn" }));
    expect(nhanKhuon).toHaveBeenCalledWith("t", 9);
    expect((await screen.findByTestId("toast")).textContent).toBe("Đã nhận khuôn.");
  });

  it("khuôn còn trong kho: nút Yêu cầu xuất khuôn thế nút nhận", async () => {
    render(<Man cv={{ khuons: [{ ...KB, trong_kho: true, dang_o: "Kho khuôn A1" }] }} />);
    expect(screen.getByText("Đang ở Kho khuôn A1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Đã nhận khuôn" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Yêu cầu xuất khuôn" }));
    expect(yeuCauXuatKhuon).toHaveBeenCalledWith("t", 9);
    expect(nhanKhuon).not.toHaveBeenCalled();
  });

  it("đã yêu cầu xuất: chỉ còn câu chờ kho, Bắt đầu vẫn khoá", () => {
    render(<Man cv={{ khuons: [{ ...KB, trong_kho: true }], khuon_yeu_cau: { ma: "YCX-7", loai: "XUAT", trang_thai: "approved" } }} />);
    expect(screen.getByText("Chờ kho xuất theo yêu cầu YCX-7")).toBeInTheDocument();
    expect(hang()!.querySelector("button")).toBeNull();
    expect(batDau()).toBeDisabled();
  });

  it("người chỉ có quyền ghi thấy trạng thái, không thấy nút", () => {
    const { rerender } = render(<Man quyen={CHI_GHI} />);
    expect(screen.getByText("Chưa nhận")).toBeInTheDocument();
    expect(hang()!.querySelector("button")).toBeNull();
    rerender(<Man quyen={CHI_GHI} tt="completed" cv={{ khuon_da_nhan: true }} />);
    expect(screen.getByText("Đã nhận")).toBeInTheDocument();
    expect(hang()!.querySelector("button")).toBeNull();
  });

  it("đã nhận: Bắt đầu mở; bước xong thì có Trả khuôn; trả rồi thì chỉ còn chữ Đã trả", async () => {
    const { rerender } = render(<Man cv={{ khuon_da_nhan: true }} />);
    expect(batDau()).toBeEnabled();
    expect(hang()!.querySelector("button")).toBeNull();
    rerender(<Man tt="completed" cv={{ khuon_da_nhan: true }} />);
    await userEvent.click(screen.getByRole("button", { name: "Trả khuôn" }));
    expect(traKhuon).toHaveBeenCalledWith("t", 9);
    rerender(<Man tt="completed" cv={{ khuon_da_nhan: true, khuon_da_tra: true }} />);
    expect(screen.getByText("Đã trả")).toBeInTheDocument();
    expect(screen.queryByText("Đã nhận")).toBeNull();
    expect(hang()!.querySelector("button")).toBeNull();
  });

  it("khuôn trong kho mà thiếu quyền Xin vật tư: không bày nút, nói cần nhờ ai", () => {
    render(<Man quyen={{ run_order: true }} cv={{ khuons: [{ ...KB, trong_kho: true }] }} />);
    expect(hang()!.querySelector("button")).toBeNull();
    expect(screen.getByText("Chưa nhận")).toBeInTheDocument();
    expect(screen.getByRole("status").textContent)
      .toBe("Chưa nhận khuôn. Nhờ người có quyền Xin vật tư bấm Yêu cầu xuất khuôn.");
  });

  it("chỉ có Xin vật tư: vẫn yêu cầu xuất và trả được khuôn lấy từ kho", () => {
    const q = { warehouse: true };
    const { rerender } = render(<Man quyen={q} cv={{ khuons: [{ ...KB, trong_kho: true }] }} />);
    expect(screen.getByRole("button", { name: "Yêu cầu xuất khuôn" })).toBeInTheDocument();
    rerender(<Man quyen={q} tt="completed" cv={{ khuon_da_nhan: true, khuon_tra_can_kho: true }} />);
    expect(screen.getByRole("button", { name: "Trả khuôn" })).toBeInTheDocument();
  });

  it("khuôn lấy từ kho: thiếu Xin vật tư thì không có Trả khuôn", () => {
    render(<Man quyen={{ run_order: true }} tt="completed" cv={{ khuon_da_nhan: true, khuon_tra_can_kho: true }} />);
    expect(hang()!.querySelector("button")).toBeNull();
    expect(screen.getByText("Đã nhận")).toBeInTheDocument();
  });

  it("lý do vật tư đứng trước lý do khuôn; nhiều khuôn thì Đã nhận đủ khuôn; không có khuôn thì không vẽ", () => {
    const { rerender } = render(<Man ct={{ vat_tu_chua_san_sang: "Vật tư chưa sẵn sàng." }} cv={{ khuons: [KB, { ...KB, id: 13, ma: "KB-0013" }] }} />);
    expect(screen.getByRole("status").textContent).toBe("Vật tư chưa sẵn sàng.");
    expect(screen.getByRole("button", { name: "Đã nhận đủ khuôn" })).toBeInTheDocument();
    rerender(<Man cv={{ khuons: [] }} />);
    expect(hang()).toBeNull();
    expect(batDau()).toBeEnabled();
  });
});
