/** Ngăn xem phiếu: dải bốn ô, nhóm theo đơn, lý do chưa lập hóa đơn, nút theo quyền, ẩn tiền, tick lên xe. */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { chiTietMau } from "./mauPhieuGiao";

const goi = vi.hoisted(() => ({ chiTiet: vi.fn(), soKho: vi.fn(), nhatKy: vi.fn(), lenXe: vi.fn(), huy: vi.fn(), traHang: vi.fn() }));
const quyen = vi.hoisted(() => ({ tien: true, lapHd: true, tra: true }));

vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test", user: { id: 2 } }) }));
vi.mock("../../../auth/permissions", async (goc) => ({
  ...(await goc<typeof import("../../../auth/permissions")>()),
  useCan: () => (m: string, viec: string) =>
    (viec !== "view_cost" || quyen.tien) && (viec !== "handover" || quyen.tra) && (m !== "hoa_don_ban" || quyen.lapHd),
}));
vi.mock("../../../api/phieuGiaoHang", () => ({ phieuGiaoHangApi: goi }));

import { NganPhieu } from "./NganPhieu";

const giaDienThoai = () => vi.stubGlobal("matchMedia", (q: string) => ({
  matches: true, media: q, addEventListener: () => {}, removeEventListener: () => {},
}));
const duyet = vi.hoisted(() => ({ gia: null as unknown, hep: false }));
vi.mock("../../../components/duyet/NutDuyetChungTu", () => ({
  useDuyetChungTu: () => duyet.gia ?? { duong: null, coNut: false, chip: null, tab: {} },
  useManHep: () => duyet.hep,
  ChipDuyet: () => null,
  NutDuyetChungTu: () => null,
}));
vi.mock("../../../components/duyet/DaiTraLai", () => ({ DaiTraLai: () => null, DaiDaSua: () => null }));
const mo = () => render(<NganPhieu id={7} eventTick={0} onDong={() => {}} onDoi={() => {}} />);

beforeEach(() => {
  quyen.tien = true;
  quyen.lapHd = true;
  quyen.tra = true;
  goi.huy.mockReset();
  goi.traHang.mockReset();
  goi.chiTiet.mockReset().mockImplementation(async () => chiTietMau(quyen.tien));
  goi.soKho.mockReset().mockResolvedValue([{
    voucher_id: 5, phieu_ma: "PXK-1", loai: "XUAT", ngay: "2026-12-20", order_id: 11, order_no: "DH-11",
    ten: "Hộp giấy 11", dvt: "hộp", so_luong: 10, kho_id: 1, kho_ten: "Kho thành phẩm", ma_lo: "LO-7", ton_sau: 90,
  }]);
  goi.nhatKy.mockReset().mockResolvedValue([{ luc: "2026-12-20T02:00:00", nguoi: "Lan", noi_dung: "Lập phiếu" }]);
  goi.lenXe.mockReset().mockImplementation(async () => chiTietMau());
});
afterEach(() => vi.unstubAllGlobals());

