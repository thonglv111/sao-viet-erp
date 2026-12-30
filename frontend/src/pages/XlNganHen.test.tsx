import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { XlDongBan, XlNganHen as NganData } from "../api/client";
import { XlNganHen } from "./XlNganHen";

function ngan(p: Partial<XlDongBan> = {}): NganData {
  return {
    dau: {
      lsx_id: 7, ma: "LSX-007", is_rush: false, san_pham: "Hộp giấy", khach: "Khách A", so_luong: 1000, don_vi: "cái",
      han_giao: "2026-12-20", trang_thai: "san_sang", updated_at: null, ...p,
    },
    vat_tu: [{
      ten: "Couche 200", kho_rong: 790, kho_dai: 1090, don_vi: "tờ", can: 1500, da_giu_kho: 1000, da_giu_dang_ve: 200,
      tinh_trang: "thieu", chu: "Thiếu", ve: { ngay: "2026-12-15", ma_mua: "MH26-0112" },
    }],
    cong_doan: [{ buoc: 1, ten: "In offset", bo_phan: "Tổ in", so_luong: 1000, don_vi: "tờ" }],
  };
}

function ve(n: NganData) {
  return render(
    <XlNganHen ngan={n} goi={{ co_goi: true, cho_phep_thu_hoi: true, cho_phep_cap_nhat: true }} dangTai={false} loi={false} duyetDuoc dangGhi={false}
      lichSu={[{ luc: "2026-12-12T16:20:00", nguoi: "Lan", viec: "Đẩy xuống xưởng", chi_tiet: null }]}
      onThuHoi={vi.fn()} onCapNhat={vi.fn()} onDong={vi.fn()} />,
  );
}

describe("ngăn Xếp lịch", () => {
  it("tab Vật tư tách đã giữ trong kho và đã giữ hàng đang về", () => {
    ve(ngan());
    expect(screen.getByRole("columnheader", { name: "Đã giữ trong kho" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Đã giữ hàng đang về" })).toBeInTheDocument();
  });

  it("tab Lịch sử có cột Lúc, Người, Việc", async () => {
    ve(ngan());
    await userEvent.click(screen.getByRole("tab", { name: "Lịch sử" }));
    for (const c of ["Lúc", "Người", "Việc"]) expect(screen.getByRole("columnheader", { name: c })).toBeInTheDocument();
    expect(screen.getByText("Đẩy xuống xưởng")).toBeInTheDocument();
  });

  it("tab Công đoạn có cột Bộ phận nhận", async () => {
    ve(ngan());
    await userEvent.click(screen.getByRole("tab", { name: "Công đoạn" }));
    expect(screen.getByText("Tổ in")).toBeInTheDocument();
  });

  it("chỉ lệnh đã đẩy mới có Thu hồi", () => {
    const { unmount } = ve(ngan());
    expect(screen.queryByRole("button", { name: "Thu hồi" })).toBeNull();
    unmount();
    ve(ngan({ trang_thai: "da_phat_hanh", luc_day: "2026-12-12T07:30:00" }));
    expect(screen.getByRole("button", { name: "Thu hồi" })).toBeInTheDocument();
  });

  it("lệnh đẩy được có nút Đẩy ngay trong ngăn; lệnh chờ cụm nói chờ lệnh nào và không có nút", () => {
    const n = ngan();
    const cum = [{ id: 7, ma: "LSX-007", trang_thai: "san_sang" }, { id: 8, ma: "LSX-008", trang_thai: "san_sang" }];
    const ve2 = (d: Partial<XlDongBan>) => render(
      <XlNganHen ngan={n} dong={{ ...n.dau, tinh_trang_day: "du", cum_lsx: cum, ...d }} goi={null} dangTai={false} loi={false} duyetDuoc dangGhi={false}
        lichSu={[]} onDay={vi.fn()} onThuHoi={vi.fn()} onCapNhat={vi.fn()} onDong={vi.fn()} />,
    );
    const { unmount } = ve2({ can_tick: true });
    expect(screen.getByRole("button", { name: "Đẩy cả cụm 2 lệnh" })).toBeInTheDocument();
    expect(screen.getByText("LSX-008")).toBeInTheDocument();
    unmount();
    ve2({ can_tick: false, ly_do_khong_tick: "Chờ LSX-008 đủ vật tư" });
    expect(screen.queryByRole("button", { name: /^Đẩy/ })).toBeNull();
    expect(screen.getByText("Chờ LSX-008 đủ vật tư")).toBeInTheDocument();
  });
});
