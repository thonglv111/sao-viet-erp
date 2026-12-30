/** Ngăn ghi một màn: chọn khách là có hàng; bỏ tích lượt thì hàng thu lại; ghi gửi đúng dòng đang thấy. */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { luotMau } from "./mauHoaDonBan";

const goi = vi.hoisted(() => ({ luotChuaGhi: vi.fn(), tao: vi.fn() }));

vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test" }) }));
vi.mock("../../../api/client", async (goc) => ({
  ...(await goc<typeof import("../../../api/client")>()),
  api: { hoaDonBan: goi },
}));

import { NganGhi } from "./NganGhi";

const KHACH = { id: 12, name: "Thực phẩm An Phát" };

beforeEach(() => {
  goi.tao.mockReset();
  goi.luotChuaGhi.mockReset();
  goi.luotChuaGhi.mockResolvedValue([luotMau()]);
});

describe("NganGhi", () => {
  it("chọn khách là có hàng của mọi lượt đã tích sẵn; để trống số hóa đơn thì có câu bán không hóa đơn", async () => {
    render(<NganGhi khachSan={KHACH} onDong={() => {}} onDaGhi={() => {}} />);
    const o = await screen.findByRole("checkbox", { name: "Lượt GH-0005" });
    expect(goi.luotChuaGhi).toHaveBeenCalledWith("token-test", 12, undefined);
    expect(o).toBeChecked();
    expect(screen.getByRole("table", { name: "Dòng hàng của chứng từ" })).toHaveTextContent("Hộp carton 3 lớp");
    expect(screen.getByRole("note")).toHaveTextContent("bán không hóa đơn");
  });

  it("mở từ phiếu giao hàng: gửi id phiếu, chỉ tích lượt của phiếu, hiện số phiếu thay mã lượt", async () => {
    goi.luotChuaGhi.mockResolvedValue([
      luotMau({ cua_phieu: true, phieu_giao_hang_ma: "PGH0007" }),
      luotMau({ luot_id: 6, ma: "GH-0006", cua_phieu: false }),
    ]);
    render(<NganGhi khachSan={KHACH} phieuGiaoHangId={7} onDong={() => {}} onDaGhi={() => {}} />);
    expect(await screen.findByRole("checkbox", { name: "Lượt PGH0007" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Lượt GH-0006" })).not.toBeChecked();
    expect(screen.queryByRole("checkbox", { name: "Lượt GH-0005" })).toBeNull();
    expect(goi.luotChuaGhi).toHaveBeenCalledWith("token-test", 12, 7);
  });

  it("bỏ tích lượt thì hàng thu lại, không ghi được; tích lại giữ số đã sửa", async () => {
    const u = userEvent.setup();
    render(<NganGhi khachSan={KHACH} onDong={() => {}} onDaGhi={() => {}} />);
    const o = await screen.findByRole("checkbox", { name: "Lượt GH-0005" });
    const sl = screen.getByRole("textbox", { name: /Số lượng Hộp carton/ });
    await u.clear(sl);
    await u.type(sl, "7");
    await u.click(o);
    expect(screen.getByRole("table", { name: "Dòng hàng của chứng từ" })).toHaveTextContent("chưa đưa vào");
    expect(screen.queryByRole("textbox", { name: /Số lượng Hộp carton/ })).toBeNull();
    expect(screen.getByRole("button", { name: "Ghi chứng từ" })).toBeDisabled();
    await u.click(o);
    expect(screen.getByRole("textbox", { name: /Số lượng Hộp carton/ })).toHaveValue("7");
  });

  it("ghi: gửi dòng hàng của lượt đã tích kèm dòng khác", async () => {
    goi.tao.mockResolvedValue({ id: 1 });
    const daGhi = vi.fn();
    const u = userEvent.setup();
    render(<NganGhi khachSan={KHACH} onDong={() => {}} onDaGhi={daGhi} />);
    await u.click(await screen.findByRole("button", { name: "Thêm dòng khác" }));
    await u.type(screen.getByRole("textbox", { name: "Diễn giải dòng khác" }), "Cước giao hàng");
    await u.type(screen.getByRole("textbox", { name: "Số tiền trước thuế của dòng khác" }), "350000");
    await u.click(screen.getByRole("button", { name: "Ghi chứng từ" }));
    await waitFor(() => expect(daGhi).toHaveBeenCalled());
    const than = goi.tao.mock.calls[0][1];
    expect(than.lines.map((d: { kind: string }) => d.kind)).toEqual(["hang", "khac"]);
    expect(than.lines[1]).toMatchObject({ dien_giai: "Cước giao hàng", tien_truoc_thue: 350000 });
  });
});
