import { describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import type { SxWorkItemChiTiet } from "../api/client";
import { ThsxDrawer } from "./ThsxDrawer";
import type { ThsxExec } from "./ThsxExecPanels";
import type { SxChoCuaViec } from "./thsxChoXacNhan";
import type { ThsxDrawerTab } from "./ThsxDrawer";

// Thẻ tệp và mục Kết quả KCS tự gọi API lúc mount — ngoài phạm vi các test này.
vi.mock("./ThsxTepLenh", () => ({ ThsxTepLenh: () => null }));
vi.mock("./ThsxKetQuaKcs", () => ({ ThsxKetQuaKcs: () => <div>[kết quả KCS]</div> }));
// Tab Vật tư đọc token để mở form Kho — chỉ cần có mặt.
vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ token: "t" }) }));

function chiTiet(runOrder: boolean, daNhan = false, muc?: "all" | "own"): SxWorkItemChiTiet {
  return {
    cong_viec: {
      id: 1, department_id: 7, nguon_ma: "LSX26-0001", nguon_ten: "Hộp bánh", ten_cong_doan: "Bế",
      loai_buoc: "may", nha_cung_cap: null, may_id: null, may: null,
      quy_cach: null, ghi_chu: null, trang_thai: "released",
      khuons: [{ ma: "KB-0004", ten: "Hộp bánh mang đi 4 ngăn" }],
      khuon_da_nhan: daNhan, khuon_da_tra: false,
    },
    trang_thai: "released",
    version: 1,
    quyen: { run_order: runOrder },
    quyen_muc: muc ? { run_order: muc } : {},
    phan_cong: [], phien_chay: [], khoang_tham_gia: [],
    ban_giao_di: [], ban_giao_den: [], ban_giao_chang_sau: [], ho_tro: [],
    san_luong: { tong_tot: 0, da_giao: 0, batches: [], muc_tieu: null, thuc_nhan: null, con_thieu: null, don_vi: null },
  } as unknown as SxWorkItemChiTiet;
}

const cotPhai = () => screen.getByRole("complementary", { name: "Thông tin việc" });
// Khung "làm các việc này rồi mới bắt đầu được" đầu tab Làm việc.
const khungVuong = () => screen.getByRole("region", { name: /Việc cần làm trước khi/ });
const khoi = (ten: string) => screen.getByRole("region", { name: ten });

function mo(runOrder: boolean, daNhan = false, muc?: "all" | "own") {
  const onNhanKhuon = vi.fn();
  render(
    <ThsxDrawer chiTiet={chiTiet(runOrder, daNhan, muc)} loading={false} candidates={[]} hoTroUngVien={[]}
      mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
      onBatDau={vi.fn()} onNhanKhuon={onNhanKhuon} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
      onKetThuc={vi.fn()} onClose={vi.fn()} />,
  );
  return { onNhanKhuon };
}

/** Một lần ghi đủ trường cho bảng. */
function me(id: number, gio: string) {
  return {
    id, bat_dau: `2026-10-09T${gio}:00`, ket_thuc: `2026-10-09T${gio}:00`, tong: 100, tot: 80, hong: 0, don_vi: "to",
    ghi_chu: null, mo_ta_loi: null, version: 1, may_ten: null, ca_ten: null, so_nguoi: 0, su_co: [], nguoi_tham_gia: [],
    lot_vao: [], da_ban_giao: false, phat_sinh: [], danh_muc_doi: [], viec_khoan_id: null, viec_khoan_don_gia: null,
    viec_khoan_don_vi: null,
  };
}

describe("ThsxDrawer · khuôn chưa nhận", () => {
  it("có quyền Thực hiện lệnh: nút Đã nhận khuôn hiện, cảnh báo gọi đúng tên nút và mục", () => {
    const { onNhanKhuon } = mo(true);
    screen.getByRole("button", { name: "Đã nhận khuôn" }).click();
    expect(onNhanKhuon).toHaveBeenCalledTimes(1);
    // Nút nằm ngay trên dòng lý do, thẻ Người và máy không lặp nút.
    expect(khungVuong().textContent).toContain("Chưa nhận khuôn KB-0004");
    expect(within(khungVuong()).getByRole("button", { name: "Đã nhận khuôn" })).toBeTruthy();
    expect(document.body.textContent).not.toContain("khối trên");
    expect(document.body.textContent).not.toContain("Cần quyền Thực hiện lệnh");
  });

  it("thiếu quyền: không có nút, cả khối lẫn cảnh báo nói lý do thay vì bảo đi tìm nút", () => {
    mo(false);
    expect(screen.queryByRole("button", { name: "Đã nhận khuôn" })).toBeNull();
    expect(khungVuong().textContent).toContain("Chưa nhận khuôn KB-0004");
    expect(screen.getByText("Cần quyền Thực hiện lệnh ở tổ này mới xác nhận được")).toBeTruthy();
  });

  it("quyền Của tôi mà việc chưa giao: nói là chưa giao cho bạn, không bảo đi xin quyền", () => {
    mo(false, false, "own");
    expect(screen.queryByRole("button", { name: "Đã nhận khuôn" })).toBeNull();
    expect(khungVuong().textContent).toContain("Chưa nhận khuôn KB-0004");
    expect(screen.getByText("Việc chưa giao cho bạn, quyền của bạn ở tổ này là “Của tôi”")).toBeTruthy();
    expect(document.body.textContent).not.toContain("Cần quyền");
    expect(document.body.textContent).not.toContain("cần quyền");
  });

  it("khuôn còn trong kho: cảnh báo gọi đúng tên nút Yêu cầu xuất khuôn", () => {
    const ct = chiTiet(true);
    ct.quyen.warehouse = true;
    (ct.cong_viec.khuons as { trong_kho?: boolean }[])[0].trong_kho = true;
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onYeuCauXuatKhuon={vi.fn()} onTraKhuon={vi.fn()}
        onTamDung={vi.fn()} onKetThuc={vi.fn()} onClose={vi.fn()} />,
    );
    expect(within(khungVuong()).getByRole("button", { name: "Yêu cầu xuất khuôn" })).toBeTruthy();
    expect(khungVuong().textContent).toContain("Khuôn KB-0004 còn trong kho");
  });

  it("đã nhận: không còn cảnh báo, không còn dòng thiếu quyền", () => {
    mo(false, true);
    expect(document.body.textContent).not.toContain("Chưa nhận khuôn");
    expect(document.body.textContent).not.toContain("Cần quyền Thực hiện lệnh");
  });
});

