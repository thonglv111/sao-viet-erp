// Bằng chứng THẬT cho canvas bài ghép: render nó rồi đọc lại những gì nó hiện.
//
// Trước đây phần FE của module này chỉ được "khoá" bằng mấy dòng `assert "n.buoc.map" in source`
// bên pytest — grep chuỗi trên mã nguồn. Nó chứng minh KÝ TỰ tồn tại, không chứng minh render:
// đổi `n.buoc.map(...)` thành `n.buoc.filter(...).map(...)` là đỏ dù đúng, còn để nguyên chuỗi đó
// trong một comment thì xanh dù đã xoá sạch UI.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

// Nhãn chặng/đơn vị nạp qua `useNapTenDonVi` (cần token + `authed`) — giả hai bảng nhỏ.
vi.mock("../auth/useAuth", () => ({ useAuth: () => ({ token: "token-test" }) }));
vi.mock("../api/client", async (goc) => ({
  ...(await goc<typeof import("../api/client")>()),
  authed: vi.fn(async (url: string) => (url.includes("/tram")
    ? { items: [{ ma: "to", nhan: "Tờ in", nhan_ngan: "tờ in" }, { ma: "cai", nhan: "Thành phẩm", nhan_ngan: "thành phẩm" }] }
    : { items: [] })),
}));

import { BaiGhepDagCanvas, sapHang, tinhCot } from "./BaiGhepDagCanvas";
import { buoc, gop, nhanh, soDo } from "../test/baiGhepSoDoFixture";
import type { BaiGhepSoDo } from "../api/client";

/** Thẻ bước mang tên `ten`. */
function the(ten: string): HTMLElement {
  const el = screen.getByTitle(ten).closest(".dag-node");
  if (!el) throw new Error(`không tìm thấy thẻ "${ten}"`);
  return el as HTMLElement;
}

describe("nhãn đơn vị trên thẻ", () => {
  // E2E 27/09/2026: màn Bài ghép mở thẳng (chưa màn nào nạp bảng chặng) thì thẻ in mã trần "to"/"cai".
  it("thẻ bước dịch mã chặng sang nhãn, không in mã trần", async () => {
    render(
      <BaiGhepDagCanvas
        sd={soDo({ nhanh: [nhanh({ lsx_id: 1, buoc: [buoc({ step_key: "a-be", ten: "Bế A", don_vi_ra: "cai" })] })] })}
        chon={null} onChon={() => {}} />,
    );
    const the_ = the("Bế A");
    await waitFor(() => expect(the_.textContent).toContain("thành phẩm"));
    expect(the_.textContent).toContain("tờ in");
    expect(the_.querySelector(".dag-node__flow")?.textContent).not.toMatch(/\b(to|cai)\b/);
  });
});

describe("chip dư tờ", () => {
  /** Bước gộp là bước CUỐI routing — rất hay gặp ngay sau khi vừa gộp bước in. */
  function gopLaBuocCuoi(): BaiGhepSoDo {
    const chung = gop({
      step_key: "gang-in",
      thanh_vien: [
        { lsx_id: 1, lsx_ma: "LSX-1", lsx_step_key: "a-in", ghi_chu_ky_thuat: null },
        { lsx_id: 2, lsx_ma: "LSX-2", lsx_step_key: "b-in", ghi_chu_ky_thuat: null },
      ],
    });
    return soDo({
      nhanh: [
        nhanh({
          lsx_id: 1, toa_step_key: "a-in", nhu_cau_to: 4000, du_to: 1075,
          buoc: [buoc({ step_key: "a-in", ten: "In A", gop_step_key: "gang-in" })],
        }),
        nhanh({
          lsx_id: 2, toa_step_key: "b-in", nhu_cau_to: 5075, du_to: 0,
          buoc: [buoc({ step_key: "b-in", ten: "In B", gop_step_key: "gang-in" })],
        }),
      ],
      gop: [chung],
    });
  }

  it("vẫn hiện khi bước gộp là bước cuối, dù không còn thẻ riêng nào để neo", () => {
    // Điều kiện cũ là "bước NGAY SAU điểm toả" — không có bước nào sau thì chip bốc hơi, dù
    // `du_to` khác 0. Số có mà màn hình câm.
    render(
      <BaiGhepDagCanvas sd={gopLaBuocCuoi()} chon={null} onChon={() => {}} />,
    );
    expect(screen.getByText(/\+\s*1[.,]075\s*tờ/)).toBeInTheDocument();
    expect(screen.getByText(/đủ tờ/)).toBeInTheDocument();   // lệnh quyết định số tờ của bài
  });
});

