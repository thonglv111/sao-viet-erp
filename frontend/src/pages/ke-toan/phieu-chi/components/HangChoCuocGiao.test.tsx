/** Cước chờ chi: số đơn và mã phiếu giao hàng bấm được theo quyền của người xem. */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { HangChoCuocGiao } from "./HangChoCuocGiao";

const dong = {
  phuong_thuc_giao_hp_id: 1, order_id: null, order_no: null, don: ["DH-A1", "DH-A2"], don_ids: [11, 12],
  phieu_giao_hang_id: 5, phieu_ma: "PGH0002", customer_name: "Minh Long", ma_lan_xuat: "PGH0002",
  don_vi_vc_id: 1, don_vi_vc_ten: "Viettel Post", ma_van_don: null, tien_cuoc: 70000, da_chi: 0, con: 70000,
  created_at: "2026-12-26T01:00:00",
};

describe("HangChoCuocGiao", () => {
  it("phiếu gộp: từng số đơn và mã phiếu đều mở được", async () => {
    const onMoDon = vi.fn();
    const onMoPhieu = vi.fn();
    render(<HangChoCuocGiao rows={[dong]} loi={null} onMoDon={onMoDon} onMoPhieu={onMoPhieu} />);
    await userEvent.click(screen.getByRole("button", { name: "DH-A2" }));
    await userEvent.click(screen.getByRole("button", { name: "PGH0002" }));
    expect(onMoDon).toHaveBeenCalledWith(12);
    expect(onMoPhieu).toHaveBeenCalledWith(5);
  });

  it("không có quyền xem thì là chữ thường", () => {
    render(<HangChoCuocGiao rows={[dong]} loi={null} />);
    expect(screen.getByText("PGH0002")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /PGH0002|DH-A/ })).toBeNull();
  });
});