// Kíp chuẩn GỠ 18/09/2026 (mg `0321`): hệ thôi biết một việc NÊN mấy người, nên không còn câu
// "số thợ khác kíp chuẩn" nào — chỉ giữ luật về NGƯỜI (≥ 1 thợ). Luật "có thợ không phải công nhật" gỡ 09/10/2026.
describe("ThsxDrawer · thợ được giao", () => {
  function moKip(soDangGiao: number, trangThai = "released", laKhoan = true) {
    const base = chiTiet(true, true);
    const phanCong = Array.from({ length: soDangGiao }, (_, i) => ({
      id: i + 1, employee_id: 100 + i, ho_ten: `Thợ ${i + 1}`, la_luong_khoan: laKhoan, trang_thai: "active",
    }));
    const ct = {
      ...base,
      cong_viec: { ...base.cong_viec, khuons: [], trang_thai: trangThai },
      trang_thai: trangThai,
      phan_cong: phanCong,
    } as unknown as SxWorkItemChiTiet;
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} />,
    );
    return document.body.textContent ?? "";
  }

  it("chưa giao ai: chỉ báo cần giao thợ, không báo lệch kíp (dễ đọc nhầm là lệch giờ)", () => {
    const txt = moKip(0);
    // Khung vướng nói lý do (kèm nút Giao người), dòng Thợ ghi "Chưa giao ai".
    expect(within(cotPhai()).getByText("Chưa giao ai")).toBeTruthy();
    expect(khungVuong().textContent).toContain("Chưa giao cho thợ nào");
    fireEvent.click(within(khungVuong()).getByRole("button", { name: "Giao người" }));
    expect(screen.getByRole("dialog", { name: "Chọn người để giao" })).toBeTruthy();
    expect(txt).not.toContain("kíp chuẩn");
    expect(txt).not.toContain("Kíp lệch");
    expect(txt).not.toContain("khoán");
  });

  it("mở từ màn Kế hoạch của bộ phận: không có khối Chưa bắt đầu được vì", () => {
    const base = chiTiet(true, true);
    const ct = {
      ...base, cong_viec: { ...base.cong_viec, khuons: [], trang_thai: "released" },
      trang_thai: "released", phan_cong: [],
    } as unknown as SxWorkItemChiTiet;
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()}
        boPhan={{ nutDau: null, napLichSu: vi.fn(), napTep: vi.fn().mockResolvedValue([]) }} />,
    );
    expect(screen.queryByText("Chưa bắt đầu được vì")).toBeNull();
    expect(document.body.textContent).not.toContain("Cần giao ít nhất 1 thợ");
    expect(document.body.textContent).not.toContain("Chưa giao cho thợ nào");
  });

  it("giao 1 thợ: không còn câu kíp chuẩn nào, thẻ thợ không gắn chữ khoán", () => {
    const txt = moKip(1);
    expect(txt).not.toContain("kíp chuẩn");
    expect(txt).not.toContain("chọn lý do");
    expect(txt).not.toContain("khoán");
    expect(txt).not.toContain("Chưa giao cho thợ nào");
    expect(cotPhai().querySelectorAll(".nv-tho__dong").length).toBe(1);
  });

  it("người đang giao toàn công nhật: không gắn thẻ, KHÔNG chặn Bắt đầu", () => {
    const txt = moKip(2, "released", false);
    expect(txt).not.toContain("công nhật");
    expect(txt).not.toContain("Chưa giao cho thợ nào");
    expect(txt).not.toContain("khoán");
  });

  it("tạm dừng với 3 thợ: không hỏi lý do số người", () => {
    const txt = moKip(3, "paused");
    expect(txt).not.toContain("kíp chuẩn");
    expect(txt).not.toContain("chọn lý do");
  });
});

describe("ThsxDrawer · tab KCS", () => {
  function moTab(props: { tabDau?: ThsxDrawerTab; cho?: SxChoCuaViec } = {}) {
    render(
      <ThsxDrawer chiTiet={chiTiet(true, true)} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} {...props} />,
    );
  }

  it("kết quả KCS không nằm lẫn trong tab Vận hành, bấm tab KCS mới hiện", () => {
    moTab();
    expect(screen.queryByText("[kết quả KCS]")).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: "KCS" }));
    expect(screen.getByText("[kết quả KCS]")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "KCS" }).getAttribute("aria-selected")).toBe("true");
  });

  it("mở từ lỗi KCS: vào thẳng tab KCS, có chấm báo lỗi chờ xem", () => {
    moTab({ tabDau: "kcs", cho: { nhan: 0, kcs: 1 } });
    expect(screen.getByText("[kết quả KCS]")).toBeTruthy();
    expect(screen.getByTitle("Có lỗi KCS chờ tổ xem")).toBeTruthy();
  });

  it("không có lỗi chờ xem: không có chấm", () => {
    moTab();
    expect(screen.queryByTitle("Có lỗi KCS chờ tổ xem")).toBeNull();
  });

  it("đổi tab thì khung cuộn về đầu, không giữ vị trí cuộn của tab cũ", () => {
    // jsdom không cuộn thật (scrollTop luôn 0, gán bị bỏ qua) — cắm tạm getter/setter để đọc được giá trị gán.
    const goc = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "scrollTop");
    const cuon = new WeakMap<HTMLElement, number>();
    Object.defineProperty(HTMLElement.prototype, "scrollTop", {
      configurable: true,
      get(this: HTMLElement) { return cuon.get(this) ?? 0; },
      set(this: HTMLElement, v: number) { cuon.set(this, v); },
    });
    try {
      moTab();
      const body = document.querySelector<HTMLElement>(".thsx-panel__body")!;
      body.scrollTop = 488;
      fireEvent.click(screen.getByRole("tab", { name: "KCS" }));
      expect(body.scrollTop).toBe(0);
    } finally {
      if (goc) Object.defineProperty(HTMLElement.prototype, "scrollTop", goc);
      else delete (HTMLElement.prototype as { scrollTop?: number }).scrollTop;
    }
  });
});

