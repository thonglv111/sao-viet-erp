/** Hộp In của phiếu giao: mở sẵn mẫu có giá, ẩn tiền, nhiều đơn ghi số đơn, Esc đóng mà ngăn vẫn còn. */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { chiTietMau } from "./mauPhieuGiao";

const goi = vi.hoisted(() => ({
  chiTiet: vi.fn(), soKho: vi.fn(), nhatKy: vi.fn(), duLieuIn: vi.fn(), daIn: vi.fn(),
}));
const quyen = vi.hoisted(() => ({ tien: true }));

vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test", user: { id: 2 } }) }));
vi.mock("../../../auth/permissions", async (goc) => ({
  ...(await goc<typeof import("../../../auth/permissions")>()),
  useCan: () => (_m: string, viec: string) => viec !== "view_cost" || quyen.tien,
}));
vi.mock("../../../api/phieuGiaoHang", () => ({ phieuGiaoHangApi: goi }));

import { NganPhieu } from "./NganPhieu";

const dongIn = (order_id: number) => ({
  order_id, order_no: `DH-${order_id}`, order_line_id: order_id * 10, ten: "Hộp giấy", dvt: "hộp", ma_hang: null,
  so_luong: 10, so_xuat: 10, so_yeu_cau: 12, ...(quyen.tien ? { thanh_tien: 10_000, tien_vat: 800, vat_pct: 8 } : {}),
});
const duLieuIn = () => ({
  ma: "PGH0007", so_phieu: ["PXK-1"], kho_ten: "Kho thành phẩm", ngay: "2026-12-20", nguoi_lap: "Lan", nguoi_mua: "Anh Bình",
  khach_ten: "Công ty Đồng Tiến", khach_ma_so_thue: "0312", khach_dia_chi: "Lô C7", khach_dien_thoai: "0900",
  orders: [{ id: 11, no: "DH-11", po: null, sale_name: "Hà" }, { id: 12, no: "DH-12", po: null, sale_name: "Hà" }],
  dong: [dongIn(11), dongIn(12)],
});

const onDong = vi.fn();
async function moHopIn() {
  render(<NganPhieu id={7} eventTick={0} onDong={onDong} onDoi={() => {}} />);
  await userEvent.click(await screen.findByRole("button", { name: "In phiếu" }));
}

beforeEach(() => {
  quyen.tien = true;
  onDong.mockReset();
  goi.chiTiet.mockReset().mockImplementation(async () => chiTietMau(quyen.tien));
  goi.soKho.mockReset().mockResolvedValue([]);
  goi.nhatKy.mockReset().mockResolvedValue([]);
  goi.duLieuIn.mockReset().mockImplementation(async () => duLieuIn());
  goi.daIn.mockReset().mockResolvedValue(undefined);
});

describe("Hộp In phiếu giao", () => {
  it("mẫu có giá là phiếu 02-VT có đơn giá, thành tiền, cột yêu cầu và thực xuất", async () => {
    await moHopIn();
    await screen.findByRole("heading", { name: "PHIẾU XUẤT KHO" });
    expect(screen.getByText("Mẫu số 02 - VT")).toBeInTheDocument();
    for (const cot of ["Mã số", "Yêu cầu", "Thực xuất", "Đơn giá", "Thành tiền"]) {
      expect(within(document.querySelector<HTMLElement>(".mx")!).getByRole("columnheader", { name: cot })).toBeInTheDocument();
    }
    const dong = screen.getByRole("cell", { name: "Hộp giấy (DH-11)" }).closest("tr")!;
    expect([...dong.querySelectorAll("td")].map((td) => td.textContent)).toEqual(
      ["1", "Hộp giấy (DH-11)", "", "hộp", "12", "10", "1.000", "10.000"]);
    expect(screen.getByText(/Hai mươi nghìn đồng/)).toBeInTheDocument();
    expect(screen.getByText("Kho thành phẩm", { selector: ".mx-dong-02 span" })).toBeInTheDocument();
    expect(screen.getByText("Số: PGH0007")).toBeInTheDocument();
    for (const ky of ["Thủ kho", "Kế toán trưởng", "Giám đốc"]) expect(screen.getByText(ky)).toBeInTheDocument();
    expect(document.querySelector(".mx")!.textContent).not.toMatch(/thuế GTGT/i);
  });

  it("mở mẫu có giá, nhiều đơn thì tên hàng ghi số đơn; in thì ghi nhật ký mẫu đó", async () => {
    vi.stubGlobal("print", vi.fn());
    await moHopIn();
    expect(await screen.findByRole("heading", { name: "PHIẾU XUẤT KHO" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Hộp giấy (DH-11)" })).toBeInTheDocument();
    // Khách ký tờ này: số phiếu là số phiếu giao.
    expect(screen.getByText("Số: PGH0007")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Hộp giấy (DH-12)" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "In / Lưu PDF" }));
    expect(goi.daIn).toHaveBeenCalledWith("token-test", 7, "co_gia");
    vi.unstubAllGlobals();
  });

  it("bấm Không giá thì sang mẫu không giá, đổi lại Có giá được", async () => {
    await moHopIn();
    await userEvent.click(await screen.findByRole("button", { name: /Không giá/ }));
    expect(screen.queryByRole("columnheader", { name: "Yêu cầu" })).not.toBeInTheDocument();
    expect(screen.getByText("Phiếu giao: PGH0007")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Có giá" }));
    expect(screen.getByRole("columnheader", { name: "Yêu cầu" })).toBeInTheDocument();
  });

  it("phiếu có biển số xe thì cả hai mẫu đều in", async () => {
    goi.duLieuIn.mockImplementation(async () => ({ ...duLieuIn(), bien_so_xe: "29C-555.55" }));
    await moHopIn();
    await screen.findByRole("heading", { name: "PHIẾU XUẤT KHO" });
    expect(screen.getByText("29C-555.55")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Không giá/ }));
    expect(screen.getByRole("heading", { name: "PHIẾU XUẤT KHO" })).toBeInTheDocument();
    expect(screen.getByText("29C-555.55")).toBeInTheDocument();
  });

  it("không có Xem tiền: chỉ mẫu không giá, không có ô chọn mẫu", async () => {
    quyen.tien = false;
    await moHopIn();
    expect(await screen.findByRole("heading", { name: "PHIẾU XUẤT KHO" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Có giá" })).not.toBeInTheDocument();
    expect(screen.queryByText("10.000")).not.toBeInTheDocument();
  });

  it("Esc đóng hộp In, ngăn phiếu vẫn còn", async () => {
    await moHopIn();
    await screen.findByRole("heading", { name: "PHIẾU XUẤT KHO" });
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByText("Xem trước bản in")).not.toBeInTheDocument();
    expect(onDong).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "In phiếu" })).toBeInTheDocument();
  });

  it("điện thoại: tờ in thu nhỏ, bấm Phóng to thì xem đúng cỡ", async () => {
    vi.stubGlobal("matchMedia", (q: string) => ({
      matches: true, media: q, addEventListener: () => {}, removeEventListener: () => {},
    }));
    await moHopIn();
    await userEvent.click(await screen.findByRole("button", { name: "Phóng to" }));
    expect(document.querySelector(".mx.is-to")).not.toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Thu nhỏ" }));
    expect(document.querySelector(".mx.is-to")).toBeNull();
    vi.unstubAllGlobals();
  });
});
