/** Ngăn ghi hóa đơn mua một màn: chọn nhà cung cấp là có bảng hàng tích sẵn. Ba số của thẻ tổng chỉ thành ô gõ
 *  khi bấm "Hóa đơn giấy ghi khác"; ô chưa sửa theo số máy cộng, ô đã xoá trắng thì báo thiếu ngay tại ô và chưa ghi, gõ 0 vẫn là 0, gõ khác
 *  thì báo chênh và Lệch nhưng vẫn ghi được; mở sửa hóa đơn đang lệch thì ô gõ mở sẵn. */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { dongChuaGhiMau, hoaDonMuaMau } from "./mauHoaDonMua";

const goi = vi.hoisted(() => ({ dongChuaGhi: vi.fn(), tao: vi.fn(), sua: vi.fn() }));

vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test" }) }));
vi.mock("../../../api/client", async (goc) => ({
  ...(await goc<typeof import("../../../api/client")>()),
  api: { hoaDonMua: goi, mucThuChi: { list: vi.fn().mockResolvedValue({ items: [] }) }, suppliers: { list: vi.fn() } },
  authed: vi.fn((url: string) => Promise.resolve(url.endsWith("/tram")
    ? { items: [{ ma: "to", nhan: "Tờ", nhan_ngan: "tờ" }] }
    : { items: [{ ma: "cai", ten: "cái" }, { ma: "kg", ten: "kg" }] })),
}));

import { NganGhi } from "./NganGhi";

const NCC = { id: 5, name: "Công ty Giấy Hồng Hà" };
const giayIn = "Giấy Couche 150gsm đợt 1 của PMH-0009";
const nep = "Nẹp lịch đợt 2 của PMH-0009";
const hang2 = () => dongChuaGhiMau({
  purchase_delivery_line_id: 72, delivery_id: 32, dot_seq: 2, item_name: "Nẹp lịch", unit: "cai", so_nhan: 500, con_lai: 500,
  don_gia: 1_000, tien_truoc_thue_goi_y: 500_000, tien_thue_goi_y: 50_000, thanh_tien_goi_y: 550_000,
});

beforeEach(() => {
  goi.dongChuaGhi.mockReset();
  goi.tao.mockReset();
  goi.sua.mockReset();
  goi.dongChuaGhi.mockResolvedValue([dongChuaGhiMau(), hang2()]);
  goi.tao.mockResolvedValue(hoaDonMuaMau());
  goi.sua.mockResolvedValue(hoaDonMuaMau());
});

async function mo(u: ReturnType<typeof userEvent.setup>) {
  render(<NganGhi nccSan={NCC} onDong={() => {}} onDaGhi={() => {}} />);
  await screen.findByRole("checkbox", { name: giayIn });
  expect(goi.dongChuaGhi).toHaveBeenCalledWith("token-test", { supplier_id: 5, bo_qua_hoa_don_id: null });
  return u;
}
const o = (ten: string) => screen.getByRole("textbox", { name: `${ten} trên hóa đơn giấy` });
const the = () => within(screen.getByRole("region", { name: "Tổng tiền" }));
const lech = () => the().queryByText("Lệch");
const moO = (u: ReturnType<typeof userEvent.setup>) => u.click(screen.getByRole("button", { name: "Hóa đơn giấy ghi khác" }));
const khongCoO = () => expect(screen.queryByRole("textbox", { name: /trên hóa đơn giấy/ })).not.toBeInTheDocument();
async function go(u: ReturnType<typeof userEvent.setup>, ten: string, so: string) {
  await u.clear(o(ten));
  await u.type(o(ten), so);
}
async function dienVaGhi(u: ReturnType<typeof userEvent.setup>) {
  await u.type(screen.getByLabelText(/Số hóa đơn/, { selector: "input" }), "0000123");
  await u.type(screen.getByRole("textbox", { name: "Ngày hóa đơn" }), "01/12/2026{Enter}");
  await u.click(screen.getByRole("button", { name: /^(Ghi hóa đơn mua|Lưu)$/ }));
}

