/** Tab "Còn nợ": mỗi dòng là một PHẦN (chứng từ, đơn). Chứng từ gộp hai đơn ra hai dòng, khoá khác nhau, tick
 *  riêng từng dòng; chứng từ bán không số hiện "Không số". */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { ReceivableItemRow } from "../../../../api/client";
import { khoaPhan } from "../../shared/phanHoaDon";
import { HoaDonConNoBlock } from "./HoaDonConNoBlock";

const PHAN: ReceivableItemRow = {
  invoice_id: 5, hoa_don_ma: "HDB00005", part_id: 51, invoice_symbol: "C26TAA", invoice_number: "0000777", invoice_date: "2026-12-01",
  ngay_chung_tu: "2026-12-02", ngay_tinh_han: "2026-12-02", order_id: 40, order_code: "DH-0040", customer_id: 12,
  customer_name: "An Phát", due_date: "2027-01-01", chua_dat_han: false, overdue_days: 0, aging_bucket: null,
  amount: 6_000_000, direct_received_amount: 0, deposit_offset_amount: 0, received_amount: 0,
  remaining_amount: 6_000_000,
};
const PHAN_HAI: ReceivableItemRow = { ...PHAN, part_id: 52, order_id: 41, order_code: "DH-0041", amount: 4_000_000, remaining_amount: 4_000_000 };

describe("HoaDonConNoBlock — khoá theo phần", () => {
  it("khoá phần của hai dòng cùng chứng từ khác nhau", () => {
    expect(khoaPhan(PHAN)).toBe("5:40");
    expect(khoaPhan(PHAN_HAI)).toBe("5:41");
    expect(khoaPhan(PHAN)).not.toBe(khoaPhan(PHAN_HAI));
  });

  it("chứng từ gộp hai đơn ra hai dòng riêng; tick một dòng không tick dòng kia", async () => {
    const onChon = vi.fn();
    const { rerender } = render(
      <HoaDonConNoBlock items={[PHAN, PHAN_HAI]} homNay="2026-12-04" khachChuaDatHan={false} dangLoc={false}
        coThu onThu={() => {}} chon={new Set()} onChon={onChon} />,
    );
    const o1 = screen.getByRole("checkbox", { name: /đơn DH-0040/ });
    const o2 = screen.getByRole("checkbox", { name: /đơn DH-0041/ });
    expect(o1).not.toBe(o2);
    await userEvent.click(o1);
    expect(onChon).toHaveBeenLastCalledWith(new Set(["5:40"]));
    rerender(
      <HoaDonConNoBlock items={[PHAN, PHAN_HAI]} homNay="2026-12-04" khachChuaDatHan={false} dangLoc={false}
        coThu onThu={() => {}} chon={new Set(["5:40"])} onChon={onChon} />,
    );
    expect(screen.getByRole("checkbox", { name: /đơn DH-0040/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /đơn DH-0041/ })).not.toBeChecked();
    // Hai nút Thu riêng, mỗi nút gắn đúng phần.
    expect(screen.getByRole("button", { name: /Thu tiền hoá đơn HDB00005 đơn DH-0041/ })).toBeInTheDocument();
  });

  it("bấm Thu gửi đúng dòng của phần đó", async () => {
    const onThu = vi.fn();
    render(
      <HoaDonConNoBlock items={[PHAN, PHAN_HAI]} homNay="2026-12-04" khachChuaDatHan={false} dangLoc={false}
        coThu onThu={onThu} />,
    );
    await userEvent.click(screen.getByRole("button", { name: /Thu tiền hoá đơn HDB00005 đơn DH-0041/ }));
    expect(onThu).toHaveBeenCalledWith(expect.objectContaining({ invoice_id: 5, order_id: 41, part_id: 52 }));
  });

  it("chứng từ bán không số hiện Không số, không để trống hay chữ null", () => {
    render(
      <HoaDonConNoBlock items={[{ ...PHAN, invoice_number: null, invoice_symbol: null }]} homNay="2026-12-04"
        khachChuaDatHan={false} dangLoc={false} coThu onThu={() => {}} />,
    );
    expect(screen.getByRole("table", { name: "Hoá đơn còn nợ" })).toHaveTextContent("Không số");
    expect(screen.getByRole("table")).not.toHaveTextContent("null");
  });

  it("ngày hiển thị là ngày chứng từ, không phải ngày hoá đơn", () => {
    render(
      <HoaDonConNoBlock items={[PHAN]} homNay="2026-12-04" khachChuaDatHan={false} dangLoc={false} coThu onThu={() => {}} />,
    );
    expect(screen.getByRole("table")).toHaveTextContent("02/12/2026");
    expect(screen.getByRole("table")).not.toHaveTextContent("01/12/2026");
  });
});

