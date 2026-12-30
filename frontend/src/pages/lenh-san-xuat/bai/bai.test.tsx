// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { BaiGhepSoDo, LsxDetail } from "../../../api/client";
import { api } from "../../../api/client";
import { lsxGhepApi, type BaiTrongLenh } from "../../../api/lsxGhep";
import { BaiDetailView } from "./BaiDetailView";
import { bodyLuuBai, gopHang, khoaCuaBai, nhapTuBai, oCuaThieu, tachKhiTick } from "./bai";
import { QuyCachBang } from "./QuyCachBang";
import { ToInChung } from "./ToInChung";

vi.mock("../../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("../../../auth/permissions", () => ({ useCan: () => () => true }));
vi.mock("../../tenDonVi", async (goc) => ({ ...(await goc<object>()), useNapTenDonVi: () => {} }));
vi.mock("../danhMucBuoc", () => ({ useDanhMucBuoc: () => ({ giayRefs: [], congDoanRefs: [] }) }));
// Bảng công đoạn của lệnh đã có test riêng; ở đây chỉ cần dòng của bảng bài.
vi.mock("./KhoiBuocLenh", () => ({ KhoiBuocLenh: () => null }));

afterEach(cleanup);

const tv = (id: number, con: number) => ({
  id, lsx_id: id, lsx_ma: `LSX-${id}`, lsx_ten: "Hộp", customer_name: "Khách A", so_luong_dat: 1000,
  don_vi_tinh: "cai", han_giao_khach: null, so_con_tren_to: con, san_luong_du_kien: con * 500, du: 0,
  nhu_cau_to: con ? 250 : 0, giay_id: 3, giay_ten: "Couche 300", quy_cach_in: "mot_mat", muc_a: ["C", "M"], muc_b: [],
});
const bai = {
  id: 1, ma: "GB-1", ten: null, trang_thai: "nhap", giu_cho_bat: false, giay_id: 3, giay_ten: "Couche 300",
  kho_in_dai: 1020, kho_in_rong: 720, hao_hut_setup: null, hao_hut_chay: null, tach_sau_cong_doan_id: null,
  tach_tu_dong: 6, ghi_chu: null, quy_cach_in: "mot_mat", muc_a: ["C", "M"], muc_b: [], so_kem: 2, loi_in: null,
  kho_nguyen_dai: null, kho_nguyen_rong: null, han_giao_khach: null,
  so_to: { so_to_tot: 0, hao_de_xuat: 0, hao_ap_dung: 0, tong_to: 0, to_nguyen_can: 0 },
  doan_chung: [
    { cong_doan_id: 5, ten: "In", buoc: ["a1", "b1"], ra_con: false },
    { cong_doan_id: 6, ten: "Bế", buoc: ["a2", "b2"], ra_con: true },
  ],
  thieu: [
    { ma: "thieu_ups", chu: "LSX-11 chưa có số con", lsx_id: 11, step_key: null },
    { ma: "khac_in", chu: "Bước In của các lệnh khác nhau", lsx_id: null, step_key: null },
  ],
  thieu_chu: [], thanh_vien: [tv(11, 0), tv(12, 4)],
} as unknown as BaiTrongLenh;

const lenh = (id: number) => ({
  id, ma: `LSX-${id}`, ten: "Hộp", order_id: 1, order_no: "DB-1", is_rush: false, updated_at: "x",
  luu_y_gui_xuong: null, sale_name: null, nguoi_phu_trach_ten: null,
  quy_cach_json: { dai_thanh_pham: 470, rong_thanh_pham: 330, kho_in_dai: 1020, kho_in_rong: 720 },
  cong_doans: [], bai_ghep: null,
}) as unknown as LsxDetail;

const ve = (canSua: boolean, dangRut: number | null = null) => render(
  <QuyCachBang d={bai} lenhs={[lenh(11), lenh(12)]} n={nhapTuBai(bai)} danhMuc={{ giayRefs: [] } as never}
    canSua={canSua} coRut={canSua || dangRut != null} dangRut={dangRut} du={false}
    onSua={vi.fn()} onMoLenh={vi.fn()} onRut={vi.fn()} onMoDon={null} />);

describe("trang bài ghép", () => {
  it("số con bằng 0 thì ô trống, không gợi ý số", () => {
    ve(true);
    const o = screen.getByLabelText("Số con của LSX-11 trên một tờ in") as HTMLInputElement;
    expect([o.value, o.placeholder]).toEqual(["", ""]);
    expect((screen.getByLabelText("Số con của LSX-12 trên một tờ in") as HTMLInputElement).value).toBe("4");
  });

  it("bước chung mới của bản tính thử, chưa lệnh nào lưu, vẫn có dòng trước In", () => {
    const hang = gopHang(
      [{ lsxId: 11, buoc: [{ key: "a1", congDoanId: 5 }] }, { lsxId: 12, buoc: [{ key: "b1", congDoanId: 5 }] }],
      [{ step_key: "te", thanh_vien: [{ lsx_id: 11, lsx_step_key: "a0" }, { lsx_id: 12, lsx_step_key: "b0" }] },
        { step_key: "in", thanh_vien: [{ lsx_id: 11, lsx_step_key: "a1" }, { lsx_id: 12, lsx_step_key: "b1" }] }],
    );
    expect(hang.map((h) => h.chung)).toEqual(["te", "in"]);
    expect(hang[0].o).toEqual({ 11: "a0", 12: "b0" });
  });

  it("tick là làm chung tới bước đó, bỏ tick là tách từ bước đó", () => {
    const doan = bai.doan_chung;
    // Bỏ tick Bế: tách ngay sau In.
    expect(tachKhiTick(doan, 1, false, 6, null)).toBe(5);
    // Tick lại đúng mức tự động mà bản lưu đang để tự động: coi như chưa đổi.
    expect(tachKhiTick(doan, 1, true, 6, null)).toBeNull();
    // Bản lưu đã chọn tay thì tick ghi id bước.
    expect(tachKhiTick(doan, 1, true, 6, 5)).toBe(6);
  });

  it("bảng công đoạn: cùng công đoạn cùng dòng, thiếu thì để trống ô", () => {
    const b = (key: string, congDoanId: number) => ({ key, congDoanId });
    const hang = gopHang(
      [
        { lsxId: 11, buoc: [b("a1", 5), b("a2", 9), b("a3", 6)] },
        { lsxId: 12, buoc: [b("b1", 5), b("b3", 6)] },
      ],
      [{ step_key: "g", thanh_vien: [{ lsx_step_key: "a1" }, { lsx_step_key: "b1" }] }],
    );
    // Bản tính thử thêm bước tề cho lệnh chưa có: dòng chung vẫn tính đủ hai lệnh.
    expect(gopHang(
      [{ lsxId: 11, buoc: [b("a1", 5)] }, { lsxId: 12, buoc: [] }],
      [{ step_key: "g", thanh_vien: [{ lsx_id: 11, lsx_step_key: "a1" }, { lsx_id: 12, lsx_step_key: "moi" }] }],
    ).map((h) => h.o)).toEqual([{ 11: "a1", 12: "moi" }]);
    expect(hang.map((h) => [h.chung, h.o])).toEqual([
      ["g", { 11: "a1", 12: "b1" }],
      [null, { 11: "a2" }],
      [null, { 11: "a3", 12: "b3" }],
    ]);
  });

  it("đã phát hành hoặc đang giữ chỗ thì chỉ đọc và nói rõ việc phải làm", () => {
    expect(khoaCuaBai({ trang_thai: "da_phat_hanh", giu_cho_bat: false })?.man).toBe("xep-lich");
    expect(khoaCuaBai({ trang_thai: "nhap", giu_cho_bat: true })?.man).toBe("ke-hoach-vat-tu");
    expect(khoaCuaBai({ trang_thai: "nhap", giu_cho_bat: false })).toBeNull();
    ve(false);
    expect(screen.queryByRole("textbox", { name: /Số con/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Rút/ })).toBeNull();
  });

  it("đang rút: dòng đó báo đang chạy, mọi nút Rút khoá", () => {
    ve(false, 11);
    const nut = screen.getByLabelText("Rút LSX-11 khỏi bài") as HTMLButtonElement;
    expect(nut.textContent).toBe("Đang rút");
    expect(nut.disabled).toBe(true);
    const kia = screen.getByLabelText("Rút LSX-12 khỏi bài") as HTMLButtonElement;
    expect([kia.textContent, kia.disabled]).toEqual(["Rút", true]);
  });

  it("lưu chỉ gửi trường đã đổi", () => {
    const n = nhapTuBai(bai);
    expect(bodyLuuBai(bai, n)).toBeNull();
    expect(bodyLuuBai(bai, { ...n, ghi_chu: "a", so_con: { ...n.so_con, 11: "2" } }))
      .toEqual({ ghi_chu: "a", so_con: [{ lsx_id: 11, so_con_tren_to: 2 }] });
  });

  it("mục thiếu dẫn tới đúng ô của đúng lệnh", () => {
    const t = (ma: string, lsx_id: number | null, step_key: string | null) => oCuaThieu({ ma, chu: "", lsx_id, step_key });
    expect(t("thieu_ups", 11, null)).toBe("gb-con-11");
    expect(t("thieu_giay", null, null)).toBe("gb-giay");
    expect(t("thieu_kho_in", null, null)).toBe("gb-kho");
    expect(t("thieu_bo_phan_chung", null, "g1")).toBe("gb-bp-g1");
    expect(t("thieu_khuon", 11, "s1")).toBe("gb-kh-s1");
    expect(t("khac_in", null, null)).toBeNull();
  });

  it("cả trang: nút còn ô chưa điền đưa con trỏ tới ô, gõ số thì hỏi tính thử, bỏ tick gửi bước tách", async () => {
    const sd = {
      nhanh: [],
      gop: [{ step_key: "g", thu_tu: 1, cong_doan_id: 6, ten: "Bế", vat_tus: [], khuon_ids: [], so_gio_ke_hoach: 0,
        department_id: 1, to_ten: "Tổ bế", ghi_chu: null, requires_tooling: false, loai_buoc: "noi_bo",
        thanh_vien: [{ lsx_id: 11, lsx_step_key: "a2" }, { lsx_id: 12, lsx_step_key: "b2" }] }],
    } as unknown as BaiGhepSoDo;
    const lenhCo = (id: number, k: string) => ({
      ...lenh(id),
      cong_doans: [{ id: id * 10, step_key: `${k}2`, cong_doan_id: 6, ten_cong_doan: "Bế", thu_tu: 1, vat_tus: [], khuons: [] }],
    }) as unknown as LsxDetail;
    vi.spyOn(lsxGhepApi, "bai").mockResolvedValue(bai);
    vi.spyOn(lsxGhepApi, "soDo").mockResolvedValue(sd);
    vi.spyOn(lsxGhepApi, "vatTu").mockRejectedValue(new Error("không cần"));
    const tinh = vi.spyOn(lsxGhepApi, "tinhThu").mockResolvedValue({ bai, so_do: sd });
    vi.spyOn(api.lsx, "get").mockImplementation(async (_t, id) => lenhCo(id, id === 11 ? "a" : "b"));

    render(<BaiDetailView baiId={1} onBack={vi.fn()} onTan={vi.fn()} onMoLenh={vi.fn()} onDaMo={vi.fn()}
      onChanged={vi.fn()} onBao={vi.fn()} />);
    const nut = await screen.findByRole("button", { name: "Còn 2 ô chưa điền" });
    expect(screen.getByText("Bước In của các lệnh khác nhau")).toBeTruthy();

    fireEvent.click(nut);
    const o = screen.getByLabelText("Số con của LSX-11 trên một tờ in");
    await waitFor(() => expect(document.activeElement).toBe(o));

    fireEvent.change(o, { target: { value: "2" } });
    await waitFor(() => expect(tinh).toHaveBeenLastCalledWith("t", 1, { so_con: [{ lsx_id: 11, so_con_tren_to: 2 }] }));

    const bang = screen.getByRole("table", { name: "Công đoạn của từng lệnh trong bài" });
    const tick = within(bang).getByRole("checkbox", { name: "Làm chung bước Bế" }) as HTMLInputElement;
    expect([tick.checked, tick.disabled]).toEqual([true, false]);
    fireEvent.click(tick);
    await waitFor(() => expect(tinh).toHaveBeenLastCalledWith("t", 1, {
      tach_sau_cong_doan_id: 5, so_con: [{ lsx_id: 11, so_con_tren_to: 2 }],
    }));
  });

  it("chọn khổ lấy kho: đi qua tính thử, Hoàn tác bỏ được, về đúng khổ đã lưu thì không gửi", async () => {
    const pa = (rong: number, dai: number, buoc: string[]) => ({
      dang: "to", rong, dai, so_manh: 1, buoc, can: 500, don_vi: "to", ton: 900, diem: 80,
    });
    const to = pa(790, 1090, ["Tề giấy in"]);
    const vua = pa(720, 1020, []);
    const coVl = { ...bai, giay_kho_tay: false, vat_lieu: { khoa: null, song: null, giay: {
      ten_hang: "Couche 300", kho_can: [720, 1020], so_to_can: 1000, vao_buoc: "In", dang_lay: to,
      ds: [to, vua], tot_nhat: true, tu_khai: false,
    } } } as unknown as BaiTrongLenh;
    const sd = { nhanh: [], gop: [] } as unknown as BaiGhepSoDo;
    vi.spyOn(lsxGhepApi, "bai").mockResolvedValue(coVl);
    vi.spyOn(lsxGhepApi, "soDo").mockResolvedValue(sd);
    vi.spyOn(lsxGhepApi, "vatTu").mockRejectedValue(new Error("không cần"));
    const tinh = vi.spyOn(lsxGhepApi, "tinhThu").mockResolvedValue({ bai: coVl, so_do: sd });
    vi.spyOn(api.lsx, "get").mockImplementation(async (_t, id) => lenh(id));

    render(<BaiDetailView baiId={1} onBack={vi.fn()} onTan={vi.fn()} onMoLenh={vi.fn()} onDaMo={vi.fn()}
      onChanged={vi.fn()} onBao={vi.fn()} />);
    const nut = await screen.findByRole("button", { name: "Khổ giấy in lấy ở kho" });
    fireEvent.click(nut);
    fireEvent.click(screen.getAllByRole("option")[1]);
    await waitFor(() => expect(tinh).toHaveBeenLastCalledWith("t", 1, { giay_kho: { rong: 720, dai: 1020 } }));

    fireEvent.click(screen.getByRole("button", { name: "Hoàn tác" }));
    await waitFor(() => expect(tinh).toHaveBeenLastCalledWith("t", 1, {}));
    expect(bodyLuuBai(coVl, { ...nhapTuBai(coVl), giay_kho: null })).toBeNull();
  });
});

describe("khối tờ in chung", () => {
  const coHao = { ...bai, so_to: { ...bai.so_to, so_to_tot: 500, hao_de_xuat: 150, hao_ap_dung: 150, tong_to: 650,
    hao_theo_buoc: [{ ten: "In", hao: 100, don_vi: "to" }, { ten: "Cán", hao: 50, don_vi: "to" }] } } as unknown as BaiTrongLenh;

  it("bù hao chỉ xem, liệt kê theo công đoạn; không có ô nhập", async () => {
    vi.spyOn(lsxGhepApi, "dinhKem").mockResolvedValue({ items: [] });
    render(<ToInChung d={coHao} n={nhapTuBai(coHao)} coTam={{}} du token="t" canSuaTep={false} />);
    expect(screen.getByText("150 tờ")).toBeTruthy();
    expect(screen.getByText(/^100 /)).toBeTruthy();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByText(/không vừa tờ in/)).toBeNull();
  });

  it("chưa khai bù hao thì nói rõ; có ảnh bình thì hiện ảnh", async () => {
    vi.spyOn(lsxGhepApi, "dinhKem").mockResolvedValue({ items: [{
      id: 1, ten_tep: "binh.png", file_url: "/api/files/san-xuat/bai-ghep/1/binh.png", content_type: "image/png",
      kich_thuoc: 4, nguoi_tai_ten: null, tai_luc: "2026-12-28T00:00:00Z",
    }] });
    const khong = { ...coHao, so_to: { ...coHao.so_to, hao_de_xuat: 0, hao_ap_dung: 0, hao_theo_buoc: [] } };
    render(<ToInChung d={khong} n={nhapTuBai(khong)} coTam={{}} du token="t" canSuaTep={false} />);
    expect(screen.getByText("Các công đoạn làm chung chưa khai bù hao")).toBeTruthy();
    expect(await screen.findByRole("img", { name: "File bình binh.png" })).toBeTruthy();
  });
});
