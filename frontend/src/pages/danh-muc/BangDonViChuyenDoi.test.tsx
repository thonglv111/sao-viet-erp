import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

vi.mock("../../auth/useAuth", () => ({ useAuth: () => ({ token: null }) }));

import { BangDonViChuyenDoi, docTyLe } from "./BangDonViChuyenDoi";

const DV = [
  { id: 1, ma: "cuon", ten: "cuộn" }, { id: 2, ma: "thung", ten: "thùng" }, { id: 3, ma: "hop", ten: "hộp" },
  { id: 4, ma: "kien", ten: "kiện" }, { id: 5, ma: "kg", ten: "kg" }, { id: 6, ma: "tan", ten: "tấn" },
  { id: 7, ma: "to", ten: "tờ" },
];
const CAP = [{ id: 1, tu_ma: "tan", den_ma: "kg" }];
const CHINH = { ma: "cuon", ten: "cuộn" };

function Khung({ donVi = ["thung", "hop"], tyLe = { thung: 50, hop: 10 }, chinh = CHINH, ...them }: Record<string, unknown>) {
  const [ds, setDs] = useState(donVi as string[]);
  const [tl, setTl] = useState(tyLe as Record<string, number>);
  return (
    <>
      <BangDonViChuyenDoi donVi={ds} tyLe={tl} chinh={chinh as typeof CHINH} danhMucDonVi={DV as never}
        cap={CAP as never} onChange={(d, t) => { setDs(d); setTl(t); onChange(d, t); }} {...them} />
    </>
  );
}
const onChange = vi.fn();

describe("BangDonViChuyenDoi", () => {
  it("luôn có dòng trống cuối", () => {
    render(<Khung />);
    expect(screen.getAllByRole("row")).toHaveLength(1 + 3);       // tiêu đề + 2 dòng + dòng trống
    expect(screen.getByPlaceholderText("Gõ đơn vị")).toBeTruthy();
  });

  it("gõ ki, Enter chọn kiện sang ô tỷ lệ; gõ 20, Enter về dòng trống mới", async () => {
    const u = userEvent.setup();
    onChange.mockClear();
    render(<Khung />);
    await u.type(screen.getByPlaceholderText("Gõ đơn vị"), "ki");
    expect(screen.getByRole("option", { name: /kiện/ })).toBeTruthy();
    await u.keyboard("{Enter}");
    const oTyLe = screen.getByLabelText("Bằng bao nhiêu cuộn của kiện");
    expect(document.activeElement).toBe(oTyLe);
    await u.keyboard("20{Enter}");
    expect(onChange).toHaveBeenLastCalledWith(["thung", "hop", "kien"], { thung: 50, hop: 10, kien: 20 });
    expect(document.activeElement).toBe(screen.getByPlaceholderText("Gõ đơn vị"));
  });

  it("gợi ý bỏ đơn vị cùng nhóm và đã khai", async () => {
    const u = userEvent.setup();
    render(<Khung chinh={{ ma: "kg", ten: "kg" }} donVi={["thung"]} tyLe={{}} />);
    await u.type(screen.getByPlaceholderText("Gõ đơn vị"), "t");
    const ten = screen.getAllByRole("option").map((o) => o.textContent);
    expect(ten.some((t) => t?.startsWith("tấn"))).toBe(false);       // tấn đã đổi được sang kg qua cặp chung
    expect(ten.some((t) => t?.startsWith("thùng"))).toBe(false);     // thùng đã khai
    expect(ten.some((t) => t?.startsWith("tờ"))).toBe(true);
  });

  it("mô tả tự sinh từ tỷ lệ, dòng chưa có tỷ lệ thì nhắc", () => {
    render(<Khung donVi={["thung", "hop"]} tyLe={{ thung: 50 }} />);
    expect(screen.getByText("1 thùng = 50 cuộn")).toBeTruthy();
    expect(screen.getByText("Chưa có tỷ lệ, đơn mua gõ trên dòng")).toBeTruthy();
  });

  it("docTyLe hiểu số kiểu Việt", () => {
    expect(docTyLe("12,5")).toBe(12.5);
    expect(docTyLe("1.000")).toBe(1000);
    expect(docTyLe("0")).toBeNull();
    expect(docTyLe("abc")).toBeNull();
    expect(docTyLe("")).toBeNull();
  });

  it("dòng giấy khoá: không nút xoá, tỷ lệ theo khổ", () => {
    render(<Khung chinh={{ ma: "kg", ten: "kg" }} donVi={["to"]} tyLe={{}} khoa={["to"]} />);
    expect(screen.getByText("theo khổ")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Bỏ đơn vị/ })).toBeNull();
  });

  it("xoá hết chữ ở ô Đơn vị thì bỏ dòng và tỷ lệ của nó", async () => {
    onChange.mockClear();
    render(<Khung />);
    fireEvent.change(screen.getByLabelText("Đơn vị hộp"), { target: { value: "" } });
    expect(onChange).toHaveBeenLastCalledWith(["thung"], { thung: 50 });
  });

  it("chỉ đọc không có dòng trống", () => {
    render(<Khung chiDoc />);
    expect(screen.queryByPlaceholderText("Gõ đơn vị")).toBeNull();
  });
});