describe("ThsxDrawer · tab Nhận (§11.5)", () => {
  function moNhan(props: { tabDau?: ThsxDrawerTab; cho?: SxChoCuaViec; confirm?: boolean } = {}) {
    const base = chiTiet(true, true);
    const ct = {
      ...base,
      quyen: { ...base.quyen, confirm_output: props.confirm ?? true },
      ban_giao_den: [
        { id: 5, doi_tac_cong_viec_id: 9, doi_tac_ten: "Cán màng mờ", cung_to: false, so_luong: 50,
          don_vi: "to", trang_thai: "confirmed", version: 3, batch_ids: [],
          nguoi_de_xuat: "Lê Cán Màng", de_xuat_luc: "2026-09-17T08:30:00",
          nguoi_xac_nhan: "Trần Tổ Bế", xac_nhan_luc: "2026-09-17T09:10:00",
          nguon_cong_doan: "Cán màng mờ", nguon_to: "Tổ cán phủ", dich_cong_doan: "Bế", dich_to: "Tổ bế" },
        { id: 6, doi_tac_cong_viec_id: 9, doi_tac_ten: "Cán màng mờ", cung_to: false, so_luong: 30,
          don_vi: "to", trang_thai: "proposed", version: 1, batch_ids: [],
          nguoi_de_xuat: "Lê Cán Màng", de_xuat_luc: "2026-09-17T11:00:00",
          nguoi_xac_nhan: null, xac_nhan_luc: null },
      ],
    } as unknown as SxWorkItemChiTiet;
    const xacNhanBanGiao = vi.fn();
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{ xacNhanBanGiao } as unknown as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} tabDau={props.tabDau} cho={props.cho} />,
    );
    return { xacNhanBanGiao };
  }

  it("mở từ bàn giao chờ nhận: bảng lần nhận mở sẵn, có chấm, nút Nhận ở ô Nhận từ", () => {
    const { xacNhanBanGiao } = moNhan({ tabDau: "gn", cho: { nhan: 1, kcs: 0 } });
    expect(screen.getByRole("tab", { name: /Làm việc/ }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByTitle("Có bàn giao chờ tổ nhận")).toBeTruthy();
    const dong = document.querySelectorAll(".thsx-x-bg");
    expect(dong).toHaveLength(2);
    // Lần chờ nhận đứng trước lần đã xác nhận.
    expect(dong[0].textContent).toContain("chờ xác nhận");
    fireEvent.click(screen.getByRole("button", { name: /^Nhận 30 to/ }));
    expect(xacNhanBanGiao).toHaveBeenCalledWith(6, 1);
  });

  it("không có việc chờ: bảng lần nhận gấp, không chấm; bấm số đã nhận thì mở", () => {
    moNhan();
    expect(screen.queryByTitle("Có bàn giao chờ tổ nhận")).toBeNull();
    expect(document.querySelectorAll(".thsx-x-bg")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: /^Đã nhận 50 to/ }));
    expect(document.querySelectorAll(".thsx-x-bg")).toHaveLength(2);
  });

  it("mỗi dòng ghi ai giao, ai nhận, lúc nào; không còn điều chỉnh trên lần giao", () => {
    moNhan({ tabDau: "gn" });
    const [cho, daNhan] = Array.from(document.querySelectorAll<HTMLElement>(".thsx-x-bg"));
    expect(cho.textContent).toContain("Lê Cán Màng");
    // Bảng lần nhận không có cột thao tác (16/11/2026); nút Nhận đứng ở ô Nhận từ, không lặp trong bảng.
    expect(cho.querySelectorAll("td")).toHaveLength(5);
    expect(cho.querySelectorAll("td")[3].textContent).toBe("Chưa xác nhận");

    // Một dòng bảng: công đoạn + tổ đầu kia, bên giao ai lúc nào, bên nhận ai lúc nào — tách ô, không nối bằng dấu chấm giữa.
    expect(daNhan.textContent).toMatch(/Cán màng mờTổ cán phủLê Cán Màng.*08:30/);
    expect(daNhan.textContent).toMatch(/Trần Tổ Bế.*09:10/);
    expect(daNhan.textContent).not.toContain("·");
    // Tên công đoạn đầu kia chỉ hiện MỘT lần (không nhắc lại ở đầu thẻ).
    expect(daNhan.textContent!.split("Cán màng mờ")).toHaveLength(2);
    // Điều chỉnh số trên lần giao đã gỡ (10/10/2026) — lệch số thì bên giao sửa số mẻ.
    expect(screen.queryByRole("button", { name: /Điều chỉnh/ })).toBeNull();
  });

  it("thiếu quyền Xác nhận sản lượng: không có nút, nói rõ cần quyền gì", () => {
    moNhan({ tabDau: "gn", confirm: false });
    expect(screen.queryByRole("button", { name: /^Nhận |^Xác nhận/ })).toBeNull();
    expect(document.querySelector(".thsx-x-bg")!.textContent).toContain("Chưa xác nhận");
    expect(screen.getByText("Xác nhận nhận hàng cần quyền Xác nhận sản lượng của tổ.")).toBeTruthy();
  });
});

// Routing lệnh (19/09/2026, `dau_vao.py`): chưa nhận hàng từ công đoạn trước thì chưa Bắt đầu được;
// tab Nhận chỉ liệt kê các lần nhận (27/09/2026).
describe("ThsxDrawer · công đoạn trước", () => {
  function moTruoc(thieu: string[], choXacNhan = 0) {
    const base = chiTiet(true, true);
    const ct = {
      ...base,
      cong_viec: { ...base.cong_viec, khuons: [] },
      phan_cong: [{ id: 1, employee_id: 100, ho_ten: "Thợ 1", la_luong_khoan: true, trang_thai: "active" }],
      thieu_dau_vao: thieu,
      cong_doan_truoc: [{
        cong_viec_id: 9, ten_cong_doan: "In offset", phan_doan_so: 1, phan_doan_tong: 2, to_ten: "Tổ In",
        trang_thai: "running", ke_hoach: 1200, don_vi: "to", thuc_te: 1150, da_giao: 1000 + choXacNhan,
        da_xac_nhan: thieu.length ? 0 : 1000, cho_xac_nhan: choXacNhan, don_vi_giao: "to",
      }],
    } as unknown as SxWorkItemChiTiet;
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} tabDau="gn" />,
    );
  }

  it("chưa nhận: nút Bắt đầu khoá, khung vướng gọi tên công đoạn trước", () => {
    moTruoc(["In offset"], 1000);
    expect((screen.getByRole("button", { name: "Bắt đầu" }) as HTMLButtonElement).disabled).toBe(true);
    expect(khungVuong().textContent).toContain("Chưa nhận hàng từ In offset");
    expect(khungVuong().textContent).toContain("Tổ trước chưa giao sang");
    // Ô Nhận từ chỉ nói số thật của mình — không bày Kế hoạch / Thực tế của tổ trước.
    expect(document.body.textContent).not.toMatch(/Thực tế1\.150|Kế hoạch1\.200/);
    expect(khoi("Nhận và giao").textContent).toContain("lần 1 trên 2");
    expect(khoi("Nhận và giao").textContent).toContain("Chưa có lần giao nào");
  });

  it("bước trước cùng tổ: danh sách trống nhưng nói rõ vì sao không có lần nhận nào", () => {
    const base = chiTiet(true, true);
    const ct = {
      ...base,
      cong_viec: { ...base.cong_viec, khuons: [] },
      thieu_dau_vao: [],
      ban_giao_den: [],
      cong_doan_truoc: [{ cong_viec_id: 9, ten_cong_doan: "Tề giấy", cung_to: true }],
    } as unknown as SxWorkItemChiTiet;
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} tabDau="gn" />,
    );
    expect(khoi("Nhận và giao").textContent).toContain("Tề giấy");
    expect(khoi("Nhận và giao").textContent).toContain("Cùng tổ, không cần giao nhận");
  });

  it("đã nhận: Bắt đầu mở, không còn câu chưa nhận hàng", () => {
    moTruoc([]);
    expect((screen.getByRole("button", { name: "Bắt đầu" }) as HTMLButtonElement).disabled).toBe(false);
    expect(document.body.textContent).not.toContain("Chưa nhận hàng từ");
    expect(document.body.textContent).not.toContain("chờ xác nhận");
  });
});

describe("ThsxDrawer · thiếu quyền chạy lệnh", () => {
  it("nút Bắt đầu xám kèm câu nói vì sao, đủ quyền thì không có câu đó", () => {
    mo(false, true);
    expect((screen.getByRole("button", { name: "Bắt đầu" }) as HTMLButtonElement).disabled).toBe(true);
    expect(khungVuong().textContent).toContain("Bạn chưa có quyền chạy việc của tổ này.");
  });

  it("quyền chỉ ở mức Của tôi: nói việc chưa giao cho bạn", () => {
    mo(false, true, "own");
    expect(khungVuong().textContent).toContain("Việc này chưa giao cho bạn");
    expect(khungVuong().textContent).not.toContain("Bạn chưa có quyền chạy việc của tổ này.");
  });

  it("đủ quyền: không có câu thiếu quyền", () => {
    mo(true, true);
    expect(document.body.textContent).not.toContain("chưa có quyền chạy việc");
  });
});

