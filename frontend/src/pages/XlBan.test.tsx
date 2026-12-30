import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { XlDongBan } from "../api/client";
import { COT_CHO_DAY, XlBan, chipTinhTrang, tenMon } from "./XlBan";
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
  it("lệnh gấp có thẻ Gấp, lệnh trong cụm có thẻ Cụm ghi rõ đi cùng lệnh nào", () => {
    ve([dong({ is_rush: true, cum_lsx: [{ id: 1, ma: "LSX-001", trang_thai: "san_sang" }, { id: 2, ma: "LSX-002", trang_thai: "san_sang" }] })]);
    expect(screen.getByText("Gấp")).toBeInTheDocument();
    expect(screen.getByText("Cụm 2")).toHaveAttribute("title", "Đẩy cùng lúc với LSX-002");
  });

  it("một chip tình trạng cho mỗi ca, các ca khác màu nhau", () => {
    const t = { ten: "Keo", kho_rong: null, kho_dai: null, so: 3, don_vi: "kg" };
    const ca = [
      dong(),
      dong({ can_tick: false, tinh_trang_day: "thieu", thieu: [t, t] }),
      dong({ can_tick: false, tinh_trang_day: "chua_giu" }),
      dong({ can_tick: false, tinh_trang_day: "khong_ro" }),
      dong({ can_tick: false, tinh_trang_day: "du", ly_do_khong_tick: "Chờ LSX-002 đủ vật tư" }),
    ].map(chipTinhTrang);
    expect(ca.map((c) => c.chu)).toEqual(["Đẩy được", "Thiếu 2 món", "Chưa giữ hàng", "Chưa quy đổi", "Chờ cùng cụm"]);
    expect(new Set(ca.map((c) => c.mau)).size).toBe(5);
  });

  it("lệnh chưa đẩy được thì không có ô tick", () => {
    ve([dong({ can_tick: false, tinh_trang_day: "chua_giu" }), dong({ lsx_id: 2, ma: "LSX-002" })]);
    expect(screen.queryByRole("checkbox", { name: "Chọn LSX-001" })).toBeNull();
    expect(screen.getByRole("checkbox", { name: "Chọn LSX-002" })).toBeEnabled();
  });

  it("phím cách trên dòng là tick, Enter là mở ngăn; dòng chưa đẩy được thì phím cách không làm gì", () => {
    const onChon = vi.fn();
    const onMo = vi.fn();
    render(<XlBan dong={[dong(), dong({ lsx_id: 2, ma: "LSX-002", can_tick: false, tinh_trang_day: "chua_giu" })]} tab="cho_day" cot={COT_CHO_DAY}
      coChon chon={new Set()} chonId={null} onChon={onChon} onChonTrang={vi.fn()} onMo={onMo} />);
    const [, d1, d2] = screen.getAllByRole("row");
    fireEvent.keyDown(d1, { key: " " });
    fireEvent.keyDown(d2, { key: " " });
    expect(onChon).toHaveBeenCalledTimes(1);
    fireEvent.keyDown(d2, { key: "Enter" });
    expect(onMo).toHaveBeenCalledWith(2);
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

  it("ô Còn vướng ghi món đầu và số thiếu, các món sau vào thẻ +N; ngày hàng về ở cột riêng", () => {
    const t = { ten: "Couche 200", kho_rong: 780, kho_dai: 905, so: 300, don_vi: "tờ" };
    const k = { ten: "Keo", kho_rong: null, kho_dai: null, so: 3, don_vi: "kg" };
    ve([dong({ can_tick: false, tinh_trang_day: "thieu", thieu: [t, k], ve: { ngay: "2026-12-18", ma_mua: "MH0042" } })]);
    expect(screen.getByText("Couche 200 780×905")).toBeInTheDocument();
    expect(screen.getByText("300 tờ")).toHaveClass("lds-do");
    expect(screen.getByText("+1")).toHaveAttribute("title", "Keo thiếu 3 kg");
    expect(screen.getByText("18/12")).not.toHaveClass("lds-do");
    expect(screen.getByText("18/12")).toHaveAttribute("title", "Phiếu mua MH0042");
    expect(screen.getByText("Couche 200 780×905")).toHaveAttribute("title", "Couche 200 780×905 thiếu 300 tờ");
  });

  it("hàng về sau hạn giao thì ngày về màu đỏ; thiếu mà chưa có phiếu ghi ngày về thì nói rõ", () => {
    const t = { ten: "Keo", kho_rong: null, kho_dai: null, so: 3, don_vi: "kg" };
    ve([
      dong({ can_tick: false, tinh_trang_day: "thieu", thieu: [t], ve: { ngay: "2026-12-28", ma_mua: null } }),
      dong({ lsx_id: 2, ma: "LSX-002", can_tick: false, tinh_trang_day: "thieu", thieu: [t] }),
    ]);
    expect(screen.getByText("28/12")).toHaveClass("lds-do");
    expect(screen.getByText("28/12")).toHaveAttribute("title", "Về sau hạn giao 20/12");
    expect(screen.getByText("Chưa có")).toBeInTheDocument();
  });

  it("chưa giữ chỗ thì ghi số cần, không ghi là thiếu; đủ mà chờ cụm thì ghi chờ lệnh nào", () => {
    const t = { ten: "Duplex", kho_rong: null, kho_dai: null, so: 720, don_vi: "tờ" };
    ve([
      dong({ can_tick: false, tinh_trang_day: "chua_giu", thieu: [t] }),
      dong({ lsx_id: 2, ma: "LSX-002", can_tick: false, tinh_trang_day: "du", ly_do_khong_tick: "Chờ LSX-009 đủ vật tư" }),
    ]);
    expect(screen.getByText("cần 720 tờ")).not.toHaveClass("lds-do");
    expect(screen.getByText("Chờ LSX-009 đủ vật tư")).toBeInTheDocument();
  });

  it("chưa quy đổi được thì ô Còn vướng nói hệ quả, không chép lại lý do của chip", () => {
    ve([dong({ can_tick: false, tinh_trang_day: "khong_ro", ly_do_khong_tick: "Có vật tư chưa quy đổi được đơn vị" })]);
    expect(screen.getByText("Chưa quy đổi")).toBeInTheDocument();
    expect(screen.getByText("Chưa tính được số cần")).toBeInTheDocument();
    expect(screen.queryByText("Có vật tư chưa quy đổi được đơn vị")).toBeNull();
  });

  it("tên sản phẩm có title để rê chuột đọc đủ khi bị cắt", () => {
    ve([dong({ san_pham: "Tờ hướng dẫn sử dụng A4 (1 màu 2 mặt)" })]);
    expect(screen.getByText("Tờ hướng dẫn sử dụng A4 (1 màu 2 mặt)")).toHaveAttribute("title", "Tờ hướng dẫn sử dụng A4 (1 màu 2 mặt)");
  });

  it("tên món đã ghi sẵn khổ (mm hay cm) thì không ghi khổ lần nữa", () => {
    expect(tenMon({ ten: "Couché 150 79×109", kho_rong: 790, kho_dai: 1090 })).toBe("Couché 150 79×109");
    expect(tenMon({ ten: "Couché 150 790x1090", kho_rong: 790, kho_dai: 1090 })).toBe("Couché 150 790x1090");
    expect(tenMon({ ten: "Duplex 300", kho_rong: 790, kho_dai: 1090 })).toBe("Duplex 300 790×1090");
  });

  it("tick cụm lấy cả thành viên ở trang khác", () => {
    const d = dong({ lsx_id: 5, cum_lsx: [{ id: 5, ma: "A", trang_thai: "san_sang" }, { id: 9, ma: "B", trang_thai: "san_sang" }] });
    expect(idCuaCum(d).sort()).toEqual([5, 9]);
    expect(idCuaCum(dong({ lsx_id: 7 }))).toEqual([7]);
  });
});
