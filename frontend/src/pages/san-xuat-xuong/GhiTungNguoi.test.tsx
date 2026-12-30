// Dải ghi sản lượng TỪNG NGƯỜI (17/12/2026, chỉ In Hà Phương: bật cả `san_xuat_tai_xuong` lẫn `san_luong_tung_nguoi`).
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { SxWorkItemChiTiet } from "../../api/client";
import type { BuocXuong, DanhSachNguoiGhi, NguoiGhiXuong } from "../../api/sanXuatXuong";
import { PermissionsProvider, buildCapabilities, type PhanHe } from "../../auth/permissions";
import { PhanCuaBuoc } from "./BuocDangChon";
import { GhiTungNguoi, type KhoNhap, type NhapTungNguoi } from "./GhiTungNguoi";
import { dinhDangSo } from "./tinhTungNguoi";
import type { HanhDongXuong } from "./useHanhDongXuong";

const nguoiGhi = vi.fn();
vi.mock("../../api/sanXuatXuong", () => ({ sxxApi: { nguoiGhi: (...a: unknown[]) => nguoiGhi(...a) } }));
vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));

const ng = (id: number, ho_ten: string, over: Partial<NguoiGhiXuong> = {}): NguoiGhiXuong => ({
  employee_id: id, ma: `NV${id}`, ho_ten, to_ten: "Tổ cán", san: true, to_khac: false, nghi: null, ...over,
});
const AN = ng(1, "Nguyễn Văn An");
const BINH = ng(2, "Trần Thị Bình");
const EM = ng(3, "Lê Văn Em", { nghi: "Nghỉ phép" });
const HOA = ng(4, "Đỗ Thị Hoa", { san: false, to_khac: true, to_ten: "Tổ dán" });
const DS: DanhSachNguoiGhi = { co_to: true, nguoi: [AN, BINH, HOA, EM] };

const ghi = vi.fn();
const onDaGhi = vi.fn();
function hdGia(): HanhDongXuong {
  return { busy: false, ghiSanLuong: ghi } as unknown as HanhDongXuong;
}

function Man({ conGhi = null, chung = null }: { conGhi?: number | null; chung?: { daGhi: number; keHoach: number | null } | null }) {
  const kho = useState<Record<number, NhapTungNguoi>>({}) as KhoNhap;
  return (
    <GhiTungNguoi congViecId={9} donVi="to_in" donViTinhLenh="cuốn" conGhi={conGhi} chung={chung}
      ngayMacDinh="2026-01-10" hd={hdGia()} khoNhap={kho} onDaGhi={onDaGhi} />
  );
}

const o = (ten: string, cot: "Sản lượng" | "Lỗi") => screen.getByRole("textbox", { name: `${cot} của ${ten}` });
const nutGhi = () => screen.getByRole("button", { name: /Ghi sản lượng|Đang ghi/ });
const san = async () => { await screen.findByRole("textbox", { name: `Sản lượng của ${AN.ho_ten}` }); };
// Dòng cuối của lưới: chữ Còn ghi được / Vượt, rồi tổng Sản lượng và tổng Lỗi thẳng cột với các ô.
const tong = () => [...screen.getByTestId("sxx-tn-tong").children].map((c) => c.textContent ?? "");

/** Máy có chuột (hover + pointer fine) hoặc máy chạm. */
const gia = (chuot: boolean) => vi.stubGlobal("matchMedia", (q: string) => ({
  matches: chuot && q.includes("pointer: fine"), media: q, addEventListener: () => {}, removeEventListener: () => {},
}));

beforeEach(() => {
  gia(true);
  ghi.mockReset();
  ghi.mockResolvedValue({ ketQua: [] });
  onDaGhi.mockReset();
  nguoiGhi.mockReset();
  nguoiGhi.mockResolvedValue(DS);
});

afterEach(() => { vi.unstubAllGlobals(); });

