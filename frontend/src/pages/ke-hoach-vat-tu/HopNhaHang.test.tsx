import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: "t", can: () => true }) }));

import { api } from "../../api/client";
import { NganLenh } from "./LuoiVatTu";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

const CAU = /Lệnh khác cần sớm hơn sẽ giữ phần vừa nhả/;

async function ve(dong: Record<string, unknown>[]) {
  vi.spyOn(api.keHoachVatTu, "luoiLenh").mockResolvedValue({
    lenh: { lsx_id: 7, bai_ghep_id: null, ma: "LSX26-0007", bat: true, lich_su: [] }, dong,
  } as never);
  const rong = vi.fn();
  render(<NganLenh chu={{ lsx_id: 7, bai_ghep_id: null }} hoiNhaNgay eventTick={0} coGiu coHuy={false}
    moPhieu={rong} onDong={rong} onDoi={rong} />);
  await screen.findByRole("button", { name: "Nhả hàng đã giữ" });
}

describe("Hộp hỏi Nhả hàng", () => {
  it("không giữ món nào thì không nói tới phần vừa nhả", async () => {
    await ve([]);
    expect(screen.getByText(/chưa giữ được món nào/)).toBeInTheDocument();
    expect(screen.queryByText(CAU)).not.toBeInTheDocument();
  });

  it("đang giữ hàng thì vẫn nhắc", async () => {
    await ve([{ khoa: "a", hang_ten: "Mực đen", giu_kho: 3, giu_ve: 0, dvt: "kg", trung: [], buoc: [], can: 3, con_thieu: 0, da_giu: 3, ghi_chu: [], phieu: null, du_tu: [], ngay_co_hang: { loai: null, ngay: null }, tinh_trang: "co_kho" }]);
    expect(screen.getByText(CAU)).toBeInTheDocument();
  });
});
