import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { thuongMaiApi } from "../../api/thuongMai";
import { TaoDonThuongMai } from "./TaoDonThuongMai";

vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t", user: { id: 1 } }) }));
vi.mock("../../auth/permissions", () => ({ useCan: () => () => true, useTat: () => () => false }));
vi.mock("../ke-toan/phieu-thu/shared/taiKhoanNhan", () => ({
  useTaiKhoanNhan: () => ({ taiKhoan: [], dangTai: false, loiTai: null }),
}));
vi.mock("../../components/ChonKhachHang", () => ({
  OChonKhach: ({ onChange }: { onChange: (k: { id: number; name: string }) => void }) => (
    <>
      <button type="button" onClick={() => onChange({ id: 1, name: "Minh An" })}>Khách một</button>
      <button type="button" onClick={() => onChange({ id: 2, name: "Đông Á" })}>Khách hai</button>
    </>
  ),
  OChonLienHe: () => null,
}));
vi.mock("../giao-hang-hp/ChonCachGiao", async (goc) => ({
  ...(await goc<typeof import("../giao-hang-hp/ChonCachGiao")>()),
  ChonCachGiao: ({ value, onChange }: { value: object; onChange: (v: object) => void }) => (
    <>
      <button type="button" onClick={() => onChange({ ...value, loai: "noi_bo", nguoiGiaoId: "3" })}>Đi giao</button>
      <button type="button" onClick={() => onChange({ ...value, loai: "khong_giao" })}>Tự lấy</button>
      <button type="button" onClick={() => onChange({ ...value, loai: "noi_bo", nguoiGiaoId: "" })}>Chưa chọn người</button>
      <button type="button" onClick={() => onChange({ ...value, loai: "dich_vu", donViVcId: "", tienCuoc: "" })}>Thuê</button>
      <button type="button" onClick={() => onChange({ ...value, loai: "dich_vu", donViVcId: "2", tienCuoc: "" })}>Chọn đơn vị</button>
    </>
  ),
}));

vi.mock("./DonThuongMai", async (goc) => ({
  ...(await goc<typeof import("./DonThuongMai")>()),
  ChonHang: ({ value, onChange }: { value: unknown; onChange: (h: object, dvt: string) => void }) => (value ? null : (
    <button type="button" onClick={() => onChange({ id: 7, ma: "A4", ten: "Giấy A4", don_vi_gia: "bai",
      don_vi_them: null, gia_ban_theo_dvt: { bai: 5000 }, ton_theo_dvt: {} }, "bai")}>Thêm hàng</button>
  )),
}));

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const o = () => screen.queryByRole("textbox", { name: /Địa chỉ giao/ }) as HTMLTextAreaElement | null;
const nut = () => screen.getByRole("button", { name: /chốt/ }) as HTMLButtonElement;