describe("NganGhi hóa đơn mua", () => {
  it("mở từ việc: chỉ tích dòng của đợt đó, khoá nhà cung cấp, bày dải việc và nút ở chân", async () => {
    render(<NganGhi nccSan={NCC} dotSan={32} dauPhieu={<p>dải việc</p>} nutTra={<button type="button">Trả lại việc</button>}
      onDong={() => {}} onDaGhi={() => {}} />);
    expect(await screen.findByRole("checkbox", { name: nep })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: giayIn })).not.toBeChecked();
    expect(screen.getByText("dải việc")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Trả lại việc" })).toBeInTheDocument();
    // Khoá thì là chữ thường: không nút, không mũi tên mở danh sách.
    expect(screen.queryByRole("button", { name: /Hồng Hà/ })).toBeNull();
    expect(screen.getByText(NCC.name)).toBeInTheDocument();
  });

  it("một màn: mọi dòng tích sẵn, đơn vị hiện tên, không dải bước, chưa gõ gì thì không Lệch", async () => {
    await mo(userEvent.setup());
    expect(screen.getByRole("checkbox", { name: giayIn })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: nep })).toBeChecked();
    expect(await screen.findByText("cái")).toBeInTheDocument();
    expect(screen.queryByText("cai")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Tiếp|Quay lại/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/^Còn /)).not.toBeInTheDocument();
    expect(lech()).not.toBeInTheDocument();
    khongCoO();
    expect(the().getByText("10.500.000")).toBeInTheDocument();
    expect(the().getByText("11.550.000")).toBeInTheDocument();
  });

  it("không mở ô gõ: gửi đúng số máy cộng; bỏ một đợt thì hàng thu lại và không gửi", async () => {
    const u = await mo(userEvent.setup());
    await u.click(screen.getByRole("checkbox", { name: "Cả đợt 2 của PMH-0009" }));
    expect(screen.queryByRole("checkbox", { name: nep })).not.toBeInTheDocument();
    expect(screen.getByText("chưa đưa vào")).toBeInTheDocument();
    await dienVaGhi(u);
    await waitFor(() => expect(goi.tao).toHaveBeenCalled());
    expect(goi.tao.mock.calls[0][1]).toMatchObject({
      tien_truoc_thue_go: 10_000_000, tien_thue_go: 1_000_000, tong_go: 11_000_000,
      lines: [{ kind: "hang", purchase_delivery_line_id: 71, qty: 1000 }],
    });
  });

  it("bỏ một mặt hàng: dòng còn đó, không ô gõ; tích lại giữ số đã sửa", async () => {
    const u = await mo(userEvent.setup());
    const ten = `Số lượng ${giayIn}`;
    await u.clear(screen.getByRole("textbox", { name: ten }));
    await u.type(screen.getByRole("textbox", { name: ten }), "400");
    expect(screen.getByText("Còn 1.000")).toBeInTheDocument();
    await u.click(screen.getByRole("checkbox", { name: giayIn }));
    expect(screen.queryByRole("textbox", { name: ten })).not.toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: giayIn })).not.toBeChecked();
    await u.click(screen.getByRole("checkbox", { name: giayIn }));
    expect(screen.getByRole("textbox", { name: ten })).toHaveValue("400");
  });

  it("gõ quá số còn lại thì báo ngay tại dòng", async () => {
    const u = await mo(userEvent.setup());
    await u.type(screen.getByRole("textbox", { name: `Số lượng ${giayIn}` }), "1");
    expect(screen.getByText("Chỉ còn ghi được 1.000.")).toBeInTheDocument();
  });

  it("bấm mở: ba ô mang số thật, con trỏ ở ô đầu; ô chưa sửa theo số lượng hàng", async () => {
    const u = await mo(userEvent.setup());
    await moO(u);
    await waitFor(() => expect(o("Tiền trước thuế")).toHaveFocus());
    expect(o("Tiền trước thuế")).toHaveValue("10.500.000");
    expect(o("Tổng thanh toán")).toHaveValue("11.550.000");
    await u.click(screen.getByRole("checkbox", { name: nep }));
    expect(o("Tiền trước thuế")).toHaveValue("10.000.000");
    expect(o("Tổng thanh toán")).toHaveValue("11.000.000");
    expect(lech()).not.toBeInTheDocument();
  });

  const THIEU = {
    "Tiền trước thuế": "Nhập tiền trước thuế trên hóa đơn.",
    "Tiền thuế GTGT": "Nhập tiền thuế trên hóa đơn, không có thì gõ 0.",
    "Tổng thanh toán": "Nhập tổng thanh toán trên hóa đơn.",
  } as const;

  it.each(Object.entries(THIEU))("xoá trắng ô %s: ở nguyên ô trống, báo tại ô, bấm ghi hay Enter đều chưa gửi", async (ten, cau) => {
    const u = await mo(userEvent.setup());
    await moO(u);
    await u.clear(o(ten));
    await u.tab();
    expect(o(ten)).toHaveValue("");
    expect(o(ten)).toHaveAttribute("aria-invalid", "true");
    expect(the().getByText(cau)).toBeInTheDocument();
    await dienVaGhi(u);
    await waitFor(() => expect(o(ten)).toHaveFocus());
    await u.keyboard("{Enter}");
    expect(goi.tao).not.toHaveBeenCalled();
  });

  it("xoá cả ba ô: ba câu báo, con trỏ về ô đầu; lấy theo số máy cộng thì ghi được", async () => {
    const u = await mo(userEvent.setup());
    await moO(u);
    for (const ten of Object.keys(THIEU)) await u.clear(o(ten));
    for (const cau of Object.values(THIEU)) expect(the().getByText(cau)).toBeInTheDocument();
    await dienVaGhi(u);
    await waitFor(() => expect(o("Tiền trước thuế")).toHaveFocus());
    expect(goi.tao).not.toHaveBeenCalled();
    await u.click(screen.getByRole("button", { name: "Lấy theo số máy cộng" }));
    await u.click(screen.getByRole("button", { name: "Ghi hóa đơn mua" }));
    await waitFor(() => expect(goi.tao).toHaveBeenCalled());
    expect(goi.tao.mock.calls[0][1]).toMatchObject({
      tien_truoc_thue_go: 10_500_000, tien_thue_go: 1_050_000, tong_go: 11_550_000,
    });
  });

  it("gõ 0 vẫn là 0 và gửi 0", async () => {
    const u = await mo(userEvent.setup());
    await moO(u);
    await go(u, "Tiền thuế GTGT", "0");
    await u.tab();
    expect(o("Tiền thuế GTGT")).toHaveValue("0");
    expect(screen.getAllByText("Thấp hơn 1.050.000")).toHaveLength(2);
    expect(o("Tổng thanh toán")).toHaveValue("10.500.000");
    expect(lech()).toBeInTheDocument();
    await dienVaGhi(u);
    await waitFor(() => expect(goi.tao).toHaveBeenCalled());
    expect(goi.tao.mock.calls[0][1]).toMatchObject({ tien_thue_go: 0, tong_go: 10_500_000 });
  });

  it("gõ tổng khác máy: báo số máy và chênh, hiện Lệch, vẫn ghi được", async () => {
    const u = await mo(userEvent.setup());
    await moO(u);
    await go(u, "Tổng thanh toán", "11551600");
    expect(the().getByText("Máy cộng 11.550.000")).toBeInTheDocument();
    expect(the().getByText("Cao hơn 1.600")).toBeInTheDocument();
    expect(lech()).toBeInTheDocument();
    await dienVaGhi(u);
    await waitFor(() => expect(goi.tao).toHaveBeenCalled());
    expect(goi.tao.mock.calls[0][1]).toMatchObject({ tien_truoc_thue_go: 10_500_000, tong_go: 11_551_600 });
  });

  it("lấy theo số máy cộng: trả cả ba về số máy và đóng ô gõ", async () => {
    const u = await mo(userEvent.setup());
    await moO(u);
    await go(u, "Tổng thanh toán", "11551600");
    await u.click(screen.getByRole("button", { name: "Lấy theo số máy cộng" }));
    khongCoO();
    expect(the().getByText("11.550.000")).toBeInTheDocument();
    expect(lech()).not.toBeInTheDocument();
  });

  it("chưa có số hóa đơn: báo lỗi tại ô, con trỏ nhảy tới đó, chưa gọi máy chủ", async () => {
    const u = await mo(userEvent.setup());
    await u.click(screen.getByRole("button", { name: "Ghi hóa đơn mua" }));
    expect(await screen.findByText("Nhập số hóa đơn.")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText(/Số hóa đơn/, { selector: "input" })).toHaveFocus());
    expect(goi.tao).not.toHaveBeenCalled();
  });

  const daGhi = {
    id: 1, kind: "hang" as const, purchase_delivery_line_id: 71, purchase_request_id: 9, phieu_ma: "PMH-0009",
    delivery_id: 31, dot_seq: 1, delivery_date: "2026-12-01", item_name: "Giấy Couche 150gsm", unit: "kg", so_nhan: 1000,
    qty: 1000, don_gia: 10_000, vat_pct: 10, tien_truoc_thue: 10_000_000, tien_thue: 1_000_000, thanh_tien: 11_000_000,
    dien_giai: null, muc_thu_chi_id: null,
  };

  it("sửa hóa đơn không lệch: ô gõ đóng, dòng ngoài hóa đơn hiện nhưng không tích", async () => {
    render(<NganGhi sua={hoaDonMuaMau({ lines: [daGhi] as never })} onDong={() => {}} onDaGhi={() => {}} />);
    expect(await screen.findByRole("checkbox", { name: giayIn })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: nep })).not.toBeChecked();
    khongCoO();
    expect(lech()).not.toBeInTheDocument();
  });

  it("đang sửa mà xoá trắng một ô: báo tại ô, chưa lưu", async () => {
    const u = userEvent.setup();
    const hd = hoaDonMuaMau({ lines: [daGhi] as never, tong_go: 11_001_600, lech: true });
    render(<NganGhi sua={hd} onDong={() => {}} onDaGhi={() => {}} />);
    await screen.findByRole("checkbox", { name: giayIn });
    await u.clear(o("Tổng thanh toán"));
    await u.click(screen.getByRole("button", { name: "Lưu" }));
    expect(the().getByText("Nhập tổng thanh toán trên hóa đơn.")).toBeInTheDocument();
    expect(goi.sua).not.toHaveBeenCalled();
  });

  it("sửa hóa đơn lệch: ô gõ mở sẵn với số đã lưu, lưu giữ nguyên số đó", async () => {
    const u = userEvent.setup();
    const hd = hoaDonMuaMau({ lines: [daGhi] as never, tong_go: 11_001_600, lech: true });
    render(<NganGhi sua={hd} onDong={() => {}} onDaGhi={() => {}} />);
    await screen.findByRole("checkbox", { name: giayIn });
    expect(o("Tiền trước thuế")).toHaveValue("10.000.000");
    expect(o("Tổng thanh toán")).toHaveValue("11.001.600");
    expect(screen.getByText("Cao hơn 1.600")).toBeInTheDocument();
    expect(lech()).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: "Lưu" }));
    await waitFor(() => expect(goi.sua).toHaveBeenCalled());
    expect(goi.sua.mock.calls[0][2]).toMatchObject({ tien_truoc_thue_go: 10_000_000, tong_go: 11_001_600 });
  });
});