describe("ThsxDrawer · vật tư chưa sẵn sàng", () => {
  function mo(vatTu: string | null) {
    const base = chiTiet(true, true);
    const ct = {
      ...base,
      cong_viec: { ...base.cong_viec, khuons: [] },
      phan_cong: [{ id: 1, employee_id: 100, ho_ten: "Thợ 1", la_luong_khoan: true, trang_thai: "active" }],
      thieu_dau_vao: [],
      vat_tu_chua_san_sang: vatTu,
    } as unknown as SxWorkItemChiTiet;
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} />,
    );
  }

  it("máy chủ báo chưa sẵn sàng: Bắt đầu khoá, khung vướng nói đúng câu máy chủ", () => {
    mo("Vật tư chưa sẵn sàng: kho đang soạn. Đợi kho xuất xong mới bắt đầu được.");
    expect((screen.getByRole("button", { name: "Bắt đầu" }) as HTMLButtonElement).disabled).toBe(true);
    expect(khungVuong().textContent).toContain(
      "Vật tư chưa sẵn sàng: kho đang soạn. Đợi kho xuất xong mới bắt đầu được.",
    );
  });

  it("sẵn sàng: Bắt đầu mở, không có câu vật tư", () => {
    mo(null);
    expect((screen.getByRole("button", { name: "Bắt đầu" }) as HTMLButtonElement).disabled).toBe(false);
    expect(document.body.textContent).not.toContain("Vật tư chưa sẵn sàng");
  });
});

describe("ThsxDrawer · chân ngăn theo trạng thái", () => {
  function moTrangThai(trangThai: string) {
    const base = chiTiet(true, true);
    const ct = {
      ...base,
      cong_viec: { ...base.cong_viec, trang_thai: trangThai },
      trang_thai: trangThai,
    } as unknown as SxWorkItemChiTiet;
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} />,
    );
  }

  it("việc Hoàn thành: không còn hàng nút chạy máy nào (kể cả nút mờ)", () => {
    moTrangThai("completed");
    for (const ten of ["Bắt đầu", "Tiếp tục", "Tạm dừng", "Kết thúc", "Đổi máy", "Báo sự cố", "Thêm thao tác"]) {
      expect(screen.queryByRole("button", { name: ten })).toBeNull();
    }
    expect(screen.queryByRole("region", { name: /Việc cần làm trước khi/ })).toBeNull();
  });

  it("việc chưa làm vẫn có Bắt đầu; tạm dừng có Tiếp tục + Kết thúc; đang chạy có Tạm dừng + Kết thúc", () => {
    moTrangThai("released");
    expect(screen.getByRole("button", { name: "Bắt đầu" })).toBeTruthy();
    document.body.innerHTML = "";
    moTrangThai("paused");
    expect(screen.getByRole("button", { name: "Tiếp tục" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Kết thúc" })).toBeTruthy();
    document.body.innerHTML = "";
    moTrangThai("running");
    expect(screen.getByRole("button", { name: "Tạm dừng" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Kết thúc" })).toBeTruthy();
  });
});

describe("ThsxDrawer · thẻ Quy cách chạy máy", () => {
  function moQuyCach(quy_cach: Record<string, unknown>) {
    const ct = chiTiet(true, true);
    (ct.cong_viec as unknown as { quy_cach: unknown }).quy_cach = quy_cach;
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} />,
    );
    moDu();
    return khoi("Quy cách");
  }
  const moDu = () => fireEvent.click(screen.getByRole("button", { name: "Xem đủ thông số" }));
  it.each([
    [0, 0, "—"],
    [1200, 0, "1.200 con"],
    [null, 500, "500 cái"],
    [1200, 500, "1.200 con → 500 cái"],
  ])("mục Kế hoạch, khối lượng vào %s ra %s", (so_luong_vao, so_luong_ra, chu) => {
    const ct = chiTiet(true, true);
    Object.assign(ct.cong_viec, { so_luong_vao, so_luong_ra, don_vi_vao: "con", don_vi_ra: "cai", don_vi_tinh: "cái" });
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} />,
    );
    moDu();
    expect(screen.getByText("Khối lượng").nextElementSibling?.textContent).toBe(chu);
  });

  const A = "2026-10-20T08:00:00+07:00", B = "2026-10-20T10:00:00+07:00";
  it.each([
    [null, null, /^—$/],
    [A, null, /^từ (?!.*đến)/],
    [null, B, /^đến /],
    [A, B, /^(?!từ )\d.* đến \d/],
  ])("mục Kế hoạch, dự kiến %s tới %s", (du_kien_bat_dau, du_kien_ket_thuc, chu) => {
    const ct = chiTiet(true, true);
    Object.assign(ct.cong_viec, { du_kien_bat_dau, du_kien_ket_thuc });
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} />,
    );
    moDu();
    expect(screen.getByText("Dự kiến").nextElementSibling?.textContent).toMatch(chu);
  });

  it("số đặt của đơn trên thẻ có dấu chấm nghìn", () => {
    const the = moQuyCach({ so_luong: 20000 });
    expect(within(the).getByText("SL đặt của đơn").nextElementSibling?.textContent).toBe("20.000");
  });

  // Ngăn B: nhãn trên, giá trị dưới, không dấu ":" — đọc giá trị ngay sau nhãn.
  const giaTri = (the: HTMLElement, nhan: string) => within(the).getByText(nhan).nextElementSibling?.textContent;

  it("khổ tờ in 0 × 0 (server bỏ khoá): ghi In thẳng khổ giấy nguyên, có khổ nguyên + cách in, mực từng mặt", () => {
    const the = moQuyCach({
      giay: "Giấy C300", kho_nguyen: "860 × 650", kho_tp: "86 × 54", cach_in: "hai_mat",
      so_mat: 2, so_mau: 4, so_kem: 4, muc_a: ["C", "M", "Y"], muc_b: ["K"],
    });
    expect(giaTri(the, "Khổ giấy nguyên")).toBe("860 × 650 mm");
    expect(giaTri(the, "Khổ tờ in")).toBe("In thẳng khổ giấy nguyên");
    expect(giaTri(the, "Cách in")).toBe("2 mặt (AB)");
    expect(the.textContent).not.toContain(":");
    // "2 mặt (AB)" đã nói số mặt — không lặp dòng Số mặt.
    expect(within(the).queryByText("Số mặt")).toBeNull();

    const muc = within(the).getByText("Mực in").closest(".khsx-kv") as HTMLElement;
    const bat = (ten: string) => within(muc).getByRole("button", { name: ten }).getAttribute("aria-pressed");
    expect(bat("Mực C Mặt A")).toBe("true");
    expect(bat("Mực K Mặt A")).toBe("false");
    expect(bat("Mực K Mặt B")).toBe("true");
    expect(bat("Mực C Mặt B")).toBe("false");
    // Chỉ để xem: chip không bấm đổi được.
    expect((within(muc).getByRole("button", { name: "Mực C Mặt A" }) as HTMLButtonElement).disabled).toBe(true);
    expect(muc.textContent).toContain("3 + 1 = 4 kẽm mỗi tay");
  });

  it("có khổ tờ in thì ghi khổ; thẻ cũ không có cách in/mực thì vẫn hiện Số mặt, không có khối mực", () => {
    const the = moQuyCach({ giay: "Giấy C300", kho_in: "790 × 545", so_mat: 1, so_mau: 4 });
    expect(giaTri(the, "Khổ tờ in")).toBe("790 × 545 mm");
    expect(giaTri(the, "Số mặt")).toBe("1");
    expect(within(the).queryByText("Mực in")).toBeNull();
  });

  it("ghi chú kỹ thuật không nằm trong thẻ quy cách mà ở thẻ Dặn dò", () => {
    const the = moQuyCach({ giay: "Giấy C300", ghi_chu_ky_thuat: "Cắt sát mép trái" });
    expect(within(the).queryByText("Cắt sát mép trái")).toBeNull();
    expect(within(khoi("Dặn dò")).getByText("Cắt sát mép trái")).toBeTruthy();
    expect(within(khoi("Dặn dò")).getByText("Kỹ thuật dặn")).toBeTruthy();
  });

  it("thẻ gọn chỉ bốn dòng người đứng máy cần; Xem đủ thông số mới ra phần còn lại", () => {
    const ct = chiTiet(true, true);
    (ct.cong_viec as unknown as { quy_cach: unknown }).quy_cach = {
      giay: "Giấy C300", dinh_luong: 300, kho_nguyen: "860 × 650", kho_in: "790 × 545", kho_tp: "86 × 54", so_con: 8, so_mau: 4,
    };
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} />,
    );
    const nhan = () => Array.from(khoi("Quy cách").querySelectorAll("dt")).map((d) => d.textContent);
    expect(nhan()).toEqual(["Giấy", "Khổ tờ in", "Con / tờ", "Khổ thành phẩm"]);
    fireEvent.click(screen.getByRole("button", { name: "Xem đủ thông số" }));
    expect(nhan()).toEqual(expect.arrayContaining(["Định lượng", "Khổ giấy nguyên", "Số màu", "Khối lượng", "Dự kiến"]));
    fireEvent.click(screen.getByRole("button", { name: "Thu gọn" }));
    expect(nhan()).toHaveLength(4);
  });
});