it("địa chỉ giao chỉ hiện khi đi giao, theo khách đến khi người dùng gõ, thiếu thì khóa nút", async () => {
  vi.spyOn(thuongMaiApi, "khoXuat").mockResolvedValue([{ id: 5, ma: "K", ten: "Kho", ghi_so_duoc: true }]);
  vi.spyOn(thuongMaiApi, "noiGiao").mockImplementation(async (_t, id) => ({ dia_chi: id === 1 ? "5 Nguyễn Huệ" : "8 Pasteur" }));
  render(<TaoDonThuongMai onClose={() => {}} onSaved={() => {}} onDoDang={() => {}} />);
  fireEvent.click(screen.getByText("Khách một"));
  fireEvent.click(screen.getByText("Thêm hàng"));
  expect(o()).toBeNull();
  fireEvent.click(await screen.findByText("Đi giao"));
  await waitFor(() => expect(o()?.value).toBe("5 Nguyễn Huệ"));
  fireEvent.click(screen.getByText("Khách hai"));
  await waitFor(() => expect(o()?.value).toBe("8 Pasteur"));
  fireEvent.change(o()!, { target: { value: "" } });
  expect(nut().disabled).toBe(true);
  expect(screen.getByRole("contentinfo").textContent).toContain("Gõ địa chỉ giao");
  fireEvent.change(o()!, { target: { value: "12 Lê Lợi" } });
  expect(nut().disabled).toBe(false);
  // Đổi cách giao qua lại trên cùng khách: chữ đã gõ còn nguyên.
  fireEvent.click(screen.getByText("Tự lấy"));
  expect(o()).toBeNull();
  expect(nut().disabled).toBe(false);
  fireEvent.click(screen.getByText("Đi giao"));
  await new Promise((r) => setTimeout(r, 20));
  expect(o()?.value).toBe("12 Lê Lợi");
  // Đổi khách: địa chỉ gõ cho khách cũ không theo sang khách mới, kể cả khi đang chọn khách tự lấy.
  fireEvent.click(screen.getByText("Khách một"));
  await waitFor(() => expect(o()?.value).toBe("5 Nguyễn Huệ"));
  fireEvent.change(o()!, { target: { value: "gõ cho Minh An" } });
  fireEvent.click(screen.getByText("Tự lấy"));
  fireEvent.click(screen.getByText("Khách hai"));
  fireEvent.click(screen.getByText("Đi giao"));
  await waitFor(() => expect(o()?.value).toBe("8 Pasteur"));
});

it("thiếu ô bắt buộc nào thì nút khóa và chân trang ghi đúng thứ đó, Lưu nháp không đòi", async () => {
  vi.spyOn(thuongMaiApi, "khoXuat").mockResolvedValue([{ id: 5, ma: "K", ten: "Kho", ghi_so_duoc: true }]);
  vi.spyOn(thuongMaiApi, "noiGiao").mockResolvedValue({ dia_chi: "5 Nguyễn Huệ" });
  render(<TaoDonThuongMai onClose={() => {}} onSaved={() => {}} onDoDang={() => {}} />);
  const chan = () => screen.getByRole("contentinfo").textContent;
  // Còn thiếu: chữ phụ xám. Gõ sai: đỏ.
  const thieu = (cau: string, sai = false) => {
    expect(chan()).toContain(cau);
    expect(screen.getByText(cau, { exact: false, selector: ".tdtm__chan span" }).className)
      .toBe(sai ? "tdtm__loi" : "tdtm__nhac");
    expect(nut().disabled).toBe(true);
  };
  thieu("Chọn ít nhất một mặt hàng");
  expect((screen.getByRole("button", { name: "Lưu nháp" }) as HTMLButtonElement).disabled).toBe(false);
  fireEvent.click(await screen.findByText("Thêm hàng"));
  // Theo thứ tự trang: mặt hàng, xuất hàng, khách, thanh toán.
  thieu("Chọn khách hàng cho đơn");
  fireEvent.click(screen.getByText("Chưa chọn người"));
  thieu("Chọn người giao");
  fireEvent.click(screen.getByText("Tự lấy"));
  fireEvent.click(screen.getByText("Khách một"));
  const sl = () => screen.getAllByRole("textbox", { name: "Số lượng" })[0];
  fireEvent.change(sl(), { target: { value: "0" } });
  thieu("Số lượng của «Giấy A4»", true);
  fireEvent.change(screen.getAllByRole("textbox", { name: "Số lượng" })[0], { target: { value: "" } });
  thieu("Số lượng của «Giấy A4»");
  fireEvent.change(screen.getAllByRole("textbox", { name: "Số lượng" })[0], { target: { value: "2" } });
  await waitFor(() => expect(nut().disabled).toBe(false));
  fireEvent.click(screen.getByText("Chưa chọn người"));
  thieu("Chọn người giao");
  fireEvent.click(screen.getByText("Thuê"));
  thieu("Chọn đơn vị vận chuyển");
  fireEvent.click(screen.getByText("Chọn đơn vị"));
  thieu("Gõ tiền cước");
});
