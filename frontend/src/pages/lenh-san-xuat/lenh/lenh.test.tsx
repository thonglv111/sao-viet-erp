// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, type LsxDetail } from "../../../api/client";
import { tgcApi } from "../../../api/thueGiaCong";
import { LsxDetailView } from "../../LsxDetailView";

let quyen: (m: string, a: string) => boolean = () => true;
vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("../../../auth/permissions", () => ({
  useCan: () => (m: string, a: string) => quyen(m, a), useTat: () => () => false,
}));
vi.mock("../../tenDonVi", async (goc) => ({ ...(await goc<object>()), useNapTenDonVi: () => {} }));
vi.mock("../danhMucBuoc", () => ({ useDanhMucBuoc: () => ({}) }));
vi.mock("../../ImpositionDiagram", () => ({ ImpositionDiagram: () => <div>hình xếp con</div> }));
vi.mock("../../KhoiVatLieu", () => ({ KhoiVatLieu: () => <div>khối vật liệu</div> }));
vi.mock("../../thue-gia-cong/TrangThaiBuocNgoai", () => ({ KhoiThueGiaCong: () => null }));
vi.mock("../../../components/DinhKemTep", () => ({ DinhKemTep: () => null }));
// Bảng công đoạn có test riêng; ở đây chỉ cần đẩy bản sửa lên và nhận yêu cầu mở bước.
vi.mock("../../LsxRoutingTable", () => ({
  LsxRoutingTable: (p: { onNhap: (v: unknown) => void; yeuCauMo: { id: number } | null }) => (
    <div>
      <button type="button" onClick={() => p.onNhap({ body: [{ step_key: "be" }], lyDo: "đổi", chan: null })}>sửa công đoạn</button>
      {p.yeuCauMo && <span>mở bước {p.yeuCauMo.id}</span>}
    </div>
  ),
}));

const lenh = (p: object = {}, q: object = {}): LsxDetail => ({
  id: 5, ma: "LSX-5", ten: "Hộp trà", nhom: null, trang_thai: "nhap", order_id: 1, order_no: "DB-1",
  order_status: "confirmed", customer_name: "Khách A", customer_po_no: "PO-7", so_luong_dat: 1000,
  don_vi_tinh: "cai", so_to_ke_hoach: 260, so_to_nguyen: 130, so_con: 4, is_rush: false, ghi_chu: null,
  han_giao_khach: null, updated_at: "v1", created_at: "2026-12-01T00:00:00", ban_giao_at: null,
  quy_cach_json: {
    ten: "Hộp trà", giay_id: 3, giay_ten: "Couche 300", kho_in_dai: 1020, kho_in_rong: 720,
    dai_thanh_pham: 470, rong_thanh_pham: 330, muc_a: ["C"], so_kem: 4, so_luot: 260, ...q,
  },
  cong_doans: [
    { id: 71, step_key: "in", ten: "In", thu_tu: 1, vat_tus: [], khuons: [] },
    { id: 72, step_key: "be", ten: "Bế", thu_tu: 2, vat_tus: [], khuons: [], requires_tooling: true },
  ],
  thieu: [], thieu_buoc: {}, bai_ghep: null, giu_cho_bat: false, ...p,
}) as unknown as LsxDetail;

let hienTai: LsxDetail;
const spy = () => ({
  update: vi.spyOn(api.lsx, "update").mockImplementation(async (_t, _i, b) => (hienTai = { ...hienTai, ...b, updated_at: "v2" } as LsxDetail)),
  saveRouting: vi.spyOn(api.lsx, "saveRouting").mockImplementation(async () => (hienTai = { ...hienTai, updated_at: "v3" })),
});

async function ve(d: LsxDetail = lenh(), them: Partial<Parameters<typeof LsxDetailView>[0]> = {}) {
  hienTai = d;
  vi.spyOn(api.lsx, "get").mockImplementation(async () => hienTai);
  const r = render(<LsxDetailView lsxId={5} onBack={vi.fn()} onChanged={vi.fn()} {...them} />);
  await screen.findByRole("heading", { name: "LSX-5" });
  return r;
}