describe("HoaDonConNoBlock — ô tiền đủ chỗ", () => {
  it("cột Trừ cọc và Đã thu chứa được chục triệu mà bảng vẫn vừa ngăn", () => {
    const { container } = render(
      <HoaDonConNoBlock items={[PHAN]} homNay="2026-12-04" khachChuaDatHan={false} dangLoc={false}
        coThu onThu={() => {}} />,
    );
    const tieuDe = [...container.querySelectorAll("thead th")].map((th) => th.textContent);
    const rong = [...container.querySelectorAll("col")].map((c) => parseInt((c as HTMLElement).style.width || "0", 10));
    // "10.800.000" rộng 74px, ô đệm 8px hai bên.
    expect(rong[tieuDe.indexOf("Trừ cọc")]).toBeGreaterThanOrEqual(90);
    expect(rong[tieuDe.indexOf("Đã thu")]).toBeGreaterThanOrEqual(90);
    // Cột trái của ngăn này ở màn 1366 là 853px, ở màn 1440 là 927px.
    expect(parseInt(container.querySelector("table")!.style.minWidth, 10)).toBeLessThanOrEqual(853);
  });
});

describe("HoaDonConNoBlock — cột tiền rộng theo số dài nhất", () => {
  const ve = (p: Partial<ReceivableItemRow>, q: Partial<ReceivableItemRow> = {}) => {
    const { container } = render(
      <HoaDonConNoBlock items={[{ ...PHAN, ...p }, { ...PHAN_HAI, ...q }]} homNay="2026-12-04" khachChuaDatHan={false}
        dangLoc={false} coThu onThu={() => {}} />,
    );
    const tieuDe = [...container.querySelectorAll("thead th")].map((th) => th.textContent);
    const cot = [...container.querySelectorAll("col")].map((c) => parseInt((c as HTMLElement).style.width || "0", 10));
    return {
      rong: (ten: string) => cot[tieuDe.indexOf(ten)],
      bang: parseInt(container.querySelector("table")!.style.minWidth, 10),
    };
  };

  it("trăm triệu ở Trừ cọc và Đã thu: hai cột nới ra", () => {
    const t = ve({ amount: 400_000_000, deposit_offset_amount: 150_000_000, direct_received_amount: 150_000_000,
      remaining_amount: 100_000_000 });
    expect(t.rong("Trừ cọc")).toBeGreaterThanOrEqual(98);
    expect(t.rong("Đã thu")).toBeGreaterThanOrEqual(98);
    expect(t.bang).toBeGreaterThan(820);
  });

  it("hàng tỷ chỉ hiện ở dòng Cộng thì cột cũng nới theo", () => {
    const t = ve({ amount: 650_000_000, remaining_amount: 650_000_000 },
      { amount: 600_000_000, remaining_amount: 600_000_000 });
    // Cộng 1.250.000.000.
    expect(t.rong("Giá trị")).toBeGreaterThanOrEqual(110);
    expect(t.rong("Còn nợ")).toBeGreaterThanOrEqual(110);
  });
});

describe("HoaDonConNoBlock — dòng rộng hơn tổng", () => {
  it("tổng 711.111.111 hẹp hơn dòng 648.000.000: cột theo dòng", () => {
    const { container } = render(
      <HoaDonConNoBlock items={[{ ...PHAN, amount: 648_000_000, remaining_amount: 648_000_000 },
        { ...PHAN_HAI, amount: 63_111_111, remaining_amount: 63_111_111 }]} homNay="2026-12-04"
        khachChuaDatHan={false} dangLoc={false} coThu onThu={() => {}} />,
    );
    const tieuDe = [...container.querySelectorAll("thead th")].map((th) => th.textContent);
    const cot = [...container.querySelectorAll("col")].map((c) => parseInt((c as HTMLElement).style.width || "0", 10));
    // Lề ô 5px mỗi bên, chữ "648.000.000" rộng khoảng 86px: cột từ 103px là còn dư.
    expect(cot[tieuDe.indexOf("Còn nợ")]).toBeGreaterThanOrEqual(103);
    expect(cot[tieuDe.indexOf("Giá trị")]).toBeGreaterThanOrEqual(103);
  });
});

describe("HoaDonConNoBlock — xếp theo hạn", () => {
  it("cột Đơn bán nới theo mã đơn dài nhất", async () => {
    const { container } = render(
      <HoaDonConNoBlock items={[{ ...PHAN, order_code: "DH-G2-201" }]} homNay="2026-12-04" khachChuaDatHan={false}
        dangLoc={false} coThu onThu={() => {}} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Hạn thu" }));
    const i = [...container.querySelectorAll("thead th")].findIndex((th) => th.textContent === "Đơn bán");
    expect(parseInt(container.querySelectorAll("col")[i].style.width, 10)).toBeGreaterThanOrEqual(88);
  });

  it("số hàng tỷ và mã đơn dài: cả bảng vẫn vừa cột trái 953px của ngăn ở màn 1440", async () => {
    const ty = 6_000_000_000;
    const { container } = render(
      <HoaDonConNoBlock items={[{ ...PHAN, order_code: "DH-G2-201", amount: ty, deposit_offset_amount: ty, remaining_amount: ty }]}
        homNay="2026-12-04" khachChuaDatHan={false} dangLoc={false} coThu onThu={() => {}} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Hạn thu" }));
    const rong = [...container.querySelectorAll("col")].map((c) => parseInt((c as HTMLElement).style.width || "104", 10));
    expect(rong.reduce((t, w) => t + w, 0)).toBeLessThanOrEqual(953);
  });
});