describe("NganPhieu", () => {
  it("dải bốn ô, hàng nhóm theo đơn, câu chưa lập được, nút In phiếu và Lập hóa đơn, ba tab", async () => {
    mo();
    expect(await screen.findByRole("group", { name: "Thu tiền" })).toBeInTheDocument();
    expect(within(screen.getByRole("group", { name: "Hóa đơn" })).getByText("Chưa lập")).toBeInTheDocument();
    expect(screen.getByText("Kho chưa xuất xong hàng của đơn này.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "In phiếu" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Lập hóa đơn" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Sửa|Khách trả|Phiếu mới/ })).not.toBeInTheDocument();
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Hàng giao2", "Sổ kho1", "Nhật ký1"]);
    await userEvent.click(screen.getByRole("tab", { name: /Sổ kho/ }));
    expect(screen.getByRole("button", { name: "PXK-1" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /Nhật ký/ }));
    expect(screen.getByText("Lập phiếu")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /Hàng giao/ }));
  });

  it("Sổ kho có Lô và Tồn sau; một kho thì không có cột Kho, hai kho thì có", async () => {
    const dau = () => screen.getAllByRole("columnheader").map((c) => c.textContent);
    const { unmount } = mo();
    await userEvent.click(await screen.findByRole("tab", { name: /Sổ kho/ }));
    expect(dau()).toEqual(["Mặt hàng", "Đơn bán", "Phiếu kho", "Ngày", "Lô", "Nhập", "Xuất", "Tồn sau", "ĐVT"]);
    expect(screen.getByRole("cell", { name: "LO-7" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "90" })).toBeInTheDocument();
    unmount();
    const dong = (await goi.soKho())[0];
    goi.soKho.mockResolvedValue([dong, { ...dong, voucher_id: 6, phieu_ma: "PXK-2", kho_id: 2, kho_ten: "Kho Hải Phòng" }]);
    mo();
    await userEvent.click(await screen.findByRole("tab", { name: /Sổ kho/ }));
    expect(dau()).toContain("Kho");
    expect(screen.getByRole("cell", { name: "Kho Hải Phòng" })).toBeInTheDocument();
    // Ngăn nhớ tab đang xem: trả về Hàng giao cho các ca sau.
    await userEvent.click(screen.getByRole("tab", { name: /Hàng giao/ }));
  });

  it("thanh tiến độ vẽ từ số đã có; đã trả hết thì không thêm cờ Có hàng trả", async () => {
    goi.chiTiet.mockImplementation(async () => ({ ...chiTietMau(), trang_thai_hien: "da_tra_hang", co_hang_tra: true }));
    mo();
    expect(await screen.findByRole("progressbar", { name: "Tiến độ giao hàng" })).toHaveAttribute("aria-valuenow", "100");
    expect(screen.getByRole("progressbar", { name: "Tiến độ hóa đơn" })).toHaveAttribute("aria-valuenow", "0");
    expect(screen.queryByText("Có hàng trả")).not.toBeInTheDocument();
  });

  it("phiếu Nháp hoặc Bị trả lại có nút Sửa phiếu; phiếu đã gửi kho thì không", async () => {
    const onSua = vi.fn();
    goi.chiTiet.mockImplementation(async () => ({ ...chiTietMau(), trang_thai: "bi_tra_lai" }));
    const { unmount } = render(<NganPhieu id={7} eventTick={0} onDong={() => {}} onDoi={() => {}} onSua={onSua} />);
    await userEvent.click(await screen.findByRole("button", { name: "Sửa phiếu" }));
    expect(onSua).toHaveBeenCalledWith(7);
    unmount();
    goi.chiTiet.mockImplementation(async () => chiTietMau());
    render(<NganPhieu id={7} eventTick={0} onDong={() => {}} onDoi={() => {}} onSua={onSua} />);
    await screen.findByRole("tab", { name: /Hàng giao/ });
    expect(screen.queryByRole("button", { name: "Sửa phiếu" })).not.toBeInTheDocument();
  });

  it("không có Xem tiền: chỉ hai ô, không cột tiền, không dòng tổng", async () => {
    quyen.tien = false;
    quyen.lapHd = false;
    mo();
    expect(await screen.findByRole("group", { name: "Giao hàng" })).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Hóa đơn" })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Thu tiền" })).not.toBeInTheDocument();
    for (const chu of ["Đơn giá", "Thành tiền", "Tiền hàng, chưa gồm thuế", "20.000", "10.000"]) {
      expect(screen.queryByText(chu)).not.toBeInTheDocument();
    }
    expect(screen.queryByRole("button", { name: "Lập hóa đơn" })).not.toBeInTheDocument();
  });

  it("điện thoại: kho chưa xuất hàng thì không có ô Đã lên xe", async () => {
    giaDienThoai();
    goi.chiTiet.mockImplementation(async () => ({ ...chiTietMau(), trang_thai_hien: "cho_kho" }));
    mo();
    expect(await screen.findByText("Hộp giấy 11")).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: /Đã lên xe/ })).not.toBeInTheDocument();
  });

  it("màn hẹp: nút Lập hóa đơn nằm ở chân ngăn", async () => {
    duyet.hep = true;
    mo();
    const nut = await screen.findByRole("button", { name: "Lập hóa đơn" });
    duyet.hep = false;
    expect(nut.closest(".kt-ngan__chan")).not.toBeNull();
  });

  it("số khách nhận khác số giao thì ghi rõ là khách nhận", async () => {
    goi.chiTiet.mockImplementation(async () => {
      const p = chiTietMau();
      p.dong[0].so_luong = 12;
      p.dong[0].so_giao = 9;
      return p;
    });
    mo();
    expect(await screen.findByText("khách nhận 9")).toBeInTheDocument();
  });

  it("điện thoại: tick một món đã lên xe thì gửi đúng dòng", async () => {
    giaDienThoai();
    mo();
    await userEvent.click(await screen.findByRole("checkbox", { name: "Đã lên xe Hộp giấy 11" }));
    expect(goi.lenXe).toHaveBeenCalledWith("token-test", 7, 100, true);
  });
});

