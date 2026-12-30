// "Các lần ghi": xem và sửa số TỪNG NGƯỜI (17/12/2026, chỉ In Hà Phương).
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { SxBatch } from "../../api/client";
import { CacLanGhi } from "./CacLanGhi";
import type { HanhDongXuong } from "./useHanhDongXuong";

const nguoiGhi = vi.fn();
vi.mock("../../api/sanXuatXuong", () => ({ sxxApi: { nguoiGhi: (...a: unknown[]) => nguoiGhi(...a) } }));
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));

const lan = (over: Partial<SxBatch> = {}) => ({
  id: 5, bat_dau: "2026-01-10T08:00:00", ngay_lam: "2026-01-10", tong: 767, tot: 750, hong: 17, ghi_chu: "tờ 2",
  nguoi_nhap: "Kế toán", version: 3, don_vi: "to",
  nguoi_tham_gia: [
    { employee_id: 1, ho_ten: "Nguyễn Văn An", so_luong: 400, hong: 5, ma: "NV1", to_ten: "Tổ cán" },
    { employee_id: 2, ho_ten: "Đỗ Thị Hoa", so_luong: 350, hong: 12, ma: "NV2", to_ten: "Tổ dán", la_ho_tro: true },
  ],
  ...over,
}) as SxBatch;
const CU = lan({ id: 4, tot: 100, hong: 0, ghi_chu: null, nguoi_tham_gia: [{ employee_id: 1, ho_ten: "Nguyễn Văn An" }] });

const suaLanGhi = vi.fn();
const hd = { busy: false, suaLanGhi } as unknown as HanhDongXuong;
const dung = (over: { ds?: SxBatch[]; duocSua?: boolean; tungNguoi?: boolean; conGhi?: number | null } = {}) => render(
  <CacLanGhi lan={over.ds ?? [lan(), CU]} rong congViecId={9} donVi="to" donViTinhLenh="cuốn" hd={hd}
    conGhi={over.conGhi === undefined ? 100 : over.conGhi} duocSua={over.duocSua ?? true} tungNguoi={over.tungNguoi ?? true} />,
);
const o = (ten: string, cot: "Sản lượng" | "Lỗi") => screen.getByRole("textbox", { name: `${cot} của ${ten}` });
const dongLan = () => screen.getByRole("button", { name: /^10\/01/ });
const cacO = (testid: string) => [...screen.getByTestId(testid).children].map((c) => c.textContent);
const moSua = async () => {
  await userEvent.click(dongLan());
  await userEvent.click(screen.getByRole("button", { name: "Sửa" }));
};

beforeEach(() => {
  suaLanGhi.mockReset();
  suaLanGhi.mockResolvedValue({ ok: true });
  nguoiGhi.mockReset();
  nguoiGhi.mockResolvedValue({ co_to: true, nguoi: [
    { employee_id: 3, ma: "NV3", ho_ten: "Trần Thị Bình", to_ten: "Tổ cán", san: true, to_khac: false, nghi: null },
  ] });
});