describe("chấm nghìn", () => {
  it("chỉ giữ chữ số và một dấu phẩy, tối đa 3 số lẻ", () => {
    expect(dinhDangSo("12500")).toBe("12.500");
    expect(dinhDangSo("12.5")).toBe("125");
    expect(dinhDangSo("0012,34567")).toBe("12,345");
    expect(dinhDangSo("abc")).toBe("");
    expect(dinhDangSo(",5")).toBe("0,5");
  });
});

describe("Ghi sản lượng từng người", () => {
  it("gõ hai người thì Tổng tự cộng, bấm Ghi gửi đúng một lần với đủ hai bộ số", async () => {
    render(<Man conGhi={2000} />);
    await san();
    expect(nutGhi()).toBeDisabled();
    expect(tong()).toEqual(["Còn ghi được 2.000 to_in", "", ""]);
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "400");
    await userEvent.type(o(AN.ho_ten, "Lỗi"), "5");
    await userEvent.type(o(BINH.ho_ten, "Sản lượng"), "350");
    await userEvent.type(o(BINH.ho_ten, "Lỗi"), "12");
    expect(tong()).toEqual(["Còn ghi được 1.250 to_in", "750", "17"]);
    await userEvent.click(nutGhi());
    await waitFor(() => expect(onDaGhi).toHaveBeenCalledWith("2026-01-10"));
    expect(ghi).toHaveBeenCalledTimes(1);
    expect(ghi).toHaveBeenCalledWith(9, {
      tong: 767, tot: 750, hong: 17, don_vi: "to_in", ghi_chu: null, ngay_lam: "2026-01-10",
      so_luong_nguoi: { 1: 400, 2: 350 }, hong_nguoi: { 1: 5, 2: 12 },
    });
    expect(o(AN.ho_ten, "Sản lượng")).toHaveValue("");
    expect(o(AN.ho_ten, "Sản lượng")).toHaveFocus();
  });

  it("số thập phân cộng không lệch và ô tự chấm nghìn", async () => {
    render(<Man />);
    await san();
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "0,1");
    await userEvent.type(o(BINH.ho_ten, "Sản lượng"), "0,2");
    await userEvent.click(nutGhi());
    expect(ghi.mock.calls[0][1]).toMatchObject({ tot: 0.3, tong: 0.3 });
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "12500");
    expect(o(AN.ho_ten, "Sản lượng")).toHaveValue("12.500");
  });

  it("sửa giữa số thì con trỏ không nhảy", async () => {
    render(<Man />);
    await san();
    const oAn = o(AN.ho_ten, "Sản lượng") as HTMLInputElement;
    await userEvent.type(oAn, "1500");
    await userEvent.type(oAn, "2", { initialSelectionStart: 1, initialSelectionEnd: 1 });
    expect(oAn).toHaveValue("12.500");
    expect(oAn.selectionStart).toBe(2);
  });

  it("còn ghi được tụt theo tay gõ, vượt thì thành Vượt N màu đỏ và khoá nút", async () => {
    render(<Man conGhi={100} />);
    await san();
    expect(tong()[0]).toBe("Còn ghi được 100 to_in");
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "60");
    expect(tong()).toEqual(["Còn ghi được 40 to_in", "60", ""]);
    expect(nutGhi()).toBeEnabled();
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "0");
    expect(screen.getByRole("alert").textContent).toBe("Vượt 500 to_in");
    expect(tong()).toEqual(["Vượt 500 to_in", "600", ""]);
    expect(screen.getByTestId("sxx-tn-tong").querySelectorAll(".do")).toHaveLength(2);
    expect(nutGhi()).toBeDisabled();
    await userEvent.clear(o(AN.ho_ten, "Sản lượng"));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("không có trần thì không hiện Còn ghi được và không chặn", async () => {
    render(<Man conGhi={null} />);
    await san();
    expect(tong()).toEqual(["", "", ""]);
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "999999");
    expect(tong()).toEqual(["Tổng to_in", "999.999", ""]);
    expect(nutGhi()).toBeEnabled();
  });

  it("Enter đi ngang: Sản lượng, Lỗi, người sau, hết thì tới nút Ghi; Enter ở nút Ghi mới ghi", async () => {
    render(<Man />);
    await san();
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "3{Enter}");
    expect(o(AN.ho_ten, "Lỗi")).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    expect(o(BINH.ho_ten, "Sản lượng")).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    expect(o(BINH.ho_ten, "Lỗi")).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    expect(nutGhi()).toHaveFocus();
    expect(ghi).not.toHaveBeenCalled();
    await userEvent.keyboard("{Enter}");
    await waitFor(() => expect(ghi).toHaveBeenCalledTimes(1));
  });

  it("mũi tên lên xuống đi theo cột, xuống ở người cuối thì tới nút Ghi", async () => {
    render(<Man />);
    await san();
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "5");
    await userEvent.click(o(AN.ho_ten, "Lỗi"));
    await userEvent.keyboard("{ArrowDown}");
    expect(o(BINH.ho_ten, "Lỗi")).toHaveFocus();
    await userEvent.keyboard("{ArrowUp}");
    expect(o(AN.ho_ten, "Lỗi")).toHaveFocus();
    await userEvent.keyboard("{ArrowUp}");
    expect(o(AN.ho_ten, "Lỗi")).toHaveFocus();
    await userEvent.click(o(BINH.ho_ten, "Sản lượng"));
    await userEvent.keyboard("{ArrowDown}");
    expect(nutGhi()).toHaveFocus();
  });

  it("Ghi chú ẩn sau nút, bấm thì hiện và nhận con trỏ, Enter ở đó đưa tới nút Ghi", async () => {
    render(<Man />);
    await san();
    expect(screen.queryByRole("textbox", { name: "Ghi chú" })).toBeNull();
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "3");
    await userEvent.click(screen.getByRole("button", { name: "Ghi chú" }));
    const oChu = screen.getByRole("textbox", { name: "Ghi chú" });
    expect(oChu).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Ghi chú" })).toBeNull();
    await userEvent.keyboard("tờ 2{Enter}");
    expect(nutGhi()).toHaveFocus();
    expect(ghi).not.toHaveBeenCalled();
    await userEvent.keyboard("{Enter}");
    await waitFor(() => expect(ghi).toHaveBeenCalledTimes(1));
    expect(ghi.mock.calls[0][1].ghi_chu).toBe("tờ 2");
    // Ghi xong thì Ghi chú ẩn lại.
    expect(screen.queryByRole("textbox", { name: "Ghi chú" })).toBeNull();
    expect(screen.getByRole("button", { name: "Ghi chú" })).toBeTruthy();
  });

  it("mở công đoạn thì con trỏ ở ô đầu, nạp lại không kéo con trỏ về", async () => {
    const r = render(<Man conGhi={100} />);
    await san();
    expect(o(AN.ho_ten, "Sản lượng")).toHaveFocus();
    await userEvent.click(o(BINH.ho_ten, "Lỗi"));
    r.rerender(<Man conGhi={90} />);
    expect(o(BINH.ho_ten, "Lỗi")).toHaveFocus();
  });

  it("máy chạm thì không tự đưa con trỏ vào ô (khỏi bật bàn phím ảo)", async () => {
    gia(false);
    render(<Man />);
    await san();
    expect(o(AN.ho_ten, "Sản lượng")).not.toHaveFocus();
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "5");
    await userEvent.click(nutGhi());
    await waitFor(() => expect(ghi).toHaveBeenCalled());
    expect(document.activeElement).not.toBe(o(AN.ho_ten, "Sản lượng"));
  });

  it("người dùng đang gõ ở ô chữ khác thì danh sách nạp xong không giật con trỏ", async () => {
    let tra: (v: DanhSachNguoiGhi) => void = () => {};
    nguoiGhi.mockImplementation(() => new Promise((r) => { tra = r; }));
    render(<><input aria-label="ô ngoài" /><Man /></>);
    const ngoai = screen.getByRole("textbox", { name: "ô ngoài" });
    ngoai.focus();
    await act(async () => tra(DS));
    await san();
    expect(ngoai).toHaveFocus();
  });

  it("Ctrl+Enter ở ô số thì ghi", async () => {
    render(<Man />);
    await san();
    await userEvent.type(o(AN.ho_ten, "Lỗi"), "3{Control>}{Enter}{/Control}");
    await waitFor(() => expect(ghi).toHaveBeenCalledTimes(1));
    expect(ghi.mock.calls[0][1]).toMatchObject({ tot: 0, hong: 3, so_luong_nguoi: { 1: 0 }, hong_nguoi: { 1: 3 } });
  });

  it("người nghỉ không có ô, người tổ khác chưa thêm thì chưa bày", async () => {
    render(<Man />);
    await san();
    expect(screen.queryByRole("textbox", { name: `Sản lượng của ${EM.ho_ten}` })).toBeNull();
    expect(screen.getByText("Nghỉ phép")).toBeTruthy();
    expect(screen.queryByText(HOA.ho_ten)).toBeNull();
  });

  it("thêm người tổ khác: tìm bỏ dấu, Enter chọn, gõ luôn vào ô Sản lượng của họ", async () => {
    render(<Man />);
    await san();
    await userEvent.click(screen.getByRole("button", { name: "Thêm người" }));
    const hop = screen.getByRole("dialog", { name: "Thêm người" });
    expect(within(hop).queryByText(AN.ho_ten)).toBeNull();
    await userEvent.keyboard("do thi");
    await userEvent.keyboard("{Enter}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(o(HOA.ho_ten, "Sản lượng")).toHaveFocus();
    await userEvent.keyboard("7");
    expect(screen.getByText("Tổ dán")).toBeTruthy();
    await userEvent.click(nutGhi());
    expect(ghi.mock.calls[0][1].so_luong_nguoi).toEqual({ 4: 7 });
    // Người vừa thêm vẫn ở lại để chép tờ tiếp theo.
    expect(o(HOA.ho_ten, "Sản lượng")).toHaveValue("");
    await userEvent.click(screen.getByRole("button", { name: `Bỏ ${HOA.ho_ten}` }));
    expect(screen.queryByRole("textbox", { name: `Sản lượng của ${HOA.ho_ten}` })).toBeNull();
  });

  it("hộp Thêm người không khớp thì báo, người nghỉ mờ không bấm được", async () => {
    nguoiGhi.mockResolvedValue({ co_to: true, nguoi: [AN, ng(5, "Võ Văn Nghỉ", { san: false, nghi: "Nghỉ phép" })] });
    render(<Man />);
    await san();
    await userEvent.click(screen.getByRole("button", { name: "Thêm người" }));
    expect(screen.getByRole("option", { name: /Võ Văn Nghỉ/ })).toHaveAttribute("aria-disabled", "true");
    await userEvent.keyboard("zzz");
    expect(screen.getByText("Không tìm thấy.")).toBeTruthy();
  });

  it("đổi ngày làm người đã gõ thành nghỉ thì giữ số, báo lý do và khoá nút", async () => {
    nguoiGhi.mockImplementation((_t, _cv, ngay) => Promise.resolve(ngay === "2026-01-10" ? DS
      : { co_to: true, nguoi: [{ ...AN, nghi: "Nghỉ phép" }, BINH] }));
    render(<Man />);
    await san();
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "400");
    const ngay = screen.getByRole("textbox", { name: "Ngày làm" });
    await userEvent.clear(ngay);
    await userEvent.type(ngay, "09/01/2026{Enter}");
    await waitFor(() => expect(nguoiGhi).toHaveBeenLastCalledWith("t", 9, "2026-01-09"));
    await screen.findByText("Nghỉ phép");
    expect(o(AN.ho_ten, "Sản lượng")).toHaveValue("400");
    expect(nutGhi()).toBeDisabled();
    await userEvent.clear(o(AN.ho_ten, "Sản lượng"));
    expect(screen.queryByRole("textbox", { name: `Sản lượng của ${AN.ho_ten}` })).toBeNull();
  });

  const tenTheoDong = () => [...document.querySelectorAll(".sxx-cot .sxx-h:not(.sxx-h--dau):not(.sxx-h--tong) .sxx-h__ten > span:first-child")].map((e) => e.textContent);
  const doiNgay = async (chu: string, iso: string) => {
    const ngay = screen.getByRole("textbox", { name: "Ngày làm" });
    await userEvent.clear(ngay);
    await userEvent.type(ngay, `${chu}{Enter}`);
    await waitFor(() => expect(nguoiGhi).toHaveBeenLastCalledWith("t", 9, iso));
  };

  it("giữ đúng thứ tự máy chủ trả, người nghỉ đứng nguyên chỗ", async () => {
    nguoiGhi.mockResolvedValue({ co_to: true, nguoi: [AN, EM, BINH] });
    render(<Man />);
    await san();
    expect(tenTheoDong()).toEqual([AN.ho_ten, EM.ho_ten, BINH.ho_ten]);
  });

  it.each(["Đã nghỉ việc", "chưa vào làm"])(
    "đổi sang ngày người đã gõ không còn trong danh sách (%s) thì giữ dòng, giữ số, khoá nút",
    async () => {
      const CUC = ng(6, "Phạm Thị Cúc");
      nguoiGhi.mockImplementation((_t, _cv, ngay) => Promise.resolve(ngay === "2026-01-10"
        ? { co_to: true, nguoi: [AN, BINH, CUC] } : { co_to: true, nguoi: [AN, CUC] }));
      render(<Man />);
      await san();
      await userEvent.type(o(BINH.ho_ten, "Sản lượng"), "350");
      await doiNgay("09/01/2026", "2026-01-09");
      await screen.findByText("Không có ở ngày này");
      expect(o(BINH.ho_ten, "Sản lượng")).toHaveValue("350");
      expect(tenTheoDong()).toEqual([AN.ho_ten, BINH.ho_ten, CUC.ho_ten]);
      expect(nutGhi()).toBeDisabled();
    },
  );

  it("trả lời đến muộn của ngày cũ bị bỏ", async () => {
    let traCu: (v: DanhSachNguoiGhi) => void = () => {};
    nguoiGhi.mockImplementation((_t, _cv, ngay) => (ngay === "2026-01-10"
      ? new Promise((r) => { traCu = r; })
      : Promise.resolve({ co_to: true, nguoi: [BINH] })));
    render(<Man />);
    const oNgay = screen.getByRole("textbox", { name: "Ngày làm" });
    await userEvent.clear(oNgay);
    await userEvent.type(oNgay, "09/01/2026{Enter}");
    await screen.findByRole("textbox", { name: `Sản lượng của ${BINH.ho_ten}` });
    await act(async () => traCu(DS));
    expect(screen.queryByRole("textbox", { name: `Sản lượng của ${AN.ho_ten}` })).toBeNull();
  });

  it("trùng tên thì cả hai kèm mã", async () => {
    nguoiGhi.mockResolvedValue({ co_to: true, nguoi: [AN, ng(8, AN.ho_ten), BINH] });
    render(<Man />);
    await screen.findByText("NV8");
    expect(screen.getByText("NV1")).toBeTruthy();
    expect(screen.queryByText("NV2")).toBeNull();
  });

  it("lỗi máy chủ hiện nguyên văn, số đang gõ giữ nguyên", async () => {
    ghi.mockResolvedValue({ loi: "Vượt số nhận từ công đoạn trước." });
    render(<Man />);
    await san();
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "9");
    await userEvent.click(nutGhi());
    expect((await screen.findByRole("alert")).textContent).toBe("Vượt số nhận từ công đoạn trước.");
    expect(o(AN.ho_ten, "Sản lượng")).toHaveValue("9");
  });

  it("bài ghép vượt kế hoạch thì vẫn hỏi", async () => {
    render(<Man chung={{ daGhi: 300, keHoach: 400 }} />);
    await san();
    await userEvent.type(o(AN.ho_ten, "Sản lượng"), "200");
    await userEvent.click(nutGhi());
    expect(await screen.findByText("Ghi vượt số kế hoạch của bài?")).toBeTruthy();
    expect(ghi).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Vẫn ghi" }));
    await waitFor(() => expect(ghi).toHaveBeenCalledTimes(1));
  });

  it("công đoạn không tổ và tổ chưa có người hiện câu nhắc", async () => {
    nguoiGhi.mockResolvedValue({ co_to: false, nguoi: [{ ...HOA, to_khac: false }] });
    const r = render(<Man />);
    expect(await screen.findByText("Công đoạn chưa khai tổ, bấm Thêm người.")).toBeTruthy();
    r.unmount();
    nguoiGhi.mockResolvedValue({ co_to: true, nguoi: [] });
    render(<Man />);
    expect(await screen.findByText("Tổ chưa có người, bấm Thêm người.")).toBeTruthy();
  });

  it("nạp lỗi thì có nút Tải lại", async () => {
    nguoiGhi.mockRejectedValueOnce(new Error("hỏng mạng"));
    render(<Man />);
    await userEvent.click(await screen.findByRole("button", { name: "Tải lại" }));
    await san();
  });
});

