/** Danh sách phiếu giao: tên khách bỏ đầu loại hình công ty, tên đủ ở title. */
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { BangPhieu, COT_PGH } from "./BangPhieu";

const TEN = "Công ty Cổ phần Thực phẩm Dinh Dưỡng";
const khong = () => {};

describe("BangPhieu", () => {
  it("cột Khách hàng hiện tên gọn, rê chuột thấy tên đủ", () => {
    render(<BangPhieu cot={COT_PGH.filter((c) => c.key === "khach")} loading={false} loi={null} onTaiLai={khong}
      rows={[{ id: 1, ma: "PGH0001", khach_ten: TEN, orders: [], trang_thai_hien: "nhap" } as never]}
      dangXem={null} onMo={vi.fn()} coLoc={false} onBoLoc={khong} trang={1} size={25} tong={1} onTrang={khong}
      onSize={khong} onSapXep={khong} chon={new Set()} onChon={khong} />);
    expect(screen.getByText("Thực phẩm Dinh Dưỡng")).toHaveAttribute("title", TEN);
  });
});