beforeEach(() => {
  quyen = () => true;
  vi.spyOn(api.lsx, "tongQuan").mockResolvedValue({ items: [] } as never);
  vi.spyOn(api.lsx, "khuonChonDuoc").mockResolvedValue([]);
  vi.spyOn(api.lsx, "phuThuocOptions").mockResolvedValue([]);
  vi.spyOn(api.lsx, "dinhKem").mockResolvedValue({ items: [] } as never);
  vi.spyOn(tgcApi, "cuaLenh").mockResolvedValue([]);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const nut = (name: string | RegExp) => screen.queryByRole("button", { name });
const goGhiChu = (chu: string) => fireEvent.change(screen.getByLabelText("Ghi chú kế hoạch"), { target: { value: chu } });

describe("trang chi tiết lệnh", () => {
  it("một nút lưu chỉ gửi phần đã sửa, lưu xong mới hiện Sẵn sàng", async () => {
    const s = spy();
    await ve();
    expect(nut("Lưu thay đổi")).toBeNull();
    expect(nut("Sẵn sàng")).toBeTruthy();
    goGhiChu("gói kỹ");
    expect(nut("Sẵn sàng")).toBeNull();
    fireEvent.click(nut("Lưu thay đổi")!);
    await waitFor(() => expect(nut("Lưu thay đổi")).toBeNull());
    expect(s.update).toHaveBeenCalledWith("t", 5, { ghi_chu: "gói kỹ" });
    expect(s.saveRouting).not.toHaveBeenCalled();
    expect(nut("Sẵn sàng")).toBeTruthy();
  });

  it("sửa cả thông tin và công đoạn thì một lần lưu gửi cả hai", async () => {
    const s = spy();
    await ve();
    fireEvent.click(screen.getByRole("switch", { name: "Hàng gấp" }));
    fireEvent.click(nut("sửa công đoạn")!);
    fireEvent.click(nut("Lưu thay đổi")!);
    await waitFor(() => expect(nut("Lưu thay đổi")).toBeNull());
    expect(s.update).toHaveBeenCalledWith("t", 5, { is_rush: true });
    expect(s.saveRouting).toHaveBeenCalledWith("t", 5, [{ step_key: "be" }], "đổi");
  });

  it("lưu dở giữa chừng thì nói phần nào đã lưu, phần chưa lưu còn nguyên để lưu lại", async () => {
    const s = spy();
    s.saveRouting.mockRejectedValueOnce(new ApiError("Công đoạn đã bắt đầu", 409));
    await ve();
    goGhiChu("gói kỹ");
    fireEvent.click(nut("sửa công đoạn")!);
    fireEvent.click(nut("Lưu thay đổi")!);
    expect(await screen.findByText("Đã lưu thông tin lệnh. Chưa lưu được công đoạn: Công đoạn đã bắt đầu")).toBeTruthy();
    fireEvent.click(nut("Lưu thay đổi")!);
    await waitFor(() => expect(nut("Lưu thay đổi")).toBeNull());
    expect(s.update).toHaveBeenCalledTimes(1);
    expect(s.saveRouting).toHaveBeenCalledTimes(2);
  });

  it("người khác vừa sửa thì không ghi đè", async () => {
    const s = spy();
    await ve();
    goGhiChu("gói kỹ");
    hienTai = { ...hienTai, updated_at: "khac" };
    fireEvent.click(nut("Lưu thay đổi")!);
    expect(await screen.findByText(/LSX-5 vừa được người khác sửa/)).toBeTruthy();
    expect(s.update).not.toHaveBeenCalled();
  });

  it("rời trang khi còn thay đổi thì hỏi trước", async () => {
    const onBack = vi.fn();
    await ve(lenh(), { onBack });
    goGhiChu("gói kỹ");
    fireEvent.click(nut("Quay lại")!);
    expect(onBack).not.toHaveBeenCalled();
    fireEvent.click(nut("Bỏ thay đổi")!);
    expect(onBack).toHaveBeenCalled();
  });

  it("nút còn thiếu mở đúng bước đứng trước nhất; mục không gắn ô thì hiện câu", async () => {
    await ve(lenh({ thieu: ["thieu_khuon", "thieu_giay"], thieu_buoc: { thieu_khuon: [72] } }));
    expect(screen.getByRole("button", { name: "Sẵn sàng" })).toHaveProperty("disabled", true);
    expect(within(screen.getByRole("list")).getAllByRole("listitem")).toHaveLength(1);
    fireEvent.click(nut(/Còn 2 ô chưa điền/)!);
    expect(await screen.findByText("mở bước 72")).toBeTruthy();
  });

  it("lệnh trong bài ghép: có nút mở bài, không có Sẵn sàng, tờ in ghi số của bài và không vẽ hình", async () => {
    const onMoBai = vi.fn();
    await ve(lenh({ bai_ghep: { id: 9, ma: "GB-1", so_con_tren_to: 2, tong_to: 700, to_nguyen_can: 350, buoc_bi_de: {} } }),
      { onMoBai });
    expect(nut("Sẵn sàng")).toBeNull();
    expect(screen.getByText("Số của bài GB-1")).toBeTruthy();
    expect(screen.getByText(/^700/)).toBeTruthy();
    expect(screen.queryByText("hình xếp con")).toBeNull();
    fireEvent.click(nut("Mở GB-1")!);
    expect(onMoBai).toHaveBeenCalledWith(9);
    fireEvent.click(nut("Thao tác khác với lệnh")!);
    expect(screen.getByRole("menuitem", { name: "Xoá lệnh" })).toHaveProperty("disabled", true);
    expect(screen.getByText(/rút khỏi bài rồi mới xoá được/)).toBeTruthy();
  });

  it("thuê trọn gói không cấp giấy thì bỏ cột tờ in", async () => {
    vi.spyOn(tgcApi, "cuaLenh").mockResolvedValue([{ kieu: "tron_goi", step_keys: [], xuong_cap_giay: false }] as never);
    await ve(lenh({ trang_thai: "da_phat_hanh" }));
    expect(screen.queryByRole("heading", { name: "Tờ in" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Giấy lấy kho" })).toBeNull();
  });

  it("thuê trọn gói xưởng cấp giấy thì chỉ còn giấy lấy kho", async () => {
    vi.spyOn(tgcApi, "cuaLenh").mockResolvedValue([{ kieu: "tron_goi", step_keys: [], xuong_cap_giay: true }] as never);
    await ve(lenh({ trang_thai: "da_phat_hanh" }));
    expect(screen.getByRole("heading", { name: "Giấy lấy kho" })).toBeTruthy();
    expect(screen.queryByText("Vào máy in")).toBeNull();
    expect(screen.queryByText("hình xếp con")).toBeNull();
  });

  it("đơn đã hủy: không vẽ công đoạn và vật liệu, ô chỉ xem", async () => {
    await ve(lenh({ order_status: "cancelled" }));
    expect(screen.getByText("Đơn hàng đã hủy, lệnh chỉ còn để xem.")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Công đoạn" })).toBeNull();
    expect(screen.queryByText("khối vật liệu")).toBeNull();
    expect(screen.getByLabelText("Tên lệnh")).toHaveProperty("readOnly", true);
    expect(nut("Sẵn sàng")).toBeNull();
  });

  it("sách ghi số trang, số tay mỗi cuốn", async () => {
    await ve(lenh({}, { so_trang: 64, trang_moi_tay: 16 }));
    expect(screen.getByText("64 trang")).toBeTruthy();
    expect(screen.getByText("16 trang mỗi tay")).toBeTruthy();
    expect(screen.getByText("Số tay mỗi cuốn").nextElementSibling?.textContent).toMatch(/^4/);
  });

  it("không có khổ tờ in thì ghi in thẳng và không vẽ hình", async () => {
    await ve(lenh({}, { kho_in_dai: 0, kho_in_rong: 0 }));
    expect(screen.getByText("In thẳng khổ nguyên")).toBeTruthy();
    expect(screen.queryByText("hình xếp con")).toBeNull();
    expect(screen.getByText("Vào máy in")).toBeTruthy();
  });

  it("chỉ có quyền xem: không nút lưu, không Sẵn sàng, không menu, ô chỉ đọc", async () => {
    quyen = (_m, a) => a === "read";
    await ve();
    expect(nut("Sẵn sàng")).toBeNull();
    expect(nut("Thao tác khác với lệnh")).toBeNull();
    expect(screen.getByLabelText("Tên lệnh")).toHaveProperty("readOnly", true);
    expect(screen.getByRole("switch", { name: "Hàng gấp" })).toHaveProperty("disabled", true);
  });

  it("tab Vật tư gom theo nhóm, nhắc bước chưa chọn khuôn và mở được bước đó", async () => {
    const d = lenh();
    d.cong_doans[0].vat_tus = [{ hang_loai: "vat_tu", vat_tu_id: 2, vat_tu_ten: "Mực", vat_tu_ma: "M1", so_luong: 3, don_vi: "kg" }] as never;
    d.cong_doans[1].vat_tus = [{ hang_loai: "vat_tu", vat_tu_id: 2, vat_tu_ten: "Mực", vat_tu_ma: "M1", so_luong: 2, don_vi: "kg" }] as never;
    await ve(d);
    fireEvent.click(screen.getByRole("tab", { name: "Vật tư" }));
    const hang = screen.getByText("Mực").closest("tr")!;
    expect(within(hang).getByText("In").nextElementSibling?.textContent).toBe("3");
    expect(within(hang).getByText("Bế").nextElementSibling?.textContent).toBe("2");
    fireEvent.click(nut("Chưa chọn khuôn")!);
    expect(screen.getByText("mở bước 72")).toBeTruthy();
  });

  it("đèn đứng ở đầu thẻ của việc đó; có băng danh mục thì không nói lại", async () => {
    vi.spyOn(api.lsx, "tongQuan").mockResolvedValue({ items: [{ lsx_id: 1, slack_ngay: null, den: {
      vat_tu: { muc: "do", chu: "Chưa giữ hàng" }, may_gio: { muc: "ok", chu: "" }, nguoi: { muc: "ok", chu: "" },
      danh_muc: { muc: "vang", chu: "1 công đoạn đang giữ số cũ" },
    } }] } as never);
    await ve(lenh({ danh_muc_doi: { so_buoc: 1, co_the_cap_nhat: true, ly_do_khoa: null, buocs: [] } }));
    expect(screen.queryByText("1 công đoạn đang giữ số cũ")).toBeNull();
    expect(screen.queryByText("Chưa giữ hàng")).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: "Vật tư" }));
    expect(screen.getByText("Chưa giữ hàng")).toBeTruthy();
  });

  it("lệnh trong bài chưa nhập con: ô Con trên tờ chỉ sang bài ghép", async () => {
    await ve(lenh({ bai_ghep: { id: 9, ma: "GB-1", so_con_tren_to: 0, tong_to: 250, to_nguyen_can: 250, buoc_bi_de: {} } }));
    expect(screen.getByText("Nhập ở bài ghép")).toBeTruthy();
  });
});