describe("Các lần ghi theo từng người", () => {
  it("lần ghi cũ không có số từng người thì không bấm mở được; bấm dòng bung đúng số từng người và tổ khác", async () => {
    dung();
    expect(screen.getAllByRole("button")).toHaveLength(1);
    const nut = dongLan();
    expect(nut).toHaveAttribute("aria-expanded", "false");
    expect(within(nut).getByText("tờ 2")).toBeTruthy();
    await userEvent.click(nut);
    expect(nut).toHaveAttribute("aria-expanded", "true");
    const an = screen.getByText("Nguyễn Văn An").closest(".sxx-h") as HTMLElement;
    expect(an.textContent).toBe("Nguyễn Văn An4005");
    const hoa = screen.getByText("Đỗ Thị Hoa").closest(".sxx-h") as HTMLElement;
    expect(hoa.textContent).toBe("Đỗ Thị HoaTổ dán35012");
    expect(within(an).queryByRole("textbox")).toBeNull();
    expect(screen.getByText("Kế toán nhập 10/01 08:00")).toBeTruthy();
    await userEvent.click(nut);
    expect(screen.queryByText("Nguyễn Văn An")).toBeNull();
  });

  it("đầu bảng là Sản lượng, Lỗi; dòng Tổng chỉ có từ lần ghi thứ hai", () => {
    const r = dung();
    expect(screen.getByLabelText("Các lần ghi").textContent).toContain("Sản lượng");
    expect(cacO("sxx-lan-tong")).toEqual(["Tổng", "850", "17"]);
    r.unmount();
    dung({ ds: [lan()] });
    expect(screen.queryByTestId("sxx-lan-tong")).toBeNull();
  });

  it("Gửi nhập kho (children) nằm dưới dòng Tổng", () => {
    render(
      <CacLanGhi lan={[lan(), CU]} rong congViecId={9} donVi="to" hd={hd} conGhi={null} duocSua tungNguoi>
        <button type="button">Gửi nhập kho 850</button>
      </CacLanGhi>,
    );
    const tong = screen.getByTestId("sxx-lan-tong");
    expect(tong.nextElementSibling?.textContent).toBe("Gửi nhập kho 850");
  });

  it("không có quyền thì không có nút Sửa", async () => {
    dung({ duocSua: false });
    await userEvent.click(dongLan());
    expect(screen.queryByRole("button", { name: "Sửa" })).toBeNull();
  });

  it("thiếu số hỏng của một người thì không cho Sửa", async () => {
    dung({ ds: [lan({ nguoi_tham_gia: [{ employee_id: 1, ho_ten: "An", so_luong: 1 }] })] });
    await userEvent.click(dongLan());
    expect(screen.queryByRole("button", { name: "Sửa" })).toBeNull();
  });

  it("Sửa điền sẵn, đổi số thì Tổng đổi, Lưu gửi đúng và quay về xem", async () => {
    dung();
    await moSua();
    expect(o("Nguyễn Văn An", "Sản lượng")).toHaveValue("400");
    expect(o("Đỗ Thị Hoa", "Lỗi")).toHaveValue("12");
    await userEvent.clear(o("Nguyễn Văn An", "Sản lượng"));
    await userEvent.type(o("Nguyễn Văn An", "Sản lượng"), "410");
    // Dòng của lần ghi và dòng Tổng đổi theo tay gõ.
    expect(dongLan().children[1].textContent).toBe("760");
    expect(cacO("sxx-lan-tong")).toEqual(["Tổng", "860", "17"]);
    await userEvent.click(screen.getByRole("button", { name: "Lưu" }));
    expect(suaLanGhi).toHaveBeenCalledWith(5, {
      tot: 760, hong: 17, so_luong_nguoi: { 1: 410, 2: 350 }, hong_nguoi: { 1: 5, 2: 12 }, expected_version: 3,
    });
    await waitFor(() => expect(screen.queryByRole("textbox")).toBeNull());
  });

  it("thêm người vào lần ghi", async () => {
    dung();
    await moSua();
    await waitFor(() => expect(nguoiGhi).toHaveBeenCalledWith("t", 9, "2026-01-10"));
    await userEvent.click(screen.getByRole("button", { name: "Thêm người" }));
    await userEvent.click(await screen.findByRole("option", { name: /Trần Thị Bình/ }));
    await userEvent.keyboard("20");
    await userEvent.click(screen.getByRole("button", { name: "Lưu" }));
    expect(suaLanGhi.mock.calls[0][1].so_luong_nguoi).toEqual({ 1: 400, 2: 350, 3: 20 });
  });

  it("người thêm trùng tên người đã có trong lần ghi thì hộp kèm mã", async () => {
    nguoiGhi.mockResolvedValue({ co_to: true, nguoi: [
      { employee_id: 8, ma: "NV8", ho_ten: "Nguyễn Văn An", to_ten: "Tổ cán", san: true, to_khac: false, nghi: null },
    ] });
    dung();
    await moSua();
    await userEvent.click(screen.getByRole("button", { name: "Thêm người" }));
    expect((await screen.findByRole("option", { name: /Nguyễn Văn An/ })).textContent).toContain("NV8");
  });

  it("vượt trần (còn ghi được cộng Sản lượng cũ) thì khoá Lưu; không trần thì không chặn", async () => {
    const r = dung({ conGhi: 100 });
    await moSua();
    await userEvent.clear(o("Nguyễn Văn An", "Sản lượng"));
    await userEvent.type(o("Nguyễn Văn An", "Sản lượng"), "501");
    expect(screen.getByRole("alert").textContent).toBe("Vượt 1 to");
    expect(dongLan().querySelector(".do")?.textContent).toBe("851");
    expect(screen.getByRole("button", { name: "Lưu" })).toBeDisabled();
    r.unmount();
    dung({ conGhi: null });
    await moSua();
    await userEvent.type(o("Nguyễn Văn An", "Sản lượng"), "999999");
    expect(screen.getByRole("button", { name: "Lưu" })).toBeEnabled();
  });

  it("Hủy trả về như cũ", async () => {
    dung();
    await moSua();
    await userEvent.type(o("Nguyễn Văn An", "Sản lượng"), "1");
    await userEvent.click(screen.getByRole("button", { name: "Hủy" }));
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(dongLan()).toHaveFocus();
    expect(screen.getByText("Nguyễn Văn An").closest(".sxx-h")?.textContent).toContain("400");
    expect(suaLanGhi).not.toHaveBeenCalled();
  });

  it("Enter đi ngang tới nút Lưu, Esc thoát khỏi form sửa", async () => {
    dung();
    await moSua();
    await userEvent.click(o("Nguyễn Văn An", "Sản lượng"));
    await userEvent.keyboard("{Enter}");
    expect(o("Nguyễn Văn An", "Lỗi")).toHaveFocus();
    await userEvent.keyboard("{Enter}{Enter}{Enter}");
    expect(screen.getByRole("button", { name: "Lưu" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(suaLanGhi).not.toHaveBeenCalled();
    expect(dongLan()).toHaveFocus();
  });

  it("lỗi máy chủ hiện nguyên văn, vẫn đang sửa", async () => {
    suaLanGhi.mockResolvedValue({ loi: "Kỳ lương tháng này đã chốt." });
    dung();
    await moSua();
    await userEvent.click(screen.getByRole("button", { name: "Lưu" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Kỳ lương tháng này đã chốt.");
    expect(o("Nguyễn Văn An", "Sản lượng")).toHaveValue("400");
  });

  // Người khác sửa cùng lần ghi trong lúc form đang mở: danh sách nạp lại mang version 4. Form mà gửi
  // version 4 kèm số chụp từ bản 3 thì máy chủ nhận, số của người kia mất không ai hay.
  const banMoi = lan({ version: 4, nguoi_tham_gia: [
    { employee_id: 1, ho_ten: "Nguyễn Văn An", so_luong: 400, hong: 5, ma: "NV1", to_ten: "Tổ cán" },
    { employee_id: 2, ho_ten: "Đỗ Thị Hoa", so_luong: 41, hong: 12, ma: "NV2", to_ten: "Tổ dán", la_ho_tro: true },
  ] });
  const napLai = (r: ReturnType<typeof dung>) => r.rerender(
    <CacLanGhi lan={[banMoi, CU]} rong congViecId={9} donVi="to" donViTinhLenh="cuốn" hd={hd}
      conGhi={100} duocSua tungNguoi />,
  );

  it("đang sửa mà danh sách nạp lại thì vẫn gửi version lúc mở; máy chủ từ chối thì số đang gõ còn", async () => {
    suaLanGhi.mockResolvedValue({ loi: "Lần ghi này vừa được người khác sửa." });
    const r = dung();
    await moSua();
    await userEvent.clear(o("Nguyễn Văn An", "Sản lượng"));
    await userEvent.type(o("Nguyễn Văn An", "Sản lượng"), "410");
    napLai(r);
    expect(o("Đỗ Thị Hoa", "Sản lượng")).toHaveValue("350");
    await userEvent.click(screen.getByRole("button", { name: "Lưu" }));
    expect(suaLanGhi.mock.calls[0][1].expected_version).toBe(3);
    expect((await screen.findByRole("alert")).textContent).toBe("Lần ghi này vừa được người khác sửa.");
    expect(o("Nguyễn Văn An", "Sản lượng")).toHaveValue("410");
  });

  it("Hủy rồi Sửa lại thì lấy số và version mới", async () => {
    const r = dung();
    await moSua();
    napLai(r);
    await userEvent.click(screen.getByRole("button", { name: "Hủy" }));
    await userEvent.click(screen.getByRole("button", { name: "Sửa" }));
    expect(o("Đỗ Thị Hoa", "Sản lượng")).toHaveValue("41");
    await userEvent.click(screen.getByRole("button", { name: "Lưu" }));
    expect(suaLanGhi.mock.calls[0][1].expected_version).toBe(4);
  });

  it("cờ tắt: dòng lần ghi không đổi", () => {
    const r = dung({ tungNguoi: false });
    expect(screen.queryByRole("button")).toBeNull();
    expect(r.container.querySelector(".sxx-lan")?.className).toBe("sxx-lan sxx-lan--rong");
    expect(r.container.querySelector(".sxx-lan__dong")?.children).toHaveLength(5);
  });
});