describe("NganPhieu: khách trả hàng và hủy phiếu", () => {
  const daXuat = (them: object = {}) => {
    const p = chiTietMau();
    p.dong[0].con_tra = 10;
    p.dong[0].tra_ngay = 10;
    return { ...p, ...them };
  };
  const chuaXuat = () => {
    const p = chiTietMau();
    p.dong.forEach((d) => { d.so_xuat = 0; });
    return { ...p, trang_thai_hien: "cho_kho" as const };
  };

  it("nút Khách trả hàng cần ô quyền và còn số trả được", async () => {
    goi.chiTiet.mockImplementation(async () => daXuat());
    quyen.tra = false;
    const { unmount } = mo();
    await screen.findByRole("tab", { name: /Hàng giao/ });
    expect(screen.queryByRole("button", { name: "Khách trả hàng" })).not.toBeInTheDocument();
    unmount();
    quyen.tra = true;
    mo();
    expect(await screen.findByRole("button", { name: "Khách trả hàng" })).toBeInTheDocument();
  });

  it("gõ quá số còn trả được thì chặn tại hộp; đúng số thì gửi dòng và bản đang xem", async () => {
    goi.chiTiet.mockImplementation(async () => daXuat());
    goi.traHang.mockImplementation(async () => daXuat());
    mo();
    await userEvent.click(await screen.findByRole("button", { name: "Khách trả hàng" }));
    const hop = within(screen.getByRole("alertdialog", { name: "Khách trả hàng" }));
    expect(hop.getAllByRole("textbox")).toHaveLength(1);
    const o = hop.getByRole("textbox", { name: "Số trả Hộp giấy 11 của DH-11" });
    await userEvent.type(o, "12");
    await userEvent.click(hop.getByRole("button", { name: "Gửi kho nhập lại" }));
    expect(hop.getByRole("alert")).toHaveTextContent("chỉ còn trả được 10");
    expect(goi.traHang).not.toHaveBeenCalled();
    await userEvent.clear(o);
    await userEvent.type(o, "3");
    await userEvent.click(hop.getByRole("button", { name: "Gửi kho nhập lại" }));
    expect(goi.traHang).toHaveBeenCalledWith("token-test", 7, 2, [{ dong_id: 100, so_luong: 3 }]);
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("máy chủ chặn thì câu của máy chủ nằm trong hộp", async () => {
    const { ApiError } = await import("../../../api/client");
    goi.chiTiet.mockImplementation(async () => daXuat());
    goi.traHang.mockRejectedValue(new ApiError("Điều chỉnh HDB00001 trước.", 400));
    mo();
    await userEvent.click(await screen.findByRole("button", { name: "Khách trả hàng" }));
    const hop = within(screen.getByRole("alertdialog"));
    await userEvent.type(hop.getByRole("textbox"), "3");
    await userEvent.click(hop.getByRole("button", { name: "Gửi kho nhập lại" }));
    expect(await hop.findByRole("alert")).toHaveTextContent("Điều chỉnh HDB00001 trước.");
  });

  it("hủy phiếu khi kho chưa xuất: hỏi lại, bắt ghi lý do, gửi kèm bản đang xem", async () => {
    goi.chiTiet.mockImplementation(async () => chuaXuat());
    goi.huy.mockImplementation(async () => chuaXuat());
    mo();
    await userEvent.click(await screen.findByRole("button", { name: "Thao tác khác" }));
    await userEvent.click(screen.getByRole("menuitem", { name: /Hủy phiếu/ }));
    const khung = within(screen.getByRole("region", { name: "Hủy phiếu PGH-2026-00007" }));
    await userEvent.click(khung.getByRole("button", { name: "Hủy phiếu" }));
    expect(khung.getByRole("alert")).toBeInTheDocument();
    expect(goi.huy).not.toHaveBeenCalled();
    await userEvent.type(khung.getByRole("textbox"), "Khách hoãn");
    await userEvent.click(khung.getByRole("button", { name: "Hủy phiếu" }));
    expect(goi.huy).toHaveBeenCalledWith("token-test", 7, 2, "Khách hoãn");
  });

  it("kho đã xuất thì mục Hủy phiếu khóa và chỉ sang Khách trả hàng", async () => {
    mo();
    await userEvent.click(await screen.findByRole("button", { name: "Thao tác khác" }));
    const muc = screen.getByRole("menuitem", { name: /Hủy phiếu/ });
    expect(muc).toBeDisabled();
    expect(muc).toHaveTextContent("Dùng Khách trả hàng");
  });

  it("người không có ô Khách trả hàng thì câu khóa không bảo họ tự dùng nút đó", async () => {
    quyen.tra = false;
    mo();
    await userEvent.click(await screen.findByRole("button", { name: "Thao tác khác" }));
    const muc = screen.getByRole("menuitem", { name: /Hủy phiếu/ });
    expect(muc).toHaveTextContent("nhờ người có ô Khách trả hàng");
    expect(muc).not.toHaveTextContent("Dùng Khách trả hàng");
  });

  it("đã lập hóa đơn một phần: ghi số trả ngay được, gõ quá thì báo ngay trong hộp", async () => {
    goi.chiTiet.mockImplementation(async () => {
      const p = daXuat();
      Object.assign(p.dong[0], { con_tra: 1000, tra_ngay: 400, da_ghi: 600 });
      return p;
    });
    mo();
    await userEvent.click(await screen.findByRole("button", { name: "Khách trả hàng" }));
    const hop = screen.getByRole("alertdialog", { name: "Khách trả hàng" });
    expect(within(hop).getByText("Trả ngay được 400 hộp")).toBeInTheDocument();
    expect(within(hop).getByText("600 còn lại đã lập hóa đơn, phải điều chỉnh hóa đơn trước")).toBeInTheDocument();
    expect(within(hop).queryByText(/Còn trả được/)).not.toBeInTheDocument();
    await userEvent.type(within(hop).getByRole("textbox"), "401");
    expect(within(hop).getByText("«Hộp giấy 11» của đơn DH-11 chỉ trả ngay được 400.")).toBeInTheDocument();
    await userEvent.click(within(hop).getByRole("button", { name: "Gửi kho nhập lại" }));
    expect(goi.traHang).not.toHaveBeenCalled();
  });

  it("đang chờ kho nhập lại thì cột Đã lập hóa đơn chỉ còn phần lập được", async () => {
    goi.chiTiet.mockImplementation(async () => {
      const p = daXuat();
      Object.assign(p.dong[0], { da_ghi: 4, cho_tra: 3 });
      return p;
    });
    mo();
    expect(await screen.findByText("còn 3")).toBeInTheDocument();
  });

  it("phiếu đi duyệt có tab Quy trình và nút của người đang giữ việc; không đi duyệt thì không", async () => {
    goi.chiTiet.mockImplementation(async () => ({ ...chiTietMau(), trang_thai: "cho_duyet", trang_thai_hien: "cho_duyet" }));
    duyet.gia = { duong: { rounds: [{ status: "running" }] }, coNut: false, chip: null, tab: {} };
    const { unmount } = mo();
    expect(await screen.findByRole("tab", { name: "Quy trình" })).toBeInTheDocument();
    unmount();
    duyet.gia = { duong: { rounds: [] }, coNut: false, chip: null, tab: {} };
    mo();
    await screen.findAllByRole("tab", { name: /Hàng giao/ });
    expect(screen.queryByRole("tab", { name: "Quy trình" })).toBeNull();
  });

  it("chỉ xem cho người duyệt: thấy giá bán dù không có ô xem tiền, không nút ghi, không tiền hóa đơn", async () => {
    quyen.tien = false;
    goi.chiTiet.mockImplementation(async () => chiTietMau(true));
    render(<NganPhieu chiXem id={7} eventTick={0} onDong={() => {}} onDoi={() => {}} />);
    expect(await screen.findByRole("columnheader", { name: "Đơn giá" })).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Hóa đơn" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /In phiếu|Lập hóa đơn|Sửa|Khách trả|Thao tác/ })).not.toBeInTheDocument();
  });
});

describe("NganPhieu có cách giao", () => {
  it("giao nội bộ chỉ có một dòng Biển số xe", async () => {
    goi.chiTiet.mockImplementation(async () => ({
      ...chiTietMau(), bien_so_xe: "29C-555.55",
      cach_giao: { loai: "noi_bo", nguoi_giao_ten: "Tài xế Hải", xe_ten: "Xe tải nhỏ", xe_bien_so: "29C-555.55",
        don_vi_vc_ten: null, tien_cuoc: null, ma_van_don: null },
    }));
    mo();
    expect(await screen.findByText("Tài xế Hải")).toBeInTheDocument();
    expect(screen.getAllByText("29C-555.55")).toHaveLength(1);
    expect(screen.queryByText("Biển số xe giao")).not.toBeInTheDocument();
  });
});