describe("xếp hàng & xếp cột", () => {
  it("sapHang kéo thành viên của một lượt chung nằm liền nhau", () => {
    // Bài 3 lệnh mà chỉ hàng 0 và hàng 2 gộp → thẻ chung trải qua hàng 1 và phủ mất thẻ của nó.
    const sd = soDo({
      nhanh: [1, 2, 3].map((id) =>
        nhanh({ lsx_id: id, buoc: [buoc({ step_key: `${id}-in` })] })),
      gop: [gop({
        step_key: "gang",
        thanh_vien: [
          { lsx_id: 1, lsx_ma: "LSX-1", lsx_step_key: "1-in", ghi_chu_ky_thuat: null },
          { lsx_id: 3, lsx_ma: "LSX-3", lsx_step_key: "3-in", ghi_chu_ky_thuat: null },
        ],
      })],
    });
    const thuTu = sapHang(sd);
    expect(new Set(thuTu)).toEqual(new Set([0, 1, 2]));       // không mất nhánh nào
    expect(Math.abs(thuTu.indexOf(0) - thuTu.indexOf(2))).toBe(1);
  });

  it("tinhCot đẩy cột theo cạnh CHÉO LỆNH, không chỉ theo thứ tự mảng", () => {
    // Bìa chờ ruột: thẻ bìa phải nằm bên PHẢI thẻ ruột, không thì dây nối chạy ngược.
    const sd = soDo({
      nhanh: [
        nhanh({ lsx_id: 1, buoc: [buoc({ step_key: "ruot-in" }), buoc({ step_key: "ruot-xen" })] }),
        nhanh({
          lsx_id: 2,
          buoc: [buoc({ step_key: "bia-vao", phu_thuoc_step_keys: ["ruot-xen"] })],
        }),
      ],
    });
    const { cot, hoiTu } = tinhCot(sd);
    expect(hoiTu).toBe(true);
    expect(cot["bia-vao"]).toBeGreaterThan(cot["ruot-xen"]);
  });

  it("tinhCot báo chưa hội tụ khi ràng buộc là vòng, thay vì lặng lẽ trả layout sai", () => {
    const sd = soDo({
      nhanh: [
        nhanh({ lsx_id: 1, buoc: [buoc({ step_key: "x", phu_thuoc_step_keys: ["y"] })] }),
        nhanh({ lsx_id: 2, buoc: [buoc({ step_key: "y", phu_thuoc_step_keys: ["x"] })] }),
      ],
    });
    expect(tinhCot(sd).hoiTu).toBe(false);
  });
});

describe("toàn màn hình", () => {
  it("cả khung gồm thanh công cụ vào toàn màn hình, thoát bằng Esc thì nút đổi theo", () => {
    let dang: Element | null = null;
    Object.defineProperty(document, "fullscreenElement", { configurable: true, get: () => dang });
    const xin = vi.fn(function (this: Element) { dang = this; fireEvent(document, new Event("fullscreenchange")); });
    Object.defineProperty(HTMLElement.prototype, "requestFullscreen", { configurable: true, value: xin });
    render(<BaiGhepDagCanvas sd={soDo({ nhanh: [nhanh({ lsx_id: 1, buoc: [buoc({ step_key: "a", ten: "Bế" })] })] })}
      chon={null} onChon={() => {}} />);

    fireEvent.click(screen.getByRole("button", { name: "Xem sơ đồ toàn màn hình" }));
    const khung = xin.mock.contexts[0] as HTMLElement;
    expect(khung.contains(screen.getByRole("button", { name: "Phóng to sơ đồ" }))).toBe(true);
    expect(screen.getByRole("button", { name: "Thoát toàn màn hình" })).toBeInTheDocument();

    dang = null;
    fireEvent(document, new Event("fullscreenchange"));
    expect(screen.getByRole("button", { name: "Xem sơ đồ toàn màn hình" })).toBeInTheDocument();
  });
});
