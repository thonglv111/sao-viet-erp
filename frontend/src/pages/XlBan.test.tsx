import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { XlDongBan } from "../api/client";
import { COT_CHO_DAY, XlBan, chipVatTu } from "./XlBan";
import { idCuaCum } from "./XepLichPage";

function dong(p: Partial<XlDongBan> = {}): XlDongBan {
  return {
    lsx_id: 1, ma: "LSX-001", is_rush: false, san_pham: "Hộp giấy", khach: "Khách A", so_luong: 1000, don_vi: "cái",
    han_giao: "2026-12-20", trang_thai: "san_sang", updated_at: null, tinh_trang_day: "du", thieu: [], ve: null,
    can_tick: true, ly_do_khong_tick: null, cum_id: null, cum_lsx: [], keo_boi: [], bo_phan_nhan: [], ...p,
  };
}

function ve(ds: XlDongBan[], onChon = vi.fn(), coChon = true) {
  return render(
    <XlBan dong={ds} tab="cho_day" cot={COT_CHO_DAY} coChon={coChon} chon={new Set()} chonId={null}
      onChon={onChon} onChonTrang={vi.fn()} onMo={vi.fn()} />,
  );
}

describe("lưới Xếp lịch", () => {
  it("lệnh gấp có chip Gấp", () => {
    ve([dong({ is_rush: true })]);
    expect(screen.getByText("Gấp")).toHaveClass("xh-chip--gap");
  });

  it("chip vật tư theo tình trạng, kể cả Không cần vật tư màu xám", () => {
    expect(chipVatTu(dong({ tinh_trang_day: "khong_can" }))).toEqual({ lop: "xam", chu: "Không cần vật tư" });
    expect(chipVatTu(dong({ tinh_trang_day: "du" }))?.chu).toBe("Đủ");
    expect(chipVatTu(dong({ tinh_trang_day: "chua_giu" }))?.chu).toBe("Chưa giữ chỗ");
    const t = { ten: "Keo", kho_rong: null, kho_dai: null, so: 3, don_vi: "kg" };
    expect(chipVatTu(dong({ tinh_trang_day: "thieu", thieu: [t, t] }))?.chu).toBe("Thiếu 2 món");
  });

  it("dòng không tick được thì ô tick tắt và có lý do khi rê chuột", () => {
    ve([dong({ can_tick: false, tinh_trang_day: "thieu", ly_do_khong_tick: "Còn thiếu Keo 3 kg" })]);
    const o = screen.getByRole("checkbox", { name: "Chọn LSX-001" });
    expect(o).toBeDisabled();
    expect(o).toHaveAttribute("title", "Còn thiếu Keo 3 kg");
  });

  it("tick một dòng báo cho màn cha nguyên dòng", async () => {
    const onChon = vi.fn();
    ve([dong()], onChon);
    await userEvent.click(screen.getByRole("checkbox", { name: "Chọn LSX-001" }));
    expect(onChon).toHaveBeenCalledWith(expect.objectContaining({ lsx_id: 1 }));
  });

  it("không có quyền Đẩy thì không có ô tick", () => {
    ve([dong()], vi.fn(), false);
    expect(screen.queryByRole("checkbox")).toBeNull();
  });

  it("hạn giao quá hạn ghi quá N ngày, sát hạn ghi còn N ngày", () => {
    ve([dong({ qua_han_ngay: 2 }), dong({ lsx_id: 2, ma: "LSX-002", con_ngay: 1 })]);
    expect(screen.getByText("quá 2 ngày")).toBeInTheDocument();
    expect(screen.getByText("còn 1 ngày")).toBeInTheDocument();
  });

  it("ô Còn thiếu: tên một thẻ, khổ một thẻ, số thiếu chữ đỏ, ngày về; một dòng có gợi ý đủ chữ", () => {
    const t = { ten: "Couche 200", kho_rong: 780, kho_dai: 905, so: 300, don_vi: "tờ" };
    ve([dong({ can_tick: false, tinh_trang_day: "thieu", thieu: [t], ve: { ngay: "2026-12-18", ma_mua: "MH0042" },
      cum_lsx: [{ id: 1, ma: "A", trang_thai: "san_sang" }, { id: 2, ma: "B", trang_thai: "san_sang" }] })]);
    expect(screen.getByText("Couche 200")).toHaveClass("xh-the");
    expect(screen.getByText("780 × 905")).toHaveClass("xh-the");
    expect(screen.getByText("thiếu 300 tờ")).toHaveClass("xh-so-thieu");
    const o = screen.getByText("về 18/12 theo MH0042").closest(".xh-thieu");
    expect(o).toHaveAttribute("title", expect.stringContaining("Cụm 2 lệnh; Couche 200 780 × 905 thiếu 300 tờ; về 18/12 theo MH0042"));
  });

  it("tick cụm lấy cả thành viên ở trang khác", () => {
    const d = dong({ lsx_id: 5, cum_lsx: [{ id: 5, ma: "A", trang_thai: "san_sang" }, { id: 9, ma: "B", trang_thai: "san_sang" }] });
    expect(idCuaCum(d).sort()).toEqual([5, 9]);
    expect(idCuaCum(dong({ lsx_id: 7 }))).toEqual([7]);
  });
});
