/** Màn Phiếu mới: lấy từ nhiều đơn của một khách, tồn dùng chung, giao phần có, lưu nháp, xác nhận, quyền tiền. */
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const goi = vi.hoisted(() => ({
  donLayDuoc: vi.fn(), hangCuaDon: vi.fn(), khoXuat: vi.fn(), chiTiet: vi.fn(), authed: vi.fn(),
  lap: vi.fn(), sua: vi.fn(), xacNhan: vi.fn(),
}));
const quyen = vi.hoisted(() => ({ tien: true }));

vi.mock("../../../api/client", async (g) => ({
  ...(await g<typeof import("../../../api/client")>()), authed: goi.authed,
}));
vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test", user: { id: 2 } }) }));
vi.mock("../../../auth/permissions", async (goc) => ({
  ...(await goc<typeof import("../../../auth/permissions")>()),
  useCan: () => (_m: string, viec: string) => viec !== "view_cost" || quyen.tien,
}));
vi.mock("../../../api/phieuGiaoHang", () => ({ phieuGiaoHangApi: goi }));

import { ApiError } from "../../../api/client";
import { buildCapabilities, PermissionsProvider } from "../../../auth/permissions";
import { NganLapPhieu } from "./NganLapPhieu";

const don = (order_id: number, khach_id: number, khach_ten: string) => ({
  order_id, order_no: `DH-${order_id}`, khach_id, khach_ten, po_khach: null, thuong_mai: false,
  ngay_dat: "2026-12-01", ngay_hen: "2026-12-30", da_giao_pct: 0, khach_ma_so_thue: "0312", khach_dia_chi: "Lô C7",
  dia_chi_giao: "99 Kho khách", nguoi_nhan: "Chị Lan", sdt_nguoi_nhan: "0900",
});

const hang = (order_id: number, con: number) => ({
  order_id, order_no: `DH-${order_id}`, order_line_id: order_id * 10, ten: "Hộp chung", ma_hang: "TP-00001",
  dvt: "hộp", con_phai_giao: con, giao_duoc: con, ton: 65, ton_khoa: "tp:5", ton_kha_dung: 65, he_so: 1,
  ...(quyen.tien ? { don_gia: 1000 } : {}),
});

const onXong = vi.fn();
const onDong = vi.fn();
const mo = (id: number | null = null) => render(<NganLapPhieu id={id} onDong={onDong} onXong={onXong} />);

async function layHaiDon() {
  await userEvent.click(screen.getByRole("button", { name: "Lấy từ đơn bán" }));
  await userEvent.click(await screen.findByRole("checkbox", { name: "Chọn đơn DH-1" }));
  await userEvent.click(screen.getByRole("checkbox", { name: "Chọn đơn DH-2" }));
  await userEvent.click(screen.getByRole("button", { name: "Lấy 2 đơn bán" }));
  await screen.findByRole("textbox", { name: "Số lượng Hộp chung của DH-2" });
}

beforeEach(() => {
  quyen.tien = true;
  onXong.mockReset();
  onDong.mockReset();
  goi.khoXuat.mockReset().mockResolvedValue({ san_xuat: [{ id: 1, ten: "Kho thành phẩm" }], thuong_mai: [] });
  goi.donLayDuoc.mockReset().mockResolvedValue({
    items: [don(1, 7, "Đồng Tiến"), don(2, 7, "Đồng Tiến"), don(3, 8, "Khách khác")], total: 3, trang: 1,
  });
  goi.hangCuaDon.mockReset().mockImplementation(async (_t: string, ids: number[]) =>
    ids.map((i) => hang(i, i === 1 ? 50 : 40)));
  goi.lap.mockReset().mockResolvedValue({ id: 9, ma: "PGH0009", ban_sua: 1 });
  goi.sua.mockReset().mockResolvedValue({ id: 9, ma: "PGH0009", ban_sua: 2 });
  goi.xacNhan.mockReset().mockResolvedValue({ id: 9, ma: "PGH0009", ban_sua: 2 });
});