const BUOC = {
  cong_viec_id: 9, ten: "Cán màng", to: null, trang_thai: "running", da_nhan: null, da_nhan_la_ke_hoach: false, da_lam: 0,
  hong: 0, tran_ghi: null, don_vi: "to", don_vi_vao: "to", bat_dau_luc: null, ket_thuc_luc: null, ghi_chu_buoc: null,
  so_loi_kcs: 0, so_loi_chua_xem: 0, luu_y: [], la_thue_ngoai: false, version: 1,
} as BuocXuong;
const CT = {
  trang_thai: "running", quyen: { confirm_output: true }, version: 1, vat_tu_chua_san_sang: null, thieu_dau_vao: [],
  san_luong: { batches: [] }, tran_ghi: null, cong_viec: { id: 9, don_vi_ra: "to", don_vi_vao: "to" },
} as unknown as SxWorkItemChiTiet;

describe("PhanCuaBuoc chọn dải ghi theo cờ", () => {
  const dung = (tat: PhanHe[]) => render(
    <PermissionsProvider caps={buildCapabilities([])} phanHeTat={new Set<PhanHe>(tat)}>
      <PhanCuaBuoc buoc={BUOC} ct={CT} tick={0} hd={hdGia()} donViTinhLenh="cuốn" ngayGhi={undefined}
        onNgayGhi={() => {}} onDaKetThuc={() => {}} />
    </PermissionsProvider>,
  );

  it("bật san_luong_tung_nguoi thì dải từng người", async () => {
    dung(["kcs"]);
    await san();
    expect(screen.queryByRole("textbox", { name: "Số tốt" })).toBeNull();
  });

  it("tắt thì dải cũ, không gọi cửa nguoi-ghi", () => {
    dung(["kcs", "san_luong_tung_nguoi"]);
    expect(screen.getByRole("textbox", { name: "Số tốt" })).toBeTruthy();
    expect(nguoiGhi).not.toHaveBeenCalled();
  });
});