describe("ThsxDrawer · khung ngăn B", () => {
  function moB(sua: Record<string, unknown> = {}, cv: Record<string, unknown> = {}) {
    const base = chiTiet(true, true);
    const ct = {
      ...base, ...sua,
      cong_viec: { ...base.cong_viec, khuons: [], ...cv },
    } as unknown as SxWorkItemChiTiet;
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} />,
    );
  }

  it("ngăn kéo hẹp trên máy tính VẪN còn thanh kéo để nới ra lại", () => {
    // 10/10/2026: ngăn ≤640px từng bị gỡ thanh kéo ⇒ lỡ kéo hẹp là kẹt luôn.
    vi.stubGlobal("ResizeObserver", class {
      constructor(private cb: ResizeObserverCallback) {}
      observe() { this.cb([{ contentRect: { width: 600 } } as ResizeObserverEntry], this as unknown as ResizeObserver); }
      disconnect() {}
    });
    Object.defineProperty(window, "innerWidth", { configurable: true, value: 1280 });
    try {
      moB();
      expect(document.querySelector(".nv.is-hep")).not.toBeNull();   // bố cục hẹp
      expect(screen.getByRole("separator")).toBeTruthy();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("cửa sổ hẹp (không có thanh kéo) vẫn nghe đổi cỡ cửa sổ: nới cửa sổ thì độ rộng chung tính lại", () => {
    // Cửa sổ thu nhỏ đã kẹp ngăn về 480px ⇒ kéo vô ích, thanh kéo bị gỡ.
    vi.stubGlobal("ResizeObserver", class {
      constructor(private cb: ResizeObserverCallback) {}
      observe() { this.cb([{ contentRect: { width: 480 } } as ResizeObserverEntry], this as unknown as ResizeObserver); }
      disconnect() {}
    });
    Object.defineProperty(window, "innerWidth", { configurable: true, value: 600 });
    try {
      moB();
      expect(screen.queryByRole("separator")).toBeNull();
      document.documentElement.style.setProperty("--kt-ngan-w", "480px");
      Object.defineProperty(window, "innerWidth", { configurable: true, value: 1280 });
      fireEvent(window, new Event("resize"));
      expect(document.documentElement.style.getPropertyValue("--kt-ngan-w")).toBe("1048px");
      expect(screen.getByRole("separator")).toBeTruthy();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("tab Làm việc, Vật tư, KCS, Lịch sử; mở sẵn Làm việc", () => {
    moB();
    const ten = screen.getAllByRole("tab").map((t) => t.textContent?.trim());
    expect(ten).toEqual(["Làm việc", "Vật tư", "KCS", "Lịch sử"]);
    expect(screen.getByRole("tab", { name: "Làm việc" }).getAttribute("aria-selected")).toBe("true");
  });

  it("bảng lần ghi đánh số Lần N, lần mới nhất đứng đầu", () => {
    moB({ san_luong: { tong_tot: 200, da_giao: 0, batches: [me(1, "08:50"), me(2, "10:40")], don_vi: "to" } });
    const dong = Array.from(khoi("Sản lượng").querySelectorAll(".nv-lan__dong")).map((d) => d.textContent);
    expect(dong[0]).toContain("Lần 2");
    expect(dong[1]).toContain("Lần 1");
  });

  it("có routing: Bước m trên N, bấm mở đủ tuyến kèm tổ, trạng thái; bước mình được đánh dấu", () => {
    const o = (thu_tu: number, ten: string, to: string, extra: Record<string, unknown> = {}) => ({
      thu_tu, step_key: `s${thu_tu}`, ten_cong_doan: ten, to_id: thu_tu, to_ten: to, la_cua_toi: false,
      la_kcs_cuoi: false, trang_thai: "released", phan_doan_tong: 1, chay_chung: false, ke_hoach: null,
      thuc_te: 0, don_vi: null, da_giao_sang_toi: null, da_nhan: null, cong_viec_id: null, ...extra,
    });
    moB({ routing: [
      o(1, "In offset", "Tổ In", { trang_thai: "completed" }),
      o(2, "Bế", "Tổ bế", { la_cua_toi: true, cong_viec_id: 1, trang_thai: "running" }),
      o(3, "Dán hộp", "Gia công Thành Công", { thue_ngoai: true }),
    ] });
    expect(screen.queryByRole("list", { name: "Các bước của lệnh" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Bước 2 trên 3, xem tất cả" }));
    const ds = screen.getByRole("list", { name: "Các bước của lệnh" });
    const dong = within(ds).getAllByRole("listitem");
    expect(dong).toHaveLength(3);
    expect(dong[0].textContent).toContain("Tổ In");
    expect(dong[0].textContent).toContain("Đã xong");
    expect(dong[1].getAttribute("aria-current")).toBe("step");
    expect(dong[1].textContent).toContain("Đang chạy");
    expect(dong[2].textContent).toContain("Thuê ngoài");
    expect(document.body.textContent).not.toContain("Đã qua tổ mình");
  });

  it("không có routing thì không có nút xem tuyến", () => {
    moB();
    expect(screen.queryByRole("button", { name: /xem tất cả/ })).toBeNull();
  });

  it("đang chạy: chip trạng thái kèm giờ phiên cuối; nút ⋯ chỉ còn Đổi máy (Báo sự cố gộp vào Báo dừng máy)", () => {
    moB(
      { trang_thai: "running", phan_cong: [{ id: 1, employee_id: 100, ho_ten: "Thợ 1", trang_thai: "active" }],
        phien_chay: [{ id: 1, so_thu_tu: 1, may_id: 3, may_ten: "Máy bế", bat_dau: "2026-10-09T11:41:00",
          ket_thuc: null, loai_dong: null, ly_do_bat_dau_tre: null, ly_do: null }] },
      { loai_buoc: "may", trang_thai: "running", may: "Máy bế", may_id: 3 },
    );
    expect(screen.getByText("Đang chạy từ 11:41")).toBeTruthy();
    expect(screen.queryByRole("menuitem", { name: "Đổi máy" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Thêm thao tác" }));
    expect((screen.getByRole("menuitem", { name: "Đổi máy" }) as HTMLButtonElement).disabled).toBe(false);
    expect(screen.getAllByRole("menuitem").map((b) => b.textContent)).toEqual(["Đổi máy"]);
  });

  it("tạm dừng: chip ghi giờ dừng, đầu tab ghi lý do của phiên", () => {
    moB(
      { trang_thai: "paused", phan_cong: [{ id: 1, employee_id: 100, ho_ten: "Thợ 1", trang_thai: "active" }],
        phien_chay: [{ id: 1, so_thu_tu: 1, may_id: null, may_ten: null, bat_dau: "2026-10-09T11:41:00",
          ket_thuc: "2026-10-09T12:10:00", loai_dong: "tam_dung", ly_do_bat_dau_tre: null, ly_do: "Thay dao cắt" }] },
      { trang_thai: "paused" },
    );
    expect(screen.getByText("Tạm dừng từ 12:10")).toBeTruthy();
    expect(screen.getByText("Lý do tạm dừng").nextElementSibling?.textContent).toBe("Thay dao cắt");
  });
});

describe("ThsxDrawer · nội dung các tab (ngăn B)", () => {
  function moTab(tab: ThsxDrawerTab, sua: Record<string, unknown> = {}, cv: Record<string, unknown> = {}) {
    const base = chiTiet(true, true);
    const ct = {
      ...base,
      quyen: { run_order: true, confirm_output: true, warehouse: true },
      vat_tu: [],
      vat_tu_cap: { doi_chieu: [], cac_de_nghi: [], de_nghi_co_the_sua_id: null, co_the_tao_bo_sung: false, du_lieu_cu: false },
      ...sua,
      cong_viec: { ...base.cong_viec, khuons: [], ...cv },
    } as unknown as SxWorkItemChiTiet;
    render(
      <ThsxDrawer chiTiet={ct} loading={false} candidates={[]} hoTroUngVien={[]}
        mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} tabDau={tab} />,
    );
  }
  const chang = [{ cong_viec_id: 9, ten_cong_doan: "Dán hộp", to_ten: "Tổ dán", loai_buoc: "to", nha_cung_cap: null }];

  it("Dặn dò trống hết thì nói Không có", () => {
    moTab("qc");
    expect(within(khoi("Dặn dò")).getByText("Không có")).toBeTruthy();
  });

  it("Dặn dò gộp: bước, kỹ thuật, kế hoạch; mỗi câu ghi ai dặn", () => {
    moTab("qc", { ghi_chu_ke_hoach: { noi_dung: "Chạy trước 10 giờ", nguoi: "Nguyễn Văn A", luc: "2026-11-12T09:30:00" } },
      { ghi_chu: "Bế sâu vừa đủ", quy_cach: { ghi_chu_ky_thuat: "Cắt sát mép trái" } });
    const dan = within(khoi("Dặn dò"));
    for (const chu of ["Dặn ở bước này", "Bế sâu vừa đủ", "Kỹ thuật dặn", "Cắt sát mép trái", "Kế hoạch dặn", "Chạy trước 10 giờ"]) {
      expect(dan.getByText(chu)).toBeTruthy();
    }
    expect(dan.getByText(/Nguyễn Văn A ghi lúc .*09:30/)).toBeTruthy();
    expect(dan.queryByText("Không có")).toBeNull();
  });

  it("Sản lượng: bảng các lần ghi + nút Ghi sản lượng, không còn bảng Phiên chạy", () => {
    moTab("sl", { ban_giao_chang_sau: chang });
    expect(screen.getByRole("heading", { name: "Sản lượng" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /Ghi sản lượng/ })).toBeTruthy();
    expect(screen.queryByText(/Phiên chạy/)).toBeNull();
    expect(screen.getByText("Bắt đầu việc rồi ghi sản lượng ở đây")).toBeTruthy();
    expect(document.querySelector(".thsx-batch-metric-strip")).toBeNull();
  });

  it("Kết thúc khi còn hàng chưa đề xuất giao: không gọi kết thúc, sang tab Giao và nhận kèm lời nhắc", () => {
    const base = chiTiet(true, true);
    const ketThuc = vi.fn();
    const dung = (giao: number) => ({
      ...base, trang_thai: "running", quyen: { run_order: true, confirm_output: true, warehouse: true },
      vat_tu: [], vat_tu_cap: { doi_chieu: [], cac_de_nghi: [], de_nghi_co_the_sua_id: null, co_the_tao_bo_sung: false, du_lieu_cu: false },
      phan_cong: [{ id: 1, employee_id: 5, ho_ten: "Thợ", trang_thai: "active", la_luong_khoan: true }],
      ban_giao_chang_sau: chang, san_luong: { tong_tot: 340, da_giao: giao, batches: [], don_vi: "to" },
      cong_viec: { ...base.cong_viec, khuons: [], trang_thai: "running", don_vi_ra: "to" },
    } as unknown as SxWorkItemChiTiet);
    const props = {
      loading: false, candidates: [], hoTroUngVien: [], mayOptions: [], exec: {} as ThsxExec, busy: false,
      onGiao: vi.fn(), onRut: vi.fn(), onBatDau: vi.fn(), onNhanKhuon: vi.fn(), onTraKhuon: vi.fn(),
      onTamDung: vi.fn(), onKetThuc: ketThuc, onClose: vi.fn(), tabDau: "qc" as ThsxDrawerTab,
    };
    const { rerender } = render(<ThsxDrawer chiTiet={dung(0)} {...props} />);
    fireEvent.click(screen.getByRole("button", { name: /Kết thúc/ }));
    expect(ketThuc).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(/Còn 340 .*chưa đề xuất giao sang Dán hộp\. Đề xuất giao hết rồi mới bấm Kết thúc\./);
    rerender(<ThsxDrawer chiTiet={dung(340)} {...props} />);
    expect(screen.queryByRole("alert")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Kết thúc/ }));
    expect(ketThuc).toHaveBeenCalledTimes(1);
  });

  it("Sản lượng: việc chưa bắt đầu thì khoá nút Ghi sản lượng và nói lý do", () => {
    moTab("sl", { trang_thai: "released" });
    const nut = screen.getByRole("button", { name: /Ghi sản lượng/ });
    expect(nut).toBeDisabled();
    expect(nut.getAttribute("title")).toBe("Bấm Bắt đầu trước rồi mới ghi sản lượng");
  });

  it("Các lệnh trong bài: đủ cột ở bước tách ra, bước chung chỉ có con trên tờ và cần", () => {
    const l = (lsx_id: number, con: number, can: number, da_in: number | null) => ({
      lsx_id, lsx_ma: `LSX-${lsx_id}`, ten: `Hộp ${lsx_id}`, con, can, da_in,
      con_thieu: da_in == null ? null : can - da_in,
    });
    moTab("sl", { lenh_trong_bai: [l(1, 1, 1000, 1500), l(2, 2, 6000, 3000), l(3, 1, 500, 500)] }, { nguon_loai: "bai_ghep" });
    const dong = () => within(screen.getByRole("table", { name: "Các lệnh trong bài" })).getAllByRole("row")
      .map((r) => Array.from(r.children, (o) => o.textContent));
    expect(dong()).toEqual([
      ["Lệnh", "Con trên tờ", "Cần", "Đã in được", "Còn thiếu"],
      ["LSX-1Hộp 1", "1", "1.000", "1.500", "Dư 500"],
      ["LSX-2Hộp 2", "2", "6.000", "3.000", "3.000"],
      ["LSX-3Hộp 3", "1", "500", "500", "Đủ"],
    ]);
    cleanup();
    moTab("sl", { lenh_trong_bai: [l(1, 1, 1000, null)] }, { nguon_loai: "bai_ghep" });
    expect(dong()).toEqual([["Lệnh", "Con trên tờ", "Cần"], ["LSX-1Hộp 1", "1", "1.000"]]);
    cleanup();
    moTab("sl", {});
    expect(screen.queryByRole("table", { name: "Các lệnh trong bài" })).toBeNull();
  });

  it("menu ⋯ đang mở: Esc chỉ đóng menu, không lọt xuống trình đóng ngăn", () => {
    moTab("sl", {}, { loai_buoc: "may" });
    const dongNgan = vi.fn();
    const nghe = (e: KeyboardEvent) => { if (e.key === "Escape" && !e.defaultPrevented) dongNgan(); };
    document.addEventListener("keydown", nghe);
    fireEvent.click(screen.getByRole("button", { name: "Thêm thao tác" }));
    expect(screen.getByRole("menu")).toBeTruthy();
    fireEvent.keyDown(document.body, { key: "Escape" });
    expect(screen.queryByRole("menu")).toBeNull();
    expect(dongNgan).not.toHaveBeenCalled();
    document.removeEventListener("keydown", nghe);
  });

  it("còn hàng chưa giao: ô Giao sang gọi tên nơi nhận kèm nút Giao đúng số; không còn Hỗ trợ chéo", () => {
    moTab("gn", { ban_giao_chang_sau: chang, san_luong: { tong_tot: 80, da_giao: 0, batches: [], don_vi: "to" } });
    const o = within(khoi("Nhận và giao"));
    for (const chu of ["Nhận từ", "Tổ mình", "Giao sang", "Dán hộp", "Tổ dán"]) expect(o.getByText(chu)).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Hỗ trợ chéo" })).toBeNull();
    fireEvent.click(o.getByRole("button", { name: /^Giao 80 to/ }));
    expect(screen.getByRole("dialog", { name: "Đề xuất giao" })).toBeTruthy();
  });

  it("bước cuối: không có nút Giao, câu chỉ sang tab KCS, không có bảng Các lần giao", () => {
    moTab("gn");
    expect(screen.getByText("Đề nghị nhập kho ở tab KCS")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Giao \d/ })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Các lần giao" })).toBeNull();
  });

  it("tuyến rẽ nhánh: hiện đủ mọi nguồn vào và mọi nơi giao tới", () => {
    moTab("lv", {
      cong_doan_truoc: [
        { cong_viec_id: 7, ten_cong_doan: "In ruột", to_ten: "Tổ In", phan_doan_so: 1, phan_doan_tong: 1 },
        { cong_viec_id: 8, ten_cong_doan: "In bìa", to_ten: "Tổ In 2", phan_doan_so: 1, phan_doan_tong: 1 },
      ],
      ban_giao_chang_sau: [...chang, { cong_viec_id: 10, ten_cong_doan: "Khâu chỉ", to_ten: "Tổ khâu", loai_buoc: "to",
        nha_cung_cap: null, phan_doan_so: 1, phan_doan_tong: 1 }],
    });
    const o = within(khoi("Nhận và giao"));
    for (const chu of ["In ruột", "In bìa", "Dán hộp", "Khâu chỉ"]) expect(o.getByText(chu)).toBeTruthy();
  });

  it("đã giao mà tổ sau chưa nhận: báo đang chờ, bấm vào mở bảng có nút Chọn lại", () => {
    moTab("lv", {
      ban_giao_chang_sau: chang,
      ban_giao_di: [{ id: 4, doi_tac_cong_viec_id: 9, doi_tac_ten: "Dán hộp", cung_to: false, so_luong: 80, don_vi: "to",
        trang_thai: "proposed", version: 1, batch_ids: [1], nguoi_de_xuat: "A", de_xuat_luc: null,
        nguoi_xac_nhan: null, xac_nhan_luc: null }],
      san_luong: { tong_tot: 80, da_giao: 80, batches: [{ ...me(1, "08:00"), da_ban_giao: true }], don_vi: "to" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^80 to.* chờ tổ sau nhận$/ }));
    expect(screen.getByRole("heading", { name: "Các lần giao" })).toBeTruthy();
    expect(within(khoi("Nhận và giao")).getByRole("button", { name: "Chọn lại" })).toBeTruthy();
  });

  it("bấm một lần ghi: mở chi tiết kèm Sửa số và Chọn lại lần giao", () => {
    moTab("lv", {
      trang_thai: "running", ban_giao_chang_sau: chang,
      ban_giao_di: [{ id: 4, doi_tac_ten: "Dán hộp", so_luong: 80, don_vi: "to", trang_thai: "proposed", version: 1,
        batch_ids: [1], cung_to: false }],
      san_luong: { tong_tot: 80, da_giao: 80, batches: [{ ...me(1, "08:00"), da_ban_giao: true, ghi_chu: "Thay dao" }], don_vi: "to" },
    });
    expect(screen.queryByRole("button", { name: "Sửa số" })).toBeNull();
    const dong = khoi("Sản lượng").querySelector<HTMLElement>(".nv-lan__dong")!;
    expect(dong.textContent).toContain("Chờ nhận");
    fireEvent.click(dong);
    expect(screen.getByText("Thay dao")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Sửa số" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Chọn lại lần giao" }));
    expect(screen.getByRole("dialog", { name: "Chọn lại sản lượng của lần giao" })).toBeTruthy();
  });

  it("bài ghép đã giao đủ mọi lệnh: lần ghi ghi Đã nhận, số theo từng lệnh không cộng, mã nói một lần", () => {
    const noi = (id: number, lsx_ma: string, ten: string) => ({ ...chang[0], cong_viec_id: id, ten_cong_doan: ten, lsx_ma });
    const lan = (id: number, dich: number) => ({
      id, doi_tac_cong_viec_id: dich, doi_tac_ten: "Cán", cung_to: false, so_luong: 1500, don_vi: "to",
      trang_thai: "confirmed", version: 1, batch_ids: [], nguoi_de_xuat: "A", de_xuat_luc: null,
      nguoi_xac_nhan: "A", xac_nhan_luc: "2026-12-28T13:00:00",
    });
    moTab("lv", {
      chia_sang_lenh: true,
      ban_giao_chang_sau: [noi(20, "LSX26-0036", "Cán màng bóng"), noi(21, "LSX26-0038", "Cán màng metalize")],
      ban_giao_di: [lan(26, 20), lan(27, 21)],
      san_luong: { tong_tot: 1500, da_giao: 1500, batches: [{ ...me(1, "08:00"), tot: 1500, ban_giao_toa: [26, 27] }], don_vi: "to" },
    }, { nguon_loai: "bai_ghep", nguon_ma: "GB26-0003", nguon_ten: "Bài ghép GB26-0003", khach_hang: "Khách A · Khách B" });
    expect(khoi("Sản lượng").querySelector(".nv-lan__dong")!.textContent).toContain("Đã nhận");
    expect(khoi("Sản lượng").textContent).not.toContain("Chưa giao");
    const o = within(khoi("Nhận và giao"));
    expect(o.getAllByText("Đã nhận 1.500 to")).toHaveLength(2);
    expect(khoi("Nhận và giao").textContent).not.toContain("3.000");
    for (const chu of ["LSX26-0036", "LSX26-0038"]) expect(o.getByText(chu)).toBeTruthy();
    const dau = document.querySelector(".nv-hd__ma")!;
    expect(dau.textContent).toBe("Bài ghép GB26-0003Khách AKhách B");
  });

  it("lệnh chưa có số kế hoạch: nói thẳng, không có thanh tiến độ và Còn phải làm", () => {
    moTab("lv", { trang_thai: "running" }, { chua_co_ke_hoach: true, so_luong_ra: null, da_lam: 4177 });
    const o = within(khoi("Sản lượng"));
    expect(o.getByText("Chưa có số kế hoạch")).toBeTruthy();
    expect(o.queryByText("Còn phải làm")).toBeNull();
    expect(o.queryByRole("img")).toBeNull();
    expect(document.body.textContent).not.toContain("1.000.000.000");
  });

  it("có số kế hoạch: Cần làm, Đã làm, Còn phải làm, thanh tiến độ; hàng hỏng vẫn thấy", () => {
    moTab("lv", { trang_thai: "running",
      san_luong: { tong_tot: 300, da_giao: 0, batches: [{ ...me(1, "08:00"), tot: 300, hong: 12 }], don_vi: "to" } },
      { muc_tieu: 1000, da_lam: 300 });
    const o = within(khoi("Sản lượng"));
    expect(o.getByText("Cần làm").nextElementSibling?.textContent).toContain("1.000");
    expect(o.getByText("Còn phải làm").nextElementSibling?.textContent).toBe("700");
    expect(o.getByRole("img", { name: "Đã làm 30 phần trăm" })).toBeTruthy();
    expect(khoi("Sản lượng").querySelector(".nv-loi")?.textContent).toContain("Hỏng 12");
  });

  it("Vật tư: Vật tư theo kế hoạch, Đề nghị và phiếu kho, nút Yêu cầu cấp vật tư và Yêu cầu nhập kho", () => {
    moTab("vt");
    expect(screen.getByRole("heading", { name: "Vật tư theo kế hoạch" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Đề nghị và phiếu kho" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Yêu cầu cấp vật tư" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Yêu cầu nhập kho" })).toBeTruthy();
  });

  it("Vật tư: lần hệ thống tự lập lúc phát hành ghi Tự lập khi phát hành thay tên người phát hành", () => {
    const lan = (id: number, tuLap: boolean) => ({
      id, lan_so: id, loai: id === 1 ? "lan_dau" : "bo_sung", tu_lap: tuLap, can_luc: "2026-09-11T08:00:00",
      stock_request_id: 50 + id, stock_request_ma: `DNX0000${id}`, stock_request_trang_thai: "approved",
      created_by_id: 1, updated_by_id: tuLap ? null : 1, created_by_ten: "Kế hoạch Lan", updated_by_ten: null,
      created_at: "2026-09-10T09:00:00", updated_at: "2026-09-10T09:00:00", dongs: [],
    });
    moTab("vt", { vat_tu_cap: {
      doi_chieu: [], cac_de_nghi: [lan(1, true), lan(2, false)], de_nghi_co_the_sua_id: null,
      co_the_tao_bo_sung: false, du_lieu_cu: false,
    } });
    expect(screen.getAllByText("Tự lập khi phát hành")).toHaveLength(1);
    expect(screen.getAllByText("Kế hoạch Lan")).toHaveLength(1);
  });
});

describe("ThsxDrawer · Giao người ở cột phải", () => {
  const nguoi = (id: number, ten: string, extra: Record<string, unknown> = {}) => ({
    id, code: `NV${id}`, full_name: ten, la_luong_khoan: true, co_tai_khoan: true,
    ly_do_nghi: null, nghi_phep: [], dang_chay: null, viec_cho: [], ...extra,
  });

  it("chọn một người là giao luôn; người bị chặn mờ, không chọn được; Esc đóng ô chọn", () => {
    const onGiao = vi.fn();
    render(
      <ThsxDrawer chiTiet={chiTiet(true, true)} loading={false}
        candidates={[nguoi(1, "Phạm Văn Long"), nguoi(2, "Đỗ Minh Quân", { ly_do_nghi: "Nghỉ dài hạn" })]}
        hoTroUngVien={[]} mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={onGiao} onRut={vi.fn()}
        onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
        onKetThuc={vi.fn()} onClose={vi.fn()} />,
    );
    fireEvent.click(within(cotPhai()).getByRole("button", { name: "Giao người" }));
    const pop = screen.getByRole("dialog", { name: "Chọn người để giao" });
    expect(within(pop).getByRole("button", { name: /Đỗ Minh Quân/ }).getAttribute("aria-disabled")).toBe("true");
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Chọn người để giao" })).toBeNull();
    fireEvent.click(within(cotPhai()).getByRole("button", { name: "Giao người" }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "Chọn người để giao" })).getByRole("button", { name: /Phạm Văn Long/ }));
    expect(onGiao).toHaveBeenCalledWith(1);
  });
});

describe("ThsxDrawer · nạp chi tiết (L-SX-09)", () => {
  const mo = (loi: boolean) => render(
    <ThsxDrawer chiTiet={null} loading={false} loi={loi} candidates={[]} hoTroUngVien={[]}
      mayOptions={[]} exec={{} as ThsxExec} busy={false} onGiao={vi.fn()} onRut={vi.fn()}
      onBatDau={vi.fn()} onNhanKhuon={vi.fn()} onTraKhuon={vi.fn()} onTamDung={vi.fn()}
      onKetThuc={vi.fn()} onClose={vi.fn()} />,
  );

  it("chưa có chi tiết mà cờ tải chưa bật thì là đang tải, không hiện câu lỗi", () => {
    mo(false);
    expect(screen.queryByText("Không tải được chi tiết công việc.")).toBeNull();
  });

  it("lượt nạp hỏng thật mới hiện câu lỗi", () => {
    mo(true);
    expect(screen.getByText("Không tải được chi tiết công việc.")).toBeTruthy();
  });
});