describe("NganLapPhieu", () => {
  it("mở từ đơn bán thì khách và hàng của đơn đã có sẵn", async () => {
    render(<NganLapPhieu id={null} donId={1} onDong={onDong} onXong={onXong} />);
    expect(await screen.findByRole("textbox", { name: "Số lượng Hộp chung của DH-1" })).toHaveValue("50");
    expect(goi.donLayDuoc).toHaveBeenCalledWith("token-test", { order_id: 1 });
    expect(screen.getByText("Đồng Tiến")).toBeInTheDocument();
  });

  it("đơn không còn gì để giao thì nói rõ, không mở phiếu trống không lời giải thích", async () => {
    goi.donLayDuoc.mockResolvedValue({ items: [], total: 0, trang: 1 });
    render(<NganLapPhieu id={null} donId={1} onDong={onDong} onXong={onXong} />);
    expect(await screen.findByText("Đơn này không còn hàng để lập phiếu giao.")).toBeInTheDocument();
  });

  it("chọn một đơn thì đơn khách khác không tick được; hai đơn gộp chung số tồn và giao phần có", async () => {
    mo();
    await userEvent.click(screen.getByRole("button", { name: "Lấy từ đơn bán" }));
    await userEvent.click(await screen.findByRole("checkbox", { name: "Chọn đơn DH-1" }));
    expect(screen.getByRole("checkbox", { name: "Chọn đơn DH-3" })).toBeDisabled();
    expect(screen.getByText("Một phiếu chỉ giao cho một khách")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox", { name: "Chọn đơn DH-2" }));
    await userEvent.click(screen.getByRole("button", { name: "Lấy 2 đơn bán" }));

    expect(await screen.findByText("Hộp chung thiếu 25 hộp ở Kho thành phẩm.")).toBeInTheDocument();
    expect(screen.getByText("2 mặt hàng")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Xác nhận" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Giao 65, còn 25 giao sau" }));
    expect(screen.getByRole("textbox", { name: "Số lượng Hộp chung của DH-1" })).toHaveValue("50");
    expect(screen.getByRole("textbox", { name: "Số lượng Hộp chung của DH-2" })).toHaveValue("15");
    expect(screen.queryByText(/thiếu 25/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Xác nhận" })).toBeEnabled();
  });

  it("lưu nháp gửi đúng số từng đơn; bấm đúp chỉ gửi một lần", async () => {
    mo();
    await layHaiDon();
    await userEvent.dblClick(screen.getByRole("button", { name: /Lưu nháp/ }));
    await waitFor(() => expect(onXong).toHaveBeenCalledWith(9));
    expect(goi.lap).toHaveBeenCalledTimes(1);
    expect(goi.lap.mock.calls[0][1]).toMatchObject({
      customer_id: 7, dia_chi: "99 Kho khách", nguoi_nhan: "Chị Lan",
      dong: [{ order_id: 1, order_line_id: 10, so_luong: 50 }, { order_id: 2, order_line_id: 20, so_luong: 40 }],
    });
    expect(goi.xacNhan).not.toHaveBeenCalled();
  });

  it("xác nhận lỗi thì giữ màn, nói đã lưu nháp; bấm lại không lập thêm phiếu", async () => {
    goi.xacNhan.mockRejectedValueOnce(new ApiError("Kho chỉ còn 65.", 400));
    mo();
    await layHaiDon();
    await userEvent.click(screen.getByRole("button", { name: "Giao 65, còn 25 giao sau" }));
    await userEvent.click(screen.getByRole("button", { name: "Xác nhận" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Đã lưu nháp PGH0009. Kho chỉ còn 65.");
    await userEvent.click(screen.getByRole("button", { name: "Xác nhận" }));
    await waitFor(() => expect(onXong).toHaveBeenCalledWith(9));
    expect(goi.lap).toHaveBeenCalledTimes(1);
    expect(goi.sua).not.toHaveBeenCalled();
    expect(goi.xacNhan).toHaveBeenLastCalledWith("token-test", 9, 1);
  });

  it("bị từ chối vì người khác vừa lấy mất tồn thì nạp lại tồn, nút Xác nhận khóa", async () => {
    goi.xacNhan.mockImplementationOnce(async () => {
      goi.hangCuaDon.mockImplementation(async (_t: string, ids: number[]) =>
        ids.map((i) => ({ ...hang(i, i === 1 ? 50 : 40), ton_kha_dung: 3 })));
      throw new ApiError("Kho chỉ còn 3.", 400);
    });
    mo();
    await layHaiDon();
    await userEvent.click(screen.getByRole("button", { name: "Giao 65, còn 25 giao sau" }));
    await userEvent.click(screen.getByRole("button", { name: "Xác nhận" }));
    expect(await screen.findByRole("button", { name: "Giao 3, còn 62 giao sau" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Xác nhận" })).toBeDisabled();
    expect(screen.getByRole("textbox", { name: "Số lượng Hộp chung của DH-1" })).toHaveValue("50");
    expect(screen.getByRole("alert")).toHaveTextContent("Kho chỉ còn 3.");
  });

  it("lưu hay xác nhận bị từ chối thì cuộn tới câu lỗi và đặt tiêu điểm vào đó", async () => {
    const cuon = vi.fn();
    Element.prototype.scrollIntoView = cuon;
    goi.xacNhan.mockRejectedValue(new ApiError("Tài khoản chưa gắn hồ sơ nhân viên.", 400));
    mo();
    await layHaiDon();
    await userEvent.click(screen.getByRole("button", { name: "Giao 65, còn 25 giao sau" }));
    for (const lan of [1, 2]) {
      await userEvent.click(screen.getByRole("button", { name: "Xác nhận" }));
      await waitFor(() => expect(cuon).toHaveBeenCalledTimes(lan));
      expect(screen.getByRole("alert")).toHaveFocus();
    }
    delete (Element.prototype as Partial<Element>).scrollIntoView;
  });

  it("đã gõ thì Bỏ thay đổi hỏi lại", async () => {
    mo();
    await userEvent.type(screen.getByRole("textbox", { name: "Biển số xe" }), "61C");
    await userEvent.click(screen.getByRole("button", { name: /Bỏ thay đổi/ }));
    expect(screen.getByRole("dialog", { name: "Bỏ nội dung đang nhập?" })).toBeInTheDocument();
    expect(onDong).not.toHaveBeenCalled();
  });

  it("đơn không ghi địa chỉ: phiếu nhắc ngay ở ô địa chỉ, gõ xong mới xác nhận được", async () => {
    goi.donLayDuoc.mockResolvedValue({ items: [{ ...don(1, 7, "Đồng Tiến"), dia_chi_giao: null }], total: 1, trang: 1 });
    render(<NganLapPhieu id={null} donId={1} onDong={onDong} onXong={onXong} />);
    await screen.findByRole("textbox", { name: "Số lượng Hộp chung của DH-1" });
    const nut = screen.getByRole("button", { name: "Xác nhận" });
    expect(nut).toBeDisabled();
    expect(screen.getByText("Gõ địa chỉ giao")).toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: /Địa chỉ giao/ }), "12 Lê Lợi");
    expect(screen.queryByText("Gõ địa chỉ giao")).not.toBeInTheDocument();
    expect(nut).toBeEnabled();
  });

  it("CK và thuế từng dòng chỉ xem, lấy từ đơn; dòng có CK thì Đơn giá là giá trước CK", async () => {
    goi.hangCuaDon.mockImplementation(async (_t: string, ids: number[]) => ids.map((i) => ({
      ...hang(i, 10), don_gia: 900, ...(i === 1
        ? { don_gia_goc: 1000, ck_pct: 2.5, ck_tien: null, vat_pct: 8 }
        : { don_gia_goc: 950, ck_pct: null, ck_tien: 5000, vat_pct: 10 }),
    })));
    mo();
    await layHaiDon();
    const bang = screen.getByRole("table", { name: "Hàng giao" });
    for (const chu of ["CK %", "Thuế", "2,5%", "8%", "10%", "5.000 đ", "1.000", "950"])
      expect(within(bang).getByText(chu)).toBeInTheDocument();
    expect(within(bang).getAllByText("9.000")).toHaveLength(2);
  });

  it.each([[true, ["Khách hàng", "Lấy từ đơn bán", "Người nhận"]], [false, ["Khách hàng", "Người nhận", "Lấy từ đơn bán"]]])(
    "điện thoại %s: thứ tự khách hàng, hàng giao, thông tin giao", async (dienThoai, thuTu) => {
      vi.stubGlobal("matchMedia", (q: string) => ({ matches: dienThoai, media: q, addEventListener: () => {}, removeEventListener: () => {} }));
      mo();
      const o = {
        "Khách hàng": screen.getByText("Khách hàng"),
        "Lấy từ đơn bán": screen.getByRole("button", { name: "Lấy từ đơn bán" }),
        "Người nhận": screen.getByText("Người nhận"),
      } as Record<string, HTMLElement>;
      const hien = Object.keys(o).sort((x, y) => (o[x].compareDocumentPosition(o[y]) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
      expect(hien).toEqual(thuTu);
      vi.unstubAllGlobals();
    });

  it("chưa biết đường duyệt thì nút xác nhận mờ; hỏi hỏng thì vẫn bấm được", async () => {
    let hong: (e: Error) => void = () => {};
    goi.authed.mockReturnValue(new Promise((_r, rej) => { hong = rej; }));
    goi.khoXuat.mockResolvedValue({ san_xuat: [{ id: 1, ten: "Kho thành phẩm" }], thuong_mai: [], nhan_gui: "submit" });
    goi.donLayDuoc.mockResolvedValue({ items: [don(1, 7, "Đồng Tiến")], total: 1, trang: 1 });
    render(<NganLapPhieu id={null} donId={1} onDong={onDong} onXong={onXong} />);
    await screen.findByRole("textbox", { name: "Số lượng Hộp chung của DH-1" });
    const nut = screen.getByRole("button", { name: "Đang tải…" });
    expect(nut).toBeDisabled();
    await vi.waitFor(() => expect(goi.authed).toHaveBeenCalled());
    await act(async () => hong(new Error("mất mạng")));
    expect(screen.getByRole("button", { name: "Gửi duyệt" })).toBeEnabled();
  });

  it("chưa đọc xong kho xuất thì chưa cho xác nhận", async () => {
    goi.khoXuat.mockReturnValue(new Promise(() => {}));
    mo();
    await layHaiDon();
    expect(screen.queryByRole("button", { name: "Xác nhận" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Đang tải…" })).toBeDisabled();
  });

  it("không có Xem tiền thì không có cột tiền, không có tổng", async () => {
    quyen.tien = false;
    mo();
    await layHaiDon();
    const bang = screen.getByRole("table", { name: "Hàng giao" });
    expect(within(bang).queryByText("Đơn giá")).not.toBeInTheDocument();
    expect(within(bang).queryByText("Thành tiền")).not.toBeInTheDocument();
    expect(within(bang).queryByText(/^(CK %|Thuế)$/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Tiền hàng/)).not.toBeInTheDocument();
  });

  it("ngày giao bắt buộc: không có nút xóa ngày", () => {
    mo();
    expect(screen.queryByRole("button", { name: "Xoá ngày" })).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Ngày giao" })).toBeRequired();
  });

  it("ô số lượng có dấu chấm nghìn, gõ chèn giữa con trỏ không nhảy", async () => {
    goi.hangCuaDon.mockImplementation(async (_t: string, ids: number[]) =>
      ids.map((i) => ({ ...hang(i, 12000), ton_kha_dung: 99999 })));
    mo();
    await layHaiDon();
    const o = screen.getByRole<HTMLInputElement>("textbox", { name: "Số lượng Hộp chung của DH-1" });
    expect(o).toHaveValue("12.000");
    await userEvent.click(o);
    await userEvent.type(o, "5", { initialSelectionStart: 1, initialSelectionEnd: 1 });
    expect(o).toHaveValue("152.000");
    expect(o.selectionStart).toBe(2);
  });

  it("món hết sạch tồn: nút nói bỏ khỏi phiếu; bỏ rồi có câu kể tên món, đơn và lấy lại được", async () => {
    goi.hangCuaDon.mockImplementation(async (_t: string, ids: number[]) =>
      ids.map((i) => ({ ...hang(i, 800), ton_kha_dung: 0 })));
    mo();
    await layHaiDon();
    await userEvent.click(screen.getByRole("button", { name: "Bỏ khỏi phiếu, giao sau" }));
    expect(screen.queryByRole("textbox", { name: /Số lượng Hộp chung/ })).not.toBeInTheDocument();
    expect(screen.getByText("Đã bỏ Hộp chung của đơn DH-1")).toBeInTheDocument();
    expect(screen.getByText("Đã bỏ Hộp chung của đơn DH-2")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Lấy lại" }));
    expect(screen.getByRole("textbox", { name: "Số lượng Hộp chung của DH-2" })).toHaveValue("800");
    expect(screen.getByText("Đồng Tiến")).toBeInTheDocument();
    expect(screen.queryByText(/Đã bỏ Hộp chung/)).not.toBeInTheDocument();
  });

  it("đơn ghi nơi giao khác thì nói ra, bấm dùng thì đổi cả người nhận và điện thoại", async () => {
    goi.hangCuaDon.mockImplementation(async (_t: string, ids: number[]) => ids.map((i) => ({
      ...hang(i, 10),
      dia_chi_giao: i === 1 ? "99 Kho khách" : "Kho 2, Bình Dương",
      nguoi_nhan: i === 1 ? "Chị Lan" : "Anh Tú", sdt_nguoi_nhan: i === 1 ? "0900" : "0911",
    })));
    mo();
    await layHaiDon();
    expect(screen.getByText("Đơn DH-2 ghi nơi giao khác: Kho 2, Bình Dương")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Lưu nháp/ })).toBeEnabled();
    await userEvent.click(screen.getByRole("button", { name: "Dùng nơi của DH-2" }));
    expect(screen.getByRole("textbox", { name: "Địa chỉ giao" })).toHaveValue("Kho 2, Bình Dương");
    expect(screen.getByRole("textbox", { name: "Người nhận" })).toHaveValue("Anh Tú");
    expect(screen.getByRole("textbox", { name: "Điện thoại" })).toHaveValue("0911");
  });

  const haiNoi = (ton: number) => async (_t: string, ids: number[]) => ids.map((i) => ({
    ...hang(i, 10), ton_kha_dung: ton,
    dia_chi_giao: i === 1 ? "99 Kho khách" : "Kho 2, Bình Dương",
    nguoi_nhan: i === 1 ? "Chị Lan" : "Anh Hải", sdt_nguoi_nhan: i === 1 ? "0900" : "0911",
  }));

  it.each([
    ["Giao phần có", /^Giao 10, còn/],
    ["thùng rác", "Bỏ dòng Hộp chung của DH-2"],
  ])("đơn cho nơi giao rời phiếu bằng %s thì vẫn báo ở phiếu còn một đơn", async (_ten, nut) => {
    goi.hangCuaDon.mockImplementation(haiNoi(10));
    mo();
    await layHaiDon();
    await userEvent.click(screen.getByRole("button", { name: "Dùng nơi của DH-2" }));
    await userEvent.click(screen.getByRole("button", { name: nut }));
    expect(screen.queryByRole("textbox", { name: "Số lượng Hộp chung của DH-2" })).not.toBeInTheDocument();
    expect(screen.getByText("Đơn DH-1 ghi nơi giao khác: 99 Kho khách")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Dùng nơi của DH-1" }));
    expect(screen.getByRole("textbox", { name: "Người nhận" })).toHaveValue("Chị Lan");
    expect(screen.queryByText(/ghi nơi giao khác/)).not.toBeInTheDocument();
  });

  it("phiếu một đơn mà người lập tự gõ địa chỉ khác thì không báo", async () => {
    goi.hangCuaDon.mockImplementation(haiNoi(65));
    mo();
    await layHaiDon();
    await userEvent.click(screen.getByRole("button", { name: "Bỏ dòng Hộp chung của DH-2" }));
    const o = screen.getByRole("textbox", { name: "Địa chỉ giao" });
    await userEvent.clear(o);
    await userEvent.type(o, "Cổng sau");
    expect(screen.queryByText(/ghi nơi giao khác/)).not.toBeInTheDocument();
  });

  it("tải phiếu nháp để sửa hỏng thì có câu lỗi và nút Thử lại", async () => {
    goi.chiTiet.mockRejectedValue(new ApiError("Máy chủ bận.", 500));
    mo(9);
    expect(await screen.findByRole("alert")).toHaveTextContent("Máy chủ bận.");
    expect(screen.getByRole("button", { name: "Thử lại" })).toBeInTheDocument();
  });
});

describe("NganLapPhieu ở bản cài giao_hang_hp", () => {
  it("không có ô Biển số xe gõ tay: biển số đi theo xe đã chọn", async () => {
    render(
      <PermissionsProvider caps={buildCapabilities([])} phanHeTat={new Set()}>
        <NganLapPhieu id={null} donId={1} onDong={onDong} onXong={onXong} />
      </PermissionsProvider>,
    );
    await screen.findByRole("textbox", { name: "Số lượng Hộp chung của DH-1" });
    expect(screen.getByRole("radio", { name: "Giao nội bộ" })).toBeInTheDocument();
    expect(screen.queryByText("Biển số xe")).not.toBeInTheDocument();
  });
});
