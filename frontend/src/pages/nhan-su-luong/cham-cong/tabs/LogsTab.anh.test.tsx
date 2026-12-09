import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

const gia = vi.hoisted(() => ({
  nhatKyNgay: vi.fn(),
  kpi: vi.fn(),
  locLogs: vi.fn(),
  thuHoiNgay: vi.fn(),
  khoiPhucNgay: vi.fn(),
  lamAnhMau: vi.fn(),
  anhMau: vi.fn(),
  coQuyen: true,
  batCo: true,
  batNhanGia: false,
}));

vi.mock("../../../../api/client", async (goc) => ({
  ...(await goc<typeof import("../../../../api/client")>()),
  api: {
    attendance: {
      nhatKyNgay: gia.nhatKyNgay,
      kpi: gia.kpi,
      locLogs: gia.locLogs,
      thuHoiNgay: gia.thuHoiNgay,
      khoiPhucNgay: gia.khoiPhucNgay,
      lamAnhMau: gia.lamAnhMau,
      anhMau: gia.anhMau,
    },
  },
}));
vi.mock("../../../../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));
vi.mock("../../../../auth/permissions", () => ({
  useCan: () => (_m: string, a: string) => (a === "view_face" ? gia.coQuyen : true),
  useTat: () => (ten: string) =>
    ten === "khuon_mat" ? !gia.batCo : ten === "nhan_mat_gia" ? !gia.batNhanGia : true,
}));

import type { AttendanceLog, NgayChamCong, ThamSoLoc } from "../../../../api/client";
import { homNayVN } from "../../../../utils/ky";
import { LogsTab } from "./LogsTab";

let soLuot = 0;
/** Một lượt; `gio` là giờ Việt Nam. */
function luot(loai: "in" | "out", gio: string, them: Partial<AttendanceLog> = {}, ngay = "2026-12-07"): AttendanceLog {
  const id = ++soLuot;
  return {
    id,
    employee_id: 7,
    check_type: loai,
    checked_at: new Date(`${ngay}T${gio}:00+07:00`).toISOString(),
    within_range: true,
    distance_m: 12,
    anh_url: `/api/files/cham-cong-anh/7/a${id}.jpg`,
    mat_ket_qua: "dung",
    ngay_cong: ngay,
    ...them,
  };
}

/** Một người một ngày; mặc định đủ vào ra. */
function dongNgay(i: number, them: Partial<NgayChamCong> = {}): NgayChamCong {
  const ngay = them.ngay ?? "2026-12-07";
  return {
    employee_id: i,
    employee_code: `NV${String(i).padStart(3, "0")}`,
    employee_name: `Người ${i}`,
    ngay,
    luot: [luot("in", "07:58", { employee_id: i }, ngay), luot("out", "17:02", { employee_id: i }, ngay)],
    thu_hoi: null,
    ...them,
  };
}

function mayChu(ds: NgayChamCong[], facets: Record<string, number> | null = null) {
  gia.nhatKyNgay.mockImplementation(async (_t: string, loc: ThamSoLoc) => {
    const page = Number(loc.page ?? 1);
    const size = Number(loc.size ?? 50);
    return { items: ds.slice((page - 1) * size, page * size), total: ds.length, page, size, facets };
  });
}

const dong = (ten: string) => within(screen.getByRole("table")).getByText(ten).closest("tr") as HTMLElement;
const o = (ten: string, loai: "vao" | "ra") => dong(ten).querySelector(`td.cc-nk-${loai}`) as HTMLElement;
const ghiChu = (ten: string) => dong(ten).querySelector("td.cc-nk-ghichu") as HTMLElement;
const nhanTrong = (e: HTMLElement) => Array.from(e.querySelectorAll(".cc-nhan")).map((x) => x.textContent);
const moAnh = (ten: string) => fireEvent.click(within(dong(ten)).getAllByRole("button", { name: /Xem ảnh/ })[0]);
const hop = () => screen.getByRole("dialog", { name: "Ảnh chấm công" });
const tenHop = () => within(hop()).getByRole("heading");
const nut = (ten: string | RegExp) => within(hop()).getByRole("button", { name: ten });
const coNut = (ten: string) => within(hop()).queryByRole("button", { name: ten }) != null;
const thamSoCuoi = () => gia.nhatKyNgay.mock.calls.at(-1)![1];

const daThuHoi = (i: number, lyDo = "Người khác chấm hộ"): NgayChamCong => {
  const bo = { employee_id: i, bo_luc: "2026-12-07T11:00:00Z", bo_ly_do: lyDo };
  return dongNgay(i, {
    luot: [luot("in", "07:58", bo), luot("out", "17:02", bo)],
    thu_hoi: { luc: "2026-12-07T11:00:00Z", ly_do: lyDo, nguoi: "Admin" },
  });
};

beforeEach(() => {
  soLuot = 0;
  gia.coQuyen = true;
  gia.batCo = true;
  gia.batNhanGia = false;
  gia.kpi.mockResolvedValue(null);
  gia.locLogs.mockResolvedValue([{ id: 7, ten: "Người 1", so: 3 }]);
  gia.anhMau.mockResolvedValue({ anh_url: null, updated_at: null });
  // Màn nhớ bộ lọc trong phiên trang; một tham số trên URL buộc đọc lại từ URL, không mang lọc của bài trước.
  window.history.replaceState(null, "", "/?man=cham-cong&moi=1");
});
afterEach(() => vi.resetAllMocks());

describe("một người một ngày là một dòng", () => {
  it("bốn cột; tên kèm mã; ảnh 64 px, giờ vào và ra cùng dòng", async () => {
    mayChu([dongNgay(1)]);
    const { container } = render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    expect(Array.from(container.querySelectorAll("thead th")).map((h) => h.textContent)).toEqual([
      "Nhân viên", "Vào", "Ra", "Ghi chú",
    ]);
    expect(within(dong("Người 1")).getByText("NV001")).toBeInTheDocument();
    expect(within(o("Người 1", "vao")).getByText("07:58")).toBeInTheDocument();
    expect(within(o("Người 1", "ra")).getByText("17:02")).toBeInTheDocument();
    const img = o("Người 1", "vao").querySelector("img")!;
    expect(img.getAttribute("src")).toContain("a1.jpg?w=160");
    expect(img.getAttribute("width")).toBe("64");
    expect(img.getAttribute("loading")).toBe("lazy");
    expect(ghiChu("Người 1").textContent).toBe("");
  });

  it("nhóm theo ngày: Hôm nay, Hôm qua, ngày cũ; ngày không lặp ở dòng", async () => {
    const nay = homNayVN();
    const qua = homNayVN(Date.now() - 86_400_000);
    mayChu([
      dongNgay(1, { ngay: nay }),
      dongNgay(2, { ngay: nay }),
      dongNgay(3, { ngay: qua }),
      dongNgay(4, { ngay: "2026-01-05" }),
    ]);
    const { container } = render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    const dau = Array.from(container.querySelectorAll("tr.cc-nk-ngay")).map((e) => e.textContent!);
    expect(dau).toHaveLength(3);
    expect(dau[0]).toMatch(/^Hôm nay, /);
    expect(dau[1]).toMatch(/^Hôm qua, /);
    expect(dau[2]).toBe("Thứ Hai 05/01/2026");
    expect(dong("Người 4").textContent).not.toContain("05/01");
  });

  it("nhãn nằm đúng ô của lượt đó", async () => {
    mayChu([
      dongNgay(1, {
        luot: [
          luot("in", "07:58", { mat_ket_qua: "khong_dung", mat_giong_ten: "Trần Thị Thanh Bình" }),
          luot("out", "17:02", { mat_ket_qua: "khong_ro" }),
        ],
      }),
      dongNgay(2, { luot: [luot("in", "07:50", { mat_ket_qua: "khong_anh", anh_url: null })] }),
    ]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    expect(nhanTrong(o("Người 1", "vao"))).toEqual(["Không đúng mặt, giống Trần Thị Thanh Bình"]);
    expect(nhanTrong(o("Người 1", "ra"))).toEqual(["Không rõ mặt"]);
    expect(nhanTrong(o("Người 2", "vao"))).toEqual(["Không có ảnh"]);
  });

  it("thiếu lượt: hôm nay là Chưa chấm, ngày đã qua là Không chấm màu vàng", async () => {
    const nay = homNayVN();
    mayChu([
      dongNgay(1, { ngay: nay, luot: [luot("in", "07:58", {}, nay)] }),
      dongNgay(2, { luot: [luot("in", "07:58")] }),
      dongNgay(3, { luot: [luot("out", "17:02")] }),
    ]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    expect(within(o("Người 1", "ra")).getByText("Chưa chấm ra").className).not.toContain("cc-nhan--vang");
    expect(within(o("Người 2", "ra")).getByText("Không chấm ra").className).toContain("cc-nhan--vang");
    expect(within(o("Người 3", "vao")).getByText("Không chấm vào").className).toContain("cc-nhan--vang");
  });

  it("vào đầu tiên và ra cuối cùng ở hai cột, lượt còn lại ở Ghi chú kèm nhãn", async () => {
    mayChu([
      dongNgay(1, {
        luot: [
          luot("in", "07:58"),
          luot("out", "17:05", { mat_ket_qua: "khong_ro" }),
          luot("in", "17:30"),
          luot("out", "20:15"),
        ],
      }),
    ]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    expect(within(o("Người 1", "vao")).getByText("07:58")).toBeInTheDocument();
    expect(within(o("Người 1", "ra")).getByText("20:15")).toBeInTheDocument();
    const them = ghiChu("Người 1").querySelector(".cc-nk-them") as HTMLElement;
    expect(them.textContent).toBe("Thêm 17:05 raKhông rõ mặt, 17:30 vào");
  });

  it("chấm bù ghi rõ; ra rạng sáng của ca đêm ghi thêm ngày", async () => {
    mayChu([
      dongNgay(1, {
        luot: [
          luot("in", "21:55", { is_manual: true, anh_url: null, mat_ket_qua: null }),
          luot("out", "05:58", {}, "2026-12-08"),
        ],
      }),
    ]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    expect(within(o("Người 1", "vao")).getByText("Chấm bù")).toBeInTheDocument();
    expect(within(o("Người 1", "ra")).getByText("ngày 08/12")).toBeInTheDocument();
  });

  it("chỉ ghi vị trí khi ngoài phạm vi, nói rõ lượt nào", async () => {
    mayChu([
      dongNgay(1, { luot: [luot("in", "07:58"), luot("out", "17:02", { within_range: false, distance_m: 320.4 })] }),
    ]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    expect(ghiChu("Người 1").textContent).toBe("Ra ngoài phạm vi 320 m");
  });

  it("đã thu hồi: giờ gạch ngang, chip và lý do ở Ghi chú, không làm mờ", async () => {
    mayChu([daThuHoi(1, "Ảnh không phải nhân viên, đã hỏi lại tổ trưởng")]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    expect(within(o("Người 1", "vao")).getByText("07:58").className).toContain("is-thu-hoi");
    expect(nhanTrong(ghiChu("Người 1"))).toEqual(["Đã thu hồi"]);
    expect(within(ghiChu("Người 1")).getByText("Ảnh không phải nhân viên, đã hỏi lại tổ trưởng")).toBeInTheDocument();
    expect(nhanTrong(o("Người 1", "vao"))).toEqual([]);
    // Ngày đã thu hồi hết: lượt thiếu không bị tô vàng.
    expect(document.querySelectorAll(".cc-nhan--vang")).toHaveLength(0);
  });

  it("thu hồi rồi chấm lại: cột lấy lượt còn hiệu lực, lượt đã thu hồi gạch ngang ở Ghi chú", async () => {
    const bo = { bo_luc: "2026-12-07T02:00:00Z", bo_ly_do: "Chấm hộ" };
    mayChu([
      dongNgay(1, {
        luot: [luot("in", "07:58", bo), luot("in", "09:10")],
        thu_hoi: { luc: "2026-12-07T02:00:00Z", ly_do: "Chấm hộ", nguoi: "Admin" },
      }),
    ]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    expect(within(o("Người 1", "vao")).getByText("09:10").className).not.toContain("is-thu-hoi");
    expect(within(ghiChu("Người 1")).getByText("07:58 vào").className).toContain("is-thu-hoi");
  });

  it.each([
    ["không có quyền view_face", false, true],
    ["cờ khuon_mat tắt", true, false],
  ])("%s thì cùng bảng đó, không ảnh, không nhãn, không mở khung", async (_ten, coQuyen, batCo) => {
    gia.coQuyen = coQuyen;
    gia.batCo = batCo;
    window.history.replaceState(null, "", "/?man=cham-cong&nk_nhan=khong_dung");
    mayChu([dongNgay(1, { luot: [luot("in", "07:58", { mat_ket_qua: "khong_dung" })] })]);
    const { container } = render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    expect(container.querySelectorAll("thead th")).toHaveLength(4);
    expect(container.querySelector("tbody img")).toBeNull();
    expect(screen.queryByText("Không đúng mặt")).toBeNull();
    expect(screen.queryByRole("button", { name: /Xem ảnh/ })).toBeNull();
    fireEvent.click(dong("Người 1"));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(thamSoCuoi()).not.toHaveProperty("nhan");
  });

  it("chân bảng đếm ngày công", async () => {
    mayChu([dongNgay(1)]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    expect(document.body.textContent).toMatch(/1 ngày công/);
  });
});

describe("khung xem một người một ngày", () => {
  it("đầu khung có tên, thứ ngày, vị trí; Ảnh đăng ký rồi từng lượt", async () => {
    mayChu([dongNgay(1), dongNgay(2)]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    moAnh("Người 1");
    expect(tenHop()).toHaveTextContent("Người 1");
    expect(within(hop()).getByText("Thứ Hai 07/12/2026")).toBeInTheDocument();
    expect(within(hop()).getByText("1 trên 2")).toBeInTheDocument();
    expect(await within(hop()).findByText("Chưa có ảnh đăng ký")).toBeInTheDocument();
    expect(Array.from(hop().querySelectorAll("figcaption")).map((e) => e.textContent)).toEqual([
      "Ảnh đăng ký", "Vào 07:58", "Ra 17:02",
    ]);
    expect(within(hop()).getAllByRole("button", { name: /Dùng làm ảnh đăng ký/ })).toHaveLength(2);
    expect(coNut("Thu hồi")).toBe(true);
    expect(coNut("Khôi phục")).toBe(false);
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("mũi tên và vuốt ngang sang dòng kế, vuốt dọc thì không", async () => {
    mayChu([dongNgay(1), dongNgay(2)]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    moAnh("Người 1");
    const than = hop().querySelector(".cc-xn__than")!;
    const vuot = (x1: number, y1: number, x2: number, y2: number) => {
      fireEvent.touchStart(than, { touches: [{ clientX: x1, clientY: y1 }] });
      fireEvent.touchEnd(than, { changedTouches: [{ clientX: x2, clientY: y2 }] });
    };
    vuot(200, 100, 190, 300);
    expect(tenHop()).toHaveTextContent("Người 1");
    vuot(300, 100, 180, 110);
    expect(tenHop()).toHaveTextContent("Người 2");
    fireEvent.keyDown(window, { key: "ArrowLeft" });
    expect(tenHop()).toHaveTextContent("Người 1");
    fireEvent.click(nut("Dòng sau"));
    expect(tenHop()).toHaveTextContent("Người 2");
  });

  it("mũi tên hết trang thì nạp trang kế, quay lại thì về trang trước", async () => {
    mayChu(Array.from({ length: 52 }, (_, i) => dongNgay(i + 1)));
    render(<LogsTab token="t" />);
    await screen.findByText("Người 50");
    moAnh("Người 50");
    fireEvent.click(nut("Dòng sau"));
    await waitFor(() => expect(tenHop()).toHaveTextContent("Người 51"));
    expect(thamSoCuoi().page).toBe(2);
    expect(within(hop()).getByText("51 trên 52")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "ArrowLeft" });
    await waitFor(() => expect(tenHop()).toHaveTextContent("Người 50"));
    expect(thamSoCuoi().page).toBe(1);
  });

  it("vừa mở màn đã sang trang 2 thì nhịp chờ của ô tìm không kéo về trang 1", async () => {
    mayChu(Array.from({ length: 52 }, (_, i) => dongNgay(i + 1)));
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      const xong = () => act(async () => { for (let i = 0; i < 10; i++) await Promise.resolve(); });
      render(<LogsTab token="t" />);
      await xong();
      moAnh("Người 50");
      fireEvent.click(nut("Dòng sau"));
      await xong();
      act(() => { vi.advanceTimersByTime(400); });
      await xong();
      expect(thamSoCuoi().page).toBe(2);
      expect(tenHop()).toHaveTextContent("Người 51");
    } finally {
      vi.useRealTimers();
    }
  });

  it("trang kế vừa hiện là bấm được mũi tên ngay", async () => {
    mayChu(Array.from({ length: 52 }, (_, i) => dongNgay(i + 1)));
    render(<LogsTab token="t" />);
    await screen.findByText("Người 50");
    moAnh("Người 50");
    let daBam = false;
    const xem = new MutationObserver(() => {
      if (daBam || hop().querySelector("h2")?.textContent !== "Người 51") return;
      daBam = true;
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft" }));
    });
    xem.observe(document.body, { subtree: true, childList: true, characterData: true });
    fireEvent.click(nut("Dòng sau"));
    await waitFor(() => expect(daBam).toBe(true));
    await waitFor(() => expect(tenHop()).toHaveTextContent("Người 50"));
    xem.disconnect();
  });

  it("nạp trước ảnh và ảnh đăng ký của dòng kế bên", async () => {
    const daNap: string[] = [];
    vi.stubGlobal("Image", class {
      set src(v: string) { daNap.push(v); }
    });
    gia.anhMau.mockImplementation(async (_t: string, nv: number) => ({
      anh_url: `/api/files/cham-cong-mau/${nv}/m.jpg`, updated_at: null,
    }));
    mayChu([dongNgay(1), dongNgay(2), dongNgay(3)]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 2");
    moAnh("Người 2");
    await waitFor(() => {
      for (const duoi of ["a1.jpg", "a2.jpg", "a5.jpg", "a6.jpg", "cham-cong-mau/1/m.jpg", "cham-cong-mau/3/m.jpg"])
        expect(daNap.some((u) => u.endsWith(duoi))).toBe(true);
    });
    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(within(hop()).getByRole("img", { name: "Ảnh đăng ký" }).getAttribute("src")).toContain("cham-cong-mau/3/m.jpg");
    expect(gia.anhMau).toHaveBeenCalledTimes(3);
    vi.unstubAllGlobals();
  });
});

describe("thu hồi và khôi phục cả ngày", () => {
  it("báo hậu quả, bắt buộc lý do, gửi xong thay đúng dòng, không tải lại bảng", async () => {
    mayChu([dongNgay(1), dongNgay(2)]);
    gia.thuHoiNgay.mockResolvedValue(daThuHoi(1, "Người khác chấm hộ, đã hỏi tổ"));
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    moAnh("Người 1");
    fireEvent.click(nut("Thu hồi"));
    expect(within(hop()).getByText("Ngày này sẽ tính là không chấm công.")).toBeInTheDocument();
    const chu = within(hop()).getByRole("textbox", { name: /Lý do/ });
    const gui = nut("Xác nhận thu hồi");
    expect(gui).toBeDisabled();
    fireEvent.click(nut("Ảnh không phải nhân viên"));
    expect(chu).toHaveValue("Ảnh không phải nhân viên");
    expect(chu).toHaveFocus();
    fireEvent.click(nut("Người khác chấm hộ"));
    fireEvent.change(chu, { target: { value: " Người khác chấm hộ, đã hỏi tổ " } });
    // Đang gõ lý do thì phím mũi tên không nhảy dòng.
    fireEvent.keyDown(chu, { key: "ArrowRight" });
    expect(tenHop()).toHaveTextContent("Người 1");
    const soLanTai = gia.nhatKyNgay.mock.calls.length;
    fireEvent.click(gui);
    await waitFor(() =>
      expect(gia.thuHoiNgay).toHaveBeenCalledWith("t", 1, "2026-12-07", "Người khác chấm hộ, đã hỏi tổ"),
    );
    expect(await within(hop()).findByText("Đã thu hồi")).toBeInTheDocument();
    expect(coNut("Thu hồi")).toBe(false);
    expect(coNut("Khôi phục")).toBe(true);
    expect(nhanTrong(ghiChu("Người 1"))).toEqual(["Đã thu hồi"]);
    expect(nhanTrong(ghiChu("Người 2"))).toEqual([]);
    expect(gia.nhatKyNgay.mock.calls.length).toBe(soLanTai);
  });

  it("máy chủ từ chối thì giữ lý do và hiện lỗi", async () => {
    mayChu([dongNgay(1)]);
    gia.thuHoiNgay.mockRejectedValue(new Error("Kỳ công tháng 12 đã chốt."));
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    moAnh("Người 1");
    fireEvent.click(nut("Thu hồi"));
    fireEvent.change(within(hop()).getByRole("textbox"), { target: { value: "Chấm hộ" } });
    fireEvent.click(nut("Xác nhận thu hồi"));
    expect(await within(hop()).findByText("Kỳ công tháng 12 đã chốt.")).toBeInTheDocument();
    expect(within(hop()).getByRole("textbox")).toHaveValue("Chấm hộ");
  });

  it("khôi phục hỏi lại một câu rồi mới gửi", async () => {
    mayChu([daThuHoi(1)]);
    gia.khoiPhucNgay.mockResolvedValue(dongNgay(1));
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    moAnh("Người 1");
    expect(coNut("Thu hồi")).toBe(false);
    fireEvent.click(nut("Khôi phục"));
    expect(gia.khoiPhucNgay).not.toHaveBeenCalled();
    expect(within(hop()).getByText("Khôi phục công ngày 07/12/2026 của Người 1?")).toBeInTheDocument();
    fireEvent.click(nut("Khôi phục"));
    await waitFor(() => expect(gia.khoiPhucNgay).toHaveBeenCalledWith("t", 1, "2026-12-07"));
    await waitFor(() => expect(coNut("Thu hồi")).toBe(true));
    expect(nhanTrong(ghiChu("Người 1"))).toEqual([]);
  });

  it("còn cả lượt hiệu lực lẫn lượt đã thu hồi thì có cả hai nút", async () => {
    mayChu([
      dongNgay(1, {
        luot: [luot("in", "07:58", { bo_luc: "2026-12-07T02:00:00Z", bo_ly_do: "Chấm hộ" }), luot("in", "09:10")],
        thu_hoi: { luc: "2026-12-07T02:00:00Z", ly_do: "Chấm hộ", nguoi: "Admin" },
      }),
    ]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    moAnh("Người 1");
    expect(coNut("Thu hồi")).toBe(true);
    expect(coNut("Khôi phục")).toBe(true);
  });
});

describe("dùng làm ảnh đăng ký", () => {
  it("hỏi lại rồi mới gửi đúng lượt; hiện ảnh mới và cảnh báo; nhãn cũ rụng", async () => {
    mayChu([
      dongNgay(1, {
        luot: [luot("in", "07:58", { mat_ket_qua: "khong_dung" }), luot("out", "17:02", { anh_url: null })],
      }),
    ]);
    gia.lamAnhMau.mockResolvedValue({
      anh_url: "/api/files/cham-cong-mau/1/m.jpg", updated_at: null, canh_bao: "Ảnh này đang giống Bình.",
    });
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    moAnh("Người 1");
    const nutAnh = within(hop()).getAllByRole("button", { name: /Dùng làm ảnh đăng ký/ });
    expect(nutAnh[1]).toBeDisabled();
    fireEvent.click(nutAnh[0]);
    expect(gia.lamAnhMau).not.toHaveBeenCalled();
    expect(within(hop()).getByText(/sẽ được so lại/)).toBeInTheDocument();
    fireEvent.click(nut("Đổi ảnh đăng ký"));
    expect(await within(hop()).findByText("Ảnh này đang giống Bình.")).toBeInTheDocument();
    expect(gia.lamAnhMau).toHaveBeenCalledWith("t", 1);
    expect(within(hop()).getByRole("img", { name: "Ảnh đăng ký" }).getAttribute("src")).toContain("cham-cong-mau/1/m.jpg");
    expect(within(hop()).queryByText("Không đúng mặt")).toBeNull();
  });
});

describe("xem cả tháng", () => {
  it("mở từ khung: lưới của người đó đúng tháng; quay lại giữ bảng", async () => {
    mayChu([dongNgay(7)]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 7");
    moAnh("Người 7");
    fireEvent.click(nut("Xem cả tháng"));
    await waitFor(() =>
      expect(thamSoCuoi()).toMatchObject({ employee_id: 7, tu_ngay: "2026-12-01", den_ngay: "2026-12-31", moc: "cham" }),
    );
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Quay lại nhật ký" }));
    expect(await screen.findByRole("table")).toBeInTheDocument();
  });
});

const DEM = { tat_ca: 12, khong_dung: 2, nghi_gia: 4, khong_ro: 1, khong_anh: 3, da_bo: 0 };
const loiTat = () => screen.getByRole("group", { name: "Lối tắt theo nhãn" });
const oTat = (ten: RegExp) => within(loiTat()).getByRole("button", { name: ten });

describe("lọc nhãn và lối tắt", () => {
  it("mỗi ô kèm số máy chủ trả; một bấm là lọc, bấm lại là bỏ, ghi URL; số 0 thì khoá", async () => {
    mayChu([dongNgay(1)], DEM);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    expect(Array.from(loiTat().querySelectorAll("button")).map((b) => b.textContent)).toEqual([
      "Hôm nay", "Tất cả12", "Không đúng mặt2", "Không rõ mặt1", "Không có ảnh3", "Đã thu hồi0",
    ]);
    expect(oTat(/Đã thu hồi/)).toBeDisabled();
    fireEvent.click(oTat(/Không đúng mặt/));
    await waitFor(() => expect(thamSoCuoi().nhan).toEqual(["khong_dung"]));
    expect(decodeURIComponent(window.location.search)).toContain("nk_nhan=khong_dung");
    fireEvent.click(oTat(/Không đúng mặt/));
    await waitFor(() => expect(thamSoCuoi().nhan).toBeUndefined());
  });

  it("phân hệ nhãn mặt giả bật thì thêm ô Nghi mặt giả, bấm là lọc", async () => {
    gia.batNhanGia = true;
    mayChu([dongNgay(1)], DEM);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    fireEvent.click(oTat(/Nghi mặt giả/));
    await waitFor(() => expect(thamSoCuoi().nhan).toEqual(["nghi_gia"]));
  });

  it("thanh lọc: nhãn đọc từ URL, thêm Đã thu hồi thì gửi da_bo", async () => {
    window.history.replaceState(null, "", "/?man=cham-cong&nk_nhan=khong_dung");
    mayChu([dongNgay(1)]);
    render(<LogsTab token="t" />);
    await waitFor(() => expect(thamSoCuoi().nhan).toEqual(["khong_dung"]));
    fireEvent.click(screen.getByRole("button", { name: "Lọc" }));
    fireEvent.click(screen.getByRole("menuitem", { name: /Nhãn/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: /Đã thu hồi/ }));
    await waitFor(() => expect(thamSoCuoi().nhan).toEqual(["khong_dung", "da_bo"]));
  });

  it("ô Hôm nay đặt kỳ đúng ngày hôm nay, bấm lại thì bỏ kỳ", async () => {
    mayChu([dongNgay(1)], DEM);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    const nay = homNayVN();
    fireEvent.click(oTat(/Hôm nay/));
    await waitFor(() => expect(thamSoCuoi()).toMatchObject({ tu_ngay: nay, den_ngay: nay, moc: "cham", page: 1 }));
    fireEvent.click(oTat(/Hôm nay/));
    await waitFor(() => expect(thamSoCuoi().tu_ngay).toBeUndefined());
  });

  it("không có quyền thì không có hàng lối tắt", async () => {
    gia.coQuyen = false;
    mayChu([dongNgay(1)]);
    render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    expect(screen.queryByRole("group", { name: "Lối tắt theo nhãn" })).toBeNull();
  });
});

describe("đầu màn, đang tải và trống", () => {
  it("bốn số một hàng", async () => {
    gia.kpi.mockResolvedValue({ present_now: 5, missing_out: 1, late_today: 2, pending_requests: 3 });
    mayChu([dongNgay(1)]);
    const { container } = render(<LogsTab token="t" />);
    await screen.findByText("Người 1");
    await waitFor(() =>
      expect(Array.from(container.querySelectorAll(".cc-so-nhanh li")).map((e) => e.textContent)).toEqual([
        "5Đang có mặt", "1Quên chấm RA", "2Đi muộn hôm nay", "3YC chờ duyệt",
      ]),
    );
  });

  it("đang tải vẫn có khung bảng, không bị đổi thành thẻ", () => {
    gia.nhatKyNgay.mockReturnValue(new Promise(() => undefined));
    render(<LogsTab token="t" />);
    expect(screen.getByRole("table")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByRole("table")).toHaveAttribute("data-khong-the");
  });

  it("chưa có lượt nào khác với lọc không ra gì", async () => {
    mayChu([]);
    const { unmount } = render(<LogsTab token="t" />);
    expect(await screen.findByText("Chưa có lượt chấm nào.")).toBeInTheDocument();
    unmount();
    window.history.replaceState(null, "", "/?man=cham-cong&nk_nhan=khong_dung");
    render(<LogsTab token="t" />);
    expect(await screen.findByText("Không có ngày công nào khớp bộ lọc.")).toBeInTheDocument();
  });

  it("tải lỗi thì nói là lỗi và cho thử lại", async () => {
    gia.nhatKyNgay.mockRejectedValueOnce(new Error("mất mạng"));
    render(<LogsTab token="t" />);
    expect(await screen.findByText("Không tải được nhật ký.")).toBeInTheDocument();
    mayChu([dongNgay(1)]);
    fireEvent.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Người 1")).toBeInTheDocument();
  });
});
