/** Truy vết hai chiều phiếu giao ↔ yêu cầu kho: có liên kết hay chỉ chữ theo quyền, câu việc đang chờ. */
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { ModuleCapability, StockRequest } from "../api/client";
import type { PhieuGiaoYeuCauKho } from "../api/phieuGiaoHang";
import { PermissionsProvider, buildCapabilities } from "../auth/permissions";
import { DieuHuongDanhMuc } from "./danh-muc/dieuHuong";
import { KhoiYeuCauKho } from "./giao-hang/phieu-giao-hang/KhoiYeuCauKho";
import { NguonA, TheGiaoHang } from "./khoNganA";

const quyen = (ds: Record<string, string[]>) =>
  buildCapabilities(Object.entries(ds).map(([module_key, o]) => ({
    module_key, ...Object.fromEntries(o.map((a) => [`can_${a}`, true])),
  }) as unknown as ModuleCapability));

const yc = (p: Partial<StockRequest> = {}) => ({
  lines: [], loai: "XUAT", phieu_giao_hang_id: 9, phieu_giao_hang_ma: "PGH0589", giao_yeu_cau_ma: "PGH0589",
  giao_don_mas: ["DH018"], giao_khach_ten: "Cty An Phát", ...p,
}) as unknown as StockRequest;

const dung = (quyenCo: Record<string, string[]>, nut: React.ReactNode, navigate = vi.fn()) => {
  render(
    <PermissionsProvider caps={quyen(quyenCo)}>
      <DieuHuongDanhMuc.Provider value={navigate}>{nut}</DieuHuongDanhMuc.Provider>
    </PermissionsProvider>,
  );
  return navigate;
};

describe("Ô Nguồn của yêu cầu từ phiếu giao", () => {
  it("ghi Phiếu giao, số phiếu và số đơn; bấm số mở đúng phiếu, không mở luôn dòng", async () => {
    const dong = vi.fn();
    const navigate = dung({ phieu_giao_hang: ["read"] }, <div onClick={dong}><NguonA r={yc()} /></div>);
    expect(screen.getByText("Phiếu giao")).toBeInTheDocument();
    expect(screen.getByText("DH018")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "PGH0589" }));
    expect(navigate).toHaveBeenCalledWith("phieu-giao-hang", { openPhieuGiaoId: 9 });
    expect(dong).not.toHaveBeenCalled();
  });

  it("không có Xem Phiếu giao hàng thì chỉ thấy chữ", () => {
    dung({ kho: ["read"] }, <NguonA r={yc()} />);
    expect(screen.getByText("PGH0589")).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("thẻ ở ngăn: khách trả hàng cũng ghi phiếu giao", () => {
    dung({}, <TheGiaoHang r={yc({ loai: "NHAP" })} />);
    expect(screen.getByRole("heading", { name: "Khách trả hàng" })).toBeInTheDocument();
    expect(screen.getByText("PGH0589")).toBeInTheDocument();
  });
});

const xuat = (p: Partial<PhieuGiaoYeuCauKho> = {}): PhieuGiaoYeuCauKho =>
  ({ id: 62, ma: "DNX00062", loai: "XUAT", trang_thai: "approved", phieu_kho: [], ...p });

describe("Khối Yêu cầu kho ở ngăn phiếu giao", () => {
  it("chờ kho: câu việc tiếp theo, người làm kho bấm số mở tab Phiếu từ yêu cầu", async () => {
    const navigate = vi.fn();
    dung({ kho: ["read", "create"] }, <KhoiYeuCauKho ds={[xuat()]} navigate={navigate} onMoPhieu={vi.fn()} />);
    expect(screen.getByText("Kho đang giữ yêu cầu, chờ lập phiếu xuất.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "DNX00062" }));
    expect(navigate).toHaveBeenCalledWith("kho-main", { khoOpenRequest: { id: 62, view: "yeucau" } });
  });

  it("không có quyền ở màn kho thì chỉ thấy chữ", () => {
    dung({}, <KhoiYeuCauKho ds={[xuat({ trang_thai: "done", phieu_kho: [{ id: 3, ma: "PXK00012" }] })]}
      navigate={vi.fn()} onMoPhieu={vi.fn()} />);
    expect(screen.getByText("DNX00062")).toBeInTheDocument();
    expect(screen.getByText("PXK00012")).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByText(/chờ/i)).toBeNull();
  });

  it("liệt kê đủ xuất và khách trả", () => {
    dung({}, <KhoiYeuCauKho onMoPhieu={vi.fn()}
      ds={[xuat({ trang_thai: "partial" }), xuat({ id: 70, ma: "DNN00070", loai: "NHAP" })]} />);
    expect(screen.getByText("DNX00062")).toBeInTheDocument();
    expect(screen.getByText("DNN00070")).toBeInTheDocument();
    expect(screen.getByText("Chờ kho xuất phần còn lại.")).toBeInTheDocument();
    expect(screen.getByText("Kho đang giữ yêu cầu, chờ lập phiếu nhập hàng khách trả.")).toBeInTheDocument();
  });

  it("phiếu cũ hay máy chủ chưa trả thì không hiện gì", () => {
    const { container } = render(<KhoiYeuCauKho onMoPhieu={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
});
