// Sổ chi tiết công nợ trên ngăn (27/12/2026): số hàng tỷ thì ba cột tiền nới ra, không cắt đuôi.
import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { SoChiTietCongNo } from "../../../api/client";
import { BangSaoKe } from "./TabSaoKe";

const so = (no: number) => ({
  tu_ngay: "2026-12-01", den_ngay: "2026-12-31", dau_no: 0, dau_co: 0, cuoi_no: no, cuoi_co: 0, ps_no: no, ps_co: 0,
  hoan: 0, dong: [],
}) as unknown as SoChiTietCongNo;

const tien = (no: number) => {
  const { container } = render(<BangSaoKe ben="receivables" so={so(no)} />);
  return [...container.querySelectorAll("col")].slice(-3).map((c) => parseInt((c as HTMLElement).style.width, 10));
};

describe("BangSaoKe — cột tiền rộng theo số dài nhất", () => {
  it("số nhỏ giữ 104", () => {
    expect(tien(10_800_000)).toEqual([104, 104, 104]);
  });

  it("hàng tỷ thì nới", () => {
    const [tang, giam, du] = tien(4_595_400_000);
    expect(tang).toBeGreaterThanOrEqual(120);
    expect(du).toBeGreaterThanOrEqual(120);
    // Cột không có số lớn thì giữ mức cũ.
    expect(giam).toBe(104);
  });
});

describe("BangSaoKe phải trả — chứng từ không lặp ký hiệu", () => {
  it("ký hiệu đã có cột riêng thì Chứng từ chỉ ghi số, vẫn bấm mở được", () => {
    const dong = { ngay: "2026-12-04", luc: null, loai: "dot_giao", so_ct: "1C26TAA MUA-002", ky_hieu: "1C26TAA",
      so_hoa_don: "MUA-002", don_ma: "PMH-0015", dien_giai: "Hàng đã nhận", no: 0, co: 1_000_000, luy_ke_no: 0, luy_ke_co: 1_000_000 };
    const { getByRole } = render(
      <BangSaoKe ben="payables" so={{ ...so(0), dong: [dong] } as unknown as SoChiTietCongNo} onMoDonMua={() => {}} />,
    );
    expect(getByRole("button", { name: "MUA-002" })).toBeInTheDocument();
  });
});