describe("Bố cục của bước khi ghi từng người", () => {
  const buoc = (over: Partial<BuocXuong>) => ({
    ...BUOC, to: "Tổ in", da_nhan: 340, bat_dau_luc: "2026-12-16T07:30:00", ...over,
  }) as BuocXuong;
  const ct = (tt: string, quyen: Record<string, boolean>, batches: unknown[] = []) => ({
    ...CT, trang_thai: tt, quyen, san_luong: { batches },
  }) as unknown as SxWorkItemChiTiet;
  const LAN = [{
    id: 5, bat_dau: "2026-12-17T11:40:00", ket_thuc: "2026-12-17T11:40:00", ngay_lam: "2026-12-17", tong: 45, tot: 40, hong: 5,
    ghi_chu: null, nguoi_nhap: "Kế toán", version: 1, don_vi: "to",
    nguoi_tham_gia: [{ employee_id: 1, ho_ten: AN.ho_ten, so_luong: 40, hong: 5, ma: "NV1", to_ten: "Tổ cán" }],
  }];
  const dung = (b: BuocXuong, c: SxWorkItemChiTiet, duocGhi = true) => render(
    <PermissionsProvider caps={buildCapabilities([])} phanHeTat={new Set<PhanHe>(["kcs"])}>
      <PhanCuaBuoc buoc={b} ct={c} tick={0} hd={hdGia()} duocGhi={duocGhi} donViTinhLenh="cuốn" ngayGhi={undefined}
        onNgayGhi={() => {}} onDaKetThuc={() => {}} />
    </PermissionsProvider>,
  );

  it("đang ghi: tên bước chỉ cho trình đọc màn hình, tổ, đã nhận và giờ bắt đầu ẩn, có nút Kết thúc", async () => {
    dung(buoc({}), ct("running", { run_order: true, confirm_output: true }));
    await san();
    expect(screen.getByRole("heading", { name: "Cán màng" })).toBeTruthy();
    expect(screen.queryByText("Tổ in")).toBeNull();
    expect(screen.queryByText("Đã nhận")).toBeNull();
    expect(screen.queryByText("Bắt đầu")).toBeNull();
    expect(screen.getByRole("button", { name: "Kết thúc Cán màng" })).toBeEnabled();
  });

  it("chưa bắt đầu: hiện tổ, đã nhận và nút Bắt đầu, không có ô gõ", () => {
    dung(buoc({ trang_thai: "released", bat_dau_luc: null }), ct("released", { run_order: true, confirm_output: true }));
    expect(screen.getByText("Tổ in")).toBeTruthy();
    expect(screen.getByText("Đã nhận").nextSibling?.textContent).toBe("340 to");
    expect(screen.getByRole("button", { name: "Bắt đầu Cán màng" })).toBeEnabled();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(nguoiGhi).not.toHaveBeenCalled();
  });

  it("chưa bắt đầu mà người xem chỉ được ghi: câu chờ quản đốc", () => {
    dung(buoc({ trang_thai: "released" }), ct("released", { confirm_output: true }));
    expect(screen.getByText(/^Chờ quản đốc bấm Bắt đầu/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Bắt đầu/ })).toBeNull();
  });

  it("đã kết thúc: hiện tổ và hai mốc giờ, người có quyền ghi vẫn mở lần ghi ra sửa được", async () => {
    dung(
      buoc({ trang_thai: "completed", ket_thuc_luc: "2026-12-17T16:45:00" }),
      ct("completed", { confirm_output: true }, LAN),
    );
    expect(screen.getByText("Kết thúc").nextSibling?.textContent).toBe("17/12 16:45");
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("button", { name: /^Kết thúc/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /^17\/12/ }));
    expect(screen.getByText("Kế toán nhập 17/12 11:40")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Sửa" }));
    expect(screen.getByRole("textbox", { name: `Sản lượng của ${AN.ho_ten}` })).toHaveValue("40");
  });

  it("đã kết thúc mà không có quyền ghi thì không có nút Sửa", async () => {
    dung(buoc({ trang_thai: "completed" }), ct("completed", {}, LAN), false);
    await userEvent.click(screen.getByRole("button", { name: /^17\/12/ }));
    expect(screen.queryByRole("button", { name: "Sửa" })).toBeNull();
  });
});
