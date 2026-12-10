/** Ngăn chi tiết Hóa đơn bán: mở ngăn chỉ một lời gọi chi tiết (liên kết do máy chủ trả sẵn, không dò danh sách
 *  hay chi tiết từng chứng từ khác), bấm liên kết thì chuyển ngăn sang đúng chứng từ đó. */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { hoaDonMau } from "./mauHoaDonBan";

const goi = vi.hoisted(() => ({ danhSach: vi.fn(), chiTiet: vi.fn() }));

vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test" }) }));
vi.mock("../../../api/client", async (goc) => ({
  ...(await goc<typeof import("../../../api/client")>()),
  api: { hoaDonBan: goi },
}));

import { NganChiTiet } from "./NganChiTiet";

const QUYEN = { sua: true, huy: true, tao: true };

function moNgan(dau: ReturnType<typeof hoaDonMau>, chuyenSang = vi.fn()) {
  render(
    <NganChiTiet dau={dau} eventTick={0} quyen={QUYEN} onDong={vi.fn()} onDoi={vi.fn()} chuyenSang={chuyenSang} />,
  );
  return chuyenSang;
}

beforeEach(() => {
  Object.values(goi).forEach((f) => f.mockReset());
});

describe("NganChiTiet liên kết", () => {
  it("mở ngăn chỉ gọi chi tiết một lần và hiện Bị thay thế bởi", async () => {
    const goc = hoaDonMau({
      id: 5, status: "replaced", thay_boi_id: 9,
      thay_boi: { id: 9, ma: "HDB00009", so: "C26TAA 0000009", ngay_chung_tu: "2026-12-03" },
    });
    goi.chiTiet.mockResolvedValue(goc);
    const chuyenSang = moNgan(hoaDonMau({ id: 5, status: "replaced" }));
    await screen.findByText("Bị thay thế bởi");
    expect(goi.chiTiet).toHaveBeenCalledTimes(1);
    expect(goi.chiTiet).toHaveBeenCalledWith("token-test", 5);
    expect(goi.danhSach).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: /HDB00009\s+số\s+C26TAA 0000009/ }));
    expect(chuyenSang).toHaveBeenCalledTimes(1);
    expect(chuyenSang.mock.calls[0][0]).toMatchObject({ id: 9, ngay_chung_tu: "2026-12-03" });
  });

  it("chứng từ thay thế hiện Thay cho, gốc hiện Điều chỉnh, chứng từ điều chỉnh hiện Điều chỉnh cho", async () => {
    goi.chiTiet.mockResolvedValue(hoaDonMau({
      id: 7, loai: "thay_the",
      thay_cho: [{ id: 3, ma: "HDB00003", so: "C26TAA 0000003", ngay_chung_tu: "2026-12-01" }],
      dieu_chinh: [
        { id: 11, ma: "HDB00011", so: "Không số", ngay_chung_tu: "2026-12-04", status: "issued", tong: -200_000 },
        { id: 12, ma: "HDB00012", so: "C26TDC 0000012", ngay_chung_tu: "2026-12-04", status: "cancelled", tong: -100_000 },
      ],
      dieu_chinh_cho: [{ id: 2, ma: "HDB00002", so: "C26TAA 0000002", ngay_chung_tu: "2026-12-01" }],
    }));
    const chuyenSang = moNgan(hoaDonMau({ id: 7, loai: "thay_the" }));
    await screen.findByText("Thay cho");
    const khung = within(screen.getByLabelText("Chứng từ liên quan"));
    expect(khung.getByText("Điều chỉnh")).toBeInTheDocument();
    expect(khung.getByText("Điều chỉnh cho")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /HDB00003\s+số\s+C26TAA 0000003/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /HDB00012\s+số\s+C26TDC 0000012/ })).toHaveTextContent("Đã hủy");
    expect(screen.getByRole("button", { name: "HDB00011" })).toBeInTheDocument();
    expect(goi.chiTiet).toHaveBeenCalledTimes(1);
    expect(goi.danhSach).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: /HDB00002\s+số\s+C26TAA 0000002/ }));
    await waitFor(() => expect(chuyenSang).toHaveBeenCalledTimes(1));
    expect(chuyenSang.mock.calls[0][0]).toMatchObject({ id: 2 });
  });

  it("B2: chưa nạp xong chứng từ thì Thay thế và Điều chỉnh khoá, nạp xong thì mở được", async () => {
    let xong: (v: ReturnType<typeof hoaDonMau>) => void = () => {};
    goi.chiTiet.mockReturnValue(new Promise((r) => { xong = r; }));
    goi.danhSach.mockResolvedValue({ items: [], total: 0, page: 1, size: 100, facets: {} });
    moNgan(hoaDonMau({ id: 1 }));
    await userEvent.click(screen.getByRole("button", { name: "Thao tác khác" }));
    expect(screen.getByRole("menuitem", { name: /Thay thế/ })).toBeDisabled();
    expect(screen.getByRole("menuitem", { name: /Điều chỉnh/ })).toBeDisabled();
    expect(screen.getByRole("menuitem", { name: /Hủy chứng từ/ })).toBeEnabled();
    xong(hoaDonMau({ id: 1 }));
    await waitFor(() => expect(screen.getByRole("menuitem", { name: /Thay thế/ })).toBeEnabled());
  });

  it("B1: đang sửa dở mà bấm Esc thì hỏi 'Bỏ phần đang sửa?', không đóng thẳng ngăn", async () => {
    const u = userEvent.setup();
    const onDong = vi.fn();
    goi.chiTiet.mockResolvedValue(hoaDonMau({ id: 1 }));
    render(<NganChiTiet dau={hoaDonMau({ id: 1 })} eventTick={0} quyen={QUYEN} onDong={onDong} onDoi={vi.fn()} />);
    await waitFor(() => expect(goi.chiTiet).toHaveBeenCalled());
    await u.click(await screen.findByRole("button", { name: "Sửa số hóa đơn" }));
    await u.type(screen.getByLabelText("Ghi chú"), "đã gõ dở");
    await u.keyboard("{Escape}");
    expect(await screen.findByText("Bỏ phần đang sửa?")).toBeInTheDocument();
    expect(onDong).not.toHaveBeenCalled();
  });

  it("chứng từ không có liên kết thì không hiện khung Chứng từ liên quan", async () => {
    goi.chiTiet.mockResolvedValue(hoaDonMau({ id: 1 }));
    moNgan(hoaDonMau({ id: 1 }));
    await waitFor(() => expect(goi.chiTiet).toHaveBeenCalledTimes(1));
    expect(screen.queryByLabelText("Chứng từ liên quan")).not.toBeInTheDocument();
    expect(goi.danhSach).not.toHaveBeenCalled();
  });

  it("cảnh báo của lần ghi còn nguyên sau khi ngăn nạp lại chi tiết (lượt nạp lại trả rỗng)", async () => {
    goi.chiTiet.mockResolvedValue(hoaDonMau({ id: 1, canh_bao: [] }));
    moNgan(hoaDonMau({ id: 1, canh_bao: ["Tổng hóa đơn của đơn TM028 vượt tổng đơn."] }));
    await waitFor(() => expect(goi.chiTiet).toHaveBeenCalledTimes(1));
    expect(await screen.findByText("Tổng hóa đơn của đơn TM028 vượt tổng đơn.")).toBeInTheDocument();
  });
});
